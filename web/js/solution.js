// The worked solution: answers, picture beside the steps, diagrams and all other values.
import {announce, button, copy, h, s, svgFrom} from "./dom.js";
import {address} from "./links.js";
import {line, number, pieces, relation} from "./markup.js";
import {PicturePanel} from "./picture.js";

export function answerItem(answer) {
  const value = h("span", {class: "value"});
  value.append(line("span", answer.symbol), ` ${relation(answer.text)} `, line("strong", answer.text));
  return h(
    "li",
    {class: "answer"},
    value,
    answer.detail ? line("span", answer.detail, {class: "detail"}) : null,
    line("span", answer.name, {class: "name"})
  );
}

// In letters, or without a mass, the engine's sizes of friction are only samples.
export function knownFriction({friction, letters}) {
  return letters ? null : friction;
}

// How much friction it takes to stay at rest, beside how much there can be.
export function frictionCheck(friction, figures) {
  const most = Math.max(friction.needed, friction.available) || 1;
  const bar = (words, value, colour) => {
    const width = Math.max(1, (value / most) * 100);
    return h(
      "div",
      {class: "bar"},
      h("span", {class: "bar-name"}, words),
      s(
        "svg",
        {viewBox: "0 0 100 10", preserveAspectRatio: "none", "aria-hidden": "true"},
        s("rect", {width, height: 10, fill: colour})
      ),
      h("span", {class: "bar-value"}, `${number(value, figures)} N`)
    );
  };
  return h(
    "div",
    {class: "friction pane"},
    h("h3", {}, "Friction: needed and available"),
    bar("Needed", friction.needed, "#c00000"),
    bar("At most", friction.available, "#707070"),
    h("p", {}, frictionSentence(friction, figures))
  );
}

export function frictionSentence({needed, available, holds}, figures) {
  const [need, most] = [needed, available].map((value) => `${number(value, figures)} N`);
  if (Math.abs(needed - available) < 1e-9 * Math.max(needed, available)) {
    return `Friction is at its greatest, ${most}. Any more and it would slip.`;
  }
  return holds
    ? `Staying at rest takes ${need} of friction and up to ${most} is there, so friction holds.`
    : `Staying at rest would take ${need} of friction but there is only ${most}, so it slides.`;
}

function stepItem(step, n, onchoose) {
  const title = h("h3", {});
  title.append(
    h(
      "button",
      {type: "button", class: "step-title", "aria-pressed": "false", onclick: () => onchoose(n)},
      h("span", {class: "number"}, String(n + 1)),
      line("span", step.title)
    )
  );
  return h("li", {class: "step"}, title, stepLines(step));
}

export function stepLines(step) {
  return h(
    "div",
    {class: "lines"},
    step.lines.flatMap(pieces).map(([kind, text]) => line("p", text, {class: kind || null}))
  );
}

export function otherValues(answers) {
  const rest = answers.filter((answer) => !answer.asked);
  if (!rest.length) return null;
  const rows = rest.map((answer) => {
    const cell = h("td", {});
    cell.append(line("span", answer.symbol), `\u00a0${relation(answer.text)}\u00a0`, line("span", answer.text));
    return h(
      "tr",
      {},
      line("th", answer.name, {scope: "row"}),
      cell,
      line("td", answer.detail)
    );
  });
  return h(
    "section",
    {},
    h("h2", {}, "Other values"),
    h("table", {class: "values"}, h("tbody", {}, rows))
  );
}

// Answers a click on a button in the button itself, for a moment.
function say(target, words) {
  target.dataset.usual ??= target.textContent;
  target.textContent = words;
  announce(words);
  setTimeout(() => {
    target.textContent = target.dataset.usual;
  }, 2000);
}

export async function copyLink(event, state) {
  const target = event.currentTarget;
  say(target, (await copy(address(state))) ? "Link copied" : "Copying is blocked here");
}

// Left out for a problem in letters, which has no numbers to change.
export function anotherButton(app) {
  const {engine, state} = app;
  const make = button(
    "Another one like this",
    async (event) => {
      const target = event.currentTarget;
      if (!(await app.another())) say(target, "No other one was found");
    },
    {class: "button primary", hidden: state.solution.letters}
  );
  if (state.solution.letters) {
    engine.call("practise", state.text, 1).then(
      (found) => (make.hidden = !found.ok),
      (error) => console.warn(error)
    );
  }
  return make;
}

export function renderSolution(app) {
  const {engine, state, settings} = app;
  const {solution, text, question} = state;
  const figures = Number(settings.figures);
  const friction = knownFriction(solution);
  const asked = solution.answers.filter((answer) => answer.asked);
  const picture = new PicturePanel({engine, text, solution, figures});

  const items = solution.steps.map((step, n) => stepItem(step, n, choose));
  let chosen = -1;
  function choose(n) {
    chosen = chosen === n ? -1 : n;
    items.forEach((item, m) => {
      item.classList.toggle("chosen", m === chosen);
      item.querySelector("button").setAttribute("aria-pressed", String(m === chosen));
    });
    picture.light(chosen < 0 ? [] : solution.steps[chosen].bodies);
  }

  // Fetched beforehand: some browsers only allow copying straight after the click.
  let plain = "";
  const fetching = engine.call("as_text", text, question).then((found) => (plain = found));
  fetching.catch((error) => console.warn(error));

  const graphs = h("div", {});
  if (solution.duration > 0) {
    picture.graphs().then(
      (found) => found && graphs.append(h("h2", {class: "gap"}, "Motion"), found),
      (error) => console.warn(error)
    );
  }

  const heading = h("h2", {tabindex: "-1"}, "Answer");
  const node = h(
    "div",
    {class: "solution"},
    h(
      "section",
      {class: "result"},
      heading,
      asked.length ? h("ul", {class: "answers"}, asked.map(answerItem)) : null,
      line("p", `${solution.headline}.`, {class: "headline"}),
      h(
        "p",
        {class: "quiet checked"},
        ...(solution.bodies.every((body) => body.shape === "point")
          ? ["Checked: all the forces were added up once more."]
          : [
              "Checked: the forces on every body add up to its ",
              h("span", {class: "together"}, h("i", {}, "m a"), "."),
            ])
      ),
      h("p", {class: "actions"}, button("Let me try it myself", () => app.go({...state, tryFirst: true})))
    ),
    h(
      "div",
      {class: "side"},
      picture.node,
      friction ? frictionCheck(friction, figures) : null
    ),
    h("section", {class: "working"}, h("h2", {}, "Working"), h("ol", {class: "steps"}, items), graphs),
    h(
      "section",
      {class: "across"},
      h("h2", {}, "Free-body diagrams"),
      h(
        "div",
        {class: "diagrams"},
        solution.bodies.map((body) => h("figure", {class: "pane"}, svgFrom(body.svg)))
      ),
      otherValues(solution.answers)
    ),
    h(
      "section",
      {class: "across next"},
      h("h2", {}, "What next?"),
      h(
        "div",
        {class: "actions"},
        anotherButton(app),
        button("Copy link", (event) => copyLink(event, {text, question})),
        button("Copy as text", async (event) => {
          const target = event.currentTarget;
          if (!plain) await fetching;
          say(target, (await copy(plain)) ? "Text copied" : "Copying is blocked here");
        }),
        button("Print / save as PDF", () => window.print())
      ),
      h(
        "p",
        {class: "quiet"},
        "For teachers: ",
        button(
          "Copy link that starts with trying",
          (event) => copyLink(event, {text, question, tryFirst: true}),
          {class: "link"}
        )
      )
    )
  );
  return {node, heading};
}
