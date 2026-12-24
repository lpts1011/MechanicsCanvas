"""Left-hand rail for building a problem: blocks, walls, springs, friction and forces."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QLabel, QSizePolicy, QToolButton, QVBoxLayout, QWidget

from .icons import part_icon

_PARTS = (
    ("floor", "On floor", "Add a block on the floor or a table, joined by a rope."),
    ("slope", "On slope", "Add a block on a slope, joined by a rope."),
    ("hanging", "Hanging", "Add a hanging block. Its rope goes over a pulley where it has to."),
    ("wall", "Wall", "Tie the end of the row to a wall with a rope, or untie it."),
    ("spring", "Spring", "Fix the end of the row to a wall with a spring, or take it off."),
    ("friction", "Friction", "Give the selected block friction, or make it smooth again."),
    ("force", "Force", "Pull the selected block with a force."),
)


class PartPalette(QWidget):
    part_clicked = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("rail")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(96)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 8, 6, 8)
        layout.setSpacing(4)
        title = QLabel("Add")
        title.setObjectName("sectionTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(title)
        self.buttons: dict[str, QToolButton] = {}
        self._tips = {name: tip for name, _, tip in _PARTS}
        for name, label, tip in _PARTS:
            button = QToolButton()
            button.setObjectName("paletteButton")
            button.setText(label)
            button.setIcon(part_icon(name))
            button.setIconSize(QSize(56, 24))
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.setFixedHeight(54)
            button.setToolTip(tip)
            button.clicked.connect(lambda _checked=False, part=name: self.part_clicked.emit(part))
            layout.addWidget(button)
            self.buttons[name] = button
        self.hint = hint = QLabel("Click a block to change it")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        hint.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(hint)
        layout.addStretch()

    def set_usable(self, reason: str = "") -> None:
        """Switch the buttons on, or off with the reason as their tooltip."""
        for name, button in self.buttons.items():
            button.setEnabled(not reason)
            button.setToolTip(reason or self._tips[name])
        self.hint.setVisible(not reason)
