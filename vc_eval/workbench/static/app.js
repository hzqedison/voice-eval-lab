"use strict";
const $ = (s) => document.querySelector(s);
const main = $("main");
const esc = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])
  );
const states = {
  done: "已完成",
  failed: "失败",
  partial: "部分失败",
  running: "执行中",
  pending: "待执行",
  queued: "排队中",
  paused: "已暂停",
  cancelled: "已取消",
};
const roles = { output: "成品", dry: "干声", target: "音色参考" };
const schedules = { fast: "高性能", balanced: "均衡", eco: "节能", manual: "自定义" };
const active = (r) => ["queued", "running"].includes(r.state);
const retryable = (r) => ["failed", "partial"].includes(r.state);
const badge = (s, cls = "") => `<span class="badge ${cls}">${esc(s)}</span>`;
const state = (r) => badge(states[r.state], retryable(r) ? "warn" : r.state === "done" ? "" : "quiet");
const btn = (act, title, id = "", cls = "") =>
  `<button data-act="${act}" data-id="${esc(id)}" class="${cls}">${esc(title)}</button>`;
const opts = (entries, v) =>
  entries
    .map(
      ([key, title]) => `<option value="${esc(key)}" ${key === v ? "selected" : ""}>${esc(title)}</option>`
    )
    .join("");
const select = (key, title, dict, v) =>
  `<label>${title}<select id="${key}" data-key="${key}">${opts(Object.entries(dict), v)}</select></label>`;
const panel = (title, body, more = "") =>
  `<article class="panel"><div class="bar"><h2>${esc(title)}</h2>${more}</div>${body}</article>`;
const heading = (title, note, actions = "") =>
  `<div class="bar"><div><h1>${esc(title)}</h1><p>${esc(
    note
  )}</p></div><div class="row">${actions}</div></div>`;
const grid = (values) =>
  `<div class="grid">${Object.entries(values)
    .map(([name, v]) => `<div class="stat">${esc(name)}<b>${esc(v)}</b></div>`)
    .join("")}</div>`;
const table = (headers, rows) =>
  `<div class="scroll"><table><thead><tr>${headers
    .map((h) => `<th>${esc(h)}</th>`)
    .join("")}</tr></thead><tbody>${rows
    .map((cells) => `<tr>${cells.map((c) => `<td>${c}</td>`).join("")}</tr>`)
    .join("")}</tbody></table></div>`;
const empty = (msg) => `<div class="empty">${msg}</div>`;
let catalog = [],
  chosen = new Set(),
  draft,
  detail,
  timer,
  submittingDraft = false,
  generation = 0;
