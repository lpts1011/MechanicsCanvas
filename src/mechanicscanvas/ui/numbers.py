"""The numbers of the problem in a row of boxes, for every kind of problem."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QScrollArea, QWidget

from mechanicscanvas import api
from mechanicscanvas.study.notation import Case, parse, write

_GAP = 14


class NumberBox(QWidget):
    """A label, a value to type over, and its unit."""

    def __init__(self, field: dict[str, Any], parent: QWidget) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.name = f"{field['block']} {field['label']}".strip()
        label = QLabel(self.name)
        self.edit = QLineEdit()
        self.edit.setFixedWidth(64)
        self.edit.setAccessibleName(self.name)
        label.setBuddy(self.edit)
        self.unit = QLabel()
        for part in (label, self.edit, self.unit):
            layout.addWidget(part)
        self.show_field(field)

    def show_field(self, field: dict[str, Any]) -> None:
        self.field = field
        value = field["value"]
        self.edit.setText(value)
        self.edit.setToolTip(
            "This is what the question asks for. Type a value to use that instead."
            if field["unknown"]
            else "Type a new value and press Enter"
        )
        # A letter stands for the value with its unit.
        unit = "" if any(letter.isalpha() for letter in value) else field["unit"]
        self.unit.setText(unit)
        self.unit.setVisible(bool(unit))


class NumbersRow(QScrollArea):
    """The boxes from left to right, on as many lines as they need."""

    #: The problem with another number in it.
    problem_changed = Signal(object)
    #: Why a typed value cannot be used, or nothing when all is well.
    trouble = Signal(str)

    #: More lines than this scroll, so that the picture keeps its room.
    LINES = 3

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("numbers")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._text = ""
        self.boxes: list[NumberBox] = []
        self._inner = QWidget()
        self.setWidget(self._inner)

    def show_case(self, case: Case) -> None:
        """Show the numbers of a problem, keeping the cursor in the box it was in."""
        self._text = write(case)
        fields = api.fields(self._text)["fields"]
        if [self._key(field) for field in fields] == [self._key(box.field) for box in self.boxes]:
            for box, field in zip(self.boxes, fields, strict=True):
                box.show_field(field)
        else:
            self._make_boxes(fields)
        self._arrange()

    @staticmethod
    def _key(field: dict[str, Any]) -> tuple[Any, ...]:
        return (*field["slot"], field["block"], field["label"])

    def _make_boxes(self, fields: list[dict[str, Any]]) -> None:
        old = self.boxes
        focused = next((box.name for box in old if box.edit.hasFocus()), None)
        self.boxes = [NumberBox(field, self._inner) for field in fields]
        before: QWidget = self
        for box in self.boxes:
            box.edit.editingFinished.connect(lambda box=box: self._finish(box))
            box.show()
            QWidget.setTabOrder(before, box.edit)
            before = box.edit
            if box.name == focused:
                box.edit.setFocus()
        for box in old:
            # The box that caused this may still be telling others about it.
            box.hide()
            box.deleteLater()

    def _arrange(self) -> None:
        """Put the boxes on lines, and take the height of those lines."""
        width = self.viewport().width()
        x = y = height = 0
        for box in self.boxes:
            size = box.sizeHint()
            if x and x + size.width() > width:
                x, y = 0, y + size.height() + 4
            box.setGeometry(x, y, size.width(), size.height())
            x += size.width() + _GAP
            height = size.height()
        self._inner.resize(width, y + height)
        self.setFixedHeight(min(y + height, self.LINES * (height + 4) - 4))
        self.setVisible(bool(self.boxes))

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._arrange()

    def focus_first(self) -> None:
        if self.boxes:
            self.boxes[0].edit.setFocus()
            self.boxes[0].edit.selectAll()

    def finish(self) -> bool:
        """Use a number that was typed but not entered yet. Returns whether it could be used."""
        return all([self._finish(box) for box in self.boxes])

    def _finish(self, box: NumberBox) -> bool:
        if not box.edit.isModified():
            return True
        changed = api.change(self._text, box.field["slot"], box.edit.text())
        box.show_field(box.field)
        self.trouble.emit("" if changed["ok"] else changed["error"])
        if changed["ok"] and changed["text"] != self._text:
            self.problem_changed.emit(parse(changed["text"]))
        return bool(changed["ok"])
