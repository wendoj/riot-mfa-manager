"""Core error types shared across the vault, TOTP engine, and account manager.

None of these messages ever carry a secret, master password, derived key, or
session blob.
"""

from __future__ import annotations


class CoreError(Exception):
    """Base class for all core-layer errors."""


class InvalidSecretError(CoreError):
    """The supplied secret or otpauth:// URI is not valid."""


class UnlockError(CoreError):
    """The vault could not be unlocked (wrong master password or no key).

    The message never reveals whether any record exists.
    """


class CorruptRecordError(CoreError):
    """A record's authentication tag did not verify; treat as corrupt/tampered."""


class VaultStateError(CoreError):
    """An operation was attempted in the wrong vault state (e.g. locked)."""


class ImportError_(CoreError):
    """A backup could not be imported (corrupt file or wrong password)."""


class CaptureError(CoreError):
    """A web-login capture failed; the reason is user-actionable."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class SessionExpiredError(CoreError):
    """The stored sign-in session is gone or expired; the user must re-add."""
