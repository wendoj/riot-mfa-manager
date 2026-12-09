"""In-session PIN unlock.

The encryption key is always derived from the master password. When the user
enables a PIN, the live derived key is wrapped under a PIN-derived key and held
in memory only. A correct PIN within the running session unwraps it, so the user
need not retype the master password until the app restarts, at which point the
in-memory wrapper is gone and the master password is required again.
"""

from __future__ import annotations

import os

from . import crypto


class SessionPin:
    """Holds a PIN-wrapped copy of the live vault key, in memory only."""

    def __init__(self) -> None:
        self._kdf: crypto.KdfDescriptor | None = None
        self._wrapped: dict | None = None

    def is_set(self) -> bool:
        return self._wrapped is not None

    def set_pin(self, pin: str, vault_key: bytes) -> None:
        """Wrap the current vault key under a key derived from the PIN."""
        if not pin:
            raise ValueError("PIN must not be empty.")
        self._kdf = _new_in_memory_pin_kdf()
        pin_key = crypto.derive_key(pin, self._kdf)
        self._wrapped = crypto.encrypt(pin_key, vault_key)

    def unwrap(self, pin: str) -> bytes:
        """Return the vault key if the PIN is correct; raise ValueError otherwise."""
        if self._wrapped is None or self._kdf is None:
            raise ValueError("No PIN is set in this session.")
        from cryptography.exceptions import InvalidTag

        pin_key = crypto.derive_key(pin, self._kdf)
        try:
            return crypto.decrypt(pin_key, self._wrapped)
        except InvalidTag as exc:
            raise ValueError("Incorrect PIN.") from exc

    def clear(self) -> None:
        self._kdf = None
        self._wrapped = None


def _new_in_memory_pin_kdf() -> crypto.KdfDescriptor:
    """KDF for the in-memory PIN wrapper: PBKDF2 is sufficient because the wrapper
    never reaches disk and dies on restart, and a PIN has low entropy regardless.
    """
    return crypto.KdfDescriptor(
        name="pbkdf2",
        salt=os.urandom(crypto.SALT_LEN),
        params={"iterations": 200_000, "hash": "sha256"},
    )
