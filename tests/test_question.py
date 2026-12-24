"""The reader of ordinary homework questions."""

from __future__ import annotations

import re
from contextlib import suppress
from statistics import median
from time import perf_counter
from types import SimpleNamespace

import pytest
from corpus import missing_answers, questions

from mechanicscanvas.domain.problem import ProblemError
from mechanicscanvas.examples import EXAMPLES
from mechanicscanvas.study.describe import describe
from mechanicscanvas.study.notation import parse, write
from mechanicscanvas.study.question import QuestionError, Reading, read_question, understand
from mechanicscanvas.study.worked import solve

#: How many of the 70 known questions are read right. Raise it when the reader gets better.
FLOOR = 68
#: The same for questions that were new when the reader was written: right, of how many to answer.
FLOORS = {"a": 41, "b": 39, "c": 27, "d": 27}

#: Questions in many styles, with answers worked out by formula.
READ: tuple[tuple[str, dict[str, float]], ...] = (
    (
        "Please help me with this one: a 5kg box sits on a table. Someone pushes it sideways "
        "with 30N. The coeficient of kinetic friction is 0.2. What's its acceleration?",
        {"a": 4.04},
    ),
    (
        "What is the acceleration of a 2.0-kg book that is pushed along a frictionless table "
        "by a 10-N horizontal force?",
        {"a": 5.0},
    ),
    (
        "A horizontal force of 0.5 kN is needed to push a 100 kg wardrobe across a carpeted "
        "floor at a steady speed. Work out μ.",
        {"mu": 0.5102},
    ),
    (
        "A shopper pulls a suitcase of mass 18 kg along a level airport floor with a strap. "
        "The strap is at 50 degrees to the horizontal and the pull is 45 N. Friction on the "
        "case totals 20 N.\nFind the acceleration.",
        {"a": 0.49586},
    ),
    (
        "A car (mass 900 kg) is moving at 20 m/s. The driver brakes and the car stops in 5.0 "
        "s. How large is the average braking force?",
        {"F": 3600.0, "a": 4.0},
    ),
    (
        "How far will a 0.16 kg hockey puck slide on ice if it is given an initial speed of "
        "6.0 m/s and the coefficient of kinetic friction is 0.05?",
        {"s": 36.735},
    ),
    (
        "Starting from rest, a 4 kg crate is dragged 9 m along a rough floor in 3 s by a "
        "horizontal rope. If the coefficient of friction is 0.1, what is the tension in the "
        "rope?",
        {"T": 11.92, "a": 2.0},
    ),
    (
        "A 60 kg skater is pushed with a force of 90 N along level ice. Friction can be "
        "ignored. What speed does she reach after 4 seconds, and how far does she travel in "
        "this time?",
        {"v": 6.0, "s": 12.0},
    ),
    (
        "It takes a force of 120 N to start a 30 kg chest moving across a level floor and 90 "
        "N to keep it moving at constant speed. Calculate the coefficients of static and "
        "kinetic friction.",
        {"mus": 0.40816, "muk": 0.30612},
    ),
    (
        "The coefficient of static friction between a 45 kg cupboard and the floor is 0.6. "
        "What minimum horizontal force is required to get the cupboard moving?",
        {"F": 264.6},
    ),
    (
        "A force of 25 N acts to the right on a block of mass 5 kg while a force of 10 N acts"
        " on it to the left. The block rests on a smooth horizontal surface. Find its "
        "acceleration.",
        {"a": 3.0},
    ),
    (
        "Take g = 10 m/s². A block of weight 50 N lies on a rough horizontal surface with μ ="
        " 0.4. It is pulled by a horizontal force of 30 N. Calculate its acceleration.",
        {"a": 2.0},
    ),
    (
        "A 1.2 tonne van accelerates from 10 m/s to 16 m/s in 4 s on a flat road against a "
        "total resistance of 500 N. Find the driving force.",
        {"F": 2300.0},
    ),
    (
        "A lorry of mass 5000 kg travels at a constant velocity along a horizontal motorway. "
        "Its engine provides a driving force of 2500 N. What is the total resistance to its "
        "motion?",
        {"R": 2500.0},
    ),
    (
        "A trolley is pulled along a horizontal surface with a force of 40 N. The resistive "
        "forces add up to 10 N and the trolley accelerates at 1.5 m s^-2. What is the mass of"
        " the trolley?",
        {"m": 20.0},
    ),
    (
        "A boy drags a 10 kg toboggan across flat snow at constant velocity. The rope makes "
        "an angle of 30o with the ground and μ = 0.12. Find the tension in the rope.",
        {"T": 12.699},
    ),
    (
        "A block of mass 3 kg is at rest on a rough horizontal table. The coefficient of "
        "friction between the block and the table is 0.5. A horizontal force of 12 N is "
        "applied. Does the block move? State the size of the frictional force.",
        {"f": 12.0},
    ),
    (
        "A 1500 kg car skids to rest from 25 m/s on a wet road. The coefficient of kinetic "
        "friction between tyres and road is 0.4. Find the stopping distance and the time "
        "taken.",
        {"s": 79.719, "t": 6.3776},
    ),
    (
        "A 70 kg box is pushed by a 400 N force at an angle of 30° below the horizontal. The "
        "coefficient of kinetic friction is 0.3. What is the acceleration of the box?",
        {"a": 1.1516},
    ),
    (
        "A 12 kg crate is dragged over level ground by a force F inclined at 25° above the "
        "horizontal. The crate accelerates at 0.8 m/s² and the coefficient of friction is "
        "0.35. Find F.",
        {"F": 48.149},
    ),
    (
        "A man whose mass is 80 kg is standing in an elevator. Find the force the floor "
        "exerts on him when the elevator (a) moves up at constant speed, (b) accelerates "
        "upward at 2 m/s2, (c) accelerates downward at 3 m/s2.",
        {"a": 784.0, "b": 944.0, "c": 544.0},
    ),
    (
        "A 55 kg girl stands on bathroom scales in a lift. The scales read 620 N. Work out "
        "the size and direction of the acceleration of the lift.",
        {"a": 1.4727},
    ),
    (
        "A lift descends with an acceleration of 1.2 ms⁻². What is the normal reaction on a "
        "90 kg passenger?",
        {"N": 774.0},
    ),
    (
        "The tension in the cable of a lift of total mass 850 kg is 9000 N. Calculate the "
        "acceleration of the lift.",
        {"a": 0.78824},
    ),
    (
        "An elevator with a mass of 1200 kg is accelerated upward at 1.5 m/s/s. Find the "
        "tension in the supporting cable.",
        {"T": 13560.0},
    ),
    (
        "A lift is going up and slowing down at 1.8 m/s². What would a set of scales read for"
        " a woman of mass 62 kg standing in it?",
        {"N": 496.0},
    ),
    (
        "A person stands in a lift accelerating upwards at 2.2 m/s². The floor pushes up on "
        "the person with a force of 780 N. What is the person's mass?",
        {"m": 65.0},
    ),
    (
        "A 70 kg passenger is in a lift whose cable snaps so that it falls freely. What does "
        "the scale under the passenger show?",
        {"N": 0.0},
    ),
    (
        "A crane lifts a 250 kg steel girder vertically with an acceleration of 0.6 m/s². "
        "Calculate the tension in the cable.",
        {"T": 2600.0},
    ),
    (
        "A load of 40 kg is lowered on a rope with a downward acceleration of 1 m/s². Find "
        "the tension in the rope.",
        {"T": 352.0},
    ),
    (
        "A parachutist and her equipment have a total mass of 95 kg. She falls at terminal "
        "velocity. What is the drag force on her?",
        {"R": 931.0},
    ),
    (
        "A stone of mass 0.4 kg falls through air. When the air resistance is 1.5 N, what is "
        "its acceleration?",
        {"a": 6.05},
    ),
    (
        "A lamp of mass 1.8 kg hangs from the ceiling by a cord. What is the tension in the cord?",
        {"T": 17.64},
    ),
    (
        "A rocket of mass 2000 kg takes off with a thrust of 30 kN. Find its initial acceleration.",
        {"a": 5.2},
    ),
    (
        "A 20 kg bucket is raised from rest to a speed of 3 m/s in 2 s using a vertical rope."
        " Find the tension.",
        {"T": 226.0},
    ),
    (
        "A box slides from rest down a smooth slope which makes an angle of 20° with the "
        "horizontal. How long does it take to travel 5 m, and how fast is it then going?",
        {"t": 1.7273, "v": 5.7895},
    ),
    (
        "A 15-kg crate is on a 30-degree incline. The coefficient of kinetic friction is "
        "0.25. How large is the acceleration of the crate as it slides down?",
        {"a": 2.7782},
    ),
    (
        "What force, acting parallel to a frictionless ramp of 15°, is needed to hold a 60 kg"
        " trolley at rest?",
        {"F": 152.19},
    ),
    (
        "Find the horizontal force needed to push a 25 kg box up a smooth slope inclined at "
        "20° to the horizontal at constant speed.",
        {"F": 89.173},
    ),
    (
        "A block of mass 4 kg is at rest on a rough plane inclined at 25° to the horizontal. "
        "Calculate the friction force and the normal reaction acting on the block.",
        {"f": 16.567, "N": 35.527},
    ),
    (
        "The angle of a rough ramp is increased until a 2 kg brick on it is just about to "
        "slide. This happens at 32°. Find the coefficient of static friction.",
        {"mu": 0.62487},
    ),
    (
        "A cyclist and bicycle of total mass 80 kg free-wheel down a hill inclined at 5° to "
        "the horizontal at a constant speed. Find the total resistance.",
        {"R": 68.33},
    ),
    (
        "A sledge of mass 30 kg is pulled up a snowy slope of angle 12° by a rope parallel to"
        " the slope with a tension of 120 N. μ = 0.08. Find the acceleration of the sledge.",
        {"a": 1.1956},
    ),
    (
        "A particle of mass 0.5 kg is projected up a rough plane inclined at angle θ to the "
        "horizontal, where sin θ = 0.6, with a speed of 8 m/s. Given that μ = 0.25, find how "
        "far up the plane it travels before it comes to rest.",
        {"s": 4.0816},
    ),
    (
        "A block is released from the top of a frictionless slope 1.5 m high which is "
        "inclined at 30° to the horizontal. Find its speed at the bottom.",
        {"v": 5.4222},
    ),
    (
        "A 6 kg block is held on a smooth plane inclined at 40° by a horizontal force P. Find"
        " P and the normal reaction.",
        {"P": 49.339, "N": 76.758},
    ),
    (
        "A 1000 kg car drives up a hill of 6° at a steady 20 m/s. The resistances to motion "
        "are 400 N. What is the driving force?",
        {"F": 1424.4},
    ),
    (
        "A block of mass 10 kg lies on a rough slope of inclination 35°. The coefficient of "
        "friction is 0.3. Find the least force parallel to the slope which will prevent the "
        "block from sliding down.",
        {"F": 32.127},
    ),
    (
        "A block of mass 10 kg lies on a rough slope of inclination 35°. The coefficient of "
        "friction is 0.3. Find the force acting up the slope which will just start the block "
        "moving up the plane.",
        {"F": 80.294},
    ),
    (
        "A mass of 2 kg accelerates down a slope inclined at 30° at 3 m/s². Calculate the "
        "coefficient of kinetic friction.",
        {"mu": 0.22387},
    ),
    (
        "A skier starts from rest and slides down a 60 m long slope at 25° to the horizontal."
        " The coefficient of friction between skis and snow is 0.1. How fast is the skier "
        "moving at the bottom?",
        {"v": 19.759},
    ),
    (
        "A 3 kg block and a 5 kg block lie on a smooth table joined by a taut string. The 5 "
        "kg block is pulled with a horizontal force of 40 N. Find the tension in the string.",
        {"T": 15.0, "a": 5.0},
    ),
    (
        "A 1500 kg car pulls a 500 kg caravan along a level road, accelerating at 0.8 m/s². "
        "The resistance on the car is 200 N and on the caravan 150 N. Calculate the driving "
        "force of the car and the tension in the tow bar.",
        {"F": 1950.0, "T": 550.0},
    ),
    (
        "Two boxes A (4 kg) and B (6 kg) on a rough horizontal floor are linked by a rope. B "
        "is pulled by a horizontal force of 60 N away from A. The coefficient of friction "
        "between each box and the floor is 0.2. Find the acceleration and the tension in the "
        "rope.",
        {"a": 4.04, "T": 24.0},
    ),
    (
        "A locomotive of mass 40000 kg pulls a carriage of mass 20 tonnes along a straight "
        "level track. The tractive force is 24 kN. Neglect all resistances. Work out the "
        "acceleration of the train and the force in the coupling.",
        {"a": 0.4, "T": 8000.0},
    ),
    (
        "Two sledges, of masses 10 kg and 15 kg, are tied together with a rope and pulled up "
        "a smooth slope at 10° to the horizontal by a force of 80 N parallel to the slope, "
        "applied to the 10 kg sledge. Find the acceleration and the tension in the rope "
        "between them.",
        {"a": 1.4982, "T": 48.0},
    ),
    (
        "A 2 kg block hangs below a 3 kg block by a light string. The 3 kg block is pulled "
        "vertically upwards with a force of 70 N. Find the acceleration and the tension in "
        "the string.",
        {"a": 4.2, "T": 28.0},
    ),
    (
        "A 2 kg block and a 6 kg block are touching on a smooth floor. A 32 N horizontal push"
        " is applied to the 6 kg block towards the 2 kg block. What force does the 6 kg block"
        " exert on the 2 kg block?",
        {"C": 8.0, "a": 4.0},
    ),
    (
        "Blocks A and B, with masses 5 kg and 3 kg, are in contact on a rough table (μ = "
        "0.1). A is pushed towards B with a force of 40 N. Calculate the common acceleration "
        "and the contact force.",
        {"a": 4.02, "C": 15.0},
    ),
    (
        "A 5 kg box is placed on top of a 15 kg box which rests on a smooth floor. The "
        "coefficient of static friction between the two boxes is 0.3. A horizontal force acts"
        " on the lower box. Find the maximum force for which the boxes move together.",
        {"F": 58.8},
    ),
    (
        "A truck carries a crate of mass 200 kg on its flat bed. The coefficient of static "
        "friction between the crate and the truck bed is 0.4. What is the maximum "
        "deceleration of the truck if the crate is not to slide?",
        {"a": 3.92},
    ),
    (
        "A 12 kg parcel lies on the floor of a van which accelerates at 1.5 m/s². The parcel "
        "does not slip. Find the friction force on the parcel.",
        {"f": 18.0},
    ),
    (
        "A 2.5 kg picture is pushed against a wall by a horizontal force. If μ between the "
        "picture and the wall is 0.35, how hard must you push to stop it slipping?",
        {"F": 70.0},
    ),
    (
        "A 3 kg block is held against a rough vertical wall by a horizontal force of 90 N and"
        " is just on the point of slipping down. Calculate the coefficient of friction.",
        {"mu": 0.32667},
    ),
    (
        "A shop sign weighing 80 N is suspended by two chains, each at 45° to the vertical. "
        "Find the tension in each chain.",
        {"T": 56.569},
    ),
    (
        "A 6 kg mass hangs from two strings. The first string is horizontal and the second "
        "makes 35° with the vertical. Find both tensions.",
        {"T1": 41.172, "T2": 71.782},
    ),
    (
        "A ball of mass 0.3 kg hangs on a string. It is pulled aside by a horizontal force "
        "until the string makes an angle of 40° with the vertical. Find the force and the "
        "tension in the string.",
        {"F": 2.467, "T": 3.8379},
    ),
    (
        "A 10 kg lantern is hung at the midpoint of a wire. Each half of the wire makes an "
        "angle of 8 degrees with the horizontal. What is the tension in the wire?",
        {"T": 352.08},
    ),
    (
        "Masses of 2 kg and 7 kg hang on either side of a smooth pulley, connected by a light"
        " string. The system is let go. How big is the acceleration and what is the tension?",
        {"a": 5.4444, "T": 30.489},
    ),
    (
        "Block A (m = 3.0 kg) sits on a smooth table and is tied to block B (m = 1.0 kg), "
        "which hangs over the edge via a pulley. What is the acceleration of the system?",
        {"a": 2.45},
    ),
    (
        "A 5 kg mass on a rough table is connected by a string passing over a pulley to a 3 "
        "kg hanging mass. The coefficient of kinetic friction between the 5 kg mass and the "
        "table is 0.2. Calculate the acceleration and the tension.",
        {"a": 2.45, "T": 22.05},
    ),
    (
        "A hanging mass of 4 kg is attached by a cord over a pulley to a 6 kg block on a 30° "
        "smooth incline. Find the acceleration of the blocks and the direction in which the "
        "block on the incline moves.",
        {"a": 0.98},
    ),
    (
        "Two particles P and Q of masses 3 kg and 5 kg are joined by a light inextensible "
        "string over a smooth pulley. They are released from rest with both 2 m above the "
        "floor. Find the speed at which Q strikes the floor.",
        {"v": 3.1305},
    ),
    (
        "A block of mass 8 kg on a rough horizontal bench is joined by a string over a smooth"
        " pulley to a mass of 2 kg which hangs vertically. The system is in limiting "
        "equilibrium. Find the coefficient of friction.",
        {"mu": 0.25},
    ),
    (
        "m1 = 4 kg rests on a horizontal table and is connected over a frictionless pulley to"
        " m2 = 6 kg which hangs. The coefficient of kinetic friction for m1 is 0.3. Determine"
        " the tension.",
        {"T": 30.576},
    ),
    (
        "A box of mass 10 kg on a table (μs = 0.5) is attached by a cord over a pulley to a "
        "hanging pan. What is the largest mass of the pan before the box starts to slide?",
        {"m": 5.0},
    ),
    (
        "A 3 kg block on a plane inclined at 40° is connected over a smooth pulley at the top"
        " of the plane to a 2 kg block hanging freely. The plane is rough with coefficient of"
        " friction 0.1. When released, the hanging block starts moving. Find the "
        "acceleration.",
        {"a": 0.0},
    ),
    (
        "A spring stretches 12 cm when a 3 kg mass is hung from it. What is the spring constant?",
        {"k": 245.0},
    ),
    (
        "A spring with a spring constant of 80 N/m hangs from a hook. By how much does it "
        "stretch when a load of 2 kg is attached and comes to rest?",
        {"x": 0.245},
    ),
    (
        "What mass must be hung on a spring of stiffness 150 N/m to stretch it by 4 cm?",
        {"m": 0.61224},
    ),
    (
        "A 0.25 kg glider on a frictionless air track is fixed to a spring of force constant "
        "16 N/m. It is displaced 6 cm and released from rest. Find the period and the "
        "greatest acceleration.",
        {"period": 0.7854, "a": 3.84},
    ),
    (
        "A toy car with a mass of 0.25 kg experiences a net force of 1.5 N. What is its "
        "acceleration?",
        {"a": 6.0},
    ),
    (
        "During a delivery, Sam slides a 35 kg washing machine across a kitchen floor. He "
        "pushes with a horizontal force of 150 N but friction opposes the motion with 90 N. "
        "Determine the acceleration.",
        {"a": 1.7143},
    ),
    (
        "A 3.00 kg block starts from rest and is pulled along a horizontal surface by a "
        "constant force of 12.0 N acting at 25.0° above the horizontal. The coefficient of "
        "kinetic friction is 0.150. How far does the block move in 2.00 s?",
        {"s": 4.8176},
    ),
    (
        "The brakes on a train of mass 200 tonnes can exert a total force of 80 kN. How far "
        "does the train travel while stopping from a speed of 72 km/h on level track?",
        {"s": 500.0, "a": 0.4},
    ),
    (
        "A box with a weight of 200 N is pulled along a horizontal floor at constant speed by"
        " a rope inclined at 40° above the horizontal. The tension in the rope is 80 N. "
        "Calculate the friction force and the normal reaction.",
        {"f": 61.284, "N": 148.58},
    ),
    (
        "A block of mass 6 kg is pulled along a smooth horizontal table by two horizontal "
        "forces, 10 N and 14 N, acting in the same direction. What is its acceleration?",
        {"a": 4.0},
    ),
    (
        "A curling stone is released at 2.4 m/s and slides 28 m along the ice before "
        "stopping. Calculate the coefficient of kinetic friction between the stone and the "
        "ice.",
        {"mu": 0.010496},
    ),
    (
        "A 50 kg crate at rest on a horizontal surface requires a 250 N horizontal force to "
        "set it in motion. Find the coefficient of static friction between the crate and the "
        "surface.",
        {"mu": 0.5102},
    ),
    (
        "A 2 kg particle, initially moving at 9 m/s on a horizontal plane, slows down "
        "uniformly to 3 m/s in 4 s. What is the frictional force acting on the particle?",
        {"f": 3.0},
    ),
    (
        "A child pushes a 15 kg box with a force of 60 N directed 20° below horizontal. The "
        "box moves at constant velocity. What is μ_k?",
        {"mu": 0.33656},
    ),
    (
        "Consider a 10 kg block on a horizontal surface with coefficients of friction μs = "
        "0.40 and μk = 0.30. (a) If a horizontal force of 30 N is applied, what is the force "
        "of friction on the block? (b) If the force is 50 N, what is the acceleration of the "
        "block?",
        {"fa": 30.0, "ab": 2.06},
    ),
    (
        "A horizontal force P acts on a particle of mass 8 kg which rests on a rough "
        "horizontal floor. The coefficient of friction between the particle and the floor is "
        "0.45. Given that the particle is about to slip, calculate the value of P.",
        {"P": 35.28},
    ),
    (
        "A car of mass 1100 kg experiences a braking force of 5500 N on a horizontal road. "
        "Initially it is moving at 15 m/s. Find (i) the deceleration, (ii) the time it takes "
        "to stop.",
        {"a": 5.0, "t": 3.0},
    ),
    (
        "A 65 kg student stands on a scale in an elevator that starts from rest and moves "
        "upward, reaching 4 m/s in 2.5 s. What does the scale read during this time?",
        {"N": 741.0},
    ),
    (
        "What is the force exerted by the floor of a lift on a 50 kg passenger when the lift "
        "moves downwards at a constant speed of 2 m/s?",
        {"N": 490.0},
    ),
    (
        "A lift of mass 600 kg carries a man of mass 80 kg. The lift accelerates downwards at"
        " 1.5 m/s². Calculate the tension in the lift cable and the reaction between the man "
        "and the floor.",
        {"T": 5644.0, "N": 664.0},
    ),
    (
        "A helicopter raises a 300 kg container with a cable. The tension in the cable is "
        "3300 N. What is the container's acceleration?",
        {"a": 1.2},
    ),
    (
        "A stone is dropped from rest down a well and takes 2.5 s to reach the water. How "
        "deep is the well?",
        {"s": 30.625},
    ),
    (
        "A 12 kg monkey hangs at rest from a vertical rope. What is the tension in the rope?",
        {"T": 117.6},
    ),
    (
        "A hot-air balloon of total mass 400 kg accelerates upwards at 0.5 m/s². What is the "
        "lifting force on it? Ignore air resistance.",
        {"F": 4120.0},
    ),
    (
        "A cable can support at most 5000 N. What is the greatest upward acceleration with "
        "which it can lift a 400 kg load?",
        {"a": 2.7},
    ),
    (
        "Calculate the acceleration of a 50 kg skier going down a frictionless 20° hill.",
        {"a": 3.3518},
    ),
    (
        "A block of ice slides 8 m down a smooth ramp in 2.2 s from rest. What angle does the"
        " ramp make with the horizontal?",
        {"theta": 19.714},
    ),
    (
        "A block is given an initial velocity of 5.0 m/s up a frictionless 20° incline. How "
        "far up the incline does the block slide before coming to rest?",
        {"s": 3.7293},
    ),
    (
        "The coefficient of friction between a 3 kg wooden block and a plank is 0.4. The "
        "plank is tilted at 15° to the horizontal. Does the block slide? Find the friction "
        "force acting on the block.",
        {"f": 7.6093},
    ),
    (
        "A man pushes a 40 kg crate up a rough incline of 25° with a force of 350 N parallel "
        "to the incline. The coefficient of kinetic friction is 0.3. Find the crate's "
        "acceleration.",
        {"a": 1.9438},
    ),
    (
        "A particle of mass 2 kg is held at rest on a rough plane, inclined at 30° to the "
        "horizontal, by a force of 6 N acting up the plane along a line of greatest slope. "
        "The particle is on the point of slipping down the plane. Find μ.",
        {"mu": 0.22387},
    ),
    (
        "A 5 kg package slides down a chute inclined at 35° with an acceleration of 2.4 m/s²."
        " Calculate the frictional force on the package.",
        {"f": 16.105},
    ),
    (
        "A box of weight 60 N rests on a plane inclined at 28°. What are the components... "
        "what is the normal force, and what frictional force keeps the box at rest?",
        {"N": 52.977, "f": 28.168},
    ),
    (
        "A truck of mass 8000 kg moves up a slope inclined at arcsin(1/20) to the horizontal."
        " The engine exerts a driving force of 6000 N, and the non-gravitational resistance "
        "is 1200 N. Find the acceleration of the truck.",
        {"a": 0.11},
    ),
    (
        "A body of mass 7 kg on a smooth plane inclined at 30° is pulled up the plane by a "
        "rope inclined at 15° to the plane. The body moves with constant velocity. Calculate "
        "the tension in the rope.",
        {"T": 35.51},
    ),
    (
        "A block of mass 5 kg is placed on a slope and released. The slope is 4 m long and "
        "makes an angle of 40° with the ground; μ = 0.2. How long does the block take to "
        "reach the bottom?",
        {"t": 1.2913},
    ),
    (
        "What is the steepest angle at which a road can be inclined if a parked car is not to"
        " slide down it? The coefficient of static friction between the tyres and the road is"
        " 0.7.",
        {"theta": 34.992},
    ),
    (
        "Two identical 4 kg blocks connected by a string are pulled along a frictionless "
        "surface by a 24 N horizontal force. What is the acceleration of the blocks? What is "
        "the tension in the string between them?",
        {"a": 3.0, "T": 12.0},
    ),
    (
        "A truck of mass 2500 kg tows a car of mass 1000 kg by a rope along a horizontal road"
        " at constant velocity. The resistance to the motion of the car is 300 N and the "
        "resistance to the truck is 700 N. What is the tension in the rope and the driving "
        "force of the truck?",
        {"T": 300.0, "F": 1000.0},
    ),
    (
        "A train consists of an engine of mass 50 tonnes and two coaches, each of mass 20 "
        "tonnes. The engine exerts a pull of 45 kN. There is no resistance. Find the tension "
        "in the coupling between the engine and the first coach.",
        {"T": 20000.0, "a": 0.5},
    ),
    (
        "Block P of mass 2 kg and block Q of mass 4 kg are connected by a light rod on a "
        "smooth horizontal surface. A force of 18 N pushes P towards Q. Calculate the thrust "
        "in the rod.",
        {"C": 12.0},
    ),
    (
        "A 1200 kg car tows a 300 kg trailer up a hill inclined at 5° to the horizontal. The "
        "engine provides a driving force of 3000 N and there is no friction. Find the "
        "acceleration of the car and the tension in the tow-bar.",
        {"a": 1.1459, "T": 600.0},
    ),
    (
        "Two masses, 5 kg and 10 kg, are attached by a rope and hang vertically with the 5 kg"
        " mass at the bottom. The upper mass is attached to the ceiling by another rope. Find"
        " the tension in both ropes.",
        {"T1": 49.0, "T2": 147.0},
    ),
    (
        "Three identical 2 kg blocks are placed in contact on a smooth floor and a horizontal"
        " force of 12 N is applied to the first. What is the force between the second and the"
        " third block?",
        {"C": 4.0, "a": 2.0},
    ),
    (
        "Two crates, 75 kg and 110 kg, are side by side on a horizontal floor. A 620 N force "
        "is exerted on the 75 kg crate. If the coefficient of kinetic friction is 0.15, "
        "calculate the acceleration of the system and the force that each crate exerts on the"
        " other.",
        {"a": 1.8814, "C": 368.65},
    ),
    (
        "Block A of mass 2 kg is on top of block B of mass 5 kg on a frictionless surface. "
        "The coefficient of static friction between A and B is 0.25. A horizontal force F is "
        "applied to B. What is the greatest value of F such that A does not slip relative to "
        "B?",
        {"F": 17.15},
    ),
    (
        "A box sits on the floor of a train that is travelling at 20 m/s. The coefficient of "
        "static friction between the box and the floor is 0.3. The train decelerates "
        "uniformly. What is the greatest deceleration for which the box stays in place?",
        {"a": 2.94},
    ),
    (
        "A 1.2 kg eraser is held against a vertical whiteboard by a horizontal force of 40 N."
        " The coefficient of static friction is 0.5. What is the friction force on it?",
        {"f": 11.76},
    ),
    (
        "A 4 kg block is pushed against a vertical wall with a force of 60 N at an angle of "
        "50° above the horizontal. The coefficient of friction is 0.3. Find the acceleration "
        "of the block, if any.",
        {"a": 0.0, "N": 38.567},
    ),
    (
        "An object of weight 100 N is supported by two ropes. Rope A makes an angle of 30° "
        "with the ceiling and rope B makes an angle of 60° with the ceiling. Find the tension"
        " in each rope.",
        {"TA": 50.0, "TB": 86.603},
    ),
    (
        "A 5 kg flowerpot hangs from two wires that both make 60° with the vertical. Find the"
        " tension in the wires.",
        {"T": 49.0},
    ),
    (
        "An Atwood machine has masses of 1.5 kg and 2.5 kg. What are the acceleration of the "
        "masses and the tension in the cord?",
        {"a": 2.45, "T": 18.375},
    ),
    (
        "A light inextensible string passes over a smooth fixed pulley. Particles of mass 0.4"
        " kg and 0.6 kg are attached to its ends. The particles are held at rest with the "
        "string taut and then released. Find the acceleration of the heavier particle and the"
        " force exerted by the string on the pulley.",
        {"a": 1.96, "R": 9.408},
    ),
    (
        "A 10 kg block on a frictionless 37° ramp is attached by a rope over a pulley to a "
        "hanging block of mass M. What must M be for the system to be in equilibrium?",
        {"m": 6.0182},
    ),
    (
        "A block of mass 2.0 kg lies on a table; μ between block and table is 0.25. A string "
        "runs from it over a light frictionless pulley to a second block of mass 1.5 kg, "
        "hanging 0.80 m above the floor. The blocks are released. With what speed does the "
        "hanging block hit the floor?",
        {"v": 2.1166},
    ),
    (
        "A 6 kg block A on a rough horizontal surface is connected by a string over a pulley "
        "to a 4 kg block B, which hangs vertically. B accelerates downwards at 2 m/s². "
        "Calculate the coefficient of friction between A and the surface and the tension in "
        "the string.",
        {"T": 31.2, "mu": 0.32653},
    ),
    (
        "Mass A = 5 kg, on a slope of 25° with coefficient of friction 0.2, is joined by a "
        "string over a pulley to mass B = 6 kg hanging freely. Work out the acceleration of "
        "B.",
        {"a": 2.6554},
    ),
    (
        "A 200 N load is raised at a steady rate by pulling on a rope that goes over a single"
        " fixed pulley. What force is needed?",
        {"F": 200.0},
    ),
    (
        "When a 500 g mass is hung on the end of a light spring it stretches from 20 cm to 26"
        " cm. Find the spring constant.",
        {"k": 81.667},
    ),
    (
        "An unstretched spring is 15 cm long. With a 1.2 kg mass hanging from it at rest it "
        "is 19 cm long. What is its force constant?",
        {"k": 294.0},
    ),
    (
        "A block of mass 1.5 kg lies on a smooth slope at 25°, attached to a spring (k = 120 "
        "N/m) fixed to the top of the slope. By how much is the spring extended in "
        "equilibrium?",
        {"x": 0.051771},
    ),
    (
        "A sledge with a mass of 25 kg is being pulled on level ice by a girl. She exerts a "
        "force of 40 N at an angle of 28° to the horizontal. Assuming friction is negligible,"
        " determine the acceleration of the sledge and the size of the normal contact force.",
        {"a": 1.4127, "N": 226.22},
    ),
    (
        "A 7.5 kg box is travelling at a constant speed of 1.2 m/s across a floor, pushed by "
        "a 22 N horizontal force. What is the coefficient of kinetic friction?",
        {"mu": 0.29932},
    ),
    (
        "A hockey player strikes a puck of mass 170 g, giving it an initial speed of 12 m/s. "
        "The puck slides 60 m on the ice before it stops. Find the magnitude of the average "
        "friction force on the puck and the coefficient of friction.",
        {"f": 0.204, "mu": 0.12245},
    ),
    (
        "The driving force on a motorcycle of mass 250 kg is 900 N and the drag is 300 N. How"
        " long does it take the motorcycle to travel 150 m from rest on a straight level "
        "road?",
        {"t": 11.18, "a": 2.4},
    ),
    (
        "A force of magnitude 20 N, inclined at an angle of 60° to the horizontal, pulls a "
        "block of mass 4 kg along a rough horizontal floor. The block moves with an "
        "acceleration of 0.5 m s⁻². Find the coefficient of friction between the block and "
        "the floor.",
        {"mu": 0.36564},
    ),
    (
        "An object of mass 12 kg is at rest on a horizontal surface with μs = 0.55 and μk = "
        "0.45. A horizontal force of 70 N is applied to it. Will it move? If so, find its "
        "acceleration.",
        {"a": 1.4233},
    ),
    (
        "A box has mass 10 kg. It lies on a horizontal floor where the coefficient of "
        "friction is 0.3. Find the smallest force that makes the box slide if the force is "
        "applied (a) horizontally, (b) at 30° above the horizontal.",
        {"a": 29.4, "b": 28.936},
    ),
    (
        "A cyclist of total mass 75 kg stops pedalling when travelling at 8 m/s on a level "
        "road and comes to rest after 40 m. Calculate the average resistance to motion.",
        {"R": 60.0},
    ),
    (
        "A 900 kg car travelling at 30 m/s hits a wall and stops in 0.1 s. Find the average force.",
        {"F": 270000.0},
    ),
    (
        "A lift starts from rest and accelerates upwards at 1.4 m/s². A boy of mass 45 kg "
        "stands inside. (a) Calculate the reaction from the floor on the boy. (b) The lift "
        "then moves at constant speed. What is the reaction now?",
        {"a": 504.0, "b": 441.0},
    ),
    (
        "The reading on a scale is 550 N when a 60 kg woman stands on it inside a moving "
        "elevator. Determine the magnitude of the elevator's acceleration.",
        {"a": 0.63333},
    ),
    (
        "An elevator cab with a mass of 950 kg, moving down at 6 m/s, is brought to rest with"
        " constant acceleration in a distance of 18 m. What is the tension in the supporting "
        "cable?",
        {"T": 10260.0},
    ),
    (
        "A 5 kg mass sits on the floor of a lift which is descending and speeding up at 0.7 "
        "m/s². What force does the mass exert on the floor?",
        {"N": 45.5},
    ),
    (
        "A man lifts a 15 kg bag of cement straight up with an acceleration of 1.1 m/s². With"
        " what force does he pull?",
        {"F": 163.5},
    ),
    (
        "A 65 kg sky diver jumps from a plane. When the drag is 400 N, what is the skydiver's"
        " acceleration? What is the drag force when he reaches terminal velocity?",
        {"a": 3.6462, "R": 637.0},
    ),
    (
        "An object of mass 2.5 kg is lowered by a string so that it moves down with an "
        "acceleration of 3 m/s^2. Calculate the tension.",
        {"T": 17.0},
    ),
    (
        "A rope can withstand a maximum tension of 600 N. Show that it can lift a 50 kg load "
        "with an acceleration of up to 2.2 m/s².",
        {"a": 2.2},
    ),
    (
        "A crate with mass 22 kg sits on a ramp that is inclined at 18° above horizontal. If "
        "the crate is on the verge of slipping, what is the coefficient of static friction "
        "between the crate and the ramp?",
        {"mu": 0.32492},
    ),
    (
        "A trolley of mass 6 kg is let go from rest on a smooth track inclined at 14° to the "
        "horizontal. Find its velocity after it has moved 3 m along the track.",
        {"v": 3.7716},
    ),
    (
        "A 1.5 kg mass is pulled up a rough 35° incline at constant speed by a string "
        "parallel to the incline. If the tension is 14 N, find the coefficient of kinetic "
        "friction.",
        {"mu": 0.46243},
    ),
    (
        "A particle P of mass 4 kg lies on the surface of a fixed rough inclined plane. The "
        "plane makes an angle α with the horizontal, where tan α = 3/4. The particle is held "
        "in equilibrium by a horizontal force of magnitude 30 N. Find the magnitude of the "
        "normal reaction between P and the plane.",
        {"N": 49.36},
    ),
    (
        "A child of mass 30 kg goes down a playground slide inclined at 38° to the "
        "horizontal. The coefficient of friction is 0.35. If the slide is 3 m long and the "
        "child starts from rest, find the child's speed at the bottom.",
        {"v": 4.4703},
    ),
    (
        "Find the force parallel to a 10° slope that is needed to give a 500 kg car an "
        "acceleration of 1.5 m/s² up the slope if friction and air resistance total 250 N.",
        {"F": 1850.9},
    ),
    (
        "A stone of mass 3 kg slides down a slope from rest. It covers 10 m in 4 s. The slope"
        " is inclined at 20° to the horizontal. Determine the frictional force on the stone.",
        {"f": 6.3054},
    ),
    (
        "A block is projected up a slope at 7 m/s. The slope is inclined at 25° and is "
        "smooth. How long does it take for the block to come to rest?",
        {"t": 1.6901},
    ),
    (
        "A 2 kg block is on a plane inclined at 30°. A force of 25 N directed up the plane "
        "acts on it. If μ = 0.3, calculate the acceleration of the block, and state its "
        "direction.",
        {"a": 5.0539},
    ),
    (
        "A car of mass 1400 kg is parked on a hill with a slope of 8 degrees. What is the "
        "friction force holding it in place?",
        {"f": 1909.5},
    ),
    (
        "A sack of mass 40 kg is prevented from sliding down a smooth ramp inclined at 22° by"
        " a horizontal force. How large is the force?",
        {"F": 158.38},
    ),
    (
        "A 10 kg box and a 6 kg box are tied together with a cord on a frictionless floor. "
        "You pull on the 10 kg box with a force of 48 N. How much tension is there in the "
        "cord?",
        {"T": 18.0, "a": 3.0},
    ),
    (
        "A tugboat... A van of mass 1800 kg tows a car of mass 1200 kg with a horizontal "
        "rope. The van's engine produces a driving force of 6 kN. The resistance forces are "
        "600 N on the van and 400 N on the car. Find the acceleration and the tension in the "
        "rope.",
        {"a": 1.6667, "T": 2400.0},
    ),
    (
        "Three blocks A, B and C of masses 1 kg, 2 kg and 3 kg are connected by strings on a "
        "smooth horizontal table in that order. A horizontal force of 12 N is applied to C. "
        "Find the tension in the string connecting A and B, and the tension in the string "
        "connecting B and C.",
        {"T1": 2.0, "T2": 6.0},
    ),
    (
        "A car towing a caravan brakes. The car has mass 1200 kg and the caravan has mass 800"
        " kg. The car's brakes provide 5000 N. Ignoring resistance, find the deceleration and"
        " the force in the coupling.",
        {"a": 2.5, "C": 2000.0},
    ),
    (
        "A force of 60 N pushes a 12 kg crate which is in contact with an 8 kg crate, both on"
        " a horizontal surface with μk = 0.2. Calculate the acceleration of the crates and "
        "the magnitude of the force the 12 kg crate exerts on the 8 kg crate.",
        {"a": 1.04, "C": 24.0},
    ),
    (
        "Four 1 kg blocks are in contact with each other in a row on a frictionless table and"
        " a 20 N force pushes the first. Find the force between the last two.",
        {"C": 5.0, "a": 5.0},
    ),
    (
        "A small box of mass 1 kg rests on a larger box of mass 4 kg. The larger box lies on "
        "a smooth table and is pulled by a horizontal force of 10 N. The coefficient of "
        "static friction between the boxes is 0.3. Find the friction force on the small box.",
        {"f": 2.0, "a": 2.0},
    ),
    (
        "A crate of mass 60 kg stands on the back of a lorry. The lorry accelerates from rest"
        " to 12 m/s in 8 s. Calculate the least coefficient of friction that stops the crate "
        "from slipping.",
        {"mu": 0.15306},
    ),
    (
        "A block of weight 30 N is held at rest against a rough vertical wall by a horizontal"
        " push. The coefficient of friction between the block and the wall is 0.6. Find the "
        "minimum push.",
        {"F": 50.0},
    ),
    (
        "A 2 kg block slides down a rough vertical wall at constant speed while being pressed"
        " against it by a horizontal force of 50 N. Find the coefficient of kinetic friction.",
        {"mu": 0.392},
    ),
    (
        "A 25 kg sign hangs from two cables attached to the ceiling at angles of 35° and 50° "
        "to the horizontal. Calculate the tension in both cables.",
        {"T1": 158.08, "T2": 201.46},
    ),
    (
        "A 12 kg weight is supported by two ropes, one horizontal and attached to a wall, the"
        " other making an angle of 45° with the ceiling. Find the tension in each rope.",
        {"T1": 117.6, "T2": 166.31},
    ),
    (
        "A chandelier of mass 14 kg hangs by a single vertical chain from the ceiling. What "
        "is the tension in the chain?",
        {"T": 137.2},
    ),
    (
        "A climber of mass 70 kg hangs at rest from the middle of a rope. Both halves of the "
        "rope are inclined at 12° to the horizontal. Find the tension.",
        {"T": 1649.7},
    ),
    (
        "Two masses, m1 = 5 kg and m2 = 8 kg, are hung over a frictionless, massless pulley. "
        "Find the acceleration and the tension in the rope.",
        {"a": 2.2615, "T": 60.308},
    ),
    (
        "A block of mass 5 kg on a smooth horizontal surface is pulled by a string that "
        "passes over a pulley and supports a 1 kg mass. What is the tension in the string and"
        " the acceleration of the block?",
        {"a": 1.6333, "T": 8.1667},
    ),
    (
        "In the figure, a 7.0 kg block on a rough incline of 37° is attached to a 5.0 kg "
        "hanging block by a light cord over a frictionless pulley. The coefficient of kinetic"
        " friction between block and incline is 0.10. If the hanging block is moving "
        "downward, find the acceleration.",
        {"a": 0.1864},
    ),
    (
        "A trolley of mass 1.2 kg on a level track is accelerated by a string over a pulley "
        "with a 0.3 kg mass hanging at the end. A friction force of 0.6 N acts on the "
        "trolley. Calculate the acceleration.",
        {"a": 1.56},
    ),
    (
        "Two particles of mass 3 kg and 4 kg hang at the ends of a string over a smooth "
        "pulley. The system starts from rest. How far has each particle moved after 2 s?",
        {"s": 2.8, "a": 1.4},
    ),
    (
        "Two loads, 6 kg on a slope at 30° and 2 kg hanging, are linked over a smooth pulley."
        " The slope is smooth. Calculate the acceleration of the system and state which way "
        "the 6 kg load moves.",
        {"a": 1.225},
    ),
    (
        "A man of mass 80 kg raises a load of 30 kg at a constant speed using a rope over a "
        "fixed pulley. Find the tension in the rope.",
        {"T": 294.0},
    ),
    (
        "A vertical spring of stiffness 250 N/m supports a hanging block at rest. The spring "
        "is extended by 9.8 cm. What is the mass of the block?",
        {"m": 2.5},
    ),
    (
        "A mass of 2 kg attached to a horizontal spring of stiffness 50 N/m rests on a smooth"
        " surface. The mass is pulled 8 cm to the right and let go. What is its initial "
        "acceleration? What is the period of its motion?",
        {"a": 2.0, "period": 1.2566},
    ),
    (
        "A 3 kg block on a rough horizontal surface (μ = 0.1) is attached to a spring of "
        "constant 200 N/m stretched by 5 cm and released. Find its initial acceleration.",
        {"a": 2.3533},
    ),
    (
        "A cardboard box full of books has a mass of 18 kg. Tom drags it along a horizontal "
        "corridor using a rope at 25° to the floor. The tension in the rope is 85 N and the "
        "box moves with constant speed. Work out the coefficient of friction.",
        {"mu": 0.54839},
    ),
    (
        "A stationary 1.8 kg block on a horizontal bench is struck so that it starts moving "
        "at 3.5 m/s. It stops after sliding 1.4 m. What was the size of the frictional force?",
        {"f": 7.875},
    ),
    (
        "The maximum driving force that the engine of a 1000 kg car can produce is 4000 N, "
        "and resistance is 800 N. What is the car's maximum acceleration on a flat road?",
        {"a": 3.2},
    ),
    (
        "A 9 kg block is pulled by a horizontal rope over a rough surface. When the tension "
        "is 45 N the block accelerates at 2 m/s². Find the frictional force, and hence the "
        "coefficient of friction.",
        {"f": 27.0, "mu": 0.30612},
    ),
    (
        "A trolley of mass 24 kg is pushed with a force of 50 N directed at 35° below the "
        "horizontal. Resistances to motion amount to 15 N. Find the acceleration of the "
        "trolley and the normal reaction of the ground.",
        {"a": 1.0816, "N": 263.88},
    ),
    (
        "A 40 kg child is in an elevator. Calculate the normal force on the child if the "
        "elevator is (i) at rest, (ii) accelerating upwards at 1.8 m/s², (iii) accelerating "
        "downwards at 1.8 m/s².",
        {"a": 392.0, "b": 464.0, "c": 320.0},
    ),
    (
        "A lift moves upwards with a deceleration of 2 m/s². Inside is a 30 kg box. Find the "
        "reaction on the box from the floor.",
        {"N": 234.0},
    ),
    (
        "The cable of a 1000 kg lift can bear a maximum tension of 12500 N. What is the "
        "greatest upward acceleration of the lift?",
        {"a": 2.7},
    ),
    (
        "A mass of 3 kg is pulled upwards by a string with a force of 45 N. Air resistance is"
        " 6 N. Find the acceleration.",
        {"a": 3.2},
    ),
    (
        "A ball of mass 0.6 kg is falling at a steady speed. What is the air resistance on "
        "the ball?",
        {"R": 5.88},
    ),
    (
        "A stunt performer of mass 78 kg slides down a vertical rope, which exerts an upward "
        "friction force of 600 N on her. Find her downward acceleration.",
        {"a": 2.1077},
    ),
    (
        "A block of mass 12 kg is held stationary on a frictionless slope of 28° by a rope "
        "parallel to the slope. The rope is attached to a wall at the top. Find the tension "
        "in the rope and the normal force on the block. If the rope is cut, what is the "
        "acceleration of the block?",
        {"T": 55.21, "N": 103.83},
    ),
    (
        "A sledge slides from rest down a hill of slope 11°. After 6 s it is moving at 7.5 "
        "m/s. Find the coefficient of friction.",
        {"mu": 0.064442},
    ),
    (
        "What is the maximum acceleration down the slope of a 3 kg cart on a frictionless "
        "ramp of 50°?",
        {"a": 7.5072},
    ),
    (
        "A piano of mass 180 kg slides down a ramp inclined at 19° and is kept from "
        "accelerating by a man who pushes back on it parallel to the incline. The effective "
        "coefficient of kinetic friction is 0.1. Find the force exerted by the man.",
        {"F": 407.51},
    ),
    (
        "A rough plane is inclined at arctan(5/12) to the horizontal. A block of mass 13 kg "
        "slides down it at constant speed. Find the frictional force acting on the block and "
        "the coefficient of friction.",
        {"f": 49.0, "mu": 0.41667},
    ),
    (
        "A block of mass 6 kg is pulled up a line of greatest slope of a plane inclined at "
        "30° by a force of 50 N parallel to the plane. The coefficient of friction is 0.25. "
        "The block starts from rest. Find the speed of the block after it has moved 4 m.",
        {"v": 3.2392},
    ),
    (
        "Two boxes of masses 8 kg and 12 kg joined by a light rope are pulled with constant "
        "velocity along a rough horizontal floor (μ = 0.25) by a horizontal force applied to "
        "the 12 kg box. Find the applied force and the tension in the rope.",
        {"F": 49.0, "T": 19.6},
    ),
    (
        "A 3 kg block and a 2 kg block are connected by a string on a rough 30° incline with "
        "the 3 kg block higher up. A force of 60 N parallel to the incline pulls the 3 kg "
        "block up. The coefficient of friction is 0.2 for both. Find the acceleration and the"
        " tension.",
        {"a": 5.4026, "T": 24.0},
    ),
    (
        "A toy train has an engine of mass 0.8 kg and two carriages of mass 0.3 kg each. The "
        "engine pulls with 2.1 N on a frictionless track. What is the acceleration of the "
        "train?",
        {"a": 1.5},
    ),
    (
        "Three boxes with masses 4 kg, 3 kg and 1 kg are pushed along a frictionless surface "
        "by a horizontal force of 24 N acting on the 4 kg box. The boxes are in contact. Find"
        " the contact force between the 3 kg box and the 1 kg box.",
        {"C": 3.0, "a": 3.0},
    ),
    (
        "A 1.0 kg book and a 2.0 kg book sit side by side on a table where μ = 0.4. You push "
        "the 1.0 kg book against the other with 18 N. Find the acceleration and the force "
        "between the books.",
        {"a": 2.08, "C": 12.0},
    ),
    (
        "A 4 kg block sits on top of an 8 kg block. The 8 kg block is on a frictionless "
        "surface. The coefficient of static friction between the blocks is 0.35. A horizontal"
        " force F is applied to the 4 kg block. Find the maximum F so that both blocks move "
        "together.",
        {"F": 20.58},
    ),
    (
        "A laptop rests on a car's dashboard. The car accelerates at 3.2 m/s². What minimum "
        "coefficient of static friction keeps the laptop from sliding?",
        {"mu": 0.32653},
    ),
    (
        "A 0.5 kg brush is pushed against a wall with a horizontal force of 9 N. The "
        "coefficient of static friction is 0.6. Does the brush slip? Find the friction force.",
        {"f": 4.9},
    ),
    (
        "A 50 N weight is held up by two strings making angles of 30° and 45° with the "
        "ceiling. Find the tension in each string.",
        {"T1": 36.603, "T2": 44.829},
    ),
    (
        "A picture frame of weight 24 N hangs from a hook by a cord whose two sections make "
        "an angle of 100° with each other. Find the tension in the cord.",
        {"T": 18.669},
    ),
    (
        "A 15 kg speaker is hung by two cables. One makes an angle of 20° with the vertical, "
        "the other 40° with the vertical. Find the tensions.",
        {"T1": 109.11, "T2": 58.055},
    ),
    (
        "Two unequal weights of 20 N and 30 N hang from a cord over a pulley. Find their "
        "acceleration and the tension in the cord.",
        {"a": 1.96, "T": 24.0},
    ),
    (
        "A mass M = 4 kg on a horizontal frictionless surface is attached by a string over a "
        "pulley to a mass m = 1 kg which hangs vertically. How far does the hanging mass fall"
        " in the first 0.5 s after release?",
        {"s": 0.245},
    ),
    (
        "A 9 kg block sits on a 30° incline with μk = 0.15 and is connected via a pulley to a"
        " hanging 8 kg block. The system is released from rest and the 8 kg block falls. What"
        " is its speed after falling 1.5 m?",
        {"v": 2.0077},
    ),
    (
        "Particles A (3 kg) and B (2 kg) are connected by a light string which passes over a "
        "smooth pulley at the top of a smooth plane inclined at 30°. A lies on the plane and "
        "B hangs freely. Find the tension in the string and the acceleration of the "
        "particles.",
        {"a": 0.98, "T": 17.64},
    ),
    (
        "A sack of flour of mass 25 kg is lifted at an acceleration of 0.4 m/s² by a workman "
        "pulling a rope over a pulley. What force does the workman use?",
        {"F": 255.0},
    ),
    (
        "A block of mass 6 kg on a rough table is attached to hanging masses of 5 kg and 2 kg"
        " on opposite sides by strings over pulleys at the two edges. The coefficient of "
        "friction is 0.2. Find the acceleration.",
        {"a": 1.3569},
    ),
    (
        "A 2.4 kg object hung from a spring makes it 6.0 cm longer. Find the spring's force "
        "constant.",
        {"k": 392.0},
    ),
    (
        "Two identical springs, each of stiffness 100 N/m, hang side by side from a beam and "
        "together support a 5 kg mass. How far does each stretch?",
        {"x": 0.245},
    ),
    (
        "A 65 N horizontal force is applied to an 11 kg object at rest on a level floor. The "
        "coefficient of static friction is 0.7 and the coefficient of kinetic friction is "
        "0.5. What is the acceleration of the object?",
        {"a": 0.0},
    ),
    (
        "A hammer... A man applies a force of 180 N at 60° to the vertical to pull a 20 kg "
        "trunk over a floor with μ = 0.3. Find the acceleration.",
        {"a": 6.2042},
    ),
    (
        "A 6 kg mass is pulled by a 20 N force to the east and an 8 N force to the west on a "
        "frictionless table. What is the acceleration?",
        {"a": 2.0},
    ),
    (
        "A block of mass 2 kg is pulled with a force of 10 N along a horizontal surface. It "
        "starts from rest and after 3 seconds its speed is 9 m/s. Find the frictional force.",
        {"f": 4.0},
    ),
    (
        "A 5 kg box slides across a rough floor. Its speed falls from 6 m/s to 2 m/s in a "
        "distance of 8 m. Find the coefficient of friction.",
        {"mu": 0.20408},
    ),
    (
        "The scale in a lift shows 65 kg for a man whose mass is actually 60 kg. What is the "
        "acceleration of the lift?",
        {"a": 0.81667},
    ),
    (
        "A 500 kg lift carries three people of total mass 210 kg. The lift accelerates "
        "upwards at 1 m/s². Find the tension in the cable.",
        {"T": 7668.0},
    ),
    (
        "A 3 kg weight is on the end of a rope. The rope is used to lower the weight so that "
        "it slows down at 2 m/s². Find the tension in the rope.",
        {"T": 35.4},
    ),
    (
        "A model aeroplane... A drone of mass 1.5 kg hovers at rest in the air. What upward "
        "thrust do its rotors provide?",
        {"F": 14.7},
    ),
    (
        "A 2 kg object is thrown vertically upwards at 15 m/s. How high does it go?",
        {"s": 11.48},
    ),
    (
        "A 5 kg block rests on a 20° incline with μs = 0.5 and μk = 0.3. What is its acceleration?",
        {"a": 0.0},
    ),
    (
        "A block with an initial speed of 3 m/s slides down a rough incline of 20°, and comes"
        " to rest after 2.5 m. Find the coefficient of kinetic friction.",
        {"mu": 0.55943},
    ),
    (
        "A 25 kg suitcase is dragged up a ramp of 10° at constant speed by a strap that is "
        "parallel to the ramp and has a tension of 90 N. Find the frictional force on the "
        "suitcase.",
        {"f": 47.456},
    ),
    (
        "A crate of mass 50 kg is lowered down a slope of 30° at constant speed using a rope "
        "parallel to the slope. The coefficient of friction is 0.3. Find the tension in the "
        "rope.",
        {"T": 117.69},
    ),
    (
        "A 4 kg block is pushed up a slope of 25° by a force of 60 N acting horizontally. μ ="
        " 0.2. Find the acceleration.",
        {"a": 6.4087},
    ),
    (
        "A 10 kg block on a 30° slope is connected to a wall at the top by a rope parallel to"
        " the slope. The slope is smooth. Find the tension and the normal force.",
        {"T": 49.0, "N": 84.87},
    ),
    (
        "Three trucks A, B, C, each of mass 2000 kg, are coupled together and pulled along a "
        "smooth track by a force of 3000 N acting on C. Find the tension in the coupling "
        "between A and B.",
        {"T": 1000.0},
    ),
    (
        "A 4 kg block and a 2 kg block are joined by a string. The 4 kg block rests on a "
        "table and the 2 kg block is pulled horizontally with 18 N along the table. No "
        "friction. Find the tension.",
        {"T": 12.0},
    ),
    (
        "A 3 kg block and a 7 kg block are pushed together along a rough floor by a 50 N "
        "force on the 3 kg block. The friction force on the 3 kg block is 5 N and on the 7 kg"
        " block is 10 N. Find the acceleration and the contact force.",
        {"a": 3.5, "C": 34.5},
    ),
    (
        "A 6 kg crate is on top of a 14 kg crate, on ice. The coefficient of static friction "
        "between the crates is 0.5. The lower crate is pulled with a force of 60 N. What is "
        "the acceleration of the crates?",
        {"a": 3.0},
    ),
    (
        "A 2 kg book is pushed against a wall by a force of 40 N directed horizontally. If "
        "the coefficient of kinetic friction is 0.3 and the book slides down the wall, find "
        "its acceleration.",
        {"a": 3.8},
    ),
    (
        "A load of 200 N hangs from two ropes of equal length that make an angle of 60° with "
        "each other. Find the tension in each rope.",
        {"T": 115.47},
    ),
    (
        "A 12 kg block on a rough table is connected by a light string over a pulley to a 5 "
        "kg block. The 5 kg block is hanging. The string is parallel to the table. The "
        "coefficient of static friction is 0.45. Will the blocks move, and what is the "
        "tension in the string?",
        {"T": 49.0},
    ),
    (
        "A block of mass 4 kg lies on a horizontal table with coefficient of friction 0.2 and"
        " a 3 kg block hangs from a string over a pulley. A 10 N force pulls the 4 kg block "
        "away from the pulley. Find the acceleration.",
        {"a": 1.6514},
    ),
    (
        "A 5 kg block on a smooth 30° slope and a 5 kg block on a rough 30° slope with μ = "
        "0.2 are connected over a pulley at the top. Find the acceleration.",
        {"a": 0.0},
    ),
    (
        "A 2 kg block on a table is attached by a string over a pulley to a 1 kg block "
        "hanging. The string breaks after 2 s. Find the acceleration before the string "
        "breaks.",
        {"a": 3.2667},
    ),
    (
        "A 10 N weight stretches a spring by 5 cm. What is the spring constant?",
        {"k": 200.0},
    ),
    (
        "A block weighs 80 N. A horizontal force of 20 N just makes it slide. What is the "
        "coefficient of static friction?",
        {"mu": 0.25},
    ),
    (
        "A rope pulls a 20 kg box at 30° above the horizontal with 100 N. A second person "
        "pushes from behind with a horizontal force of 40 N. The floor is frictionless. Find "
        "the acceleration.",
        {"a": 6.3301},
    ),
    (
        "A 1500 kg car moves at 20 m/s. Its engine provides 3000 N and the drag is 1200 N. "
        "Find its acceleration and its speed 5 s later.",
        {"a": 1.2, "v": 26.0},
    ),
    (
        "A wooden crate, mass 32 kg, is hauled over a concrete yard by a horizontal chain. If"
        " the chain tension is 180 N and μk = 0.42, find the crate's acceleration.",
        {"a": 1.509},
    ),
    (
        "Determine the horizontal force required to give a 7 kg block an acceleration of 1.5 "
        "m/s² across a surface where the coefficient of kinetic friction is 0.3.",
        {"F": 31.08},
    ),
    (
        "An aeroplane of mass 3000 kg lands at 50 m/s and comes to a stop after 400 m of "
        "runway. What constant retarding force acts on it?",
        {"F": 9375.0},
    ),
    (
        "Anna, whose mass is 52 kg, rides in an elevator which accelerates downward at 1.6 "
        "m/s². How large is the normal force on her?",
        {"N": 426.4},
    ),
    (
        "A lift of mass 900 kg moves down with a retardation of 2 m/s². What is the tension "
        "in its cable?",
        {"T": 10620.0},
    ),
    (
        "A fish of mass 2 kg is pulled straight up by a fishing line with an acceleration of "
        "3 m/s². Find the tension in the line.",
        {"T": 25.6},
    ),
    (
        "A 1.2 kg firework is propelled vertically upwards by a thrust of 20 N. There is a "
        "drag of 2 N. What is its acceleration?",
        {"a": 5.2},
    ),
    (
        "A 900 kg lift... no: a 90 kg climber abseils down a rope with constant speed. What "
        "is the tension in the rope?",
        {"T": 882.0},
    ),
    (
        "A 0.75 kg tin slides down a shelf tilted at 27°. The coefficient of kinetic friction"
        " is 0.2. What is the tin's acceleration?",
        {"a": 2.7027},
    ),
    (
        "A trunk of mass 45 kg is pushed up a 14° ramp by a force of 200 N directed along the"
        " ramp. Its acceleration is 0.6 m/s². Find the coefficient of kinetic friction.",
        {"mu": 0.15497},
    ),
    (
        "An ice cube is set sliding up a frictionless incline of 16° with speed 2.8 m/s. How "
        "far does it slide before stopping, and how long does this take?",
        {"s": 1.4512, "t": 1.0366},
    ),
    (
        "A 60 kg skier is towed at a steady speed up a 15° slope by a cable parallel to the "
        "slope. The coefficient of friction is 0.06. Calculate the pull of the cable.",
        {"F": 186.26},
    ),
    (
        "A parcel of mass 3 kg rests on a ramp at 18° to the horizontal. Find the size of the"
        " friction force and of the normal force.",
        {"f": 9.0851, "N": 27.961},
    ),
    (
        "A block of mass 8 kg is held on a smooth 35° slope by a rope which makes an angle of"
        " 20° with the slope. Find the tension in the rope and the normal reaction.",
        {"T": 47.854, "N": 47.854},
    ),
    (
        "A 1600 kg car is towing a 700 kg caravan. When the brakes are applied, a braking "
        "force of 4600 N acts on the car. Neglect other resistances. Find the deceleration "
        "and the force in the tow-bar.",
        {"a": 2.0, "C": 1400.0},
    ),
    (
        "Sledge A (20 kg) is tied behind sledge B (30 kg). A horse pulls B with a horizontal "
        "force of 150 N over flat ice. Friction is negligible. Find the tension in the rope "
        "joining the sledges.",
        {"T": 60.0},
    ),
    (
        "Two wagons with masses 5 t and 8 t are coupled and pulled along a level track by an "
        "engine that exerts 26 kN on the 8 t wagon. Find the tension in the coupling between "
        "the wagons.",
        {"T": 10000.0},
    ),
    (
        "Two books, 1.5 kg and 0.5 kg, lie next to each other on a smooth table and touch. A "
        "6 N force pushes the 1.5 kg book towards the 0.5 kg book. What is the acceleration, "
        "and what is the contact force?",
        {"a": 3.0, "C": 1.5},
    ),
    (
        "A 1 kg tray is on top of a 3 kg trolley on a smooth floor. The coefficient of static"
        " friction between tray and trolley is 0.2. What is the largest horizontal force that"
        " can act on the trolley without the tray slipping?",
        {"F": 7.84},
    ),
    (
        "A vase stands on the back of a pickup truck. The truck speeds up at 2.5 m/s². What "
        "is the minimum coefficient of static friction needed so that the vase does not "
        "slide?",
        {"mu": 0.2551},
    ),
    (
        "A worker holds a 6 kg tile against a vertical wall by pushing horizontally with 150 "
        "N. What is the least coefficient of static friction for the tile to stay in place?",
        {"mu": 0.392},
    ),
    (
        "A lamp of mass 5 kg is suspended from the ceiling by two chains of equal length. "
        "Each chain is inclined at 55° to the horizontal. Find the tension in the chains.",
        {"T": 29.909},
    ),
    (
        "A 9 kg birdcage hangs from two wires. The left wire makes an angle of 25° with the "
        "horizontal and the right wire makes an angle of 60° with the horizontal. What are "
        "the tensions?",
        {"T1": 44.268, "T2": 80.242},
    ),
    (
        "A 0.9 kg mass and a 1.1 kg mass are suspended by a thin cord from a light "
        "frictionless pulley. How long does the heavier mass need to descend 1.8 m from rest?",
        {"t": 1.9166},
    ),
    (
        "A crate of mass 15 kg on a horizontal loading dock is joined by a rope over a pulley"
        " to a hanging crate of mass 10 kg. The coefficient of kinetic friction is 0.4. "
        "Determine the acceleration of the crates and the rope tension.",
        {"a": 1.568, "T": 82.32},
    ),
    (
        "Blocks of 2 kg and 3 kg lie on opposite sides of a smooth wedge with angles of 60° "
        "and 30°, respectively, joined by a string over a pulley at the top. Find the "
        "acceleration.",
        {"a": 0.45482},
    ),
    (
        "A 7 kg block on a slope inclined at 35° is attached to a string that passes over a "
        "pulley to a hanging 3 kg block. The 7 kg block slides down the slope at constant "
        "speed. What is the coefficient of kinetic friction?",
        {"mu": 0.17702},
    ),
    (
        "A 1.2 kg block on a frictionless 20° ramp is held by a spring attached to the top of"
        " the ramp. The spring is stretched 3 cm. Find the spring constant.",
        {"k": 134.07},
    ),
)

