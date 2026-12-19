"use strict";

// The existing waveform keeps its native time coordinates. Curve comparisons
// only use measured anchors, never the transport's fallback estimates.
class AcousticPanel {
  static empty = [];
  static controls = `
    <div class="row acoustic-toggle">
      <button id="a-pitch" aria-pressed="false">音高 F0</button>
      <button id="a-level" aria-pressed="false">短时电平</button>
      <small id="a-note"></small>
    </div>`;
  static charts = `
    <div id="a-curves" hidden>
      <div id="a-plots"></div>
      <div id="a-read"></div>
      <small id="a-map"></small>
    </div>`;
  static get tasks() { return ReviewList.markup + `
    <details class="panel side-section" id="a-tasks">
      <summary>声学分析 <small id="a-summary"></small></summary>
      <button id="a-action" disabled>分析本首</button>
      <p id="a-state" role="status">等待双轨加载</p>
      <small id="a-basic"></small>
      <details id="a-more"><summary>批量与后台预分析</summary>
        <p>在复听队列勾选歌曲，或预分析当前筛选中的其他歌曲。只在本机运行。</p>
        <div class="row"><button id="a-batch" disabled>分析已选</button>
        <button id="a-auto">预分析筛选结果</button></div>
        <p id="a-count"></p><button hidden id="a-stop">取消其他任务</button>
      </details>
    </details>`; }

  constructor(root, view, run, queue, post, invalidate) {
    this.invalidate = invalidate;
    this.root = root;
    this.view = view;
    this.run = run;
    this.queue = queue;
    this.includeEvents = true;
    this.post = (body, options) => {
      if (this.includeEvents && ["lookup","start"].includes(body.op)) body = {...body, events:true};
      if (this.config && (body.events || body.op === "index")) body = {...body, config:this.config};
      return post("listening/acoustic", body, options);
    };
    this.el = (key) => root.querySelector("#a-" + key);
    this.flags = {};
    for (const key of ["pitch", "level"]) {
      try { this.flags[key] = localStorage.getItem("listening." + key) === "1"; } catch {}
      this.el(key).onclick = () => {
        this.flags[key] = !this.flags[key];
        if (!this.freeFlags) try { localStorage.setItem("listening." + key, this.flags[key] ? "1" : "0"); } catch {}
        this.layout();
      };
    }
    const plots = this.el("plots");
    plots.onpointermove = e => {
      const r = plots.getBoundingClientRect();
      this.pointer = (e.clientX - r.left) / r.width;
    };
    plots.onpointerleave = () => this.pointer = null;
    this.layout();
    this.bindTasks();
    this.review = new ReviewList(this);
  }

  follow(rows) {
    if (rows) {
      this.freeFlags ??= {...this.flags};
      this.flags = {
        pitch: rows.some(r => r.origin || ["intonation","pitch","tail_burst","rebound","extra_voicing"].includes(r.kind)),
        level: rows.some(r => !["pitch","intonation"].includes(r.kind))
      };
    } else if (this.freeFlags) {
      this.flags = this.freeFlags;
      this.freeFlags = null;
    }
    this.layout();
  }

  layout() {
    this.last = null;
    this.keys = Object.keys(this.flags).filter(key => this.flags[key]);
    for (const key of Object.keys(this.flags))
      this.el(key).setAttribute("aria-pressed", Boolean(this.flags[key]));
    this.el("curves").hidden = !this.keys.length;
    this.el("plots").innerHTML = this.keys.map(key => `
      <div class="a-plot"><svg role="img" aria-label="${key === "pitch" ? "音高 Hz" : "短时电平 dBFS"}"
        viewBox="0 0 1000 100" preserveAspectRatio="none">
        <path class="a-gaps"/><path class="a-selection"/>
        <path class="a-dry"/><path class="a-output"/><path class="a-position"/></svg>
        <small>${key === "pitch" ? "F0 · Hz" : "RMS · dBFS"}</small></div>`).join("");
  }

