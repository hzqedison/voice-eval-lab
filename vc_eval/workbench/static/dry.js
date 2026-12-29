"use strict";

let submittingDry = false,
  dryOptions,
  dryReport,
  dryScan,
  dryUrl,
  audioSeq = 0;
function dryHistoryRow(r) {
  const status =
    r.finished < r.total
      ? r.finished
        ? "running"
        : "queued"
      : !r.failed
      ? "done"
      : r.failed === r.total
      ? "failed"
      : "partial";
  return { ...r, state: status, dry: true, priority: 0 };
}
function drySummary(r) {
  const href = "#dry/" + r.id;
  return [
    `<a href="${href}"><b>${esc(r.name)}</b></a><p>干声 · ${new Date(r.created * 1000).toLocaleString(
      "zh-CN"
    )}</p>`,
    active(r) ? badge("渲染队列", "quiet") : r.failed ? badge("需关注", "warn") : state(r),
    `<progress value="${r.finished}" max="${r.total}"></progress> ${r.finished} / ${r.total}`,
    r.failed ? badge(r.failed + " 项", "warn") : "—",
    `<div class="row"><a href="${href}">进度、试听与报告 →</a>${
      r.finished > 0 ? `<a href="#independent/${r.id}">独立评价</a>` : ""
    }</div>`,
  ];
}
function dryCleanup() {
  $("#dry-player audio")?.pause();
  main.onchange = null;
  $("#dry-picker")?.close();
  ++audioSeq;
  if (dryUrl) URL.revokeObjectURL(dryUrl);
  dryUrl = dryReport = dryScan = null;
}

const dryChecks = (name, entries, checked = false) =>
  entries
    .map(
      ([key, title]) =>
        `<label class="dry-choice"><input type="checkbox" name="${name}" value="${esc(key)}" ${
          checked ? "checked" : ""
        }>${esc(title)}</label>`
    )
    .join("");
const drySelected = (name) =>
  Array.from(document.querySelectorAll(`input[name="${name}"]:checked`), (e) => e.value);

function dryCount() {
  const count = drySelected("dry-file").length * drySelected("dry-voice").length;
  $("#dry-count").textContent = `${drySelected("dry-file").length} 份干声 × ${
    drySelected("dry-voice").length
  } 个音色，共 ${count} 项`;
  $("#dry-start").textContent = submittingDry ? "正在核对素材与模型…" : "开始评测";
  $("#dry-start").disabled = submittingDry || !!dryOptions.error || count < 1 || count > 100 || !dryScan;
}

function chooseDryFolder() {
  if ($("#dry-picker")) return;
  const modal = document.createElement("dialog");
  modal.id = "dry-picker";
  modal.setAttribute("aria-labelledby", "dry-picker-title");
  modal.innerHTML = `<div class="bar"><h2 id="dry-picker-title">选择干声文件夹</h2>
    <button type="button" data-cancel>取消</button></div>
    <p class="dry-root">${esc(dryOptions.root)}</p>
    <section aria-live="polite"></section>`;
  document.body.append(modal);
  const area = modal.querySelector("section");
  modal.onclose = () => modal.remove();
  modal.querySelector("[data-cancel]").onclick = () => modal.close();
  modal.showModal();

  async function browse(folder) {
    area.textContent = "正在读取文件夹…";
    let scan;
    try {
      scan = await api("dry/scan", { folder });
    } catch (e) {
      if (!modal.open) return;
      area.innerHTML = `<p class="warn hint">${esc(e.message)}</p><div class="row">
        <button data-retry>重新读取</button><button data-root>返回根目录</button></div>`;
      area.querySelector("[data-retry]").onclick = () => browse(folder);
      area.querySelector("[data-root]").onclick = () => browse(".");
      return;
    }
    if (!modal.open) return;
    const parts = scan.folder === "." ? [] : scan.folder.split("/");
    const children = scan.folders.map((f) => (parts.length ? scan.folder + "/" : "") + f);
    area.innerHTML = `<div class="dry-crumbs">
      ${["根目录", ...parts]
        .map((part, i) =>
          i === parts.length
            ? `<b>${esc(part)}</b>`
            : `<button data-level="${i}">${esc(part)}</button><span>›</span>`
        )
        .join("")}
      </div>
      <div class="dry-folders">${
        children.length
          ? scan.folders
              .map(
                (name, i) =>
                  `<button data-child="${i}">${esc(name)}<span aria-hidden="true">›</span></button>`
              )
              .join("")
          : "<p>没有下级文件夹</p>"
      }</div>
      <div class="bar"><p>${
        scan.oversized ? "当前文件夹超过 1000 项，请进入子文件夹" : scan.files.length ? "当前文件夹有 " + scan.files.length + " 份音频" : "当前文件夹没有可选音频"
      }</p>
      <button class="primary" data-use ${scan.files.length ? "" : "disabled"}>选择此文件夹</button></div>`;
    area.querySelectorAll("[data-level]").forEach((b) => {
      b.onclick = () => browse(parts.slice(0, Number(b.dataset.level)).join("/") || ".");
    });
    area.querySelectorAll("[data-child]").forEach((b) => {
      b.onclick = () => browse(children[Number(b.dataset.child)]);
    });
    const use = area.querySelector("[data-use]");
    use.onclick = () => {
      if (!modal.open) return;
      applyDryFolder(scan);
      modal.close();
    };
    if (!children.length && scan.files.length) use.focus();
  }
  browse(dryScan?.folder || ".");
}

