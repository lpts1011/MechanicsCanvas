"""Working with real fraction bars: ``⟦a|b⟧`` in a text is drawn as a over b."""

from __future__ import annotations

import re
from html import escape

from PySide6.QtCore import QMimeData, QPointF, QRect, QRectF, QRegularExpression, QSizeF
from PySide6.QtGui import (
    QFont,
    QFontMetricsF,
    QPainter,
    QPen,
    QPyTextObject,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
    QTextDocumentFragment,
    QTextFormat,
)
from PySide6.QtWidgets import QTextBrowser, QWidget

from mechanicscanvas.formatting import plain

_KIND = QTextFormat.ObjectTypes.UserObject.value + 1
_PARTS = QTextFormat.Property.UserProperty.value + 1
_OBJECT = "\ufffc"
_BELOW = QTextCharFormat.VerticalAlignment.AlignSubScript
_FRACTION = re.compile(r"(⟦[^⟦⟧|]*\|[^⟦⟧|]*⟧)")
_SUBSCRIPT = re.compile(r"(?<=\w)_(\w+)")
#: Fonts draw ₁ and ₂ very differently, so they become ordinary subscripts too.
_LOW = re.compile(r"[₀-₉]+")
_DIGITS = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")
_SMALL = 0.92  # fractions are set slightly smaller than the line they stand in


def _marked(text: str) -> str:
    return _LOW.sub(lambda low: f"_{low[0].translate(_DIGITS)}", text)


def formula(text: str) -> str:
    """HTML for a line of working: ``f_A`` gets a real subscript, fractions wait for a bar."""
    return "".join(
        escape(piece)
        if piece.startswith("⟦")
        else _SUBSCRIPT.sub(r"<sub>\1</sub>", escape(_marked(piece)))
        for piece in _FRACTION.split(text)
    )


def _runs(text: str, font: QFont) -> list[tuple[str, QFont, float]]:
    """Plain and subscript pieces, each with its font and how far it drops."""
    small = QFont(font)
    small.setPixelSize(max(1, round(font.pixelSize() * 0.75)))
    return [
        (piece, small if number % 2 else font, font.pixelSize() * 0.2 if number % 2 else 0.0)
        for number, piece in enumerate(_SUBSCRIPT.split(_marked(text)))
        if piece
    ]


def _width(text: str, font: QFont) -> float:
    return sum(QFontMetricsF(f).horizontalAdvance(piece) for piece, f, _ in _runs(text, font))


class _Fractions(QPyTextObject):
    """Tells Qt how large a fraction is and how to draw it."""

    @staticmethod
    def _font(document: QTextDocument, given: QTextFormat) -> QFont:
        font = QFont(document.defaultFont())
        style = given.toCharFormat()
        if style.fontWeight() > QFont.Weight.Normal:
            font.setWeight(QFont.Weight.Bold)
        size = given.property(QTextFormat.Property.FontPixelSize.value) or font.pixelSize()
        font.setPixelSize(max(1, round(size * _SMALL)))
        return font

    def intrinsicSize(self, document: QTextDocument, position: int, given: QTextFormat) -> QSizeF:
        font = self._font(document, given)
        above, below = str(given.property(_PARTS)).split("|")
        width = max(_width(above, font), _width(below, font)) + 6
        return QSizeF(width, 2 * QFontMetricsF(font).height() + 2)

    def drawObject(
        self,
        painter: QPainter,
        rect: QRectF | QRect,
        document: QTextDocument,
        position: int,
        given: QTextFormat,
    ) -> None:
        font = self._font(document, given)
        metrics = QFontMetricsF(font)
        rect = QRectF(rect)
        middle = rect.center().y()
        painter.save()
        brush = given.toCharFormat().foreground()
        if brush.style().value:
            painter.setPen(QPen(brush.color()))
        for text, base in zip(
            str(given.property(_PARTS)).split("|"),
            (middle - 1 - metrics.descent(), middle + 1 + metrics.ascent()),
            strict=True,
        ):
            x = rect.center().x() - _width(text, font) / 2
            for piece, face, drop in _runs(text, font):
                painter.setFont(face)
                painter.drawText(QPointF(x, base + drop), piece)
                x += QFontMetricsF(face).horizontalAdvance(piece)
        pen = QPen(painter.pen().color(), 1.1)
        painter.setPen(pen)
        painter.drawLine(QPointF(rect.left() + 1.5, middle), QPointF(rect.right() - 1.5, middle))
        painter.restore()


def set_rich(document: QTextDocument, html: str) -> None:
    """Fill a document with HTML made by ``formula``, giving its fractions their bars."""
    layout = document.documentLayout()
    if layout.handlerForObject(_KIND) is None:
        layout.registerHandler(_KIND, _Fractions(document))
    document.setUndoRedoEnabled(False)
    document.setHtml(html)
    pattern = QRegularExpression(_FRACTION.pattern)
    cursor = QTextCursor(document)
    cursor.beginEditBlock()
    found = document.find(pattern, 0)
    while not found.isNull():
        shape = QTextCharFormat(found.charFormat())
        shape.setObjectType(_KIND)
        shape.setProperty(_PARTS, found.selectedText()[1:-1])
        shape.setVerticalAlignment(QTextCharFormat.VerticalAlignment.AlignMiddle)
        found.insertText(_OBJECT, shape)
        found = document.find(pattern, found.position())
    cursor.endEditBlock()


def plain_text(cursor: QTextCursor) -> str:
    """The selected text, with fractions as (a + b)/c and subscripts as f_A."""
    text = []
    reader = QTextCursor(cursor.document())
    low = False
    for place in range(cursor.selectionStart(), cursor.selectionEnd()):
        letter = str(cursor.document().characterAt(place))
        reader.setPosition(place + 1)
        style = reader.charFormat()
        was, low = low, style.verticalAlignment() == _BELOW
        if letter == _OBJECT:
            letter = plain(f"⟦{style.property(_PARTS)}⟧")
        text.append("_" if low and not was else "")
        text.append("\n" if letter in "\u2028\u2029\ufdd0\ufdd1" else letter)
    return "".join(text).replace("\u00a0", " ")


class RichText(QTextBrowser):
    """A page of working. Copying from it gives text that can be pasted anywhere."""

    def __init__(self, name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName(name)
        self.setOpenLinks(False)

    def show_html(self, html: str) -> None:
        # The fractions are sized from this font, so it has to be the one on screen.
        self.ensurePolished()
        self.document().setDefaultFont(self.font())
        set_rich(self.document(), html)
        # Filling the page leaves the cursor in the middle of it, and Qt scrolls to the cursor.
        self.moveCursor(QTextCursor.MoveOperation.Start)

    def text(self) -> str:
        """Everything on the page, as plain text."""
        cursor = QTextCursor(self.document())
        cursor.select(QTextCursor.SelectionType.Document)
        return plain_text(cursor)

    def createMimeDataFromSelection(self) -> QMimeData:
        data = QMimeData()
        cursor = self.textCursor()
        data.setText(plain_text(cursor))
        if _OBJECT not in cursor.selectedText():
            data.setHtml(QTextDocumentFragment(cursor).toHtml())
        return data