  draw(active, ms, segments, linked) {
    if (!this.keys.length || !this.data) return;
    const { left, span } = this.view;
    segments = segments || AcousticPanel.empty;
    const x = t => ((t - left) * 1000 / span).toFixed(2);
    const axis = active; // Both curves share the active waveform's native viewport.
    const names = ["干声", "成品"];
    const now = this.pointer == null ? ms : left + this.pointer * span;
    const aligned = Timeline.project(segments, axis, now);
    const tracks = [this.data.dry, this.data.output];
    const rect = (a,b) => `M${x(a)},0H${x(b)}V100H${x(a)}Z`;
    const range = linked.ranges[active];
    const next = [left, span, active, segments, range?.[0], range?.[1], this.data];
    const refresh = !this.last || next.some((v,i) => this.last[i] !== v);
    this.last = next;
    const axisIndex = 1 - axis;
    const read = [Timeline.time(now)];
    this.keys.forEach((key, index) => {
      const svg = this.el("plots").children[index].querySelector("svg");
      const [gaps, selection, dry, output, cursor] = svg.children;
      if (refresh) {
        let gap = "", end = 0;
        for (const s of segments) {
          gap += rect(end, s[0][axisIndex]);
          end = s.at(-1)[axisIndex];
        }
        gap += rect(end, this.view.total);
        gaps.setAttribute("d", gap);
        selection.setAttribute("d", range ? rect(...range) : "");
        tracks.forEach((frames, i) => {
          let path = "";
          if (frames) {
            // Draw each continuous segment separately, including sub-pixel gaps.
            const spans = i === axis ? [[[0,0],[frames.duration,frames.duration]]] : segments;
            for (const s of spans) {
              let pen = false;
              const begin = Math.max(0, Math.ceil(s[0][1-i] / frames.step));
              const stop = Math.min(frames[key].length, Math.ceil(s.at(-1)[1-i] / frames.step));
              for (let j = begin; j < stop; j++) {
                const value = frames[key][j];
                if (value == null) { pen = false; continue; }
                const t = i === axis ? j * frames.step : Timeline.project([s], i, j * frames.step);
                if (t == null || t < left - 100 || t > left + span + 100) continue;
                const f = key === "pitch" ? Math.log2(value / 65) / Math.log2(1100 / 65) : (value + 80) / 80;
                path += (pen ? "L" : "M") + x(t) + "," + (96 - 92 * Timeline.clamp(f, 1)).toFixed(2);
                pen = true;
              }
            }
          }
          (i ? output : dry).setAttribute("d", path);
        });
      }
      cursor.setAttribute("d", "M" + x(now) + ",0V100");
    });
    for (const i of [0,1]) {
      const t = i === axis ? now : aligned, frames = tracks[i];
      const values = this.keys.map(key => {
        if (t == null || !frames || t >= frames.duration) return "—";
        const frame = Math.floor(t / frames.step);
        if (i !== axis && !segments.some(s => now >= s[0][axisIndex] && now <= s.at(-1)[axisIndex] &&
            frame * frames.step >= s[0][1-i] && frame * frames.step < s.at(-1)[1-i])) return "—";
        const v = frames[key][frame];
        if (v == null) return key === "pitch" ? "—" : "静音";
        return key === "pitch" ? v.toFixed(1) + " Hz" : v.toFixed(1) + " dBFS";
      });
      read.push(names[i] + " " + values.join(" / "));
    }
    const line = read.join("　");
    if (this.el("read").textContent !== line) this.el("read").textContent = line;
    const legend = names[axis] + "时间轴 · 绿色干声，蓝色成品。阴影区缺少可信对应，仅显示" + names[axis] + "。";
    if (this.el("map").textContent !== legend) this.el("map").textContent = legend;
  }

  identity(j) {
    const { dry_sha, output_sha } = j.result;
    return { run: this.run.id, job: j.id, dry_sha, output_sha };
  }

  bindTasks() {
    this.el("action").onclick = () => {
      const task = this.task;
      if (!task) return;
      if (task.busy) {
        this.cancel(task);
        this.status("已取消 · 保留已完成的结果", "重新分析");
      } else {
        this.begin(task.job, true);
      }
    };
    this.root.addEventListener("change", e => {
      const key = e.target.dataset.acoustic;
      if (!key) return;
      const checked = this.queue.checked;
      if (e.target.checked) checked.add(key);
      else checked.delete(key);
      this.updateBatch();
    });
    this.el("stop").onclick = () => this.stopBatch();
    this.el("batch").onclick = () => this.batch("batch");
    this.el("auto").onclick = () => this.batch("background");
    this.updateBatch();
  }

  updateBatch() {
    const n = this.queue.checked.size;
    this.el("batch").disabled = !n || !!this.group;
    this.el("batch").textContent = "分析已选 (" + n + ")";
    this.el("auto").disabled = !!this.group;
    this.el("stop").hidden = !this.group;
  }

  cancel(task) {
    if (!task) return;
    task.cancelled = true;
    clearTimeout(task.timer);
    if (task.token) this.release(task);
    task.busy = false;
  }

  release(task) {
    const token = task.token;
    task.token = null;
    this.post({ ...task.row, op: "cancel", token }, { keepalive: true }).catch(() => {});
  }

  stopBatch() {
    if (this.group) {
      this.cancel(this.group);
      this.group = null;
      this.el("count").textContent = "已取消，完成的曲线仍可复用";
      this.updateBatch();
    }
  }

  static reportUpdated = "报告已更新，请刷新";
  static parts = {dry:"干声曲线", output:"成品曲线", events:"事件"};

  // Both HTTP 400 and per-part failures can describe a stale pair. A stale
  // subscription, analysis configuration or metrics revision says nothing
  // about the two audio blobs.
  static pairFailure(messages) {
    return messages.find(m => [
      "音频已变更", "报告版本已过期，请刷新", "当前实验没有此可用任务，请刷新报告", "当前实验没有此可用任务，请刷新",
      "暂无可试听产物", "不是普通文件或超过 64 MiB", "文件过大", "路径超出授权根目录",
      "复听音频格式不符", "复听音频解码失败", "音频为空、过长或样本异常", "复听文件超过 64 MiB"
    ].includes(m));
  }

  matchesCurrent(task, current) {
    return !task.cancelled && current && current === this.task &&
      Object.keys(current.row).every(k => current.row[k] === task.row[k]);
  }

  // Replace the foreground generation so its outstanding requests cannot
  // republish a superseded report. Keep the transport and curve preferences.
  replaceTask(current) {
    this.cancel(current);
    return this.task = {job:current.job, row:current.row};
  }

