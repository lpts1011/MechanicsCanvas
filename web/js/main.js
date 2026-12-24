// The page: takes a set-up or typed text, keeps the state in the address, shows the right screen.
import {announce, button, copy, finder, focusOn, h, keepPlace, released, scrollTo} from "./dom.js";
import {Engine} from "./engine.js";
import {openFind} from "./find.js";
import {fromFragment, toFragment} from "./links.js";
import {renderQuestion} from "./question.js";
import {engineStyle, settings, setUpSettings} from "./settings.js";
import {fillSheet} from "./sheet.js";
import {renderSolution, say} from "./solution.js";
import {setUpTopics} from "./topics.js";
import {renderTry} from "./tryit.js";

const $ = (id) => document.getElementById(id);
const USUAL_TITLE = document.title;
const CAN_TYPE = [
  "5 kg on slope 30°, μ = 0.2",
  "10 kg on floor, μ = 0.3, F = 50 N right at 30° above",
  "3 kg hanging — rope over pulley — 5 kg hanging",
  "2 kg on floor — rope — 3 kg on floor, F = 20 N right",
  "70 kg in lift, a = 1.5 m/s² up",
  "15 kg held, rope 37° left, rope 53° right",
];

const box = $("question");
const app = {settings, state: null};
// Only the latest request may change the screen.
let latest = 0;

// ----- The line under the heading -------------------------------------------------------------

const STATES = {
  starting: "Getting ready…",
  ready: "Ready",
  restarting: "The solver stopped and is starting again…",
  failed: "The solver could not start. It tries again with the next problem.",
};
// With a service worker in charge everything is already on this device.
const kept = Boolean(navigator.serviceWorker?.controller);
const line = {state: "starting", waiting: false, arrived: ""};

function sayState() {
  const words = [STATES[line.state]];
  if (line.state === "starting" || line.state === "restarting") {
    if (line.arrived) words.push(line.arrived);
    if (line.waiting) words.push("Your problem is next.");
  }
  $("engine-state").textContent = words.join(" ");
}

app.engine = new Engine(
  (state) => {
    line.state = state;
    line.arrived = "";
    document.body.dataset.engine = state;
    sayState();
    if (state === "restarting" || state === "failed") announce(STATES[state]);
    // On a first visit the copy for later is made afterwards, so that it takes nothing away
    // from the download that is being waited for.
    if (state === "ready" && !kept) keepForLater();
    if (state === "ready") fetchRequest().catch((error) => console.warn(error));
  },
  (loaded, total) => {
    if (kept) return;
    const megabytes = (bytes) => (bytes / 1e6).toFixed(1);
    line.arrived =
      loaded < total ? `${megabytes(loaded)} of ${megabytes(total)} MB, only on the first visit.` : "";
    sayState();
  }
);
app.engine.setStyle(engineStyle());

app.read = (text) => app.engine.call("read", text, Number(settings.g));

// ----- What is kept ---------------------------------------------------------------------------

const DRAFT = "mechanicscanvas.draft";

// What is being typed is still there after a reload or a look at the examples.
function keepDraft() {
  try {
    sessionStorage.setItem(DRAFT, box.value);
  } catch {
    // Private windows may refuse.
  }
}

function draft() {
  try {
    return sessionStorage.getItem(DRAFT) ?? "";
  } catch {
    return "";
  }
}

function fill(text) {
  box.value = text;
  keepDraft();
  grow();
}

// What a link does not hold is kept beside the address, for Back and reload: how far a try has
// come, and what was assumed about typed text. `at` tells whose it is.
let at = "";
let saving = 0;

function save() {
  clearTimeout(saving);
  saving = 0;
  if (!app.state || location.hash !== at) return;
  const {progress, notes} = app.state;
  try {
    history.replaceState({at, progress, notes}, "");
  } catch (error) {
    console.warn(error);
  }
}

// A little later: browsers allow only so many of these in a short time.
app.remember = () => {
  saving ||= setTimeout(save, 300);
};
addEventListener("pagehide", save);
document.addEventListener("visibilitychange", () => document.hidden && saving && save());

// ----- Screens --------------------------------------------------------------------------------

