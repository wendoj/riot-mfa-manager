"""Drive the user's own Chromium browser over the Chrome DevTools Protocol.

Replaces Patchright (and the ~130 MB Node.js runtime it ships) with a small
client that talks to Chrome, Edge, Brave or Chromium directly:

  * find_browser() picks the user's default browser if it is Chromium-based,
    otherwise the first one installed.
  * launch() starts it with a throwaway profile and a local debugging port.
  * Connection is a thread-safe JSON-RPC client over the DevTools websocket.

The browser runs unmodified: no --enable-automation flag and no Runtime.enable,
so the page sees a normal browser, as it did with Patchright.
"""

from __future__ import annotations

import itertools
import json
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable


class CDPError(RuntimeError):
    """The browser answered a command with an error, or went away."""


# ---------------------------------------------------------------- discovery


@dataclass(frozen=True)
class Browser:
    kind: str  # chrome, edge, brave, chromium
    path: Path


# The order to try when the default browser isn't a Chromium one we know.
KINDS = ("chrome", "edge", "brave", "chromium")

_MAC_APPS = {
    "chrome": "Google Chrome.app/Contents/MacOS/Google Chrome",
    "edge": "Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "brave": "Brave Browser.app/Contents/MacOS/Brave Browser",
    "chromium": "Chromium.app/Contents/MacOS/Chromium",
}
_MAC_BUNDLE_IDS = {
    "com.google.chrome": "chrome",
    "com.microsoft.edgemac": "edge",
    "com.brave.browser": "brave",
    "org.chromium.chromium": "chromium",
}
_WIN_EXES = {
    "chrome": r"Google\Chrome\Application\chrome.exe",
    "edge": r"Microsoft\Edge\Application\msedge.exe",
    "brave": r"BraveSoftware\Brave-Browser\Application\brave.exe",
    "chromium": r"Chromium\Application\chrome.exe",
}
_WIN_PROG_IDS = {"chromehtml": "chrome", "msedgehtm": "edge", "bravehtml": "brave"}
_LINUX_COMMANDS = {
    "chrome": ("google-chrome", "google-chrome-stable"),
    "edge": ("microsoft-edge", "microsoft-edge-stable"),
    "brave": ("brave-browser", "brave"),
    "chromium": ("chromium", "chromium-browser"),
}


def installed_browsers() -> dict[str, Path]:
    """Every supported browser found on this computer, by kind."""
    found: dict[str, Path] = {}
    if sys.platform == "darwin":
        roots = (Path("/Applications"), Path.home() / "Applications")
        for kind, rel in _MAC_APPS.items():
            for root in roots:
                if (root / rel).exists():
                    found[kind] = root / rel
                    break
    elif sys.platform.startswith("win"):
        roots = [
            os.environ.get(name)
            for name in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")
        ]
        for kind, rel in _WIN_EXES.items():
            for root in filter(None, roots):
                if (Path(root) / rel).exists():
                    found[kind] = Path(root) / rel
                    break
    else:
        for kind, commands in _LINUX_COMMANDS.items():
            for command in commands:
                path = shutil.which(command)
                if path:
                    found[kind] = Path(path)
                    break
    return found


def default_browser_kind() -> str | None:
    """The kind of the user's default browser, if it's one we can drive."""
    try:
        if sys.platform == "darwin":
            return _mac_default()
        if sys.platform.startswith("win"):
            return _windows_default()
        return _linux_default()
    except Exception:
        return None


def _mac_default() -> str | None:
    plist = (
        Path.home()
        / "Library/Preferences/com.apple.LaunchServices"
        / "com.apple.launchservices.secure.plist"
    )
    with open(plist, "rb") as fh:
        handlers = plistlib.load(fh).get("LSHandlers", [])
    for handler in handlers:
        if handler.get("LSHandlerURLScheme") == "https":
            return _MAC_BUNDLE_IDS.get(str(handler.get("LSHandlerRoleAll", "")).lower())
    return None


def _windows_default() -> str | None:  # pragma: no cover - Windows only
    import winreg

    key = (
        r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations"
        r"\https\UserChoice"
    )
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
        prog_id, _ = winreg.QueryValueEx(handle, "ProgId")
    return _WIN_PROG_IDS.get(str(prog_id).lower())


def _linux_default() -> str | None:
    out = subprocess.run(
        ["xdg-settings", "get", "default-web-browser"],
        capture_output=True, text=True, timeout=5,
    ).stdout.lower()
    for kind, commands in _LINUX_COMMANDS.items():
        if any(command in out for command in commands):
            return kind
    return None


def pick_browser(installed: dict[str, Path], default: str | None) -> Browser | None:
    """The default browser when we can drive it, else the first installed one."""
    order = ([default] if default else []) + list(KINDS)
    for kind in order:
        if kind in installed:
            return Browser(kind, installed[kind])
    return None


