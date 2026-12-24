// The examples on the start page, one topic at a time. The choice is remembered.
import {h} from "./dom.js";

const KEY = "mechanicscanvas.topic";
const ALL = "All";

function remembered() {
  try {
    return localStorage.getItem(KEY);
  } catch {
    return null;
  }
}

export function setUpTopics(place) {
  const topics = [...place.querySelectorAll(".topic")];
  const names = topics.map((topic) => topic.querySelector("h3").textContent);
  const tabs = [...names, ALL].map((name) =>
    h("button", {type: "button", class: "tab", onclick: () => choose(name)}, name)
  );

  function show(name) {
    topics.forEach((topic, n) => topic.classList.toggle("open", name === ALL || names[n] === name));
    // The tab says it already.
    place.classList.toggle("one", name !== ALL);
    for (const tab of tabs) tab.setAttribute("aria-pressed", String(tab.textContent === name));
  }

  function choose(name) {
    show(name);
    try {
      localStorage.setItem(KEY, name);
    } catch {
      // Then the first topic is shown next time.
    }
  }

  topics[0].before(h("div", {class: "tabs", role: "group", "aria-label": "Topics"}, tabs));
  const last = remembered();
  show(last === ALL || names.includes(last) ? last : names[0]);
}
