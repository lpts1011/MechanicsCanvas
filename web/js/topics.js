// The set-ups on the start page: one topic at a time, or all that match a search. The topic is
// remembered.
import {h} from "./dom.js";

const KEY = "mechanicscanvas.topic";
const ALL = "All";
// What a question may call the things on the cards.
const ALSO = {
  slope: "incline inclined ramp plane wedge hill",
  floor: "surface table ground",
  rope: "string cord cable wire",
  lift: "elevator",
  lorry: "truck van",
  car: "vehicle van",
  "hanging blocks": "atwood",
  "held by": "hang hangs sign lamp picture equilibrium",
  "one block on another": "stacked on top",
  touch: "contact",
  spring: "hooke elastic extension",
};
const alsoCalled = (words) =>
  Object.entries(ALSO)
    .filter(([word]) => words.includes(word))
    .map(([, others]) => others)
    .join(" ");

function remembered() {
  try {
    return localStorage.getItem(KEY);
  } catch {
    return null;
  }
}

export function setUpTopics(place) {
  const topics = [...place.querySelectorAll(".topic")].map((node) => {
    const name = node.querySelector("h2").textContent;
    // What a search looks at: title, description and topic.
    const cards = [...node.querySelectorAll("li")].map((item) => {
      const words = `${item.textContent} ${name}`.toLowerCase();
      return {item, words: `${words} ${alsoCalled(words)}`};
    });
    return {node, name, cards};
  });
  const names = topics.map(({name}) => name);
  const tabs = [...names, ALL].map((name) =>
    h("button", {type: "button", class: "tab", onclick: () => choose(name)}, name)
  );
  const search = h("input", {
    type: "search",
    id: "search",
    placeholder: "pulley, lift, spring…",
    autocomplete: "off",
    oninput: () => show(),
  });
  const found = h("p", {class: "quiet found-line", role: "status"});
  let topic = names.includes(remembered()) || remembered() === ALL ? remembered() : names[0];

  function show() {
    // "pulleys" also finds "pulley".
    const wanted = search.value.toLowerCase().split(/\s+/).filter(Boolean).map((word) => word.replace(/(..)s$/, "$1"));
    let count = 0;
    for (const {node, name, cards} of topics) {
      const matching = cards.filter(({item, words}) => {
        item.hidden = !wanted.every((word) => words.includes(word));
        return !item.hidden;
      });
      count += matching.length;
      node.classList.toggle("open", wanted.length ? matching.length > 0 : topic === ALL || topic === name);
    }
    // The tab says the topic already.
    place.classList.toggle("one", !wanted.length && topic !== ALL);
    for (const tab of tabs) tab.setAttribute("aria-pressed", String(!wanted.length && tab.textContent === topic));
    found.textContent = !wanted.length
      ? ""
      : count
        ? `${count} of ${topics.flatMap(({cards}) => cards).length} set-ups`
        : "No set-up matches. Try another word, or write your problem in the short form below.";
  }

  function choose(name) {
    topic = name;
    search.value = "";
    show();
    try {
      localStorage.setItem(KEY, name);
    } catch {
      // Then the first topic is shown next time.
    }
  }

  topics[0].node.before(
    h("p", {class: "search"}, h("label", {for: "search"}, "Search"), search),
    h("div", {class: "tabs", role: "group", "aria-label": "Topics"}, tabs),
    found
  );
  show();
}
