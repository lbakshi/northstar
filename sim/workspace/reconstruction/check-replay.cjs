// Optional browser acceptance check. Playwright uses its isolated headless shell.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const path = require("node:path");
const { pathToFileURL } = require("node:url");

async function verify(browser, file, width) {
  const page = await browser.newPage({
    viewport: { width, height: width < 500 ? 844 : 1000 },
    offline: true,
  });
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("request", (request) => {
    if (!/^(data:|file:)/.test(request.url())) errors.push(request.url());
  });
  const click = (id) => page.locator("#" + id).click();
  const step = async (value) => {
    await page.locator("#scrub").evaluate((slider, n) => {
      slider.value = n;
      slider.dispatchEvent(new Event("input"));
    }, value);
    await page.locator("#camera").evaluate((img) => img.decode());
    const state = await page.evaluate(() => {
      const current = allCurrent();
      const f = frames[index - 1];
      return {
        index,
        count: current.count,
        sources: f.sources,
        decision: f.decision,
        paired:
          $("camera").src === f.image &&
          $("source").textContent.includes(f.camera_id) &&
          $("source").textContent.includes(f.at_ms + " ms"),
        removed: f.remove.every((i) => current.states[i] === 0),
        disputed: f.disputed.every((i) => current.states[i] === 2),
        fits: document.documentElement.scrollWidth <= innerWidth,
        pose: [yaw, pitch, distance, ...focus],
      };
    });
    assert.equal(state.index, value);
    assert(state.paired && state.removed && state.disputed && state.fits);
    return state;
  };
  const picture = () => page.locator("#model").evaluate((canvas) => canvas.toDataURL());
  try {
    await page.goto(pathToFileURL(path.resolve(file)).href);
    assert.deepEqual(errors, []);
    assert(await page.evaluate(() => !!program && index === 0 && allCurrent().count === 0));
    const end = Number(await page.locator("#scrub").getAttribute("max"));
    const first = await step(1);
    assert.equal(first.count, 0);
    const empty = await picture();
    await click("next");
    assert.equal(await page.locator("#scrub").inputValue(), "2");
    const pair = await step(2);
    assert(pair.count > 0);
    const original = await picture();
    assert(original !== empty);
    const detailed = ["wrist.html", "mixed.html"].includes(path.basename(file));
    if (detailed) {
      await click("evidence");
      assert((await page.locator("#overlay circle").count()) > 0);
      await click("evidence");
      const canvas = page.locator("#model");
      await canvas.scrollIntoViewIfNeeded();
      const rect = await canvas.boundingBox();
      const x = rect.x + rect.width / 2,
        y = rect.y + rect.height / 2;
      await page.mouse.move(x, y);
      await page.mouse.down();
      await page.mouse.move(x + 60, y - 16);
      await page.mouse.up();
      assert((await picture()) !== original);
      await click("reset-view");
      assert((await picture()) === original);
      await click("aligned");
      assert((await picture()) !== original);
      await click("sparse");
      const points = await picture();
      assert(points !== empty && points !== original);
      await click("sparse");
      await click("orbit");
      await click("evidence-color");
      assert((await picture()) !== original);
      await click("evidence-color");
    }
    const selected = await page.evaluate(() => {
      const steps = new Set();
      const sources = new Set();
      frames.forEach((f, i) => {
        const source = JSON.stringify([f.vehicle_id, f.camera_id]);
        if (!sources.has(source) || f.remove.length > 0 || f.cue === "Around an edge") steps.add(i + 1);
        sources.add(source);
      });
      return Array.from(steps).filter((i) => i > 2 && i < frames.length);
    });
    for (const i of selected) assert.deepEqual((await step(i)).pose, pair.pose);
    const final = await step(end);
    assert(final.count >= pair.count);
    assert.deepEqual(final.pose, pair.pose);
    await click("previous");
    assert.equal(await page.locator("#scrub").inputValue(), String(end - 1));
    await step(2);
    assert((await picture()) === original, "scrubbing back changed the first reconstructed view");
    await step(1);
    assert((await picture()) === empty);
    if (detailed) {
      await click("previous");
      await click("guided");
      await click("play");
      await page.waitForFunction(() => index === 1 && !timer);
      await click("guided");
      await click("play");
      await page.waitForFunction(() => index >= 2);
      await click("play");
      assert.equal(await page.locator("#play").textContent(), "Play");
    }
    assert.deepEqual(errors, []);
    console.log(path.basename(file), width, end, "views, offline OK");
  } finally {
    await page.close();
  }
}

(async () => {
  const files = process.argv.slice(2);
  assert(files.length, "Supply generated HTML paths");
  const browser = await chromium.launch({ headless: true, args: ["--enable-unsafe-swiftshader"] });
  try {
    for (const file of files) {
      for (const width of [1360, 390]) await verify(browser, file, width);
    }
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
