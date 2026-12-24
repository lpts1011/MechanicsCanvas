// Picking a set-up, filling in its numbers, typing the short form, and sharing.
const {test, expect, SLOPE, PULLEY, QUESTION, link, openProblem} = require("./helpers");

const answers = (page) => page.locator(".result .answers");

// Picks a card and types a number into every one of its boxes.
async function fillIn(page, topic, card, numbers) {
  await page.goto("./");
  await page.getByRole("button", {name: topic, exact: true}).click();
  await page.locator(".card:visible").filter({has: page.getByText(card, {exact: true})}).click();
  await expect(page.locator(".question h1")).toHaveText("Put in your numbers");
  await expect(page.locator(".field input")).toHaveCount(Object.keys(numbers).length);
  for (const [label, value] of Object.entries(numbers)) {
    const box = page.getByLabel(label, {exact: true});
    await box.fill(value);
    await box.press("Enter");
    await expect(page.locator(".outcome")).not.toHaveClass(/stale/);
    await expect(box).toHaveValue(value);
  }
}

test("a set-up over a pulley, with every number filled in", async ({page}) => {
  await fillIn(page, "Over a pulley", "Slope, pulley and friction", {
    "A: mass": "4",
    "A: slope": "30",
    "A: friction μ": "0.25",
    "B: mass": "5",
  });
  await expect(answers(page)).toContainText("a = 2.32 m/s²");
  await expect(answers(page)).toContainText("T = 37.4 N");
  // The problem in words goes along with the numbers.
  await expect(page.locator(".question .words")).toContainText("Block A of mass 4 kg");
  await expect(page.locator(".question .words")).toContainText("friction between A and the slope is 0.25");
  await expect(page.locator(".steps .step").first()).toBeVisible();
  await expect(page.locator(".checked")).toBeVisible();
  // The address holds the problem, and opens the same page.
  const address = page.url();
  expect(address).toContain("#p=");
  await page.goto("about:blank");
  await page.goto(address);
  await expect(answers(page)).toContainText("a = 2.32 m/s²");
});

test("a lift, with every number filled in", async ({page}) => {
  await fillIn(page, "Lifts, lorries and walls", "Person in a lift", {mass: "60", acceleration: "2"});
  await expect(answers(page)).toContainText("N = 708 N");
  await expect(page.locator(".question .words")).toContainText("A person of mass 60 kg");
  // There is no search for a value here, so none is offered.
  await expect(page.locator(".fields button")).toHaveCount(0);
  await expect(page.locator(".legend")).not.toContainText("to find");
});

test("stacked blocks, with every number filled in", async ({page}) => {
  await fillIn(page, "Blocks in a row or stacked", "One block on another", {
    "mass on top": "2",
    "mass below": "4",
    "static friction μs between": "0.6",
    "sliding friction μk between": "0.5",
    "force F": "6",
  });
  await expect(answers(page)).toContainText("a = 1.00 m/s²");
  await expect(page.locator(".question .words")).toContainText("A 2 kg block lies on top of a 4 kg block");
});

test("a set-up picked before the solver is ready is solved when it is", async ({page}) => {
  let release;
  const held = new Promise((resolve) => (release = resolve));
  await page.route("**/engine.zip", async (route) => {
    await held;
    await route.continue();
  });
  await page.goto("./");
  // Honest progress: what has arrived, of what is needed. Here the engine is still missing.
  await expect(page.locator("#engine-state")).toHaveText(
    /^Getting ready… [1-9]\.\d of \d\.\d MB, only on the first visit\.$/
  );
  await expect(page.locator(".card").first()).toBeVisible();
  await page.getByRole("button", {name: "One block on a slope"}).click();
  await page.locator(".card:visible").last().click();
  await expect(page.locator("#engine-state")).toContainText("Your problem is next");
  await expect(page.locator("#engine-state")).toBeInViewport();
  // The last one asked for counts.
  await page.fill("#question", SLOPE);
  await page.locator("#question").press("ControlOrMeta+Enter");
  release();
  await expect(answers(page)).toContainText("a = 3.20 m/s²");
});

