"""AccountManager tests with a fake AdapterRunner (headless)."""

from __future__ import annotations

import pytest

from core.account_manager import AccountManager
from core.adapter_runner import RunnerResult
from core.errors import CaptureError, InvalidSecretError
from core.models import SessionData
from core.totp import TotpParams
from core.vault import Vault

SECRET = "JBSWY3DPEHPK3PXP"


@pytest.fixture
def manager(tmp_path):
    vault = Vault.create(tmp_path / "vault.json", "pw")
    return AccountManager(vault)


class FakeRunner:
    def __init__(self, result=None, error=None):
        self._result = result
        self._error = error

    def run_capture(self, adapter_name, progress):
        progress("starting")
        if self._error is not None:
            raise self._error
        return self._result

    def available_adapters(self):
        return ["generic", "example"]


def test_add_manual_and_list(manager):
    account_id = manager.add_manual("Work", "ACME", SECRET)
    accounts = manager.accounts()
    assert len(accounts) == 1
    view = accounts[0]
    assert view.meta.id == account_id
    assert view.meta.label == "Work"
    assert len(view.code) == 6
    assert 0 < view.seconds_remaining <= 30


def test_add_manual_rejects_empty_label(manager):
    with pytest.raises(ValueError):
        manager.add_manual("", "ACME", SECRET)


def test_add_manual_rejects_bad_secret(manager):
    with pytest.raises(InvalidSecretError):
        manager.add_manual("Work", "ACME", "not-base32!!")


def test_duplicate_label_issuer_distinct_ids(manager):
    id1 = manager.add_manual("Same", "Same", SECRET)
    id2 = manager.add_manual("Same", "Same", SECRET)
    assert id1 != id2
    assert len(manager.accounts()) == 2


def test_add_from_otpauth(manager):
    uri = "otpauth://totp/GitHub:alice?secret=" + SECRET + "&issuer=GitHub&digits=8"
    account_id = manager.add_from_otpauth(uri)
    meta = {m.meta.id: m.meta for m in manager.accounts()}[account_id]
    assert meta.issuer == "GitHub"
    assert meta.digits == 8


def test_search(manager):
    manager.add_manual("GitHub work", "GitHub", SECRET)
    manager.add_manual("Email", "Fastmail", SECRET)
    assert len(manager.search("github")) == 1
    assert len(manager.search("mail")) == 1
    assert len(manager.search("")) == 2


def test_edit_meta_keeps_secret(manager):
    account_id = manager.add_manual("Old", "ACME", SECRET)
    before = manager.current_code(account_id).code
    manager.edit_meta(account_id, "New", "NewIssuer")
    after = manager.current_code(account_id).code
    assert before == after  # secret unchanged
    meta = {m.meta.id: m.meta for m in manager.accounts()}[account_id]
    assert meta.label == "New" and meta.issuer == "NewIssuer"


def test_delete(manager):
    account_id = manager.add_manual("Work", "ACME", SECRET)
    manager.delete(account_id)
    assert manager.accounts() == []


def test_web_login_capture_success(tmp_path):
    vault = Vault.create(tmp_path / "vault.json", "pw")
    result = RunnerResult(
        secret_b32=SECRET,
        params=TotpParams("SHA256", 8, 30),
        session=SessionData(adapter_name="generic", blob={"token": "t"}),
        issuer="Generic",
    )
    mgr = AccountManager(vault, FakeRunner(result=result))
    account_id = mgr.add_via_web_login("generic")
    meta = {m.meta.id: m.meta for m in mgr.accounts()}[account_id]
    assert meta.issuer == "Generic"
    assert "capture_secret" in meta.capabilities
    # Session was stored.
    assert vault.get_session(account_id).blob == {"token": "t"}


def test_web_login_capture_failure_stores_nothing(tmp_path):
    vault = Vault.create(tmp_path / "vault.json", "pw")
    mgr = AccountManager(vault, FakeRunner(error=CaptureError("login failed")))
    with pytest.raises(CaptureError):
        mgr.add_via_web_login("generic")
    assert mgr.accounts() == []


def test_web_login_without_session_stores_none(tmp_path):
    vault = Vault.create(tmp_path / "vault.json", "pw")
    result = RunnerResult(secret_b32=SECRET, params=TotpParams(), session=None)
    mgr = AccountManager(vault, FakeRunner(result=result))
    account_id = mgr.add_via_web_login("generic")
    assert vault.get_session(account_id) is None


def test_available_adapters(tmp_path):
    vault = Vault.create(tmp_path / "vault.json", "pw")
    mgr = AccountManager(vault, FakeRunner(result=None))
    assert mgr.available_adapters() == ["generic", "example"]
