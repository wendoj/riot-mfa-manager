"""RiotAdapter - capture a Riot Mobile MFA TOTP secret and support QR sign-in.

How it works (mirrors Riot's own mobile 2FA enrolment):

  1. The browser opens https://account.riotgames.com/ and the user signs in
     (username, password, and the email OTP Riot sends). The app never handles
     the credentials; the user types them in the window.
  2. We poll the browser cookie jar until the RSO session is live: `ssid` on
     auth.riotgames.com plus `a12l-csrf-prod` on account.riotgames.com.
  3. We read the account's MFA factors. If Riot Mobile 2FA is already on (an
     authenticator phone owns it), we turn it off with DELETE .../riotmobile,
     exactly as Riot's settings page does, so this app can take it over.
  4. POST .../mfa/v2/factors/riotmobile/enable returns the Base32 secret, and
     .../verify activates it with a code generated from that secret.
  5. The SSO cookies are returned as the session so QR sign-in works later
     without re-logging in.

CAPABILITIES: capture_secret, qr.

  - QR sign-in mints a fresh RSO access token from the stored SSO cookies
    (Riot rotates them on reauth, so the updated cookies are written back into
    the session blob and must be re-saved), then approves the pending QR login.

Push approval is out of scope: Riot requires registering an FCM device and a
push-receiver service, which this adapter does not implement.

LEGAL / ToS: automating Riot's login may violate Riot's Terms of Service and
can lead to account suspension. The app shows a one-time warning that the user
must acknowledge. Use only on an account you own. This adapter is enabled by default (see ENABLED below).
"""

from __future__ import annotations

import json
import time

from core.errors import CaptureError
from core.models import SessionData
from core.totp import TotpParams
from core.totp import generate as _totp_generate

from ..adapter import Capability, CaptureResult

# Enabled: the maintainer has opted in and accepts the ToS responsibility for a
# bundled Riot adapter. Automating Riot's login may violate Riot's Terms
# of Service and can lead to account suspension; the app shows a one-time
# warning the user must acknowledge.
ENABLED = True

ACCOUNT_HOME = "https://account.riotgames.com/"
ACCOUNT_HOST = "account.riotgames.com"
AUTH_HOST = "auth.riotgames.com"

ENABLE_MFA_URL = (
    "https://account.riotgames.com/api/mfa/v2/factors/riotmobile/enable"
)
VERIFY_MFA_URL = (
    "https://account.riotgames.com/api/mfa/v2/factors/riotmobile/verify"
)
MFA_FACTORS_URL = "https://account.riotgames.com/api/mfa/v2/factors"
RIOTMOBILE_FACTOR_URL = "https://account.riotgames.com/api/mfa/v2/factors/riotmobile"

