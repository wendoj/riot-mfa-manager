"""Account manager: the single façade the UI calls.

Coordinates the vault and the TOTP engine, and (for web login) the service
layer via an injected AdapterRunner so the core stays free of browser imports.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Callable

from . import totp as totp_engine
from .adapter_runner import AdapterRunner
from .errors import SessionExpiredError
from .models import Account, AccountMeta, AccountView, CodeView
from .totp import TotpParams
from .vault import ConflictPolicy, ImportReport, Vault

RIOT_ADAPTER = "riot"
DEFAULT_LABEL = "Riot account"
MIN_TRANSFER_PASSWORD = 8


class AccountManager:
    def __init__(self, vault: Vault, adapter_runner: AdapterRunner | None = None) -> None:
        self._vault = vault
        self._runner = adapter_runner

    def accounts(self) -> list[AccountView]:
        """Metadata plus the live code and remaining seconds for every account."""
        views: list[AccountView] = []
        for meta in self._vault.list_accounts():
            views.append(self._view_for(meta))
        return views

    def _view_for(self, meta: AccountMeta) -> AccountView:
        params = TotpParams(meta.algorithm, meta.digits, meta.period)
        secret = self._vault.get_secret(meta.id)
        code = totp_engine.generate(secret, params)
        remaining = totp_engine.seconds_remaining(params)
        return AccountView(meta=meta, code=code, seconds_remaining=remaining)

    def current_code(self, account_id: str) -> CodeView:
        meta = self._meta(account_id)
        params = TotpParams(meta.algorithm, meta.digits, meta.period)
        secret = self._vault.get_secret(account_id)
        return CodeView(
            code=totp_engine.generate(secret, params),
            seconds_remaining=totp_engine.seconds_remaining(params),
        )

    def _meta(self, account_id: str) -> AccountMeta:
        for meta in self._vault.list_accounts():
            if meta.id == account_id:
                return meta
        raise KeyError(account_id)

    def search(self, query: str) -> list[AccountView]:
        """Filter accounts by label or issuer, case-insensitively."""
        needle = query.strip().lower()
        if not needle:
            return self.accounts()
        return [
            v
            for v in self.accounts()
            if needle in v.meta.label.lower() or needle in v.meta.issuer.lower()
        ]

    def add_manual(
        self,
        label: str,
        issuer: str,
        secret: str,
        params: TotpParams | None = None,
        capabilities: list[str] | None = None,
    ) -> str:
        """Add an account from a Base32 secret. Returns the new account id."""
        if not label or not label.strip():
            raise ValueError("Label must not be empty.")
        params = params or TotpParams()
        normalised = totp_engine.normalise_base32(secret)
        account_id = str(uuid.uuid4())
        meta = AccountMeta(
            id=account_id,
            label=label.strip(),
            issuer=(issuer or "").strip(),
            algorithm=params.algorithm,
            digits=params.digits,
            period=params.period,
            capabilities=list(capabilities or []),
        )
        self._vault.put_account(Account(meta=meta, secret_b32=normalised))
        return account_id

    def add_from_otpauth(self, uri: str) -> str:
        """Add an account by parsing an otpauth:// URI."""
        parsed = totp_engine.parse_otpauth_uri(uri)
        label = parsed.label or parsed.issuer or "Account"
        return self.add_manual(label, parsed.issuer, parsed.secret, parsed.params)

    def add_via_web_login(
        self,
        adapter_name: str = RIOT_ADAPTER,
        progress: Callable[[str], None] | None = None,
        label: str = "",
    ) -> str:
        """Run the adapter capture via the runner and store the secret.

        Raises CaptureError (from the runner) on failure, storing nothing.
        """
        if self._runner is None:
            raise RuntimeError("No adapter runner configured.")
        progress = progress or (lambda _msg: None)
        result = self._runner.run_capture(adapter_name, progress)
        normalised = totp_engine.normalise_base32(result.secret_b32)
        account_id = str(uuid.uuid4())
        capabilities = ["capture_secret"]
        meta = AccountMeta(
            id=account_id,
            label=label.strip() or DEFAULT_LABEL,
            issuer=result.issuer or adapter_name,
            algorithm=result.params.algorithm,
            digits=result.params.digits,
            period=result.params.period,
            capabilities=capabilities,
        )
        self._vault.put_account(
            Account(meta=meta, secret_b32=normalised, session=result.session)
        )
        return account_id

    def rename(self, account_id: str, label: str) -> None:
        """Change an account's label, keeping its issuer."""
        if not label or not label.strip():
            raise ValueError("Name must not be empty.")
        meta = self._meta(account_id)
        self._vault.update_meta(account_id, label.strip(), meta.issuer)

    def get_rank(self, account_id: str):
        """Best-effort competitive rank (RankInfo) for the account, or None.

        Does network I/O; call it off the UI thread. Never raises.
        """
        if self._runner is None:
            return None
        fetch = getattr(self._runner, "fetch_rank", None)
        if fetch is None:
            return None
        session = self._vault.get_session(account_id)
        if session is None:
            return None
        try:
            return fetch(session)
        except Exception:
            return None

    def cached_rank(self, account_id: str) -> tuple[int, str] | None:
        """The last rank saved for the account as (tier, label), or None."""
        return self._vault.cached_rank(account_id)

    def save_rank(self, account_id: str, tier: int, label: str) -> bool:
        """Save the account's rank if it changed. Call on the UI thread; True if saved."""
        return self._vault.set_cached_rank(account_id, tier, label)

    def supports_qr(self, account_id: str) -> bool:
        """True when the account has a stored session that QR sign-in can use."""
        return self._runner is not None and self._vault.get_session(account_id) is not None

    def approve_qr(self, account_id: str, payload: str) -> None:
        """Approve a pending QR sign-in for this account.

        The adapter may rotate the session cookies, so the updated session is
        written back. Raises SessionExpiredError if the account must be re-added.
        """
        if self._runner is None:
            raise RuntimeError("No adapter runner configured.")
        session = self._vault.get_session(account_id)
        if session is None:
            raise SessionExpiredError("This account has no saved Riot session.")
        updated = self._runner.qr_sign_in(session, payload)
        meta = self._meta(account_id)
        secret = self._vault.get_secret(account_id)
        self._vault.put_account(Account(meta=meta, secret_b32=secret, session=updated))

    def edit_meta(self, account_id: str, label: str, issuer: str) -> None:
        """Change label/issuer only; the stored secret is untouched."""
        if not label or not label.strip():
            raise ValueError("Label must not be empty.")
        self._vault.update_meta(account_id, label.strip(), (issuer or "").strip())

    def can_turn_off_mfa(self) -> bool:
        """True when a runner can turn off Riot Mobile 2FA on Riot's side."""
        return self._runner is not None and hasattr(self._runner, "turn_off_mfa")

    def turn_off_mfa(self, account_id: str, progress=lambda _msg: None) -> bool:
        """Turn off this account's Riot Mobile 2FA at Riot. Does network I/O.

        Returns True if it was on and is now off, False if it was already off.
        Raises CaptureError on failure; the account is left in the vault either way.
        """
        if not self.can_turn_off_mfa():
            raise RuntimeError("No adapter runner configured.")
        self._meta(account_id)  # raises KeyError for an unknown account
        session = self._vault.get_session(account_id)
        return self._runner.turn_off_mfa(session, progress)

    def delete(self, account_id: str) -> None:
        self._vault.delete_account(account_id)

    def export_accounts(self, path: Path, password: str) -> int:
        """Write every account to a password-protected file for another computer.

        Returns the number of accounts written.
        """
        if len(password or "") < MIN_TRANSFER_PASSWORD:
            raise ValueError(
                f"Use a password of at least {MIN_TRANSFER_PASSWORD} characters."
            )
        self._vault.export_encrypted(Path(path), password)
        return len(self._vault.list_accounts())

    def import_accounts(self, path: Path, password: str) -> ImportReport:
        """Add the accounts from an exported file.

        Accounts already on this computer are left as they are. Raises
        ImportError_ on a wrong password or a damaged file, changing nothing.
        """
        return self._vault.import_encrypted(Path(path), password, ConflictPolicy.SKIP)

    def available_adapters(self) -> list[str]:
        if self._runner is None:
            return []
        return self._runner.available_adapters()
