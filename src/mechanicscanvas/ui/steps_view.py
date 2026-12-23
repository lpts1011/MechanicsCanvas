"""The Steps view: the problem solved by hand, with a table of every answer beside it."""

from __future__ import annotations

from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QTextBrowser, QVBoxLayout, QWidget

from mechanicscanvas.study.worked import WorkedSolution

from .solution_html import answers_html, steps_html


def _pane(title: str) -> tuple[QFrame, QTextBrowser]:
    """A white, sunken text area under a title bar, like the steps in Integral Calculator."""
    frame = QFrame()
    frame.setObjectName("textPane")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)
    bar = QLabel(title)
    bar.setObjectName("paneTitle")
    layout.addWidget(bar)
    browser = QTextBrowser()
    browser.setObjectName("paneText")
    browser.setOpenLinks(False)
    layout.addWidget(browser, 1)
    return frame, browser


class StepsView(QWidget):
    #: The blocks a clicked step is about.
    step_selected = Signal(tuple)
    #: Below this width both columns would be cramped: one column, answers first.
    NARROW = 720

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.solution: WorkedSolution | None = None
        self._problem_text = ""
        self._narrow = False
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        steps_pane, self.steps = _pane("Solution steps")
        self.steps.setToolTip("Click a step's title to outline its blocks in the picture")
        self.steps.anchorClicked.connect(self._step_clicked)
        self.answers_pane, self.answers = _pane("Answers")
        layout.addWidget(steps_pane, 11)
        layout.addWidget(self.answers_pane, 9)

    def set_solution(self, solution: WorkedSolution | None, problem: str = "") -> None:
        """Show the steps, or why there are none."""
        self.solution = solution
        self._problem_text = problem
        self._render()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if (event.size().width() < self.NARROW) != self._narrow:
            self._narrow = not self._narrow
            self._render()

    def _render(self) -> None:
        solution = self.solution
        # Changing a value redraws the same steps with new numbers: stay where the
        # reader was instead of jumping back to the top.
        place = self.steps.verticalScrollBar().value()
        self.answers_pane.setVisible(solution is not None and not self._narrow)
        if solution is None:
            self.steps.setPlainText(self._problem_text)
            self.answers.clear()
            return
        html = steps_html(solution)
        if self._narrow:
            html = f"{answers_html(solution)}{html}"
        self.steps.setHtml(html)
        self.answers.setHtml(answers_html(solution))
        self.steps.verticalScrollBar().setValue(place)

    def _step_clicked(self, link: QUrl) -> None:
        if self.solution is not None:
            self.step_selected.emit(self.solution.steps[int(link.path())].blocks)
