// The page: reads questions, keeps the state in the address, and shows the right screen.
import {announce, button, copy, finder, focusOn, h, keepPlace, released, scrollTo} from "./dom.js";
import {Engine} from "./engine.js";
import {openFind} from "./find.js";
import {fromFragment, gOf, toFragment} from "./links.js";
import {meanings, renderQuestion, understood} from "./question.js";
import {engineStyle, settings, setUpSettings} from "./settings.js";
import {fillSheet} from "./sheet.js";
import {renderSolution} from "./solution.js";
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

// ----- The line beside the buttons ------------------------------------------------------------

const STATES = {
  starting: "Getting ready…",
  ready: "Ready",
  restarting: "The solver stopped and is starting again…",
  failed: "The solver could not start. Press “Solve it” to try again.",
};
// With a service worker in charge everything is already on this device.
const kept = Boolean(navigator.serviceWorker?.controller);
const line = {state: "starting", waiting: false, arrived: ""};

function sayState() {
  const words = [STATES[line.state]];
  if (line.state === "starting" || line.state === "restarting") {
    if (line.arrived) words.push(line.arrived);
    if (line.waiting) words.push("Your question is next.");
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

app.read = (text, g = settings.g) => app.engine.call("read", text, Number(g));

// ----- What is kept ---------------------------------------------------------------------------

const DRAFT = "mechanicscanvas.draft";

// The question that is being typed is still there after a reload or a look at the examples.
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
// come, and the question from before a number was changed. `at` tells whose it is.
let at = "";
let saving = 0;

function save() {
  clearTimeout(saving);
  saving = 0;
  if (!app.state || location.hash !== at) return;
  const {progress, original} = app.state;
  try {
    history.replaceState({at, progress, original}, "");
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
  if (on) announce(app.engine.ready ? "Solving…" : "Getting ready. Your question is next.");
  line.waiting = on;
  sayState();
}

function showFailure(text, found) {
  const place = $("failure");
  // The student's own words stay in the box.
  const use = (example) => () => submit(example);
  place.replaceChildren(
    h(
      "section",
      {class: "panel failure", role: "alert"},
      h("h2", {tabindex: "-1"}, "I could not read that yet"),
      h("p", {class: "error"}, found.error),
      ...(found.facts?.length
        ? [h("p", {}, "This is what I did understand:"), understood(text, found.facts), meanings(found.facts)]
        : []),
      found.example
        ? h(
            "p",
            {},
            "Start from the nearest set-up and correct its numbers: ",
            button(found.example, use(found.example), {class: "link"})
          )
        : null
    ),
    translateByChat(text),
    h(
      "section",
      {class: "panel"},
      h("h2", {}, "You can also type it like this"),
      h("ul", {class: "links"}, CAN_TYPE.map((example) => h("li", {}, button(example, use(example), {class: "link"}))))
    )
  );
  place.hidden = false;
  focusOn(place.querySelector("h2"));
  scrollTo(place);
}

// The solver failed, which says nothing about the question.
function showTrouble(error, again) {
  const place = $("failure");
  showStart();
  place.replaceChildren(
    h(
      "section",
      {class: "panel failure", role: "alert"},
      h("h2", {tabindex: "-1"}, "The solver is not working"),
      h("p", {class: "error"}, error.message),
      h("p", {}, "This has nothing to do with how you wrote your question. It is still in the box above."),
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
  focusOn(place.querySelector("h2"));
  scrollTo(place);
}

// Rules cannot read every question. A student who uses an AI chat anyway can have it put the
// question into the short form; the solving and checking still happen here.
function translateByChat(text) {
  const done = h("span", {class: "quiet", role: "status"});
  const copyIt = async () => {
    try {
      const request = await app.engine.call("for_an_assistant", text);
      done.textContent = (await copy(request)) ? " Copied. Paste it into the chat." : " Copying is blocked here.";
    } catch (error) {
      done.textContent = ` ${error.message}`;
    }
  };
  return h(
    "section",
    {class: "panel"},
    h("h2", {}, "Or have the question translated"),
    h(
      "p",
      {},
      "If you use an AI chat, it can turn your question into the short form below. This copies your question " +
        "with instructions to translate it, not to solve it. Paste its answer into the box at the top."
    ),
    h("p", {}, button("Copy for an AI chat", copyIt), done),
    h("p", {class: "quiet"}, "Read the result before you trust it: it should say what your question says.")
  );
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
// the start screen explains what is wrong. `original` is the question in words that this problem
// was made from by changing something, or that came with a link but says something else.
async function open({text, question = "", tryFirst = false, original = null}, reading, options = {}) {
  const {push = true, stay, onfail, progress} = options;
  const mine = ++latest;
  const words = question || original?.question || text;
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
      fill(words);
      showFailure(words, solution);
      return;
    }
    if (push) save();
    app.state = {
      text,
      question,
      tryFirst,
      original,
      solution,
      reading: reading ?? null,
      progress: progress ?? {},
    };
    if (push) history.pushState(null, "", toFragment(app.state));
    at = location.hash;
    save();
    show({stay});
  } catch (error) {
    if (mine !== latest) return;
    fill(words);
    showTrouble(error, () => open({text, question, tryFirst, original}, reading, {push, progress}));
  } finally {
    if (mine === latest) busy(false);
  }
}

app.go = (state, reading = state.reading, options = {}) => open(state, reading, options);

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
    // Typed in the exact way, the text is the problem and not a question about it.
    const question = found.facts.length ? text : "";
    await open({text: found.text, question, tryFirst}, found);
  } catch (error) {
    if (mine === latest) showTrouble(error, () => submit(text, tryFirst));
  } finally {
    if (mine === latest) busy(false);
  }
}

// The problem without what is asked, to recognise it in a question that was read again.
const bare = (text) => text.replace(/; find .*$/, "");

// Reads a question again, with this g, and looks for a problem in it. `reading` is null if none
// of its parts is this problem. `text` is the problem as it is written now: old links may write
// it in another way.
async function recognise(question, problem, g) {
  const [found, own] = await Promise.all([app.read(question, g), app.read(problem, g)]);
  const text = own.ok ? own.text : problem;
  const parts = found.ok ? [found, ...found.others] : [];
  let reading = null;
  if (parts.some((part) => part.text === text)) reading = found;
  // Something else is asked, so notes about what is asked do not belong to it.
  else if (parts.some((part) => bare(part.text) === bare(text))) reading = {...found, notes: []};
  return {found, text, reading};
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
  // Seen while the solver is still on its way.
  if (!app.engine.ready) {
    box.value = wanted.question || wanted.text;
    grow();
  }
  let reading = null;
  let {text, question} = wanted;
  let original = kept.original ?? null;
  if (question) {
    // For its underlined words and its other parts. A link keeps its own g.
    const mine = ++latest;
    busy(true);
    try {
      const again = await recognise(question, text, gOf(text));
      if (mine !== latest) return;
      ({text, reading} = again);
      if (!reading) {
        original = {question, text: again.found.ok ? again.found.text : "", linked: true};
        question = "";
      }
    } catch (error) {
      if (mine !== latest) return;
      busy(false);
      box.value = question;
      showTrouble(error, follow);
      return;
    }
  }
  await open({text, question, tryFirst: wanted.tryFirst, original}, reading, {
    push: false,
    progress: kept.progress,
  });
}

// ----- Changing a problem ---------------------------------------------------------------------

// To a problem made by changing this one. The question in words is kept for the way back, and
// comes back by itself when the change is undone.
app.change = (text, options) => {
  const {question, text: before, original, tryFirst} = app.state;
  const from = question ? {question, text: before} : original && {...original, linked: false};
  if (from?.text === text) return app.back(from, options);
  return open({text, tryFirst, original: from}, null, options);
};

app.back = async ({question, text} = app.state.original, options = {}) => {
  const {tryFirst} = app.state;
  const mine = ++latest;
  try {
    const {reading, found} = await recognise(question, text, gOf(text));
    if (mine !== latest) return;
    // Kept from before the reading rules changed: what it is read as now counts.
    if (reading || !found.ok) await open({text, question, tryFirst}, reading, options);
    else await open({text: found.text, question, tryFirst}, found, options);
  } catch (error) {
    if (mine === latest) showTrouble(error, () => submit(question, tryFirst));
  }
};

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
      showTrouble(error, () => open(state, state.reading, {push: false, progress: state.progress}));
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
    else if (found.facts.length) await open({text: found.text, question: typed, tryFirst: state.tryFirst}, found, {onfail});
    else await app.change(found.text, {onfail});
  } catch (error) {
    showTrouble(error, () => open(state, state.reading, {push: false, progress: state.progress}));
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
        await open({text: found.text, tryFirst: true}, null);
        return true;
      }
    }
  } catch (error) {
    console.warn(error);
  }
  return false;
};

