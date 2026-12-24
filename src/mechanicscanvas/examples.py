"""Ready-made problems: the picture cards on the start screen and the Examples menu."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Example:
    title: str
    text: str
    description: str
    group: str


_SLOPE, _ROPE, _CLOSE, _HOLD, _MOVE = (
    "Floor and slope",
    "Ropes and pulleys",
    "Blocks side by side or stacked",
    "Lifts, walls and ropes at angles",
    "Springs and motion",
)

EXAMPLES = (
    Example(
        "Block on a slope",
        "5 kg on slope 30°, μ = 0.2",
        "Does it slide, and how fast does it speed up?",
        _SLOPE,
    ),
    Example(
        "Pull at an angle",
        "10 kg on floor, μs = 0.3, μk = 0.2, F = 50 N right at 30° above; after 5 m",
        "Pulling upwards makes the normal force, and so the friction, smaller.",
        _SLOPE,
    ),
    Example(
        "Constant speed: find μ",
        "25 kg on floor, μ = ?, F = 90 N right, constant speed right",
        "At constant speed the forces balance.",
        _SLOPE,
    ),
    Example(
        "Braking car",
        "1200 kg on floor, braking = ? N, goes right with u = 24 m/s v = 0 m/s s = 60 m",
        "Speeds and a distance give the acceleration, and that gives the force.",
        _SLOPE,
    ),
    Example(
        "Slope, pulley and friction",
        "5 kg on slope 30°, μ = 0.2 — rope over pulley — 3 kg hanging",
        "Does it move at all? Going straight to F = ma gives a wrong answer.",
        _ROPE,
    ),
    Example(
        "Two hanging blocks",
        "3 kg hanging — rope over pulley — 5 kg hanging",
        "Atwood's machine.",
        _ROPE,
    ),
    Example(
        "Table and hanging block",
        "4 kg on floor, μ = 0.25 — rope over pulley — 2 kg hanging",
        "One block pulls the other across a table.",
        _ROPE,
    ),
    Example(
        "Which masses keep it still?",
        "6 kg on slope 25°, μ = 0.3 — rope over pulley — ? kg hanging, at rest",
        "Friction can point either way, so there is a least and a greatest mass.",
        _ROPE,
    ),
    Example(
        "In letters",
        "m₁ hanging — rope over pulley — m₂ hanging",
        "The acceleration and the tension as formulas.",
        _ROPE,
    ),
    Example(
        "Movable pulley",
        "6 kg on movable pulley — rope over pulley — 4 kg on floor",
        "The load moves half as far as the block.",
        _ROPE,
    ),
    Example(
        "Blocks that touch",
        "3 kg on floor, F = 24 N right — touching — 5 kg on floor",
        "How hard does one push the other?",
        _CLOSE,
    ),
    Example(
        "Car and trailer",
        "400 kg on floor, resistance = 100 N — rod — 1000 kg on floor, F = 3000 N right, "
        "resistance = 300 N",
        "The tension in the tow-bar.",
        _CLOSE,
    ),
    Example(
        "One block on another",
        "3 kg on top of 5 kg, μs = 0.5 between, μk = 0.4 between, F = 30 N on top",
        "Do they move together, or does the upper one slip?",
        _CLOSE,
    ),
    Example(
        "Person in a lift",
        "70 kg in lift, a = 1.5 m/s² up",
        "What do the scales show?",
        _HOLD,
    ),
    Example(
        "Held by two ropes",
        "15 kg held, rope 37° left, rope 53° right",
        "Resolve across and up to find both tensions.",
        _HOLD,
    ),
    Example(
        "Pressed against a wall",
        "1.5 kg on wall, μ = 0.4, F = ? N into, at rest",
        "The least push that keeps it from sliding down.",
        _HOLD,
    ),
    Example(
        "Box on a lorry",
        "box on lorry, μ = 0.35",
        "The greatest acceleration without slipping.",
        _HOLD,
    ),
    Example(
        "Up a slope and back",
        "2 kg on slope 30°, μ = 0.2, v = 4 m/s up; after 1 s",
        "It slows down, stops, and slides back with a different acceleration.",
        _MOVE,
    ),
    Example(
        "Landing on the ground",
        "2 kg hanging — rope over pulley — 3 kg hanging, 1.2 m above ground; find v height",
        "One block lands; how high does the other one go?",
        _MOVE,
    ),
    Example(
        "Spring and friction",
        "wall — spring k = 200 N/m, stretched 10 cm — 2 kg on floor, μ = 0.1",
        "Each swing is shorter than the last, until friction holds the block.",
        _MOVE,
    ),
    Example(
        "Hanging from a spring",
        "ceiling — spring k = 200 N/m — 3 kg hanging",
        "How far it stretches, and the period if you pull it further.",
        _MOVE,
    ),
)