  rejectStale(task, error, current) {
    if (task.cancelled) return false;
    const messages = error.parts ? Object.values(error.parts) : error.status === 400 ? [error.message] : [];
    const active = this.matchesCurrent(task, current);
    const reason = AcousticPanel.pairFailure(messages);
    if (reason) {
      if (active) this.invalidate(reason);
      return true;
    }
    if (!messages.includes(AcousticPanel.reportUpdated)) return false;
    if (active) {
      this.replaceTask(current);
      this.review.update(null);
      this.describeConfig?.(null);
      this.el("basic").textContent = "";
      this.status("报告已更新，请刷新 · 旧疑点已过期", "重新分析");
    }
    if (active || this.task?.job.id !== task.job.id) {
      task.job.reviewState = "未知";
      this.queue.refresh();
    }
    return true;
  }

  async refreshBatch(group, current, config) {
    if (group.cancelled || config !== this.config) return;
    const full = this.matchesCurrent(group, current);
    const range = full ? {} : {start:0, end:1};
    const item = await this.post({...group.row, op:"lookup", ...range});
    if (group.cancelled || config !== this.config) return;
    if (full && this.matchesCurrent(group, current)) {
      const missing = this.publish(this.replaceTask(current), item);
      if (missing) this.status("分析结果不完整 · 请重新分析", "重新分析");
      else this.status("双轨曲线已缓存", "已完成");
    } else if (group.job.id !== this.task?.job.id && item.review && !item.review.preliminary) {
      this.queue.evidence(group.job, item.review);
    }
  }

  async batch(priority) {
    const list = this.queue.sorted().filter(j => priority === "batch" ?
      this.queue.checked.has(j.id) : this.queue.match(j) && j.id !== this.task?.job.id);
    if (this.group || !list.length) {
      this.el("count").textContent = "没有可分析的歌曲";
      return;
    }
    const group = this.group = {};
    this.updateBatch();
    let done = 0;
    const failures = [];
    for (const j of list) {
      if (group.cancelled) return;
      group.job = j;
      group.row = this.identity(j);
      const config = this.config;
      const current = this.task;
      this.el("count").textContent = `已处理 ${done} / ${list.length} · ${j.spec.source} · ${j.spec.title}`;
      try {
        await this.execute(group, priority);
        await this.refreshBatch(group, current, config);
      } catch (error) {
        if (config === this.config) this.rejectStale(group, error, current);
        failures.push(j.spec.source + " · " + error.message);
      }
      if (group.cancelled) return;
      group.token = null;
      done++;
    }
    this.group = null;
    this.updateBatch();
    this.el("count").textContent = `已处理 ${done} 首 · 失败 ${failures.length} 首 ` + failures.slice(0,3).join("，");
  }

  async execute(task, priority, report) {
    const res = await this.post({ ...task.row, priority, op: "start" });
    task.token = res.token;
    if (task.cancelled) return this.release(task);
    try {
      while (!task.cancelled) {
        const status = await this.post({ ...task.row, token: task.token, op: "status" });
        if (task.cancelled) return;
        if (status.state === "done") return;
        const parts = status.errors || {};
        const errors = Object.values(parts);
        if (status.state === "failed" || AcousticPanel.pairFailure(errors) || errors.includes(AcousticPanel.reportUpdated)) {
          const message = Object.entries(parts).map(([key, reason]) =>
            (AcousticPanel.parts[key] || key) + " · " + reason).join("，");
          throw Object.assign(Error(message || "分析失败"), {parts});
        }
        if (status.state === "cancelled") throw Error("已取消");
        report?.((status.state === "queued" ? "排队中" : "正在分析") +
          " · " + status.finished.length + " / " + status.total + " 项完成");
        await new Promise(resolve => setTimeout(resolve, 350));
      }
    } catch (e) {
      if (task.token) this.release(task);
      throw e;
    }
  }

  status(text, action) {
    this.el("state").textContent = text;
    this.el("summary").textContent = action === "已完成" ? "已完成" :
      action && action !== "取消" ? action : "分析中";
    this.el("state").dataset.ready = action === "已完成" ? "yes" : "no";
    this.el("note").textContent = action === "已完成" ? "干声 · 成品" : text;
    this.el("action").textContent = action || "取消";
    this.el("action").disabled = action === "已完成";
  }

  reset() {
    this.cancel(this.task);
    this.task = null;
    this.pointer = null;
    this.data = null;
    this.review.reset();
    this.describeConfig?.(null);
    this.layout();
    for (const k of ["basic", "read", "map", "note"]) this.el(k).textContent = "";
    this.el("summary").textContent = "";
    this.el("state").dataset.ready = "no";
    this.el("state").textContent = "等待双轨加载";
    this.el("action").disabled = true;
    this.el("action").textContent = "分析本首";
  }

  begin(job, manual = false) {
    this.cancel(this.task);
    const task = this.task = { job, row: this.identity(job), busy: true };
    this.status("等待分析");
    task.timer = setTimeout(() => this.load(task), manual ? 0 : 500);
  }

  curvesOnly() {
    this.includeEvents = false;
    this.root.querySelector("#review").hidden = true;
  }

