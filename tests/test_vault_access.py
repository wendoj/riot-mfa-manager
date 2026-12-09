"""Opening the vault through the OS credential store (headless, fake store)."""

from __future__ import annotations

import sys
import types

import pytest

from core.errors import UnlockError
from core.keystore import Keystore, KeystoreUnavailable
from core.vault import Vault
from core.vault_access import open_vault

SECRET = "JBSWY3DPEHPK3PXP"


class FakeStore:
    def __init__(self, key=None):
        self.key = key

    def load(self):
        return self.key

    def save(self, key):
        self.key = bytes(key)


def test_first_run_creates_vault_and_saves_key(tmp_path):
    store = FakeStore()
    vault = open_vault(tmp_path / "v.json", store)
    assert vault.is_unlocked()
    assert store.key and len(store.key) == 32


def test_reopen_uses_stored_key_without_prompt(tmp_path):
    store = FakeStore()
    path = tmp_path / "v.json"
    from core.account_manager import AccountManager

    AccountManager(open_vault(path, store)).add_manual("Main", "Riot Games", SECRET)
    reopened = open_vault(path, store)
    assert [m.label for m in reopened.list_accounts()] == ["Main"]
    assert reopened.get_secret(reopened.list_accounts()[0].id) == SECRET


def test_missing_key_raises(tmp_path):
    path = tmp_path / "v.json"
    Vault.create(path, b"\x02" * 32).lock()
    with pytest.raises(UnlockError):
        open_vault(path, FakeStore())


def test_wrong_stored_key_raises(tmp_path):
    path = tmp_path / "v.json"
    Vault.create(path, b"\x02" * 32).lock()
    with pytest.raises(UnlockError):
        open_vault(path, FakeStore(key=b"\x00" * 32))


def test_keystore_round_trip_via_keyring(monkeypatch):
    saved = {}
    fake = types.SimpleNamespace(
        get_password=lambda s, a: saved.get((s, a)),
        set_password=lambda s, a, v: saved.__setitem__((s, a), v),
    )
    monkeypatch.setitem(sys.modules, "keyring", fake)
    store = Keystore()
    assert store.load() is None
    store.save(b"\x01\x02")
    assert store.load() == b"\x01\x02"


def test_keystore_missing_package(monkeypatch):
    monkeypatch.setitem(sys.modules, "keyring", None)
    with pytest.raises(KeystoreUnavailable):
        Keystore().load()
