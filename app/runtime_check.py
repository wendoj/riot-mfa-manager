"""Startup checks for the packaged app.

Reports a clear error when the browser runtime the automation needs is missing,
without blocking the rest of the app (manual add and TOTP still work).
"""

from __future__ import annotations


def browser_runtime_status() -> tuple[bool, str]:
    """Return (available, message)."""
    try:
        from services.browser import BrowserController
    except Exception:
        return False, (
            "The service layer could not be imported; web-login capture is "
            "unavailable. Manual add and code generation still work."
        )
    if BrowserController.runtime_available():
        return True, "Browser runtime is available."
    return False, (
        "Riot sign-in needs Google Chrome, Microsoft Edge or Brave. 'Add via web "
        "login' is disabled until one is installed."
    )
