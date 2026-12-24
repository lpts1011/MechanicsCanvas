// Layout, printing, the static pages, and the two renderers for lines of working.
const {execFileSync} = require("node:child_process");
const path = require("node:path");
const {test, expect, SLOPE, PULLEY, link, openProblem} = require("./helpers");

const PYTHON = process.env.PYTHON || "python3";
const THREE = "2 kg on floor, μ = 0.1 — rope — 3 kg on floor, μ = 0.1 — rope — 5 kg on floor, μ = 0.1, F = 40 N right";
const LONG = "m on floor, μ = μ, F = F right at θ above; find a";

const overflow = (page) =>
  page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

test.describe("on a phone", () => {
  test.use({viewport: {width: 375, height: 667}, hasTouch: true, isMobile: true});

  test("nothing scrolls sideways and everything is big enough to touch", async ({page}) => {
    const small = () =>
      page.evaluate(() =>
        [...document.querySelectorAll("button, input:not([type=checkbox], [type=radio]), select, summary, .menubar a")]
          .filter((node) => node.offsetParent && node.getBoundingClientRect().height < 43.5)
          .map((node) => node.outerHTML.slice(0, 90))
      );
    await page.goto("./");
    for (const topic of await page.locator(".examples .tab").all()) {
      await topic.click();
      expect(await overflow(page)).toBe(0);
      expect(await small()).toEqual([]);
    }
    for (const text of [PULLEY, THREE, LONG, "3 kg on slope 25°, μ = 0.1, v = 4 m/s up; after 1 s"]) {
      for (const more of ["", "&try=1"]) {
        await page.goto("about:blank");
        await openProblem(page, text, more);
        expect(await overflow(page), text + more).toBe(0);
        expect(await small()).toEqual([]);
      }
    }
    for (const address of ["problems/", "problems/atwood-machine-formula/"]) {
      await page.goto(address);
      expect(await overflow(page)).toBe(0);
    }
  });
});

test.describe("on a small phone", () => {
  test.use({viewport: {width: 360, height: 640}, hasTouch: true, isMobile: true});

  test("long rows stay readable and slide in their pane", async ({page}) => {
    const five = Array(5).fill("2 kg on floor, μ = 0.1").join(" — rope — ") + ", F = 40 N right";
    const smallest = () =>
      page.locator(".picture svg").evaluate((svg) => {
        const sizes = [...svg.querySelectorAll("text")].map((node) => Number(node.getAttribute("font-size")));
        return Math.min(...sizes.filter((size) => size > 11)) * svg.getScreenCTM().a;
      });
    for (const [text, more] of [[THREE, ""], [five, ""], [five, "&try=1"]]) {
      await page.goto("about:blank");
      await openProblem(page, text, more);
      await expect(page.locator(".picture svg")).toBeVisible();
      expect(await smallest(), text + more).toBeGreaterThan(9);
      expect(await overflow(page)).toBe(0);
      const pane = page.locator(".picture .drawing");
      await expect(pane).toHaveAttribute("tabindex", "0");
      await expect(page.locator(".slides")).toBeVisible();
      await pane.focus();
      await page.keyboard.press("ArrowRight");
      await expect.poll(() => pane.evaluate((node) => node.scrollLeft)).toBeGreaterThan(0);
    }
    // A short one needs none of this.
    await page.goto("about:blank");
    await openProblem(page, SLOPE);
    await expect(page.locator(".slides")).toBeHidden();
    await expect(page.locator(".picture .drawing")).not.toHaveAttribute("tabindex");
    await page.goto("problems/three-blocks-in-a-row/");
    expect(await smallest()).toBeGreaterThan(9);
    expect(await overflow(page)).toBe(0);
  });
});

for (const width of [1280, 375]) {
  test(`every set-up shows its boxes without scrolling, ${width} wide`, async ({page}) => {
    await page.setViewportSize({width, height: 800});
    await page.goto("./");
    // Large enough to recognise the situation, and some of them in sight at once.
    const picture = await page.locator(".card img").first().boundingBox();
    expect(picture.width).toBeGreaterThan(140);
    expect(picture.y + picture.height).toBeLessThan(800);
    const texts = await page.locator(".card").evaluateAll((all) => all.map((card) => card.dataset.text));
    expect(texts.length).toBe(51);
    for (const text of texts) {
      await page.goto(`./${link(text)}`);
      await expect(page).toHaveTitle(`${text} · MechanicsCanvas`);
      const {y, height} = await page.locator(".fields").boundingBox();
      expect(y + height, text).toBeLessThan(800);
      expect(await page.locator(".field").count(), text).toBeGreaterThan(0);
      expect(await overflow(page), text).toBe(0);
    }
  });
}