#: Structure and vocabulary: lists of parts, letters, who pulls whom, changes from part to part.
STRUCTURE: tuple[tuple[str, dict[str, float]], ...] = (
    (
        "A 24 kg child sits on a 6 kg toboggan. Her dad pulls the toboggan along flat snow with a"
        " horizontal rope, and the tension in the rope is 75 N. The snow gives a friction force "
        "of 30 N. How quickly do the child and toboggan speed up?",
        {"a": 1.5},
    ),
    (
        "Three crates touch each other in a line on a frictionless warehouse floor. From left to "
        "right their masses are 10 kg, 20 kg and 30 kg. A forklift pushes the 10 kg crate to the "
        "right with 180 N. Work out\n1. the acceleration\n2. the force the 10 kg crate exerts on "
        "the 20 kg crate\n3. the force the 20 kg crate exerts on the 30 kg crate",
        {"a": 3.0, "C1": 150.0, "C2": 90.0},
    ),
    (
        "A 1500 kg car tows a 700 kg caravan with a light rigid tow bar. The engine provides a "
        "driving force of 5200 N. The resistances are 500 N on the car and 300 N on the caravan. "
        "\nPart A: Find the acceleration.\nPart B: Find the force in the tow bar.\nPart C: The car "
        "starts from rest. How long does it take to reach 20 m/s?",
        {"a": 2.0, "T": 1700.0, "t": 10.0},
    ),
    (
        "A 9.0 kg box is pulled across the floor by a rope at 25° above the horizontal. The "
        "tension is 50 N and friction pulls back on the box with a force of 18 N. Find the "
        "acceleration of the box and the normal force from the floor.",
        {"a": 3.035, "N": 67.069},
    ),
    (
        "A lorry of mass 8 tonnes is moving at 54 km/h when the driver brakes. It stops in 45 m. "
        "Calculate the average braking force.",
        {"F": 20000.0},
    ),
    (
        "A 2200 lb (1000 kg) car travelling at 60 mph (26.8 m/s) brakes to a halt in 50 m on a "
        "level road. What average braking force is needed?",
        {"F": 7182.4},
    ),
    (
        "Two boxes are connected by a cord. The 12 kg box lies on a horizontal table; the cord "
        "passes over a frictionless pulley and the 5 kg box hangs from its other end. When "
        "released the 12 kg box accelerates at 1.8 m/s². Calculate the tension in the cord and "
        "the frictional force on the 12 kg box.",
        {"T": 40.0, "f": 18.4},
    ),
    (
        "A gardener pushes a lawnmower of mass 16 kg with a force of 70 N directed along the "
        "handle, which makes an angle of 35° with the horizontal ground. The mower moves at a "
        "constant speed. Find the resistance to motion and the normal reaction of the ground.",
        {"R": 57.341, "N": 196.95},
    ),
    (
        "A train consists of an engine of mass 60 tonnes and two coaches of mass 20 tonnes each. "
        "The resistance to motion is 100 N per tonne for each of them. The engine exerts a "
        "driving force of 80 kN. Find the acceleration of the train and the tension in each "
        "coupling.",
        {"a": 0.7, "T1": 16000.0, "T2": 32000.0},
    ),
    (
        "Two buckets of paint, one 3.5 kg and the other 2.5 kg, hang one below the other: the "
        "lighter bucket is tied by a cord to the bottom of the heavier one, and the heavier one "
        "is held by another cord. A painter pulls the upper cord so that both buckets rise with "
        "an acceleration of 0.9 m/s². Find the tension in each cord.",
        {"T1": 26.75, "T2": 64.2},
    ),
    (
        "A wedge has a rough left side sloping at 35° and a rough right side sloping at 50°. A 6 "
        "kg block on the left side is tied by a cord over a pulley at the top to a 9 kg block on "
        "the right side. The coefficient of kinetic friction on both sides is 0.1. The blocks are"
        " moving, the 9 kg one going down. Calculate their acceleration.",
        {"a": 1.5569},
    ),
    (
        "Particles P and Q have masses 0.6 kg and 0.4 kg and are attached to the ends of a light "
        "string passing over a smooth peg. P is released from rest 1.2 m above the ground. Find "
        "(a) the acceleration of P, (b) the speed with which P hits the ground, (c) the total "
        "height that Q rises above its starting point given that it does not reach the peg.",
        {"a": 1.96, "v": 2.1689, "h": 1.44},
    ),
    (
        "A sledge of mass 40 kg is pulled along horizontal ground by a rope with tension 90 N. "
        "The rope is horizontal and there is a constant resistance of 60 N.\na) Find the "
        "acceleration.\nb) After the sledge has reached 3 m/s the rope snaps. How far does the "
        "sledge travel after this before it stops?",
        {"a": 0.75, "s": 3.0},
    ),
    (
        "A 7 kg block is held at rest on a 28° incline by friction. How big is the friction "
        "force, and what is the smallest coefficient of static friction that allows this?",
        {"f": 32.206, "mu": 0.53171},
    ),
    (
        "How large a horizontal force F must be applied to a 14 kg crate on a floor with μs = "
        "0.55 and μk = 0.40 to (a) just start it moving (b) keep it moving at a constant "
        "velocity?",
        {"Fa": 75.46, "Fb": 54.88},
    ),
    (
        "A child of mass 30 kg on a sled of mass 5 kg slides down a hill at an angle of 20°. If "
        "friction can be neglected, what is the acceleration? If instead μ = 0.10, what is the "
        "acceleration?",
        {"a1": 3.3518, "a2": 2.4309},
    ),
    (
        "A 3.0 kg box and a 5.0 kg box hang on either side of a frictionless pulley, connected by"
        " a massless cord. The boxes are released from rest. How far does the heavier one fall in"
        " 1.2 s?",
        {"s": 1.764},
    ),
    (
        "A stone of mass 0.2 kg is dropped and falls through water with an acceleration of 6.5 "
        "m/s². What resistance does the water exert?",
        {"R": 0.66},
    ),
    (
        "3. A 1.5-kg block A and a 2.5-kg block B are in contact on a horizontal surface with a "
        "coefficient of kinetic friction of 0.18. A horizontal force of 22 N is exerted on A, in "
        "the direction of B.\n   (a) Draw a free-body diagram for each block.\n   (b) What is the "
        "acceleration of the system?\n   (c) What is the magnitude of the force that block A "
        "exerts on block B?",
        {"a": 3.736, "C": 13.75},
    ),
    (
        "Your friend's car has a dead battery. You push the car (mass 1300 kg) from rest along a "
        "flat street with a force of 420 N, and rolling friction is 160 N. (a) what's the "
        "acceleration (b) how far do you have to push it until it's going 2.0 m/s?",
        {"a": 0.2, "s": 10.0},
    ),
    (
        "Two masses of 6.0 kg and 9.0 kg hang from a light rope that runs over a frictionless "
        "pulley. If the lighter mass is initially on the floor and the heavier mass is 1.5 m "
        "above the floor, find the speed of the heavier mass just before it hits the floor.",
        {"v": 2.4249},
    ),
    (
        "A person of weight 686 N stands on a scale in a lift. The scale shows 750 N. Which way "
        "is the lift accelerating and what is the size of the acceleration?",
        {"a": 0.91429},
    ),
    (
        "A car of mass 950 kg is climbing a hill at a steady 15 m/s. The hill slopes at 6° and "
        "resistive forces come to 380 N. How large is the driving force?",
        {"F": 1353.2},
    ),
    (
        "Block A (2.0 kg) hangs by a cord from block B (3.0 kg). Block B hangs by a second cord "
        "from the ceiling of an elevator. The elevator is at rest. Determine the tension in each "
        "cord.",
        {"T1": 19.6, "T2": 49.0},
    ),
    (
        "A 15 kg suitcase is pulled along the floor of an airport with a strap which makes an "
        "angle of 40° above the horizontal. The suitcase moves at constant velocity while the "
        "pull on the strap is 60 N. Find the frictional force and the normal force acting on the "
        "suitcase.",
        {"f": 45.963, "N": 108.43},
    ),
    (
        "A box of books weighing 300 N is shoved across the floor of an apartment by a force of "
        "400 N exerted downward at an angle of 35.2° below the horizontal. If the coefficient of "
        "kinetic friction between box and floor is 0.570, how long does it take to move the box "
        "4.00 m, starting from rest?",
        {"t": 3.1661},
    ),
    (
        "A 5.0 kg block and a 4.0 kg block are connected by a rope over a pulley. The 5.0 kg "
        "block is on a 37° incline and the 4.0 kg block hangs. There is no friction. Which way "
        "does the system move, and with what acceleration?",
        {"a": 1.079},
    ),
    (
        "A 20 kg mass rests on a floor. A rope attached to it goes straight up and pulls with 120"
        " N. What is the normal force of the floor on the mass?",
        {"N": 76.0},
    ),
    (
        "Two people push a stalled car of mass 900 kg, each with a force of 250 N in the same "
        "direction. Friction is 140 N. What is the car's acceleration?",
        {"a": 0.4},
    ),
    (
        "A crane lowers a 400 kg beam at a constant speed of 0.5 m/s, then brings it to rest with"
        " a deceleration of 0.8 m/s². What is the tension in the cable (a) during the steady "
        "descent (b) while the beam is slowing down?",
        {"a": 3920.0, "b": 4240.0},
    ),
    (
        "Blocks A, B and C with masses 1 kg, 2 kg and 3 kg are pulled along a smooth floor, "
        "joined by strings in that order. The pulling force is 24 N applied to C. Find T1 between"
        " A and B and T2 between B and C.",
        {"T1": 4.0, "T2": 12.0},
    ),
    (
        "The system shown consists of m1 = 4.0 kg on a frictionless table connected by a cord "
        "over a pulley to m2 = 1.0 kg hanging. Determine the acceleration of m1 and the tension "
        "in the cord.",
        {"a": 1.96, "T": 7.84},
    ),
    (
        "A 6 kg box rests on a rough ramp of angle θ. The angle is increased until the box slips "
        "at θ = 27°. (a) Find μs. (b) If μk = 0.35, find the acceleration of the box once it is "
        "sliding.",
        {"mu": 0.50953, "a": 1.393},
    ),
    (
        "Ben (55 kg) is standing on a scale in an elevator that is moving downward and coming to "
        "a stop with a deceleration of 1.6 m/s². What does the scale say in newtons?",
        {"N": 627.0},
    ),
    (
        "A 3 kg box on a frictionless 30° incline is connected by a cord over a pulley to a "
        "hanging 2 kg box. How much would the hanging mass have to be for the system to be in "
        "equilibrium?",
        {"m": 1.5},
    ),
    (
        "A 4 kg block slides across a floor at 8 m/s and hits a rough patch where μk = 0.4. How "
        "far does it slide into the patch before stopping?",
        {"s": 8.1633},
    ),
    (
        "In the lab, a glider of mass 0.30 kg on a frictionless air track is connected by a "
        "thread, which goes over a light pulley, to a hanger of mass 0.050 kg. How big is the "
        "glider's acceleration, and how big is the tension in the thread while it accelerates?",
        {"a": 1.4, "T": 0.42},
    ),
    (
        "A van of mass 2500 kg has a driving force of 7000 N and experiences a total resistance "
        "of 2000 N. (i) Work out the resultant force on the van. (ii) Hence work out its "
        "acceleration. (iii) How long would it take to go from 0 to 20 m/s?",
        {"F": 5000.0, "a": 2.0, "t": 10.0},
    ),
    (
        "A block of mass 8 kg sits on top of a block of mass 12 kg on a frictionless table. The "
        "static friction coefficient between them is 0.3. (a) What maximum horizontal force can "
        "be applied to the lower block such that the two move together? (b) What is the "
        "acceleration at that point?",
        {"F": 58.8, "a": 2.94},
    ),
    (
        "Two railway wagons, 12 t and 8 t, are coupled together and pushed by a shunting engine "
        "with a force of 15 kN acting on the 12 t wagon. Friction is negligible. Find the "
        "acceleration of the wagons and the force in the coupling between them.",
        {"a": 0.75, "C": 6000.0},
    ),
    (
        "A cyclist and her bicycle together have mass 70 kg. She stops pedalling and coasts to "
        "rest from 8.0 m/s in 64 m on a level road. What is the average resistive force?",
        {"R": 35.0},
    ),
    (
        "A passenger whose mass is 80 kg is in a lift. Find the force the floor of the lift "
        "exerts on the passenger if the lift is (1) going up at constant 3 m/s, (2) going up and "
        "speeding up at 1.5 m/s², (3) going down and slowing down at 1.5 m/s².",
        {"1": 784.0, "2": 904.0, "3": 904.0},
    ),
    (
        "A tug pulls a barge of mass 40 000 kg with a horizontal cable. The barge accelerates at "
        "0.05 m/s² and the water resistance is 1500 N. What is the tension in the cable?",
        {"T": 3500.0},
    ),
    (
        "The coefficient of static friction between a crate and the floor is 0.6 and the crate "
        "has a mass of 30 kg. Will a horizontal force of 150 N move the crate? What is the "
        "friction force on it?",
        {"f": 150.0},
    ),
    (
        "A lorry pulls two trailers. The lorry has mass 6000 kg, the first trailer 4000 kg and "
        "the second trailer 2000 kg. The driving force is 18 000 N. Ignoring resistances, find "
        "the acceleration and the tension in each tow bar.",
        {"a": 1.5, "T1": 9000.0, "T2": 3000.0},
    ),
    (
        "Two crates, 5.0 kg and 9.0 kg, are next to each other on a frictionless floor. If you "
        "push the 9.0 kg crate with 42 N toward the other one, how hard do the crates push on "
        "each other?",
        {"C": 15.0},
    ),
    (
        "A man of mass 70 kg stands on a weighing scale in a lift which descends with a downward "
        "acceleration of 1.8 m/s². What reading (in N) does the scale give?",
        {"N": 560.0},
    ),
    (
        "A trolley of mass 25 kg is pulled along the ground by a horizontal force. The trolley "
        "moves at a constant speed of 2 m/s and the resistance to motion is 35 N. a) What is the "
        "size of the pulling force? b) The pulling force is increased to 60 N. What acceleration "
        "does this produce?",
        {"F": 35.0, "a": 1.0},
    ),
    (
        "A 5.0 kg block is pulled at constant speed up a frictionless plane inclined at 30° by a "
        "string parallel to the plane. (a) What is the tension in the string? (b) The string is "
        "cut. What is the acceleration of the block?",
        {"T": 24.5, "a": 4.9},
    ),
    (
        "How much force does a tennis player... no, a hockey player need to push a 0.5 kg puck "
        "with so that it accelerates at 12 m/s^2 across frictionless ice?",
        {"F": 6.0},
    ),
    (
        "A wooden block (mass 200 g) is pulled along a bench by a newton meter which reads 0.90 "
        "N. The block moves at a constant speed. Find (a) the frictional force and (b) the "
        "coefficient of friction.",
        {"f": 0.9, "mu": 0.45918},
    ),
    (
        "Two blocks, A (mass 4 kg) and B (mass 6 kg), are attached by a light rod and slide down "
        "a plane inclined at 25°. The coefficient of friction for both is 0.2. Find their "
        "acceleration.",
        {"a": 2.3653},
    ),
    (
        "Block A of mass 5 kg lies on a smooth horizontal table 0.8 m from a pulley at the edge, "
        "and is connected by a light string over the pulley to block B of mass 2 kg which hangs. "
        "The blocks are released from rest. After what time does A reach the pulley, and with "
        "what speed?",
        {"t": 0.75593, "v": 2.1166},
    ),
    (
        "A plane of mass 60 tonnes needs to reach 70 m/s to take off. Its engines provide a total"
        " thrust of 180 kN. Ignoring resistance, what length of runway does it need?",
        {"s": 816.67},
    ),
    (
        "A 100 N crate rests on a floor. A person pushes down on it with a vertical force of 40 "
        "N. What is the normal force?",
        {"N": 140.0},
    ),
    (
        "Two people are having a tug of war. One pulls a 10 kg box on a smooth floor left with 80"
        " N, the other pulls it right with 95 N. What's the acceleration of the box?",
        {"a": 1.5},
    ),
    (
        "Three blocks of masses 2 kg, 3 kg and 4 kg are connected in this order with light ropes."
        " The 4 kg block is pulled vertically upward by a force of 120 N, the other blocks "
        "hanging below it. Find the acceleration of the system and the tensions in the two ropes.",
        {"a": 3.5333, "T1": 26.667, "T2": 66.667},
    ),
    (
        "A heavy box of mass 40 kg rests on a trolley of mass 10 kg. The trolley is pulled with "
        "100 N along a smooth floor and the box does not slide. Find the acceleration and the "
        "friction force on the box.",
        {"a": 2.0, "f": 80.0},
    ),
    (
        "A 4 kg block and a 2 kg block hang over a frictionless pulley. In addition, a downward "
        "force of 10 N is applied to the 2 kg block. Find the acceleration of the system.",
        {"a": 1.6},
    ),
    (
        "A car of mass 1200 kg experiences a resistance equal to one tenth of its weight. The "
        "driving force is 3000 N. Find its acceleration on a level road.",
        {"a": 1.52},
    ),
    (
        "A 2 kg book is pressed against the ceiling by a vertical force of 35 N. What is the "
        "normal force from the ceiling on the book?",
        {"N": 15.4},
    ),
    (
        "A block of mass 3 kg is pulled along a smooth table by a string that goes over a pulley "
        "at the edge of the table. The other end of the string is pulled down by hand with a "
        "constant force of 12 N. Find the acceleration of the block.",
        {"a": 4.0},
    ),
    (
        "A crate is dragged across a floor by two workers. One pulls with 200 N and the other "
        "with 150 N, both horizontally forward. The crate has mass 80 kg and the friction is 270 "
        "N. Find the acceleration.",
        {"a": 1.0},
    ),
    (
        "A 5.0 kg box moves to the right at 3.0 m/s on a frictionless floor. A force of 10 N to "
        "the left starts to act on it. How long does it take the box to stop?",
        {"t": 1.5},
    ),
    (
        "A 2 kg block lies on a horizontal table, and is attached by a string to a 3 kg block "
        "hanging over the edge of the table. The coefficient of friction between the block and "
        "the table is 0.3. The string passes over a smooth peg. If the hanging block is initially"
        " 1.0 m above the ground, how long does it take to reach the ground?",
        {"t": 0.65205},
    ),
    (
        "A mass of 4 kg is suspended from the ceiling by a light string. A horizontal force pulls"
        " it aside until the string makes 30° with the vertical. Find the force and the tension.",
        {"F": 22.632, "T": 45.264},
    ),
    (
        "A truck of mass 5 tonnes carrying a load of 3 tonnes accelerates at 0.4 m/s² on a flat "
        "road. If the resistance is 1.2 kN, what driving force does the engine provide?",
        {"F": 4400.0},
    ),
    (
        "A 1.5 kg brick is pushed up a wall by a force of 30 N directed at 50° above the "
        "horizontal. The coefficient of friction between brick and wall is 0.2. Find the "
        "acceleration.",
        {"a": 2.9497},
    ),
    (
        "Two masses, 3 kg and 5 kg, are tied to the ends of a string that passes over a "
        "frictionless pulley. Initially the 5 kg mass is held 2 m above the floor and the 3 kg "
        "mass rests on the floor. The 5 kg mass is released. With what velocity does it hit the "
        "floor?",
        {"v": 3.1305},
    ),
    (
        "The mass of block A is 6 kg. Block B, of mass 3 kg, is on the floor behind A and tied to"
        " it by a string. A force of 36 N pulls A to the right. The floor exerts frictional "
        "forces of 6 N on A and 3 N on B. Find the acceleration and the tension.",
        {"a": 3.0, "T": 12.0},
    ),
    (
        "A 300 kg piano is lowered by a rope from a window at a steady speed. What is the tension"
        " in the rope? The rope then jams and the piano is brought to rest in 0.5 s from 1.0 m/s;"
        " what is the average tension during this time?",
        {"T1": 2940.0, "T2": 3540.0},
    ),
    (
        "A body of mass 10 kg is moving on a horizontal surface with constant velocity under the "
        "action of a horizontal force of 20 N. What is (1) the force of friction (2) the "
        "coefficient of friction? Use g = 10 N/kg.",
        {"f": 20.0, "mu": 0.2},
    ),
    (
        "A train of total mass 400 tonnes is pulled by a locomotive of mass 80 tonnes. The "
        "resistance is 50 N per tonne for the whole train including the locomotive. The "
        "locomotive exerts a tractive force of 144 kN. Find the acceleration and the tension in "
        "the coupling between the locomotive and the train.",
        {"a": 0.25, "T": 120000.0},
    ),
    (
        "Q4. A dog pulls a 15 kg sledge horizontally at a steady 2 m/s with a force of 30 N. "
        "State the size of the frictional force on the sledge. The dog now pulls with 45 N. "
        "Calculate the acceleration of the sledge.",
        {"f": 30.0, "a": 1.0},
    ),
    (
        "Two skaters are holding a light rope. The 50 kg skater is pulled along the ice behind "
        "the 70 kg skater, who is pulled forward by a horizontal force of 60 N. Friction is "
        "negligible. What is the tension in the rope?",
        {"T": 25.0},
    ),
    (
        "A 2.0 kg box on a table is connected to a hanging 1.0 kg box as shown. The table is "
        "rough: μs = 0.60, μk = 0.45. When the system is released, does it move? What is the "
        "tension in the string?",
        {"T": 9.8},
    ),
    (
        "A person is pushing a refrigerator of mass 110 kg across a kitchen floor at constant "
        "velocity. The coefficient of kinetic friction is 0.28. The push is horizontal. a. How "
        "hard is the person pushing? b. If they push with 350 N instead, what is the "
        "acceleration?",
        {"F": 301.84, "a": 0.43782},
    ),
    (
        "A wagon rolls down a 5° hill with friction so small it can be ignored. The wagon has a "
        "mass of 20 kg. How long does it take to go 30 m if it starts from rest?",
        {"t": 8.3814},
    ),
    (
        "A 4 kg body is pulled up along a smooth inclined plane of angle 30° with a force of 40 N"
        " parallel to the plane. Find its acceleration (g = 10 m/s²).",
        {"a": 5.0},
    ),
    (
        "A 3.0-kg block on a table is pushed against a second block of 5.0 kg by a 16 N "
        "horizontal force applied to the 3.0-kg block. There's no friction. Find the magnitude of"
        " the contact force between the blocks. Then find it if the force is applied to the "
        "5.0-kg block in the opposite direction instead.",
        {"1": 10.0, "2": 6.0},
    ),
    (
        "A 70 kg parachutist falls at a constant speed. What is the total upward force acting on "
        "him? When he opens the parachute the upward force becomes 1000 N. What is his "
        "acceleration then?",
        {"F": 686.0, "a": 4.4857},
    ),
    (
        "A car (mass 1000 kg) tows a trailer (mass 250 kg). The car accelerates at 1.6 m/s². "
        "Neglecting friction on the trailer, find the force on the trailer from the car, and the "
        "force on the car from the trailer.",
        {"T": 400.0},
    ),
    (
        "A lamp hangs vertically from a cord in a descending elevator that decelerates at 2.4 "
        "m/s². If the tension in the cord is 89 N, what is the lamp's mass?",
        {"m": 7.2951},
    ),
    (
        "A man stands on a scale in an elevator. When the elevator is at rest the scale reads 700"
        " N. What does it read when the elevator accelerates upward at 2.0 m/s²?",
        {"N": 842.86},
    ),
    (
        "Blocks of 1 kg, 2 kg and 3 kg lie in contact on a frictionless table. A horizontal force"
        " of 12 N pushes on the 1 kg block. What are the forces of contact between the 1 kg and 2"
        " kg blocks and between the 2 kg and 3 kg blocks?",
        {"C1": 10.0, "C2": 6.0},
    ),
    (
        "How does the tension change? A 5 kg mass hangs from a rope. The rope is pulled up so "
        "that the mass has an upward acceleration of 3 m/s². What is the tension before and "
        "during the acceleration?",
        {"T1": 49.0, "T2": 64.0},
    ),
    (
        "A hot air balloon with a total mass of 500 kg is descending with acceleration 0.6 m/s². "
        "How large is the upward lift on the balloon? How much ballast has to be thrown out for "
        "it to stop accelerating?",
        {"F": 4600.0},
    ),
    (
        "Two boxes are connected by a rope. Box A is 5 kg on a 20° slope and box B hangs. They "
        "don't move. The coefficient of static friction is 0.3. Find the mass of B.",
        {"m": 0.30056},
    ),
    (
        "A stationary crate of mass 35 kg is on a rough horizontal floor. The coefficient of "
        "static friction between the crate and the floor is 0.45 and the coefficient of dynamic "
        "friction is 0.38. A gradually increasing horizontal force is applied to the crate.\n(a) "
        "Determine the magnitude of the force at which the crate starts to slide.\n(b) The force "
        "is kept at this value. Determine the acceleration of the crate after it has started to "
        "slide.",
        {"F": 154.35, "a": 0.686},
    ),
    (
        "A delivery driver slides a 22 kg parcel down a ramp from the back of a van. The ramp is "
        "2.4 m long and makes an angle of 28° with the road. The coefficient of kinetic friction "
        "between the parcel and the ramp is 0.31. If the parcel is released from rest at the top,"
        " how fast is it travelling at the bottom?",
        {"v": 3.0345},
    ),
    (
        "A caravan of mass 750 kg is towed by a car of mass 1250 kg along a straight horizontal "
        "road. The resistances to motion of the caravan and the car are constant and equal to 150"
        " N and 250 N respectively. Given that the car and caravan have an acceleration of 0.6 m "
        "s⁻², find the driving force of the car's engine and the tension in the towbar.",
        {"F": 1600.0, "T": 600.0},
    ),
    (
        "In a loading bay, box P (mass 14 kg) and box Q (mass 6 kg) stand next to each other on a"
        " horizontal floor, with their sides touching. A worker pushes box P horizontally with a "
        "force of 90 N, so that both boxes move together. There is a friction force of 28 N on "
        "box P and 12 N on box Q. Determine\n(i) the acceleration of the boxes,\n(ii) the force "
        "that box P exerts on box Q.",
        {"a": 2.5, "C": 27.0},
    ),
    (
        "Two masses, 3.0 kg and 7.0 kg, are connected by a string and lie on a smooth horizontal "
        "surface. The string breaks if its tension is greater than 21 N. What is the largest "
        "force with which the 7.0 kg mass can be pulled horizontally without breaking the string?",
        {"F": 70.0},
    ),
    (
        "A block of mass 2.5 kg is held against a vertical wall by a horizontal push of 60 N. The"
        " coefficient of static friction is 0.50. Calculate the frictional force on the block and"
        " show that it does not slip.",
        {"f": 24.5},
    ),
    (
        "A 1.80-kg block is released from rest at the top of a 30.0° incline and slides 2.00 m in"
        " 1.50 s. Find (a) the magnitude of the acceleration, (b) the coefficient of kinetic "
        "friction, (c) the friction force acting on the block, and (d) the speed of the block "
        "after it has slid 2.00 m.",
        {"a": 1.7778, "mu": 0.36788, "f": 5.62, "v": 2.6667},
    ),
    (
        "A tractor of mass 2.4 t pulls a trailer of mass 1.6 t up a hill inclined at 5° to the "
        "horizontal at constant speed. The resistance to motion on the tractor is 300 N and that "
        "on the trailer is 200 N. Calculate the tractive force of the tractor and the pull in the"
        " coupling.",
        {"F": 3916.5, "T": 1566.6},
    ),
    (
        "Blocks of mass 2 kg and 6 kg are connected by a light string passing over a frictionless"
        " pulley at the top of a double inclined plane. The 2 kg block is on the side inclined at"
        " 60° and the 6 kg block is on the side inclined at 30°. Both sides are frictionless. "
        "Find the acceleration of the blocks and the tension in the string.",
        {"a": 1.5532, "T": 20.081},
    ),
    (
        "Emma pulls her suitcase of mass 14 kg behind her at a constant speed. The handle makes "
        "an angle of 48° with the horizontal, and she pulls with a force of 35 N along the "
        "handle. Work out the size of the friction force acting on the suitcase and the size of "
        "the normal force.",
        {"f": 23.42, "N": 111.19},
    ),
    (
        "Starting from rest, a 0.25 kg model car is pulled along a level track by a thread "
        "attached over a pulley to a falling 0.05 kg mass. Friction on the car is 0.10 N. Find "
        "the acceleration of the car, and its speed after it has moved 0.60 m.",
        {"a": 1.3, "v": 1.249},
    ),
    (
        "(a) A 5.0 kg mass is lifted by a rope so that it accelerates upwards at 2.0 m/s². Find "
        "the tension in the rope. (b) The rope is replaced by a weaker one with a breaking "
        "tension of 55 N. What is the maximum upward acceleration now?",
        {"T": 59.0, "a": 1.2},
    ),
    (
        "Two identical 4 kg blocks are connected by a string over a pulley. One of them lies on a"
        " table with friction coefficient 0.35 and the other hangs. Calculate the acceleration "
        "and the tension.",
        {"a": 3.185, "T": 26.46},
    ),
    (
        "A steel ball of mass 300 g sinks in oil at a steady speed. The buoyant force can be "
        "ignored. What is the drag force on the ball?",
        {"R": 2.94},
    ),
    (
        "A 2.0 kg wooden block is placed on top of a 5.0 kg wooden block that rests on a "
        "frictionless surface. A cord pulls the upper block horizontally with 6.0 N. The two "
        "blocks move together. Coefficient of static friction between them is 0.50. Find the "
        "acceleration and the friction force on the lower block.",
        {"a": 0.85714, "f": 4.2857},
    ),
    (
        "Car A of mass 800 kg pushes car B of mass 1200 kg, bumper to bumper, along a level road."
        " The driving force on car A is 2400 N, and there is a resistance of 200 N on each car. "
        "Find the common acceleration and the force that A exerts on B.",
        {"a": 1.0, "C": 1400.0},
    ),
    (
        "How much does a person who has a mass of 65 kg appear to weigh in a lift that is "
        "accelerating downwards at 3 m/s²?",
        {"N": 442.0},
    ),
    (
        "Masses m₁ = 3 kg and m₂ = 1 kg are placed in contact on a smooth floor, and a force of 8"
        " N acts on m₁ towards m₂. (i) Find the acceleration. (ii) Find the force exerted by m₂ "
        "on m₁. ",
        {"a": 2.0, "C": 2.0},
    ),
    (
        "Two trains cars, of 10 t and 14 t, are pulled by a locomotive that accelerates at 0.3 "
        "m/s². The 10 t car is right behind the locomotive. What are the tensions in the front "
        "and rear couplings? Neglect friction.",
        {"T1": 7200.0, "T2": 4200.0},
    ),
    (
        "A 1400 kg car skids with locked wheels down a 10° hill. The coefficient of kinetic "
        "friction is 0.60. The car was going 15 m/s. How far does it skid?",
        {"s": 27.513},
    ),
    (
        "A cable car of mass 3200 kg is pulled up a track inclined at 35° by a cable parallel to "
        "the track. At first the car accelerates at 0.25 m/s². Later it moves at constant speed. "
        "Friction is negligible. Find the tension in the cable in both cases.",
        {"T1": 18787.0, "T2": 17987.0},
    ),
    (
        "Determine the horizontal force P required to make a 20 kg crate slide up a 15° incline "
        "with an acceleration of 1 m/s² if there's no friction.",
        {"P": 73.224},
    ),
    (
        "A lorry of mass 12 000 kg travels up a slope of 4° at a steady speed. The engine "
        "provides a driving force of 11 000 N. Find the resistance to motion.",
        {"R": 2796.6},
    ),
    (
        "A 7 kg object rests on a horizontal surface. Coefficients of friction are μs = 0.35 and "
        "μk = 0.25. A horizontal force of 20 N acts on it. Find the friction force. Repeat for a "
        "force of 30 N, and find the acceleration in that case.",
        {"f1": 20.0, "a": 1.8357},
    ),
    (
        "A string joins two particles of mass 0.3 kg and 0.5 kg over a smooth pulley. They're "
        "held at rest with the 0.5 kg particle 1.0 m above the ground, then released. Find (i) "
        "the acceleration (ii) the tension (iii) the speed at which the 0.5 kg particle reaches "
        "the ground.",
        {"a": 2.45, "T": 3.675, "v": 2.2136},
    ),
    (
        "An 85 kg fireman slides down a pole with an acceleration of 3 m/s². What friction force "
        "does the pole exert on him?",
        {"f": 578.0},
    ),
    (
        "A sled rests on a slope of 9 degrees. Given that it's just about to slide, what's the "
        "coefficient of static friction? Once it's moving, it accelerates down at 0.4 m/s². "
        "What's the coefficient of kinetic friction?",
        {"mus": 0.15838, "muk": 0.11706},
    ),
    (
        "An engine of mass 50 tonnes pulls a coach of mass 25 tonnes. Resistances are 4 kN on the"
        " engine and 2 kN on the coach. If the pull in the coupling is 9.5 kN, find the "
        "acceleration and the driving force.",
        {"a": 0.3, "F": 28500.0},
    ),
    (
        "A gymnast of mass 52 kg hangs at rest from a rope. She then climbs up it with an "
        "acceleration of 0.6 m/s². What is the tension in the rope in each case?",
        {"T1": 509.6, "T2": 540.8},
    ),
    (
        "Body A (3 kg) is placed on a smooth table and connected with a string passing over a "
        "pulley to body B (2 kg). Another string from A passes over a pulley on the other side of"
        " the table to body C (4 kg). B and C hang freely. Find the acceleration of the system.",
        {"a": 2.1778},
    ),
    (
        "A dinghy of mass 320 kg is towed behind a motor boat by a horizontal rope. The "
        "resistance of the water on the dinghy is 110 N.\n(a) What is the tension in the rope when"
        " the dinghy moves with constant velocity?\n(b) What is the tension when the dinghy "
        "accelerates at 0.40 m s⁻²?",
        {"a": 110.0, "b": 238.0},
    ),
    (
        "A box with a mass of 22 kg is at rest on the floor. The coefficient of static friction "
        "is 0.42 and the coefficient of kinetic friction is 0.36. You push it horizontally with a"
        " force that you slowly increase. (a) What is the largest force you can apply before the "
        "box moves? (b) If you then keep pushing with 100 N, what is the acceleration?",
        {"F": 90.552, "a": 1.0175},
    ),
    (
        "In a tug, a truck of mass 3500 kg pulls a car of mass 1500 kg using a steel cable. The "
        "truck and the car accelerate from rest to 5 m/s in 10 s. Resistances are negligible. How"
        " large is the tension in the cable?",
        {"T": 750.0},
    ),
    (
        "A student (mass 58 kg) stands on a force plate in a lift. The force plate shows 510 N. "
        "In which direction does the lift accelerate and how large is its acceleration?",
        {"a": 1.0069},
    ),
    (
        "Two identical trolleys of mass 1.5 kg each are coupled together and pulled along a "
        "smooth bench by a string that goes over a pulley and carries a load of 0.5 kg. Find the "
        "acceleration of the trolleys and the tension in the string.",
        {"a": 1.4, "T": 4.2},
    ),
    (
        "A 9.5 kg monkey clings to a light rope that hangs from a branch. What is the tension in "
        "the rope if the monkey (a) hangs still, (b) climbs up with an acceleration of 1.2 m/s², "
        "(c) slides down with an acceleration of 1.2 m/s²?",
        {"a": 93.1, "b": 104.5, "c": 81.7},
    ),
    (
        "A 1.0 × 10³ kg car is pulling a 300 kg trailer. Together the car and trailer move "
        "forward with an acceleration of 2.15 m/s². Neglecting any force of friction acting on "
        "the trailer, determine (a) the net force on the car; (b) the net force on the trailer.",
        {"Fcar": 2150.0, "Ftr": 645.0},
    ),
    (
        "A 1000-kg elevator is supported by a cable that can take a maximum tension of 12 500 N. "
        "What's the greatest upward acceleration that the cable can give the elevator?",
        {"a": 2.7},
    ),
    (
        "A mass of 2 kg is on a smooth table and a mass of m hangs over the edge from a string "
        "attached to the first mass. The masses accelerate at 3.0 m/s². Find m and the tension in"
        " the string.",
        {"m": 0.88235, "T": 6.0},
    ),
    (
        "A 2.0 kg block and a 4.0 kg block are glued... I mean touching, on a frictionless "
        "surface. A horizontal force of 30 N acts on the 4.0 kg block, pushing it against the 2.0"
        " kg block. What's the net force on the 2.0 kg block?",
        {"C": 10.0},
    ),
    (
        "A jet of mass 11 tonnes lands at 65 m/s and is brought to rest by a constant braking "
        "force in 900 m. Work out the braking force.",
        {"F": 25819.0},
    ),
    (
        "A 0.6 kg ball is attached to a string and lifted vertically. The string snaps when its "
        "tension goes above 9 N. With what maximum acceleration can the ball be lifted?",
        {"a": 5.2},
    ),
    (
        "The 4.0 kg block in an Atwood machine descends and the 3.0 kg block rises. Neglect the "
        "mass of the pulley. Calculate (a) the acceleration, (b) the tension, (c) how far the 4.0"
        " kg block falls in the first 0.80 s.",
        {"a": 1.4, "T": 33.6, "s": 0.448},
    ),
    (
        "A 5 kg stone hangs on a rope. By how much does the tension increase when the stone is "
        "accelerated upwards at 2 m/s²?",
        {"T": 59.0},
    ),
    (
        "Box A (3 kg) is on the left and box B (5 kg) is on the right; they touch. The floor is "
        "smooth. (a) A force of 24 N pushes A to the right. Find the contact force. (b) The 24 N "
        "force instead pushes B to the left. Find the contact force.",
        {"a": 15.0, "b": 9.0},
    ),
    (
        "The mass of a car is 1300 kg and that of its caravan is 900 kg. When the brakes are "
        "applied, a braking force of 5500 N acts on the car alone. Neglect all other resistances."
        " Find the deceleration and the force that the caravan exerts on the car.",
        {"a": 2.5, "T": 2250.0},
    ),
    (
        "A block of mass 4 kg on a smooth 25° plane is prevented from sliding by a horizontal "
        "force. How large is the force, and what is the reaction of the plane?",
        {"F": 18.279, "N": 43.252},
    ),
    (
        "A particle of mass 2 kg is acted on by a force of 10 N at 60° to the direction of motion"
        " on a smooth horizontal table. Find its acceleration along the table.",
        {"a": 2.5},
    ),
    (
        "A 75 g eraser rests on a 1.0 kg book that is being pulled along a smooth desk with 2.0 "
        "N. The eraser does not slip. What is the acceleration of the book?",
        {"a": 1.8605},
    ),
    (
        "Two boxes, 2.0 kg and 3.0 kg, are connected by a string on a table. The friction "
        "coefficient is 0.30 for each. What horizontal pull on the 3.0 kg box is needed to give "
        "the boxes an acceleration of 1.0 m/s²?",
        {"F": 19.7},
    ),
    (
        "A car accelerates at 2.0 m/s² when towing a trailer that has half the mass of the car. "
        "The car's mass is 1200 kg. What is the tension in the tow bar, ignoring friction?",
        {"T": 1200.0},
    ),
    (
        "The 10 kg block on a frictionless 30° incline is held by a cord attached to the wall at "
        "the top. Find the tension in the cord and the normal force; then find the acceleration "
        "after the cord is cut.",
        {"T": 49.0, "N": 84.87, "a": 4.9},
    ),
    (
        "A drinks machine of mass 250 kg stands on a level floor. A technician applies a "
        "horizontal force to it. The coefficient of static friction is 0.40 and that of sliding "
        "friction is 0.30.\n(a) What is the smallest force that will set it moving?\n(b) What force"
        " will then keep it moving with constant speed?\n(c) What force will give it an "
        "acceleration of 0.50 m s⁻²?",
        {"a": 980.0, "b": 735.0, "c": 860.0},
    ),
    (
        "Two crates are connected by a light horizontal rope. Crate 1, of mass 18 kg, is behind "
        "crate 2, of mass 22 kg. Crate 2 is pulled forward with a horizontal force of 150 N. The "
        "frictional forces on crates 1 and 2 are 30 N and 40 N respectively. Find the "
        "acceleration of the crates and the tension in the rope between them.",
        {"a": 2.0, "T": 66.0},
    ),
    (
        "A mass of 4.5 kg is hung by a string from the roof of a lift. What is the tension in the"
        " string when the lift\n   a) is stationary,\n   b) goes up with an acceleration of 1.6 "
        "m/s²,\n   c) goes down with an acceleration of 1.6 m/s²?",
        {"a": 44.1, "b": 51.3, "c": 36.9},
    ),
    (
        "A helicopter of mass 1800 kg hovers at rest. What upward force does the air exert on it?"
        " It then climbs with an acceleration of 1.5 m/s². What is the upward force now?",
        {"F1": 17640.0, "F2": 20340.0},
    ),
    (
        "A 7.0-kg block slides on a horizontal surface and slows from 6.0 m/s to 2.0 m/s in 1.6 "
        "s. Find the friction force and μk.",
        {"f": 17.5, "mu": 0.2551},
    ),
    (
        "What acceleration does a 0.15 kg ball have if it is hit with a net force of 45 N?",
        {"a": 300.0},
    ),
    (
        "A 28 kg box slides down a loading chute inclined at 34°. The coefficient of friction is "
        "0.27. What force up the slope must a worker exert so that the box slides at constant "
        "speed?",
        {"F": 92.021},
    ),
    (
        "The engine of a 950 kg car produces a forward force of 3.1 kN. The car accelerates at "
        "2.4 m/s². (a) What is the resultant force on the car? (b) What is the total drag force?",
        {"F": 2280.0, "R": 820.0},
    ),
    (
        "A swimmer of mass 68 kg is pulled through the water by a rope with 90 N and moves at "
        "constant velocity. What is the drag force of the water? If the rope force is increased "
        "to 124 N, what is his initial acceleration?",
        {"R": 90.0, "a": 0.5},
    ),
    (
        "Two loads A and B are lifted by a crane. Load B hangs below load A on a chain. A has a "
        "mass of 400 kg and B 250 kg. Find the tension in the chain between them and the tension "
        "in the crane's cable when they are lifted with an acceleration of 0.4 m/s².",
        {"T": 2550.0, "F": 6630.0},
    ),
    (
        "A 45 kg box is pushed at a constant velocity up a frictionless ramp by a force parallel "
        "to the surface of the ramp. The ramp rises 3.0 m over a length of 12 m. Find the "
        "magnitude of the force.",
        {"F": 110.25},
    ),
    (
        "A steel ingot has a mass of 80 kg. It is dragged over a concrete floor at a steady speed"
        " by a horizontal chain. If μ = 0.6, find the tension T in the chain. What would T have "
        "to be for the ingot to accelerate at 0.5 m/s²?",
        {"T1": 470.4, "T2": 510.4},
    ),
    (
        "Two scouts pull a sledge of mass 30 kg across level snow. One pulls with 40 N and the "
        "other with 35 N, both in the direction of motion. The snow resists with 60 N. What is "
        "the acceleration of the sledge?",
        {"a": 0.5},
    ),
    (
        "A block with mass 3.5 kg moves up an incline of 20° because a force of 28 N acts on it "
        "parallel to the incline. Its speed stays the same. Find the coefficient of kinetic "
        "friction.",
        {"mu": 0.50475},
    ),
    (
        "A 1200 kg elevator is moving upwards at 6 m/s. It must be stopped within 9 m. What is "
        "the tension in the supporting cable while it is stopping?",
        {"T": 9360.0},
    ),
    (
        "A mass m₁ = 6.0 kg on a rough table (μk = 0.22) is connected over a pulley to m₂ = 4.0 "
        "kg. After the system is released, m₂ drops 0.80 m. Find (a) the acceleration, (b) the "
        "tension, (c) the speed of m₂ after this distance.",
        {"a": 2.6264, "T": 28.694, "v": 2.0499},
    ),
    (
        "A block of ice (12 kg) slides on a frictionless surface with an acceleration of 1.8 m/s²"
        " because a horizontal force F1 acts on it. A second force F2 = 9 N acts in the opposite "
        "direction. How large is F1?",
        {"F1": 30.6},
    ),
    (
        "Two blocks in contact are pushed up a frictionless incline of 20° by a 90 N force "
        "parallel to the incline, applied to the lower block of mass 8 kg. The upper block has "
        "mass 4 kg. Find the acceleration and the force between the blocks.",
        {"a": 4.1482, "C": 30.0},
    ),
    (
        "A box is pushed with 150 N against friction of 90 N and gains a speed of 3.0 m/s in 2.5 "
        "s from rest. What is its mass?",
        {"m": 50.0},
    ),
    (
        "A car of mass 1000 kg is parked on a hill of 12° with the handbrake on. How large is the"
        " braking force? The handbrake fails. What is the acceleration of the car if the rolling "
        "resistance is 150 N?",
        {"F": 2037.5, "a": 1.8875},
    ),
    (
        "Masses of 2 kg and 3 kg are tied to the ends of a rope which passes over a light pulley,"
        " which is itself hung from the ceiling by a hook. Find the tension in the rope and the "
        "force on the hook while the masses are moving.",
        {"T": 23.52, "R": 47.04},
    ),
    (
        "A mass is hung from a spring balance in a lift. When the lift is stationary, the balance"
        " reads 49 N. What does it read when the lift accelerates downwards at 2 m/s²?",
        {"N": 39.0},
    ),
    (
        "Two sledges with loads of 60 kg and 45 kg are pulled by a team of dogs in a line, one "
        "behind the other. The coefficient of friction with the snow is 0.07. The heavier sledge "
        "is in front. The dogs pull with 150 N. Find the acceleration and the force in the rope "
        "between the sledges.",
        {"a": 0.74257, "T": 64.286},
    ),
    (
        "A tractor pulls two trailers, each of mass 800 kg. Resistance is 200 N on each trailer. "
        "They speed up at 0.5 m/s². Find the tension in each coupling.",
        {"rear": 600.0, "front": 1200.0},
    ),
    (
        "A 10 kg mass is supported by two vertical ropes. Find the tension in each.",
        {"T": 49.0},
    ),
    (
        "A sledge of mass 20 kg slides down a slope of 10° at a steady speed. Find the coefficient "
        "of friction. A rope is then used to pull the sledge up the same slope at constant speed. "
        "Find the tension in the rope.",
        {"mu": 0.17633, "T": 68.07},
    ),
    (
        "A 20 kg crate is pulled at constant velocity along a floor by a horizontal force of 90 N. "
        "(a) Find the coefficient of kinetic friction. (b) The force is increased to 120 N. Find "
        "the acceleration of the crate.",
        {"mu": 0.45918, "a": 1.5},
    ),
)

