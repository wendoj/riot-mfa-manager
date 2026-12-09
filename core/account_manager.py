"""Account manager: the single façade the UI calls.

Coordinates the vault and the TOTP engine, and (for web login) the service
layer via an injected AdapterRunner so the core stays free of browser imports.
"""

from __future__ import annotations

import uuid
from typing import Callable

from . import totp as totp_engine
from .adapter_runner import AdapterRunner
from .models import Account, AccountMeta, AccountView, CodeView
from .totp import TotpParams
from .vault import Vault


class AccountManager:
    def __init__(self, vault: Vault, adapter_runner: AdapterRunner | None = None) -> None:
        self._vault = vault
        self._runner = adapter_runner

    # --- read ---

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
        """Filter accounts by label or issuer, case-insensitively (R1.6)."""
        needle = query.strip().lower()
        if not needle:
            return self.accounts()
        return [
            v
            for v in self.accounts()
            if needle in v.meta.label.lower() or needle in v.meta.issuer.lower()
        ]

    # --- add ---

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
        normalised = totp_engine.normalise_base32(secret)  # validates (R3.2)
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
        """Add an account by parsing an otpauth:// URI (R3.4)."""
        parsed = totp_engine.parse_otpauth_uri(uri)
        label = parsed.label or parsed.issuer or "Account"
        return self.add_manual(label, parsed.issuer, parsed.secret, parsed.params)

    def add_via_web_login(
        self, adapter_name: str, progress: Callable[[str], None] | None = None
    ) -> str:
        """Run the adapter capture via the runner and store the secret (R4.4-R4.7).

        Raises CaptureError (from the runner) on failure, storing nothing.
        """
        if self._runner is None:
            raise RuntimeError("No adapter runner configured.")
        progress = progress or (lambda _msg: None)
        result = self._runner.run_capture(adapter_name, progress)
        normalised = totp_engine.normalise_base32(result.secret_b32)
        account_id = str(uuid.uuid4())
        capabilities = ["capture_secret"]
        if result.session is not None:
            # Session stored only when the adapter returned one (R4.7).
            pass
        meta = AccountMeta(
            id=account_id,
            label=adapter_name,  # UI overrides with a user-supplied label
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

    def set_label(self, account_id: str, label: str) -> None:
        """Set a web-login account's label after capture."""
        meta = self._meta(account_id)
        self._vault.update_meta(account_id, label.strip() or meta.label, meta.issuer)

    # --- edit / delete ---

    def edit_meta(self, account_id: str, label: str, issuer: str) -> None:
        """Change label/issuer only; the stored secret is untouched (R1.3)."""
        if not label or not label.strip():
            raise ValueError("Label must not be empty.")
        self._vault.update_meta(account_id, label.strip(), (issuer or "").strip())

    def delete(self, account_id: str) -> None:
        self._vault.delete_account(account_id)

    def available_adapters(self) -> list[str]:
        if self._runner is None:
            return []
        return self._runner.available_adapters()
