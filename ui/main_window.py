"""MainWindow — a compact stack of Riot account cards driven by one shared QTimer.

A single QTimer ticks ~4x/second and refreshes every card's code and countdown
ring. Clicking a card copies its code; the clipboard clears after a timeout.
The window sizes itself to its cards.
"""

from __future__ import annotations

import math
from typing import Callable

from PyQt6.QtCore import QRectF, Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QKeySequence, QPainter, QPen, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.account_manager import AccountManager
from core.settings import Settings

from .theme import APP_NAME, code_font, colors, primary_button, set_role

SEARCH_THRESHOLD = 4
WINDOW_WIDTH = 360
MAX_VISIBLE_CARDS = 4
CARD_GAP = 10


class MainWindow(QMainWindow):
    def __init__(
        self,
        manager: AccountManager,
        settings: Settings,
        parent=None,
    ):
        super().__init__(parent)
        self._manager = manager
        self._settings = settings
        self._clipboard_clear_timer: QTimer | None = None
        self._copied_value: str | None = None
        self._cards: dict[str, _AccountCard] = {}
        self._ranks: dict[str, str] = {}
        self._rank_attempted: set[str] = set()
        self._rank_worker: _RankWorker | None = None
        self.setWindowTitle(APP_NAME)
        self.setFixedWidth(WINDOW_WIDTH)

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(14, 14, 14, 12)
        root.setSpacing(10)

        self._search = QLineEdit()
        self._search.setPlaceholderText("Search accounts")
        self._search.setClearButtonEnabled(True)
        self._search.textChanged.connect(self._rebuild_rows)
        root.addWidget(self._search)

        self._pages = QStackedWidget()
        self._pages.addWidget(self._build_empty_state())

        self._card_host = QWidget()
        self._card_layout = QVBoxLayout(self._card_host)
        self._card_layout.setContentsMargins(0, 0, 0, 0)
        self._card_layout.setSpacing(CARD_GAP)
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setWidget(self._card_host)
        self._pages.addWidget(self._scroll)
        root.addWidget(self._pages)

        self._add_btn = QPushButton("+  Add account")
        self._add_btn.setObjectName("ghost")
        self._add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._add_btn.setToolTip("Add a Riot account (Ctrl+N)")
        self._add_btn.clicked.connect(self._add_account)
        self._more_btn = QToolButton()
        self._more_btn.setObjectName("more")
        self._more_btn.setText("⋯")
        self._more_btn.setToolTip("Move accounts to another computer")
        self._more_btn.setAccessibleName("More actions")
        self._more_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        more_menu = QMenu(self._more_btn)
        more_menu.addAction("Export accounts…", self._export_accounts)
        more_menu.addAction("Import accounts…", self._import_accounts)
        self._more_btn.setMenu(more_menu)
        self._bottom_bar = QWidget()
        bottom = QHBoxLayout(self._bottom_bar)
        bottom.setContentsMargins(0, 0, 0, 0)
        bottom.setSpacing(6)
        bottom.addWidget(self._add_btn, 1)
        bottom.addWidget(self._more_btn)
        root.addWidget(self._bottom_bar)

        QShortcut(QKeySequence.StandardKey.New, self, activated=self._add_account)
        QShortcut(QKeySequence.StandardKey.Find, self, activated=self._focus_search)
        QShortcut(QKeySequence.StandardKey.Copy, self, activated=self._copy_selected)

        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(250)
        self._tick_timer.timeout.connect(self._tick)
        self._tick_timer.start()

        self._rebuild_rows()

    def _build_empty_state(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 36, 12, 28)
        layout.setSpacing(8)
        heading = QLabel("No Riot accounts yet")
        heading.setObjectName("heading")
        heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        body = QLabel(
            "Sign in to Riot once in a browser window and your codes show up "
            "here. This app never sees your password."
        )
        body.setObjectName("muted")
        body.setWordWrap(True)
        body.setAlignment(Qt.AlignmentFlag.AlignCenter)
        add = primary_button("Add Riot account")
        add.clicked.connect(self._add_account)
        add_row = QHBoxLayout()
        add_row.addStretch(1)
        add_row.addWidget(add)
        add_row.addStretch(1)
        import_btn = QPushButton("Import from another computer")
        import_btn.setObjectName("link")
        import_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        import_btn.clicked.connect(self._import_accounts)
        import_row = QHBoxLayout()
        import_row.addStretch(1)
        import_row.addWidget(import_btn)
        import_row.addStretch(1)
        layout.addWidget(heading)
        layout.addWidget(body)
        layout.addSpacing(10)
        layout.addLayout(add_row)
        layout.addLayout(import_row)
        return page

    @property
    def card_count(self) -> int:
        return len(self._cards)

    def _rebuild_rows(self) -> None:
        """Rebuild the cards (called on add/rename/remove/search)."""
        total = len(self._manager.accounts())
        self._search.setVisible(total >= SEARCH_THRESHOLD or bool(self._search.text()))
        self._pages.setCurrentIndex(1 if total else 0)
        self._bottom_bar.setVisible(bool(total))

        while self._card_layout.count():
            widget = self._card_layout.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()
        self._cards.clear()

        for view in self._manager.search(self._search.text()):
            account_id = view.meta.id
            card = _AccountCard(
                view,
                qr_enabled=self._manager.supports_qr(account_id),
                on_copy=lambda aid=account_id: self._copy(aid),
                on_qr=lambda aid=account_id: self._approve_qr(aid),
                on_rename=lambda aid=account_id: self._rename(aid),
                on_remove=lambda aid=account_id: self._remove(aid),
            )
            if account_id in self._ranks:
                card.set_rank(self._ranks[account_id])
            self._cards[account_id] = card
            self._card_layout.addWidget(card)
        self._card_layout.addStretch(1)
        self._tick()
        self._fit_to_content()
        self._load_ranks()

    def _load_ranks(self) -> None:
        """Fetch ranks in the background for accounts not yet tried."""
        if self._rank_worker is not None and self._rank_worker.isRunning():
            return
        pending = [
            account_id
            for account_id in self._cards
            if account_id not in self._rank_attempted
            and self._manager.supports_qr(account_id)
        ]
        if not pending:
            return
        self._rank_attempted.update(pending)
        self._rank_worker = _RankWorker(self._manager, pending)
        self._rank_worker.loaded.connect(self._on_rank_loaded)
        self._rank_worker.start()

    def _on_rank_loaded(self, account_id: str, label: str) -> None:
        if not label:
            return
        self._ranks[account_id] = label
        card = self._cards.get(account_id)
        if card is not None:
            card.set_rank(label)
            self._fit_to_content()

    def _fit_to_content(self) -> None:
        cards = list(self._cards.values())
        if cards:
            shown = cards[:MAX_VISIBLE_CARDS]
            height = sum(c.sizeHint().height() for c in shown) + CARD_GAP * (len(shown) - 1)
            self._scroll.setFixedHeight(height)
        else:
            self._scroll.setFixedHeight(0)
        self._pages.setFixedHeight(
            self._scroll.height() if cards else self._pages.widget(0).sizeHint().height()
        )
        self.centralWidget().adjustSize()
        self.setFixedHeight(self.centralWidget().sizeHint().height())

    def _tick(self) -> None:
        """Refresh every card's code and countdown from one timer."""
        for account_id, card in self._cards.items():
            try:
                code_view = self._manager.current_code(account_id)
            except Exception:
                continue
            card.update_code(code_view.code, code_view.seconds_remaining)

    def _focus_search(self) -> None:
        self._search.setVisible(True)
        self._search.setFocus()
        self._search.selectAll()

    def _selected_id(self) -> str | None:
        for account_id, card in self._cards.items():
            if card.hasFocus():
                return account_id
        if len(self._cards) == 1:
            return next(iter(self._cards))
        return None

    def _add_account(self) -> None:
        from .add_account_dialog import AddRiotAccountDialog

        dialog = AddRiotAccountDialog(self._manager, self._settings, self)
        if dialog.exec():
            self._search.clear()
            self._rebuild_rows()

    def _export_accounts(self) -> None:
        from .transfer_dialog import ExportDialog

        dialog = ExportDialog(self._manager, self)
        if dialog.exec():
            count = dialog.saved_count
            QMessageBox.information(
                self,
                "Accounts exported",
                f"Saved {count} account{'s' if count != 1 else ''}. Copy the file to "
                "your other computer and choose Import accounts there.",
            )

    def _import_accounts(self) -> None:
        from .transfer_dialog import ImportDialog, choose_import_file

        path = choose_import_file(self)
        if path is None:
            return
        dialog = ImportDialog(self._manager, path, self)
        if not dialog.exec():
            return
        report = dialog.report
        message = f"Added {report.added} account{'s' if report.added != 1 else ''}."
        if report.skipped:
            message += f" {report.skipped} {'was' if report.skipped == 1 else 'were'} already here."
        QMessageBox.information(self, "Accounts imported", message)
        self._search.clear()
        self._rebuild_rows()

    def _approve_qr(self, account_id: str) -> None:
        from .qr_dialog import QrSignInDialog

        QrSignInDialog(self._manager, account_id, self).exec()

    def _rename(self, account_id: str) -> None:
        current = {v.meta.id: v.meta for v in self._manager.accounts()}[account_id]
        label, ok = QInputDialog.getText(self, "Rename account", "Name:", text=current.label)
        if not ok:
            return
        try:
            self._manager.rename(account_id, label)
        except ValueError as exc:
            QMessageBox.warning(self, "Couldn't rename", str(exc))
            return
        self._rebuild_rows()

    def _remove(self, account_id: str) -> None:
        current = {v.meta.id: v.meta for v in self._manager.accounts()}[account_id]
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("Remove account")
        box.setText(f"Remove “{current.label}”?")
        box.setInformativeText(
            "If Riot Mobile 2FA is still on for this account, you won't be able to "
            "get sign-in codes anymore. Turn it off in your Riot account settings "
            "first."
        )
        remove = box.addButton("Remove", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        if box.clickedButton() is remove:
            self._manager.delete(account_id)
            self._rebuild_rows()

    def _copy_selected(self) -> None:
        account_id = self._selected_id()
        if account_id:
            self._copy(account_id)

    def _copy(self, account_id: str) -> None:
        code = self._manager.current_code(account_id).code
        QApplication.clipboard().setText(code)
        self._copied_value = code
        timeout = self._settings.clipboard_clear_seconds
        card = self._cards.get(account_id)
        if card is not None:
            card.show_copied()
        if self._clipboard_clear_timer is not None:
            self._clipboard_clear_timer.stop()
        self._clipboard_clear_timer = QTimer(self)
        self._clipboard_clear_timer.setSingleShot(True)
        self._clipboard_clear_timer.timeout.connect(self._clear_clipboard)
        self._clipboard_clear_timer.start(timeout * 1000)

    def _clear_clipboard(self) -> None:
        clipboard = QApplication.clipboard()
        if self._copied_value is not None and clipboard.text() == self._copied_value:
            clipboard.clear()
        self._copied_value = None

    def closeEvent(self, event) -> None:
        self._clear_clipboard()
        super().closeEvent(event)
        QApplication.quit()


class _RankWorker(QThread):
    """Fetches each account's rank off the UI thread, emitting results as they land."""

    loaded = pyqtSignal(str, str)

    def __init__(self, manager: AccountManager, account_ids: list[str]):
        super().__init__()
        self._manager = manager
        self._account_ids = list(account_ids)

    def run(self) -> None:
        for account_id in self._account_ids:
            try:
                rank = self._manager.get_rank(account_id)
            except Exception:
                rank = None
            if rank is not None:
                self.loaded.emit(account_id, rank.label())


class _CountdownRing(QWidget):
    """A thin ring that empties as the code's period runs out, seconds in the middle."""

    SIZE = 34

    def __init__(self, period: int):
        super().__init__()
        self._period = max(1, period)
        self._remaining = float(period)
        self.setFixedSize(self.SIZE, self.SIZE)

    def set_remaining(self, seconds: float) -> None:
        self._remaining = seconds
        self.update()

    def paintEvent(self, _event) -> None:
        c = colors()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(2.5, 2.5, self.SIZE - 5, self.SIZE - 5)

        pen = QPen(QColor(c["track"]), 3)
        painter.setPen(pen)
        painter.drawEllipse(rect)

        fraction = max(0.0, min(1.0, self._remaining / self._period))
        pen.setColor(QColor(c["text"]))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawArc(rect, 90 * 16, int(fraction * 360 * 16))

        painter.setPen(QColor(c["muted"]))
        font = painter.font()
        font.setPointSize(10)
        font.setWeight(font.Weight.DemiBold)
        painter.setFont(font)
        seconds = max(1, math.ceil(self._remaining))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, str(seconds))


