<img src="assets/icon/MechanicsCanvas.png" alt="" width="96" align="right">

# MechanicsCanvas

**Type or build a force problem and get its free-body diagrams and the answer with its working.** Write `5 kg on slope 30°, μ = 0.2 -- rope over pulley -- 3 kg hanging`. MechanicsCanvas draws it with every force, decides whether anything moves and which way, and shows the steps as you would write them on paper.

![MechanicsCanvas with a block on a slope joined over a pulley to a hanging block, all forces drawn, the solution steps, a table of answers and a free-body diagram for each block](docs/images/mechanicscanvas-main.png)

## Why the order of the steps matters

Take the problem above. Putting the full friction straight into F = ma gives a = −0.4484 m/s², a number that means nothing: friction never starts a motion. MechanicsCanvas works in this order instead:

1. Suppose nothing moves. The rope pulls with 29.4 N and the slope takes 24.5 N of it, so friction has to supply 4.9 N, down the slope.
2. The most friction there can be is μN = 8.487 N.
3. 4.9 N < 8.487 N, so everything stays at rest.

Only if friction is too weak does it go on to F = ma, with friction pointing against the motion it has just found.

## Install and run

MechanicsCanvas needs Python 3.12 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
mechanicscanvas
```

On Windows, activate the environment with `.venv\Scripts\activate`.

To build an app that needs no Python:

```bash
pyinstaller --noconfirm mechanicscanvas.spec
```

This makes `dist/MechanicsCanvas.app` on macOS and `dist/MechanicsCanvas/MechanicsCanvas.exe` on Windows.

## Type a problem

List what is in the row from left to right, with dashes in between: a long dash, `--`, or a minus sign with spaces around it. Commas separate what you say about one thing.

| You type | It means |
|---|---|
| `5 kg on floor` · `5 kg on slope 30°` · `5 kg hanging` | A block and where it is |
| `-- rope --` · `-- rope over pulley --` | What joins two blocks |
| `wall -- rope --` · `ceiling -- rope --` | The end of the row is tied up |
| `wall -- spring k = 200 N/m, stretched 10 cm --` | A spring at the end; leave the length out to find it |
| `μ = 0.2` · `μs = 0.3, μk = 0.2` | Friction (`mu` works too) |
| `F = 20 N right at 30°` · `F = 20 N horizontal` | An applied force |
| `v = 3 m/s up` | It is already moving |
| `; after 3 s` · `; after 2 m` | Also give the speed and distance at that moment |
| `; g = 10` | Use another g; 9.8 m/s² is the default |

You can also build a problem with the buttons on the left and change any block by clicking it. The text always follows.

## What it does

- **Free-body diagrams** for every block, to one scale, with the weight split along and across a slope
- **Worked steps**: normal forces, the test for rest, F = ma, tensions, and a check. Click a step to outline its blocks
- **Motion**: play it or drag the slider. A block sent up a slope slows down, stops, and either stays or slides back; a block on a spring swings until friction holds it
- **Ropes that go slack** when they would have to push, with each side then solved separately
- **Honest ranges**: when several blocks can grip, Newton's laws do not fix the tension, and the answer says so
- **Find value**: which mass, slope, friction or force keeps everything still, or gives the acceleration or tension you want
- **Graphs** of distance and speed, **PDF** export with the diagrams and steps, PNG export, and copying as text
- Undo and redo, recent files, and an autosave that offers unsaved work back after a crash
- The Windows 95 look of [CircuitCanvas](https://github.com/lpts1011/CircuitCanvas) and [Integral Calculator](https://github.com/lpts1011/Integral-Calculator)

## What it does not do

Ropes and pulleys have no mass, pulleys have no friction, and there is no air resistance. Blocks slide but do not turn or tip. There are no collisions, movable pulleys, blocks stacked on one another, or springs between two blocks. A problem can have up to six blocks and two pulleys, and one end may be tied to a wall.

## How answers are checked

- Before an answer is shown, the arrows of every free-body diagram are added up and compared with m·a. If they disagree, no answer appears.
- The tests solve hundreds of random problems a second way, by improving friction and rope forces one at a time until nothing changes, and compare the accelerations.
- Positions and speeds are compared with a plain step-by-step calculation.

[docs/design.md](docs/design.md) explains the method and how the code is arranged.

## For developers

```bash
ruff format --check .
ruff check .
mypy src
QT_QPA_PLATFORM=offscreen python -m pytest -q
```

`scripts/make_icon.py` draws the icon and `scripts/capture_screenshot.py` the picture above.

## Licence

Released under the [MIT License](LICENSE).
