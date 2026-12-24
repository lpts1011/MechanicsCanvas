// Asking, reading, changing and sharing.
const {test, expect, SLOPE, PULLEY, QUESTION, link, openProblem} = require("./helpers");

const answers = (page) => page.locator(".result .answers");

test("a pasted question is solved and what was read is shown", async ({page}) => {
  await page.goto("./");
  await expect(page.locator("#question")).toBeFocused();
  await page.fill("#question", QUESTION);
  await page.click("#solve");
  await expect(answers(page)).toContainText("a = 2.32 m/s²");
  await expect(answers(page)).toContainText("T = 37.4 N");
  await expect(page.locator(".question h1")).toHaveText("Your question");
  await expect(page.locator(".question .words")).toHaveText(QUESTION);
  // The app also says the problem in its own words, so that a wrong reading shows.
  await expect(page.locator(".question .reading")).toContainText("I read this as: Block A of mass");
  expect(await page.locator(".question .fact").count()).toBeGreaterThan(3);
  await expect(page.locator(".steps .step").first()).toBeVisible();
  await expect(page.locator(".checked")).toBeVisible();
  // The address holds the problem and the question, and opens the same page.
  const address = page.url();
  expect(address).toContain("#p=");
  await page.goto("about:blank");
  await page.goto(address);
  await expect(answers(page)).toContainText("a = 2.32 m/s²");
  await expect(page.locator(".question .words")).toHaveText(QUESTION);
});

test("a question in parts gets a tab for each", async ({page}) => {
  await page.goto("./");
  await page.fill(
    "#question",
    "A 20 kg crate is at rest on a level warehouse floor. The coefficient of static friction " +
      "between the crate and the floor is 0.45 and the coefficient of kinetic friction is 0.30. A " +
      "worker pushes the crate horizontally with a force of 75 N. (a) What is the friction force on " +
      "the crate? (b) The worker now increases the push to 100 N. What is the acceleration of the crate?"
  );
  await page.click("#solve");
  await expect(answers(page)).toContainText("f = 75.0 N");
  await page.getByRole("button", {name: "Part (b)"}).click();
  await expect(answers(page)).toContainText("a = 2.06 m/s²");
  await expect(page.getByRole("button", {name: "Part (b)"})).toHaveAttribute("aria-pressed", "true");
  await page.reload();
  await expect(answers(page)).toContainText("a = 2.06 m/s²");
  await expect(page.getByRole("button", {name: "Part (a)"})).toBeVisible();
});

test("a question asked before the solver is ready is answered when it is", async ({page}) => {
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
  await page.fill("#question", SLOPE);
  await page.keyboard.press("ControlOrMeta+Enter");
  await expect(page.locator("#engine-state")).toContainText("Your question is next");
  release();
  await expect(answers(page)).toContainText("a = 3.20 m/s²");
});

test("something unreadable gives a message, never an old solution", async ({page}) => {
  await openProblem(page, SLOPE);
  await page.click("text=Change the question");
  await page.fill("#question", "A sheep of 5 lbs <img src=x onerror=alert(1)> thinks about cheese.");
  await page.click("#solve");
  await expect(page.locator(".failure .error")).toBeVisible();
  await expect(page.locator(".solution")).toBeHidden();
  expect(await page.locator("#failure img").count()).toBe(0);
  await page.locator("#failure .links .link").first().click();
  await expect(answers(page)).toContainText("a = 3.20 m/s²");
});