  configure(schema, signal) {
    const names = {balanced:"均衡", conservative:"保守", sensitive:"敏感"};
    const panel = this.el("params"), preset = this.el("preset");
    this.config = {version:schema.version, preset:"balanced", overrides:{}};
    panel.hidden = false;
    const fields = Object.entries(schema.fields);
    for (const [key, [name, unit, min, max, step]] of fields) {
      const label = document.createElement("label");
      const input = document.createElement("input");
      Object.assign(input, {id:"a-param-"+key, type:"number", min, max, step, required:true});
      label.append(name + (unit ? " (" + unit + ")" : ""), input);
      this.el("fields").append(label);
    }
    const note = text => this.el("warning").textContent = text;
    const fill = () => {
      for (const [k] of fields) this.el("param-"+k).value = schema.presets[preset.value][k];
    };
    fill();
    let revision = 0;
    panel.oninput = () => { revision++; note("尚未应用"); };
    preset.onchange = this.el("defaults").onclick = () => { revision++; fill(); note("尚未应用"); };
    this.describeConfig = c => {
      if (!c) {
        this.el("active").textContent = "等待检测";
        this.el("values").textContent = "";
        return;
      }
      const custom = fields.some(([k]) => c.values[k] !== schema.presets[c.preset][k]);
      this.el("active").textContent = names[c.preset] + (custom ? " · 自定义" : "");
      this.el("values").textContent = "当前结果 · " + c.version + " · " +
        fields.map(([k,[name, unit]]) => name + " " + c.values[k] + unit).join("，");
    };
    this.el("apply").onclick = async () => {
      const attempt = ++revision;
      const overrides = {};
      for (const [k,[label, unit, min, max, step]] of fields) {
        const input = this.el("param-"+k);
        if (!input.checkValidity()) {
          note(label + " 请填 " + min + "–" + max + unit + "，步长 " + step);
          input.focus();
          return;
        }
        if (input.valueAsNumber !== schema.presets[preset.value][k]) overrides[k] = input.valueAsNumber;
      }
      const config = {version:schema.version, preset:preset.value, overrides};
      note("");
      if (JSON.stringify(config) === JSON.stringify(this.config)) return;
      // Validate against the running server before retiring the last good analysis.
      try {
        await this.post({op:"validate", config}, {signal});
      } catch (error) {
        if (!signal.aborted && attempt === revision) note(error.message + "，未更改检测参数");
        return;
      }
      if (signal.aborted || attempt !== revision) return;
      this.stopBatch();
      this.config = config;
      // Keep the transport's frozen range, but retire evidence from the old preset.
      this.review.update(null);
      this.describeConfig(null);
      if (this.task) this.begin(this.task.job, true);
      for (const j of this.queue.jobs) delete j.reviewState;
      this.queue.refresh();
      this.restoreIndex(signal).catch(() => {
        if (!signal.aborted && config === this.config) note("队列缓存读取不完整，可逐首查看");
      });
    };
  }

  async restoreIndex(signal) {
    const jobs = this.queue.jobs, config = this.config;
    for (let i = 0; i < jobs.length && !signal.aborted; i += 10) {
      const group = jobs.slice(i,i+10);
      const rows = group.map(j => this.identity(j));
      const result = await this.post({op:"index", run:this.run.id, items:rows}, {signal});
      if (signal.aborted || config !== this.config) return;
      for (const j of group) {
        if (!j.reviewState && result.items[j.id]) this.queue.evidence(j, result.items[j.id], false);
      }
      this.queue.refresh();
    }
  }

  async lookup(task) {
    let result;
    try {
      result = await this.post({ ...task.row, op: "lookup" });
    } catch (error) {
      // Older running servers serve the current scripts but reject the events field.
      if (!task.cancelled && this.includeEvents && error.status === 400 && error.message === "分析操作无效") {
        this.curvesOnly();
        return this.lookup(task);
      }
      throw error;
    }
    if (task.cancelled) return false;
    return this.publish(task, result);
  }

  publish(task, result) {
    this.data = result.tracks;
    if (result.review && this.includeEvents) {
      this.review.update(result.review);
      this.describeConfig?.(result.review.preliminary ? null : result.review.config);
      if (!result.review.preliminary) this.queue.evidence(task.job, result.review);
      else if (task.job.reviewState) {
        task.job.reviewState = "未知";
        this.queue.refresh();
      }
    }
    const clicks = result.basic.clicks;
    const note = { missing: "无位置记录", possibly_truncated: "可能截断",
      truncated: "已截断", unavailable: "素材不足，无法判断", complete: "位置记录完整" }[clicks.coverage];
    this.el("basic").textContent = clicks.coverage === "missing" ? "历史报告缺少点击位置记录" :
      "报告中点击候选 · " + clicks.events.length + " 个位置 · " + note;
    if (!this.includeEvents) this.el("basic").textContent += " · 请使用新版服务查看疑点";
    task.invalidated ??= new Set();
    for (const key of result.invalidated || []) task.invalidated.add(key);
    for (const key of task.invalidated) {
      this.el("basic").textContent += " · " + (AcousticPanel.parts[key] || key) + "缓存失效" +
        (result.missing.includes(key) ? "" : "，已恢复");
    }
    task.missing = result.missing;
    return !!result.missing.length;
  }

  async load(task) {
    let started = false;
    try {
      this.status("检查本机缓存");
      const missing = await this.lookup(task);
      if (task.cancelled) return;
      if (missing) {
        started = true;
        await this.execute(task, "current", text => this.status(text));
        if (task.cancelled) return;
        started = false;
        if (await this.lookup(task))
          throw Error(task.missing.map(k => AcousticPanel.parts[k] || k).join("、") + "不可用");
      }
      if (!task.cancelled) this.status(missing ? "双轨曲线已完成" : "双轨曲线已缓存", "已完成");
    } catch (e) {
      if (!task.cancelled && !this.rejectStale(task, e, task)) {
        if (started) {
          try { await this.lookup(task); }
          catch (failure) {
            if (this.rejectStale(task, failure, task)) return;
            e = failure;
          }
        }
        if (!task.cancelled) {
          const limit = e.message.includes("超出缓存限制");
          const available = Object.keys(this.data || {}).map(k => AcousticPanel.parts[k] || k);
          const note = available.length ? " · 已保留" + available.join("、") : "";
          this.status("分析失败 · " + e.message + note + (limit ? " · 同一素材不建议直接重试" : ""),
            limit ? "超出限制" : "重试");
          if (limit) this.el("action").disabled = true;
          if (this.review.data?.preliminary)
            this.review.get("coverage").textContent = "仅显示报告已有位置，补算未完成 · " + e.message;
        }
      }
    } finally {
      task.busy = false;
      task.token = null;
    }
  }
}