class _AccountCard(QFrame):
    def __init__(self, view, qr_enabled, on_copy, on_qr, on_rename, on_remove):
        super().__init__()
        self.setObjectName("card")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Click to copy")
        self.setAccessibleName(f"{view.meta.label}: copy sign-in code")
        self._on_copy = on_copy
        self._last_code = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 10, 12)
        layout.setSpacing(2)

        top = QHBoxLayout()
        name = QLabel(view.meta.label)
        name.setTextFormat(Qt.TextFormat.PlainText)
        name.setObjectName("name")
        self._rank = QLabel("")
        self._rank.setObjectName("rank")
        self._rank.setTextFormat(Qt.TextFormat.PlainText)
        self._rank.setVisible(False)
        more = QToolButton()
        more.setObjectName("more")
        more.setText("⋯")
        more.setToolTip("More")
        more.setAccessibleName(f"More actions for {view.meta.label}")
        more.setCursor(Qt.CursorShape.ArrowCursor)
        more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(more)
        menu.addAction("Rename…", on_rename)
        menu.addSeparator()
        menu.addAction("Remove…", on_remove)
        more.setMenu(menu)
        top.addWidget(name, 1)
        top.addWidget(self._rank)
        top.addSpacing(6)
        top.addWidget(more)
        layout.addLayout(top)

        middle = QHBoxLayout()
        middle.setContentsMargins(0, 0, 6, 0)
        self._code = QLabel()
        self._code.setObjectName("code")
        self._code.setFont(code_font())
        self._ring = _CountdownRing(view.meta.period)
        middle.addWidget(self._code, 1)
        middle.addWidget(self._ring)
        layout.addLayout(middle)

        bottom = QHBoxLayout()
        self._hint = QLabel("Click to copy")
        self._hint.setObjectName("muted")
        bottom.addWidget(self._hint, 1)
        if qr_enabled:
            qr = QPushButton("QR sign-in")
            qr.setObjectName("link")
            qr.setCursor(Qt.CursorShape.PointingHandCursor)
            qr.setToolTip("Approve a Riot sign-in from its QR code")
            qr.clicked.connect(on_qr)
            bottom.addWidget(qr)
            bottom.addSpacing(6)
        layout.addLayout(bottom)

        self._copied_reset = QTimer(self)
        self._copied_reset.setSingleShot(True)
        self._copied_reset.timeout.connect(self._reset_hint)

        self.update_code(view.code, view.seconds_remaining)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._on_copy()
        super().mousePressEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self._on_copy()
            return
        super().keyPressEvent(event)

    def update_code(self, code: str, seconds_remaining: float) -> None:
        if code != self._last_code:
            self._last_code = code
            self._code.setText(_group(code))
        self._ring.set_remaining(seconds_remaining)

    def set_rank(self, text: str) -> None:
        self._rank.setText(text)
        self._rank.setVisible(bool(text))

    def show_copied(self) -> None:
        self._hint.setText("Copied")
        set_role(self._hint, "copied")
        self._copied_reset.start(2500)

    def _reset_hint(self) -> None:
        self._hint.setText("Click to copy")
        set_role(self._hint, "muted")


def _group(code: str) -> str:
    mid = len(code) // 2
    return f"{code[:mid]} {code[mid:]}"
