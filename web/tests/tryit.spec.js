// "Let me try first": drawing the forces, deciding, and answering.
const {test, expect, SLOPE, PULLEY, openProblem, draw} = require("./helpers");

test("a wrong arrow is explained, then the whole way to the answer", async ({page}) => {
  await openProblem(page, SLOPE, "&try=1");
  // Nothing gives the answer away.
  await expect(page.locator(".answers")).toHaveCount(0);
  await expect(page.locator(".trying")).not.toContainText("3.20");
  await expect(page.locator(".picture g.force")).toHaveCount(0);

  // It slides down, so friction points up the slope. Draw it down, by mistake.
  await draw(page, "weight", 165, 260);
  await draw(page, "normal", 112, 75);
  await draw(page, "friction", 80, 212);
  await expect(page.locator(".arrows li").nth(1)).toContainText("at right angles to the slope, away");
  await expect(page.locator(".arrows li").nth(2)).toContainText("down the slope");
  await page.click("text=Check my diagram");
  await expect(page.locator(".arrows li").nth(0).locator(".remark.right")).toBeVisible();
  await expect(page.locator(".arrows li").nth(2).locator(".remark.wrong")).toBeVisible();

  // Turn it round by dragging its tip.
  await page.locator(".arrows .turn").nth(2).click();
  const box = await page.locator(".board svg").boundingBox();
  const at = (x, y) => [box.x + (x / 330) * box.width, box.y + (y / 330) * box.height];
  await page.mouse.move(...at(100, 200));
  await page.mouse.down();
  await page.mouse.move(...at(165, 60), {steps: 4});
  await page.mouse.move(...at(250, 114), {steps: 4});
  await page.mouse.up();
  await page.click("text=Check my diagram");
  await expect(page.locator(".remarks .right")).toContainText("every force");
  await page.click("text=Go on");

  await expect(page.getByRole("heading", {name: "2. Does it slide?"})).toBeFocused();
  await page.click("text=It slides");
  await expect(page.locator(".stage .friction")).toContainText("so it slides");
  await page.locator(".stage >> nth=1").getByText("Go on").click();

  // Steps are closed: first a hint, then the step.
  const step = page.locator(".closed .step").first();
  await expect(step.locator(".lines")).toHaveCount(0);
  await step.getByText("Hint").click();
  await expect(step.locator(".hint")).toBeVisible();
  await step.getByText("Show this step").click();
  await expect(step.locator(".lines")).toBeVisible();

  const answer = page.getByLabel(/acceleration a =/);
  await answer.fill("4.9");
  await answer.press("Enter");
  await expect(page.locator(".answer-box .remark.wrong")).toBeVisible();
  await answer.fill("3.2");
  await answer.press("Enter");
  await expect(page.locator(".answer-box .remark.right")).toBeVisible();
  await expect(page.getByText("That is everything the question asks for.")).toBeVisible();
  await page.click("text=Compare with the whole solution");
  await expect(page.locator(".result .answers")).toContainText("a = 3.20 m/s²");
  await page.goBack();
  await expect(page.locator(".trying")).toBeVisible();
});

test("force of motion is caught and can be deleted", async ({page}) => {
  await openProblem(page, "3 kg on slope 25°", "&try=1");
  await draw(page, "weight", 165, 260);
  await draw(page, "normal", 120, 70);
  await draw(page, "motion", 80, 205);
  await page.click("text=Check my diagram");
  await expect(page.locator(".arrows li").nth(2).locator(".remark.wrong")).toBeVisible();
  await page.getByLabel("Delete Force of motion").click();
  await page.click("text=Check my diagram");
  await expect(page.locator(".remarks .right")).toContainText("every force");
});

test("show me one fills in the diagrams of both blocks", async ({page}) => {
  await openProblem(page, PULLEY, "&try=1");
  for (let n = 0; n < 4; n += 1) await page.click("text=Show me one");
  await expect(page.locator(".arrows li")).toHaveCount(4);
  await page.click("text=Show me one");
  await expect(page.locator(".remarks")).toContainText("Every force is there.");
  await page.click("text=Check my diagram");
  await page.click("text=Next: forces on b");
  await expect(page.locator(".arrows li")).toHaveCount(0);
  for (let n = 0; n < 2; n += 1) await page.click("text=Show me one");
  await page.click("text=Check my diagram");
  await expect(page.getByRole("button", {name: "Go on"})).toBeVisible();
});

test("the unknown is not given away in the pictures", async ({page}) => {
  await openProblem(page, "? kg hanging — rope over pulley — 5 kg hanging, a = 2.45 m/s² down; find m T", "&try=1");
  await expect(page.locator(".picture svg")).toContainText("? kg");
  expect(await page.locator("#app").innerHTML()).not.toMatch(/>\s*3 kg\s*</);
});

