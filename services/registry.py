"""Adapter registry: discovers adapters under services/adapters/ and exposes
them by name and capability (R4.8).

Discovery is a package scan: every module under services.adapters that defines
a module-level `ADAPTER` (an instance) or `get_adapter()` is registered. A new
service is added by dropping a module in that package, without changing the core.
"""

from __future__ import annotations

import importlib
import pkgutil
from typing import Iterable

from .adapter import Capability, ServiceAdapter


class AdapterRegistry:
    def __init__(self) -> None:
        self._adapters: dict[str, ServiceAdapter] = {}

    def register(self, adapter: ServiceAdapter) -> None:
        self._adapters[adapter.name] = adapter

    def get(self, name: str) -> ServiceAdapter:
        return self._adapters[name]

    def names(self) -> list[str]:
        return sorted(self._adapters)

    def all(self) -> list[ServiceAdapter]:
        return list(self._adapters.values())

    def with_capability(self, capability: Capability) -> list[ServiceAdapter]:
        return [a for a in self._adapters.values() if capability in a.capabilities]

    def discover(self, package: str = "services.adapters") -> None:
        """Import every module in `package` and register adapters it exposes."""
        pkg = importlib.import_module(package)
        for module_info in pkgutil.iter_modules(pkg.__path__):
            if module_info.name.startswith("_"):
                continue
            module = importlib.import_module(f"{package}.{module_info.name}")
            adapter = _extract_adapter(module)
            if adapter is not None:
                self.register(adapter)


def _extract_adapter(module) -> ServiceAdapter | None:
    if hasattr(module, "ADAPTER"):
        return getattr(module, "ADAPTER")
    if hasattr(module, "get_adapter"):
        return module.get_adapter()
    return None


def build_default_registry() -> AdapterRegistry:
    registry = AdapterRegistry()
    registry.discover()
    return registry


# --- contract checking (used by tests and at registration time) ---

CAPABILITY_METHODS: dict[Capability, Iterable[str]] = {
    Capability.CAPTURE_SECRET: ("login_and_capture_secret",),
    Capability.PUSH: ("register_push", "poll_push", "respond_push"),
    Capability.QR: ("qr_sign_in",),
}


def check_adapter_contract(adapter: ServiceAdapter) -> list[str]:
    """Return a list of contract violations; empty means the adapter is valid."""
    problems: list[str] = []
    if not getattr(adapter, "name", None):
        problems.append("adapter has no name")
    caps = getattr(adapter, "capabilities", None)
    if not isinstance(caps, set):
        problems.append("capabilities must be a set")
        return problems
    for capability in caps:
        for method in CAPABILITY_METHODS.get(capability, ()):
            if not callable(getattr(adapter, method, None)):
                problems.append(
                    f"{adapter.name!r} declares {capability.value} but lacks {method}()"
                )
    return problems
