# Design

## Aim

The hard part of a force problem is the free-body diagram: whether a force is missing, and which way friction points. A calculator does not help there. MechanicsCanvas should make that part visible, and decide *whether* and *which way* things move before using F = ma.

It is deliberately not a physics engine. It covers blocks, floors, slopes, ropes, pulleys, friction, springs and applied forces, and says plainly when a problem is outside that.

## Approaches considered

| Approach | Why, or why not |
|---|---|
| A row of blocks joined by ropes, each moving along one line | Chosen. It covers the usual homework problems, and every answer is exact and can be explained |
| A general 2D physics engine | Free shapes, but approximate numbers and no steps to show |
| One formula per kind of problem | Short to write, but every new combination needs a new formula, and the test for rest is easily forgotten |

The app uses Python and PySide6, like CircuitCanvas, so the look, playback, autosave and packaging are shared.

## Method

Block *i* moves along one line, with forwards positive:

    m a = drive + friction + tension after − tension before

*Drive* is every force along the line except friction and the links. The solver (`solver/chain.py`) works in this order:

1. **Can everything stay at rest?** The possible tension of each rope is passed along the row as a range, once from each end, using |friction| ≤ μs·N and tension ≥ 0. If the ranges meet, everything rests, and what is left is the exact range of each tension and friction force.
2. **If not, what moves?** It tries tight ropes first, then every choice of slack ropes. In each group of blocks joined by tight ropes, friction opposes the net drive (or the motion, if it is already moving). A choice counts only if no rope pushes, no slack rope is being stretched, and every direction agrees with its acceleration.
3. If static friction is larger than sliding friction, a rope can jerk loose a block that friction could have held alone. This is tried last.

A spring of known stretch is part of the drive. A spring of unknown stretch acts as a rigid link, whose force gives the stretch.

**Motion** (`solver/motion.py`) is a list of stages with exact formulas: constant acceleration, or a swing on a spring. A stage ends when a block stops or a rope goes slack, and the solver decides again. If a slack rope pulls tight, the motion ends there, because that jerk is a collision.

**Checking** (`solver/forces.py`): the arrows that are drawn are summed in x and y for every block and compared with m·a. This does not rely on the solver.

## Code

```text
domain/   problem.py  the problem and its rules     edit.py  changing it one piece at a time
solver/   chain.py    rest or motion                forces.py  arrows and the check
          motion.py   stages over time
study/    notation.py problem ↔ text                worked.py  the steps
          goal.py     working backwards             files.py   saving
ui/       layout.py   where things go               picture.py, free_body.py  drawing
          main_window.py and the panels around it
```

Everything outside `ui/` works without Qt. A problem never changes: each edit makes a new one, so undo is a list of problems, and a saved file is just the problem's text.