function showStart() {
  $("problem").hidden = true;
  $("start").hidden = false;
  document.title = USUAL_TITLE;
  document.body.classList.remove("solved");
  $("sheet").replaceChildren();
}

function busy(on) {
  document.body.classList.toggle("busy", on);
  for (const id of ["solve", "try-first"]) $(id).disabled = on;
  if (on) announce(app.engine.ready ? "Solving…" : "Getting ready. Your problem is next.");
  line.waiting = on;
  sayState();
}

function showFailure(text, found) {
  const place = $("failure");
  // The student's own words stay in the box.
  const ways = [
    h(
      "p",
      {},
      "Pick the set-up that looks like it and type in its numbers. Or let an AI chat translate it, and " +
        "put the chat’s answer in the box above."
    ),
    h("p", {class: "actions"}, button("Pick a set-up", atTop), chatButton(() => text)),
  ];
  place.replaceChildren(
    h(
      "section",
      {class: "panel failure", role: "alert"},
      ...(found.words
        ? [
            h("h3", {tabindex: "-1"}, "That is a question in words"),
            h("p", {}, "This page does not read those, but there are two ways to go on."),
            ...ways,
          ]
        : [
            h("h3", {tabindex: "-1"}, "That does not work yet"),
            h("p", {class: "error"}, found.error),
            h("p", {}, "The short form looks like this:"),
            h(
              "ul",
              {class: "links"},
              CAN_TYPE.map((example) => h("li", {}, button(example, () => submit(example), {class: "link"})))
            ),
            h("p", {}, "Is it a question in words? This page does not read those."),
            ...ways,
          ])
    )
  );
  place.hidden = false;
  focusOn(place.querySelector("h3"));
  scrollTo(place);
}

// The solver failed, which says nothing about the problem.
function showTrouble(error, again) {
  const place = $("failure");
  showStart();
  place.replaceChildren(
    h(
      "section",
      {class: "panel failure", role: "alert"},
      h("h3", {tabindex: "-1"}, "The solver is not working"),
      h("p", {class: "error"}, error.message),
      h("p", {}, "This has nothing to do with your problem or your numbers."),
      h(
        "p",
        {class: "actions"},
        button(
          "Try again",
          () => {
            place.hidden = true;
            app.engine.again();
            again();
          },
          {class: "button primary"}
        )
      )
    )
  );
  place.hidden = false;
  focusOn(place.querySelector("h3"));
  scrollTo(place);
}

// The request for an AI chat, to which the question is added. Fetched beforehand, because some
// browsers only allow copying straight after the click.
let request = "";
const fetchRequest = async () => (request ||= await app.engine.call("for_an_assistant", ""));

function chatButton(question) {
  const made = button("Copy for an AI chat", async () => {
    try {
      if (!request) await fetchRequest();
      const done = await copy(request + question().trim());
      say(made, done ? "Copied. Paste it into the chat." : "Copying is blocked here");
    } catch (error) {
      say(made, error.message);
    }
  });
  return made;
}

app.markStale = (stale) => {
  const place = $("problem").querySelector(".outcome");
  place.classList.toggle("stale", stale);
  place.querySelector(".stale-note").hidden = !stale;
};
app.hideSolution = () => {
  $("problem").querySelector(".outcome").hidden = true;
  $("sheet").replaceChildren();
};
app.showSolution = () => {
  $("problem").querySelector(".outcome").hidden = false;
  app.markStale(false);
  sheet();
};

async function sheet() {
  const {state} = app;
  let blankPicture = "";
  if (state.tryFirst) blankPicture = (await app.engine.call("tick", state.text, 0, false, [], true)).svg;
  if (state === app.state) fillSheet({...state, blankPicture});
}