// Display confidence and listening priority independently. The full set remains
// available when a filter hides reference-only observations.
class ReviewList {
  static labels = {
    rough:"沙哑声", hiss:"嘶声", buzz:"电音样滋滋声", crackle:"连续毛刺",
    click:"咔哒 / 瞬态", clip:"疑似削波", extra_voicing:"停顿发声",
    breath:"异常气声", tail_burst:"尾音突发", rebound:"能量反弹", level:"电平突变",
    pitch:"音高突变", metallic:"金属感", intonation:"局部音准偏差", backing:"伴奏或混响干扰"
  };
  static uncertain(p) {
    return p?.stable === false || ["octave_conflict","unstable_clean_pitch","insufficient_clean_pitch"].includes(p?.reason);
  }

  static describe(r, pitch) {
    const origin = {added:"疑似新增", stronger:"疑似加重", shared:"干声已有，程度相近",
      reduced:"疑似减轻", unknown:"来源待核实"};
    const e = r.evidence;
    if (r.kind === "intonation" && r.level === 0 && Number.isFinite(e?.deviation) && e.deviation &&
        !ReviewList.uncertain(e) && !ReviewList.uncertain(pitch))
      return e.deviation < 0 ? "音高持续偏低" : "音高持续偏高";
    return [r.high && "高音后", r.kind === "rough" && e?.weak_transition ?
      "沙哑证据不足 · 弱过渡" : ReviewList.labels[r.kind] || r.kind, origin[r.origin]].filter(Boolean).join(" · ");
  }

  static reason(code) {
    return ({octave_conflict:"八度冲突", unstable_clean_pitch:"无干扰音高不稳定",
      insufficient_clean_pitch:"无干扰有声帧不足", timing_uncertain:"配对时间不确定",
      translated_train:"脉冲簇整体平移", equal_cost:"多组配对代价相同", partial_support:"仅部分脉冲有支持",
      reduced:"同类声音减轻", weak_transition:"弱过渡", bass:"低频能量",
      nonperiodic:"非周期帧能量", reverb:"强混响"})[code] || code;
  }

  static metric(label, value, unit="") {
    return Number.isFinite(value) ? label+" "+value+unit : "";
  }

  static pitchInfo(e, coverage) {
    const uncertain = ReviewList.uncertain(e) || ReviewList.uncertain(coverage);
    const m = ReviewList.metric;
    return [uncertain ? "移调无法确认" : m("移调基准",e.shift," 半音") || "音准无法判断",
      ReviewList.reason(e.reason || coverage?.reason),
      m(uncertain ? "候选偏差" : "局部偏差",e.deviation," 半音"),
      m("拟合",e.fit_ms," ms"), m(coverage ? "有效对照" : "有声对照",e.valid_ms," ms"),
      m("局部无干扰",e.clean_ms," ms"),
      m("原报告"+(e.window?.length === 2 && e.window.every(Number.isFinite) ?
        " "+e.window.join("–")+" 秒窗口" : "")+"音准均方根误差",e.rmse_st," 半音"),
      Math.abs(e.deviation)>=9 && "接近八度，请核对基频跟踪"].filter(Boolean).join(" · ");
  }

