// "Let me try first": draw the forces, decide whether it slides, then work it out step by step.
import {button, focusOn, h, scrollTo} from "./dom.js";
import {Diagram} from "./diagram.js";
import {line} from "./markup.js";
import {PicturePanel, sized} from "./picture.js";
import {anotherButton, frictionCheck, knownFriction, stepLines} from "./solution.js";

// What has to be decided before the work can start, if anything: the choices, which of them is
// right, and what shows it.
function decision(solution, figures) {
  const friction = knownFriction(solution);
  // "Just about to slip" is given in the question then; there is nothing to decide.
  if (friction && Math.abs(friction.needed - friction.available) > 1e-9 * (1 + friction.available)) {
    return {
      title: "Does it slide?",
      words: "Suppose nothing slides. How much friction would that take, and how much can there be at most?",
      choices: ["It stays at rest", "It slides"],
      right: friction.holds ? 0 : 1,
      reason: () => frictionCheck(friction, figures),
    };
  }
  return stacked(solution);
}

// One block on another. The boxes for the answers would tell whether they move together.
function stacked({steps, answers}) {
  const lines = steps.find(({title}) => title === "Suppose they move together")?.lines;
  if (!lines) return null;
  const verdict = /so (they do move together|the upper block slips|nothing moves)/;
  const rough = steps[0].lines.some((words) => words.startsWith("Friction with the floor"));
  const apart = answers.some(({symbol}) => symbol === "a_2");
  const still = answers.some(({symbol, text}) => symbol === "a" && /^0 /.test(text));
  const reason = lines.find((words) => verdict.test(words));
  return {
    title: "Do they move together?",
    words:
      "Suppose they do, and find their common acceleration. How much friction between the blocks " +
      "would that take, and how much can there be at most?" +
      (rough ? " Ask first whether the pull is enough to move them at all." : ""),
    choices: ["They move together", "The upper block slips", ...(rough ? ["Nothing moves"] : [])],
    right: apart ? 1 : still ? 2 : 0,
    reason: () => (reason ? line("p", `${/[≤>]/.test(reason) ? "Friction needed and available: " : ""}${reason}`) : ""),
  };
}

// The page prints the unit beside the box, so a bare number has it.
export function withUnit(typed, unit) {
  const bare = /^(?:[^=≈]*[=≈])?[\s\d.,+\-−–*×·^/()eE⁻⁰¹²³⁴-⁹]+$/.test(typed);
  return unit && bare ? `${typed.trim()} ${unit}` : typed;
}

