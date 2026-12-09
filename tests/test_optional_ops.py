"""Tests for QR routing and capability gating."""

from __future__ import annotations

import pytest

from core.models import SessionData
from services.adapter import Capability
from services.optional_ops import OptionalOps
from services.registry import AdapterRegistry, check_adapter_contract


class QrAdapter:
    name = "qr"
    capabilities = {Capability.CAPTURE_SECRET, Capability.QR}

    def __init__(self):
        self.qr_payload = None

    def login_and_capture_secret(self, ctx):  # pragma: no cover
        raise NotImplementedError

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
    registry.register(QrAdapter())
    registry.register(CaptureOnlyAdapter())
    return OptionalOps(registry), registry


def test_qr_adapter_satisfies_contract():
    assert check_adapter_contract(QrAdapter()) == []


def test_capability_detection(ops):
    ops_obj, _ = ops
    assert ops_obj.supports_qr("qr")
    assert not ops_obj.supports_qr("capture-only")
    assert not ops_obj.supports_qr("missing")


def test_qr_flow(ops):
    ops_obj, registry = ops
    ops_obj.qr_sign_in("qr", SessionData(adapter_name="qr", blob={}), "qr-payload")
    assert registry.get("qr").qr_payload == "qr-payload"


def test_qr_on_non_qr_adapter_rejected(ops):
    ops_obj, _ = ops
    with pytest.raises(ValueError):
        ops_obj.qr_sign_in("capture-only", SessionData("capture-only", {}), "x")