function applyDryFolder(scan) {
  const keep = dryScan?.folder === scan.folder ? new Set(drySelected("dry-file")) : null;
  dryScan = scan;
  $("#dry-path").textContent = scan.folder === "." ? dryOptions.root : scan.folder;
  $('[data-act="dry-pick"]').textContent = "更换文件夹";
  $("#dry-files").innerHTML = `<div class="row"><b>${scan.files.length} 份音频</b>${
    btn("dry-all", "全选") + btn("dry-none", "清空")
  }
    ${
      scan.ignored.length
        ? badge("已忽略 " + scan.ignored.length + " 个空文件、过大或不支持的文件", "warn")
        : ""
    }</div>
    <div class="dry-options">${dryChecks(
      "dry-file",
      scan.files.map((f) => [f, f]),
      true
    )}</div>`;
  if (keep) {
    document.querySelectorAll('[name="dry-file"]').forEach((el) => (el.checked = keep.has(el.value)));
  }
  dryCount();
}

async function dryPage(id, current) {
  if (id) {
    const run = await api("dry/detail", { id });
    if (current !== generation) return;
    const cfg = run.config;
    main.innerHTML =
      heading(
        run.name,
        `${cfg.scene === "singing" ? "唱歌" : "说话"} · ${
          cfg.calibrate ? "校准输出" : "未校准输出"
        } · MVC2 ${cfg.engine.slice(0, 10)} · ${cfg.folder}`,
        '<a class="button" href="#dry">返回干声评测</a>' + btn("dry-export", "导出 JSON")
      ) +
      panel(
        "渲染和评测",
        '<section id="dry-status"></section><div id="dry-player" hidden><p></p><audio controls></audio></div><section id="dry-rows"></section>'
      ) +
      panel(
        "怎么看报告",
        `<p>音准命中率越高越好，按动态时间规整对齐干声与成品，允许自动移调。误差以半音计。破音和咔哒是疑点，建议结合试听判断。DNSMOS 是语音质量参考，不能直接代表歌声自然度。缺失指标显示为 —。</p>
      <p>AI 听评默认关闭。仅在你逐条确认后向 Antigravity 发送该成品，不发送干声。固定量表为通用听感，最长 60 秒。导出包含文件名和相对路径，不含音频。</p>`
      );
    return dryUpdate(run, current);
  }
  const [o, history] = await Promise.all([api("dry/options"), api("dry/history")]);
  if (current !== generation) return;
  dryOptions = o;
  main.innerHTML =
    heading(
      "从干声开始评测",
      "选择干声 → 指定音色 → 本机变声和评分 → 逐条试听",
      '<a class="button" href="#library">导入已有成品</a><a href="#dry" id="dry-history-link">历史实验 ↓</a>'
    ) +
    panel(
      "01　选择干声",
      `<div class="row">${btn("dry-pick", "选择文件夹", "", "primary")}
      <span id="dry-path" aria-live="polite">尚未选择干声文件夹</span></div>
      <p>支持 M4A、WAV、MP3、FLAC、AAC、OGG、Opus、WMA。仅扫描当前层，每份最多 64 MiB、120 秒。</p>
      <section id="dry-files"></section>`
    ) +
    panel(
      "02　指定音色",
      `<p>本机 MVC2 · build64_dual · ${esc(o.engine.slice(0, 10))}　可多选，每个音色单独生成成品。</p>
      ${o.error ? badge(o.error, "warn") : ""}
      <div class="dry-options">${dryChecks("dry-voice", Object.entries(o.voices))}</div>
      <details><summary>未载入的预设（${Object.keys(o.skipped).length}）</summary>
      ${Object.entries(o.skipped)
        .map(([k, v]) => `<p>${esc(k)} · ${esc(v)}</p>`)
        .join("")}</details>`
    ) +
    panel(
      "03　评测设置",
      `<div class="grid"><label>实验名<input id="dry-name" maxlength="180" value="干声评测 ${new Date().toLocaleDateString()}"></label>
      <label>场景<select id="dry-scene"><option value="singing">唱歌 · F0 跟随</option><option value="speech">说话</option></select></label>
      <label>声线校准<select id="dry-cal"><option value="yes">开启 · 使用校准输出</option><option value="no">关闭 · 使用未校准 F0 输出</option></select></label></div>
      <div class="row"><label><input type="checkbox" checked disabled>声学质量与异常检测</label>
      <label><input type="checkbox" id="dry-pitch" checked>音准、旋律与破音</label>
      <label><input type="checkbox" id="dry-dns" checked>DNSMOS 语音参考</label></div>
      <p>每次最多 100 项，串行执行。引擎每项会渲染三份，只保留所选输出。AI 听评可在报告中单独授权。${
        o.ai ? "" : "启动时可通过 --agy 指定 Antigravity CLI。"
      }</p>
      <div class="row"><b id="dry-count"></b><button class="primary" id="dry-start" data-act="dry-create" disabled>开始评测</button></div>`
    ) +
    panel(
      "干声实验与报告",
      `<div id="dry-history">${
        history.length
          ? table(
              ["实验", "提交时间", "已结束", "需关注", "报告"],
              history.map((r) => [
                esc(r.name),
                new Date(r.created * 1000).toLocaleString(),
                r.finished + " / " + r.total,
                r.failed,
                `<a href="#dry/${r.id}">查看进度与报告 →</a>`,
              ])
            )
          : empty("提交后可在这里查看进度和结果。")
      }</div>`
    );
  $("#dry-history-link").onclick = (e) => {
    e.preventDefault();
    $("#dry-history").scrollIntoView();
  };
  $("#dry-scene").onchange = (e) => {
    const isSinging = e.target.value === "singing";
    $("#dry-pitch").checked = isSinging;
    $("#dry-pitch").disabled = !isSinging;
    $("#dry-pitch").title = isSinging ? "" : "仅唱歌场景启用音准与破音检测";
  };
  main.onchange = () => {
    if ($("#dry-count")) dryCount();
  };
  dryCount();
}

