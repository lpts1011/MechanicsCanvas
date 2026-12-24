// The picture of the problem, which can play, with its speed and distance graphs.
import {h, s, svgFrom} from "./dom.js";
import {number} from "./markup.js";

const GRAPH = {width: 320, height: 170, left: 46, right: 12, top: 26, bottom: 38};
const CURVES = ["#0000c0", "#b00000", "#006000", "#8a5a00", "#900090", "#006a6a"];

// The smallest scale at which the letters in a drawing can still be read.
const LEAST = 0.72;

// Makes the drawing slide sideways in its pane instead of getting too small. style.css uses the
// least size on narrow screens only.
export function sized(svg, width, height, most) {
  // A small drawing is not blown up to fill the width.
  svg.style.maxWidth = `${width * most}px`;
  svg.style.setProperty("--least-width", `${width * LEAST}px`);
  svg.style.setProperty("--least-height", `${height * LEAST}px`);
}

export class PicturePanel {
  // With `hide` the picture gives nothing away: only what the question itself says is on it.
  // dress(svg) may change every drawing as it is put in place.
  constructor({engine, text, solution, hide = false, figures = 3, dress = () => {}}) {
    Object.assign(this, {engine, text, solution, hide, figures, dress});
    this.forces = !hide;
    this.time = 0;
    this.lit = [];
    this.playing = false;
    this.busy = false;
    this.again = false;
    this.place = h("div", {class: "drawing"});
    this.slides = h("p", {class: "quiet slides", hidden: true}, "Slide the picture sideways to see all of it.");
    this.node = h("figure", {class: "pane picture"}, this.place, this.slides);
    new ResizeObserver(() => this.reach()).observe(this.place);
    if (hide) {
      this.draw();
      return;
    }
    this.paint(solution.picture);
    this.node.append(this.controls());
  }

  paint(text) {
    const svg = svgFrom(text);
    // The engine's own title can hold the markup of a formula.
    const title = this.hide ? "Picture of the problem" : this.solution.headline;
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", title);
    svg.querySelector("title")?.replaceChildren(title);
    sized(svg, Number(svg.getAttribute("width")), Number(svg.getAttribute("height")), 1.3);
    this.place.replaceChildren(svg);
    this.dress(svg);
    this.reach();
  }

  // What can be slid has to be reached by keyboard too.
  reach() {
    const slides = this.place.scrollWidth > this.place.clientWidth + 1;
    if (slides === !this.slides.hidden) return;
    this.slides.hidden = !slides;
    const more = {tabindex: "0", role: "group", "aria-label": "Picture, slides sideways"};
    for (const [name, value] of Object.entries(more)) {
      if (slides) this.place.setAttribute(name, value);
      else this.place.removeAttribute(name);
    }
  }

  controls() {
    this.forceBox = h("input", {
      type: "checkbox",
      onchange: () => {
        this.forces = this.forceBox.checked;
        this.draw();
      },
    });
    this.forceBox.checked = this.forces;
    const row = h("div", {class: "picture-controls"});
    if (this.solution.duration > 0) row.append(this.timeControls());
    // Forces given in the question are always shown, so sometimes there is nothing to hide.
    const more = this.solution.bodies.some(({arrows}) => arrows.some(({kind}) => kind !== "applied"));
    if (more) row.append(h("label", {class: "check"}, this.forceBox, " Show forces"));
    if (!row.childElementCount) row.hidden = true;
    return row;
  }

  timeControls() {
    const {duration} = this.solution;
    this.playButton = h(
      "button",
      {type: "button", class: "button", onclick: () => (this.playing ? this.pause() : this.play())},
      "Play"
    );
    this.slider = h("input", {
      type: "range",
      min: 0,
      max: duration,
      step: duration / 200,
      value: 0,
      "aria-label": "Time",
      oninput: () => {
        this.pause();
        this.time = Number(this.slider.value);
        this.draw();
      },
    });
    this.readout = h("p", {class: "readout"});
    this.sayTime();
    return h(
      "div",
      {class: "player"},
      h("div", {class: "player-row"}, this.playButton, this.slider),
      this.readout
    );
  }

  light(bodies) {
    this.lit = bodies;
    this.draw();
  }

  play() {
    if (this.time >= this.solution.duration) this.time = 0;
    this.playing = true;
    this.playButton.textContent = "Pause";
    let last = performance.now();
    const turn = (now) => {
      if (!this.playing) return;
      if (!this.node.isConnected) return this.pause();
      this.time = Math.min(this.solution.duration, this.time + (now - last) / 1000);
      last = now;
      this.slider.value = this.time;
      this.draw();
      if (this.time >= this.solution.duration) this.pause();
      else requestAnimationFrame(turn);
    };
    requestAnimationFrame(turn);
  }

  pause() {
    this.playing = false;
    if (this.playButton) this.playButton.textContent = "Play";
  }

  // One frame at a time: what is asked for meanwhile is dropped, except the latest.
  async draw() {
    if (this.busy) {
      this.again = true;
      return;
    }
    this.busy = true;
    try {
      do {
        this.again = false;
        const found = await this.engine.call("tick", this.text, this.time, this.forces, this.lit, this.hide);
        await new Promise((done) => requestAnimationFrame(done));
        this.paint(found.svg);
        this.sayTime(found.moment);
      } while (this.again);
    } catch (error) {
      console.warn(error);
      this.pause();
    } finally {
      this.busy = false;
    }
  }

