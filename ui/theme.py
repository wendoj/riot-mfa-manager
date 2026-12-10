"""The app's look, modelled on Linear: near-black canvas, hairlines, Inter, quiet hovers.

Every button, field and surface is styled here, so nothing falls back to the
platform look halfway through a window. Colour is reserved for meaning: the one
primary action, a code about to expire, an error.
"""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QFontDatabase, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

APP_NAME = "Riot MFA Manager"

# One rhythm for every dialog: 20px edges, 12px between blocks.
DIALOG_MARGIN = 20
DIALOG_SPACING = 12

ASSETS = Path(__file__).resolve().parent / "assets"
FONT_FAMILY = "Inter"
FONT_STACK = '"Inter", ".AppleSystemUIFont", sans-serif'

DARK = {
    "bg": "#0f1011",
    "surface": "#151618",
    "hover": "#17181b",
    "active": "#1c1d21",
    "divider": "#202125",
    "border": "#26272b",
    "border_strong": "#34353a",
    "text": "#f7f8f8",
    "secondary": "#8a8f98",
    "tertiary": "#62666d",
    "accent": "#5e6ad2",
    "accent_hover": "#6e79d6",
    "accent_text": "#ffffff",
    "button": "#1c1d21",
    "button_hover": "#23252a",
    "track": "#26272b",
    "selection": "#2c2f4a",
    "warn": "#f2994a",
    "error": "#eb5757",
    "success": "#4cb782",
    # Older names kept for widgets that still ask for them.
    "muted": "#8a8f98",
    "card": "#151618",
}

_current = dict(DARK)


def colors() -> dict:
    """The active palette, for widgets that paint themselves."""
    return _current


def stylesheet(c: dict) -> str:
    return f"""
QMainWindow, QDialog {{
    background: {c['bg']};
}}
QWidget {{
    color: {c['text']};
    font-family: {FONT_STACK};
    font-size: 13px;
}}
QLabel#heading {{
    font-size: 15px;
    font-weight: 600;
}}
QLabel#title {{
    font-size: 13px;
    font-weight: 600;
}}
QLabel#count {{
    color: {c['tertiary']};
    font-size: 12px;
    font-weight: 500;
}}
QLabel#muted, QLabel#secondary {{
    color: {c['secondary']};
}}
QLabel#tertiary {{
    color: {c['tertiary']};
    font-size: 12px;
}}
QLabel#error {{
    color: {c['error']};
}}
QLabel#copied {{
    color: {c['text']};
    font-size: 12px;
}}
QLabel#success {{
    color: {c['success']};
}}
QFrame#divider {{
    background: {c['divider']};
    border: none;
    max-height: 1px;
    min-height: 1px;
}}

QPushButton {{
    background: {c['button']};
    border: 1px solid {c['border']};
    border-radius: 6px;
    padding: 6px 12px;
    font-weight: 500;
}}
QPushButton:hover {{
    background: {c['button_hover']};
    border-color: {c['border_strong']};
}}
QPushButton:disabled {{
    color: {c['tertiary']};
}}
QPushButton[primary="true"] {{
    background: {c['accent']};
    border: 1px solid {c['accent']};
    color: {c['accent_text']};
}}
QPushButton[primary="true"]:hover {{
    background: {c['accent_hover']};
    border-color: {c['accent_hover']};
}}
QPushButton[primary="true"]:disabled {{
    background: {c['button']};
    border-color: {c['border']};
    color: {c['tertiary']};
}}
QPushButton#link {{
    background: transparent;
    border: none;
    color: {c['secondary']};
    padding: 0;
}}
QPushButton#link:hover {{
    color: {c['text']};
}}
QPushButton#ghost {{
    background: transparent;
    border: none;
    color: {c['secondary']};
}}
QPushButton#ghost:hover {{
    background: {c['hover']};
    color: {c['text']};
}}

QLineEdit {{
    background: {c['surface']};
    border: 1px solid {c['border']};
    border-radius: 6px;
    padding: 6px 10px;
    selection-background-color: {c['selection']};
}}
QLineEdit:hover {{
    border-color: {c['border_strong']};
}}
QLineEdit:focus {{
    border-color: {c['accent']};
}}
QCheckBox::indicator {{
    width: 14px;
    height: 14px;
    border-radius: 4px;
    border: 1px solid {c['border_strong']};
    background: {c['surface']};
}}
QCheckBox::indicator:checked {{
    background: {c['accent']};
    border: 1px solid {c['accent']};
}}
QProgressBar {{
    border: none;
    border-radius: 1px;
    background: {c['track']};
    max-height: 2px;
}}
QProgressBar::chunk {{
    border-radius: 1px;
    background: {c['accent']};
}}

QScrollArea, QScrollArea > QWidget > QWidget {{
    background: transparent;
    border: none;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 6px;
}}
QScrollBar::handle:vertical {{
    background: {c['border']};
    border-radius: 3px;
    min-height: 24px;
}}
QScrollBar::add-line, QScrollBar::sub-line,
QScrollBar::add-page, QScrollBar::sub-page {{
    background: none;
    height: 0;
}}

QFrame#row {{
    background: transparent;
    border: none;
    border-radius: 6px;
}}
QFrame#row:hover {{
    background: {c['hover']};
}}
QFrame#row:focus {{
    background: {c['active']};
}}
QFrame#row QLabel {{
    background: transparent;
}}
QLabel#name {{
    font-weight: 500;
}}
QToolButton#icon {{
    background: transparent;
    border: none;
    border-radius: 6px;
    color: {c['secondary']};
    font-size: 15px;
    min-width: 26px;
    min-height: 26px;
    max-width: 26px;
    max-height: 26px;
}}
QToolButton#icon:hover {{
    background: {c['hover']};
    color: {c['text']};
}}
QToolButton#icon::menu-indicator {{
    image: none;
    width: 0;
}}
QMenu {{
    background: {c['surface']};
    border: 1px solid {c['border']};
    border-radius: 8px;
    padding: 4px;
}}
QMenu::item {{
    padding: 5px 24px 5px 10px;
    border-radius: 4px;
}}
QMenu::item:selected {{
    background: {c['active']};
}}
QMenu::item:disabled {{
    color: {c['tertiary']};
}}
QMenu::separator {{
    height: 1px;
    background: {c['border']};
    margin: 4px 2px;
}}
QToolTip {{
    background: {c['surface']};
    color: {c['text']};
    border: 1px solid {c['border']};
    border-radius: 4px;
    padding: 3px 6px;
}}
"""