function listenable(j) {
  return ["done", "partial"].includes(j.state) && j.result?.dry_sha && j.result?.output_sha;
}

function dryUpdate(run, current) {
  if (current !== generation) return;
  if (dryReport?.id !== run.id || dryReport.jobs.filter(listenable).length !== run.jobs.filter(listenable).length)
    api("listening/review", {run:run.id,op:"report"}).catch(() => {});
  dryReport = run;
  const counts = run.jobs.filter((j) => ["done", "failed", "partial"].includes(j.state));
  const failed = counts.filter(retryable).length;
  const canRetry = counts.some((j) => retryable(j) && j.ai !== "running");
  $("#dry-status").innerHTML = `<div class="row"><progress max="${run.jobs.length}" value="${
    counts.length
  }"></progress>
     <b>已结束 ${counts.length} / ${run.jobs.length} 项</b> ${
    failed ? badge(failed + " 项需关注", "warn") : ""
  }${canRetry ? btn("dry-retry", "重试失败或缺项的任务") : ""}
  ${counts.some(listenable) ? `<a class="button" href="#listen/${esc(run.id)}">继续复听</a>` : ""}</div>`;
  const num = (v, unit = "") => (Number.isFinite(v) ? Number(v.toFixed(2)) + unit : "—");
  $("#dry-rows").innerHTML = run.jobs
    .map((j) => {
      const r = j.result,
        m = r?.metrics || {};
      const ai = j.ai;
      const s = { rendering: "正在变声", analyzing: "正在评分", ...states };
      const metrics = {
        成品时长: num(r?.length, " 秒"),
        削波比例: num(m.clip_pct, "%"),
        咔哒疑点: num(m.chunk_click_count),
        音高突变: num(m.pitch_glitch_count),
      };
      if (run.config.pitch)
        Object.assign(metrics, {
          音准命中: num(m.sing_rpa_50c, "%"),
          音高误差: num(m.sing_f0_rmse_st, " 半音"),
          旋律相关性: num(m.sing_f0_corr),
          破音疑点: num(m.sing_break_pct, "%"),
        });
      if (run.config.dns) metrics.DNSMOS = num(m.dns_ovr);
      const aiView =
        ai === "running"
          ? badge("AI 听评中")
          : ai
          ? `<p>AI 听感 ${num(ai.value, " / 100")} · 有效权重 ${num(ai.weight, "%")} · ${esc(
              ai.model
            )}<br>${esc(ai.reason)}</p>`
          : r?.length <= 60
          ? btn("dry-ai", "授权 AI 听评…", j.id)
          : badge("超过 60 秒，限本机评测", "quiet");
      return `<article class="dry-item"><div class="bar"><b>${esc(j.spec.source.split("/").pop())}　·　${esc(
        j.spec.title
      )}</b>
      ${badge(s[j.state], retryable(j) ? "warn" : "")}</div>
      ${j.error ? `<p class="warn hint">${esc(j.error)}</p>` : ""}
      ${
        r
          ? `<div class="dry-metrics">${Object.entries(metrics)
              .map(([k, v]) => `<div>${k}<b>${v}</b></div>`)
              .join("")}</div>
      <div class="row">${btn("dry-source", "试听干声", j.id)}${btn(
              "dry-play",
              "试听成品",
              j.id,
              "primary"
            )}${btn("dry-save", "保存 MP3", j.id)}${
              listenable(j) ? `<a class="button" href="#listen/${esc(run.id)}/${esc(j.id)}">同步复听</a>` : ""
            }${aiView}</div>`
          : ""
      }</article>`;
    })
    .join("");
  if (counts.length < run.jobs.length || run.jobs.some((j) => j.ai === "running")) {
    const refresh = async () => {
      if (current !== generation) return;
      try {
        dryUpdate(await api("dry/detail", { id: run.id }), current);
      } catch (e) {
        if (current !== generation) return;
        $("#dry-status").textContent = "连接中断，将在 6 秒后重试";
        timer = setTimeout(refresh, 6000);
      }
    };
    timer = setTimeout(refresh, 3000);
  }
}

