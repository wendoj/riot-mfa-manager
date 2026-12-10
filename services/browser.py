"""The browser window adapters sign in through, and the BrowserContext they get.

Drives the user's own Chromium browser (Chrome, Edge, Brave or Chromium,
preferring their default) over the DevTools Protocol; see services/cdp.py. No
browser is bundled. Surfaces CAPTCHA / anti-automation to the user rather than
defeating it: it only pauses and waits for a human.

The page object offers the handful of calls adapters use (goto, on("request"),
evaluate, request.get/post/delete, context.cookies/add_cookies, is_closed),
named as Playwright names them so adapters read the same.
"""

from __future__ import annotations

import json
import shutil
import threading
import time
from typing import Any, Callable

from . import cdp

NO_BROWSER_MESSAGE = (
    "Riot sign-in needs Google Chrome, Microsoft Edge or Brave. Install one of "
    "them, then try again."
)


class BrowserRuntimeMissing(RuntimeError):
    """No supported browser is installed, or it couldn't be started."""


def prepare_browser(progress: Callable[[str], None]) -> cdp.Browser:
    """The browser to sign in with; raises BrowserRuntimeMissing if there's none."""
    browser = cdp.find_browser()
    if browser is None:
        raise BrowserRuntimeMissing(NO_BROWSER_MESSAGE)
    return browser


class _Request:
    """A request the page sent: its URL and headers."""

    def __init__(self, url: str, headers: dict) -> None:
        self.url = url
        self.headers = {str(k).lower(): v for k, v in (headers or {}).items()}


class FetchResponse:
    """A response to a request sent from the page."""

    def __init__(self, status: int, text: str) -> None:
        self.status = status
        self._text = text

    def text(self) -> str:
        return self._text

    def json(self):
        try:
            return json.loads(self._text)
        except ValueError as exc:
            raise ValueError("not JSON") from exc


_FETCH_JS = """async (url, method, headers, body) => {
  const init = {method, headers, credentials: 'include'};
  if (body !== null) init.body = body;
  const r = await fetch(url, init);
  return {status: r.status, text: await r.text()};
}"""


class _PageRequest:
    """Sends API requests from inside the page, so they carry its cookies."""

    def __init__(self, page: "Page") -> None:
        self._page = page

    def get(self, url, **kwargs) -> FetchResponse:
        return self._fetch("GET", url, **kwargs)

    def post(self, url, **kwargs) -> FetchResponse:
        return self._fetch("POST", url, **kwargs)

    def delete(self, url, **kwargs) -> FetchResponse:
        return self._fetch("DELETE", url, **kwargs)

    def put(self, url, **kwargs) -> FetchResponse:
        return self._fetch("PUT", url, **kwargs)

    def _fetch(self, method, url, headers=None, data=None) -> FetchResponse:
        origin = "/".join(url.split("/")[:3])
        if self._page.evaluate("() => location.origin") != origin:
            # Same-origin keeps cookies and CSRF headers working without CORS.
            self._page.goto(origin + "/", wait_until="load")
        if data is not None and not isinstance(data, str):
            data = json.dumps(data)
        args = ", ".join(json.dumps(v) for v in (url, method, headers or {}, data))
        result = self._page.evaluate(f"() => ({_FETCH_JS})({args})", timeout=30)
        return FetchResponse(int(result["status"]), result.get("text") or "")


class _Cookies:
    """Browser-wide cookie access (the page's `context`)."""

    def __init__(self, conn: cdp.Connection) -> None:
        self._conn = conn

    def cookies(self) -> list[dict]:
        return self._conn.send("Storage.getCookies").get("cookies", [])

    def add_cookies(self, cookies: list[dict]) -> None:
        self._conn.send("Storage.setCookies", {"cookies": cookies})


