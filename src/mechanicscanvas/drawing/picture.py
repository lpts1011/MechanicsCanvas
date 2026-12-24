"""The picture of a whole problem at one moment, as SVG."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from mechanicscanvas.domain.problem import Place, Problem, Slot, forward_sign
from mechanicscanvas.domain.special import Carried, Knot, Lift, Movable, Stack
from mechanicscanvas.formatting import final, plain, quantity
from mechanicscanvas.solver.forces import Arrow, force_symbols
from mechanicscanvas.solver.motion import Moment
from mechanicscanvas.study.solution import Body, Solution

from .arrows import Drawn, draw_arrows, edge_distance, shown, way_of
from .canvas import (
    BLOCK,
    CHOSEN,
    INK,
    LINE,
    MOTION,
    MUTED,
    PAPER,
    ROPE,
    SOLID,
    Box,
    Canvas,
    Point,
    along,
    around,
    corners_of,
    dots,
    text_width,
)
from .layout import BLOCK_HEIGHT, HANGING_WIDTH, BlockSpot, Layout, arrange, rope_ends

_MARGIN = 14.0


def _named(name: str) -> str:
    """``F1`` as the symbol ``F_1`` on its arrow."""
    return f"{name[0]}_{name[1:]}" if len(name) > 1 and "_" not in name else name


@dataclass(frozen=True, slots=True)
class Look:
    """What to show in a picture."""

    forces: bool = True
    #: The body that is chosen, and those a step is about.
    chosen: int = -1
    lit: tuple[int, ...] = ()
    #: Show "?" for the value the question asks for, so that the picture gives nothing away.
    hide: bool = False


@dataclass(frozen=True, slots=True)
class Frame:
    svg: str
    view: Box
    #: The outline of every body, to know what was clicked.
    outlines: tuple[tuple[Point, ...], ...]


class Picture:
    """Draws one solution, at any moment, always with the same view."""

    def __init__(self, solution: Solution) -> None:
        self.solution = solution
        self.motion = solution.motion if solution.motion and solution.motion.moves else None
        self._largest = 1.0
        self._furthest = 1.0
        self._plan: Layout | None = None
        self._rope_dots: list[Box] = []
        case = solution.solved
        if isinstance(case, Problem):
            self._plan = arrange(case)
            moments = self._samples(41)
            sizes = [a.size for b in solution.bodies for a in b.arrows]
            sizes += [a.size for m in moments for arrows in m.analysis.arrows for a in arrows]
            self._furthest = max((abs(x) for m in moments for x in m.position), default=0.0) or 1.0
        else:
            sizes = [a.size for b in solution.bodies for a in b.arrows]
        self._largest = max(sizes, default=1.0) or 1.0
        self.view = self._whole_view()

    @property
    def duration(self) -> float:
        return self.motion.duration if self.motion is not None else 0.0

    def _samples(self, count: int) -> list[Moment]:
        if self.motion is None:
            return []
        return [self.motion.at(self.motion.duration * n / (count - 1)) for n in range(count)]

    def _whole_view(self) -> Box:
        """Room for the whole motion, so nothing leaves the picture while it plays."""
        box: Box | None = None
        for n in range(7 if self.motion is not None else 1):
            canvas, _ = self._draw(self.duration * n / 6, Look())
            if canvas.extent is not None:
                box = canvas.extent if box is None else box.joined(canvas.extent)
        assert box is not None
        box = box.grown(_MARGIN)
        return Box(box.x, box.y, box.w, box.h + 22) if self.solution.example else box

    def frame(self, time: float = 0.0, look: Look | None = None) -> Frame:
        look = look or Look()
        canvas, outlines = self._draw(time, look)
        if self.solution.example and not look.hide:
            at = (self.view.x + self.view.w / 2, self.view.y + self.view.h - 14)
            canvas.text(f"Drawn for {self.solution.example}, for example", at, 13, MUTED)
        return Frame(
            canvas.svg(self.view, title="" if look.hide else plain(self.solution.headline)),
            self.view,
            tuple(outlines),
        )

    def _draw(self, time: float, look: Look) -> tuple[Canvas, list[tuple[Point, ...]]]:
        canvas = Canvas()
        case = self.solution.solved
        if isinstance(case, Problem):
            return canvas, self._row(canvas, case, time, look)
        draw: Callable[[Canvas, Look], list[tuple[Point, ...]]] = {
            Lift: self._lift,
            Carried: self._carried,
            Stack: self._stack,
            Knot: self._knot,
            Movable: self._movable,
        }[type(case)]
        return canvas, draw(canvas, look)

    # ----- Shared pieces ----------------------------------------------------------------

    def _block(
        self,
        canvas: Canvas,
        index: int,
        centre: Point,
        size: tuple[float, float],
        look: Look,
        *,
        turn: float = 0.0,
        name: str = "",
        caption: str = "",
    ) -> tuple[Point, ...]:
        w, h = size
        canvas.open("body", body=index)
        corners = canvas.rect(centre, w, h, turn=turn, fill=BLOCK)
        if index == look.chosen or index in look.lit:
            canvas.rect(
                centre,
                w + 7,
                h + 7,
                turn=turn,
                colour=CHOSEN if index == look.chosen else MOTION,
                edge=3.0,
                fill="none",
            )
        angle = math.radians(turn)
        up = (math.sin(angle), -math.cos(angle))
        if name:
            canvas.text(name, along(centre, up, 10 if caption else 0), 16, bold=True, turn=turn)
        if caption:
            small = 13 if len(caption) < 8 else 11
            canvas.text(caption, along(centre, up, -10 if name else 0), small, turn=turn)
        canvas.close()
        return tuple(corners)

    def _forces(
        self,
        canvas: Canvas,
        places: Sequence[tuple[Body, Point, tuple[float, float], float]],
        taken: list[Box],
        look: Look,
        *,
        scale: float = 92.0,
    ) -> None:
        """Arrows on bodies that are simple boxes: (body, centre, size, turn)."""
        drawn: list[Drawn] = []
        for index, (body, centre, (w, h), turn) in enumerate(places):
            taken += [around(corners_of(centre, w, h, turn))]
            crowd: dict[tuple[int, int], int] = {}
            for arrow in self._visible(body.arrows, look):
                way = way_of(arrow)
                key = (round(way[0] * 50), round(way[1] * 50))
                place = crowd.get(key, 0)
                crowd[key] = place + 1
                offset = 16.0 * ((place + 1) // 2) * (1 if place % 2 else -1)
                origin = along(centre, (-way[1], way[0]), offset)
                if arrow.kind == "friction" and abs(turn) % 90 == 0 and abs(way[1]) < 0.01:
                    origin = (centre[0], centre[1] + h / 2 - 7)
                start = along(origin, way, edge_distance(w, h, turn, way))
                length = max(26.0, min(120.0, scale * arrow.size / self._largest))
                beside = None
                if arrow.kind == "tension" and self._rope_dots:
                    beside = (way[1], -way[0]) if way[0] >= 0 else (-way[1], way[0])
                    if abs(way[0]) < 1e-9:
                        beside = (-1.0, 0.0)
                elif arrow.kind == "friction" and abs(turn) % 90:
                    beside = (-way[1], way[0]) if way[0] > 0 else (way[1], -way[0])
                drawn.append(Drawn(arrow, index, start, along(start, way, length), beside))
        draw_arrows(canvas, self._labelled(drawn, look), taken, letters=self.solution.in_letters)

    # ----- Blocks in a row --------------------------------------------------------------

    def _row(
        self, canvas: Canvas, problem: Problem, time: float, look: Look
    ) -> list[tuple[Point, ...]]:
        plan = self._plan
        assert plan is not None
        moment = self.motion.at(time) if self.motion is not None else None
        position = moment.position if moment is not None else (0.0,) * len(problem.blocks)
        # The drawing has no scale of its own: the furthest any block goes fills the space.
        shift = tuple(x / self._furthest * plan.travel for x in position)
        if problem.blocks[0].place is Place.WALL:
            self._upright_wall(canvas, plan.blocks[0])
        self._backdrop(canvas, plan, hide=look.hide)
        tight = moment.analysis.outcome.tight if moment is not None else None
        ropes = self._ropes(canvas, problem, plan, shift, tight)
        outlines = []
        for index, (block, spot) in enumerate(zip(problem.blocks, plan.blocks, strict=True)):
            outlines.append(
                self._block(
                    canvas,
                    index,
                    spot.at(shift[index]),
                    (spot.width, spot.height),
                    look,
                    turn=spot.turn,
                    name=block.name,
                    caption=self._mass_caption(index, look, quantity(block.mass, "kg")),
                )
            )
        arrows = (
            moment.analysis.arrows
            if moment is not None
            else tuple(body.arrows for body in self.solution.bodies)
        )
        seen = tuple(self._visible(found, look) for found in arrows)
        self._row_forces(canvas, problem, plan, shift, seen, ropes, look)
        if not look.forces and not time:
            self._start_motion(canvas, plan)
        if problem.ground is not None:
            self._ground_line(canvas, problem, plan)
        return outlines

    @staticmethod
    def _visible(arrows: Sequence[Arrow], look: Look) -> list[Arrow]:
        """With the forces hidden, the ones given in the question still show."""
        return [a for a in shown(arrows) if look.forces or a.kind == "applied"]

    def _asked_forces(self) -> set[str]:
        """Symbols of the forces that the question asks for."""
        case = self.solution.case
        if isinstance(case, Problem):
            slot = case.unknown
            if slot is None or slot.kind != "force":
                return set()
            return {force_symbols(case, slot.block)[slot.number]}
        if isinstance(case, Knot):
            return {_named(pull.name) for pull in case.pulls if pull.size is None}
        return {"F"} if getattr(case, "force", 0.0) is None else set()

    def _labelled(self, drawn: list[Drawn], look: Look) -> list[Drawn]:
        if look.forces:
            return drawn
        asked = self._asked_forces()
        return [
            replace(d, text=f"{d.arrow.symbol} = ?") if d.arrow.symbol in asked else d
            for d in drawn
        ]

    def _start_motion(self, canvas: Canvas, plan: Layout) -> None:
        """The speed at the start, which belongs to the question like a given force."""
        case = self.solution.case
        assert isinstance(case, Problem)
        index, heading, text = 0, "", ""
        for n, block in enumerate(case.blocks):
            if block.speed:
                index, heading = n, block.heading
                text = f"v = {quantity(block.speed, 'm/s')}"
        if not text and case.journey is not None and case.journey.start:
            index, heading = case.journey.block, case.journey.heading
            text = f"v = {quantity(case.journey.start, 'm/s')}"
        if not text and case.given is not None and case.given.kind == "steady":
            index, heading, text = case.given.block, case.given.heading, "constant speed"
        if not text:
            return
        spot = plan.blocks[index]
        sign = forward_sign(case, index, heading)
        way = (spot.forward[0] * sign, spot.forward[1] * sign)
        beside = spot.out if case.blocks[index].place is not Place.HANGING else (1.0, 0.0)
        middle = along(
            spot.centre, beside, (spot.height if spot.turn or beside[1] else spot.width) / 2 + 13
        )
        canvas.open("motion")
        canvas.arrow(along(middle, way, -24), along(middle, way, 24), MOTION, 2.2, dash="6 4")
        w = text_width(text, 13, bold=True)
        label = along(middle, beside, 12 + abs(beside[0]) * w / 2)
        canvas.text(text, label, 13, MOTION, bold=True)
        canvas.close()

    def _mass_caption(self, index: int, look: Look, shown: str) -> str:
        case = self.solution.case
        asked = isinstance(case, Problem) and case.unknown == Slot("mass", index)
        return "? kg" if look.hide and asked else shown

    def _asks_mass(self) -> bool:
        case = self.solution.case
        return isinstance(case, Lift) and case.mass is None

    def _asks_angle(self) -> bool:
        case = self.solution.case
        return (
            isinstance(case, Problem) and case.unknown is not None and case.unknown.kind == "angle"
        )

    def _backdrop(self, canvas: Canvas, plan: Layout, *, hide: bool = False) -> None:
        for ground in plan.grounds:
            canvas.solid(ground.outline)
            canvas.path(ground.top, INK, 2.2)
        for mark in plan.angles:
            text = "?" if hide and self._asks_angle() else mark.text
            self._angle(canvas, mark.corner, mark.start, mark.sweep, text)
        for pulley in plan.pulleys:
            canvas.line(pulley.bracket, pulley.centre, LINE, 6.0)
            if not plan.grounds:
                canvas.hatched(pulley.bracket, (0.0, -1.0), 46.0)
            self._wheel(canvas, pulley.centre, pulley.radius)
        if plan.anchor is not None and plan.anchor_into is not None:
            canvas.hatched(plan.anchor, plan.anchor_into, BLOCK_HEIGHT / 2)

    @staticmethod
    def _wheel(canvas: Canvas, centre: Point, radius: float) -> None:
        canvas.circle(centre, radius, INK, 2.0, PAPER)
        canvas.circle(centre, 3, INK, 0, INK)

    @staticmethod
    def _angle(canvas: Canvas, corner: Point, start: float, sweep: float, text: str) -> None:
        radius = 40.0
        a, b = math.radians(start), math.radians(start + sweep)
        first = (corner[0] + radius * math.cos(a), corner[1] - radius * math.sin(a))
        last = (corner[0] + radius * math.cos(b), corner[1] - radius * math.sin(b))
        turn = 0 if sweep > 0 else 1
        away = 1.0 if start == 0 else -1.0
        canvas.line(corner, (corner[0] + away * 62, corner[1]), INK, 1.0, dash="5 4")
        canvas.curve(
            f"M{first[0]:.2f} {first[1]:.2f} A{radius} {radius} 0 0 {turn} {last[0]:.2f} {last[1]:.2f}",
            INK,
            1.4,
        )
        middle = math.radians(start + sweep / 2)
        if abs(sweep) >= 12:
            reach = radius + 20
            at = (corner[0] + math.cos(middle) * reach, corner[1] - math.sin(middle) * reach)
        else:
            # Too narrow for text: put it below the corner instead.
            at = (corner[0] + away * 34, corner[1] + 13)
        canvas.text(text, at, 15, bold=True)

    def _ropes(
        self,
        canvas: Canvas,
        problem: Problem,
        plan: Layout,
        shift: tuple[float, ...],
        tight: tuple[bool, ...] | None,
    ) -> list[Box]:
        taken: list[Box] = []
        count = len(problem.blocks)
        over = 0
        for link in range(count + 1):
            tie = problem.start if link == 0 else problem.end if link == count else None
            if link in (0, count) and tie is None:
                continue
            joint = "rope" if tie is not None else problem.joints[link - 1]
            begin, end = rope_ends(plan, link, shift)
            assert begin is not None and end is not None
            if joint == "touch":
                continue
            slack = tight is not None and not tight[link] and not (tie and tie.is_spring)
            dash = "7 5" if slack else ""
            if tie is not None and tie.is_spring:
                canvas.spring(begin, end)
                taken += dots(begin, end, 11.0)
            elif joint == "pulley":
                points = self._over(plan, over, begin, end)
                over += 1
                canvas.path(points, ROPE, 2.6, dash=dash)
                for a, b in zip(points, points[1:], strict=False):
                    taken += dots(a, b, 3.0)
            elif joint == "rod":
                canvas.line(begin, end, LINE, 7.0)
                canvas.line(begin, end, SOLID, 3.0)
                taken += dots(begin, end)
            elif slack:
                points = [
                    (
                        begin[0] + (end[0] - begin[0]) * n / 12,
                        begin[1] + (end[1] - begin[1]) * n / 12 + 9 * math.sin(math.pi * n / 12),
                    )
                    for n in range(13)
                ]
                canvas.path(points, ROPE, 2.6, dash=dash)
                taken += dots(begin, end)
            else:
                canvas.line(begin, end, ROPE, 2.6)
                taken += dots(begin, end, 3.0)
        return taken

    @staticmethod
    def _over(plan: Layout, number: int, begin: Point, end: Point) -> list[Point]:
        """The rope round a fixed pulley, clockwise over its top."""
        spot = plan.pulleys[number]
        cx, cy = spot.centre
        start = math.atan2(cy - spot.enter[1], spot.enter[0] - cx)
        stop = math.atan2(cy - spot.leave[1], spot.leave[0] - cx)
        turn = (start - stop) % (2 * math.pi)
        steps = max(2, int(turn / 0.15))
        round_it = [
            (
                cx + spot.radius * math.cos(start - turn * n / steps),
                cy - spot.radius * math.sin(start - turn * n / steps),
            )
            for n in range(steps + 1)
        ]
        return [begin, *round_it, end]

    @staticmethod
    def _upright_wall(canvas: Canvas, spot: BlockSpot) -> None:
        x = spot.centre[0] + spot.width / 2
        top, bottom = spot.centre[1] - 105, spot.centre[1] + 105
        canvas.solid([(x, top), (x + 34, top), (x + 34, bottom), (x, bottom)])
        canvas.line((x, top), (x, bottom), INK, 2.4)

    @staticmethod
    def _ground_line(canvas: Canvas, problem: Problem, plan: Layout) -> None:
        assert problem.ground is not None
        spot = plan.blocks[problem.ground[0]]
        x, y = spot.centre[0], spot.centre[1] + spot.height / 2 + plan.travel
        canvas.line((x - 52, y), (x + 52, y), INK, 2.4)
        for n in range(12):
            canvas.line((x - 50 + 9 * n, y), (x - 56 + 9 * n, y + 8), LINE, 1.2)

    def _row_forces(
        self,
        canvas: Canvas,
        problem: Problem,
        plan: Layout,
        shift: tuple[float, ...],
        arrows: Sequence[Sequence[Arrow]],
        ropes: list[Box],
        look: Look,
    ) -> None:
        taken = list(ropes)
        for index, spot in enumerate(plan.blocks):
            taken.append(
                around(corners_of(spot.at(shift[index]), spot.width, spot.height, spot.turn))
            )
        for pulley in plan.pulleys:
            taken.append(around([pulley.centre], pulley.radius))
        for ground in plan.grounds:
            for one, two in zip(ground.top, ground.top[1:], strict=False):
                taken += dots(one, two)
        pulleys = problem.pulleys
        drawn = []
        for index, spot in enumerate(plan.blocks):
            centre = spot.at(shift[index])
            # Blocks with a short rope straight to a neighbour have less room for its arrows.
            joined = not all(pulleys[max(0, index - 1) : index + 1])
            found = shown(arrows[index])
            pulled_down = any(
                a.kind != "weight" and a.y < 0 and abs(a.x) < 1e-6 * a.size for a in found
            )
            against = 0
            joints = problem.joints
            touches = {
                -1: index > 0 and joints[index - 1] == "touch",
                1: index < len(joints) and joints[index] == "touch",
            }
            for arrow in found:
                way = way_of(arrow, (-spot.forward[0], -spot.forward[1]))
                origin, beside = centre, None
                forwards = way[0] * spot.forward[0] + way[1] * spot.forward[1]
                # A neighbour that touches the block stands where the arrow would go.
                blocked = abs(forwards) > 0.3 and touches[1 if forwards > 0 else -1]
                if blocked and arrow.kind == "applied":
                    face = along(
                        centre, way, -edge_distance(spot.width, spot.height, spot.turn, way)
                    )
                    length = min(110.0, max(30.0, 96.0 * arrow.size / self._largest))
                    drawn.append(Drawn(arrow, index, along(face, way, -length), face, spot.out))
                    continue
                if blocked and arrow.kind in ("friction", "drag"):
                    under = along(centre, spot.out, -spot.height / 2 - 8 - 12 * against)
                    against += 1
                    length = min(60.0, max(26.0, 96.0 * arrow.size / self._largest))
                    drawn.append(
                        Drawn(
                            arrow,
                            index,
                            under,
                            along(under, way, length),
                            (-spot.out[0], -spot.out[1]),
                        )
                    )
                    continue
                if arrow.kind == "push" and touches[-1 if forwards > 0 else 1]:
                    # The two contact forces start back to back, just above where the blocks meet.
                    meet = along(along(centre, way, -spot.half), spot.out, spot.height / 2 + 11)
                    begin = along(meet, way, 2)
                    drawn.append(Drawn(arrow, index, begin, along(begin, way, 27), spot.out))
                    continue
                if arrow.kind in ("friction", "drag"):
                    # Along the surface, where it acts.
                    lift = -spot.height / 2 + 6 + 13 * against
                    against += 1
                    if problem.blocks[index].place in (Place.HANGING, Place.WALL):
                        lift = 14.0 * against if arrow.kind == "drag" else -14.0
                    origin = along(centre, spot.out, lift)
                    if (
                        spot.turn == 0.0
                        and problem.blocks[index].place is Place.FLOOR
                        and against == 1
                    ):
                        # On a floor there is always room just below the surface.
                        beside = (0.0, 1.0)
                elif (
                    arrow.kind == "applied"
                    and abs(way[0] * spot.forward[0] + way[1] * spot.forward[1]) > 0.3
                ):
                    origin = along(centre, spot.out, 9.0)
                elif arrow.kind == "spring":
                    # Beside the coils rather than on top of them.
                    origin, beside = along(centre, spot.out, 17.0), spot.out
                elif arrow.kind in ("tension", "push"):
                    beside = spot.out
                    if arrow.kind == "push":
                        origin = along(centre, spot.out, 13.0)
                elif arrow.kind == "weight" and pulled_down:
                    origin = along(centre, spot.out, -14.0)
                reach = edge_distance(spot.width, spot.height, spot.turn, way)
                start = along(origin, way, reach)
                if arrow.kind == "push":
                    # A push starts outside the block it acts on, on the side it comes from.
                    start = along(origin, way, -reach * 0.92)
                room = 120.0
                if arrow.kind == "tension":
                    room = 40.0 if joined else 78.0
                    for pulley in plan.pulleys:
                        for touch in (pulley.enter, pulley.leave):
                            gap = math.dist(start, touch)
                            if math.dist(along(start, way, gap), touch) < 1.0:
                                room = min(room, gap - 6.0)
                elif arrow.kind == "push":
                    room = 40.0
                length = min(room, max(26.0, 96.0 * arrow.size / self._largest))
                drawn.append(Drawn(arrow, index, start, along(start, way, length), beside))
        draw_arrows(canvas, self._labelled(drawn, look), taken, letters=self.solution.in_letters)

    # ----- Special situations -----------------------------------------------------------

    def _acceleration(self, canvas: Canvas, at: Point, way: Point, size: float, look: Look) -> None:
        given = getattr(self.solution.case, "acceleration", None) is not None
        if size <= 1e-9 or (look.hide and not given):
            return
        tip = along(at, way, 52)
        canvas.open("motion")
        canvas.arrow(at, tip, MOTION, 2.4, dash="6 4")
        text = f"a = {final(size, 'm/s²')}"
        if way[0]:
            canvas.text(text, (at[0] + way[0] * 26, at[1] - 15), 14, MOTION, bold=True)
        else:
            canvas.text(
                text, (at[0] + 9, at[1] + way[1] * 26), 14, MOTION, bold=True, anchor="start"
            )
        canvas.close()

    def _lift(self, canvas: Canvas, look: Look) -> list[tuple[Point, ...]]:
        case = self.solution.solved
        assert isinstance(case, Lift)
        w, h = 210.0, 250.0
        canvas.line((0, -h / 2), (0, -h / 2 - 60), ROPE, 3.0)
        canvas.rect((0, 0), w, h, fill="#f4f4f4", edge=3.0, turn=0)
        canvas.rect((0, h / 2 - 5), w, 10, fill=SOLID, edge=1.5)
        load = self.solution.bodies[0]
        centre = (0.0, h / 2 - 10 - 28)
        caption = "? kg" if look.hide and self._asks_mass() else load.caption
        outline = self._block(canvas, 0, centre, (70, 56), look, caption=caption)
        outlines = [outline]
        self._largest = max(a.size for a in load.arrows)
        self._forces(canvas, [(load, centre, (70, 56), 0.0)], [], look, scale=84)
        if case.lift_mass is not None and len(self.solution.bodies) > 1:
            canvas.text(
                f"lift {quantity(case.lift_mass, 'kg')}",
                (-w / 2 + 8, -h / 2 + 14),
                13,
                anchor="start",
            )
            if look.forces:
                tension = next(a for a in self.solution.bodies[1].arrows if a.kind == "tension")
                start, tip = (0.0, -h / 2), (0.0, -h / 2 - 74)
                draw_arrows(canvas, [Drawn(tension, 1, start, tip)], [])
            outlines.append(tuple(corners_of((0, 0), w, h)))
        a = load.acceleration[1]
        self._acceleration(
            canvas, (w / 2 + 26, 26 if a > 0 else -26), (0, -1 if a > 0 else 1), abs(a), look
        )
        return outlines

    def _carried(self, canvas: Canvas, look: Look) -> list[tuple[Point, ...]]:
        case = self.solution.solved
        assert isinstance(case, Carried)
        box = self.solution.bodies[0]
        ground = 78.0
        canvas.line((-190, ground), (230, ground), INK, 2.2)
        front = case.place == "front"
        bed = 20.0
        canvas.rect((-20, bed + 14), 250, 28, fill=SOLID)
        if front:
            canvas.rect((60, bed - 40), 90, 82, fill=SOLID)
            face = 105.0
            centre = (face + 27, bed - 36)
            size = (54.0, 48.0)
        else:
            canvas.path(
                [
                    (105, bed + 28),
                    (105, bed - 52),
                    (142, bed - 52),
                    (170, bed - 14),
                    (170, bed + 28),
                ],
                INK,
                2.0,
                fill=SOLID,
                closed=True,
            )
            centre = (-50.0, bed - 27)
            size = (70.0, 54.0)
        for x in (-100, 60 if front else 120):
            canvas.circle((x, ground - 15), 15, INK, 2.0, "#606060")
            canvas.circle((x, ground - 15), 5, INK, 0, PAPER)
        outline = self._block(canvas, 0, centre, size, look, caption=box.caption)
        taken = [Box(-150, bed, 330, 30)]
        self._forces(canvas, [(box, centre, size, 0.0)], taken, look, scale=80)
        brakes = case.speed is not None
        at, way = ((-163, bed - 90), (-1, 0)) if brakes else ((-215, bed - 90), (1, 0))
        self._acceleration(canvas, at, way, case.acceleration or 0.0, look)
        if brakes and not look.forces:
            canvas.text(
                f"v = {quantity(case.speed or 0.0, 'm/s')}", (-189, bed - 60), 14, MOTION, bold=True
            )
        return [outline]

    def _stack(self, canvas: Canvas, look: Look) -> list[tuple[Point, ...]]:
        case = self.solution.solved
        assert isinstance(case, Stack)
        low, high = (190.0, 58.0), (84.0, 52.0)
        canvas.solid([(-240, 29), (260, 29), (260, 46), (-240, 46)])
        canvas.line((-240, 29), (260, 29), INK, 2.2)
        at_low, at_high = (0.0, 0.0), (-10.0, -29.0 - 26.0)
        if case.tied:
            canvas.line((-52, at_high[1]), (-190, at_high[1]), ROPE, 2.6)
            canvas.hatched((-190, at_high[1]), (-1, 0), 30)
        upper, lower = self.solution.bodies
        first = self._block(canvas, 1, at_low, low, look, caption=lower.caption)
        second = self._block(canvas, 0, at_high, high, look, caption=upper.caption)
        # Upright forces would run through both blocks; the free-body diagrams show them.
        level = [
            Body(b.name, b.caption, tuple(a for a in b.arrows if abs(a.x) > abs(a.y)), 0.0)
            for b in (upper, lower)
        ]
        self._largest = max((a.size for b in level for a in b.arrows), default=1.0) or 1.0
        self._forces(
            canvas,
            [(level[0], at_high, high, 0.0), (level[1], at_low, low, 0.0)],
            [
                Box(-240, 29, 500, 6),
                *(dots((-190, at_high[1]), (-52, at_high[1])) if case.tied else []),
            ],
            look,
            scale=78,
        )
        return [second, first]

    def _knot(self, canvas: Canvas, look: Look) -> list[tuple[Point, ...]]:
        case = self.solution.solved
        assert isinstance(case, Knot)
        body = self.solution.bodies[0]
        knot = (0.0, 0.0)
        ropes = [p for p in case.pulls if p.kind == "rope" and p.angle is not None]
        taken = [around([knot], 6)]
        for pull in ropes:
            assert pull.angle is not None
            angle = math.radians(pull.angle)
            way = (math.cos(angle), -math.sin(angle))
            # Up to a level ceiling if it rises, else to a wall.
            length = 175.0 / abs(way[1]) if abs(way[1]) > 0.42 else 215.0
            end = along(knot, way, length)
            canvas.line(knot, end, ROPE, 2.6)
            taken += dots(knot, end, 5.0)
            if abs(way[1]) > 0.42:
                canvas.hatched(end, (0.0, -1.0 if way[1] < 0 else 1.0), 34)
            else:
                canvas.hatched(end, (1.0 if way[0] > 0 else -1.0, 0.0), 30)
        outline: tuple[Point, ...] = tuple(corners_of(knot, 14, 14))
        hangs = case.mass is not None and not case.free
        if hangs:
            below = (0.0, 148.0)
            canvas.line(knot, (0.0, 124.0), ROPE, 2.6)
            taken.append(around([below], 34))
            outline = self._block(
                canvas, 0, below, (HANGING_WIDTH, BLOCK_HEIGHT), look, caption=body.caption
            )
        if case.pulls:
            drawn = []
            for arrow in self._visible(body.arrows, look):
                way = way_of(arrow)
                length = max(34.0, min(92.0, 92.0 * arrow.size / self._largest))
                beside = (1.0, 0.0) if arrow.kind == "weight" else None
                if arrow.kind == "tension":
                    # On the outer side of its own rope, never near the other one.
                    beside = (1.0 if way[0] > 0 else -1.0, 0.0)
                drawn.append(Drawn(arrow, 0, knot, along(knot, way, length), beside))
            draw_arrows(canvas, self._labelled(drawn, look), taken, letters=False)
        canvas.circle(knot, 5, INK, 0, INK)
        return [outline]

    def _movable(self, canvas: Canvas, look: Look) -> list[tuple[Point, ...]]:
        case = self.solution.solved
        assert isinstance(case, Movable)
        r = 30.0
        wheel = (0.0, 0.0)
        top = -190.0
        load_at = (0.0, 100.0)
        load = self.solution.bodies[-1]
        arc = [(r * math.cos(t), r * math.sin(t)) for t in [math.pi * n / 14 for n in range(15)]]
        outlines: list[tuple[Point, ...]] = []
        places = []
        taken = [Box(-r, -r, 2 * r, 2 * r)]
        canvas.line(wheel, (0, load_at[1] - 24), LINE, 5.0)
        if case.other is None:
            canvas.line((r, 0), (r, top), ROPE, 2.6)
            canvas.hatched((r, top), (0, -1), 40)
            canvas.path(arc, ROPE, 2.6)
            canvas.line((-r, 0), (-r, top + 70), ROPE, 2.6)
            self._wheel(canvas, wheel, r - 2)
            if case.force is not None:
                pull = Arrow("applied", "F", 0.0, case.force)
                drawn = [Drawn(pull, 0, (-r, top + 78), (-r, top + 18))]
                draw_arrows(canvas, self._labelled(drawn, look), taken)
        else:
            canvas.line((r, 0), (r, top), ROPE, 2.6)
            canvas.hatched((r, top), (0, -1), 40)
            canvas.path(arc, ROPE, 2.6)
            small = 14.0
            outline, place = self._movable_block(canvas, case, look, (-r - small, top + 40), small)
            outlines.append(outline)
            places.append(place)
            canvas.line((-r, 0), (-r, top + 40), ROPE, 2.6)
            self._wheel(canvas, wheel, r - 2)
            taken += self._rope_dots
        size = (HANGING_WIDTH + 8, BLOCK_HEIGHT)
        outlines.append(self._block(canvas, len(places), load_at, size, look, caption=load.caption))
        if look.forces:
            weight = [a for a in load.arrows if a.kind == "weight"]
            only = Body(load.name, load.caption, tuple(weight), None)
            self._forces(canvas, [*places, (only, load_at, size, 0.0)], taken, look, scale=80)
            pulls = [a for a in load.arrows if a.kind == "tension"]
            high = max(26.0, min(70.0, 80.0 * pulls[0].size / self._largest))
            draw_arrows(
                canvas,
                [
                    Drawn(pulls[0], len(places), (r, -6), (r, -6 - high), (1.0, 0.0)),
                    Drawn(pulls[1], len(places), (-r, -6), (-r, -6 - high), (-1.0, 0.0)),
                ],
                taken,
            )
        a = load.acceleration[1]
        self._acceleration(
            canvas, (86, 120 if a > 0 else 70), (0, -1 if a > 0 else 1), abs(a), look
        )
        return outlines

    def _movable_block(
        self, canvas: Canvas, case: Movable, look: Look, pulley: Point, radius: float
    ) -> tuple[tuple[Point, ...], tuple[Body, Point, tuple[float, float], float]]:
        """The block on the other end, to the left of the fixed pulley."""
        block = case.other
        assert block is not None
        body = self.solution.bodies[0]
        x, y = pulley
        if block.place is Place.HANGING:
            wide = 44.0
            middle = (x + radius - wide, y)
            centre = (middle[0] - wide, y + 150)
            canvas.line((middle[0], y - wide - 16), middle, LINE, 6.0)
            canvas.hatched((middle[0], y - wide - 16), (0, -1), 40)
            arc = [
                (middle[0] - wide * math.cos(t), middle[1] - wide * math.sin(t))
                for t in [math.pi * n / 16 for n in range(17)]
            ]
            canvas.path([(centre[0], centre[1] - 24), *arc], ROPE, 2.6)
            self._rope_dots = dots((centre[0], centre[1] - 24), arc[0])
            self._wheel(canvas, middle, wide)
            size, turn = (HANGING_WIDTH, BLOCK_HEIGHT), 0.0
        else:
            tilt = float(block.angle) if block.place is Place.SLOPE else 0.0
            angle = math.radians(tilt)
            ux, uy = math.cos(angle), -math.sin(angle)
            nx, ny = -math.sin(angle), -math.cos(angle)
            touch = (x + nx * radius, y + ny * radius)
            centre = along(touch, (ux, uy), -140)
            under = -BLOCK_HEIGHT / 2
            far, near = (
                along(along(centre, (nx, ny), under), (ux, uy), -90),
                along(along(touch, (nx, ny), under), (ux, uy), -14),
            )
            base = max(far[1], near[1] + 40) + (18 if not tilt else 0)
            canvas.solid([far, near, (near[0], base), (far[0], base)])
            canvas.line(far, near, INK, 2.2)
            canvas.line(near, pulley, LINE, 6.0)
            if tilt:
                self._angle(canvas, far, 0.0, tilt, f"{quantity(tilt, '')}°")
            steps = [math.pi / 2 + angle - (math.pi / 2 + angle) * n / 10 for n in range(11)]
            arc = [(x + radius * math.cos(t), y - radius * math.sin(t)) for t in steps]
            canvas.path([along(centre, (ux, uy), 33), *arc], ROPE, 2.6)
            self._rope_dots = [*dots(along(centre, (ux, uy), 33), touch), *dots(far, near)]
            self._wheel(canvas, pulley, radius)
            size, turn = (66.0, BLOCK_HEIGHT), -tilt
        outline = self._block(
            canvas, 0, centre, size, look, turn=turn, name=block.name, caption=body.caption
        )
        return outline, (body, centre, size, turn)