test("given forces are in the picture but have to be drawn; asked values are not shown", async ({page}) => {
  await openProblem(page, "5 kg on slope ?°, μ = 0.3, F = 40 N up, constant speed up", "&try=1");
  await expect(page.locator(".picture g.force[data-kind=applied]")).toHaveCount(1);
  await expect(page.locator(".picture g.force")).toHaveCount(1);
  await expect(page.locator(".picture svg")).toHaveAttribute("aria-label", "Picture of the problem");
  await expect(page.locator(".board g.force")).toHaveCount(0);
  await expect(page.locator(".arrows li")).toHaveCount(0);
  const angles = await page.locator(".picture svg text").allTextContents();
  expect(angles.filter((text) => /°/.test(text))).toEqual([]);
});

test("the steps keep the numbers that the remarks mention", async ({page}) => {
  await openProblem(page, PULLEY);
  const titles = await page.locator(".step-title").allTextContents();
  await page.click("text=Let me try it myself");
  await page.click("text=Skip the drawing");
  await page.click("text=It slides");
  await page.locator(".stage").nth(1).getByText("Go on").click();
  const closed = await page.locator(".closed .step h3").allTextContents();
  expect(closed.length).toBeGreaterThan(2);
  for (const title of closed) expect(titles).toContain(title);
});

test("keyboard only", async ({page}) => {
  await page.goto("./");
  await page.locator("#question").focus();
  await page.keyboard.type(SLOPE);
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await expect(page.locator("#try-first")).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", {name: "1. Draw the forces"})).toBeFocused();

  const turn = async (kind, words) => {
    await page.locator(`[data-kind="${kind}"].kind`).focus();
    await page.keyboard.press("Enter");
    const slider = page.locator(".turn[data-selected]");
    await expect(slider).toBeFocused();
    for (let n = 0; n < 90; n += 1) {
      await page.keyboard.press("ArrowLeft");
      if ((await slider.getAttribute("aria-valuetext")) === words) return;
    }
    throw new Error(`never pointed ${words}`);
  };
  await turn("weight", "straight down");
  await turn("normal", "at right angles to the slope, away from it");
  await turn("friction", "up the slope");
  await turn("tension", "to the left");
  await page.keyboard.press("Delete");
  await expect(page.locator(".arrows li")).toHaveCount(3);
  await page.getByText("Check my diagram").focus();
  await page.keyboard.press("Enter");
  await expect(page.locator(".remarks .right")).toBeVisible();
});

// ----- What a try keeps, and what it does not say ----------------------------------------------

const said = (page) => page.locator("#announce");
const STACK = "3 kg on top of 5 kg, μs = 0.5 between, μk = 0.4 between";

test("nothing is said about the result while trying", async ({page}) => {
  await openProblem(page, SLOPE, "&try=1");
  const mass = page.getByLabel("mass", {exact: true});
  await mass.fill("6");
  await mass.press("Enter");
  await expect(said(page)).toHaveText("The problem has changed. Start with the forces.");
  const heard = [];
  await page.exposeFunction("hear", (words) => heard.push(words));
  await page.evaluate(() => {
    const place = document.getElementById("announce");
    new MutationObserver(() => window.hear(place.textContent)).observe(place, {childList: true});
  });
  await page.click("#open-settings");
  await page.getByLabel("4", {exact: true}).check();
  await page.getByLabel("Normal force").selectOption("R");
  await page.click("#settings .primary");
  await expect(page.getByLabel("mass", {exact: true})).toHaveValue("6");
  await page.waitForTimeout(300);
  expect(heard.join(" ")).not.toMatch(/slides|m\/s²/);
});

test("settings, reload and back keep what was done in a try; a changed number starts again", async ({page}) => {
  await openProblem(page, SLOPE, "&try=1");
  await draw(page, "weight", 165, 260);
  await draw(page, "friction", 80, 212);
  await page.click("text=Check my diagram");
  await expect(page.locator(".arrows .remark.wrong")).toBeVisible();
  await page.click("text=Skip the drawing");
  await page.click("text=It slides");
  await page.locator(".stage").nth(1).getByText("Go on").click();
  await page.locator(".closed .step").first().getByText("Hint").click();
  const answer = page.getByLabel(/acceleration a =/);
  await answer.fill("4.9");
  await answer.press("Enter");
  await expect(page.locator(".answer-box .remark.wrong")).toBeVisible();

  const kept = async () => {
    await expect(page.locator(".arrows li")).toHaveCount(2);
    await expect(page.locator(".arrows li").nth(0)).toContainText("straight down");
    await expect(page.locator(".arrows li").nth(1).locator(".remark.wrong")).toBeVisible();
    await expect(page.locator(".stage .friction")).toContainText("so it slides");
    await expect(page.locator(".closed .step").first().locator(".hint")).toBeVisible();
    await expect(answer).toHaveValue("4.9");
    await expect(page.locator(".answer-box .remark.wrong")).toBeVisible();
  };
  await page.click("#open-settings");
  await page.getByLabel("2", {exact: true}).check();
  await page.getByLabel("Normal force").selectOption("R");
  await page.click("#settings .primary");
  await kept();
  await page.reload();
  await kept();
  await page.click("text=Show the whole solution");
  await expect(page.locator(".result")).toBeVisible();
  await page.goBack();
  await kept();
  await page.goto("problems/");
  await page.goBack();
  await kept();

  const mass = page.getByLabel("mass", {exact: true});
  await mass.fill("6");
  await mass.press("Enter");
  await expect(page.locator(".arrows li")).toHaveCount(0);
  await expect(page.locator(".stage:visible")).toHaveCount(1);
});