# Riot's enable response carries the secret but no algorithm, and the factor
# stays verified:false until a generated code is POSTed to .../verify. Riot's
# own code uses SHA-256 (and a 320-bit secret), so we try that first and fall
# back to SHA-1, keeping whichever the verify call accepts.
VERIFY_ALGORITHMS = ("SHA256", "SHA1")
VERIFY_DEVICE_LABEL = "Riot MFA Manager"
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

    PARAMS = TotpParams(algorithm="SHA256", digits=6, period=30)

    def __init__(self, login_timeout: int = 600) -> None:
        self._login_timeout = login_timeout

    def login_and_capture_secret(self, ctx) -> CaptureResult:  # pragma: no cover
        page_tokens: list[str] = []
        ctx.page.on("request", lambda request: _record_csrf(request, page_tokens))

        ctx.page.goto(ACCOUNT_HOME, wait_until="commit")
        account_cookies, sso_cookies, cookie_csrf = self._wait_for_session(ctx)

        for name, value in account_cookies.items():
            ctx.http.cookies.set(name, value, domain=ACCOUNT_HOST)

        factors = self._get_json(ctx, MFA_FACTORS_URL, cookie_csrf)

        self._let_page_settle(ctx, page_tokens)
        candidates = _unique(page_tokens + [_meta_csrf(ctx.page), cookie_csrf])

        if _factor_enabled(factors, "riotmobile"):
            resp, _ = self._send(ctx, "delete", RIOTMOBILE_FACTOR_URL, candidates)
            if resp is None or resp.status_code >= 400:
                raise CaptureError(_disable_failure_message(resp))

        resp, csrf = self._send(ctx, "post", ENABLE_MFA_URL, candidates, data="{}")
        if resp is None or resp.status_code >= 400:
            raise CaptureError(
                _enable_failure_message(resp, email_on=_email_mfa_enabled(factors))
            )
        try:
            payload = resp.json()
        except ValueError:
            payload = None
        secret = _extract_secret(payload)
        if not secret:
            raise CaptureError(
                "Riot answered but sent no secret "
                f"(HTTP {resp.status_code}, {_shape(payload)}). Nothing was stored."
            )

        params = self._verify_factor(ctx, csrf, secret)

        session = SessionData(
            adapter_name=self.name,
            blob={"sso": sso_cookies, "csrf": csrf},
        )
        return CaptureResult(
            secret_b32=secret,
            params=params,
            session=session,
            issuer="Riot Games",
        )

    def turn_off_riot_mobile(self, ctx, session: SessionData | None) -> bool:  # pragma: no cover
        """Turn off Riot Mobile 2FA on the account, for when it's removed from the app.

        The stored SSO cookies are loaded into the browser first, so Riot usually
        signs straight in; if they've expired the user signs in in the window.
        Returns True if the factor was on and is now off, False if it was already
        off. Raises CaptureError if Riot refuses.
        """
        sso = ((session.blob or {}).get("sso") if session else None) or {}
        if sso:
            try:
                ctx.page.context.add_cookies(_sso_browser_cookies(sso))
            except Exception:
                pass  # fall back to a normal sign-in in the window

        page_tokens: list[str] = []
        ctx.page.on("request", lambda request: _record_csrf(request, page_tokens))
        ctx.page.goto(ACCOUNT_HOME, wait_until="commit")
        account_cookies, _, cookie_csrf = self._wait_for_session(
            ctx, outcome="2FA was not turned off"
        )
        for name, value in account_cookies.items():
            ctx.http.cookies.set(name, value, domain=ACCOUNT_HOST)

        factors = self._get_json(ctx, MFA_FACTORS_URL, cookie_csrf)
        if not _factor_enabled(factors, "riotmobile"):
            return False

        self._let_page_settle(ctx, page_tokens)
        candidates = _unique(page_tokens + [_meta_csrf(ctx.page), cookie_csrf])
        resp, _ = self._send(ctx, "delete", RIOTMOBILE_FACTOR_URL, candidates)
        if resp is None or resp.status_code >= 400:
            raise CaptureError(_turn_off_failure_message(resp))
        return True

    def _send(self, ctx, method, url, candidates, data=None):  # pragma: no cover
        """Call the account API from the browser, trying each CSRF token until one is accepted."""
        resp = None
        csrf = candidates[0] if candidates else None
        for csrf in candidates:
            kwargs = {"headers": _browser_api_headers(csrf)}
            if data is not None:
                kwargs["data"] = data
            resp = _BrowserResponse(getattr(ctx.page.request, method)(url, **kwargs))
            if not _is_csrf_rejection(resp):
                break
        return resp, csrf

    def _verify_factor(self, ctx, csrf, secret) -> TotpParams:  # pragma: no cover
        """Activate the factor by POSTing a generated code to .../verify.

        Riot leaves the factor verified:false after enable, so its codes are
        rejected at sign-in until one is confirmed here. The algorithm isn't in
        the enable response, so we try SHA-256 then SHA-1 and keep whichever
        Riot accepts; that algorithm is what the stored account then uses.
        """
        last = None
        for algorithm in VERIFY_ALGORITHMS:
            params = TotpParams(algorithm=algorithm, digits=6, period=30)
            code = _totp_generate(secret, params)
            last = _BrowserResponse(
                ctx.page.request.post(
                    VERIFY_MFA_URL,
                    headers=_browser_api_headers(csrf),
                    data=json.dumps({"otp": code, "device": VERIFY_DEVICE_LABEL}),
                )
            )
            if last.status_code < 400 and _verify_accepted(last):
                return params
        raise CaptureError(_verify_failure_message(last))

    def _wait_for_session(self, ctx, outcome: str = "nothing was stored"):  # pragma: no cover
        """Poll the browser cookie jar until the RSO session is live."""
        deadline = time.time() + self._login_timeout
        while time.time() < deadline:
            time.sleep(1.5)
            if ctx.page.is_closed():
                raise CaptureError(f"The sign-in window was closed; {outcome}.")
            try:
                cookies = ctx.page.context.cookies()
            except Exception:
                continue
            account = _jar_for_host(cookies, ACCOUNT_HOST)
            auth = _jar_for_host(cookies, AUTH_HOST)
            if auth.get("ssid") and account.get("a12l-csrf-prod"):
                sso = {k: auth[k] for k in SSO_COOKIE_NAMES if auth.get(k)}
                return account, sso, account["a12l-csrf-prod"]
        raise CaptureError(f"Login did not complete in time; {outcome}.")

    def _let_page_settle(self, ctx, page_tokens: list[str]) -> None:  # pragma: no cover
        """Give Riot's page time to make its own API calls so its CSRF token is seen."""
        if page_tokens or ctx.page.is_closed():
            return
        try:
            ctx.page.goto(ACCOUNT_HOME, wait_until="networkidle", timeout=15_000)
        except Exception:
            pass
        for _ in range(10):
            if page_tokens or ctx.page.is_closed():
                return
            ctx.page.wait_for_timeout(500)

    def _get_json(self, ctx, url, csrf):  # pragma: no cover
        resp = ctx.http.get(url, headers=_api_headers(csrf), timeout=15)
        resp.raise_for_status()
        return resp.json()

    def qr_sign_in(self, session: SessionData, payload: str) -> None:  # pragma: no cover
        """Approve a Riot QR login using the stored SSO cookies.

        Raises services.optional_ops.ReAuthRequired if the session is dead.
        """
        import requests

        from ..optional_ops import ReAuthRequired

        sso = (session.blob or {}).get("sso") or {}
        access_token = _mint_access_token(sso)
        if not access_token:
            raise ReAuthRequired(
                "Riot signed this account out. Remove it and add it again to use "
                "QR sign-in."
            )

        suuid, cluster = _parse_qr_login(payload)
        if not suuid or not cluster:
            raise CaptureError("That isn't a Riot sign-in QR code.")

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": _RSO_AUTH_UA,
        }
        info = requests.get(
            f"{RSO_AUTH_HOST}/api/v1/session/info?suuid={suuid}&cluster={cluster}",
            headers=headers,
            timeout=20,
        )
        if info.status_code == 404:
            raise CaptureError(
                "That QR code has expired. Refresh it on the sign-in screen and try again."
            )
        info.raise_for_status()
        approve = requests.post(
            f"{RSO_AUTH_HOST}/api/v1/session/authentication",
            headers=headers,
            json={"suuid": suuid, "cluster": cluster, "remember": True},
            timeout=20,
        )
        approve.raise_for_status()


