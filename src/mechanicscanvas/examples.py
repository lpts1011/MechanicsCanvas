"""The set-ups to start from: the picture cards on the start page and the Examples menu.

A student picks the one that looks like the question and changes its numbers, so every usual kind
of question should be here.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Example:
    title: str
    text: str
    description: str
    group: str


_FLOOR = "One block on a floor"
_SLOPE = "One block on a slope"
_ROPE = "Over a pulley"
_ROW = "Blocks in a row or stacked"
_HOLD = "Lifts, lorries and walls"
_POINT = "Ropes at angles"
_SPRING = "Springs"

EXAMPLES = (
    Example(
        "Pulled along a rough floor",
        "8 kg on floor, μ = 0.3, F = 40 N right",
        "Is the pull enough to move it?",
        _FLOOR,
    ),
    Example(
        "Pulled at an angle",
        "10 kg on floor, μ = 0.3, F = 50 N right at 30° above",
        "Pulling upwards makes the normal force, and so the friction, smaller.",
        _FLOOR,
    ),
    Example(
        "Pushed downwards at an angle",
        "10 kg on floor, μ = 0.3, F = 60 N right at 30° below",
        "Pushing downwards makes the friction larger.",
        _FLOOR,
    ),
    Example(
        "Speed and distance after a time",
        "5 kg on floor, F = 20 N right; after 3 s; find a v s",
        "A steady pull from rest.",
        _FLOOR,
    ),
    Example(
        "Sliding to a stop",
        "2 kg on floor, μ = 0.25, v = 6 m/s right; find s t",
        "How far does it slide, and for how long?",
        _FLOOR,
    ),
    Example(
        "Constant speed: find μ",
        "25 kg on floor, μ = ?, F = 90 N right, constant speed right",
        "At constant speed the forces balance.",
        _FLOOR,
    ),
    Example(
        "Just starts to move: find μ",
        "20 kg on floor, μ = ?, F = 60 N right, about to slip right",
        "Friction is at its greatest.",
        _FLOOR,
    ),
    Example(
        "Braking car",
        "1200 kg on floor, braking = ? N, goes right with u = 24 m/s v = 0 m/s s = 60 m",
        "Speeds and a distance give the acceleration, and that gives the force.",
        _FLOOR,
    ),
    Example(
        "Car speeding up",
        "1500 kg on floor, F = ? N right, resistance = 600 N, goes right with u = 0 m/s v = 20 m/s t = 8 s",
        "Find the driving force.",
        _FLOOR,
    ),
    Example(
        "Block on a slope",
        "5 kg on slope 30°, μ = 0.2",
        "Does it slide, and how fast does it speed up?",
        _SLOPE,
    ),
    Example(
        "Smooth slope: speed after a distance",
        "3 kg on slope 25°; after 2 m; find a v",
        "Released from rest without friction.",
        _SLOPE,
    ),
    Example(
        "Pulled up a slope",
        "8 kg on slope 25°, μ = 0.2, F = 80 N up",
        "The friction points down the slope.",
        _SLOPE,
    ),
    Example(
        "Up a slope and back",
        "2 kg on slope 30°, μ = 0.2, v = 4 m/s up; after 1 s",
        "It slows down, stops, and slides back with a different acceleration.",
        _SLOPE,
    ),
    Example(
        "Held on a slope",
        "8 kg on slope 40°, μ = 0.3, F = ? N up, at rest",
        "The least and the greatest force that keep it still.",
        _SLOPE,
    ),
    Example(
        "Held by a level push",
        "10 kg on slope 37°, F = ? N horizontal, at rest",
        "The push also presses it onto the slope.",
        _SLOPE,
    ),
    Example(
        "Up a slope at constant speed",
        "10 kg on slope 20°, μ = 0.25, F = ? N up, constant speed up",
        "Which force does it take?",
        _SLOPE,
    ),
    Example(
        "Steepest slope without slipping",
        "5 kg on slope ?°, μ = 0.4, at rest",
        "The mass makes no difference.",
        _SLOPE,
    ),
    Example(
        "Acceleration known: find μ",
        "4 kg on slope 30°, μ = ?, a = 2 m/s² down",
        "Friction from the acceleration.",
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
        "Blocks on two slopes",
        "6 kg on slope 30° — rope over pulley — 5 kg on slope 45°",
        "Which way does it go?",
        _ROPE,
    ),
    Example(
        "A block between two hanging ones",
        "2 kg hanging — rope over pulley — 4 kg on floor, μ = 0.2 — rope over pulley — 6 kg hanging",
        "The two ropes have different tensions.",
        _ROPE,
    ),
    Example(
        "Landing on the ground",
        "2 kg hanging — rope over pulley — 3 kg hanging, 1.2 m above ground; find v height",
        "One block lands; how high does the other one go?",
        _ROPE,
    ),
    Example(
        "Movable pulley",
        "6 kg on movable pulley — rope over pulley — 4 kg on floor",
        "The load moves half as far as the block.",
        _ROPE,
    ),
    Example(
        "Lifting with a movable pulley",
        "6 kg on movable pulley, F = 40 N",
        "The rope pulls twice.",
        _ROPE,
    ),
    Example(
        "In letters",
        "m₁ hanging — rope over pulley — m₂ hanging",
        "The acceleration and the tension as formulas.",
        _ROPE,
    ),
    Example(
        "Two blocks joined by a rope",
        "6 kg on floor, μ = 0.1 — rope — 4 kg on floor, μ = 0.1, F = 30 N right",
        "The tension only has to move the block behind.",
        _ROW,
    ),
    Example(
        "Blocks that touch",
        "3 kg on floor, F = 24 N right — touching — 5 kg on floor",
        "How hard does one push the other?",
        _ROW,
    ),
    Example(
        "Three blocks in a row",
        "1 kg on floor, F = 18 N right — touching — 2 kg on floor — touching — 3 kg on floor",
        "The push gets smaller along the row.",
        _ROW,
    ),
    Example(
        "Car and trailer",
        "400 kg on floor, resistance = 100 N — rod — 1000 kg on floor, F = 3000 N right, resistance = 300 N",
        "The tension in the tow-bar.",
        _ROW,
    ),
    Example(
        "One block on another",
        "3 kg on top of 5 kg, μs = 0.5 between, μk = 0.4 between, F = 30 N on top",
        "Do they move together, or does the upper one slip?",
        _ROW,
    ),
    Example(
        "Largest pull without slipping",
        "2 kg on top of 6 kg, μ = 0.4 between, F = ? N on bottom",
        "Friction alone moves the upper block.",
        _ROW,
    ),
    Example(
        "Person in a lift",
        "70 kg in lift, a = 1.5 m/s² up",
        "What do the scales show?",
        _HOLD,
    ),
    Example(
        "Lift: acceleration from the scales",
        "60 kg in lift, N = 500 N",
        "Less than the weight: which way does it accelerate?",
        _HOLD,
    ),
    Example(
        "Tension in the lift cable",
        "70 kg in lift, lift 450 kg, a = 1 m/s² up; find T",
        "The cable carries the lift and the person.",
        _HOLD,
    ),
    Example(
        "Lifted by a rope",
        "200 kg hanging, F = ? N up, a = 0.5 m/s² up",
        "A crane lifts a load.",
        _HOLD,
    ),
    Example(
        "Falling through air",
        "80 kg hanging, resistance = 500 N",
        "Air resistance makes the acceleration smaller than g.",
        _HOLD,
    ),
    Example(
        "Box on a lorry",
        "box on lorry, μ = 0.35",
        "The greatest acceleration without slipping.",
        _HOLD,
    ),
    Example(
        "Braking lorry with a box",
        "box on lorry, μ = 0.4, brakes from 20 m/s",
        "The shortest stopping distance without slipping.",
        _HOLD,
    ),
    Example(
        "Pressed against a wall",
        "1.5 kg on wall, μ = 0.4, F = ? N into, at rest",
        "The least push that keeps it from sliding down.",
        _HOLD,
    ),
    Example(
        "Held by two ropes",
        "15 kg held, rope 37° left, rope 53° right",
        "Resolve across and up to find both tensions.",
        _POINT,
    ),
    Example(
        "Held by a rope and a level pull",
        "4 kg held, rope 65° left, F = ? N right",
        "Three forces balance.",
        _POINT,
    ),
    Example(
        "Resultant of two forces",
        "point pushed, F1 = 30 N right, F2 = 40 N at 60°",
        "Their size and direction together.",
        _POINT,
    ),
    Example(
        "Forces that balance",
        "point held, F1 = 6 N at 60°, F2 = 8 N right, P = ? N at ?",
        "The third force that keeps the point at rest.",
        _POINT,
    ),
    Example(
        "Hanging from a spring",
        "ceiling — spring k = 200 N/m — 3 kg hanging",
        "How far it stretches, and the period if you pull it further.",
        _SPRING,
    ),
    Example(
        "Find the stiffness",
        "ceiling — spring k = ? N/m, stretched 8 cm — 0.5 kg hanging",
        "From a load and a stretch.",
        _SPRING,
    ),
    Example(
        "Swinging on a smooth floor",
        "wall — spring k = 90 N/m, stretched 5 cm — 0.4 kg on floor; find period a",
        "Pulled out and let go.",
        _SPRING,
    ),
    Example(
        "Spring and friction",
        "wall — spring k = 200 N/m, stretched 10 cm — 2 kg on floor, μ = 0.1",
        "Each swing is shorter than the last, until friction holds the block.",
        _SPRING,
    ),
    Example(
        "Block on a slope held by a spring",
        "wall — spring k = 150 N/m — 2 kg on slope 30°",
        "The spring balances the pull of the weight along the slope.",
        _SPRING,
    ),
)
