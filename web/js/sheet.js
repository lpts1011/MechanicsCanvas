// What gets printed: the question, the picture, the diagrams, the steps and the answers, or a
// worksheet with empty diagrams while someone is still trying.
import {h, svgFrom} from "./dom.js";
import {line} from "./markup.js";
import {notesOf} from "./question.js";
import {answerItem, stepLines} from "./solution.js";

export function fillSheet(state) {
  const {solution, question, tryFirst, blankPicture} = state;
  const place = document.getElementById("sheet");
  const words = question || solution.words;
  const drawing = (text) => h("figure", {}, svgFrom(text));
  const asked = solution.answers.filter((answer) => answer.asked);
  place.replaceChildren(
    h("h1", {}, "Question"),
    line("p", words, {class: "words"}),
    ...notesOf(state).map((note) => line("p", note, {class: "sheet-note"})),
    h(
      "div",
      {class: "sheet-drawings"},
      drawing(tryFirst ? blankPicture : solution.picture),
      ...solution.bodies.map((body) => drawing(tryFirst ? body.blank : body.svg))
    )
  );
  if (tryFirst) {
    place.append(
      h("h2", {}, "Answers"),
      ...asked.map((answer) => {
        const row = h("p", {class: "blank-answer"});
        row.append(line("span", `${answer.name}: ${answer.symbol} =`));
        return row;
      })
    );
    return;
  }
  place.append(
    h("h2", {}, "Working"),
    h(
      "ol",
      {class: "sheet-steps"},
      solution.steps.map((step) => h("li", {}, line("h3", step.title), stepLines(step)))
    ),
    h("section", {}, h("h2", {}, "Answer"), h("ul", {class: "answers"}, asked.map(answerItem)))
  );
}
