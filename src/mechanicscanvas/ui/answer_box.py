"""The box above the steps: the answers asked for, and a place to check one's own."""

from __future__ import annotations

import re

from PySide6.QtCore import QEvent, QUrl, Signal
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from mechanicscanvas.study.marking import mark_answer
from mechanicscanvas.study.solution import Answer, Solution

from .rich_text import RichText, formula
from .solution_html import asked_html
from .theme import ACCENT_DARK, DANGER

_TALLEST = 150
_GOOD = "#006000"
_LOW = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")


def _in_list(answer: Answer) -> str:
    """The name of an answer where no real subscripts are possible."""
    symbol = re.sub(r"_(\d+)", lambda m: m[1].translate(_LOW), answer.symbol).replace("_", " ")
    return f"{symbol}: {answer.name}"


class AnswerBox(QWidget):
    #: The switch "Show steps one at a time".
    one_by_one_changed = Signal(bool)
    reveal_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.solution: Solution | None = None
        self._answers: list[Answer] = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        self.frame = QFrame()
        self.frame.setObjectName("answerBox")
        frame_layout = QVBoxLayout(self.frame)
        frame_layout.setContentsMargins(6, 2, 6, 2)
        self.answer = RichText("answerText")
        self.answer.setAccessibleName("Answer")
        self.answer.viewport().setAutoFillBackground(False)
        self.answer.anchorClicked.connect(self._link_clicked)
        frame_layout.addWidget(self.answer)
        layout.addWidget(self.frame)

        row = QHBoxLayout()
        row.setSpacing(6)
        self.one_by_one = QCheckBox("Show steps one at a time")
        self.one_by_one.setToolTip(
            "Try it yourself first: each step stays closed, with a hint, until you open it"
        )
        self.one_by_one.toggled.connect(self.one_by_one_changed.emit)
        row.addWidget(self.one_by_one)
        row.addStretch(1)
        self.check_label = QLabel("Your answer:")
        row.addWidget(self.check_label)
        self.which = QComboBox()
        self.which.setToolTip("Which result your answer is")
        self.which.setAccessibleName("Which result your answer is")
        self.which.setMinimumContentsLength(6)
        self.which.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.which.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.which.setMaximumWidth(330)
        row.addWidget(self.which, 10)
        self.typed = QLineEdit()
        self.typed.setObjectName("answerEdit")
        self.typed.setPlaceholderText("e.g. 2.4")
        self.typed.setToolTip("Type the value you found, with or without its unit")
        self.typed.setAccessibleName("Your answer")
        self.typed.setMinimumWidth(84)
        self.typed.setMaximumWidth(130)
        row.addWidget(self.typed)
        self.check_button = QPushButton("Check")
        self.check_button.setToolTip("Compare your answer with the solution")
        row.addWidget(self.check_button)
        layout.addLayout(row)
        self.mark = QLabel()
        self.mark.setObjectName("reading")
        self.mark.setWordWrap(True)
        self.mark.hide()
        layout.addWidget(self.mark)

        self.typed.returnPressed.connect(self.check)
        self.typed.textEdited.connect(lambda _text: self._show_mark(""))
        self.which.activated.connect(lambda _index: self._show_mark(""))
        self.check_button.clicked.connect(self.check)

    # ----- Showing ----------------------------------------------------------------------

    def show_solution(self, solution: Solution | None, trouble: str = "") -> None:
        """Another problem: forget what was typed about the last one."""
        self.solution = solution
        self._trouble = trouble
        self.typed.clear()
        self._show_mark("")
        answers = solution.answers if solution is not None else ()
        # A range that was asked for is listed too: the marking says how to compare it.
        self._answers = [a for a in answers if a.value is not None or a.asked]
        if all(answer.value is None for answer in self._answers):
            self._answers = []
        self.which.clear()
        names = [_in_list(answer) for answer in self._answers]
        self.which.addItems(names)
        widest = max(
            (self.which.fontMetrics().horizontalAdvance(name) for name in names), default=0
        )
        self.which.view().setMinimumWidth(widest + 30)
        for widget in (self.which, self.typed, self.check_button):
            widget.setEnabled(bool(self._answers))
            widget.setVisible(bool(self._answers))
        self.check_label.setVisible(bool(self._answers))
        self.one_by_one.setEnabled(solution is not None)

    def show_answers(self, shown: bool) -> None:
        kind = "problem" if self.solution is None else "ok" if shown else "hidden"
        if self.solution is None:
            html = f"<div><b>No answer.</b> {formula(self._trouble)}</div>"
        elif shown:
            html = asked_html(self.solution)
        else:
            html = (
                "<div><b>Try it first.</b> Open a step below when you are stuck, or check your "
                f'own answer. <a href="show" style="color:{ACCENT_DARK}">Show the answers</a></div>'
            )
        self.answer.show_html(html)
        if self.frame.property("kind") != kind:
            self.frame.setProperty("kind", kind)
            self.frame.style().unpolish(self.frame)
            self.frame.style().polish(self.frame)
        self._fit()

    def _fit(self) -> None:
        """As tall as the answers, up to a limit; then it scrolls."""
        document = self.answer.document()
        document.setTextWidth(max(50, self.answer.viewport().width()))
        self.answer.setFixedHeight(min(_TALLEST, round(document.size().height()) + 2))

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._fit()

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.StyleChange and hasattr(self, "mark"):
            self._fit()

    def _link_clicked(self, link: QUrl) -> None:
        self.reveal_requested.emit()

    # ----- Marking ----------------------------------------------------------------------

    def check(self) -> None:
        if self.solution is None or not self._answers:
            return
        if not self.typed.text().strip():
            self._show_mark("Type your answer first.")
            return
        answer = self._answers[self.which.currentIndex()]
        marked = mark_answer(self.solution.case, self.solution, answer, self.typed.text())
        if not marked.ok and not marked.text:
            self._show_mark("This answer cannot be checked here.")
            return
        self._show_mark(marked.text or "That is right.", ok=marked.ok)

    def _show_mark(self, text: str, *, ok: bool | None = None) -> None:
        sign, colour = {True: ("✓ ", _GOOD), False: ("✗ ", DANGER), None: ("", ACCENT_DARK)}[ok]
        self.mark.setText(f'<span style="color:{colour}"><b>{sign}</b>{formula(text)}</span>')
        self.mark.setVisible(bool(text))
