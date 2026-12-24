// The numbers of the problem in boxes, and the problem in words.
import {button, h} from "./dom.js";
import {line} from "./markup.js";

// Links and typed problems keep their own g, whatever is chosen in Settings.
function otherG({text, solution}, chosen) {
  const own = /;\s*g = ([\d.]+)/.exec(text)?.[1] ?? "9.8";
  if (Number(own) === Number(chosen)) return null;
  // Not every problem needs it.
  const number = new RegExp(`(?<![\\d.])${own.replace(".", "\\.")}(?![\\d.]*\\d)`);
  if (!solution.steps.some((step) => step.lines.some((words) => number.test(words)))) return null;
  return h(
    "p",
    {class: "quiet other-g"},
    `This problem uses g = ${own} m/s². In Settings you chose ${chosen} m/s².`
  );
}

export function renderQuestion(app) {
  const {solution, notes, text} = app.state;

  const exact = h("input", {
    type: "text",
    id: "exact",
    value: text,
    autocomplete: "off",
    spellcheck: "false",
    "data-sent": text,
  });
  exact.addEventListener("input", () => app.markStale(exact.value !== text));
  const editor = h(
    "details",
    {class: "exact"},
    h("summary", {id: "edit-text"}, "Edit as text"),
    h(
      "form",
      {
        onsubmit: (event) => {
          event.preventDefault();
          if (exact.value === text) putBack(app, exact);
          else app.changeText(exact.value, (message) => fail(app, exact, message));
        },
      },
      h("label", {for: "exact"}, "The problem in the short form"),
      h("div", {class: "entry"}, exact, h("button", {class: "button"}, "Solve"))
    )
  );

  return h(
    "section",
    {class: "panel question"},
    h("h1", {}, "Put in your numbers"),
    numbers(app),
    h("div", {class: "problem-message", role: "alert"}),
    h("p", {class: "now"}, "The problem is now this. Does it say what your question says?"),
    line("p", solution.words, {class: "words"}),
    // What was assumed or converted, always in sight.
    notes.length
      ? h(
          "div",
          {class: "notes"},
          h("p", {}, h("strong", {}, "Please check")),
          h("ul", {}, notes.map((note) => line("li", note)))
        )
      : null,
    otherG(app.state, app.settings.g),
    h("div", {class: "question-tools"}, button("Another set-up", () => app.toStart()), editor)
  );
}

// Why a change gives no problem that can be solved, instead of the solution. The page may have
// been drawn anew since the change was made, so the box is looked up.
function fail(app, {id}, message) {
  app.hideSolution();
  document.querySelector(".problem-message").replaceChildren(
    h("p", {}, message),
    h(
      "p",
      {class: "actions"},
      button("Put it back", () => {
        const input = document.getElementById(id);
        putBack(app, input);
        input.focus({preventScroll: true});
      })
    )
  );
}

// The box says again what is solved below.
function putBack(app, input) {
  const {text, solution} = app.state;
  input.value = input.id === "exact" ? text : solution.fields[input.dataset.n].value;
  input.dataset.sent = input.value;
  document.querySelector(".problem-message").replaceChildren();
  app.showSolution();
}

// Every number in a box of its own; a new value is solved on Enter or on leaving the box.
function numbers(app) {
  const {solution, tryFirst} = app.state;
  // While someone is trying, the search would do the work for them.
  const canFind = ({find}) => find && solution.canFind && !tryFirst;
  const boxes = h(
    "div",
    {class: "fields", role: "group", "aria-label": "Numbers you can change"},
    solution.fields.map((field, n) => {
      const id = `field-${n}`;
      const name = field.block ? `${field.block}: ${field.label}` : field.label;
      const input = h("input", {
        type: "text",
        id,
        value: field.value,
        autocomplete: "off",
        size: Math.max(4, field.value.length + 1),
        "data-n": n,
        "data-sent": field.value,
      });
      input.addEventListener("input", () => {
        delete input.dataset.sent;
        app.markStale(input.value !== field.value);
      });
      // What was typed is sent once, however the box is left. Text that was typed before the page
      // was drawn anew gives no "change", and looking at another window is not leaving.
      const send = () => {
        const value = input.value.trim();
        if (app.drawing || value === input.dataset.sent) return;
        input.dataset.sent = value;
        app.changeNumber(n, value, {
          onfail: (message) => fail(app, input, message),
          onsame: () => putBack(app, document.getElementById(id)),
        });
      };
      input.addEventListener("change", send);
      input.addEventListener("blur", () => document.hasFocus() && send());
      input.addEventListener("keydown", (event) => event.key === "Enter" && send());
      const find = canFind(field)
        ? h(
            "button",
            {
              type: "button",
              class: "button small",
              title: `Which ${field.label} gives the result I want?`,
              "aria-label": `Find a value for ${name}`,
              "aria-haspopup": "dialog",
              onclick: () => app.findValue(field, name),
            },
            "?"
          )
        : null;
      return h(
        "div",
        {class: "field"},
        h("label", {for: id}, name),
        h("span", {class: "entry"}, input, field.unit ? h("span", {class: "unit"}, field.unit) : null, find)
      );
    })
  );
  const legend = h("p", {class: "legend quiet"}, "Type another number and press Enter to solve it again.");
  if (solution.fields.some(canFind)) {
    legend.append(
      " Press ",
      h("span", {class: "sample", "aria-hidden": "true"}, "?"),
      h("span", {class: "sr"}, "“Find a value”"),
      " to find which number gives a result you want."
    );
  }
  return h("div", {}, boxes, legend);
}
