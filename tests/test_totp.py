"""TOTP engine tests, including RFC 6238 test vectors."""

from __future__ import annotations

import base64

import pytest

from core.errors import InvalidSecretError
from core.totp import (
    DEFAULT_PERIOD,
    TotpParams,
    generate,
    normalise_base32,
    parse_otpauth_uri,
    seconds_remaining,
)

# RFC 6238 Appendix B uses the ASCII seed "12345678901234567890" (and a 32-byte
# variant for SHA-256). The published codes are 8 digits, period 30.
SEED_SHA1_ASCII = b"12345678901234567890"
SEED_SHA256_ASCII = b"12345678901234567890123456789012"


def _b32(raw: bytes) -> str:
    return base64.b32encode(raw).decode("ascii")


# (unix_time, expected_8_digit_code) from RFC 6238 Appendix B.
RFC_SHA1_VECTORS = [
    (59, "94287082"),
    (1111111109, "07081804"),
    (1111111111, "14050471"),
    (1234567890, "89005924"),
    (2000000000, "69279037"),
    (20000000000, "65353130"),
]

RFC_SHA256_VECTORS = [
    (59, "46119246"),
    (1111111109, "68084774"),
    (1111111111, "67062674"),
    (1234567890, "91819424"),
    (2000000000, "90698825"),
    (20000000000, "77737706"),
]


@pytest.mark.parametrize("unix_time, expected", RFC_SHA1_VECTORS)
def test_rfc6238_sha1(unix_time, expected):
    params = TotpParams(algorithm="SHA1", digits=8, period=30)
    assert generate(_b32(SEED_SHA1_ASCII), params, at=unix_time) == expected


@pytest.mark.parametrize("unix_time, expected", RFC_SHA256_VECTORS)
def test_rfc6238_sha256(unix_time, expected):
    params = TotpParams(algorithm="SHA256", digits=8, period=30)
    assert generate(_b32(SEED_SHA256_ASCII), params, at=unix_time) == expected


@pytest.mark.parametrize("digits", [6, 7, 8])
def test_digit_counts(digits):
    params = TotpParams(algorithm="SHA1", digits=digits, period=30)
    code = generate(_b32(SEED_SHA1_ASCII), params, at=59)
    assert len(code) == digits
    # The 8-digit RFC value for t=59 is 94287082; shorter outputs are its suffix.
    assert code == "94287082"[-digits:]


@pytest.mark.parametrize("period", [15, 45, 60])
def test_non_default_periods(period):
    params = TotpParams(algorithm="SHA1", digits=6, period=period)
    # Two times within the same window produce the same code.
    code_a = generate(_b32(SEED_SHA1_ASCII), params, at=0)
    code_b = generate(_b32(SEED_SHA1_ASCII), params, at=period - 1)
    assert code_a == code_b
    # The next window differs (overwhelmingly likely; stable vector).
    code_c = generate(_b32(SEED_SHA1_ASCII), params, at=period)
    assert code_c != code_a or period == 0


def test_seconds_remaining_within_range():
    params = TotpParams(period=30)
    assert seconds_remaining(params, at=0) == 30
    assert seconds_remaining(params, at=10) == 20
    assert 0 < seconds_remaining(params, at=29.5) <= 30


def test_invalid_params_rejected():
    with pytest.raises(InvalidSecretError):
        TotpParams(algorithm="MD5")
    with pytest.raises(InvalidSecretError):
        TotpParams(digits=5)
    with pytest.raises(InvalidSecretError):
        TotpParams(digits=9)
    with pytest.raises(InvalidSecretError):
        TotpParams(period=0)


# --- normalise_base32 ---

@pytest.mark.parametrize(
    "raw, expected",
    [
        ("JBSWY3DPEHPK3PXP", "JBSWY3DPEHPK3PXP"),
        ("jbswy3dpehpk3pxp", "JBSWY3DPEHPK3PXP"),
        ("JBSW Y3DP EHPK 3PXP", "JBSWY3DPEHPK3PXP"),
        ("JBSW-Y3DP-EHPK-3PXP", "JBSWY3DPEHPK3PXP"),
        ("JBSWY3DPEHPK3PXP====", "JBSWY3DPEHPK3PXP"),
    ],
)
def test_normalise_valid(raw, expected):
    assert normalise_base32(raw) == expected


@pytest.mark.parametrize("raw", ["", "   ", "0189!", "ABC1", "not base32"])
def test_normalise_invalid(raw):
    with pytest.raises(InvalidSecretError):
        normalise_base32(raw)


# --- parse_otpauth_uri ---

def test_parse_otpauth_full():
    uri = (
        "otpauth://totp/ACME%20Co:alice@example.com"
        "?secret=JBSWY3DPEHPK3PXP&issuer=ACME%20Co&algorithm=SHA256&digits=7&period=45"
    )
    parsed = parse_otpauth_uri(uri)
    assert parsed.label == "alice@example.com"
    assert parsed.issuer == "ACME Co"
    assert parsed.secret == "JBSWY3DPEHPK3PXP"
    assert parsed.params.algorithm == "SHA256"
    assert parsed.params.digits == 7
    assert parsed.params.period == 45


def test_parse_otpauth_defaults():
    uri = "otpauth://totp/alice?secret=JBSWY3DPEHPK3PXP"
    parsed = parse_otpauth_uri(uri)
    assert parsed.label == "alice"
    assert parsed.issuer == ""
    assert parsed.params.algorithm == "SHA1"
    assert parsed.params.digits == 6
    assert parsed.params.period == DEFAULT_PERIOD


def test_parse_otpauth_issuer_from_label():
    uri = "otpauth://totp/GitHub:alice?secret=JBSWY3DPEHPK3PXP"
    parsed = parse_otpauth_uri(uri)
    assert parsed.issuer == "GitHub"
    assert parsed.label == "alice"


@pytest.mark.parametrize(
    "uri",
    [
        "",
        "https://example.com",
        "otpauth://hotp/alice?secret=JBSWY3DPEHPK3PXP",  # hotp unsupported
        "otpauth://totp/alice",  # missing secret
        "otpauth://totp/alice?secret=notbase32!",  # bad secret
        "otpauth://totp/alice?secret=JBSWY3DPEHPK3PXP&digits=x",  # bad digits
    ],
)
def test_parse_otpauth_invalid(uri):
    with pytest.raises(InvalidSecretError):
        parse_otpauth_uri(uri)
