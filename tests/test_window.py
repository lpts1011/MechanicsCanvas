from __future__ import annotations

import json
import random
import re
from pathlib import Path

import pytest
from corpus import DATA
from problems import random_problem
from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSizeF, Qt, QUrl
from PySide6.QtGui import (
    QAction,
    QGuiApplication,
    QHelpEvent,
    QPolygonF,
    QTextCursor,
    QTextDocument,
)
from PySide6.QtPdf import QPdfDocument
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QToolTip,
)

from mechanicscanvas.app import configure_application, self_test
from mechanicscanvas.domain.problem import Problem, ProblemError
from mechanicscanvas.drawing.free_body import free_body
from mechanicscanvas.drawing.picture import Picture
from mechanicscanvas.examples import EXAMPLES
from mechanicscanvas.study.files import ProblemFileError, load_saved, save_problem
from mechanicscanvas.study.marking import AnswerMark
from mechanicscanvas.study.notation import EXAMPLE, parse, write
from mechanicscanvas.study.worked import solve
from mechanicscanvas.ui import svg
from mechanicscanvas.ui.main_window import MainWindow
from mechanicscanvas.ui.report import _keep_headings
from mechanicscanvas.ui.session_store import SessionStore

SPECIAL = {
    "Lift": "70 kg in lift, a = 1.5 m/s² up",
    "Carried": "box on lorry, μ = 0.35",
    "Stack": "3 kg on top of 5 kg, μs = 0.5 between, μk = 0.4 between, F = 30 N on top",
    "Knot": "15 kg held, rope 37° left, rope 53° right",
    "Movable": "6 kg on movable pulley — rope over pulley — 4 kg on floor",
}
QUESTION = "A 5 kg box is pulled along the floor with a force of 20 N. What is its acceleration?"


@pytest.fixture(scope="module")
def styled(qapp) -> None:
    """Once is enough: styling the application again restyles every window made so far."""
    configure_application(qapp)


@pytest.fixture
def window(qtbot, styled, discard_changes):
    window = MainWindow()
    qtbot.addWidget(window)
    window.resize(1400, 900)
    window.show()
    qtbot.waitExposed(window)
    return window


def type_in(qtbot, window: MainWindow, text: str) -> None:
    window.bar.edit.setFocus()
    window.bar.edit.selectAll()
    qtbot.keyClicks(window.bar.edit, text)
    qtbot.keyClick(window.bar.edit, Qt.Key.Key_Return)


def row(window: MainWindow) -> Problem:
    assert isinstance(window.problem, Problem)
    return window.problem


def answer(window: MainWindow) -> str:
    return window.answer_box.answer.text()


def centre_of(window: MainWindow, index: int) -> QPoint:
    shape = QPolygonF([QPointF(x, y) for x, y in window.view.outlines[index]])
    return window.view.mapFromScene(shape.boundingRect().center())


# ----- Typing ---------------------------------------------------------------------------------


def test_opens_with_the_example_solved(window: MainWindow) -> None:
    assert window.bar.text() == EXAMPLE
    assert "Everything stays at rest" in answer(window)
    assert not window.time_bar.isEnabled()
    assert not window.has_unsaved_changes
    assert window.steps.steps.verticalScrollBar().value() == 0


def test_the_working_gets_half_of_the_window(qtbot, window: MainWindow) -> None:
    qtbot.waitUntil(lambda: window.middle.sizes()[1] >= window.height() / 2)


def test_typing_a_problem_draws_and_solves_it(qtbot, window: MainWindow) -> None:
    type_in(qtbot, window, "4 kg on floor -- rope over pulley -- 1 kg hanging")
    assert "A to the right and B downwards" in answer(window)
    assert "a = 1.96 m/s²" in answer(window) and "T = 7.84 N" in answer(window)
    assert len(window.view.outlines) == 2
    assert "= 7.84 N" in window.steps.steps.text()
    assert window.time_bar.isEnabled()
    window.undo()
    assert window.bar.text() == EXAMPLE
    window.redo()
    assert row(window).blocks[0].mass == 4


