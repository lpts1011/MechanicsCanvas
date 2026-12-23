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
    Force,
    Place,
    Problem,
    ProblemError,
    Tie,
    check,
)
from mechanicscanvas.formatting import exact, quantity
from mechanicscanvas.solver.motion import Moment
from mechanicscanvas.study.notation import parse_amount
from mechanicscanvas.study.worked import WorkedSolution

_PLACES = (
    (Place.FLOOR, "On the floor"),
    (Place.SLOPE, "On a slope"),
    (Place.HANGING, "Hanging"),
)
_WORDS = {
    "right": "Right",
    "left": "Left",
    "up": "Up",
    "down": "Down",
    "horizontal": "Horizontal, into the slope",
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
    return f"{exact(float(f'{value:.10g}'))}{'' if unit == '°' else ' '}{unit}".rstrip()


def _centimetres(text: str) -> float | None:
    """The stretch box shows centimetres, so a bare number means those."""
    if not text.strip():
        return None
    has_unit = any(letter.isalpha() for letter in text)
    return parse_amount(text if has_unit else f"{text} cm", "length")


class DetailsPanel(QScrollArea):
    #: A changed problem, ready to solve.
    problem_changed = Signal(object)
    remove_requested = Signal(int)
    back_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.problem: Problem | None = None
        self.block = -1
        self.solution: WorkedSolution | None = None
        self._readings: QLabel | None = None
        self.fields: dict[str, QWidget] = {}
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.Shape.NoFrame)

    # ----- Showing ----------------------------------------------------------------------

    def show_problem(
        self, problem: Problem, block: int, solution: WorkedSolution | None, trouble: str = ""
    ) -> None:
        """Lay the panel out afresh, keeping the cursor in the box it was in."""
        focused = next((name for name, field in self.fields.items() if field.hasFocus()), None)
        self.problem, self.block, self.solution = problem, block, solution
        self.fields = {}
        page = QWidget()
        self._layout = QVBoxLayout(page)
        self._layout.setContentsMargins(10, 10, 10, 10)
        self._layout.setSpacing(8)
        if 0 <= block < len(problem.blocks):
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
        if moment is None:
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

    def _overview_page(self, trouble: str) -> None:
        assert self.problem is not None
        self._layout.addWidget(_title("Whole problem"))
        card = QFrame()
        card.setObjectName("statusCard")
        card.setProperty("kind", "problem" if trouble else "ok")
        card_layout = QVBoxLayout(card)
        text = trouble or (f"✓ {self.solution.headline}." if self.solution is not None else "")
        card_layout.addWidget(_wrapped(text))
        self._layout.addWidget(card)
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
                "hint",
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
        )
        place = QComboBox()
        for value, label in _PLACES:
            place.addItem(label, value)
        place.setCurrentIndex([value for value, _ in _PLACES].index(block.place))
        place.activated.connect(
            lambda _index: self._try(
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
            )
        if block.place is not Place.HANGING:
            self._field(
                grid,
                "static",
                "μs",
                exact(block.static),
                self._set_static,
                "Friction coefficient while it stands still. 0 means smooth.",
            )
            self._field(
                grid,
                "kinetic",
                "μk",
                exact(block.kinetic),
                lambda text: self._changed(kinetic=parse_amount(text, "number")),
                "Friction coefficient while it slides; never more than μs.",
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
                _wrapped("None. Weight, ropes and friction are automatic.", "hint")
            )
        for number in range(len(block.forces)):
            self._force_fields(number)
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
    ) -> None:
        field = QLineEdit(text)
        field.setToolTip(tip)

        def finished() -> None:
            if field.text() == text or not field.isModified():
                return
            field.setModified(False)
            if not self._try(lambda: change(field.text())):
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
        )
        self._field(
            grid,
            "stretch",
            "Stretched",
            "" if tie.stretch is None else _amount(tie.stretch * 100, "cm"),
            lambda text: set_tie(replace(tie, stretch=_centimetres(text))),
            "How much longer than its natural length; minus means squashed.\n"
            "Leave it empty to find the stretch at which everything rests.",
        )
        field = self.fields["stretch"]
        assert isinstance(field, QLineEdit)
        field.setPlaceholderText("find it")

    def add_force(self) -> None:
        def change() -> Problem:
            block = self._now().blocks[self.block]
            usual = {Place.FLOOR: "right", Place.SLOPE: "up", Place.HANGING: "down"}[block.place]
            return self._changed(forces=(*block.forces, Force(10.0, usual)))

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
            "Size",
            _amount(force.size, "N"),
            lambda text: self._set_force(number, replace(force, size=parse_amount(text, "force"))),
        )
        directions = FORCE_DIRECTIONS[block.place]
        way = QComboBox()
        for direction in directions:
            way.addItem(_WORDS[direction], direction)
        way.setCurrentIndex(directions.index(force.direction))

        def turned(_index: int) -> None:
            along = way.currentData() in HEADINGS[block.place]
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
        if block.place is not Place.HANGING and force.direction in HEADINGS[block.place]:
            self._field(
                grid,
                f"tilt{number}",
                "Tilted",
                _amount(force.angle, "°"),
                lambda text: self._set_force(
                    number, replace(force, angle=parse_amount(text, "angle"))
                ),
                "Degrees away from the surface. Minus presses into it.",
            )
        remove = QPushButton("Remove force")
        remove.clicked.connect(lambda: self._try(lambda: self._set_force(number, None)))
        grid.addWidget(remove, grid.rowCount(), 0, 1, 2)

    def edit_mass(self) -> None:
        field = self.fields.get("mass")
        if isinstance(field, QLineEdit):
            field.setFocus()
            field.selectAll()
