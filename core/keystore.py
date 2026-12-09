"""Keeps the vault key in the OS credential store via `keyring`.

macOS uses the Keychain and Windows uses Credential Manager, so the app opens
without a password while the vault file stays encrypted at rest.
"""

from __future__ import annotations

import base64
import sys

from .errors import CoreError

SERVICE = "Riot MFA Manager"
ACCOUNT = "vault-key"


class KeystoreUnavailable(CoreError):
    """No usable OS credential store (or the `keyring` package is missing)."""


def store_name() -> str:
    if sys.platform == "darwin":
        return "Keychain"
    if sys.platform.startswith("win"):
        return "Windows Credential Manager"
    return "system keyring"


class Keystore:
    def __init__(self, service: str = SERVICE, account: str = ACCOUNT) -> None:
        self._service = service
        self._account = account

    @staticmethod
    def _keyring():
        try:
            import keyring
        except Exception as exc:
            raise KeystoreUnavailable(
                "The 'keyring' package is missing. Run: pip install keyring"
            ) from exc
        return keyring

    def load(self) -> bytes | None:
        keyring = self._keyring()
        try:
            value = keyring.get_password(self._service, self._account)
        except Exception as exc:
            raise KeystoreUnavailable(f"Couldn't read from the {store_name()}.") from exc
        return base64.b64decode(value) if value else None

    def save(self, key: bytes) -> None:
        keyring = self._keyring()
        try:
            keyring.set_password(
                self._service, self._account, base64.b64encode(key).decode("ascii")
            )
        except Exception as exc:
            raise KeystoreUnavailable(f"Couldn't save to the {store_name()}.") from exc
