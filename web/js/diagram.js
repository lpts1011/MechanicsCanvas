// A free-body diagram to draw on: arrows from the middle of a body, turned by hand or by key.
import {h, s, svgFrom} from "./dom.js";

export const KINDS = {
  weight: {name: "Weight", colour: "#006000"},
  normal: {name: "Normal force", short: "normal", colour: "#0000c0"},
  friction: {name: "Friction", colour: "#c00000"},
  tension: {name: "Tension", colour: "#8a5a00"},
  push: {name: "Push from the neighbour", short: "push", colour: "#8a5a00"},
  spring: {name: "Spring", colour: "#006a6a"},
  applied: {name: "Applied force", short: "applied", colour: "#900090"},
  drag: {name: "Resistance", colour: "#a03060"},
  motion: {name: "Force of motion", short: "motion", colour: "#505050"},
};

const CENTRE = {x: 165, y: 163};
const LENGTH = 82;
const REACH = 26; // How near a tip counts as touching it.
const CATCH = 7; // Degrees within which a special direction catches the arrow.

const turnBy = (angle) => ((angle % 360) + 360) % 360;
const apart = (a, b) => Math.abs(((a - b + 540) % 360) - 180);

// Along the surface, at right angles to it, level and upright.
function specials(tilt) {
  const found = [0, 90, 180, 270];
  if (tilt !== null) for (const more of [0, 90, 180, 270]) found.push(turnBy(tilt + more));
  return [...new Set(found.map((angle) => Math.round(angle * 1e6) / 1e6))];
}

export function snap(angle, tilt) {
  const near = specials(tilt).sort((a, b) => apart(a, angle) - apart(b, angle))[0];
  return apart(near, angle) <= CATCH ? near : turnBy(Math.round(angle / 5) * 5);
}

// The next direction an arrow key turns to.
export function nextAngle(angle, tilt, way) {
  const all = [...specials(tilt), ...Array.from({length: 72}, (_, n) => n * 5)];
  const steps = all.map((other) => turnBy((other - angle) * way)).filter((step) => step > 0.01);
  return turnBy(angle + way * Math.min(...steps));
}

export function directionWords(angle, tilt) {
  const is = (other) => apart(angle, other) < 0.01;
  if (is(90)) return "straight up";
  if (is(270)) return "straight down";
  if (is(0)) return "to the right";
  if (is(180)) return "to the left";
  if (tilt !== null) {
    const rising = tilt >= 0 ? tilt : tilt + 180;
    if (is(rising)) return "up the slope";
    if (is(rising + 180)) return "down the slope";
    if (is(tilt + 90)) return "at right angles to the slope, away from it";
    if (is(tilt - 90)) return "at right angles to the slope, into it";
  }
  const above = angle < 180;
  const right = angle < 90 || angle > 270;
  const level = Math.round(right ? Math.min(angle, 360 - angle) : Math.abs(180 - angle));
  return `${level}° ${above ? "above" : "below"} level, to the ${right ? "right" : "left"}`;
}

export class Diagram {
  // onchange() after every change that is worth keeping; memory() and restore() keep it.
  constructor({engine, text, body, oncomplete, onchange = () => {}}) {
    Object.assign(this, {engine, text, body, oncomplete, onchange});
    this.tilt = body.tilt;
    this.arrows = [];
    this.selected = null;
    this.complete = false;
    this.checked = false;
    this.version = 0;
    this.svg = svgFrom(body.blank);
    this.svg.querySelector("title")?.remove();
    this.svg.setAttribute("aria-label", `${body.name}: your diagram. The list beside it says the same.`);
    this.layer = s("g", {});
    // Under the block, which is drawn last.
    this.svg.insertBefore(this.layer, this.svg.lastElementChild);
    this.svg.addEventListener("pointerdown", (event) => this.press(event));
    this.svg.addEventListener("pointermove", (event) => this.drag(event));
    this.svg.addEventListener("pointerup", () => (this.dragging = false));
    this.svg.addEventListener("pointercancel", () => (this.dragging = false));
    this.list = h("ul", {class: "arrows"});
    this.remarks = h("div", {class: "remarks", role: "status"});
    this.node = h(
      "div",
      {class: "drawing-board"},
      h("div", {class: "pane board"}, this.svg),
      h("div", {class: "board-side"}, this.palette(), this.list, this.actions(), this.remarks)
    );
    this.show();
  }

