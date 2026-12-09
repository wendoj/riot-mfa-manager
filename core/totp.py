"""TOTP engine (RFC 6238).

Pure functions over an account's parameters. Holds no state and no secret
beyond the call. Uses the host system clock and performs no time correction
(R2.6).
"""

from __future__ import annotations

import base64
import time
from dataclasses import dataclass
from urllib.parse import parse_qs, unquote, urlsplit

import pyotp

from .errors import InvalidSecretError

VALID_ALGORITHMS = ("SHA1", "SHA256")
MIN_DIGITS = 6
MAX_DIGITS = 8
DEFAULT_PERIOD = 30


@dataclass(frozen=True)
class TotpParams:
    """TOTP parameters for one account."""

    algorithm: str = "SHA1"  # "SHA1" | "SHA256"
    digits: int = 6  # 6..8
    period: int = DEFAULT_PERIOD  # seconds

    def __post_init__(self) -> None:
        algorithm = self.algorithm.upper()
        if algorithm not in VALID_ALGORITHMS:
            raise InvalidSecretError(
                f"Unsupported algorithm; expected one of {', '.join(VALID_ALGORITHMS)}."
            )
        # Normalise the stored algorithm to upper case.
        object.__setattr__(self, "algorithm", algorithm)
        if not (MIN_DIGITS <= self.digits <= MAX_DIGITS):
            raise InvalidSecretError(
                f"Digits must be between {MIN_DIGITS} and {MAX_DIGITS}."
            )
        if self.period <= 0:
            raise InvalidSecretError("Period must be a positive number of seconds.")


@dataclass(frozen=True)
class ParsedOtpauth:
    """The fields parsed from an otpauth:// URI."""

    label: str
    issuer: str
    secret: str
    params: TotpParams


def _pyotp_digest(algorithm: str):
    import hashlib

    return {"SHA1": hashlib.sha1, "SHA256": hashlib.sha256}[algorithm]


def normalise_base32(raw: str) -> str:
    """Strip spaces and padding, upper-case, and validate as Base32.

    Raises InvalidSecretError on non-Base32 input (R3.2).
    """
    if raw is None:
        raise InvalidSecretError("Secret must not be empty.")
    compact = "".join(raw.split()).replace("-", "").upper()
    compact = compact.rstrip("=")
    if not compact:
        raise InvalidSecretError("Secret must not be empty.")
    # Base32 alphabet is A-Z and 2-7.
    allowed = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567")
    if any(ch not in allowed for ch in compact):
        raise InvalidSecretError("Secret is not valid Base32.")
    # Validate decodability with correct padding.
    padded = compact + "=" * (-len(compact) % 8)
    try:
        base64.b32decode(padded, casefold=False)
    except (ValueError, Exception) as exc:  # noqa: BLE001 - normalise all to InvalidSecret
        raise InvalidSecretError("Secret is not valid Base32.") from exc
    return compact


def generate(secret_b32: str, params: TotpParams, at: float | None = None) -> str:
    """Generate the current TOTP code for the given secret and parameters."""
    secret = normalise_base32(secret_b32)
    totp = pyotp.TOTP(
        secret,
        digits=params.digits,
        digest=_pyotp_digest(params.algorithm),
        interval=params.period,
    )
    timestamp = time.time() if at is None else at
    return totp.at(timestamp)


def seconds_remaining(params: TotpParams, at: float | None = None) -> float:
    """Seconds left in the current period, in (0, period]."""
    timestamp = time.time() if at is None else at
    elapsed = timestamp % params.period
    remaining = params.period - elapsed
    # When exactly on a boundary, a full period remains.
    if remaining <= 0:
        remaining = float(params.period)
    return remaining


def parse_otpauth_uri(uri: str) -> ParsedOtpauth:
    """Parse an otpauth://totp/ URI into label, issuer, secret, and params (R3.4)."""
    if not uri or not isinstance(uri, str):
        raise InvalidSecretError("Not an otpauth:// URI.")
    parts = urlsplit(uri)
    if parts.scheme.lower() != "otpauth":
        raise InvalidSecretError("Not an otpauth:// URI.")
    if parts.netloc.lower() != "totp":
        raise InvalidSecretError("Only otpauth://totp/ URIs are supported.")

    query = parse_qs(parts.query)

    def first(key: str) -> str | None:
        values = query.get(key)
        return values[0] if values else None

    secret_raw = first("secret")
    if not secret_raw:
        raise InvalidSecretError("otpauth:// URI is missing the secret parameter.")
    secret = normalise_base32(secret_raw)

    # Label path is "/Issuer:Account" or "/Account"; leading slash already stripped by path.
    label_path = unquote(parts.path.lstrip("/"))
    issuer_from_label = ""
    label = label_path
    if ":" in label_path:
        issuer_from_label, label = label_path.split(":", 1)
        label = label.strip()
        issuer_from_label = issuer_from_label.strip()

    issuer = first("issuer") or issuer_from_label or ""

    algorithm = (first("algorithm") or "SHA1").upper()
    if algorithm not in VALID_ALGORITHMS:
        raise InvalidSecretError(
            f"Unsupported algorithm in URI; expected one of {', '.join(VALID_ALGORITHMS)}."
        )
    try:
        digits = int(first("digits") or MIN_DIGITS)
        period = int(first("period") or DEFAULT_PERIOD)
    except ValueError as exc:
        raise InvalidSecretError("Invalid digits or period in otpauth:// URI.") from exc

    params = TotpParams(algorithm=algorithm, digits=digits, period=period)
    return ParsedOtpauth(label=label, issuer=issuer, secret=secret, params=params)
