from __future__ import annotations

import random
from pathlib import Path

import pytest
from problems import random_problem
from PySide6.QtCore import QRectF, Qt
from PySide6.QtWidgets import QLineEdit, QMessageBox, QPushButton

from mechanicscanvas.app import configure_application
from mechanicscanvas.domain.problem import ProblemError
from mechanicscanvas.examples import EXAMPLES
from mechanicscanvas.solver.motion import simulate
from mechanicscanvas.study.files import ProblemFileError, load_problem, save_problem
from mechanicscanvas.study.notation import EXAMPLE, parse_problem, write_problem
from mechanicscanvas.ui.main_window import MainWindow
from mechanicscanvas.ui.picture import PictureScene
from mechanicscanvas.ui.session_store import SessionStore


@pytest.fixture
def window(qtbot, qapp):
    configure_application(qapp)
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


def test_opens_with_the_example_solved(window: MainWindow) -> None:
    assert window.bar.edit.text() == EXAMPLE
    assert window.headline.text() == "Everything stays at rest"
    assert not window.time_bar.isEnabled()
    assert not window.has_unsaved_changes


def test_typing_a_problem_draws_and_solves_it(qtbot, window: MainWindow) -> None:
    type_in(qtbot, window, "4 kg on floor -- rope over pulley -- 1 kg hanging")
    assert window.headline.text() == "A to the right and B downwards, a = 1.96 m/s²"
    assert len(window.scene.blocks) == 2
    assert "T = 7.84 N" in window.steps.steps.toPlainText()
    assert window.time_bar.isEnabled()
    window.undo()
    assert window.bar.edit.text() == EXAMPLE
    window.redo()
    assert window.problem.blocks[0].mass == 4


def test_a_typing_mistake_is_explained_and_changes_nothing(qtbot, window: MainWindow) -> None:
    before = window.problem
    type_in(qtbot, window, "4 kg on slope")
    assert "angle" in window.bar.error.text()
    assert window.problem == before


def test_a_problem_without_an_answer_says_why(qtbot, window: MainWindow) -> None:
    type_in(qtbot, window, "1 kg on floor, F = 50 N up")
    assert window.view.banner.isVisible()
    assert "lifts" in window.view.banner_label.text()
    assert window.solution is None
    window.copy_solution()
    window.find_value()
    window.undo()
    assert not window.view.banner.isVisible()


def test_every_example_opens(window: MainWindow) -> None:
    for example in EXAMPLES:
        window.open_example(example)
        assert window.solution is not None, example.title
        assert not window.has_unsaved_changes


def test_building_with_the_palette(qtbot, window: MainWindow) -> None:
    window.new_problem()
    qtbot.mouseClick(window.palette_rail.buttons["hanging"], Qt.MouseButton.LeftButton)
    assert "rope over pulley — 2 kg hanging" in window.bar.edit.text()
    window.scene.select(0)
    qtbot.mouseClick(window.palette_rail.buttons["friction"], Qt.MouseButton.LeftButton)
    assert window.problem.blocks[0].static == 0.2
    qtbot.mouseClick(window.palette_rail.buttons["force"], Qt.MouseButton.LeftButton)
    assert len(window.problem.blocks[0].forces) == 2
    qtbot.mouseClick(window.palette_rail.buttons["spring"], Qt.MouseButton.LeftButton)
    assert window.problem.start is not None and window.problem.start.is_spring
    qtbot.mouseClick(window.palette_rail.buttons["spring"], Qt.MouseButton.LeftButton)
    assert window.problem.tie is None
    window.scene.select(1)
    window.remove_action.trigger()
    assert len(window.problem.blocks) == 1
    window.remove_block(0)
    assert "at least one block" in window.view.banner_label.text()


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
    window._block_activated(0)
    set_field(qtbot, window, "mass", "2500 g")
    assert window.problem.blocks[0].mass == 2.5
    assert window.scene.selected == 0
    set_field(qtbot, window, "angle", "45")
    assert window.problem.blocks[0].angle == 45
    set_field(qtbot, window, "static", "0.4")
    assert (window.problem.blocks[0].static, window.problem.blocks[0].kinetic) == (0.4, 0.4)
    set_field(qtbot, window, "kinetic", "0.3")
    assert (window.problem.blocks[0].static, window.problem.blocks[0].kinetic) == (0.4, 0.3)
    set_field(qtbot, window, "kinetic", "0.9")
    assert "μk cannot be more" in window.details._message.text()
    assert field(window, "kinetic").text() == "0.3"
    set_field(qtbot, window, "speed", "3")
    assert window.problem.blocks[0].speed == 3


