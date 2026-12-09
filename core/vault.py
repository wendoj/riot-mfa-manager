"""Encrypted local vault: key derivation, AES-256-GCM records, atomic storage.

The derived key lives in memory only while the vault is unlocked. Account
metadata is stored in cleartext so the list renders before unlock; only the
`secret` and `session` of each record are encrypted.
"""

from __future__ import annotations

import base64
import json
import os
from enum import Enum
from pathlib import Path

from cryptography.exceptions import InvalidTag

from . import crypto
from .errors import (
    CorruptRecordError,
    ImportError_,
    UnlockError,
    VaultStateError,
)
from .models import Account, AccountMeta, SessionData

VERSION = 1
# A fixed known plaintext encrypted under the key, so unlock can be verified
# without decrypting account records and without leaking record existence.
VERIFIER_PLAINTEXT = b"desktop-authenticator-verifier-v1"


class ConflictPolicy(Enum):
    SKIP = "skip"
    REPLACE = "replace"
    COPY = "copy"


class ImportReport:
    def __init__(self) -> None:
        self.added = 0
        self.replaced = 0
        self.skipped = 0
        self.copied = 0

    def as_dict(self) -> dict:
        return {
            "added": self.added,
            "replaced": self.replaced,
            "skipped": self.skipped,
            "copied": self.copied,
        }


def _meta_to_json(meta: AccountMeta) -> dict:
    return {
        "label": meta.label,
        "issuer": meta.issuer,
        "algorithm": meta.algorithm,
        "digits": meta.digits,
        "period": meta.period,
        "capabilities": list(meta.capabilities),
    }


def _meta_from_json(account_id: str, data: dict) -> AccountMeta:
    return AccountMeta(
        id=account_id,
        label=data["label"],
        issuer=data.get("issuer", ""),
        algorithm=data.get("algorithm", "SHA1"),
        digits=int(data.get("digits", 6)),
        period=int(data.get("period", 30)),
        capabilities=list(data.get("capabilities", [])),
    )


