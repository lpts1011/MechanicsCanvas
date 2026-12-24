"""Main MechanicsCanvas desktop window."""

from __future__ import annotations

import random
import re
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QCloseEvent,
    QGuiApplication,
    QKeySequence,
    QResizeEvent,
    QShowEvent,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QTabWidget,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from mechanicscanvas.domain import edit
from mechanicscanvas.domain.problem import (
    Force,
    Place,
    Problem,
    ProblemError,
    Tie,
    start_direction,
)
from mechanicscanvas.domain.special import Knot
from mechanicscanvas.drawing.picture import Picture
from mechanicscanvas.examples import EXAMPLES, Example
from mechanicscanvas.formatting import plain
from mechanicscanvas.solver.motion import Moment, Motion
from mechanicscanvas.study.describe import describe
from mechanicscanvas.study.files import SUFFIX, ProblemFileError, load_saved, save_problem
from mechanicscanvas.study.notation import EXAMPLE, Case, parse, write
from mechanicscanvas.study.practice import another
from mechanicscanvas.study.solution import Body, Solution
from mechanicscanvas.study.worked import solve

from .answer_box import AnswerBox
from .changes import USUAL_WAY, filled_in, still_asked
from .details_panel import DetailsPanel
from .examples_dialog import ExamplesDialog
from .free_body import FreeBodyPanel
from .goal_dialog import GoalDialog
from .graphs import GraphView, moment_text
from .help import ABOUT_HTML, QUICK_START_HTML, HelpDialog, shortcuts_html
from .icons import icon
from .palette import PartPalette
from .picture_view import PictureView
from .playback import PlaybackController
from .problem_bar import Entry, ProblemBar
from .report import export_pdf, export_png
from .rich_text import formula
from .session_store import Recovery, SessionStore
from .solution_html import solution_text
from .steps_view import StepsView
from .theme import READING_SIZE, TEXT_SIZES, reading_style
from .time_bar import SAMPLES, TimeBar
from .veil import Veiled

_FILTER = f"MechanicsCanvas problems (*{SUFFIX});;All files (*)"
_FRICTION = 0.2
_SPRING = Tie(200.0, 0.1)
_NEW = "2 kg on floor, F = 10 N right"
_SPECIAL = "This only works for blocks in a row. Change this problem in its text."
_IN_LETTERS = "This needs numbers, and this problem is in letters."


def _outline_only(case: Case) -> Solution | None:
    """Enough of a solution to draw a row of blocks that has none, without any forces."""
    if not isinstance(case, Problem) or case.unknown is not None:
        return None
    bodies = tuple(Body(block.name, "", (), None) for block in case.blocks)
    return Solution(case, case, "", (), (), bodies)


def _why_no_motion(solution: Solution) -> tuple[str, str]:
    """Why there is nothing to play: for the time bar, and as a sentence for the graphs."""
    case = solution.case
    if not isinstance(case, (Problem, Knot)):
        why = "This kind of problem is not animated"
        return why, f"{why}, so there is nothing to plot."
    if isinstance(case, Problem) and start_direction(case):
        return "No speed is given", "No speed is given, so there is nothing to plot."
    return "Nothing moves", "Nothing moves here, so there is nothing to plot."


def _reason(error: OSError) -> str:
    return error.strerror or str(error)


