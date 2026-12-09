"""QR sign-in routed through adapters.

This sits in the service layer (not the core) because it touches the network
via adapters. It reports re-auth-required when a stored session is expired or
invalid.
"""

from __future__ import annotations

from core.models import SessionData

from .adapter import Capability
from .registry import AdapterRegistry


class ReAuthRequired(Exception):
    """The stored session is expired or invalid; the user must re-authenticate."""


class OptionalOps:
    def __init__(self, registry: AdapterRegistry) -> None:
        self._registry = registry

    def supports_qr(self, adapter_name: str) -> bool:
        try:
            adapter = self._registry.get(adapter_name)
        except KeyError:
            return False
        return Capability.QR in adapter.capabilities

    def qr_sign_in(self, adapter_name: str, session: SessionData, payload: str) -> None:
        adapter = self._registry.get(adapter_name)
        if Capability.QR not in adapter.capabilities:
            raise ValueError(f"Adapter {adapter_name!r} does not support QR sign-in.")
        adapter.qr_sign_in(session, payload)
