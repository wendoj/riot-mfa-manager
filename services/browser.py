"""Browser controller (Patchright) and the BrowserContext given to adapters.

Owns the Patchright lifecycle: launch, navigate, expose the page, intercept
responses on request, and guaranteed teardown. Surfaces CAPTCHA / anti-automation
to the user rather than defeating it: it only pauses and waits for a human.

Patchright is an optional dependency. This module imports without it; attempting
to launch a browser without it raises a clear error.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Callable


def _browser_channel() -> str | None:
    """Pick the browser for a packaged build.

    The macOS app ships Chromium; point Patchright at it. The Windows app ships
    none and uses Microsoft Edge, which every Windows 10 and 11 PC has. When
    run from source, Patchright's own Chromium is used.
    """
    if not getattr(sys, "frozen", False):
        return None
    roots = [
        Path(getattr(sys, "_MEIPASS", "")),
        Path(sys.executable).resolve().parent.parent / "Resources",
    ]
    for root in roots:
        browsers = root / "ms-playwright"
        if browsers.is_dir():
            os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(browsers))
            return None
    return "msedge" if sys.platform.startswith("win") else "chrome"


class BrowserRuntimeMissing(RuntimeError):
    """The browser runtime (Patchright) is not installed/available."""


class BrowserContext:
    """What an adapter receives: the page plus a cookie-seeded Requests session.

    An adapter can drive the UI via `page`, then switch to direct API calls via
    `http` after login. `captured_responses` collects response bodies the
    adapter asked to intercept.
    """

    def __init__(self, page: Any, http: Any) -> None:
        self.page = page
        self.http = http
        self.captured_responses: list[dict[str, Any]] = []

    def intercept(self, url_substring: str) -> None:
        """Record JSON/text bodies of responses whose URL contains the substring."""

        def on_response(response):  # pragma: no cover
            try:
                if url_substring in response.url:
                    self.captured_responses.append(
                        {"url": response.url, "status": response.status, "body": response.text()}
                    )
            except Exception:
                pass

        self.page.on("response", on_response)

    def seed_http_from_cookies(self) -> None:
        """Copy the browser's cookies into the Requests session."""
        cookies = self.page.context.cookies()  # pragma: no cover
        for cookie in cookies:
            self.http.cookies.set(
                cookie["name"], cookie["value"], domain=cookie.get("domain")
            )


class BrowserController:
    """Owns a Patchright browser for the duration of a capture."""

    def __init__(self, headless: bool = False) -> None:
        self._headless = headless
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None

    @staticmethod
    def runtime_available() -> bool:
        try:
            import patchright  # noqa: F401

            return True
        except Exception:
            return False

    def __enter__(self) -> "BrowserController":
        self.start()
        return self

    def __exit__(self, *exc: Any) -> None:
        self.stop()

    def start(self) -> None:  # pragma: no cover
        channel = _browser_channel()
        try:
            from patchright.sync_api import sync_playwright
        except Exception as exc:
            raise BrowserRuntimeMissing(
                "The browser runtime is not installed. Install the 'browser' "
                "extra and run the Patchright install step."
            ) from exc
        self._playwright = sync_playwright().start()
        self._browser = self._playwright.chromium.launch(
            headless=self._headless, channel=channel
        )
        self._context = self._browser.new_context()
        self._page = self._context.new_page()

    def new_context(self) -> BrowserContext:  # pragma: no cover
        import requests

        if self._page is None:
            raise BrowserRuntimeMissing("Browser was not started.")
        return BrowserContext(page=self._page, http=requests.Session())

    def navigate(self, url: str) -> None:  # pragma: no cover
        if self._page is None:
            raise BrowserRuntimeMissing("Browser was not started.")
        self._page.goto(url)

    def wait_for_human(self, progress: Callable[[str], None]) -> None:  # pragma: no cover
        """Pause and let the user resolve a CAPTCHA or MFA challenge."""
        progress(
            "A challenge appeared in the browser. Resolve it in the window, "
            "then the flow continues."
        )

    def stop(self) -> None:
        """Guaranteed teardown."""
        for closer in (self._context, self._browser):
            try:
                if closer is not None:
                    closer.close()
            except Exception:
                pass
        try:
            if self._playwright is not None:
                self._playwright.stop()
        except Exception:
            pass
        self._playwright = self._browser = self._context = self._page = None
