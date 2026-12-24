// "Find a value": which mass, angle, friction or force gives the result you want?
import {button, h} from "./dom.js";
import {line} from "./markup.js";

const UNITS = {acceleration: "m/s²", tension: "N", stretch: "m"};

export async function openFind(app, field, name) {
  const {engine, state} = app;
  const dialog = document.getElementById("find");
  const body = document.getElementById("find-body");
  const {wants} = await engine.call("wants", state.text);

  const choice = h(
    "select",
    {id: "find-want"},
    wants.map((want, n) => h("option", {value: String(n)}, want.name.replace("_", " ")))
  );
  const target = h("input", {type: "text", id: "find-target", autocomplete: "off", size: 7});
  const unit = h("span", {class: "unit"});
  const entry = h(
    "p",
    {},
    h("label", {for: "find-target"}, "Its value "),
    h("span", {class: "entry"}, target, unit)
  );
  const result = h("div", {role: "status"});
  const adapt = () => {
    const {quantity} = wants[choice.value];
    entry.hidden = !(quantity in UNITS);
    unit.textContent = UNITS[quantity] ?? "";
    result.replaceChildren();
  };
  choice.addEventListener("change", adapt);
  adapt();

  async function search(event) {
    event.preventDefault();
    const {quantity, link} = wants[choice.value];
    if (!entry.hidden && !target.value.trim()) {
      target.focus();
      return;
    }
    try {
      const found = await engine.call("find", state.text, field.slot, quantity, link, target.value);
      if (!found.ok) {
        result.replaceChildren(h("p", {class: "remark wrong"}, found.error));
        return;
      }
      result.replaceChildren(
        ...(found.message ? [line("p", found.message)] : []),
        ...found.values.map(({value, detail, text}) =>
          h(
            "p",
            {class: "found"},
            h("span", {}, h("strong", {}, value), detail ? ` (${detail})` : ""),
            button("Use it", () => {
              dialog.close();
              app.change(text);
            })
          )
        )
      );
    } catch (error) {
      result.replaceChildren(h("p", {class: "remark wrong"}, error.message));
    }
  }

  body.replaceChildren(
    h(
      "form",
      {class: "dialog-body", onsubmit: search},
      h("p", {}, `Which value of “${name}” gives the result you want?`),
      h("p", {}, h("label", {for: "find-want"}, "The result I want "), choice),
      entry,
      h("p", {class: "actions"}, h("button", {class: "button primary"}, "Find it")),
      result
    )
  );
  dialog.showModal();
}