#: Questions written before the reader could answer them all: about 180 in three rounds.
FRESH: tuple[tuple[str, dict[str, float]], ...] = (
    (
        "A cyclist and her bicycle have a combined mass of 85 kg. She pedals along a flat road "
        "with a forward force of 120 N, and the total resistance to her motion is 35 N. Calculate"
        " her acceleration.",
        {"a": 1.0},
    ),
    (
        "A van of mass 1800 kg tows a caravan of mass 1200 kg along a straight level road. The "
        "engine of the van exerts a driving force of 6600 N. The resistances to motion are 400 N "
        "on the van and 500 N on the caravan. Find (a) the acceleration of the van and caravan, "
        "(b) the tension in the tow-bar.",
        {"a": 1.9, "T": 2780.0},
    ),
    (
        "A parcel of mass 3 kg is placed on a rough plane inclined at 40° to the horizontal. The "
        "coefficient of friction between the parcel and the plane is 0.3. The parcel is released "
        "from rest. Find the speed of the parcel after it has slid 2.5 m down the plane.",
        {"v": 4.4984},
    ),
    (
        "Particles A and B, of masses 0.4 kg and 0.6 kg respectively, are attached to the ends of"
        " a light inextensible string which passes over a fixed smooth pulley. The particles are "
        "held at rest with the string taut and are then released. (i) Find the acceleration of "
        "the particles. (ii) Find the force exerted on the pulley by the string.",
        {"a": 1.96, "R": 9.408},
    ),
    (
        "A stone of mass 0.8 kg sinks vertically through water. It accelerates downwards at 4.5 "
        "m/s². What is the magnitude of the resistive force acting on the stone?",
        {"R": 4.24},
    ),
    (
        "A crate of mass 60 kg stands on the floor of a lift. Find the normal reaction between "
        "the crate and the floor when the lift is (a) moving upwards at a constant 3 m/s, (b) "
        "accelerating upwards at 1.2 m/s², (c) accelerating downwards at 0.8 m/s².",
        {"N1": 588.0, "N2": 660.0, "N3": 540.0},
    ),
    (
        "A box is dragged across a rough horizontal floor by a rope inclined at 25° above the "
        "horizontal. The mass of the box is 18 kg and the coefficient of friction is 0.35. The "
        "box moves at constant speed. Calculate the tension in the rope.",
        {"T": 58.564},
    ),
    (
        "A lamp of mass 2.4 kg is supported by two light wires. One wire makes an angle of 50° "
        "with the horizontal and the other wire makes an angle of 30° with the horizontal. Find "
        "the tension in each wire.",
        {"T1": 20.683, "T2": 15.352},
    ),
    (
        "A block of mass 6 kg lies on a rough horizontal table. It is connected by a light "
        "inextensible string passing over a smooth pulley at the table's edge to a block of mass "
        "4 kg which hangs freely. The coefficient of friction between the 6 kg block and the "
        "table is 0.25. The system is released from rest. How long does the hanging block take to"
        " fall 1.2 m?",
        {"t": 0.98974},
    ),
    (
        "The brakes of a train of total mass 240 tonnes are applied when it is moving at 30 m/s. "
        "The train stops after travelling 900 m. Find the average braking force.",
        {"F": 120000.0},
    ),
    (
        "A 1,250-kg car accelerates from 0 to 27 m/s in 9.0 s on a level road. What net force "
        "acts on the car?",
        {"F": 3750.0},
    ),
    (
        "Two crates, 45 kg and 30 kg, sit side by side on a frictionless floor. A worker pushes "
        "on the 45-kg crate with a horizontal force of 225 N. What force does the 45-kg crate "
        "exert on the 30-kg crate?",
        {"C": 90.0},
    ),
    (
        "A 7.5-kg block slides down a 32° incline at constant velocity. What is the coefficient "
        "of kinetic friction?",
        {"mu": 0.62487},
    ),
    (
        "In an Atwood machine, m1 = 3.2 kg and m2 = 4.8 kg. What's the tension in the cord after "
        "the masses are released?",
        {"T": 37.632},
    ),
    (
        "A 65-kg skier starts from rest at the top of a 150-m-long, 18° slope. The coefficient of"
        " kinetic friction between the skis and the snow is 0.08. How fast is she going at the "
        "bottom?",
        {"v": 26.169},
    ),
    (
        "How large a horizontal force must be applied to a 22-kg cabinet to get it moving if the "
        "coefficient of static friction is 0.45 and the coefficient of kinetic friction is 0.30? "
        "What acceleration does the cabinet have if that force is maintained once it is moving?",
        {"F": 97.02, "a": 1.47},
    ),
    (
        "A 0.250-kg mass hangs from a vertical spring with k = 35 N/m. (a) How far does the "
        "spring stretch when the mass hangs at rest? (b) The mass is pulled down an additional "
        "4.0 cm and released. What is the period of oscillation?",
        {"x": 0.07, "period": 0.53103},
    ),
    (
        "A 12-kg child sits on a 4-kg sled. The sled is pulled with a horizontal force of 40 N on"
        " snow with a coefficient of kinetic friction of 0.10. What is the acceleration of the "
        "sled and child?",
        {"a": 1.52},
    ),
    (
        "A rock climber of mass 70 kg is lowered on a rope with a downward acceleration of 1.5 "
        "m/s^2. What is the tension in the rope?",
        {"T": 581.0},
    ),
    (
        "A body of mass 10 kg is kept on a rough inclined plane of inclination 30 degrees. The "
        "coefficient of friction between the body and the plane is 0.7. Find the force of "
        "friction acting on the body. Take g = 10 m/s2.",
        {"f": 50.0},
    ),
    (
        "Three blocks of masses 1 kg, 2 kg and 3 kg are placed in contact with each other on a "
        "smooth horizontal surface. A horizontal force of 12 N is applied on the 1 kg block. "
        "Calculate the contact force between the 2 kg and 3 kg blocks.",
        {"C": 6.0},
    ),
    (
        "A monkey of mass 40 kg climbs up a rope with an acceleration of 2 m/s². Find the tension"
        " in the rope. (g = 10 m/s²)",
        {"T": 480.0},
    ),
    (
        "Two bodies of masses 4 kg and 6 kg are tied to the ends of a massless string. The string"
        " passes over a frictionless pulley. Find the distance covered by the 4 kg body in the "
        "first 2 s after release.",
        {"s": 3.92},
    ),
    (
        "A block of mass 2 kg is placed on top of a block of mass 5 kg which rests on a smooth "
        "horizontal surface. The coefficient of friction between the blocks is 0.3. What is the "
        "maximum horizontal force which can be applied to the lower block so that both blocks "
        "move together? Use g = 10 m/s².",
        {"F": 21.0},
    ),
    (
        "A man of mass 70 kg stands on a weighing scale in a lift which is moving downwards with "
        "a uniform acceleration of 5 m/s². What would be the reading on the scale in newtons? "
        "Take g = 10 m/s².",
        {"N": 350.0},
    ),
    (
        "A bullock cart of mass 400 kg is pulled along a level road by a bullock with a force of "
        "700 N against a frictional force of 300 N. Find the velocity of the cart after 5 s "
        "starting from rest.",
        {"v": 5.0},
    ),
    (
        "A force of 5 N acts on a mass m and gives it an acceleration of 2 m/s². Find m.",
        {"m": 2.5},
    ),
    (
        "Two masses of 5 kg and 3 kg are suspended with the help of a massless inextensible "
        "string from a rigid support, the 3 kg mass being below the 5 kg mass. Calculate the "
        "tension in both strings when the support is going up with an acceleration of 2 m/s². (g "
        "= 9.8 m/s²)",
        {"T1": 94.4, "T2": 35.4},
    ),
    (
        "A body of mass 5 kg is acted upon by two perpendicular forces of 8 N and 6 N. Give the "
        "magnitude and direction of the acceleration of the body.",
        {"a": 2.0, "theta": 36.87},
    ),
    (
        "so i have a 4kg block on a slope thats 35 degrees, no friction. whats the acceleration "
        "when it slides down?",
        {"a": 5.621},
    ),
    (
        "a 1000kg car crashes its brakes on at 20m/s, coefficient of friction 0.7 how far does it"
        " skid",
        {"s": 29.155},
    ),
    (
        "My teacher pulled a 15 kg box with a force of 90N at 20 degrees above horizontal across "
        "the classroom floor, mu_k is 0.3, whats the acceleration",
        {"a": 3.3138},
    ),
    (
        "pls help: 2 blocks 3kg and 5kg joined by string on smooth table, 5 kg one pulled w/ 32N."
        " find tension",
        {"T": 12.0},
    ),
    (
        "How much force do I need to push a 50 kg box up a 20° ramp at steady speed when μ = 0.25?",
        {"F": 282.7},
    ),
    (
        "If I hang 300g on a spring it gets 5cm longer, what's the spring constant?",
        {"k": 58.8},
    ),
    (
        "Elevator accelerating down at 2 m/s2, 60kg guy on a scale. what does the scale read (N)?",
        {"N": 468.0},
    ),
    (
        "A 2kg book is held against a wall by a 50N horizontal push. mu_s = 0.5. does it slip, "
        "and how big is the friction?",
        {"f": 19.6},
    ),
    (
        "got a pulley question. 10kg hangs on one side, 7 kg on the other. how fast is it going "
        "after 1.5 s if it starts at rest",
        {"v": 2.5941},
    ),
    (
        "whats the min angle for a 3 kg block to start sliding on a board if the static friction "
        "coefficient is .55",
        {"theta": 28.811},
    ),
    (
        "A block of mass 8 kg is at rest on a rough horizontal surface.\n(a) A horizontal force of"
        " 30 N is applied and the block is on the point of moving. Find the coefficient of "
        "friction.\n(b) The force is increased to 50 N. Find the acceleration of the block.",
        {"mu": 0.38265, "a": 2.5},
    ),
    (
        "A tractor pulls a log of mass 500 kg along horizontal ground with a horizontal chain. "
        "The coefficient of friction between the log and the ground is 0.6.\na) What is the "
        "tension in the chain when the log moves at constant speed?\nb) What is the tension when "
        "the log accelerates at 0.5 m/s²?\nc) The chain breaks when the log is moving at 2 m/s. "
        "How far does the log slide before it stops?",
        {"T1": 2940.0, "T2": 3190.0, "s": 0.34014},
    ),
    (
        "A 5.0 kg object is at rest on a frictionless table. A 20 N force acts on it to the right"
        " for 3.0 s. The force is then removed. What is the speed of the object 2.0 s after the "
        "force is removed?",
        {"v": 12.0},
    ),
    (
        "A sledge of mass 30 kg is pulled up a slope inclined at 15° to the horizontal by a rope "
        "parallel to the slope. The coefficient of friction is 0.1. (a) Find the tension when the"
        " sledge moves at constant speed. (b) The rope breaks. Find the deceleration of the "
        "sledge while it is still moving up.",
        {"T": 104.49, "a": 3.483},
    ),
    (
        "A 3 kg block and a 2 kg block are connected by a string over a pulley. The 3 kg block is"
        " on a smooth 30° incline and the 2 kg block hangs. Find the acceleration and its "
        "direction. Then find the acceleration if the hanging mass is replaced by one of 4 kg.",
        {"a1": 0.98, "a2": 3.5},
    ),
    (
        "A ring is pulled by three strings lying in a horizontal plane. The first string pulls "
        "with 40 N at 0°, the second with 30 N at 90°. What force must the third string exert to "
        "keep the ring at rest, and in which direction?",
        {"F": 50.0},
    ),
    (
        "A 6 kg mass is hung from a spring and stretches it by 12 cm. The 6 kg mass is then "
        "replaced by a 9 kg mass. By how much does the spring stretch now?",
        {"x": 0.18},
    ),
    (
        "A block of weight 200 N rests on a horizontal floor. A person pushes down on it at an "
        "angle of 30° below the horizontal with a force of 80 N. The block does not move. "
        "Calculate the normal force and the frictional force.",
        {"N": 240.0, "f": 69.282},
    ),
    (
        "A box of mass 20 kg is pushed across a level floor with a horizontal force of 100 N. It "
        "speeds up from 1.0 m/s to 3.0 m/s over a distance of 2.0 m. Determine the coefficient of"
        " friction between box and floor.",
        {"mu": 0.30612},
    ),
    (
        "A helicopter of mass 2000 kg lifts a crate of mass 500 kg on a cable. Both accelerate "
        "upwards at 1.5 m/s². Find the lift force on the helicopter and the tension in the cable.",
        {"F": 28250.0, "T": 5650.0},
    ),
    (
        "The combined mass of a man and his parachute is 90 kg. He falls at a steady speed of 5 "
        "m/s. What is the drag force on the parachute?",
        {"R": 882.0},
    ),
    (
        "A trolley of mass 1.2 kg on a horizontal track is attached to a string which passes over"
        " a pulley and carries a load of 300 g. A friction force of 0.60 N opposes the motion of "
        "the trolley. Find the acceleration of the trolley and the tension in the string.",
        {"a": 1.56, "T": 2.472},
    ),
    (
        "A car of mass 900 kg travels up a hill inclined at 5° to the horizontal at a constant "
        "speed of 20 m/s. The resistance to motion is 250 N. Find the driving force of the "
        "engine.",
        {"F": 1018.7},
    ),
    (
        "A 10 kg box rests on a horizontal surface with μs = 0.5 and μk = 0.4. A horizontal force"
        " of 40 N is applied. Does the box move? What is the friction force?",
        {"f": 40.0},
    ),
    (
        "A picture of mass 1.5 kg hangs from a nail by a cord. Each half of the cord makes an "
        "angle of 40° with the horizontal. What is the tension in the cord?",
        {"T": 11.435},
    ),
    (
        "Block A (mass 2 kg) and block B (mass 3 kg) hang one below the other from strings: A is "
        "tied to the ceiling and B is tied to A. Find the tension in each string.",
        {"T1": 49.0, "T2": 29.4},
    ),
    (
        "A 1500 kg car pulls a 500 kg trailer. Friction on the car is 300 N and on the trailer "
        "200 N. The car's engine provides 3500 N. While moving at 15 m/s the trailer comes loose."
        " What is then the acceleration of the car?",
        {"a": 2.1333},
    ),
    (
        "A 25 kg child slides down a playground slide inclined at 35° with an acceleration of 2.0"
        " m/s². What is the force of friction on the child?",
        {"f": 90.526},
    ),
    (
        "A 4.0 kg block on a frictionless table is pulled by a spring with k = 160 N/m. The "
        "spring stretches 5.0 cm. What is the acceleration of the block?",
        {"a": 2.0},
    ),
    (
        "Two ropes pull a boat of mass 300 kg along a canal, each with a force of 200 N at an "
        "angle of 25° to the direction of the canal, one from each bank. The resistance of the "
        "water is 200 N. Find the acceleration of the boat.",
        {"a": 0.54174},
    ),
    (
        "A box of mass 12 kg is lifted from the floor by a vertical rope. The tension in the rope"
        " is 150 N. How high is the box after 2 seconds?",
        {"s": 5.4},
    ),
    (
        "Blocks P and Q of masses 4 kg and 2 kg are connected by a light rod and pushed along a "
        "rough floor by a force of 60 N applied to P. μ = 0.2 for both blocks. Find the thrust in"
        " the rod.",
        {"T": 20.0},
    ),
    (
        "A particle of weight 20 N is held in equilibrium on a smooth plane inclined at 30° to "
        "the horizontal by a horizontal force P. Find P and the normal reaction.",
        {"P": 11.547, "N": 23.094},
    ),
    (
        "A 50 g mass is attached to a light spring and oscillates with a frequency of 2.0 Hz. "
        "What is the spring constant?",
        {"k": 7.8957},
    ),
    (
        "A truck carries a box on its flat bed. The coefficients of static and kinetic friction "
        "between box and bed are 0.40 and 0.30. What's the greatest acceleration the truck can "
        "have without the box slipping?",
        {"a": 3.92},
    ),
    (
        "A crane lowers a 750 kg load. The load is moving down at 4 m/s and is brought to rest in"
        " 2 m. Find the tension in the cable during this time.",
        {"T": 10350.0},
    ),
    (
        "Two blocks are stacked: a 1.5 kg block sits on a 4.5 kg block on a table. The lower "
        "block is pulled at constant speed by a horizontal force of 18 N. Find the coefficient of"
        " friction between the lower block and the table.",
        {"mu": 0.30612},
    ),
    (
        "Find the mass of a block that needs a force of 45 N to be pulled at constant velocity "
        "over a horizontal surface with a coefficient of kinetic friction of 0.3.",
        {"m": 15.306},
    ),
    (
        "A 20 kg sack slides down a rope. The friction force between rope and sack is 150 N. Find"
        " its acceleration.",
        {"a": 2.3},
    ),
    (
        "A 3 kg mass on a 45° smooth slope is connected over a pulley at the top to another 3 kg "
        "mass on a 30° smooth slope on the other side. Find the acceleration.",
        {"a": 1.0148},
    ),
    (
        "A 1.2 kg block hangs from two springs side by side, each of stiffness 80 N/m. Find the "
        "extension.",
        {"x": 0.0735},
    ),
    (
        "An object of weight 60 N is suspended by a string and pulled sideways by a horizontal "
        "force until the string makes 25° with the vertical. Calculate the horizontal force and "
        "the tension.",
        {"F": 27.978, "T": 66.203},
    ),
    (
        "A water-skier of mass 75 kg is towed by a horizontal rope behind a speedboat.\n(a) She "
        "moves at a constant velocity of 11 m/s and the tension in the rope is 240 N. State the "
        "size of the resistive forces acting on her.\n(b) The speedboat now accelerates so that "
        "the tension becomes 390 N. The resistive forces are unchanged. Calculate her "
        "acceleration.\n(c) She lets go of the rope while moving at 12 m/s. Assuming the same "
        "resistive forces, calculate how far she travels before stopping.",
        {"R": 240.0, "a": 2.0, "s": 22.5},
    ),
    (
        "A smooth plane is inclined at an angle of 25° to the horizontal. A particle P of mass 5 "
        "kg on the plane is attached by a light inextensible string to a particle Q of mass 4 kg."
        " The string passes over a small smooth pulley at the top of the plane and Q hangs "
        "vertically. Given that the system is released from rest, calculate the tension in the "
        "string and the magnitude of the force exerted on the pulley by the string.",
        {"T": 30.981, "R": 52.259},
    ),
    (
        "An 1100 kg car is going 25 m/s when the driver sees a deer and slams on the brakes. The "
        "tires skid and the coefficient of kinetic friction with the road is 0.65. (a) What is "
        "the friction force on the car? (b) What is the car's acceleration? (c) How far does it "
        "slide before it comes to a stop?",
        {"f": 7007.0, "a": 6.37, "s": 49.058},
    ),
    (
        "A spring scale attached to a 3.0-kg block reads 9.0 N while the block is pulled at "
        "constant velocity across a horizontal table. What is the coefficient of kinetic "
        "friction?",
        {"mu": 0.30612},
    ),
    (
        "A block of mass 12 kg is suspended by three strings as shown: two upper strings, making "
        "45° and 60° with the horizontal, are knotted to a vertical string that holds the block. "
        "Determine the tension in each of the upper strings.",
        {"T1": 60.874, "T2": 86.089},
    ),
    (
        "Two boxes, 3.0 kg and 7.0 kg, are connected by a horizontal cord and pulled over a rough"
        " floor by a horizontal force of 55 N applied to the heavier box. The coefficient of "
        "kinetic friction is 0.30 for both. Determine the acceleration of the boxes and the "
        "tension in the cord.",
        {"a": 2.56, "T": 16.5},
    ),
    (
        "A lift of mass 600 kg carries a passenger of mass 80 kg. The lift accelerates upwards at"
        " 0.75 m s⁻². Find the tension in the lift cable and the force exerted by the lift floor "
        "on the passenger.",
        {"T": 7174.0, "N": 844.0},
    ),
    (
        "A body of mass 2 kg slides down an inclined plane of angle 30° with an acceleration of 3"
        " m/s². Find the coefficient of friction. (g = 10 m/s²)",
        {"mu": 0.23094},
    ),
    (
        "What is the acceleration of a 50 kg box on a level floor if you push it with 220 N and "
        "friction is 95 N?",
        {"a": 2.5},
    ),
    (
        "A force F acts horizontally on a 4 kg block that rests on a 6 kg block. The coefficient "
        "of friction between the blocks is 0.2 and the floor is frictionless. F acts on the upper"
        " block. What is the largest F for which the blocks move together?",
        {"F": 13.067},
    ),
    (
        "A 0.60 kg object hangs from a spring whose force constant is 45 N/m. How much does the "
        "spring stretch? The object is then pulled down 5.0 cm further and released from rest. "
        "What is its acceleration at that moment?",
        {"x": 0.13067, "a": 3.75},
    ),
    (
        "A steel cable can hold a maximum tension of 12 000 N. What is the greatest upward "
        "acceleration it can give a 1000 kg load?",
        {"a": 2.2},
    ),
    (
        "A wooden block of mass 500 g is pressed against a vertical wall with a horizontal force "
        "of 20 N. The block slides down at a constant speed. Find the coefficient of kinetic "
        "friction.",
        {"mu": 0.245},
    ),
    (
        "A locomotive of mass 60 t pulls three wagons of mass 20 t each. The locomotive exerts a "
        "pulling force of 90 kN. Neglect friction. Find the acceleration of the train.",
        {"a": 0.75},
    ),
    (
        "A student pulls a 6.0 kg suitcase along the floor of an airport at constant speed. The "
        "strap makes an angle of 40° with the horizontal and the tension in it is 25 N. Find the "
        "friction force and the normal force.",
        {"f": 19.151, "N": 42.73},
    ),
    (
        "A bag of sand of mass 30 kg is lowered by a rope from a window. If the rope can only "
        "stand a tension of 240 N, with what minimum acceleration must the bag go down?",
        {"a": 1.8},
    ),
    (
        "A block A of mass 3 kg rests on a rough horizontal table (μ = 0.4) and is attached to a "
        "string that passes over a frictionless pulley to block B. The system moves with constant"
        " speed. What is the mass of B?",
        {"m": 1.2},
    ),
    (
        "Three forces act on a body at one point: 5 N to the east, 7 N to the north and 5 N to "
        "the west. What is the resultant?",
        {"F": 7.0},
    ),
    (
        "A car of mass 1000 kg travelling at 72 km/h is brought to rest in 5 s by applying the "
        "brakes. Calculate the retardation and the retarding force.",
        {"a": 4.0, "F": 4000.0},
    ),
    (
        "An object with a mass of 10 kg sits on a ramp at 15°. Is a coefficient of static "
        "friction of 0.25 enough to keep it from sliding? If not, what is its acceleration if μk "
        "= 0.2?",
        {"a": 0.64321},
    ),
    (
        "A mass of 2 kg stretches a spring by 10 cm. What will the period be when a mass of 3 kg "
        "oscillates on the same spring?",
        {"period": 0.77734},
    ),
    (
        "Two masses, 1.5 kg and 1.0 kg, hang over a pulley. They are held at the same height, 0.8"
        " m above the ground, and let go. With what speed does the heavier one hit the ground?",
        {"v": 1.7709},
    ),
    (
        "A child pulls a sledge of mass 10 kg up a snowy hill with a slope of 12° at a constant "
        "speed. The rope is parallel to the slope. The friction force is 15 N. What force does "
        "the child need?",
        {"F": 35.375},
    ),
    (
        "A crate rests on a flatbed truck. The truck starts from rest and accelerates uniformly "
        "to 18 m/s in 9 s without the crate slipping. What is the minimum coefficient of static "
        "friction between crate and truck?",
        {"mu": 0.20408},
    ),
    (
        "A 70 kg passenger stands in an elevator. The elevator starts from rest and reaches a "
        "speed of 3 m/s upward in 2 s. What does the floor push on him with during this time?",
        {"N": 791.0},
    ),
    (
        "A 5 kg block is pulled up a 37° incline by a 60 N force parallel to the incline. μk = "
        "0.25. The block starts from rest. Find its speed after 2 s.",
        {"v": 8.2911},
    ),
    (
        "1. A box of mass 24 kg is pulled by a rope on a rough horizontal floor.\n   i) When the "
        "rope is horizontal and the tension is 70 N the box is just about to slide. Find the "
        "coefficient of static friction.\n   ii) The rope is now held at 30° above the horizontal."
        " What tension makes the box just begin to slide?",
        {"mu": 0.29762, "T": 68.977},
    ),
    (
        "A frictionless cart of mass 0.8 kg is attached to a hanging weight of mass 0.2 kg by a "
        "thread over a pulley. After how many seconds has the cart moved 0.5 m from rest?",
        {"t": 0.71429},
    ),
    (
        "A truck weighing 40 000 N is parked on a hill with a slope of 10°. What friction force "
        "holds it in place and what is the normal force?",
        {"f": 6945.9, "N": 39392.0},
    ),
    (
        "Ravi pushes two boxes placed in contact on a smooth floor. The box next to him has mass "
        "8 kg and the other one has mass 4 kg. He applies a force of 36 N. Find the acceleration "
        "of the boxes and the force with which the 4 kg box pushes back on the 8 kg box.",
        {"a": 3.0, "C": 12.0},
    ),
    (
        "A sphere of weight 15 N hangs from a string attached to a wall-mounted hook; a "
        "horizontal force holds it so that the string makes an angle of 20° with the vertical. "
        "What is the tension in the string?",
        {"T": 15.963},
    ),
    (
        "The driving force on a motorbike is 800 N and it accelerates at 2.5 m/s². The resistance"
        " is 250 N. What is the total mass of the bike and rider?",
        {"m": 220.0},
    ),
    (
        "A box of mass 5 kg on a smooth table is connected to two hanging loads of 3 kg and 2 kg "
        "by strings which run over pulleys at opposite ends of the table. Find the acceleration "
        "and the tensions in the two strings.",
        {"a": 0.98, "T1": 26.46, "T2": 21.56},
    ),
    (
        "A parachutist of total mass 95 kg is falling at 50 m/s when she opens her parachute. The"
        " drag force is then 2500 N. What is her deceleration at that moment?",
        {"a": 16.516},
    ),
    (
        "A block is sent up a 30° rough incline with an initial speed of 6 m/s. The coefficient "
        "of friction is 0.2. How far up does it go, and what is its speed when it returns to its "
        "starting point?",
        {"s": 2.7283, "v": 4.1804},
    ),
    (
        "A gymnast of mass 50 kg hangs at rest from two ropes, each at 20° to the vertical. Find "
        "the tension in each rope.",
        {"T": 260.72},
    ),
    (
        "A crate on a horizontal floor needs 150 N to start moving and 110 N to keep it moving at"
        " a steady speed. Its mass is 35 kg. Find μs and μk.",
        {"mus": 0.43732, "muk": 0.3207},
    ),
    (
        "A tugboat tows a barge of mass 50 000 kg with a cable. The drag on the barge is 4 kN and"
        " it speeds up at 0.02 m/s². What is the tension in the cable?",
        {"T": 5000.0},
    ),
    (
        "A 20 kg box is pushed along a rough floor by a horizontal force of 100 N; μ = 0.3. (a) "
        "Find its acceleration. (b) After 4 s the force is removed. How long does it take to "
        "stop?",
        {"a": 2.06, "t": 2.8027},
    ),
    (
        "A lift of total mass 900 kg moves on a single cable. Find the tension in the cable (a) "
        "when it accelerates upwards at 1.2 m/s², (b) when it moves at constant speed, (c) when "
        "it instead accelerates downward at 2.0 m/s².",
        {"T1": 9900.0, "T2": 8820.0, "T3": 7020.0},
    ),
    (
        "A 6 kg box and a 4 kg box touch each other on a smooth floor. A 30 N force pushes the 6 "
        "kg box towards the 4 kg box. (a) What is the contact force? (b) Now you push from the "
        "other side, on the 4 kg box, with the same force. What is the contact force now?",
        {"C1": 12.0, "C2": 18.0},
    ),
    (
        "A block of mass 5 kg rests on a rough floor with μs = 0.5 and μk = 0.3. A horizontal "
        "force F pulls it. (a) What is the friction force if F = 10 N? (b) Now suppose F = 40 N. "
        "What is the acceleration?",
        {"f": 10.0, "a": 5.06},
    ),
    (
        "A 2 kg block hangs from a spring with k = 400 N/m. (a) Find the extension. (b) The block"
        " is replaced by a 5 kg block. Find the new extension. (c) Find the period of oscillation"
        " of the 5 kg block.",
        {"x1": 0.049, "x2": 0.1225, "period": 0.70248},
    ),
    (
        "A toy car of mass 0.5 kg is pulled along a smooth track by a spring of stiffness 40 N/m."
        " (a) How much does the spring stretch when the acceleration is 2 m/s²? (b) What is the "
        "acceleration when the spring is stretched by 5 cm?",
        {"x": 0.025, "a": 4.0},
    ),
    (
        "Two springs, k1 = 200 N/m and k2 = 300 N/m, are connected in series and hang from a "
        "ceiling. A 3 kg load hangs from them. Find the total extension.",
        {"x": 0.245},
    ),
    (
        "An unloaded spring is 20.0 cm long. With a 400 g mass on it, it is 28.0 cm long. How "
        "long is it with a 250 g mass?",
        {"length": 0.25},
    ),
    (
        "A spring of force constant 150 N/m is attached to a wall and a 1.5 kg block on a smooth "
        "table. The block is pulled 8.0 cm away from the wall and let go. Find the acceleration "
        "just after release and the period.",
        {"a": 8.0, "period": 0.62832},
    ),
    (
        "A mass hung from a spring bobs up and down 15 times in 12 s. The spring constant is 90 "
        "N/m. What is the mass?",
        {"m": 1.459},
    ),
    (
        "Two forces of 30 N and 40 N act on a point. The angle between them is 90°. Find the size"
        " of their resultant and the angle it makes with the 40 N force.",
        {"F": 50.0, "between": 36.87},
    ),
    (
        "A 10 kg object is pulled by two horizontal ropes on frictionless ice: 50 N to the north "
        "and 50 N to the east. Find its acceleration.",
        {"a": 7.0711},
    ),
    (
        "On a force table, string A pulls with 2.0 N at 30° and string B with 3.0 N at 150°, both"
        " measured from the x-axis. Find the force needed in string C to balance them.",
        {"F": 2.6458},
    ),
    (
        "Three people pull on ropes tied to a ring. Ann pulls with 100 N due east, Bob with 120 N"
        " due north. The ring does not move. With what force does Cara pull?",
        {"F": 156.2},
    ),
    (
        "A particle is acted on by a force of 10 N on a bearing of 030° and a force of 15 N on a "
        "bearing of 120°. Find the magnitude of the resultant force.",
        {"F": 18.028},
    ),
    (
        "A mass of 25 kg hangs from a ring. The ring is held by a rope A at 60° to the ceiling "
        "and a horizontal rope B tied to a wall. Find the tensions in A and B.",
        {"TA": 282.9, "TB": 141.45},
    ),
    (
        "A shop sign of weight 300 N is hung by two chains, each making 55° with the horizontal. "
        "What is the tension in each chain?",
        {"T": 183.12},
    ),
    (
        "A lorry carries a box. The coefficient of static friction between box and lorry is 0.5. "
        "The lorry travels at 20 m/s. What is the shortest distance in which it can stop without "
        "the box sliding?",
        {"s": 40.816},
    ),
    (
        "A 1200 kg car tows an 800 kg caravan on a level road at a steady 25 m/s. The resistances"
        " are 300 N on the car and 500 N on the caravan. (a) Find the driving force. (b) Find the"
        " tension in the tow bar. (c) The driving force is increased to 2800 N. Find the "
        "acceleration.",
        {"F": 800.0, "T": 500.0, "a": 1.0},
    ),
    (
        "In the previous arrangement a block A of 4 kg on a smooth table is joined by a string "
        "over a pulley to a block B of 1 kg hanging. (a) Find the acceleration. (b) An extra 1 kg"
        " is added to B. What is the acceleration now?",
        {"a1": 1.96, "a2": 3.2667},
    ),
    (
        "Block A has twice the mass of block B. They are joined by a string over a smooth pulley "
        "and released. If B has a mass of 1.5 kg, find the acceleration and the tension.",
        {"a": 3.2667, "T": 19.6},
    ),
    (
        "A cyclist of mass 70 kg on a 10 kg bike freewheels down a hill of 4° at constant speed. "
        "What is the total resistance? She then starts to pedal and applies a forward force of 60"
        " N. What is her acceleration?",
        {"R": 54.689, "a": 0.75},
    ),
    (
        "A 45 kg crate is on a 25° ramp. (a) What minimum force parallel to the ramp keeps it "
        "from sliding down if μs = 0.3? (b) What force parallel to the ramp just starts it moving"
        " up?",
        {"F1": 66.47, "F2": 306.28},
    ),
    (
        "A 3 kg box is released from rest at the top of a smooth 5 m long slope that makes 20° "
        "with the horizontal. (a) What is its acceleration? (b) How long does it take to reach "
        "the bottom? (c) How fast is it going there?",
        {"a": 3.3518, "t": 1.7273, "v": 5.7895},
    ),
    (
        "A 0.4 kg ball falls through oil with a drag force of 1.5 N. a) Find its acceleration. b)"
        " Later it falls at constant speed. What is the drag force now?",
        {"a": 6.05, "R": 3.92},
    ),
    (
        "A rope pulls a 50 kg crate up a vertical shaft. The rope breaks if the tension is more "
        "than 600 N. What is the largest acceleration the crate can have?",
        {"a": 2.2},
    ),
    (
        "A block of mass 4 kg slides along a floor at 6 m/s and stops after 3 s. Find the "
        "friction force and the coefficient of friction.",
        {"f": 8.0, "mu": 0.20408},
    ),
    (
        "Two identical blocks of mass 3 kg are connected by a string. One is on a smooth "
        "horizontal table, the other hangs over the edge. Find the acceleration and tension.",
        {"a": 4.9, "T": 14.7},
    ),
    (
        "Find the tension in the string and the acceleration if a 2 kg mass and a 6 kg mass are "
        "tied to the ends of a string going over a pulley.",
        {"a": 4.9, "T": 29.4},
    ),
    (
        "A man pushes a 30 kg lawnmower with a force of 150 N directed along the handle, which is"
        " at 40° to the horizontal. Resistance is 50 N. Find the acceleration and the normal "
        "force.",
        {"a": 2.1636, "N": 390.42},
    ),
    (
        "A bucket of water of mass 12 kg is raised from a well by a rope. It speeds up from rest "
        "to 1.5 m/s in the first 2 m. What is the tension?",
        {"T": 124.35},
    ),
    (
        "A coin is placed on a book. The book is tilted slowly and the coin begins to slide when "
        "the angle is 22°. What is the coefficient of static friction? If the coefficient of "
        "kinetic friction is 0.3, what is the acceleration of the coin at this angle?",
        {"mu": 0.40403, "a": 0.94522},
    ),
    (
        "A dog pulls a sled of mass 25 kg with a force of 80 N at 15° above the horizontal. The "
        "coefficient of kinetic friction is 0.15. Starting from rest, how far does the sled go in"
        " 6 s?",
        {"s": 31.414},
    ),
    (
        "Two blocks 2 kg and 3 kg are tied together by a string on a rough table (coefficient "
        "0.25). The 3 kg block is pulled so that both move at constant velocity. Find the pulling"
        " force and the tension.",
        {"F": 12.25, "T": 4.9},
    ),
    (
        "A box weighs 500 N. It is pulled across a floor by a rope at 30° above the horizontal "
        "with a tension of 200 N at constant velocity. Find the coefficient of kinetic friction.",
        {"mu": 0.43301},
    ),
    (
        "A 2.0-kg block sits on a 5.0-kg block. The 5.0-kg block is on a frictionless floor and a"
        " 14 N force pulls it. They move together. What is the friction force between the blocks?",
        {"f": 4.0},
    ),
    (
        "A mass of 3 kg on a slope of 35° is held at rest by a horizontal push. The slope is "
        "smooth. How big is the push?",
        {"F": 20.586},
    ),
    (
        "A car goes up a 6° hill. The car has a mass of 1000 kg, the engine gives 3000 N and the "
        "resistance is 600 N. What is the acceleration?",
        {"a": 1.3756},
    ),
    (
        "A 7 kg mass is attached to a rope and lowered with an acceleration of g/4. What is the "
        "tension?",
        {"T": 51.45},
    ),
    (
        "A sledge loses contact with... sorry. A sledge of mass 20 kg slides on ice at 4 m/s. The"
        " friction coefficient is 0.05. How far does it slide?",
        {"s": 16.327},
    ),
    (
        "A 60 kg student on a skateboard pushes off a wall with a force of 90 N. What is her "
        "acceleration while she pushes?",
        {"a": 1.5},
    ),
    (
        "A wooden crate has a mass of 32 kg and stands on a concrete floor. A warehouse worker "
        "applies a steady horizontal push of 180 N to it. Given that the coefficient of dynamic "
        "friction is 0.42, work out the crate's acceleration and the distance it covers in the "
        "first 3.0 s.",
        {"a": 1.509, "s": 6.7905},
    ),
    (
        "Calculate the resultant force on a 0.15 kg cricket ball that accelerates at 40 m/s².",
        {"F": 6.0},
    ),
    (
        "The diagram shows a block P of mass 2 kg on a rough horizontal shelf, joined by a light "
        "inextensible string over a smooth pulley at the edge of the shelf to a block Q of mass "
        "1.5 kg hanging freely. When the system is released from rest, the acceleration is 2.4 m "
        "s⁻². Calculate (a) the tension in the string, (b) the coefficient of friction between P "
        "and the shelf.",
        {"T": 11.1, "mu": 0.32143},
    ),
    (
        "Tom (mass 50 kg) stands on bathroom scales in a lift. The scales read 560 N. Is the lift"
        " accelerating upwards or downwards, and how large is the acceleration?",
        {"a": 1.4},
    ),
    (
        "Two skaters hold a light rope. A 60 kg skater is pulled by the rope with 48 N on smooth "
        "ice. What acceleration does the skater have?",
        {"a": 0.8},
    ),
    (
        "A roller coaster car with a mass of 500 kg is pulled up a 30° slope by a chain at a "
        "constant speed of 2 m/s. Ignoring friction, determine the pull of the chain.",
        {"F": 2450.0},
    ),
    (
        "When a horizontal force of 24 N acts on a box it moves at constant velocity. When the "
        "force is increased to 36 N, the box accelerates at 1.5 m/s². Find the mass of the box.",
        {"m": 8.0},
    ),
    (
        "A block starts moving up a frictionless ramp of 22° at 5.0 m/s. (a) How far up the ramp "
        "does it travel? (b) How long does it take to get there?",
        {"s": 3.4049, "t": 1.362},
    ),
    (
        "Bricks of total mass 18 kg are hauled up by a rope passing over a fixed pulley. The "
        "bricks accelerate upward at 0.60 m/s². With what force must the worker pull the rope?",
        {"F": 187.2},
    ),
    (
        "A dresser of mass 60 kg sits on a floor where μs = 0.38 and μk = 0.25. You push "
        "horizontally with 200 N. Does it move? Calculate the friction force on the dresser.",
        {"f": 200.0},
    ),
    (
        "A book of weight 12 N lies on a table. A second book of weight 8 N is placed on top of "
        "it. Find the force the table exerts on the lower book.",
        {"N": 20.0},
    ),
    (
        "The coefficient of static friction between a box and a ramp is 0.65. To what angle can "
        "the ramp be raised before the box slides?",
        {"theta": 33.024},
    ),
    (
        "A plane of mass 3500 kg starts from rest and needs a speed of 45 m/s to take off. Its "
        "engines give a constant thrust of 9 kN and resistances can be neglected. What length of "
        "runway does it need?",
        {"s": 393.75},
    ),
    (
        "A motorboat pulls two inflatable tubes in a line, each of mass 90 kg with its rider, "
        "with ropes. The drag on each tube is 120 N. The boat accelerates at 0.8 m/s². Find the "
        "tension in each rope.",
        {"T1": 192.0, "T2": 384.0},
    ),
    (
        "A 14 kg sack of potatoes is lifted from the ground by a rope and reaches a speed of 2.4 "
        "m/s after rising 3 m. Work out the tension in the rope.",
        {"T": 150.64},
    ),
    (
        "A skydiver has a total mass of 90 kg. Just after jumping she accelerates at 9.8 m/s². "
        "Later the air resistance is 540 N. What is her acceleration then?",
        {"a": 3.8},
    ),
    (
        "A light spring extends by 3.5 cm when a load of 7.0 N is attached. Work out (a) the "
        "spring constant in N/m, (b) the extension with a load of 12 N.",
        {"k": 200.0, "x": 0.06},
    ),
    (
        "The mass in a mass-spring oscillator on a smooth table is 0.25 kg and its period is 0.50"
        " s. Calculate the spring constant.",
        {"k": 39.478},
    ),
    (
        "A 2.0 kg book is pushed up along a wall with constant speed by a force of 45 N at 50° "
        "above the horizontal. Find the coefficient of kinetic friction between the book and the "
        "wall.",
        {"mu": 0.51415},
    ),
    (
        "Forces of 7 N and 24 N act at right angles on an object of mass 5 kg. Find the "
        "acceleration.",
        {"a": 5.0},
    ),
    (
        "A 3.0 kg mass hangs at the end of a rope. Find the tension if the mass (a) is at rest, "
        "(b) accelerates upward at 2.0 m/s², (c) accelerates downward at 2.0 m/s².",
        {"T1": 29.4, "T2": 35.4, "T3": 23.4},
    ),
    (
        "Block 1 of mass 5 kg sits on a frictionless ramp inclined at 40° and is tied by a cord "
        "over a pulley to block 2 of mass 5 kg, which hangs. What is the magnitude of the "
        "acceleration of each block and what is the tension in the cord?",
        {"a": 1.7503, "T": 40.248},
    ),
    (
        "What horizontal force must be applied to a 12 kg box on a smooth 28° incline to hold it "
        "still?",
        {"F": 62.529},
    ),
    (
        "A train consists of an engine of mass 50 tonnes and two coaches of mass 30 tonnes each. "
        "The engine produces a tractive force of 66 kN. The resistance to motion is 100 N per "
        "tonne. Find the acceleration and the tension in the coupling between the engine and the "
        "first coach.",
        {"a": 0.5, "T": 36000.0},
    ),
    (
        "A trunk of mass 40 kg is dragged up a rough ramp inclined at 18° by a rope that makes an"
        " angle of 25° with the ramp. The coefficient of friction is 0.35 and the trunk moves "
        "with constant velocity. Determine the tension in the rope.",
        {"T": 238.68},
    ),
    (
        "A 1.5 kg toy train engine pulls two 0.5 kg wagons with an acceleration of 0.4 m/s². "
        "Friction can be ignored. Find the force in the link between the engine and the first "
        "wagon.",
        {"T": 0.4},
    ),
    (
        "A child on a sled, together 38 kg, slides down a 15° hill. The kinetic friction "
        "coefficient is 0.12. How long do they take to cover 40 m from rest?",
        {"t": 7.5579},
    ),
    (
        "Two boxes with masses 11 kg and 4 kg are connected by a rope that runs over a pulley. "
        "The 4 kg box hangs, the 11 kg box is on a table with friction coefficient 0.45. Do the "
        "boxes move when released? Find the friction force on the 11 kg box.",
        {"f": 39.2},
    ),
    (
        "A person pulls down on one end of a rope over a pulley with a force of 250 N. A 20 kg "
        "crate hangs on the other end. What is the crate's acceleration?",
        {"a": 2.7},
    ),
    (
        "A box is given a push so that it slides across a floor with an initial speed of 3.5 m/s."
        " The coefficient of kinetic friction is 0.30. How far does the box slide, and for how "
        "long?",
        {"s": 2.0833, "t": 1.1905},
    ),
    (
        "Cable cars: a cabin of mass 700 kg hangs from two cables. Cable 1 makes an angle of 12° "
        "with the horizontal to the left, cable 2 makes an angle of 15° with the horizontal to "
        "the right. Find the tension in each cable.",
        {"T1": 14596.0, "T2": 14780.0},
    ),
    (
        "In a laboratory a glider of mass 0.30 kg on an air track is pulled by a thread that "
        "passes over a light pulley to a falling mass of 0.05 kg. Work out how fast the glider is"
        " moving after 0.80 m.",
        {"v": 1.4967},
    ),
    (
        "A 5 kg box and a 3 kg box are stacked on the floor of an elevator, which accelerates up "
        "at 1.2 m/s². The 3 kg box is on top. What is the force between the two boxes?",
        {"C": 33.0},
    ),
    (
        "An 80 kg man slides down a vertical pole. The friction force on him is 600 N. What is "
        "his acceleration?",
        {"a": 2.3},
    ),
    (
        "A block of mass 6 kg rests on a rough plane inclined at angle α to the horizontal, where"
        " tan α = 5/12. The block is in limiting equilibrium. Find the coefficient of friction "
        "and the normal reaction.",
        {"mu": 0.41667, "N": 54.277},
    ),
    (
        "A van tows a car using a tow rope. The car has a mass of 950 kg and the resistance to "
        "its motion is 180 N. The rope pulls it with 750 N. What is the car's acceleration?",
        {"a": 0.6},
    ),
)

