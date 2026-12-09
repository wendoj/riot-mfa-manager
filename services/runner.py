"""BrowserAdapterRunner: the AdapterRunner the core expects.

Runs the selected adapter in a browser context, returns the captured secret and
optional session, and maps any failure to core.errors.CaptureError.
"""

from __future__ import annotations

from typing import Callable

from core.adapter_runner import RunnerResult
from core.errors import CaptureError

from .adapter import Capability
from .browser import BrowserController, BrowserRuntimeMissing
from .registry import AdapterRegistry


class BrowserAdapterRunner:
    """Implements core.adapter_runner.AdapterRunner over the registry + browser."""

    def __init__(self, registry: AdapterRegistry, headless: bool = False) -> None:
        self._registry = registry
        self._headless = headless

    def available_adapters(self) -> list[str]:
        return [
            a.name
            for a in self._registry.with_capability(Capability.CAPTURE_SECRET)
        ]

    def run_capture(
        self, adapter_name: str, progress: Callable[[str], None]
    ) -> RunnerResult:
        try:
            adapter = self._registry.get(adapter_name)
        except KeyError as exc:
            raise CaptureError(f"No adapter named {adapter_name!r}.") from exc

        if Capability.CAPTURE_SECRET not in adapter.capabilities:
            raise CaptureError(
                f"Adapter {adapter_name!r} cannot capture a secret."
            )

        progress(f"Launching browser for {adapter_name}…")
        try:
            with BrowserController(headless=self._headless) as controller:
                ctx = controller.new_context()
                result = adapter.login_and_capture_secret(ctx)
        except BrowserRuntimeMissing as exc:
            raise CaptureError(str(exc)) from exc
        except CaptureError:
            raise
        except Exception as exc:  # any adapter/browser failure
            # Never leak secrets in the message; report the failure class only.
            raise CaptureError(
                "The web login did not complete; nothing was stored."
            ) from exc

        if not result or not result.secret_b32:
            raise CaptureError("No secret was captured; nothing was stored.")

        return RunnerResult(
            secret_b32=result.secret_b32,
            params=result.params,
            session=result.session,
            issuer=result.issuer,
        )