def test_shift_enter_starts_a_new_line(qtbot, window: MainWindow) -> None:
    edit = window.bar.edit
    edit.setFocus()
    edit.clear()
    qtbot.keyClicks(edit, "5 kg on floor,")
    qtbot.keyClick(edit, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
    qtbot.keyClicks(edit, "F = 20 N right")
    assert "\n" in window.bar.text()
    assert window.bar.is_stale
    qtbot.keyClick(edit, Qt.Key.Key_Return)
    assert window.bar.text() == "5 kg on floor, F = 20 N right"


def test_the_box_grows_to_three_lines(window: MainWindow) -> None:
    low = window.bar.edit.height()
    window.bar.edit.setPlainText("one\ntwo\nthree\nfour\nfive")
    line = window.bar.edit.fontMetrics().lineSpacing()
    assert window.bar.edit.height() == low + 2 * line


def test_a_typing_mistake_is_explained_and_changes_nothing(qtbot, window: MainWindow) -> None:
    before = window.problem
    type_in(qtbot, window, "4 kg on slope")
    assert "angle" in window.bar.error.text()
    assert window.problem == before


def test_an_old_solution_looks_inactive_while_the_text_differs(qtbot, window: MainWindow) -> None:
    window.bar.edit.setFocus()
    window.bar.edit.moveCursor(QTextCursor.MoveOperation.End)
    qtbot.keyClicks(window.bar.edit, ", F")
    assert window.solution_area.veil.isVisible()
    assert not window.solution_area.inner.isEnabled()
    assert not window.copy_action.isEnabled() and not window.pdf_action.isEnabled()
    qtbot.keyClick(window.bar.edit, Qt.Key.Key_Escape)
    assert window.bar.text() == EXAMPLE
    assert not window.solution_area.veil.isVisible()
    assert window.solution_area.inner.isEnabled() and window.copy_action.isEnabled()
    qtbot.keyClicks(window.bar.edit, "x")
    window.undo()
    assert window.bar.text() == EXAMPLE and not window.bar.is_stale


def test_a_problem_without_an_answer_says_why(qtbot, window: MainWindow) -> None:
    type_in(qtbot, window, "1 kg on floor, F = 50 N up")
    assert window.view.banner.isVisible()
    assert "lifts" in window.view.banner_label.text() and "lifts" in answer(window)
    assert window.solution is None
    assert len(window.view.outlines) == 1
    window.copy_solution()
    window.find_value()
    window.undo()
    assert not window.view.banner.isVisible()


# ----- Numbers and examples -------------------------------------------------------------------


def number(window: MainWindow, name: str) -> QLineEdit:
    return next(box.edit for box in window.bar.numbers.boxes if box.name == name)


def names(window: MainWindow) -> list[str]:
    return [box.name for box in window.bar.numbers.boxes]


def test_the_numbers_of_a_row_are_filled_in(qtbot, window: MainWindow) -> None:
    assert names(window) == ["A mass", "A slope", "A friction μ", "B mass"]
    mass = number(window, "A mass")
    mass.setFocus()
    mass.selectAll()
    qtbot.keyClicks(mass, "2500 g")
    qtbot.keyClick(mass, Qt.Key.Key_Return)
    assert row(window).blocks[0].mass == 2.5 and window.solution is not None
    assert mass.text() == "2.5" and mass.hasFocus()
    # Tab goes on to the next box and solves again.
    qtbot.keyClicks(mass, "0")
    qtbot.keyClick(mass, Qt.Key.Key_Tab)
    slope = number(window, "A slope")
    assert row(window).blocks[0].mass == 2.5 and slope.hasFocus()
    qtbot.keyClicks(slope, "45")
    qtbot.keyClick(slope, Qt.Key.Key_Tab)
    assert row(window).blocks[0].angle == 45 and number(window, "A friction μ").hasFocus()
    window.undo()
    assert number(window, "A slope").text() == "30"


def test_the_numbers_of_a_stack_are_filled_in(qtbot, window: MainWindow) -> None:
    window.bar.edit.setPlainText(SPECIAL["Stack"])
    window.bar.solve()
    force = number(window, "force F")
    force.setFocus()
    force.selectAll()
    qtbot.keyClicks(force, "12")
    qtbot.keyClick(force, Qt.Key.Key_Return)
    assert window.problem == parse(SPECIAL["Stack"].replace("30 N", "12 N"))
    assert "a = 1.50 m/s²" in answer(window)


def test_a_wrong_number_is_explained_and_changes_nothing(qtbot, window: MainWindow) -> None:
    before = window.problem
    mass = number(window, "B mass")
    mass.setFocus()
    mass.selectAll()
    qtbot.keyClicks(mass, "heavy")
    # Solve and Save use a number that was not entered yet, and stop if they cannot.
    window.bar.solve()
    assert "not a number" in window.bar.error.text() and window.bar.error.isVisible()
    assert window.problem == before and mass.text() == "3"
    qtbot.keyClicks(mass, "0")
    window.bar.solve()
    assert not window.bar.error.isVisible() and row(window).blocks[1].mass == 30


def test_the_focus_stays_when_the_boxes_change(qtbot, window: MainWindow) -> None:
    window.bar.edit.setPlainText("4 kg on slope 30°, μ = ?, a = 2 m/s² down")
    window.bar.solve()
    assert names(window) == ["mass", "slope", "friction μ", "acceleration"]
    friction = number(window, "friction μ")
    friction.setFocus()
    friction.selectAll()
    qtbot.keyClicks(friction, "0.1")
    qtbot.keyClick(friction, Qt.Key.Key_Return)
    assert names(window) == ["mass", "slope", "friction μ"]
    assert number(window, "friction μ").hasFocus()
    assert number(window, "friction μ").text() == "0.1"
    number(window, "mass").setFocus()
    qtbot.keyClick(number(window, "mass"), Qt.Key.Key_Tab)
    assert number(window, "slope").hasFocus()


def test_every_example_has_numbers_and_room_for_the_picture(window: MainWindow) -> None:
    window.resize(1000, 640)
    for example in EXAMPLES:
        window.open_example(example)
        boxes = window.bar.numbers.boxes
        assert boxes and boxes[0].edit.hasFocus(), example.title
        assert window.view.height() >= 150 and window.pages.height() >= 90, example.title
        assert window.height() == 640


def test_the_examples_window(qtbot, window: MainWindow) -> None:
    window.examples_action.trigger()
    dialog = window._examples_dialog
    assert dialog is not None and dialog.isVisible()
    assert [card.example for card in dialog.cards] == list(EXAMPLES)
    qtbot.waitUntil(lambda: not any(card.icon().isNull() for card in dialog.cards))
    # The picture fills its card.
    image = dialog.cards[0].icon().pixmap(dialog.cards[0].iconSize()).toImage()
    for x in (4, image.width() - 5):
        assert any(image.pixelColor(x, y).name() != "#ffffff" for y in range(image.height()))
    dialog.cards[3].click()
    dialog.open_button.click()
    assert not dialog.isVisible() and window.problem == parse(EXAMPLES[3].text)
    window.show_examples()
    assert window._examples_dialog is dialog
    qtbot.mouseClick(dialog.cards[5], Qt.MouseButton.LeftButton)
    qtbot.mouseDClick(dialog.cards[5], Qt.MouseButton.LeftButton)
    assert not dialog.isVisible() and window.problem == parse(EXAMPLES[5].text)
    assert window._document_name() == EXAMPLES[5].title


def test_a_question_in_words_leads_to_the_examples(window: MainWindow) -> None:
    before = window.problem
    window.bar.edit.setPlainText(QUESTION)
    window.bar.solve()
    assert "Questions in words are not read" in window.bar.error.text()
    assert window.problem == before and window.bar.text() == QUESTION
    window.bar.examples_button.click()
    assert window._examples_dialog is not None and window._examples_dialog.isVisible()
    window._examples_dialog.open_button.click()
    assert window.problem == parse(EXAMPLES[0].text)
    assert not window.bar.error.isVisible() and not window.bar.examples_button.isVisible()
    window.bar.edit.setPlainText("4 kg on slope")
    window.bar.solve()
    assert window.bar.error.isVisible() and not window.bar.examples_button.isVisible()


def test_an_old_file_with_a_question_opens(tmp_path: Path, window: MainWindow) -> None:
    path = tmp_path / "old.mechanicscanvas"
    data = {"format": "mechanicscanvas", "version": 1, "problem": "5 kg on floor, F = 20 N right"}
    path.write_text(json.dumps(data | {"question": QUESTION}), "utf-8")
    assert window.open_document(path)
    assert window.bar.text() == "5 kg on floor, F = 20 N right"
    assert not window.has_unsaved_changes
    assert window.save_file() and "question" not in json.loads(path.read_text("utf-8"))


def test_saving_solves_typed_text_first(
    tmp_path: Path, window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "a.mechanicscanvas"
    assert window._write_problem(path)
    window.bar.edit.setPlainText("7 kg on floor")
    assert window.save_file()
    assert load_saved(path).case == parse("7 kg on floor")
    window.bar.edit.setPlainText("7 kg on")
    assert not window.save_file()
    assert load_saved(path).case == parse("7 kg on floor")


# ----- All kinds of problems ------------------------------------------------------------------


def test_every_example_opens(window: MainWindow) -> None:
    for example in EXAMPLES:
        window.open_example(example)
        assert window.solution is not None, example.title
        assert not window.has_unsaved_changes
        assert not window.grab().isNull()
        if window.motion is not None:
            for index in (0, 150, 300, 600):
                window._show_time_index(index)


def test_examples_are_grouped(window: MainWindow) -> None:
    menus = list(window.example_groups.values())
    titles = [action.text() for action in window.examples_menu.actions()]
    assert titles == list(dict.fromkeys(example.group for example in EXAMPLES))
    assert sum(len(menu.actions()) for menu in menus) == len(EXAMPLES)
    menus[-1].actions()[0].trigger()
    assert window._document_name() == menus[-1].actions()[0].text()


@pytest.mark.parametrize("kind", SPECIAL)
def test_special_cases_are_changed_in_their_text(qtbot, window: MainWindow, kind: str) -> None:
    window.bar.edit.setPlainText(SPECIAL[kind])
    window.bar.solve()
    assert type(window.problem).__name__ == kind
    assert window.solution is not None
    labels = [label.text() for label in window.details.findChildren(type(window.bar.error))]
    assert any(window.solution.headline[:12] in text for text in labels)
    assert any("the boxes at the top" in text for text in labels)
    for button in window.palette_rail.buttons.values():
        assert not button.isEnabled() and "in its text" in button.toolTip()
    assert not window.bar.find_button.isEnabled() and not window.remove_action.isEnabled()
    assert not window.time_bar.isEnabled()
    still = kind == "Knot"
    assert ("Nothing moves" in window.time_bar.time_label.text()) == still
    assert ("Nothing moves" in window.graphs.caption.text()) == still
    assert ("not animated" in window.time_bar.time_label.text()) != still
    assert ("not animated" in window.graphs.caption.text()) != still
    # None of these may change it by a side door, either.
    before = window.problem
    window.add_part("floor")
    window.remove_block(0)
    window._change_block("friction", 0)
    window.find_value()
    assert window.problem == before
    assert len(window.free_bodies.diagrams) == len(window.solution.bodies)
    qtbot.mouseClick(window.view.viewport(), Qt.MouseButton.LeftButton, pos=centre_of(window, 0))
    assert window.view.selected >= 0
    window._change_entry(window._undo[0])
    assert all(button.isEnabled() for button in window.palette_rail.buttons.values())


def test_special_cases_can_be_saved(tmp_path: Path) -> None:
    for text in SPECIAL.values():
        save_problem(tmp_path / "x.mechanicscanvas", parse(text))
        assert load_saved(tmp_path / "x.mechanicscanvas").case == parse(text)


def test_a_constant_speed_that_is_not_given_is_not_standing_still(window: MainWindow) -> None:
    window.bar.edit.setPlainText("25 kg on floor, μ = ?, F = 90 N right, constant speed right")
    window.bar.solve()
    assert "No speed is given" in window.time_bar.time_label.text()
    assert "No speed is given" in window.graphs.caption.text()
    window.bar.edit.setPlainText("25 kg on floor, μ = 0.4, F = 90 N right")
    window.bar.solve()
    assert "Nothing moves" in window.time_bar.time_label.text()
    assert "Nothing moves" in window.graphs.caption.text()


@pytest.mark.parametrize("size", [14, 21])
def test_formulas_stay_inside_their_cells(window: MainWindow, size: int) -> None:
    window.set_text_size(size)
    window.bar.edit.setPlainText("m on slope θ, μ = μ -- rope over pulley -- 2m hanging")
    window.bar.solve()
    page = window.steps.results.document()
    layout = page.documentLayout()
    found = 0
    for place in range(page.characterCount()):
        if page.characterAt(place) != "\ufffc":
            continue
        found += 1
        cursor = QTextCursor(page)
        cursor.setPosition(place + 1)
        fraction = layout.handlerForObject(cursor.charFormat().objectType())
        width = fraction.intrinsicSize(page, place, cursor.charFormat()).width()
        table = cursor.currentTable()
        cell = table.cellAt(cursor)
        following = table.cellAt(cell.row(), cell.column() + 1)
        left = layout.blockBoundingRect(cell.firstCursorPosition().block()).left()
        right = window.steps.results.viewport().width()
        if following.isValid():
            right = layout.blockBoundingRect(following.firstCursorPosition().block()).left()
        assert left + width < right
    assert found
    text = window.steps.results.text()
    assert "m g cos θ" in text and "A up the slope and B downwards" in text


def test_letters_have_formulas_and_no_graph(window: MainWindow) -> None:
    window.bar.edit.setPlainText("m₁ hanging -- rope over pulley -- m₂ hanging")
    window.bar.solve()
    assert "a = g(m₂ − m₁)/(m₁ + m₂)" in answer(window)
    assert "in letters" in window.graphs.caption.text()
    assert not window.find_action.isEnabled()
    assert window.details.fields["g"].text() == "9.8 m/s²"
    window.view.select(0)
    assert field(window, "mass").text() == "m₁"


# ----- Building and changing ------------------------------------------------------------------


def test_building_with_the_palette(qtbot, window: MainWindow) -> None:
    window.new_problem()
    buttons = window.palette_rail.buttons
    qtbot.mouseClick(buttons["hanging"], Qt.MouseButton.LeftButton)
    assert "2 kg hanging — rope over pulley —" in window.bar.text()
    window.view.select(1)
    qtbot.mouseClick(buttons["friction"], Qt.MouseButton.LeftButton)
    assert row(window).blocks[1].static == 0.2
    qtbot.mouseClick(buttons["force"], Qt.MouseButton.LeftButton)
    assert len(row(window).blocks[1].forces) == 2
    qtbot.mouseClick(buttons["spring"], Qt.MouseButton.LeftButton)
    tie = row(window).tie
    assert tie is not None and tie.is_spring
    qtbot.mouseClick(buttons["spring"], Qt.MouseButton.LeftButton)
    assert row(window).tie is None
    window.view.select(0)
    window.remove_action.trigger()
    assert len(row(window).blocks) == 1
    window.remove_block(0)
    assert "at least one block" in window.view.banner_label.text()


def test_the_first_rope_of_a_new_problem_is_tight(qtbot, window: MainWindow) -> None:
    window.new_problem()
    qtbot.mouseClick(window.palette_rail.buttons["floor"], Qt.MouseButton.LeftButton)
    assert "a = 2.50 m/s²" in answer(window)
    assert window.solution is not None
    assert [link.value for link in window.solution.links] == ["5 N"]


def test_an_unknown_value_is_filled_in_before_blocks_change(window: MainWindow) -> None:
    window.bar.edit.setPlainText("25 kg on floor, μ = ?, F = 90 N right, constant speed right")
    window.bar.solve()
    window.view.select(0)
    assert field(window, "static").text() == "?"
    window.add_part("hanging")
    problem = row(window)
    assert problem.unknown is None and problem.given is None
    assert problem.blocks[1].static == 0.3673
    window.undo()
    assert "μ = ?" in window.bar.text()


def test_giving_the_unknown_value_ends_the_question(qtbot, window: MainWindow) -> None:
    window.bar.edit.setPlainText("25 kg on floor, μ = ?, F = 90 N right, constant speed right")
    window.bar.solve()
    window._body_activated(0)
    set_field(qtbot, window, "mass", "30")
    assert "μ = ?" in window.bar.text()
    set_field(qtbot, window, "static", "0.1")
    assert window.bar.text() == "30 kg on floor, μ = 0.1, F = 90 N right"


def field(window: MainWindow, name: str) -> QLineEdit:
    found = window.details.fields[name]
    assert isinstance(found, QLineEdit)
    return found


def set_field(qtbot, window: MainWindow, name: str, text: str) -> None:
    box = field(window, name)
    box.setFocus()
    box.selectAll()
    qtbot.keyClicks(box, text)
    qtbot.keyClick(box, Qt.Key.Key_Return)


def test_changing_a_block_in_the_details(qtbot, window: MainWindow) -> None:
    window._body_activated(0)
    set_field(qtbot, window, "mass", "2500 g")
    assert row(window).blocks[0].mass == 2.5
    assert window.view.selected == 0
    set_field(qtbot, window, "angle", "45")
    assert row(window).blocks[0].angle == 45
    set_field(qtbot, window, "static", "0.4")
    assert (row(window).blocks[0].static, row(window).blocks[0].kinetic) == (0.4, 0.4)
    set_field(qtbot, window, "kinetic", "0.3")
    assert (row(window).blocks[0].static, row(window).blocks[0].kinetic) == (0.4, 0.3)
    set_field(qtbot, window, "kinetic", "0.9")
    assert "μk cannot be more" in window.details._message.text()
    assert field(window, "kinetic").text() == "0.3"
    set_field(qtbot, window, "speed", "3")
    assert row(window).blocks[0].speed == 3


def test_changing_a_force_and_the_spring(qtbot, window: MainWindow) -> None:
    type_in(qtbot, window, "wall -- spring 200 N/m, stretched 10 cm -- 2 kg on floor, F = 5 N")
    window.view.select(0)
    window.side_tabs.setCurrentWidget(window.details)
    set_field(qtbot, window, "force0", "8")
    set_field(qtbot, window, "tilt0", "-20")
    assert row(window).blocks[0].forces[0].angle == -20
    set_field(qtbot, window, "stretch", "5")
    start = row(window).start
    assert start is not None and start.stretch == pytest.approx(0.05)
    set_field(qtbot, window, "stretch", " ")
    start = row(window).start
    assert start is not None and start.stretch is None
    remove = next(b for b in window.details.findChildren(QPushButton) if b.text() == "Remove force")
    remove.click()
    assert row(window).blocks[0].forces == ()


def test_resistance_and_walls_in_the_details(qtbot, window: MainWindow) -> None:
    window.bar.edit.setPlainText("1000 kg on floor, F = 3000 N right, resistance = 300 N")
    window.bar.solve()
    window._body_activated(0)
    set_field(qtbot, window, "drag0", "400")
    assert row(window).blocks[0].drags[0].size == 400
    window.bar.edit.setPlainText("2 kg on wall, μ = 0.5, F = 80 N into")
    window.bar.solve()
    window._body_activated(0)
    set_field(qtbot, window, "tilt0", "10")
    assert row(window).blocks[0].forces[0].angle == 10


# ----- Keys -----------------------------------------------------------------------------------


def test_delete_belongs_to_a_box_while_typing(qtbot, window: MainWindow) -> None:
    window.view.select(1)
    before = window.problem
    for box in (window.bar.edit, window.answer_box.typed):
        box.setFocus()
        # A menu bar that sees the keys first must find nothing to do with them.
        assert window.remove_action.shortcuts() == []
        assert window.play_action.shortcuts() == []
    window.bar.edit.setFocus()
    window.bar.edit.moveCursor(QTextCursor.MoveOperation.Start)
    qtbot.keyClick(window.bar.edit, Qt.Key.Key_Delete)
    assert window.bar.text() == EXAMPLE[1:]
    window.bar.edit.moveCursor(QTextCursor.MoveOperation.End)
    qtbot.keyClick(window.bar.edit, Qt.Key.Key_Backspace)
    qtbot.keyClick(window.bar.edit, Qt.Key.Key_Space)
    assert window.bar.text() == EXAMPLE[1:-1] + " "
    assert window.problem == before
    qtbot.keyClick(window.bar.edit, Qt.Key.Key_Escape)
    window.view.setFocus()
    assert len(window.remove_action.shortcuts()) == 2
    QTest.keyClick(window.view, Qt.Key.Key_Delete)
    assert len(row(window).blocks) == 1


def test_space_presses_a_button_that_has_the_focus(qtbot, window: MainWindow) -> None:
    type_in(qtbot, window, "5 kg on slope 30")
    window.answer_box.one_by_one.setFocus()
    qtbot.keyClick(window.answer_box.one_by_one, Qt.Key.Key_Space)
    assert window.answer_box.one_by_one.isChecked()
    window.steps.reveal()
    assert not window.playback.timer.isActive()
    window.view.setFocus()
    QTest.keyClick(window.view, Qt.Key.Key_Space)
    assert window.playback.timer.isActive()


# ----- Picture and motion ---------------------------------------------------------------------


def test_clicking_a_body_selects_it(qtbot, window: MainWindow) -> None:
    viewport = window.view.viewport()
    for index in (1, 0):
        qtbot.mouseClick(viewport, Qt.MouseButton.LeftButton, pos=centre_of(window, index))
        assert window.view.selected == index == window.details.block
        assert window.free_bodies.selected == index
    qtbot.mouseClick(viewport, Qt.MouseButton.LeftButton, pos=QPoint(4, 4))
    assert window.view.selected == -1
    qtbot.mouseDClick(viewport, Qt.MouseButton.LeftButton, pos=centre_of(window, 1))
    assert window.details.block == 1
    assert window.side_tabs.currentWidget() is window.details


def test_the_slider_moves_the_blocks(qtbot, window: MainWindow) -> None:
    type_in(qtbot, window, "2 kg on slope 30, mu = 0.2, v = 4 m/s up; after 1 s")
    start = window.view.outlines[0]
    assert window.time_bar.time_text() == "t = 0 s of 1 s"
    window.time_bar.slider.setValue(300)
    assert window.view.outlines[0] != start
    assert "speed 0.7013 m/s up the slope" in window.state_label.text()
    window.playback.set_playing(True)
    qtbot.waitUntil(lambda: window.time_bar.index > 310, timeout=3000)
    window.playback.set_playing(False)


def test_the_free_bodies_follow_the_motion(window: MainWindow) -> None:
    window.bar.edit.setPlainText("2 kg on slope 30, mu = 0.2, v = 4 m/s up; after 1 s")
    window.bar.solve()

    def friction() -> float:
        shown = window.free_bodies.diagrams[0].shown
        assert shown is not None
        return next(a.y for a in shown[0].arrows if a.kind == "friction")

    assert friction() < 0  # going up, so friction points down
    window._show_time_index(600)
    assert friction() > 0


def test_forces_can_be_hidden(window: MainWindow) -> None:
    frame = window.view.frame
    assert frame is not None and 'class="force"' in frame.svg
    window.forces_action.setChecked(False)
    frame = window.view.frame
    assert frame is not None and 'class="force"' not in frame.svg


def test_a_clicked_step_outlines_its_blocks(window: MainWindow) -> None:
    window.steps.steps.anchorClicked.emit(QUrl("step:0"))
    assert window.view.lit == (0, 1)


# ----- Learning -------------------------------------------------------------------------------


def test_steps_one_at_a_time_hide_the_answers(window: MainWindow) -> None:
    window.bar.edit.setPlainText(
        "6 kg on slope 25, mu = 0.3 -- rope over pulley -- ? kg hanging, at rest"
    )
    window.bar.solve()
    assert window.solution is not None
    window.answer_box.one_by_one.setChecked(True)
    assert window.one_by_one_action.isChecked()

    def everything() -> str:
        frame = window.view.frame
        assert frame is not None
        texts = [answer(window), window.steps.steps.text(), window.state_label.text(), frame.svg]
        return "\n".join(texts)

    assert "Try it first" in answer(window)
    assert "4.17" not in everything() and "2.536" not in everything()
    assert 'class="force"' not in everything()
    assert not window.steps.results_pane.isVisible()
    steps = window.steps.steps.text()
    assert steps.count("Show this step") == len(window.solution.steps)
    assert window.solution.steps[0].hint in steps
    window.steps.steps.anchorClicked.emit(QUrl("show:0"))
    assert window.steps.steps.text().count("Show this step") == len(window.solution.steps) - 1
    assert "Try it first" in answer(window)
    for number in range(len(window.solution.steps)):
        window.steps.open_step(number)
    assert "4.17 kg" in answer(window) and 'class="force"' in everything()


def test_answers_can_be_shown_with_the_steps_still_closed(window: MainWindow) -> None:
    window.one_by_one_action.setChecked(True)
    window.answer_box.answer.anchorClicked.emit(QUrl("show"))
    assert "Everything stays at rest" in answer(window)
    assert "Show this step" in window.steps.steps.text()
    window.bar.edit.setPlainText("5 kg on floor, F = 20 N right")
    window.bar.solve()
    assert "Try it first" in answer(window)
    # Whether it moves at all is part of the answer.
    assert not window.time_bar.isEnabled() and not window.play_action.isEnabled()
    assert "together with the answers" in window.graphs.caption.text()
    window.one_by_one_action.setChecked(False)
    assert "a = 4.00 m/s²" in answer(window)
    assert window.time_bar.isEnabled() and window.play_action.isEnabled()
    assert window.graphs.motion is window.motion


def test_checking_an_answer(qtbot, window: MainWindow, monkeypatch: pytest.MonkeyPatch) -> None:
    asked = []

    def mark(case, solution, answer, text):
        asked.append((answer.key, text))
        return AnswerMark(text == "4.9", "Well done." if text == "4.9" else "Look at friction.")

    monkeypatch.setattr("mechanicscanvas.ui.answer_box.mark_answer", mark)
    box = window.answer_box
    box.check()
    assert "Type your answer" in box.mark.text() and not asked
    qtbot.keyClicks(box.typed, "8.5")
    qtbot.keyClick(box.typed, Qt.Key.Key_Return)
    assert "Look at friction." in box.mark.text() and "✗" in box.mark.text()
    box.typed.setText("4.9")
    box.check_button.click()
    assert "Well done." in box.mark.text() and "✓" in box.mark.text()
    assert [key for key, _ in asked] == ["f", "f"]
    window.bar.edit.setPlainText("5 kg on floor")
    window.bar.solve()
    assert box.typed.text() == "" and not box.mark.isVisible()


def test_another_one_like_this(window: MainWindow, monkeypatch: pytest.MonkeyPatch) -> None:
    other = parse("4 kg on slope 40°, μ = 0.1 — rope over pulley — 6 kg hanging")
    monkeypatch.setattr("mechanicscanvas.ui.main_window.another", lambda case, seed: other)
    window.another_button.click()
    assert window.problem == other
    assert window.bar.text() == write(other) and not window.bar.is_stale
    assert "mass 4 kg" in window.bar.notes.text()
    assert window.one_by_one_action.isChecked() and "Try it first" in answer(window)
    window.undo()
    assert window.bar.text() == EXAMPLE


def test_finding_a_value(window: MainWindow) -> None:
    window.find_value()
    dialog = window._goal_dialog
    assert dialog is not None
    dialog.change.setCurrentIndex(dialog.change.findText("The mass of B (now 3 kg)"))
    dialog.show_answer()
    assert "1.63 kg" in dialog.answer.text() and "3.37 kg" in dialog.answer.text()
    dialog.wanted.setCurrentIndex(1)
    dialog.show_answer()
    assert "such as 2 m/s²" in dialog.answer.text()
    dialog.target.setText("1")
    dialog.show_answer()
    assert len(dialog.use_buttons) == 2
    dialog.use_buttons[1].click()
    assert row(window).blocks[1].mass == pytest.approx(4.31671)
    assert "a = 1.00 m/s²" in answer(window)


def test_finding_a_value_for_a_stretch(window: MainWindow) -> None:
    window.bar.edit.setPlainText("ceiling -- spring k = 200 N/m -- 2 kg hanging")
    window.bar.solve()
    window.find_value()
    dialog = window._goal_dialog
    assert dialog is not None
    dialog.wanted.setCurrentIndex(dialog.wanted.findText("A certain stretch of the spring"))
    # As in the Details tab, a number without a unit is in centimetres.
    for typed in ("5 cm", "5", "0.05 m"):
        dialog.target.setText(typed)
        dialog.show_answer()
        assert "Stretch of the spring = 5 cm: the mass of A" in dialog.answer.text()
        assert "1.02 kg" in dialog.answer.text()
    for typed in ("", "-5", "5 kg"):
        dialog.target.setText(typed)
        dialog.show_answer()
        assert "such as 5 cm" in dialog.answer.text()


def test_finding_a_value_keeps_the_symbol_of_a_tension(window: MainWindow) -> None:
    window.bar.edit.setPlainText(
        "4 kg on floor, μ = 0.1 -- rope -- 3 kg on floor, μ = 0.1 -- rope over pulley -- "
        "5 kg hanging"
    )
    window.bar.solve()
    window.find_value()
    dialog = window._goal_dialog
    assert dialog is not None
    dialog.wanted.setCurrentIndex(dialog.wanted.findText("A certain tension T AB"))
    dialog.target.setText("20")
    dialog.show_answer()
    assert "Tension T AB = 20 N: the mass of A" in dialog.answer.text()


# ----- Text size, help ------------------------------------------------------------------------


def test_the_text_size_is_remembered(qtbot, tmp_path: Path, styled, discard_changes) -> None:
    first = MainWindow(store=SessionStore(tmp_path))
    qtbot.addWidget(first)
    assert first.steps.steps.font().pixelSize() == 14
    large = next(a for a in first.size_actions.actions() if a.text() == "Large")
    large.trigger()
    first.steps.steps.ensurePolished()
    assert first.steps.steps.font().pixelSize() == 17
    second = MainWindow(store=SessionStore(tmp_path))
    qtbot.addWidget(second)
    second.steps.steps.ensurePolished()
    assert second.text_size == 17 and second.steps.steps.font().pixelSize() == 17


def test_help_lists_the_shortcuts_even_while_typing(window: MainWindow) -> None:
    window.bar.edit.setFocus()
    text = window.show_shortcuts().browser.toPlainText()
    assert "Remove Block" in text and "Play or Pause" in text
    assert "Click Examples" in window.show_quick_start().browser.toPlainText()


def test_every_action_has_its_own_shortcut(window: MainWindow) -> None:
    window._set_plain_keys()
    keys = [key.toString() for action in window.findChildren(QAction) for key in action.shortcuts()]
    assert len(keys) == len(set(keys))


# ----- Files ----------------------------------------------------------------------------------


def test_saving_opening_and_exporting(tmp_path: Path, window: MainWindow) -> None:
    path = tmp_path / "slope.mechanicscanvas"
    assert window._write_problem(path)
    assert load_saved(path).case == window.problem
    for example in (EXAMPLES[3], next(e for e in EXAMPLES if "held" in e.text), EXAMPLES[8]):
        window.open_example(example)
        window.write_pdf(tmp_path / "solution.pdf")
        assert (tmp_path / "solution.pdf").read_bytes().startswith(b"%PDF")
        window.write_png(tmp_path / "picture.png")
        assert (tmp_path / "picture.png").read_bytes().startswith(b"\x89PNG")
    window.copy_solution()
    copied = QGuiApplication.clipboard().text()
    assert "Answer: " in copied and "⟦" not in copied
    assert window.open_document(path)
    assert write(window.problem) == EXAMPLE


def exported(path: Path) -> list[str]:
    """The text of each page of a PDF."""
    document = QPdfDocument()
    document.load(str(path))
    pages = [document.getAllText(n).text() for n in range(document.pageCount())]
    document.close()
    return pages


@pytest.mark.parametrize("suffix", [".pdf", ".png"])
def test_an_export_that_fails_says_so(
    tmp_path: Path, window: MainWindow, monkeypatch: pytest.MonkeyPatch, suffix: str
) -> None:
    said: list[str] = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *args: said.append(args[2]))
    path = tmp_path / f"locked{suffix}"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(path), ""))
    export = window.save_pdf if suffix == ".pdf" else window.save_png
    path.write_text("OLD CONTENT")
    path.chmod(0o444)
    export()
    assert said == [f"locked{suffix}: this file is read-only."]
    assert "Saved" not in window.statusBar().currentMessage()
    assert path.read_text() == "OLD CONTENT"
    path.chmod(0o644)

    def fail(*args: object) -> None:
        raise PermissionError(13, "Permission denied")

    # As when Windows has the old file open in a reader.
    with monkeypatch.context() as patch:
        patch.setattr("mechanicscanvas.study.files.os.replace", fail)
        export()
    assert said[1:] == [f"locked{suffix}: Permission denied."]
    assert path.read_text() == "OLD CONTENT"
    export()
    assert len(said) == 2 and "Saved locked" in window.statusBar().currentMessage()
    assert path.read_bytes()[:4] in (b"%PDF", b"\x89PNG")
    assert list(tmp_path.iterdir()) == [path]