  static evidence(r, pitch) {
    const e = r.evidence || {}, m = ReviewList.metric;
    const flag = (label,v) => typeof v === "boolean" ? label+(v ? " 是" : " 否") : "";
    const ratio = (label,v) => Number.isFinite(v) ? label+" "+(v*100).toFixed(1)+"%" : "";
    const pulse = r.kind === "crackle";
    const strength = (label,v) => pulse ? m(label,v," 倍") : ratio(label,v);
    const grade = v => ({high:"高",medium:"中",low:"低"})[v] || v;
    const details = [
      r.confidence && "检出置信度 "+grade(r.confidence), ReviewList.reason(r.confidence_reason),
      r.origin_confidence && "来源把握 "+grade(r.origin_confidence),
      r.kind !== "intonation" && ReviewList.reason(e.reason),
      e.dry_cluster ? "干声也有短段重复，未达到持续门" : flag("干声同类支持",e.same_kind),
      m("干声峰列相对位移",e.train_shift_samples," 样点（16 kHz）"), m("同频带能量变化",e.band_change_db," dB"), m("支持",e.support_ms," ms")
    ];
    if (r.kind === "intonation") details.push(ReviewList.pitchInfo(e,pitch));
    if (r.kind === "backing") details.push(e.branch && "触发 "+ReviewList.reason(e.branch),
      ratio("非周期帧能量占比",e.nonperiodic_ratio), m("停顿反差",e.pause_db," dB"),
      m("低频能量占比",e.bass_pct,"%"), flag("强混响",e.reverb), "可能影响音准判断");
    if (["rough","hiss","buzz","crackle"].includes(r.kind)) {
      const measured = Number.isFinite(e.current_strength);
      details.push(pulse ? "尖峰与局部均方根之比" : r.kind === "buzz" ? "窄带峰能量占比" : "非谐波残余能量占比",
        m("峰频",e.frequency," Hz"), strength(measured ? "成品" : "成品检出值",measured ? e.current_strength : e.strength),
        strength("干声",e.dry_strength),
        pulse ? m("强度差",e.contrast," 倍") :
          Number.isFinite(e.contrast) && "邻域校正差 "+(100*e.contrast).toFixed(1)+" 个百分点",
        m("周期性",e.period),m("调制",e.modulation));
    }
    if (pulse) details.push(m("脉冲",e.pulses),m("已匹配",e.matched_pulses),m("可能匹配",e.possible_pulses),
      m("最小残差",e.residual_min_samples," 样本"),m("最大残差",e.residual_max_samples," 样本"),
      e.pulse_ambiguity && "配对歧义 "+ReviewList.reason(e.pulse_ambiguity));
    if (r.kind === "rough") details.push(ratio("中频单峰占比",e.line_share),flag("短段簇",e.cluster), m("簇间隔",e.cluster_gap_ms," ms"),
      m("音高变化",e.pitch_change_st," 半音"),m("电平跨度",e.swing_db," dB"),
      Number.isFinite(e.voiced) && Number.isFinite(e.frames) && "有效音高 "+e.voiced+"/"+e.frames+" 帧",
      m("两侧对照 HNR 下降",e.hnr_drop_db," dB"),m("CPPS 下降",e.cpps_drop_db," dB"),
      m("局部 CPPS",e.cpps_db," dB"),m("HNR",e.hnr_db," dB"),
      e.frames && e.cpps_db == null && "局部清晰度证据不足",
      m("干声 CPPS",e.dry_cpps_db," dB"),m("干声 HNR",e.dry_hnr_db," dB"),
      m("原报告邻近窗口中频 HNR",e.report_mid_hnr," dB"));
    details.push(r.kind === "clip" && "解码后连续采样接近满幅，需试听确认",
      r.kind === "click" && m("瞬态峰值相对邻域",e.peak_ratio_db," dB"),
      r.kind === "pitch" && m("音高跳变",e.jump_st," 半音"),
      r.kind === "metallic" && m("局部金属感指标",e.harshness),
      r.kind === "level" && m("短时电平变化",e.change_db," dB"),
      m("高频变化",e.hf_gain_db," dB"),m("能量回升",e.rise_db," dB"),
      m("成品周期性",e.periodicity),m("干声周期性",e.source_periodicity),
      ...(e.secondary_lines||[]).map(s=>["次峰 "+s.hz+" Hz",s.start+"–"+s.end+" ms",
        ratio("成品",s.strength),ratio("干声",s.dry_strength),flag("同频支持",s.same_kind)].filter(Boolean).join(" ")),
      m("倍频歧义",e.octave_masked_ms," ms"), m("谱线",e.line_hz," Hz"),m("成品峰高于噪底",e.output_line_db," dB"),
      m("干声峰高于噪底",e.source_line_db," dB"));
    return details.filter(Boolean).join(" · ");
  }

  static entry(r, pitch, suppressed=false) {
    const p = document.createElement("p"), title = document.createElement("b"), line = document.createElement("small");
    const span = (a,b) => Number.isFinite(a) ? Timeline.time(a)+(Number.isFinite(b) ? "–"+Timeline.time(b) : "") : "—";
    title.textContent = [ReviewList.describe(r,pitch), !suppressed && ReviewList.tiers[r.level]].filter(Boolean).join(" · ");
    line.textContent = ["成品 "+span(r.start,r.end), Number.isFinite(r.dry?.[0]) ?
      "干声 "+span(...r.dry)+"（全局分析）" : "暂无可信对照", r.source].filter(Boolean).join(" · ");
    p.append(title,line,ReviewList.evidence(r,pitch));
    return p;
  }

  static tiers = ["优先复听", "建议复听", "参考信息"];
  static markup = `
    <details class="panel side-section" id="review">
      <summary>疑点复听 <small id="r-count"></small></summary>
      <details id="a-params" hidden>
        <summary>检测参数 · <span id="a-active">等待检测</span></summary>
        <div class="row">
          <select id="a-preset" aria-label="检测预设"><option value="conservative">保守</option>
          <option value="balanced" selected>均衡</option><option value="sensitive">敏感</option></select>
          <button id="a-defaults">恢复本档</button><button id="a-apply">应用</button>
        </div>
        <small>本页生效，应用会取消进行中的批量任务。仅调整疑点提示，评分不变。</small>
        <div id="a-fields"></div>
        <div id="a-warning" role="status"></div><small id="a-values"></small>
      </details>
      <div class="row">
        <select id="r-level" aria-label="复听级别"><option value="">优先及建议</option>
        <option value="0">仅优先</option><option value="1">仅建议</option>
        <option value="2">仅参考</option><option value="all">全部级别</option></select>
        <select id="r-kind" aria-label="疑点类型"><option value="">全部类型</option></select>
      </div>
      <div class="bar"><label>前后各 <select id="r-pad"><option>1</option><option selected>2</option><option>3</option></select> 秒</label>
        <button id="r-reference">展开参考</button></div>
      <div id="r-list"></div>
      <div id="r-detail" hidden></div>
      <div id="r-coverage"></div>
    </details>`;
  constructor(panel) {
    this.panel = panel;
    this.get = k => panel.root.querySelector("#r-" + k);
    this.get("reference").onclick = () => {
      const level = this.get("level");
      level.value = ["2","all"].includes(level.value) ? "" : "all";
      this.render();
    };
    for (const k of ["kind","level","pad"]) this.get(k).onchange = () => this.render();
    this.reset();
  }

