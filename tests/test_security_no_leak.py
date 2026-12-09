"""Security checks: no secret, password, key, or session value leaks (NFR 1).

Runs operations that handle sensitive values, captures stdout/stderr and every
log record, and asserts none of the sensitive values appear. Also confirms
error messages for wrong password / corrupt record carry no sensitive value.
"""

from __future__ import annotations

import io
import json
import logging
from contextlib import redirect_stderr, redirect_stdout

import pytest

from core.account_manager import AccountManager
from core.errors import CorruptRecordError, UnlockError
from core.vault import Vault

SECRET = "JBSWY3DPEHPK3PXP"
MASTER = "super-secret-master-password"


class _ListHandler(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records: list[str] = []

    def emit(self, record):
        self.records.append(self.format(record))


def _run_sensitive_ops(tmp_path):
    out = io.StringIO()
    err = io.StringIO()
    handler = _ListHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)

    with redirect_stdout(out), redirect_stderr(err):
        vault = Vault.create(tmp_path / "vault.json", MASTER)
        mgr = AccountManager(vault)
        account_id = mgr.add_manual("Work", "ACME", SECRET)
        mgr.current_code(account_id)
        backup = tmp_path / "backup.enc"
        vault.export_encrypted(backup, "backup-pw")
        vault.lock()
        # Wrong password path.
        reopened = Vault.open(tmp_path / "vault.json")
        try:
            reopened.unlock("wrong")
        except UnlockError as exc:
            print(str(exc))
        # Corrupt record path.
        raw = json.loads((tmp_path / "vault.json").read_text())
        ct = raw["records"][0]["secret"]["ciphertext"]
        raw["records"][0]["secret"]["ciphertext"] = ("A" if ct[0] != "A" else "B") + ct[1:]
        (tmp_path / "vault.json").write_text(json.dumps(raw))
        v2 = Vault.open(tmp_path / "vault.json")
        v2.unlock(MASTER)
        try:
            v2.get_secret(account_id)
        except CorruptRecordError as exc:
            print(str(exc))

    root.removeHandler(handler)
    captured = out.getvalue() + err.getvalue() + "\n".join(handler.records)
    return captured


def test_no_sensitive_values_in_logs_or_output(tmp_path):
    captured = _run_sensitive_ops(tmp_path)
    for needle in (SECRET, MASTER, "backup-pw"):
        assert needle not in captured, f"{needle!r} leaked into output/logs"


def test_error_messages_carry_no_secret(tmp_path):
    vault = Vault.create(tmp_path / "v.json", MASTER)
    mgr = AccountManager(vault)
    mgr.add_manual("Work", "ACME", SECRET)
    vault.lock()
    reopened = Vault.open(tmp_path / "v.json")
    with pytest.raises(UnlockError) as exc:
        reopened.unlock("nope")
    message = str(exc.value)
    assert SECRET not in message
    assert MASTER not in message
    assert "record" not in message.lower()
