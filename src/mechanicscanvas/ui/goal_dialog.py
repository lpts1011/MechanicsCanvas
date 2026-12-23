"""Tools > Find a Value: work backwards from the result that is wanted."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from mechanicscanvas.domain.problem import Problem, ProblemError
from mechanicscanvas.formatting import quantity
from mechanicscanvas.study import goal
from mechanicscanvas.study.goal import Change, RestRange, Wanted
from mechanicscanvas.study.notation import parse_amount

_REST = "rest"
_UNITS = {"acceleration": "m/s²", "tension": "N", "stretch": "m"}
_READ_AS = {"acceleration": "acceleration", "tension": "force", "stretch": "length"}
_EXAMPLES = {"acceleration": "2 m/s²", "tension": "30 N", "stretch": "5 cm"}


def change_name(problem: Problem, change: Change) -> str:
    block = problem.blocks[change.block]
    if change.kind == "force":
        several = len(block.forces) > 1
        return f"the force {change.number + 1 if several else ''}".rstrip() + f" on {block.name}"
    return {
        "mass": f"the mass of {block.name}",
        "angle": f"the slope under {block.name}",
        "friction": f"the friction (μ) of {block.name}"
        if block.static == block.kinetic
        else f"the friction (μs) of {block.name}",
        "stiffness": "the stiffness of the spring",
        "stretch": "the stretch of the spring",
    }[change.kind]


def shown(change: Change, value: float) -> str:
    unit = goal.unit(change)
    text = quantity(value, unit)
    return text.replace(" °", "°")


class GoalDialog(QDialog):
    #: The problem with the value found.
    problem_chosen = Signal(object)

    def __init__(self, problem: Problem, selected: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Find a Value")
        self.setMinimumWidth(500)
        self.problem = problem
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(1, 1)
        self.change = QComboBox()
        self._changes = goal.changes(problem)
        for change in self._changes:
            value = shown(change, goal.current(problem, change))
            name = change_name(problem, change)
            self.change.addItem(f"{name[0].upper()}{name[1:]} (now {value})")
        self.wanted = QComboBox()
        self.wanted.addItem("Everything stays at rest", _REST)
        self._wants = goal.wants(problem)
        for number, wanted in enumerate(self._wants):
            name = goal.want_name(problem, wanted).replace("_", " ")
            self.wanted.addItem(f"A certain {name}", number)
        self.target_label = QLabel("Equal to")
        self.target = QLineEdit()
        for row, (label, field) in enumerate(
            (
                (QLabel("Change"), self.change),
                (QLabel("So that"), self.wanted),
                (self.target_label, self.target),
            )
        ):
            grid.addWidget(label, row, 0)
            grid.addWidget(field, row, 1)
        layout.addLayout(grid)
        buttons = QHBoxLayout()
        buttons.addStretch()
        self.find_button = QPushButton("Find")
        self.find_button.setObjectName("primaryButton")
        self.find_button.setDefault(True)
        close = QPushButton("Close")
        close.setAutoDefault(False)
        close.clicked.connect(self.close)
        buttons.addWidget(self.find_button)
        buttons.addWidget(close)
        layout.addLayout(buttons)
        self.answer = QLabel()
        self.answer.setWordWrap(True)
        layout.addWidget(self.answer)
        self.use_row = QHBoxLayout()
        layout.addLayout(self.use_row)
        self.use_buttons: list[QPushButton] = []

        start = next((n for n, c in enumerate(self._changes) if c.block == selected), 0)
        self.change.setCurrentIndex(start)
        self.change.currentIndexChanged.connect(lambda _index: self._clear())
        self.wanted.currentIndexChanged.connect(self._wanted_changed)
        self.target.textEdited.connect(lambda _text: self._clear())
        self.find_button.clicked.connect(self.show_answer)
        self._wanted_changed()

    def _want(self) -> Wanted | None:
        data = self.wanted.currentData()
        return None if data == _REST else self._wants[data]

    def _wanted_changed(self) -> None:
        wanted = self._want()
        self.target.setVisible(wanted is not None)
        self.target_label.setVisible(wanted is not None)
        if wanted is not None:
            self.target.setPlaceholderText(f"e.g. {_EXAMPLES[wanted.quantity]}")
        self._clear()

    def _clear(self) -> None:
        self.answer.clear()
        for button in self.use_buttons:
            self.use_row.removeWidget(button)
            button.deleteLater()
        self.use_buttons = []

    def show_answer(self) -> None:
        self._clear()
        self._work_out()
        # Wrapped text grows downwards; make room for all of it.
        layout = self.layout()
        assert layout is not None
        layout.activate()
        self.resize(self.width(), layout.totalHeightForWidth(self.width()))

    def _work_out(self) -> None:
        change = self._changes[self.change.currentIndex()]
        wanted = self._want()
        if wanted is None:
            self.answer.setText(self._rest_text(change))
            return
        try:
            target = parse_amount(self.target.text(), _READ_AS[wanted.quantity])
        except ProblemError:
            target = 0.0
        if target <= 0:
            self.answer.setText(
                f"Type the {wanted.quantity} you want, such as {_EXAMPLES[wanted.quantity]}."
            )
            return
        found = goal.find_value(self.problem, change, wanted, target)
        name = change_name(self.problem, change)
        unit = _UNITS[wanted.quantity]
        if found.reachable is None:
            self.answer.setText(
                f"Whatever {name} is, Newton's laws do not settle on one {wanted.quantity} here."
            )
            return
        if not found.values:
            low, high = found.reachable
            self.answer.setText(
                f"No value of {name} gives that. With everything else as it is, the "
                f"{wanted.quantity} is between about {quantity(low, unit, 3)} and "
                f"{quantity(high, unit, 3)}."
            )
            return
        values = " or ".join(f"<b>{shown(change, value)}</b>" for value in found.values)
        self.answer.setText(
            f"The {wanted.quantity} is {quantity(target, unit)} when {name} is {values}."
        )
        for value in found.values:
            self._offer(change, value)

    def _rest_text(self, change: Change) -> str:
        ranges = goal.rest_ranges(self.problem, change)
        name = change_name(self.problem, change)
        if not ranges:
            return f"Something moves whatever {name} is."
        if ranges == [RestRange(None, None)]:
            return f"Everything stays at rest whatever {name} is."
        parts = []
        for found in ranges:
            if found.low is None and found.high is not None:
                parts.append(f"at most <b>{shown(change, found.high)}</b>")
            elif found.high is None and found.low is not None:
                parts.append(f"at least <b>{shown(change, found.low)}</b>")
            elif found.low is not None and found.high is not None:
                parts.append(
                    f"from <b>{shown(change, found.low)}</b> to <b>{shown(change, found.high)}</b>"
                )
        return (
            f"Everything stays at rest when {name} is {' or '.join(parts)}. "
            "At the limit it is just on the point of slipping."
        )

    def _offer(self, change: Change, value: float) -> None:
        button = QPushButton(f"Use {shown(change, value)}")
        button.setAutoDefault(False)
        button.clicked.connect(lambda: self._use(change, value))
        self.use_row.addWidget(button)
        self.use_buttons.append(button)

    def _use(self, change: Change, value: float) -> None:
        # Ten figures: far finer than any answer shown, and still readable as text.
        self.problem_chosen.emit(goal.with_value(self.problem, change, float(f"{value:.6g}")))
        self.close()
