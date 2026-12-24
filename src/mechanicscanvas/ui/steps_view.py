"""The Steps view: the problem solved by hand, with every result beside it."""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSplitter, QVBoxLayout, QWidget

from mechanicscanvas.study.solution import Solution

from .rich_text import RichText, formula
from .solution_html import results_html, steps_html


def _pane(title: str) -> tuple[QFrame, RichText]:
    """A white, sunken text area under a title bar, like the steps in Integral Calculator."""
    frame = QFrame()
    frame.setObjectName("textPane")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)
    bar = QLabel(title)
    bar.setObjectName("paneTitle")
    layout.addWidget(bar)
    text = RichText("paneText")
    text.setAccessibleName(title)
    layout.addWidget(text, 1)
    return frame, text


class StepsView(QWidget):
    #: The blocks a clicked step is about.
    step_selected = Signal(tuple)
    #: Whether the answers may be seen now.
    answers_shown = Signal(bool)
    #: Below this width both columns would be cramped: one column, results last.
    NARROW = 720

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.solution: Solution | None = None
        self.one_by_one = False
        #: The steps opened so far, while they are shown one at a time.
        self.opened: set[int] = set()
        self._revealed = False
        self._trouble = ""
        self._narrow = False
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        steps_pane, self.steps = _pane("Solution steps")
        self.steps.setToolTip("Click a step's title to outline its blocks in the picture")
        self.steps.anchorClicked.connect(self._link_clicked)
        self.results_pane, self.results = _pane("All results")
        across = QSplitter(Qt.Orientation.Horizontal)
        across.setHandleWidth(6)
        across.setChildrenCollapsible(False)
        across.addWidget(steps_pane)
        across.addWidget(self.results_pane)
        across.setStretchFactor(0, 13)
        across.setStretchFactor(1, 9)
        layout.addWidget(across)

    @property
    def shows_answers(self) -> bool:
        """False while the student is still trying: the answers would give it away."""
        if self.solution is None or not self.one_by_one or self._revealed:
            return True
        return len(self.opened) >= len(self.solution.steps)

    def set_solution(self, solution: Solution | None, trouble: str = "") -> None:
        """Show the steps, or why there are none."""
        self.solution = solution
        self._trouble = trouble
        self.opened = set()
        self._revealed = False
        self.refresh()

    def set_one_by_one(self, on: bool) -> None:
        self.one_by_one = on
        self.opened = set()
        self._revealed = False
        self.refresh()
        self.answers_shown.emit(self.shows_answers)

    def reveal(self) -> None:
        """Show the answers, but leave the steps closed."""
        self._revealed = True
        self.refresh()
        self.answers_shown.emit(True)

    def open_step(self, number: int) -> None:
        self.opened.add(number)
        self.refresh()
        self.answers_shown.emit(self.shows_answers)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if (event.size().width() < self.NARROW) != self._narrow:
            self._narrow = not self._narrow
            self.refresh()

    def refresh(self) -> None:
        solution = self.solution
        # Changing a value redraws the same steps with new numbers: stay where the
        # reader was instead of jumping back to the top.
        place = self.steps.verticalScrollBar().value()
        self.results_pane.setVisible(
            solution is not None and not self._narrow and self.shows_answers
        )
        if solution is None:
            self.steps.show_html(f"<p>{formula(self._trouble)}</p>")
            self.results.clear()
            return
        html = steps_html(solution, opened=self.opened if self.one_by_one else None)
        results = results_html(solution)
        if self._narrow and self.shows_answers:
            html += f"<p><b>All results</b></p>{results}"
        self.steps.show_html(html)
        self.results.show_html(results)
        self.steps.verticalScrollBar().setValue(place)

    def _link_clicked(self, link: QUrl) -> None:
        if self.solution is None:
            return
        number = int(link.path())
        if link.scheme() == "show":
            self.open_step(number)
        self.step_selected.emit(self.solution.steps[number].blocks)
