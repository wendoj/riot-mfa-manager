"""The AdapterRunner interface the core depends on.

The service layer implements this; the core imports only the interface, so it
stays free of browser imports and unit tests can inject a fake.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Protocol

from .models import RankInfo, SessionData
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

    def qr_sign_in(self, session: SessionData, payload: str) -> SessionData:
        """Approve a pending QR login and return the (possibly rotated) session.

        Raises SessionExpiredError when the session is no longer valid and
        CaptureError for any other user-actionable failure.
        """
        ...

    def turn_off_mfa(
        self, session: SessionData | None, progress: Callable[[str], None]
    ) -> bool:
        """Turn off the account's Riot Mobile 2FA on Riot's side.

        Uses the stored session when there is one; otherwise the user signs in.
        Returns True if it was on and is now off, False if it was already off.
        Raises CaptureError when Riot refuses or the window is closed.
        """
        ...

    def fetch_rank(self, session: SessionData) -> RankInfo | None:
        """Best-effort competitive rank for the account, or None.

        Display only; never raises, so a rank that can't load is simply absent.
        """
        ...
