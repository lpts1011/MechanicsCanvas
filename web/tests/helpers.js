// Shared by the browser tests.
const base = require("@playwright/test");

const SLOPE = "5 kg on slope 30°, μ = 0.2";
const PULLEY = "5 kg on slope 30°, μ = 0.2 — rope over pulley — 3 kg hanging";
// A question in words, which the page does not read.
const QUESTION =
  "A 4 kg block on a rough slope inclined at 30° is connected by a light rope over a smooth " +
  "pulley to a 5 kg block that hangs freely. The coefficient of friction is 0.25. Find the " +
  "acceleration of the blocks and the tension in the rope.";

// Every test fails if the page writes an error, or asks another site for anything.
const test = base.test.extend({
  page: async ({page}, use) => {
    const problems = [];
    page.on("pageerror", (error) => problems.push(`error: ${error.message}`));
    page.on("console", (message) => {
      const text = message.text();
      if (message.type() === "error") problems.push(`console: ${text}`);
      if (message.type() === "warning" && !text.includes("Service Worker")) problems.push(text);
    });
    page.on("request", (request) => {
      if (!/^(http:\/\/127\.0\.0\.1:|data:|blob:)/.test(request.url())) problems.push(request.url());
    });
    await use(page);
    base.expect(problems).toEqual([]);
  },
});

function link(text, more = "") {
  return `#p=${encodeURIComponent(text)}${more}`;
}

async function openProblem(page, text, more = "") {
  await page.goto(`./${link(text, more)}`);
  await base.expect(page.locator(".solution")).toBeVisible();
}

// Adds a force and taps where it should point. Positions are in the diagram's own units.
async function draw(page, kind, x, y) {
  await page.locator(`[data-kind="${kind}"].kind`).click();
  const board = page.locator(".board svg");
  await board.scrollIntoViewIfNeeded();
  const box = await board.boundingBox();
  await page.mouse.click(box.x + (x / 330) * box.width, box.y + (y / 330) * box.height);
}

module.exports = {test, expect: base.expect, SLOPE, PULLEY, QUESTION, link, openProblem, draw};
