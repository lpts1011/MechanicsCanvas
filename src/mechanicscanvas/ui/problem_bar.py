"""The line above the picture for typing a whole problem at once."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from mechanicscanvas.domain.problem import ProblemError
from mechanicscanvas.study.notation import EXAMPLE, parse_problem


class ProblemBar(QWidget):
    solve_requested = Signal(object)  # Problem
    find_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(4)
        row = QHBoxLayout()
        row.setSpacing(6)
        label = QLabel("Problem:")
        label.setObjectName("sectionTitle")
        row.addWidget(label)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(f"Type a problem, e.g. {EXAMPLE}")
        self.edit.setToolTip(
            "The problem as text. Change it, or type a new one, and press Enter.\n\n"
            "Blocks:   5 kg on floor      5 kg on slope 30°      5 kg hanging\n"
            "Between them:   — rope —      — rope over pulley —\n"
            "At an end:   wall — rope —      wall — spring k = 200 N/m, stretched 10 cm —\n"
            "After a comma:   μ = 0.2      μs = 0.3, μk = 0.2      F = 20 N right at 30°\n"
            "                 v = 3 m/s up\n"
            "At the very end:   ; g = 10      ; after 3 s      ; after 2 m\n\n"
            "Type a dash as -- or as a minus sign with spaces around it."
        )
        label.setBuddy(self.edit)
        row.addWidget(self.edit, 1)
        self.solve_button = QPushButton("Solve")
        self.solve_button.setObjectName("primaryButton")
        self.solve_button.setToolTip(
            "Draw and solve the typed problem (Undo brings the old one back)"
        )
        row.addWidget(self.solve_button)
        self.find_button = QPushButton("Find value…")
        self.find_button.setToolTip(
            "Work backwards: which mass, slope or friction gives this result?"
        )
        row.addWidget(self.find_button)
        layout.addLayout(row)
        self.error = QLabel()
        self.error.setObjectName("errorText")
        self.error.setWordWrap(True)
        self.error.hide()
        layout.addWidget(self.error)

        self.edit.returnPressed.connect(self._solve)
        self.edit.textEdited.connect(lambda _text: self.show_error(""))
        self.solve_button.clicked.connect(self._solve)
        self.find_button.clicked.connect(self.find_requested.emit)

    def show_problem(self, text: str) -> None:
        self.show_error("")
        self.edit.setText(text)
        self.edit.setCursorPosition(0)

    def focus_text(self) -> None:
        self.edit.setFocus()
        self.edit.selectAll()

    def show_error(self, text: str) -> None:
        self.error.setText(text)
        self.error.setVisible(bool(text))

    def _solve(self) -> None:
        try:
            problem = parse_problem(self.edit.text())
        except ProblemError as error:
            self.show_error(str(error))
            return
        self.show_error("")
        self.solve_requested.emit(problem)
