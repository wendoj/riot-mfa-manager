"""The AdapterRunner interface the core depends on.

The service layer implements this; the core imports only the interface, so it
stays free of browser imports and unit tests can inject a fake.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Protocol

from .models import SessionData
from .totp import TotpParams


@dataclass
class RunnerResult:
    """What a runner returns after a web-login capture."""

    secret_b32: str
    params: TotpParams
    session: SessionData | None = None
    issuer: str = ""


class AdapterRunner(Protocol):
    """Runs a named adapter and returns the captured secret.

    Implementations run on a worker thread, drive the browser, and map any
    failure to core.errors.CaptureError.
    """

    def run_capture(
        self, adapter_name: str, progress: Callable[[str], None]
    ) -> RunnerResult: ...

    def available_adapters(self) -> list[str]: ...