test("something unreadable gives a message, never an old solution", async ({page}) => {
  await openProblem(page, SLOPE);
  await page.click("text=Another set-up");
  await page.fill("#question", "A sheep of 5 lbs <img src=x onerror=alert(1)> thinks about cheese.");
  await page.click("#solve");
  await expect(page.locator(".failure .error")).toBeVisible();
  await expect(page.locator(".solution")).toBeHidden();
  expect(await page.locator("#failure img").count()).toBe(0);
  await page.locator("#failure .links .link").first().click();
  await expect(answers(page)).toContainText("a = 3.20 m/s²");
});

test("a question in words is met kindly, with both ways on", async ({page, context}) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  const clipboard = () => page.evaluate(() => navigator.clipboard.readText());
  await page.goto("./");
  await page.fill("#question", QUESTION);
  for (const button of ["#solve", "#try-first"]) {
    await page.click(button);
    await expect(page.locator(".failure h3")).toHaveText("That is a question in words");
    await expect(page.locator(".failure .error")).toHaveCount(0);
    await expect(page.locator("#question")).toHaveValue(QUESTION);
  }
  await page.locator(".failure").getByText("Copy for an AI chat").click();
  await expect(page.locator(".failure")).toContainText("Copied. Paste it into the chat.");
  const request = await clipboard();
  expect(request).toContain("Do NOT solve it");
  expect(request.endsWith(`Question: ${QUESTION}`)).toBe(true);
  await page.locator(".failure").getByText("Pick a set-up").click();
  await expect(page.locator("h1:visible")).toBeInViewport();
  await expect(page.locator("h1:visible")).toBeFocused();

  // The same button beside the box, and the answer of the chat in the box.
  await page.fill("#question", "What is the tension?");
  await expect(page.locator("#failure")).toBeHidden();
  await page.locator("#translate button").click();
  await expect.poll(clipboard).toContain("Question: What is the tension?");
  await page.fill("#question", "4 kg on slope 30°, μ = 0.25 — rope over pulley — 5 kg hanging; find T");
  await page.click("#solve");
  await expect(answers(page)).toContainText("T = 37.4 N");
});

test("a slip in the short form is named, and the ways on are offered too", async ({page}) => {
  await page.goto("./");
  await page.fill("#question", "5 kg on slop 30");
  await page.click("#solve");
  await expect(page.locator(".failure .error")).toContainText("slop");
  await expect(page.locator(".failure").getByText("Copy for an AI chat")).toBeVisible();
});

test("changing a number solves again, and back undoes it", async ({page}) => {
  await openProblem(page, PULLEY);
  await expect(answers(page)).toContainText("T = 29.4 N");
  const mass = page.getByLabel("B: mass", {exact: true});
  await mass.fill("10");
  await expect(page.locator(".outcome")).toHaveClass(/stale/);
  await mass.press("Enter");
  await expect(answers(page)).toContainText("a = ");
  await expect(page.locator(".outcome")).not.toHaveClass(/stale/);
  await expect(mass).toBeFocused();
  expect(decodeURIComponent(page.url())).toContain("10 kg hanging");
  await page.goBack();
  await expect(answers(page)).toContainText("T = 29.4 N");

  await mass.fill("heavy");
  await mass.press("Tab");
  await expect(page.locator(".problem-message")).toContainText("heavy");
  await expect(page.locator(".solution")).toBeHidden();
  await page.click("text=Put it back");
  await expect(page.locator(".solution")).toBeVisible();
  await expect(mass).toHaveValue("3");
});