def _browser_api_headers(csrf_token: str) -> dict:
    """API headers for requests sent from the browser, which supplies its own user agent."""
    headers = _api_headers(csrf_token)
    headers.pop("user-agent", None)
    return headers


def _record_csrf(request, tokens: list[str]) -> None:
    """Remember the CSRF token Riot's own page sends to its account API."""
    try:
        if ACCOUNT_HOST not in request.url:
            return
        headers = request.headers
        token = headers.get("csrf-token") or headers.get("x-csrf-token")
    except Exception:
        return
    if token and token not in tokens:
        tokens.append(token)


def _meta_csrf(page) -> str | None:  # pragma: no cover
    try:
        return page.evaluate(
            "() => document.querySelector('meta[name=\"csrf-token\"]')?.content || null"
        )
    except Exception:
        return None


def _unique(values) -> list[str]:
    seen: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.append(value)
    return seen


class _BrowserResponse:
    """Adapts a Playwright APIResponse to the status_code/json() shape used here."""

    def __init__(self, response) -> None:
        self.status_code = response.status
        self._response = response

    def json(self):
        try:
            return self._response.json()
        except Exception as exc:
            raise ValueError("not JSON") from exc


def _is_csrf_rejection(resp) -> bool:
    if resp.status_code != 403:
        return False
    try:
        body = resp.json()
    except ValueError:
        return False
    return isinstance(body, dict) and "csrf" in str(body.get("errorCode", "")).lower()


