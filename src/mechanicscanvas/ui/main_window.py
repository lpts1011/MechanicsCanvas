"""Main MechanicsCanvas desktop window."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QGuiApplication,
    QKeySequence,
    QResizeEvent,
    QShowEvent,
)
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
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
from mechanicscanvas.domain.problem import Force, Place, Problem, ProblemError, Tie, check
from mechanicscanvas.examples import EXAMPLES, Example
from mechanicscanvas.study.files import SUFFIX, ProblemFileError, load_problem, save_problem
from mechanicscanvas.study.notation import parse_problem, write_problem
from mechanicscanvas.study.worked import WorkedSolution, solve_by_hand

from .details_panel import DetailsPanel
from .free_body import FreeBodyPanel
from .goal_dialog import GoalDialog
from .graphs import GraphView, moment_text
from .help import ABOUT_HTML, QUICK_START_HTML, HelpDialog, shortcuts_html
from .icons import icon
from .palette import PartPalette
from .picture import PictureScene
from .picture_view import PictureView
from .playback import PlaybackController
from .problem_bar import ProblemBar
from .report import export_pdf, export_png
from .session_store import Recovery, SessionStore
from .solution_html import solution_text
from .steps_view import StepsView
from .time_bar import SAMPLES, TimeBar

_FILTER = f"MechanicsCanvas problems (*{SUFFIX});;All files (*)"
_FRICTION = 0.2
_SPRING = Tie(200.0, 0.1)


class MainWindow(QMainWindow):
    """Picture in the middle, parts on the left, details on the right, steps below."""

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
        self.problem: Problem = parse_problem(EXAMPLES[0].text)
        self.solution: WorkedSolution | None = None
        self._undo: list[Problem] = []
        self._redo: list[Problem] = []
        self._saved: Problem = self.problem
        self._current_path: Path | None = None
        self._untitled_name = "Untitled"
        self._help_dialog: HelpDialog | None = None
        self._goal_dialog: GoalDialog | None = None
        self._shown_once = False

        self.scene = PictureScene()
        self.view = PictureView(self.scene)
        self.bar = ProblemBar()
        self.palette_rail = PartPalette()
        self.details = DetailsPanel()
        self.free_bodies = FreeBodyPanel()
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
        self._show_problem(selected=-1)

        self.autosave_timer = QTimer(self)
        self.autosave_timer.setInterval(self.AUTOSAVE_MS)
        self.autosave_timer.timeout.connect(self.autosave_now)
        # Work left by an earlier session must not be overwritten before the user is asked.
        self._recovery_settled = self.store.pending_recovery() is None
        if self._recovery_settled:
            self.autosave_timer.start()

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
        self.quit_action = make(
            "Quit MechanicsCanvas", self.close, "Quit MechanicsCanvas", [keys.Quit]
        )
        self.quit_action.setMenuRole(QAction.MenuRole.QuitRole)
        self.guide_action = make(
            "Quick Start Guide",
            self.show_quick_start,
            "How to type, build and read a problem",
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
        for example in EXAMPLES:
            action = self.examples_menu.addAction(example.title)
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
        view_menu.addAction(self.forces_action)
        view_menu.addSeparator()
        view_menu.addActions([self.zoom_in_action, self.zoom_out_action, self.fit_action])
        view_menu.addSeparator()
        view_menu.addAction(self.play_action)

        tools_menu = bar.addMenu("&Tools")
        tools_menu.addActions([self.type_action, self.find_action])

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
        examples = QToolButton()
        examples.setText("Examples")
        examples.setIcon(icon("examples"))
        examples.setToolButtonStyle(toolbar.toolButtonStyle())
        examples.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        examples.setToolTip("Open a ready-made problem")
        examples.setMenu(self.examples_menu)
        toolbar.addWidget(examples)
        toolbar.addAction(self.guide_action)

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
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        root_layout.addWidget(self.palette_rail)

        top = QWidget()
        top_layout = QVBoxLayout(top)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.setSpacing(0)
        top_layout.addWidget(self.bar)
        top_layout.addWidget(self.view, 1)

        bottom = QWidget()
        bottom_layout = QVBoxLayout(bottom)
        bottom_layout.setContentsMargins(8, 6, 8, 6)
        bottom_layout.setSpacing(6)
        header = QHBoxLayout()
        header.setSpacing(6)
        self.headline = QLabel()
        self.headline.setObjectName("sectionTitle")
        self.headline.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        header.addWidget(self.headline, 1)
        self.pages = QStackedWidget()
        self.page_buttons: list[QToolButton] = []
        for number, (name, page, tip) in enumerate(
            (
                ("Steps", self.steps, "The problem worked out by hand"),
                ("Graphs", self.graphs, "Distance and speed against time"),
            )
        ):
            self.pages.addWidget(page)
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
            header.addWidget(button)
            self.page_buttons.append(button)
        copy = QPushButton("Copy")
        copy.setToolTip(self.copy_action.toolTip())
        copy.clicked.connect(self.copy_solution)
        header.addWidget(copy)
        pdf = QPushButton("Save PDF…")
        pdf.setToolTip(self.pdf_action.toolTip())
        pdf.clicked.connect(self.save_pdf)
        header.addWidget(pdf)
        self._solution_buttons = (copy, pdf, self.bar.find_button)
        bottom_layout.addLayout(header)
        bottom_layout.addWidget(self.pages, 1)
        bottom.setMinimumHeight(220)

        middle = QSplitter(Qt.Orientation.Vertical)
        middle.setHandleWidth(4)
        middle.setChildrenCollapsible(False)
        middle.addWidget(top)
        middle.addWidget(bottom)
        middle.setStretchFactor(0, 3)
        middle.setStretchFactor(1, 2)
        middle.setSizes([480, 360])

        self.side_tabs = QTabWidget()
        self.side_tabs.addTab(self.free_bodies, "Free bodies")
        self.side_tabs.addTab(self.details, "Details")
        self.side_tabs.setTabToolTip(0, "Each block on its own, with every force on it")
        self.side_tabs.setTabToolTip(1, "The whole problem, or the block you selected")
        self.side_tabs.setMinimumWidth(310)
        self.side_tabs.setMaximumWidth(430)

        across = QSplitter(Qt.Orientation.Horizontal)
        across.setHandleWidth(4)
        across.setChildrenCollapsible(False)
        across.addWidget(middle)
        across.addWidget(self.side_tabs)
        across.setStretchFactor(0, 1)
        across.setSizes([1010, 334])
        root_layout.addWidget(across, 1)
        self.setCentralWidget(root)

    def _connect_signals(self) -> None:
        self.palette_rail.part_clicked.connect(self.add_part)
        self.bar.solve_requested.connect(self._solve_typed)
        self.bar.find_requested.connect(self.find_value)
        self.steps.step_selected.connect(self.scene.light)
        self.scene.block_selected.connect(self._block_selected)
        self.scene.block_activated.connect(self._block_activated)
        self.view.menu_chosen.connect(self._menu_chosen)
        self.details.problem_changed.connect(self.change_problem)
        self.details.remove_requested.connect(self.remove_block)
        self.details.back_requested.connect(self._deselect)
        self.time_bar.play_toggled.connect(self.playback.set_playing)
        self.time_bar.speed_changed.connect(self.playback.set_speed)
        self.time_bar.time_index_changed.connect(self._scrubbed)
        self.graphs.time_picked.connect(lambda share: self._pick_time(round(share * SAMPLES)))
        self.playback.playing_changed.connect(self.time_bar.set_playing)
        self.playback.time_index_changed.connect(self._show_time_index)

    # ----- Changing the problem ---------------------------------------------------------------

    def change_problem(self, problem: Problem, *, selected: int | None = None) -> None:
        """Make ``problem`` the current one, as one undoable change."""
        if problem != self.problem:
            self._undo.append(self.problem)
            self._redo.clear()
            self.problem = problem
        self._show_problem(selected=self.scene.selected if selected is None else selected)

    def _solve_typed(self, problem: Problem) -> None:
        self.change_problem(problem, selected=-1)
        self.view.fit()
        self.view.setFocus()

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
        if part in ("friction", "force"):
            self._change_block(part, self.scene.selected)
        elif part in ("wall", "spring"):
            self._try(lambda: self._toggle_tie(part))
        else:
            self._try(lambda: edit.add_block(self.problem, Place(part)))
            self.side_tabs.setCurrentWidget(self.details)

    def _toggle_tie(self, part: str) -> tuple[Problem, int]:
        selected = self.scene.selected
        old = self.problem.tie
        wanted = _SPRING if part == "spring" else Tie()
        same = old is not None and old.is_spring == wanted.is_spring
        return edit.set_tie(self.problem, selected, None if same else wanted), selected

    def _change_block(self, part: str, index: int) -> None:
        if index < 0 and len(self.problem.blocks) == 1:
            index = 0
        if index < 0:
            self.statusBar().showMessage("Click a block in the picture first.", 6000)
            return
        block = self.problem.blocks[index]
        if part == "friction":
            value = 0.0 if block.static else _FRICTION
            changed = replace(block, static=value, kinetic=value)
        else:
            way = {Place.FLOOR: "right", Place.SLOPE: "up", Place.HANGING: "down"}[block.place]
            changed = replace(block, forces=(*block.forces, Force(10.0, way)))
        self._try(lambda: (edit.change_block(self.problem, index, changed), index))
        self.side_tabs.setCurrentWidget(self.details)

    def _menu_chosen(self, what: str, index: int) -> None:
        if what == "edit":
            self._block_activated(index)
        elif what == "remove":
            self.remove_block(index)
        else:
            self._change_block(what, index)

    def remove_block(self, index: int) -> None:
        self._try(lambda: (edit.remove_block(self.problem, index), -1))

    def _remove_selected(self) -> None:
        if self.scene.selected >= 0:
            self.remove_block(self.scene.selected)

    def undo(self) -> None:
        if self._undo:
            self._redo.append(self.problem)
            self.problem = self._undo.pop()
            self._show_problem(selected=-1)
            self.view.refit()

    def redo(self) -> None:
        if self._redo:
            self._undo.append(self.problem)
            self.problem = self._redo.pop()
            self._show_problem(selected=-1)
            self.view.refit()

    # ----- Showing the problem -----------------------------------------------------------------

    def _show_problem(self, *, selected: int) -> None:
        """Solve the current problem and refresh every view of it."""
        self.playback.set_playing(False)
        trouble = ""
        try:
            self.solution = solve_by_hand(self.problem)
        except ProblemError as error:
            self.solution, trouble = None, str(error)
        solution = self.solution
        motion = solution.motion if solution is not None else None
        self.bar.show_problem(write_problem(self.problem))
        self.scene.set_problem(self.problem, motion, selected)
        selected = self.scene.selected
        self.view.refit()
        self.details.show_problem(self.problem, selected, solution, trouble)
        self.steps.set_solution(solution, trouble)
        self.headline.setText(solution.headline if solution is not None else "No answer")
        self.headline.setToolTip(self.headline.text())
        self.graphs.show_motion(motion, max(0, selected))
        self.free_bodies.diagrams.selected = selected
        if solution is None:
            self.view.show_problem_message(trouble)
            self.free_bodies.show_analysis(None)
        else:
            self.view.hide_message()
        if motion is not None and motion.moves:
            self.time_bar.set_timeline(motion.duration)
            self.playback.set_timeline(samples=SAMPLES + 1, duration=motion.duration)
        else:
            self.time_bar.clear("Nothing moves" if motion is not None else "No answer")
            self.playback.set_timeline(samples=0, duration=0.0)
        self.play_action.setEnabled(motion is not None and motion.moves)
        for button in self._solution_buttons:
            button.setEnabled(solution is not None)
        for action in (self.pdf_action, self.copy_action, self.find_action):
            action.setEnabled(solution is not None)
        self.undo_action.setEnabled(bool(self._undo))
        self.redo_action.setEnabled(bool(self._redo))
        self._show_time_index(0)
        self._update_title()

    def _show_time_index(self, index: int) -> None:
        self.time_bar.set_index(index)
        if self.solution is None:
            self.state_label.setText("No answer")
            self.details.show_moment(None)
            return
        motion = self.solution.motion
        time = motion.duration * index / SAMPLES if motion.moves else 0.0
        moment = motion.at(time)
        self.scene.show_moment(moment)
        self.free_bodies.show_analysis(moment.analysis)
        self.details.show_moment(moment)
        self.graphs.show_time(time)
        self.state_label.setText(
            moment_text(motion, time, max(0, self.scene.selected)) if motion.moves else "At rest"
        )

    def _scrubbed(self, index: int) -> None:
        self.playback.seek(index)
        self._show_time_index(index)

    def _pick_time(self, index: int) -> None:
        self._scrubbed(index)

    def _show_forces(self, shown: bool) -> None:
        self.scene.set_forces_shown(shown)

    def _block_selected(self, index: int) -> None:
        self.details.show_problem(
            self.problem,
            index,
            self.solution,
            "" if self.solution is not None else self.view.banner_label.text(),
        )
        self.free_bodies.show_block(index)
        if self.solution is not None:
            self.graphs.show_motion(self.solution.motion, max(0, index))
        self._show_time_index(self.time_bar.index)

    def _block_activated(self, index: int) -> None:
        self.scene.select(index)
        self.side_tabs.setCurrentWidget(self.details)
        self.details.edit_mass()

    def _deselect(self) -> None:
        self.scene.clearSelection()
        self.scene.light(())

    # ----- Working backwards, copying, exporting ------------------------------------------------

    def find_value(self) -> None:
        if self.solution is None:
            self.statusBar().showMessage("Solve the problem first, then find a value.", 6000)
            return
        if self._goal_dialog is not None:
            self._goal_dialog.close()
        dialog = GoalDialog(self.problem, self.scene.selected, self)
        dialog.problem_chosen.connect(self.change_problem)
        self._goal_dialog = dialog
        # Blocks changes to the problem it is about, but returns at once.
        dialog.open()

    def copy_solution(self) -> None:
        if self.solution is None:
            return
        QGuiApplication.clipboard().setText(
            solution_text(self.solution, write_problem(self.problem))
        )
        self.statusBar().showMessage("Solution copied", 4000)

    def _export_path(self, title: str, suffix: str, kind: str) -> Path | None:
        folder = self._current_path.parent if self._current_path is not None else Path.home()
        name = Path(self._document_name()).stem
        chosen, _ = QFileDialog.getSaveFileName(
            self, title, str(folder / f"{name}{suffix}"), f"{kind} (*{suffix})"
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
            self._export(path, lambda target: self._as_printed(export_png, target))

    def write_pdf(self, path: Path) -> None:
        assert self.solution is not None
        solution = self.solution
        title = Path(self._document_name()).stem
        if title == "Untitled":
            title = "Worked solution"
        self._as_printed(
            lambda target, scene: export_pdf(
                target, scene, solution, title=title, typed=write_problem(self.problem)
            ),
            path,
        )

    def _as_printed(self, export: Callable[[Path, PictureScene], None], path: Path) -> None:
        """Export a fresh picture at the start of the motion, with nothing selected."""
        scene = PictureScene(grid=False)
        scene.set_forces_shown(self.scene.forces_shown)
        scene.set_problem(self.problem, self.solution.motion if self.solution else None)
        export(path, scene)

    def _export(self, path: Path, write: Callable[[Path], None]) -> None:
        try:
            write(path)
        except OSError as error:
            QMessageBox.critical(self, "Could not export", f"{path.name}: {error}")
            return
        self.statusBar().showMessage(f"Saved {path.name}", 6000)

    # ----- Files --------------------------------------------------------------------------------

    @property
    def has_unsaved_changes(self) -> bool:
        return self._recovered or self.problem != self._saved

    def _document_name(self) -> str:
        return self._current_path.name if self._current_path is not None else self._untitled_name

    def _update_title(self) -> None:
        self.setWindowTitle(f"{self._document_name()}[*] — MechanicsCanvas")
        self.setWindowModified(self.has_unsaved_changes)

    def _replace_problem(self, problem: Problem, path: Path | None, name: str = "Untitled") -> None:
        """Show another document; its history starts afresh."""
        self._undo.clear()
        self._redo.clear()
        self._recovered = False
        self.problem = self._saved = problem
        self._current_path = path
        self._untitled_name = name
        self._show_problem(selected=-1)
        self.view.fit()

    def new_problem(self) -> None:
        if self._confirm_discard_changes():
            self._replace_problem(check(parse_problem("2 kg on floor, F = 10 N right")), None)

    def open_example(self, example: Example) -> None:
        if self._confirm_discard_changes():
            self._replace_problem(parse_problem(example.text), None, example.title)

    def open_file(self) -> None:
        folder = self._current_path.parent if self._current_path is not None else Path.home()
        chosen, _ = QFileDialog.getOpenFileName(self, "Open Problem", str(folder), _FILTER)
        if chosen:
            self.open_document(Path(chosen))

    def open_document(self, path: Path) -> bool:
        if not self._confirm_discard_changes():
            return False
        try:
            problem = load_problem(path)
        except ProblemFileError as error:
            QMessageBox.critical(self, "Could not open", str(error))
            return False
        self._replace_problem(problem, path)
        self.store.add_recent(path)
        return True

    def save_file(self) -> bool:
        if self._current_path is None:
            return self.save_file_as()
        return self._write_problem(self._current_path)

    def save_file_as(self) -> bool:
        folder = self._current_path.parent if self._current_path is not None else Path.home()
        name = Path(self._document_name()).stem
        chosen, _ = QFileDialog.getSaveFileName(
            self, "Save Problem", str(folder / f"{name}{SUFFIX}"), _FILTER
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
            QMessageBox.critical(self, "Could not save", f"{path.name}: {error}")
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
        box.setInformativeText("Your changes will be lost if you don't save them.")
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
            self.store.write_autosave(self.problem, self._current_path, self._document_name())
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
                problem = load_problem(recovery.autosave)
            except ProblemFileError:
                self.store.clear_autosave()
                return False
            self._replace_problem(problem, recovery.source, recovery.name)
            self._recovered = True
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
            # Wait for the splitters to settle so the fit uses the final size.
            QTimer.singleShot(0, self.view, self.view.fit)
            self.view.setFocus()
