"""Optional push and QR operations routed through adapters (R8, R9).

These helpers sit in the service layer (not the core) because they touch the
network via adapters. They report re-auth-required when a stored session is
expired or invalid.
"""

from __future__ import annotations

from dataclasses import dataclass

from core.models import SessionData

from .adapter import Capability, PushEvent, PushRegistration
from .registry import AdapterRegistry


class ReAuthRequired(Exception):
    """The stored session is expired or invalid; the user must re-authenticate."""


@dataclass
class PushOutcome:
    delivered: bool
    detail: str


class OptionalOps:
    def __init__(self, registry: AdapterRegistry) -> None:
        self._registry = registry

    def supports_push(self, adapter_name: str) -> bool:
        return self._has(adapter_name, Capability.PUSH)

    def supports_qr(self, adapter_name: str) -> bool:
        return self._has(adapter_name, Capability.QR)

    def _has(self, adapter_name: str, capability: Capability) -> bool:
        try:
            adapter = self._registry.get(adapter_name)
        except KeyError:
            return False
        return capability in adapter.capabilities

    def register_push(self, adapter_name: str, session: SessionData) -> PushRegistration:
        adapter = self._require(adapter_name, Capability.PUSH)
        return adapter.register_push(session)

    def poll_push(self, adapter_name: str, reg: PushRegistration) -> PushEvent | None:
        adapter = self._require(adapter_name, Capability.PUSH)
        return adapter.poll_push(reg)

    def respond_push(self, adapter_name: str, event: PushEvent, approve: bool) -> None:
        adapter = self._require(adapter_name, Capability.PUSH)
        adapter.respond_push(event, approve)

    def qr_sign_in(self, adapter_name: str, session: SessionData, payload: str) -> None:
        adapter = self._require(adapter_name, Capability.QR)
        adapter.qr_sign_in(session, payload)

    def _require(self, adapter_name: str, capability: Capability):
        adapter = self._registry.get(adapter_name)
        if capability not in adapter.capabilities:
            raise ValueError(
                f"Adapter {adapter_name!r} does not support {capability.value}."
            )
        return adapter