_ERROR_FIELDS = ("errorCode", "error_code", "error", "code", "message", "description")


def _error_details(resp) -> str:
    """Riot's short error fields from a response, never its whole body."""
    details = []
    try:
        body = resp.json()
    except ValueError:
        body = None
    if isinstance(body, dict):
        for field in _ERROR_FIELDS:
            value = body.get(field)
            if isinstance(value, (str, int)) and str(value).strip():
                details.append(f"{field}: {str(value)[:80]}")
    return "; ".join(details) or "no details"


def _disable_failure_message(resp) -> str:
    """Explain why the existing Riot Mobile 2FA couldn't be turned off."""
    if resp is None:
        return "Riot didn't answer the request to turn off the old Riot Mobile 2FA. Try again. Nothing was changed."
    reason = _error_details(resp)
    if resp.status_code in (401, 403):
        hint = "Riot wants a fresh sign-in before turning off Riot Mobile 2FA. Add the account again."
    elif resp.status_code == 429:
        hint = "Riot is rate-limiting requests. Wait a few minutes and try again."
    else:
        hint = "Riot Mobile 2FA is already on and Riot refused to turn it off. Turn it off in your Riot account, then add it again."
    return f"{hint} (HTTP {resp.status_code}, {reason}). Nothing was stored."


def _enable_failure_message(resp, email_on: bool = True) -> str:
    """Explain a rejected enable request using only Riot's error fields.

    Error responses never carry the secret, and only short, known error fields
    are echoed, so nothing sensitive reaches the UI.
    """
    if resp is None:
        return "Riot didn't answer the request to turn on Riot Mobile 2FA. Try again. Nothing was stored."
    reason = _error_details(resp)
    if resp.status_code == 409 or "already" in reason.lower():
        hint = "Riot Mobile 2FA is still on and couldn't be switched over. Try adding the account again."
    elif not email_on and resp.status_code in (400, 403, 422):
        hint = "Riot wants email 2FA on before Riot Mobile 2FA. Turn on email 2FA in your Riot account, then add it again."
    elif "csrf" in reason.lower():
        hint = "Riot didn't accept the security token from the sign-in page. Try again, and wait for your Riot account page to finish loading before closing anything."
    elif resp.status_code in (401, 403):
        hint = "Riot rejected the sign-in session. Try adding the account again."
    elif resp.status_code == 429:
        hint = "Riot is rate-limiting requests. Wait a few minutes and try again."
    else:
        hint = "Riot refused to turn on Riot Mobile 2FA."
    return f"{hint} (HTTP {resp.status_code}, {reason}). Nothing was stored."


