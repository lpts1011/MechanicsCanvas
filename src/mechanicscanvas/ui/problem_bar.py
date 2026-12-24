"""The box at the top for typing or pasting a whole problem, and how it was understood."""

from __future__ import annotations

import logging

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtGui import QKeyEvent, QKeySequence, QResizeEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from mechanicscanvas.domain.problem import ProblemError
from mechanicscanvas.study.notation import EXAMPLE, write
from mechanicscanvas.study.question import QuestionError

from .entry import Entry, read_entry
from .rich_text import formula

_LOG = logging.getLogger(__name__)
_ENTER = (Qt.Key.Key_Return, Qt.Key.Key_Enter)


class ProblemEdit(QPlainTextEdit):
    """Two or three lines that wrap. Enter solves; Shift+Enter starts a new line."""

    submitted = Signal()
    #: Escape: put back what was there before typing.
    reverted = Signal()

    LINES = (2, 3)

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
    #: Whether the text now differs from the problem that is shown.
    changed = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.entry: Entry | None = None
        self._stale = False
        self._example = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(4)
        row = QHBoxLayout()
        row.setSpacing(6)
        label = QLabel("Problem:")
        label.setObjectName("sectionTitle")
        row.addWidget(label, 0, Qt.AlignmentFlag.AlignTop)
        self.edit = ProblemEdit()
        self.edit.setPlaceholderText(
            f"Paste your question here, or write it in the short form: {EXAMPLE}"
        )
        self.edit.setToolTip(
            "Type or paste a question and press Enter. Shift+Enter starts a new line.\n\n"
            "There is also a short form:\n"
            "Blocks:   5 kg on floor      5 kg on slope 30°      5 kg hanging\n"
            "Between them:   — rope —      — rope over pulley —      — touching —      — rod —\n"
            "At an end:   wall — rope —      wall — spring k = 200 N/m, stretched 10 cm —\n"
            "After a comma:   μ = 0.2      μs = 0.3, μk = 0.2      F = 20 N right at 30° above\n"
            "                 v = 3 m/s up      μ = ?\n"
            "At the very end:   ; g = 10      ; after 3 s      ; after 2 m\n\n"
            "Type a dash as -- or as a minus sign with spaces around it."
        )
        label.setBuddy(self.edit)
        row.addWidget(self.edit, 1)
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

        # How the question was read, and its other parts.
        self.reading = QWidget()
        reading_row = QHBoxLayout(self.reading)
        reading_row.setContentsMargins(0, 0, 0, 0)
        reading_row.setSpacing(6)
        self._parts = QHBoxLayout()
        self._parts.setSpacing(3)
        reading_row.addLayout(self._parts)
        self.read_as = QLabel()
        self.read_as.setObjectName("reading")
        self.read_as.setWordWrap(True)
        self.read_as.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        reading_row.addWidget(self.read_as, 1)
        self.short_button = QToolButton()
        self.short_button.setText("Edit short form")
        self.short_button.setToolTip("Put the short form in the box, to change it by hand")
        reading_row.addWidget(self.short_button, 0, Qt.AlignmentFlag.AlignTop)
        self.reading.hide()
        layout.addWidget(self.reading)
        self.part_buttons: list[QToolButton] = []

        self.error = QLabel()
        self.error.setObjectName("errorText")
        self.error.setWordWrap(True)
        self.error.hide()
        layout.addWidget(self.error)
        self.example_button = QToolButton()
        self.example_button.hide()
        layout.addWidget(self.example_button)

        self.edit.submitted.connect(self.solve)
        self.edit.reverted.connect(self.revert)
        self.edit.textChanged.connect(self._text_changed)
        self.solve_button.clicked.connect(self.solve)
        self.find_button.clicked.connect(self.find_requested.emit)
        self.short_button.clicked.connect(self._use_short_form)
        self.example_button.clicked.connect(lambda: self.put_text(self._example))

    # ----- Showing ----------------------------------------------------------------------

    def text(self) -> str:
        return self.edit.toPlainText()

    @property
    def is_stale(self) -> bool:
        return self._stale

    def show_entry(self, entry: Entry) -> None:
        """Show the text of the current problem and how it was read."""
        self.entry = entry
        self.edit.setPlainText(entry.text)
        self.edit.document().setModified(False)
        self.show_error("")
        self._show_reading(entry)
        self._text_changed()

    def _show_reading(self, entry: Entry) -> None:
        for button in self.part_buttons:
            self._parts.removeWidget(button)
            button.hide()
            button.deleteLater()
        self.part_buttons = []
        for number, part in enumerate(entry.parts):
            button = QToolButton()
            button.setObjectName("segment")
            button.setText(part.name)
            button.setToolTip(f"Show this part of the question: {write(part.case)}")
            button.setCheckable(True)
            button.setChecked(number == entry.part)
            button.clicked.connect(
                lambda _checked=False, number=number: self.solve_requested.emit(
                    entry.turned_to(number)
                )
            )
            self._parts.addWidget(button)
            self.part_buttons.append(button)
        lines = []
        if entry.words:
            lines.append(f"<b>Read as:</b> {formula(write(entry.case))}")
        lines += [formula(note) for note in entry.notes_shown]
        self.read_as.setText("<br>".join(lines))
        self.short_button.setVisible(bool(entry.words))
        self.reading.setVisible(bool(lines or entry.parts))

    def _text_changed(self) -> None:
        stale = self.entry is not None and self.text().strip() != self.entry.text.strip()
        if self.error.isVisibleTo(self):
            self.show_error("")
        if stale != self._stale:
            self._stale = stale
            self.reading.setEnabled(not stale)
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

    def _use_short_form(self) -> None:
        if self.entry is not None:
            self.put_text(write(self.entry.case))

    def focus_text(self) -> None:
        self.edit.setFocus()
        self.edit.selectAll()

    def show_error(self, text: str, example: str = "") -> None:
        self.error.setText(text)
        self.error.setVisible(bool(text))
        if text:
            # "Read as" is about the text before this one.
            self.reading.hide()
        self._example = example
        self.example_button.setText(f"Start from: {example}")
        self.example_button.setVisible(bool(example))

    # ----- Solving ----------------------------------------------------------------------

    def solve(self) -> None:
        if self.entry is not None and not self._stale:
            self.solve_requested.emit(self.entry)
            return
        try:
            entry = read_entry(self.text())
        except QuestionError as error:
            found = "; ".join(fact.means for fact in error.facts)
            text = str(error) + (f"\nUnderstood so far: {found}." if found else "")
            self.show_error(text, error.example)
        except ProblemError as error:
            self.show_error(str(error))
        except Exception:
            # People can type anything. Whatever goes wrong, say something, and keep the cause.
            _LOG.exception("Could not read: %s", self.text())
            self.show_error(
                "This text cannot be read. Try it in other words, or in the short form."
            )
        else:
            self.show_error("")
            self.solve_requested.emit(entry)
