// What a program can check about accessibility: names, structure, contrast, and the Tab key.
const {test, expect, PULLEY, SLOPE, QUESTION, openProblem} = require("./helpers");

// Runs in the page and returns what is wrong, in words.
function audit() {
  const wrong = [];
  const about = (node) => node.outerHTML.replace(/\s+/g, " ").slice(0, 110);
  const seen = (node) => node.checkVisibility({visibilityProperty: true});
  const all = (selector) => [...document.querySelectorAll(selector)].filter(seen);
  const modal = document.querySelector("dialog[open]");
  const active = (node) => !modal || modal.contains(node);

  const text = (node) => {
    if (node.nodeType === Node.TEXT_NODE) return node.textContent;
    if (node.nodeType !== Node.ELEMENT_NODE || node.getAttribute("aria-hidden") === "true") return "";
    return node.getAttribute("aria-label") ?? node.getAttribute("alt") ?? [...node.childNodes].map(text).join("");
  };
  const name = (node) => {
    const by = node.getAttribute("aria-labelledby");
    if (by) return by.split(" ").map((id) => text(document.getElementById(id))).join(" ");
    if (node.getAttribute("aria-label")) return node.getAttribute("aria-label");
    if (node.labels?.length) return [...node.labels].map(text).join(" ");
    return node.matches("input, select, textarea") ? "" : text(node);
  };
  for (const node of all("a, button, input, select, textarea, summary, dialog, [role=slider], [role=group], nav, section[aria-labelledby]")) {
    if (!name(node).trim()) wrong.push(`no name: ${about(node)}`);
  }
  for (const node of all("img:not([alt])")) wrong.push(`no alt: ${about(node)}`);
  for (const node of all("svg")) {
    const hidden = node.closest("[aria-hidden=true]");
    if (!hidden && !(node.getAttribute("role") === "img" && node.getAttribute("aria-label"))) {
      wrong.push(`unnamed drawing: ${about(node)}`);
    }
  }
  const ids = [...document.querySelectorAll("[id]")].map((node) => node.id);
  for (const id of ids.filter((id, n) => ids.indexOf(id) !== n)) wrong.push(`id twice: ${id}`);
  for (const node of document.querySelectorAll("[for]")) {
    if (!document.getElementById(node.htmlFor)) wrong.push(`label for nothing: ${about(node)}`);
  }
  for (const node of all("[aria-describedby], [aria-controls]")) {
    const id = node.getAttribute("aria-describedby") ?? node.getAttribute("aria-controls");
    if (!document.getElementById(id)) wrong.push(`points at nothing: ${about(node)}`);
  }
  if (document.querySelector("[tabindex]:not([tabindex='0'], [tabindex='-1'])")) wrong.push("tabindex above 0");
  if (!document.documentElement.lang) wrong.push("no language");
  if (all("main").length !== 1) wrong.push("not one main part");

  const headings = all("h1, h2, h3, h4").filter((node) => !node.closest("dialog"));
  if (headings.filter((node) => node.matches("h1")).length !== 1) wrong.push("not one h1");
  let level = 0;
  for (const node of headings) {
    const next = Number(node.tagName[1]);
    if (next > level + 1) wrong.push(`heading level skipped: ${about(node)}`);
    level = next;
  }

  const parse = (colour) => (colour.match(/[\d.]+/g) ?? [0, 0, 0, 0]).map(Number);
  const light = (colour) => {
    const [r, g, b] = colour.slice(0, 3).map((value) => {
      const part = value / 255;
      return part <= 0.04045 ? part / 12.92 : ((part + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const contrast = (a, b) => {
    const [high, low] = [light(a), light(b)].sort((x, y) => y - x);
    return (high + 0.05) / (low + 0.05);
  };
  const behind = (node) => {
    for (let at = node; at; at = at.parentElement) {
      const colour = parse(getComputedStyle(at).backgroundColor);
      if ((colour[3] ?? 1) > 0.99) return colour;
    }
    return [255, 255, 255];
  };
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const node = walker.currentNode.parentElement;
    if (!walker.currentNode.textContent.trim() || !seen(node) || !active(node)) continue;
    if (node.closest(":disabled, .sr, script, style, option")) continue;
    const style = getComputedStyle(node);
    const drawn = node.closest("svg");
    const size = parseFloat(style.fontSize);
    const large = size >= 24 || (size >= 18.66 && Number(style.fontWeight) >= 700);
    const ratio = contrast(parse(drawn ? style.fill : style.color), behind(drawn ? drawn.parentElement : node));
    if (ratio < (large ? 3 : 4.5)) wrong.push(`contrast ${ratio.toFixed(2)}: ${about(node)}`);
  }
  return [...new Set(wrong)];
}

// Tabs through the page: every control is reached once, in the order it is written in, and
// shows that it has the focus.
async function tabbing(page) {
  await page.evaluate(() => {
    // Start from the top, wherever the focus was.
    document.body.tabIndex = -1;
    document.body.focus();
    document.body.removeAttribute("tabindex");
  });
  const count = await page.evaluate(() => {
    const all = [...document.querySelectorAll("a[href], button, input, select, textarea, summary, [tabindex='0']")];
    const reachable = all.filter((node) => node.checkVisibility() && !node.disabled);
    reachable.forEach((node, n) => (node.dataset.place = n));
    return reachable.length;
  });
  const visited = [];
  for (let n = 0; n < count; n += 1) {
    await page.keyboard.press("Tab");
    visited.push(
      await page.evaluate(() => {
        const node = document.activeElement;
        const {outlineStyle, outlineWidth} = getComputedStyle(node);
        return [Number(node.dataset.place), outlineStyle !== "none" && parseFloat(outlineWidth) >= 2];
      })
    );
  }
  expect(visited.map(([place]) => place)).toEqual(Array.from({length: count}, (_, n) => n));
  expect(visited.every(([, outlined]) => outlined)).toBe(true);
}

test("the audit itself notices faults", async ({page}) => {
  await page.goto("./");
  await page.evaluate(() => {
    document.getElementById("main").insertAdjacentHTML(
      "beforeend",
      '<h2>high</h2><h4>low</h4><button></button><input><p id="start">twice</p><p class="faint">hard to read</p><svg width="9" height="9"></svg>'
    );
    document.querySelector(".faint").style.color = "#a0a0a0";
  });
  const found = (await page.evaluate(audit)).join("\n");
  for (const fault of ["heading level", "no name: <button", "no name: <input", "id twice: start", "contrast", "unnamed drawing"]) {
    expect(found).toContain(fault);
  }
});

const LETTERS = "m₁ hanging — rope over pulley — m₂ hanging";
const ROW = "2 kg on floor — rope — 3 kg on floor — rope — 5 kg on floor, F = 40 N right";
const KNOT = "15 kg held, rope 37° left, rope 53° right";

for (const width of [1280, 375]) {
  test.describe(`${width} wide`, () => {
    test.use({viewport: {width, height: 800}});

    test("every screen passes the audit", async ({page}) => {
      const check = async (where) => expect(await page.evaluate(audit), where).toEqual([]);
      await page.goto("./");
      await check("start");
      await page.getByRole("button", {name: "All", exact: true}).click();
      await check("all set-ups");
      await page.getByLabel("Search").fill("lift");
      await check("a search");
      await page.getByLabel("Search").fill("zebra");
      await check("nothing found");
      await page.fill("#question", QUESTION);
      await page.click("#solve");
      await expect(page.locator(".failure")).toBeVisible();
      await check("a question in words");
      await page.fill("#question", "4 kg on slope 30°, μ = 0.25 — rope over pulley — 5 kg hanging");
      await page.click("#solve");
      await expect(page.locator(".graphs svg")).toHaveCount(2);
      await check("solution");
      await page.locator(".step-title").first().click();
      await check("a chosen step");
      await page.click("#open-settings");
      await check("settings");
      await page.click("#settings .primary");
      await page.click("#open-help");
      await check("help");
      await page.keyboard.press("Escape");
      await page.getByRole("button", {name: "Find a value for A: mass"}).click();
      await check("find a value");
      await page.keyboard.press("Escape");
      for (const text of [LETTERS, KNOT, ROW]) {
        await page.goto("about:blank");
        await openProblem(page, text);
        await check(text);
      }
      await page.goto("./");
      await page.fill("#question", "Tell me about cheese.");
      await page.click("#solve");
      await expect(page.locator(".failure")).toBeVisible();
      await check("not understood");
      for (const address of ["problems/", "problems/slope-pulley-hanging-mass/"]) {
        await page.goto(address);
        await check(address);
      }
    });

    test("trying passes the audit at every stage", async ({page}) => {
      const check = async (where) => expect(await page.evaluate(audit), where).toEqual([]);
      await openProblem(page, PULLEY, "&try=1");
      await expect(page.locator(".picture svg")).toBeVisible();
      await check("empty diagram");
      for (const kind of await page.locator(".kind").all()) {
        await kind.click();
        await page.keyboard.press("ArrowLeft");
      }
      await page.click("text=Check my diagram");
      await expect(page.locator(".arrows .remark").first()).toBeVisible();
      await check("marked diagram");
      await page.click("text=Skip the drawing");
      await page.click("text=It slides");
      await check("decided");
      await page.locator(".stage").nth(1).getByText("Go on").click();
      await page.locator(".answer-box input").first().fill("99");
      await page.keyboard.press("Enter");
      await expect(page.locator(".answer-box .remark.wrong")).toBeVisible();
      await page.locator(".closed .step").first().getByText("Show this step").click();
      await check("working it out");
    });
  });
}

test("the Tab key goes through each page in order", async ({page}) => {
  await page.goto("./");
  await tabbing(page);
  await openProblem(page, SLOPE);
  await tabbing(page);
  await page.goto("about:blank");
  await openProblem(page, SLOPE, "&try=1");
  await tabbing(page);
});

test("dialogs keep the focus and give it back", async ({page}) => {
  await openProblem(page, SLOPE);
  for (const [opener, dialog] of [["#open-settings", "#settings"], ["#open-help", "#help"], [".fields button", "#find"]]) {
    await page.locator(opener).first().focus();
    await page.keyboard.press("Enter");
    await expect(page.locator(dialog)).toBeVisible();
    expect(await page.evaluate((id) => document.querySelector(id).contains(document.activeElement), dialog)).toBe(true);
    await page.keyboard.press("Escape");
    await expect(page.locator(opener).first()).toBeFocused();
  }
});
