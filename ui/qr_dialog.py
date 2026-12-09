"""QrSignInDialog — accept a QR payload (pasted, or read from an image) (R9.1).

Shown only for QR-capable accounts. On an expired session the caller reports
that re-authentication is required.
"""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)


class QrSignInDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("QR sign-in")
        self.setModal(True)
        self._payload: str | None = None

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Paste the QR payload, or load it from an image file:"))

        row = QHBoxLayout()
        self._field = QLineEdit()
        self._field.setPlaceholderText("QR payload")
        from_image = QPushButton("From image…")
        from_image.clicked.connect(self._load_image)
        row.addWidget(self._field)
        row.addWidget(from_image)
        layout.addLayout(row)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._submit)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @property
    def payload(self) -> str | None:
        return self._payload

    def _load_image(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self, "Open QR image", "", "Images (*.png *.jpg *.jpeg *.bmp)"
        )
        if not filename:
            return
        payload = _decode_qr_image(filename)
        if payload:
            self._field.setText(payload)

    def _submit(self) -> None:
        text = self._field.text().strip()
        if text:
            self._payload = text
            self.accept()


def _decode_qr_image(path: str) -> str | None:
    """Best-effort QR decode from an image file.

    Uses pyzbar+Pillow if available; otherwise returns None so the user can
    paste the payload instead. QR decoding is not a core dependency.
    """
    try:
        from PIL import Image  # type: ignore
        from pyzbar.pyzbar import decode  # type: ignore
    except Exception:
        return None
    try:
        results = decode(Image.open(path))
        if results:
            return results[0].data.decode("utf-8", errors="replace")
    except Exception:
        return None
    return None
