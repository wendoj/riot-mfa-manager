"""Fetch a Valorant account's current competitive rank from its stored session.

Display only. Given the SSO cookies the Riot adapter already saves, this:

  1. Re-auths to the Valorant web client to mint a fresh access token + id token.
  2. Requests an entitlements token.
  3. Reads the account's region from Riot's geo service (via the id token).
  4. Looks up the live Riot client version (valorant-api.com, no account data).
  5. GETs pd.{shard}.a.pvp.net/mmr/v1/players/{puuid} and reads the tier + RR.

Every network failure returns None so the authenticator never breaks over a
rank that couldn't be loaded. Nothing here is persisted; the window saves the
last rank it showed (see Vault.set_cached_rank) so it can show it straight away
next launch. No account identity (email, name) is ever sent off Riot's own
hosts; the one third-party call (the client version) carries no account data.
"""

from __future__ import annotations

import base64
import json

from core.models import RankInfo

AUTHORIZE_URL = "https://auth.riotgames.com/api/v1/authorization"
ENTITLEMENTS_URL = "https://entitlements.auth.riotgames.com/api/token/v1"
GEO_URL = "https://riot-geo.pas.si.riotgames.com/pas/v1/product/valorant"
VERSION_URL = "https://valorant-api.com/v1/version"

AUTH_HOST = "auth.riotgames.com"
SSO_COOKIE_NAMES = ("ssid", "clid", "csid", "tdid", "sub", "ccid", "asid")

_VALORANT_REAUTH_BODY = {
    "client_id": "play-valorant-web-prod",
    "nonce": "1",
    "redirect_uri": "https://playvalorant.com/opt_in",
    "response_type": "token id_token",
    "scope": "account openid",
}

# A plain PC/Windows client platform; Riot accepts the base64 of this JSON.
_CLIENT_PLATFORM_JSON = {
    "platformType": "PC",
    "platformOS": "Windows",
    "platformOSVersion": "10.0.19042.1.256.64bit",
    "platformChipset": "Unknown",
}

# Riot tier numbers → names. 0..2 are unused/unranked placeholders; 3 starts Iron.
_DIVISIONS = ("Iron", "Bronze", "Silver", "Gold", "Platinum", "Diamond", "Ascendant")
_TIER_NAMES: dict[int, str] = {0: "Unranked", 1: "Unranked", 2: "Unranked"}
for _i, _name in enumerate(_DIVISIONS):
    for _sub in (1, 2, 3):
        _TIER_NAMES[3 + _i * 3 + (_sub - 1)] = f"{_name} {_sub}"
_TIER_NAMES[24] = "Immortal 1"
_TIER_NAMES[25] = "Immortal 2"
_TIER_NAMES[26] = "Immortal 3"
_TIER_NAMES[27] = "Radiant"

# region (from geo affinities) → the pd shard that serves its MMR.
_SHARD_FOR_REGION = {
    "na": "na",
    "latam": "na",
    "br": "na",
    "eu": "eu",
    "ap": "ap",
    "kr": "kr",
}
# Every shard, so a mis-detected region still finds the account's rank.
ALL_SHARDS = ("eu", "na", "ap", "kr")

_version_cache: str | None = None


def client_platform() -> str:
    """The X-Riot-ClientPlatform header value: base64 of the platform JSON."""
    raw = json.dumps(_CLIENT_PLATFORM_JSON).encode("utf-8")
    return base64.b64encode(raw).decode("ascii")


def tier_name(tier: int) -> str:
    """Name for a Riot competitive tier number (falls back to Unranked)."""
    return _TIER_NAMES.get(int(tier), "Unranked")


def shard_for_region(region: str) -> str:
    """The pd shard for a geo region; unknown regions fall back to 'na'."""
    return _SHARD_FOR_REGION.get((region or "").lower(), "na")


def decode_jwt_payload(token: str) -> dict:
    """Decode a JWT's payload without verifying it (we only read our own token)."""
    parts = (token or "").split(".")
    if len(parts) < 2:
        return {}
    segment = parts[1]
    padded = segment + "=" * (-len(segment) % 4)
    try:
        raw = base64.urlsafe_b64decode(padded)
        return json.loads(raw.decode("utf-8"))
    except (ValueError, json.JSONDecodeError):
        return {}


