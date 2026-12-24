# Design

## Aim

A student who meets a force problem should think of this app because it is the quickest way to get unstuck and to learn from it. Four things follow:

1. **It is there.** One link, no installation, on a phone as well as a laptop.
2. **It starts from a picture.** The student picks the set-up that looks like the question and types its numbers. Nothing can be misread, and little English is needed.
3. **It covers what is set.** A tool that fails on the second homework question is not opened for the third.
4. **It checks the student's own work.** An answer alone is easy to get elsewhere. Marking a free-body diagram force by force is not.

It stays exact and explainable. It is not a physics engine, does not guess, and says so when a question is outside what it knows.

## How a question becomes an answer

```text
a set-up from examples.py, its numbers in boxes ──┐
                                                  ├─► a case ──► a solution ──► picture, steps, answers
the short form, typed or from a link ─────────────┘
```

The short form, one line of text (`study/notation.py`), is the hinge. It is what links, saved files, tests and all interfaces share.

**Boxes.** `api.fields` gives every number of a problem a box: from the blocks for a row, and from the text for the other situations (`study/boxes.py`). So a new set-up needs no form of its own.

**Set-ups** are plain lines in `examples.py`. A test fills in every box of every one of them. When a usual kind of question is missing, add a line there.

**Questions in words are not read.** Version 1.0 was first built with a rule-based reader. After much work it still read only 77 % of new questions at the first try, and it was two fifths of the code, so it was taken out. For a question in words the page can copy a request for any AI chat to translate it into the short form. The app sends nothing itself, and what comes back is solved and checked like anything typed.

**Cases** are either blocks in a row (`domain/problem.py`) or one of five special situations (`domain/special.py`): a lift, a box carried by friction, stacked blocks, forces at a point, a movable pulley.

## Method for a row of blocks

Block *i* moves along one line, with forwards positive:

    m a = drive + friction + tension after − tension before

*Drive* is every force along the line except friction and the links. `solver/chain.py` works in this order:

1. **Can everything stay at rest?** The possible force in each link is passed along the row as a range, once from each end, using |friction| ≤ μs·N, ropes that only pull, and contacts that only push. If the ranges meet, everything rests, and what is left is the exact range of each force.
2. **If not, what moves?** It tries links that hold first, then every choice of links that let go. In each group that keeps together, friction opposes the net drive (or the motion, if it is already moving). A choice counts only if no rope pushes, no contact pulls, nothing overlaps or stretches, and every direction agrees with its acceleration.
3. If static friction is larger than sliding friction, a rope can jerk loose a block that friction could have held alone. This is tried last.

**Motion** (`solver/motion.py`) is a list of stages with exact formulas: constant acceleration, or a swing on a spring. A stage ends when a block stops or lands, or a link lets go, and the solver decides again. Jerks and collisions are not worked out; the motion ends there and says why.

**Unknown values** (`study/settle.py`): "constant speed", "accelerates at 2 m/s²", "about to slip" or speeds and distances give one equation along the motion. `study/algebra.py` isolates the unknown, so the working shows a formula first and then the numbers. "Stays at rest" is solved twice, once for each way of slipping, which gives a range. Everything that depends on the unknown is then a range too (`study/spread.py`); the picture is drawn for one value inside it and says so.

**Letters** are numbers that remember their name. A sample value decides which way things move; the formula is then written for that case, with its condition.

## Checks before an answer is shown

- The arrows that are drawn are added up in x and y for every body and compared with m·a. This does not rely on the solver.
- A formula is compared with the numerical solver.
- An unknown value is put back in, and the motion must come out as described.

If any of these fails, no answer is shown.

## Learning tools

- `study/marking.py` compares a student's arrows with the true ones and explains each difference from this very problem. For a wrong number it solves the problem again with each usual mistake in it (friction taken as μN at rest, sine and cosine swapped, tension equal to the weight…) and names the mistake only if it gives the number that was typed, to the figures typed.
- `study/practice.py` makes a similar problem with new numbers, sometimes one that moves and sometimes one that does not.
- `study/describe.py` writes any case as a question in words.

## Code

```text
domain/    what a problem is, and changing it one piece at a time
solver/    rest or motion, forces, stages over time
study/     reading, writing, solving step by step, marking, practice
drawing/   pictures and free-body diagrams as SVG, for every interface
api.py     all of the above as plain dictionaries, for the web page
ui/        the desktop app (PySide6)
web/       the web app: the same Python runs in the browser with Pyodide
```

Everything except `ui/` and `app.py` uses only the standard library. A case never changes: each edit makes a new one.

## Approaches considered

| Choice | Why |
|---|---|
| Python in the browser (Pyodide) instead of a second engine in JavaScript | One engine, one set of tests. The cost is a first download of a few megabytes, kept for later visits |
| Picking a picture and filling in numbers instead of reading the question | Always right about what is meant, works in any language, and small. The cost: the student has to find the set-up, and rare ones have to be written in the short form |
| Special situations with their own few numbers instead of one general solver | Each has the working a teacher would write; a general solver would only give numbers |
