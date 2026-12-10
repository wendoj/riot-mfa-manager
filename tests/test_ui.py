"""UI tests (pytest-qt), marked `qt` so they're excluded from the headless run.

Run with:  QT_QPA_PLATFORM=offscreen pytest -m qt
Covers the card list, the add dialog, and clipboard auto-clear.
"""

from __future__ import annotations

import pytest

pytest.importorskip("PyQt6")
pytestmark = pytest.mark.qt

from core.account_manager import AccountManager  # noqa: E402
from core.settings import Settings  # noqa: E402
from core.vault import Vault  # noqa: E402

KEY = bytes(range(32))

SECRET = "JBSWY3DPEHPK3PXP"


@pytest.fixture
def manager(tmp_path):
    vault = Vault.create(tmp_path / "vault.json", KEY)
    mgr = AccountManager(vault)
    mgr.add_manual("Work", "ACME", SECRET)
    return mgr


def test_main_window_lists_and_refreshes(qtbot, manager):
    from ui.main_window import MainWindow

    settings = Settings()
    window = MainWindow(manager, settings)
    qtbot.addWidget(window)
    assert window.card_count == 1
    window._tick()


def test_search_filters(qtbot, manager):
    from ui.main_window import MainWindow

    manager.add_manual("Email", "Fastmail", SECRET)
    settings = Settings()
    window = MainWindow(manager, settings)
    qtbot.addWidget(window)
    window._search.setText("fast")
    assert window.card_count == 1


def test_empty_state_shown_without_accounts(qtbot, tmp_path):
    from ui.main_window import MainWindow

    vault = Vault.create(tmp_path / "vault.json", KEY)
    window = MainWindow(AccountManager(vault), Settings())
    qtbot.addWidget(window)
    assert window._pages.currentIndex() == 0
    assert window.card_count == 0


def test_search_hidden_for_few_accounts(qtbot, manager):
    from ui.main_window import MainWindow

    window = MainWindow(manager, Settings())
    qtbot.addWidget(window)
    window.show()
    assert not window._search.isVisible()
    for name in ("B", "C", "D"):
        manager.add_manual(name, "Riot Games", SECRET)
    window._rebuild_rows()
    assert window._search.isVisible()


def test_copy_single_account_without_selection(qtbot, manager):
    from PyQt6.QtWidgets import QApplication

    from ui.main_window import MainWindow

    window = MainWindow(manager, Settings())
    qtbot.addWidget(window)
    window._copy_selected()
    assert QApplication.clipboard().text() == window._copied_value
    window._clear_clipboard()


def test_add_dialog_requires_tos_once(qtbot, manager, tmp_path):
    from ui.add_account_dialog import AddRiotAccountDialog

    class Runner:
        def available_adapters(self):
            return ["riot"]

    manager._runner = Runner()
    dialog = AddRiotAccountDialog(manager, Settings())
    qtbot.addWidget(dialog)
    assert not dialog._start_btn.isEnabled()
    dialog._tos.setChecked(True)
    assert dialog._start_btn.isEnabled()

    acknowledged = AddRiotAccountDialog(manager, Settings(web_login_warning_acknowledged=True))
    qtbot.addWidget(acknowledged)
    assert acknowledged._tos is None
    assert acknowledged._start_btn.isEnabled()


def test_copy_auto_clear(qtbot, manager):
    from PyQt6.QtWidgets import QApplication

    from ui.main_window import MainWindow

    settings = Settings(clipboard_clear_seconds=1)
    window = MainWindow(manager, settings)
    qtbot.addWidget(window)
    window._copy_selected()
    clipboard = QApplication.clipboard()
    assert clipboard.text() == window._copied_value
    window._clear_clipboard()
    assert clipboard.text() == ""


def test_card_click_copies_and_window_fits_cards(qtbot, manager):
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QApplication

    from ui.main_window import MainWindow

    window = MainWindow(manager, Settings())
    qtbot.addWidget(window)
    one_card_height = window.height()
    manager.add_manual("Alt", "Riot Games", SECRET)
    window._rebuild_rows()
    assert window.height() > one_card_height
    card = next(iter(window._cards.values()))
    qtbot.mouseClick(card, Qt.MouseButton.LeftButton)
    assert QApplication.clipboard().text() == window._copied_value
    window._clear_clipboard()