test("the exact text can be edited, and a mistake there is explained in place", async ({page}) => {
  await openProblem(page, SLOPE);
  await page.click("text=Edit as text");
  await page.fill("#exact", "5 kg on slope, μ = 0.2");
  await page.press("#exact", "Enter");
  await expect(page.locator(".problem-message")).toContainText("angle");
  await expect(page.locator(".solution")).toBeHidden();
  await page.fill("#exact", "5 kg on slope 40°, μ = 0.2");
  await page.press("#exact", "Enter");
  await expect(answers(page)).toContainText("a = 4.80 m/s²");
});

test("what was assumed about typed text is in plain sight, also after a reload", async ({page}) => {
  await page.goto("./");
  await page.fill("#question", "5 kg on slope 30 — rope over pulley — 3 kg hanging, μ = 0.2");
  await page.click("#solve");
  const notes = page.locator(".question .notes");
  await expect(notes).toContainText("was put on A");
  await expect(page.locator("#sheet .sheet-note")).toContainText("was put on A");
  await page.reload();
  await expect(notes).toContainText("was put on A");
  await page.click("text=Let me try it myself");
  await expect(page.locator(".trying")).toBeVisible();
  await expect(notes).toContainText("was put on A");
  // It was about the text that was typed.
  await page.getByLabel("B: mass", {exact: true}).fill("4");
  await page.keyboard.press("Enter");
  await expect(notes).toHaveCount(0);
  await page.click("text=Edit as text");
  await page.fill("#exact", "5 kg on slope 30 — rope over pulley — 3 kg hanging, μ = 0.3");
  await page.press("#exact", "Enter");
  await expect(notes).toContainText("μ = 0.3, was put on A");
});

test("the question marks beside the numbers are explained", async ({page}) => {
  await openProblem(page, SLOPE);
  await expect(page.locator(".legend")).toContainText("to find which number gives a result you want");
  await expect(page.getByLabel("Find a value for mass")).toHaveAttribute("title", "Which mass gives the result I want?");
  // While trying it would do the work.
  await page.click("text=Let me try it myself");
  await expect(page.locator(".fields input")).toHaveCount(3);
  await expect(page.locator(".fields button")).toHaveCount(0);
  await expect(page.locator(".legend")).not.toContainText("to find");
});

test("set-ups are shown by topic, and the topic is remembered", async ({page}) => {
  await page.goto("./");
  const cards = page.locator(".card:visible");
  const tab = (name) => page.getByRole("button", {name, exact: true});
  await expect(cards.first()).toContainText("Pulled along a rough floor");
  const few = await cards.count();
  await tab("Over a pulley").click();
  await expect(cards.first()).toContainText("pulley");
  await page.reload();
  await expect(tab("Over a pulley")).toHaveAttribute("aria-pressed", "true");
  await expect(cards.first()).toContainText("pulley");
  await expect(page.locator(".topic h2:visible")).toHaveCount(0);
  await tab("All").click();
  expect(await cards.count()).toBeGreaterThan(3 * few);
  await expect(page.locator(".topic h2:visible")).toHaveCount(7);
});

test("searching looks in every topic, and a tab ends it", async ({page}) => {
  await page.goto("./");
  const cards = page.locator(".card:visible");
  const search = page.getByLabel("Search");
  const pressed = page.locator(".examples .tab[aria-pressed=true]");
  // By title, by description and by topic; whole words or not, in any order.
  for (const [words, card] of [
    ["Atwood", "Two hanging blocks"],
    ["scales", "Person in a lift"],
    ["springs friction", "Spring and friction"],
    ["trail", "Car and trailer"],
  ]) {
    await search.fill(words);
    await expect(cards.filter({hasText: card})).toHaveCount(1);
    await expect(page.locator(".found-line")).toHaveText(`${await cards.count()} of 51 set-ups`);
    await expect(pressed).toHaveCount(0);
  }
  await search.fill("zebra");
  await expect(cards).toHaveCount(0);
  await expect(page.locator(".found-line")).toContainText("No set-up matches");
  await search.fill("");
  await expect(cards).toHaveCount(9);
  await expect(pressed).toHaveText("One block on a floor");
  await search.fill("lift");
  await page.getByRole("button", {name: "Springs", exact: true}).click();
  await expect(search).toHaveValue("");
  await expect(cards).toHaveCount(5);
});