  sayTime(moment) {
    if (!this.readout) return;
    const time = `${this.time.toFixed(2)} s`;
    this.slider.setAttribute("aria-valuetext", `${this.time.toFixed(2)} seconds`);
    const rows = [];
    for (const [n, block] of (moment?.blocks ?? []).entries()) {
      const speed = number(Math.abs(block.v), this.figures);
      const far = number(Math.abs(block.x), this.figures);
      // Come back and gone past where it began.
      const past = block.x * (this.ways?.[n] ?? 0) < -1e-9 ? ", on the other side" : "";
      const words = `speed ${speed} m/s, ${far} m from the start${past}`;
      const same = rows.find((row) => row.words === words);
      if (same) same.names.push(block.name);
      else rows.push({names: [block.name], words});
    }
    const parts = rows.map(({names, words}) =>
      h("span", {}, rows.length > 1 ? `${joined(names)}: ${words}` : words)
    );
    this.readout.replaceChildren(h("strong", {}, time), ...parts);
    this.cursors?.forEach((move) => move(this.time));
  }

  // Speed and distance against time, drawn once.
  async graphs() {
    const found = await this.engine.call("graph", this.text);
    if (!found.times.length) return null;
    // Which way each block went first.
    this.ways = found.blocks.map(({x}) => Math.sign(x.find((value) => Math.abs(value) > 1e-9) ?? 0));
    this.cursors = [];
    return h(
      "div",
      {class: "graphs"},
      this.graph("Speed (m/s)", found, (block) => block.v.map(Math.abs)),
      this.graph("Distance from the start (m)", found, (block) => block.x.map(Math.abs))
    );
  }

  graph(title, {times, blocks}, values) {
    const curves = [];
    for (const block of blocks) {
      const points = values(block);
      const same = curves.find((curve) =>
        curve.points.every((value, n) => Math.abs(value - points[n]) < 1e-6 * (1 + Math.abs(value)))
      );
      if (same) same.names.push(block.name);
      else curves.push({names: [block.name], points});
    }
    const {width, height, left, right, top, bottom} = GRAPH;
    const end = times[times.length - 1];
    const marks = ticks(Math.max(...curves.flatMap((curve) => curve.points)));
    const greatest = marks[marks.length - 1];
    const x = (time) => left + (time / end) * (width - left - right);
    const y = (value) => height - bottom - (value / greatest) * (height - top - bottom);
    const svg = s("svg", {
      viewBox: `0 0 ${width} ${height}`,
      role: "img",
      "aria-label": `${title} against time, from 0 to ${number(end, 3)} seconds`,
    });
    svg.append(label(title, left - 38, 14, {"font-weight": "bold"}));
    for (const mark of marks) {
      svg.append(s("path", {d: `M${left} ${y(mark)} H${width - right}`, stroke: "#d0d0d0"}));
      svg.append(label(tidy(mark), left - 6, y(mark) + 4, {"text-anchor": "end"}));
    }
    for (const mark of ticks(end, true)) {
      svg.append(s("path", {d: `M${x(mark)} ${height - bottom} v4`, stroke: "#000"}));
      svg.append(label(tidy(mark), x(mark), height - bottom + 16, {"text-anchor": "middle"}));
    }
    svg.append(label("time (s)", width - right, height - 5, {"text-anchor": "end"}));
    svg.append(
      s("path", {d: `M${left} ${top} V${height - bottom} H${width - right}`, fill: "none", stroke: "#000"})
    );
    curves.forEach((curve, n) => {
      const colour = CURVES[n % CURVES.length];
      const d = curve.points
        .map((value, m) => `${m ? "L" : "M"}${x(times[m]).toFixed(1)} ${y(value).toFixed(1)}`)
        .join(" ");
      svg.append(s("path", {d, fill: "none", stroke: colour, "stroke-width": 2.2}));
      if (curves.length > 1) {
        const middle = Math.floor(times.length * (0.45 + 0.2 * n));
        svg.append(
          label(joined(curve.names), x(times[middle]), y(curve.points[middle]) - 6, {
            fill: colour,
            "font-weight": "bold",
          })
        );
      }
    });
    const cursor = s("path", {stroke: "#c04000", "stroke-width": 1.5, "stroke-dasharray": "4 3"});
    const move = (time) =>
      cursor.setAttribute("d", `M${x(Math.min(time, end)).toFixed(1)} ${top} V${height - bottom}`);
    move(this.time);
    this.cursors.push(move);
    svg.append(cursor);
    return h("div", {class: "pane"}, svg);
  }
}

export function joined(names) {
  return names.length < 2 ? names.join("") : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;
}

function label(text, x, y, more = {}) {
  return s("text", {x, y, "font-size": 12, ...more}, text);
}

function tidy(value) {
  return String(Number(value.toPrecision(6)));
}

// Round marks from 0 up to at least the greatest value, or `within` it for the time.
function ticks(greatest, within = false) {
  if (!(greatest > 0)) return [0, 1];
  const rough = greatest / 4;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 2.5, 5, 10].map((n) => n * power).find((n) => n >= rough * 0.999);
  const count = within ? Math.floor(greatest / step + 1e-6) : Math.ceil(greatest / step - 1e-6);
  return Array.from({length: count + 1}, (_, n) => n * step);
}