  memory() {
    const arrows = this.arrows.map(({kind, angle, aimed}) => ({kind, angle, aimed}));
    return {arrows, checked: this.checked};
  }

  // The marks are made again, so that they are written as Settings say now.
  restore({arrows = [], checked = false}) {
    this.arrows = arrows.filter(({kind}) => kind in KINDS).map((arrow) => ({...arrow}));
    this.show();
    if (checked) this.check();
  }

  palette() {
    const buttons = Object.entries(KINDS).map(([kind, {name, colour}]) => {
      const swatch = s(
        "svg",
        {viewBox: "0 0 20 12", width: 20, height: 12, "aria-hidden": "true"},
        s("path", {d: "M1 6 H13", stroke: colour, "stroke-width": 3}),
        s("path", {d: "M19 6 L11 1 V11 Z", fill: colour})
      );
      return h(
        "button",
        {type: "button", class: "button kind", "data-kind": kind, onclick: () => this.add(kind)},
        swatch,
        h("span", {}, name)
      );
    });
    return h(
      "fieldset",
      {class: "palette"},
      h("legend", {}, "Add a force"),
      h("div", {class: "kinds"}, buttons)
    );
  }

  actions() {
    return h(
      "div",
      {class: "actions"},
      h(
        "button",
        {type: "button", class: "button primary", onclick: () => this.check()},
        "Check my diagram"
      ),
      h("button", {type: "button", class: "button", onclick: () => this.reveal()}, "Show me one")
    );
  }

  add(kind, angle = null) {
    // A new arrow points nowhere in particular until it is aimed.
    const arrow = {kind, angle: angle ?? this.idle(), aimed: angle !== null};
    this.arrows.push(arrow);
    this.selected = arrow;
    this.changed();
    this.focusChosen();
    return arrow;
  }

  // The diagram stays in sight for the finger that aims next. With the keyboard the arrow in the
  // list is what is worked with, so that comes into sight.
  focusChosen() {
    const turn = this.list.querySelector(".turn[data-selected]");
    if (!turn) return;
    turn.focus({preventScroll: true});
    if (turn.matches(":focus-visible")) turn.scrollIntoView({block: "nearest"});
  }

  // A slanting start that is not one of the likely answers.
  idle() {
    const free = [50, 130, 230, 310, 65, 115, 245, 295].find(
      (angle) =>
        specials(this.tilt).every((other) => apart(other, angle) > CATCH) &&
        this.arrows.every((arrow) => apart(arrow.angle, angle) > 1)
    );
    return free ?? 55;
  }

  aim(arrow, angle) {
    arrow.angle = angle;
    arrow.aimed = true;
    delete arrow.remark;
    this.changed();
  }

  remove(arrow) {
    this.arrows = this.arrows.filter((other) => other !== arrow);
    if (this.selected === arrow) this.selected = this.arrows.at(-1) ?? null;
    this.changed();
    (this.list.querySelector(".turn[data-selected]") ?? this.node.querySelector(".kind")).focus({
      preventScroll: true,
    });
  }

  changed() {
    this.version += 1;
    this.complete = false;
    this.checked = false;
    this.remarks.replaceChildren();
    this.show();
    this.onchange();
  }

  // ----- Pointer ---------------------------------------------------------------------------

  spot(event) {
    const box = this.svg.getBoundingClientRect();
    return {
      x: ((event.clientX - box.left) / box.width) * 330,
      y: ((event.clientY - box.top) / box.height) * 330,
    };
  }

  press(event) {
    if (event.button) return;
    event.preventDefault();
    const spot = this.spot(event);
    const touched = this.arrows
      .map((arrow) => ({arrow, far: Math.hypot(arrow.tip.x - spot.x, arrow.tip.y - spot.y)}))
      .filter(({far}) => far < REACH)
      .sort((a, b) => a.far - b.far)[0];
    // An arrow that still has to be aimed wins from one that is already in place.
    if (touched && (this.selected?.aimed ?? true)) this.selected = touched.arrow;
    if (!this.selected) {
      this.remarks.replaceChildren(h("p", {}, "Choose a kind of force first."));
      return;
    }
    this.dragging = true;
    this.svg.setPointerCapture(event.pointerId);
    this.show();
    this.drag(event);
  }