#: Questions whose reading is known word for word, because the answer is a formula or because
#: another reading would give an answer too.
#: Kinds of wording that used to be misread or refused, each in several different forms.
KINDS: tuple[tuple[str, dict[str, float]], ...] = (
    # Several riders, crates or wagons with one mass each.
    (
        "A lift of mass 600 kg carries three miners whose average mass is 80 kg. The lift "
        "accelerates upwards at 1.2 m/s². Find the tension in the cable.",
        {"T": 9240.0},
    ),
    (
        "An elevator of mass 850 kg holds five passengers of 70 kg each. It rises with an "
        "acceleration of 0.8 m/s². What is the tension in the supporting cable?",
        {"T": 12720.0},
    ),
    (
        "A lorry of mass 3000 kg is carrying six crates, each of mass 250 kg. The driving "
        "force is 9000 N and the resistance is 1800 N. Find the acceleration of the lorry.",
        {"a": 1.6},
    ),
    (
        "A locomotive of mass 40 tonnes pulls three identical wagons each of mass 15 tonnes "
        "along a level track. The acceleration is 0.2 m/s² and resistance is negligible. Find "
        "the tension in each coupling.",
        {"T1": 9000.0, "T2": 6000.0, "T3": 3000.0},
    ),
    (
        "A lift has mass 500 kg and there are 4 people in it with a mean mass of 65 kg. It "
        "moves down with an acceleration of 1.5 m/s². Calculate the tension in the lift cable.",
        {"T": 6308.0},
    ),
    (
        "A toboggan of mass 12 kg carries two children of mass 29 kg each. It is pulled over "
        "smooth level ice by a horizontal rope with a tension of 105 N. Find the acceleration.",
        {"a": 1.5},
    ),
    (
        "Two women, each of mass 60 kg, and a lift of mass 480 kg are raised by a cable with "
        "an acceleration of 0.5 m/s². Find the tension in the cable.",
        {"T": 6180.0},
    ),
    (
        "A trolley of mass 20 kg is loaded with ten bricks of mass 3 kg each. What horizontal "
        "force gives the loaded trolley an acceleration of 0.6 m/s² on a smooth floor?",
        {"F": 30.0},
    ),
    (
        "A cage of mass 1200 kg brings eight miners, whose average mass is 75 kg, up a shaft. "
        "What is the tension in the cable when the cage moves at constant speed?",
        {"T": 17640.0},
    ),
    (
        "A tractor pulls four equal trailers, each of mass 500 kg, in a row along a level road "
        "with an acceleration of 0.4 m/s². Friction is negligible. Find the force in every "
        "coupling.",
        {"T1": 800.0, "T2": 600.0, "T3": 400.0, "T4": 200.0},
    ),
    (
        "A sledge of mass 15 kg with three boxes of 5 kg each on it is pulled at constant "
        "speed over level snow. The coefficient of friction is 0.1. Find the horizontal pull.",
        {"F": 29.4},
    ),
    (
        "A boat of mass 200 kg has three rowers of average mass 80 kg on board. A tow rope "
        "pulls it with a force of 550 N against a resistance of 110 N. Find the acceleration.",
        {"a": 1.0},
    ),
    (
        "A hoist cage of mass 950 kg carries a group of nine miners with an average mass of 82 "
        "kg. Find the tension in the rope when it is lowered with an acceleration of 0.6 m/s².",
        {"T": 15529.6},
    ),
    (
        "Two passengers, 60 kg each, and a driver of mass 80 kg travel in a car of mass 1000 "
        "kg. The resultant driving force on the car is 2400 N. Find the acceleration.",
        {"a": 2.0},
    ),
    (
        "A flat truck of mass 8 tonnes carries four containers of mass 2.5 tonnes each. What "
        "braking force slows it down at 1.5 m/s²?",
        {"F": 27000.0},
    ),
    (
        "Seven sacks, each of mass 40 kg, are lifted together by a crane with an acceleration "
        "of 0.4 m/s². Find the tension in the crane's cable.",
        {"T": 2856.0},
    ),
    (
        "Four trolleys, each of mass 25 kg, are coupled in a line and pulled with a force of "
        "150 N along a smooth floor. Find the acceleration.",
        {"a": 1.5},
    ),
    (
        "Three equal masses of 2 kg are connected by strings and pulled along a smooth table "
        "by a force of 12 N. Find the acceleration and the tension in each string.",
        {"a": 2.0, "T1": 4.0, "T2": 8.0},
    ),
    (
        "A sled weighing 50 N carries two bags weighing 100 N each. The coefficient of kinetic "
        "friction is 0.2. What horizontal force keeps the sled moving at constant speed?",
        {"F": 50.0},
    ),
    (
        "A minibus has mass 2000 kg when empty. It now carries 10 passengers whose average "
        "mass is 65 kg. The engine provides 5300 N. Find the acceleration if there is no "
        "resistance.",
        {"a": 2.0},
    ),
    # Parts of a lift question, some at a steady speed.
    (
        "A 70 kg man stands on a scale in a lift. Find the reading of the scale in newtons "
        "when the lift (a) goes up with an acceleration of 1.8 m/s², (b) comes down at a "
        "uniform speed of 2 m/s, (c) goes down with an acceleration of 1.8 m/s².",
        {"Na": 812.0, "Nb": 686.0, "Nc": 560.0},
    ),
    (
        "A girl of mass 45 kg is in an elevator. What force does the floor exert on her if the "
        "elevator (i) comes down at a uniform speed of 4 m/s, (ii) goes up with an "
        "acceleration of 2.2 m/s²?",
        {"Na": 441.0, "Nb": 540.0},
    ),
    (
        "A lift of total mass 900 kg hangs from a steel cable. Calculate the tension in the "
        "cable when the lift (a) goes up with an acceleration of 1.1 m/s² (b) goes up at a "
        "steady speed of 3.5 m/s (c) comes down with a retardation of 0.9 m/s².",
        {"Ta": 9810.0, "Tb": 8820.0, "Tc": 9630.0},
    ),
    (
        "A 60 kg passenger stands in a lift. Show what the scale reads when the lift (a) comes "
        "down at a constant speed of 1.5 m/s, (b) comes down with an acceleration of 1.5 m/s².",
        {"Na": 588.0, "Nb": 498.0},
    ),
    (
        "A parcel of mass 8 kg rests on the floor of a lift. Determine the normal reaction "
        "when the lift is (a) moving upwards with a uniform velocity of 5 m/s; (b) moving "
        "upwards with an acceleration of 1.2 m/s²; (c) falling freely.",
        {"Na": 78.4, "Nb": 88.0},
    ),
    (
        "A student of mass 55 kg weighs himself in a lift. What is his apparent weight if the "
        "lift (1) rises at a uniform speed of 2.5 m/s, (2) descends with an acceleration of "
        "0.8 m/s²?",
        {"Na": 539.0, "Nb": 495.0},
    ),
    (
        "A box of mass 12 kg stands on a scale in a lift. What is the reading of the scale if "
        "the lift (a) comes down at a uniform speed of 3 m/s (b) goes up with an acceleration "
        "of 0.7 m/s² (c) comes down with an acceleration of 0.7 m/s²?",
        {"Na": 117.6, "Nb": 126.0, "Nc": 109.2},
    ),
    (
        "Find the force that a 65 kg man exerts on the floor of a lift which (i) goes up with "
        "an acceleration of 2 m/s², (ii) moves down at a steady speed of 3 m/s, (iii) goes up "
        "slowing down at 1 m/s².",
        {"Na": 767.0, "Nb": 637.0, "Nc": 572.0},
    ),
    (
        "A mass of 5 kg hangs from a spring balance fixed to the ceiling of a lift. State what "
        "the balance shows when the lift (a) descends at 2 m/s without changing speed, (b) "
        "ascends with acceleration 1.5 m/s².",
        {"Na": 49.0, "Nb": 56.5},
    ),
    (
        "Show that the reading of a scale on which a 50 kg boy stands is 590 N when the lift "
        "goes up with an acceleration of 2 m/s².",
        {"N": 590.0},
    ),
    # The force on somebody with a name.
    (
        "A lift is accelerating downwards at 1.4 m/s². What is the force of the lift floor on "
        "Maria, whose mass is 52 kg?",
        {"N": 436.8},
    ),
    (
        "Karim, of mass 80 kg, is standing in a lift which has an acceleration downwards at "
        "2.3 m/s². Force exerted by the floor on Karim?",
        {"N": 600.0},
    ),
    (
        "The force on Priya from the floor of a lift, when the lift accelerates downwards at "
        "0.8 m/s² and Priya has mass 50 kg.",
        {"N": 450.0},
    ),
    (
        "Olga has a mass of 64 kg. She rides in a lift accelerating upwards at 1.25 m/s². How "
        "large is the force of the floor on Olga?",
        {"N": 707.2},
    ),
    (
        "Tomas (75 kg) stands in an elevator that moves with acceleration 1 m/s² downwards. "
        "The force that the elevator floor exerts on Tomas is needed.",
        {"N": 660.0},
    ),
    (
        "Ewa, mass 48 kg, is in a lift accelerating downwards at 1.8 m/s². What force does Ewa "
        "exert on the floor of the lift?",
        {"N": 384.0},
    ),
    (
        "A lift accelerates downwards at 2 m/s². Work out the contact force between the floor "
        "and Hassan, who has a mass of 68 kg.",
        {"N": 530.4},
    ),
    (
        "An elevator has an acceleration of 1.5 m/s² downwards. Force of the elevator on Mei, "
        "mass 54 kg?",
        {"N": 448.2},
    ),
    (
        "Jonas has a mass of 90 kg and stands in a lift that is speeding up downwards at 0.5 "
        "m/s². I need the force from the floor on Jonas.",
        {"N": 837.0},
    ),
    (
        "What is the force of the lift on Aisha, who has a mass of 58 kg, if it accelerates "
        "downwards at 1.1 m/s²?",
        {"N": 504.6},
    ),
    (
        "Lena (mass 49 kg) is in a lift. The acceleration of the lift is downwards at 1 m/s². "
        "What force acts on Lena from the floor?",
        {"N": 431.2},
    ),
    (
        "Force exerted on Peter by the floor of a lift accelerating downwards at 3 m/s², if "
        "Peter's mass is 72 kg?",
        {"N": 489.6},
    ),
    # Friction that is left out, and coefficients that are the same.
    (
        "A 3 kg block lies on a 5 kg block, which rests on a smooth table. The coefficients of "
        "static and kinetic friction between the blocks may both be taken as 0.30. What is the "
        "largest horizontal force that can be applied to the lower block so that the upper one "
        "does not slip?",
        {"F": 23.52},
    ),
    (
        "Block A of mass 2 kg is placed on top of block B of mass 6 kg. Friction between B and "
        "the floor can be ignored. The coefficient of friction between the blocks is 0.25. A "
        "horizontal force of 12 N is applied to B. Find the acceleration.",
        {"a": 1.5},
    ),
    (
        "A 4 kg box is on top of a 10 kg box on a level floor. Friction between the lower box "
        "and the floor is negligible. The static and kinetic coefficients of friction between "
        "the boxes can both be taken to be 0.50. A force of 98 N pulls the lower box. Find the "
        "acceleration of the lower box and the upper box.",
        {"a1": 7.84, "a2": 4.9},
    ),
    (
        "A crate of mass 20 kg is pushed along a floor by a horizontal force of 50 N. Friction "
        "may be neglected. Find its acceleration.",
        {"a": 2.5},
    ),
    (
        "A block slides down a plane inclined at 25° to the horizontal. The friction between "
        "block and plane may be ignored. Find the acceleration.",
        {"a": 4.14166},
    ),
    (
        "A 6 kg box on a horizontal floor is pulled with 40 N. The coefficients of static and "
        "kinetic friction are both equal to 0.35. Find the acceleration.",
        {"a": 3.23667},
    ),
    (
        "A 2 kg book lies on a 3 kg book, which lies on a table. Friction with the table is so "
        "slight that it may be disregarded. Between the books both coefficients of friction, "
        "static and kinetic, are 0.4. A force of 10 N pulls the lower book. Find the friction "
        "force on the upper book.",
        {"f": 4.0},
    ),
    (
        "Two blocks, P of 4 kg and Q of 1 kg, are connected by a string over a pulley. P lies "
        "on a table, Q hangs. Negligible friction acts between P and the table. Find the "
        "acceleration.",
        {"a": 1.96},
    ),
    (
        "A box of 5 kg rests on a cart of 15 kg. The coefficients of static and kinetic "
        "friction between box and cart may both be taken as 0.40, and friction between the "
        "cart and the floor may be neglected. The cart is pulled with 60 N. Find the "
        "acceleration of the box.",
        {"a": 3.0},
    ),
    (
        "Block P (2 kg) sits on block Q (4 kg), which is on a frictionless floor. For P and Q, "
        "both the static and the kinetic coefficient of friction may be taken as 0.40. Find "
        "the greatest force on Q for which the two move together.",
        {"F": 23.52},
    ),
    (
        "The friction of the floor is negligible. A 3 kg block lies on a 7 kg block and the "
        "coefficient of friction between them is 0.5. A horizontal force of 20 N acts on the 7 "
        "kg block. Find the acceleration.",
        {"a": 2.0},
    ),
    (
        "A trolley of 8 kg is pulled with 24 N along a floor on which friction is negligible. "
        "Find the acceleration.",
        {"a": 3.0},
    ),
    (
        "It can be assumed that friction is absent. A 10 kg block is on a 30° slope. What "
        "force parallel to the slope holds it?",
        {"F": 49.0},
    ),
    (
        "A 4 kg block on a horizontal table is joined by a light string over a pulley to a 1 "
        "kg hanging block. The friction at the pulley can be ignored, and so can the friction "
        "between the block and the table. Find the acceleration.",
        {"a": 1.96},
    ),
    (
        "A 4 kg block on a rough table, μ = 0.1, is joined by a light string over a pulley to "
        "a 2 kg hanging block. Friction in the pulley may be neglected. Find the acceleration.",
        {"a": 2.61333},
    ),
    # Sliding until friction stops it.
    (
        "A curling stone is released with a speed of 3 m/s and slides 30 m. What is the "
        "coefficient of friction between the stone and the ice?",
        {"mu": 0.015306},
    ),
    (
        "A box is given a speed of 6 m/s along a horizontal floor. It stops after 9 m. Find "
        "the coefficient of kinetic friction.",
        {"mu": 0.204082},
    ),
    (
        "A puck leaves the stick at 12 m/s and stops after 60 m on level ice. Calculate the "
        "coefficient of friction.",
        {"mu": 0.122449},
    ),
    (
        "A car travelling at 20 m/s locks its wheels and slides to a halt after 45 m on a "
        "level road. Calculate the coefficient of friction between tyres and road.",
        {"mu": 0.453515},
    ),
    (
        "A wooden block starts with speed 4 m/s on a horizontal table and slides for 2.5 m. "
        "Determine the coefficient of friction.",
        {"mu": 0.326531},
    ),
    (
        "A sledge moving at 8 m/s on level snow slides a distance of 40 m before stopping. "
        "What is the coefficient of friction?",
        {"mu": 0.081633},
    ),
    (
        "A 1.2 kg brick is pushed off with a speed of 5 m/s across a horizontal concrete floor "
        "and is at rest after 3.4 m. How large is the coefficient of kinetic friction?",
        {"mu": 0.37515},
    ),
    (
        "With an initial speed of 14 m/s a car skids on a flat road; the skid marks are 28 m "
        "long. Find the coefficient of friction between the tyres and the road.",
        {"mu": 0.357143},
    ),
    (
        "An ice hockey puck is hit so that it has a speed of 9 m/s. It slides 54 m over the "
        "ice. Find the coefficient of friction.",
        {"mu": 0.076531},
    ),
    (
        "A crate thrown onto a floor with a horizontal speed of 5 m/s comes to a standstill "
        "after 1.8 s. Find μ.",
        {"mu": 0.283447},
    ),
    (
        "A 0.4 kg book is slid across a table with initial speed 2 m/s and moves 0.8 m. What "
        "is the friction force on it?",
        {"f": 1.0},
    ),
    (
        "A skier reaches the flat at 10 m/s and glides for 80 m. Work out the coefficient of "
        "friction between skis and snow.",
        {"mu": 0.063776},
    ),
    (
        "A block is sent off at 7 m/s over a level floor and after 6 m has a speed of 3 m/s. "
        "Find the coefficient of friction.",
        {"mu": 0.340136},
    ),
    (
        "A tile slides after a push with a speed of 3 m/s on a flat roof and covers 1.5 m in "
        "all. What is the coefficient of friction?",
        {"mu": 0.306122},
    ),
    # A cord over a pulley, in the word order of a translation.
    (
        "A body of mass 7 kg is on an inclined plane of angle 30°. To it is tied a cord which "
        "passes over a pulley at the top of the plane, and a weight of mass 5 kg hangs from "
        "the cord. Friction is not present. Find the acceleration and the tension of the cord.",
        {"a": 1.225, "T": 42.875},
    ),
    (
        "On an inclined plane which makes an angle of 25° with the horizontal lies a body of "
        "mass 4 kg. By a cord thrown over a fixed pulley it is connected with a weight of mass "
        "3 kg. The coefficient of friction is 0.1. Determine the acceleration of the body.",
        {"a": 1.3258},
    ),
    (
        "A load of mass 2 kg lies on a smooth inclined plane with the angle 40° at the base. A "
        "thread is attached to the load and thrown over a pulley at the top of the plane; to "
        "the other end of the thread a weight of mass 3 kg is suspended. With what "
        "acceleration do the loads move?",
        {"a": 3.36027},
    ),
    (
        "A body with mass 10 kg is situated on an inclined plane with inclination 35°. A cord "
        "is fastened to the body, it goes over a pulley and at its other end hangs a weight of "
        "mass 8 kg. The coefficient of friction between the body and the plane is 0.2. What is "
        "the acceleration of the system?",
        {"a": 0.340785},
    ),
    (
        "On a smooth slope of 30° a block of 6 kg is kept by a cord, that goes over a pulley; "
        "at the end of the cord a weight is hanging. What mass must the weight have for the "
        "equilibrium?",
        {"m": 3.0},
    ),
    (
        "A body of 5 kg is located on a plane inclined at 37° to the horizon. A cord goes from "
        "the body over a light pulley, and from the cord hangs a weight of mass 4 kg. The "
        "friction is neglected. Find the tension of the cord.",
        {"T": 34.884},
    ),
    (
        "A block with a mass of 9 kg is found on an inclined plane whose angle is 28°. The "
        "block is tied to a cord that goes over a pulley, and at the other end of the cord "
        "hangs a weight with a mass of 6 kg. Without friction, what is the acceleration?",
        {"a": 1.15951},
    ),
    (
        "Upon a smooth plane, inclined 45° to the horizontal, lies a body of 3 kg. A cord ties "
        "it over a pulley with a weight of mass 4 kg, hanging vertically. Find the tension in "
        "the cord.",
        {"T": 28.6794},
    ),
    (
        "There is a body of mass 6 kg on an inclined plane of 32°. The body is connected by "
        "means of a cord, passed over a pulley, with a hanging weight of 5 kg. The coefficient "
        "of friction of the body with the plane is 0.15. Determine the acceleration.",
        {"a": 0.941906},
    ),
    (
        "To a body of mass 2 kg, which is on a smooth plane inclined at 20°, a thread is "
        "attached; it passes over a pulley and carries at its end a weight of mass 1.5 kg. "
        "What are the acceleration and the tension?",
        {"a": 2.28469, "T": 11.273},
    ),
    (
        "Over a pulley at the top of a slope of 30° passes a cord. On one end of it is a body "
        "of mass 8 kg, lying on the slope without friction, and from the other end hangs a "
        "weight of mass 5 kg. With what acceleration does the body move?",
        {"a": 0.753846},
    ),
    # What goes on after one of two has landed.
    (
        "Two particles of mass 3 kg and 5 kg hang at the ends of a light string over a smooth "
        "pulley. They are released from rest with the 5 kg particle 1.6 m above the ground. "
        "The 5 kg particle does not rebound when it strikes the ground. Find the further "
        "distance that the 3 kg particle rises after that.",
        {"s": 0.4},
    ),
    (
        "Particles P (2 kg) and Q (6 kg) are joined by a light inextensible string over a "
        "smooth fixed pulley. Q is 2 m above the floor. The system is released from rest. (a) "
        "Find the acceleration. (b) Find the speed with which Q strikes the floor. (c) When Q "
        "strikes the floor the string goes slack. Find the further height to which P rises.",
        {"a": 4.9, "v": 4.42719, "h": 1.0},
    ),
    (
        "Two masses, 4 kg and 6 kg, are connected by a string passing over a smooth pulley and "
        "released from rest when both are 1 m above the ground. The heavier mass hits the "
        "ground and does not bounce. How much higher does the 4 kg mass rise after this?",
        {"s": 0.2},
    ),
    (
        "A and B are particles of masses 0.5 kg and 0.7 kg attached to the ends of a light "
        "string over a smooth peg. B is held 0.9 m above the floor and released. After B "
        "reaches the floor, without rebounding, the string becomes slack. Find the additional "
        "distance A moves up before coming to instantaneous rest.",
        {"s": 0.15},
    ),
    (
        "Two loads of mass 7 kg and 3 kg hang on a light cord over a smooth pulley. The 7 kg "
        "load is 2.5 m above the ground when they are let go. It stays on the ground after "
        "landing. Find the speed of the loads just before the landing and how far the 3 kg "
        "load continues to rise.",
        {"v": 4.42719, "s": 1.0},
    ),
    (
        "Particles of mass 2 kg and 3 kg are connected by a light string over a smooth pulley. "
        "The 3 kg particle starts 0.5 m above a table and does not rebound after hitting the "
        "table. The string is long enough that the 2 kg particle never reaches the pulley. "
        "Calculate the total height risen by the 2 kg particle.",
        {"h": 0.6},
    ),
    (
        "Two particles A and B, of mass 1 kg and 3 kg, are connected by a light string over a "
        "smooth pulley and are held at rest with B 1 m above the floor. The system is "
        "released. Assume that B does not bounce when it hits the floor. How much further does "
        "A rise after B has landed?",
        {"s": 0.5},
    ),
    (
        "Masses of 2.5 kg and 3.5 kg hang from the ends of a light cord over a smooth pulley. "
        "The larger mass is 1.2 m above the floor. The masses are released from rest and the "
        "larger one strikes the floor with no rebound. Find the speed with which it strikes "
        "the floor and the extra height gained by the smaller mass afterwards.",
        {"v": 1.9799, "s": 0.2},
    ),
    (
        "Two particles P and Q of masses 4 kg and 5 kg hang over a smooth pulley on a light "
        "string. Q is 1.8 m above the ground when released. When Q strikes the ground, the "
        "string goes slack and Q stays there. Find how far P continues to rise.",
        {"s": 0.2},
    ),
    # Between two hanging loads.
    (
        "A cart of mass 4 kg stands on a smooth horizontal table. Strings from each end of the "
        "cart run over pulleys at the two edges of the table to loads of 2 kg on the left and "
        "5 kg on the right, which hang freely. The cart is released and rolls. Find its "
        "acceleration and the tension in each string.",
        {"a": 2.67273, "T1": 24.9455, "T2": 35.6364},
    ),
    (
        "A trolley of mass 3 kg rolls without friction on a level table. It is connected on "
        "the left to a hanging mass of 1 kg and on the right to a hanging mass of 2 kg by "
        "light strings over pulleys on each side. Find the acceleration after the trolley is "
        "released.",
        {"a": 1.63333},
    ),
    (
        "A 6 kg cart on a horizontal table is attached by strings over smooth pulleys at "
        "opposite ends of the table to hanging blocks of 3 kg and 1 kg. The table is smooth. "
        "Calculate the acceleration of the cart and both tensions.",
        {"a": 1.96, "T1": 23.52, "T2": 11.76},
    ),
    (
        "A block of mass 5 kg lies on a rough table, μ = 0.2. Two cords tied to its opposite "
        "sides pass over pulleys and carry loads of 4 kg and 1 kg. When released from rest, "
        "what is the acceleration of the system?",
        {"a": 1.96},
    ),
    (
        "A toy car of 2 kg on a table is pulled to the left by a hanging 0.5 kg load and to "
        "the right by a hanging 1.5 kg load, both on strings over pulleys at the table's "
        "edges. The car rolls freely. How fast does the car accelerate?",
        {"a": 2.45},
    ),
    (
        "On a table is a wagon of 8 kg. From each side a string leads over a pulley to a "
        "hanging load: 6 kg on one side and 2 kg on the other. The friction is negligible. "
        "Find the acceleration once the wagon is released, and the tensions in the strings.",
        {"a": 2.45, "T1": 44.1, "T2": 24.5},
    ),
    (
        "A 5 kg cart rolls on a level table between two hanging loads. A string runs from its "
        "left side over a pulley to a 1 kg load, and another from its right side over a pulley "
        "to a 4 kg load. Friction is negligible. When it is released, what is its acceleration?",
        {"a": 2.94},
    ),
    (
        "A glider of mass 0.4 kg on a horizontal air track is connected at each end by a "
        "string over a pulley to hanging masses of 0.1 kg and 0.3 kg. The glider is released "
        "from rest. Find the acceleration and the tension in each string.",
        {"a": 2.45, "T1": 1.225, "T2": 2.205},
    ),
    (
        "Hanging loads of 7 kg and 3 kg pull a 10 kg cart on a table in opposite directions by "
        "means of strings over pulleys at the two ends. The cart rolls without friction. Find "
        "how fast it accelerates.",
        {"a": 1.96},
    ),
    # Two on a slope, one ahead of the other.
    (
        "Two blocks A (3 kg) and B (5 kg) slide down a slope inclined at 30°, joined by a "
        "light cord. A is in front, lower down the slope. The coefficient of friction is 0.1 "
        "for A and 0.4 for B. Find the acceleration and the tension in the cord.",
        {"a": 2.45997, "T": 4.77396},
    ),
    (
        "Two sledges P and Q of masses 10 kg and 15 kg are connected by a rope and slide down "
        "a hill of 20°. P is ahead of Q. For P the coefficient of friction is 0.05 and for Q "
        "it is 0.2. Find the tension in the rope.",
        {"T": 8.28809},
    ),
    (
        "Boxes A and B, of mass 4 kg and 2 kg, are tied together by a string on a 35° plane. A "
        "is behind B, higher up the plane. The coefficient of friction between A and the plane "
        "is 0.5 and between B and the plane 0.2. The boxes slide down. Find the acceleration.",
        {"a": 2.40997},
    ),
    (
        "Two crates X and Y, each of 8 kg, joined by a cord are on a smooth 25° slope. X is "
        "above Y. A force of 100 N parallel to the slope pulls X up the slope. Find the "
        "acceleration and the tension in the cord.",
        {"a": 2.10834, "T": 50.0},
    ),
    (
        "On a ramp inclined at 40°, block A of mass 1 kg is above block B of mass 3 kg and a "
        "light string joins them. The coefficients of friction are 0.6 for A and 0.1 for B. "
        "They are released. Find the tension in the string.",
        {"T": 2.81521},
    ),
    (
        "Two blocks A and B of mass 2 kg and 6 kg, connected by a string, slide down an "
        "incline of 30°. The friction coefficients are 0.3 for A and 0.1 for B. B is in front "
        "of A. Calculate the acceleration of the blocks and the tension.",
        {"a": 3.62694, "T": 2.54611},
    ),
    (
        "A 6 kg box A and a 4 kg box B are linked by a cable and slide down a 25° slope. B is "
        "below A. The coefficient of kinetic friction is 0.4 for A and 0.1 for B. Find the "
        "acceleration and the tension in the cable.",
        {"a": 1.65475, "T": 6.39491},
    ),
    (
        "Two skiers, Ana (50 kg) and Ben (70 kg), are connected by a rope and slide down a 15° "
        "slope. Ana is in front. The friction coefficient is 0.05 for Ana and 0.15 for Ben. "
        "Find the tension in the rope.",
        {"T": 27.6094},
    ),
    (
        "Blocks A and B of mass 2 kg and 3 kg are tied by a string on a smooth 30° incline. A "
        "is ahead of B as a force of 40 N parallel to the slope pulls A up the slope. Find the "
        "acceleration and the tension.",
        {"a": 3.1, "T": 24.0},
    ),
    (
        "Two crates connected by a rope slide down a chute at 35°. The front one has mass 12 "
        "kg and μ = 0.2; the rear one has mass 8 kg and μ = 0.35. Find the acceleration.",
        {"a": 3.53385},
    ),
    # Forces at a point, and forces with i and j.
    (
        "Two forces of 6 N and 10 N act on a particle at an angle of 60° to each other. A "
        "third force keeps the particle in equilibrium. Find the magnitude of the third force.",
        {"P": 14.0},
    ),
    (
        "Two cables pull on a ring with forces of 300 N and 500 N. The angle between the "
        "cables is 90°. A third cable balances them. What is the force in the third cable?",
        {"P": 583.095},
    ),
    (
        "A particle of mass 2 kg is acted on by the forces (3i − 2j) N and (5i + 8j) N. Find "
        "the magnitude of the acceleration.",
        {"a": 5.0},
    ),
    (
        "A force of (6i + 8j) N acts on a body of mass 4 kg on a smooth horizontal surface. "
        "Find the acceleration.",
        {"a": 2.5},
    ),
    (
        "Forces F1 = (4i + 1j) N, F2 = (−2i + 3j) N act on an object of mass 0.5 kg. Calculate "
        "the magnitude of its acceleration.",
        {"a": 8.94427},
    ),
    (
        "Forces of 8 N and 5 N act on a particle, with an angle of 120° between them. They are "
        "balanced by a third force. Find its size.",
        {"P": 7.0},
    ),
    (
        "Three forces (2i + 5j) N, (3i − j) N and (−i + 8j) N act on a particle. Find the "
        "magnitude of the resultant force.",
        {"F": 12.6491},
    ),
    (
        "The forces (7i − 4j) N, (−2i + 9j) N and P keep a particle in equilibrium. Find the "
        "magnitude of P.",
        {"P": 7.07107},
    ),
    (
        "Two forces, 12 N and 9 N, act at a point at right angles. What third force balances them?",
        {"P": 15.0},
    ),
    (
        "Two dogs pull on a post with forces of 80 N and 50 N. The angle between the leads is "
        "40°. Find the resultant force.",
        {"F": 122.59},
    ),
    (
        "A body of mass 3 kg moves under the action of two forces (2i + 7j) N and (4i + j) N. "
        "Find the magnitude and direction of the acceleration.",
        {"a": 3.33333},
    ),
    (
        "A particle is in equilibrium under three forces: (3i + 4j) N, (−8i + 8j) N and F. "
        "Find the magnitude of F.",
        {"F": 13.0},
    ),
    (
        "The force (5i − 12j) N acts on an object of mass 6.5 kg. What is the size of the "
        "acceleration?",
        {"a": 2.0},
    ),
    (
        "Forces of 7 N and 15 N act on a point with 60° between them. Find the magnitude of "
        "the single force needed for equilibrium.",
        {"P": 19.4679},
    ),
    # Stages of a journey, and one body under two pushes.
    (
        "A lift of mass 750 kg starts from rest and accelerates upwards for 4 s until it "
        "reaches a speed of 6 m/s. It then travels at this constant speed for 10 s and finally "
        "slows down uniformly to rest in 3 s. Find the tension in the cable in each of the "
        "three stages.",
        {"T1": 8475.0, "T2": 7350.0, "T3": 5850.0},
    ),
    (
        "A goods lift of total mass 1200 kg goes up. In the first 2 s its speed increases from "
        "0 to 3 m/s, then it moves at 3 m/s for 8 s, and in the last 5 s its speed decreases "
        "to zero. Calculate the tension in the cable during each stage.",
        {"T1": 13560.0, "T2": 11760.0, "T3": 11040.0},
    ),
    (
        "When a trolley is pushed with a force of 50 N it accelerates at 1.5 m/s². When the "
        "push is 80 N it accelerates at 3 m/s². The resistance is the same in both cases. Find "
        "the mass of the trolley and the resistance.",
        {"m": 20.0, "R": 20.0},
    ),
    (
        "The same crate moves with an acceleration of 0.5 m/s² under a horizontal force of 60 "
        "N and with an acceleration of 2 m/s² under a horizontal force of 120 N. The friction "
        "force is unchanged. Determine the mass of the crate and the friction force.",
        {"m": 40.0, "f": 40.0},
    ),
    (
        "A mine cage of mass 2000 kg descends from rest. It speeds up to 8 m/s in the first 4 "
        "s, keeps this speed for 20 s and then comes to rest in 5 s. Determine the tension in "
        "the cable for each stage of the journey.",
        {"T1": 15600.0, "T2": 19600.0, "T3": 22800.0},
    ),
    (
        "A 70 kg man rides up in a lift. The lift accelerates from rest to 4 m/s in 2 s, runs "
        "at 4 m/s for 6 s and then slows to rest in 4 s. What is the force of the floor on the "
        "man in each stage?",
        {"N1": 826.0, "N2": 686.0, "N3": 616.0},
    ),
    (
        "A car experiences a constant resistance. A driving force of 1500 N gives it an "
        "acceleration of 0.8 m/s² and a driving force of 2400 N gives it an acceleration of "
        "1.7 m/s². Find the mass of the car and the resistance.",
        {"m": 1000.0, "R": 700.0},
    ),
    (
        "A lift cage of mass 640 kg is lowered. It speeds up uniformly from rest to 2.4 m/s in "
        "3 s, goes on at this speed for 12 s and then is brought to rest in 2 s. Find the "
        "cable tension in each stage.",
        {"T1": 5760.0, "T2": 6272.0, "T3": 7040.0},
    ),
    (
        "A lift of mass 500 kg with a load of 300 kg moves upwards from rest. It accelerates "
        "for 2 s to reach 3 m/s, continues at constant speed for 5 s and then decelerates to "
        "rest over 1.5 s. What is the tension in the cable during each phase?",
        {"T1": 9040.0, "T2": 7840.0, "T3": 6240.0},
    ),
    (
        "A lift starts from rest and accelerates upwards at 1.2 m/s² for 3 s, then travels at "
        "constant speed, and finally slows down at 0.9 m/s² until it stops. For each part of "
        "the journey find the force of the floor on a 60 kg passenger.",
        {"N1": 660.0, "N2": 588.0, "N3": 534.0},
    ),
    (
        "A box is pushed over a floor. With a push of 100 N its acceleration is 1 m/s²; with "
        "160 N it is 2.5 m/s². Assuming the same friction each time, find the mass of the box "
        "and the friction force.",
        {"m": 40.0, "f": 60.0},
    ),
    (
        "An engine gives a truck an acceleration of 0.4 m/s² when the driving force is 3000 N "
        "and 0.9 m/s² when it is 5000 N. The resistance stays the same. Calculate the mass of "
        "the truck and the resistance.",
        {"m": 4000.0, "R": 1400.0},
    ),
    (
        "A lift of mass 900 kg accelerates upwards from rest to 5 m/s in 4 s, then moves "
        "steadily for 10 s, then comes to rest in 5 s. Find the tension in the cable during "
        "the last stage.",
        {"T": 7920.0},
    ),
    # All kinds, written before any of them was tried.
    (
        "A gondola of mass 900 kg brings 8 skiers up the mountain; on average a skier with "
        "equipment has a mass of 90 kg. The gondola hangs from a cable. What upward force does "
        "the cable give while the gondola is at rest?",
        {"F": 15876.0},
    ),
    (
        "A removal van of mass 3500 kg contains two pianos of 250 kg each. The driver brakes "
        "and the van slows down at 2.5 m/s². How large is the braking force?",
        {"R": 10000.0},
    ),
    (
        "A dog of mass 18 kg sits in a lift. The lift moves up and is slowing down at 1.3 "
        "m/s². What is the normal force on the dog?",
        {"N": 153.0},
    ),
    (
        "A shopping trolley of mass 14 kg is pushed with a horizontal force of 45 N against a "
        "resistance of 17 N. Find (a) its acceleration (b) its speed after 3 s if it starts "
        "from rest.",
        {"a": 2.0, "v": 6.0},
    ),
    (
        "A wooden block of mass 0.60 kg is pressed against a vertical wall by a horizontal "
        "force of 25 N and does not move. Find the friction force on the block.",
        {"f": 5.88},
    ),
    (
        "A box of mass 9 kg is at rest on a plank. One end of the plank is slowly raised, and "
        "the box begins to slide when the angle reaches 24°. (a) Find the coefficient of "
        "static friction. (b) The plank is held at 24° and the coefficient of kinetic friction "
        "is 0.36. Find the acceleration of the box.",
        {"mu": 0.445229, "a": 0.763031},
    ),
    (
        "Two masses hang from a string over a light frictionless pulley. One of them is 1.8 "
        "kg, the other 2.2 kg. How long does it take the heavier mass to fall 0.75 m from rest?",
        {"t": 1.23718},
    ),
    (
        "Block A (6 kg) lies on a horizontal table and is connected by a string that passes "
        "over a pulley to block B (2 kg), which hangs. The coefficient of static friction "
        "between A and the table is 0.40. Show whether the system moves, and determine the "
        "friction force on A.",
        {"f": 19.6},
    ),
    (
        "Two tugs pull a barge at a steady speed. Each cable has a tension of 8 kN and makes "
        "an angle of 15° with the direction of motion, one on each side. How big is the "
        "resistance of the water?",
        {"R": 15454.8},
    ),
    (
        "A lamp of mass 3 kg is held by two wires. The first wire is horizontal; the second "
        "makes an angle of 35° with the horizontal. Find the tension in each wire.",
        {"T1": 41.9876, "T2": 51.2573},
    ),
    (
        "A spring stretches by 4 cm when a 0.6 kg mass hangs on it. How far does it stretch "
        "with 0.9 kg?",
        {"x": 0.06},
    ),
    (
        "A 5 kg block is pulled up a smooth plane of 20° by a rope parallel to the plane, with "
        "an acceleration of 1.2 m/s². Find the tension in the rope.",
        {"T": 22.759},
    ),
    (
        "A cyclist and her bicycle have a total mass of 78 kg. She freewheels on a level road "
        "and her speed drops from 9 m/s to 6 m/s in 12 s. Find the average resistance.",
        {"R": 19.5},
    ),
    (
        "A chest of mass 35 kg is on the floor of a lorry. The coefficient of static friction "
        "is 0.45. What is the shortest distance in which the lorry can stop from 18 m/s "
        "without the chest sliding?",
        {"s": 36.7347},
    ),
    (
        "A lift goes down. During the first 3 s it accelerates from rest to 4.5 m/s, then it "
        "keeps this speed for 6 s and finally it stops within 2 s. What does a set of scales "
        "show for a man of 80 kg during each of these periods?",
        {"N1": 664.0, "N2": 784.0, "N3": 964.0},
    ),
    (
        "In a tug of a sledge, five boys each pull with 60 N on the same rope and the sledge "
        "of 120 kg moves over ice at constant speed. How large is the friction force?",
        {"f": 300.0},
    ),
    (
        "Find the force needed to lift a 40 kg sack vertically with an acceleration of 0.75 m/s².",
        {"F": 422.0},
    ),
    (
        "A rope can stand a tension of at most 900 N. What is the greatest acceleration with "
        "which a load of 75 kg can be raised by it?",
        {"a": 2.2},
    ),
    (
        "A 12 kg box and an 8 kg box stand side by side, touching, on a floor with μ = 0.15. A "
        "push of 70 N acts on the 12 kg box towards the 8 kg box. Find the acceleration and "
        "the force between the boxes.",
        {"a": 2.03, "C": 28.0},
    ),
    (
        "A car (900 kg) tows a boat trailer (400 kg). When the brakes are applied, only on the "
        "car, they give 3900 N. Find the deceleration and the force in the tow-bar. Ignore "
        "other resistances.",
        {"a": 3.0, "T": 1200.0},
    ),
    (
        "A crate slides down a chute that is 6 m long and inclined at 30° in 2.0 s, starting "
        "from rest. Determine the coefficient of friction.",
        {"mu": 0.223871},
    ),
    (
        "A student pulls a 6 kg suitcase along the floor at constant velocity. The strap makes "
        "an angle of 40° above the horizontal and the pull is 22 N. Calculate the friction "
        "force and the normal force.",
        {"f": 16.853, "N": 44.6587},
    ),
    (
        "Kofi, mass 66 kg, jumps from a wall... no wait: he skis straight down a 12° slope at "
        "constant speed. What is the total resistance on him?",
        {"R": 134.477},
    ),
    (
        "The spring of a dynamometer has a stiffness of 80 N/m. It pulls a 2 kg block over a "
        "table at constant speed and is stretched by 5 cm. Find the coefficient of friction.",
        {"mu": 0.204082},
    ),
    (
        "Forces F1 = 15 N due north and F2 = 20 N due east act on a buoy. Determine the "
        "magnitude and direction of the resultant.",
        {"F": 25.0, "theta": 36.8699},
    ),
    (
        "A 0.5 kg block is attached to a spring with k = 32 N/m on a frictionless table, "
        "pulled 10 cm to the side and released. Find the maximum acceleration and the period.",
        {"a": 6.4, "T": 0.785398},
    ),
    (
        "A mountain railway carriage of mass 6000 kg stands on a track inclined at 14° and is "
        "held by a cable parallel to the track. Friction is negligible. Find the tension in "
        "the cable and the normal reaction of the track.",
        {"T": 14225.0, "N": 57053.4},
    ),
    (
        "A 2.5 kg block and a 1.5 kg block, on a smooth incline of 30°, are tied with a "
        "thread. The 2.5 kg block is the upper one and it is pulled up the incline with 28 N. "
        "What are the acceleration and the tension in the thread?",
        {"a": 2.1, "T": 10.5},
    ),
    (
        "Two buckets of water, one of 9 kg and one of 11 kg, are at the ends of a rope over a "
        "pulley. The 11 kg bucket starts 1.5 m above the ground and does not bounce. How high "
        "above its starting point does the 9 kg bucket get?",
        {"h": 1.65},
    ),
    (
        "A sledge with mass 8 kg is pulled over snow by two children. One pulls with 25 N "
        "forwards and the other with 15 N in the same direction. The friction coefficient is "
        "0.1. What is the acceleration?",
        {"a": 4.02},
    ),
    (
        "A 70 kg parachutist falls with acceleration 3.8 m/s². How large is the air resistance "
        "at that moment?",
        {"R": 420.0},
    ),
    (
        "An 80 kg man stands on a scale in a lift. The scale shows 704 N. The lift is moving "
        "upwards. Is it speeding up or slowing down, and at what rate?",
        {"a": 1.0},
    ),
    (
        "A 4 kg block on a 35° slope is held by a horizontal force. The slope is rough with μ "
        "= 0.25. Find the smallest horizontal force that stops it from sliding down.",
        {"F": 15.019},
    ),
    (
        "An aerial lift cabin of mass 1100 kg takes up twelve tourists. The average tourist "
        "has a mass of 74 kg. The cabin is pulled straight up by a rope with an acceleration "
        "of 0.3 m/s². Find the tension in the rope.",
        {"T": 20078.8},
    ),
    (
        "A freight train is made up of an engine of mass 90 tonnes and four identical wagons "
        "of 30 tonnes each. The engine's driving force is 105 kN and resistance can be left "
        "out. Find the acceleration and the force in the coupling behind the engine.",
        {"a": 0.5, "T": 60000.0},
    ),
    (
        "A waiter carries a tray of 0.8 kg with six glasses, each of mass 0.25 kg, up at "
        "constant speed. What upward force does he exert on the tray?",
        {"F": 22.54},
    ),
    (
        "Two brothers of 35 kg each sit in a rubber boat of mass 30 kg that is dragged over a "
        "smooth frozen pond by a force of 60 N. Find the acceleration.",
        {"a": 0.6},
    ),
    (
        "On a building site a hoist lifts a pallet of mass 25 kg loaded with 40 tiles of 3 kg "
        "each. The upward acceleration is 0.4 m/s². Calculate the tension in the hoist cable.",
        {"T": 1479.0},
    ),
    (
        "Rosa weighs 540 N. She stands on a scale in a lift that accelerates upwards at 1.4 "
        "m/s². What does the scale read? Use g = 9.8 m/s².",
        {"N": 617.143},
    ),
    (
        "The normal reaction on a 65 kg person in a lift is 585 N. Determine the magnitude and "
        "direction of the lift's acceleration.",
        {"a": 0.8},
    ),
    (
        "A block of mass 8 kg is pulled along a rough horizontal floor by a rope. The tension "
        "in the rope is 50 N and the rope is inclined at 25° above the floor. If μ = 0.3, what "
        "is the acceleration?",
        {"a": 3.51683},
    ),
    (
        "An eraser slides off... on a desk: it is flicked at 1.5 m/s and comes to rest after "
        "0.40 m. Work out the coefficient of kinetic friction.",
        {"mu": 0.28699},
    ),
    (
        "Two weights, 3 kg and 7 kg, are attached to the ends of a cord over a pulley. If the "
        "friction of the pulley may be disregarded, how large is the tension of the cord?",
        {"T": 41.16},
    ),
    (
        "A 15 kg crate is on a ramp that makes 22° with the ground. The coefficients of static "
        "and kinetic friction are 0.50 and 0.35. Does the crate slide down? What is the "
        "friction force?",
        {"f": 55.0672},
    ),
    (
        "Three masses of 1 kg, 2 kg and 3 kg are connected in that order by light strings on a "
        "smooth table. The 3 kg mass is pulled with 18 N. Find the tension in each string.",
        {"T1": 3.0, "T2": 9.0},
    ),
    (
        "A car of mass 1300 kg climbs a hill inclined at 6° with a constant speed of 15 m/s. "
        "The air drag is 450 N. What driving force does the engine provide?",
        {"F": 1781.69},
    ),
    (
        "A block A of 3 kg on a rough table with μ = 0.25 is joined by a cord over a pulley to "
        "B of 2 kg hanging. B is released 0.8 m above the ground. What is its speed when it "
        "reaches the ground?",
        {"v": 1.9799},
    ),
    (
        "Forces of 5 N to the right, 9 N upwards and 5 N to the left act on a 3 kg object "
        "floating in space. Find its acceleration.",
        {"a": 3.0},
    ),
    (
        "A sign of weight 80 N hangs from two chains. Each chain makes an angle of 55° with "
        "the horizontal. What is the tension in each chain?",
        {"T": 48.831},
    ),
    (
        "A 0.3 kg toy hangs from a spring of stiffness 25 N/m and bobs up and down. What is "
        "the period?",
        {"T": 0.688288},
    ),
    (
        "A 5 kg box rests on a 20 kg cart. The coefficient of friction between box and cart is "
        "0.35. What is the largest force on the cart for which the box does not slide? The "
        "cart rolls freely.",
        {"F": 85.75},
    ),
    (
        "A rocket of mass 5000 kg has four engines, each with a thrust of 20 kN. Find the "
        "acceleration at lift-off.",
        {"a": 6.2},
    ),
    (
        "A 45 kg girl slides down a rope with an acceleration of 1.8 m/s². How large is the "
        "friction force between her hands and the rope?",
        {"f": 360.0},
    ),
    (
        "A train travelling at 72 km/h brakes and stops in 400 m. Its mass is 150 tonnes. Find "
        "the braking force.",
        {"R": 75000.0},
    ),
    (
        "A 60 kg skier starts from rest at the top of a 25° slope and is moving at 14 m/s "
        "after 40 m. Find the coefficient of friction between the skis and the snow.",
        {"mu": 0.190463},
    ),
    (
        "A box of mass 10 kg is held at rest on a smooth slope at 30° by a string that makes "
        "an angle of 20° with the slope. Find the tension in the string.",
        {"T": 52.1447},
    ),
    (
        "Two particles, 2 kg on a slope of 40° and 3 kg on a slope of 25°, on the two smooth "
        "faces of a wedge, are connected by a string over a pulley at the top. Find the "
        "acceleration.",
        {"a": 0.034732},
    ),
    (
        "A 1.4 kg book and a 0.9 kg book are pushed together along a frictionless table by a "
        "force of 4.6 N applied to the heavier one. What force does the heavier book exert on "
        "the lighter one?",
        {"C": 1.8},
    ),
    (
        "The brakes of a bicycle supply a retarding force of 120 N. The bicycle with rider has "
        "mass 80 kg and moves at 9 m/s. How far does it go before it stops?",
        {"s": 27.0},
    ),
    (
        "A sledge is pulled by a force of 80 N and moves with acceleration 0.7 m/s²; with 110 "
        "N the acceleration is 1.7 m/s². Friction does not change. Find the mass and the "
        "friction.",
        {"m": 30.0, "f": 59.0},
    ),
)

