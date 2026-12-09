"""MainWindow — a Linear-style list of Riot accounts driven by one shared QTimer.

A header bar holds the title and the window's actions; below it each account is
one row: rank icon, name and rank, then the live code and a countdown ring.
Clicking a row copies its code; the clipboard clears after a timeout. Less
frequent actions live in a right-click menu. The window sizes itself to its rows.
"""

from __future__ import annotations

import math

from PyQt6.QtCore import QRectF, Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QKeySequence, QPainter, QPainterPath, QPen, QShortcut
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
    QSizePolicy,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.account_manager import AccountManager
from core.settings import Settings

from .theme import APP_NAME, code_font, colors, primary_button, rank_pixmap, set_role

SEARCH_THRESHOLD = 4
WINDOW_WIDTH = 380
MAX_VISIBLE_ROWS = 6
ROW_GAP = 2
EXPIRING_SECONDS = 5

NO_SESSION_TEXT = "Sign in again to see rank"
NO_RANK_TEXT = "No rank yet"
LOADING_TEXT = "Loading rank…"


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
        self._cards: dict[str, _AccountRow] = {}
        self._ranks: dict[str, tuple[int, str]] = {}
        self._rank_attempted: set[str] = set()
        self._rank_worker: _RankWorker | None = None
        self.setWindowTitle(APP_NAME)
        self.setFixedWidth(WINDOW_WIDTH)

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 8)
        root.setSpacing(0)

        root.addWidget(self._build_header())
        root.addWidget(_divider())

        self._search = QLineEdit()
        self._search.setPlaceholderText("Search accounts…")
        self._search.setClearButtonEnabled(True)
        self._search.textChanged.connect(self._rebuild_rows)
        self._search_bar = QWidget()
        search_layout = QVBoxLayout(self._search_bar)
        search_layout.setContentsMargins(12, 10, 12, 2)
        search_layout.addWidget(self._search)
        root.addWidget(self._search_bar)

        self._pages = QStackedWidget()
        self._pages.addWidget(self._build_empty_state())

        self._card_host = QWidget()
        self._card_layout = QVBoxLayout(self._card_host)
        self._card_layout.setContentsMargins(6, 6, 6, 0)
        self._card_layout.setSpacing(ROW_GAP)
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setWidget(self._card_host)
        self._pages.addWidget(self._scroll)
        root.addWidget(self._pages)

        QShortcut(QKeySequence.StandardKey.New, self, activated=self._add_account)
        QShortcut(QKeySequence.StandardKey.Find, self, activated=self._focus_search)
        QShortcut(QKeySequence.StandardKey.Copy, self, activated=self._copy_selected)

        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(250)
        self._tick_timer.timeout.connect(self._tick)
        self._tick_timer.start()

        self._rebuild_rows()

    def _build_header(self) -> QWidget:
        header = QWidget()
        layout = QHBoxLayout(header)
        layout.setContentsMargins(16, 10, 10, 10)
        layout.setSpacing(6)

        title = QLabel("Accounts")
        title.setObjectName("title")
        self._count = QLabel("")
        self._count.setObjectName("count")

        self._add_btn = _icon_button("+", "Add account (Ctrl+N)")
        self._add_btn.clicked.connect(self._add_account)

        self._more_btn = _icon_button("⋯", "Move accounts to another computer")
        self._more_btn.setAccessibleName("More actions")
        self._more_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        more_menu = QMenu(self._more_btn)
        more_menu.addAction("Export accounts…", self._export_accounts)
        more_menu.addAction("Import accounts…", self._import_accounts)
        self._more_btn.setMenu(more_menu)

        layout.addWidget(title)
        layout.addWidget(self._count)
        layout.addStretch(1)
        layout.addWidget(self._add_btn)
        layout.addWidget(self._more_btn)
        return header

    def _build_empty_state(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(28, 36, 28, 28)
        layout.setSpacing(6)
        heading = QLabel("No accounts yet")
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
        layout.addSpacing(14)
        layout.addLayout(add_row)
        layout.addSpacing(6)
        layout.addLayout(import_row)
        return page

    @property
    def card_count(self) -> int:
        return len(self._cards)

    def _rebuild_rows(self) -> None:
        """Rebuild the rows (called on add/rename/remove/search)."""
        total = len(self._manager.accounts())
        self._search_bar.setVisible(total >= SEARCH_THRESHOLD or bool(self._search.text()))
        self._pages.setCurrentIndex(1 if total else 0)
        self._count.setText(str(total) if total else "")

        while self._card_layout.count():
            widget = self._card_layout.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()
        self._cards.clear()

        for view in self._manager.search(self._search.text()):
            account_id = view.meta.id
            has_session = self._manager.supports_qr(account_id)
            row = _AccountRow(
                view,
                qr_enabled=has_session,
                on_copy=lambda aid=account_id: self._copy(aid),
                on_qr=lambda aid=account_id: self._approve_qr(aid),
                on_rename=lambda aid=account_id: self._rename(aid),
                on_remove=lambda aid=account_id: self._remove(aid),
            )
            if not has_session:
                row.set_subtitle(NO_SESSION_TEXT)
            elif account_id in self._ranks:
                row.set_rank(*self._ranks[account_id])
            elif account_id in self._rank_attempted:
                row.set_subtitle(NO_RANK_TEXT)
            else:
                row.set_subtitle(LOADING_TEXT)
            self._cards[account_id] = row
            self._card_layout.addWidget(row)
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

    def _on_rank_loaded(self, account_id: str, tier: int, label: str) -> None:
        row = self._cards.get(account_id)
        if tier <= 0 or not label:
            if account_id in self._ranks:
                return  # never let a failed refetch hide a rank we already have
            if row is not None:
                row.set_subtitle(NO_RANK_TEXT)
            return
        self._ranks[account_id] = (tier, label)
        if row is not None:
            row.set_rank(tier, label)

    def _fit_to_content(self) -> None:
        rows = list(self._cards.values())
        if rows:
            shown = rows[:MAX_VISIBLE_ROWS]
            margins = self._card_layout.contentsMargins()
            height = (
                sum(r.sizeHint().height() for r in shown)
                + ROW_GAP * (len(shown) - 1)
                + margins.top()
                + margins.bottom()
            )
            self._scroll.setFixedHeight(height)
        else:
            self._scroll.setFixedHeight(0)
        self._pages.setFixedHeight(
            self._scroll.height() if rows else self._pages.widget(0).sizeHint().height()
        )
        self.setFixedHeight(self.centralWidget().sizeHint().height())

    def _tick(self) -> None:
        """Refresh every row's code and countdown from one timer."""
        for account_id, row in self._cards.items():
            try:
                code_view = self._manager.current_code(account_id)
            except Exception:
                continue
            row.update_code(code_view.code, code_view.seconds_remaining)

    def _focus_search(self) -> None:
        self._search_bar.setVisible(True)
        self._fit_to_content()
        self._search.setFocus()
        self._search.selectAll()

    def _selected_id(self) -> str | None:
        for account_id, row in self._cards.items():
            if row.hasFocus():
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
            self._ranks.pop(account_id, None)
            self._rank_attempted.discard(account_id)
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
        row = self._cards.get(account_id)
        if row is not None:
            row.show_copied()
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
    """Fetches each account's rank off the UI thread, emitting results as they land.

    Emits (account_id, tier, label) for every account; tier 0 means no rank was
    found, so the row can stop saying it's loading.
    """

    loaded = pyqtSignal(str, int, str)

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
            if rank is not None and rank.tier > 0:
                self.loaded.emit(account_id, rank.tier, rank.label())
            else:
                self.loaded.emit(account_id, 0, "")


def _icon_button(text: str, tooltip: str) -> QToolButton:
    button = QToolButton()
    button.setObjectName("icon")
    button.setText(text)
    button.setToolTip(tooltip)
    button.setAccessibleName(tooltip)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


def _divider() -> QFrame:
    line = QFrame()
    line.setObjectName("divider")
    line.setFrameShape(QFrame.Shape.NoFrame)
    line.setFixedHeight(1)
    line.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    return line


class _ElidedLabel(QLabel):
    """A one-line label that ends in … instead of widening its row."""

    def __init__(self, text: str):
        super().__init__()
        self._full = text
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setToolTip(text)
        self.setMinimumWidth(1)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setText(text)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        elided = self.fontMetrics().elidedText(self._full, Qt.TextElideMode.ElideRight, self.width())
        if elided != self.text():
            self.setText(elided)


class _Avatar(QWidget):
    """The account's rank icon, or a quiet circle with its initial when there's none."""

    SIZE = 30

    def __init__(self, label: str):
        super().__init__()
        self._initial = (label.strip()[:1] or "?").upper()
        self._pixmap = None
        self.setFixedSize(self.SIZE, self.SIZE)

    def set_tier(self, tier: int) -> None:
        self._pixmap = rank_pixmap(tier)
        self.update()

    def paintEvent(self, _event) -> None:
        c = colors()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(0, 0, self.SIZE, self.SIZE)
        if self._pixmap is not None:
            painter.drawPixmap(rect.toRect(), self._pixmap)
            return
        path = QPainterPath()
        path.addEllipse(rect.adjusted(3, 3, -3, -3))
        painter.fillPath(path, QColor(c["active"]))
        painter.setPen(QPen(QColor(c["border"]), 1))
        painter.drawPath(path)
        painter.setPen(QColor(c["secondary"]))
        font = painter.font()
        font.setPixelSize(11)
        font.setWeight(font.Weight.DemiBold)
        painter.setFont(font)
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self._initial)


