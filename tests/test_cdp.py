"""CDP client tests: browser choice and the JSON-RPC connection, no real browser."""

from __future__ import annotations

import json
import queue
import threading
from pathlib import Path

import pytest

from services import cdp
from services.browser import FetchResponse, Page, _Request


def test_default_browser_wins_when_installed():
    installed = {"chrome": Path("/c"), "brave": Path("/b")}
    assert cdp.pick_browser(installed, "brave").kind == "brave"


def test_falls_back_when_default_is_not_chromium_or_missing():
    installed = {"edge": Path("/e"), "chromium": Path("/x")}
    assert cdp.pick_browser(installed, None).kind == "edge"
    assert cdp.pick_browser(installed, "brave").kind == "edge"
    assert cdp.pick_browser({}, "chrome") is None


class FakeSocket:
    """Answers every command with {"ok": method} and lets tests push events."""

    def __init__(self):
        self.inbox: queue.Queue = queue.Queue()
        self.sent: list[dict] = []

    def send(self, raw):
        message = json.loads(raw)
        self.sent.append(message)
        if message["method"] == "Fail":
            self.inbox.put(json.dumps({"id": message["id"], "error": {"message": "nope"}}))
        else:
            self.inbox.put(json.dumps({"id": message["id"], "result": {"ok": message["method"]}}))

    def push(self, method, params, session_id=None):
        event = {"method": method, "params": params}
        if session_id:
            event["sessionId"] = session_id
        self.inbox.put(json.dumps(event))

    def recv(self):
        item = self.inbox.get()
        if item is None:
            raise ConnectionError("closed")
        return item

    def close(self):
        self.inbox.put(None)


def test_connection_routes_replies_errors_and_events():
    ws = FakeSocket()
    conn = cdp.Connection(ws)
    assert conn.send("Browser.getVersion") == {"ok": "Browser.getVersion"}
    with pytest.raises(cdp.CDPError):
        conn.send("Fail")

    got = threading.Event()
    conn.on("Network.requestWillBeSent", lambda params, sid: got.set())
    ws.push("Network.requestWillBeSent", {"requestId": "1"})
    assert got.wait(2)

    conn.close()
    with pytest.raises(cdp.CDPError):
        conn.send("Browser.getVersion")


def test_page_reports_requests_and_close_for_its_own_tab_only():
    ws = FakeSocket()
    conn = cdp.Connection(ws)
    page = Page(conn, "T1", "S1")
    seen: list[_Request] = []
    page.on("request", seen.append)

    headers = {"CSRF-Token": "abc"}
    ws.push("Network.requestWillBeSent", {"requestId": "r", "request": {"url": "u", "headers": headers}}, "OTHER")
    ws.push("Network.requestWillBeSent", {"requestId": "r", "request": {"url": "u", "headers": headers}}, "S1")
    ws.push("Target.targetDestroyed", {"targetId": "T2"})
    conn.send("Sync")  # replies arrive after earlier events, so they've been handled
    assert [r.headers["csrf-token"] for r in seen] == ["abc"]
    assert not page.is_closed()

    ws.push("Target.targetDestroyed", {"targetId": "T1"})
    conn.send("Sync")
    assert page.is_closed()
    assert [m["method"] for m in ws.sent[:2]] == ["Page.enable", "Network.enable"]


def test_fetch_response_json():
    assert FetchResponse(200, '{"a": 1}').json() == {"a": 1}
    with pytest.raises(ValueError):
        FetchResponse(500, "<html>").json()