EXACT = (
    (
        "Derive an expression for the tension. A block of mass M rests on a horizontal table with "
        "friction. A light string attached to it passes over an ideal pulley and supports a hanging "
        "mass m. The coefficient of kinetic friction is μ.",
        "M on floor, μ = μ — rope over pulley — m hanging; find T",
    ),
    (
        "A block of mass m lies on a smooth plane inclined at an angle θ. A string attached to the "
        "block runs over a smooth pulley at the top and carries a body of mass M hanging freely. Given "
        "that M > m sin θ, derive expressions, in terms of m, M, g and θ, for the acceleration of the "
        "hanging body and the tension in the string.",
        "m on slope θ — rope over pulley — M hanging; find a T",
    ),
    (
        "Two boxes, A of mass 3m and B of mass m, stand touching on a rough floor. The coefficient of "
        "friction between each box and the floor is μ. A horizontal force of magnitude F, large enough "
        "to move the boxes, is applied to A. Find, in terms of F, m, μ and g as appropriate, (i) the "
        "acceleration of the boxes, (ii) the magnitude of the force exerted by A on B.",
        "3m on floor, μ = μ, F = F right — touching — m on floor, μ = μ; find a C",
    ),
    (
        "Two boxes with masses m₁ and m₂ touch each other on a smooth floor. A force F pushes on box 1, "
        "which pushes on box 2. In terms of F, m₁ and m₂, obtain (a) the acceleration and (b) the "
        "contact force.",
        "m₁ on floor, F = F right — touching — m₂ on floor; find a C",
    ),
    (
        "Two objects of masses M and m, where M > m, hang from opposite ends of a light string over a "
        "pulley. Derive expressions, in terms of M, m and g only, for (a) the acceleration and (b) the "
        "tension in the string.",
        "M hanging — rope over pulley — m hanging; find a T",
    ),
    # A small body kept, placed or resting on another one is a stack, never two blocks side by side.
    *(
        (
            f"A 5 kg plank is lying on a frictionless floor and a small 2 kg block {word} it. The "
            "coefficient of friction between the block and the plank is 0.15. A horizontal force of "
            "30 N is applied to the plank. Find the acceleration of the block and of the plank.",
            "2 kg on top of 5 kg, μ = 0.15 between, F = 30 N on bottom; find a",
        )
        for word in ("is kept on", "rests on", "lies on", "is placed on", "is balanced on top of")
    ),
    # The car pulls the caravan, in whichever order they are named.
    (
        "A caravan of mass 750 kg is towed by a car of mass 1250 kg along a horizontal road. Resistances "
        "can be ignored. The acceleration is 0.6 m/s². Find the driving force and the tension in the "
        "tow bar.",
        "750 kg on floor — rod — 1250 kg on floor, F = ? N right, a = 0.6 m/s² right; find F T",
    ),
    (
        "Three crates touch each other in a line on a smooth floor. From left to right their masses are "
        "10 kg, 20 kg and 30 kg. A forklift pushes the 10 kg crate to the right with 180 N. Find the "
        "acceleration.",
        "10 kg on floor, F = 180 N right — touching — 20 kg on floor — touching — 30 kg on floor; find a",
    ),
    (
        "A crane lifts two crates, one below the other, at constant speed. The upper crate has a mass of "
        "300 kg and the lower crate has a mass of 200 kg. Find the tension in both cables.",
        "200 kg hanging — rope — 300 kg hanging, F = ? N up, constant speed up; find T F",
    ),
)