test("another set-up goes back to the pictures, and Back returns to the problem", async ({page}) => {
  await openProblem(page, PULLEY);
  await page.click("text=Another set-up");
  await expect(page.locator(".card:visible").first()).toBeInViewport();
  await expect(page.locator("#problem")).toBeHidden();
  expect(page.url()).not.toContain("#");
  await page.goBack();
  await expect(answers(page)).toContainText("T = 29.4 N");
});

test("the newer kinds of answers are shown", async ({page}) => {
  for (const [text, answer] of [
    ["ceiling — spring k = 80 N/m — 0.5 kg hanging; find period", "T = 0.497 s"],
    ["ceiling — spring k = 200 N/m — 3 kg hanging; find x", "x = 0.147 m"],
    ["point pushed, F1 = 30 N right, F2 = 40 N right at 60° above; find F θ", "R = 60.8 N"],
    ["box on lorry, μ = 0.4, brakes from 20 m/s; find s", "s = 51.0 m"],
    ["4 kg held, rope ?, F = 20 N right; find θ T", "θ = 27.0°"],
  ]) {
    await page.goto("about:blank");
    await openProblem(page, text);
    await expect(answers(page), text).toContainText(answer);
    await expect(page.locator(".picture svg")).toBeVisible();
  }
  // Without a mass there is no size of friction to compare.
  await page.goto("about:blank");
  await openProblem(page, "box on lorry, μ = 0.35");
  await expect(page.locator(".friction")).toHaveCount(0);
});

test("equations stand out from sentences", async ({page}) => {
  await openProblem(page, PULLEY);
  await expect(page.locator(".solution .lines .equation").filter({hasText: "= 29.4 N"}).first()).toBeVisible();
  await expect(page.locator(".solution .lines p:not(.equation)").filter({hasText: "Without friction"})).toHaveCount(1);
  await expect(page.locator(".solution .lines .mistake.equation")).toHaveCount(0);
});

test("find a value", async ({page}) => {
  await openProblem(page, PULLEY);
  await page.getByLabel("Find a value for B: mass").click();
  await page.selectOption("#find-want", {label: "acceleration"});
  await page.fill("#find-target", "2");
  await page.locator("#find .primary").click();
  await page.locator("#find .found").first().getByText("Use it").click();
  await expect(answers(page)).toContainText("a = 2.00 m/s²");
});

test("steps light up their blocks; the motion plays", async ({page}) => {
  await openProblem(page, "3 kg hanging — rope over pulley — 5 kg hanging");
  const parts = page.locator(".picture svg [stroke='#c04000']");
  await expect(parts).toHaveCount(0);
  await page.locator(".step-title").first().click();
  await expect(parts).toHaveCount(2);
  await expect(page.locator(".graphs svg")).toHaveCount(2);
  await page.click("text=Play");
  await expect(page.locator(".readout")).toContainText("speed");
  await expect(page.getByRole("button", {name: "Play"})).toBeVisible();
  const time = await page.getByLabel("Time", {exact: true}).inputValue();
  expect(Number(time)).toBeCloseTo(1.5, 1);
  await page.getByLabel("Show forces").uncheck();
  await expect(page.locator(".picture svg g.force")).toHaveCount(0);
});

test("copying: link, teacher's link and text", async ({page, context}) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await openProblem(page, SLOPE);
  const clipboard = () => page.evaluate(() => navigator.clipboard.readText());
  await page.click("text=Copy link >> nth=0");
  await expect(page.getByRole("button", {name: "Link copied"})).toBeVisible();
  expect(await clipboard()).toBe(page.url());
  await page.click("text=Copy link that starts with trying");
  await expect.poll(clipboard).toBe(`${page.url()}&try=1`);
  await page.click("text=Copy as text");
  await expect.poll(clipboard).toContain("Answer: a = 3.20 m/s²");
});

