"""RiotAdapter tests: contract, parsing, and capability gating (no network)."""

from __future__ import annotations

import pytest

from services.adapter import Capability
from services.adapters import riot
from services.adapters.riot import RiotAdapter
from services.registry import check_adapter_contract


def test_adapter_satisfies_contract():
    assert check_adapter_contract(RiotAdapter()) == []


def test_declares_capture_and_qr():
    caps = RiotAdapter().capabilities
    assert Capability.CAPTURE_SECRET in caps
    assert Capability.QR in caps


def test_params_are_riot_mobile_defaults():
    params = RiotAdapter().PARAMS
    assert params.algorithm == "SHA256"
    assert params.digits == 6
    assert params.period == 30


def test_enabled_by_default_is_registered():
    assert riot.ENABLED is True
    assert isinstance(riot.get_adapter(), RiotAdapter)


def test_get_adapter_returns_none_when_disabled(monkeypatch):
    monkeypatch.setattr(riot, "ENABLED", False)
    assert riot.get_adapter() is None


def test_get_adapter_when_enabled(monkeypatch):
    monkeypatch.setattr(riot, "ENABLED", True)
    adapter = riot.get_adapter()
    assert isinstance(adapter, RiotAdapter)


def test_email_mfa_enabled_variants():
    assert riot._email_mfa_enabled({"factors": [{"factor": "email", "status": "enabled"}]})
    assert not riot._email_mfa_enabled({"factors": [{"factor": "email", "status": "disabled"}]})
    assert not riot._email_mfa_enabled({"factors": []})
    assert riot._email_mfa_enabled([{"factor": "email", "status": "enabled"}])


def test_jar_for_host_filters_and_prefers_specific_domain():
    cookies = [
        {"name": "ssid", "value": "a", "domain": "auth.riotgames.com"},
        {"name": "other", "value": "b", "domain": "example.com"},
        {"name": "wide", "value": "c", "domain": ".riotgames.com"},
    ]
    jar = riot._jar_for_host(cookies, "auth.riotgames.com")
    assert jar["ssid"] == "a"
    assert "other" not in jar
    assert jar.get("wide") == "c"


@pytest.mark.parametrize(
    "payload, expected",
    [
        ("suuid-123:euw1", ("suuid-123", "euw1")),
        ("https://x/?suuid=abc&cluster=na1", ("abc", "na1")),
        ("garbage", (None, None)),
        ("", (None, None)),
    ],
)
def test_parse_qr_login(payload, expected):
    assert riot._parse_qr_login(payload) == expected


@pytest.mark.parametrize(
    "payload, expected",
    [
        ({"secret": "ABC"}, "ABC"),
        ({"totpSecret": "ABC"}, "ABC"),
        ({"data": {"secret": "ABC"}}, "ABC"),
        ({"uri": "otpauth://totp/Riot:me?secret=ABC&issuer=Riot"}, "ABC"),
        ({"status": "ok"}, None),
        (None, None),
    ],
)
def test_extract_secret(payload, expected):
    assert riot._extract_secret(payload) == expected


class _Resp:
    def __init__(self, status, body):
        self.status_code = status
        self._body = body

    def json(self):
        if self._body is None:
            raise ValueError
        return self._body


def test_failure_message_reports_status_and_error_code():
    msg = riot._enable_failure_message(_Resp(400, {"errorCode": "invalid_request", "secret": "JBSWY3DPEHPK3PXP"}))
    assert "HTTP 400" in msg and "invalid_request" in msg
    assert "JBSWY3DPEHPK3PXP" not in msg


def test_failure_message_hints_already_enabled_only_when_riot_says_so():
    assert "still on" in riot._enable_failure_message(_Resp(409, None))
    assert "still on" not in riot._enable_failure_message(_Resp(400, {"error": "bad_body"}))


def test_shape_lists_keys_not_values():
    assert riot._shape({"status": "hidden-value"}) == "fields: status"


class _Request:
    def __init__(self, url, headers):
        self.url = url
        self.headers = headers


def test_record_csrf_only_from_account_api():
    tokens = []
    riot._record_csrf(_Request("https://account.riotgames.com/api/x", {"csrf-token": "t1"}), tokens)
    riot._record_csrf(_Request("https://account.riotgames.com/api/y", {"csrf-token": "t1"}), tokens)
    riot._record_csrf(_Request("https://other.example/api", {"csrf-token": "t2"}), tokens)
    riot._record_csrf(_Request("https://account.riotgames.com/", {}), tokens)
    assert tokens == ["t1"]


def test_unique_keeps_order_and_drops_empty():
    assert riot._unique(["a", None, "b", "a", ""]) == ["a", "b"]


def test_csrf_rejection_detection():
    assert riot._is_csrf_rejection(_Resp(403, {"errorCode": "invalid_csrf_token"}))
    assert not riot._is_csrf_rejection(_Resp(403, {"errorCode": "forbidden"}))
    assert not riot._is_csrf_rejection(_Resp(400, {"errorCode": "invalid_csrf_token"}))


def test_browser_headers_drop_user_agent():
    headers = riot._browser_api_headers("tok")
    assert headers["csrf-token"] == "tok"
    assert "user-agent" not in headers


def test_verify_accepted_reads_verified_flag():
    assert riot._verify_accepted(_Resp(200, {"type": "riotmobile", "verified": True}))
    assert not riot._verify_accepted(_Resp(200, {"verified": False}))
    assert riot._verify_accepted(_Resp(204, None))  # 2xx, no body


def test_verify_failure_message_hides_secret_and_reports_status():
    msg = riot._verify_failure_message(
        _Resp(400, {"errorCode": "invalid_otp", "secret": "JBSWY3DPEHPK3PXP"})
    )
    assert "HTTP 400" in msg and "invalid_otp" in msg
    assert "JBSWY3DPEHPK3PXP" not in msg
    assert "didn't accept" in riot._verify_failure_message(None)


def test_factor_enabled_reads_riot_mobile_status():
    factors = [
        {"factor": "email", "status": "enabled"},
        {"factor": "riotmobile", "status": "enabled", "device": "Pixel"},
    ]
    assert riot._factor_enabled(factors, "riotmobile")
    assert not riot._factor_enabled([{"factor": "riotmobile", "status": "disabled"}], "riotmobile")
    assert not riot._factor_enabled([], "riotmobile")


def test_disable_failure_message_explains_without_leaking():
    msg = riot._disable_failure_message(_Resp(403, {"errorCode": "reauth_required", "secret": "X"}))
    assert "fresh sign-in" in msg and "reauth_required" in msg and "secret" not in msg
    assert "didn't answer" in riot._disable_failure_message(None)


def test_enable_failure_mentions_email_only_when_it_is_off():
    resp = _Resp(400, {"errorCode": "invalid_state"})
    assert "email 2FA" in riot._enable_failure_message(resp, email_on=False)
    assert "email 2FA" not in riot._enable_failure_message(resp, email_on=True)


def test_sso_browser_cookies_keeps_only_sso_names():
    cookies = riot._sso_browser_cookies({"ssid": "a", "clid": "b", "other": "x", "sub": ""})
    assert {c["name"] for c in cookies} == {"ssid", "clid"}
    assert all(c["domain"] == riot.AUTH_HOST and c["secure"] for c in cookies)


def test_turn_off_failure_message_hides_body():
    msg = riot._turn_off_failure_message(_Resp(403, {"errorCode": "reauth", "secret": "S"}))
    assert "fresh sign-in" in msg and "secret" not in msg
