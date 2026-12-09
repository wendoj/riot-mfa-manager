"""Cryptographic primitives: key derivation and AES-256-GCM.

Argon2id is preferred; PBKDF2-HMAC-SHA256 is the fallback. The KDF descriptor
is stored in the vault header so a vault keeps opening after a parameter bump.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes

KEY_LEN = 32  # AES-256
NONCE_LEN = 12  # GCM standard nonce
SALT_LEN = 16

# Argon2id defaults (interactive-to-sensitive range for a desktop app).
ARGON2_TIME_COST = 3
ARGON2_MEMORY_KIB = 64 * 1024  # 64 MiB
ARGON2_PARALLELISM = 4

# PBKDF2 fallback.
PBKDF2_ITERATIONS = 600_000

try:
    from argon2.low_level import Type as _Argon2Type, hash_secret_raw as _argon2_raw

    _ARGON2_AVAILABLE = True
except Exception:  # pragma: no cover - exercised only where argon2 is missing
    _ARGON2_AVAILABLE = False


@dataclass
class KdfDescriptor:
    """Describes how a key was derived; serialised into the vault header."""

    name: str  # "argon2id" | "pbkdf2"
    salt: bytes
    params: dict[str, Any]

    def to_json(self) -> dict[str, Any]:
        import base64

        return {
            "name": self.name,
            "salt": base64.b64encode(self.salt).decode("ascii"),
            "params": self.params,
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "KdfDescriptor":
        import base64

        return cls(
            name=data["name"],
            salt=base64.b64decode(data["salt"]),
            params=dict(data.get("params", {})),
        )


def argon2_available() -> bool:
    return _ARGON2_AVAILABLE


def new_kdf_descriptor(prefer_argon2: bool = True) -> KdfDescriptor:
    """Create a fresh KDF descriptor with a random salt."""
    salt = os.urandom(SALT_LEN)
    if prefer_argon2 and _ARGON2_AVAILABLE:
        return KdfDescriptor(
            name="argon2id",
            salt=salt,
            params={
                "time_cost": ARGON2_TIME_COST,
                "memory_cost": ARGON2_MEMORY_KIB,
                "parallelism": ARGON2_PARALLELISM,
            },
        )
    return KdfDescriptor(
        name="pbkdf2",
        salt=salt,
        params={"iterations": PBKDF2_ITERATIONS, "hash": "sha256"},
    )


def derive_key(master_password: str, kdf: KdfDescriptor) -> bytes:
    """Derive a 32-byte key from the master password per the descriptor."""
    password_bytes = master_password.encode("utf-8")
    if kdf.name == "argon2id":
        if not _ARGON2_AVAILABLE:
            raise RuntimeError(
                "This vault uses Argon2id but argon2-cffi is not installed."
            )
        return _argon2_raw(
            secret=password_bytes,
            salt=kdf.salt,
            time_cost=int(kdf.params["time_cost"]),
            memory_cost=int(kdf.params["memory_cost"]),
            parallelism=int(kdf.params["parallelism"]),
            hash_len=KEY_LEN,
            type=_Argon2Type.ID,
        )
    if kdf.name == "pbkdf2":
        kdf_impl = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=KEY_LEN,
            salt=kdf.salt,
            iterations=int(kdf.params["iterations"]),
        )
        return kdf_impl.derive(password_bytes)
    raise RuntimeError(f"Unknown KDF: {kdf.name!r}")


def encrypt(key: bytes, plaintext: bytes, associated_data: bytes | None = None) -> dict:
    """AES-256-GCM encrypt. Returns {nonce, ciphertext} (tag appended to ciphertext)."""
    import base64

    nonce = os.urandom(NONCE_LEN)
    aesgcm = AESGCM(key)
    ct = aesgcm.encrypt(nonce, plaintext, associated_data)
    return {
        "nonce": base64.b64encode(nonce).decode("ascii"),
        "ciphertext": base64.b64encode(ct).decode("ascii"),
    }


def decrypt(key: bytes, record: dict, associated_data: bytes | None = None) -> bytes:
    """AES-256-GCM decrypt. Raises cryptography.InvalidTag on tamper/wrong key."""
    import base64

    nonce = base64.b64decode(record["nonce"])
    ct = base64.b64decode(record["ciphertext"])
    aesgcm = AESGCM(key)
    return aesgcm.decrypt(nonce, ct, associated_data)


def zero_bytes(buffer: bytearray) -> None:
    """Best-effort overwrite of a mutable byte buffer."""
    for i in range(len(buffer)):
        buffer[i] = 0