test("another one like this has other numbers and starts with trying", async ({page}) => {
  await openProblem(page, SLOPE);
  await page.click("text=Another one like this");
  await expect(page.locator(".trying")).toBeVisible();
  expect(page.url()).toContain("try=1");
  expect(page.url()).not.toContain(link(SLOPE));
});

test("settings change the answers and are remembered", async ({page}) => {
  await openProblem(page, SLOPE);
  await page.click("#open-settings");
  await page.getByLabel("10 m/s²").check();
  await page.getByLabel("4", {exact: true}).check();
  await page.getByLabel("Normal force").selectOption("R");
  await page.click("#settings .primary");
  await expect(answers(page)).toContainText("a = 3.268 m/s²");
  await expect(page.locator("#problem .values")).toContainText("R = 43.30 N");
  await page.goto("./");
  await page.getByRole("button", {name: "One block on a slope"}).click();
  await page.locator(".card:visible").first().click();
  await expect(answers(page)).toContainText("a = 3.268 m/s²");
  await expect(page.locator("#problem .values")).toContainText("R = 43.30 N");
});

test("works without storage", async ({page}) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, "localStorage", {
      get() {
        throw new Error("refused");
      },
    });
  });
  await openProblem(page, SLOPE);
  await page.click("#open-settings");
  await page.getByLabel("10 m/s²").check();
  await page.click("#settings .primary");
  await expect(answers(page)).toContainText("a = 3.27 m/s²");
});

test("a solver that stops is started again once and the question is still answered", async ({page}) => {
  let first = true;
  await page.route("**/engine.zip", async (route) => {
    if (first) {
      first = false;
      await route.fulfill({status: 200, body: "not a zip"});
    } else await route.continue();
  });
  // The failed start is written as a warning, which is right here.
  page.removeAllListeners("console");
  await openProblem(page, SLOPE);
  await expect(answers(page)).toContainText("a = 3.20 m/s²");
});

test("a solver that cannot start says so, and can be tried again with the same problem", async ({page}) => {
  let broken = true;
  await page.route("**/engine.zip", async (route) => {
    if (broken) await route.fulfill({status: 200, body: "not a zip"});
    else await route.continue();
  });
  page.removeAllListeners("console");
  await page.goto("./");
  await page.fill("#question", SLOPE);
  await page.click("#solve");
  await expect(page.locator("#engine-state")).toContainText("could not start");
  await expect(page.locator(".failure h3")).toHaveText("The solver is not working");
  await expect(page.locator(".failure .error")).toContainText("could not be loaded");
  // Nothing about how to write the problem.
  await expect(page.locator("#failure")).not.toContainText("AI chat");
  await expect(page.locator("#question")).toHaveValue(SLOPE);
  await page.getByRole("button", {name: "Try again"}).click();
  await expect(page.locator(".failure h3")).toBeVisible();
  broken = false;
  await page.getByRole("button", {name: "Try again"}).click();
  await expect(answers(page)).toContainText("a = 3.20 m/s²");
  // A link that arrives while the solver is broken can be tried again too.
  broken = true;
  await page.goto("about:blank");
  await page.goto(`./${link(SLOPE)}`);
  await expect(page.locator(".failure h3")).toHaveText("The solver is not working");
  broken = false;
  await page.getByRole("button", {name: "Try again"}).click();
  await expect(answers(page)).toContainText("a = 3.20 m/s²");
});

// ----- Changing numbers -----------------------------------------------------------------------

