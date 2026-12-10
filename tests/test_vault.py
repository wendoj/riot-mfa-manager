"""Vault tests: round-trip, wrong key, tamper, atomic write, import policies."""

from __future__ import annotations

import json

import pytest

from core.errors import CorruptRecordError, ImportError_, UnlockError, VaultStateError
from core.models import Account, AccountMeta, SessionData
from core.vault import ConflictPolicy, Vault

KEY = bytes(range(32))
WRONG_KEY = b"\x01" * 32

SECRET = "JBSWY3DPEHPK3PXP"


def make_meta(account_id="id-1", label="Work", issuer="ACME"):
    return AccountMeta(
        id=account_id,
        label=label,
        issuer=issuer,
        algorithm="SHA1",
        digits=6,
        period=30,
        capabilities=["capture_secret"],
    )


def make_account(account_id="id-1", secret=SECRET, session=None):
    return Account(meta=make_meta(account_id), secret_b32=secret, session=session)


def test_create_and_roundtrip(tmp_path):
    path = tmp_path / "vault.json"
    vault = Vault.create(path, KEY)
    vault.put_account(make_account())
    vault.lock()
    assert not vault.is_unlocked()

    reopened = Vault.open(path)
    assert not reopened.is_unlocked()
    metas = reopened.list_accounts()
    assert len(metas) == 1 and metas[0].label == "Work"

    reopened.unlock(KEY)
    assert reopened.get_secret("id-1") == SECRET


def test_wrong_key_raises_unlock_error(tmp_path):
    path = tmp_path / "vault.json"
    Vault.create(path, KEY).lock()
    vault = Vault.open(path)
    with pytest.raises(UnlockError):
        vault.unlock(WRONG_KEY)
    # The message must not leak whether any record exists.
    try:
        vault.unlock(WRONG_KEY)
    except UnlockError as exc:
        assert "record" not in str(exc).lower()
        assert SECRET not in str(exc)


def test_tampered_record_raises_corrupt(tmp_path):
    path = tmp_path / "vault.json"
    vault = Vault.create(path, KEY)
    vault.put_account(make_account())
    vault.lock()

    # Flip a byte in the stored ciphertext on disk.
    raw = json.loads(path.read_text())
    ct = raw["records"][0]["secret"]["ciphertext"]
    flipped = ("A" if ct[0] != "A" else "B") + ct[1:]
    raw["records"][0]["secret"]["ciphertext"] = flipped
    path.write_text(json.dumps(raw))

    vault2 = Vault.open(path)
    vault2.unlock(KEY)
    with pytest.raises(CorruptRecordError):
        vault2.get_secret("id-1")


def test_locked_access_denied(tmp_path):
    path = tmp_path / "vault.json"
    vault = Vault.create(path, KEY)
    vault.put_account(make_account())
    vault.lock()
    reopened = Vault.open(path)
    with pytest.raises(VaultStateError):
        reopened.get_secret("id-1")


def test_update_meta_keeps_secret(tmp_path):
    path = tmp_path / "vault.json"
    vault = Vault.create(path, KEY)
    vault.put_account(make_account())
    vault.update_meta("id-1", "New Label", "NewIssuer")
    assert vault.get_secret("id-1") == SECRET
    metas = {m.id: m for m in vault.list_accounts()}
    assert metas["id-1"].label == "New Label"
    assert metas["id-1"].issuer == "NewIssuer"


def test_delete_removes_record(tmp_path):
    path = tmp_path / "vault.json"
    vault = Vault.create(path, KEY)
    vault.put_account(make_account())
    vault.delete_account("id-1")
    assert vault.list_accounts() == []


def test_session_roundtrip(tmp_path):
    path = tmp_path / "vault.json"
    vault = Vault.create(path, KEY)
    session = SessionData(adapter_name="riot", blob={"cookie": "abc"})
    vault.put_account(make_account(session=session))
    vault.lock()
    reopened = Vault.open(path)
    reopened.unlock(KEY)
    restored = reopened.get_session("id-1")
    assert restored is not None
    assert restored.adapter_name == "riot"
    assert restored.blob == {"cookie": "abc"}


