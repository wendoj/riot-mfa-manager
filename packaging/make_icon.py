"""Draw the app icon and write icon.png, icon.icns (macOS) and icon.ico (Windows).

Run from the project root:  python packaging/make_icon.py
The outputs are committed, so builds do not need to run this.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen

OUT = Path(__file__).resolve().parent / "icon"


def draw(size: int) -> QImage:
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = size / 1024

    # macOS icon grid: an 824 px body centred in the 1024 canvas.
    body = QRectF(100 * s, 100 * s, 824 * s, 824 * s)
    path = QPainterPath()
    path.addRoundedRect(body, 185 * s, 185 * s)
    grad = QLinearGradient(body.topLeft(), body.bottomLeft())
    grad.setColorAt(0, QColor("#2a2a2f"))
    grad.setColorAt(1, QColor("#121214"))
    p.fillPath(path, QBrush(grad))
    p.setPen(QPen(QColor(255, 255, 255, 28), 3 * s))
    p.drawPath(path)

    centre = body.center()
    ring = QRectF(centre.x() - 250 * s, centre.y() - 250 * s, 500 * s, 500 * s)
    track = QPen(QColor(255, 255, 255, 40), 56 * s)
    p.setPen(track)
    p.drawEllipse(ring)
    arc = QPen(QColor("#ededef"), 56 * s)
    arc.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(arc)
    p.drawArc(ring, 90 * 16, int(0.72 * 360 * 16))

    # Keyhole.
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#ededef"))
    p.drawEllipse(QPointF(centre.x(), centre.y() - 40 * s), 70 * s, 70 * s)
    stem = QPainterPath()
    stem.moveTo(centre.x() - 38 * s, centre.y() - 10 * s)
    stem.lineTo(centre.x() + 38 * s, centre.y() - 10 * s)
    stem.lineTo(centre.x() + 56 * s, centre.y() + 120 * s)
    stem.lineTo(centre.x() - 56 * s, centre.y() + 120 * s)
    stem.closeSubpath()
    p.drawPath(stem)
    p.end()
    return img


def main() -> int:
    QGuiApplication(sys.argv)
    OUT.mkdir(exist_ok=True)
    draw(1024).save(str(OUT / "icon.png"))

    # Windows .ico: Qt's ICO writer stores one image per file, so build the
    # multi-size file by hand from PNG-compressed entries.
    import struct
    from PyQt6.QtCore import QBuffer, QIODevice

    entries = []
    for size in (16, 24, 32, 48, 64, 128, 256):
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        draw(size).save(buf, "PNG")
        entries.append((size, bytes(buf.data())))
    header = struct.pack("<HHH", 0, 1, len(entries))
    offset = 6 + 16 * len(entries)
    directory, blobs = b"", b""
    for size, data in entries:
        dim = 0 if size == 256 else size
        directory += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
        blobs += data
    (OUT / "icon.ico").write_bytes(header + directory + blobs)

    if sys.platform == "darwin":
        with tempfile.TemporaryDirectory() as tmp:
            iconset = Path(tmp) / "icon.iconset"
            iconset.mkdir()
            for base in (16, 32, 128, 256, 512):
                draw(base).save(str(iconset / f"icon_{base}x{base}.png"))
                draw(base * 2).save(str(iconset / f"icon_{base}x{base}@2x.png"))
            subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(OUT / "icon.icns")], check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