def find_browser() -> Browser | None:
    return pick_browser(installed_browsers(), default_browser_kind())


# ---------------------------------------------------------------- launch


@dataclass
class LaunchedBrowser:
    process: subprocess.Popen
    profile_dir: Path
    ws_url: str


def launch(browser: Browser, headless: bool = False, timeout: float = 30) -> LaunchedBrowser:
    """Start the browser with a fresh profile and wait for its debugging port.

    A separate profile means a separate browser process, so the user's own
    windows, tabs and sign-ins are never touched.
    """
    profile = Path(tempfile.mkdtemp(prefix="riot-mfa-browser-"))
    args = [
        str(browser.path),
        f"--user-data-dir={profile}",
        "--remote-debugging-port=0",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-sync",
        "--window-size=1000,820",
    ]
    if headless:
        args.append("--headless=new")
    args.append("about:blank")
    process = subprocess.Popen(
        args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    port_file = profile / "DevToolsActivePort"
    deadline = time.time() + timeout
    while time.time() < deadline:
        if process.poll() is not None:
            break
        try:
            port, path = port_file.read_text().split("\n")[:2]
            if port.strip() and path.strip():
                return LaunchedBrowser(
                    process, profile, f"ws://127.0.0.1:{port.strip()}{path.strip()}"
                )
        except (OSError, ValueError):
            pass
        time.sleep(0.1)
    process.kill()
    shutil.rmtree(profile, ignore_errors=True)
    raise CDPError(f"{browser.kind} didn't open its debugging port.")


# ---------------------------------------------------------------- protocol


Listener = Callable[[dict, "str | None"], None]


class Connection:
    """JSON-RPC over the browser's DevTools websocket.

    A reader thread routes replies to their waiting callers and events to
    listeners. Listeners run on that thread, so they must not call send().
    """

    def __init__(self, ws: Any) -> None:
        self._ws = ws
        self._ids = itertools.count(1)
        self._lock = threading.Lock()
        self._pending: dict[int, list] = {}
        self._listeners: dict[str, list[Listener]] = {}
        self._closed = threading.Event()
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()

    @classmethod
    def connect(cls, ws_url: str) -> "Connection":
        import websocket

        # Chrome refuses websocket clients that send an Origin header.
        ws = websocket.create_connection(ws_url, suppress_origin=True, enable_multithread=True)
        return cls(ws)

    @property
    def closed(self) -> bool:
        return self._closed.is_set()

    def on(self, method: str, listener: Listener) -> None:
        self._listeners.setdefault(method, []).append(listener)

    def send(
        self,
        method: str,
        params: dict | None = None,
        session_id: str | None = None,
        timeout: float = 30,
    ) -> dict:
        if self.closed:
            raise CDPError("The browser was closed.")
        call_id = next(self._ids)
        message: dict = {"id": call_id, "method": method, "params": params or {}}
        if session_id:
            message["sessionId"] = session_id
        slot = [threading.Event(), None]
        with self._lock:
            self._pending[call_id] = slot
        try:
            self._ws.send(json.dumps(message))
        except Exception as exc:
            self._pending.pop(call_id, None)
            raise CDPError("The browser was closed.") from exc
        if not slot[0].wait(timeout):
            self._pending.pop(call_id, None)
            raise CDPError(f"{method} timed out.")
        reply = slot[1] or {}
        if "error" in reply:
            raise CDPError(f"{method}: {reply['error'].get('message', 'failed')}")
        return reply.get("result", {})

    def _read_loop(self) -> None:
        try:
            while True:
                raw = self._ws.recv()
                if not raw:
                    break
                try:
                    message = json.loads(raw)
                except ValueError:
                    continue
                self._dispatch(message)
        except Exception:
            pass
        finally:
            self._closed.set()
            with self._lock:
                pending, self._pending = self._pending, {}
            for slot in pending.values():
                slot[1] = {"error": {"message": "The browser was closed."}}
                slot[0].set()
            for listener in self._listeners.get("__closed__", []):
                _safe_call(listener, {}, None)

    def _dispatch(self, message: dict) -> None:
        if "id" in message:
            with self._lock:
                slot = self._pending.pop(message["id"], None)
            if slot is not None:
                slot[1] = message
                slot[0].set()
            return
        method = message.get("method")
        for listener in list(self._listeners.get(method, [])):
            _safe_call(listener, message.get("params") or {}, message.get("sessionId"))

    def close(self) -> None:
        try:
            self._ws.close()
        except Exception:
            pass
        self._closed.set()


def _safe_call(listener: Listener, params: dict, session_id: str | None) -> None:
    try:
        listener(params, session_id)
    except Exception:
        pass