#: Questions this app cannot answer, or that leave something out. They must be refused.
REFUSED = (
    ("A ball of mass 0.2 kg is thrown at 15 m/s at 40° to the ground. How far away does it land?"),
    (
        "A 5 kg ladder of length 3 m leans against a smooth wall at 60° to the ground. Find the "
        "force from the wall."
    ),
    (
        "A 0.5 kg ball is swung in a horizontal circle of radius 1.2 m at 4 m/s. Find the tension"
        " in the string."
    ),
    (
        "A 2 kg trolley moving at 3 m/s collides with a stationary 1 kg trolley and they stick "
        "together. Find their speed."
    ),
    ("How much work is done and how much kinetic energy does a 3 kg ball have at 4 m/s?"),
    (
        "The coefficient of restitution between a ball and the floor is 0.8. It is dropped from 2"
        " m. How high does it bounce?"
    ),
    ("A satellite orbits the Earth at a height of 300 km. What is its speed?"),
    ("Water flows from a tank through a hole of area 2 cm². Find the speed of the water."),
    (
        "A uniform beam of mass 20 kg rests on two supports. A 5 kg mass stands 1 m from the left"
        " end. Find the reactions at the supports."
    ),
    ("A skier jumps off a ramp at 12 m/s at 20° above the horizontal. How far does he fly?"),
    ("How many oscillations per minute does a simple pendulum of length 1 m make?"),
    (
        "Two cars start from the same place; car A moves at 10 m/s and car B accelerates from "
        "rest at 2 m/s². When does B catch up with A?"
    ),
    (
        "Block A, mass 2 kg, is on top of block B, mass 4 kg, and B stands on a table. A string "
        "from B runs over a pulley to a hanging block C of mass 3 kg. Find the acceleration."
    ),
    (
        "Two blocks A and B are connected by a rope and pulled over a rough floor by a 50 N "
        "force. A has a mass of 4 kg. Find the tension in the rope."
    ),
    ("A 5 kg box is pushed. Find its acceleration."),
    (
        "A ball of mass 0.5 kg is thrown at 20 m/s at an angle of 40° to the horizontal. How far "
        "does it go?"
    ),
    (
        "A 10 kg crate is pulled across the floor by a rope with 60 N at an angle. The "
        "coefficient of friction is 0.2. What is the acceleration?"
    ),
    ("A sphere rolls without slipping down an incline of 20°. Find its acceleration."),
    ("A 5 kg block rests on a 30° incline and is attached to a 10 kg block. Find the tension."),
    ("A 12 kg box is pulled by two ropes. Find the acceleration if one rope pulls with 30 N."),
    (
        "A 3 kg block is stacked on a 5 kg block which is stacked on an 8 kg block. A force of 40"
        " N pulls the bottom one on a frictionless floor. Find the acceleration."
    ),
    (
        "A 7 kg box is pulled by a rope with force 40 N along a horizontal floor, but the rope "
        "isn't horizontal. Find the acceleration."
    ),
    (
        "A block slides down a 30° slope and then along a horizontal floor with μ = 0.2 until it "
        "stops. How far along the floor does it go?"
    ),
    (
        "A 5 kg box is pushed with 20 N for 3 s and then with 40 N for 2 s on a smooth floor. "
        "What is its final speed?"
    ),
    ("A 5 kg box on the floor is hit by a 2 kg ball. How fast does it move?"),
    (
        "A box of mass 6 kg slides from rest down a smooth 30° ramp which is 4 m long and then "
        "moves onto a rough horizontal floor where the coefficient of friction is 0.25. Find the "
        "distance it travels on the floor before stopping."
    ),
    (
        "Two blocks with masses 2 kg and 4 kg are connected by a string over a pulley in a lift "
        "that accelerates upward at 2 m/s². Find the tension in the string."
    ),
    (
        "Three boxes with masses 1 kg, 2 kg and 3 kg are stacked on top of each other on the "
        "floor of a lift accelerating upward at 2 m/s². Find the force between the lift floor and"
        " the bottom box."
    ),
    (
        "In an Atwood machine the masses are 2.5 kg and 2.0 kg. The larger mass falls 1.5 m from "
        "rest in 1.7 s. Find g from these figures."
    ),
    (
        "A mass of 10 kg hangs from a rope attached to the ceiling of a car that accelerates "
        "horizontally at 2 m/s². Find the angle of the rope with the vertical."
    ),
    (
        "A 5 kg block is released on a 40° incline. At the bottom it hits a spring. How much is "
        "the spring compressed?"
    ),
    (
        "A cart of mass 3 kg is pulled along a floor by a mass that hangs over a pulley. The cart"
        " accelerates. Find the acceleration."
    ),
    (
        "A force of 12 N gives a mass m an acceleration of 4 m/s². What acceleration would the "
        "same force give to a mass of 2m?"
    ),
    (
        "A 3.0 kg mass and a 5.0 kg mass are hung from opposite ends of a string that runs over a"
        " frictionless pulley. At the start the masses are at rest at the same level. How long "
        "does it take until they are 1.0 m apart vertically?"
    ),
    ("A 0.5 kg ball is thrown horizontally at 10 m/s from a cliff. How far does it travel?"),
    ("A 1000 kg car rounds a flat curve of radius 50 m at 15 m/s. Find the friction force."),
    ("Two trolleys of mass 2 kg and 3 kg collide head-on. Find their common velocity."),
    ("A block slides along a floor. Find its acceleration."),
    ("A 5 kg block is pushed along a rough floor by a force of 20 N. Calculate its acceleration."),
    ("A ladder of mass 20 kg leans against a smooth wall. Find the friction at its foot."),
    ("Two 2 kg blocks are joined by a spring on a smooth table. Find the period."),
    ("A bullet of mass 10 g is fired horizontally into a block of wood.  Find the force."),
    (
        "Two blocks of masses 3 kg and 4 kg are at rest on opposite sides of a double "
        "incline. The left side is at 45° and the right side at 30°. They are joined by a "
        "cord over a pulley. No friction. Find the acceleration."
    ),
    (
        "A 3.5 kg brick rests on a rough table. It is connected by a horizontal string to a "
        "wall. Find the tension."
    ),
    ("Two crates connected by a rope are pulled up a ramp. Find the tension."),
    ("A mass hangs from a spring in a lift that accelerates upwards. Find the extension."),
    (
        "A 5 kg block is dropped from 3 m onto a spring of stiffness 500 N/m. Find the "
        "maximum compression."
    ),
    ("A satellite of mass 200 kg orbits the Earth. Find the force."),
    ("A sphere of mass 2 kg rolls without slipping down a slope of 30°. Find its acceleration."),
    ("A 5 kg and a 3 kg mass hang from a pulley which has a mass of 2 kg. Find the acceleration."),
    ("A lift accelerates at 2 m/s². Find the reaction on a 50 kg passenger."),
    (
        "Two blocks with masses 4 kg and 6 kg are hung on both ends of a rope which passes "
        "over a frictionless pulley. Initially they are at the same height. How far apart are"
        " they after 1 s?"
    ),
)


