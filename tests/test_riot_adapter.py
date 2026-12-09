"""RiotAdapter tests: contract, parsing, and capability gating (no network)."""

from __future__ import annotations

import pytest

from services.adapter import Capability
from services.adapters import riot
from services.adapters.riot import RiotAdapter
from services.registry import check_adapter_contract


def test_adapter_satisfies_contract():
    assert check_adapter_contract(RiotAdapter()) == []


def test_declares_capture_and_qr_not_push():
    caps = RiotAdapter().capabilities
    assert Capability.CAPTURE_SECRET in caps
    assert Capability.QR in caps
    assert Capability.PUSH not in caps


def test_params_are_riot_mobile_defaults():
    params = RiotAdapter().PARAMS
    assert params.algorithm == "SHA1"
    assert params.digits == 6
    assert params.period == 30


def test_enabled_by_default_is_registered():
    # Shipped enabled: auto-registered through the default registry.
    assert riot.ENABLED is True
    assert isinstance(riot.get_adapter(), RiotAdapter)


def test_get_adapter_returns_none_when_disabled(monkeypatch):
    monkeypatch.setattr(riot, "ENABLED", False)
    assert riot.get_adapter() is None


def test_get_adapter_when_enabled(monkeypatch):
    monkeypatch.setattr(riot, "ENABLED", True)
    adapter = riot.get_adapter()
    assert isinstance(adapter, RiotAdapter)


# --- pure helpers ---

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
    assert jar.get("wide") == "c"  # parent-domain cookie also applies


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
