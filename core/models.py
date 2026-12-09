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


@dataclass(frozen=True)
class RankInfo:
    """A player's current competitive standing, for display only."""

    tier: int  # Riot's tier number (0 = Unranked)
    tier_name: str  # e.g. "Gold 2", "Radiant", "Unranked"
    rr: int = 0  # ranked rating within the tier, 0..100

    def label(self) -> str:
        """One short line for the card, e.g. 'Gold 2 · 45 RR'."""
        if self.tier <= 0:
            return self.tier_name
        return f"{self.tier_name} · {self.rr} RR"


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
