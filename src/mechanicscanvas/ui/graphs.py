"""Distance and speed against time, for the selected block."""

from __future__ import annotations

import pyqtgraph as pg  # type: ignore[import-untyped]
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from mechanicscanvas.domain.problem import direction_name
from mechanicscanvas.formatting import quantity
from mechanicscanvas.solver.motion import Motion

from .theme import FONT, GRID, MOTION, SURFACE, TEXT

_POINTS = 600
_SPEED = "#0000c0"


class GraphView(QWidget):
    #: The time clicked on a graph, as a share of the whole span.
    time_picked = Signal(float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.motion: Motion | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.caption = QLabel()
        self.caption.setObjectName("muted")
        self.caption.setWordWrap(True)
        layout.addWidget(self.caption)
        row = QHBoxLayout()
        row.setSpacing(6)
        layout.addLayout(row, 1)
        self.plots, self.curves, self.cursors = [], [], []
        for name, unit, colour in (("Distance", "m", MOTION), ("Speed", "m/s", _SPEED)):
            plot = pg.PlotWidget(background=SURFACE)
            plot.setLabel("left", f"{name} ({unit})", color=TEXT)
            plot.setLabel("bottom", "Time (s)", color=TEXT)
            plot.setMenuEnabled(False)
            plot.setMouseEnabled(False, False)
            plot.hideButtons()
            plot.showGrid(True, True, 0.25)
            for side in ("left", "bottom"):
                axis = plot.getAxis(side)
                axis.setTextPen(TEXT)
                axis.setPen(TEXT)
                axis.enableAutoSIPrefix(False)
            plot.addItem(pg.InfiniteLine(0.0, 0, pen=pg.mkPen(GRID, width=2)))
            curve = plot.plot(pen=pg.mkPen(colour, width=2.4))
            cursor = pg.InfiniteLine(
                0.0, 90, pen=pg.mkPen(TEXT, width=1.2, style=Qt.PenStyle.DashLine)
            )
            plot.addItem(cursor)
            plot.scene().sigMouseClicked.connect(
                lambda event, plot=plot: self._clicked(plot, event)
            )
            row.addWidget(plot)
            self.plots.append(plot)
            self.curves.append(curve)
            self.cursors.append(cursor)
        self.caption.setStyleSheet(f'font-family:"{FONT}"')

    def show_motion(self, motion: Motion | None, block: int) -> None:
        self.motion = motion
        for plot in self.plots:
            plot.setVisible(motion is not None and motion.moves)
        if motion is None or not motion.moves:
            self.caption.setText(
                "Nothing moves, so there is nothing to plot." if motion is not None else ""
            )
            return
        times = [motion.duration * n / _POINTS for n in range(_POINTS + 1)]
        moments = [motion.at(time) for time in times]
        self.curves[0].setData(times, [moment.position[block] for moment in moments])
        self.curves[1].setData(times, [moment.velocity[block] for moment in moments])
        for plot in self.plots:
            plot.setXRange(0, motion.duration, padding=0.01)
            plot.enableAutoRange(axis="y")
        name = motion.problem.blocks[block].name
        self.caption.setText(
            f"Block {name}. Above zero means {direction_name(motion.problem, block, 1)}."
            + (f" {motion.ending}" if motion.ending else "")
        )

    def show_time(self, time: float) -> None:
        for cursor in self.cursors:
            cursor.setValue(time)

    def _clicked(self, plot: pg.PlotWidget, event: object) -> None:
        if self.motion is None:
            return
        point = plot.getPlotItem().vb.mapSceneToView(event.scenePos())  # type: ignore[attr-defined]
        self.time_picked.emit(max(0.0, min(1.0, point.x() / self.motion.duration)))


def moment_text(motion: Motion, time: float, block: int) -> str:
    """The selected block at one moment, in a line."""
    moment = motion.at(time)
    speed = moment.velocity[block]
    way = f" {direction_name(motion.problem, block, speed)}" if abs(speed) > 1e-9 else ""
    return (
        f"{motion.problem.blocks[block].name}: speed {quantity(abs(speed), 'm/s')}{way}, "
        f"{quantity(abs(moment.position[block]), 'm')} from the start"
    )