test("the focus and what is typed stay where the student went", async ({page}) => {
  await openProblem(page, SLOPE);
  const mass = page.getByLabel("mass", {exact: true});
  const slope = page.getByLabel("slope", {exact: true});
  await mass.fill("6");
  await slope.click();
  // By keyboard, as a student would: the box may be drawn anew at any moment.
  await page.keyboard.press("ControlOrMeta+a");
  await page.keyboard.type("25", {delay: 90});
  await expect(slope).toBeFocused();
  await expect(mass).toHaveValue("6");
  await expect(slope).toHaveValue("25");
  // Even when the page was drawn anew after the last key.
  await page.waitForTimeout(400);
  await page.keyboard.press("Enter");
  await expect.poll(() => decodeURIComponent(page.url())).toContain("6 kg on slope 25°");
  await expect(page.locator(".outcome")).not.toHaveClass(/stale/);

  await mass.fill("7");
  await mass.press("Tab");
  await expect.poll(() => decodeURIComponent(page.url())).toContain("7 kg on slope 25°");
  await expect(page.getByLabel("Find a value for mass")).toBeFocused();

  // Two changes, one right after the other: neither is lost.
  await page.evaluate(() => {
    for (const [id, value] of [["field-0", "8"], ["field-1", "35"]]) {
      const input = document.getElementById(id);
      input.focus();
      input.value = value;
      input.dispatchEvent(new Event("input"));
      input.dispatchEvent(new Event("change"));
    }
  });
  await expect.poll(() => decodeURIComponent(page.url())).toContain("8 kg on slope 35°");
});

test("a number that is selected when the page is drawn anew stays selected", async ({page}) => {
  await openProblem(page, SLOPE);
  const slope = page.getByLabel("slope", {exact: true});
  await page.getByLabel("mass", {exact: true}).fill("6");
  await slope.click();
  // By keyboard, as a student would: the box may be drawn anew at any moment.
  await page.keyboard.press("ControlOrMeta+a");
  // On a slow computer the new solution arrives only now, before the first key.
  await expect.poll(() => decodeURIComponent(page.url())).toContain("6 kg on slope 30°");
  await expect(page.locator(".outcome")).not.toHaveClass(/stale/);
  await page.waitForTimeout(300);
  await page.keyboard.type("25");
  await expect(slope).toHaveValue("25");
});

test("a button pressed right after typing a number still works, on the new number", async ({page}) => {
  await openProblem(page, SLOPE);
  await page.getByLabel("mass", {exact: true}).fill("6");
  const place = await page.getByRole("button", {name: "Let me try it myself"}).boundingBox();
  await page.mouse.move(place.x + 20, place.y + 10);
  await page.mouse.down();
  await page.waitForTimeout(400); // A slow finger: the answer is there before it lets go.
  await page.mouse.up();
  await expect(page.locator(".trying")).toBeVisible();
  expect(decodeURIComponent(page.url())).toContain("6 kg on slope 30°");
  await page.goto("about:blank");
  await openProblem(page, SLOPE);
  await page.getByLabel("mass", {exact: true}).fill("7");
  await page.click("text=Let me try it myself");
  await expect(page.locator(".trying")).toBeVisible();
  expect(decodeURIComponent(page.url())).toContain("7 kg on slope 30°");
});

test("typing the old value again brings the solution back", async ({page}) => {
  await openProblem(page, SLOPE);
  const mass = page.getByLabel("mass", {exact: true});
  await mass.fill("-5");
  await mass.press("Enter");
  await expect(page.locator(".problem-message")).toContainText("more than 0");
  await expect(page.locator(".solution")).toBeHidden();
  await mass.fill("5");
  await mass.press("Enter");
  await expect(page.locator(".solution")).toBeVisible();
  await expect(page.locator(".problem-message")).toBeEmpty();

  await page.click("text=Edit as text");
  await page.fill("#exact", "5 kg on slope 95°, μ = 0.2");
  await page.press("#exact", "Enter");
  await expect(page.locator(".solution")).toBeHidden();
  await page.fill("#exact", SLOPE);
  await page.press("#exact", "Enter");
  await expect(page.locator(".solution")).toBeVisible();
  await expect(page.locator(".problem-message")).toBeEmpty();
});

