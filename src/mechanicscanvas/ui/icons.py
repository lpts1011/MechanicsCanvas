"""Classic toolbar and palette icons drawn with QPainter.

Icons use a 24 × 24 design grid and are rendered at 2× for high-density screens.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

from .theme import ACCENT_DARK, FORCE_COLOURS

_SCALE = 2


def _path(*points: tuple[float, float]) -> QPainterPath:
    path = QPainterPath(QPointF(*points[0]))
    for point in points[1:]:
        path.lineTo(QPointF(*point))
    return path


def _fill(p: QPainter, colour: str, outline: str | None = None) -> None:
    fill = QColor(colour)
    pen = QPen(QColor(outline) if outline else fill.darker(155), 1.3)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(fill)


def _new(p: QPainter) -> None:
    _fill(p, "#ffffff", "#47648b")
    p.drawPath(_path((4, 2), (14, 2), (19, 7), (19, 22), (4, 22), (4, 2)))
    p.drawPath(_path((14, 2), (14, 7), (19, 7)))
    p.setPen(QPen(QColor("#278420"), 2.5))
    p.drawLine(QPointF(11, 10), QPointF(11, 18))
    p.drawLine(QPointF(7, 14), QPointF(15, 14))


def _open(p: QPainter) -> None:
    _fill(p, "#e5a53c")
    p.drawPath(_path((2, 5), (9, 5), (11, 7), (20, 7), (20, 20), (2, 20), (2, 5)))
    _fill(p, "#ffdb65", "#a16d0c")
    p.drawPath(_path((2, 20), (5, 10), (23, 10), (20, 20), (2, 20)))


def _save(p: QPainter) -> None:
    _fill(p, "#4979c6")
    p.drawPath(_path((3, 3), (17, 3), (21, 7), (21, 21), (3, 21), (3, 3)))
    p.fillRect(QRectF(7, 4, 9, 6), QColor("#e4e4e4"))
    p.fillRect(QRectF(12, 4, 2, 5), QColor("#404040"))
    p.fillRect(QRectF(6, 13, 12, 7), QColor("#ffffff"))
    p.drawLine(QPointF(8, 16), QPointF(16, 16))


def _undo(p: QPainter) -> None:
    _fill(p, "#4181d2")
    path = _path((2, 10), (11, 3), (11, 7))
    path.cubicTo(19, 7, 23, 12, 21, 21)
    path.cubicTo(19, 15, 16, 13, 11, 13)
    path.lineTo(11, 17)
    path.closeSubpath()
    p.drawPath(path)


def _redo(p: QPainter) -> None:
    p.translate(24, 0)
    p.scale(-1, 1)
    _undo(p)


def _play(p: QPainter) -> None:
    _fill(p, "#3b9f32")
    p.drawPolygon(QPolygonF([QPointF(5, 3), QPointF(21, 12), QPointF(5, 21)]))


def _pause(p: QPainter) -> None:
    _fill(p, "#db8421")
    for x in (5, 14):
        p.drawRect(QRectF(x, 3, 5, 18))


def _help(p: QPainter) -> None:
    _fill(p, "#2a6fc9")
    p.drawEllipse(QPointF(12, 12), 10, 10)
    font = QFont()
    font.setPixelSize(18)
    font.setBold(True)
    p.setFont(font)
    p.setPen(Qt.GlobalColor.white)
    p.drawText(QRectF(2, 2, 20, 20), Qt.AlignmentFlag.AlignCenter, "?")


def _examples(p: QPainter) -> None:
    _fill(p, "#ffcf36", "#9c6700")
    p.drawEllipse(QPointF(12, 9), 7, 7)
    p.drawRect(QRectF(9, 15, 6, 3))
    p.setPen(QPen(QColor("#555555"), 2))
    p.drawLine(QPointF(9, 20), QPointF(15, 20))
    p.drawLine(QPointF(10, 22), QPointF(14, 22))


def _trash(p: QPainter) -> None:
    p.drawLine(QPointF(4, 7), QPointF(20, 7))
    p.drawPath(_path((9, 7), (9, 4), (15, 4), (15, 7)))
    p.drawPath(_path((6, 7), (7, 20), (17, 20), (18, 7)))
    p.drawLine(QPointF(10, 11), QPointF(10, 16))
    p.drawLine(QPointF(14, 11), QPointF(14, 16))


def _magnifier(p: QPainter) -> None:
    p.setBrush(QColor("#cceaff"))
    p.drawEllipse(QPointF(10, 10), 7, 7)
    p.drawLine(QPointF(14.5, 14.5), QPointF(20, 20))


def _zoom_in(p: QPainter) -> None:
    _magnifier(p)
    p.drawLine(QPointF(7, 10), QPointF(13, 10))
    p.drawLine(QPointF(10, 7), QPointF(10, 13))


def _zoom_out(p: QPainter) -> None:
    _magnifier(p)
    p.drawLine(QPointF(7, 10), QPointF(13, 10))


def _fit(p: QPainter) -> None:
    for x, y, dx, dy in ((4, 4, 1, 1), (20, 4, -1, 1), (4, 20, 1, -1), (20, 20, -1, -1)):
        p.drawPath(_path((x, y + 5 * dy), (x, y), (x + 5 * dx, y)))


def _edit(p: QPainter) -> None:
    p.drawPath(_path((5, 19), (6, 15), (16, 5), (19, 8), (9, 18), (5, 19)))
    p.drawLine(QPointF(14, 7), QPointF(17, 10))


_ICONS: dict[str, Callable[[QPainter], None]] = {
    "new": _new,
    "open": _open,
    "save": _save,
    "undo": _undo,
    "redo": _redo,
    "play": _play,
    "pause": _pause,
    "help": _help,
    "examples": _examples,
    "trash": _trash,
    "zoom-in": _zoom_in,
    "zoom-out": _zoom_out,
    "fit": _fit,
    "edit": _edit,
}


@cache
def icon(name: str, colour: str = ACCENT_DARK, size: int = 24) -> QIcon:
    """An icon drawn on the 24 × 24 grid, e.g. ``icon("undo")``."""
    pixmap = QPixmap(size * _SCALE, size * _SCALE)
    pixmap.setDevicePixelRatio(_SCALE)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    painter.scale(size / 24, size / 24)
    pen = QPen(QColor(colour), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    _ICONS[name](painter)
    painter.end()
    return QIcon(pixmap)


def _line(p: QPainter, colour: str = "#000000", width: float = 2.0) -> None:
    pen = QPen(QColor(colour), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)


def _box(p: QPainter, x: float, y: float, turn: float = 0.0) -> None:
    """A block centred on (x, y)."""
    p.save()
    p.translate(x, y)
    p.rotate(turn)
    _line(p)
    p.setBrush(QColor("#fff3c4"))
    p.drawRect(QRectF(-7, -5, 14, 10))
    p.restore()


def _head(p: QPainter, x: float, y: float, colour: str, ahead: int = 1) -> None:
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(colour))
    p.drawPolygon(
        QPolygonF([QPointF(x, y), QPointF(x - 7 * ahead, y - 4), QPointF(x - 7 * ahead, y + 4)])
    )


def _part_floor(p: QPainter) -> None:
    _line(p)
    p.drawLine(QPointF(8, 19), QPointF(48, 19))
    _box(p, 28, 13)


def _part_slope(p: QPainter) -> None:
    _line(p)
    p.setBrush(QColor("#d4d4d4"))
    p.drawPolygon(QPolygonF([QPointF(9, 22), QPointF(47, 22), QPointF(47, 6)]))
    _box(p, 27, 9, -22.8)


def _part_hanging(p: QPainter) -> None:
    _line(p)
    p.drawLine(QPointF(18, 2), QPointF(38, 2))
    p.drawLine(QPointF(28, 2), QPointF(28, 11))
    _box(p, 28, 17)


def _part_wall(p: QPainter) -> None:
    _line(p)
    p.drawLine(QPointF(9, 3), QPointF(9, 21))
    p.drawLine(QPointF(9, 12), QPointF(33, 12))
    _box(p, 40, 12)


def _part_spring(p: QPainter) -> None:
    _line(p)
    p.drawLine(QPointF(9, 3), QPointF(9, 21))
    _line(p, FORCE_COLOURS["spring"])
    p.drawPath(
        _path(
            (9, 12),
            (12, 12),
            (14, 7),
            (17, 17),
            (20, 7),
            (23, 17),
            (26, 7),
            (29, 17),
            (31, 12),
            (33, 12),
        )
    )
    _box(p, 40, 12)


def _part_friction(p: QPainter) -> None:
    _line(p)
    p.drawLine(QPointF(8, 19), QPointF(48, 19))
    _box(p, 38, 13)
    _line(p, FORCE_COLOURS["friction"])
    p.drawLine(QPointF(29, 15), QPointF(16, 15))
    _head(p, 10, 15, FORCE_COLOURS["friction"], -1)


def _part_force(p: QPainter) -> None:
    _line(p)
    _box(p, 18, 12)
    _line(p, FORCE_COLOURS["applied"])
    p.drawLine(QPointF(27, 12), QPointF(40, 12))
    _head(p, 47, 12, FORCE_COLOURS["applied"])


_PARTS: dict[str, Callable[[QPainter], None]] = {
    "floor": _part_floor,
    "slope": _part_slope,
    "hanging": _part_hanging,
    "wall": _part_wall,
    "spring": _part_spring,
    "friction": _part_friction,
    "force": _part_force,
}


@cache
def part_icon(name: str) -> QIcon:
    """A small drawing for the palette, on a 56 × 24 grid."""
    pixmap = QPixmap(56 * _SCALE, 24 * _SCALE)
    pixmap.setDevicePixelRatio(_SCALE)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    _PARTS[name](painter)
    painter.end()
    return QIcon(pixmap)
