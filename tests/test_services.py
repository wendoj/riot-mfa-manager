"""Service-layer tests: registry, adapter contracts, runner failure mapping."""

from __future__ import annotations

import pytest

from core.errors import CaptureError
from services.adapter import Capability, CaptureResult
from services.adapters.generic_totp import GenericTotpAdapter
from services.registry import (
    AdapterRegistry,
    build_default_registry,
    check_adapter_contract,
)
from services.runner import BrowserAdapterRunner


def test_discover_finds_reference_adapters():
    registry = build_default_registry()
    names = registry.names()
    assert "generic" in names
    assert "example" in names


def test_all_registered_adapters_satisfy_contract():
    registry = build_default_registry()
    for adapter in registry.all():
        problems = check_adapter_contract(adapter)
        assert problems == [], f"{adapter.name}: {problems}"


def test_contract_flags_missing_methods():
    class Broken:
        name = "broken"
        capabilities = {Capability.PUSH}  # declares push but has no push methods

    problems = check_adapter_contract(Broken())
    assert any("register_push" in p for p in problems)


def test_with_capability():
    registry = build_default_registry()
    capture = registry.with_capability(Capability.CAPTURE_SECRET)
    assert any(a.name == "generic" for a in capture)


def test_runner_unknown_adapter_raises_capture_error():
    runner = BrowserAdapterRunner(build_default_registry())
    with pytest.raises(CaptureError):
        runner.run_capture("does-not-exist", lambda _m: None)


def test_runner_available_adapters():
    runner = BrowserAdapterRunner(build_default_registry())
    assert "generic" in runner.available_adapters()


def test_runner_missing_browser_runtime_maps_to_capture_error(monkeypatch):
    """If the browser runtime is absent, the runner reports a CaptureError (R11.3)."""
    registry = AdapterRegistry()
    registry.register(GenericTotpAdapter())
    runner = BrowserAdapterRunner(registry)
    # Force BrowserController.start to behave as if Patchright is missing.
    from services import browser as browser_mod

    def fake_start(self):
        raise browser_mod.BrowserRuntimeMissing("runtime missing")

    monkeypatch.setattr(browser_mod.BrowserController, "start", fake_start)
    with pytest.raises(CaptureError) as exc:
        runner.run_capture("generic", lambda _m: None)
    assert "runtime" in str(exc.value).lower()


# --- generic adapter parsing (no live browser) ---

class FakeCtx:
    def __init__(self, responses):
        self.captured_responses = responses


def test_generic_parses_secret_from_enrolment():
    adapter = GenericTotpAdapter()
    ctx = FakeCtx(
        [
            {
                "url": "http://localhost/mfa/enroll",
                "status": 200,
                "body": '{"secret": "JBSWY3DPEHPK3PXP", "algorithm": "SHA256", '
                '"digits": 8, "period": 30, "issuer": "Mock", '
                '"session_token": "abc"}',
            }
        ]
    )
    result = adapter._parse_captured(ctx)
    assert isinstance(result, CaptureResult)
    assert result.secret_b32 == "JBSWY3DPEHPK3PXP"
    assert result.params.algorithm == "SHA256"
    assert result.params.digits == 8
    assert result.issuer == "Mock"
    assert result.session is not None
    assert result.session.blob == {"session_token": "abc"}


def test_generic_raises_when_no_secret():
    adapter = GenericTotpAdapter()
    ctx = FakeCtx([{"url": "http://localhost/mfa/enroll", "body": "{}"}])
    with pytest.raises(CaptureError):
        adapter._parse_captured(ctx)
