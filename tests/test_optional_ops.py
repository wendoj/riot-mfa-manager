"""Tests for optional push/QR routing and capability gating (R8, R9)."""

from __future__ import annotations

import pytest

from core.models import SessionData
from services.adapter import Capability, PushEvent, PushRegistration
from services.optional_ops import OptionalOps
from services.registry import AdapterRegistry, check_adapter_contract


class FullAdapter:
    name = "full"
    capabilities = {Capability.CAPTURE_SECRET, Capability.PUSH, Capability.QR}

    def __init__(self):
        self.responded = None
        self.qr_payload = None

    def login_and_capture_secret(self, ctx):  # pragma: no cover - not exercised here
        raise NotImplementedError

    def register_push(self, session):
        return PushRegistration(adapter_name=self.name, data={"device": "d1"})

    def poll_push(self, reg):
        return PushEvent(adapter_name=self.name, event_id="e1", detail={"ip": "1.2.3.4"})

    def respond_push(self, event, approve):
        self.responded = (event.event_id, approve)

    def qr_sign_in(self, session, payload):
        self.qr_payload = payload


class CaptureOnlyAdapter:
    name = "capture-only"
    capabilities = {Capability.CAPTURE_SECRET}

    def login_and_capture_secret(self, ctx):  # pragma: no cover
        raise NotImplementedError


@pytest.fixture
def ops():
    registry = AdapterRegistry()
    registry.register(FullAdapter())
    registry.register(CaptureOnlyAdapter())
    return OptionalOps(registry), registry


def test_full_adapter_satisfies_contract():
    assert check_adapter_contract(FullAdapter()) == []


def test_capability_detection(ops):
    ops_obj, _ = ops
    assert ops_obj.supports_push("full")
    assert ops_obj.supports_qr("full")
    assert not ops_obj.supports_push("capture-only")
    assert not ops_obj.supports_qr("capture-only")


def test_push_flow(ops):
    ops_obj, registry = ops
    session = SessionData(adapter_name="full", blob={})
    reg = ops_obj.register_push("full", session)
    event = ops_obj.poll_push("full", reg)
    ops_obj.respond_push("full", event, approve=True)
    assert registry.get("full").responded == ("e1", True)


def test_qr_flow(ops):
    ops_obj, registry = ops
    session = SessionData(adapter_name="full", blob={})
    ops_obj.qr_sign_in("full", session, "qr-payload")
    assert registry.get("full").qr_payload == "qr-payload"


def test_qr_on_non_qr_adapter_rejected(ops):
    ops_obj, _ = ops
    with pytest.raises(ValueError):
        ops_obj.qr_sign_in("capture-only", SessionData("capture-only", {}), "x")
