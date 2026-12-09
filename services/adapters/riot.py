"""RiotAdapter — capture a Riot Mobile MFA TOTP secret and support QR sign-in.

How it works (mirrors Riot's own mobile 2FA enrolment):

  1. The browser opens https://account.riotgames.com/ and the user signs in
     (username, password, and the email OTP Riot sends). The app never handles
     the credentials; the user types them in the window (R4.3).
  2. We poll the browser cookie jar until the RSO session is live: `ssid` on
     auth.riotgames.com plus `a12l-csrf-prod` on account.riotgames.com.
  3. Using those cookies via Requests, we confirm email MFA is enabled, then
     POST .../mfa/v2/factors/riotmobile/enable, which returns the Base32 secret.
  4. The SSO cookies are returned as the session so QR sign-in works later
     without re-logging in.

CAPABILITIES: capture_secret, qr.

  - QR sign-in mints a fresh RSO access token from the stored SSO cookies
    (Riot rotates them on reauth, so the updated cookies are written back into
    the session blob and must be re-saved), then approves the pending QR login.

Push is NOT declared. Riot push approval requires registering an FCM device and
running a push-receiver service; that is out of this adapter's scope. Codes,
capture, and QR sign-in all work without it.

LEGAL / ToS: automating Riot's login may violate Riot's Terms of Service and
can lead to account suspension. The app shows a one-time warning that the user
must acknowledge (R10.1). Use only on an account you own, with email MFA already
enabled. This adapter is enabled by default (see ENABLED below).
"""

from __future__ import annotations

import time

from core.errors import CaptureError
from core.models import SessionData
from core.totp import TotpParams

from ..adapter import Capability, CaptureResult

# Enabled: the maintainer has opted in and accepts the ToS responsibility for a
# bundled Riot adapter (R10.3). Automating Riot's login may violate Riot's Terms
# of Service and can lead to account suspension; the app shows a one-time
# warning the user must acknowledge (R10.1).
ENABLED = True

ACCOUNT_HOME = "https://account.riotgames.com/"
ACCOUNT_HOST = "account.riotgames.com"
AUTH_HOST = "auth.riotgames.com"

ENABLE_MFA_URL = (
    "https://account.riotgames.com/api/mfa/v2/factors/riotmobile/enable"
)
MFA_FACTORS_URL = "https://account.riotgames.com/api/mfa/v2/factors"
RSO_AUTHORIZE_URL = "https://auth.riotgames.com/api/v1/authorization"
RSO_AUTH_HOST = "https://authenticate.riotgames.com"

SSO_COOKIE_NAMES = ("ssid", "clid", "csid", "tdid", "sub", "ccid", "asid")

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/150.0.0.0 Safari/537.36"
)
_RSO_AUTH_UA = (
    "RiotGamesApi/26.3.0.0 rso-authenticator "
    "(Android;12.31;SKQ1.211019.001 test-keys;) ritoplus/5.3.0"
)
_REAUTH_BODY = {
    "client_id": "ritoplus",
    "nonce": "1",
    "redirect_uri": "http://localhost/redirect",
    "response_type": "token id_token",
    "scope": "openid account link ban lol summoner offline_access "
    "riot://riot.authenticator/session.auth",
}


def _api_headers(csrf_token: str) -> dict:
    return {
        "accept": "application/json",
        "content-type": "application/json",
        "csrf-token": csrf_token,
        "origin": "https://account.riotgames.com",
        "referer": "https://account.riotgames.com/",
        "user-agent": _USER_AGENT,
    }


