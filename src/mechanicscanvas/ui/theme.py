"""Shared colours and the application style sheet.

The Windows 95 look of CircuitCanvas and Integral Calculator, so the three apps match.
"""

from __future__ import annotations

from mechanicscanvas.drawing.canvas import FORCE_COLOURS as FORCE_COLOURS

#: The frame of the window: menus, buttons, labels.
FONT = "Courier New"
#: Anything that is read as text: the problem, the working, the answers.
READING_FAMILIES = ("Arial", "Helvetica", "Liberation Sans")
READING_FONT = 'Arial, Helvetica, "Liberation Sans", sans-serif'
#: Names and pixel sizes for View > Text Size.
TEXT_SIZES = (("Small", 12), ("Normal", 14), ("Large", 17), ("Very Large", 21))
READING_SIZE = 14
WINDOW = "#c0c0c0"
SURFACE = "#ffffff"
SURFACE_MUTED = "#e0e0e0"
TEXT = "#000000"
TEXT_SECONDARY = "#202020"
TEXT_MUTED = "#404040"
BORDER = "#808080"
GRID = "#e4e4e4"
ACCENT = "#000080"
ACCENT_DARK = "#000080"
BUTTON = "#c0c0c0"

DANGER = "#a00000"
SUCCESS_BG = "#e4f4e0"
WARNING_TEXT = "#703000"
WARNING_BG = "#ffffe1"
INFO_BG = "#e4e8ff"

MOTION = "#c04000"

# Light falls from the top left: top, right, bottom, left.
_RAISED = "#ffffff #808080 #808080 #ffffff"
_BUTTON = "#ffffff #000000 #000000 #ffffff"
_SUNKEN = "#808080 #ffffff #ffffff #808080"

