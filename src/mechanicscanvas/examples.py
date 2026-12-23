"""Ready-made problems for the Examples menu."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Example:
    title: str
    text: str
    description: str


EXAMPLES = (
    Example(
        "Slope, pulley and friction",
        "5 kg on slope 30°, μ = 0.2 — rope over pulley — 3 kg hanging",
        "Does it move at all? Going straight to F = ma gives a wrong answer.",
    ),
    Example(
        "Slope and pulley, moving",
        "5 kg on slope 30°, μ = 0.2 — rope over pulley — 5 kg hanging; after 2 s",
        "The same slope with a heavier block: now friction is not enough.",
    ),
    Example(
        "Two hanging blocks",
        "2 kg hanging — rope over pulley — 3 kg hanging",
        "Atwood's machine.",
    ),
    Example(
        "Pull at an angle",
        "10 kg on floor, μs = 0.3, μk = 0.2, F = 50 N right at 30° above; after 5 m",
        "Pulling upwards makes the normal force, and so the friction, smaller.",
    ),
    Example(
        "Up a slope and back",
        "2 kg on slope 30°, μ = 0.2, v = 4 m/s up; after 1 s",
        "It slows down, stops, and slides back with a different acceleration.",
    ),
    Example(
        "Table between two hanging blocks",
        "3 kg hanging — rope over pulley — 4 kg on floor, μ = 0.3 — rope over pulley — "
        "5 kg hanging",
        "Three blocks, two ropes, two different tensions.",
    ),
    Example(
        "A rope that goes slack",
        "2 kg on slope 30°, μ = 0.3 — rope — 2 kg on slope 30°",
        "The rope would have to push, which a rope cannot do.",
    ),
    Example(
        "Spring and friction",
        "wall — spring k = 200 N/m, stretched 10 cm — 2 kg on floor, μ = 0.1",
        "Each swing is shorter than the last, until friction holds the block.",
    ),
    Example(
        "Block hanging from a spring",
        "ceiling — spring k = 200 N/m — 3 kg hanging",
        "How far the spring stretches, and the period if you pull it further.",
    ),
)