test("two columns on a wide screen, and the picture stays in sight", async ({page}) => {
  await openProblem(page, PULLEY);
  const picture = page.locator(".picture");
  const working = await page.locator(".working").boundingBox();
  expect((await picture.boundingBox()).x).toBeGreaterThan(working.x + working.width);
  await page.locator(".steps .step").last().scrollIntoViewIfNeeded();
  await expect(picture).toBeInViewport();
});

test("printing gives one or two pages without the window", async ({page}) => {
  for (const [text, most] of [[SLOPE, 1], [PULLEY, 2], [THREE, 2]]) {
    await page.goto("about:blank");
    await openProblem(page, text);
    await expect(page.locator("#sheet .answers")).toBeAttached();
    const pdf = await page.pdf({preferCSSPageSize: true});
    const pages = pdf.toString("latin1").match(/\/Type\s*\/Page\b/g).length;
    expect(pages, text).toBeLessThanOrEqual(most);
  }
  await page.emulateMedia({media: "print"});
  await expect(page.locator("#app")).toBeHidden();
  await expect(page.locator("#sheet")).toContainText("Working");
});

test("the worksheet for trying has no answers on it", async ({page}) => {
  await openProblem(page, SLOPE, "&try=1");
  await expect(page.locator("#sheet .blank-answer")).toHaveCount(1);
  await expect(page.locator("#sheet")).not.toContainText("3.20");
  await expect(page.locator("#sheet g.force")).toHaveCount(0);
});

test.describe("without JavaScript", () => {
  test.use({javaScriptEnabled: false});

  test("the worked examples can be read", async ({page}) => {
    await page.goto("problems/");
    const links = await page.locator("a.card").evaluateAll((all) => all.map((a) => a.getAttribute("href")));
    expect(links.length).toBeGreaterThanOrEqual(14);
    for (const link of links) {
      await page.goto(`problems/${link}`);
      await expect(page.locator("h1")).toHaveCount(1);
      await expect(page.locator(".answers .answer").first()).toBeVisible();
      await expect(page.locator(".steps .step").first()).toBeVisible();
      await expect(page.locator(".picture svg")).toBeVisible();
      await expect(page.locator(".diagrams svg").first()).toBeVisible();
      await expect(page.locator("section.mistake")).toBeVisible();
      await expect(page.locator("link[rel=canonical]")).toHaveAttribute(
        "href",
        `https://lpts1011.github.io/MechanicsCanvas/problems/${link}`
      );
      expect(await page.locator("body").textContent()).not.toMatch(/[⟦⟧]|undefined|None/);
    }
  });
});

test("a worked example opens in the app, and its links lead somewhere", async ({page, request}) => {
  await page.goto("problems/slope-pulley-hanging-mass/");
  for (const link of await page.locator(".links a, .menubar a").all()) {
    const address = await link.evaluate((a) => a.href);
    expect((await request.get(address)).status(), address).toBe(200);
  }
  await page.click("text=Try it yourself");
  await expect(page.locator(".trying")).toBeVisible();
  await expect(page.locator(".question .words")).toContainText("which hangs freely");
});

test("every worked example opens in the app", async ({page}) => {
  await page.goto("problems/");
  const cards = await page.locator("a.card").evaluateAll((all) => all.map((a) => a.href));
  const links = [];
  for (const card of cards) {
    await page.goto(card);
    links.push(await page.getByText("Try it yourself").evaluate((a) => a.href));
  }
  for (const link of links) {
    expect(link).not.toContain("q=");
    await page.goto(link);
    await expect(page).toHaveTitle(/·/);
    await expect(page.locator(".trying")).toBeVisible();
  }
});

test("Python and JavaScript write lines of working the same way", async ({page}) => {
  const script = `
import json, sys
sys.path[:0] = [${JSON.stringify(path.resolve(__dirname, ".."))}]
import build
texts = [e["text"] for e in build.api.examples()] + [p.text for p in build.PAGES]
lines = ["<b>'x' & \\"y\\"</b>", "⟦⟦a|b⟧ + 1|c_AB⟧", "θ_1 = μ_s N", "a__b _c", "m₁₂ g"]
for text in texts:
    found = build.solved(text)
    lines += [line for step in found["steps"] for line in (step["title"], *step["lines"])]
    lines += [answer[k] for answer in found["answers"] for k in ("symbol", "text", "detail")]
print(json.dumps([[line, build.markup(line), build.pieces(line)] for line in lines]))
`;
  const pairs = JSON.parse(execFileSync(PYTHON, ["-c", script], {encoding: "utf8", maxBuffer: 1e8}));
  expect(pairs.length).toBeGreaterThan(400);
  await page.goto("./");
  const ours = await page.evaluate(async (lines) => {
    const {pieces, toHtml} = await import("./js/markup.js");
    return lines.map((line) => [toHtml(line), pieces(line)]);
  }, pairs.map(([line]) => line));
  expect(ours).toEqual(pairs.map(([, html, parts]) => [html, parts]));
});