function notify(message = "") {
  const box = $("[role=alert]");
  box.textContent = message;
  box.hidden = !message;
}
async function api(op, body = {}) {
  const response = await fetch("/api/" + op, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Workbench": "1" },
    body: JSON.stringify(body),
  });
  const json = await response.json();
  if (!response.ok) throw Error(json.error || "请求失败");
  return json;
}
function controls(r) {
  return (
    (active(r) ? btn("pause", "暂停", r.id) + btn("first", "优先", r.id) : "") +
    (r.state === "paused" ? btn("resume", "继续", r.id) : "") +
    (active(r) || r.state === "paused" ? btn("cancel", "取消", r.id) : "") +
    (retryable(r) ? btn("retry", "重试未完成项", r.id) : "")
  );
}
function dashboard(page, runs, hasDry = false) {
  const queue = runs.filter((r) => active(r) || r.state === "paused");
  const reports = runs.filter((r) => r.finished > 0);
  const titles = { home: "评测工作台", runs: "全部实验", queue: "任务队列", reports: "评测报告" };
  const rows = {
    home: runs.slice(0, 8),
    runs,
    queue: queue.sort((a, b) => b.priority - a.priority || a.created - b.created),
    reports,
  }[page];
  const list = rows.map((r) => r.dry ? drySummary(r) : [
    `<a href="#detail/${r.id}"><b>${esc(r.name)}</b></a><p>${new Date(r.created * 1000).toLocaleString(
      "zh-CN"
    )}</p>`,
    state(r),
    `<progress value="${r.finished}" max="${r.total}"></progress> ${r.finished} / ${r.total}`,
    r.failed ? badge(r.failed + " 项", "warn") : "—",
    `<div class="row">${controls(r)}${btn("copy", "复制", r.id)}<a href="#detail/${
      r.id
    }">查看详情 →</a></div>`,
  ]);
  main.innerHTML =
    heading(
      titles[page],
      "MVC2 · 本机离线评测",
      (hasDry ? '<a href="#dry" class="button primary">从干声开始评测</a>' :
        '<span class="muted">请重启新版服务以启用干声评测</span>') + btn("new", "导入成品比较")
    ) +
    (page === "home"
      ? grid({
          已入库音频: catalog.length,
          实验总数: runs.length,
          执行或排队: runs.filter(active).length,
          可查看报告: reports.length,
        })
      : "") +
    panel(
      page === "home" ? "最近实验" : titles[page] + " · " + rows.length,
      rows.length
        ? table(["实验名称", "状态", "候选进度", "失败或部分失败", "操作"], list)
        : empty(
            page === "queue"
              ? "当前没有排队或暂停的实验"
              : page === "reports"
              ? "首条候选完成后可查看报告"
              : "选择干声开始新评测，或导入两版成品 WAV 进行比较。"
          ),
      page === "home" ? '<a href="#runs">查看全部 →</a>' : ""
    );
}
function library(root) {
  main.innerHTML =
    heading("素材库", "输入根目录 · " + root, btn("draft", "下一步 · 核对配对", "", "primary")) +
    panel(
      "导入本地 WAV",
      `<div class="grid">
      <label>相对目录<input id="path" placeholder="留空代表整个输入根"></label>
      ${select("layout", "目录结构", {
        versions: "按版本 / 素材.wav",
        materials: "按素材 / 版本.wav",
        single: "单目录指定角色",
      })}
      ${select("storage", "保存方式", {
        auto: "干声、参考托管，成品引用",
        managed: "全部托管",
        reference: "全部引用",
      })}
      <label>标签<input id="tags" maxlength="240" placeholder="可选，如低电平"></label></div>
      <div id="single" hidden>${select(
        "role",
        "用途",
        roles
      )} <label>成品版本<input id="version"></label></div>
      <div class="row">${btn("browse", "浏览目录")}${btn(
        "import",
        "导入并选中",
        "",
        "primary"
      )}<p>干声用 dry，音色参考用 target。支持 8–96 kHz、单 / 双声道、最长 60 秒。</p></div>
      <div id="feedback"></div>`
    ) +
    panel(
      "选择实验素材",
      `<div class="row"><input type="search" id="filter" placeholder="搜索名称、版本、标签">${btn(
        "all",
        "全选筛选结果"
      )}${btn("none", "清空选择")}<b id="selected"></b>${btn(
        "draft",
        "核对配对 →"
      )}</div><div id="items"></div>`
    );
  renderItems();
}
function filtered() {
  const query = $("#filter").value.trim().toLowerCase();
  return catalog.filter((a) =>
    [a.file, a.version, a.tags, roles[a.role]].join(" ").toLowerCase().includes(query)
  );
}
function selection() {
  const filteredCount = filtered().length;
  const selectedOutputs = catalog.filter((a) => chosen.has(a.id) && a.role === "output");
  const versionCount = new Set(selectedOutputs.map((a) => a.version)).size;
  const canDraft = versionCount >= 1 && versionCount <= 32;
  $("#selected").textContent = `已选 ${chosen.size} / ${catalog.length}`;
  const allBtn = $('[data-act="all"]');
  if (allBtn) {
    allBtn.disabled = filteredCount === 0;
    allBtn.title = filteredCount === 0 ? "当前筛选无可选素材" : "";
  }
  const noneBtn = $('[data-act="none"]');
  if (noneBtn) {
    noneBtn.disabled = chosen.size === 0;
    noneBtn.title = chosen.size === 0 ? "当前未选择素材" : "";
  }
  for (const el of document.querySelectorAll('[data-act="draft"]')) {
    el.disabled = !canDraft;
    el.title =
      versionCount === 0
        ? "请先选择至少 1 个成品版本"
        : versionCount > 32
        ? "最多支持 32 个成品版本"
        : "";
  }
}
function renderItems() {
  selection();
  const rows = filtered().map((a) => [
    `<input aria-label="选择 ${esc(a.file)}" type="checkbox" data-asset="${a.id}" ${
      chosen.has(a.id) ? "checked" : ""
    }>`,
    `<b>${esc(a.sample)}</b><p>${esc(a.file)}</p>`,
    roles[a.role],
    esc(a.version),
    a.duration + " s · " + a.hz + " Hz",
    a.managed ? "托管" : "引用",
    esc(a.tags),
    a.sha.slice(0, 10),
  ]);
  $("#items").innerHTML = rows.length
    ? table(["选择", "素材 / 路径", "用途", "版本", "音频", "保存", "标签", "SHA-256"], rows)
    : empty("暂无匹配素材");
}
async function folders(path) {
  const dirs = await api("folders", { path });
  const modal = $("dialog");
  $("dialog h2").textContent = "选择素材目录";
  $("dialog section").innerHTML = `<h2>${esc(path || "输入根目录")}</h2><div class="row">${
    path ? btn("folder", "上一级", path.split("/").slice(0, -1).join("/")) : ""
  }${btn("choose", "使用当前目录", path, "primary")}</div><hr>${dirs
    .map((d) => btn("folder", d, path ? path + "/" + d : d))
    .join("")}`;
  modal.showModal();
}

