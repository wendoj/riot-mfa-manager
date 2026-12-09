"""AccountManager tests with a fake AdapterRunner (headless)."""

from __future__ import annotations

import pytest

from core.account_manager import AccountManager
from core.adapter_runner import RunnerResult
from core.errors import CaptureError, InvalidSecretError, SessionExpiredError
from core.models import SessionData
from core.totp import TotpParams
from core.vault import Vault

KEY = bytes(range(32))

SECRET = "JBSWY3DPEHPK3PXP"


@pytest.fixture
def manager(tmp_path):
    vault = Vault.create(tmp_path / "vault.json", KEY)
    return AccountManager(vault)


class FakeRunner:
    def __init__(self, result=None, error=None):
        self._result = result
        self._error = error
        self.qr_payload = None

    def run_capture(self, adapter_name, progress):
        progress("starting")
        if self._error is not None:
            raise self._error
        return self._result

    def available_adapters(self):
        return ["riot"]

    def qr_sign_in(self, session, payload):
        self.qr_payload = payload
        return SessionData(adapter_name=session.adapter_name, blob={"token": "rotated"})

    def turn_off_mfa(self, session, progress):
        self.turned_off_with = session
        if self._error is not None:
            raise self._error
        return True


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
    assert before == after
    meta = {m.meta.id: m.meta for m in manager.accounts()}[account_id]
    assert meta.label == "New" and meta.issuer == "NewIssuer"


def test_delete(manager):
    account_id = manager.add_manual("Work", "ACME", SECRET)
    manager.delete(account_id)
    assert manager.accounts() == []


def test_web_login_capture_success(tmp_path):
    vault = Vault.create(tmp_path / "vault.json", KEY)
    result = RunnerResult(
        secret_b32=SECRET,
        params=TotpParams("SHA256", 8, 30),
        session=SessionData(adapter_name="riot", blob={"token": "t"}),
        issuer="Riot Games",
    )
    mgr = AccountManager(vault, FakeRunner(result=result))
    account_id = mgr.add_via_web_login()
    meta = {m.meta.id: m.meta for m in mgr.accounts()}[account_id]
    assert meta.issuer == "Riot Games"
    assert meta.label == "Riot account"
    assert "capture_secret" in meta.capabilities
    assert vault.get_session(account_id).blob == {"token": "t"}


def test_web_login_capture_failure_stores_nothing(tmp_path):
    vault = Vault.create(tmp_path / "vault.json", KEY)
    mgr = AccountManager(vault, FakeRunner(error=CaptureError("login failed")))
    with pytest.raises(CaptureError):
        mgr.add_via_web_login()
    assert mgr.accounts() == []


def test_web_login_without_session_stores_none(tmp_path):
    vault = Vault.create(tmp_path / "vault.json", KEY)
    result = RunnerResult(secret_b32=SECRET, params=TotpParams(), session=None)
    mgr = AccountManager(vault, FakeRunner(result=result))
    account_id = mgr.add_via_web_login()
    assert vault.get_session(account_id) is None


def test_available_adapters(tmp_path):
    vault = Vault.create(tmp_path / "vault.json", KEY)
    mgr = AccountManager(vault, FakeRunner(result=None))
    assert mgr.available_adapters() == ["riot"]


def _riot_manager(tmp_path, session=True):
    vault = Vault.create(tmp_path / "vault.json", KEY)
    result = RunnerResult(
        secret_b32=SECRET,
        params=TotpParams(),
        session=SessionData(adapter_name="riot", blob={"token": "t"}) if session else None,
        issuer="Riot Games",
    )
    runner = FakeRunner(result=result)
    return AccountManager(vault, runner), vault, runner


def test_web_login_uses_given_label(tmp_path):
    mgr, _, _ = _riot_manager(tmp_path)
    account_id = mgr.add_via_web_login(label="  Main  ")
    meta = {m.meta.id: m.meta for m in mgr.accounts()}[account_id]
    assert meta.label == "Main"