test("what was typed is still there after a reload and after the examples", async ({page}) => {
  await page.goto("./");
  await page.fill("#question", "Seven sheep of 40 kg pull a cart.");
  await page.reload();
  await expect(page.locator("#question")).toHaveValue("Seven sheep of 40 kg pull a cart.");
  await page.click("text=Worked examples");
  await page.goBack();
  await expect(page.locator("#question")).toHaveValue("Seven sheep of 40 kg pull a cart.");
  await page.click("#new");
  await expect(page.locator("#question")).toHaveValue("");
  await page.reload();
  await expect(page.locator("#question")).toHaveValue("");
});

// ----- Links, and the g they were made with ---------------------------------------------------

const chooseG = async (page, g) => {
  await page.click("#open-settings");
  await page.getByLabel(`${g} m/s²`, {exact: true}).check();
  await page.click("#settings .primary");
};

test("a link keeps its g, whatever is chosen in Settings", async ({page}) => {
  await page.goto("./");
  await chooseG(page, "10");
  await openProblem(page, SLOPE);
  await expect(answers(page)).toContainText("a = 3.20 m/s²");
  await expect(page.locator(".other-g")).toHaveText("This problem uses g = 9.8 m/s². In Settings you chose 10 m/s².");
  // Chosen on this page, the g is used here.
  await chooseG(page, "9.81");
  await expect(answers(page)).toContainText("a = 3.21 m/s²");
  await expect(page.locator(".other-g")).toHaveCount(0);
});

test("examples in Help use the chosen g", async ({page}) => {
  await page.goto("./");
  await chooseG(page, "10");
  await page.click("#open-help");
  await page.locator("#help").getByText(SLOPE, {exact: true}).click();
  await expect(answers(page)).toContainText("a = 3.27 m/s²");
  await expect(page.locator("#help")).toBeHidden();
  await expect(page.locator(".other-g")).toHaveCount(0);
});

test("a typed g wins over Settings", async ({page}) => {
  await page.goto("./");
  await chooseG(page, "9.81");
  await page.fill("#question", "5 kg on slope 30°; g = 10");
  await page.click("#solve");
  await expect(answers(page)).toContainText("a = 5.00 m/s²");
  await expect(page.locator(".other-g")).toContainText("uses g = 10 m/s². In Settings you chose 9.81 m/s²");
});

test("an old link with a question in words opens its problem", async ({page}) => {
  for (const question of [QUESTION, "Seven sheep pull a cart."]) {
    await page.goto("about:blank");
    await openProblem(page, PULLEY, `&q=${encodeURIComponent(question)}`);
    await expect(answers(page)).toContainText("T = 29.4 N");
    await expect(page.locator(".question")).not.toContainText(question);
    await expect(page.locator(".question .notes")).toHaveCount(0);
  }
  await page.goto("about:blank");
  await page.goto(`./${link(SLOPE, `&q=${encodeURIComponent(QUESTION)}&try=1`)}`);
  await expect(page.locator(".trying")).toBeVisible();
  // What is made from it has no question any more.
  await page.click("text=Show the whole solution");
  await expect(answers(page)).toContainText("a = 3.20 m/s²");
  expect(page.url().endsWith(link(SLOPE))).toBe(true);
});

test("another one like this is only offered where there can be one", async ({page}) => {
  const another = page.getByRole("button", {name: "Another one like this"});
  for (const text of ["m₁ hanging — rope over pulley — m₂ hanging", "m on slope θ"]) {
    await page.goto("about:blank");
    await openProblem(page, text);
    await page.waitForTimeout(300);
    await expect(another).toBeHidden();
  }
  await page.goto("about:blank");
  await openProblem(page, "box on lorry, μ = 0.35");
  await another.click();
  await expect(page.locator(".trying")).toBeVisible();
});
