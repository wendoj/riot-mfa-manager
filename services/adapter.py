"""The ServiceAdapter protocol and its supporting types.

Adapters never import Qt and never touch the vault. They receive a browser/HTTP
context and return a plain secret plus an optional session; AccountManager stores
them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol, runtime_checkable

from core.models import SessionData
from core.totp import TotpParams


class Capability(Enum):
    CAPTURE_SECRET = "capture_secret"
    PUSH = "push"
    QR = "qr"


@dataclass
class CaptureResult:
    """What an adapter returns from login_and_capture_secret."""

    secret_b32: str
    params: TotpParams = field(default_factory=TotpParams)
    session: SessionData | None = None
    issuer: str = ""


@dataclass
class PushRegistration:
    adapter_name: str
    data: dict[str, Any]


@dataclass
class PushEvent:
    adapter_name: str
    event_id: str
    detail: dict[str, Any]


@runtime_checkable
class ServiceAdapter(Protocol):
    """A pluggable service adapter.

    `name` and `capabilities` are required. The methods matching each declared
    capability must exist (checked by the contract tests):
      - CAPTURE_SECRET -> login_and_capture_secret
      - PUSH           -> register_push, poll_push, respond_push
      - QR             -> qr_sign_in
    """

    name: str
    capabilities: set[Capability]

    def login_and_capture_secret(self, ctx: "BrowserContext") -> CaptureResult: ...


# Imported lazily to avoid a hard browser dependency at import time.
if False:  # pragma: no cover - typing only
    from .browser import BrowserContext  # noqa: F401
else:
    BrowserContext = Any  # type: ignore