def test_rename_keeps_issuer_and_rejects_empty(tmp_path):
    mgr, _, _ = _riot_manager(tmp_path)
    account_id = mgr.add_via_web_login()
    mgr.rename(account_id, "Smurf")
    meta = {m.meta.id: m.meta for m in mgr.accounts()}[account_id]
    assert (meta.label, meta.issuer) == ("Smurf", "Riot Games")
    with pytest.raises(ValueError):
        mgr.rename(account_id, "  ")


def test_approve_qr_persists_rotated_session(tmp_path):
    mgr, vault, runner = _riot_manager(tmp_path)
    account_id = mgr.add_via_web_login()
    code_before = mgr.current_code(account_id).code
    assert mgr.supports_qr(account_id)
    mgr.approve_qr(account_id, "suuid:euw1")
    assert runner.qr_payload == "suuid:euw1"
    assert vault.get_session(account_id).blob == {"token": "rotated"}
    assert mgr.current_code(account_id).code == code_before


def test_approve_qr_without_session_raises(tmp_path):
    mgr, _, _ = _riot_manager(tmp_path, session=False)
    account_id = mgr.add_via_web_login()
    assert not mgr.supports_qr(account_id)
    with pytest.raises(SessionExpiredError):
        mgr.approve_qr(account_id, "suuid:euw1")


def test_export_import_accounts_between_computers(tmp_path):
    from core.vault import Vault

    src = AccountManager(Vault.create(tmp_path / "a.json", bytes(range(32))))
    src.add_manual("Main", "Riot Games", "JBSWY3DPEHPK3PXP")
    out = tmp_path / "accounts.rmfa"
    assert src.export_accounts(out, "long-password") == 1

    dst = AccountManager(Vault.create(tmp_path / "b.json", bytes(range(1, 33))))
    report = dst.import_accounts(out, "long-password")
    assert report.added == 1
    assert dst.accounts()[0].code == src.accounts()[0].code

    again = dst.import_accounts(out, "long-password")
    assert again.skipped == 1 and len(dst.accounts()) == 1


def test_export_rejects_short_password(tmp_path):
    from core.vault import Vault

    mgr = AccountManager(Vault.create(tmp_path / "a.json", bytes(range(32))))
    with pytest.raises(ValueError):
        mgr.export_accounts(tmp_path / "x.rmfa", "short")
    assert not (tmp_path / "x.rmfa").exists()


def test_import_rejects_non_export_file(tmp_path):
    from core.errors import ImportError_
    from core.vault import Vault

    junk = tmp_path / "junk.rmfa"
    junk.write_text("[1, 2, 3]")
    mgr = AccountManager(Vault.create(tmp_path / "a.json", bytes(range(32))))
    with pytest.raises(ImportError_):
        mgr.import_accounts(junk, "whatever-pw")


def test_turn_off_mfa_passes_the_stored_session_and_keeps_the_account(tmp_path):
    vault = Vault.create(tmp_path / "vault.json", KEY)
    runner = FakeRunner()
    mgr = AccountManager(vault, runner)
    account_id = mgr.add_manual("Main", "Riot Games", SECRET)
    assert mgr.can_turn_off_mfa()
    assert mgr.turn_off_mfa(account_id) is True
    assert runner.turned_off_with is None  # manual account: the user signs in
    assert len(mgr.accounts()) == 1


def test_turn_off_mfa_failure_leaves_the_account(tmp_path):
    from core.errors import CaptureError

    vault = Vault.create(tmp_path / "vault.json", KEY)
    mgr = AccountManager(vault, FakeRunner(error=CaptureError("Riot refused")))
    account_id = mgr.add_manual("Main", "Riot Games", SECRET)
    with pytest.raises(CaptureError):
        mgr.turn_off_mfa(account_id)
    assert len(mgr.accounts()) == 1


def test_cannot_turn_off_mfa_without_a_runner(manager):
    assert not manager.can_turn_off_mfa()
