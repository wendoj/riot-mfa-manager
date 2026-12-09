"""Confirm the derived key is zeroed on lock (R5.4, R5.5)."""

from __future__ import annotations

from core.vault import Vault


def test_key_zeroed_on_lock(tmp_path):
    vault = Vault.create(tmp_path / "v.json", "pw")
    assert vault.is_unlocked()
    # Grab a reference to the live key buffer before locking.
    key_buffer = vault._key
    assert key_buffer is not None
    assert any(b != 0 for b in key_buffer)  # has real key material

    vault.lock()
    assert not vault.is_unlocked()
    # The buffer we held a reference to was overwritten in place.
    assert all(b == 0 for b in key_buffer)


def test_relock_after_unlock(tmp_path):
    path = tmp_path / "v.json"
    Vault.create(path, "pw").lock()
    vault = Vault.open(path)
    vault.unlock("pw")
    buf = vault._key
    vault.lock()
    assert all(b == 0 for b in buf)