export function renderTry(app) {
  const {engine, state, settings} = app;
  const {solution, text, progress} = state;
  const figures = Number(settings.figures);
  const deciding = decision(solution, figures);
  progress.stage ??= 0;
  progress.bodies ??= [];
  progress.answers ??= {};
  progress.steps ??= {};

  const picture = new PicturePanel({
    engine,
    text,
    solution,
    hide: true,
    figures,
    dress: crop,
  });

  const whole = () => app.go({...state, tryFirst: false});
  const stages = [drawStage()];
  if (deciding) stages.push(decideStage(stages.length + 1));
  stages.push(workStage(stages.length + 1));
  stages.forEach((stage, n) => (stage.hidden = n > progress.stage));
  // Where someone who comes back goes on.
  const heading = stages[Math.min(progress.stage, stages.length - 1)].querySelector("h2");

  function next(from) {
    const n = stages.indexOf(from) + 1;
    const stage = stages[n];
    stage.hidden = false;
    progress.stage = Math.max(progress.stage, n);
    app.remember();
    const title = stage.querySelector("h2");
    focusOn(title);
    scrollTo(stage);
  }

  // ----- Draw the forces ---------------------------------------------------------------------

  function drawStage() {
    const {bodies} = solution;
    const done = new Set(bodies.map((_, n) => n).filter((n) => progress.bodies[n]?.done));
    const place = h("div", {});
    const onward = h("p", {class: "actions"});
    const stage = h("section", {class: "stage"});
    const diagrams = bodies.map(
      (body, n) =>
        new Diagram({engine, text, body, oncomplete: () => finished(n), onchange: () => keep(n)})
    );
    const names = bodies.map((body) => (bodies.length > 1 ? `Forces on ${body.name}` : body.name));
    const tabs = names.map((name, n) =>
      h("button", {type: "button", class: "tab", "aria-pressed": "false", onclick: () => show(n)}, named(n))
    );

    function named(n) {
      return done.has(n) ? `${names[n]} ✓` : names[n];
    }

    function keep(n) {
      progress.bodies[n] = {...diagrams[n].memory(), done: done.has(n)};
      app.remember();
    }

    function show(n) {
      progress.body = n;
      app.remember();
      place.replaceChildren(diagrams[n].node);
      tabs.forEach((tab, m) => tab.setAttribute("aria-pressed", String(m === n)));
      if (bodies.length > 1) onward.replaceChildren(...onwards(n));
    }

    function onwards(n) {
      const open = bodies.findIndex((_, m) => m !== n && !done.has(m));
      if (done.has(n) && open >= 0) {
        return [button(`Next: ${names[open].toLowerCase()}`, () => show(open), {class: "button primary"})];
      }
      return ends();
    }

    function ends() {
      if (done.size === bodies.length) {
        return [button("Go on", () => next(stage), {class: "button primary"})];
      }
      return [button("Skip the drawing", () => next(stage), {class: "link"})];
    }

    function finished(n) {
      done.add(n);
      keep(n);
      tabs[n].textContent = named(n);
      onward.replaceChildren(...onwards(n));
    }

    stage.append(
      h("h2", {tabindex: "-1"}, "1. Draw the forces"),
      h(
        "p",
        {},
        "Add every force that acts on the body, also the ones given in the question. Then turn each " +
          "arrow until it points the right way. Only the directions are marked, not the lengths."
      ),
      ...(bodies.length > 1 ? [h("div", {class: "tabs"}, tabs)] : []),
      place,
      onward
    );
    const open = diagrams[progress.body] ? progress.body : 0;
    show(open);
    onward.replaceChildren(...(done.has(open) ? onwards(open) : ends()));
    diagrams.forEach((diagram, n) => progress.bodies[n] && diagram.restore(progress.bodies[n]));
    return stage;
  }

  // ----- Decide ------------------------------------------------------------------------------

  function decideStage(n) {
    const reason = h("div", {role: "status"});
    const stage = h("section", {class: "stage"});
    const choices = deciding.choices.map((words, m) => button(words, () => choose(m)));
    function choose(chosen) {
      const right = chosen === deciding.right;
      progress.decided = chosen;
      app.remember();
      choices.forEach((choice, m) => {
        choice.setAttribute("aria-pressed", String(m === chosen));
        choice.disabled = true;
      });
      reason.append(
        h("p", {class: right ? "remark right" : "remark wrong"}, right ? "✓ Right." : "✗ Not this time."),
        deciding.reason(),
        h("p", {class: "actions"}, button("Go on", () => next(stage), {class: "button primary"}))
      );
    }
    stage.append(
      h("h2", {tabindex: "-1"}, `${n}. ${deciding.title}`),
      h("p", {}, deciding.words),
      h("p", {class: "actions"}, choices),
      reason
    );
    if (choices[progress.decided]) choose(progress.decided);
    return stage;
  }

  // ----- Work it out -------------------------------------------------------------------------

  function workStage(n) {
    const asked = solution.answers
      .map((answer, index) => ({answer, index}))
      .filter(({answer}) => answer.asked);
    const typed = asked.filter(({answer}) => answer.number);
    const right = new Set();
    const finish = h("div", {role: "status"});

    function answerBox({answer, index}) {
      const input = h("input", {
        type: "text",
        id: `answer-${index}`,
        autocomplete: "off",
        inputmode: "text",
        "aria-describedby": `remark-${index}`,
      });
      const remark = h("p", {id: `remark-${index}`, class: "remark", role: "status"});
      const keep = (checked) => {
        progress.answers[index] = {typed: input.value, checked};
        app.remember();
      };
      input.addEventListener("input", () => keep(false));
      const mark = async () => {
        keep(true);
        try {
          const words = withUnit(input.value, answer.unit);
          const marked = await engine.call("check_answer", text, index, words);
          remark.className = marked.ok ? "remark right" : "remark wrong";
          const verdict = marked.text || (marked.ok ? "Right." : "Not right yet.");
          remark.replaceChildren(marked.ok ? "✓ " : "✗ ", line("span", verdict));
          if (marked.ok) right.add(index);
          else right.delete(index);
          if (right.size === typed.length) congratulate();
        } catch (error) {
          remark.textContent = error.message;
        }
      };
      const submit = (event) => {
        event.preventDefault();
        if (input.value.trim()) mark();
        else input.focus();
      };
      const before = progress.answers[index];
      if (before) {
        input.value = before.typed;
        if (before.checked) mark();
      }
      const label = h("label", {for: `answer-${index}`});
      label.append(line("span", answer.name), " ", line("strong", answer.symbol), " =");
      return h(
        "form",
        {class: "answer-box", onsubmit: submit},
        label,
        h(
          "span",
          {class: "entry"},
          input,
          answer.unit ? h("span", {class: "unit"}, answer.unit) : null,
          h("button", {class: "button"}, "Check")
        ),
        remark
      );
    }

    function congratulate() {
      if (finish.childElementCount) return;
      finish.append(
        h("p", {class: "remark right"}, "✓ That is everything the question asks for."),
        h(
          "p",
          {class: "actions"},
          anotherButton(app),
          button("Compare with the whole solution", whole)
        )
      );
    }

    // Numbered as in the whole solution, because the remarks on an answer mention the numbers.
    const steps = solution.steps
      .map((step, m) => ({step, m}))
      .filter(({step}) => step.kind !== "forces");
    return h(
      "section",
      {class: "stage"},
      h("h2", {tabindex: "-1"}, `${n}. Work it out`),
      typed.length
        ? typed.map(answerBox)
        : h(
            "p",
            {},
            "The answer here is a formula or a range. Work it out on paper, then open the steps to compare."
          ),
      finish,
      h("h3", {}, "Stuck? Open one step at a time"),
      h("ol", {class: "steps closed"}, steps.map(({step, m}) => closedStep(step, m)))
    );
  }

  function closedStep(step, n) {
    const place = h("div", {role: "status"});
    const actions = h("p", {class: "actions"});
    const item = h("li", {class: "step"}, line("h3", ""), place, actions);
    item.firstChild.append(h("span", {class: "number"}, String(n + 1)), line("span", step.title));
    const open = (what) => {
      progress.steps[n] = what;
      app.remember();
      if (what === "hint") {
        hint.remove();
        place.append(line("p", step.hint, {class: "hint"}));
      } else {
        actions.remove();
        place.append(stepLines(step));
      }
    };
    const show = button("Show this step", () => {
      open("step");
      item.classList.add("chosen");
      picture.light(step.bodies);
    });
    const hint = button("Hint", () => {
      open("hint");
      show.focus({preventScroll: true});
    });
    actions.append(...(step.hint ? [hint, show] : [show]));
    if (progress.steps[n]) open(progress.steps[n]);
    return item;
  }

  const node = h(
    "div",
    {class: "solution trying"},
    h(
      "div",
      {class: "side"},
      picture.node,
      h("p", {class: "actions"}, button("Show the whole solution", whole, {id: "whole"}))
    ),
    h("div", {class: "working"}, stages)
  );
  return {node, heading};
}

// Without forces the drawing needs less room.
function crop(svg) {
  const {x, y, width, height} = svg.getBBox();
  if (!width || !height) return;
  svg.setAttribute("viewBox", [x - 8, y - 8, width + 16, height + 16].join(" "));
  // Not much larger than everywhere else.
  sized(svg, width + 16, height + 16, 1.25);
}