  drag(event) {
    if (!this.dragging || !this.selected) return;
    const {x, y} = this.spot(event);
    const [dx, dy] = [x - CENTRE.x, CENTRE.y - y];
    if (Math.hypot(dx, dy) < 14) return;
    const angle = snap(turnBy((Math.atan2(dy, dx) * 180) / Math.PI), this.tilt);
    if (angle !== this.selected.angle || !this.selected.aimed) this.aim(this.selected, angle);
  }

  key(event, arrow) {
    const way = {ArrowLeft: 1, ArrowUp: 1, ArrowRight: -1, ArrowDown: -1}[event.key];
    if (way) {
      event.preventDefault();
      this.selected = arrow;
      this.aim(arrow, nextAngle(arrow.angle, this.tilt, way));
      this.focusChosen();
    } else if (event.key === "Delete" || event.key === "Backspace") {
      event.preventDefault();
      this.remove(arrow);
    }
  }

  // ----- Showing ---------------------------------------------------------------------------

  show() {
    // The chosen one first, so that its marker covers no other arrow.
    const order = [...this.arrows].sort((a, b) => (b === this.selected) - (a === this.selected));
    this.layer.replaceChildren(...order.map((arrow) => this.arrowNode(arrow)));
    this.list.replaceChildren(...this.arrows.map((arrow, n) => this.row(arrow, n)));
  }

  arrowNode(arrow) {
    const {colour, name, short} = KINDS[arrow.kind];
    const alike = this.arrows.filter((other) => apart(other.angle, arrow.angle) < 4);
    const offset = 13 * (alike.indexOf(arrow) - (alike.length - 1) / 2);
    const angle = (arrow.angle * Math.PI) / 180;
    const way = {x: Math.cos(angle), y: -Math.sin(angle)};
    const start = {x: CENTRE.x - way.y * offset, y: CENTRE.y + way.x * offset};
    const at = (along, aside = 0) => ({
      x: start.x + way.x * along - way.y * aside,
      y: start.y + way.y * along + way.x * aside,
    });
    const p = ({x, y}) => `${x.toFixed(1)} ${y.toFixed(1)}`;
    arrow.tip = at(LENGTH);
    const text = `${(short ?? name).toLowerCase()}${{true: " ✓", false: " ✗"}[arrow.remark?.ok] ?? ""}`;
    const wide = text.length * 7;
    // Beyond the tip; arrows side by side get their labels one above the other, in their order.
    const order = (offset / 13) * (way.x < 0 ? -1 : 1);
    const beyond = LENGTH + 8 + Math.abs(way.x) * (wide / 2) + Math.abs(way.y) * (6 + (alike.length - 1) * 9);
    const label = {x: CENTRE.x + way.x * beyond, y: CENTRE.y + way.y * beyond + order * 17};
    label.x = Math.min(328 - wide / 2, Math.max(2 + wide / 2, label.x));
    const group = s("g", {class: "my-arrow"});
    if (arrow === this.selected) {
      group.append(s("circle", {cx: arrow.tip.x, cy: arrow.tip.y, r: 15, fill: "#ffff80", stroke: "#808080"}));
    }
    group.append(
      s("path", {
        d: `M${p(start)} L${p(at(LENGTH - 9))}`,
        stroke: colour,
        "stroke-width": 3,
        ...(arrow.aimed ? {} : {"stroke-dasharray": "6 5"}),
      }),
      s("path", {d: `M${p(at(LENGTH))} L${p(at(LENGTH - 13, 6))} L${p(at(LENGTH - 13, -6))} Z`, fill: colour}),
      s(
        "text",
        {
          x: label.x,
          y: label.y + 5,
          "text-anchor": "middle",
          "font-size": 14,
          "font-weight": "bold",
          fill: colour,
          stroke: "#fff",
          "stroke-width": 4,
          "paint-order": "stroke",
        },
        text
      )
    );
    return group;
  }

