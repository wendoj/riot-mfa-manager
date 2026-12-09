"""Opt-in integration test for GenericTotpAdapter against a local mock server.

Run with:  pytest -m integration

Uses Python's stdlib HTTP server as a stand-in for a service's MFA enrolment
endpoint. No real third-party service and no browser are involved: the test
drives the adapter's parsing against a real HTTP response body.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
import requests

from services.adapters.generic_totp import ENROLL_URL_SUBSTRING, GenericTotpAdapter

pytestmark = pytest.mark.integration


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        if "/mfa/enroll" in self.path:
            body = json.dumps(
                {
                    "secret": "JBSWY3DPEHPK3PXP",
                    "algorithm": "SHA1",
                    "digits": 6,
                    "period": 30,
                    "issuer": "MockService",
                }
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, *args):  # silence
        pass


class _Ctx:
    """A minimal BrowserContext stand-in backed by a real HTTP call."""

    def __init__(self, base_url):
        self._base = base_url
        self.captured_responses = []

    def fetch_enrolment(self):
        resp = requests.get(self._base + "/mfa/enroll", timeout=5)
        self.captured_responses.append(
            {"url": resp.url, "status": resp.status_code, "body": resp.text}
        )


def test_generic_against_mock_server():
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{port}"
        ctx = _Ctx(base)
        ctx.fetch_enrolment()
        adapter = GenericTotpAdapter(base_url=base)
        result = adapter._parse_captured(ctx)
        assert result.secret_b32 == "JBSWY3DPEHPK3PXP"
        assert result.issuer == "MockService"
        assert ENROLL_URL_SUBSTRING in ctx.captured_responses[0]["url"]
    finally:
        server.shutdown()
