"use strict";

// A session owns exactly one pair, listener and round. Pending writes keep that
// identity even when navigation invalidates the DOM.
class HumanPanel {
  static reload = performance.getEntriesByType("navigation")[0]?.type === "reload";
  static dimensions = "自然度 音色表现 清晰度 韵律 音高 动态 稳定性 综合听感".split(" ");
  static remember(k, v) {
    try {
      localStorage.setItem("human." + k, v);
    } catch {}
  }
  static pref(k, fallback) {
    try {
      return localStorage.getItem("human." + k) || fallback;
    } catch {
      return fallback;
    }
  }
  static mode() {
    const v = this.pref("mode", "debug");
    return ["debug", "independent", "review"].includes(v) ? v : "debug";
  }
  static choices(items, value = "", empty = "未填") {
    return [["", empty], ...items.map((v) => (Array.isArray(v) ? v : [v, v]))]
      .map(
        ([k, label]) =>
          `<option value="${esc(k)}" ${String(k) === String(value) ? "selected" : ""}>${esc(label)}</option>`
      )
      .join("");
  }
  constructor(bridge) {
    Object.assign(this, bridge);
    this.panel = this.root.querySelector("#human");
    this.panel.hidden = false;
    if (this.mode === "review") this.root.querySelector("#review")?.after(this.panel);
    this.author = HumanPanel.pref("author", "本机评价人");
    this.expanded = new Map();
    this.resumed = new Map();
    const resume = history.state?.human;
    if (
      this.mode === "independent" &&
      HumanPanel.reload &&
      resume?.run === this.run.id &&
      resume.author === this.author &&
      resume.id
    )
      this.resumed.set(this.author + "/" + resume.job, resume.id);

    HumanPanel.reload = false;
    this.back = Number(HumanPanel.pref("back", 2));
    this.after = Number(HumanPanel.pref("after", 1));
    this.el = (id) => this.panel.querySelector("#h-" + id);
    const label = document.createElement("label");
    label.innerHTML =
      '本人的评价<select id="h-filter">' +
      HumanPanel.choices(
        [
          ["yes", "有记录"],
          ["no", "无记录"],
        ],
        "",
        "全部"
      ) +
      "</select>";
    label.oninput = (e) => {
      e.stopPropagation();
      this.q.filterReview = e.target.value;
      this.q.refresh();
    };
    this.root.querySelector("#filters").append(label);
    this.panel.addEventListener("click", (e) => {
      const b = e.target.closest("button");
      if (b && this.session?.result) this.click(b).catch((err) => this.status(err.message));
    });
    this.panel.addEventListener("input", (e) => this.input(e.target));
    this.panel.addEventListener("change", (e) =>
      this.change(e.target).catch((err) => this.status(err.message))
    );
    window.addEventListener("pagehide", () => this.finish(), { signal: this.signal });
    window.addEventListener(
      "beforeunload",
      (e) => {
        if (this.session?.dirty || this.session?.saving) {
          this.finish();
          e.preventDefault();
          e.returnValue = true;
        }
      },
      { signal: this.signal }
    );
  }
  status(t) {
    const s = this.el("status");
    if (s) {
      s.textContent = t;
      s.classList.toggle("saved", t.startsWith("已保存") || t.startsWith("可跳过"));
    }
  }
  detach() {
    this.releaseMark();
    this.finish();
    this.session = null;
    for (const section of this.panel.querySelectorAll(".h-section"))
      this.expanded.set(section.id, section.open);
    this.panel.dataset.ready = "no";
    this.panel.textContent = "正在读取评价…";
  }
  async load(job, id = null, op = "read") {
    this.detach();
    const { dry_sha, output_sha } = job.result;
    const key = { run: this.run.id, job: job.id, dry_sha, output_sha, author: this.author, mode: this.mode };
    const s = (this.session = { job, key });
    if (this.mode === "independent" && !id && op === "read") {
      id = this.resumed.get(this.author + "/" + job.id) || null;
      if (!id) op = "enter";
    }
    this.q.progress = {};
    try {
      if (this.mode !== "independent")
        await this.post("listening/review", { ...key, op: "expose", source: "diagnostics" });
      const result = await this.post("listening/review", { ...key, op: op === "resume" ? "read" : op, id });
      if (this.session !== s) return;
      if (result.choose) {
        this.panel.innerHTML = `<h2>独立评价</h2><p>此署名已存在评价。继续会显示此前填写的判断。</p>
          <label>评价人<input id="h-identity" maxlength="48" value="${esc(this.author)}"></label>
          <div class="row"><button id="h-start" class="primary">开始空白轮次</button>
          <button id="h-resume">继续本人记录</button></div><small id="h-status"></small>`;
        const choose = async (fresh) => {
          const name = this.el("identity").value.trim();
          if (!name) return this.status("请填写评价人");
          if (!fresh && name === key.author)
            await this.post("listening/review", { ...key, op: "expose", source: "history" });
          if (this.session !== s) return;
          this.author = name;
          HumanPanel.remember("author", name);
          this.load(job, null, fresh ? "new" : name === key.author ? "resume" : "read");
        };
        this.el("start").onclick = () => choose(true).catch((e) => this.status(e.message));
        this.el("resume").onclick = () => choose(false).catch((e) => this.status(e.message));
        return;
      }
      s.result = result;
      s.data = structuredClone(result.data);
      this.render();
    } catch (e) {
      if (this.session !== s) return;
      this.panel.textContent = "评价暂不可用 · " + e.message + " ";
      const b = document.createElement("button");
      b.textContent = "重试";
      b.onclick = () => this.load(job, id);
      this.panel.append(b);
    }
  }
  dirty() {
    const s = this.session;
    s.dirty = true;
    s.settings = this.settings();
    clearTimeout(s.timer);
    this.status("待保存");
    s.timer = setTimeout(() => this.finish(), 300);
    this.coverage();
  }
  async finish() {
    const s = this.session;
    if (this.panel.inert) return false;
    if (!s?.result) return true;
    clearTimeout(s.timer);
    if (s.saving) return s.saving;
    if (!s.dirty) return true;
    s.saving = (async () => {
      while (s.dirty) {
        s.dirty = false;
        const req = {
          ...s.key,
          id: s.result.id,
          revision: s.result.revision,
          op: "save",
          data: s.data,
          settings: s.settings,
          origin: s.origin,
        };
        try {
          s.result = await this.post("listening/review", req, {
            keepalive: JSON.stringify(req).length < 15000,
          });
          delete s.origin;
          if (s === this.session && !s.dirty) this.refresh();
        } catch (e) {
          s.dirty = true;
          if (this.session === s) {
            this.status("未保存 · " + e.message);
            this.el("rescue").hidden = !e.message.includes("冲突");
          } else notify("上一条评价未保存 · " + e.message);
          return false;
        }
      }
      return true;
    })();
    try {
      return await s.saving;
    } finally {
      s.saving = null;
    }
  }
  coverage() {
    const d = Object.values(this.session.data.dims || {});
    this.el("coverage").textContent =
      "有效 " +
      d.filter(Number.isInteger).length +
      "/8 · 未填 " +
      (8 - d.length) +
      " · 无法判断 " +
      d.filter((v) => v === "无法判断").length +
      " · 不适用 " +
      d.filter((v) => v === "不适用").length;
  }
  refresh() {
    const { result: r } = this.session,
      opts = HumanPanel.choices;
    const blind = this.mode === "independent";
    if (blind && r.id) {
      this.resumed.set(this.author + "/" + this.session.job.id, r.id);
      history.replaceState({ human: { ...this.session.key, id: r.id } }, "", location.href);
    }
    this.q.progress = r.progress;
    this.el("rescue").hidden = true;
    const hidden = blind && !this.session.revealed;
    this.el("reveal-history").hidden = !(hidden && r.rounds.length > 1);
    this.q.refresh();
    this.status(r.revision ? "已保存 · v" + r.revision : "可跳过 · 尚无评价");
    this.el("round").innerHTML = opts(
      r.rounds.flatMap((v, i) =>
        hidden && v.id !== r.id ? [] : [[v.id, "第 " + (r.rounds.length - i) + " 轮"]]
      ),
      r.id,
      "未开始"
    );
    this.el("round").options[0].disabled = true;
    this.el("who").textContent = this.author + " · " + this.el("round").selectedOptions[0].text;
    this.el("history").innerHTML = opts(
      r.history.map((v) => [
        v.revision,
        "v" +
          v.revision +
          " · " +
          new Date(v.created * 1000).toLocaleString() +
          (v.restored != null ? " · 恢复 v" + v.restored : ""),
      ]),
      r.revision,
      "版本"
    );
    for (const id of ["undo", "restore", "json", "csv"]) this.el(id).disabled = !r.revision;
    this.coverage();
  }
  render() {
    const { data: d, result: r } = this.session;
    const opts = HumanPanel.choices,
      stars = [1, 2, 3, 4, 5].map((n) => [n, n + " 星"]);
    const source = { report: "报告", diagnostics: "诊断", reveal: "主动揭示", history: "历史" };
    const exposure = r.exposures
      .map((e) => source[e.source] + " " + new Date(e.created * 1000).toLocaleString())
      .join(" · ");
    const blind = this.mode === "independent";
    const isOpen = id => (this.el(id)?.open ?? this.expanded.get("h-" + id)) ? "open" : "";
    this.panel.innerHTML = `
      <div class="bar"><h2>人工评价</h2><select id="h-mode" aria-label="工作模式">
        ${[
          ["debug", "日常调试"],
          ["independent", "独立评价"],
          ["review", "异常复核"],
        ]
          .map(([k, v]) => `<option value="${k}" ${this.mode === k ? "selected" : ""}>${v}</option>`)
          .join("")}
      </select></div>
      <small id="h-status" role="status"></small>
      <button hidden id="h-rescue">草稿另存新轮</button>
      <details id="h-assessment" class="h-section" ${isOpen("assessment")}>
      <summary>整条评价 <small id="h-who"></small></summary>
      <div class="h-grid">
        <label>评价人<input id="h-author" maxlength="48" value="${esc(this.author)}"></label>
        <label>当前轮次<select id="h-round"></select></label>
      </div>
      <div class="row"><button id="h-new">新一轮</button><button id="h-undo">撤销</button><button id="h-save">保存</button></div>
      <button hidden id="h-reveal-history">揭示其他轮次并记录曝光</button>
      <details class="h-facts"><summary>${blind ? "提示已隐藏 · " : ""}${
      exposure ? "本机曾展示提示" : "历史曝光未知"
    }</summary>
        ${
          esc(exposure) || "此前接触情况未知。"
        }<p>仅记录本机首次展示时间。切换到调试或复核会揭示提示，独立轮次分开保存。</p></details>
      <div class="h-grid">
        <label>整条结论<select id="h-verdict">${opts(
          ["正常", "有异常", "无法判断"],
          d.verdict
        )}</select></label>
        <label>综合评分<select id="h-stars">${opts(stars, d.stars)}</select></label>
      </div>
      <textarea id="h-note" rows="2" maxlength="4000" aria-label="整条备注" placeholder="整条备注，所有评价均可留空">${esc(
        d.note
      )}</textarea>
      <details><summary>八维评价</summary><div class="h-grid">
      ${HumanPanel.dimensions
        .map(
          (k) =>
            `<label>${k}<select data-dim="${k}">${opts(
              [...stars, "无法判断", "不适用"],
              d.dims?.[k]
            )}</select></label>`
        )
        .join("")}
      </div><small id="h-coverage"></small></details>
      </details>
      <div class="row h-heading"><button id="h-point">记单点</button><button id="h-mark" class="primary">标记 M</button><button id="h-loop">标记并循环 ⇧M</button></div>
      <details><summary>优先手选区 · 回溯与循环设置</summary>
        <div class="h-grid"><label>回溯秒数<input id="h-back" type="number" min="0.1" max="30" step="0.1" value="${
          this.back
        }"></label>
        <label>循环后文秒数<input id="h-after" type="number" min="0" max="30" step="0.1" value="${
          this.after
        }"></label></div>
      </details>
      <details id="h-list" class="h-section" ${isOpen("list")}>
        <summary>局部标注 <small id="h-count"></small></summary>
        <div id="h-marks"></div>
      </details>
      <details id="h-records"><summary>修订记录与导出</summary>
        <div class="row"><select id="h-history" aria-label="历史版本"></select><button id="h-restore">恢复</button></div>
        <div class="row"><button id="h-json">本轮 JSON</button><button id="h-csv">本轮 CSV</button></div>
      </details>`;
    this.marks();
    this.refresh();
    this.syncButtons();
    this.panel.dataset.ready = "yes";
  }
  input(t) {
    const s = this.session;
    if (!s?.result) return;
    const d = s.data,
      key = t.id.slice(2);
    if (["note", "verdict", "stars"].includes(key)) {
      if (t.value) d[key] = key === "stars" ? Number(t.value) : t.value;
      else delete d[key];
    } else if (t.dataset.dim) {
      d.dims ??= {};
      if (t.value) d.dims[t.dataset.dim] = Number(t.value) || t.value;
      else delete d.dims[t.dataset.dim];
    } else if (t.dataset.field) {
      const m = this.byId(t.closest("[data-mark]").dataset.mark);
      const f = t.dataset.field;
      if (f === "tags") m.tags = [...t.closest(".h-tags").querySelectorAll(":checked")].map((x) => x.value);
      else if (f === "start" || f === "end") {
        const v = Number(t.value);
        if (t.type === "range" && m.end != null) m.end += v - m.start;
        if (
          !t.value ||
          !Number.isInteger(v) ||
          v < 0 ||
          v > this.duration(m.track) ||
          (f === "start" ? m.end != null && v >= m.end : v <= m.start)
        ) {
          t.setCustomValidity("请检查原生毫秒范围");
          return;
        }
        t.setCustomValidity("");
        if (m[f] !== v) this.releaseMark(m.id);
        m[f] = v;
        m.captured = this.settings();
      } else m[f] = t.value;
      if (["tags", "feedback", "start", "end"].includes(f))
        t.closest("[data-mark]").querySelector("summary").textContent = this.summary(m);
    } else return;
    this.dirty();
  }
  async change(t) {
    const s = this.session;
    if (!s?.result) return;
    if (t.dataset.field && ["start", "end"].includes(t.dataset.field)) {
      if (!t.reportValidity()) return;
      // A blur may be the mousedown of a tag click. Keep its DOM node alive.
      const row = t.closest("[data-mark]");
      const m = this.byId(row.dataset.mark);
      const slider = row.querySelector('input[type="range"]');
      slider.max = this.duration(m.track) - ((m.end ?? m.start) - m.start);
      slider.value = m.start;
      if (t === slider) {
        for (const field of row.querySelectorAll('input[type="number"][data-field]')) {
          field.value = m[field.dataset.field];
          field.setCustomValidity("");
        }
      }
      for (const option of this.el("marks").querySelectorAll('.h-target option[value="' + m.id + '"]'))
        option.textContent = Timeline.time(m.start) + " " + (m.note || "").slice(0, 12);
      return;
    }
    const key = t.id.slice(2);
    if (["back", "after"].includes(key)) {
      if (t.value && t.validity.valid) {
        this[key] = +t.value;
        HumanPanel.remember(key, t.value);
      }
      t.value = this[key];
      return;
    }
    if (!["author", "round", "mode"].includes(key)) return;
    const val = t.value.trim();
    if (!val || !(await this.finish()) || this.session !== s) {
      t.value = key === "round" ? s.result.id : this[key];
      return;
    }
    if (key === "mode") {
      if (this.mode === "independent")
        await this.post("listening/review", { ...s.key, op: "expose", source: "reveal" });
      if (this.session !== s) return;
      HumanPanel.remember("mode", val);
      history.replaceState(
        null,
        "",
        "#" + (val === "independent" ? "independent" : "listen") + "/" + this.run.id + "/" + s.job.id
      );
      return render();
    }
    if (key === "author") {
      this.author = val;
      HumanPanel.remember("author", val);
    }
    const revealed = s.revealed;
    await this.load(s.job, key === "round" ? val : null);
    if (key === "round" && revealed && this.session?.result && this.session.job === s.job) {
      this.session.revealed = true;
      this.refresh();
    }
  }
  syncButtons() {
    for (const key of ["mark", "loop", "point"]) {
      const b = this.el(key);
      if (b) b.disabled = !this.ready();
    }
  }
  duration(track) {
    const r = this.session.job.result;
    return Math.round(1000 * (track === "dry" ? r.seconds : r.length));
  }
  byId(id) {
    return this.session.data.marks?.find((m) => m.id === id);
  }
  add(m) {
    const s = this.session;
    if (s.data.marks?.length >= 300) return this.status("每轮最多 300 个标注，请新建轮次");
    m.captured = this.settings();
    m.id = crypto.randomUUID().replaceAll("-", "");
    (s.data.marks ??= []).push(m);
    this.el("list").open = true;
    this.marks(m.id);
    this.el("marks").scrollTop = 0;
    this.el("marks").querySelector("[data-mark] > summary").scrollIntoView({ block: "nearest" });
    this.dirty();
    return m.id;
  }
  mark(repeat = false, point = false) {
    if (!this.session?.result || this.panel.inert) return;
    try {
      const { selected, track, ms } = this.now();
      const [i, a, b] =
        !point && selected ? selected : [track, point ? ms : Math.max(0, ms - 1000 * this.back), ms];
      const name = i ? "output" : "dry",
        max = this.duration(name);
      const start = Math.min(max, Math.round(a)),
        end = Math.min(max, Math.round(b));
      const id = this.add({ track: name, start, end: point || end <= start ? null : end });
      if (repeat && id) {
        const stop = Math.min(max, end + this.after * 1000);
        this.play(i, Math.max(0, Math.min(start, stop - 100)), Math.min(max, Math.max(100, stop)), true, id);
      }
    } catch (e) {
      this.status(e.message);
    }
  }
  assess(r, data) {
    if (this.panel.inert) return;
    if (!this.session?.result || !data?.version) return this.status("请等待检测结果和评价就绪");
    this.add({
      track: "output",
      start: r.start,
      end: r.end > r.start ? Math.min(r.end, this.duration("output")) : null,
      detection: structuredClone({ event: r, version: data.version, config: data.config }),
    });
  }
  summary(m) {
    const time = Timeline.time;
    const span = time(m.start) + (m.end == null ? " 单点" : " – " + time(m.end));
    return [m.track === "dry" ? "干声" : "成品", span, m.feedback || (m.detection ? "复核" : ""),
      m.tags?.join(" ")].filter(Boolean).join(" · ");
  }
  syncMarkLoop(id) {
    const update = (key, active) => {
      if (!key) return;
      const button = this.el("marks")?.querySelector('[data-mark="' + key + '"] [data-op="loop"]');
      if (!button) return;
      button.setAttribute("aria-pressed", active);
      button.textContent = active ? "停止循环" : "循环";
    };
    if (this.loopId !== id) update(this.loopId, false);
    this.loopId = id;
    update(id, true);
  }
  marks(open) {
    const marks = this.session.data.marks || [],
      time = Timeline.time,
      opts = HumanPanel.choices;
    const select = (m, k, label, list) =>
      `<label>${label}<select data-field="${k}">${opts(list, m[k])}</select></label>`;
    this.el("count").textContent = marks.length + " 处";
    this.el("marks").innerHTML = marks
      .slice()
      .reverse()
      .map((m) => {
        const max = this.duration(m.track),
          original = m.detection?.event;
        const field = (k, label) =>
          `<label>${label} ms<input type="number" data-field="${k}" min="0" max="${max}" value="${m[k]}"></label>`;
        const merge = marks.filter((x) => x !== m && x.track === m.track && !x.detection && !m.detection);
        return `<details data-mark="${m.id}" ${open === m.id ? "open" : ""}>
        <summary>${esc(this.summary(m))}</summary>
        <div class="row"><button data-op="play">复听</button><button data-op="loop" aria-pressed="false">循环</button>
        <button data-op="remove">移除</button></div>
        ${
          original
            ? `<p>原检测 · ${esc(ReviewList.labels[original.kind] || original.kind)} · ${time(original.start)}${
                original.end == null ? "" : " – " + time(original.end)
              }</p>
          ${select(m, "feedback", "复核判断", ["确认异常", "听感正常", "类型错误", "位置不准", "无法判断"])}`
            : ""
        }
        <div class="h-grid">${field("start", m.end == null ? "位置" : "起点")}${
          m.end == null ? "" : field("end", "终点")
        }</div>
        <label>拖动位置<input type="range" data-field="start" min="0" max="${
          max - ((m.end ?? m.start) - m.start)
        }"
            value="${m.start}" aria-label="移动标注"></label>
        <div class="h-tags">${["沙哑", "电音", "咔哒", "吞字", "重复", "机械感", "气声", "音高", "断音", "其他"]
          .map(
            (t) =>
              `<label><input type="checkbox" data-field="tags" value="${t}" ${
                m.tags?.includes(t) ? "checked" : ""
              }>${t}</label>`
          )
          .join("")}</div>
        <div class="h-grid">${select(m, "severity", "严重度", ["轻微", "明显", "严重"])}
          ${select(m, "impact", "影响使用", ["是", "否", "无法判断"])}
          ${select(m, "shared", "干声同现", ["是", "否", "无法判断"])}</div>
        <textarea data-field="note" aria-label="局部备注" rows="2" maxlength="2000" placeholder="此处听感或修正说明">${esc(
          m.note
        )}</textarea>
        ${
          merge.length
            ? `<div class="row"><select class="h-target" aria-label="合并对象">${opts(
                merge.map((x) => [x.id, time(x.start) + " " + (x.note || "").slice(0, 12)]),
                "",
                "同轨手动标注"
              )}</select><button data-op="merge">合并</button></div>`
            : ""
        }
        <details><summary>导出此处证据</summary>
          <label>前后各几秒<input class="h-pad" type="number" min="0" max="30" step="0.1" value="2"></label>
          <div class="row"><label><input type="checkbox" class="h-dry">含对应干声</label>
          <label><input type="checkbox" class="h-only">仅数据</label></div>
          <button data-op="zip">下载证据 ZIP</button><small class="h-error"></small>
        </details>
      </details>`;
      })
      .join("");
    this.syncMarkLoop(this.loopId);
  }
  download(blob, name) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 30000);
  }
  exportRound(type) {
    const { result: r, key } = this.session;
    const { progress, rounds, ...snapshot } = r;
    const stem = "review-" + r.id + "-v" + r.revision;
    if (type === "json")
      return this.download(
        new Blob([JSON.stringify({ ...key, ...snapshot }, null, 2)], { type: "application/json" }),
        stem + ".json"
      );
    const d = r.data,
      dims = HumanPanel.dimensions;
    const rows = [
      [
        "实验",
        "任务",
        "评价人",
        "轮次",
        "版本",
        "模式",
        "结论",
        "综合评分",
        "备注",
        ...dims,
        "有效维度",
        "标注ID",
        "轨道",
        "起点ms",
        "终点ms",
        "标签",
        "严重度",
        "影响使用",
        "干声同现",
        "复核",
        "局部备注",
        "原始检测",
      ],
    ];
    for (const m of d.marks?.length ? d.marks : [{}])
      rows.push([
        key.run,
        key.job,
        key.author,
        r.id,
        r.revision,
        key.mode,
        d.verdict,
        d.stars,
        d.note,
        ...dims.map((k) => d.dims?.[k]),
        r.coverage.filled,
        m.id,
        m.track,
        m.start,
        m.end,
        m.tags?.join("|"),
        m.severity,
        m.impact,
        m.shared,
        m.feedback,
        m.note,
        JSON.stringify(m.detection),
      ]);
    const cell = (v) => {
      const t = String(v ?? "");
      return '"' + (/^\s*[=+@-]/.test(t) ? "'" : "") + t.replaceAll('"', '""') + '"';
    };
    this.download(
      new Blob(["\ufeff", rows.map((row) => row.map(cell).join(",")).join("\r\n")], {
        type: "text/csv;charset=utf-8",
      }),
      stem + ".csv"
    );
  }
  async click(b) {
    const s = this.session,
      k = b.id.slice(2);
    if (["point", "mark", "loop"].includes(k)) return this.mark(k === "loop", k === "point");
    const node = b.closest("[data-mark]"),
      op = b.dataset.op;
    const m = node && this.byId(node.dataset.mark);
    if (m && ["play", "loop"].includes(op)) {
      const end = m.end ?? Math.min(this.duration(m.track), m.start + 1000);
      return this.play(
        m.track === "dry" ? 0 : 1,
        m.end == null ? Math.max(0, m.start - 1000) : m.start,
        end,
        op === "loop", m.id
      );
    }
    if (m && ["merge", "remove"].includes(op)) {
      let remove = m;
      if (op === "merge") {
        remove = this.byId(node.querySelector(".h-target").value);
        if (!remove || m.track !== remove.track || m.detection || remove.detection)
          return this.status("请选择同轨手动标注");
        if ([m.note, remove.note].filter(Boolean).join("\n").length > 2000)
          return this.status("合并备注超过 2000 字，请先精简");
        this.releaseMark(m.id);
        const end = Math.max(m.end ?? m.start, remove.end ?? remove.start);
        m.captured = this.settings();
        m.start = Math.min(m.start, remove.start);
        m.end = end > m.start ? end : null;
        m.tags = [...new Set([...(m.tags || []), ...(remove.tags || [])])];
        const mergedNote = [m.note, remove.note].filter(Boolean).join("\n");
        m.note = mergedNote;
        for (const name of ["severity", "shared", "impact"]) if (!m[name]) m[name] = remove[name] || "";
        m.merged = [...(m.merged || []), remove.id, ...(remove.merged || [])];
      }
      this.releaseMark(remove.id);
      s.data.marks = s.data.marks.filter((x) => x !== remove);
      this.marks(m.id);
      this.dirty();
      return;
    }
    if (k === "rescue") {
      this.panel.inert = true;
      try {
        const previous = s.result;
        s.result = await this.post("listening/review", { ...s.key, op: "new" });
        if (previous.revision) s.origin = {id:previous.id, revision:previous.revision};
        s.dirty = true;
      } finally {
        this.panel.inert = false;
      }
      return this.finish();
    }
    const target = Number(this.el("history").value);
    if (!(await this.finish()) || s !== this.session) return;
    const r = s.result;
    if (k === "reveal-history") {
      await this.post("listening/review", { ...s.key, op: "expose", source: "history" });
      if (this.session !== s || !(await this.finish())) return;
      await this.load(s.job, r.id);
      if (this.session?.result && this.session.job === s.job) {
        this.session.revealed = true;
        this.refresh();
      }
      return;
    }
    if (k === "new") return this.load(s.job, null, "new");
    if (["json", "csv"].includes(k)) return this.exportRound(k);
    if (k === "save") return this.refresh();
    if (k === "undo" || k === "restore") {
      this.panel.inert = true;
      try {
        const restored = await this.post("listening/review", {
          ...s.key,
          id: r.id,
          op: "restore",
          revision: r.revision,
          target: k === "undo" ? r.revision - 1 : target,
          settings: this.settings(),
        });
        if (this.session !== s) return;
        this.releaseMark();
        s.data = structuredClone(restored.data);
        s.result = restored;
        this.render();
      } finally {
        this.panel.inert = false;
      }
    }
    if (op === "zip") {
      const input = node.querySelector(".h-pad"),
        out = node.querySelector(".h-error");
      if (!input.value || !input.reportValidity()) return;
      b.disabled = true;
      out.textContent = "正在核验原件…";
      try {
        const blob = await this.post("listening/evidence", {
          ...s.key,
          id: r.id,
          revision: r.revision,
          mark: m.id,
          context: Math.round(+input.value * 1000),
          audio: !node.querySelector(".h-only").checked,
          dry: node.querySelector(".h-dry").checked,
        });
        if (this.session === s) this.download(blob, "evidence-" + m.id + ".zip");
        out.textContent = "已生成";
      } catch (e) {
        out.textContent = e.message;
      } finally {
        b.disabled = false;
      }
    }
  }
}