class MainWindow(QMainWindow):
    """The problem at the top, the picture under it, and the working below that."""

    #: How often unsaved work is copied to the autosave file.
    AUTOSAVE_MS = 30_000

    def __init__(self, *, store: SessionStore | None = None) -> None:
        super().__init__()
        # Recent files and autosave. Without a store nothing is written to disk.
        self.store = store if store is not None else SessionStore()
        #: A recovered autosave counts as unsaved work until it is saved.
        self._recovered = False
        self.setMinimumSize(1000, 640)
        self._fit_to_screen(1440, 920)
        self.entry = Entry(parse(EXAMPLE))
        self.solution: Solution | None = None
        self._trouble = ""
        #: What the picture was made from, and the picture.
        self._drawn: Solution | None = None
        self._picture: Picture | None = None
        #: The motion that the slider and the graphs show, if any.
        self._timeline: Motion | None = None
        self._undo: list[Entry] = []
        self._redo: list[Entry] = []
        #: The problem as it was last saved or opened.
        self._saved = self.entry.case
        self._current_path: Path | None = None
        self._untitled_name = "Untitled"
        self._help_dialog: HelpDialog | None = None
        self._goal_dialog: GoalDialog | None = None
        self._examples_dialog: ExamplesDialog | None = None
        self._shown_once = False

        self.view = PictureView()
        self.bar = ProblemBar()
        self.palette_rail = PartPalette()
        self.details = DetailsPanel()
        self.free_bodies = FreeBodyPanel()
        self.answer_box = AnswerBox()
        self.steps = StepsView()
        self.graphs = GraphView()
        self.time_bar = TimeBar()
        self.playback = PlaybackController(self)

        self._build_actions()
        self._build_menus()
        self._build_toolbar()
        self.state_label = QLabel()
        self.statusBar().setSizeGripEnabled(False)
        self.statusBar().addWidget(self.state_label, 1)
        self._build_layout()
        self._connect_signals()
        self.set_text_size(self.store.setting("text_size", READING_SIZE))
        self._show_problem(selected=-1)

        self.autosave_timer = QTimer(self)
        self.autosave_timer.setInterval(self.AUTOSAVE_MS)
        self.autosave_timer.timeout.connect(self.autosave_now)
        # Work left by an earlier session must not be overwritten before the user is asked.
        self._recovery_settled = self.store.pending_recovery() is None
        if self._recovery_settled:
            self.autosave_timer.start()

    @property
    def problem(self) -> Case:
        """The problem that is shown, of whatever kind."""
        return self.entry.case

    @property
    def motion(self) -> Motion | None:
        """The motion to play, if anything moves."""
        motion = self.solution.motion if self.solution is not None else None
        return motion if motion is not None and motion.moves else None

    def _fit_to_screen(self, width: int, height: int) -> None:
        """Open at the preferred size, but never larger than the screen's free area."""
        screen = self.screen() or QGuiApplication.primaryScreen()
        if screen is None:
            self.resize(width, height)
            return
        free = screen.availableGeometry()
        self.resize(min(width, free.width() - 24), min(height, free.height() - 24))
        self.move(
            free.x() + (free.width() - self.width()) // 2,
            free.y() + (free.height() - self.height()) // 2,
        )

    # ----- Actions, toolbar, menus --------------------------------------------------------

    def _action(
        self,
        text: str,
        slot: Callable[[], object],
        tip: str,
        shortcuts: Sequence[QKeySequence | QKeySequence.StandardKey | str] = (),
        *,
        button_text: str | None = None,
        icon_name: str | None = None,
    ) -> QAction:
        """Create an action; ``text`` is the menu label, ``button_text`` the toolbar label."""
        action = QAction(text, self)
        if button_text is not None:
            action.setIconText(button_text)
        if icon_name is not None:
            action.setIcon(icon(icon_name))
        keys: list[QKeySequence] = []
        for shortcut in shortcuts:
            key = QKeySequence(shortcut)
            if not key.isEmpty() and key not in keys:
                keys.append(key)
        action.setShortcuts(keys)
        if keys:
            tip = f"{tip} ({keys[0].toString(QKeySequence.SequenceFormat.NativeText)})"
        action.setToolTip(tip)
        action.setStatusTip(tip)
        action.triggered.connect(lambda _checked=False: slot())
        return action

    def _build_actions(self) -> None:
        keys = QKeySequence.StandardKey
        make = self._action
        self.new_action = make(
            "New", self.new_problem, "Start a new problem", [keys.New], icon_name="new"
        )
        self.open_action = make(
            "Open…",
            self.open_file,
            "Open a saved problem",
            [keys.Open],
            button_text="Open",
            icon_name="open",
        )
        self.save_action = make(
            "Save", self.save_file, "Save the problem", [keys.Save], icon_name="save"
        )
        self.save_as_action = make(
            "Save As…",
            self.save_file_as,
            "Save the problem to a new file",
            [keys.SaveAs, "Ctrl+Shift+S"],
        )
        self.undo_action = make(
            "Undo", self.undo, "Undo the last change", [keys.Undo], icon_name="undo"
        )
        self.redo_action = make(
            "Redo", self.redo, "Redo the last undone change", [keys.Redo], icon_name="redo"
        )
        self.remove_action = make(
            "Remove Block",
            self._remove_selected,
            "Remove the selected block",
            [QKeySequence(Qt.Key.Key_Delete), QKeySequence(Qt.Key.Key_Backspace)],
        )
        self.deselect_action = make("Deselect", self._deselect, "Deselect the block", ["Esc"])
        self.play_action = make(
            "Play or Pause", self.time_bar.play_button.toggle, "Play or pause", ["Space"]
        )
        self.fit_action = make("Fit View", self.view.fit, "Show the whole picture", ["Ctrl+0"])
        self.zoom_in_action = make("Zoom In", self.view.zoom_in, "Zoom in", [keys.ZoomIn, "Ctrl+="])
        self.zoom_out_action = make("Zoom Out", self.view.zoom_out, "Zoom out", [keys.ZoomOut])
        self.forces_action = QAction("Show Forces", self)
        self.forces_action.setCheckable(True)
        self.forces_action.setChecked(True)
        self.forces_action.setShortcut("Ctrl+Shift+F")
        self.forces_action.setStatusTip(
            "Show the forces in the picture. Hide them to try the diagram yourself first"
        )
        self.forces_action.toggled.connect(self._show_forces)
        self.pdf_action = make(
            "Export Solution (PDF)…",
            self.save_pdf,
            "Save the picture, answers, steps and free-body diagrams",
        )
        self.png_action = make(
            "Export Picture (PNG)…", self.save_png, "Save the picture of the problem"
        )
        self.copy_action = make(
            "Copy Solution",
            self.copy_solution,
            "Copy the steps and answers as text",
            ["Ctrl+Shift+C"],
        )
        self.type_action = make(
            "Type a Problem…", self.bar.focus_text, "Write the problem as text", ["Ctrl+L"]
        )
        self.find_action = make(
            "Find a Value…",
            self.find_value,
            "Work backwards: which value gives the result you want",
            ["Ctrl+F"],
        )
        self.another_action = make(
            "Another One Like This",
            self.another_problem,
            "The same kind of problem with other numbers, to practise on",
            ["Ctrl+Shift+N"],
        )
        self.one_by_one_action = QAction("Show Steps One at a Time", self)
        self.one_by_one_action.setCheckable(True)
        self.one_by_one_action.setStatusTip(
            "Keep every step closed, with a hint, until you open it"
        )
        self.one_by_one_action.toggled.connect(self._show_one_by_one)
        self.quit_action = make(
            "Quit MechanicsCanvas", self.close, "Quit MechanicsCanvas", [keys.Quit]
        )
        self.quit_action.setMenuRole(QAction.MenuRole.QuitRole)
        self.examples_action = make(
            "Examples",
            self.show_examples,
            "Pick the picture that looks like your question",
            icon_name="examples",
        )
        self.guide_action = make(
            "Quick Start Guide",
            self.show_quick_start,
            "How to start, build and read a problem",
            [keys.HelpContents, "F1"],
            button_text="Help",
            icon_name="help",
        )
        self.shortcuts_action = make(
            "Keyboard Shortcuts", self.show_shortcuts, "Every shortcut and mouse gesture"
        )
        self.about_action = make("About MechanicsCanvas", self.show_about, "Version and licence")
        self.about_action.setMenuRole(QAction.MenuRole.AboutRole)

    def _build_menus(self) -> None:
        bar = self.menuBar()
        file_menu = bar.addMenu("&File")
        file_menu.addActions([self.new_action, self.open_action])
        self.recent_menu = file_menu.addMenu("Open Recent")
        self.recent_menu.aboutToShow.connect(self._rebuild_recent_menu)
        self._rebuild_recent_menu()
        self.examples_menu = file_menu.addMenu("Open Example")
        self.examples_menu.setToolTipsVisible(True)
        groups: dict[str, QMenu] = {}
        self.example_groups = groups
        for example in EXAMPLES:
            if example.group not in groups:
                groups[example.group] = self.examples_menu.addMenu(example.group)
                groups[example.group].setToolTipsVisible(True)
            action = groups[example.group].addAction(example.title)
            action.setToolTip(example.description)
            action.setStatusTip(example.description)
            action.triggered.connect(
                lambda _checked=False, chosen=example: self.open_example(chosen)
            )
        file_menu.addSeparator()
        file_menu.addActions([self.save_action, self.save_as_action])
        file_menu.addSeparator()
        file_menu.addActions([self.pdf_action, self.png_action])
        file_menu.addSeparator()
        file_menu.addAction(self.quit_action)

        edit_menu = bar.addMenu("&Edit")
        edit_menu.addActions([self.undo_action, self.redo_action])
        edit_menu.addSeparator()
        edit_menu.addActions([self.remove_action, self.deselect_action])
        edit_menu.addSeparator()
        edit_menu.addAction(self.copy_action)

        view_menu = bar.addMenu("&View")
        view_menu.addActions([self.forces_action, self.one_by_one_action])
        view_menu.addSeparator()
        size_menu = view_menu.addMenu("Text Size")
        self.size_actions = QActionGroup(self)
        for name, size in TEXT_SIZES:
            action = size_menu.addAction(name)
            action.setCheckable(True)
            action.setData(size)
            action.setStatusTip("The size of the problem, the steps and the answers")
            action.triggered.connect(lambda _checked=False, size=size: self.set_text_size(size))
            self.size_actions.addAction(action)
        view_menu.addSeparator()
        view_menu.addActions([self.zoom_in_action, self.zoom_out_action, self.fit_action])
        view_menu.addSeparator()
        view_menu.addAction(self.play_action)

        tools_menu = bar.addMenu("&Tools")
        tools_menu.addActions([self.type_action, self.find_action, self.another_action])

        help_menu = bar.addMenu("&Help")
        help_menu.addActions([self.guide_action, self.shortcuts_action])
        help_menu.addSeparator()
        help_menu.addAction(self.about_action)

    def _all_actions(self) -> list[QAction]:
        return [
            self.new_action,
            self.open_action,
            self.save_action,
            self.save_as_action,
            self.undo_action,
            self.redo_action,
            self.remove_action,
            self.deselect_action,
            self.type_action,
            self.find_action,
            self.another_action,
            self.copy_action,
            self.play_action,
            self.forces_action,
            self.zoom_in_action,
            self.zoom_out_action,
            self.fit_action,
            self.guide_action,
            self.quit_action,
        ]

    def _build_toolbar(self) -> None:
        self.toolbar = toolbar = QToolBar("Main")
        toolbar.setObjectName("mainToolbar")
        toolbar.setMovable(False)
        toolbar.setFloatable(False)
        toolbar.setIconSize(QSize(18, 18))
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        toolbar.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
        self.addToolBar(toolbar)
        toolbar.addActions([self.new_action, self.open_action, self.save_action])
        toolbar.addSeparator()
        toolbar.addActions([self.undo_action, self.redo_action])
        toolbar.addSeparator()
        self.time_bar.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        toolbar.addWidget(self.time_bar)
        toolbar.addSeparator()
        toolbar.addActions([self.examples_action, self.guide_action])

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        # Leave the slider, Examples and Help within reach on small laptops.
        self.toolbar.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonIconOnly
            if event.size().width() < 1160
            else Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )

    def _build_layout(self) -> None:
        root = QWidget()
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        root_layout.addWidget(self.bar)

        bottom = QWidget()
        bottom_layout = QVBoxLayout(bottom)
        bottom_layout.setContentsMargins(8, 4, 8, 6)
        bottom_layout.setSpacing(5)
        bottom_layout.addLayout(self._page_row())
        bottom_layout.addWidget(self.answer_box)
        self.pages = QStackedWidget()
        self.pages.addWidget(self.steps)
        self.pages.addWidget(self.graphs)
        bottom_layout.addWidget(self.pages, 1)
        bottom.setMinimumHeight(260)

        self.middle = middle = QSplitter(Qt.Orientation.Vertical)
        middle.setHandleWidth(5)
        middle.setChildrenCollapsible(False)
        self.view.setMinimumHeight(150)
        middle.addWidget(self.view)
        middle.addWidget(bottom)
        # A taller window gives most of its room to the working.
        middle.setStretchFactor(0, 2)
        middle.setStretchFactor(1, 3)

        self.side_tabs = QTabWidget()
        self.side_tabs.addTab(self.free_bodies, "Free bodies")
        self.side_tabs.addTab(self.details, "Details")
        self.side_tabs.setTabToolTip(0, "Each body on its own, with every force on it")
        self.side_tabs.setTabToolTip(1, "The whole problem, or the block you selected")
        self.side_tabs.setMinimumWidth(290)
        self.side_tabs.setMaximumWidth(430)

        across = QSplitter(Qt.Orientation.Horizontal)
        across.setHandleWidth(4)
        across.setChildrenCollapsible(False)
        across.addWidget(middle)
        across.addWidget(self.side_tabs)
        across.setStretchFactor(0, 1)
        across.setSizes([1010, 334])

        inner = QWidget()
        inner_layout = QHBoxLayout(inner)
        inner_layout.setContentsMargins(0, 0, 0, 0)
        inner_layout.setSpacing(0)
        inner_layout.addWidget(self.palette_rail)
        inner_layout.addWidget(across, 1)
        self.solution_area = Veiled(inner)
        root_layout.addWidget(self.solution_area, 1)
        self.setCentralWidget(root)

    def _page_row(self) -> QHBoxLayout:
        """Steps or graphs, and what can be done with the solution."""
        row = QHBoxLayout()
        row.setSpacing(6)
        self.page_buttons: list[QToolButton] = []
        for number, (name, tip) in enumerate(
            (
                ("Steps", "The problem worked out by hand"),
                ("Graphs", "Distance and speed against time"),
            )
        ):
            button = QToolButton()
            button.setObjectName("segment")
            button.setText(name)
            button.setToolTip(tip)
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.setChecked(number == 0)
            button.setMinimumWidth(76)
            button.clicked.connect(
                lambda _checked=False, number=number: self.pages.setCurrentIndex(number)
            )
            row.addWidget(button)
            self.page_buttons.append(button)
        row.addStretch()
        self.another_button = QPushButton("Another one like this")
        self.copy_button = QPushButton("Copy")
        self.pdf_button = QPushButton("Save PDF…")
        for push, action in (
            (self.another_button, self.another_action),
            (self.copy_button, self.copy_action),
            (self.pdf_button, self.pdf_action),
        ):
            push.setToolTip(action.toolTip())
            push.clicked.connect(action.trigger)
            row.addWidget(push)
        return row

    def _share_height(self) -> None:
        """Give the working at least half of the window."""
        whole = self.middle.height()
        working = min(whole - 150, max(260, round(self.height() * 0.53)))
        self.middle.setSizes([whole - working, working])

    def _connect_signals(self) -> None:
        self.palette_rail.part_clicked.connect(self.add_part)
        self.bar.solve_requested.connect(self._solve_typed)
        self.bar.find_requested.connect(self.find_value)
        self.bar.examples_requested.connect(self.show_examples)
        self.bar.numbers.problem_changed.connect(self.change_problem)
        self.bar.changed.connect(self._text_changed)
        self.bar.edit.textChanged.connect(self._update_title)
        self.steps.step_selected.connect(self.view.light)
        self.steps.answers_shown.connect(self._show_answers)
        self.answer_box.one_by_one_changed.connect(self.one_by_one_action.setChecked)
        self.answer_box.reveal_requested.connect(self.steps.reveal)
        self.view.body_selected.connect(self._body_selected)
        self.view.body_activated.connect(self._body_activated)
        self.view.menu_chosen.connect(self._menu_chosen)
        self.details.problem_changed.connect(self.change_problem)
        self.details.remove_requested.connect(self.remove_block)
        self.details.back_requested.connect(self._deselect)
        self.details.text_requested.connect(self.bar.focus_text)
        self.time_bar.play_toggled.connect(self.playback.set_playing)
        self.time_bar.speed_changed.connect(self.playback.set_speed)
        self.time_bar.time_index_changed.connect(self._scrubbed)
        self.graphs.time_picked.connect(lambda share: self._pick_time(round(share * SAMPLES)))
        self.playback.playing_changed.connect(self.time_bar.set_playing)
        self.playback.time_index_changed.connect(self._show_time_index)
        app = QApplication.instance()
        assert isinstance(app, QApplication)
        app.focusChanged.connect(self._focus_changed)

    # ----- Keys without ⌘ or Ctrl -------------------------------------------------------------

    def _focus_changed(self, _old: QWidget | None, now: QWidget | None) -> None:
        """Space, Delete and Backspace belong to a box while someone types in it.

        Qt itself keeps most keys for the box, but the menu bar of macOS sees them first.
        """
        if now is not None and now.window() is not self:
            return
        types = isinstance(now, (QLineEdit, QPlainTextEdit, QAbstractSpinBox))
        presses = isinstance(now, (QAbstractButton, QComboBox))
        self._set_plain_keys(erase=not types, space=not (types or presses))

    def _set_plain_keys(self, *, erase: bool = True, space: bool = True) -> None:
        self.remove_action.setShortcuts(
            [QKeySequence(Qt.Key.Key_Delete), QKeySequence(Qt.Key.Key_Backspace)] if erase else []
        )
        self.play_action.setShortcuts([QKeySequence(Qt.Key.Key_Space)] if space else [])

    # ----- Changing the problem ---------------------------------------------------------------

    def change_problem(self, case: Case, *, selected: int | None = None) -> None:
        """Make ``case`` the current one, as one undoable change."""
        entry = self.entry if case == self.problem else Entry(case)
        self._change_entry(entry, selected=self.view.selected if selected is None else selected)

    def _change_entry(self, entry: Entry, *, selected: int = -1) -> None:
        if entry.case != self.problem:
            self._undo.append(self.entry)
            self._redo.clear()
        self.entry = entry
        self._show_problem(selected=selected)

    def _solve_typed(self, entry: Entry) -> None:
        self._change_entry(entry)
        self.view.fit()
        self.view.setFocus()

    def _row(self) -> Problem | None:
        """The row of blocks to change, or None (saying why) for other kinds of problem."""
        case = self.problem
        if isinstance(case, Problem):
            return filled_in(case, self.solution)
        self.statusBar().showMessage(_SPECIAL, 6000)
        return None

    def _try(self, change: Callable[[], tuple[Problem, int]]) -> None:
        """Make a change from the palette or a menu, or say why it cannot be made."""
        try:
            problem, selected = change()
        except ProblemError as error:
            self.statusBar().showMessage(str(error), 9000)
            self.view.show_problem_message(str(error))
            return
        self.change_problem(problem, selected=selected)
        self.view.refit()

    def add_part(self, part: str) -> None:
        row = self._row()
        if row is None:
            return
        if part in ("friction", "force"):
            self._change_block(part, self.view.selected)
        elif part in ("wall", "spring"):
            self._try(lambda: self._toggle_tie(row, part))
        else:
            # The height above the ground belongs to a block that may get another place.
            self._try(lambda: edit.add_block(replace(row, ground=None), Place(part)))
            self.side_tabs.setCurrentWidget(self.details)

    def _toggle_tie(self, row: Problem, part: str) -> tuple[Problem, int]:
        selected = self.view.selected
        old = row.tie
        wanted = _SPRING if part == "spring" else Tie()
        same = old is not None and old.is_spring == wanted.is_spring
        return edit.set_tie(row, selected, None if same else wanted), selected

    def _change_block(self, part: str, index: int) -> None:
        row = self._row()
        if row is None:
            return
        if index < 0 and len(row.blocks) == 1:
            index = 0
        if index < 0:
            self.statusBar().showMessage("Click a block in the picture first.", 6000)
            return
        block = row.blocks[index]
        if part == "friction":
            value = 0.0 if block.static else _FRICTION
            changed = replace(block, static=value, kinetic=value)
        else:
            changed = replace(block, forces=(*block.forces, Force(10.0, USUAL_WAY[block.place])))
        self._try(lambda: (edit.change_block(row, index, changed), index))
        self.side_tabs.setCurrentWidget(self.details)

    def _menu_chosen(self, what: str, index: int) -> None:
        if what == "edit":
            self._body_activated(index)
        elif what == "remove":
            self.remove_block(index)
        else:
            self._change_block(what, index)

    def remove_block(self, index: int) -> None:
        row = self._row()
        if row is not None:
            self._try(lambda: (edit.remove_block(replace(row, ground=None), index), -1))

    def _remove_selected(self) -> None:
        if self.view.selected >= 0:
            self.remove_block(self.view.selected)

    def undo(self) -> None:
        if self.bar.is_stale:
            # What was typed but not solved is the last change.
            self.bar.revert()
        elif self._undo:
            self._redo.append(self.entry)
            self.entry = self._undo.pop()
            self._show_problem(selected=-1)
            self.view.refit()

    def redo(self) -> None:
        if self._redo:
            self._undo.append(self.entry)
            self.entry = self._redo.pop()
            self._show_problem(selected=-1)
            self.view.refit()

    def another_problem(self) -> None:
        """The same kind of problem with other numbers, for the student to try."""
        if self.bar.is_stale:
            return
        try:
            case = another(self.problem, random.randrange(1, 1_000_000))
        except ProblemError as error:
            self.statusBar().showMessage(str(error), 6000)
            return
        if case == self.problem:
            self.statusBar().showMessage("There is no other version of this problem.", 6000)
            return
        self.one_by_one_action.setChecked(True)
        self._change_entry(Entry(case, (describe(case),)))
        self.view.fit()
        self.statusBar().showMessage("Try this one yourself. Open a step when you are stuck.", 8000)

    # ----- Showing the problem -----------------------------------------------------------------

    def _show_problem(self, *, selected: int) -> None:
        """Solve the current problem and refresh every view of it."""
        self.playback.set_playing(False)
        self._trouble = ""
        case = self.problem
        try:
            self.solution = solve(case)
        except ProblemError as error:
            self.solution, self._trouble = None, str(error)
        solution = self.solution
        self.bar.show_entry(self.entry)
        drawn = solution if solution is not None else _outline_only(case)
        self.view.editable = isinstance(case, Problem)
        self._drawn = drawn
        self._picture = Picture(drawn) if drawn is not None else None
        self.view.show_picture(self._picture, selected)
        self.view.refit()
        self.steps.set_solution(solution, self._trouble)
        self.answer_box.show_solution(solution, self._trouble)
        if solution is None:
            self.view.show_problem_message(self._trouble)
        else:
            self.view.hide_message()
        self._timeline = None
        self.time_bar.clear()
        self.palette_rail.set_usable("" if isinstance(case, Problem) else _SPECIAL)
        self._show_answers(self.steps.shows_answers)
        self._refresh_actions()
        self._update_title()

    def _show_answers(self, shown: bool) -> None:
        """Show or hide whatever would give the answers away."""
        self.answer_box.show_answers(shown)
        solution = self.solution
        if solution is not None:
            drawn = solution if shown else still_asked(solution)
            if drawn != self._drawn:
                self._drawn, self._picture = drawn, Picture(drawn)
        self.view.show_answers(shown, self._picture)
        self._show_timeline(shown)
        self._show_graphs()
        self.details.shows_answers = shown
        self._show_details()
        self.free_bodies.show_selected(self.view.selected)
        self._show_time_index(self.time_bar.index)

    def _show_timeline(self, shown: bool) -> None:
        """Whether anything moves is part of the answer, so the slider waits for it too."""
        motion = self.motion if shown else None
        if motion is None:
            self.playback.set_playing(False)
            self.playback.set_timeline(samples=0, duration=0.0)
            why = "No answer" if self.solution is None else _why_no_motion(self.solution)[0]
            self.time_bar.clear(why if shown else "Hidden for now")
        elif motion is not self._timeline:
            self.time_bar.set_timeline(motion.duration)
            self.playback.set_timeline(samples=SAMPLES + 1, duration=motion.duration)
        self._timeline = motion
        self._refresh_actions()

    def _show_details(self) -> None:
        self.details.show_problem(self.problem, self.view.selected, self.solution, self._trouble)

    def _show_graphs(self) -> None:
        letters = isinstance(self.problem, Problem) and (
            self.solution is not None and self.solution.in_letters
        )
        why_not = "There is no answer, so there is nothing to plot."
        if self.solution is not None:
            why_not = _why_no_motion(self.solution)[1]
        if letters:
            why_not = "The answer is in letters, so there are no numbers to plot."
        if not self.steps.shows_answers:
            why_not = "The graphs appear together with the answers."
        self.graphs.show_motion(
            None if letters else self._timeline, max(0, self.view.selected), why_not
        )

    def _refresh_actions(self) -> None:
        """Only what makes sense for this problem, and nothing about an old one."""
        stale = self.bar.is_stale
        solved = self.solution is not None and not stale
        row = isinstance(self.problem, Problem)
        numbers = self.solution is not None and not self.solution.in_letters
        why = "" if row and numbers else _SPECIAL if not row else _IN_LETTERS
        for action in (self.pdf_action, self.png_action, self.copy_action):
            action.setEnabled(solved)
        self.copy_button.setEnabled(solved)
        self.pdf_button.setEnabled(solved)
        self.find_action.setEnabled(solved and not why)
        self.bar.find_button.setEnabled(solved and not why)
        self.bar.find_button.setToolTip(
            why or "Work backwards: which mass, slope or friction gives this result?"
        )
        self.another_action.setEnabled(solved)
        self.another_button.setEnabled(solved)
        self.play_action.setEnabled(self._timeline is not None and not stale)
        self.time_bar.setEnabled(self._timeline is not None and not stale)
        self.remove_action.setEnabled(row and not stale)
        self.undo_action.setEnabled(stale or bool(self._undo))
        self.redo_action.setEnabled(bool(self._redo) and not stale)

    def _text_changed(self, stale: bool) -> None:
        """The solution below belongs to another text now, so it must not look valid."""
        if stale:
            self.playback.set_playing(False)
        self.solution_area.set_covered(stale)
        self._refresh_actions()

    def _moment(self, index: int) -> Moment | None:
        motion = self._timeline
        return motion.at(motion.duration * index / SAMPLES) if motion is not None else None

    def _show_time_index(self, index: int) -> None:
        self.time_bar.set_index(index)
        moment = self._moment(index)
        shown = self.steps.shows_answers
        self.view.show_time(moment.time if moment is not None else 0.0)
        self.free_bodies.show_bodies(self.solution, moment, forces=shown)
        self.details.show_moment(moment)
        if moment is not None:
            self.graphs.show_time(moment.time)
        self.state_label.setText(self._state_text(moment) if shown else "")

    def _state_text(self, moment: Moment | None) -> str:
        if self.solution is None:
            return "No answer"
        if self.solution.in_letters:
            return "The picture is drawn for sample values of the letters"
        if moment is None or self.motion is None:
            return formula(plain(self.solution.headline))
        return moment_text(self.motion, moment.time, max(0, self.view.selected))

    def _scrubbed(self, index: int) -> None:
        self.playback.seek(index)
        self._show_time_index(index)

    def _pick_time(self, index: int) -> None:
        self._scrubbed(index)

    def _show_forces(self, shown: bool) -> None:
        self.view.show_forces(shown)

    def _show_one_by_one(self, on: bool) -> None:
        self.answer_box.one_by_one.setChecked(on)
        self.steps.set_one_by_one(on)

    def set_text_size(self, size: int) -> None:
        """How large the problem, the steps and the answers are; remembered."""
        if size not in (known for _, known in TEXT_SIZES):
            size = READING_SIZE
        for action in self.size_actions.actions():
            action.setChecked(action.data() == size)
        self.text_size = size
        self.setStyleSheet(reading_style(size))
        if self.store.setting("text_size", READING_SIZE) != size:
            self.store.set_setting("text_size", size)
        if self.solution is not None:
            # Fractions are measured when the page is made.
            self.steps.refresh()
            self.answer_box.show_answers(self.steps.shows_answers)

    def _body_selected(self, index: int) -> None:
        self._show_details()
        self.free_bodies.show_selected(index)
        self._show_graphs()
        self._show_time_index(self.time_bar.index)

    def _body_activated(self, index: int) -> None:
        self.view.select(index)
        self.side_tabs.setCurrentWidget(self.details)
        self.details.edit_mass()

    def _deselect(self) -> None:
        self.view.select(-1)
        self.view.light(())

    # ----- Working backwards, copying, exporting ------------------------------------------------

    def find_value(self) -> None:
        case = self.problem
        if self.solution is None or not isinstance(case, Problem) or self.solution.in_letters:
            self.statusBar().showMessage("Solve a problem in numbers first.", 6000)
            return
        if self._goal_dialog is not None:
            self._goal_dialog.close()
        dialog = GoalDialog(case, self.view.selected, self)
        dialog.problem_chosen.connect(self.change_problem)
        self._goal_dialog = dialog
        # Blocks changes to the problem it is about, but returns at once.
        dialog.open()

    def copy_solution(self) -> None:
        if self.solution is None:
            return
        QGuiApplication.clipboard().setText(solution_text(self.solution, write(self.problem)))
        self.statusBar().showMessage("Solution copied", 4000)

    def _export_path(self, title: str, suffix: str, kind: str) -> Path | None:
        folder = self._current_path.parent if self._current_path is not None else Path.home()
        chosen, _ = QFileDialog.getSaveFileName(
            self, title, str(folder / self._suggested_name(suffix)), f"{kind} (*{suffix})"
        )
        if not chosen:
            return None
        path = Path(chosen)
        return path if path.suffix.lower() == suffix else path.with_name(path.name + suffix)

    def save_pdf(self) -> None:
        path = self._export_path("Export Solution", ".pdf", "PDF")
        if path is not None:
            self._export(path, self.write_pdf)

    def save_png(self) -> None:
        path = self._export_path("Export Picture", ".png", "PNG picture")
        if path is not None:
            self._export(path, self.write_png)

    def write_png(self, path: Path) -> None:
        assert self.solution is not None
        export_png(path, Picture(self.solution), forces=self.forces_action.isChecked())

    def write_pdf(self, path: Path) -> None:
        assert self.solution is not None
        title = self._plain_name()
        if title == "Untitled":
            title = "Worked solution"
        export_pdf(
            path,
            Picture(self.solution),
            self.solution,
            title=title,
            typed=write(self.problem),
            forces=self.forces_action.isChecked(),
        )

    def _export(self, path: Path, export: Callable[[Path], None]) -> None:
        try:
            export(path)
        except OSError as error:
            QMessageBox.critical(self, "Could not export", f"{path.name}: {_reason(error)}.")
            return
        self.statusBar().showMessage(f"Saved {path.name}", 6000)

    # ----- Files --------------------------------------------------------------------------------

    @property
    def has_unsaved_changes(self) -> bool:
        if self._recovered or self._unsolved_text():
            return True
        return self.problem != self._saved

    def _unsolved_text(self) -> str:
        """What was typed but not solved yet."""
        return self.bar.text() if self.bar.is_stale and self.bar.text().strip() else ""

    def _document_name(self) -> str:
        return self._current_path.name if self._current_path is not None else self._untitled_name

    def _plain_name(self) -> str:
        """The name without its suffix."""
        return self._current_path.stem if self._current_path is not None else self._untitled_name

    def _suggested_name(self, suffix: str) -> str:
        """A file name with only the characters that every system allows."""
        allowed = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", self._plain_name())
        return f"{' '.join(allowed.split()).rstrip('. ') or 'Untitled'}{suffix}"

    def _update_title(self) -> None:
        self.setWindowTitle(f"{self._document_name()}[*] — MechanicsCanvas")
        self.setWindowModified(self.has_unsaved_changes)

    def _replace_problem(self, entry: Entry, path: Path | None, name: str = "Untitled") -> None:
        """Show another document; its history starts afresh."""
        self._undo.clear()
        self._redo.clear()
        self._recovered = False
        self.entry = entry
        self._saved = entry.case
        self._current_path = path
        self._untitled_name = name
        self._show_problem(selected=-1)
        self.view.fit()

    def new_problem(self) -> None:
        if self._confirm_discard_changes():
            self._replace_problem(Entry(parse(_NEW)), None)
            self.bar.focus_text()

    def show_examples(self) -> None:
        """The ready-made problems as pictures."""
        if self._examples_dialog is None:
            self._examples_dialog = ExamplesDialog(self)
            self._examples_dialog.chosen.connect(self.open_example)
        self._examples_dialog.open()

    def open_example(self, example: Example) -> None:
        if self._confirm_discard_changes():
            self._replace_problem(Entry(parse(example.text)), None, example.title)
            self.bar.numbers.focus_first()

    def open_file(self) -> None:
        folder = self._current_path.parent if self._current_path is not None else Path.home()
        chosen, _ = QFileDialog.getOpenFileName(self, "Open Problem", str(folder), _FILTER)
        if chosen:
            self.open_document(Path(chosen))

    def open_document(self, path: Path) -> bool:
        if not self._confirm_discard_changes():
            return False
        try:
            saved = load_saved(path)
        except ProblemFileError as error:
            QMessageBox.critical(self, "Could not open", str(error))
            return False
        self._replace_problem(Entry(saved.case), path)
        self.store.add_recent(path)
        return True

    def _solve_before_saving(self) -> bool:
        """What is saved is the problem that is shown, so solve what was typed first."""
        if not self.bar.numbers.finish():
            return False
        if self.bar.is_stale:
            self.bar.solve()
        if self.bar.is_stale:
            self.statusBar().showMessage("Not saved: the new text cannot be read yet.", 8000)
            return False
        return True

    def save_file(self) -> bool:
        if not self._solve_before_saving():
            return False
        if self._current_path is None:
            return self.save_file_as()
        return self._write_problem(self._current_path)

    def save_file_as(self) -> bool:
        if not self._solve_before_saving():
            return False
        folder = self._current_path.parent if self._current_path is not None else Path.home()
        chosen, _ = QFileDialog.getSaveFileName(
            self, "Save Problem", str(folder / self._suggested_name(SUFFIX)), _FILTER
        )
        if not chosen:
            return False
        path = Path(chosen)
        if path.suffix.lower() != SUFFIX:
            path = path.with_name(path.name + SUFFIX)
        return self._write_problem(path)

    def _write_problem(self, path: Path) -> bool:
        try:
            save_problem(path, self.problem)
        except OSError as error:
            QMessageBox.critical(self, "Could not save", f"{path.name}: {_reason(error)}.")
            return False
        self._current_path = path
        self._saved = self.problem
        self._recovered = False
        self.store.add_recent(path)
        self.store.clear_autosave()
        self._update_title()
        self.statusBar().showMessage(f"Saved {path.name}", 4000)
        return True

    def _rebuild_recent_menu(self) -> None:
        self.recent_menu.clear()
        paths = self.store.recent_files()
        for path in paths:
            action = self.recent_menu.addAction(path.name)
            action.setStatusTip(str(path))
            action.triggered.connect(lambda _checked=False, path=path: self.open_document(path))
        if paths:
            self.recent_menu.addSeparator()
            self.recent_menu.addAction("Clear Menu").triggered.connect(
                lambda _checked=False: self.store.clear_recent()
            )
        else:
            self.recent_menu.addAction("No recent files").setEnabled(False)

    def _ask_save_changes(self) -> QMessageBox.StandardButton:
        """Ask whether to keep unsaved changes. Tests replace this to avoid a dialogue."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("Unsaved changes")
        name = self._current_path.name if self._current_path is not None else "this problem"
        box.setText(f"Do you want to save the changes to {name}?")
        lost = "Your changes will be lost if you don't save them."
        if self._unsolved_text():
            lost = f"The text in the box has not been solved yet. {lost}"
        box.setInformativeText(lost)
        box.setStandardButtons(
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel
        )
        box.setDefaultButton(QMessageBox.StandardButton.Save)
        return QMessageBox.StandardButton(box.exec())

    def _confirm_discard_changes(self) -> bool:
        """Whether it is safe to replace or close the current problem."""
        if not self.has_unsaved_changes:
            return True
        answer = self._ask_save_changes()
        if answer == QMessageBox.StandardButton.Save:
            return self.save_file()
        if answer == QMessageBox.StandardButton.Discard:
            # Thrown away on purpose: a crash now must not offer it back.
            if self._recovery_settled:
                self.store.clear_autosave()
            return True
        return False

    # ----- Autosave -----------------------------------------------------------------------------

    def autosave_now(self) -> None:
        """Copy unsaved work aside, so a crash or flat battery loses half a minute at most."""
        if not self._recovery_settled:
            return  # The earlier session's copy is still waiting for an answer.
        if self.has_unsaved_changes:
            self.store.write_autosave(
                self.problem,
                self._current_path,
                self._document_name(),
                self._unsolved_text(),
            )
        else:
            self.store.clear_autosave()

    def _ask_recover(self, recovery: Recovery) -> bool:
        """Ask whether to restore unsaved work. Tests replace this to avoid a dialogue."""
        answer = QMessageBox.question(
            self,
            "Recover unsaved work?",
            f"MechanicsCanvas closed before you saved {recovery.name}.\n\n"
            "Do you want to continue where you left off?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        return answer == QMessageBox.StandardButton.Yes

    def offer_recovery(self) -> bool:
        """At start-up, offer back the work an earlier session never saved."""
        try:
            recovery = self.store.pending_recovery()
            if recovery is None:
                return False
            if not self._ask_recover(recovery):
                self.store.clear_autosave()
                return False
            try:
                saved = load_saved(recovery.autosave)
            except ProblemFileError:
                self.store.clear_autosave()
                return False
            self._replace_problem(Entry(saved.case), recovery.source, recovery.name)
            self._recovered = True
            if saved.typed:
                self.bar.put_text(saved.typed)
            self._update_title()
            self.statusBar().showMessage("Recovered your unsaved work. Save it to keep it.", 8000)
            return True
        finally:
            self._recovery_settled = True
            if not self.autosave_timer.isActive():
                self.autosave_timer.start()

    # ----- Window ---------------------------------------------------------------------------------

    def _show_help(self, title: str, html: str) -> HelpDialog:
        if self._help_dialog is not None:
            self._help_dialog.close()
        self._help_dialog = HelpDialog(title, html, self)
        self._help_dialog.show()
        return self._help_dialog

    def show_quick_start(self) -> HelpDialog:
        return self._show_help("Quick Start Guide", QUICK_START_HTML)

    def show_shortcuts(self) -> HelpDialog:
        # The keys a box borrows while it has the cursor belong in the list too.
        self._set_plain_keys()
        return self._show_help("Keyboard Shortcuts", shortcuts_html(self._all_actions()))

    def show_about(self) -> HelpDialog:
        return self._show_help("About MechanicsCanvas", ABOUT_HTML)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._confirm_discard_changes():
            self.playback.set_playing(False)
            self.autosave_timer.stop()
            self.store.clear_autosave()
            event.accept()
        else:
            event.ignore()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not self._shown_once:
            self._shown_once = True
            # Wait for the window to settle so both use its final size.
            QTimer.singleShot(0, self.view, self._settle)
            self.view.setFocus()

    def _settle(self) -> None:
        self._share_height()
        self.view.fit()
