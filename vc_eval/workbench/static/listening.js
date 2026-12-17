"use strict";

let listeningCleanup;
// An already-running A1 server serves updated HTML but lacks the A2 asset route.
const AcousticUI = typeof AcousticPanel === "function" ? AcousticPanel : class {
  static controls = "";
  static charts = "";
  static tasks = "<article class='panel'>请重启工作台服务以启用声学分析。</article>";
  begin() {}
  reset() {}
  stopBatch() {}
  draw() {}
};
const ListeningUI = (() => {
  const names = ["干声", "成品"],
    kinds = ["dry", "output"];
  const { time, clamp, gain } = Timeline;
  const button = (key, label, cls = "") => `<button data-l="${key}" class="${cls}">${label}</button>`;
  const choose = (id, dict) => `<select id="${id}">${opts(Object.entries(dict))}</select>`;
  const file = (j) => j.spec.source.split("/").pop();
  const score = (j, key) => (key === "ai" ? j.ai?.value : j.result.metrics?.[key]);
  function issue(j) {
    if (j.reviewState) return j.reviewState;
    const values = ["chunk_click_count", "pitch_glitch_count", "clip_pct", "sing_break_pct"].map((k) =>
      score(j, k)
    );
    return values.some((x) => x > 0) ? "有疑点" : "未知";
  }
  function page(run) {
    return `<div id="listen">
 <div class="bar"><div><a href="#dry/${run.id}">← 返回干声报告</a>　<small>${esc(run.name)}</small>
 <h1>同步复听</h1></div>
 <div class="row">${button("prev", "上一条")}<b id="counter"></b>${button("next", "下一条")}${button(
      "queue",
      "复听队列",
      "primary"
    )}</div></div>
 <div id="save-alert" role="status"></div>
 <div class="listen-grid"><article class="panel">
 <div class="bar"><div><h2 id="listen-title"></h2><small id="listen-note"></small></div>
 <div class="row"><button type="button" id="key-toggle" aria-label="复听快捷键" aria-describedby="key-state key-help">
 <span id="key-state">快捷键已暂停</span></button><small id="key-help" aria-live="polite"></small>
 <label><input type="checkbox" id="continuous">连续播放</label></div></div>
 <div id="listen-alert" role="status"></div>
 <fieldset disabled id="controls">
 <div class="bar"><div class="row">${button("dry", "干声")}${button("output", "成品")}${button(
      "switch",
      "切轨 ⇥"
    )}</div>
 <div class="row">${button("out", "−")}${button("fit", "全段")}${button("in", "+")}</div></div>
 ${AcousticUI.controls}
 <div id="r-mode" hidden class="row">
 <button data-l="free">返回自由复听</button><button data-l="repeat">循环复听</button>
 <small id="r-hint"></small></div>
 <div class="wave"><canvas aria-label="双轨波形，上方干声、下方成品。点选定位，拖选区间，Esc 退出快捷键" tabindex="0"></canvas>
 <span id="dry-time"></span><span id="output-time"></span></div>
 ${AcousticUI.charts}
 <input id="scrub" aria-label="播放位置" type="range" min="0" step="1" value="0">
 <div class="bar"><div class="row">${button("play", "▶ 播放", "primary")}<b id="clock"></b></div>
 <label>倍速 ${choose("speed", {
   0.5: "0.5×",
   0.75: "0.75×",
   "1.0": "1×",
   1.25: "1.25×",
   1.5: "1.5×",
   "2.0": "2×",
 })}</label></div>
 <div class="row">${button("back", "−2 秒")}${button("minus", "−100 ms")}${button("plus", "+100 ms")}${button(
      "forward",
      "+2 秒"
    )}</div>
 <div class="row">${button("start", "起点 I")}${button("end", "终点 O")}${button("loop", "循环 L")}${button(
      "clear",
      "清除选区"
    )}</div>
 <div class="row"><small id="selection"></small><small id="selection-hint"></small></div>
 <div class="row"><button data-l="clip-dry" disabled>下载干声切片</button>
 <button data-l="clip-output" disabled>下载成品切片</button>
 <small id="clip-note">WAV · 保留原速和原始响度</small></div>
 </fieldset>
 <small>上轨干声，下轨成品。拖选或用 I / O 设区间。虚线为估算选区，彩色底线为可对齐区间，紫色短条为人工标注。</small>
 <details><summary>复听快捷键</summary>双轨就绪后默认启用。空格播放或暂停，Tab 切轨，方向键移动 2 秒，加 Shift 移动 100 毫秒。I / O 设起止点，L 循环，M 回溯标记，Shift + M 标记并循环，N / P 换歌。输入、选择和弹窗操作期间暂停。Esc 恢复普通导航，点击快捷键按钮或波形重新启用。</details>
 </article>
 <aside>
 <article id="human" class="panel" hidden></article>
 ${AcousticUI.tasks}
 <details class="panel side-section" id="align-panel">
 <summary>时间对齐 <small id="align-summary"></small><small class="analysis-error">分析失败，展开重试</small></summary>
 <label>对齐方式 ${choose("alignment", {
   global: "全局自动",
   raw: "原始时间",
   dynamic: "动态映射",
   manual: "手动微调",
 })}</label>
 <div id="manual" hidden>正值让干声定位更晚，单位 ms
 <div class="row">${[-100, -50, -10, 10, 50, 100, 0]
   .map((n) => button("shift" + n, n === 0 ? "复位" : (n > 0 ? "+" : "") + n))
   .join("")}</div></div>
 <p id="map"></p><p id="here"></p>
 <details><summary>查看有效区间</summary><small id="segments"></small></details>
 <div id="base-status"></div><div id="dynamic-status"></div>
 </details>
 <details class="panel side-section" id="level-panel">
 <summary>试听响度 <small id="level-summary"></small><small class="analysis-error">分析失败，展开重试</small></summary>
 <label>响度模式 ${choose("level", {
   raw: "原始响度",
   global: "全局匹配",
   active: "有效人声匹配",
   manual: "手动增益",
 })}</label>
 <div id="trim" hidden>${kinds
   .map(
     (k, i) =>
       `<label>${names[i]} <input id="gain-${k}" type="number" min="-36" max="24" step="0.5" value="0"> dB</label>`
   )
   .join("")}</div>
 <div id="meter"></div><div id="levels-status"></div>
 <div class="row"><button data-l="levels" id="measure-levels">测量响度</button>${button(
   "raw",
   "恢复原始"
 )}</div></details>
 </aside></div>
 <dialog id="listen-queue"><div class="bar"><h2>复听队列</h2>${button("close", "关闭")}</div>
 <small ${AcousticUI.controls ? "" : "hidden"}>勾选歌曲后关闭队列，在「声学分析」中启动批量分析。</small>
 <div id="filters"></div><div class="bar"><b id="total"></b>${button(
   "reset",
   "清空筛选"
 )}</div><div id="items"></div></dialog></div>`;
  }
  const defaults = {
    group: "voice",
    query: "",
    voice: "",
    scene: "",
    tier: "",
    played: "",
    issue: "",
    metric: "",
    min: "",
    max: "",
  };
  class Queue {
    constructor(jobs, run, state, blind) {
      this.blind = blind;
      this.progress = {};
      this.filterReview = "";
      if (blind) state = {positions:state.positions};
      this.jobs = jobs;
      this.checked = new Set();
      this.cfg = run.config;
      this.positions = state.positions || {};
      this.filters = { ...defaults, ...state.filters };
      const ids = new Set(run.jobs.map((j) => j.id));
      this.order = (state.order || []).filter((id) => ids.delete(id)).concat([...ids]);
      const fields = {
        group: ["分组", { voice: "按音色", dry: "按干声", issue: "已有疑点优先", custom: "自定义顺序" }],
        query: ["素材", "search"],
        voice: [
          "音色",
          { "": "全部音色", ...Object.fromEntries(jobs.map((j) => [j.spec.voice, j.spec.title])) },
        ],
        scene: ["场景", { "": "全部场景", singing: "唱歌", speech: "说话" }],
        tier: ["输出", { "": "全部档位", yes: "校准", no: "未校准" }],
        played: ["试听", { "": "全部状态", yes: "已试听", no: "未试听" }],
        issue: ["疑点", { "": "不限", 有疑点: "有疑点", 已有项未提示: "已有项未提示", 未知: "未知" }],
        metric: ["评分", { "": "不限", dns_ovr: "DNSMOS", sing_rpa_50c: "音准命中 %", ai: "AI 听感" }],
        min: ["最低分", "number"],
        max: ["最高分", "number"],
      };
      $("#filters").innerHTML = Object.entries(fields)
        .map(
          ([k, [label, v]]) =>
            `<label>${label}${
              typeof v === "string" ? `<input id="q-${k}" type="${v}" maxlength="512">` : choose("q-" + k, v)
            }</label>`
        )
        .join("");
      if (blind) {
        for (const k of ["metric","min","max","issue"]) $("#q-"+k).closest("label").hidden = true;
        for (const k of ["issue","custom"]) $('#q-group option[value="'+k+'"]').remove();
      }
      this.sync();
    }
    sync() {
      for (const [k, v] of Object.entries(this.filters)) $("#q-" + k).value = v;
    }
    evidence(j, review, refresh = true) {
      const c = review.coverage;
      j.reviewState = (review.count ?? review.events.length) ? "有疑点" :
        c.dual !== "complete" || Object.values(c).includes("unavailable") || c.intonation?.shift === null ?
          "未知" : "已有项未提示";
      if (refresh) this.refresh?.();
    }
    sorted() {
      const group = this.filters.group;
      const key = (j) => (group === "dry" ? [j.spec.source, j.spec.title] : [j.spec.title, j.spec.source]);
      return [...this.jobs].sort((a, b) => {
        if (group === "custom") return this.order.indexOf(a.id) - this.order.indexOf(b.id);
        if (group === "issue") {
          const delta = Number(issue(b) === "有疑点") - Number(issue(a) === "有疑点");
          if (delta) return delta;
        }
        return key(a).join("/").localeCompare(key(b).join("/"), "zh-CN", { numeric: true });
      });
    }
    reviewed(j) {
      const pair = this.progress[j.id];
      return pair && pair[0] === j.result.dry_sha && pair[1] === j.result.output_sha;
    }
    match(j) {
      if (this.filterReview && this.filterReview !== (this.reviewed(j) ? "yes" : "no")) return false;
      const f = this.filters;
      if (f.query && !j.spec.source.toLowerCase().includes(f.query.trim().toLowerCase())) return false;
      if (
        (f.voice && f.voice !== String(j.spec.voice)) ||
        (f.scene && f.scene !== this.cfg.scene) ||
        (f.tier && f.tier !== (this.cfg.calibrate ? "yes" : "no")) ||
        (f.played && f.played !== (this.positions[j.id]?.played ? "yes" : "no")) ||
        (f.issue && f.issue !== issue(j))
      )
        return false;
      const v = score(j, f.metric);
      return (
        !f.metric || (Number.isFinite(v) && (f.min === "" || v >= +f.min) && (f.max === "" || v <= +f.max))
      );
    }
    neighbor(j, dir) {
      const list = this.sorted();
      return (dir > 0 ? list.slice(list.indexOf(j) + 1) : list.slice(0, list.indexOf(j)).reverse()).find(
        (x) => this.match(x)
      );
    }
    show(j) {
      const all = this.sorted(),
        list = all.filter((x) => this.match(x));
      const i = list.indexOf(j);
      $("#counter").textContent = (i < 0 ? "筛选外" : i + 1) + " / " + list.length;
      for (const [dir, id] of [
        [-1, "prev"],
        [1, "next"],
      ])
        $('[data-l="' + id + '"]').disabled = !this.neighbor(j, dir);
      if (!$("#listen-queue").open) return;
      $("#total").textContent = list.length
        ? list.length + " / " + all.length + " 项"
        : "没有匹配项，请清空筛选";
      $("#q-min").disabled = $("#q-max").disabled = !this.filters.metric;
      $("#items").innerHTML = list
        .map((x, k) => {
          const value = score(x, this.filters.metric);
          return `<div class="queue-entry"><label ${AcousticUI.controls ? "" : "hidden"}><input type="checkbox" data-acoustic="${x.id}"
 aria-label="选择第 ${k + 1} 项进行分析" ${this.checked.has(x.id) ? "checked" : ""}></label><button data-job="${x.id}" aria-current="${j === x}">${
            k + 1
          }. ${esc(file(x))} · ${esc(x.spec.title)}
 <small>${this.positions[x.id]?.played ? "已试听" : "未试听"}${this.blind ? "" : " · " + issue(x)}${this.reviewed(x) ? " · 有评价" : ""}${
            this.filters.metric ? " · " + value.toFixed(2) : ""
          }</small></button>
 ${
   this.filters.group === "custom"
     ? `<button data-up="${x.id}" ${k ? "" : "disabled"}>上移</button><button data-down="${x.id}" ${
         k + 1 < list.length ? "" : "disabled"
       }>下移</button>`
     : ""
 }</div>`;
        })
        .join("");
    }
    swap(id, dir) {
      const other = this.neighbor(
        this.jobs.find((j) => j.id === id),
        dir
      );
      if (!other) return;
      const a = this.order.indexOf(id),
        b = this.order.indexOf(other.id);
      [this.order[a], this.order[b]] = [this.order[b], this.order[a]];
    }
  }

  async function post(path, body, options = {}) {
    const r = await fetch("/api/" + path, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Workbench": "1" },
      body: JSON.stringify(body),
      ...options,
    });
    if (!r.ok) {
      const error = Error((await r.json()).error);
      error.status = r.status;
      throw error;
    }
    return path === "listening/evidence" || path === "dry/audio" || path === "listening/preview" ? r.blob() : r.json();
  }
  async function open(run, explicit, state, humanMode = "debug") {
    const blind = humanMode === "independent";
    main.innerHTML = page(run);
    const jobs = run.jobs.filter(listenable);
    const q = new Queue(jobs, run, state.payload, blind);
    const describe = j => (run.config.scene === "singing" ? "唱歌" : "说话") +
      " · " + (run.config.calibrate ? "校准输出" : "未校准输出") + (blind ? "" : " · " + issue(j));
    q.refresh = () => {
      if (!ready) return;
      $("#listen-note").textContent = describe(job);
      q.show(job);
    };
    const root = $("#listen"),
      drawer = $("#listen-queue"),
      canvas = $("#listen canvas");
    const at = (k) => root.querySelector('[data-l="' + k + '"]');
    const note = (s) => ($("#listen-alert").textContent = s);
    const view = new Timeline.View(canvas, ["#087e81", "#4b62ed"], (track, start, end) => {
      if (!ready) return;
      leaveReview(false);
      if (end !== null) {
        singleMark = false;
        handSelection = selection = Timeline.span(track, start, end);
        loop = false;
      }
      jump(track, start);
    });
    const acoustic = new AcousticUI(root, view, run, q, post, invalidate);
    const life = new AbortController();
    if (!blind && acoustic.review && state.acousticSchema) acoustic.configure(state.acousticSchema, life.signal);
    if (acoustic.review && (!state.reviewIndex || blind)) acoustic.curvesOnly();
    if (blind && acoustic.review) {
      acoustic.flags = {pitch:false,level:false};
      acoustic.layout();
      $("#a-basic").hidden = true;
    }
    life.signal.addEventListener("abort", () => acoustic.stopBatch());
    window.addEventListener("pagehide", () => { leaveReview(true); acoustic.stopBatch(); acoustic.reset(); }, {signal: life.signal});
    window.addEventListener("pageshow", e => { if (e.persisted && ready) acoustic.begin(job); }, {signal: life.signal});
    let job,
      player,
      load,
      visibility = 0,
      restoring = false,
      ready = false,
      loop = false,
      selection,
      info,
      delta = 0,
      frame,
      lastDraw = 0;
    let revision = state.revision,
      saving = false,
      dirty = false,
      conflict = false;
    const alert = $("#save-alert");
    let lastJob;
    const mode = () => $("#alignment").value;
    let review = null, singleMark = false, handSelection = null;
    function leaveReview(restore) {
      if (!review) return;
      const saved = review.free;
      review = null;
      acoustic.review.leave();
      $("#r-mode").hidden = true;
      player.once = player.loop = null;
      loop = false;
      selection = saved.selection;
      updateMap();
      if (restore) {
        player.stop();
        view.left = saved.left;
        view.span = saved.span;
        loop = saved.loop;
        jump(saved.track, saved.ms, false);
      }
    }
    function hearGroup(g) {
      if (!ready) return;
      singleMark = false;
      const free = review?.free ?? {selection, track:player.track, ms:player.ms, loop, left:view.left, span:view.span};
      player.stop();
      player.loop = player.once = null;
      review = null;
      updateMap();
      selection = Timeline.span(1,g.a,g.b);
      const seg = mapping();
      const locked = Timeline.reviewRanges(seg, selection, player.durations, offsetForMode(),
        ["manual","raw"].includes(mode()));
      const dryContext = g.context?.track === "dry";
      if (dryContext) {
        // Use the native dry note even if the current audition mapping differs.
        selection = Timeline.span(0,g.context.start,g.context.end);
        Object.assign(locked, Timeline.selectionRanges(seg,selection,player.durations,
          offsetForMode(),["manual","raw"].includes(mode())));
      }
      review = {free, locked, seg, offset:offsetForMode(), map:$("#map").textContent, context:g.context};
      loop = false;
      $("#r-mode").hidden = false;
      updateMap();
      if (view.span < g.b - g.a) view.zoom((g.b-g.a+500)/view.span,(g.a+g.b)/2);
      if (dryContext) jump(0,g.context.start,true);
      else jump(1,g.a,true);
    }
    if (acoustic.review) acoustic.review.play = hearGroup;
    const human = typeof HumanPanel === "function" ? new HumanPanel({
      root, run, q, post, ready:()=>ready, mode:humanMode, signal:life.signal,
      settings:() => ({alignment:mode(), offset:offsetForMode() ?? null, speed:player.rate, gains:[...player.gains]}),
      now:() => {
        if (!ready) throw Error("请等待双轨加载");
        const marks = handSelection;
        let selected;
        if (marks?.start && marks?.end) {
          const track = marks.start.track;
          const mixed = track !== marks.end.track;
          const linkedRange = linked(mapping(), marks);
          if (mixed && (linkedRange.kind !== "mapped" || ["raw","manual"].includes(mode())))
            throw Error("选区跨轨且映射不可靠，请在同一轨选择");
          if (linkedRange.ranges[track]) selected = [track,...linkedRange.ranges[track]];
        }
        return {selected, track:player.track, ms:player.ms, durations:player.durations};
      },
      releaseMark,
      play:(track,a,b,repeat,id) => {
        if (!ready) return;
        if (repeat && loop && selection?.markId === id) {
          stopMarkLoop();
          save();
          return;
        }
        leaveReview(false);
        singleMark = !repeat;
        selection = { ...Timeline.span(track,a,b), markId:id };
        loop = repeat;
        jump(track,a,true);
      }
    }) : null;
    if (human && acoustic.review && !blind)
      acoustic.review.assess = (r,data) => human.assess(r,data);
    const range = (i) => linked().ranges[i];
    function linked(seg = mapping(), marks = selection) {
      if (review && marks === selection) return review.locked;
      return Timeline.selectionRanges(
        seg,
        marks,
        player.durations,
        offsetForMode(),
        ["manual", "raw"].includes(mode())
      );
    }
    function mapping() {
      if (!ready) return [];
      if (review) return review.seg;
      if (mode() === "raw") return Timeline.fixed(0, player.durations);
      if (mode() === "manual")
        return Timeline.fixed((info.base?.mapping.offset || 0) + delta, player.durations);
      if (!info.base || info.mismatch) return [];
      return info[mode() === "dynamic" ? "dynamic" : "base"]?.mapping.segments || [];
    }
    function offsetForMode() {
      if (review) return review.offset;
      const base = info.base?.mapping;
      if (mode() === "raw") return 0;
      if (mode() === "manual") return (base?.offset || 0) + delta;
      return !info.mismatch && base?.segments.length ? base.offset : undefined;
    }
    function target(seg, track, position, pair) {
      const offset = offsetForMode();
      const span = (loop || review) && pair.ranges[1 - track];
      if (!span) return Timeline.destination(seg, track, position, player.durations, offset);
      // A clipped loop wraps at its own boundaries. Free navigation's
      // same-time fallback would skip the beginning of the other track.
      const shift = position + (track ? 1 : -1) * (offset ?? 0);
      // A window may straddle a gap even though the current point has a
      // measured anchor. Use that point just like the acoustic cursor does.
      const exact = review || pair.kind === "mapped" ? Timeline.project(seg, track, position) : null;
      const ms = exact ?? (review ? Timeline.reviewPoint(seg, track, position, offset) : shift);
      const kind = exact !== null ? "mapped" : pair.kind;
      if (review && !loop) {
        if (ms >= player.durations[1-track] - .5) return {ms:span[1], kind:"end"};
        return {ms: Math.max(span[0], Math.min(ms, span[1])), kind};
      }
      return { ms: ms < span[0] || ms >= span[1] ? span[0] : ms, kind };
    }
    function updateMap() {
      $("#align-summary").textContent = $("#alignment").selectedOptions[0].text;
      const seg = mapping();
      const map = info[mode() === "dynamic" ? "dynamic" : "base"]?.mapping;
      $("#alignment").disabled = !ready || !!review;
      $("#manual").hidden = mode() !== "manual" || !!review;
      const offset = (map?.offset || 0) + delta;
      $("#map").textContent = review ? review.map + " · 复听期间锁定，返回自由复听后可调整" :
        mode() === "raw"
          ? "按相同时间定位，不补偿偏移"
          : mode() === "manual"
          ? "干声相对成品 " + offset + " ms" + (!map?.segments.length ? " · 从零微调" : "")
          : !seg.length
          ? map?.reason || "暂无可靠映射，可独立试听"
          : mode() === "dynamic"
          ? "按音节附近的锚点定位，保留原速"
          : "干声相对成品 " + map.offset + " ms · 相关性 " + map.confidence.toFixed(2);
      $("#segments").textContent =
        seg
          .map(
            (s) =>
              "成品 " +
              time(s[0][0]) +
              "–" +
              time(s.at(-1)[0]) +
              " ↔ 干声 " +
              time(s[0][1]) +
              "–" +
              time(s.at(-1)[1])
          )
          .join("\n") || "暂无有效区间";
      syncLoop();
    }
    function stopMarkLoop() {
      loop = false;
      player.stop();
      syncLoop();
    }
    function releaseMark(id) {
      // A temporary system review may restore the previous selection later.
      const owner = review?.free.selection ?? selection;
      if (!owner?.markId || (id && owner.markId !== id)) return;
      delete owner.markId;
      if (review) review.free.loop = false;
      else if (loop && ready) stopMarkLoop();
    }
    function syncLoop() {
      if (!ready) return;
      const { ranges, trimmed, kind } = linked();
      const r = ranges[player.track];
      if (!r) loop = false;
      player.loop = loop ? r : null;
      player.once = (review || singleMark) && !loop ? r : null;
      if (review) {
        at("repeat").setAttribute("aria-pressed",loop);
        at("repeat").textContent = loop ? "取消循环" : "循环复听";
        $("#r-hint").textContent = (review.context ? "前置高音 · " : "") + (loop ? "循环" : "单次") + " · " + (r ? time(r[0]) + " – " + time(r[1]) : "无有效范围");
      }
      human?.syncMarkLoop(loop ? selection?.markId : null);
      at("loop").disabled = !r;
      at("loop").setAttribute("aria-pressed", loop);
      const hints = { estimate: "近似对齐 · 按全局偏移", raw: "未对齐 · 按相同时间" };
      if (review && mode() === "dynamic" && review.seg.length)
        hints[kind] = kind === "mapped" ? "" : "缺口处近似试听，保留有效锚点";
      const description = ranges.map(
        (pair, i) =>
          names[i] +
          " " +
          (pair ? time(pair[0]) + " – " + time(pair[1]) + (trimmed[i] ? "（已截短）" : "") : "无重叠片段")
      );
      $("#selection").textContent = !selection
        ? "可拖选区间"
        : !ranges.some(Boolean)
        ? "终点须晚于起点"
        : description.join("　");
      $("#selection-hint").textContent = ranges.some(Boolean) ? hints[kind] || "" : "";
      for (const [i, kind] of kinds.entries()) {
        const b = at("clip-" + kind);
        const span = ranges[i];
        b.disabled = !clipFrames(player.clips[i], span);
        b.title = b.disabled ? "" : names[i] + " " + time(span[0]) + " – " + time(span[1]);
      }
      const missing = names.filter((_, i) => !player.clips[i]);
      $("#clip-note").textContent = missing.length
        ? missing.join("、") + "格式不支持切片"
        : "WAV · 保留原速和原始响度";
      player.boundary();
    }
    function resetClips() {
      $("#selection-hint").textContent = "";
      for (const kind of kinds) {
        const b = at("clip-" + kind);
        b.disabled = true;
        b.title = "";
      }
      $("#clip-note").textContent = "";
    }
    function downloadClip(i) {
      const source = player.clips[i];
      const frames = clipFrames(source, range(i));
      if (!frames) return;
      const ms = frames.map((n) => Math.round((n * 1000) / source.rate));
      const safe = (s) =>
        Array.from(s.replace(/[<>:"/\\|?*\x00-\x1f]/g, "_"))
          .slice(0, 38)
          .join("");
      const stem = safe(file(job).replace(/\.[^.]+$/, ""));
      const a = document.createElement("a");
      a.download = [stem, safe(job.spec.title), job.id.slice(0, 8), names[i], ms.join("-") + "ms.wav"].join(
        "-"
      );
      const url = URL.createObjectURL(wavClip(source, frames));
      a.href = url;
      try {
        a.click();
      } finally {
        setTimeout(() => URL.revokeObjectURL(url), 3000);
      }
    }
    function updateLevels() {
      const data = info.levels;
      const sel = $("#level");
      $("#level-summary").textContent = sel.selectedOptions[0].text;
      $("#trim").hidden = sel.value !== "manual";
      const manual = kinds.map((k) => clamp(Number($("#gain-" + k).value) + 36, 60) - 36);
      const gains = gain(sel.value, data, manual) || [0, 0];
      player?.setGain(gains);
      for (const opt of sel.options) opt.disabled = !gain(opt.value, data, manual);
      const active = sel.value === "active";
      const value = (x) => (Number.isFinite(x) ? x.toFixed(1) : "—");
      $(
        "#meter"
      ).innerHTML = `<div class="meter"><small>轨道</small><small>原始</small><small>增益</small><small>试听</small>${names
        .map((n, i) => {
          const v = active ? data?.active?.[i] : data?.readings[i].lufs;
          return `<b>${n}</b><span>${value(v)}</span><span>${value(gains[i])}</span><span>${
            Number.isFinite(v) ? value(v + gains[i]) : "—"
          }</span>`;
        })
        .join("")}</div><small>${active ? "共同活动段估算 dBFS" : "综合响度 LUFS"} · 增益 dB<br>${
        sel.value === "raw"
          ? "原始文件电平，未加保护"
          : sel.value === "manual"
          ? "请求 " +
            manual.join(" / ") +
            " dB · " +
            (gains.some((g, i) => g < manual[i]) ? "已限制放大" : "无需限制放大")
          : "真峰值保护 ≤ −1 dBTP"
      }${data && !data.active ? "<br>共同有效段不足，无法匹配人声" : ""}${
        data && sel.options[1].disabled ? "<br>综合响度不足，无法全局匹配" : ""
      }</small>`;
    }
    async function analyze(part) {
      if (!ready || info[part]) return;
      const { signal } = load;
      const status = $("#" + part + "-status");
      status.textContent =
        part === "levels"
          ? "正在测量响度…"
          : part === "base"
          ? "正在生成波形和全局对齐…"
          : "正在计算动态映射…";
      if (part === "levels") $("#measure-levels").disabled = true;
      info[part + "Pending"] = true;
      const { dry_sha, output_sha } = job.result;
      const body = { run: run.id, job: job.id, dry_sha, output_sha, part };
      try {
        let res;
        for (let i = 0; i < 240; i++) {
          res = await post("listening/analysis", body, { signal });
          signal.throwIfAborted();
          if (Object.keys(body).some((k) => res[k] !== body[k])) return invalidate("分析版本已过期");
          if (res.state !== "pending") break;
          await new Promise((resolve) => setTimeout(resolve, 250));
          signal.throwIfAborted();
        }
        if (res.state !== "ready") throw Error(res.reason || "分析超时");
        if (part === "base") {
          if (res.data.tracks.some((t, i) => Math.abs(t.ms - player.durations[i]) > 100)) {
            info.mismatch = true;
            delete info.dynamic;
            throw Error("浏览器时长偏差超过 100 ms，自动对齐已停用");
          }
          info.mismatch = false;
          view.tracks = res.data.tracks;
        }
        if (part === "dynamic" && info.mismatch) throw Error("时长不一致，已停用动态映射");
        info[part] = res.data;
        status.textContent = "";
        if (part === "levels") {
          updateLevels();
          $("#measure-levels").hidden = true;
        } else {
          updateMap();
          if (part === "base" && mode() === "dynamic" && !info.dynamicPending && !info.dynamic)
            analyze("dynamic");
        }
      } catch (e) {
        if (!signal.aborted) {
          // The analysis API rejects invalid requests/files with 400. A valid
          // pair with unavailable analysis instead returns a normal state.
          if (e.status === 400) return invalidate(e.message);
          status.innerHTML = esc(e.message) + " " + button(part, "重试");
          if (info.mismatch) updateMap();
          if (part === "levels") $("#measure-levels").hidden = true;
        }
      } finally {
        if (!signal.aborted) info[part + "Pending"] = false;
      }
    }
    function paint(t) {
      frame = requestAnimationFrame(paint);
      if (!ready || t - lastDraw < (player.playing || view.drag ? 30 : 90)) return;
      lastDraw = t;
      const i = player.track,
        ms = player.ms,
        d = player.durations,
        seg = mapping();
      const pair = linked(seg);
      const other = target(seg, i, ms, pair);
      const otherMs = other.kind === "mapped" || (loop && pair.ranges[1 - i]) ? other.ms : null;
      const drag = view.drag;
      const marks = drag
        ? Timeline.span(drag.track, Math.min(drag.start, drag.end), Math.max(drag.start, drag.end))
        : selection;
      const ranges = drag ? linked(seg, marks) : pair;
      view.draw(i, ms, seg, ranges, otherMs, acoustic.review?.visible, human?.session?.data?.marks);
      acoustic.draw(i, ms, mode() === "dynamic" || mode() === "global" ? seg : null, ranges);
      $("#clock").textContent = names[i] + " " + time(ms) + " / " + time(d[i]);
      for (let k = 0; k < 2; k++) {
        at(kinds[k]).setAttribute("aria-pressed", i === k);
        $("#" + kinds[k] + "-time").textContent =
          names[k] +
          " " +
          (k !== i && otherMs !== null && other.kind !== "mapped" ? "≈" : "") +
          time(i === k ? ms : otherMs) +
          " / " +
          time(d[k]);
      }
      $("#here").textContent =
        other.kind === "end"
          ? "目标轨已结束，切换后将停在片尾。"
          : other.kind === "before"
          ? "按偏移计算的位置早于起点，切轨将按原始时间试听（未对齐）。"
          : other.kind === "estimate"
          ? (review && mode() === "dynamic" ? "切轨将在缺口处近似对齐。" : "切轨将按全局偏移近似对齐。")
          : other.kind === "raw"
          ? "当前位置无对应点，切轨将按原始时间试听（未对齐）。"
          : names[i] + " " + time(ms) + " → " + names[1 - i] + " " + time(other.ms);
      at("play").textContent = player.busy ? "定位中…" : player.playing ? "Ⅱ 暂停" : "▶ 播放";
      if (!scrubbing) {
        $("#scrub").max = Math.ceil(d[i]);
        $("#scrub").value = Math.round(ms);
      }
    }
    function capture(played = false) {
      if (!ready || player.busy || restoring) return;
      const { dry_sha, output_sha, seconds, length } = job.result;
      const index = review?.free.track ?? player.track;
      const track = kinds[index],
        ms = Math.round(clamp(review?.free.ms ?? player.ms, (index ? length : seconds) * 1000));
      q.positions[job.id] = {
        track,
        ms,
        dry_sha,
        output_sha,
        played: played || !!q.positions[job.id]?.played,
      };
      lastJob = job.id;
      dirty = true;
    }
    async function flush(final = false) {
      if (!dirty || conflict || (saving && !final)) return;
      // A page can disappear before the in-flight response. A terminal snapshot
      // may replace only its own predecessor, in either network arrival order.
      const prior = saving;
      const token = crypto.randomUUID().replaceAll("-", "");
      saving = token;
      dirty = false;
      const current = lastJob;
      const payload = { current, positions:q.positions, order:blind ? state.payload.order || [] : q.order,
        filters:blind ? state.payload.filters || {} : q.filters };
      try {
        const result = await post(
          "listening/state",
          { op: "save", run: run.id, revision, payload, ...(prior ? { replaces: prior } : { write: token }) },
          { keepalive: true }
        );
        if (saving !== token) return;
        conflict = !!result.conflict;
        revision = result.revision;
        alert.innerHTML = conflict ? "另一页面已更新断点，已停止写入。" + button("reload", "重新读取") : "";
      } catch (e) {
        if (saving !== token) return;
        alert.innerHTML = "断点保存失败，" + esc(e.message) + " " + button("save", "重新保存");
      } finally {
        if (saving === token) {
          saving = false;
          if (dirty) flush();
        }
      }
    }
    function save() {
      if (ready) {
        capture();
        flush();
      }
    }
    function invalidate(reason) {
      human?.detach();
      ready = false;
      job.reviewState = "未知";
      $("#listen-note").textContent = describe(job);
      q.show(job);
      showKeys();
      resetClips();
      if (lastJob === job.id) dirty = false;
      load.abort();
      review = null;
      $("#r-mode").hidden = true;
      singleMark = false;
      handSelection = selection = null;
      info = {};
      loop = false;
      view.reset([]);
      canvas.getContext("2d").clearRect(0, 0, canvas.width, canvas.height);
      for (const id of [
        "map",
        "here",
        "segments",
        "clock",
        "selection",
        "base-status",
        "dynamic-status",
        "levels-status",
        "dry-time",
        "output-time",
        "meter",
      ])
        $("#" + id).textContent = "";
      $("#controls").disabled =
        $("#alignment").disabled =
        $("#level").disabled =
        $("#measure-levels").disabled =
          true;
      $("#manual").hidden = $("#trim").hidden = true;
      $("#listen-alert").innerHTML = esc(reason) + " " + button("retry", "重试加载") + " 或返回报告分轨试听";
    }
    function event(type, reason) {
      if (type === "decode") return invalidate(reason);
      if (!ready || (restoring && type === "paused")) return;
      if (type === "error") {
        if (loop && selection?.markId) stopMarkLoop();
        note(reason);
        return;
      }
      capture(type === "playing");
      if (type !== "playing") flush();
      q.show(job);
      if (type === "ended" && $("#continuous").checked) next(1, true);
    }
    let changing = 0;
    async function select(j, play = false, initial = false) {
      const change = ++changing;
      if (human?.panel.inert) return;
      if ((human?.session?.dirty || human?.session?.saving) && !await human.finish()) return;
      if (life.signal.aborted || change !== changing) return;
      human?.detach();
      save();
      ready = false;
      showKeys();
      resetClips();
      load?.abort();
      load = new AbortController();
      const { signal } = load;
      acoustic.reset();
      signal.addEventListener("abort", () => acoustic.reset(), {once: true});
      const intent = visibility;
      job = j;
      review = null;
      $("#r-mode").hidden = true;
      loop = false;
      singleMark = false;
      handSelection = selection = null;
      info = {};
      delta = 0;
      scrubbing = false;
      view.reset([]);
      canvas.getContext("2d").clearRect(0, 0, canvas.width, canvas.height);
      for (const id of [
        "dry-time",
        "output-time",
        "map",
        "here",
        "segments",
        "clock",
        "selection",
        "base-status",
        "dynamic-status",
        "levels-status",
      ])
        $("#" + id).textContent = "";
      $("#listen-title").textContent = file(j) + " · " + j.spec.title;
      $("#listen-note").textContent = describe(j);
      $("#alignment").value = "global";
      $("#align-summary").textContent = $("#alignment").selectedOptions[0].text;
      $("#manual").hidden = true;
      $("#controls").disabled = $("#alignment").disabled = $("#measure-levels").disabled = true;
      $("#level").value = "raw";
      $("#measure-levels").hidden = false;
      kinds.forEach((k) => ($("#gain-" + k).value = 0));
      $("#scrub").value = 0;
      player = new ListeningTransport(signal, event);
      human?.load(j);
      updateLevels();
      q.show(j);
      note("正在校验并加载双轨…");
      if (explicit) history.replaceState(history.state, "", (blind ? "#independent/" : "#listen/") + run.id + "/" + j.id);
      try {
        const blobs = await Promise.all([
          post("dry/audio", { job: j.id, kind: "dry", sha: j.result.dry_sha }, { signal }),
          post(
            "listening/preview",
            { run: run.id, job: j.id, dry_sha: j.result.dry_sha, output_sha: j.result.output_sha },
            { signal }
          ),
        ]);
        signal.throwIfAborted();
        await player.load(blobs);
        signal.throwIfAborted();
        const pos = q.positions[j.id];
        player.rate = Number($("#speed").value);
        view.reset(player.durations);
        ready = true;
        human?.syncButtons();
        acoustic.begin(j);
        showKeys();
        note("");
        $("#controls").disabled =
          $("#alignment").disabled =
          $("#level").disabled =
          $("#measure-levels").disabled =
            false;
        if (play && (intent !== visibility || document.hidden)) {
          play = false;
          note("切换期间页面进入后台，已取消连续播放。");
        }
        const track = pos ? kinds.indexOf(pos.track) : 1;
        restoring = initial;
        await player.move(track, play ? 0 : pos?.ms || 0, play);
        if (signal.aborted) return;
        restoring = false;
        updateMap();
        analyze("base");
      } catch (e) {
        if (signal.aborted) return;
        invalidate(e.message);
      }
    }

    function next(direction, auto = false) {
      const target = q.neighbor(job, direction);
      if (target) select(target, auto);
    }
    function jump(track, t, play = player.playing) {
      if (!ready) return;
      restoring = false;
      note("");
      t = clamp(t, player.durations[track]);
      if (review) {
        const span = range(track);
        if (!span) {
          player.stop();
          note("目标轨没有可复听片段，请返回自由复听。");
          return;
        }
        t = Math.min(span[1], Math.max(span[0], t));
        if (play && t >= span[1]) {
          if (loop) t = span[0];
          else play = false;
        }
      }
      const r = range(track);
      if (singleMark && (!r || t < r[0] || t >= r[1])) singleMark = false;
      if (loop && (!r || t < r[0] || t >= r[1])) loop = false;
      player.loop = loop ? r : null;
      player.once = (review || singleMark) && !loop ? r : null;
      player.move(track, t, play);
      syncLoop();
    }
    function changeTrack(i) {
      if (i === player.track) return;
      const seg = mapping(),
        from = player.track,
        position = player.ms;
      const wasLooping = loop;
      const { ms, kind } = target(seg, from, position, linked(seg));
      jump(i, ms, kind !== "end" && player.playing);
      const message = {
        mapped: "",
        estimate: review && mode() === "dynamic" ? "本次在映射缺口近似对齐。" : "本次按全局偏移近似对齐。",
        before: "按偏移计算的位置早于起点，本次按原始时间试听（未对齐）。",
        raw: "本次未对齐，按原始时间试听。",
        end: "目标轨已结束，已停在片尾。",
      }[kind];
      if (message || (wasLooping && !loop)) note(message + (wasLooping && !loop ? "已退出区间循环。" : ""));
    }
    function edge(start) {
      singleMark = false;
      leaveReview(false);
      const track = player.track;
      selection = handSelection ??= Timeline.span(track, 0, player.durations[track]);
      selection[start ? "start" : "end"] = {
        track,
        ms: clamp(Math.round(player.ms), player.durations[track]),
      };
      loop = false;
      syncLoop();
    }
    function action(k) {
      if (k === "prev" || k === "next") {
        next(k === "next" ? 1 : -1);
        return;
      }
      if (k === "queue") {
        drawer.showModal();
        q.show(job);
        return;
      }
      if (k === "close") {
        drawer.close();
        return;
      }
      if (k === "reload") {
        location.reload();
        return;
      }
      if (k === "retry") {
        select(job);
        return;
      }
      if (k === "reset") {
        q.filterReview = "";
        if ($("#h-filter")) $("#h-filter").value = "";
        q.filters = { ...defaults, group: q.filters.group };
        q.sync();
        q.show(job);
        save();
        return;
      }
      if (!ready) return;
      if (k === "free") return leaveReview(true);
      if (k === "repeat") k = "loop";
      if (k === "clip-dry" || k === "clip-output") {
        downloadClip(k === "clip-dry" ? 0 : 1);
        return;
      }
      restoring = false;
      if (k === "save") {
        save();
        return;
      }
      if (k === "play") {
        if (player.playing) {
          player.stop();
          save();
        } else {
          const atEnd = player.ms >= player.durations[player.track] - 1;
          const restart = (review || singleMark) && range(player.track) && player.ms >= range(player.track)[1] - 1;
          jump(player.track, restart ? range(player.track)[0] : atEnd ? 0 : player.ms, true);
        }
      }
      if (k === "switch") changeTrack(1 - player.track);
      if (kinds.includes(k)) changeTrack(kinds.indexOf(k));
      const move = { minus: -100, plus: 100, back: -2000, forward: 2000 };
      if (move[k]) jump(player.track, player.ms + move[k]);
      if (k === "start" || k === "end") edge(k === "start");
      if (k === "clear") {
        leaveReview(false);
        singleMark = false;
        handSelection = selection = null;
        syncLoop();
      }
      if (k === "loop" && range(player.track)) {
        singleMark = false;
        loop = !loop;
        if (loop) jump(player.track, range(player.track)[0], true);
        else syncLoop();
      }
      if (["in", "out", "fit"].includes(k))
        view.zoom(k === "in" ? 0.5 : k === "out" ? 2 : Infinity, player.ms);
      if (k.startsWith("shift")) {
        delta = Timeline.adjust(delta, Number(k.slice(5)));
        updateMap();
      }
      if (k === "raw") {
        $("#level").value = "raw";
        updateLevels();
      }
      if (["base", "dynamic", "levels"].includes(k) && !info[k + "Pending"]) analyze(k);
    }
    root.onclick = (e) => {
      const b = e.target.closest("button");
      if (!b || b.disabled) return;
      const { l, job: id, up, down } = b.dataset;
      if (id) {
        drawer.close();
        if (id !== job.id) select(jobs.find((j) => j.id === id));
      } else if (up || down) {
        q.swap(up || down, up ? -1 : 1);
        q.show(job);
        save();
      } else if (l) action(l);
    };
    $("#filters").oninput = (e) => {
      q.filters[e.target.id.slice(2)] = e.target.value;
      q.show(job);
      save();
    };
    $("#speed").value = "1.0";
    $("#speed").onchange = (e) => {
      player.rate = Number(e.target.value);
      player.media[player.track].playbackRate = player.rate;
      player.boundary();
    };
    $("#alignment").onchange = () => {
      if (mode() === "dynamic" && !info.dynamicPending) analyze("dynamic");
      updateMap();
    };
    $("#level").onchange = updateLevels;
    $("#trim").oninput = updateLevels;
    let scrubbing = false;
    $("#scrub").oninput = () => (scrubbing = true);
    $("#scrub").onchange = (e) => {
      scrubbing = false;
      leaveReview(false);
      jump(player.track, Number(e.target.value));
    };
    $("#scrub").onblur = () => (scrubbing = false);
    // Scope the bindings to this visit, not to the currently focused player button.
    const keyToggle = $("#key-toggle"),
      keyState = $("#key-state"),
      keyHelp = $("#key-help");
    const events = { signal: life.signal };
    let shortcuts = true,
      composing = false;
    function keysActive(markOnly = false) {
      if (!ready || !shortcuts || composing || document.querySelector("dialog[open]")) return false;
      const el = document.activeElement;
      if (!el || el === document.body) return true;
      if (markOnly && root.contains(el) && el.matches("aside summary")) return true;
      return (
        root.contains(el) && !el.isContentEditable && !el.closest("input, textarea, select, a[href], summary")
      );
    }
    function showKeys() {
      const active = keysActive();
      const label = !shortcuts ? "快捷键已关闭" : active ? "快捷键已启用" : "快捷键已暂停";
      if (keyState.textContent === label && keyToggle.hasAttribute("aria-pressed")) return;
      keyToggle.setAttribute("aria-pressed", shortcuts);
      keyState.textContent = label;
      keyHelp.textContent = !shortcuts ? "点此或点波形启用" : active ? "Esc 恢复普通导航" :
        human && keysActive(true) ? "仍可按 M 标记" : "可用时自动恢复";
    }
    function setKeys(on) {
      shortcuts = on;
      showKeys();
    }
    keyToggle.onclick = () => setKeys(!shortcuts);
    canvas.addEventListener(
      "pointerdown",
      (e) => {
        if (ready && e.button === 0) setKeys(true);
      },
      events
    );
    document.addEventListener("focusin", showKeys, events);
    document.addEventListener(
      "focusout",
      () => {
        composing = false;
        queueMicrotask(showKeys);
      },
      events
    );
    document.addEventListener(
      "compositionstart",
      () => {
        composing = true;
        showKeys();
      },
      events
    );
    document.addEventListener(
      "compositionend",
      () => {
        composing = false;
        showKeys();
      },
      events
    );
    drawer.addEventListener("close", showKeys, events);
    document.addEventListener(
      "keydown",
      (e) => {
        if (
          e.defaultPrevented ||
          e.isComposing ||
          e.keyCode === 229 ||
          e.altKey ||
          e.ctrlKey ||
          e.metaKey ||
          (e.shiftKey && e.key === "Tab") ||
          !keysActive(e.key.toLowerCase() === "m")
        )
          return;
        if (e.key === "Escape") {
          setKeys(false);
          canvas.blur();
          return;
        }
        if (human && e.key.toLowerCase() === "m") {
          e.preventDefault();
          if (!e.repeat) human.mark(e.shiftKey);
          return;
        }
        const k = {
          " ": "play",
          tab: "switch",
          arrowleft: e.shiftKey ? "minus" : "back",
          arrowright: e.shiftKey ? "plus" : "forward",
          i: "start",
          o: "end",
          l: "loop",
          n: "next",
          p: "prev",
        }[e.key.toLowerCase()];
        if (k) {
          e.preventDefault();
          if (!e.repeat || e.key.startsWith("Arrow")) action(k);
        }
      },
      events
    );
    const tick = setInterval(() => {
      if (ready && player.playing) save();
    }, 3000);
    const leave = () => {
      ++visibility;
      if (ready && player.playing) {
        player.stop();
        note("页面已转到后台，播放已暂停。");
      }
      save();
    };
    document.addEventListener(
      "visibilitychange",
      () => {
        if (document.hidden) leave();
      },
      { signal: life.signal }
    );
    window.addEventListener(
      "pagehide",
      () => {
        if (!document.hidden) leave();
        flush(true);
      },
      { signal: life.signal }
    );
    listeningCleanup = () => {
      human?.detach();
      if (ready) capture();
      flush(true);
      ready = false;
      life.abort();
      load?.abort();
      clearInterval(tick);
      cancelAnimationFrame(frame);
      drawer.close();
      root.remove();
      listeningCleanup = null;
    };
    listeningCleanup.guard = async () => {
      if (!human || await human.finish()) return true;
      if (root.isConnected) {
        history.replaceState(history.state, "", "#"+(blind?"independent":"listen")+"/"+run.id+"/"+job.id);
        human.panel.scrollIntoView({block:"nearest"});
      }
      return false;
    };
    frame = requestAnimationFrame(paint);
    const resumed = blind && history.state?.human?.run===run.id &&
      human?.resumed.has(human.author+"/"+history.state.human.job) && history.state.human.job;
    const id = explicit || resumed || (!blind && state.payload.current);
    const initial =
      jobs.find((j) => j.id === id) ||
      (!explicit && q.sorted().find((x) => q.match(x))) ||
      (!explicit && jobs[0]);
    if (!initial) {
      listeningCleanup();
      main.innerHTML = `<p>当前实验没有此可用双轨任务，请刷新报告。</p><a href="#dry/${run.id}">返回干声报告</a>`;
      return;
    }
    await select(initial, false, true);
    if (!blind && state.reviewIndex && acoustic.review) {
      acoustic.restoreIndex(life.signal).catch(() => {
        if (!life.signal.aborted) acoustic.el("count").textContent = "队列缓存读取不完整，可逐首查看";
      });
    }
  }
  return { open };
})();

async function listeningPage(id, job, current, independent) {
  const mode = independent ? "independent" : typeof HumanPanel === "function" ? HumanPanel.mode() : "debug";
  if (independent && typeof HumanPanel !== "function") throw Error("请重启新版服务");
  if (independent) HumanPanel.remember("mode",mode);
  main.innerHTML = "<p>正在读取干声报告…</p>";
  const run = await api(mode === "independent" ? "listening/neutral" : "dry/detail", { id });
  const state = await api("listening/state", { op: "read", run: id });
  if (current === generation) return ListeningUI.open(run, job, state, mode);
}