def test_atomic_write_survives_crash_between_tmp_and_replace(tmp_path, monkeypatch):
    """A kill between the temp write and os.replace leaves the prior vault intact."""
    path = tmp_path / "vault.json"
    vault = Vault.create(path, KEY)
    vault.put_account(make_account(account_id="orig"))
    original_bytes = path.read_bytes()

    # Simulate a crash: os.replace raises after the temp file was written.
    import os as os_mod

    real_replace = os_mod.replace

    def boom(src, dst):
        raise KeyboardInterrupt("simulated crash before replace")

    monkeypatch.setattr(os_mod, "replace", boom)
    with pytest.raises(KeyboardInterrupt):
        vault.put_account(make_account(account_id="second"))
    monkeypatch.setattr(os_mod, "replace", real_replace)

    assert path.read_bytes() == original_bytes
    reopened = Vault.open(path)
    reopened.unlock(KEY)
    ids = {m.id for m in reopened.list_accounts()}
    assert ids == {"orig"}


def test_export_import_roundtrip(tmp_path):
    src_vault = tmp_path / "vault.json"
    vault = Vault.create(src_vault, KEY)
    vault.put_account(make_account(account_id="a", secret=SECRET))
    backup = tmp_path / "backup.enc"
    vault.export_encrypted(backup, "backup-pw")

    dst_vault = tmp_path / "vault2.json"
    dst = Vault.create(dst_vault, KEY)
    report = dst.import_encrypted(backup, "backup-pw", ConflictPolicy.SKIP)
    assert report.added == 1
    assert dst.get_secret("a") == SECRET


def test_import_wrong_password_leaves_vault_unchanged(tmp_path):
    src_vault = tmp_path / "vault.json"
    vault = Vault.create(src_vault, KEY)
    vault.put_account(make_account(account_id="a"))
    backup = tmp_path / "backup.enc"
    vault.export_encrypted(backup, "backup-pw")

    dst = Vault.create(tmp_path / "vault2.json", KEY)
    dst.put_account(make_account(account_id="existing"))
    with pytest.raises(ImportError_):
        dst.import_encrypted(backup, "WRONG", ConflictPolicy.SKIP)
    ids = {m.id for m in dst.list_accounts()}
    assert ids == {"existing"}


def test_import_conflict_skip(tmp_path):
    backup = _make_backup(tmp_path, "a")
    dst = Vault.create(tmp_path / "v.json", KEY)
    dst.put_account(make_account(account_id="a", secret="GEZDGNBVGY3TQOJQ"))
    report = dst.import_encrypted(backup, "bpw", ConflictPolicy.SKIP)
    assert report.skipped == 1
    assert dst.get_secret("a") == "GEZDGNBVGY3TQOJQ"


def test_import_conflict_replace(tmp_path):
    backup = _make_backup(tmp_path, "a", secret=SECRET)
    dst = Vault.create(tmp_path / "v.json", KEY)
    dst.put_account(make_account(account_id="a", secret="GEZDGNBVGY3TQOJQ"))
    report = dst.import_encrypted(backup, "bpw", ConflictPolicy.REPLACE)
    assert report.replaced == 1
    assert dst.get_secret("a") == SECRET


def test_import_conflict_copy(tmp_path):
    backup = _make_backup(tmp_path, "a", secret=SECRET)
    dst = Vault.create(tmp_path / "v.json", KEY)
    dst.put_account(make_account(account_id="a", secret="GEZDGNBVGY3TQOJQ"))
    report = dst.import_encrypted(backup, "bpw", ConflictPolicy.COPY)
    assert report.copied == 1
    assert len(dst.list_accounts()) == 2


def _make_backup(tmp_path, account_id, secret=SECRET):
    v = Vault.create(tmp_path / f"src-{account_id}.json", KEY)
    v.put_account(make_account(account_id=account_id, secret=secret))
    backup = tmp_path / f"backup-{account_id}.enc"
    v.export_encrypted(backup, "bpw")
    return backup


def test_cached_rank_survives_reopen_and_writes_only_on_change(tmp_path, monkeypatch):
    path = tmp_path / "vault.json"
    vault = Vault.create(path, KEY)
    vault.put_account(make_account())
    assert vault.cached_rank("id-1") is None

    assert vault.set_cached_rank("id-1", 12, "Gold 1 · 20 RR") is True
    flushes = []
    monkeypatch.setattr(vault, "_flush", lambda: flushes.append(1))
    assert vault.set_cached_rank("id-1", 12, "Gold 1 · 20 RR") is False
    assert flushes == []

    reopened = Vault.open(path)
    assert reopened.cached_rank("id-1") == (12, "Gold 1 · 20 RR")
    assert reopened.set_cached_rank("missing", 3, "Iron 1") is False