def test_headings_stay_with_their_values_in_the_pdf(tmp_path: Path, window: MainWindow) -> None:
    spring = "wall -- spring k = 200 N/m, stretched 10 cm -- 2 kg on floor, μ = 0.05"
    under = {
        EXAMPLE: r"All results\s+Block.*Moves\s+A\s+5 kg",
        spring: r"All results\s+acceleration",
    }
    for text, together in under.items():
        window.bar.edit.setPlainText(text)
        window.bar.solve()
        window.write_pdf(tmp_path / "a.pdf")
        pages = exported(tmp_path / "a.pdf")
        page = next(page for page in pages if "All results" in page)
        assert re.search(together, page, re.S), text


def test_a_heading_moves_to_the_page_of_what_it_is_about(qapp) -> None:
    values = "<table><tr><td>Block</td><td>a</td></tr><tr><td>A</td><td>5</td></tr></table>"
    for lines in range(1, 40):
        document = QTextDocument()
        document.setPageSize(QSizeF(400, 300))
        document.setHtml("<p>x</p>" * lines + "<h3>All results</h3>" + values)
        _keep_headings(document)
        layout = document.documentLayout()
        heading = document.find("All results").block()
        value = document.find("5").block()
        pages = {int(layout.blockBoundingRect(b).bottom() // 300) for b in (heading, value)}
        assert len(pages) == 1, lines


def test_suggested_names_work_on_every_system(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    offered: list[str] = []

    def ask(parent: object, title: str, path: str, kinds: str) -> tuple[str, str]:
        offered.append(Path(path).name)
        return "", ""

    monkeypatch.setattr(QFileDialog, "getSaveFileName", ask)
    for example in EXAMPLES:
        window.open_example(example)
        window.save_file()
        window.save_pdf()
        window.save_png()
    assert "Constant speed find μ.mechanicscanvas" in offered
    assert "Which masses keep it still.pdf" in offered
    assert not [name for name in offered if re.search(r'[\\/:*?"<>|]', name)]
    window._untitled_name = "1.5 m/s: how far?"
    assert window._suggested_name(".png") == "1.5 m s how far.png"


def test_text_copied_from_the_steps_has_plain_fractions(window: MainWindow) -> None:
    window.bar.edit.setPlainText("5 kg on slope 30, mu = 0.2")
    window.bar.solve()
    steps = window.steps.steps
    steps.selectAll()
    copied = steps.createMimeDataFromSelection().text()
    assert "(8.487 − 24.5)/5" in copied and "\ufffc" not in copied


def test_a_broken_file_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "bad.mechanicscanvas"
    for content in ("", "[]", '{"format": "mechanicscanvas", "version": 1, "problem": "x"}'):
        path.write_text(content)
        with pytest.raises(ProblemFileError):
            load_saved(path)
    for version in ("", '"version": "1", ', '"version": true, ', '"version": 0, '):
        path.write_text(f'{{"format": "mechanicscanvas", {version}"problem": "5 kg on floor"}}')
        with pytest.raises(ProblemFileError, match="is not a MechanicsCanvas problem"):
            load_saved(path)
    path.write_text("[" * 200_000)
    with pytest.raises(ProblemFileError, match="is not a MechanicsCanvas problem"):
        load_saved(path)
    row = " -- rope -- ".join(["1 kg on floor"] * 40)
    path.write_text(f'{{"format": "mechanicscanvas", "version": 1, "problem": "{row}"}}')
    with pytest.raises(ProblemFileError, match="6 is the most"):
        load_saved(path)
    path.write_text('{"format": "mechanicscanvas", "version": 99, "problem": "5 kg on floor"}')
    with pytest.raises(ProblemFileError, match="newer"):
        load_saved(path)


def test_unsaved_work_is_offered_back(
    tmp_path: Path, qtbot, discard_changes, monkeypatch: pytest.MonkeyPatch
) -> None:
    for text in ("7 kg on floor", SPECIAL["Knot"]):
        first = MainWindow(store=SessionStore(tmp_path))
        qtbot.addWidget(first)
        first.change_problem(parse(text))
        first.autosave_now()
        second = MainWindow(store=SessionStore(tmp_path))
        qtbot.addWidget(second)
        monkeypatch.setattr(MainWindow, "_ask_recover", lambda self, recovery: True)
        assert second.offer_recovery()
        assert second.problem == parse(text)
        assert second.has_unsaved_changes
        second.close()


def test_text_that_was_not_solved_is_not_lost(
    tmp_path: Path, qtbot, styled, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[bool] = []
    reply = QMessageBox.StandardButton.Cancel

    def ask(self: MainWindow) -> QMessageBox.StandardButton:
        asked.append(self.isWindowModified())
        return reply

    monkeypatch.setattr(MainWindow, "_ask_save_changes", ask)
    path = tmp_path / "other.mechanicscanvas"
    save_problem(path, parse("7 kg on floor"))
    window = MainWindow(store=SessionStore(tmp_path))
    qtbot.addWidget(window)
    window.show()
    window.bar.edit.setPlainText("A long question")
    window.new_problem()
    window.open_document(path)
    window.open_example(EXAMPLES[0])
    assert not window.close()
    assert asked == [True] * 4
    assert window.bar.text() == "A long question"
    # Text that cannot be read cannot be saved either, so nothing is replaced.
    reply = QMessageBox.StandardButton.Save
    assert not window.close() and window.bar.text() == "A long question"
    window.autosave_now()

    later = MainWindow(store=SessionStore(tmp_path))
    qtbot.addWidget(later)
    monkeypatch.setattr(MainWindow, "_ask_recover", lambda self, recovery: True)
    assert later.offer_recovery()
    assert later.bar.text() == "A long question" and later.bar.is_stale
    assert later.has_unsaved_changes and write(later.problem) == EXAMPLE

    # An empty box, or the old text again, holds nothing to lose.
    window.bar.edit.setPlainText("")
    assert not window.has_unsaved_changes and not window.isWindowModified()
    window.bar.revert()
    assert not window.has_unsaved_changes and not window.isWindowModified()
    reply = QMessageBox.StandardButton.Discard
    assert window.close() and later.close()
    assert SessionStore(tmp_path).pending_recovery() is None


def test_a_failed_save_keeps_the_old_file(
    tmp_path: Path, window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(QMessageBox, "critical", lambda *args: None)
    assert not window._write_problem(tmp_path / "missing" / "x.mechanicscanvas")
    save_problem(tmp_path / "a.mechanicscanvas", window.problem)


# ----- Every drawing --------------------------------------------------------------------------


def draws(text: str) -> bool:
    renderer = QSvgRenderer()
    svg.load(renderer, text)
    return renderer.isValid()


def test_every_kind_of_problem_can_be_drawn_with_qt(qapp) -> None:
    texts = json.loads((DATA / "notations.json").read_text("utf-8")).values()
    for text in [*texts, *(example.text for example in EXAMPLES)]:
        solution = solve(parse(text))
        frame = Picture(solution).frame()
        assert draws(frame.svg), text
        assert len(frame.outlines) == len(solution.bodies), text
        for body in solution.bodies:
            assert draws(free_body(body, letters=solution.in_letters)), text


def test_every_random_problem_can_be_drawn(qapp) -> None:
    rng = random.Random(17)
    drawn = 0
    while drawn < 60:
        problem = random_problem(rng)
        try:
            picture = Picture(solve(problem))
        except ProblemError:
            continue
        drawn += 1
        for n in range(4):
            frame = picture.frame(picture.duration * n / 3)
            assert draws(frame.svg), write(problem)
        boxes = [
            QPolygonF([QPointF(x, y) for x, y in outline]).boundingRect()
            for outline in picture.frame().outlines
        ]
        middles = [
            QRectF(b.center() - QPointF(15, 15), b.center() + QPointF(15, 15)) for b in boxes
        ]
        for n, one in enumerate(middles):
            assert not any(one.intersects(two) for two in middles[n + 1 :]), write(problem)
        assert frame.view.w < 4000 and frame.view.h < 4000, write(problem)


def test_the_self_test_of_a_packaged_app(qtbot, capsys) -> None:
    assert self_test() == 0
    assert "Self-test passed" in capsys.readouterr().out


def test_the_hint_does_not_cover_the_window_while_someone_types(window: MainWindow, qtbot) -> None:
    edit = window.bar.edit
    edit.setPlainText("5 kg on slope")
    edit.setFocus()
    qtbot.waitUntil(edit.hasFocus)
    place = QPoint(10, 10)
    QToolTip.hideText()
    QApplication.sendEvent(edit, QHelpEvent(QEvent.Type.ToolTip, place, edit.mapToGlobal(place)))
    assert not QToolTip.isVisible()


def test_friction_typed_after_the_hanging_block_is_explained(window: MainWindow) -> None:
    window.bar.edit.setPlainText("5 kg on slope 30°, — rope over pulley — 3 kg hanging, mu is 0.3")
    window.bar.solve_button.click()
    assert "was put on A" in window.bar.notes.text()
    assert window.bar.text() == "5 kg on slope 30°, μ = 0.3 — rope over pulley — 3 kg hanging"