// Shows the solution, or the try. `stay` is the box in which a number was changed: the page
// is then drawn anew around the hands of the student. `quietly` is for a change of settings.
function show({stay = "", quietly = false} = {}) {
  const {state} = app;
  const place = $("problem");
  const {node, heading} = state.tryFirst ? renderTry(app) : renderSolution(app);
  const putBack = keepPlace(place);
  app.drawing = true;
  place.replaceChildren(
    renderQuestion(app),
    h(
      "div",
      {class: "outcome"},
      h("p", {class: "stale-note", hidden: true}, "The numbers have changed. Press Enter to solve it again."),
      node
    )
  );
  app.drawing = false;
  $("start").hidden = true;
  $("failure").hidden = true;
  place.hidden = false;
  document.body.classList.add("solved");
  document.title = `${state.text} · MechanicsCanvas`;
  sheet().catch((error) => console.warn(error));
  if (stay || quietly) putBack();
  if (quietly) return;
  if (stay) {
    announce(state.tryFirst ? "The problem has changed. Start with the forces." : state.solution.headline);
    return;
  }
  focusOn(heading);
  // Further on in a try, at the stage that was reached.
  if (state.tryFirst && state.progress.stage) scrollTo(heading, "auto");
  else window.scrollTo(0, 0);
  if (!state.tryFirst) announce(state.solution.headline);
}

// ----- Going from one problem to another ------------------------------------------------------

// Solves and shows a problem. `onfail(message)` deals with one that has no solution; without it
// the start screen explains what is wrong.
async function open({text, notes = [], tryFirst = false}, options = {}) {
  const {push = true, stay, onfail, progress = {}} = options;
  const mine = ++latest;
  busy(true);
  try {
    const solution = await app.engine.call("solution", text);
    if (stay) await released();
    if (mine !== latest) return;
    if (!solution.ok) {
      if (onfail) {
        onfail(solution.error);
        return;
      }
      showStart();
      fill(text);
      showFailure(text, solution);
      return;
    }
    if (push) save();
    app.state = {text, notes, tryFirst, solution, progress};
    if (push) history.pushState(null, "", toFragment(app.state));
    at = location.hash;
    save();
    show({stay});
  } catch (error) {
    if (mine !== latest) return;
    showTrouble(error, () => open({text, notes, tryFirst}, {push, progress}));
  } finally {
    if (mine === latest) busy(false);
  }
}

app.go = (state) => open(state);

async function submit(typed, tryFirst = false) {
  const text = typed.trim();
  if (!text) {
    box.focus();
    return;
  }
  const mine = ++latest;
  busy(true);
  try {
    const found = await app.read(text);
    if (mine !== latest) return;
    if (!found.ok) {
      showFailure(text, found);
      return;
    }
    await open({...found, tryFirst});
  } catch (error) {
    if (mine === latest) showTrouble(error, () => submit(text, tryFirst));
  } finally {
    if (mine === latest) busy(false);
  }
}

// What the address says, after opening a link or going back.
async function follow() {
  clearTimeout(saving);
  saving = 0;
  for (const dialog of document.querySelectorAll("dialog[open]")) dialog.close();
  const wanted = fromFragment(location.hash);
  const kept = history.state?.at === location.hash ? history.state : {};
  if (!wanted.text) {
    latest += 1;
    busy(false);
    showStart();
    return;
  }
  await open({...wanted, notes: kept.notes}, {push: false, progress: kept.progress});
}

// ----- Changing a problem ---------------------------------------------------------------------

app.change = (text, options) => open({text, tryFirst: app.state.tryFirst}, options);

// Changes are made one after another, each to the problem that the one before it left. Each
// tells whether the page now shows what was typed.
let changes = Promise.resolve(true);
let waiting = 0;

app.changeNumber = (n, value, {onfail, onsame}) => {
  const {slot} = app.state.solution.fields[n];
  const change = async () => {
    const {state} = app;
    const field = state.solution.fields[n];
    // Meanwhile someone went to another problem.
    if ($("problem").hidden || String(field?.slot) !== String(slot)) return false;
    const mine = latest;
    try {
      const found = value === field.value ? state : await app.engine.call("change", state.text, slot, value);
      if (mine !== latest) return false;
      if (found.ok === false) onfail(found.error);
      else if (found.text === state.text) {
        onsame();
        return true;
      } else await app.change(found.text, {stay: `field-${n}`, onfail});
      return app.state !== state;
    } catch (error) {
      showTrouble(error, () => open(state, {push: false, progress: state.progress}));
      return false;
    }
  };
  waiting += 1;
  changes = changes.then(change).finally(() => (waiting -= 1));
};