def test_changing_a_force_and_the_spring(qtbot, window: MainWindow) -> None:
    type_in(qtbot, window, "wall -- spring 200 N/m, stretched 10 cm -- 2 kg on floor, F = 5 N")
    window.scene.select(0)
    window.side_tabs.setCurrentWidget(window.details)
    set_field(qtbot, window, "force0", "8")
    set_field(qtbot, window, "tilt0", "-20")
    assert window.problem.blocks[0].forces[0].angle == -20
    set_field(qtbot, window, "stretch", "5")
    assert window.problem.start is not None
    assert window.problem.start.stretch == pytest.approx(0.05)
    set_field(qtbot, window, "stretch", " ")
    assert window.problem.start.stretch is None
    remove = next(b for b in window.details.findChildren(QPushButton) if b.text() == "Remove force")
    remove.click()
    assert window.problem.blocks[0].forces == ()


def test_the_slider_moves_the_blocks(qtbot, window: MainWindow) -> None:
    type_in(qtbot, window, "2 kg on slope 30, mu = 0.2, v = 4 m/s up; after 1 s")
    start = window.scene.blocks[0].pos()
    assert window.time_bar.time_text() == "t = 0 s of 1 s"
    window.time_bar.slider.setValue(300)
    assert window.scene.blocks[0].pos() != start
    assert "speed 0.7013 m/s up the slope" in window.state_label.text()
    window.playback.set_playing(True)
    qtbot.waitUntil(lambda: window.time_bar.index > 310, timeout=3000)
    window.playback.set_playing(False)


def test_a_clicked_step_outlines_its_blocks(window: MainWindow) -> None:
    from PySide6.QtCore import QUrl

    window.steps.steps.anchorClicked.emit(QUrl("step:0"))
    assert all(item.lit for item in window.scene.blocks)


def test_finding_a_value(window: MainWindow) -> None:
    window.find_value()
    dialog = window._goal_dialog
    assert dialog is not None
    dialog.change.setCurrentIndex(dialog.change.findText("The mass of B (now 3 kg)"))
    dialog.show_answer()
    assert "1.634 kg" in dialog.answer.text() and "3.366 kg" in dialog.answer.text()
    dialog.wanted.setCurrentIndex(1)
    dialog.target.setText("1")
    dialog.show_answer()
    assert len(dialog.use_buttons) == 2
    dialog.use_buttons[1].click()
    assert window.problem.blocks[1].mass == pytest.approx(4.31671)
    assert "a = 1 m/s²" in window.headline.text()


def test_saving_opening_and_exporting(tmp_path: Path, window: MainWindow) -> None:
    path = tmp_path / "slope.mechanicscanvas"
    assert window._write_problem(path)
    assert load_problem(path) == window.problem
    window.open_example(EXAMPLES[3])
    assert window.open_document(path)
    assert write_problem(window.problem) == EXAMPLE
    window.write_pdf(tmp_path / "solution.pdf")
    assert (tmp_path / "solution.pdf").read_bytes().startswith(b"%PDF")
    window.copy_solution()


def test_a_broken_file_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "bad.mechanicscanvas"
    for content in ("", "[]", '{"format": "mechanicscanvas", "version": 1, "problem": "x"}'):
        path.write_text(content)
        with pytest.raises(ProblemFileError):
            load_problem(path)
    path.write_text('{"format": "mechanicscanvas", "version": 99, "problem": "5 kg on floor"}')
    with pytest.raises(ProblemFileError, match="newer"):
        load_problem(path)


def test_unsaved_work_is_offered_back(
    tmp_path: Path, qtbot, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = MainWindow(store=SessionStore(tmp_path))
    qtbot.addWidget(first)
    first.change_problem(parse_problem("7 kg on floor"))
    first.autosave_now()
    second = MainWindow(store=SessionStore(tmp_path))
    qtbot.addWidget(second)
    monkeypatch.setattr(MainWindow, "_ask_recover", lambda self, recovery: True)
    assert second.offer_recovery()
    assert second.problem.blocks[0].mass == 7
    assert second.has_unsaved_changes


def test_a_failed_save_keeps_the_old_file(
    tmp_path: Path, window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(QMessageBox, "critical", lambda *args: None)
    assert not window._write_problem(tmp_path / "missing" / "x.mechanicscanvas")
    save_problem(tmp_path / "a.mechanicscanvas", window.problem)


def test_every_random_problem_can_be_drawn(qapp) -> None:
    rng = random.Random(17)
    for _ in range(120):
        problem = random_problem(rng)
        try:
            motion = simulate(problem)
        except ProblemError:
            motion = None
        scene = PictureScene()
        scene.set_problem(problem, motion)
        plan = scene.plan
        assert plan is not None
        boxes = [
            QRectF(
                s.centre[0] - s.width / 3, s.centre[1] - s.height / 3, s.width / 1.5, s.height / 1.5
            )
            for s in plan.blocks
        ]
        for n, one in enumerate(boxes):
            assert not any(one.intersects(two) for two in boxes[n + 1 :]), write_problem(problem)
        bounds = scene.itemsBoundingRect()
        assert bounds.width() < 4000 and bounds.height() < 4000, write_problem(problem)
        if motion is not None:
            for n in range(5):
                scene.show_moment(motion.at(motion.duration * n / 4))
