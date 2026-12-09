"""UI tests (pytest-qt), marked `qt` so they're excluded from the headless run.

Run with:  QT_QPA_PLATFORM=offscreen pytest -m qt
Covers unlock gating, single-timer refresh, and clipboard auto-clear.
"""

from __future__ import annotations

import pytest

pytest.importorskip("PyQt6")
pytestmark = pytest.mark.qt

from core.account_manager import AccountManager  # noqa: E402
from core.settings import Settings  # noqa: E402
from core.vault import Vault  # noqa: E402

SECRET = "JBSWY3DPEHPK3PXP"


@pytest.fixture
def manager(tmp_path):
    vault = Vault.create(tmp_path / "vault.json", "pw")
    mgr = AccountManager(vault)
    mgr.add_manual("Work", "ACME", SECRET)
    return mgr


def test_unlock_dialog_rejects_wrong_password(qtbot, tmp_path):
    from ui.unlock_dialog import UnlockDialog

    path = tmp_path / "vault.json"
    Vault.create(path, "right").lock()
    vault = Vault.open(path)
    dialog = UnlockDialog(vault)
    qtbot.addWidget(dialog)
    dialog._field.setText("wrong")
    dialog._try_unlock()
    assert not vault.is_unlocked()
    assert dialog._error.text() != ""


def test_unlock_dialog_accepts_right_password(qtbot, tmp_path):
    from ui.unlock_dialog import UnlockDialog

    path = tmp_path / "vault.json"
    Vault.create(path, "right").lock()
    vault = Vault.open(path)
    dialog = UnlockDialog(vault)
    qtbot.addWidget(dialog)
    dialog._field.setText("right")
    dialog._try_unlock()
    assert vault.is_unlocked()


def test_main_window_lists_and_refreshes(qtbot, manager):
    from ui.main_window import MainWindow

    settings = Settings()
    window = MainWindow(manager, settings)
    qtbot.addWidget(window)
    assert window._list.count() == 1
    # The single timer tick updates codes without error.
    window._tick()


def test_search_filters(qtbot, manager):
    from ui.main_window import MainWindow

    manager.add_manual("Email", "Fastmail", SECRET)
    settings = Settings()
    window = MainWindow(manager, settings)
    qtbot.addWidget(window)
    window._search.setText("fast")
    assert window._list.count() == 1


def test_copy_auto_clear(qtbot, manager):
    from PyQt6.QtWidgets import QApplication

    from ui.main_window import MainWindow

    settings = Settings(clipboard_clear_seconds=1)
    window = MainWindow(manager, settings)
    qtbot.addWidget(window)
    window._list.setCurrentRow(0)
    window._copy_selected()
    clipboard = QApplication.clipboard()
    assert clipboard.text() == window._copied_value
    # Clear fires manually (don't wait on the real timer).
    window._clear_clipboard()
    assert clipboard.text() == ""