def parse_mmr(data: dict) -> tuple[int, int]:
    """Read the current tier number and ranked rating from an MMR response.

    Prefers the latest competitive update; falls back to this season's skill.
    Returns (tier, rr); (0, 0) when nothing ranked is present.
    """
    if not isinstance(data, dict):
        return 0, 0
    latest = data.get("LatestCompetitiveUpdate")
    if isinstance(latest, dict):
        tier = int(latest.get("TierAfterUpdate") or 0)
        rr = int(latest.get("RankedRatingAfterUpdate") or 0)
        if tier > 0:
            return tier, rr
    skills = (((data.get("QueueSkills") or {}).get("competitive") or {})
              .get("SeasonalInfoBySeason") or {})
    best_tier, best_rr = 0, 0
    if isinstance(skills, dict):
        for info in skills.values():
            if not isinstance(info, dict):
                continue
            tier = int(info.get("CompetitiveTier") or 0)
            if tier >= best_tier:
                best_tier = tier
                best_rr = int(info.get("RankedRating") or 0)
    return best_tier, best_rr


def _session_from_sso(sso_cookies: dict):  # pragma: no cover - network
    import requests

    session = requests.Session()
    for name in SSO_COOKIE_NAMES:
        value = sso_cookies.get(name)
        if value:
            session.cookies.set(name, value, domain=AUTH_HOST)
    return session


def _reauth_tokens(session) -> tuple[str | None, str | None]:  # pragma: no cover - network
    """Mint (access_token, id_token) from the SSO session, or (None, None)."""
    import re

    resp = session.post(
        AUTHORIZE_URL,
        json=_VALORANT_REAUTH_BODY,
        headers={"Content-Type": "application/json"},
        timeout=20,
        allow_redirects=False,
    )
    resp.raise_for_status()
    data = resp.json()
    if data.get("type") != "response":
        return None, None
    uri = (((data.get("response") or {}).get("parameters") or {}).get("uri")) or ""
    access = re.search(r"access_token=([^&]+)", uri)
    ident = re.search(r"id_token=([^&]+)", uri)
    return (
        access.group(1) if access else None,
        ident.group(1) if ident else None,
    )


def _client_version(session) -> str:  # pragma: no cover - network
    global _version_cache
    if _version_cache:
        return _version_cache
    resp = session.get(VERSION_URL, timeout=15)
    resp.raise_for_status()
    _version_cache = (resp.json().get("data") or {}).get("riotClientVersion") or ""
    return _version_cache


def fetch_rank(sso_cookies: dict) -> RankInfo | None:  # pragma: no cover - network
    """Best-effort current Valorant rank for the account; None on any failure."""
    if not sso_cookies or not sso_cookies.get("ssid"):
        return None
    try:
        session = _session_from_sso(sso_cookies)
        access_token, id_token = _reauth_tokens(session)
        if not access_token:
            return None

        puuid = decode_jwt_payload(access_token).get("sub")
        if not puuid:
            return None

        ent = session.post(
            ENTITLEMENTS_URL,
            json={},
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            },
            timeout=20,
        )
        ent.raise_for_status()
        entitlements = ent.json().get("entitlements_token")
        if not entitlements:
            return None

        region = ""
        if id_token:
            geo = session.put(
                GEO_URL,
                json={"id_token": id_token},
                headers={
                    "Authorization": f"Bearer {id_token}",
                    "Content-Type": "application/json",
                },
                timeout=20,
            )
            if geo.ok:
                affinities = decode_jwt_payload(geo.text).get("affinities") or {}
                region = affinities.get("live") or ""

        headers = {
            "Authorization": f"Bearer {access_token}",
            "X-Riot-Entitlements-JWT": entitlements,
            "X-Riot-ClientPlatform": client_platform(),
            "X-Riot-ClientVersion": _client_version(session),
        }
        # Try the detected shard first, then the rest; keep the highest tier found.
        primary = shard_for_region(region)
        shards = [primary] + [s for s in ALL_SHARDS if s != primary]
        best_tier, best_rr = 0, 0
        for shard in shards:
            mmr = session.get(
                f"https://pd.{shard}.a.pvp.net/mmr/v1/players/{puuid}",
                headers=headers,
                timeout=20,
            )
            if not mmr.ok:
                continue
            tier, rr = parse_mmr(mmr.json())
            if tier > best_tier:
                best_tier, best_rr = tier, rr
            if region and shard == primary and tier > 0:
                break  # trusted region gave a rank; no need to probe others
        return RankInfo(tier=best_tier, tier_name=tier_name(best_tier), rr=best_rr)
    except Exception:
        return None
