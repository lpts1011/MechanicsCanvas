"""The worked examples that get a page of their own, in the words a student would search for.

``build.py`` solves each one with the engine and writes the page. The question and the usual
mistake are written by hand; every number in the working comes from the engine.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Page:
    slug: str
    title: str
    question: str
    #: The same problem in the exact notation.
    text: str
    mistake: str
    related: tuple[str, ...]


PAGES = (
    Page(
        "block-on-slope-with-friction",
        "Block sliding down a rough slope",
        "A 5 kg block is placed on a rough slope inclined at 30° to the horizontal. The coefficient "
        "of friction between the block and the slope is 0.2. Find the acceleration of the block.",
        "5 kg on slope 30°, μ = 0.2; find a",
        "Using the whole weight, m g, for the normal force. On a slope the surface only holds up "
        "the part of the weight at right angles to it, so N = m g cos 30°, and the friction is "
        "smaller than μ m g.",
        ("block-held-by-friction", "block-sent-up-slope", "slope-pulley-does-it-move"),
    ),
    Page(
        "block-on-smooth-slope",
        "Block sliding down a smooth slope: acceleration and speed",
        "A 3 kg block is released from rest on a smooth slope inclined at 25° to the horizontal. "
        "Find its acceleration, and its speed after it has slid 2 m.",
        "3 kg on slope 25°; after 2 m; find a v",
        "Mixing up sine and cosine. The part of the weight along the slope is m g sin 25°. To "
        "check, think of a level floor: at 0° nothing should pull the block along, and sin 0° = 0.",
        ("block-on-slope-with-friction", "block-sent-up-slope", "two-slopes-one-pulley"),
    ),
    Page(
        "block-sent-up-slope",
        "Block pushed up a slope: does it slide back down?",
        "A 2 kg block is given a speed of 4 m/s up a rough slope inclined at 30°. The coefficient "
        "of friction is 0.2. Find its deceleration, how far up it goes, and where it is after 1 s.",
        "2 kg on slope 30°, μ = 0.2, v = 4 m/s up; after 1 s; find a s",
        "Using one acceleration for the whole journey. Friction points down the slope while the "
        "block goes up, and up the slope while it slides back, so the two accelerations differ.",
        ("up-a-slope-and-back", "block-on-slope-with-friction", "braking-force-of-car"),
    ),
    Page(
        "slope-pulley-hanging-mass",
        "Block on a slope connected to a hanging mass over a pulley",
        "A 4 kg block on a rough slope inclined at 30° is connected by a light rope over a smooth "
        "pulley to a 5 kg block that hangs freely. The coefficient of friction is 0.25. Find the "
        "acceleration of the blocks and the tension in the rope.",
        "4 kg on slope 30°, μ = 0.25 — rope over pulley — 5 kg hanging; find a T",
        "Taking the tension to be the weight of the hanging block, 49 N. That is only true when "
        "nothing accelerates. Here the hanging block speeds up downwards, so the tension is less "
        "than its weight.",
        ("slope-pulley-does-it-move", "which-masses-stay-at-rest", "table-and-hanging-mass"),
    ),
    Page(
        "slope-pulley-does-it-move",
        "Block on a slope and a hanging block: does it move at all?",
        "A 5 kg block rests on a rough slope inclined at 30°. A light rope over a smooth pulley "
        "connects it to a 3 kg block that hangs freely. The coefficient of friction is 0.2. "
        "Do the blocks move? Find the friction on the slope and the tension.",
        "5 kg on slope 30°, μ = 0.2 — rope over pulley — 3 kg hanging; find f T",
        "Putting the full μN into F = m a straight away. First find out how much friction it "
        "takes to keep everything still. Here that is less than μN, so nothing moves.",
        ("slope-pulley-hanging-mass", "which-masses-stay-at-rest", "block-on-slope-with-friction"),
    ),
    Page(
        "which-masses-stay-at-rest",
        "Which hanging mass keeps a block on a slope at rest?",
        "A 6 kg block rests on a rough slope inclined at 25°, with coefficient of friction 0.3. A "
        "light rope over a smooth pulley connects it to a hanging block. For which masses of the "
        "hanging block does everything stay at rest?",
        "6 kg on slope 25°, μ = 0.3 — rope over pulley — ? kg hanging, at rest",
        "Giving only one mass. Friction can point up or down the slope, so there is a least mass "
        "and a greatest mass, and every mass in between works too.",
        ("slope-pulley-does-it-move", "slope-pulley-hanging-mass", "block-pressed-against-wall"),
    ),
    Page(
        "two-hanging-masses-atwood",
        "Two hanging masses over a pulley (Atwood machine)",
        "Two blocks of mass 3 kg and 5 kg hang from the ends of a light rope that passes over a "
        "smooth pulley. Find the acceleration of the blocks and the tension in the rope.",
        "3 kg hanging — rope over pulley — 5 kg hanging; find a T",
        "Dividing the difference of the weights by one mass only. The difference, 5g − 3g, has to "
        "move both blocks, so divide by 8 kg.",
        ("atwood-machine-formula", "table-and-hanging-mass", "movable-pulley"),
    ),
    Page(
        "atwood-machine-formula",
        "Atwood machine formula: acceleration and tension in letters",
        "Two blocks of mass m₁ and m₂, with m₂ greater than m₁, hang from the ends of a light rope "
        "that passes over a smooth pulley. Find formulas for the acceleration and the tension.",
        "m₁ hanging — rope over pulley — m₂ hanging; find a T",
        "Writing the same sign for both blocks. One goes up while the other goes down, so choose "
        "one direction along the rope: T − m₁g = m₁a and m₂g − T = m₂a.",
        ("two-hanging-masses-atwood", "table-and-hanging-mass", "slope-pulley-hanging-mass"),
    ),
    Page(
        "table-and-hanging-mass",
        "Block on a table pulled by a hanging mass",
        "A 4 kg block on a rough table is connected by a light rope over a smooth pulley to a 2 kg "
        "block that hangs freely. The coefficient of friction is 0.25. Find the acceleration and "
        "the tension.",
        "4 kg on floor, μ = 0.25 — rope over pulley — 2 kg hanging; find a T",
        "Using only the mass of the block on the table in F = m a. The weight of the hanging block "
        "has to speed up both blocks, so the mass is 6 kg.",
        ("two-hanging-masses-atwood", "slope-pulley-hanging-mass", "movable-pulley"),
    ),
    Page(
        "two-slopes-one-pulley",
        "Two blocks on two slopes joined over a pulley",
        "A 6 kg block on a smooth slope of 30° is connected by a light rope over a smooth pulley at "
        "the top to a 5 kg block on a smooth slope of 45° on the other side. Find the acceleration "
        "and the tension.",
        "6 kg on slope 30° — rope over pulley — 5 kg on slope 45°; find a T",
        "Deciding by mass alone which way it goes. The heavier block does not have to win: compare "
        "m g sin θ on the two sides.",
        ("slope-pulley-hanging-mass", "two-hanging-masses-atwood", "block-on-smooth-slope"),
    ),
    Page(
        "movable-pulley",
        "Load on a movable pulley and a block on a table",
        "A 6 kg load hangs from a movable pulley. The rope runs round it, over a fixed pulley, to a "
        "4 kg block on a smooth table. Find the accelerations and the tension.",
        "6 kg on movable pulley — rope over pulley — 4 kg on floor; find a T",
        "Giving the load and the block the same acceleration. Two pieces of rope hold the load, so "
        "it moves half as far as the block, with half the acceleration.",
        ("two-hanging-masses-atwood", "table-and-hanging-mass", "atwood-machine-formula"),
    ),
    Page(
        "pulling-box-at-angle",
        "Pulling a box with a rope at an angle",
        "A 10 kg box on a level floor is pulled to the right by a force of 50 N at 30° above the "
        "horizontal. The coefficients of static and kinetic friction are 0.3 and 0.2. Find the "
        "acceleration, and the speed after 5 m.",
        "10 kg on floor, μs = 0.3, μk = 0.2, F = 50 N right at 30° above; after 5 m; find a v",
        "Writing N = m g. The pull has a part that points up and carries some of the weight, so "
        "the normal force, and with it the friction, is smaller.",
        ("coefficient-of-friction-constant-speed", "three-blocks-in-a-row", "car-and-trailer"),
    ),
    Page(
        "coefficient-of-friction-constant-speed",
        "Finding the coefficient of friction at constant speed",
        "A 25 kg crate is pushed across a level floor at constant speed by a horizontal force of "
        "90 N. Find the coefficient of friction between the crate and the floor.",
        "25 kg on floor, μ = ?, F = 90 N right, constant speed right; find μ",
        "Thinking the push must be greater than the friction because the crate moves. At constant "
        "speed there is no acceleration, so the two are equal.",
        ("pulling-box-at-angle", "braking-force-of-car", "block-on-slope-with-friction"),
    ),
    Page(
        "braking-force-of-car",
        "Braking force of a car from its speed and stopping distance",
        "A car of mass 1200 kg travels at 24 m/s along a level road. The brakes bring it to rest in "
        "60 m. Find the braking force.",
        "1200 kg on floor, braking = ? N, goes right with u = 24 m/s v = 0 m/s s = 60 m; find R",
        "Trying to find the force first. The speeds and the distance give the acceleration, from "
        "v² = u² + 2as. Only then does F = m a give the force.",
        ("car-and-trailer", "coefficient-of-friction-constant-speed", "box-on-lorry"),
    ),
    Page(
        "pushing-two-blocks-in-contact",
        "Pushing two blocks that touch: the force between them",
        "A 3 kg block and a 5 kg block touch each other on a smooth floor. A force of 24 N pushes "
        "the 3 kg block towards the other one. Find the acceleration and the force between them.",
        "3 kg on floor, F = 24 N right — touching — 5 kg on floor; find a C",
        "Saying the first block passes the whole 24 N on to the second. Some of the push is needed "
        "to speed up the first block itself.",
        ("three-blocks-in-a-row", "car-and-trailer", "block-on-top-of-block"),
    ),
    Page(
        "car-and-trailer",
        "Car pulling a trailer: tension in the tow-bar",
        "A car of mass 1000 kg pulls a trailer of mass 400 kg along a level road. The driving force "
        "is 3000 N. The resistance is 300 N on the car and 100 N on the trailer. Find the "
        "acceleration and the tension in the tow-bar.",
        "400 kg on floor, resistance = 100 N — rod — 1000 kg on floor, F = 3000 N right, "
        "resistance = 300 N; find a T",
        "Putting the driving force on the trailer. It acts on the car only. The trailer feels just "
        "the tow-bar and its own resistance.",
        ("car-braking-with-trailer", "three-blocks-in-a-row", "braking-force-of-car"),
    ),
    Page(
        "three-blocks-in-a-row",
        "Three blocks pulled in a row: tension in each rope",
        "Blocks of 2 kg, 3 kg and 5 kg lie in a row on a rough floor, joined by light ropes. A "
        "force of 40 N pulls the 5 kg block to the right. The coefficient of friction is 0.1 for "
        "every block. Find the acceleration and the tension in each rope.",
        "2 kg on floor, μ = 0.1 — rope — 3 kg on floor, μ = 0.1 — rope — 5 kg on floor, μ = 0.1, "
        "F = 40 N right; find a T",
        "Using the same tension in both ropes. Each rope only pulls what is behind it, so the rope "
        "nearest the pull has the greater tension.",
        ("car-and-trailer", "pushing-two-blocks-in-contact", "table-and-hanging-mass"),
    ),
    Page(
        "block-on-top-of-block",
        "Block on top of another block: do they slide together?",
        "A 3 kg block lies on top of a 5 kg block on a smooth floor. The coefficients of static and "
        "kinetic friction between them are 0.5 and 0.4. A force of 30 N pulls the upper block. Do "
        "the blocks move together? Find their accelerations.",
        "3 kg on top of 5 kg, μs = 0.5 between, μk = 0.4 between, F = 30 N on top; find a",
        "Supposing that they always move together. First find the friction the lower block would "
        "need to keep up, and compare it with μN.",
        ("box-on-lorry", "pushing-two-blocks-in-contact", "slope-pulley-does-it-move"),
    ),
    Page(
        "box-on-lorry",
        "Box on a lorry: greatest acceleration without slipping",
        "A box lies on the flat bed of a lorry. The coefficient of friction between them is 0.35. "
        "What is the greatest acceleration of the lorry for which the box does not slip?",
        "box on lorry, μ = 0.35; find a",
        "Drawing friction backwards on the box. Friction is the only force that can speed the box "
        "up, so it points the way the lorry accelerates.",
        ("lorry-stopping-distance", "block-on-top-of-block", "block-pressed-against-wall"),
    ),
    Page(
        "person-in-lift",
        "Person in a lift: what do the scales show?",
        "A person of mass 70 kg stands on scales in a lift that accelerates upwards at 1.5 m/s². "
        "What force do the scales show?",
        "70 kg in lift, a = 1.5 m/s² up; find N",
        "Adding a third force called m a. Only the weight and the push of the floor act on the "
        "person. Together they give m a.",
        ("two-hanging-masses-atwood", "mass-hanging-from-spring", "mass-held-by-two-ropes"),
    ),
    Page(
        "mass-held-by-two-ropes",
        "Mass hanging from two ropes at different angles",
        "A 15 kg block hangs at rest from two ropes. One goes up to the left at 37° to the "
        "horizontal, the other up to the right at 53°. Find the tension in each rope.",
        "15 kg held, rope 37° left, rope 53° right; find T",
        "Sharing the weight equally between the ropes. That only works when the angles are equal. "
        "Here the steeper rope carries more.",
        ("resultant-of-two-forces", "mass-hanging-from-spring", "block-pressed-against-wall"),
    ),
    Page(
        "block-pressed-against-wall",
        "Block pressed against a wall: least force to hold it",
        "A 1.5 kg block is held at rest against a rough vertical wall by a horizontal push. The "
        "coefficient of friction is 0.4. Find the least push that keeps it from sliding down.",
        "1.5 kg on wall, μ = 0.4, F = ? N into, at rest; find F",
        "Using m g for the normal force. The wall only pushes back as hard as you push on it, so N "
        "is the push F, and the weight is held up by friction.",
        ("box-on-lorry", "which-masses-stay-at-rest", "mass-held-by-two-ropes"),
    ),
    Page(
        "mass-hanging-from-spring",
        "Mass hanging from a spring: how far does it stretch?",
        "A 3 kg block hangs at rest from a spring of stiffness 200 N/m. How far is the spring "
        "stretched?",
        "ceiling — spring k = 200 N/m — 3 kg hanging; find x",
        "Mixing up the units. With k in N/m the stretch comes out in metres, not centimetres: "
        "0.147 m is 14.7 cm.",
        ("period-of-mass-on-spring", "person-in-lift", "mass-held-by-two-ropes"),
    ),
    Page(
        "period-of-mass-on-spring",
        "Period of a mass on a spring",
        "A 0.5 kg block hangs from a light spring of stiffness 80 N/m. It is pulled down a little "
        "and released. Find the period of its oscillation.",
        "ceiling — spring k = 80 N/m — 0.5 kg hanging; find period",
        "Thinking that a larger swing takes longer. The block has further to go, but the spring "
        "also pulls harder, so the time is the same. The period depends only on m and k.",
        ("mass-hanging-from-spring", "person-in-lift", "resultant-of-two-forces"),
    ),
    Page(
        "resultant-of-two-forces",
        "Resultant of two forces at an angle",
        "Two forces act at a point: 30 N horizontally to the right, and 40 N to the right at 60° "
        "above the horizontal. Find the size and direction of their resultant.",
        "point pushed, F1 = 30 N right, F2 = 40 N at 60°; find F θ",
        "Adding the sizes, 30 + 40 = 70 N. That only works when both forces point the same way. "
        "Add their parts across and their parts upwards, and then combine the two.",
        ("mass-held-by-two-ropes", "pulling-box-at-angle", "block-pressed-against-wall"),
    ),
    Page(
        "lorry-stopping-distance",
        "Box on a braking lorry: shortest stopping distance",
        "A box lies on the flat bed of a lorry that travels at 20 m/s. The coefficient of friction "
        "between the box and the lorry is 0.4. Find the shortest distance in which the lorry can "
        "stop without the box slipping.",
        "box on lorry, μ = 0.4, brakes from 20 m/s; find s",
        "Thinking that the mass of the box is missing. A heavier box needs more friction to slow "
        "down, but there is also more friction, so the mass cancels: a = μ g for every box.",
        ("box-on-lorry", "braking-force-of-car", "car-braking-with-trailer"),
    ),
    Page(
        "car-braking-with-trailer",
        "Car braking with a trailer: the tow-bar pushes",
        "A car of mass 1200 kg tows a trailer of mass 400 kg along a level road. Only the car has "
        "brakes, and they give a braking force of 4000 N. Ignore every other resistance. Find the "
        "deceleration and the force in the tow-bar.",
        "400 kg on floor, v = 20 m/s right — rod — 1200 kg on floor, braking = 4000 N; find a T",
        "Drawing the tow-bar as if it still pulled the trailer. The trailer has no brakes, so only "
        "the tow-bar can slow it down: it pushes back on the trailer, and forwards on the car.",
        ("car-and-trailer", "braking-force-of-car", "pushing-two-blocks-in-contact"),
    ),
    Page(
        "up-a-slope-and-back",
        "Up a rough slope and back: distance and speed on return",
        "A 2 kg block is sent up a rough slope inclined at 30° with a speed of 6 m/s. The "
        "coefficient of friction is 0.25. Find how far up the slope it goes before it stops, and its "
        "speed when it is back at its starting point.",
        "2 kg on slope 30°, μ = 0.25, v = 6 m/s up; find s back",
        "Saying that it comes back at 6 m/s. That is only true on a smooth slope. Friction works "
        "against the block on the way up and again on the way down, so it comes back more slowly.",
        ("block-sent-up-slope", "block-held-by-friction", "block-on-smooth-slope"),
    ),
    Page(
        "block-held-by-friction",
        "Block at rest on a rough slope: how large is the friction?",
        "A 5 kg block is at rest on a rough slope inclined at 20° to the horizontal. The coefficient "
        "of friction is 0.5. Find the friction force on the block.",
        "5 kg on slope 20°, μ = 0.5; find f",
        "Writing f = μN. That is the most friction there can be, and it is only reached when the "
        "block slides or is about to. At rest, friction just balances m g sin 20°.",
        ("block-on-slope-with-friction", "slope-pulley-does-it-move", "up-a-slope-and-back"),
    ),
)