  reset() {
    this.data = null;
    this.leave();
    this.get("kind").replaceChildren(new Option("全部类型",""));
    this.render();
  }

  update(result) {
    // Retire the old evidence without leaving the transport's frozen range.
    this.get("detail").hidden = true;
    this.get("detail").replaceChildren();
    this.data = result;
    const menu = this.get("kind"), prior = menu.value;
    menu.replaceChildren(new Option("全部类型",""));
    if (!result) return this.render();
    if (result.events.some(r => r.high)) menu.add(new Option("异常发声 · 高音后","high"));
    for (const [k,v] of Object.entries(ReviewList.labels)) {
      if (result.events.some(r => r.kind === k)) menu.add(new Option(v,k));
    }
    if ([...menu.options].some(o=>o.value === prior)) menu.value = prior;
    this.render();
  }

  static dualCoverage(c) {
    const notes = [ReviewList.metric("可信对齐",c.mapped_ms," ms")].filter(Boolean);
    if (Number.isFinite(c.dual_ms)) {
      notes.push("双轨有效交集 " + c.dual_ms + " ms");
      if (c.dual_ms < c.mapped_ms) notes.push("映射内未评 " + (c.mapped_ms-c.dual_ms) + " ms");
      if (c.dual_ms === 0 || c.dual === "unavailable") notes.push("双轨事件未评");
    }
    if (c.dual === "partial") notes.push("双轨仅部分可评");
    else if (!["complete","deferred"].includes(c.dual)) notes.push("双轨证据不完整");
    const reasons = {no_mapping:"无可信映射", no_intersection:"无可靠交集", missing_offset:"缺少偏移",
      offset_conflict:"对齐偏移不一致", no_evidence:"证据不足", coverage_gap:"存在缺口",
      insufficient_support:"连续交集过短"};
    if (c.dual_reason) notes.push(reasons[c.dual_reason] || c.dual_reason);
    if (c.dual_deferred) notes.push("待核实 " + c.dual_deferred + " 处");
    else if (c.dual === "deferred") notes.push("部分起音待核实");
    if (c.dual_rejected?.length) notes.push("拒判 " + c.dual_rejected.length + " 处");
    return notes.join(" · ");
  }

  // Both inputs are ordered, non-overlapping half-open output intervals.
  static subtract(ranges, covered) {
    const gaps = [];
    let i = 0;
    for (let [a,b] of ranges) {
      while (i < covered.length && covered[i][0] < b) {
        const [u,v] = covered[i];
        if (u > a) gaps.push([a,u]);
        a = Math.max(a,v);
        if (v > b) break;
        i++;
      }
      if (a < b) gaps.push([a,b]);
    }
    return gaps;
  }

  static coverageDetails(target, c, duration) {
    const details = document.createElement("details");
    const summary = document.createElement("summary");
    summary.textContent = "查看成品区间与各类可评范围";
    details.append(summary);
    const range = ([a,b]) => Timeline.time(a) + "–" + Timeline.time(b);
    const line = text => {
      const row = document.createElement("div");
      row.textContent = text;
      details.append(row);
    };
    const show = (label, ranges) => {
      if (ranges?.length) line(label + " " + ranges.map(range).join("、"));
    };
    const mapped = c.mapped_ranges;
    show("可信映射", mapped);
    if (mapped && duration) show("无映射", ReviewList.subtract([[0,duration]], mapped));
    show("交集区间", c.dual_ranges);
    if (mapped && c.dual_ranges) show("映射内未评", ReviewList.subtract(mapped, c.dual_ranges));
    for (const [kind, spans] of Object.entries(c.dual_support || {})) {
      const label = ReviewList.labels[kind] || kind;
      if (!spans.length) line(label + " 未评");
      else {
        show(label + " 可评", spans);
        if (mapped) show(label + " 映射内未评", ReviewList.subtract(mapped, spans));
      }
    }
    const reasons = {context:"上下文不足",projection:"双轨投影不一致",shared_attack:"共享起音"};
    for (const [label, items] of [["待核实区间",c.deferred_ranges],["拒判区间",c.dual_rejected]]) {
      for (const [kind,a,b,reason] of items || []) {
        const why = reasons[reason] ? reasons[reason] + " (" + reason + ")" : reason;
        line(label + " · " + (ReviewList.labels[kind] || kind) + " " + range([a,b]) + (why ? " · " + why : ""));
      }
    }
    if (details.childElementCount > 1) target.append(details);
  }

