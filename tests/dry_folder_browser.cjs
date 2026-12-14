// Browser smoke test against a running local workbench. Never submits real jobs.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");

(async () => {
  const browser = await chromium.launch({ channel: "chrome", headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
    page.setDefaultTimeout(6000);
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    let scans = 0;
    let fail = false;
    const fixture = process.env.DRY_FIXTURE;
    const parent = fixture || "测试素材";
    await page.route("**/api/dry/scan", async (route) => {
      scans++;
      if (fail) return route.fulfill({ status: 400, json: { error: "读取失败" } });
      if (fixture) return route.continue();
      const { folder } = route.request().postDataJSON();
      const dirs = {
        ".": { files: ["root.wav"], folders: [parent] },
        [parent]: { files: [], folders: ["origin"], oversized: true },
        [parent + "/origin"]: { files: ["one.m4a", "two.wav", "三.mp3"], folders: [] },
      };
      assert.ok(dirs[folder]);
      return route.fulfill({ json: { folder, ...dirs[folder], ignored: [] } });
    });
    await page.route("**/api/dry/create", (route) => route.abort());
    await page.goto((process.env.WORKBENCH_URL || "http://127.0.0.1:8770/") + "#dry");
    const pick = page.locator('[data-act="dry-pick"]');
    const picker = page.locator("#dry-picker");
    const use = picker.locator("[data-use]");
    const files = page.locator('[name="dry-file"]:checked');
    await pick.waitFor();
    assert.equal(await page.locator("input#dry-path").count(), 0);
    assert.equal(scans, 0);
    assert.equal(await files.count(), 0);
    await pick.click();
    const child = (name) => picker.getByRole("button", { name, exact: true });
    await child(parent).click();
    await child("origin").waitFor();
    if (!fixture) {
      await picker.getByText(/超过 1000 项/).waitFor();
      assert.ok(await use.isDisabled());
    }
    await child("origin").click();
    await picker.getByText("当前文件夹有 3 份音频").waitFor();
    if (fixture) await page.screenshot({ path: "results/dry-picker.png" });
    await use.click();
    assert.equal(await files.count(), 3);
    await files.first().uncheck();
    await page.locator('[name="dry-voice"]').first().check();
    assert.ok(await page.isEnabled("#dry-start"));
    await pick.click();
    await picker.getByText("根目录", { exact: true }).click();
    await child(parent).waitFor();
    await page.keyboard.press("Escape");
    await picker.waitFor({ state: "detached" });
    assert.equal(await files.count(), 2);
    fail = true;
    await pick.click();
    await picker.getByText("读取失败").waitFor();
    fail = false;
    await picker.getByText("重新读取").click();
    await use.click();
    assert.equal(await files.count(), 2);
    await page.setViewportSize({ width: 390, height: 844 });
    await pick.click();
    await use.waitFor();
    assert.ok(await picker.evaluate((d) => d.scrollWidth <= d.clientWidth));
    await picker.getByText("取消").click();
    assert.equal(await files.count(), 2);
    assert.equal(await page.innerText("#dry-path"), parent + "/origin");
    await page.getByRole("link", { name: "素材库", exact: true }).click();
    await page.locator("#path").waitFor();
    assert.deepEqual(errors, []);
    console.log("PASS", parent, scans);
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
