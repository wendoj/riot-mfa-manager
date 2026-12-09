"""Data models shared across the core and the UI.

`AccountMeta` is stored in cleartext in the vault file; `Account.secret_b32`
and `SessionData` only ever exist in memory or encrypted on disk.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class AccountMeta:
    """Cleartext account metadata (no secret)."""

    id: str
    label: str
    issuer: str
    algorithm: str
    digits: int
    period: int
    capabilities: list[str] = field(default_factory=list)


@dataclass
class SessionData:
    """Opaque per-adapter cookies/tokens, stored encrypted."""

    adapter_name: str
    blob: dict


@dataclass
class Account:
    """Metadata plus the plaintext secret; only exists in memory."""

    meta: AccountMeta
    secret_b32: str
    session: SessionData | None = None


@dataclass
class AccountView:
    """What the UI renders: metadata plus the live code and countdown."""

    meta: AccountMeta
    code: str
    seconds_remaining: float


@dataclass
class CodeView:
    """A single account's current code and seconds remaining."""

    code: str
    seconds_remaining: float