def load_fonts() -> None:
    """Register the bundled Inter weights; the stylesheet falls back if this fails."""
    for path in sorted((ASSETS / "fonts").glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(path))


def apply(app: QApplication) -> None:
    """Style the whole app in the dark palette, whatever the system setting."""
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    load_fonts()
    if FONT_FAMILY in QFontDatabase.families():
        font = QFont(FONT_FAMILY)
        font.setPixelSize(13)
        app.setFont(font)
    app.setStyleSheet(stylesheet(_current))


def code_font(pixel_size: int = 20) -> QFont:
    """Tabular figures so the code doesn't jiggle as digits change."""
    font = QFont(FONT_FAMILY)
    font.setPixelSize(pixel_size)
    font.setWeight(QFont.Weight.DemiBold)
    font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.5)
    try:
        font.setFeature(QFont.Tag("tnum"), 1)
    except Exception:
        font.setStyleHint(QFont.StyleHint.Monospace)
    return font


def rank_pixmap(tier: int) -> QPixmap | None:
    """The bundled Valorant rank icon for a competitive tier, or None."""
    path = ASSETS / "ranks" / f"{tier}.png"
    if not path.exists():
        return None
    pixmap = QPixmap(str(path))
    return None if pixmap.isNull() else pixmap


def set_role(label, role: str) -> None:
    """Switch a status label between plain, error and success styling."""
    label.setObjectName(role)
    label.style().unpolish(label)
    label.style().polish(label)


def primary_button(text: str) -> QPushButton:
    """The one main action on a screen, filled in the accent."""
    button = QPushButton(text)
    button.setProperty("primary", True)
    button.setDefault(True)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


def dialog_buttons(primary: QPushButton) -> QDialogButtonBox:
    """Cancel plus the primary action, in the platform's order."""
    box = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
    box.button(QDialogButtonBox.StandardButton.Cancel).setAutoDefault(False)
    box.addButton(primary, QDialogButtonBox.ButtonRole.AcceptRole)
    return box


def dialog_layout(dialog: QDialog) -> QVBoxLayout:
    """The standard dialog layout, so every dialog has the same edges and gaps."""
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(DIALOG_MARGIN, DIALOG_MARGIN, DIALOG_MARGIN, DIALOG_MARGIN)
    layout.setSpacing(DIALOG_SPACING)
    return layout


def fit_height(dialog: QDialog) -> None:
    """Grow the dialog so wrapped text set after it was built isn't clipped.

    Qt sizes a top-level dialog once and ignores height-for-width afterwards,
    so a long status or error line would otherwise keep its old height.
    """
    layout = dialog.layout()
    if layout is None:
        return
    layout.activate()
    width = dialog.width()
    needed = layout.totalHeightForWidth(width) if layout.hasHeightForWidth() else -1
    needed = max(needed, layout.totalMinimumSize().height())
    if needed > dialog.height():
        dialog.resize(width, needed)


class ConfirmDialog(QDialog):
    """A two-button question in the app's style: Cancel and one action."""

    def __init__(self, title: str, heading: str, body: str, action: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setFixedWidth(360)
        layout = dialog_layout(self)
        head = QLabel(heading)
        head.setObjectName("heading")
        head.setWordWrap(True)
        text = QLabel(body)
        text.setObjectName("muted")
        text.setWordWrap(True)
        layout.addWidget(head)
        layout.addWidget(text)
        layout.addSpacing(DIALOG_SPACING // 2)
        self.action_button = primary_button(action)
        buttons = dialog_buttons(self.action_button)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        fit_height(self)


def confirm(parent, title: str, heading: str, body: str, action: str) -> bool:
    """Ask a yes/no question; True if the user chose the action."""
    return ConfirmDialog(title, heading, body, action, parent).exec() == QDialog.DialogCode.Accepted
