// Lines of working as HTML: "⟦a|b⟧" is a fraction and "f_A" a subscript.
// build.py does the same for the static pages; tests/pages.spec.js compares the two.
import {h} from "./dom.js";

const ESCAPES = {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#x27;"};
const FRACTION = /⟦([^⟦⟧|]*)\|([^⟦⟧|]*)⟧/g;
const SUBSCRIPT = /([\p{L}\p{N}_])_([\p{L}\p{N}_]+)/gu;
// The ready-made small digits of m₁ are hardly readable in many fonts.
const SMALL = /[₀-₉]+/g;
// A number stays on one line with its unit.
const UNIT = /(\d) (m\/s²|m\/s|N\/m|N|kg|cm|m|s)(?![\p{L}\p{N}_/])/gu;
const digits = (small) => [...small].map((sign) => "₀₁₂₃₄₅₆₇₈₉".indexOf(sign)).join("");

export function escape(text) {
  return String(text).replace(/[&<>"']/g, (sign) => ESCAPES[sign]);
}

function grouped(part) {
  if (!part.replace(/<[^>]*>/g, "").includes(" ")) return part;
  return `<span class="sr">(</span>${part}<span class="sr">)</span>`;
}

export function toHtml(line) {
  let text = escape(line)
    .replace(UNIT, "$1\u00a0$2")
    .replace(SUBSCRIPT, "$1<sub>$2</sub>")
    .replace(SMALL, (small) => `<sub>${digits(small)}</sub>`);
  let before;
  do {
    before = text;
    text = text.replace(
      FRACTION,
      (_, above, below) =>
        `<span class="frac"><span class="num">${grouped(above)}</span>` +
        `<span class="sr">/</span><span class="den">${grouped(below)}</span></span>`
    );
  } while (text !== before);
  return text;
}

// An element holding one line. toHtml has escaped everything that is not its own markup.
export function line(tag, text, props = {}) {
  const node = h(tag, props);
  node.innerHTML = toHtml(text);
  return node;
}

// Lines that are mostly formula stand out from the sentences. build.py decides in the same way.
const words = (text) =>
  (text.match(/[\p{L}_]{3,}/gu) ?? []).filter((run) => !/_|^(sin|cos|tan)$/.test(run)).length;

export function isEquation(text) {
  return text.includes(" = ") && words(text) <= 4;
}

// A line of working as [kind, text]: a formula at the end of a sentence gets a line of its own.
export function pieces(text) {
  if (text.startsWith("Common mistake:")) return [["mistake", text]];
  const colon = text.indexOf(": ");
  if (colon >= 0) {
    const [before, after] = [text.slice(0, colon), text.slice(colon + 2)];
    if (isEquation(after) && words(before) > 3) return [["", `${before}:`], ["equation", after]];
  }
  return [[isEquation(text) ? "equation" : "", text]];
}

// The sign between a symbol and its answer, which can also be a range.
export function relation(text) {
  if (/^at (least|most)/.test(text)) return ":";
  return text.includes(" to ") ? "from" : "=";
}

// "33.94" -> "33.9": for the few numbers that arrive as numbers.
export function number(value, figures = 3) {
  if (!Number.isFinite(value)) return "∞";
  if (Math.abs(value) < 1e-9) return "0";
  const size = Math.floor(Math.log10(Math.abs(Number(value.toPrecision(figures)))));
  return value.toFixed(Math.max(0, figures - 1 - size)).replace("-", "−");
}
