// The question with what was understood, how it was read, its parts, and its numbers in boxes.
import {button, h} from "./dom.js";
import {gOf} from "./links.js";
import {line} from "./markup.js";

// The text with the understood words underlined. Python counts whole characters, so do we.
export function understood(text, facts) {
  const letters = Array.from(text);
  const place = h("p", {class: "words"});
  let at = 0;
  for (const fact of [...facts].sort((a, b) => a.start - b.start)) {
    if (fact.start < at || fact.end <= fact.start) continue;
    place.append(
      letters.slice(at, fact.start).join(""),
      h("span", {class: "fact", title: fact.means}, letters.slice(fact.start, fact.end).join(""))
    );
    at = fact.end;
  }
  place.append(letters.slice(at).join(""));
  return place;
}

export function meanings(facts) {
  if (!facts.length) return null;
  return h("ul", {class: "facts"}, facts.map((fact) => line("li", fact.means)));
}

// What was assumed or not read. Some of it holds for the first part only.
export function notesOf({reading, text}) {
  if (!reading) return [];
  const first = text === reading.text || !reading.others.some((part) => part.text === text);
  return first ? reading.notes : reading.notes.filter((note) => !reading.own_notes.includes(note));
}

// Always in sight, right under the question.
function pleaseCheck(...content) {
  return h("div", {class: "notes"}, h("p", {}, h("strong", {}, "Please check")), ...content);
}

// The way back to the question in words, when this is no longer its problem.
function wayBack(app) {
  const {question, text, linked} = app.state.original;
  // It could not be read, so there is nothing to go back to; the text itself is still kept.
  if (!linked && !text) return null;
  if (!linked) {
    return h(
      "p",
      {class: "way-back"},
      "You changed the problem in your question. ",
      button("Back to your question", () => app.back(), {class: "link"})
    );
  }
  return pleaseCheck(
    h(
      "p",
      {},
      text
        ? "This link came with a question that is now read as a different problem, so the solution " +
            "below does not answer it: "
        : "This link came with a question that I cannot read, so I cannot tell whether it is the " +
            "problem above: ",
      h("q", {}, question)
    ),
    text
      ? h("p", {class: "actions"}, button("Solve the question as it is read now", () => app.back()))
      : null
  );
}

// Links and old problems keep their own g, whatever is chosen in Settings.
function otherG({text, solution}, chosen) {
  const own = gOf(text);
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

// The problem that is solved below, said again by the app: a wrong reading shows at once.
function inOtherWords(words) {
  return h("div", {class: "reading"}, h("p", {}, h("strong", {}, "I read this as: ")), line("p", words));
}

export function renderQuestion(app) {
  const {state} = app;
  const {solution, reading, question, text} = state;
  const notes = notesOf(state);

  const words = question
    ? understood(question, reading?.facts ?? [])
    : line("p", solution.words, {class: "words"});
  const facts = question && reading?.facts.length ? reading.facts : [];

  const parts = [];
  if (reading?.others.length) {
    parts.push(
      h(
        "div",
        {class: "tabs", role: "group", "aria-label": "Parts of the question"},
        [reading, ...reading.others].map((part) =>
          h(
            "button",
            {
              type: "button",
              class: "tab",
              "aria-pressed": String(part.text === text),
              onclick: () => part.text !== text && app.go({...state, text: part.text}),
            },
            part.name
          )
        )
      )
    );
  }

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
    h("summary", {id: "edit-text"}, question ? "Edit it as text" : "Edit as text"),
    h(
      "form",
      {
        onsubmit: (event) => {
          event.preventDefault();
          if (exact.value === text) putBack(app, exact);
          else app.changeText(exact.value, (message) => fail(app, exact, message));
        },
      },
      h("label", {for: "exact"}, "The problem in the short exact way"),
      h("div", {class: "entry"}, exact, h("button", {class: "button"}, "Solve"))
    )
  );

  return h(
    "section",
    {class: "panel question"},
    h("h1", {}, question ? "Your question" : "The problem"),
    words,
    question ? inOtherWords(solution.words) : null,
    state.original ? wayBack(app) : null,
    notes.length ? pleaseCheck(h("ul", {}, notes.map((note) => line("li", note)))) : null,
    facts.length
      ? h("details", {class: "meanings"}, h("summary", {}, "What I understood"), meanings(facts))
      : null,
    parts,
    solution.fields.length ? numbers(app) : null,
    h("div", {class: "problem-message", role: "alert"}),
    otherG(state, app.settings.g),
    h(
      "div",
      {class: "question-tools"},
      question ? h("span", {}, "Not what you meant?") : null,
      button("Change the question", () => app.editQuestion()),
      editor
    )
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
  const {state} = app;
  const {solution} = state;
  // While someone is trying, the search would do the work for them.
  const canFind = solution.canFind && !state.tryFirst;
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
      const find = canFind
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
  if (canFind) {
    legend.append(
      " Press ",
      h("span", {class: "sample", "aria-hidden": "true"}, "?"),
      h("span", {class: "sr"}, "“Find a value”"),
      " to find which number gives a result you want."
    );
  }
  return h("div", {}, boxes, legend);
}
