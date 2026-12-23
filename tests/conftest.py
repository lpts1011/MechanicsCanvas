import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def _discard_unsaved_changes_without_asking(monkeypatch: pytest.MonkeyPatch) -> None:
    """Closing a window with changes would otherwise open a modal prompt and hang."""
    from PySide6.QtWidgets import QMessageBox

    from mechanicscanvas.ui.main_window import MainWindow

    monkeypatch.setattr(
        MainWindow, "_ask_save_changes", lambda self: QMessageBox.StandardButton.Discard
    )