def _verify_accepted(resp) -> bool:
    """True when Riot's verify call confirms the factor is now active."""
    try:
        body = resp.json()
    except ValueError:
        return True  # 2xx with no JSON body: treat as accepted.
    if isinstance(body, dict) and body.get("verified") is False:
        return False
    return True


def _verify_failure_message(resp) -> str:
    """Explain a rejected verify call using only Riot's error fields."""
    if resp is None:
        return "Riot didn't accept the activation code. Nothing was stored."
    details = []
    try:
        body = resp.json()
    except ValueError:
        body = None
    if isinstance(body, dict):
        for field in _ERROR_FIELDS:
            value = body.get(field)
            if isinstance(value, (str, int)) and str(value).strip():
                details.append(f"{field}: {str(value)[:80]}")
    reason = "; ".join(details) or "no details"
    if resp.status_code in (401, 403):
        hint = "Riot rejected the sign-in session. Try adding the account again."
    elif resp.status_code == 429:
        hint = "Riot is rate-limiting requests. Wait a few minutes and try again."
    else:
        hint = (
            "Riot didn't accept the activation code, so Riot Mobile 2FA wasn't "
            "turned on."
        )
    return f"{hint} (HTTP {resp.status_code}, {reason}). Nothing was stored."


def _extract_secret(payload) -> str | None:
    """Find the TOTP secret in Riot's enable response, whatever its shape.

    Accepts a top-level or nested "secret"-like key, or an otpauth:// URI.
    """
    import urllib.parse

    if isinstance(payload, str):
        if payload.startswith("otpauth://"):
            query = urllib.parse.parse_qs(urllib.parse.urlparse(payload).query)
            return query.get("secret", [None])[0]
        return None
    if isinstance(payload, dict):
        for key, value in payload.items():
            if isinstance(value, str) and "secret" in key.lower() and value.strip():
                return value.strip()
        for value in payload.values():
            found = _extract_secret(value)
            if found:
                return found
    if isinstance(payload, list):
        for value in payload:
            found = _extract_secret(value)
            if found:
                return found
    return None


def _shape(payload) -> str:
    """Describe a response's structure (keys only, never values)."""
    if isinstance(payload, dict):
        return "fields: " + (", ".join(sorted(map(str, payload))[:12]) or "none")
    if payload is None:
        return "not JSON"
    return f"a {type(payload).__name__}"


def _factor_enabled(factors, name: str) -> bool:
    """True when the factors list says `name` (email, riotmobile, ...) is on."""
    items = factors if isinstance(factors, list) else (factors or {}).get("factors", [])
    for factor in items:
        if isinstance(factor, dict) and factor.get("factor") == name:
            return factor.get("status") == "enabled"
    return False


def _email_mfa_enabled(factors) -> bool:
    return _factor_enabled(factors, "email")


def _sso_browser_cookies(sso: dict) -> list[dict]:
    """Stored SSO cookies in the shape the browser's add_cookies() takes."""
    return [
        {
            "name": name,
            "value": value,
            "domain": AUTH_HOST,
            "path": "/",
            "secure": True,
            "httpOnly": True,
            "sameSite": "None",
        }
        for name, value in sso.items()
        if name in SSO_COOKIE_NAMES and value
    ]


def _turn_off_failure_message(resp) -> str:
    """Explain why Riot Mobile 2FA couldn't be turned off when removing an account."""
    if resp is None:
        return "Riot didn't answer the request to turn off Riot Mobile 2FA. Try again."
    reason = _error_details(resp)
    if resp.status_code in (401, 403):
        hint = "Riot wants a fresh sign-in before turning off Riot Mobile 2FA. Try again and sign in in the window."
    elif resp.status_code == 429:
        hint = "Riot is rate-limiting requests. Wait a few minutes and try again."
    else:
        hint = "Riot refused to turn off Riot Mobile 2FA."
    return f"{hint} (HTTP {resp.status_code}, {reason})."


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


def _mint_access_token(sso_cookies: dict):  # pragma: no cover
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