app.changeText = async (typed, onfail) => {
  const {state} = app;
  try {
    const found = await app.read(typed);
    if (!found.ok) onfail(found.error);
    else await open({...found, tryFirst: state.tryFirst}, {onfail});
  } catch (error) {
    showTrouble(error, () => open(state, {push: false, progress: state.progress}));
  }
};

// Leaving a box by pressing a button: the button then acts on the changed problem.
$("problem").addEventListener(
  "click",
  (event) => {
    if (!waiting || !event.target.closest("a, button, summary")) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    const find = finder($("problem"), event.target);
    changes.then((done) => done && find()?.click());
  },
  true
);

// Tells whether there is another one.
app.another = async () => {
  const {state} = app;
  try {
    for (let tries = 0; tries < 5; tries += 1) {
      const seed = 1 + Math.floor(Math.random() * 1e6);
      const found = await app.engine.call("practise", state.text, seed);
      if (found.ok && found.text !== state.text) {
        await open({text: found.text, tryFirst: true});
        return true;
      }
    }
  } catch (error) {
    console.warn(error);
  }
  return false;
};

function atTop() {
  window.scrollTo(0, 0);
  focusOn($("start").querySelector("h1"));
}

app.toStart = () => {
  save();
  $("failure").hidden = true;
  history.pushState(null, "", location.pathname + location.search);
  follow();
  atTop();
};

app.findValue = (field, name) =>
  openFind(app, field, name).catch((error) => console.warn(error));

// ----- Events ---------------------------------------------------------------------------------

function grow() {
  box.style.height = "auto";
  box.style.height = `${Math.min(box.scrollHeight + 4, innerHeight * 0.6)}px`;
}

$("ask").addEventListener("submit", (event) => {
  event.preventDefault();
  submit(box.value);
});
$("try-first").addEventListener("click", () => submit(box.value, true));
box.addEventListener("input", () => {
  grow();
  keepDraft();
  $("failure").hidden = true;
});
box.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
    event.preventDefault();
    submit(box.value);
  }
});

$("start").addEventListener("click", (event) => {
  const card = event.target.closest("a.card");
  if (!card || event.ctrlKey || event.metaKey || event.shiftKey) return;
  event.preventDefault();
  submit(card.dataset.text);
});
$("new").addEventListener("click", (event) => {
  if (event.ctrlKey || event.metaKey || event.shiftKey) return;
  event.preventDefault();
  app.toStart();
  fill("");
});
$("open-help").addEventListener("click", () => $("help").showModal());
// Its examples use the chosen g, like the cards.
$("help").addEventListener("click", (event) => {
  const link = event.target.closest('a[href^="#p="]');
  if (!link || event.ctrlKey || event.metaKey || event.shiftKey) return;
  event.preventDefault();
  $("help").close();
  submit(fromFragment(link.hash).text);
});
addEventListener("popstate", follow);

// The same problem with the chosen g.
async function withChosenG(text) {
  const found = await app.read(text.replace(/;\s*g = [\d.]+/, ""));
  return found.ok ? found.text : text;
}

setUpSettings(async (name) => {
  app.engine.setStyle(engineStyle());
  const {state} = app;
  if ($("problem").hidden || !state) return;
  const mine = ++latest;
  try {
    const next = name === "g" ? {...state, text: await withChosenG(state.text)} : state;
    const solution = await app.engine.call("solution", next.text);
    if (mine !== latest || !solution.ok) return;
    // Another way of writing keeps the work of someone who is trying; another number does not.
    const progress = next.text === state.text ? state.progress : {};
    app.state = {...next, solution, progress};
    if (next.text !== state.text) history.replaceState(null, "", toFragment(app.state));
    at = location.hash;
    save();
    show({quietly: true});
  } catch (error) {
    if (mine === latest) console.warn(error);
  }
});

setUpTopics($("examples"));
$("translate").append(h("p", {class: "actions"}, chatButton(() => box.value)));
box.value ||= draft();
grow();
if (location.hash) follow();
// The buttons are off in the page itself: pressed before this script is here, they do nothing.
else busy(false);

function keepForLater() {
  navigator.serviceWorker
    ?.register("sw.js")
    .catch((error) => console.warn("Offline use is not available:", error.message));
}
if (kept) keepForLater();