app.editQuestion = () => {
  const {question, original, text} = app.state;
  save();
  $("failure").hidden = true;
  history.pushState(null, "", location.pathname + location.search);
  latest += 1;
  showStart();
  fill(question || original?.question || text);
  window.scrollTo(0, 0);
  box.focus();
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
  save();
  $("failure").hidden = true;
  history.pushState(null, "", location.pathname + location.search);
  follow();
  fill("");
  window.scrollTo(0, 0);
  box.focus();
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

async function chooseG({text, question, original, reading}) {
  const words = question || original?.question;
  if (words) {
    const found = await app.read(words);
    // The question gives its own g.
    if (found.ok && Number(gOf(found.text)) !== Number(settings.g)) return {text, original, reading};
  }
  text = await withChosenG(text);
  if (question) ({reading} = await recognise(question, text, settings.g));
  if (original?.text) original = {...original, text: await withChosenG(original.text)};
  return {text, original, reading};
}

setUpSettings(async (name) => {
  app.engine.setStyle(engineStyle());
  const {state} = app;
  if ($("problem").hidden || !state) return;
  const mine = ++latest;
  try {
    const next = name === "g" ? {...state, ...(await chooseG(state))} : state;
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
box.value ||= draft();
grow();
if (location.hash) follow();
else {
  // The buttons are off in the page itself: pressed before this script is here, they do nothing.
  busy(false);
  box.focus({preventScroll: true});
}

function keepForLater() {
  navigator.serviceWorker
    ?.register("sw.js")
    .catch((error) => console.warn("Offline use is not available:", error.message));
}
if (kept) keepForLater();