def lacking(reading: Reading, expected: dict[str, float]) -> list[str]:
    """The expected numbers that no part of the reading leads to."""
    answers = []
    for text in (reading.notation, *(other for _, other in reading.others)):
        answers += solve(parse(text)).answers
    missing = missing_answers({"ans": expected}, SimpleNamespace(answers=answers))
    # Some directions are told in a note: "points 265.3° anticlockwise from the x-axis".
    told = [float(x) for note in reading.notes for x in re.findall(r"(\d+(?:\.\d+)?)°", note)]
    return [
        text
        for text in missing
        if not text.startswith("theta")
        or not any(abs(x - float(text.split(" = ")[1])) < 0.1 for x in told)
    ]


def refused(text: str) -> QuestionError:
    with pytest.raises(QuestionError) as caught:
        understand(text)
    # A crash inside the reader is turned into an error too, but keeps its cause.
    cause = caught.value.__cause__
    assert cause is None or isinstance(cause, ProblemError), repr(cause)
    return caught.value


def test_the_known_questions() -> None:
    right, silently_wrong = 0, []
    for question in questions():
        try:
            reading = understand(question["text"])
        except QuestionError as error:
            assert error.__cause__ is None or isinstance(error.__cause__, ProblemError)
            continue
        missing = lacking(reading, question["ans"])
        right += not missing
        if missing:
            silently_wrong.append((question["id"], missing, reading.notation, reading.notes))
    assert not silently_wrong
    assert right >= FLOOR