class RiotAdapter:
    name = "riot"
    capabilities = {Capability.CAPTURE_SECRET, Capability.QR}

    # Riot Mobile MFA is SHA-1 / 6 digits / 30s.
    PARAMS = TotpParams(algorithm="SHA1", digits=6, period=30)

    def __init__(self, login_timeout: int = 600) -> None:
        self._login_timeout = login_timeout

    # --- capture (R4) ---

    def login_and_capture_secret(self, ctx) -> CaptureResult:  # pragma: no cover - live
        ctx.page.goto(ACCOUNT_HOME, wait_until="commit")
        account_cookies, sso_cookies, csrf = self._wait_for_session(ctx)

        # Seed the Requests session with the account cookies for the API calls.
        for name, value in account_cookies.items():
            ctx.http.cookies.set(name, value, domain=ACCOUNT_HOST)

        factors = self._get_json(ctx, MFA_FACTORS_URL, csrf)
        if not _email_mfa_enabled(factors):
            raise CaptureError(
                "Enable email 2FA on this Riot account first, then add it here."
            )

        resp = ctx.http.post(ENABLE_MFA_URL, headers=_api_headers(csrf), timeout=15)
        if resp.status_code >= 400:
            raise CaptureError(
                "Riot did not return a secret. Riot Mobile MFA may already be "
                "enabled on this account; disable it, then re-add."
            )
        try:
            secret = resp.json().get("secret")
        except ValueError:
            secret = None
        if not secret:
            raise CaptureError(
                "Riot did not return a secret. Riot Mobile MFA may already be "
                "enabled on this account; disable it, then re-add."
            )

        session = SessionData(
            adapter_name=self.name,
            blob={"sso": sso_cookies, "csrf": csrf},
        )
        return CaptureResult(
            secret_b32=secret,
            params=self.PARAMS,
            session=session,
            issuer="Riot Games",
        )

    def _wait_for_session(self, ctx):  # pragma: no cover - live
        """Poll the browser cookie jar until the RSO session is live."""
        deadline = time.time() + self._login_timeout
        while time.time() < deadline:
            time.sleep(1.5)
            try:
                cookies = ctx.page.context.cookies()
            except Exception:
                continue
            account = _jar_for_host(cookies, ACCOUNT_HOST)
            auth = _jar_for_host(cookies, AUTH_HOST)
            if auth.get("ssid") and account.get("a12l-csrf-prod"):
                sso = {k: auth[k] for k in SSO_COOKIE_NAMES if auth.get(k)}
                return account, sso, account["a12l-csrf-prod"]
        raise CaptureError("Login did not complete in time; nothing was stored.")

    def _get_json(self, ctx, url, csrf):  # pragma: no cover - live
        resp = ctx.http.get(url, headers=_api_headers(csrf), timeout=15)
        resp.raise_for_status()
        return resp.json()

    # --- QR sign-in (R9) ---

    def qr_sign_in(self, session: SessionData, payload: str) -> None:  # pragma: no cover
        """Approve a Riot QR login using the stored SSO cookies.

        Raises services.optional_ops.ReAuthRequired if the session is dead.
        """
        import requests

        from ..optional_ops import ReAuthRequired

        sso = (session.blob or {}).get("sso") or {}
        access_token = _mint_access_token(sso)
        if not access_token:
            # Riot may have rotated cookies; persist whatever is left and signal.
            raise ReAuthRequired("Riot session expired; sign in again.")

        suuid, cluster = _parse_qr_login(payload)
        if not suuid or not cluster:
            raise CaptureError("That QR payload is not a Riot sign-in code.")

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": _RSO_AUTH_UA,
        }
        # Confirm the pending request, then approve it.
        info = requests.get(
            f"{RSO_AUTH_HOST}/api/v1/session/info?suuid={suuid}&cluster={cluster}",
            headers=headers,
            timeout=20,
        )
        if info.status_code == 404:
            raise ReAuthRequired("That QR login request is no longer pending.")
        info.raise_for_status()
        approve = requests.post(
            f"{RSO_AUTH_HOST}/api/v1/session/authentication",
            headers=headers,
            json={"suuid": suuid, "cluster": cluster, "remember": True},
            timeout=20,
        )
        approve.raise_for_status()


# --- module-level helpers (pure; unit-testable without a browser) ---

def _email_mfa_enabled(factors) -> bool:
    items = factors if isinstance(factors, list) else (factors or {}).get("factors", [])
    for factor in items:
        if isinstance(factor, dict) and factor.get("factor") == "email":
            return factor.get("status") == "enabled"
    return False


def _domain_matches(cookie_domain: str, host: str) -> bool:
    domain = (cookie_domain or "").lstrip(".")
    return bool(domain) and (host == domain or host.endswith("." + domain))


def _jar_for_host(cookies, host: str) -> dict:
    relevant = [c for c in cookies if _domain_matches(c.get("domain", ""), host)]
    relevant.sort(key=lambda c: len(c.get("domain", "").lstrip(".")))
    jar: dict = {}
    for cookie in relevant:
        jar[cookie["name"]] = cookie["value"]
    return jar


def _parse_qr_login(text: str):
    import urllib.parse

    text = (text or "").strip()
    if text.startswith("http"):
        query = urllib.parse.parse_qs(urllib.parse.urlparse(text).query)
        return query.get("suuid", [None])[0], query.get("cluster", [None])[0]
    if ":" in text:
        suuid, cluster = text.split(":", 1)
        return suuid.strip(), cluster.strip()
    return None, None


def _mint_access_token(sso_cookies: dict):  # pragma: no cover - live network
    """Mint a fresh RSO access token from stored SSO cookies.

    Returns the token, or None if the session has expired. Riot rotates the SSO
    cookies on reauth; the new values are written back into `sso_cookies` so the
    caller can persist them.
    """
    import re

    import requests

    if not sso_cookies or not sso_cookies.get("ssid"):
        return None
    session = requests.Session()
    for name, value in sso_cookies.items():
        if value:
            session.cookies.set(name, value, domain=AUTH_HOST)
    resp = session.post(
        RSO_AUTHORIZE_URL,
        json=_REAUTH_BODY,
        headers={"Content-Type": "application/json", "User-Agent": _USER_AGENT},
        timeout=20,
        allow_redirects=False,
    )
    resp.raise_for_status()
    data = resp.json()
    if data.get("type") != "response":
        return None
    for cookie in resp.cookies:
        if cookie.name in SSO_COOKIE_NAMES and cookie.value:
            sso_cookies[cookie.name] = cookie.value
    uri = (((data.get("response") or {}).get("parameters") or {}).get("uri")) or ""
    match = re.search(r"access_token=([^&]+)", uri)
    return match.group(1) if match else None


def get_adapter():
    """Registered by the default registry when ENABLED (the shipped default)."""
    if not ENABLED:
        return None
    return RiotAdapter()
