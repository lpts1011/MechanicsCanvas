"""The problem at the top of the window: its text in the short form, and its numbers."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtGui import QKeyEvent, QKeySequence, QResizeEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from mechanicscanvas.domain.problem import ProblemError
from mechanicscanvas.study.notation import EXAMPLE, Case, WordsError, parse_with_notes, write

from .numbers import NumbersRow
from .rich_text import formula

_ENTER = (Qt.Key.Key_Return, Qt.Key.Key_Enter)


@dataclass(frozen=True, slots=True)
class Entry:
    """One problem as the window holds it."""

    case: Case
    #: What was assumed or converted while reading it, or the question in words.
    notes: tuple[str, ...] = ()


class ProblemEdit(QPlainTextEdit):
    """One to three lines that wrap. Enter solves; Shift+Enter starts a new line."""

    submitted = Signal()
    #: Escape: put back what was there before typing.
    reverted = Signal()

    LINES = (1, 3)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("problemEdit")
        self.setTabChangesFocus(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.document().documentLayout().documentSizeChanged.connect(lambda _size: self._grow())
        self._grow()

    def _grow(self) -> None:
        least, most = self.LINES
        lines = max(least, min(most, round(self.document().size().height())))
        around = 2 * self.frameWidth() + 2 * round(self.document().documentMargin()) + 6
        height = lines * self.fontMetrics().lineSpacing() + around
        if height != self.height() or self.minimumHeight() != height:
            self.setFixedHeight(height)

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._grow()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._grow()

    def sizeHint(self) -> QSize:
        return QSize(400, self.minimumHeight())

    def event(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.ToolTip and self.hasFocus() and self.toPlainText():
            # Someone is typing: the hint would cover what the window says about it.
            return True
        if event.type() == QEvent.Type.ShortcutOverride and isinstance(event, QKeyEvent):
            history = self.document()
            if event.key() == Qt.Key.Key_Escape and history.isModified():
                event.accept()
                return True
            # With nothing typed to undo, Undo and Redo mean the problem again.
            for key, own in (
                (QKeySequence.StandardKey.Undo, history.isUndoAvailable()),
                (QKeySequence.StandardKey.Redo, history.isRedoAvailable()),
            ):
                if event.matches(key) and not own:
                    event.ignore()
                    return True
        return super().event(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in _ENTER and not event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.submitted.emit()
        elif event.key() == Qt.Key.Key_Escape and self.document().isModified():
            self.reverted.emit()
        else:
            super().keyPressEvent(event)


class ProblemBar(QWidget):
    solve_requested = Signal(object)  # Entry
    find_requested = Signal()
    examples_requested = Signal()
    #: Whether the text now differs from the problem that is shown.
    changed = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.entry: Entry | None = None
        self._stale = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(4)
        row = QHBoxLayout()
        row.setSpacing(6)
        label = QLabel("Problem:")
        label.setObjectName("sectionTitle")
        row.addWidget(label, 0, Qt.AlignmentFlag.AlignTop)
        self.edit = ProblemEdit()
        self.edit.setPlaceholderText(f"Open an example, or write the short form: {EXAMPLE}")
        self.edit.setToolTip(
            "Write a problem in the short form and press Enter.\n\n"
            "Blocks:   5 kg on floor      5 kg on slope 30°      5 kg hanging\n"
            "Between them:   — rope —      — rope over pulley —      — touching —      — rod —\n"
            "At an end:   wall — rope —      wall — spring k = 200 N/m, stretched 10 cm —\n"
            "After a comma:   μ = 0.2      μs = 0.3, μk = 0.2      F = 20 N right at 30° above\n"
            "                 v = 3 m/s up      μ = ?\n"
            "At the very end:   ; g = 10      ; after 3 s      ; after 2 m\n\n"
            "Type a dash as -- or as a minus sign with spaces around it."
        )
        label.setBuddy(self.edit)
        column = QVBoxLayout()
        column.setSpacing(5)
        column.addWidget(self.edit)
        self.numbers = NumbersRow()
        column.addWidget(self.numbers)
        column.addStretch()
        row.addLayout(column, 1)
        buttons = QVBoxLayout()
        buttons.setSpacing(4)
        self.solve_button = QPushButton("Solve")
        self.solve_button.setObjectName("primaryButton")
        self.solve_button.setToolTip(
            "Draw and solve the typed problem (Undo brings the old one back)"
        )
        buttons.addWidget(self.solve_button)
        self.find_button = QPushButton("Find value…")
        self.find_button.setToolTip(
            "Work backwards: which mass, slope or friction gives this result?"
        )
        buttons.addWidget(self.find_button)
        buttons.addStretch()
        row.addLayout(buttons)
        layout.addLayout(row)

        self.notes = QLabel()
        self.notes.setObjectName("reading")
        self.notes.setWordWrap(True)
        self.notes.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.notes.hide()
        layout.addWidget(self.notes)

        error_row = QHBoxLayout()
        self.error = QLabel()
        self.error.setObjectName("errorText")
        self.error.setWordWrap(True)
        self.error.hide()
        error_row.addWidget(self.error, 1)
        self.examples_button = QPushButton("Examples")
        self.examples_button.setToolTip("Pick the picture that looks like your question")
        self.examples_button.hide()
        error_row.addWidget(self.examples_button)
        layout.addLayout(error_row)

        self.edit.submitted.connect(self.solve)
        self.edit.reverted.connect(self.revert)
        self.edit.textChanged.connect(self._text_changed)
        self.solve_button.clicked.connect(self.solve)
        self.find_button.clicked.connect(self.find_requested.emit)
        self.examples_button.clicked.connect(self.examples_requested.emit)
        self.numbers.trouble.connect(self.show_error)

    # ----- Showing ----------------------------------------------------------------------

    def text(self) -> str:
        return self.edit.toPlainText()

    @property
    def is_stale(self) -> bool:
        return self._stale

    def show_entry(self, entry: Entry) -> None:
        """Show the text and the numbers of the current problem."""
        self.entry = entry
        self.edit.setPlainText(write(entry.case))
        self.edit.document().setModified(False)
        self.show_error("")
        self.numbers.show_case(entry.case)
        self.notes.setText("<br>".join(formula(note) for note in entry.notes))
        self.notes.setVisible(bool(entry.notes))
        self._text_changed()

    def _text_changed(self) -> None:
        stale = self.entry is not None and self.text().strip() != write(self.entry.case)
        if self.error.isVisibleTo(self):
            self.show_error("")
        if stale != self._stale:
            self._stale = stale
            self.numbers.setEnabled(not stale)
            self.notes.setEnabled(not stale)
            self.changed.emit(stale)

    def revert(self) -> None:
        if self.entry is not None:
            self.show_entry(self.entry)

    def put_text(self, text: str) -> None:
        """Replace the text in a way that Undo in the box takes back."""
        cursor = self.edit.textCursor()
        cursor.select(cursor.SelectionType.Document)
        cursor.insertText(text)
        self.edit.setFocus()

    def focus_text(self) -> None:
        self.edit.setFocus()
        self.edit.selectAll()

    def show_error(self, text: str, *, in_words: bool = False) -> None:
        self.error.setText(text)
        self.error.setVisible(bool(text))
        self.examples_button.setVisible(in_words)

    # ----- Solving ----------------------------------------------------------------------

    def solve(self) -> None:
        if self.entry is not None and not self._stale:
            if self.numbers.finish():
                self.solve_requested.emit(self.entry)
            return
        try:
            entry = Entry(*parse_with_notes(self.text()))
        except ProblemError as error:
            self.show_error(str(error), in_words=isinstance(error, WordsError))
        else:
            self.solve_requested.emit(entry)
