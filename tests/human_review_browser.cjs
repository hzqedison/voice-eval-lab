const run = require("./listening_fixture.cjs");
const assert = require("node:assert/strict");

run(async (p, url, long, group) => {
  const errors = [];
  p.on("pageerror", (e) => {
    errors.push(e.message);
    console.error(e.message);
  });
  p.setDefaultTimeout(8000);
  const wait = () => p.waitForSelector("#human[data-ready='yes']");
  const saved = () =>
    p.waitForFunction(() => document.querySelector("#h-status")?.textContent.startsWith("已保存"));
  await p.goto(url + "/#independent/" + long.run);
  await wait();
  assert.equal(await p.locator("#review").isVisible(), false);
  assert.equal(await p.locator("#h-mode").inputValue(), "independent");
  await p.click('[data-l="queue"]');
  assert.equal(await p.locator("#q-metric").isVisible(), false);
  assert.doesNotMatch(await p.innerText("#items"), /疑点|评分|AI/);
  await p.click('[data-l="close"]');
  await p.click("#h-assessment > summary");
  await p.fill("#h-note", "只写一句");
  await saved();
  await p.reload();
  await wait();
  assert.equal(await p.inputValue("#h-note"), "只写一句");
  await p.route("**/api/listening/acoustic", async (r) => {
    const body = r.request().postDataJSON();
    if (body.op !== "lookup" || !body.events) return r.continue();
    const result = await (await r.fetch()).json();
    result.missing = [];
    result.review = {
      version: "fixture-v1",
      coverage: { dual: "complete", mapped_ms: 5000 },
      events: [
        {
          id: "level-65000",
          track: "output",
          kind: "level",
          level: 1,
          start: 65000,
          end: null,
          evidence: { change_db: 10 },
          confidence: "中",
        },
      ],
    };
    await r.fulfill({ json: result });
  });
  await p.selectOption("#h-mode", "debug");
  await p.waitForSelector("#review:visible");
  await wait();
  assert.equal(await p.inputValue("#h-note"), "");
  await p.waitForSelector("#controls:enabled");
  await p.focus("#listen canvas");
  await p.keyboard.press("m");
  await p.waitForSelector("#h-marks [data-mark]");
  await saved();
  assert.equal(await p.inputValue("#h-verdict"), "");
  const seek = (ms) =>
    p.locator("#scrub").evaluate((el, v) => {
      el.value = v;
      el.dispatchEvent(new Event("change"));
    }, ms);
  const download = async (selector) => {
    const [file] = await Promise.all([p.waitForEvent("download"), p.click(selector)]);
    return require("node:fs").readFileSync(await file.path());
  };
  await p.click("#review > summary");
  await p.click("#r-list .review-item");
  await p.click(".h-assess");
  await p.selectOption('[data-field="feedback"]', "位置不准");
  await p.check('#h-marks details[open] .h-tags input[value="沙哑"]');
  assert.match(await p.textContent("#h-marks [open] > summary"), /位置不准.*沙哑/);
  await p.uncheck('#h-marks details[open] .h-tags input[value="沙哑"]');
  assert.doesNotMatch(await p.textContent("#h-marks [open] > summary"), /沙哑/);
  await saved();
  await p.click('[data-l="free"]');
  await p.click("#h-records summary");
  const record = JSON.parse((await download("#h-json")).toString());
  const assessed = record.data.marks.find((m) => m.detection);
  assert.equal(assessed.detection.event.start, 65000);
  assert.equal(assessed.feedback, "位置不准");
  assert.ok((await download("#h-csv")).toString().includes("位置不准"));
  await p.click("#h-marks details[open] details summary");
  const zip = await download('[data-op="zip"]:visible');
  assert.equal(zip.subarray(0, 2).toString(), "PK");
  assert.equal(zip.includes(Buffer.from("dry-context.wav")), false);
  await seek(63000);
  await p.click('[data-l="start"]');
  await seek(64000);
  await p.click('[data-l="end"]');
  await p.focus("#listen canvas");
  await p.keyboard.press("Shift+m");
  await p.waitForFunction(() => document.querySelector('[data-l="play"]').textContent.includes("暂停"));
  await p.click('[data-l="play"]');
  assert.equal(await p.inputValue("#h-marks details[open] input[type=number][data-field=start]"), "63000");
  await p.check('#h-marks details[open] .h-tags input[value="沙哑"]');
  await p.check('#h-marks details[open] .h-tags input[value="气声"]');
  await p.locator("#h-marks details[open] input[type=range]").evaluate((el) => {
    el.value = 62000;
    for (const e of ["input", "change"]) el.dispatchEvent(new Event(e, { bubbles: true }));
  });
  assert.equal(await p.inputValue("#h-marks details[open] [data-field=end]"), "63000");
  await saved();
  assert.equal(await p.locator("#h-marks input:checked").count(), 2);
  await p.selectOption("#h-marks details[open] .h-target", { index: 1 });
  await p.click('[data-op="merge"]:visible');
  await saved();
  assert.equal(await p.locator("#h-marks [data-mark]").count(), 2);
  if (process.env.HUMAN_SCREEN) await p.screenshot({ path: process.env.HUMAN_SCREEN, fullPage: true });
  await p.setViewportSize({ width: 390, height: 844 });
  assert.ok(await p.evaluate(() => document.documentElement.scrollWidth <= 390));
  await p.setViewportSize({ width: 1280, height: 720 });
  await p.click("#h-assessment > summary");
  await p.fill("#h-note", "第一轮");
  await saved();
  await p.click("#h-new");
  await p.waitForFunction(() => document.querySelector("#h-note")?.value === "");
  await p.fill("#h-note", "第二轮");
  await saved();
  await p.click("#h-undo");
  await p.waitForFunction(() => document.querySelector("#h-note")?.value === "");
  await p.click("#h-records summary");
  await p.selectOption("#h-history", "1");
  await p.click("#h-restore");
  await p.waitForFunction(() => document.querySelector("#h-note")?.value === "第二轮");
  await p.goto(url + "/#listen/" + group[0].run + "/" + group[0].job);
  await p.waitForFunction(() => document.querySelector("#h-note")?.value === "");
  await wait();
  await p.click("#h-assessment > summary");
  await p.fill("#h-note", "快速切歌");
  await p.waitForSelector("#controls:enabled");
  await p.click('[data-l="next"]');
  await p.waitForFunction(() => document.querySelector("#h-note")?.value === "");
  await p.waitForSelector("#controls:enabled");
  await p.click('[data-l="prev"]');
  await p.waitForFunction(() => document.querySelector("#h-note")?.value === "快速切歌");
  assert.deepEqual(errors, []);
}).catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
