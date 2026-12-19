// Run with Playwright + Chrome. The fixture has no renderer, model, or user data.
const run = require("./listening_fixture.cjs");
const { execFileSync } = require("node:child_process");
const assert = require("node:assert/strict");
const path = require("node:path");

async function check(p, url, long, group) {
  const errors = [],
    requests = [];
  p.on("pageerror", (e) => errors.push(e.message));
  p.on("request", (r) => {
    if (r.url().startsWith("http")) requests.push(r.url());
  });
  await p.addInitScript(() => {
    // Observe both actual gain outputs on the same audio clock. Keep only
    // activity boundaries for the synthetic signal, never retain PCM.
    const createGain = AudioContext.prototype.createGain;
    AudioContext.prototype.createGain = function () {
      const node = createGain.call(this);
      if (!window.probe) {
        const mix = this.createChannelMerger(2);
        const proc = this.createScriptProcessor(256, 2, 1);
        const probe = (window.probe = {
          mix,
          count: 0,
          rate: this.sampleRate,
          frames: 0,
          last: [-1, -1],
          samples: [],
        });
        proc.onaudioprocess = ({ inputBuffer }) => {
          for (const i of [0, 1]) {
            const values = inputBuffer.getChannelData(i);
            const last = values.findLastIndex((v) => Math.abs(v) > 1e-6);
            if (last < 0) continue;
            if (probe.watch === i) {
              const first = values.findIndex((v) => Math.abs(v) > 1e-6);
              probe.samples.push(((probe.frames + first - probe.last[1 - i] - 1) * 1000) / probe.rate);
              probe.watch = null;
            }
            probe.last[i] = probe.frames + last;
          }
          probe.frames += inputBuffer.length;
        };
        mix.connect(proc);
        proc.connect(this.destination);
      }
      if (probe.count < 2) node.connect(probe.mix, 0, probe.count++);
      return node;
    };
    const A = Audio;
    const refs = [];
    Object.defineProperty(window, "media", {
      get: () => refs.map((ref) => ref.deref()).filter(Boolean),
    });
    window.Audio = class extends A {
      constructor() {
        super();
        refs.push(new WeakRef(this));
      }
    };
    window.activeURL = () =>
      media.at(document.querySelector("[data-l=dry]").getAttribute("aria-pressed") === "true" ? -2 : -1).src;
    window.urls = new Set();
    const { createObjectURL: make, revokeObjectURL: drop } = URL;
    URL.createObjectURL = (b) => {
      const u = make(b);
      urls.add(u);
      return u;
    };
    URL.revokeObjectURL = (u) => {
      urls.delete(u);
      drop(u);
    };
  });

  p.setDefaultTimeout(8000);
  const go = (a) => p.locator('[data-l="' + a + '"]').click();
  const ready = () => p.waitForSelector('#listen [data-l="play"]:enabled');
  // A gap in reliable local matches, with a known global offset for linked selections.
  const gapRoute = async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    if (body.part === "base" && body.state === "ready")
      body.data.mapping = {
        offset: -40,
        confidence: 0.9,
        segments: [
          [
            [40, 0],
            [13000, 12960],
          ],
          [
            [20000, 19960],
            [71000, 70960],
          ],
        ],
      };
    await route.fulfill({ response, json: body });
  };
  await p.route("**/api/listening/analysis", gapRoute);
  await p.goto(url + "/#dry/" + long.run);
  await p.getByText("同步复听", { exact: true }).click();
  await ready();
  assert.ok(p.url().endsWith("/" + long.job));
  const seek = async (ms) => {
    await p.evaluate((x) => {
      const s = document.querySelector("#scrub");
      s.value = x;
      s.dispatchEvent(new Event("change"));
    }, ms);
    await p.waitForFunction(
      (x) => Math.abs(media.find((e) => e.src.endsWith(activeURL()))?.currentTime * 1000 - x) < 100,
      ms
    );
  };
  const waitText = (selector, t) =>
    p.waitForFunction(([s, t]) => document.querySelector(s)?.textContent.includes(t), [selector, t]);
  const active = () => p.evaluate(() => media.filter((x) => !x.paused).length);
  const opt = (id, v) => p.selectOption("#" + id, v);
  await waitText("#map", "相关性");
  await p.waitForFunction(() => document.querySelector("#scrub").max > 70000);
  assert.equal(await p.inputValue("#level"), "raw");
  assert.equal(await active(), 0);
  await p.unroute("**/api/listening/analysis", gapRoute);
  // Page-wide shortcuts must not require a trip back to the waveform.
  const press = (key) => p.keyboard.press(key);
  const keys = (text) => waitText("#key-state", text);
  await press("ArrowRight");
  await waitText("#clock", "成品 0:02.000");
  await keys("已启用");
  await go("clear");
  await press("i");
  await waitText("#selection", "成品 0:02.000");
  await press("ArrowRight");
  await press("Shift+ArrowLeft");
  await press("o");
  await waitText("#selection", "0:02.000 – 0:03.900");
  await press("l");
  await waitText("[data-l=play]", "暂停");
  assert.equal(await p.getAttribute("[data-l=loop]", "aria-pressed"), "true");
  await press("Space");
  await waitText("[data-l=play]", "播放");
  await waitText("#selection", "0:02.000");
  await go("clear");
  await go("play");
  await waitText("[data-l=play]", "暂停");
  await press("i");
  await waitText("#selection", "成品");
  await go("switch");
  await waitText("#clock", "干声");
  await press("Tab");
  await waitText("#clock", "成品");
  await press("Space");
  await waitText("[data-l=play]", "播放");
  await go("clear");
  await p.focus("#speed");
  await keys("已暂停");
  await press("i");
  await press("Tab");
  assert.equal(await p.evaluate(() => document.activeElement.dataset.l), "back");
  await keys("已启用");
  await press("Shift+Tab");
  assert.equal(await p.evaluate(() => document.activeElement.id), "speed");
  await p.focus("#scrub");
  await keys("已暂停");
  await press("i");
  await go("queue");
  await keys("已暂停");
  await p.locator("#q-query").pressSequentially("iolnp");
  assert.equal(await p.inputValue("#q-query"), "iolnp");
  await go("reset");
  await press("Escape");
  await keys("已启用");
  await p.evaluate(() =>
    document.activeElement.dispatchEvent(new CompositionEvent("compositionstart", { bubbles: true }))
  );
  await keys("已暂停");
  await press("i");
  await p.evaluate(() =>
    document.activeElement.dispatchEvent(new CompositionEvent("compositionend", { bubbles: true }))
  );
  await keys("已启用");
  for (const modifiers of [
    { ctrlKey: true },
    { altKey: true },
    { metaKey: true },
    { isComposing: true },
    { keyCode: 229 },
  ]) {
    assert.ok(
      await p.evaluate(
        (opts) =>
          document.activeElement.dispatchEvent(
            new KeyboardEvent("keydown", { key: "i", bubbles: true, cancelable: true, ...opts })
          ),
        modifiers
      )
    );
  }
  await waitText("#selection", "可拖选区间");
  await waitText("#clock", "成品");
  await go("clear");
  await press("Escape");
  await keys("已关闭");
  await press("i");
  await waitText("#selection", "可拖选区间");
  await press("Tab");
  assert.notEqual(await p.evaluate(() => document.activeElement.dataset.l), "clear");
  await p.click("#key-toggle");
  await keys("已启用");
  await press("Escape");
  const wave = p.locator("#listen canvas");
  await wave.scrollIntoViewIfNeeded();
  const box = await wave.boundingBox();
  const y = box.y + 0.75 * box.height;
  await p.mouse.move(box.x + 0.22 * box.width, y);
  await p.mouse.down();
  await p.mouse.move(box.x + 0.31 * box.width, y, { steps: 9 });
  await p.mouse.up();
  await keys("已启用");
  await press("l");
  await waitText("[data-l=play]", "暂停");
  assert.equal(await p.getAttribute("[data-l=loop]", "aria-pressed"), "true");
  await press("Space");
  await waitText("[data-l=play]", "播放");
  await go("clear");
  await go("output");
  await p.locator("#key-toggle").click();
  await keys("已关闭");
  await press("Enter");
  await keys("已启用");
  await seek(10);
  await go("dry");
  await waitText("#listen-alert", "早于起点");
  await waitText("#clock", "干声 0:00.010");
  await waitText("#clock", "干声");
  const clipsEnabled = async (dry, output) => {
    assert.equal(await p.locator("[data-l=clip-dry]").isEnabled(), dry);
    assert.equal(await p.locator("[data-l=clip-output]").isEnabled(), output);
  };
  await clipsEnabled(false, false);
  await seek(16370);
  await go("start");
  await go("end");
  await clipsEnabled(false, false);
  await seek(16570);
  await go("end");
  await clipsEnabled(true, true);
  await waitText("#selection-hint", "近似对齐");
  await waitText("#selection", "成品 0:16.410 – 0:16.610");
  await p.click("#align-panel > summary");
  await opt("alignment", "raw");
  await waitText("#selection", "成品 0:16.370 – 0:16.570");
  await opt("alignment", "global");
  await clipsEnabled(true, true);
  await go("clear");
  await seek(12000);
  await press("o");
  await press("Tab");
  await seek(11040);
  await press("i");
  await waitText("#selection", "干声 0:11.000 – 0:12.000");
  await waitText("#selection", "成品 0:11.040 – 0:12.040");
  await go("clear");
  await go("dry");
  await seek(11000);
  await press("i");
  await waitText("#selection-hint", "近似对齐");
  await clipsEnabled(true, true);
  await press("Tab");
  await waitText("#clock", "成品 0:11.040");
  await seek(12040);
  await press("o");
  await waitText("#selection", "干声 0:11.000 – 0:12.000");
  await waitText("#selection", "成品 0:11.040 – 0:12.040");
  assert.equal(await p.textContent("#selection-hint"), "");
  await seek(21040);
  await press("o");
  await waitText("#selection-hint", "近似对齐");
  await waitText("#selection", "干声 0:11.000 – 0:21.000");
  await press("Tab");
  await seek(14000);
  await press("i");
  await waitText("#selection", "成品 0:14.040 – 0:21.040");
  await press("l");
  await waitText("[data-l=play]", "暂停");
  await press("Tab");
  await waitText("#clock", "成品 0:14.");
  assert.equal(await p.getAttribute("[data-l=loop]", "aria-pressed"), "true");
  await waitText("#listen-alert", "近似对齐");
  await waitText("#dry-time", "≈");
  const [approxClip] = await Promise.all([p.waitForEvent("download"), go("clip-output")]);
  assert.ok(approxClip.suggestedFilename().endsWith("成品-14040-21040ms.wav"));
  assert.equal(await active(), 1);
  await press("Tab");
  await waitText("#clock", "干声");
  assert.equal(await p.getAttribute("[data-l=loop]", "aria-pressed"), "true");
  await press("Space");
  await waitText("[data-l=play]", "播放");
  await go("clear");
  await seek(63960);
  await go("start");
  await seek(65960);
  await go("end");
  await clipsEnabled(true, true);
  assert.equal(await p.getAttribute("[data-l=clip-output]", "title"), "成品 1:04.000 – 1:06.000");
  await go("clear");
  await seek(16370);
  await go("output");
  await waitText("#clock", "成品 0:16.410");
  assert.equal(await active(), 0);
  await go("dry");
  await go("play");
  await waitText("[data-l=play]", "暂停");
  await p.waitForFunction(() => probe.last[0] > 0);
  const watchSwitch = async (target, action) =>
    p.evaluate(
      ([i, k]) => {
        probe.watch = i;
        document.querySelector('[data-l="' + k + '"]').click();
      },
      [target, action]
    );
  await watchSwitch(1, "output");
  await waitText("#listen-alert", "近似对齐");
  await p.waitForFunction(
    () => media.at(-2).paused && !media.at(-1).paused && media.at(-1).currentTime > 16.41
  );
  await p.waitForFunction(
    () => probe.samples.length === 1 && probe.frames - probe.last[0] > probe.rate * 0.08
  );
  await watchSwitch(0, "switch");
  await p.waitForFunction(() => media.at(-1).paused && !media.at(-2).paused && probe.samples.length === 2);
  const gaps = await p.evaluate(() => probe.samples);
  console.log("Bidirectional signal gaps (ms)", gaps);
  assert.ok(
    gaps.every((ms) => ms < 25),
    JSON.stringify(gaps)
  );
  await go("play");
  await go("output");
  await waitText("#clock", "成品");
  await seek(64000);
  await go("start");
  await seek(66000);
  await go("end");
  await go("in");
  await waitText("#selection", "1:04.000");
  await go("loop");
  await p.waitForTimeout(2310);
  assert.equal(await active(), 1);
  const pos = await p.evaluate(() => media.find((e) => !e.paused).currentTime);
  assert.ok(pos >= 64 && pos < 65.5, pos);
  await go("switch");
  await waitText("#clock", "干声 1:04");
  await waitText("[data-l=play]", "暂停");
  assert.equal(await active(), 1);
  await opt("speed", "1.5");
  await clipsEnabled(true, true);
  const clipPaths = [];
  const audioRequests = () => requests.filter((r) => /\/(audio|preview)$/.test(r)).length;
  const loaded = audioRequests();
  for (const [key, label] of [
    ["clip-dry", "干声-63960-65960ms.wav"],
    ["clip-output", "成品-64000-66000ms.wav"],
  ]) {
    const [dl] = await Promise.all([p.waitForEvent("download"), go(key)]);
    assert.ok(dl.suggestedFilename().endsWith(long.job.slice(0, 8) + "-" + label), dl.suggestedFilename());
    clipPaths.push(await dl.path());
    assert.equal(await p.getAttribute("[data-l=loop]", "aria-pressed"), "true");
    assert.equal(await active(), 1);
  }
  assert.equal(audioRequests(), loaded);
  const hashes = execFileSync(
    process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python",
    [
      "-c",
      `
import hashlib,json,soundfile as sf,sys
hashes=[]
for path, duration in zip(sys.argv[1:], (2, 2, 7)):
    with sf.SoundFile(path) as file:
        assert file.format=="WAV" and file.samplerate==48000 and file.channels==1 and len(file)==48000*duration
        hashes.append(hashlib.sha256(file.read(dtype="float32").tobytes()).hexdigest())
print(json.dumps(hashes))`,
      ...clipPaths,
      await approxClip.path(),
    ]
  );
  assert.deepEqual(JSON.parse(hashes), long.clips);
  console.log("Verified WAV samples for exact and approximate selections");
  await go("play");
  assert.equal(await active(), 0);
  await go("clear");
  await clipsEnabled(false, false);
  await go("switch");
  await go("fit");
  await waitText("#clock", "成品");
  await seek(12400);
  await opt("alignment", "manual");
  await go("shift-100");
  await go("shift-50");
  await go("shift-10");
  await waitText("#map", "-200 ms");
  await go("shift0");
  // Loop switching uses the clipped interval, even if the offset lands
  // before sample zero. Free switching has a different same-time fallback.
  for (let n = 0; n < 5; n++) await go("shift-100");
  await waitText("#map", "-540 ms");
  await seek(200);
  await go("start");
  await seek(2000);
  await go("end");
  await waitText("#selection", "干声 0:00.000 – 0:01.460（已截短）");
  await go("loop");
  await waitText("[data-l=play]", "暂停");
  await go("play");
  await seek(250);
  await go("dry");
  await waitText("#clock", "干声 0:00.000");
  assert.equal(await p.getAttribute("[data-l=loop]", "aria-pressed"), "true");
  await go("clear");
  await go("shift0");
  await go("output");
  await seek(12400);
  await opt("alignment", "dynamic");
  await waitText("#map", "锚点");
  await opt("alignment", "raw");
  const canvas = p.locator("#listen canvas");
  await canvas.focus();
  await p.keyboard.press("Tab");
  await waitText("#clock", "干声 0:12.400");
  await p.keyboard.press("Shift+ArrowRight");
  await waitText("#clock", "0:12.500");
  await p.keyboard.press("Escape");
  assert.equal(await canvas.evaluate((c) => c === document.activeElement), false);
  await p.click("#level-panel > summary");
  await go("levels");
  await p.waitForFunction(
    () =>
      !document.querySelector("#level").options[1].disabled || document.querySelector("#levels-status button")
  );
  if (await p.locator('#level option[value="global"]').isEnabled()) {
    for (const mode of ["global", "active", "manual"]) await opt("level", mode);
    await p.fill("#gain-dry", "10");
    await go("raw");
    assert.equal(await p.inputValue("#level"), "raw");
    await opt("level", "global");
  }
  await p.reload();
  await ready();
  await waitText("#clock", "干声 0:12.500");
  assert.equal(await active(), 0);
  assert.equal(await p.inputValue("#level"), "raw");
  await p.evaluate(() => {
    const old = HTMLMediaElement.prototype.play;
    HTMLMediaElement.prototype.play = function () {
      HTMLMediaElement.prototype.play = old;
      return Promise.reject(Error("blocked"));
    };
  });
  await go("play");
  await waitText("#listen-alert", "重试");
  // Seeking to the endpoint while playing must not trigger HTMLMediaElement's
  // implicit restart from zero, or advance the queue as a natural end.
  await go("play");
  await waitText("[data-l=play]", "暂停");
  await go("forward");
  const end = await p.evaluate(() => Number(document.querySelector("#scrub").max));
  await p.evaluate((ms) => {
    const s = document.querySelector("#scrub");
    s.value = ms;
    s.dispatchEvent(new Event("change"));
  }, end);
  await waitText("#clock", "干声 1:11.000");
  await waitText("[data-l=play]", "播放");
  assert.equal(await active(), 0);
  await go("end");
  assert.ok(await p.locator("[data-l=clip-dry]").isEnabled());
  await p.evaluate(() => media.at(-1).dispatchEvent(new Event("error")));
  await clipsEnabled(false, false);
  await waitText("#listen-alert", "重试加载");
  assert.equal(await p.locator("[data-l=play]").isDisabled(), true);
  assert.equal(await p.evaluate(() => urls.size), 0);
  // An error between the first track's metadata and the other track's
  // metadata must cancel the pair, even if the first promise already resolved.
  await p.evaluate(() => {
    const A = Audio;
    window.Audio = class extends A {
      constructor() {
        super();
        this.addEventListener(
          "loadedmetadata",
          () => {
            window.Audio = A;
            this.dispatchEvent(new Event("error"));
          },
          { once: true }
        );
      }
    };
  });
  await go("retry");
  await waitText("#listen-alert", "重试加载");
  assert.equal(await p.evaluate(() => urls.size), 0);
  assert.equal(await p.locator("[data-l=play]").isDisabled(), true);
  // Analysis failure alone leaves the verified pair available. Rejected
  // file validation must invalidate both sources, including local downloads.
  let levelAttempts = 0;
  const rejectPair = async (route) => {
    const body = route.request().postDataJSON();
    if (body.part === "levels" && ++levelAttempts > 1)
      return route.fulfill({ status: 400, json: { error: "音频已变更" } });
    return route.fulfill({ json: { ...body, state: "unavailable", reason: "分析超时" } });
  };
  await p.route("**/api/listening/analysis", rejectPair);
  await go("retry");
  await ready();
  await waitText("#base-status", "分析超时");
  await p.waitForSelector("#align-panel > summary .analysis-error");
  await seek(3000);
  await go("start");
  await seek(4000);
  await go("end");
  await clipsEnabled(true, true);
  await waitText("#selection-hint", "未对齐");
  await p.click("#level-panel > summary");
  await go("levels");
  await waitText("#levels-status", "分析超时");
  await p.waitForSelector("#level-panel > summary .analysis-error");
  await clipsEnabled(true, true);
  await p.locator("#levels-status button").click();
  await waitText("#listen-alert", "音频已变更");
  await clipsEnabled(false, false);
  assert.equal(await p.textContent("#selection"), "");
  assert.equal(await p.evaluate(() => urls.size), 0);
  await p.unroute("**/api/listening/analysis", rejectPair);
  // Delay base validation past dynamic response and then fail duration validation.
  let unlock;
  const gate = new Promise((resolve) => (unlock = resolve));
  const analysisRoute = async (route) => {
    const res = await route.fetch();
    const data = await res.json();
    if (data.part === "base" && data.state === "ready") {
      await gate;
      data.data.tracks[0].ms += 600;
    }
    await route.fulfill({ response: res, json: data });
  };
  await p.route("**/api/listening/analysis", analysisRoute);
  await go("retry");
  await ready();
  await p.click("#align-panel > summary");
  await opt("alignment", "dynamic");
  await p.waitForFunction(() => !document.querySelector("#dynamic-status").textContent);
  await go("dry");
  await waitText("#clock", "干声");
  await seek(7000);
  await waitText("#here", "无对应点");
  await go("play");
  await waitText("[data-l=play]", "暂停");
  await go("output");
  await waitText("#listen-alert", "未对齐");
  await p.waitForFunction(() => media.at(-2).paused && !media.at(-1).paused && media.at(-1).currentTime >= 7);
  await go("play");
  unlock();
  await waitText("#base-status", "时长偏差");
  await waitText("#here", "无对应点");
  await p.unroute("**/api/listening/analysis", analysisRoute);
  await go("base");
  await waitText("#map", "锚点");
  await opt("alignment", "global");
  await waitText("#map", "相关性");
  // Hold the first write, navigate away before its response, verify both
  // arrival orders using the server token test and this browser handoff.
  const matchSave = (r) => r.url().endsWith("/state") && r.postDataJSON().op === "save";
  await p.evaluate(() => {
    const fetchNow = window.fetch;
    window.fetch = async (...args) => {
      const response = await fetchNow(...args);
      if (args[0].endsWith("/state") && !window.releaseWrite)
        await new Promise((resolve) => (window.releaseWrite = resolve));
      return response;
    };
  });
  const pending = p.waitForRequest(matchSave);
  await seek(2000);
  const first = (await pending).postDataJSON().write;
  await p.waitForFunction(() => !!window.releaseWrite);
  await seek(4000);
  const final = p.waitForRequest((r) => matchSave(r) && !!r.postDataJSON().replaces);
  await p.locator("#listen a").first().click();
  await p.locator('[data-act="dry-save"]').first().waitFor();
  assert.ok(
    await p.evaluate(() =>
      document.dispatchEvent(new KeyboardEvent("keydown", { key: "i", cancelable: true }))
    )
  );
  const body = (await final).postDataJSON();
  assert.equal(body.replaces, first);
  assert.equal(body.payload.positions[long.job].ms, 4000);
  await p.evaluate(() => window.releaseWrite());
  await p.goto(url + "/#listen/" + group[0].run);
  await waitText("#counter", "/ 100");
  await ready();
  await go("start");
  assert.ok(await p.locator("[data-l=clip-output]").isEnabled());
  await press("n");
  // Default queue groups even-numbered sources under the same voice.
  await waitText("#listen-title", "002.wav");
  await ready();
  await clipsEnabled(false, false);
  await press("p");
  await waitText("#listen-title", "000.wav");
  await ready();
  const before = requests.filter((r) => /\/(audio|preview)$/.test(r)).length;
  await go("queue");
  assert.equal(await p.locator("#items [data-job]").count(), 100);
  assert.equal(requests.filter((r) => /\/(audio|preview)$/.test(r)).length, before);
  await p.fill("#q-query", "missing");
  await p.keyboard.press("Space");
  await waitText("#total", "没有匹配");
  await go("reset");
  await opt("q-group", "custom");
  await p.locator("[data-down]").first().click();
  assert.equal(await p.locator("[data-job]").first().getAttribute("data-job"), group[1].job);
  await opt("q-voice", "1");
  assert.equal(await p.locator("[data-job]").count(), 50);
  await go("reset");
  await p.locator("[data-job]").last().click();
  await waitText("#listen-alert", "重试加载");
  await go("prev");
  await ready();
  await waitText("#listen-title", "098.wav");
  await p.setViewportSize({ width: 390, height: 844 });
  assert.equal(await p.evaluate(() => document.documentElement.scrollWidth <= 390), true);
  await go("queue");
  await p.fill("#q-query", "00");
  await go("reset");
  await go("close");
  await p.setViewportSize({ width: 1280, height: 720 });
  const mem = [];
  const cdp = await p.context().newCDPSession(p);
  for (let n = 0; n < 15; n++) {
    await go("prev");
    await ready();
    assert.equal(await p.evaluate(() => urls.size), 2);
    if (n % 7 === 0) {
      await cdp.send("HeapProfiler.collectGarbage");
      mem.push((await cdp.send("Runtime.getHeapUsage")).usedSize);
    }
  }
  console.log("JS heap after GC", mem);
  await p.evaluate(() => {
    for (let k = 0; k < 5; k++) document.querySelector("[data-l=prev]").click();
  });
  await ready();
  await waitText("#listen-title", "078.wav");
  await go("queue");
  await p.fill("#q-query", "07");
  await go("close");
  await p.check("#continuous");
  await p.waitForFunction(() => +document.querySelector("#scrub").max < 2200);
  await seek(1800);
  await go("play");
  await waitText("#listen-title", "079.wav");
  await ready();
  await p.waitForTimeout(2400);
  assert.equal(await active(), 0);
  await waitText("#listen-title", "079.wav");
  await go("prev");

  await ready();
  let unblockAudio;
  const pauseLoad = new Promise((resolve) => (unblockAudio = resolve));
  await p.route("**/api/dry/audio", async (route) => {
    await pauseLoad;
    await route.continue();
  });
  await seek(1800);
  await go("play");
  await waitText("#listen-title", "079.wav");
  await p.evaluate(() => {
    Object.defineProperty(document, "hidden", { configurable: true, value: true });
    document.dispatchEvent(new Event("visibilitychange"));
    delete document.hidden;
  });
  unblockAudio();
  await ready();
  await waitText("#listen-alert", "取消连续播放");
  assert.equal(await active(), 0);
  const tab = await p.context().newPage();
  await tab.goto(p.url());
  await tab.waitForSelector("#clock:not(:empty)");
  const written = tab.waitForResponse(
    (r) => r.url().endsWith("/state") && r.request().postDataJSON().op === "save",
    { timeout: 5000 }
  );
  await tab.locator("[data-l=back]").click();
  await written;
  await go("back");
  await waitText("#save-alert", "另一页面");
  await tab.close();
  await p.locator("#listen a").first().click();
  await p.locator('[data-act="dry-save"]').first().waitFor();
  assert.equal(await p.evaluate(() => urls.size), 0);
  assert.deepEqual(errors, []);
  assert.ok(
    requests.every((r) => r.startsWith(url + "/") && !/\/(listen|create|retry|import|action)$/.test(r)),
    requests
  );
}
run(check).catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
