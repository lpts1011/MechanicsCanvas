"""One-off tool: make the PNG icons and the preview picture for shared links.

Run with the desktop environment (it needs PySide6):

    QT_QPA_PLATFORM=offscreen .venv/bin/python web/make_icons.py

The outputs in web/icons/ are committed; the site build only copies them.
"""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

from mechanicscanvas import api

WEB = Path(__file__).resolve().parent
ICONS = WEB / "icons"
ICON = WEB.parent / "assets" / "icon" / "MechanicsCanvas.png"
EXAMPLE = "4 kg on slope 30°, μ = 0.25 — rope over pulley — 5 kg hanging"


def icon(size: int, *, square: bool = False) -> QImage:
    """The app icon without the empty edge; iOS cuts corners itself, so it gets a full square."""
    whole = QImage(str(ICON))
    edge = whole.width() * 100 // 1024
    inner = whole.copy(edge, edge, whole.width() - 2 * edge, whole.height() - 2 * edge)
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor("#14286b") if square else Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.drawImage(QRectF(0, 0, size, size), inner)
    painter.end()
    return image


def preview() -> QImage:
    image = QImage(1200, 630, QImage.Format.Format_RGB32)
    image.fill(QColor("#c0c0c0"))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.fillRect(0, 0, 1200, 72, QColor("#000080"))
    painter.setPen(QColor("#ffffff"))
    painter.setFont(QFont("Verdana", 28, QFont.Weight.Bold))
    painter.drawText(QRectF(28, 0, 1100, 72), Qt.AlignmentFlag.AlignVCenter, "MechanicsCanvas")
    painter.setPen(QColor("#000000"))
    painter.setFont(QFont("Verdana", 36, QFont.Weight.Bold))
    words = "Paste your force problem.\n\nSee the forces,\nthen the working."
    painter.drawText(QRectF(36, 72, 540, 558), Qt.AlignmentFlag.AlignVCenter, words)
    pane = QRectF(590, 104, 578, 494)
    painter.fillRect(pane, QColor("#ffffff"))
    renderer = QSvgRenderer(QByteArray(api.frame(EXAMPLE).encode()))
    size = renderer.defaultSize()
    scale = min((pane.width() - 24) / size.width(), (pane.height() - 24) / size.height())
    w, h = size.width() * scale, size.height() * scale
    place = QRectF(pane.center().x() - w / 2, pane.center().y() - h / 2, w, h)
    renderer.render(painter, place)
    painter.end()
    return image


def main() -> None:
    _app = QGuiApplication([])
    ICONS.mkdir(exist_ok=True)
    for size in (192, 512):
        icon(size).save(str(ICONS / f"icon-{size}.png"))
    icon(180, square=True).save(str(ICONS / "icon-180.png"))
    preview().save(str(ICONS / "preview.png"))


if __name__ == "__main__":
    main()
