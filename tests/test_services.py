"""Service-layer tests: registry, adapter contracts, runner failure mapping."""

from __future__ import annotations

import pytest

from core.errors import CaptureError, SessionExpiredError
from core.models import SessionData
from services.adapter import Capability
from services.adapters.riot import RiotAdapter
from services.optional_ops import ReAuthRequired
from services.registry import (
    AdapterRegistry,
    build_default_registry,
    check_adapter_contract,
)
from services.runner import BrowserAdapterRunner


def test_discover_finds_only_riot():
    assert build_default_registry().names() == ["riot"]


def test_all_registered_adapters_satisfy_contract():
    registry = build_default_registry()
    for adapter in registry.all():
        problems = check_adapter_contract(adapter)
        assert problems == [], f"{adapter.name}: {problems}"


def test_contract_flags_missing_methods():
    class Broken:
        name = "broken"
        capabilities = {Capability.QR}

    problems = check_adapter_contract(Broken())
    assert any("qr_sign_in" in p for p in problems)


def test_runner_unknown_adapter_raises_capture_error():
    runner = BrowserAdapterRunner(build_default_registry())
    with pytest.raises(CaptureError):
        runner.run_capture("does-not-exist", lambda _m: None)


def test_runner_available_adapters():
    runner = BrowserAdapterRunner(build_default_registry())
    assert runner.available_adapters() == ["riot"]


def test_runner_missing_browser_runtime_maps_to_capture_error(monkeypatch):
    """If the browser runtime is absent, the runner reports a CaptureError."""
    registry = AdapterRegistry()
    registry.register(RiotAdapter())
    runner = BrowserAdapterRunner(registry)
    from services import browser as browser_mod

    def fake_start(self):
        raise browser_mod.BrowserRuntimeMissing("runtime missing")

    monkeypatch.setattr(browser_mod.BrowserController, "start", fake_start)
    with pytest.raises(CaptureError) as exc:
        runner.run_capture("riot", lambda _m: None)
    assert "runtime" in str(exc.value).lower()


class _QrAdapter:
    name = "riot"
    capabilities = {Capability.CAPTURE_SECRET, Capability.QR}

    def __init__(self, error=None):
        self._error = error

    def login_and_capture_secret(self, ctx):  # pragma: no cover
        raise NotImplementedError

    def qr_sign_in(self, session, payload):
        if self._error is not None:
            raise self._error
        session.blob["rotated"] = True


def _runner(error=None):
    registry = AdapterRegistry()
    registry.register(_QrAdapter(error))
    return BrowserAdapterRunner(registry)


def test_runner_qr_returns_updated_session():
    session = SessionData(adapter_name="riot", blob={})
    assert _runner().qr_sign_in(session, "a:b").blob == {"rotated": True}


@pytest.mark.parametrize(
    "error, expected",
    [
        (ReAuthRequired("gone"), SessionExpiredError),
        (CaptureError("bad code"), CaptureError),
        (ConnectionError("offline"), CaptureError),
    ],
)
def test_runner_qr_maps_errors(error, expected):
    with pytest.raises(expected):
        _runner(error).qr_sign_in(SessionData("riot", {}), "a:b")
