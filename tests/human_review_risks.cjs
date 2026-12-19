const run = require("./listening_fixture.cjs");
const assert = require("node:assert/strict");

run(async (p, url, long) => {
  const errors = [];
  p.on("pageerror", (e) => errors.push(e.message));
  p.setDefaultTimeout(9000);
  const address = url + "/#independent/" + long.run;
  const ready = async (page) => {
    await page.waitForSelector("#human[data-ready=yes]");
    await page.waitForSelector("#controls:enabled");
    await page.waitForFunction(() => +document.querySelector("#scrub").max > 60000);
  };
  const saved = (page) =>
    page.waitForFunction(() => document.querySelector("#h-status")?.textContent.startsWith("已保存"));
  const seek = async (ms) => {
    await p.locator("#scrub").evaluate((el, v) => {
      el.value = v;
      el.dispatchEvent(new Event("change"));
    }, ms);
    await p.waitForFunction((ms) => Math.abs(+document.querySelector("#scrub").value - ms) < 10, ms);
    await p.focus("#listen canvas");
  };
  await p.goto(address);
  await ready(p);
  await p.click("#h-assessment > summary");
  await p.click("#align-panel > summary");
  await seek(10000);
  await p.keyboard.press("Shift+m");
  await p.waitForFunction(() => document.querySelector("[data-l=play]").textContent.includes("暂停"));
  await p.click("[data-l=play]");
  await seek(30000);
  await p.keyboard.press("m");
  await p.selectOption("#alignment","raw");
  await p.fill("#h-note","先标记、后改模式");
  await saved(p);
  const savedBasis = await p.evaluate(async key => {
    const result = await api("listening/review", {...key, mode:"independent",author:"本机评价人",op:"read"});
    return result.data.marks.at(-1).basis.alignment;
  },long);
  assert.equal(savedBasis,"global");
  const mark = p.locator("#h-marks [data-mark]").first();
  assert.equal(await mark.locator("input[type=number][data-field=start]").inputValue(), "28000");
  assert.equal(await mark.locator("[data-field=end]").inputValue(), "30000");
  await p.fill("#h-note", "旧轮判断");
  await saved(p);
  await p.click("#h-new");
  await p.waitForFunction(() => document.querySelector("#h-note")?.value === "");
  assert.equal(await p.locator("#h-round option").count(), 2);
  await p.click("#h-reveal-history");
  await p.waitForFunction(() => document.querySelector(".h-facts")?.textContent.includes("历史 "));
  await p.selectOption("#h-round", { index: 2 });
  await p.waitForFunction(() => document.querySelector("#h-note")?.value === "旧轮判断");
  await p.selectOption("#h-round", { index: 1 });
  await p.waitForFunction(() => document.querySelector("#h-note")?.value === "");
  await p.fill("#h-note", "新轮");
  await saved(p);
  let unblock;
  const pause = new Promise((r) => (unblock = r));
  await p.route("**/api/listening/review", async (r) => {
    if (r.request().postDataJSON().op === "restore") await pause;
    await r.continue();
  });
  await p.click("#h-undo");
  await p.waitForFunction(() => document.querySelector("#human").inert);
  await p.focus("#listen canvas");
  await p.keyboard.press("m");
  const count = await p.locator("[data-mark]").count();
  unblock();
  assert.equal(count, 0);
  await p.waitForFunction(() => document.querySelector("#h-note")?.value === "");
  const other = await p.context().newPage();
  await other.goto(address);
  await other.waitForSelector("#h-resume");
  assert.doesNotMatch(await other.innerText("#human"), /旧轮判断|新轮/);
  await other.click("#h-resume");
  await ready(other);
  await other.click("#h-assessment > summary");
  await other.fill("#h-note", "已提交");
  await saved(other);
  await p.bringToFront();
  await p.fill("#h-note", "尚未保存的判断");
  await p.waitForFunction(() => document.querySelector("#h-status").textContent.includes("冲突"));
  await p.click('nav a[href="#runs"]');
  await p.waitForFunction(() => location.hash.startsWith("#independent/"));
  assert.equal(await p.inputValue("#h-note"), "尚未保存的判断");
  await p.click("#h-rescue");
  await saved(p);
  await p.reload();
  await ready(p);
  assert.equal(await p.inputValue("#h-note"), "尚未保存的判断");
  assert.deepEqual(errors, []);
}).catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
