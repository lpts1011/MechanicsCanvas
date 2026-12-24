"""Built-in help: quick start guide, keyboard shortcuts, and About."""

from __future__ import annotations

from collections.abc import Iterable
from html import escape

from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTextBrowser, QVBoxLayout, QWidget

from mechanicscanvas import __version__

_STYLE = """
<style>
  body { color: #000000; line-height: 1.45; font-family: Arial, Helvetica, sans-serif; }
  h2 { margin: 4px 0 8px 0; }
  h3 { margin: 16px 0 6px 0; color: #000080; }
  li { margin-bottom: 5px; }
  code { background: #e0e0e0; padding: 1px 4px; font-family: "Courier New"; }
  td { padding: 4px 14px 4px 0; vertical-align: top; }
  .muted { color: #404040; }
</style>
"""

QUICK_START_HTML = (
    _STYLE
    + """
<h2>Solve a problem</h2>
<ol>
  <li><b>Paste your question</b> into the box at the top and press Enter, or write it in the
  short form: <code>5 kg on slope 30°, μ = 0.2 -- rope over pulley -- 3 kg hanging</code>.
  Shift+Enter starts a new line.</li>
  <li><b>Check how it was read.</b> Under the box, <b>Read as</b> shows the question in the short
  form, with anything that had to be assumed. If the question has parts, (a), (b) and so on
  become buttons. If something was misread, click <b>Edit short form</b> and correct it.</li>
  <li><b>Read the steps.</b> Click a step's title to outline its blocks in the picture.</li>
  <li><b>Look at the forces.</b> The <b>Free bodies</b> tab shows each block on its own, with
  the forces drawn to one scale.</li>
</ol>

<h2>Learn from it</h2>
<ul>
  <li><b>Show steps one at a time</b> hides the answers and closes every step. Try the problem
  on paper, and open a step only when you are stuck: each has a hint first.</li>
  <li><b>Your answer</b>: type the value you found and click <b>Check</b>.</li>
  <li><b>Another one like this</b> gives you the same kind of problem with other numbers.</li>
  <li><b>Find value…</b> works backwards: which mass, slope or friction keeps everything still,
  or gives the acceleration or tension you want?</li>
</ul>

<h3>The short form</h3>
<p>Dashes separate the things in the row, from left to right. Commas separate what you say about
one of them. Type a dash as <code>--</code>.</p>
<table>
  <tr><td><code>5 kg on floor</code></td><td>on the floor or a table</td></tr>
  <tr><td><code>5 kg on slope 30°</code></td><td>incline, ramp and plane work too</td></tr>
  <tr><td><code>5 kg hanging</code></td><td>in the air, on a rope or a spring</td></tr>
  <tr><td><code>1.5 kg on wall, μ = 0.4, F = 40 N into</code></td><td>pressed against a
  wall</td></tr>
  <tr><td><code>-- rope --</code></td><td>joins two blocks on the same surface;
  <code>-- rod --</code> and <code>-- touching --</code> too</td></tr>
  <tr><td><code>-- rope over pulley --</code></td><td>joins two blocks round a corner</td></tr>
  <tr><td><code>wall -- rope -- …</code></td><td>ties the end of the row to a wall or
  <code>ceiling</code></td></tr>
  <tr><td><code>wall -- spring k = 200 N/m, stretched 10 cm -- …</code></td><td>or
  <code>compressed 5 cm</code>; leave the length out to find it</td></tr>
  <tr><td><code>μ = 0.2</code></td><td>or <code>μs = 0.3, μk = 0.2</code>; you can write
  <code>mu</code></td></tr>
  <tr><td><code>F = 20 N right at 30° above</code></td><td>left, up, down and
  <code>horizontal</code> (into a slope) too; <code>below</code> presses into the
  surface</td></tr>
  <tr><td><code>resistance = 300 N</code></td><td>always against the motion;
  <code>braking</code> too</td></tr>
  <tr><td><code>v = 3 m/s up</code></td><td>already moving at the start</td></tr>
  <tr><td><code>μ = ?, constant speed right</code></td><td>one value can be <code>?</code>, if
  you say how it moves: also <code>at rest</code>, <code>about to slip down</code> or
  <code>a = 2 m/s² up</code></td></tr>
  <tr><td><code>m on slope θ, μ = μ</code></td><td>letters give a formula</td></tr>
  <tr><td><code>; after 3 s</code></td><td>or <code>; after 2 m</code>: speed and distance at
  that moment</td></tr>
  <tr><td><code>; g = 10</code></td><td>9.8 m/s² unless you say so</td></tr>
</table>

<h3>Problems that are not a row of blocks</h3>
<table>
  <tr><td><code>70 kg in lift, a = 1.5 m/s² up</code></td><td>a lift</td></tr>
  <tr><td><code>15 kg held, rope 37° left, rope 53° right</code></td><td>ropes that meet at a
  point</td></tr>
  <tr><td><code>3 kg on top of 5 kg, μ = 0.4 between, F = 30 N on top</code></td><td>one block on
  another</td></tr>
  <tr><td><code>box on lorry, μ = 0.35</code></td><td>something carried along</td></tr>
  <tr><td><code>6 kg on movable pulley -- rope over pulley -- 4 kg on floor</code></td><td>a
  movable pulley</td></tr>
</table>
<p>Change these in their text: the buttons on the left are for blocks in a row.</p>

<h2>Build a problem by hand</h2>
<ul>
  <li>Click <b>On floor</b>, <b>On slope</b> or <b>Hanging</b> on the left to add a block.
  The rope, and a pulley if it needs one, come with it.</li>
  <li>Click a block in the picture to change its mass, place, friction, speed and forces in
  the <b>Details</b> tab. <b>Delete</b> removes it.</li>
  <li><b>Wall</b> and <b>Spring</b> hold an end of the row; click again to take them
  away. Every change can be undone.</li>
</ul>

<h3>Understanding what you see</h3>
<ul>
  <li><b>Friction</b> only answers what the other forces do, up to its limit μs·N. While a
  block stands still it is as large as it has to be, not μs·N.</li>
  <li><b>A range instead of a number</b>, such as <i>T = 0 to 9.8 N</i>, means that Newton's
  laws allow all of these. It happens when several blocks can grip at the same time.</li>
  <li><b>A dashed rope</b> is slack: it would have to push, which a rope cannot do.</li>
  <li><b>Play</b> and the slider at the top show the motion. The picture has no scale, so
  the furthest distance always fills the space. The numbers are exact.</li>
  <li><b>A pale picture</b> means that you changed the text: press Enter to solve it.</li>
</ul>
<p>Is the text too small? Choose <b>View &gt; Text Size</b>.</p>

<h3>What it does not do</h3>
<p>Ropes and pulleys have no mass and pulleys have no friction. Blocks slide but do not turn or
tip over. There are no collisions and no springs between two blocks. It cannot understand every
question, so always compare <b>Read as</b> with your own.</p>
"""
)

