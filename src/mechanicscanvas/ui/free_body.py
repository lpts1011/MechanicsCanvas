"""The panel of free-body diagrams: each body on its own, with every force that acts on it."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QLabel, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from mechanicscanvas.drawing.free_body import HEIGHT, WIDTH, free_body
from mechanicscanvas.solver.forces import unit
from mechanicscanvas.solver.motion import Moment
from mechanicscanvas.study.solution import Body, Solution

from . import svg
from .changes import still_asked
from .theme import ACCENT, BORDER, SURFACE


def bodies_at(solution: Solution, moment: Moment | None) -> tuple[Body, ...]:
    """The free bodies at one moment of the motion (without one: at the start)."""
    if moment is None:
        return solution.bodies
    problem = moment.analysis.problem
    found = []
    for index, body in enumerate(solution.bodies):
        x, y = unit(problem, index)
        a = moment.acceleration[index]
        found.append(
            replace(body, arrows=moment.analysis.arrows[index], acceleration=(a * x, a * y))
        )
    return tuple(found)


class _Diagram(QWidget):
    """One diagram, as wide as the panel."""

    def __init__(self) -> None:
        super().__init__()
        self.renderer = QSvgRenderer()
        self.shown: tuple[Body, bool, bool] | None = None
        self.selected = False
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def show_body(self, body: Body, *, letters: bool, forces: bool) -> None:
        # The forces stay the same for most of a motion, so there is often nothing to redraw.
        if self.shown != (body, letters, forces):
            self.shown = (body, letters, forces)
            svg.load(self.renderer, free_body(body, letters=letters, forces=forces))
            self.setAccessibleName(f"Free-body diagram of {body.name}")
            self.update()

    def sizeHint(self) -> QSize:
        return QSize(int(WIDTH), int(HEIGHT))

    def heightForWidth(self, width: int) -> int:
        return round(min(width, WIDTH * 1.4) * HEIGHT / WIDTH)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = QRectF(self.rect())
        painter.fillRect(area, QColor(SURFACE))
        side = min(area.width(), area.height() * WIDTH / HEIGHT)
        self.renderer.render(
            painter, QRectF((area.width() - side) / 2, 0, side, side * HEIGHT / WIDTH)
        )
        colour = ACCENT if self.selected else BORDER
        painter.setPen(QPen(QColor(colour), 2.0 if self.selected else 1.0))
        painter.drawRect(area.adjusted(1, 1, -1, -1))
        painter.end()


class FreeBodyPanel(QScrollArea):
    """Every body's diagram, one under the other."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        self.diagrams: list[_Diagram] = []
        self.selected = -1
        holder = QWidget()
        self._layout = QVBoxLayout(holder)
        self._layout.setContentsMargins(6, 6, 6, 6)
        self._layout.setSpacing(6)
        self.note = QLabel()
        self.note.setObjectName("reading")
        self.note.setWordWrap(True)
        self.note.hide()
        self._layout.addWidget(self.note)
        self._layout.addStretch()
        self.setWidget(holder)

    def show_bodies(
        self, solution: Solution | None, moment: Moment | None = None, *, forces: bool = True
    ) -> None:
        if solution is not None and not forces:
            solution = still_asked(solution)
        bodies = bodies_at(solution, moment) if solution is not None else ()
        while len(self.diagrams) > len(bodies):
            old = self.diagrams.pop()
            self._layout.removeWidget(old)
            old.hide()
            old.deleteLater()
        while len(self.diagrams) < len(bodies):
            new = _Diagram()
            self.diagrams.append(new)
            self._layout.insertWidget(len(self.diagrams), new)
        self.note.setVisible(not forces and bool(bodies))
        if not forces:
            self.note.setText(
                "Draw the forces on paper first. They appear here once you have opened every "
                "step, or chosen to see the answers."
            )
        letters = solution is not None and solution.in_letters
        for index, (diagram, body) in enumerate(zip(self.diagrams, bodies, strict=True)):
            diagram.selected = index == self.selected
            diagram.show_body(body, letters=letters, forces=forces)

    def show_selected(self, index: int) -> None:
        self.selected = index
        for number, diagram in enumerate(self.diagrams):
            diagram.selected = number == index
            diagram.update()
        if 0 <= index < len(self.diagrams):
            self.ensureWidgetVisible(self.diagrams[index], 0, 0)
