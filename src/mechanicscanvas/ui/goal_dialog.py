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

from mechanicscanvas.domain.problem import Problem, ProblemError, Slot
from mechanicscanvas.formatting import plain, quantity
from mechanicscanvas.study import goal
from mechanicscanvas.study.notation import parse_amount

from .changes import without_question
from .details_panel import centimetres, centimetres_text

#: An example of each target. At rest needs none.
_EXAMPLES = {"acceleration": "2 m/s²", "tension": "30 N", "stretch": "5 cm"}


def slot_name(problem: Problem, slot: Slot) -> str:
    block = problem.blocks[slot.block]
    if slot.kind == "drag":
        return f"the {block.drags[slot.number].kind} on {block.name}"
    if slot.kind in ("force", "tilt"):
        force = block.forces[slot.number].name or "F"
        return f"the {'angle of ' if slot.kind == 'tilt' else 'force '}{force} on {block.name}"
    return {
        "mass": f"the mass of {block.name}",
        "angle": f"the slope under {block.name}",
        "friction": f"the friction ({'μ' if block.static == block.kinetic else 'μs'}) "
        f"of {block.name}",
        "stiffness": "the stiffness of the spring",
        "stretch": "the stretch of the spring",
        "speed": f"the speed of {block.name}",
    }[slot.kind]


def _read_target(wanted: str, text: str) -> float | None:
    if wanted == "stretch":
        return centimetres(text)
    return parse_amount(text, "acceleration" if wanted == "acceleration" else "force")


def _target_text(wanted: str, value: float) -> str:
    if wanted == "stretch":
        return centimetres_text(value)
    return quantity(value, "m/s²" if wanted == "acceleration" else "N")


def shown(slot: Slot, value: float) -> str:
    if slot.kind == "stretch":
        return quantity(value * 100, "cm")
    return quantity(value, goal.unit(slot)).replace(" °", "°")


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
        self._slots = goal.slots(problem)
        for slot in self._slots:
            now = "?" if slot == problem.unknown else shown(slot, goal.current(problem, slot))
            name = slot_name(problem, slot)
            self.change.addItem(f"{name[0].upper()}{name[1:]} (now {now})")
        self.wanted = QComboBox()
        self._wants = goal.wants(problem)
        for wanted in self._wants:
            name = goal.want_name(problem, wanted).replace("_", " ")
            self.wanted.addItem(
                "Everything stays at rest" if wanted.quantity == "rest" else f"A certain {name}"
            )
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
        self.answer.setObjectName("reading")
        self.answer.setWordWrap(True)
        layout.addWidget(self.answer)
        self.use_row = QHBoxLayout()
        layout.addLayout(self.use_row)
        self.use_buttons: list[QPushButton] = []

        start = next((n for n, slot in enumerate(self._slots) if slot.block == selected), 0)
        if problem.unknown in self._slots:
            start = self._slots.index(problem.unknown)
        self.change.setCurrentIndex(start)
        self.change.currentIndexChanged.connect(lambda _index: self._clear())
        self.wanted.currentIndexChanged.connect(self._wanted_changed)
        self.target.textEdited.connect(lambda _text: self._clear())
        self.find_button.clicked.connect(self.show_answer)
        self._wanted_changed()

    def _wanted_changed(self) -> None:
        quantity_wanted = self._wants[self.wanted.currentIndex()].quantity
        needs_target = quantity_wanted in _EXAMPLES
        self.target.setVisible(needs_target)
        self.target_label.setVisible(needs_target)
        if needs_target:
            self.target.setPlaceholderText(f"e.g. {_EXAMPLES[quantity_wanted]}")
        self._clear()

    def _clear(self) -> None:
        self.answer.clear()
        for button in self.use_buttons:
            self.use_row.removeWidget(button)
            button.hide()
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
        slot = self._slots[self.change.currentIndex()]
        wanted = self._wants[self.wanted.currentIndex()]
        target = 0.0
        if wanted.quantity in _EXAMPLES:
            try:
                typed = _read_target(wanted.quantity, self.target.text())
            except ProblemError:
                typed = None
            if typed is None or typed < 0:
                self.answer.setText(
                    f"Type the {wanted.quantity} you want, such as {_EXAMPLES[wanted.quantity]}."
                )
                return
            target = typed
        found = goal.find_value(self.problem, slot, wanted, target)
        lines = [plain(found.text)] if found.text else []
        name = slot_name(self.problem, slot)
        if found.values and not found.text:
            result = goal.want_name(self.problem, wanted).replace("_", " ")
            lines += [
                f"{result[0].upper()}{result[1:]} = {_target_text(wanted.quantity, target)}: "
                f"{name} is <b>{shown(slot, value.value)}</b>"
                + (f" ({value.detail})" if value.detail else "")
                for value in found.values
            ]
        self.answer.setText("<br>".join(lines))
        for value in found.values:
            self._offer(slot, value.value)

    def _offer(self, slot: Slot, value: float) -> None:
        button = QPushButton(f"Use {shown(slot, value)}")
        button.setAutoDefault(False)
        button.clicked.connect(lambda: self._use(slot, value))
        self.use_row.addWidget(button)
        self.use_buttons.append(button)

    def _use(self, slot: Slot, value: float) -> None:
        # Six figures: finer than any answer shown, and still readable as text.
        plain_problem = without_question(self.problem)
        self.problem_chosen.emit(goal.with_value(plain_problem, slot, float(f"{value:.6g}")))
        self.close()
