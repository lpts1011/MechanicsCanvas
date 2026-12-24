<img src="assets/icon/MechanicsCanvas.png" alt="" width="96" align="right">

# MechanicsCanvas

**[Open MechanicsCanvas](https://lpts1011.github.io/MechanicsCanvas/)** · [Worked examples](https://lpts1011.github.io/MechanicsCanvas/problems/)

**Stuck on a force problem? Paste the question.** MechanicsCanvas draws every force, shows the working one step at a time, or lets you draw the forces yourself and tells you which arrow is wrong and why.

It runs in your browser, on a phone as well as a laptop. There is nothing to install, it works offline after the first visit, and nothing you type is sent anywhere.

![A homework question about a block on a slope joined over a pulley to a hanging mass, the numbers the app understood, the answers, a picture with every force, and the first steps of the working](docs/images/web-solution.png)

## Three ways to use it

- **Solve it.** Paste the question from your homework. The page underlines what it understood, tells you what it assumed, and gives the answer with its working. Change any number and it solves again.
- **Let me try first.** Draw the forces on an empty block. Each arrow is marked with a reason: *"The normal force is at right angles to the slope, away from it. On a slope that is not straight up."* Then decide whether anything moves, and work through the steps with a hint for each. If your number is wrong, it looks for the usual mistake behind it.
- **Another one like this.** Practise with new numbers until it sticks.

![A student's own diagram of a block on a slope, with each arrow marked and the wrong ones explained](docs/images/web-try.png)

Teachers can copy a link that opens a problem of their own with the solution hidden.

## What it can solve

| | |
|---|---|
| Blocks on floors, slopes and against walls | with friction, pulls at any angle, resistances and brakes |
| Connected blocks | ropes, fixed and movable pulleys, tow-bars, blocks that touch |
| One block on another | do they move together, or does the upper one slip? |
| Lifts and lorries | scale readings, journeys in stages, the greatest acceleration or shortest stopping distance without slipping |
| Forces at a point | ropes at angles, balanced forces, resultants, forces given with **i** and **j** |
| Springs | stretch, stiffness, period, and swings with friction |
| Motion | speeds, distances and times, before or after the forces |
| Unknown values | find a mass, an angle, a coefficient, a force or a stiffness, or the range that keeps everything still |
| Letters | "in terms of *m*, *g* and *θ*" gives a formula |

**What it does not do:** collisions, circular motion, moments and toppling, projectiles, energy methods, three stacked blocks, springs between two blocks, ropes or pulleys with mass. It says so instead of guessing.

## Why the order of the steps matters

A 5 kg block lies on a 30° slope with μ = 0.2, tied over a pulley to a hanging 3 kg block. Put the full friction straight into *F = ma* and you get a = −0.4484 m/s². That number means nothing: friction never starts a motion.

MechanicsCanvas first supposes that nothing moves. Friction would have to supply 4.9 N, down the slope. It can supply up to 8.487 N. So everything stays at rest. Only when friction is too weak does it go on to *F = ma*, with friction pointing against the motion it has just found.

## Questions it cannot read

Questions are read by rules, not by a language model. That keeps everything on your device and makes the reading checkable, but it cannot follow every wording. The last test before this version used 60 new questions, written by someone who had not seen the program:

- 40 of the 52 it should be able to solve were read and solved correctly at the first try (77%).
- 10 were not understood, and it said so.
- 2 were answered wrongly or only in part, both with a note that pointed to the problem.
- The 8 on topics it does not cover were all refused.

A wrong reading can still happen without a note. So the app always says the problem again in its own words: compare that with your question first.

When it cannot read a question it says what is missing and offers the nearest set-up to correct. If you use an AI chat, a button copies your question with instructions to translate it (not solve it) into the short form below. You can also write the problem in a short exact form:

```text
5 kg on slope 30°, μ = 0.2 — rope over pulley — 3 kg hanging
```

List what is in the row from left to right, with dashes in between (`--` works too).

| You type | It means |
|---|---|
| `5 kg on floor` · `on slope 30°` · `hanging` · `on wall` | A block and where it is |
| `rope` · `rope over pulley` · `rod` · `touching` | What joins two blocks |
| `wall -- spring k = 200 N/m, stretched 10 cm --` | A spring or a rope at an end |
| `μ = 0.2` · `μs = 0.3, μk = 0.2` | Friction (`mu` works too) |
| `F = 20 N right at 30° above` · `resistance = 40 N` | Forces |
| `a = 2 m/s² up` · `constant speed right` · `about to slip down` | What is known about the motion |
| `v = 3 m/s up` · `goes right with u = 0 m/s v = 20 m/s t = 8 s` | Speeds, distances and times |
| `?` for one value · `m`, `2m`, `θ` for letters | What is to be found, or left as a letter |
| `; g = 10` · `; after 3 s` · `; find a T` | About the whole problem |

## How answers are checked

- Before an answer is shown, the arrows on every body are added up again and compared with *m·a*. If they disagree, no answer appears.
- The tests solve hundreds of random problems a second way, by improving friction and link forces one at a time until nothing changes, and compare the accelerations.
- Values found backwards are put back in, and formulas are compared with numbers.

[docs/design.md](docs/design.md) explains the method and how the code is arranged.

## Desktop app

There is also a desktop app with the same engine, for those who prefer a window of their own: build problems with buttons, save them as files, export PDFs. It has the Windows 95 look of [CircuitCanvas](https://github.com/lpts1011/CircuitCanvas) and [Integral Calculator](https://github.com/lpts1011/Integral-Calculator).

![The desktop app with a problem, its picture, the working and the free-body diagrams](docs/images/mechanicscanvas-main.png)

Downloads for Macs with Apple silicon are on the [releases page](https://github.com/lpts1011/MechanicsCanvas/releases). The app is not notarised by Apple, so macOS stops it the first time: allow it under System Settings → Privacy & Security. On Windows, use the web page for now. To run it from the source, see below.

## For developers

Python 3.12 or newer. The engine uses only the standard library; the desktop app adds PySide6.

```bash
git clone https://github.com/lpts1011/MechanicsCanvas.git
cd MechanicsCanvas
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
mechanicscanvas
```

Checks (`python run_mechanicscanvas.py --self-test` also solves and draws every example):

```bash
ruff format --check .
ruff check .
mypy src
QT_QPA_PLATFORM=offscreen python -m pytest -q
```

The web page (the first build fetches Pyodide and checks it against `web/pyodide.lock.json`):

```bash
python web/build.py --out web/dist
python web/tests/serve.py --port 8791
```

Then open http://127.0.0.1:8791/MechanicsCanvas/. The browser tests, in `web/tests`:

```bash
npm ci
npx playwright install chromium
npx playwright test
```

The page is published by `.github/workflows/pages.yml` when `main` changes. Before the first time, set Settings → Pages → Source to "GitHub Actions" in the repository.

## Licence

Released under the [MIT License](LICENSE).