  row(arrow, n) {
    const {name, colour} = KINDS[arrow.kind];
    const chosen = arrow === this.selected;
    const words = arrow.aimed
      ? directionWords(arrow.angle, this.tilt)
      : "tap or drag on the diagram to give its direction";
    const turn = h(
      "div",
      {
        class: "turn",
        role: "slider",
        tabindex: "0",
        "aria-label": `${name}, direction`,
        "aria-valuemin": 0,
        "aria-valuemax": 360,
        "aria-valuenow": Math.round(arrow.angle),
        "aria-valuetext": words,
        "data-selected": chosen,
        onclick: () => this.choose(arrow),
        onfocus: () => this.selected !== arrow && this.choose(arrow),
        onkeydown: (event) => this.key(event, arrow),
      },
      h("strong", {}, name),
      h("span", {}, words)
    );
    turn.firstChild.style.color = colour;
    const remark = arrow.remark
      ? h(
          "p",
          {class: arrow.remark.ok ? "remark right" : "remark wrong"},
          `${arrow.remark.ok ? "✓" : "✗"} ${arrow.remark.text}`
        )
      : null;
    return h(
      "li",
      {class: chosen ? "chosen" : "", "data-arrow": n},
      turn,
      h(
        "button",
        {type: "button", class: "button", "aria-label": `Delete ${name}`, onclick: () => this.remove(arrow)},
        "Delete"
      ),
      remark
    );
  }

  choose(arrow) {
    this.selected = arrow;
    this.show();
    this.focusChosen();
  }

  // ----- Marking ---------------------------------------------------------------------------

  async check() {
    const loose = this.arrows.find((arrow) => !arrow.aimed);
    if (loose) {
      this.selected = loose;
      this.show();
      this.say(`Give “${KINDS[loose.kind].name}” a direction first.`);
      return;
    }
    const drawn = this.arrows;
    const {version} = this;
    let marked;
    try {
      marked = await this.engine.call(
        "check_diagram",
        this.text,
        this.body.index,
        drawn.map(({kind, angle}) => ({kind, angle}))
      );
    } catch (error) {
      this.say(error.message);
      return;
    }
    if (version !== this.version) return; // Changed while it was being marked.
    for (const arrow of drawn) delete arrow.remark;
    const others = [];
    for (const mark of marked.marks) {
      if (mark.index !== null && drawn[mark.index]) drawn[mark.index].remark = mark;
      else others.push(mark.text);
    }
    this.selected = null;
    this.show();
    this.complete = marked.complete;
    this.checked = true;
    this.onchange();
    if (marked.complete) {
      this.remarks.replaceChildren(
        h("p", {class: "right"}, `✓ That is every force on ${this.body.name === "the block" ? "it" : this.body.name}, and each points the right way.`)
      );
      this.oncomplete();
    } else {
      this.say(...(others.length ? others : ["Not complete yet. Look at the marks beside the arrows."]));
    }
  }

  say(...texts) {
    this.remarks.replaceChildren(...texts.map((text) => h("p", {}, text)));
  }

  // One force that is still missing, in its place.
  reveal() {
    const left = this.arrows.filter((arrow) => arrow.aimed);
    const missing = this.body.arrows.filter((real) => {
      const n = left.findIndex((mine) => mine.kind === real.kind && apart(mine.angle, real.angle) < 8);
      if (n >= 0) left.splice(n, 1);
      return n < 0;
    });
    if (!missing.length) {
      this.say(
        left.length
          ? "Every force is there, but one of yours does not belong. Check your diagram to see which."
          : "Every force is there."
      );
      return;
    }
    const {kind, angle: exact} = missing[0];
    // 330.00000000000006° is still "down the slope".
    const angle = specials(this.tilt).find((other) => apart(other, exact) < 0.01) ?? exact;
    this.arrows = this.arrows.filter((arrow) => arrow.aimed);
    this.add(kind, angle);
    this.say(
      `${KINDS[kind].name}: ${directionWords(angle, this.tilt)}.` +
        (missing.length > 1 ? " There is more to add." : "")
    );
  }
}
