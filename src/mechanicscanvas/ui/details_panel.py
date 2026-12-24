"""Right-hand panel: the whole problem, or the selected block and everything about it."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from mechanicscanvas.domain import edit
from mechanicscanvas.domain.problem import (
    FORCE_DIRECTIONS,
    HEADINGS,
    Drag,
    Force,
    Place,
    Problem,
    ProblemError,
    Slot,
    Tie,
    check,
)
from mechanicscanvas.domain.values import Letter
from mechanicscanvas.formatting import exact, plain, quantity
from mechanicscanvas.solver.motion import Moment
from mechanicscanvas.study.notation import Case, parse_amount
from mechanicscanvas.study.solution import Solution

from .changes import USUAL_WAY, filled_in, without_question
from .rich_text import formula

_PLACES = (
    (Place.FLOOR, "On the floor"),
    (Place.SLOPE, "On a slope"),
    (Place.HANGING, "Hanging"),
    (Place.WALL, "Against a wall"),
)
_WORDS = {
    "right": "Right",
    "left": "Left",
    "up": "Up",
    "down": "Down",
    "horizontal": "Horizontal, into the slope",
    "into": "Into the wall",
}


def _title(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("sectionTitle")
    return label


def _wrapped(text: str = "", name: str = "") -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    label.setObjectName(name)
    return label


def _amount(value: float, unit: str) -> str:
    if isinstance(value, Letter):
        return value.text
    return f"{exact(float(f'{value:.10g}'))}{'' if unit == '°' else ' '}{unit}".rstrip()


def centimetres_text(stretch: float) -> str:
    return stretch.text if isinstance(stretch, Letter) else _amount(stretch * 100, "cm")


def centimetres(text: str) -> float | None:
    """A stretch is shown in centimetres, so a bare number means those."""
    if not text.strip():
        return None
    has_unit = any(letter.isalpha() for letter in text)
    return parse_amount(text if has_unit else f"{text} cm", "length")


def _can_tilt(place: Place, direction: str) -> bool:
    if place is Place.WALL:
        return direction == "into"
    return place is not Place.HANGING and direction in HEADINGS[place]


class DetailsPanel(QScrollArea):
    #: A changed problem, ready to solve.
    problem_changed = Signal(object)
    remove_requested = Signal(int)
    back_requested = Signal()
    #: The student wants to change the text of the problem.
    text_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.problem: Problem | None = None
        self.block = -1
        self.case: Case | None = None
        self.solution: Solution | None = None
        #: Hidden while the student is still trying.
        self.shows_answers = True
        self._readings: QLabel | None = None
        self.fields: dict[str, QWidget] = {}
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.Shape.NoFrame)

    # ----- Showing ----------------------------------------------------------------------

    def show_problem(
        self, case: Case, block: int, solution: Solution | None, trouble: str = ""
    ) -> None:
        """Lay the panel out afresh, keeping the cursor in the box it was in."""
        focused = next((name for name, field in self.fields.items() if field.hasFocus()), None)
        self.case, self.block, self.solution = case, block, solution
        self.problem = case if isinstance(case, Problem) else None
        self._readings = None
        self.fields = {}
        page = QWidget()
        self._layout = QVBoxLayout(page)
        self._layout.setContentsMargins(10, 10, 10, 10)
        self._layout.setSpacing(8)
        if self.problem is None:
            self._special_page(trouble)
        elif 0 <= block < len(self.problem.blocks):
            self._block_page()
        else:
            self._overview_page(trouble)
        self._message = _wrapped(name="errorText")
        self._message.hide()
        self._layout.addWidget(self._message)
        self._layout.addStretch()
        old = self.takeWidget()
        self.setWidget(page)
        if old is not None:
            # The box that caused this may still be telling others about it.
            old.hide()
            old.deleteLater()
        if focused in self.fields:
            self.fields[focused].setFocus()

    def show_moment(self, moment: Moment | None) -> None:
        if self._readings is None or self.problem is None:
            return
        in_letters = self.solution is not None and self.solution.in_letters
        if moment is None or in_letters or not self.shows_answers:
            self._readings.clear()
            return
        members = (
            [self.block]
            if 0 <= self.block < len(self.problem.blocks)
            else range(len(self.problem.blocks))
        )
        rows = "".join(
            f"<tr><td><b>{self.problem.blocks[i].name}</b></td>"
            f"<td align='right'>{quantity(abs(moment.velocity[i]), 'm/s')}</td>"
            f"<td align='right'>{quantity(abs(moment.acceleration[i]), 'm/s²')}</td>"
            f"<td align='right'>{quantity(abs(moment.position[i]), 'm')}</td></tr>"
            for i in members
        )
        self._readings.setText(
            f"<p>At t = {quantity(moment.time, 's', 3)}</p>"
            "<table cellspacing='0' cellpadding='4' width='100%'>"
            "<tr><td></td><td align='right'>Speed</td><td align='right'>a</td>"
            f"<td align='right'>Moved</td></tr>{rows}</table>"
        )

    def show_trouble(self, text: str) -> None:
        self._message.setText(text)
        self._message.setVisible(bool(text))

    # ----- Building pages ---------------------------------------------------------------

    def _status_card(self, trouble: str) -> None:
        card = QFrame()
        card.setObjectName("statusCard")
        kind, text = "problem", formula(trouble)
        if not trouble and self.shows_answers and self.solution is not None:
            # Labels cannot draw a fraction bar, so formulas go on one line.
            kind, text = "ok", f"✓ {formula(plain(self.solution.headline))}."
        elif not trouble:
            kind, text = "info", "Try the steps first. The answer is hidden for now."
        card.setProperty("kind", kind)
        card_layout = QVBoxLayout(card)
        card_layout.addWidget(_wrapped(text, "reading"))
        self._layout.addWidget(card)

    def _special_page(self, trouble: str) -> None:
        """Lifts, stacks, knots and the like have only the boxes at the top."""
        self._layout.addWidget(_title("Whole problem"))
        self._status_card(trouble)
        self._layout.addWidget(
            _wrapped("Change its numbers in the boxes at the top, or change the text.", "reading")
        )
        edit_text = QPushButton("Change the text")
        edit_text.clicked.connect(self.text_requested.emit)
        self._layout.addWidget(edit_text)

    def _overview_page(self, trouble: str) -> None:
        assert self.problem is not None
        self._layout.addWidget(_title("Whole problem"))
        self._status_card(trouble)
        grid = self._grid()
        self._field(
            grid,
            "g",
            "g",
            _amount(self.problem.g, "m/s²"),
            lambda text: replace(self._now(), g=parse_amount(text, "acceleration")),
            "9.8 is usual; some books use 9.81 or 10.",
        )
        self._tie_fields(grid)
        self._add_readings()
        self._layout.addWidget(
            _wrapped(
                "Click a block in the picture to change it, or add parts from the left. "
                "Click a step's title to outline its blocks.",
                "reading",
            )
        )

    def _block_page(self) -> None:
        assert self.problem is not None
        block = self.problem.blocks[self.block]
        top = QHBoxLayout()
        top.addWidget(_title(f"Block {block.name}"))
        top.addStretch()
        back = QPushButton("Done")
        back.clicked.connect(self.back_requested.emit)
        top.addWidget(back)
        self._layout.addLayout(top)
        grid = self._grid()
        self._field(
            grid,
            "mass",
            "Mass",
            _amount(block.mass, "kg"),
            lambda text: self._changed(mass=parse_amount(text, "mass")),
            slot=Slot("mass", self.block),
        )
        place = QComboBox()
        for value, label in _PLACES:
            place.addItem(label, value)
        place.setCurrentIndex([value for value, _ in _PLACES].index(block.place))
        place.activated.connect(
            lambda _index: self._rebuild(
                lambda: (
                    self._now()
                    if place.currentData() is block.place
                    else edit.move_block(self._now(), self.block, place.currentData())
                )
            )
        )
        self._row(grid, "place", "Where", place)
        if block.place is Place.SLOPE:
            self._field(
                grid,
                "angle",
                "Angle",
                _amount(block.angle, "°"),
                lambda text: self._changed(angle=parse_amount(text, "angle")),
                slot=Slot("angle", self.block),
            )
        if block.place is not Place.HANGING:
            self._field(
                grid,
                "static",
                "μs",
                _amount(block.static, ""),
                self._set_static,
                "Friction coefficient while it stands still. 0 means smooth.",
                slot=Slot("friction", self.block),
            )
            self._field(
                grid,
                "kinetic",
                "μk",
                _amount(block.kinetic, ""),
                lambda text: self._changed(kinetic=parse_amount(text, "number")),
                "Friction coefficient while it slides; never more than μs.",
                slot=Slot("friction", self.block),
            )
        self._speed_fields(grid)
        self._tie_fields(grid)

        head = QHBoxLayout()
        head.addWidget(_title("Applied forces"))
        head.addStretch()
        add = QPushButton("Add")
        add.clicked.connect(self.add_force)
        head.addWidget(add)
        self._layout.addLayout(head)
        if not block.forces:
            self._layout.addWidget(
                _wrapped("None. Weight, ropes and friction are automatic.", "reading")
            )
        for number in range(len(block.forces)):
            self._force_fields(number)
        for number in range(len(block.drags)):
            self._drag_fields(number)
        self._add_readings()
        if len(self.problem.blocks) > 1:
            remove = QPushButton(f"Remove {block.name}")
            remove.clicked.connect(lambda: self.remove_requested.emit(self.block))
            self._layout.addWidget(remove)

    def _grid(self) -> QGridLayout:
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(6)
        grid.setColumnStretch(1, 1)
        self._layout.addLayout(grid)
        return grid

    def _row(self, grid: QGridLayout, name: str, label: str, field: QWidget) -> None:
        row = grid.rowCount()
        grid.addWidget(QLabel(label), row, 0)
        grid.addWidget(field, row, 1)
        self.fields[name] = field

    def _field(
        self,
        grid: QGridLayout,
        name: str,
        label: str,
        text: str,
        change: Callable[[str], Problem],
        tip: str = "",
        *,
        slot: Slot | None = None,
    ) -> None:
        unknown = slot is not None and self.problem is not None and self.problem.unknown == slot
        if unknown:
            text = "?"
            tip = "This is what the question asks for. Type a value to use that instead."
        field = QLineEdit(text)
        field.setToolTip(tip)

        def finished() -> None:
            if field.text() == text or not field.isModified():
                return
            field.setModified(False)
            typed = field.text()
            if not self._try(lambda: without_question(change(typed)) if unknown else change(typed)):
                with QSignalBlocker(field):
                    field.setText(text)

        field.editingFinished.connect(finished)
        self._row(grid, name, label, field)

    def _add_readings(self) -> None:
        self._readings = _wrapped()
        self._layout.addWidget(self._readings)

    # ----- Changing ---------------------------------------------------------------------

    def _now(self) -> Problem:
        assert self.problem is not None
        return self.problem

    def _try(self, change: Callable[[], Problem]) -> bool:
        """Make a change, or say why it cannot be made."""
        try:
            problem = check(change())
        except ProblemError as error:
            self.show_trouble(str(error))
            return False
        self.show_trouble("")
        if problem != self.problem:
            self.problem_changed.emit(problem)
        return True

    def _rebuild(self, change: Callable[[], Problem]) -> None:
        """A change after which a question about one value may mean nothing any more."""
        before = self.problem
        self.problem = filled_in(self._now(), self.solution)
        if not self._try(change):
            self.problem = before

    def _changed(self, **values: object) -> Problem:
        block = replace(self._now().blocks[self.block], **values)  # type: ignore[arg-type]
        return edit.change_block(self._now(), self.block, block)

    def _set_static(self, text: str) -> Problem:
        value = parse_amount(text, "number")
        block = self._now().blocks[self.block]
        # One coefficient for both is the usual case; keep them together until told otherwise.
        same = block.static == block.kinetic
        return self._changed(static=value, kinetic=value if same else min(block.kinetic, value))

    def _speed_fields(self, grid: QGridLayout) -> None:
        block = self._now().blocks[self.block]
        headings = HEADINGS[block.place]
        way = QComboBox()
        for heading in headings:
            way.addItem(_WORDS[heading], heading)
        way.setCurrentIndex(headings.index(block.heading) if block.heading in headings else 0)
        self._field(
            grid,
            "speed",
            "Start speed",
            _amount(block.speed, "m/s"),
            lambda text: self._set_speed(parse_amount(text, "speed"), way.currentData()),
            "Its speed at the start. Blocks joined by ropes all share it.",
        )
        way.activated.connect(
            lambda _index: self._try(
                lambda: self._set_speed(self._now().blocks[self.block].speed, way.currentData())
            )
        )
        if block.speed:
            self._row(grid, "heading", "Moving", way)

    def _set_speed(self, speed: float, heading: str) -> Problem:
        return self._changed(speed=speed, heading=heading if speed else "")

    def _tie_fields(self, grid: QGridLayout) -> None:
        problem = self._now()
        tie = problem.tie
        if tie is None or tie.stiffness is None:
            return
        if self.block >= 0:
            end = 0 if problem.start is not None else len(problem.blocks) - 1
            if self.block != end:
                return

        def set_tie(new: Tie) -> Problem:
            return replace(
                self._now(),
                start=new if problem.start is not None else None,
                end=new if problem.end is not None else None,
            )

        self._field(
            grid,
            "stiffness",
            "Spring k",
            _amount(tie.stiffness, "N/m"),
            lambda text: set_tie(replace(tie, stiffness=parse_amount(text, "stiffness"))),
            slot=Slot("stiffness"),
        )
        self._field(
            grid,
            "stretch",
            "Stretched",
            "" if tie.stretch is None else centimetres_text(tie.stretch),
            lambda text: set_tie(replace(tie, stretch=centimetres(text))),
            "How much longer than its natural length; minus means squashed.\n"
            "Leave it empty to find the stretch at which everything rests.",
            slot=Slot("stretch"),
        )
        field = self.fields["stretch"]
        assert isinstance(field, QLineEdit)
        field.setPlaceholderText("find it")

    def add_force(self) -> None:
        def change() -> Problem:
            block = self._now().blocks[self.block]
            return self._changed(forces=(*block.forces, Force(10.0, USUAL_WAY[block.place])))

        self._try(change)

    def _set_force(self, number: int, force: Force | None) -> Problem:
        forces = list(self._now().blocks[self.block].forces)
        if force is None:
            forces.pop(number)
        else:
            forces[number] = force
        return self._changed(forces=tuple(forces))

    def _force_fields(self, number: int) -> None:
        block = self._now().blocks[self.block]
        force = block.forces[number]
        frame = QFrame()
        frame.setObjectName("card")
        self._layout.addWidget(frame)
        grid = QGridLayout(frame)
        grid.setColumnStretch(1, 1)
        self._field(
            grid,
            f"force{number}",
            force.name or "Size",
            _amount(force.size, "N"),
            lambda text: self._set_force(number, replace(force, size=parse_amount(text, "force"))),
            slot=Slot("force", self.block, number),
        )
        directions = FORCE_DIRECTIONS[block.place]
        way = QComboBox()
        for direction in directions:
            way.addItem(_WORDS[direction], direction)
        way.setCurrentIndex(directions.index(force.direction))

        def turned(_index: int) -> None:
            along = _can_tilt(block.place, way.currentData())
            self._try(
                lambda: self._set_force(
                    number,
                    replace(
                        force, direction=way.currentData(), angle=force.angle if along else 0.0
                    ),
                )
            )

        way.activated.connect(turned)
        self._row(grid, f"way{number}", "Points", way)
        if _can_tilt(block.place, force.direction):
            self._field(
                grid,
                f"tilt{number}",
                "Tilted",
                _amount(force.angle, "°"),
                lambda text: self._set_force(
                    number, replace(force, angle=parse_amount(text, "angle"))
                ),
                "Degrees above the horizontal."
                if block.place is Place.WALL
                else "Degrees away from the surface. Minus presses into it.",
                slot=Slot("tilt", self.block, number),
            )
        remove = QPushButton("Remove force")
        remove.clicked.connect(lambda: self._rebuild(lambda: self._set_force(number, None)))
        grid.addWidget(remove, grid.rowCount(), 0, 1, 2)

    def _set_drag(self, number: int, drag: Drag | None) -> Problem:
        drags = list(self._now().blocks[self.block].drags)
        if drag is None:
            drags.pop(number)
        else:
            drags[number] = drag
        return self._changed(drags=tuple(drags))

    def _drag_fields(self, number: int) -> None:
        """A resistance or braking force: it only has a size, and always opposes the motion."""
        drag = self._now().blocks[self.block].drags[number]
        frame = QFrame()
        frame.setObjectName("card")
        self._layout.addWidget(frame)
        grid = QGridLayout(frame)
        grid.setColumnStretch(1, 1)
        self._field(
            grid,
            f"drag{number}",
            drag.kind.capitalize(),
            _amount(drag.size, "N"),
            lambda text: self._set_drag(number, replace(drag, size=parse_amount(text, "force"))),
            "Always points against the motion.",
            slot=Slot("drag", self.block, number),
        )
        remove = QPushButton(f"Remove {drag.kind}")
        remove.clicked.connect(lambda: self._rebuild(lambda: self._set_drag(number, None)))
        grid.addWidget(remove, grid.rowCount(), 0, 1, 2)

    def edit_mass(self) -> None:
        field = self.fields.get("mass")
        if isinstance(field, QLineEdit):
            field.setFocus()
            field.selectAll()
