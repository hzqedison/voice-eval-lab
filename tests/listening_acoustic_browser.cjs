"use strict";
const run = require("./listening_fixture.cjs");
const assert = require("node:assert/strict");

run(async (p, url, long, group) => {
  const requests = [], errors = [];
  p.on("pageerror", e => errors.push(e.message));
  p.setDefaultTimeout(15000);
  const go = k => p.click("[data-l=" + k + "]");
  const ready = () => p.waitForSelector("#controls:enabled");
  const wait = (selector, value) => p.waitForFunction(([s, v]) =>
    document.querySelector(s)?.textContent.includes(v), [selector, value]);
  let release, hold = new Promise(resolve => release = resolve);
  let delayed = true;
  await p.route("**/api/listening/acoustic", async route => {
    const row = route.request().postDataJSON();
    if (row.op !== "index") requests.push(row);
    if (row.op === "start" && delayed) {
      delayed = false;
      await hold;
    }
    await route.continue().catch(() => {});
  });
  await p.goto(url + "/#listen/" + group[0].run);
  await ready();
  await checkAnalysis(p);
  assert.equal(await p.locator("#a-curves").isVisible(), false);
  await go("play");
  await p.waitForFunction(() => document.querySelector("#clock").innerText.includes("00:00.3") ||
    document.querySelector("[data-l=play]").innerText.includes("暂停"));
  await p.waitForTimeout(650);
  assert.ok(requests.some(r => r.op === "start"));
  await p.click("#a-tasks > summary");
  await p.click("#a-action");
  await wait("#a-state", "已取消");
  release();
  await p.waitForTimeout(900);
  assert.equal(requests.filter(r => r.op === "start").length, 1);
  assert.ok(requests.some(r => r.op === "cancel"));
  await go("next");
  await ready();
  await go("next");
  await ready();
  await p.click("#a-pitch");
  await p.click("#a-level");
  await wait("#a-state", "双轨曲线已");
  assert.ok(!requests.some(r => r.job === group[2].job && r.op === "start"));
  await wait("#a-read", "Hz");
  assert.match(await p.textContent("#a-read"), /dBFS/);
  await p.hover("#a-plots");
  const clock = await p.textContent("#clock");
  await go("in");
  await p.click("#align-panel > summary");
  await p.selectOption("#alignment", "raw");
  await p.waitForTimeout(300);
  assert.equal(await p.getAttribute(".a-plot .a-dry", "d"), "");
  assert.equal(await p.textContent("#clock"), clock);
  await go("dry");
  await wait("#a-map", "干声时间轴");
  await p.selectOption("#alignment", "global");
  await go("output");
  await go("fit");
  await p.click("#a-more summary");
  if (process.env.VEL_SHOTS) await p.screenshot({path:"results/a21-desktop.png"});
  await go("queue");
  await p.waitForSelector("[data-acoustic]");
  assert.equal(await p.locator("[data-acoustic]").count(), 100);
  assert.ok(requests.every(r => r.job === group[0].job || r.job === group[4].job));
  await p.locator("[data-acoustic]").nth(1).check();
  await go("close");
  await p.click("#a-batch");
  await wait("#a-count", "已处理 1 首");
  await p.click("#a-auto");
  await p.click("#a-stop");
  await wait("#a-count", "已取消");
  await p.reload();
  await ready();
  await wait("#a-state", "已缓存");
  assert.equal(await p.locator("#a-curves").isVisible(), true);
  assert.equal(await p.locator("#a-stop").isVisible(), false);
  await p.click("#review > summary");
  await p.click("#a-params summary");
  const starts = () => requests.filter(r=>r.op==="start").length;
  const initial = starts();
  await p.fill("#a-param-click", "24");
  await p.click("#a-apply");
  await wait("#a-warning","步长");
  await wait("#a-active","均衡");
  assert.equal(starts(), initial);
  await p.selectOption("#a-preset","sensitive");
  await p.fill("#a-param-click", "5");
  await p.click("#a-apply");
  await wait("#a-active","敏感 · 自定义");
  await wait("#a-values","5倍");
  assert.equal(starts(), initial+1);
  let unblock;
  const gate = new Promise(r=>unblock=r);
  await p.route("**/api/listening/acoustic", async route=>{
    const r = route.request().postDataJSON();
    if (r.op==="lookup" && r.config?.preset==="conservative") await gate;
    await route.fallback();
  });
  await p.selectOption("#a-preset","conservative");
  const slow = p.waitForRequest(r=>r.url().endsWith("/acoustic") && r.postDataJSON()?.op==="lookup");
  await p.click("#a-apply");
  await slow;
  await p.selectOption("#a-preset","balanced");
  await p.click("#a-apply");
  await wait("#a-active","均衡");
  unblock();
  await p.waitForTimeout(300);
  assert.equal(await p.textContent("#a-active"),"均衡");
  assert.equal(starts(),initial+1);
  await p.setViewportSize({width:390,height:844});
  await p.waitForTimeout(250);
  assert.ok(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  if (process.env.VEL_SHOTS) await p.screenshot({path:"results/a21-small.png",fullPage:true});
  // Prove the 500 ms dwell without relying on machine speed. A stale
  // timer must not launch work for the previously selected job.
  const timerResult = await p.evaluate(() => {
    const real = window.setTimeout, clear = window.clearTimeout;
    const pending = new Map(), calls = [];
    let seq = 0;
    try {
      window.setTimeout = (fn, ms) => { pending.set(++seq, {fn, ms}); return seq; };
      window.clearTimeout = id => pending.delete(id);
      const panel = Object.create(AcousticPanel.prototype);
      panel.status = () => {};
      panel.identity = j => j;
      panel.load = task => calls.push(task.job);
      panel.begin("old");
      panel.begin("current");
      const remaining = Array.from(pending.values());
      remaining.forEach(t => t.fn());
      return {delays:remaining.map(t=>t.ms), calls};
    } finally {
      window.setTimeout = real;
      window.clearTimeout = clear;
    }
  });
  assert.deepEqual(timerResult, {delays:[500], calls:["current"]});
  let outage = true;
  const unavailable = async route => {
    if (outage && route.request().postDataJSON().op === "lookup") {
      outage = false;
      return route.fulfill({status:500,json:{error:"临时不可用"}});
    }
    await route.continue();
  };
  await p.route("**/api/listening/acoustic", unavailable);
  await p.reload();
  await wait("#a-state", "临时不可用");
  assert.ok(await p.isEnabled("[data-l=play]"));
  await p.click("#a-tasks > summary");
  await p.click("#a-action");
  await wait("#a-state", "已缓存");
  await p.unroute("**/api/listening/acoustic", unavailable);

  // The first mapped frame starts before the reliable segment. Do not use
  // it as cross-track evidence, even when the cursor itself is in the segment.
  const read = await p.evaluate(() => {
    const panel = Object.create(AcousticPanel.prototype);
    const frames = {duration: 40, step: 20, pitch: [111,222]};
    const parts = document.createElement("div");
    parts.innerHTML = '<div><svg><path/><path/><path/><path/><path/></svg></div>';
    const labels = {plots:parts, read:{}, map:{}};
    Object.assign(panel, {view:{left:0,span:40,total:40}, keys:["pitch"],
      data:{dry:frames,output:frames}, el:k=>labels[k]});
    panel.draw(1,12,[[[10,10],[40,40]]],{ranges:[]});
    return labels.read.textContent;
  });
  assert.ok(read.includes("干声 —") && read.includes("成品 111.0 Hz"), read);

  for (const partial of [false,true]) {
    let lookups = 0;
    const fail = async route => {
      const body = route.request().postDataJSON();
      if (body.op === "lookup") {
        if (partial && !lookups++) {
          const result = await (await route.fetch()).json();
          result.missing = ["output"];
          delete result.tracks.output;
          return route.fulfill({json:result});
        }
        return route.fulfill({status:400,json:{error:"音频已变更"}});
      }
      if (body.op === "status") return route.fulfill({json:{state:"failed",errors:{output:"分析失败"}}});
      await route.continue();
    };
    await p.route("**/api/listening/acoustic", fail);
    await p.reload();
    await wait("#listen-alert", "音频已变更");
    assert.ok(await p.isDisabled("[data-l=play]"));
    assert.ok(await p.isDisabled("[data-l=clip-output]"));
    assert.equal(await p.textContent("#a-read"), "");
    assert.equal(await p.getAttribute(".a-plot .a-dry","d"), null);
    await p.unroute("**/api/listening/acoustic", fail);
  }
  await checkBatch(p, url, group[0]);
  assert.deepEqual(errors, []);
}).catch(e => {console.error(e); process.exitCode = 1;});

async function checkAnalysis(p) {
  const result = await p.evaluate(async () => {
    const root = document.createElement("div");
    root.innerHTML = AcousticPanel.controls + AcousticPanel.charts + AcousticPanel.tasks;
    const job = {id:"a", spec:{source:"A"}, result:{dry_sha:"1",output_sha:"2"}};
    const queue = {checked:new Set(["a"]), sorted:()=>[job], refresh(){}, evidence(){}};
    const invalid = [];
    const panel = new AcousticPanel(root, {durations:[4000,4000]}, {id:"run"}, queue,
      async () => { throw Object.assign(Error("检测参数版本无效"), {status:400}); },
      reason=>invalid.push(reason));
    const task = () => panel.task = {job, row:panel.identity(job)};
    await panel.load(task());
    const review = panel.review;
    let window;
    review.play = g=>window=[g.a,g.b];
    review.update({preliminary:true, events:[0,1,2].map(level=>({id:String(level), level,
      track:"output", kind:"click", start:2000, evidence:{peak_ratio_db:21}}))});
    const markers = [review.visible.at(-1).level];
    review.get("reference").click();
    markers.push(review.visible.at(-1).level);
    review.get("list").querySelector("button").click();
    const show = coverage=>{
      ReviewList.prototype.render.call({data:{events:[],coverage},get:review.get,panel});
      review.update({events:[], coverage});
      return review.get("coverage").textContent + review.get("list").textContent;
    };
    const zero = show({dual:"unavailable",mapped_ms:530,dual_ms:0,dual_reason:"无可靠交集"});
    markers.push(review.visible.length);
    const partial = show({dual:"partial",mapped_ms:4000,dual_ms:2880,dual_deferred:1,
      dual_ranges:[[0,1840],[2960,4000]]});
    const mixed = show({dual:"partial",mapped_ms:3300,dual_ms:1760,
      mapped_ranges:[[0,1240],[1940,4000]],dual_ranges:[[0,540],[2780,4000]],
      dual_support:{breath:[[180,490],[2960,3950]],rebound:[]},
      dual_rejected:[["breath",2780,2920,"context"]],
      dual_deferred:1,deferred_ranges:[["breath",300,400,"shared_attack"]]});
    const folded = review.get("coverage").querySelector("details")?.open === false;
    const detail = review.get("detail").textContent;
    // A direct batch hit supersedes the visible result and any older lookup.
    const old = {preliminary:true,events:[{kind:"click",track:"output",start:2000,
      level:0,confidence:"高",evidence:{peak_ratio_db:21}}]};
    const reply = review => ({review,tracks:{},missing:[],basic:{clicks:{coverage:"missing"}}});
    review.update(old);
    review.get("list").querySelector("button").click();
    let release;
    panel.post = () => new Promise(resolve=>release=resolve);
    const pending = panel.lookup(task());
    panel.post = async body => body.op === "lookup" ?
      reply({events:[],coverage:{dual:"complete",mapped_ms:4000}}) : {state:"done"};
    await panel.batch("batch");
    release(reply(old));
    await pending;
    const direct = [review.visible.length,review.get("detail").textContent,review.get("count").textContent];
    const error = Object.assign(Error("报告版本已过期，请刷新"),{status:400});
    panel.post = async () => { throw error; };
    const late = panel.batch("batch");
    panel.reset();
    task();
    await late;
    const other = {...job,id:"b"};
    panel.task = {job:other,row:panel.identity(other)};
    await panel.batch("batch");
    task();
    panel.post = async () => { throw Object.assign(Error("分析订阅已过期"),{status:400}); };
    await panel.batch("batch");
    const protectedErrors = [...invalid];
    panel.post = async body => body.op === "status" ?
      {state:"failed", errors:{dry:"音频已变更"}} : {};
    await panel.batch("batch");
    let polls = 0;
    panel.post = async body => body.op === "status" ?
      (++polls === 1 ? {state:"running",finished:[],total:3,errors:{output:"音频已变更"}} :
        {state:"failed",errors:{output:"音频已变更"}}) : {};
    await panel.batch("batch");
    panel.post = async body => body.op === "lookup" ?
      {invalidated:["events"], missing:["events"], tracks:{dry:{},output:{}},
       basic:{clicks:{coverage:"missing"}},review:{events:[],preliminary:true}} :
      body.op === "status" ? {state:"failed", errors:{events:"事件超出缓存限制"}} : {};
    await panel.load(task());
    return {direct,mixed,folded,polls,markers,window,detail,zero,partial,protectedErrors,invalid,
      state:panel.el("state").textContent, basic:panel.el("basic").textContent,
      coverage:review.get("coverage").textContent, disabled:panel.el("action").disabled};
  });
  assert.deepEqual(result.direct, [0,"","0 段 · 0 处"]);
  assert.deepEqual(result.protectedErrors, []);
  assert.equal(result.polls, 1);
  assert.deepEqual(result.invalid, ["音频已变更","音频已变更"]);
  assert.deepEqual(result.markers, [0,0,0]);
  assert.deepEqual(result.window, [0,4000]);
  assert.equal(result.detail, "");
  assert.match(result.zero, /530 ms.*交集 0 ms.*未评.*无可靠交集/);
  assert.doesNotMatch(result.zero, /没有匹配/);
  assert.match(result.partial, /2880 ms.*1120 ms.*待核实.*1/);
  assert.match(result.partial, /1\.840.*2\.960/);
  assert.match(result.mixed, /映射内未评[^。]*0\.540–0:01\.240、0:01\.940–0:02\.780/);
  assert.match(result.mixed, /无映射.*1\.240–0:01\.940/);
  assert.match(result.mixed, /异常气声.*可评.*0\.180–0:00\.490.*2\.960–0:03\.950/);
  assert.match(result.mixed, /能量反弹.*未评/);
  assert.match(result.mixed, /异常气声.*2\.780–0:02\.920.*上下文不足/);
  assert.match(result.mixed, /待核实区间.*shared_attack/);
  assert.ok(result.folded);
  assert.match(result.basic, /事件缓存失效/);
  assert.match(result.state, /事件超出缓存限制/);
  assert.ok(result.disabled);
  assert.doesNotMatch(result.coverage, /等待补算/);
}

async function checkBatch(p, url, row) {
  const api = "**/api/listening/acoustic";
  await p.goto(url + "/#listen/" + row.run + "/" + row.job);
  let phase = "seed", full;
  const revision = async route => {
    const body = route.request().postDataJSON();
    const send = json => route.fulfill({json});
    if (body.op === "start") return send({token:"revision"});
    if (body.op === "status") return send(phase === "failed" ?
      {state:"failed",errors:{events:"报告已更新，请刷新"}} : {state:"done"});
    if (body.op !== "lookup") return route.fallback();
    full = body.start == null && body.end == null;
    const events = phase === "seed" ? [{id:"old",kind:"click",track:"output",start:1000,
      level:0,confidence:"高",evidence:{peak_ratio_db:21}}] : [];
    const frames = {duration:2000,step:20,pitch:Array(100).fill(220),level:Array(100).fill(-15)};
    return send({tracks:{dry:frames,output:frames},missing:[],basic:{clicks:{coverage:"complete",events}},
      review:{preliminary:false,events,coverage:{dual:"complete",mapped_ms:2000,dual_ms:2000}}});
  };
  await p.route(api,revision);
  await p.reload();
  await p.click("#a-tasks > summary");
  await p.click("#review > summary");
  await p.waitForSelector("#r-list > button");
  await p.click("[data-l=queue]");
  await p.check('[data-acoustic="'+row.job+'"]');
  await p.click("[data-l=close]");
  await p.click("#a-more summary");
  await p.click("#r-list > button");
  await p.click("[data-l=repeat]");
  const hint = await p.textContent("#r-hint");
  assert.match(hint,/循环/);
  assert.match(await p.textContent("#r-detail"),/21/);
  for (phase of ["failed","done"]) {
    full = false;
    await p.click("#a-batch");
    await p.waitForFunction(n=>document.querySelector("#a-count").textContent.includes("失败 "+n+" 首"),
      phase === "failed" ? 1 : 0);
    assert.match(await p.textContent("#listen-note"),phase === "failed" ? /未知/ : /已有项未提示/);
    assert.equal(await p.textContent("#r-detail"),"");
    assert.equal(await p.locator("#r-list button").count(),0);
    assert.equal(await p.textContent("#r-hint"),hint);
    for (const k of ["play","clip-dry","clip-output"]) assert.ok(await p.isEnabled("[data-l="+k+"]"));
    const clock = await p.textContent("#clock");
    await p.waitForFunction(t=>document.querySelector("#clock").textContent!==t,clock);
    if (phase === "failed") assert.match(await p.textContent("#a-state"),/报告已更新/);
  }
  assert.ok(full);
  assert.match(await p.textContent("#r-count"),/0 段 · 0 处/);
  await p.unroute(api,revision);
  for (const stage of ["start","status","failed","lookup"]) {
    await p.reload();
    await p.click("#a-tasks > summary");
    await p.click("#align-panel > summary");
    await p.click("#review > summary");
    await p.waitForSelector('#a-state[data-ready="yes"]');
    await p.selectOption("#alignment","raw");
    for (const [ms,edge] of [[250,"start"],[1250,"end"]]) {
      await p.locator("#scrub").evaluate((s,x)=>{s.value=x;s.dispatchEvent(new Event("change"));},ms);
      await p.click("[data-l="+edge+"]");
    }
    await p.waitForSelector("[data-l=clip-output]:enabled");
    assert.ok(await p.isEnabled("[data-l=clip-dry]"));
    if (stage === "start") {
      const reject = async route => route.request().postDataJSON().op === "lookup" ?
        route.fulfill({status:400,json:{error:"检测参数格式或版本无效"}}) : route.fallback();
      await p.route(api,reject);
      const selection = await p.textContent("#selection");
      await p.click("#a-params summary");
      await p.selectOption("#a-preset","sensitive");
      await p.click("#a-apply");
      await p.waitForFunction(()=>document.querySelector("#a-state").textContent.includes("检测参数格式或版本无效"));
      assert.equal(await p.textContent("#selection"),selection);
      for (const k of ["play","clip-dry","clip-output"]) assert.ok(await p.isEnabled("[data-l="+k+"]"));
      await p.unroute(api,reject);
    }
    await p.click("[data-l=queue]");
    await p.check('[data-acoustic="'+row.job+'"]');
    await p.click("[data-l=close]");
    await p.click("#a-more summary");
    const reason = stage==="start" ? "当前实验没有此可用任务，请刷新报告" : stage==="lookup" || stage==="failed" ? "音频已变更" : "报告版本已过期，请刷新";
    const fail = async route=>{
      const {op} = route.request().postDataJSON();
      if (op===stage) return route.fulfill({status:400,json:{error:reason}});
      if (op==="start") return route.fulfill({json:{token:"test"}});
      if (op==="status") return route.fulfill({json:stage==="failed" ?
        {state:"failed",errors:{output:reason}} : {state:"done"}});
      return route.fallback();
    };
    await p.route(api,fail);
    await p.click("[data-l=play]");
    await p.click("#a-batch");
    await p.waitForFunction(()=>document.querySelector("#a-count").textContent.includes("失败 1 首"));
    assert.ok((await p.textContent("#listen-alert")).includes(reason),stage);
    for (const k of ["play","clip-dry","clip-output"]) assert.ok(await p.isDisabled("[data-l="+k+"]"),stage);
    assert.equal(await p.textContent("#selection"),"");
    await p.unroute(api,fail);
  }
}