@pytest.mark.parametrize("name", FLOORS)
def test_questions_that_were_new(name: str) -> None:
    """Read right or refused; a part that is left out has to be named in a note."""
    right = 0
    for question in questions(f"questions_{name}.jsonl"):
        try:
            reading = understand(question["text"])
        except QuestionError as error:
            assert error.__cause__ is None or isinstance(error.__cause__, ProblemError)
            continue
        assert not question.get("refuse"), question["text"]
        missing = lacking(reading, question["ans"])
        assert not missing or any("not read" in note for note in reading.notes), question["text"]
        right += not missing
    assert right >= FLOORS[name]


@pytest.mark.parametrize(("text", "notation"), EXACT)
def test_reads_exactly(text: str, notation: str) -> None:
    assert understand(text).notation == notation


@pytest.mark.parametrize("text", REFUSED)
def test_a_refusal_gives_a_starting_point(text: str) -> None:
    """The closest set-up, with the masses of the question in it, that can be solved as it stands."""
    error = refused(text)
    if error.unsupported:
        return
    assert solve(parse(error.example)).answers
    masses = re.findall(r"(?<![\d.])(\d+(?:\.\d+)?) ?kg\b", text)
    assert not masses or any(f"{float(mass):g} kg" in error.example for mass in masses), (
        error.example
    )


@pytest.mark.parametrize(("text", "expected"), (*READ, *STRUCTURE, *FRESH, *KINDS))
def test_reads(text: str, expected: dict[str, float]) -> None:
    reading = understand(text)
    assert not lacking(reading, expected), reading.notation
    assert write(parse(reading.notation)) == reading.notation


@pytest.mark.parametrize("text", REFUSED)
def test_refuses(text: str) -> None:
    assert len(str(refused(text))) > 15


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("Two trolleys of mass 2 kg and 3 kg collide. Find their speed.", "collisions"),
        (
            "A 1000 kg car rounds a flat curve of radius 50 m at 15 m/s. Find the friction.",
            "circular",
        ),
        (
            "A 5 kg block is pushed along a rough floor by 20 N. Find its acceleration.",
            "coefficient",
        ),
        ("A 20 lb block slides on a smooth floor. A force of 5 N acts. Find a.", "kilograms"),
        ("A lift accelerates at 2 m/s². Find the reaction on a 50 kg passenger.", "up or down"),
        ("A 5 kg block rests on a smooth table.", "what to find"),
        (
            "Two springs of 100 N/m and 200 N/m hold up a 3 kg load. Find the extension.",
            "end to end or side by side",
        ),
        (
            "A 2 kg block is attached to a spring. The spring is stretched by 5 cm. Find the "
            "acceleration when it is released.",
            "stiffness",
        ),
        (
            "A 0.8 kg block is pushed against a spring, but not attached to it. The stiffness is 400 N/m "
            "and it is compressed by 10 cm. Find the speed when it leaves the spring.",
            "stays attached",
        ),
        (
            "Three forces act at a point: 5 N, 7 N and 9 N. Find their resultant.",
            "in which direction",
        ),
        (
            "A 3 kg block on a rough table is pulled north with 20 N and east with 15 N. The "
            "coefficient of friction is 0.2. Find its acceleration.",
            "several directions",
        ),
        (
            "Block A of 4 kg on a smooth table is joined over a pulley to a hanging block B of 3 kg. A "
            "second rope joins A to a wall. Find the tension in the rope.",
            "tied to a wall",
        ),
        (
            "A 70 kg man falls. The resistance grows. Find his acceleration.",
            "how large it is",
        ),
        (
            "A lift of mass 600 kg carries four passengers of mass 70 kg. It accelerates upwards at 1 m/s². "
            "Find the tension in the cable.",
            "of each one or of all of them",
        ),
        (
            "Two boxes of mass 5 kg are pulled along a smooth floor by a force of 20 N. Find the acceleration.",
            "of each one or of all of them",
        ),
        (
            "A lift carries people of average mass 70 kg. The lift has mass 500 kg and accelerates upwards at "
            "1 m/s². Find the tension in the cable.",
            "how many there are",
        ),
        (
            "A lift of mass 600 kg carries four passengers of 65 kg each. After two of them leave it "
            "accelerates upwards at 1 m/s². Find the tension in the cable.",
            "load changes",
        ),
        (
            "A 5 kg block on a smooth table is joined over a pulley to four washers of 0.25 kg each. Find the "
            "acceleration.",
            "mass of each of the 4 washers",
        ),
        (
            "All three of them push a 1100 kg car with 250 N in the same direction. The resistance is 310 N. "
            "Find the acceleration.",
            "three pulls or pushes",
        ),
        (
            "A particle of mass 2 kg has the velocity (3i + 4j) m/s. A force (2i − j) N acts on it. Find its "
            "acceleration.",
            "is not a force",
        ),
        (
            "A force (3i + 4j + 12k) N acts on a 2 kg body. Find its acceleration.",
            "one plane",
        ),
        (
            "Forces (2i + 3j) N and (pi − 7j) N act on a particle. Find their resultant.",
            "is a letter",
        ),
        (
            "A lift of mass 1000 kg starts from rest and goes up 30 m. It reaches 4 m/s after 5 s. Find the "
            "tension in the cable.",
            "do not fit",
        ),
        (
            "A trolley accelerates at 3 m/s² under a force of 20 N and at 2 m/s² under a force of 40 N. Find "
            "its mass and the resistance.",
            "larger force",
        ),
        (
            "A lift of mass 500 kg goes up from rest, reaches 3 m/s after 2 s, moves at 3 m/s for 10 s and "
            "stops in 4 s. Find the tension in the cable.",
            "which stage",
        ),
    ],
)
def test_says_what_is_missing(text: str, message: str) -> None:
    assert message in str(refused(text))


@pytest.mark.parametrize(
    "change",
    [
        lambda t: t.replace("°", " degrees"),
        lambda t: t.replace("°", "o"),
        lambda t: re.sub(r"(?<=\d) N\b(?!/)", " newtons", t),
        lambda t: t.replace(" kg", " kgs"),
        lambda t: re.sub(r"(?<=\d) (?=(?:kg|N|m/s|cm|m/s²|s)\b)", "", t),
        lambda t: t.replace(". ", ".  ").replace(", ", ",  "),
        lambda t: t.replace("m/s²", "ms⁻²"),
        lambda t: t.replace("m/s²", "m/s2"),
        lambda t: re.sub(r"(\S+ \S+ \S+ \S+) ", r"\1\n", t),
        lambda t: t.replace("coefficient", "coeficient").replace("horizontal", "horizonal"),
        lambda t: f"Hi! Can you help me with this? {t} Thanks!",
        lambda t: f"7. {t} [4 marks]",
    ],
)
def test_other_typing_changes_nothing(change) -> None:
    texts = [question["text"] for question in questions()[:30]]
    for name in FLOORS:
        texts += [question["text"] for question in questions(f"questions_{name}.jsonl")[::6]]
    for text in (*texts, *(text for text, _ in FRESH[::8])):
        if text[0].isdigit() or text[-1] not in ".?":
            continue  # Numbered already, or with nothing to end the last sentence.
        try:
            before = understand(text)
        except QuestionError:
            continue
        after = understand(change(text))
        assert (after.notation, after.others) == (before.notation, before.others), change(text)


@pytest.mark.parametrize(
    ("text", "notations"),
    [
        (
            "A 20 kg box is pushed along a rough floor by a horizontal force of 100 N; μ = 0.3. (a) Find "
            "its acceleration. (b) After 4 s the force is removed. How long does it take to stop?",
            [
                "20 kg on floor, μ = 0.3, F = 100 N right; find a",
                "20 kg on floor, μ = 0.3, v = 8.24 m/s right; find t",
            ],
        ),
        (
            "A 1500 kg car pulls a 500 kg trailer. Friction on the car is 300 N and on the trailer 200 N. "
            "The car's engine provides 3500 N. While moving at 15 m/s the trailer comes loose. What is "
            "then the acceleration of the car?",
            ["1500 kg on floor, F = 3500 N right, friction = 300 N, v = 15 m/s right; find a"],
        ),
        (
            "A 3 kg block and a 2 kg block are connected by a string over a pulley. The 3 kg block is on a "
            "smooth 30° incline and the 2 kg block hangs. Find the acceleration. Then find the "
            "acceleration if the hanging mass is replaced by one of 4 kg.",
            [
                "3 kg on slope 30° — rope over pulley — 2 kg hanging; find a",
                "3 kg on slope 30° — rope over pulley — 4 kg hanging; find a",
            ],
        ),
        (
            "A 6 kg box and a 4 kg box touch each other on a smooth floor. A 30 N force pushes the 6 kg "
            "box towards the 4 kg box. (a) What is the contact force? (b) Now you push from the other "
            "side, on the 4 kg box, with the same force. What is the contact force now?",
            [
                "6 kg on floor, F = 30 N right — touching — 4 kg on floor; find C",
                "4 kg on floor, F = 30 N right — touching — 6 kg on floor; find C",
            ],
        ),
        (
            "A 0.45 kg mass hangs from a spring of stiffness 60 N/m. (a) Find the extension. (b) It is "
            "pulled down a further 3.0 cm and released. Find its acceleration.",
            [
                "ceiling — spring k = 60 N/m — 0.45 kg hanging; find x",
                "ceiling — spring k = 60 N/m, stretched 10.35 cm — 0.45 kg hanging; find a",
            ],
        ),
        (
            "A 2 kg block is pulled over a table with μ = 0.2 by a horizontal spring of stiffness 250 N/m. "
            "Find the extension when the acceleration is 1.5 m/s².",
            ["2 kg on floor, μ = 0.2, F = ? N right by spring 250 N/m, a = 1.5 m/s² right; find x"],
        ),
    ],
)
def test_parts_that_change_the_situation(text: str, notations: list[str]) -> None:
    reading = understand(text)
    assert [plain(t) for t in (reading.notation, *(t for _, t in reading.others))] == notations


def plain(notation: str) -> str:
    """Without the names of the blocks, which these questions do not give."""
    return re.sub(r"\b[A-Z] = (?=[\d?.]+ kg)", "", notation)


def test_descriptions_are_read_back() -> None:
    """What the app writes in words is a question it can read, and leads to the same answers."""
    refused_ones, other = [], []
    for example in EXAMPLES:
        case = parse(example.text)
        words = describe(case)
        try:
            reading = understand(words)
        except QuestionError:
            refused_ones.append(words)
            continue
        wanted = {a.key: a.value for a in reversed(solve(case).asked) if a.value is not None}
        if lacking(reading, wanted):
            other.append((words, reading.notation))
    assert not other
    assert len(refused_ones) <= len(EXAMPLES) // 20, refused_ones


def test_reading_is_quick() -> None:
    """Typically well under 10 ms; the limit here leaves room for a busy computer."""
    texts = [
        question["text"] for name in FLOORS for question in questions(f"questions_{name}.jsonl")
    ]
    times = []
    for text in texts:
        best = float("inf")
        for _ in range(2):
            start = perf_counter()
            with suppress(QuestionError):
                understand(text)
            best = min(best, perf_counter() - start)
        times.append(best)
    assert median(times) < 0.025


def test_facts_point_at_the_original_words() -> None:
    text = "A box of mass 8.0 kg rests on a rough floor (μ = 0.3).\nA 40 N force acts. Find a."
    text = text.replace("Find a.", "Find the acceleration.")
    reading = read_question(text)
    assert {text[f.start : f.end] for f in reading.facts} >= {"8.0 kg", "40 N"}
    assert all(text[f.start : f.end] == f.words for f in reading.facts)
    assert any(f.means == "mass of the box: 8 kg" for f in reading.facts)


@pytest.mark.parametrize(
    "said",
    [
        "{n} {many} of {m} kg each",
        "{n} {many}, each of mass {m} kg,",
        "{n} {many} each weighing {m} kg",
        "{n} {many} whose average mass is {m} kg",
        "{n} {many} with an average mass of {m} kg",
        "{n} {many} (mean mass {m} kg)",
        "{n} identical {many} of mass {m} kg",
        "{n} {m} kg {many}",
        "{n} {many}, {m} kg each,",
        "{n} {many}. Their average mass is {m} kg",
        "{n} {many}. Each {one} has a mass of {m} kg",
        "{n} {many}. The average mass of the {many} is {m} kg",
        "{n} {many}. Assume that a {one} has a mass of {m} kg",
        "{n} {many}. The mean mass per {one} is {m} kg",
    ],
)
def test_several_of_one_mass_are_never_taken_as_one(said: str) -> None:
    """However it is said, the whole load counts."""
    for count, number in (("two", 2), ("4", 4), ("five", 5), ("a dozen", 12), ("15", 15)):
        for stem, own, one, many, mass in (
            ("A lift of mass 600 kg carries", 600, "worker", "workers", 80),
            ("A trolley of mass 20 kg is loaded with", 20, "sack", "sacks", 25),
        ):
            load = said.format(n=count, m=mass, one=one, many=many)
            text = f"{stem} {load}. " + (
                "The lift goes up with an acceleration of 1.2 m/s². Find the tension in the cable."
                if one == "worker"
                else "What horizontal force gives it an acceleration of 1.2 m/s² on a smooth floor?"
            )
            text = text.replace(",. ", ". ")
            whole = own + number * mass
            answer = whole * 11.0 if one == "worker" else whole * 1.2
            assert not lacking(understand(text), {"F": answer}), text


def test_one_of_several_in_a_lift_is_a_problem_of_its_own() -> None:
    reading = understand(
        "A lift of mass 300 kg with 5 students (each 60 kg) accelerates down at 2 m/s². Find (a) the tension "
        "in the cable (b) the force of the floor on one student."
    )
    assert reading.notation == "300 kg in lift, lift 300 kg, a = 2 m/s² down; find T"
    assert reading.others == (("floor", "60 kg in lift, a = 2 m/s² down; find N"),)


def test_a_car_and_a_trailer_of_one_mass_are_two() -> None:
    reading = understand(
        "The car has a mass of 1000 kg and the trailer has a mass of 1000 kg. The car tows the trailer on a "
        "level road with a driving force of 4000 N. Find the acceleration."
    )
    assert reading.notation == "1000 kg on floor — rod — 1000 kg on floor, F = 4000 N right; find a"


def test_every_stage_of_a_journey_is_shown() -> None:
    reading = understand(
        "A lift of mass 900 kg starts from rest, speeds up to 3 m/s in 2 s while going up, travels at 3 m/s "
        "for 7 s, and stops in 1.5 s. Find the tension in the cable (a) during the first 2 s (b) during the "
        "next 7 s (c) during the last 1.5 s."
    )
    texts = [reading.notation, *(other for _, other in reading.others)]
    assert [text.split(", ")[2].split(";")[0] for text in texts] == [
        "a = 1.5 m/s² up",
        "constant speed up",
        "a = 2 m/s² down",
    ]


def test_every_assumption_is_noted() -> None:
    reading = understand(
        "A 50 N block is pulled along a table by a force of 20 N. Find its acceleration."
    )
    notes = " ".join(reading.notes)
    assert "turned into a mass" in notes
    assert "smooth" in notes


def test_a_part_that_changes_a_value_is_a_problem_of_its_own() -> None:
    reading = understand(questions()[3]["text"])
    assert "F = 75 N" in reading.notation
    [(label, other)] = reading.others
    assert label == "b"
    assert "F = 100 N" in other


def test_a_part_that_cannot_be_read_is_reported() -> None:
    reading = understand(
        "A 5 kg block slides down a smooth 30° slope. (a) Find its acceleration. (b) The block is now "
        "pulled up the slope by a rope at an angle. Find the new acceleration."
    )
    assert any(note.startswith("Part (b) was not read") for note in reading.notes)


def test_every_way_of_listing_the_parts() -> None:
    """Labels, bullets and bare lines all ask for the same two things."""
    stem = (
        "Block X (4 kg) rests on a smooth table and is joined by a string over a pulley to block Y "
    )
    stem += "(1 kg), which hangs freely."
    one, two = "the acceleration of the blocks", "the tension in the string"
    for listed in (
        f"Find (a) {one} (b) {two}",
        f"Find:\n(i) {one};\n(ii) {two}.",
        f"Calculate\n  i. {one}\n  ii. {two}",
        f"Determine\n1) {one}\n2) {two}",
        f"Work out\n1. {one}\n2. {two}",
        f"Part A: Find {one}.\nPart B: Find {two}.",
        f"Find:\n• {one}\n• {two}",
        f"Find:\n{one}\n{two}",
        f"(a) {one} = ?\n(b) {two} = ?",
        f"a. What is {one}?\nb. What is {two}?",
    ):
        reading = understand(f"{stem} {listed}")
        assert reading.notation.endswith("; find a T"), listed
        assert not reading.others and not reading.notes, listed


def test_parts_keep_the_labels_of_the_question() -> None:
    reading = understand(
        "A 60 kg passenger stands in a lift. What is the force from the floor on the passenger if the "
        "lift\n1) moves up at constant speed\n2) accelerates upwards at 1.5 m/s²"
    )
    assert [label for label, _ in reading.others] == ["2"]


def test_values_that_are_worked_out_are_explained() -> None:
    for text, words in (
        (
            "A car of mass 1200 kg meets a resistance equal to one tenth of its weight. The driving force "
            "is 3000 N. Find its acceleration.",
            "W = m g",
        ),
        (
            "A 30 kg sledge has a frictional resistance of 1.5 N per kilogram of its mass on level snow. "
            "What horizontal pull gives it an acceleration of 0.5 m/s²?",
            "for every kilogram",
        ),
        (
            "A 24 kg child sits on a 6 kg toboggan that is pulled over level ice by 60 N. Find its "
            "acceleration.",
            "moving together",
        ),
    ):
        assert any(words in note for note in understand(text).notes), text


def test_numbers_that_count_or_date_things_do_not_matter() -> None:
    reading = understand(
        "In 1998 a 34-year-old man pushed a 40 kg crate with 4 wheels along a smooth floor with 60 N. "
        "What was its acceleration?"
    )
    assert reading.notation == "40 kg on floor, F = 60 N right; find a"


def test_g_is_taken_from_the_text() -> None:
    reading = understand(
        "Take g = 10 m/s². A 5 kg block slides down a smooth slope of 30°. Find a."
    )
    assert "g = 10" in reading.notation
    assert (
        "two"
        in str(
            refused(
                "Take g = 10 m/s². A 5 kg mass hangs from a rope. Find the tension. Use g = 9.8 m/s²."
            )
        ).lower()
    )


def test_the_exact_notation_passes_through() -> None:
    text = "5 kg on slope 30°, μ = 0.2 — rope over pulley — 3 kg hanging"
    assert understand(text).notation == text


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("5 kg on floor, F = 5 N sideways", "not a direction"),
        ("3 kg on floor — 4 kg on floor", "how the blocks are joined"),
        ("5 kg on slope 95°", "between 0° and 90°"),
        ("banana", "is not a block"),
        ("", "Type a problem"),
    ],
)
def test_mistakes_in_the_notation_keep_their_messages(text: str, message: str) -> None:
    with pytest.raises(ProblemError, match=message):
        understand(text)


@pytest.mark.parametrize(
    ("text", "notation"),
    [
        (
            "A box of mass m is pushed with speed v across a floor with coefficient of friction "
            "μ. Find how far it slides in terms of v, μ and g.",
            "m on floor, μ = μ, v = v right; find s",
        ),
        (
            "A 0.5 kg mass hangs from a spring of stiffness k. Find its extension.",
            "ceiling — spring k = k — 0.5 kg hanging; find x",
        ),
        (
            "A 10 kg crate is on a frictionless ramp of 37°. To keep it at rest, a worker pushes on it "
            "with a force that is exactly horizontal. How big is this force?",
            "10 kg on slope 37°, F = ? N horizontal, at rest; find F",
        ),
        (
            "Two crates of 10 kg and 15 kg touch each other on a smooth floor. The 10 kg crate is "
            "pushed towards the other with a force of two hundred newtons. Find the acceleration.",
            "10 kg on floor, F = 200 N right — touching — 15 kg on floor; find a",
        ),
        (
            "A 0.4 kg glider on a smooth air track is fixed to a horizontal spring. Ten complete "
            "oscillations take 8.0 s. Find the spring constant.",
            "wall — spring k = ? N/m — 0.4 kg on floor, period = 0.8 s; find k",
        ),
    ],
)
def test_readings_that_once_went_wrong_or_were_refused(text: str, notation: str) -> None:
    assert understand(text).notation == notation


def test_a_note_that_holds_for_every_part_stays_with_every_part() -> None:
    both = understand(
        "A 3 kg block is on a 30° slope. (a) Find its acceleration. "
        "(b) Find the acceleration if the slope is 40° instead."
    )
    assert any("smooth" in note for note in both.notes)
    assert not any("smooth" in note for note in both.own_notes)
    first = understand(
        "A 3 kg block on a smooth 30° slope. (a) Find its acceleration. "
        "(b) Find the acceleration if the slope is rough with μ = 0.2."
    )
    assert not any("smooth" in note for note in set(first.notes) - set(first.own_notes))


def test_friction_with_the_floor_is_never_put_between_the_blocks() -> None:
    text = (
        "A 4.0 kg toolbox rides on top of a 10 kg pallet. A rope attached to the pallet is pulled with "
        "a force of 35 N, and the two move together across a floor for which the coefficient of "
        "kinetic friction with the pallet is 0.15. Calculate the acceleration."
    )
    with pytest.raises(QuestionError, match="which surfaces"):
        understand(text)