def test_export_import_menu_present(qtbot, manager):
    from ui.main_window import MainWindow

    window = MainWindow(manager, Settings())
    qtbot.addWidget(window)
    labels = [a.text() for a in window._more_btn.menu().actions()]
    assert labels == ["Export accounts…", "Import accounts…"]


def test_every_ranked_tier_has_an_icon(qtbot):
    from ui.theme import rank_pixmap

    assert all(rank_pixmap(tier) is not None for tier in range(3, 28))
    assert rank_pixmap(0) is None


def test_rank_shown_and_not_erased_by_a_failed_refetch(qtbot, manager):
    from ui.main_window import NO_SESSION_TEXT, MainWindow

    window = MainWindow(manager, Settings())
    qtbot.addWidget(window)
    account_id = next(iter(window._cards))
    row = window._cards[account_id]
    assert row._subtitle.text() == NO_SESSION_TEXT

    window._on_rank_loaded(account_id, 12, "Gold 1 · 20 RR")
    window._on_rank_loaded(account_id, 0, "")
    assert row._subtitle.text() == "Gold 1 · 20 RR"
    assert row._avatar._pixmap is not None


def test_rows_fit_the_window_and_line_up_with_the_header(qtbot, manager):
    from PyQt6.QtCore import QPoint

    from ui.main_window import MainWindow

    manager.add_manual("a really very long riot id name that keeps going#EUW1", "Riot Games", SECRET)
    window = MainWindow(manager, Settings())
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)

    def right_edge(widget):
        return widget.mapTo(window, QPoint(widget.width(), 0)).x()

    assert window.centralWidget().width() == window.width()
    header_edge = right_edge(window._more_btn)
    assert header_edge <= window.width()
    for row in window._cards.values():
        assert right_edge(row._slot) == header_edge


def test_turn_off_dialog_reports_success_and_failure(qtbot):
    from core.errors import CaptureError
    from ui.remove_dialog import TurnOffDialog

    class Manager:
        def __init__(self, error=None):
            self._error = error

        def turn_off_mfa(self, account_id, progress):
            progress("Turning off…")
            if self._error:
                raise self._error
            return True

    ok = TurnOffDialog(Manager(), "id")
    qtbot.addWidget(ok)
    ok.exec()
    assert ok.error is None and ok.was_on

    failed = TurnOffDialog(Manager(CaptureError("Riot refused")), "id")
    qtbot.addWidget(failed)
    failed.exec()
    assert failed.error == "Riot refused"


def test_saved_rank_shows_at_launch_and_only_changes_are_written(qtbot, manager):
    from ui.main_window import MainWindow

    account_id = manager.accounts()[0].meta.id
    manager.save_rank(account_id, 15, "Platinum 1 · 40 RR")
    manager.supports_qr = lambda _aid: True  # pretend a session exists
    manager.get_rank = lambda _aid: None  # keep the background refresh offline

    window = MainWindow(manager, Settings())
    qtbot.addWidget(window)
    row = window._cards[account_id]
    assert row._subtitle.text() == "Platinum 1 · 40 RR"

    saved = []
    original = manager.save_rank
    manager.save_rank = lambda *a: saved.append(a) or original(*a)
    window._on_rank_loaded(account_id, 15, "Platinum 1 · 40 RR")
    assert saved == []
    window._on_rank_loaded(account_id, 15, "Platinum 1 · 62 RR")
    assert row._subtitle.text() == "Platinum 1 · 62 RR"
    assert manager.cached_rank(account_id) == (15, "Platinum 1 · 62 RR")


def test_long_error_is_not_clipped(qtbot, manager):
    from ui.add_account_dialog import AddRiotAccountDialog

    manager.available_adapters = lambda: ["riot"]
    dialog = AddRiotAccountDialog(manager, Settings(web_login_warning_acknowledged=True))
    qtbot.addWidget(dialog)
    dialog.show()
    dialog._on_failure("Riot refused the request. " * 12)
    label = dialog._status
    assert label.height() >= label.heightForWidth(label.width())