  render() {
    const list = this.get("list"), level = this.get("level").value;
    list.replaceChildren();
    const high = this.get("kind").value === "high";
    const rows = (this.data?.events || []).filter(r => !high || r.high);
    const references = rows.filter(r => r.level === 2 &&
      (high || !this.get("kind").value || r.kind === this.get("kind").value)).length;
    const all = level === "all" || level === "2";
    this.get("reference").textContent = (all ? "折叠参考" : "展开参考") + " · " + references;
    this.get("reference").disabled = !references && !all;
    const pad = +this.get("pad").value * 1000;
    const duration = this.data?.duration ?? this.panel.view.durations[1];
    const groups = Timeline.groupEvents(rows, duration, pad, all,
      high ? "" : this.get("kind").value, level === "all" ? "" : level);
    // Canvas paints in array order. Keep chronological order in the list.
    this.visible = groups.flatMap(g=>g.rows).sort((a,b)=>b.level-a.level);
    const count = this.visible.length;
    this.get("count").textContent = this.data ? groups.length + " 段 · " + count + " 处" : "";
    const c = this.data?.coverage || {};
    const pitch = c?.intonation;
    const note = !this.data ? "等待本机分析" : this.data.preliminary ? "仅显示报告已有位置，等待补算" :
      ["单击播放一次，听完暂停", ReviewList.dualCoverage(c),
       pitch && ReviewList.pitchInfo(pitch),
       c.dry_interference?.length && "干声干扰排除（成品时间）" +
         c.dry_interference.map(d=>d.start+"–"+d.end+" ms "+(d.branch||"疑似干扰")+
           "（干声 "+d.dry.join("–")+" ms，低频 "+d.bass_pct+"%，非周期帧 "+Math.round(100*d.nonperiodic_ratio)+"%）").join("、"),
       c.phase_warning?.length && c.phase_warning.map(t=>t === "dry" ? "干声" : "成品").join("、")+
         "合并声道时可能发生相位抵消，检测结果需核实",
       Object.values(c).includes("unavailable") ? "部分指标无法判断" : ""].filter(Boolean).join(" · ");
    const coverage = this.get("coverage");
    const caption = document.createElement("small");
    caption.textContent = note;
    coverage.replaceChildren(caption);
    if (this.data && !this.data.preliminary) ReviewList.coverageDetails(coverage, c, this.panel.view.durations[1]);
    const suppressed = this.data?.suppressed;
    if (suppressed?.length) {
      const details = document.createElement("details"), summary = document.createElement("summary");
      details.id = "r-suppressed";
      summary.textContent = "被抑制候选 · "+suppressed.length+" 处（不参与复听）";
      details.append(summary);
      for (const r of suppressed) details.append(ReviewList.entry(r,pitch,true));
      coverage.append(details);
    }
    if (!groups.length && this.data && !this.data.preliminary)
      list.textContent = references && !all ? "当前筛选无疑点，可展开参考信息。" :
        c.dual_ms === 0 || c.dual === "unavailable" ? "双轨事件未评，其他可评项无匹配疑点。" :
        "可判定范围内没有匹配的疑点。";
    const add = (parent, g, single) => {
      const b = document.createElement("button");
      b.className = "review-item";
      b.dataset.tier = g.level;
      const kinds = [...new Set(g.rows.map(r=>ReviewList.describe(r,pitch)))];
      b.innerHTML = "<b></b><span></span><small></small>";
      b.firstChild.textContent = ReviewList.tiers[g.level];
      b.children[1].textContent = kinds.join("、");
      b.lastChild.textContent = (single ? Timeline.time(g.rows[0].start) : Timeline.time(g.a)+" – "+Timeline.time(g.b)) +
        (g.rows.length>1 ? " · "+g.rows.length+" 处" : "");
      b.onclick = () => {
        this.select(g);
        for (const btn of list.querySelectorAll("button")) btn.setAttribute("aria-pressed",btn===b);
      };
      parent.append(b);
    };
    for (const g of groups) {
      add(list,g,false);
      if (g.rows.length > 1) {
        const details = document.createElement("details");
        details.innerHTML = "<summary>查看 "+g.rows.length+" 个原始疑点</summary>";
        for (const r of g.rows) add(details,Timeline.groupEvents([r],duration,pad,true,"")[0],true);
        list.append(details);
      }
    }
  }

  select(g) {
    const detail = this.get("detail");
    detail.hidden = false;
    detail.replaceChildren();
    const head = document.createElement("strong");
    head.textContent = "复听 " + Timeline.time(g.a) + " – " + Timeline.time(g.b);
    detail.append(head);
    const back = document.createElement("button");
    back.className = "review-back";
    back.textContent = "返回疑点片段";
    back.hidden = true;
    back.onclick = () => {
      this.play(g);
      back.hidden = true;
    };
    detail.append(back);
    for (const r of g.rows) {
      const p = ReviewList.entry(r,this.data?.coverage?.intonation);
      if (r.high && [r.high.start,r.high.end,r.high.output_start,r.high.output_end].every(Number.isFinite)) {
        const h = r.high, btn = document.createElement("button");
        btn.className = "review-high";
        btn.textContent = "听前置高音 · " + (h.track === "dry" ? "干声" : "成品") +
          " " + Timeline.time(h.start) + " – " + Timeline.time(h.end) + (ReviewList.metric(" · 中位",h.median_hz," Hz") || ReviewList.metric(" · 峰值",h.peak_hz," Hz"));
        btn.onclick = () => {
          this.play({a:h.output_start, b:h.output_end, context:h});
          back.hidden = false;
        };
        p.append(btn);
      }
      if (this.assess) {
        const button = document.createElement("button");
        button.textContent = "复核此处";
        button.className = "h-assess";
        button.onclick = () => this.assess(r, this.data);
        p.append(button);
      }
      detail.append(p);
    }
    this.panel.follow(g.rows);
    this.play(g);
  }

  leave() {
    this.get("detail").hidden = true;
    this.get("detail").replaceChildren();
    for (const b of this.get("list").querySelectorAll("[aria-pressed]")) b.removeAttribute("aria-pressed");
    this.panel.follow(null);
  }
}