test("a question that cannot be read can be translated by a chat", async ({page, context}) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await openProblem(page, SLOPE);
  await page.click("text=Change the question");
  await page.fill("#question", "Seven sheep of 40 kg pull a cart up a hill in the rain.");
  await page.click("#solve");
  await page.click("text=Copy for an AI chat");
  await expect(page.locator("#failure")).toContainText("Copied");
  const request = await page.evaluate(() => navigator.clipboard.readText());
  expect(request).toContain("Do NOT solve it");
  expect(request).toContain("Seven sheep");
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

test("what was assumed is in plain sight, and the reading can be corrected", async ({page}) => {
  await page.goto("./");
  await page.fill("#question", "A 5 kg block is released from rest on a slope at 30°. Find the acceleration of the block.");
  await page.click("#solve");
  const notes = page.locator(".question .notes");
  await expect(notes).toBeVisible();
  await expect(notes).toContainText("friction");
  expect(await notes.evaluate((node) => node.closest("details") === null)).toBe(true);
  expect(await notes.evaluate((node) => node.previousElementSibling.className)).toBe("reading");
  await expect(page.locator(".facts")).toBeHidden();
  await page.click("text=What I understood");
  await expect(page.locator(".facts")).toBeVisible();
  await expect(page.locator("#sheet .sheet-note").first()).toContainText("friction");
  await expect(page.locator(".question-tools")).toContainText("Not what you meant?");
  await page.click("text=Edit it as text");
  await expect(page.locator("#exact")).toHaveValue(/5 kg on slope 30°/);
  await page.click("text=Change the question");
  await expect(page.locator("#question")).toHaveValue(/^A 5 kg block/);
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

test("examples are shown by topic, and the topic is remembered", async ({page}) => {
  await page.goto("./");
  const cards = page.locator(".card:visible");
  await expect(cards.first()).toContainText("Block on a slope");
  const few = await cards.count();
  await page.getByRole("button", {name: "Ropes and pulleys"}).click();
  await expect(cards.first()).toContainText("pulley");
  await page.reload();
  await expect(page.getByRole("button", {name: "Ropes and pulleys"})).toHaveAttribute("aria-pressed", "true");
  await expect(cards.first()).toContainText("pulley");
  await page.getByRole("button", {name: "All", exact: true}).click();
  expect(await cards.count()).toBeGreaterThan(3 * few);
  await expect(page.locator(".topic h3:visible")).toHaveCount(5);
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
  await page.locator(".card").first().click();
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

test("a solver that cannot start says so, and can be tried again with the same question", async ({page}) => {
  let broken = true;
  await page.route("**/engine.zip", async (route) => {
    if (broken) await route.fulfill({status: 200, body: "not a zip"});
    else await route.continue();
  });
  page.removeAllListeners("console");
  await page.goto("./");
  await page.fill("#question", QUESTION);
  await page.click("#solve");
  await expect(page.locator("#engine-state")).toContainText("could not start");
  await expect(page.locator(".failure h2")).toHaveText("The solver is not working");
  await expect(page.locator(".failure .error")).toContainText("could not be loaded");
  // Nothing about how to write the question.
  await expect(page.locator("#failure")).not.toContainText("AI chat");
  await expect(page.locator("#failure")).not.toContainText("read");
  await expect(page.locator("#question")).toHaveValue(QUESTION);
  await page.getByRole("button", {name: "Try again"}).click();
  await expect(page.locator(".failure h2")).toBeVisible();
  broken = false;
  await page.getByRole("button", {name: "Try again"}).click();
  await expect(answers(page)).toContainText("a = 2.32 m/s²");
  // A link that arrives while the solver is broken can be tried again too.
  broken = true;
  await page.goto("about:blank");
  await page.goto(`./${link(SLOPE)}`);
  await expect(page.locator(".failure h2")).toHaveText("The solver is not working");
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

const PARTS =
  "A 4 kg block on a rough slope inclined at 30° is connected by a light rope over a smooth pulley to " +
  "a 5 kg block that hangs freely. The coefficient of friction is 0.25. (a) Find the acceleration of " +
  "the blocks. (b) The 5 kg block is replaced by a 3 kg block. Find the tension in the rope.";

test("the question is kept after a number was changed", async ({page}) => {
  await page.goto("./");
  await page.fill("#question", PARTS);
  await page.click("#solve");
  await expect(page.getByRole("button", {name: "Part (b)"})).toBeVisible();
  const mass = page.getByLabel("A: mass", {exact: true});
  for (const value of ["6", "7"]) {
    await mass.fill(value);
    await mass.press("Enter");
    await expect.poll(() => decodeURIComponent(page.url())).toContain(`${value} kg on slope`);
  }
  await expect(page.locator(".way-back")).toBeVisible();
  await page.reload();
  await page.click("text=Back to your question");
  await expect(page.locator(".question .words")).toHaveText(PARTS);
  await page.getByRole("button", {name: "Part (b)"}).click();
  await expect(answers(page)).toContainText("T = ");
  // Put back by hand, the number brings the question back.
  await mass.fill("6");
  await mass.press("Enter");
  await expect(page.locator(".way-back")).toBeVisible();
  await mass.fill("4");
  await mass.press("Enter");
  await expect(page.locator(".question .words")).toHaveText(PARTS);
  await expect(page.getByRole("button", {name: "Part (b)"})).toHaveAttribute("aria-pressed", "true");
  await mass.fill("6");
  await mass.press("Enter");
  await expect(page.locator(".way-back")).toBeVisible();
  await page.click("text=Change the question");
  await expect(page.locator("#question")).toHaveValue(PARTS);
});

test("the draft of a question is still there after a reload and after the examples", async ({page}) => {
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
const TWO =
  "A box rests on a slope at 20°. The mass is 5 kg. (a) Find the friction if μ = 0.5. " +
  "(b) The slope is now 40°. Find the acceleration.";

test("a link keeps its g, its notes and its parts, whatever is chosen in Settings", async ({page}) => {
  await page.goto("./");
  await page.fill("#question", TWO);
  await page.click("#solve");
  await expect(answers(page)).toContainText("f = 16.8 N");
  await expect(page.locator(".other-g")).toHaveCount(0);
  const address = page.url();
  const notes = await page.locator(".question .notes").textContent();
  const facts = await page.locator(".question .fact").count();
  await page.click("#new");
  await chooseG(page, "10");
  await page.goto("about:blank");
  await page.goto(address);
  await expect(answers(page)).toContainText("f = 16.8 N");
  await expect(page.locator(".question .notes")).toHaveText(notes);
  await expect(page.locator(".question .fact")).toHaveCount(facts);
  await expect(page.locator(".other-g")).toHaveText("This problem uses g = 9.8 m/s². In Settings you chose 10 m/s².");
  await page.getByRole("button", {name: "Part (b)"}).click();
  await expect(answers(page)).toContainText("a = 6.30 m/s²");
  // Chosen on this page, the g is used here, and the parts stay.
  await chooseG(page, "9.81");
  await expect(answers(page)).toContainText("a = 6.31 m/s²");
  await expect(page.locator(".other-g")).toHaveCount(0);
  await expect(page.getByRole("button", {name: "Part (b)"})).toHaveAttribute("aria-pressed", "true");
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

test("a g in the question wins over Settings", async ({page}) => {
  await page.goto("./");
  await page.fill("#question", "A 5 kg block slides down a smooth slope at 30°. Use g = 10 m/s². Find the acceleration.");
  await page.click("#solve");
  await expect(answers(page)).toContainText("a = 5.00 m/s²");
  await expect(page.locator(".other-g")).toContainText("uses g = 10 m/s²");
  await chooseG(page, "9.81");
  await expect(page.locator(".other-g")).toContainText("you chose 9.81 m/s²");
  await expect(answers(page)).toContainText("a = 5.00 m/s²");
});

test("a link whose question is now read differently says so", async ({page}) => {
  const other = "2 kg hanging — rope over pulley — 9 kg hanging";
  const question = "A 5 kg block rests on a slope at 30°. The coefficient of friction is 0.2. Find the acceleration.";
  await openProblem(page, other, `&q=${encodeURIComponent(question)}`);
  await expect(answers(page)).toContainText("a = 6.24 m/s²");
  await expect(page.locator(".question h1")).toHaveText("The problem");
  await expect(page.locator(".question .words")).toContainText("9 kg");
  await expect(page.locator(".question .notes")).toContainText("now read as a different problem");
  await expect(page.locator(".question .notes q")).toHaveText(question);
  await expect(page.locator("#sheet .words")).toContainText("9 kg");
  await page.click("text=Solve the question as it is read now");
  await expect(answers(page)).toContainText("a = 3.20 m/s²");
  await expect(page.locator(".question .words")).toHaveText(question);
  await expect(page.locator(".question .notes")).toHaveCount(0);

  await page.goto("about:blank");
  await openProblem(page, other, `&q=${encodeURIComponent("Seven sheep pull a cart.")}`);
  await expect(page.locator(".question .notes")).toContainText("I cannot read");
  await expect(page.getByText("Solve the question as it is read now")).toHaveCount(0);
  await page.getByLabel("A: mass", {exact: true}).fill("3");
  await page.keyboard.press("Enter");
  await expect(page.locator(".question .notes, .way-back")).toHaveCount(0);
  await page.click("text=Change the question");
  await expect(page.locator("#question")).toHaveValue("Seven sheep pull a cart.");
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

test("notes about the first part are not shown beside another part", async ({page}) => {
  await page.goto("./");
  const shown = await page.evaluate(async () => {
    const {notesOf} = await import("./js/question.js");
    const reading = {text: "a", others: [{text: "b"}], notes: ["own", "both"], own_notes: ["own"]};
    return ["a", "b"].map((text) => notesOf({reading, text}));
  });
  expect(shown).toEqual([["own", "both"], ["both"]]);
});
