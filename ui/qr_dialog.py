"""QrSignInDialog - approve a Riot QR sign-in for one account.

The QR can be pasted as a link, pasted as a screenshot, or loaded from an image
file. Approval runs on a worker thread so the window stays responsive.
"""

from __future__ import annotations

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
)

from core.account_manager import AccountManager
from core.errors import CaptureError, SessionExpiredError

from .theme import dialog_buttons, dialog_layout, fit_height, primary_button, set_role


NO_DECODER = (
    "Reading QR images needs zxing-cpp: pip install zxing-cpp. "
    "Until then, paste the QR link instead."
)


class _ApproveWorker(QThread):
    succeeded = pyqtSignal()
    failed = pyqtSignal(str)

    def __init__(self, manager: AccountManager, account_id: str, payload: str):
        super().__init__()
        self._manager = manager
        self._account_id = account_id
        self._payload = payload

    def run(self) -> None:
        try:
            self._manager.approve_qr(self._account_id, self._payload)
            self.succeeded.emit()
        except SessionExpiredError as exc:
            self.failed.emit(str(exc))
        except CaptureError as exc:
            self.failed.emit(exc.reason)
        except Exception:
            self.failed.emit("Couldn't approve the sign-in. Try again.")


class QrSignInDialog(QDialog):
    def __init__(self, manager: AccountManager, account_id: str, parent=None):
        super().__init__(parent)
        self._manager = manager
        self._account_id = account_id
        self._worker: _ApproveWorker | None = None
        self._done = False
        self.setWindowTitle("Approve QR sign-in")
        self.setModal(True)
        self.setMinimumWidth(420)

        layout = dialog_layout(self)

        intro = QLabel(
            "On the Riot sign-in screen, choose to sign in with a QR code. "
            "Take a screenshot of the code, then paste it here."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        row = QHBoxLayout()
        self._paste_btn = QPushButton("Paste screenshot or link")
        self._paste_btn.clicked.connect(self._paste)
        self._image_btn = QPushButton("Open image…")
        self._image_btn.clicked.connect(self._load_image)
        for button in (self._paste_btn, self._image_btn):
            button.setAutoDefault(False)
        row.addWidget(self._paste_btn, 1)
        row.addWidget(self._image_btn)
        layout.addLayout(row)

        self._field = QLineEdit()
        self._field.setPlaceholderText("QR link appears here")
        self._field.setClearButtonEnabled(True)
        self._field.textChanged.connect(self._on_text_changed)
        layout.addWidget(self._field)

        self._status = QLabel("")
        self._status.setWordWrap(True)
        self._status.setVisible(False)
        layout.addWidget(self._status)

        self._approve_btn = primary_button("Approve sign-in")
        self._approve_btn.setEnabled(False)
        self._buttons = dialog_buttons(self._approve_btn)
        self._buttons.accepted.connect(self._submit)
        self._buttons.rejected.connect(self.reject)
        layout.addWidget(self._buttons)

    def _show_status(self, text: str, role: str = "") -> None:
        self._status.setText(text)
        set_role(self._status, role)
        self._status.setVisible(bool(text))
        fit_height(self)

    def _on_text_changed(self, text: str) -> None:
        if not self._done:
            self._approve_btn.setEnabled(bool(text.strip()))
            self._show_status("")

    def _paste(self) -> None:
        clipboard = QApplication.clipboard()
        image = clipboard.image()
        if not image.isNull():
            if not _decoder_available():
                self._show_status(NO_DECODER, "error")
                return
            payload = _decode_qr_qimage(image)
            if payload:
                self._field.setText(payload)
            else:
                self._show_status(
                    "Couldn't find a QR code in that screenshot. Capture just the "
                    "code and try again.",
                    "error",
                )
            return
        text = clipboard.text().strip()
        if text:
            self._field.setText(text)
        else:
            self._show_status("The clipboard is empty. Take a screenshot of the QR code first.", "error")

    def _load_image(self) -> None:
        if not _decoder_available():
            self._show_status(NO_DECODER, "error")
            return
        filename, _ = QFileDialog.getOpenFileName(
            self, "Open QR image", "", "Images (*.png *.jpg *.jpeg *.bmp)"
        )
        if not filename:
            return
        payload = _decode_qr_qimage(QImage(filename))
        if payload:
            self._field.setText(payload)
        else:
            self._show_status("Couldn't find a QR code in that image.", "error")

    def _submit(self) -> None:
        if self._done:
            self.accept()
            return
        payload = self._field.text().strip()
        if not payload or (self._worker is not None and self._worker.isRunning()):
            return
        self._approve_btn.setEnabled(False)
        self._field.setEnabled(False)
        self._show_status("Approving…")
        self._worker = _ApproveWorker(self._manager, self._account_id, payload)
        self._worker.succeeded.connect(self._on_success)
        self._worker.failed.connect(self._on_failure)
        self._worker.start()

    def reject(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        super().reject()

    def closeEvent(self, event) -> None:
        if self._worker is not None and self._worker.isRunning():
            event.ignore()
            return
        super().closeEvent(event)

    def _on_success(self) -> None:
        self._done = True
        self._show_status("Signed in. You can go back to Riot.", "success")
        self._approve_btn.setText("Done")
        self._approve_btn.setEnabled(True)
        self._buttons.button(QDialogButtonBox.StandardButton.Cancel).setVisible(False)
        self._paste_btn.setEnabled(False)
        self._image_btn.setEnabled(False)

    def _on_failure(self, reason: str) -> None:
        self._field.setEnabled(True)
        self._approve_btn.setEnabled(bool(self._field.text().strip()))
        self._show_status(reason, "error")


def _decode_qr_qimage(image: QImage) -> str | None:
    """Best-effort QR decode with zxing-cpp; None if no code is found."""
    if image.isNull():
        return None
    try:
        import zxingcpp  # type: ignore

        gray = image.convertToFormat(QImage.Format.Format_Grayscale8)
        pixels = bytes(gray.constBits().asarray(gray.sizeInBytes()))
        view = zxingcpp.ImageView(
            pixels, gray.width(), gray.height(), zxingcpp.ImageFormat.Lum, gray.bytesPerLine()
        )
        results = zxingcpp.read_barcodes(view, formats=zxingcpp.BarcodeFormat.QRCode)
    except Exception:
        return None
    return next((r.text for r in results if r.text), None)


def _decoder_available() -> bool:
    try:
        import zxingcpp  # type: ignore  # noqa: F401
    except Exception:
        return False
    return True