let suggestions = { voice: [], tier: [] };
let marked = new Set();
let bulk = { voice: "", tier: "" };
function match(items) {
  // Tag aliases keep separate library records. Preserve ambiguity for different origins.
  const fields = ["sample", "role", "version", "file", "sha", "managed"];
  if (
    items.length > 1 &&
    (!items[0].sha || !items[0].file || items.some((a) => fields.some((k) => a[k] !== items[0][k])))
  )
    return "?";
  return items[0]?.id || null;
}
function fromSelection() {
  const selected = catalog.filter((a) => chosen.has(a.id));
  const outputs = selected.filter((a) => a.role === "output");
  const versions = [...new Set(outputs.map((a) => a.version))];
  if (!outputs.length || versions.length > 32) throw Error("请先选择成品，最多 32 个版本");
  const bySample = new Map();
  for (const a of selected) {
    if (!bySample.has(a.sample)) bySample.set(a.sample, []);
    bySample.get(a.sample).push(a);
  }
  const groups = Array.from(bySample, ([sample, assets]) => {
    const ref = (role) => match(assets.filter((a) => a.role === role));
    return {
      sample,
      voice: "",
      tier: "",
      dry: ref("dry"),
      target: ref("target"),
      clips: Object.fromEntries(
        versions.map((v) => [v, match(assets.filter((a) => a.role === "output" && a.version === v))])
      ),
    };
  });
  return {
    name: "本地实验 " + new Date().toLocaleDateString("zh-CN"),
    versions,
    groups,
    base: versions[0],
    mode: "base",
    pairs: [],
    schedule: "fast",
    workers: 2,
    preset: "",
    level: "matched",
    risk: true,
    objective: true,
  };
}
function checkCopiedIds(groups, assets) {
  const available = new Set(assets.map((a) => a.id));
  for (const g of groups) {
    for (const key of ["dry", "target"]) if (g[key] && !available.has(g[key])) g[key] = "?";
    for (const v of Object.keys(g.clips)) if (!available.has(g.clips[v])) g.clips[v] = null;
  }
}
function ready(g) {
  return (
    draft.versions.length >= 2 &&
    g.dry !== "?" &&
    g.target !== "?" &&
    draft.versions.every((v) => g.clips[v] && g.clips[v] !== "?")
  );
}
function invalidKeys() {
  const seen = new Map(),
    bad = new Map();
  for (const g of draft.groups) {
    const { sample = "", voice = "", tier = "" } = g;
    if (!sample.trim()) {
      bad.set(g, "请填写素材名");
      continue;
    }
    const key = JSON.stringify([
      sample.trim(),
      Array.from(voice.trim()).slice(0, 120).join(""),
      Array.from(tier.trim()).slice(0, 80).join(""),
    ]);
    if (seen.has(key)) {
      bad.set(g, "分组重复");
      bad.set(seen.get(key), "分组重复");
    }
    seen.set(key, g);
  }
  return bad;
}
function eligibleGroups(bad = invalidKeys()) {
  return draft.groups.filter((g) => ready(g) && !bad.has(g));
}
function pairingIssue(bad = invalidKeys()) {
  const { versions, groups } = draft;
  if (versions.length < 2)
    return "还缺一个成品版本。请添加另一版，或从素材库按版本导入含两个版本子目录的上级目录，例如 mvc2-first-pass/input 下的 head、fix 和干声 dry。";
  if (!groups.length) return "请先添加一组素材。";
  const issues = new Map();
  function note(name) {
    issues.set(name, (issues.get(name) || 0) + 1);
  }
  for (const g of groups) {
    if (bad.has(g)) note(bad.get(g));
    if (g.dry === "?") note("干声冲突");
    if (g.target === "?") note("音色参考冲突");
    for (const v of versions) {
      if (!g.clips[v]) note(v + " 缺成品");
      else if (g.clips[v] === "?") note(v + " 成品冲突");
    }
  }
  if (!issues.size) return "";
  const canSkip = eligibleGroups(bad).length > 0;
  return (
    [...issues].map(([reason, n]) => reason + " " + n + " 组").join("，") +
    "。" +
    (bad.size ? "请核对标记行的素材、音色和档位" : "点击高亮单元格修正配对") +
    (canSkip ? "，也可仅提交完整组。" : "。暂无可提交的完整组。")
  );
}
function applyLabels(indices, voice, tier) {
  if (!indices.length) throw Error("请先勾选要填写的行");
  if (!voice && !tier) throw Error("请填写目标音色或档位");
  for (const i of indices) {
    if (voice) draft.groups[i].voice = voice;
    if (tier) draft.groups[i].tier = tier;
  }
}
function labelInput(key, value, attrs) {
  const title = key === "voice" ? "目标音色" : "档位";
  return `<input list="history-${key}" maxlength="${
    key === "voice" ? 120 : 80
  }" aria-label="${title}" placeholder="可选或输入" value="${esc(value)}" ${attrs}>`;
}
function toolbar() {
  return `<div class="row batch">
    <label><input id="markAll" type="checkbox" ${
      draft.groups.length && marked.size === draft.groups.length ? "checked" : ""
    }>全选行</label>
    ${["voice", "tier"]
      .map(
        (key) => `<datalist id="history-${key}">${opts(
          suggestions[key].map((s) => [s, s]),
          null
        )}</datalist>
      <label>${key === "voice" ? "目标音色" : "档位"}${labelInput(
          key,
          bulk[key],
          `data-bulk="${key}"`
        )}</label>`
      )
      .join("")}
    ${btn("applyLabels", "应用到选中行 (" + marked.size + ")")}<p>留空的列保持原值</p></div>`;
}
function refreshGroups() {
  if (!$("#pair-title")) return;
  const bad = invalidKeys(),
    count = eligibleGroups(bad).length,
    issue = pairingIssue(bad),
    onDraft = location.hash === "#draft";
  const { versions, groups } = draft;
  $(
    "#pair-title"
  ).textContent = `02　核对配对 · ${versions.length} 个版本 · ${count} / ${groups.length} 组完整`;
  for (const el of document.querySelectorAll("[data-issue]")) {
    const s = bad.get(groups[el.dataset.issue]);
    el.textContent = s || "";
    el.hidden = !s;
  }
  $("#pair-warning").textContent = issue;
  $("#pair-warning").hidden = !issue;
  $("#skip-rows").innerHTML =
    count > 0 && count < groups.length
      ? `<label><input type="checkbox" data-key="skip" ${draft.skip ? "checked" : ""}>仅提交完整组，跳过 ${
          groups.length - count
        } 组</label>`
      : "";
  const submitBtn = $('[data-act="submit"]');
  if (submitBtn) {
    submitBtn.disabled = !onDraft || submittingDraft || !count;
    submitBtn.title = submittingDraft
      ? "正在提交实验，请稍候"
      : !onDraft
      ? "正在跳转至实验详情"
      : !count
      ? issue
      : "";
  }
  $("#submit-note").textContent = count
    ? `${count * versions.length} 个候选 · 后台执行，关闭页面后可返回查看`
    : issue;
}
function matrix() {
  const { versions, groups, mode, base, schedule } = draft;
  const assets = new Map(catalog.map((a) => [a.id, a]));
  function cell(id, i, role) {
    const a = assets.get(id);
    const label = a
      ? `${a.version} · ${a.sha.slice(0, 7)}`
      : id === "?"
      ? "冲突 · 请选择"
      : role >= 0
      ? "缺成品"
      : "未关联";
    return (
      btn("pick", label, i + "/" + role, !a && (id === "?" || role >= 0) ? "warn" : "") +
      (a ? `<p>${esc(a.file)}</p>` : "")
    );
  }
  const input = (key, v, i) =>
    key === "sample"
      ? `<input aria-label="素材" value="${esc(v)}" data-row="${i}" data-field="${key}">`
      : labelInput(key, v, `data-row="${i}" data-field="${key}"`);
  const rows = groups.map((g, i) => [
    `<input type="checkbox" aria-label="选择第 ${i + 1} 行" data-mark="${i}" ${
      marked.has(i) ? "checked" : ""
    }>`,
    input("sample", g.sample, i) + `<p class="warn" data-issue="${i}" hidden></p>`,
    input("voice", g.voice, i),
    input("tier", g.tier, i),
    cell(g.dry, i, -1),
    cell(g.target, i, -2),
    ...versions.map((v, j) => cell(g.clips[v], i, j)),
    btn("remove", "移除", i),
  ]);
  const custom = versions
    .flatMap((a, i) =>
      versions
        .slice(i + 1)
        .map(
          (b, k) =>
            `<label><input type="checkbox" data-pair="${i}/${i + 1 + k}" ${
              draft.pairs.some((p) => p.includes(a) && p.includes(b)) ? "checked" : ""
            }>${esc(a)} → ${esc(b)}</label>`
        )
    )
    .join("");

  main.innerHTML =
    heading(
      "新建实验",
      "按素材名自动配对，点击文件可从素材库重新指定。",
      '<a href="#library">返回素材库</a>'
    ) +
    panel(
      "01　实验设置",
      `<div class="grid"><label>实验名<input data-key="name" value="${esc(
        draft.name
      )}" maxlength="180"></label>
      <label>预设备注<input data-key="preset" value="${esc(draft.preset)}" maxlength="200"></label>
      ${select(
        "mode",
        "比较方式",
        { base: "各版本对比基线", all: "全量两两比较", custom: "手动选择组合" },
        mode
      )}
      ${
        mode === "base"
          ? `<label>基线版本<select data-key="base">${opts(
              versions.map((v) => [v, v]),
              base
            )}</select></label>`
          : ""
      }</div>
      ${mode === "custom" ? `<div class="row">${custom}</div>` : ""}<p id="direction">${
        mode === "base"
          ? `分差与风险数差均按其他版本减去基线 ${esc(base)} 计算。`
          : "差值按组合的右侧版本减去左侧版本计算。"
      }</p>`
    ) +
    panel(
      "02　核对配对",
      `<div id="pair-warning" class="hint warn" hidden></div><p>每组需补齐各版成品。干声和参考可选，缺干声时双轨风险未知。可手动将不同命名的文件放在同一行。</p>
      <div class="row">${versions
        .map((v, i) => btn("drop", v + " ×", i))
        .join("")}<input id="extra" maxlength="80" placeholder="新增版本名">${btn(
        "add",
        "添加版本"
      )}</div>` +
        toolbar() +
        table(["选择", "素材", "目标音色", "档位", "干声", "音色参考", ...versions, "操作"], rows) +
        `<div class="row">${btn("row", "＋ 添加一组")}<span id="skip-rows"></span></div>`
    ) +
    panel(
      "03　评测与资源",
      `<div class="row">${[
        ["objective", "客观分 · DNSMOS"],
        ["risk", "双轨风险筛查"],
      ]
        .map(
          ([k, title]) =>
            `<label><input type="checkbox" data-key="${k}" ${draft[k] ? "checked" : ""}>${title}</label>`
        )
        .join("")}
      ${select("level", "风险分析电平", { matched: "匹配", raw: "原始" }, draft.level)}
      ${select("schedule", "调度", schedules, schedule)}
      ${
        schedule === "manual"
          ? `<label>并发上限<input type="number" min="1" max="8" data-key="workers" value="${esc(
              draft.workers
            )}"></label>`
          : ""
      }</div>
      <div class="row"><button data-act="submit" class="primary" disabled>提交实验</button><p id="submit-note"></p></div>`
    );
  $("#pair-warning").previousElementSibling.querySelector("h2").id = "pair-title";
  refreshGroups();
}
function pick(key) {
  $("dialog h2").textContent = "手动配对";
  const [index, slot] = key.split("/").map(Number);
  const role = slot === -1 ? "dry" : slot === -2 ? "target" : "output";
  const g = draft.groups[index];
  $("dialog section").innerHTML = `<p>${esc(g.sample)} / ${esc(draft.versions[slot] ?? roles[role])}</p>
    <input id="find" placeholder="筛选文件或摘要">${
      slot < 0 ? btn("assign", "不关联", key + "/") : ""
    }<div id="options"></div>`;
  const list = () => {
    const q = $("#find").value.toLowerCase();
    $("#options").innerHTML =
      catalog
        .filter(
          (a) => a.role === role && [a.file, a.version, a.sha, a.tags].join(" ").toLowerCase().includes(q)
        )
        .sort((a, b) => Number(b.sample === g.sample) - Number(a.sample === g.sample))
        .map((a) =>
          btn(
            "assign",
            `${a.version} · ${a.file} · ${a.sha.slice(0, 10)} · ${a.managed ? "托管" : "引用"} ${a.tags}`,
            key + "/" + a.id
          )
        )
        .join("") || empty("无匹配素材");
  };
  $("#find").oninput = list;
  list();
  $("dialog").showModal();
}
function selectedPairs() {
  return Array.from(document.querySelectorAll("[data-pair]:checked"), (e) =>
    e.dataset.pair.split("/").map((i) => draft.versions[i])
  );
}
function redraw() {
  const positions = Array.from(document.querySelectorAll(".scroll"), (s) => [s.scrollLeft, s.scrollTop]);
  matrix();
  document.querySelectorAll(".scroll").forEach((s, i) => s.scroll(...(positions[i] || [0, 0])));
}
main.addEventListener("input", ({ target: e }) => {
  const { key, field, asset, pair, row } = e.dataset;
  if (e.id === "filter") renderItems();
  if (asset) {
    if (e.checked) chosen.add(asset);
    else chosen.delete(asset);
    selection();
  }
  if (e.id === "layout") $("#single").hidden = e.value !== "single";
  if (location.hash !== "#draft") return;
  if (e.dataset.bulk) bulk[e.dataset.bulk] = e.value;
  if (e.dataset.mark !== undefined || e.id === "markAll") {
    if (e.id === "markAll") {
      marked = new Set(e.checked ? draft.groups.map((_, i) => i) : []);
      document.querySelectorAll("[data-mark]").forEach((el) => (el.checked = e.checked));
    } else if (e.checked) marked.add(+e.dataset.mark);
    else marked.delete(+e.dataset.mark);
    $("#markAll").checked = draft.groups.length > 0 && marked.size === draft.groups.length;
    $("#markAll").indeterminate = marked.size > 0 && marked.size < draft.groups.length;
    $('[data-act="applyLabels"]').textContent = "应用到选中行 (" + marked.size + ")";
  }
  if (field) {
    draft.groups[row][field] = e.value;
    draft.skip = false;
    refreshGroups();
  }
  if (pair) draft.pairs = selectedPairs();
  if (key) {
    draft[key] = e.type === "checkbox" ? e.checked : e.value;
    if (key === "base")
      $("#direction").textContent = `分差与风险数差均按其他版本减去基线 ${draft.base} 计算。`;
    if (key === "mode" || key === "schedule") redraw();
  }
});

const num = (v) => (v == null ? "—" : (v > 0 ? "+" : "") + v);
function localEvidence(partial) {
  if (!partial) return "";
  const span = (e) => esc(`${e.start.toFixed(2)}–${e.end.toFixed(2)} s`);
  const gaps = partial.gaps
    .map((e) => `成品 ${span(e)} · 干声 ${span({ start: e.source_start, end: e.source_end })}`)
    .join("<br>");
  const note = partial.blocked
    ? "另有时间漂移，未提取局部提示。"
    : partial.valid.length
    ? "可检查的成品区间 " + partial.valid.map(span).join("、")
    : "无可检查区间。";
  const lines = [...partial.events, ...partial.deferred].map(
    (e, i) => `${i < partial.events.length ? "局部提示" : "局部待核"} · ${esc(e.kind)} · ${span(e)}`
  );
  return `<p class="windows">覆盖缺口<br>${gaps}</p><p>${note}</p><p>局部线索仅供复听，不计入整段风险数。</p><p>${lines.join(
    "<br>"
  )}</p>`;
}
function dimensions(result) {
  const labels = {
    acoustic: "声学质量",
    intelligibility: "可懂度",
    naturalness: "自然度",
    stability: "稳定性",
  };
  const dims = Object.entries(result.dimensions || {});
  return dims.length
    ? `<p>${dims.map(([key, v]) => esc((labels[key] || key) + " " + (v ?? "未评分"))).join(" · ")}</p>`
    : "";
}
function diagnostics(result, key) {
  if (!result) return "—";
  const risk = result.risk;
  const events = [...(risk?.events || []), ...(risk?.deferred || [])];
  const reasons = {
    coverage: "对齐覆盖不足",
    no_source: "缺少干声",
    invalid_candidate: "成品不可用",
    invalid_source: "干声不可用",
    bandwidth: "频带不足",
    short: "音频过短",
    flat: "信号变化不足",
    mismatch: "干声不匹配",
    ambiguous: "对齐位置不唯一",
    truncated: "音频截断",
    drift: "时间漂移",
    invalid_audio: "音频无效",
  };
  const label = !risk
    ? "未启用"
    : risk.status === "unknown"
    ? "未知 · " + (reasons[risk.reason] || risk.reason)
    : events.length
    ? `${risk.events.length} 提示 / ${risk.deferred?.length || 0} 待核`
    : "未检出";
  return (
    badge(label, events.length ? "warn" : !risk || risk.status === "unknown" ? "quiet" : "") +
    (risk?.partial
      ? `<p>${risk.partial.gaps.length} 处缺口 · ${
          risk.partial.events.length + risk.partial.deferred.length
        } 条局部线索</p>`
      : "") +
    `<details data-fold="${esc(key)}"><summary>查看诊断</summary>${localEvidence(
      risk?.partial
    )}${dimensions(result)}<p>${events
      .map((e, i) => esc(`${i < risk.events.length ? "提示" : "待核"} · ${e.kind} · ${e.start}–${e.end} s`))
      .join("<br>")}</p>
    <pre>${esc(JSON.stringify({ DSP: result.dsp, 单轨瞬态: result.clicks }, null, 2))}</pre></details>`
  );
}
function comparison(pair, cfg) {
  const labels = {
    conflict: "分歧 · 待复听",
    unknown: "风险未知",
    observed: "已比较",
    check: "建议复核",
    incomplete: "待补齐或口径不同",
  };
  return panel(
    pair.a + " → " + pair.b + "　（差值 = " + pair.b + " − " + pair.a + "）",
    table(
      ["素材", "音色 / 档位", "综合分差", "风险数差", "复核提示"],
      pair.rows.map((r, i) => {
        const g = cfg.groups[i];
        return [
          esc(g.sample),
          esc([g.voice, g.tier].filter(Boolean).join(" / ") || "—"),
          r.cpps_mismatch ? badge("CPPS 评分口径不同", "warn") : num(r.delta),
          num(r.risk_delta),
          badge(
            labels[r.flag],
            ["conflict", "check"].includes(r.flag) ? "warn" : r.flag === "observed" ? "" : "quiet"
          ),
        ];
      })
    ),
    `<div class="row">${pair.mixed_score ? badge("评分口径不同，未合并", "warn") : ""}${
      pair.mixed_risk ? badge("风险口径不同，未合并", "warn") : ""
    }<b>平均分差 ${num(pair.delta)}</b>${pair.n} 组有效　<b>风险总数差 ${num(pair.risk_delta)}</b>${
      pair.risk_n
    } 组有效</div>`
  );
}
function report(run) {
  const cfg = run.config;
  const jobs = run.jobs;
  const rows = jobs.map((j) => {
    const r = j.result;
    return [
      `<b>${esc(cfg.groups[j.idx].sample)}</b><p>${esc(
        [cfg.groups[j.idx].voice, cfg.groups[j.idx].tier].filter(Boolean).join(" / ")
      )}</p>`,
      esc(j.version),
      state(j) + (r?.cached ? " · 复用" : ""),
      r?.total ?? "—",
      r?.ovr ?? "—",
      diagnostics(r, `${j.id}/${j.attempts}`),
      `<p>${esc(j.error)}</p>${(j.previous || [])
        .map(
          (old) =>
            `<details data-fold="${esc(j.id)}/${old.attempts}/history"><summary>第 ${
              old.attempts
            } 次记录</summary><p>${esc(old.error)}</p><p>综合分 ${old.result?.total ?? "—"} · OVR ${
              old.result?.ovr ?? "—"
            }</p>${diagnostics(old.result, `${j.id}/${old.attempts}/history/item`)}</details>`
        )
        .join("")}${retryable(j) && retryable(run) ? btn("retryOne", "单项重试", j.id) : ""}`,
    ];
  });
  const conflict = run.pairs.flatMap((p) => p.rows).filter((r) => r.flag === "conflict").length;
  main.innerHTML =
    heading(
      run.name,
      [states[run.state], schedules[cfg.schedule], cfg.preset].filter(Boolean).join(" · "),
      controls(run) + btn("copy", "复制实验", run.id) + btn("export", "导出 JSON", "", "primary")
    ) +
    grid({
      候选已处理: jobs.filter((j) => j.result || j.state === "failed").length + " / " + jobs.length,
      版本组合: run.pairs.length,
      复用结果: jobs.filter((j) => j.result?.cached).length,
      分歧待复听: conflict,
    }) +
    `<section><h2>版本比较</h2><p>差值为右侧减左侧。综合分越高越好，未评分维度不计零分。风险数含提示和待核事件，仅统计双方整段均有效的组。局部证据见候选明细，缺失用 — 表示。</p></section>` +
    run.pairs.map((p) => comparison(p, cfg)).join("") +
    panel(
      "候选明细",
      table(["素材", "版本", "状态", "综合分", "DNSMOS OVR", "双轨风险", "异常 / 重试"], rows)
    );
}
async function render() {
  if (typeof listeningCleanup === "function") {
    const cleanup=listeningCleanup;
    if (cleanup.guard && !await cleanup.guard()) return;
    if (listeningCleanup!==cleanup) return;
    cleanup();
  }
  if (typeof dryCleanup === "function") dryCleanup();
  const current = ++generation;
  clearTimeout(timer);
  const [page, id, job] = (location.hash.slice(1) || "home").split("/");
  document
    .querySelectorAll("nav a")
    .forEach((a) =>
      a.classList.toggle("active", a.hash === "#" + ({ listen: "dry", detail: "reports", draft: "runs" }[page] || page))
    );
  try {
    let poll = false;
    if (["listen","independent"].includes(page)) return await listeningPage(id, job, current, page === "independent");
    if (page === "dry") {
      if (typeof dryPage !== "function") throw Error("旧服务不支持干声评测，请用新版脚本重启。");
      return await dryPage(id, current);
    }
    if (page === "detail") {
      const run = await api("detail", { id });
      if (current !== generation) return;
      detail = run;
      const scroll = Array.from(document.querySelectorAll(".scroll"), (s) => [s.scrollLeft, s.scrollTop]);
      const opened = new Set(
        Array.from(document.querySelectorAll("details[data-fold][open]"), (el) => el.dataset.fold)
      );
      report(run);
      document.querySelectorAll(".scroll").forEach((s, i) => s.scroll(...(scroll[i] || [0, 0])));
      document
        .querySelectorAll("details[data-fold]")
        .forEach((el) => (el.open = opened.has(el.dataset.fold)));
      poll = active(run) || run.jobs.some((j) => j.state === "running");
    } else if (page === "draft") {
      if (!draft) location.hash = "library";
      else {
        // An older running server can serve the new static files before its next restart.
        const data = await api("labels").catch(() => ({ voice: [], tier: [], legacy: true }));
        if (current !== generation) return;
        suggestions = data;
        if (data.legacy) notify("当前服务未提供历史标签。请使用新版服务以启用历史建议和局部风险诊断。");
        marked.clear();
        bulk = { voice: "", tier: "" };
        matrix();
      }
    } else if (page === "library") {
      const data = await api("library");
      if (current !== generation) return;
      catalog = data.assets;
      library(data.root);
    } else {
      if (!["home", "queue", "runs", "reports"].includes(page)) {
        location.hash = "home";
        return;
      }
      const runs = await api("history");
      const dry = typeof drySummary === "function" ? await api("dry/history").catch(() => null) : null;
      if (dry) {
        runs.push(...dry.map(dryHistoryRow));
        runs.sort((a, b) => b.created - a.created);
      }
      if (page === "home") {
        const lib = await api("library");
        if (current !== generation) return;
        catalog = lib.assets;
      }
      if (current !== generation) return;
      dashboard(page, runs, !!dry);
      poll = runs.some(active);
    }
    if (poll) timer = setTimeout(render, 2200);
  } catch (e) {
    notify(e.message);
  }
}
async function act(action, id) {
  if (action.startsWith("dry-")) return dryAction(action.slice(4), id);
  switch (action) {
    case "close":
      $("dialog").close();
      return;
    case "browse":
      return folders($("#path").value.replaceAll("\\", "/").replace(/\/+$/, ""));
    case "folder":
      return folders(id);
    case "choose":
      $("#path").value = id;
      $("dialog").close();
      return;
    case "new":
      chosen.clear();
      location.hash = "library";
      return;
    case "all":
      filtered().forEach((a) => chosen.add(a.id));
      return renderItems();
    case "none":
      chosen.clear();
      return renderItems();
    case "import": {
      const data = Object.fromEntries(
        ["path", "layout", "storage", "tags", "role", "version"].map((k) => [k, $("#" + k).value])
      );
      const feedback = $("#feedback");
      if (!data.path && !confirm("将扫描整个输入根下的 WAV。确定继续吗？")) return;
      feedback.textContent = "正在导入…";
      const out = await api("import", data);
      const lib = await api("library");
      if (!feedback.isConnected) return;
      catalog = lib.assets;
      out.assets.forEach((a) => chosen.add(a.id));
      feedback.innerHTML =
        `<p>本次匹配 ${out.assets.length} 条，跳过 ${out.errors.length} 条</p>` +
        (out.errors.length
          ? `<details><summary>查看跳过原因</summary>${out.errors.map(esc).join("<br>")}</details>`
          : "");
      return renderItems();
    }
    case "draft":
      draft = fromSelection();
      location.hash = "draft";
      return;
    case "pick":
      return pick(id);
    case "assign": {
      const [idx, col, value] = id.split("/");
      const g = draft.groups[idx];
      if (+col < 0) g[col === "-1" ? "dry" : "target"] = value || null;
      else g.clips[draft.versions[col]] = value;
      $("dialog").close();
      break;
    }
    case "copy": {
      const [run, lib] = await Promise.all([api("detail", { id }), api("library")]);
      catalog = lib.assets;
      draft = run.config;
      checkCopiedIds(draft.groups, catalog);
      delete draft.assets;
      draft.name += " · 副本";
      location.hash = "draft";
      return;
    }
    case "applyLabels":
      applyLabels([...marked], bulk.voice.trim(), bulk.tier.trim());
      draft.skip = false;
      return redraw();
    case "remove":
      marked.clear();
      draft.groups.splice(+id, 1);
      break;
    case "row":
      draft.groups.push({ sample: "", voice: "", tier: "", clips: Object.create(null) });
      break;
    case "drop": {
      if (draft.versions.length === 1) throw Error("至少保留一个版本");
      const [v] = draft.versions.splice(+id, 1);
      for (const g of draft.groups) delete g.clips[v];
      if (draft.base === v) draft.base = draft.versions[0];
      draft.pairs = draft.pairs.filter((p) => !p.includes(v));
      break;
    }
    case "add": {
      const v = $("#extra").value.trim();
      if (!v || draft.versions.includes(v) || draft.versions.length >= 32)
        throw Error("请输入新版本名，最多 32 个版本");
      draft.versions.push(v);
      const counts = new Map();
      for (const g of draft.groups) {
        const sample = g.sample.trim();
        counts.set(sample, (counts.get(sample) || 0) + 1);
      }
      for (const g of draft.groups) {
        const found = catalog.filter(
          (a) => a.role === "output" && a.sample === g.sample && a.version === v
        );
        g.clips = { ...g.clips, [v]: counts.get(g.sample.trim()) > 1 ? "?" : match(found) };
      }
      break;
    }
    case "submit": {
      if (location.hash !== "#draft" || submittingDraft) return;
      const groups = eligibleGroups();
      if (!groups.length || (!draft.skip && groups.length !== draft.groups.length))
        throw Error(pairingIssue());
      if (draft.mode === "custom") draft.pairs = selectedPairs();
      submittingDraft = true;
      refreshGroups();
      try {
        const out = await api("create", { ...draft, groups });
        location.hash = "detail/" + out.id;
        return;
      } finally {
        submittingDraft = false;
        if ($("#pair-title")) refreshGroups();
      }
    }
    case "export": {
      const a = document.createElement("a");
      a.href = URL.createObjectURL(
        new Blob([JSON.stringify(detail, null, 2)], { type: "application/json" })
      );
      a.download = "run-" + detail.id + ".json";
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 3000);
      return;
    }
    default:
      if (action === "cancel" && !confirm("取消所有尚未启动的任务？已启动的任务会执行完毕。")) return;
      await api(
        "action",
        action === "retryOne" ? { command: "retry", id: detail.id, job: id } : { id, command: action }
      );
      return render();
  }
  draft.skip = false;
  redraw();
}
document.addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-act]");
  if (!button) return;
  button.disabled = true;
  notify();
  try {
    await act(button.dataset.act, button.dataset.id);
  } catch (e) {
    notify(e.message);
  } finally {
    if (button.id === "dry-start" && button.isConnected) dryCount();
    else if (button.dataset.act === "submit" && button.isConnected && $("#pair-title"))
      refreshGroups();
    else if (
      ["all", "none", "draft"].includes(button.dataset.act) &&
      button.isConnected &&
      $("#selected")
    )
      selection();
    else button.disabled = false;
  }
});
window.onhashchange = () => {
  notify();
  $("dialog").close();
  window.scrollTo(0, 0);
  render();
};
render();