class Page:
    """One browser tab, attached over the DevTools Protocol."""

    def __init__(self, conn: cdp.Connection, target_id: str, session_id: str) -> None:
        self._conn = conn
        self._target_id = target_id
        self._session = session_id
        self._closed = threading.Event()
        self._loaded = threading.Event()
        self._inflight: set[str] = set()
        self._last_activity = time.time()
        self._request_handlers: list[Callable[[Any], None]] = []
        self.context = _Cookies(conn)
        self.request = _PageRequest(self)

        conn.on("Target.targetDestroyed", self._on_target_gone)
        conn.on("Target.detachedFromTarget", self._on_target_gone)
        conn.on("Inspector.detached", self._on_detached)
        conn.on("__closed__", lambda *_: self._closed.set())
        conn.on("Page.loadEventFired", self._mine(lambda _p: self._loaded.set()))
        conn.on("Network.requestWillBeSent", self._mine(self._on_request_start))
        conn.on("Network.loadingFinished", self._mine(self._on_request_end))
        conn.on("Network.loadingFailed", self._mine(self._on_request_end))

        self._send("Page.enable")
        self._send("Network.enable")

    @classmethod
    def open_first(cls, conn: cdp.Connection) -> "Page":
        conn.send("Target.setDiscoverTargets", {"discover": True})
        deadline = time.time() + 10
        while time.time() < deadline:
            targets = conn.send("Target.getTargets").get("targetInfos", [])
            pages = [t for t in targets if t.get("type") == "page"]
            if pages:
                target_id = pages[0]["targetId"]
                session = conn.send(
                    "Target.attachToTarget", {"targetId": target_id, "flatten": True}
                )["sessionId"]
                return cls(conn, target_id, session)
            time.sleep(0.1)
        raise cdp.CDPError("The browser opened no window.")

    # -- events (reader thread)

    def _mine(self, handler):
        def listener(params, session_id):
            if session_id == self._session:
                handler(params)
        return listener

    def _on_target_gone(self, params, _session_id) -> None:
        if params.get("targetId") == self._target_id or params.get("sessionId") == self._session:
            self._closed.set()

    def _on_detached(self, _params, session_id) -> None:
        if session_id == self._session:
            self._closed.set()

    def _on_request_start(self, params) -> None:
        self._inflight.add(params.get("requestId"))
        self._last_activity = time.time()
        request = _Request(
            (params.get("request") or {}).get("url", ""),
            (params.get("request") or {}).get("headers") or {},
        )
        for handler in list(self._request_handlers):
            try:
                handler(request)
            except Exception:
                pass

    def _on_request_end(self, params) -> None:
        self._inflight.discard(params.get("requestId"))
        self._last_activity = time.time()

    # -- API used by adapters

    def on(self, event: str, handler: Callable[[Any], None]) -> None:
        if event != "request":
            raise ValueError(f"Unsupported page event: {event}")
        self._request_handlers.append(handler)

    def goto(self, url: str, wait_until: str = "load", timeout: float = 30_000) -> None:
        self._loaded.clear()
        self._send("Page.navigate", {"url": url})
        if wait_until == "commit":
            return
        deadline = time.time() + timeout / 1000
        while not self._loaded.wait(0.1):
            if self.is_closed() or time.time() > deadline:
                raise cdp.CDPError(f"{url} did not finish loading.")
        if wait_until == "networkidle":
            while time.time() < deadline and not self.is_closed():
                if not self._inflight and time.time() - self._last_activity >= 0.5:
                    return
                time.sleep(0.1)
            raise cdp.CDPError(f"{url} kept loading.")

    def evaluate(self, js_function: str, timeout: float = 15):
        """Run a JS function expression in the page and return its JSON result."""
        result = self._send(
            "Runtime.evaluate",
            {
                "expression": f"({js_function})()",
                "returnByValue": True,
                "awaitPromise": True,
            },
            timeout=timeout,
        )
        if result.get("exceptionDetails"):
            raise cdp.CDPError("The page script failed.")
        return (result.get("result") or {}).get("value")

    def is_closed(self) -> bool:
        return self._closed.is_set() or self._conn.closed

    def wait_for_timeout(self, milliseconds: float) -> None:
        time.sleep(milliseconds / 1000)

    def _send(self, method: str, params: dict | None = None, timeout: float = 30) -> dict:
        return self._conn.send(method, params, session_id=self._session, timeout=timeout)


class BrowserContext:
    """What an adapter receives: the page plus a cookie-seeded Requests session.

    An adapter can drive the UI via `page`, then switch to direct API calls via
    `http` after login.
    """

    def __init__(self, page: Any, http: Any) -> None:
        self.page = page
        self.http = http

    def seed_http_from_cookies(self) -> None:
        """Copy the browser's cookies into the Requests session."""
        for cookie in self.page.context.cookies():  # pragma: no cover
            self.http.cookies.set(cookie["name"], cookie["value"], domain=cookie.get("domain"))


class BrowserController:
    """Owns one browser process for the duration of a sign-in."""

    def __init__(self, headless: bool = False, browser: cdp.Browser | None = None) -> None:
        self._headless = headless
        self._browser = browser
        self._launched: cdp.LaunchedBrowser | None = None
        self._conn: cdp.Connection | None = None
        self._page: Page | None = None

    @staticmethod
    def runtime_available() -> bool:
        try:
            import websocket  # noqa: F401
        except Exception:
            return False
        return cdp.find_browser() is not None

    def __enter__(self) -> "BrowserController":
        self.start()
        return self

    def __exit__(self, *exc: Any) -> None:
        self.stop()

    def start(self) -> None:  # pragma: no cover - launches a real browser
        browser = self._browser or cdp.find_browser()
        if browser is None:
            raise BrowserRuntimeMissing(NO_BROWSER_MESSAGE)
        try:
            self._launched = cdp.launch(browser, headless=self._headless)
            self._conn = cdp.Connection.connect(self._launched.ws_url)
            self._page = Page.open_first(self._conn)
        except Exception as exc:
            self.stop()
            raise BrowserRuntimeMissing(
                f"Couldn't open {_display_name(browser.kind)}. Close it and try again."
            ) from exc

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
        """Guaranteed teardown: close the browser and delete its throwaway profile."""
        if self._conn is not None:
            try:
                self._conn.send("Browser.close", timeout=5)
            except Exception:
                pass
            self._conn.close()
        launched = self._launched
        if launched is not None:
            try:
                launched.process.wait(timeout=5)
            except Exception:
                try:
                    launched.process.kill()
                    launched.process.wait(timeout=5)
                except Exception:
                    pass
            shutil.rmtree(launched.profile_dir, ignore_errors=True)
        self._launched = self._conn = self._page = None


def _display_name(kind: str) -> str:
    return {
        "chrome": "Google Chrome",
        "edge": "Microsoft Edge",
        "brave": "Brave",
        "chromium": "Chromium",
    }.get(kind, "the browser")
