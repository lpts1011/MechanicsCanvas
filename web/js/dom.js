// Small helpers for building the page. Text always goes in as text, never as HTML.

// h("p", {class: "quiet", onclick: f, hidden: true}, "text", node, ...)
export function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (name === "value") node.value = value;
    else node.setAttribute(name, value === true ? "" : String(value));
  }
  node.append(...children.flat().filter((child) => child !== null && child !== undefined));
  return node;
}

export function button(label, onclick, props = {}) {
  return h("button", {type: "button", class: "button", onclick, ...props}, label);
}

const SVG = "http://www.w3.org/2000/svg";

export function s(tag, props = {}, ...children) {
  const node = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(props)) node.setAttribute(name, String(value));
  node.append(...children);
  return node;
}

// The engine's drawings, which are SVG text.
export function svgFrom(text) {
  const parsed = new DOMParser().parseFromString(text, "image/svg+xml").documentElement;
  if (parsed.nodeName !== "svg") throw new Error("The drawing could not be read.");
  return document.importNode(parsed, true);
}

// Said by screen readers; nothing changes on screen.
export function announce(text) {
  const place = document.getElementById("announce");
  place.textContent = "";
  requestAnimationFrame(() => {
    place.textContent = text;
  });
}

export function focusOn(node) {
  if (!node) return;
  if (!node.matches("a, button, input, select, textarea, [tabindex]")) node.tabIndex = -1;
  node.focus({preventScroll: true});
}

// ----- Drawing the page anew under someone's hands ---------------------------------------------

const CONTROLS = "a, button, input, select, summary, [tabindex]";
const nameOf = (node) => node.getAttribute("aria-label") ?? node.textContent;

// Which control of `place` this is. The answer finds the same one again after a redraw.
export function finder(place, node) {
  const control = node?.closest(CONTROLS);
  if (!control || !place.contains(control)) return () => null;
  const {id, tagName} = control;
  if (id) return () => document.getElementById(id);
  const name = nameOf(control);
  const alike = () =>
    [...place.querySelectorAll(tagName)].filter((other) => !other.id && nameOf(other) === name);
  const n = alike().indexOf(control);
  return () => alike()[n] ?? null;
}

// Notes the focus, half-typed text, what is selected and what is folded open; the answer puts them back.
export function keepPlace(place) {
  const focused = place.contains(document.activeElement) ? document.activeElement : null;
  const find = finder(place, focused);
  const box = focused?.matches("input[type=text]") ? focused : null;
  const typed = box && box.value !== box.dataset.sent ? box.value : null;
  // Also when nothing is typed yet: the next key has to replace what is selected.
  const selected = box ? [box.selectionStart, box.selectionEnd] : null;
  const unfolded = [...place.querySelectorAll("details[open] > summary")].map((node) => finder(place, node));
  return () => {
    for (const again of unfolded) again()?.parentElement.setAttribute("open", "");
    const node = find();
    focusOn(node);
    if (!node || !selected) return;
    if (typed !== null) node.value = typed;
    node.setSelectionRange(...selected);
    if (typed !== null) node.dispatchEvent(new Event("input"));
  };
}

// Drawing anew between the press and the release of a button would lose the click.
let pressed = false;
addEventListener("pointerdown", () => (pressed = true), true);
for (const name of ["pointerup", "pointercancel"]) {
  addEventListener(name, () => setTimeout(() => (pressed = false)), true);
}

export async function released() {
  for (let n = 0; pressed && n < 100; n += 1) await new Promise((done) => setTimeout(done, 20));
}

export function calm() {
  return matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export function scrollTo(node, behavior = calm() ? "auto" : "smooth") {
  node.scrollIntoView({block: "start", behavior});
}

export async function copy(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    // Older browsers, or no permission.
    const box = h("textarea", {class: "sr", value: text});
    document.body.append(box);
    box.select();
    const done = document.execCommand("copy");
    box.remove();
    return done;
  }
}
