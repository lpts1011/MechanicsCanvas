import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def _usual_style():
    """Tests that change how numbers are written put it back."""
    from mechanicscanvas.formatting import STYLE, Style

    yield
    usual = Style()
    for name in ("figures", "normal", "friction", "weight"):
        setattr(STYLE, name, getattr(usual, name))


@pytest.fixture
def discard_changes(monkeypatch: pytest.MonkeyPatch) -> None:
    """Closing a window with changes would otherwise open a modal prompt and hang."""
    from PySide6.QtWidgets import QMessageBox

    from mechanicscanvas.ui.main_window import MainWindow

    monkeypatch.setattr(
        MainWindow, "_ask_save_changes", lambda self: QMessageBox.StandardButton.Discard
    )
