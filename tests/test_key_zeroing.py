"""Confirm the vault key is zeroed on lock."""

from __future__ import annotations

from core.vault import Vault

KEY = bytes(range(32))


def test_key_zeroed_on_lock(tmp_path):
    vault = Vault.create(tmp_path / "v.json", KEY)
    assert vault.is_unlocked()
    key_buffer = vault._key
    assert key_buffer is not None
    assert any(b != 0 for b in key_buffer)

    vault.lock()
    assert not vault.is_unlocked()
    assert all(b == 0 for b in key_buffer)


def test_relock_after_unlock(tmp_path):
    path = tmp_path / "v.json"
    Vault.create(path, KEY).lock()
    vault = Vault.open(path)
    vault.unlock(KEY)
    buf = vault._key
    vault.lock()
    assert all(b == 0 for b in buf)
