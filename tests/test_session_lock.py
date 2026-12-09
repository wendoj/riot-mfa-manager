"""In-session PIN unlock tests (R5.8)."""

from __future__ import annotations

import os

import pytest

from core.session_lock import SessionPin


def test_set_and_unwrap():
    key = os.urandom(32)
    pin = SessionPin()
    assert not pin.is_set()
    pin.set_pin("1234", key)
    assert pin.is_set()
    assert pin.unwrap("1234") == key


def test_wrong_pin_rejected():
    key = os.urandom(32)
    pin = SessionPin()
    pin.set_pin("1234", key)
    with pytest.raises(ValueError):
        pin.unwrap("0000")


def test_clear_requires_master_again():
    key = os.urandom(32)
    pin = SessionPin()
    pin.set_pin("1234", key)
    pin.clear()
    assert not pin.is_set()
    with pytest.raises(ValueError):
        pin.unwrap("1234")


def test_empty_pin_rejected():
    with pytest.raises(ValueError):
        SessionPin().set_pin("", os.urandom(32))