class _CountdownRing(QWidget):
    """A thin ring that empties as the code's period runs out; amber near the end.

    The widget is as big as an icon button so the ring lines up with the header's
    buttons; the ring itself is drawn at RING px in the middle.
    """

    SIZE = 26
    RING = 16

    def __init__(self, period: int):
        super().__init__()
        self._period = max(1, period)
        self._remaining = float(period)
        self.setFixedSize(self.SIZE, self.SIZE)

    def set_remaining(self, seconds: float) -> None:
        self._remaining = seconds
        self.setToolTip(f"New code in {max(1, math.ceil(seconds))}s")
        self.update()

    def paintEvent(self, _event) -> None:
        c = colors()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        inset = (self.SIZE - self.RING) / 2 + 1.5
        rect = QRectF(inset, inset, self.RING - 3, self.RING - 3)

        pen = QPen(QColor(c["track"]), 2)
        painter.setPen(pen)
        painter.drawEllipse(rect)

        fraction = max(0.0, min(1.0, self._remaining / self._period))
        expiring = self._remaining <= EXPIRING_SECONDS
        pen.setColor(QColor(c["warn"] if expiring else c["secondary"]))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawArc(rect, 90 * 16, int(fraction * 360 * 16))


class _AccountRow(QFrame):
    """One account: icon, name and rank on the left; code and countdown on the right."""

    def __init__(self, view, qr_enabled, on_copy, on_qr, on_rename, on_remove):
        super().__init__()
        self.setObjectName("row")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Click to copy · right-click for more")
        self.setAccessibleName(f"{view.meta.label}: copy sign-in code")
        self._on_copy = on_copy
        self._last_code = ""
        self._subtitle_text = ""

        self._menu = QMenu(self)
        if qr_enabled:
            self._menu.addAction("Approve QR sign-in…", on_qr)
        self._menu.addAction("Rename…", on_rename)
        self._menu.addSeparator()
        self._menu.addAction("Remove…", on_remove)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 9, 4, 9)
        layout.setSpacing(10)

        self._avatar = _Avatar(view.meta.label)
        layout.addWidget(self._avatar)

        text = QVBoxLayout()
        text.setSpacing(1)
        name = _ElidedLabel(view.meta.label)
        name.setObjectName("name")
        self._subtitle = QLabel("")
        self._subtitle.setObjectName("tertiary")
        self._subtitle.setTextFormat(Qt.TextFormat.PlainText)
        self._subtitle.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        text.addWidget(name)
        text.addWidget(self._subtitle)
        layout.addLayout(text, 1)

        self._code = QLabel()
        self._code.setObjectName("code")
        self._code.setFont(code_font())
        layout.addWidget(self._code)

        self._ring = _CountdownRing(view.meta.period)
        self._more = _icon_button("⋯", "More")
        self._more.setAccessibleName(f"More actions for {view.meta.label}")
        self._more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self._more.setMenu(self._menu)
        self._more.setCursor(Qt.CursorShape.ArrowCursor)
        self._slot = QStackedWidget()
        self._slot.setFixedSize(_CountdownRing.SIZE, _CountdownRing.SIZE)
        self._slot.addWidget(self._ring)
        self._slot.addWidget(self._more)
        layout.addWidget(self._slot)
        self._menu.aboutToHide.connect(self._sync_hover)

        self._copied_reset = QTimer(self)
        self._copied_reset.setSingleShot(True)
        self._copied_reset.timeout.connect(self._reset_subtitle)

        self.update_code(view.code, view.seconds_remaining)

    def enterEvent(self, event) -> None:
        self._slot.setCurrentWidget(self._more)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        if not self._menu.isVisible():
            self._slot.setCurrentWidget(self._ring)
        super().leaveEvent(event)

    def _sync_hover(self) -> None:
        QTimer.singleShot(0, lambda: self._slot.setCurrentWidget(
            self._more if self.underMouse() else self._ring
        ))

    def contextMenuEvent(self, event) -> None:
        self._menu.exec(event.globalPos())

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

    def set_rank(self, tier: int, text: str) -> None:
        self._avatar.set_tier(tier)
        self.set_subtitle(text)

    def set_subtitle(self, text: str) -> None:
        self._subtitle_text = text
        if not self._copied_reset.isActive():
            self._subtitle.setText(text)

    def show_copied(self) -> None:
        self._subtitle.setText("Copied to clipboard")
        set_role(self._subtitle, "copied")
        self._copied_reset.start(2000)

    def _reset_subtitle(self) -> None:
        self._subtitle.setText(self._subtitle_text)
        set_role(self._subtitle, "tertiary")


def _group(code: str) -> str:
    mid = len(code) // 2
    return f"{code[:mid]} {code[mid:]}"