_GESTURES = (
    ("Click a block", "Select it and show its details"),
    ("Double-click a block", "Change its mass"),
    ("Right-click a block", "Friction, force, or remove it"),
    ("Click a step's title", "Outline the blocks it is about"),
    ("Click a graph", "Go to that moment"),
    ("Scroll or drag the picture", "Move around"),
    ("⌘/Ctrl + scroll, or pinch", "Zoom"),
)


def shortcuts_html(actions: Iterable[QAction]) -> str:
    """Build the shortcut table from the live actions so it never goes stale."""
    rows = []
    for action in actions:
        shortcuts = [
            shortcut.toString(QKeySequence.SequenceFormat.NativeText)
            for shortcut in action.shortcuts()
            if not shortcut.isEmpty()
        ]
        if shortcuts:
            rows.append((" or ".join(shortcuts), action.text().replace("&", "").rstrip("…")))
    keyboard = "".join(f"<tr><td><b>{escape(k)}</b></td><td>{escape(v)}</td></tr>" for k, v in rows)
    mouse = "".join(
        f"<tr><td><b>{escape(k)}</b></td><td>{escape(v)}</td></tr>" for k, v in _GESTURES
    )
    return (
        f"{_STYLE}<h2>Keyboard shortcuts</h2><table>{keyboard}</table>"
        f"<h3>Mouse and trackpad</h3><table>{mouse}</table>"
    )


ABOUT_HTML = (
    _STYLE
    + f"""
<h2>MechanicsCanvas {escape(__version__)}</h2>
<p>Paste, type or build a force problem and get its free-body diagrams and the answer with its
working: blocks, slopes, ropes, pulleys, springs, lifts and friction.</p>
<p>Released under the MIT License. A companion to CircuitCanvas and Integral Calculator.</p>
"""
)


class HelpDialog(QDialog):
    """A small non-modal window that shows rich help text."""

    def __init__(self, title: str, html: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(640, 640)
        layout = QVBoxLayout(self)
        self.browser = QTextBrowser()
        self.browser.setObjectName("paneText")
        self.browser.setOpenExternalLinks(True)
        self.browser.setHtml(html)
        layout.addWidget(self.browser)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.close)
        layout.addWidget(buttons)
