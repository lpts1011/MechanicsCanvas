"""The set-ups as pictures: the student opens the one that looks like the question."""

from __future__ import annotations

from textwrap import fill

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBitmap, QColor, QIcon, QMouseEvent, QPainter, QPixmap, QRegion
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from mechanicscanvas.drawing.picture import Look, Picture
from mechanicscanvas.examples import EXAMPLES, Example
from mechanicscanvas.study.notation import parse
from mechanicscanvas.study.worked import solve

from .svg import svg_image
from .theme import SURFACE

_PICTURE = QSize(190, 120)
_COLUMNS = 4


class ExampleCard(QToolButton):
    """A small picture with its title."""

    opened = Signal()

    def __init__(self, example: Example) -> None:
        super().__init__()
        self.example = example
        self.setObjectName("exampleCard")
        self.setText(fill(example.title, 27))
        self.setToolTip(example.description)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        self.setIconSize(_PICTURE)
        self.setFixedSize(_PICTURE + QSize(20, 50))
        self.setCheckable(True)
        self.setAutoExclusive(True)

    def draw(self) -> None:
        frame = Picture(solve(parse(self.example.text))).frame(look=Look(forces=False, hide=True))
        ratio = self.devicePixelRatioF()
        image = svg_image(frame.svg, ratio)
        # Without the room that the hidden forces and the motion would take.
        # A region is made of the black dots of a bitmap, which are those not in the mask.
        image.setDevicePixelRatio(1)
        paper = image.createMaskFromColor(QColor(SURFACE).rgb(), Qt.MaskMode.MaskInColor)
        image = image.copy(QRegion(QBitmap.fromImage(paper)).boundingRect())
        room = _PICTURE * ratio
        size = image.size()
        if size.width() > room.width() or size.height() > room.height():
            size.scale(room, Qt.AspectRatioMode.KeepAspectRatio)
        image = image.scaled(size, mode=Qt.TransformationMode.SmoothTransformation)
        # Every card gets a picture of the same size, so that the titles stand on one line.
        card = QPixmap(room)
        card.fill(QColor(SURFACE))
        painter = QPainter(card)
        painter.drawImage(
            (room.width() - size.width()) // 2, (room.height() - size.height()) // 2, image
        )
        painter.end()
        card.setDevicePixelRatio(ratio)
        self.setIcon(QIcon(card))

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        self.opened.emit()


class ExamplesDialog(QDialog):
    chosen = Signal(object)  # Example

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Examples")
        layout = QVBoxLayout(self)
        lead = QLabel("Pick the one that looks like your question, then change its numbers.")
        lead.setWordWrap(True)
        layout.addWidget(lead)

        page = QWidget()
        grid = QGridLayout(page)
        grid.setSpacing(6)
        self.cards: list[ExampleCard] = []
        row = column = 0
        group = ""
        for example in EXAMPLES:
            if example.group != group:
                group = example.group
                title = QLabel(group)
                title.setObjectName("sectionTitle")
                grid.addWidget(title, row + 1, 0, 1, _COLUMNS)
                row, column = row + 2, 0
            elif column == _COLUMNS:
                row, column = row + 1, 0
            card = ExampleCard(example)
            card.opened.connect(self._open)
            grid.addWidget(card, row, column)
            self.cards.append(card)
            column += 1
        self.cards[0].setChecked(True)
        scroll = QScrollArea()
        scroll.setWidget(page)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setMinimumWidth(page.sizeHint().width() + 24)
        layout.addWidget(scroll, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.open_button = QPushButton("Open")
        self.open_button.setObjectName("primaryButton")
        self.open_button.setDefault(True)
        self.open_button.clicked.connect(self._open)
        buttons.addButton(self.open_button, QDialogButtonBox.ButtonRole.ActionRole)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.resize(self.sizeHint().width(), 600)

        # The window opens at once; its pictures follow one by one.
        self._waiting = list(self.cards)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._draw_next)
        self._timer.start(0)

    def _draw_next(self) -> None:
        if self._waiting:
            self._waiting.pop(0).draw()
        else:
            self._timer.stop()

    def _open(self) -> None:
        example = next(card.example for card in self.cards if card.isChecked())
        self.accept()
        self.chosen.emit(example)