async function dryAction(action, id) {
  const current = generation;
  if (action === "pick") return chooseDryFolder();
  if (action === "all" || action === "none") {
    document.querySelectorAll('[name="dry-file"]').forEach((el) => (el.checked = action === "all"));
    return dryCount();
  }
  if (action === "create") {
    if (submittingDry || !dryScan) return;
    submittingDry = true;
    dryCount();
    try {
      const out = await api("dry/create", {
        folder: dryScan.folder,
        files: drySelected("dry-file"),
        name: $("#dry-name").value,
        scene: $("#dry-scene").value,
        voices: drySelected("dry-voice"),
        dns: $("#dry-dns").checked,
        pitch: $("#dry-pitch").checked,
        calibrate: $("#dry-cal").value === "yes",
        engine: dryOptions.engine,
      });
      if (current === generation) location.hash = "dry/" + out.id;
    } finally {
      submittingDry = false;
      if ($("#dry-start")) dryCount();
    }
    return;
  }
  const run = dryReport;
  if (action === "retry") {
    if (!confirm("渲染失败项将重新生成，缺指标的任务将使用原成品补评。继续吗？")) return;
    await api("dry/retry", { id: run.id });
    if (current === generation) return render();
    return;
  }
  if (action === "export") {
    detail = run;
    return act("export");
  }
  const job = run.jobs.find((j) => j.id === id);
  const title = job.spec.source.split("/").pop() + " · " + job.spec.title;
  if (action === "ai") {
    const o = await api("dry/options");
    if (current !== generation) return;
    if (!o.ai) throw Error("当前服务未找到 agy，请使用 --agy 指定 CLI 路径后重新启动。");
    if (
      !confirm(
        `将「${title}」的完整变声成品发送给 Antigravity（${o.model}）听评，不含干声。请确认该音频允许外发。本次仅授权这一份成品，继续吗？`
      )
    )
      return;
    await api("dry/listen", { job: id, sha: job.result.output_sha, model: o.model, allow_upload: true });
    if (current === generation) return render();
    return;
  }
  const kind = action === "source" ? "dry" : "output";
  const seq = action === "save" ? null : ++audioSeq;
  const response = await fetch("/api/dry/audio", {
    method: "POST",
    headers: { "X-Workbench": "1", "Content-Type": "application/json" },
    body: JSON.stringify({ job: id, kind, sha: job.result[kind + "_sha"] }),
  });
  if (!response.ok) throw Error((await response.json()).error);
  const blob = await response.blob();
  if (seq !== null && seq !== audioSeq) return;
  const url = URL.createObjectURL(blob);
  if (action === "save") {
    const a = document.createElement("a");
    a.href = url;
    a.download = title + "-" + job.id.slice(0, 8) + ".mp3";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 3000);
    return;
  }
  if (dryUrl) URL.revokeObjectURL(dryUrl);
  dryUrl = url;
  $("#dry-player").hidden = false;
  $("#dry-player p").textContent = title + " · " + (kind === "dry" ? "干声" : "变声成品");
  const player = $("#dry-player audio");
  player.src = url;
  await player.play();
}