test("stacked blocks: whether they move together is decided before the boxes are shown", async ({page}) => {
  for (const [more, choice, reason, boxes] of [
    ["F = 30 N on top", "The upper block slips", "so the upper block slips", 2],
    ["F = 5 N on top", "They move together", "so they do move together", 1],
    ["μ = 0.2 below, F = 10 N on bottom", "Nothing moves", "so nothing moves", 1],
  ]) {
    await page.goto("about:blank");
    await openProblem(page, `${STACK}, ${more}`, "&try=1");
    await page.click("text=Skip the drawing");
    await expect(page.getByRole("heading", {name: "2. Do they move together?"})).toBeFocused();
    await expect(page.locator(".answer-box").first()).toBeHidden();
    const choices = page.locator(".stage").nth(1).locator(".actions").first().locator("button");
    await expect(choices).toHaveCount(more.includes("below") ? 3 : 2);
    await page.getByRole("button", {name: choice}).click();
    await expect(page.locator(".stage").nth(1)).toContainText("✓ Right.");
    await expect(page.locator(".stage").nth(1)).toContainText(reason);
    await page.locator(".stage").nth(1).getByText("Go on").click();
    await expect(page.locator(".answer-box")).toHaveCount(boxes);
  }
  // The largest force is asked for: there is nothing to decide.
  await page.goto("about:blank");
  await openProblem(page, "2 kg on top of 6 kg, μ = 0.4 between; find F", "&try=1");
  await page.click("text=Skip the drawing");
  await expect(page.getByRole("heading", {name: "2. Work it out"})).toBeFocused();
});

test("a bare number is right where the unit is printed beside the box", async ({page}) => {
  await openProblem(page, "4 kg on slope 30°, μ = 0.25 — rope over pulley — 5 kg hanging; find a T", "&try=1");
  await page.click("text=Skip the drawing");
  await page.click("text=It slides");
  await page.locator(".stage").nth(1).getByText("Go on").click();
  for (const typed of ["37.4", "T = 37.4", "37.4 N"]) {
    await page.getByLabel(/tension T =/).fill(typed);
    await page.getByLabel(/tension T =/).press("Enter");
    await expect(page.locator(".answer-box .remark.right"), typed).toHaveText("✓ Right.");
    await page.getByLabel(/tension T =/).fill("1");
    await page.getByLabel(/tension T =/).press("Enter");
    await expect(page.locator(".answer-box .remark.wrong")).toBeVisible();
  }
  await page.getByLabel(/tension T =/).fill("37.4 kg");
  await page.getByLabel(/tension T =/).press("Enter");
  await expect(page.locator(".answer-box .remark.wrong")).toContainText("the unit is not");
});

for (const [width, height] of [[320, 256], [568, 320], [360, 640], [375, 553]]) {
  test(`the diagram never covers what has the focus, ${width} × ${height}`, async ({page}) => {
    await page.setViewportSize({width, height});
    await openProblem(page, SLOPE, "&try=1");
    const hidden = () =>
      page.evaluate(() => {
        const node = document.activeElement;
        const {left, right, top, bottom} = node.getBoundingClientRect();
        const seen = [top + 3, bottom - 3].every((y) => {
          const found = document.elementFromPoint((left + right) / 2, y);
          return found && (node.contains(found) || found.contains(node));
        });
        return seen ? "" : `${node.className} ${node.textContent.slice(0, 40)}`;
      });
    const tab = async (key) => {
      for (let n = 0; n < 22; n += 1) {
        await page.keyboard.press(key);
        if (await page.evaluate(() => Boolean(document.activeElement.closest(".stage")))) {
          expect(await hidden(), `${key} ${n}`).toBe("");
        }
      }
    };
    await page.getByText("Skip the drawing").focus();
    await tab("Shift+Tab");
    await page.locator('[data-kind="weight"].kind').focus();
    await page.keyboard.press("Enter");
    await expect(page.locator(".turn[data-selected]")).toBeFocused();
    expect(await hidden()).toBe("");
    await tab("Tab");
    await tab("Shift+Tab");
  });
}

test.describe("on a phone", () => {
  test.use({viewport: {width: 375, height: 667}, hasTouch: true, isMobile: true});

  test("drawing by touch", async ({page}) => {
    await openProblem(page, "5 kg hanging, F = 80 N up", "&try=1");
    for (const [kind, y] of [["weight", 260], ["applied", 60]]) {
      await page.locator(`[data-kind="${kind}"].kind`).tap();
      const board = page.locator(".board svg");
      await expect(board).toBeInViewport();
      const box = await board.boundingBox();
      await page.touchscreen.tap(box.x + box.width / 2, box.y + (y / 330) * box.height);
    }
    await expect(page.locator(".arrows li").nth(0)).toContainText("straight down");
    await expect(page.locator(".arrows li").nth(1)).toContainText("straight up");
    await page.getByText("Check my diagram").tap();
    await expect(page.locator(".remarks .right")).toBeVisible();
  });
});
