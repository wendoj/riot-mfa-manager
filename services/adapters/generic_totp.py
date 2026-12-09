"""GenericTotpAdapter — reference adapter.

Captures a Base32 TOTP secret from a service that exposes it in the MFA
enrolment response.

The adapter logs in through the page, then reads the enrolment response the
app intercepted. It contains no credentials and targets no named service.
"""

from __future__ import annotations

import json
import re

from core.models import SessionData
from core.totp import TotpParams

from ..adapter import Capability, CaptureResult

# The enrolment endpoint the mock server exposes; an adapter for a real service
# would point this at that service's MFA enrolment response.
ENROLL_URL_SUBSTRING = "/mfa/enroll"


class GenericTotpAdapter:
    name = "generic"
    capabilities = {Capability.CAPTURE_SECRET}

    def __init__(self, base_url: str | None = None) -> None:
        # base_url lets tests point at a local mock server.
        self.base_url = base_url

    @property
    def login_url(self) -> str:
        base = self.base_url or "http://localhost:8765"
        return f"{base}/login"

    def login_and_capture_secret(self, ctx) -> CaptureResult:  # pragma: no cover - live
        ctx.intercept(ENROLL_URL_SUBSTRING)
        ctx.page.goto(self.login_url)
        # The human completes the login form in the browser window; when the
        # service returns the enrolment payload, we parse it below.
        ctx.page.wait_for_url(re.compile(r".*/mfa/.*"), timeout=120_000)
        return self._parse_captured(ctx)

    def _parse_captured(self, ctx) -> CaptureResult:
        """Extract the secret from an intercepted enrolment response.

        Factored out so tests can exercise parsing without a live browser.
        """
        for response in ctx.captured_responses:
            if ENROLL_URL_SUBSTRING in response.get("url", ""):
                payload = _parse_body(response["body"])
                secret = payload.get("secret") or payload.get("otp_secret")
                if not secret:
                    continue
                params = TotpParams(
                    algorithm=str(payload.get("algorithm", "SHA1")).upper(),
                    digits=int(payload.get("digits", 6)),
                    period=int(payload.get("period", 30)),
                )
                session = None
                if payload.get("session_token"):
                    session = SessionData(
                        adapter_name=self.name,
                        blob={"session_token": payload["session_token"]},
                    )
                return CaptureResult(
                    secret_b32=secret,
                    params=params,
                    session=session,
                    issuer=str(payload.get("issuer", "")),
                )
        from core.errors import CaptureError

        raise CaptureError("The enrolment response did not contain a secret.")


def _parse_body(body: str) -> dict:
    try:
        return json.loads(body)
    except (ValueError, TypeError):
        return {}


ADAPTER = GenericTotpAdapter()
