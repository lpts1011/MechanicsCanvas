"""Draw the MechanicsCanvas app icon and write .icns, .ico, and PNG files.

Run from the repository root after changing the design:

    QT_QPA_PLATFORM=offscreen python scripts/make_icon.py

The icon is drawn with Qt, and the .icns/.ico containers are written directly
(both accept PNG-encoded images), so no macOS-only tools or Pillow are needed.
"""

from __future__ import annotations

import os
import struct
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
)

ASSETS = Path("assets/icon")
PACKAGE_ICON = Path("src/mechanicscanvas/resources/icon.png")


def draw_icon(size: int = 1024) -> QImage:
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(size / 1024, size / 1024)

    # Rounded-square body inside Apple's 824 px icon grid.
    body = QRectF(100, 100, 824, 824)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#14286b"))
    painter.drawRoundedRect(body, 185, 185)

    def line(colour: str, width: float = 30) -> None:
        pen = QPen(QColor(colour), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)

    # The slope.
    line("#e2e8f0")
    painter.setBrush(QColor("#2b458f"))
    painter.drawPolygon(QPolygonF([QPointF(210, 744), QPointF(640, 744), QPointF(640, 470)]))

    # Rope from the block on the slope, over the pulley, to the hanging block.
    line("#fbbf24", 24)
    rope = QPainterPath(QPointF(420, 492))
    rope.lineTo(622, 363)
    rope.arcTo(QRectF(592, 352, 128, 128), 122.5, -122.5)
    rope.lineTo(720, 580)
    painter.drawPath(rope)
    line("#e2e8f0", 26)
    painter.setBrush(QColor("#14286b"))
    painter.drawEllipse(QPointF(656, 416), 52, 52)

    # The blocks.
    line("#7c2d12", 14)
    painter.setBrush(QColor("#f87171"))
    painter.save()
    painter.translate(382, 536)
    painter.rotate(-32.5)
    painter.drawRect(QRectF(-84, -58, 168, 106))
    painter.restore()
    painter.setBrush(QColor("#60a5fa"))
    line("#1e3a8a", 14)
    painter.setBrush(QColor("#60a5fa"))
    painter.drawRect(QRectF(660, 580, 132, 120))
    painter.end()
    return image


def png_bytes(image: QImage) -> bytes:
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise RuntimeError("Could not encode PNG")
    return bytes(data.data())


def scaled(master: QImage, size: int) -> QImage:
    return master.scaled(
        size,
        size,
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )


def write_icns(path: Path, master: QImage) -> None:
    # PNG-backed ICNS element types and their pixel sizes.
    elements = (
        (b"icp4", 16),
        (b"icp5", 32),
        (b"ic11", 32),
        (b"ic12", 64),
        (b"ic07", 128),
        (b"ic08", 256),
        (b"ic13", 256),
        (b"ic09", 512),
        (b"ic14", 512),
        (b"ic10", 1024),
    )
    chunks = b""
    for kind, size in elements:
        data = png_bytes(scaled(master, size))
        chunks += kind + struct.pack(">I", len(data) + 8) + data
    path.write_bytes(b"icns" + struct.pack(">I", len(chunks) + 8) + chunks)


def write_ico(path: Path, master: QImage) -> None:
    sizes = (16, 24, 32, 48, 64, 128, 256)
    images = [png_bytes(scaled(master, size)) for size in sizes]
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = len(header) + 16 * len(images)
    directory = b""
    for size, data in zip(sizes, images, strict=True):
        dimension = 0 if size == 256 else size  # 0 means 256 in the ICO directory
        directory += struct.pack("<BBBBHHII", dimension, dimension, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    path.write_bytes(header + directory + b"".join(images))


def main() -> None:
    QGuiApplication([])
    master = draw_icon(1024)
    ASSETS.mkdir(parents=True, exist_ok=True)
    PACKAGE_ICON.parent.mkdir(parents=True, exist_ok=True)
    (ASSETS / "MechanicsCanvas.png").write_bytes(png_bytes(master))
    write_icns(ASSETS / "MechanicsCanvas.icns", master)
    write_ico(ASSETS / "MechanicsCanvas.ico", master)
    PACKAGE_ICON.write_bytes(png_bytes(scaled(master, 256)))
    for path in (*sorted(ASSETS.iterdir()), PACKAGE_ICON):
        print(f"{path}  {path.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
