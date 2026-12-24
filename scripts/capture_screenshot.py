"""Render the README screenshot off screen, at twice the size so it stays sharp.

python scripts/capture_screenshot.py [problem in the short form] [target.png]
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_SCALE_FACTOR", "2")

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from mechanicscanvas.app import configure_application
from mechanicscanvas.study.notation import EXAMPLE
from mechanicscanvas.ui.main_window import MainWindow


def main() -> int:
    text = sys.argv[1] if len(sys.argv) > 1 else EXAMPLE
    target = Path(sys.argv[2] if len(sys.argv) > 2 else "docs/images/mechanicscanvas-main.png")
    app = QApplication([])
    configure_application(app)
    window = MainWindow()
    window.resize(1500, 940)
    window.show()
    window.bar.edit.setPlainText(text)
    window.bar.solve()
    if window.bar.is_stale:
        raise SystemExit(f"Could not read that: {window.bar.error.text()}")

    def capture() -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        if not window.grab().save(str(target)):
            raise RuntimeError(f"Could not save {target}")
        print(f"Saved {target}")
        # Not quit(): that closes the window, which would ask whether to save the problem.
        app.exit()

    QTimer.singleShot(800, capture)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
