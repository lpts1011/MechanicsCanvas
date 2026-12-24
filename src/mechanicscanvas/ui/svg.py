"""Showing the SVG drawings of ``drawing/`` with Qt."""

from __future__ import annotations

from functools import cache

from PySide6.QtCore import QByteArray, QRectF
from PySide6.QtGui import QColor, QFont, QFontInfo, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

from mechanicscanvas.drawing.canvas import FONT

from .theme import READING_FAMILIES, SURFACE


@cache
def _family() -> str:
    """The first of the reading fonts that this computer has."""
    return QFontInfo(QFont(list(READING_FAMILIES))).family()


def load(renderer: QSvgRenderer, svg: str) -> None:
    # Qt takes a list of fonts for the name of a single one, and then finds none.
    svg = svg.replace(f'font-family="{FONT}"', f'font-family="{_family()}"')
    renderer.load(QByteArray(svg.encode("utf-8")))


def svg_image(svg: str, scale: float = 3.0) -> QImage:
    """A drawing as a picture, ``scale`` pixels for each of its units."""
    renderer = QSvgRenderer()
    load(renderer, svg)
    size = renderer.viewBoxF().size()
    image = QImage(
        max(1, round(size.width() * scale)),
        max(1, round(size.height() * scale)),
        QImage.Format.Format_ARGB32_Premultiplied,
    )
    image.setDevicePixelRatio(scale)
    image.fill(QColor(SURFACE))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size.width(), size.height()))
    painter.end()
    return image
