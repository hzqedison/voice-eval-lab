"use strict";
const run = require("./listening_fixture.cjs");
const assert = require("node:assert/strict");

run(async (p, url, long) => {
  const errors = [];
  p.on("pageerror", e => errors.push(e.message));
  p.setDefaultTimeout(12000);
  await p.goto(url + "/#listen/" + long.run);
  const ready = async () => {
    await p.waitForSelector("#human[data-ready=yes]");
    await p.waitForSelector("#controls:enabled");
    assert.equal(await p.locator("aside details[open]").count(), 0);
  };
  await ready();
  for (const name of ["h-assessment", "h-list", "review", "a-tasks", "align-panel", "level-panel"]) {
    const section = p.locator("#" + name);
    await section.locator(":scope > summary").click();
    assert.equal(await section.evaluate(el => el.open), true);
    await section.locator(":scope > summary").click();
  }
  await p.waitForFunction(() => +document.querySelector("#scrub").max > 60000);
  await p.focus("#listen canvas");
  for (let i = 0; i < 19; i++) {
    await p.locator("#scrub").evaluate((el, ms) => {
      el.value = ms;
      el.dispatchEvent(new Event("change"));
    }, 2550 + i*3000);
    await p.keyboard.press("m");
  }
  const list = p.locator("#h-marks");
  assert.equal(await list.locator("[data-mark]").count(), 19);
  assert.ok(await list.evaluate(el => el.scrollHeight > el.clientHeight && el.clientHeight <= 560));
  assert.equal(await p.textContent("#h-count"), "19 处");
  const row = list.locator("[data-mark]").nth(8);
  const id = await row.getAttribute("data-mark");
  const title = row.locator(":scope > summary");
  const neighbor = list.locator("[data-mark]").nth(7);
  await neighbor.locator(":scope > summary").click();
  await neighbor.locator("details summary").click();
  await neighbor.locator(".h-only").check();
  await title.click();
  const start = row.locator('input[type=number][data-field=start]');
  const ms = +await start.inputValue() + 10;
  await start.fill(String(ms));
  const tag = v => row.locator('.h-tags input[value="' + v + '"]');
  await tag("沙哑").click();
  assert.ok(await tag("沙哑").isChecked());
  assert.equal(+await row.locator('input[type=range]').inputValue(), ms);
  assert.ok(await neighbor.locator(".h-only").isVisible());
  assert.ok(await neighbor.locator(".h-only").isChecked());
  assert.match(await title.textContent(), /沙哑/);
  await tag("音高").check();
  assert.match(await title.textContent(), /沙哑 音高/);
  await tag("沙哑").uncheck();
  assert.doesNotMatch(await title.textContent(), /沙哑/);
  assert.ok(await tag("音高").isChecked());
  await title.click();
  await p.click("#h-list > summary");
  await p.waitForFunction(() => document.querySelector("#h-status").textContent.startsWith("已保存"));
  await p.reload();
  await ready();
  await p.click("#h-list > summary");
  assert.equal(await row.getAttribute("data-mark"), id);
  assert.match(await title.textContent(), /音高/);
  assert.equal(await list.locator("summary").filter({hasText:"音高"}).count(), 1);
  await p.locator("#scrub").evaluate(el => {
    el.value = 5000;
    el.dispatchEvent(new Event("change"));
  });
  await p.click("#h-list > summary");
  await p.keyboard.press("m");
  await p.waitForSelector("#h-marks [data-mark][open]");
  assert.equal(await list.evaluate(el=>el.scrollTop), 0);
  assert.equal(await p.textContent("#h-count"), "20 处");
  await p.setViewportSize({width:1280, height:720});
  await p.click("#h-assessment > summary");
  await p.evaluate(() => window.scrollTo(0, 0));
  await p.keyboard.press("Shift+m");
  assert.equal(await p.textContent("#h-count"), "21 处");
  const bounds = await list.locator("[data-mark][open] > summary").boundingBox();
  assert.ok(bounds.y >= 0 && bounds.y + bounds.height <= 720, JSON.stringify(bounds));
  await p.keyboard.press("Space");
  assert.equal(await p.locator("#h-assessment[open]").count(), 0);
  const rows = list.locator("[data-mark]");
  const loopButton = i => rows.nth(i).locator('[data-op="loop"]');
  const checkLoop = async (index) => {
    assert.equal(await list.locator('[data-op="loop"][aria-pressed="true"]').count(), index == null ? 0 : 1);
    assert.equal(await p.getAttribute('[data-l="loop"]', "aria-pressed"), String(index != null));
    if (index != null) assert.equal(await loopButton(index).textContent(), "停止循环");
  };
  assert.equal(await rows.nth(0).locator(":scope > summary").textContent(),
    await rows.nth(1).locator(":scope > summary").textContent());
  await checkLoop(0); // Shift + M
  await loopButton(0).click();
  await checkLoop(null);
  assert.equal(await loopButton(0).textContent(), "循环");
  await p.waitForFunction(() => document.querySelector('[data-l="play"]').textContent.includes("播放"));
  await loopButton(0).click();
  await checkLoop(0);
  await rows.nth(1).locator(":scope > summary").click();
  await loopButton(1).click();
  await checkLoop(1);
  assert.equal(await loopButton(0).textContent(), "循环");
  await p.waitForFunction(() => document.querySelector('[data-l="play"]').textContent.includes("暂停"));
  const before = await p.textContent("#selection");
  await loopButton(1).click();
  await checkLoop(null);
  assert.ok(before);
  assert.equal(await p.textContent("#selection"), before);
  await p.waitForFunction(() => document.querySelector('[data-l="play"]').textContent.includes("播放"));
  await loopButton(0).click();
  await p.keyboard.press("l");
  await checkLoop(null);
  await p.keyboard.press("l");
  await checkLoop(0);
  await rows.first().locator('[data-op="play"]').click();
  await checkLoop(null);
  await loopButton(0).click();
  await rows.first().locator('[data-op="remove"]').click();
  await checkLoop(null);
  assert.deepEqual(errors, []);
}).catch(e=>{console.error(e);process.exitCode=1;});