STYLESHEET = f"""
QWidget {{ font-family: "{FONT}"; font-size: 13px; }}
QMainWindow, QDialog, QMenuBar, QStatusBar, #rail {{
    background: {WINDOW}; color: {TEXT};
}}
QLabel {{ background: transparent; }}
QLabel#sectionTitle {{ font-weight: bold; }}
QLabel#veilText {{
    background: {WARNING_BG}; color: {TEXT}; border: 1px solid {TEXT}; padding: 8px 14px;
    font-weight: bold;
}}
QLabel#hint {{ color: {TEXT_MUTED}; font-size: 12px; }}
QLabel#errorText {{ color: {DANGER}; font-weight: bold; }}
QToolTip {{
    background: {WARNING_BG}; color: {TEXT}; border: 1px solid {TEXT}; font-size: 12px;
}}

QMenuBar::item {{ background: transparent; padding: 3px 9px; }}
QMenu {{
    background: {WINDOW}; color: {TEXT}; border: 2px solid; border-color: {_BUTTON};
    padding: 2px;
}}
QMenu::item {{ padding: 4px 24px 4px 22px; }}
QMenu::item:selected, QMenuBar::item:selected {{ background: {ACCENT}; color: white; }}
QMenu::item:disabled {{ color: {BORDER}; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 3px 2px; }}

QToolBar#mainToolbar {{
    background: {WINDOW}; border: 0; border-top: 1px solid white;
    border-bottom: 1px solid {BORDER}; padding: 3px 4px; spacing: 2px;
}}
QToolBar::separator {{ width: 1px; background: {BORDER}; margin: 3px 4px; }}

QPushButton, QToolButton {{
    background: {BUTTON}; color: {TEXT}; border: 2px solid; border-color: {_BUTTON};
    border-radius: 0; padding: 4px 10px;
}}
QToolBar QToolButton {{ border-color: {_RAISED}; padding: 3px 6px; }}
QToolButton#segment {{ padding: 3px 7px; }}
QToolButton#exampleCard {{ background: {SURFACE}; padding: 3px; font-size: 12px; }}
QToolButton#exampleCard:checked {{ border-color: {ACCENT}; font-weight: bold; }}
QScrollArea#numbers, QScrollArea#numbers > QWidget > QWidget {{ background: transparent; }}
QToolButton#paletteButton {{ padding: 1px; font-size: 12px; }}
QToolBar QToolButton#playButton {{ font-weight: bold; padding: 3px 7px; }}
QToolButton#doneButton {{ padding: 2px 6px; }}
QFrame#canvasControls QToolButton {{ padding: 2px; }}
QPushButton#primaryButton {{ font-weight: bold; color: {ACCENT}; }}
QPushButton:hover, QToolButton:hover {{ color: {ACCENT}; border-color: {_BUTTON}; }}
QPushButton:pressed, QPushButton:checked, QToolButton:pressed, QToolButton:checked {{
    background: {SURFACE_MUTED}; border-color: {_SUNKEN};
}}
QToolButton#segment:checked {{ font-weight: bold; color: {ACCENT}; }}
QPushButton:disabled, QToolButton:disabled, QToolBar QToolButton:disabled {{
    color: {BORDER}; border-color: {_RAISED};
}}
QPushButton:focus {{ outline: 1px dotted {TEXT}; outline-offset: -4px; }}

QLineEdit, QComboBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit {{
    background: {SURFACE}; color: {TEXT}; border: 2px solid; border-color: {_SUNKEN};
    border-radius: 0; padding: 2px 4px;
    selection-background-color: {ACCENT}; selection-color: white;
}}
QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus {{
    border-color: {ACCENT};
}}
QLineEdit:disabled {{ background: {WINDOW}; color: {BORDER}; }}
QTreeWidget, QTableView, QComboBox QAbstractItemView {{
    background: {SURFACE}; color: {TEXT}; selection-background-color: {ACCENT};
    selection-color: white; border: 2px solid; border-color: {_SUNKEN};
}}
QTreeWidget::item {{ padding: 2px 0; }}
QTableView {{ gridline-color: {WINDOW}; alternate-background-color: #f4f4f4; }}
QHeaderView::section {{
    background: {WINDOW}; color: {TEXT}; border: 1px solid; border-color: {_RAISED};
    padding: 3px;
}}
QTabWidget::pane {{ border: 2px solid; border-color: {_RAISED}; background: {WINDOW}; }}
QTabBar::tab {{
    background: {WINDOW}; color: {TEXT}; border: 2px solid; border-color: {_RAISED};
    border-bottom: 0; padding: 4px 9px;
}}
QTabBar::tab:selected {{ color: {ACCENT}; font-weight: bold; }}
QTabBar::tab:hover:!selected {{ background: {SURFACE_MUTED}; }}

QSlider::groove:horizontal {{
    height: 3px; background: {SURFACE}; border: 1px solid; border-color: {_SUNKEN};
}}
QSlider::sub-page:horizontal {{ background: {ACCENT}; }}
QSlider::sub-page:horizontal:disabled {{ background: {BORDER}; }}
QSlider::handle:horizontal {{
    width: 10px; margin: -7px 0; background: {WINDOW};
    border: 2px solid; border-color: {_BUTTON};
}}
QSplitter::handle {{ background: {WINDOW}; }}
QFrame#canvasControls {{ background: {WINDOW}; border: 1px solid; border-color: {_RAISED}; }}
QScrollBar:vertical {{ background: {SURFACE_MUTED}; width: 15px; margin: 0; }}
QScrollBar:horizontal {{ background: {SURFACE_MUTED}; height: 15px; margin: 0; }}
QScrollBar::handle {{ background: {WINDOW}; border: 2px solid; border-color: {_BUTTON}; }}
QScrollBar::handle:vertical {{ min-height: 24px; }}
QScrollBar::handle:horizontal {{ min-width: 24px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QStatusBar::item {{ border: 0; }}
QStatusBar QLabel {{ border: 1px solid; border-color: {_SUNKEN}; padding: 1px 6px; }}
#rail {{ border-right: 1px solid {BORDER}; }}
QGraphicsView#pictureView, QGraphicsView#plots, QLabel#plotPlaceholder, QFrame#textPane {{
    background: {SURFACE}; border: 2px solid; border-color: {_SUNKEN};
}}
QLabel#paneTitle {{
    background: {ACCENT}; color: white; font-weight: bold; padding: 3px 7px; border: 0;
}}
QTextBrowser#paneText {{ border: 0; padding: 0; }}
QTextBrowser#answerText {{ border: 0; padding: 0; background: transparent; }}
QFrame#answerBox {{
    background: {SUCCESS_BG}; border: 2px solid; border-color: {_SUNKEN};
}}
QFrame#answerBox[kind="hidden"] {{ background: {INFO_BG}; }}
QFrame#answerBox[kind="problem"] {{ background: {WARNING_BG}; }}
QFrame#card {{
    background: {SURFACE}; border: 2px solid; border-color: {_SUNKEN};
}}
QFrame#statusCard {{ border: 2px solid; border-color: {_SUNKEN}; }}
QFrame#statusCard[kind="ok"] {{ background: {SUCCESS_BG}; }}
QFrame#statusCard[kind="problem"] {{ background: {WARNING_BG}; }}
QFrame#statusCard[kind="info"] {{ background: {INFO_BG}; }}
QFrame#banner[kind="problem"] {{ background: {WARNING_BG}; border: 1px solid {TEXT}; }}
QFrame#banner[kind="info"] {{ background: {INFO_BG}; border: 1px solid {TEXT}; }}
"""


def reading_style(size: int) -> str:
    """The style sheet for text that is read, at the size chosen in the View menu."""
    names = (
        "QPlainTextEdit#problemEdit, QTextBrowser#paneText, QTextBrowser#answerText, "
        "QLabel#reading, QLabel#errorText, QLineEdit#answerEdit"
    )
    return f"{names} {{ font-family: {READING_FONT}; font-size: {size}px; }}"
