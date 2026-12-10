"""BrowserAdapterRunner: the AdapterRunner the core expects.

Runs the selected adapter in a browser context, returns the captured secret and
optional session, and maps any failure to core.errors.CaptureError.
"""

from __future__ import annotations

from typing import Callable

from core.adapter_runner import RunnerResult
from core.errors import CaptureError, SessionExpiredError
from core.models import SessionData

from .adapter import Capability
from .browser import BrowserController, BrowserRuntimeMissing, prepare_browser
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

        try:
            browser = prepare_browser(progress)
            progress("Opening the sign-in window…")
            with BrowserController(headless=self._headless, browser=browser) as controller:
                ctx = controller.new_context()
                progress("Sign in to Riot in the browser window that just opened.")
                result = adapter.login_and_capture_secret(ctx)
        except BrowserRuntimeMissing as exc:
            raise CaptureError(str(exc)) from exc
        except CaptureError:
            raise
        except Exception as exc:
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

    def turn_off_mfa(
        self, session: SessionData | None, progress: Callable[[str], None]
    ) -> bool:
        """Turn off Riot Mobile 2FA in a browser window; True if it was on."""
        adapter_name = session.adapter_name if session else "riot"
        try:
            adapter = self._registry.get(adapter_name)
        except KeyError as exc:
            raise CaptureError("Turning off 2FA isn't available for this account.") from exc
        turn_off = getattr(adapter, "turn_off_riot_mobile", None)
        if turn_off is None:
            raise CaptureError("Turning off 2FA isn't available for this account.")
        try:
            browser = prepare_browser(progress)
            progress("Opening Riot…")
            with BrowserController(headless=self._headless, browser=browser) as controller:
                ctx = controller.new_context()
                progress("Turning off Riot Mobile 2FA. Sign in if the window asks you to.")
                return bool(turn_off(ctx, session))
        except BrowserRuntimeMissing as exc:
            raise CaptureError(str(exc)) from exc
        except CaptureError:
            raise
        except Exception as exc:
            raise CaptureError("Couldn't reach Riot to turn off 2FA. Try again.") from exc

    def fetch_rank(self, session: SessionData):
        """Best-effort Valorant rank from the stored SSO cookies; None on failure."""
        try:
            from .valorant_rank import fetch_rank

            sso = (session.blob or {}).get("sso") or {}
            return fetch_rank(sso)
        except Exception:
            return None

    def qr_sign_in(self, session: SessionData, payload: str) -> SessionData:
        from .optional_ops import OptionalOps, ReAuthRequired

        try:
            OptionalOps(self._registry).qr_sign_in(session.adapter_name, session, payload)
        except KeyError as exc:
            raise CaptureError("QR sign-in is not available for this account.") from exc
        except ReAuthRequired as exc:
            raise SessionExpiredError(str(exc)) from exc
        except CaptureError:
            raise
        except Exception as exc:
            raise CaptureError(
                "Couldn't reach Riot to approve the sign-in. Check your connection "
                "and try again."
            ) from exc
        return session
