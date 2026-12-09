"""The app's look: a neutral monochrome palette for dark and light, every control styled.

Every button, field and surface is styled here, so nothing falls back to the
platform look halfway through a window. The palette follows the system
light/dark setting and updates live when it changes.
"""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QApplication, QDialogButtonBox, QPushButton

APP_NAME = "Riot MFA Manager"

DARK = {
    "bg": "#161618",
    "card": "#1f1f22",
    "card_hover": "#252528",
    "border": "#2e2e32",
    "focus": "#8e8e96",
    "text": "#ededef",
    "muted": "#8e8e96",
    "accent": "#ededef",
    "accent_hover": "#ffffff",
    "accent_text": "#161618",
    "button": "#2a2a2e",
    "button_hover": "#343439",
    "track": "#2e2e32",
    "selection": "#3a3a40",
    "urgent": "#f5a524",
    "error": "#f87171",
    "success": "#4ade80",
}

LIGHT = {
    "bg": "#f5f5f6",
    "card": "#ffffff",
    "card_hover": "#fafafa",
    "border": "#e4e4e7",
    "focus": "#71717a",
    "text": "#18181b",
    "muted": "#71717a",
    "accent": "#18181b",
    "accent_hover": "#3f3f46",
    "accent_text": "#ffffff",
    "button": "#ebebed",
    "button_hover": "#e0e0e3",
    "track": "#ebebed",
    "selection": "#d4d4d8",
    "urgent": "#c2680c",
    "error": "#dc2626",
    "success": "#15803d",
}

_current = dict(DARK)


def colors() -> dict:
    """The active palette, for widgets that paint themselves."""
    return _current


def is_dark(app: QApplication) -> bool:
    scheme = app.styleHints().colorScheme()
    if scheme != Qt.ColorScheme.Unknown:
        return scheme == Qt.ColorScheme.Dark
    return app.palette().window().color().lightness() < 128


def stylesheet(c: dict) -> str:
    return f"""
QMainWindow, QDialog {{
    background: {c['bg']};
}}
QWidget {{
    color: {c['text']};
    font-size: 13px;
}}
QLabel#heading {{
    font-size: 17px;
    font-weight: 600;
}}
QLabel#muted {{
    color: {c['muted']};
}}
QLabel#error {{
    color: {c['error']};
}}
QLabel#success {{
    color: {c['success']};
}}

QPushButton {{
    background: {c['button']};
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 7px 14px;
    font-weight: 500;
}}
QPushButton:hover {{
    background: {c['button_hover']};
}}
QPushButton:disabled {{
    color: {c['muted']};
}}
QPushButton[primary="true"] {{
    background: {c['accent']};
    color: {c['accent_text']};
    font-weight: 600;
}}
QPushButton[primary="true"]:hover {{
    background: {c['accent_hover']};
}}
QPushButton[primary="true"]:disabled {{
    background: {c['button']};
    color: {c['muted']};
}}
QPushButton#link {{
    background: transparent;
    color: {c['muted']};
    padding: 0;
    font-weight: 500;
}}
QPushButton#link:hover {{
    color: {c['text']};
}}
QPushButton#ghost {{
    background: transparent;
    color: {c['muted']};
}}
QPushButton#ghost:hover {{
    background: {c['button']};
    color: {c['text']};
}}

QLineEdit {{
    background: {c['card']};
    border: 1px solid {c['border']};
    border-radius: 8px;
    padding: 7px 10px;
    selection-background-color: {c['selection']};
}}
QLineEdit:focus {{
    border: 1px solid {c['focus']};
}}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid {c['border']};
    background: {c['card']};
}}
QCheckBox::indicator:checked {{
    background: {c['accent']};
    border: 1px solid {c['accent']};
}}
QProgressBar {{
    border: none;
    border-radius: 2px;
    background: {c['track']};
    max-height: 4px;
}}
QProgressBar::chunk {{
    border-radius: 2px;
    background: {c['accent']};
}}

QScrollArea, QScrollArea > QWidget > QWidget {{
    background: transparent;
    border: none;
}}
QFrame#card {{
    background: {c['card']};
    border: 1px solid {c['border']};
    border-radius: 12px;
}}
QFrame#card:hover {{
    background: {c['card_hover']};
}}
QFrame#card:focus {{
    border: 1px solid {c['focus']};
}}
QFrame#card QLabel {{
    background: transparent;
}}
QLabel#code {{
    font-size: 30px;
    font-weight: 600;
    letter-spacing: 1px;
}}
QLabel#name {{
    font-weight: 600;
}}
QLabel#code[urgent="true"] {{
    color: {c['urgent']};
}}
QToolButton#more {{
    background: transparent;
    border: none;
    border-radius: 6px;
    color: {c['muted']};
    padding: 0 6px;
    font-size: 16px;
}}
QToolButton#more:hover {{
    background: {c['button']};
    color: {c['text']};
}}
QToolButton#more::menu-indicator {{
    image: none;
    width: 0;
}}
QMenu {{
    background: {c['card']};
    border: 1px solid {c['border']};
    border-radius: 8px;
    padding: 4px;
}}
QMenu::item {{
    padding: 6px 14px;
    border-radius: 6px;
}}
QMenu::item:selected {{
    background: {c['button']};
}}
QMenu::separator {{
    height: 1px;
    background: {c['border']};
    margin: 4px 6px;
}}
QToolTip {{
    background: {c['card']};
    color: {c['text']};
    border: 1px solid {c['border']};
}}
"""


def apply(app: QApplication) -> None:
    """Style the whole app and follow system light/dark changes."""

    def restyle() -> None:
        _current.clear()
        _current.update(DARK if is_dark(app) else LIGHT)
        app.setStyleSheet(stylesheet(_current))

    restyle()
    app.styleHints().colorSchemeChanged.connect(lambda _scheme: restyle())


def code_font(point_size: int = 26) -> QFont:
    font = QFont()
    font.setPointSize(point_size)
    font.setWeight(QFont.Weight.DemiBold)
    font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.5)
    try:
        font.setFeature(QFont.Tag("tnum"), 1)
    except Exception:
        font.setStyleHint(QFont.StyleHint.Monospace)
    return font


def set_role(label, role: str) -> None:
    """Switch a status label between plain, error and success styling."""
    label.setObjectName(role)
    label.style().unpolish(label)
    label.style().polish(label)


def primary_button(text: str) -> QPushButton:
    """The one main action on a screen, filled in the text color."""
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
