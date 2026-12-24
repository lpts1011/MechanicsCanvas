// After one visit the site works without a network.
const {test, expect, SLOPE, link} = require("./helpers");

test.use({serviceWorkers: "allow"});

test("solves offline after the first visit", async ({page, context}) => {
  await page.goto("./");
  await page.evaluate(() => navigator.serviceWorker.ready);
  await page.waitForFunction(() => Boolean(navigator.serviceWorker.controller));
  await context.setOffline(true);
  await page.reload();
  await page.fill("#question", SLOPE);
  await page.click("#solve");
  await expect(page.locator(".result .answers")).toContainText("a = 3.20 m/s²");
  // Also straight from a link, and the worked examples.
  await page.goto("about:blank");
  await page.goto(`./?from=home${link("70 kg in lift, a = 1.5 m/s² up")}`);
  await expect(page.locator(".result .answers")).toContainText("N = 791 N");
  await page.goto("problems/person-in-lift/");
  await expect(page.locator(".answers")).toContainText("N = 791 N");
});

test("a second visit takes everything from this device", async ({page, context}) => {
  await page.goto("./");
  await page.evaluate(() => navigator.serviceWorker.ready);
  await page.waitForFunction(() => Boolean(navigator.serviceWorker.controller));
  const second = await context.newPage();
  const asked = [];
  second.on("response", (response) => {
    if (!response.fromServiceWorker() && !response.url().startsWith("data:")) asked.push(response.url());
  });
  const said = [];
  await second.exposeFunction("say", (words) => said.push(words));
  await second.addInitScript(() => {
    addEventListener("DOMContentLoaded", () => {
      const line = document.getElementById("engine-state");
      new MutationObserver(() => window.say(line.textContent)).observe(line, {childList: true});
    });
  });
  await second.goto("./");
  await expect(second.locator("#engine-state")).toHaveText("Ready");
  expect(asked).toEqual([]);
  // Nothing is downloaded, so nothing is said about megabytes.
  expect(said.filter((words) => words.includes("MB"))).toEqual([]);
});

test("the first visit fetches each large file once", async ({page}) => {
  const asked = [];
  page.context().on("request", (request) => {
    // The service worker asks later whether these copies are still right.
    if (request.serviceWorker()) return;
    if (/\.wasm$|\.zip$|asm\.mjs$/.test(request.url())) asked.push(request.url().split("/").at(-1));
  });
  await page.goto("./");
  await expect(page.locator("#engine-state")).toHaveText("Ready");
  expect([...asked].sort()).toEqual([...new Set(asked)].sort());
});

test("can be installed", async ({page, request}) => {
  await page.goto("./");
  const address = await page.locator("link[rel=manifest]").evaluate((node) => node.href);
  const manifest = await (await request.get(address)).json();
  expect(manifest.display).toBe("standalone");
  for (const icon of manifest.icons) {
    expect((await request.get(new URL(icon.src, address).href)).status()).toBe(200);
  }
});