class Vault:
    """A single encrypted vault file."""

    def __init__(self, path: Path, header: dict, records: list[dict]) -> None:
        self._path = Path(path)
        self._header = header
        self._records = records
        self._key: bytearray | None = None

    # --- lifecycle ---

    @classmethod
    def create(cls, path: Path, master_password: str) -> "Vault":
        """Create a brand-new empty vault at `path` and leave it unlocked."""
        path = Path(path)
        kdf = crypto.new_kdf_descriptor(prefer_argon2=True)
        key = crypto.derive_key(master_password, kdf)
        verifier = crypto.encrypt(key, VERIFIER_PLAINTEXT)
        header = {
            "version": VERSION,
            "kdf": kdf.to_json(),
            "verifier": verifier,
        }
        vault = cls(path, header, [])
        vault._key = bytearray(key)
        vault._flush()
        return vault

    @classmethod
    def open(cls, path: Path) -> "Vault":
        """Read the header and records from disk without unlocking."""
        path = Path(path)
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        header = {
            "version": data["version"],
            "kdf": data["kdf"],
            "verifier": data["verifier"],
        }
        records = list(data.get("records", []))
        return cls(path, header, records)

    def unlock(self, master_password: str) -> None:
        """Derive the key and verify it. Raises UnlockError on failure (R5.6)."""
        kdf = crypto.KdfDescriptor.from_json(self._header["kdf"])
        try:
            key = crypto.derive_key(master_password, kdf)
        except Exception as exc:  # KDF misconfiguration, not a password problem
            raise UnlockError("Unable to unlock the vault.") from exc
        try:
            plaintext = crypto.decrypt(key, self._header["verifier"])
        except InvalidTag as exc:
            raise UnlockError("Unable to unlock the vault.") from exc
        if plaintext != VERIFIER_PLAINTEXT:
            raise UnlockError("Unable to unlock the vault.")
        self._key = bytearray(key)

    def lock(self) -> None:
        """Zero the key in memory."""
        if self._key is not None:
            crypto.zero_bytes(self._key)
        self._key = None

    def is_unlocked(self) -> bool:
        return self._key is not None

    def _require_unlocked(self) -> bytes:
        if self._key is None:
            raise VaultStateError("The vault is locked.")
        return bytes(self._key)

    # --- account access ---

    def list_accounts(self) -> list[AccountMeta]:
        """Return metadata for every account (no secrets; no unlock needed)."""
        return [_meta_from_json(r["id"], r["meta"]) for r in self._records]

    def _find(self, account_id: str) -> dict | None:
        for record in self._records:
            if record["id"] == account_id:
                return record
        return None

    def get_secret(self, account_id: str) -> str:
        """Decrypt and return the Base32 secret. Requires unlock."""
        key = self._require_unlocked()
        record = self._find(account_id)
        if record is None:
            raise VaultStateError("No such account.")
        try:
            plaintext = crypto.decrypt(key, record["secret"])
        except InvalidTag as exc:
            raise CorruptRecordError("Account record is corrupt or tampered.") from exc
        return plaintext.decode("utf-8")

    def get_session(self, account_id: str) -> SessionData | None:
        """Decrypt and return the session blob, if any. Requires unlock."""
        key = self._require_unlocked()
        record = self._find(account_id)
        if record is None:
            raise VaultStateError("No such account.")
        session = record.get("session")
        if not session:
            return None
        try:
            plaintext = crypto.decrypt(key, session)
        except InvalidTag as exc:
            raise CorruptRecordError("Session record is corrupt or tampered.") from exc
        payload = json.loads(plaintext.decode("utf-8"))
        return SessionData(adapter_name=payload["adapter_name"], blob=payload["blob"])

    def put_account(self, account: Account) -> None:
        """Insert or replace an account (encrypting secret and session). Requires unlock."""
        key = self._require_unlocked()
        secret_enc = crypto.encrypt(key, account.secret_b32.encode("utf-8"))
        session_enc = None
        if account.session is not None:
            payload = json.dumps(
                {"adapter_name": account.session.adapter_name, "blob": account.session.blob}
            ).encode("utf-8")
            session_enc = crypto.encrypt(key, payload)
        record = {
            "id": account.meta.id,
            "meta": _meta_to_json(account.meta),
            "secret": secret_enc,
            "session": session_enc,
        }
        existing = self._find(account.meta.id)
        if existing is not None:
            self._records[self._records.index(existing)] = record
        else:
            self._records.append(record)
        self._flush()

    def update_meta(self, account_id: str, label: str, issuer: str) -> None:
        """Change label/issuer only, leaving the stored secret untouched (R1.3)."""
        record = self._find(account_id)
        if record is None:
            raise VaultStateError("No such account.")
        record["meta"]["label"] = label
        record["meta"]["issuer"] = issuer
        self._flush()

    def delete_account(self, account_id: str) -> None:
        """Remove an account's secret and session from the vault (R1.4)."""
        record = self._find(account_id)
        if record is None:
            raise VaultStateError("No such account.")
        self._records.remove(record)
        self._flush()

    # --- persistence ---

    def _container(self) -> dict:
        return {
            "version": self._header["version"],
            "kdf": self._header["kdf"],
            "verifier": self._header["verifier"],
            "records": self._records,
        }

    def _flush(self) -> None:
        """Atomically write the whole container (NFR 3)."""
        _atomic_write_json(self._path, self._container())

    # --- backup / restore ---

    def export_encrypted(self, out: Path, password: str) -> None:
        """Write a single encrypted backup file protected by `password` (R6.1).

        Secrets are re-encrypted under a key derived from the backup password,
        never written in plaintext.
        """
        key = self._require_unlocked()
        # Rebuild a plaintext snapshot in memory, then encrypt the whole blob.
        plain_accounts = []
        for record in self._records:
            account_id = record["id"]
            secret = self.get_secret(account_id)
            session = self.get_session(account_id)
            plain_accounts.append(
                {
                    "id": account_id,
                    "meta": record["meta"],
                    "secret": secret,
                    "session": (
                        {"adapter_name": session.adapter_name, "blob": session.blob}
                        if session
                        else None
                    ),
                }
            )
        snapshot = json.dumps({"accounts": plain_accounts}).encode("utf-8")

        kdf = crypto.new_kdf_descriptor(prefer_argon2=True)
        backup_key = crypto.derive_key(password, kdf)
        enc = crypto.encrypt(backup_key, snapshot)
        container = {
            "version": VERSION,
            "type": "backup",
            "kdf": kdf.to_json(),
            "payload": enc,
        }
        _atomic_write_json(Path(out), container)

    def import_encrypted(
        self, src: Path, password: str, on_conflict: ConflictPolicy
    ) -> ImportReport:
        """Restore accounts from an encrypted backup (R6.2–R6.4).

        Leaves the existing vault unchanged on any failure.
        """
        self._require_unlocked()
        try:
            with Path(src).open("r", encoding="utf-8") as fh:
                container = json.load(fh)
            kdf = crypto.KdfDescriptor.from_json(container["kdf"])
            backup_key = crypto.derive_key(password, kdf)
            snapshot_bytes = crypto.decrypt(backup_key, container["payload"])
            snapshot = json.loads(snapshot_bytes.decode("utf-8"))
            accounts = snapshot["accounts"]
        except InvalidTag as exc:
            raise ImportError_("Backup password is wrong or the file is corrupt.") from exc
        except (KeyError, ValueError, json.JSONDecodeError) as exc:
            raise ImportError_("Backup file is corrupt.") from exc

        # Apply to a staged copy so a failure midway leaves the vault untouched.
        import copy

        staged = copy.deepcopy(self._records)
        report = ImportReport()
        existing_ids = {r["id"] for r in staged}

        for entry in accounts:
            account_id = entry["id"]
            meta = _meta_from_json(account_id, entry["meta"])
            session = None
            if entry.get("session"):
                session = SessionData(
                    adapter_name=entry["session"]["adapter_name"],
                    blob=entry["session"]["blob"],
                )
            if account_id in existing_ids:
                if on_conflict == ConflictPolicy.SKIP:
                    report.skipped += 1
                    continue
                if on_conflict == ConflictPolicy.REPLACE:
                    staged = [r for r in staged if r["id"] != account_id]
                    staged.append(self._build_record(meta, entry["secret"], session))
                    report.replaced += 1
                    continue
                if on_conflict == ConflictPolicy.COPY:
                    import uuid

                    new_id = str(uuid.uuid4())
                    meta.id = new_id
                    staged.append(self._build_record(meta, entry["secret"], session))
                    existing_ids.add(new_id)
                    report.copied += 1
                    continue
            else:
                staged.append(self._build_record(meta, entry["secret"], session))
                existing_ids.add(account_id)
                report.added += 1

        # Commit only after the whole import succeeds.
        self._records = staged
        self._flush()
        return report

    def _build_record(self, meta: AccountMeta, secret_b32: str, session: SessionData | None) -> dict:
        key = self._require_unlocked()
        secret_enc = crypto.encrypt(key, secret_b32.encode("utf-8"))
        session_enc = None
        if session is not None:
            payload = json.dumps(
                {"adapter_name": session.adapter_name, "blob": session.blob}
            ).encode("utf-8")
            session_enc = crypto.encrypt(key, payload)
        return {
            "id": meta.id,
            "meta": _meta_to_json(meta),
            "secret": secret_enc,
            "session": session_enc,
        }


def _atomic_write_json(path: Path, data: dict) -> None:
    """Write JSON to a temp file in the same directory then os.replace it in.

    os.replace is atomic on both POSIX and Windows when source and destination
    are on the same filesystem, so a crash leaves the previous file intact.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)
