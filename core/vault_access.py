"""Open the vault with the key from the OS credential store.

The first run creates a vault under a random key and saves the key to the
store. Later runs read the key back, so no password is ever asked for.
"""

from __future__ import annotations

import os
from pathlib import Path

from . import crypto
from .errors import UnlockError
from .keystore import Keystore, store_name
from .vault import Vault


def open_vault(path: Path, keystore: Keystore) -> Vault:
    """Return an unlocked vault, creating it on first run.

    Raises UnlockError if a vault exists but the store has no key that opens it.
    """
    path = Path(path)
    if not path.exists():
        key = os.urandom(crypto.KEY_LEN)
        vault = Vault.create(path, key)
        keystore.save(key)
        return vault

    vault = Vault.open(path)
    key = keystore.load()
    if key is None:
        raise UnlockError(
            f"The key for {path} is missing from the {store_name()}. "
            "Move vault.json aside to start a new, empty vault."
        )
    try:
        vault.unlock(key)
    except UnlockError as exc:
        raise UnlockError(
            f"The key in the {store_name()} does not open {path}. "
            "Move vault.json aside to start a new, empty vault."
        ) from exc
    return vault
