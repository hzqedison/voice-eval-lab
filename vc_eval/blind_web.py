"""T4: Zero-backend global multilingual double-blind listening web exporter & statistical analyzer."""

from __future__ import annotations

import csv
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt
from scipy.stats import binomtest

from .audio_io import AUDIO_EXTS, load_audio_single


def _load_24k_mono(path: Path, sr: int = 24000) -> np.ndarray:
    wav, _ = load_audio_single(str(path), target_sr=sr)
    return wav


def _normalize_to_target_rms(wav: np.ndarray, sr: int = 24000, target_db: float = -22.0) -> np.ndarray:
    """Align active speech RMS strictly to target_db (-22 dBFS) with peak protection."""
    arr = np.asarray(wav, dtype=np.float32).reshape(-1)
    if arr.size == 0:
        return arr
    frame_len = max(1, int(0.025 * sr))
    n_f = len(arr) // frame_len
    if n_f > 0:
        f_rms = np.sqrt(np.mean(arr[: n_f * frame_len].reshape(n_f, frame_len) ** 2, axis=1) + 1e-10)
        act = f_rms[f_rms > 0.01]
        cur_rms = float(np.sqrt(np.mean((act if len(act) else f_rms) ** 2) + 1e-10))
    else:
        cur_rms = float(np.sqrt(np.mean(arr * arr) + 1e-10))

    target_rms = 10.0 ** (float(target_db) / 20.0)
    gain = target_rms / max(1e-6, cur_rms)
    scaled = arr * gain
    peak = float(np.max(np.abs(scaled)))
    if peak > 0.89:  # -1.0 dBFS ceiling
        scaled = scaled * (0.89 / peak)
    return np.clip(scaled, -1.0, 1.0).astype(np.float32)


def _make_anchor_degraded(wav: np.ndarray, sr: int = 24000) -> np.ndarray:
    """Create an unmistakably muffled + metallic vocoder-like degraded anchor clip."""
    arr = np.asarray(wav, dtype=np.float64).reshape(-1)
    sos = butter(6, min(2000.0, sr * 0.4), btype="lowpass", fs=sr, output="sos")
    muffled = sosfilt(sos, arr)
    t = np.arange(len(arr), dtype=np.float64) / float(sr)
    # Subtle 55 Hz ring modulation + quantization buzz so any attentive human easily rejects it
    buzzy = muffled * (0.72 + 0.28 * np.sin(2.0 * np.pi * 55.0 * t))
    buzzy = np.round(buzzy * 24.0) / 24.0
    return _normalize_to_target_rms(buzzy.astype(np.float32), sr=sr, target_db=-22.0)


def _write_web_audio(wav: np.ndarray, sr: int, dest_stem: Path) -> str:
    """Encode audio to lightweight MP3 via PyAV if available, else fall back cleanly to 24kHz PCM WAV."""
    try:
        import av

        mp3_path = dest_stem.with_suffix(".mp3")
        with av.open(str(mp3_path), mode="w") as container:
            stream = container.add_stream("libmp3lame", rate=sr)
            stream.layout = "mono"
            stream.bit_rate = 128000
            pcm16 = (np.clip(wav, -1.0, 1.0) * 32767.0).astype(np.int16)[None, :]
            frame = av.AudioFrame.from_ndarray(pcm16, format="s16", layout="mono")
            frame.sample_rate = sr
            for pkt in stream.encode(frame):
                container.mux(pkt)
            for pkt in stream.encode(None):
                container.mux(pkt)
        if mp3_path.exists() and mp3_path.stat().st_size > 512:
            return mp3_path.name
    except Exception:
        pass

    wav_path = dest_stem.with_suffix(".wav")
    sf.write(str(wav_path), wav, sr, subtype="PCM_16")
    return wav_path.name


def _index_audio_files(folder: Path) -> Dict[str, Path]:
    """Map relative stem (without extension) -> resolved file path."""
    out: Dict[str, Path] = {}
    for p in sorted(folder.rglob("*")):
        if p.is_file() and p.suffix.lower() in AUDIO_EXTS:
            rel = str(p.relative_to(folder).with_suffix("")).replace("\\", "/")
            out[rel] = p.resolve()
    return out


def _render_html(
    title: str,
    trials_json: str,
    default_lang: str,
    min_listen_sec: float,
    submit_url: str,
) -> str:
    """Render a self-contained Google Material 3 mobile-friendly H5 blind listening app."""
    return f"""<!DOCTYPE html>
<html lang="{default_lang}">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{title}</title>
<style>
  :root {{
    --bg: #f8f9fa; --card: #ffffff; --ink: #202124; --muted: #5f6368;
    --line: #dadce0; --blue: #1a73e8; --blue-soft: #e8f0fe; --green: #137333;
  }}
  * {{ box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Microsoft YaHei", sans-serif; }}
  body {{ margin: 0; background: var(--bg); color: var(--ink); padding: 16px; }}
  .wrap {{ max-width: 720px; margin: 0 auto; }}
  .topbar {{ display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 14px; flex-wrap: wrap; }}
  .brand {{ font-size: 19px; font-weight: 700; display: flex; align-items: center; gap: 8px; }}
  .dot {{ width: 10px; height: 10px; border-radius: 50%; background: var(--blue); display: inline-block; }}
  select, button, input {{ font-size: 14px; }}
  .lang-sel {{ padding: 6px 10px; border: 1px solid var(--line); border-radius: 8px; background: var(--card); }}
  .card {{ background: var(--card); border: 1px solid var(--line); border-radius: 14px; padding: 18px; margin-bottom: 14px; box-shadow: 0 1px 3px rgba(0,0,0,.04); }}
  .prog-track {{ height: 6px; background: #e8eaed; border-radius: 99px; overflow: hidden; margin-bottom: 14px; }}
  .prog-fill {{ height: 100%; background: var(--blue); width: 0%; transition: width .25s ease; }}
  .ab-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin: 14px 0; }}
  @media (max-width: 600px) {{ .ab-grid {{ grid-template-columns: 1fr; }} }}
  .sample-box {{ border: 1.5px solid var(--line); border-radius: 12px; padding: 12px; background: #fcfcfd; }}
  .sample-box.heard {{ border-color: #81c995; background: #f6fbf7; }}
  .sample-hdr {{ display: flex; justify-content: space-between; align-items: center; font-weight: 700; margin-bottom: 8px; }}
  .badge {{ font-size: 12px; padding: 2px 8px; border-radius: 99px; background: #f1f3f4; color: var(--muted); font-weight: 600; }}
  .badge.ok {{ background: #e6f4ea; color: var(--green); }}
  audio {{ width: 100%; height: 38px; }}
  .vote-row {{ display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 10px; margin-top: 12px; }}
  .vote-btn {{ padding: 12px 10px; border: 1.5px solid var(--line); border-radius: 10px; background: var(--card); font-weight: 600; cursor: pointer; transition: all .15s; }}
  .vote-btn:disabled {{ opacity: .45; cursor: not-allowed; }}
  .vote-btn.active {{ border-color: var(--blue); background: var(--blue-soft); color: var(--blue); }}
  .tags {{ display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }}
  .tag {{ padding: 6px 12px; border: 1px solid var(--line); border-radius: 99px; font-size: 13px; cursor: pointer; background: var(--card); user-select: none; }}
  .tag.active {{ border-color: #c5221f; background: #fce8e6; color: #c5221f; font-weight: 600; }}
  .nav-row {{ display: flex; justify-content: space-between; align-items: center; margin-top: 14px; gap: 10px; }}
  .btn-primary {{ background: var(--blue); color: #fff; border: none; padding: 10px 20px; border-radius: 9px; font-weight: 600; cursor: pointer; }}
  .btn-primary:disabled {{ opacity: .45; cursor: not-allowed; }}
  .btn-ghost {{ background: var(--card); color: var(--ink); border: 1px solid var(--line); padding: 9px 16px; border-radius: 9px; cursor: pointer; }}
  .muted {{ color: var(--muted); font-size: 13.5px; line-height: 1.5; }}
  .hidden {{ display: none; }}
  textarea {{ width: 100%; height: 96px; font-family: monospace; font-size: 12px; border: 1px solid var(--line); border-radius: 8px; padding: 8px; margin-top: 8px; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="topbar">
    <div class="brand"><span class="dot"></span><span id="ui_title">{title}</span></div>
    <select id="lang_sel" class="lang-sel" onchange="setLang(this.value)">
      <option value="en">English</option>
      <option value="ru">Русский</option>
      <option value="pt">Português (BR)</option>
      <option value="zh">简体中文</option>
    </select>
  </div>

  <div id="view_quiz" class="card">
    <div class="prog-track"><div id="prog_fill" class="prog-fill"></div></div>
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
      <strong id="q_counter" style="font-size:16px;"></strong>
      <span id="q_hint" class="muted"></span>
    </div>
    <p id="q_prompt" style="margin:10px 0 4px;font-weight:600;"></p>
    <p class="muted" id="q_sub" style="margin:0;"></p>

    <div class="ab-grid">
      <div id="box_L" class="sample-box">
        <div class="sample-hdr"><span id="lbl_a">Sample A</span><span id="st_L" class="badge"></span></div>
        <audio id="aud_L" controls preload="auto"></audio>
      </div>
      <div id="box_R" class="sample-box">
        <div class="sample-hdr"><span id="lbl_b">Sample B</span><span id="st_R" class="badge"></span></div>
        <audio id="aud_R" controls preload="auto"></audio>
      </div>
    </div>

    <div class="vote-row">
      <button id="btn_vL" class="vote-btn" onclick="pickVote('L')"></button>
      <button id="btn_vT" class="vote-btn" onclick="pickVote('TIE')"></button>
      <button id="btn_vR" class="vote-btn" onclick="pickVote('R')"></button>
    </div>

    <div id="reason_wrap" style="margin-top:14px;">
      <div id="lbl_reason" class="muted" style="font-weight:600;color:#202124;"></div>
      <div id="tag_list" class="tags"></div>
    </div>

    <div class="nav-row">
      <button id="btn_prev" class="btn-ghost" onclick="go(-1)"></button>
      <button id="btn_next" class="btn-primary" onclick="go(1)"></button>
    </div>
  </div>

  <div id="view_done" class="card hidden">
    <h2 id="done_title" style="margin-top:0;"></h2>
    <p id="done_desc" class="muted"></p>
    <div style="display:flex;gap:10px;flex-wrap:wrap;margin:12px 0;">
      <button id="btn_submit_hook" class="btn-primary hidden" onclick="postWebhook()"></button>
      <button id="btn_dl" class="btn-primary" onclick="downloadJson()"></button>
      <button id="btn_cp" class="btn-ghost" onclick="copyJson()"></button>
    </div>
    <p id="submit_msg" class="muted"></p>
    <textarea id="raw_json" readonly></textarea>
  </div>
</div>

<script>
const RAW_TRIALS = {trials_json};
const MIN_LISTEN_SEC = {float(min_listen_sec):.2f};
const SUBMIT_URL = {json.dumps(submit_url)};

const I18N = {{
  en: {{
    q_fmt: "Pair {{i}} / {{n}}",
    listen_need: "Listen to both A & B for at least {{s}}s to unlock voting",
    listen_ok: "Both listened · Ready to vote",
    prompt: "In gaming voice chat, which clip sounds more natural / pleasant like a real person?",
    sub: "Equal loudness applied automatically (-22 dBFS). Focus on human naturalness, clarity & lack of robotic noise.",
    sample_a: "Voice A", sample_b: "Voice B",
    wait_s: "Need {{r}}s", heard: "Heard ✓",
    vote_a: "Voice A is Better", vote_tie: "Tie / Similar", vote_b: "Voice B is Better",
    reason_q: "Main flaw in the worse clip (optional, multi-select):",
    tags: [["robotic","Robotic / Metallic"],["muffled","Muffled / Low-Fi"],["omissions","Mumbling / Dropped Words"],["source_leak","Original Voice Bleed / Pitch Break"],["noise_glitch","Keyboard / Noise Artifacts"]],
    prev: "← Previous", next: "Next →", finish: "Finish & Export",
    done_t: "Thank you for completing the blind listening test!",
    done_d: "Download the result JSON file (or click Submit) and send it back to the organizer.",
    dl_btn: "Download Result (.json)", cp_btn: "Copy Result Code", post_btn: "Submit Online",
    copied: "Copied to clipboard!", post_ok: "Submitted successfully!", post_err: "Submit failed, please download the JSON instead: "
  }},
  ru: {{
    q_fmt: "Пара {{i}} из {{n}}",
    listen_need: "Прослушайте оба варианта минимум {{s}} сек., чтобы проголосовать",
    listen_ok: "Прослушано · Можно голосовать",
    prompt: "В игровом голосовом чате какой вариант звучит естественнее и ближе к живому человеку?",
    sub: "Громкость выровнена (-22 dBFS). Оценивайте естественность, разборчивость речи и отсутствие роботизации.",
    sample_a: "Голос A", sample_b: "Голос B",
    wait_s: "Ещё {{r}}с", heard: "Прослушано ✓",
    vote_a: "Голос A лучше", vote_tie: "Ничья / Похожи", vote_b: "Голос B лучше",
    reason_q: "Главная проблема более слабого варианта (необязательно):",
    tags: [["robotic","Робот / Металлический призвук"],["muffled","Глухой звук (как из бочки)"],["omissions","Проглатывание слов / Нечётко"],["source_leak","Пробивается исходный голос"],["noise_glitch","Артефакты от клавиатуры / Шум"]],
    prev: "← Назад", next: "Далее →", finish: "Завершить",
    done_t: "Спасибо! Слепое тестирование завершено",
    done_d: "Скачайте JSON-файл с ответами и отправьте организатору.",
    dl_btn: "Скачать результат (.json)", cp_btn: "Скопировать код", post_btn: "Отправить ответы",
    copied: "Скопировано в буфер!", post_ok: "Ответы успешно отправлены!", post_err: "Ошибка отправки — скачайте JSON-файл вручную: "
  }},
  pt: {{
    q_fmt: "Par {{i}} / {{n}}",
    listen_need: "Ouça os dois áudios por pelo menos {{s}}s para liberar o voto",
    listen_ok: "Ambos ouvidos · Pode votar",
    prompt: "No chat de voz do jogo, qual áudio soa mais natural e parecido com uma pessoa real?",
    sub: "Volume normalizado (-22 dBFS). Avalie naturalidade, clareza e ausência de voz robótica.",
    sample_a: "Voz A", sample_b: "Voz B",
    wait_s: "Falta {{r}}s", heard: "Ouvido ✓",
    vote_a: "Voz A é Melhor", vote_tie: "Empate / Parecido", vote_b: "Voz B é Melhor",
    reason_q: "Principal defeito no pior áudio (opcional):",
    tags: [["robotic","Voz robótica / metálica"],["muffled","Som abafado"],["omissions","Engolindo palavras / confuso"],["source_leak","Vazando voz original / quebra de tom"],["noise_glitch","Ruído de teclado / estalos"]],
    prev: "← Anterior", next: "Próxima →", finish: "Finalizar",
    done_t: "Obrigado por concluir o teste duplo-cego!",
    done_d: "Baixe o arquivo JSON de resultado e envie para o organizador.",
    dl_btn: "Baixar Resultado (.json)", cp_btn: "Copiar Código", post_btn: "Enviar Respostas",
    copied: "Copiado!", post_ok: "Enviado com sucesso!", post_err: "Falha no envio — baixe o JSON manualmente: "
  }},
  zh: {{
    q_fmt: "第 {{i}} / {{n}} 题",
    listen_need: "请先试听 A 和 B 各满 {{s}} 秒即可解锁投票",
    listen_ok: "已听满要求 · 请投票",
    prompt: "如果在游戏开黑语音里听到这两段声音，哪一个更像真人、听起来更舒服？",
    sub: "已自动等响度对齐（-22 dBFS）。请重点对比真人自然度、咬字清晰度与有无电音杂音。",
    sample_a: "神秘声音 A", sample_b: "神秘声音 B",
    wait_s: "还需 {{r}}s", heard: "已听够 ✓",
    vote_a: "声音 A 更好", vote_tie: "差不多 / 平手", vote_b: "声音 B 更好",
    reason_q: "较差那一段的主要问题（可多选，选填）：",
    tags: [["robotic","机械电音感"],["muffled","声音发闷"],["omissions","吞字 / 听不清"],["source_leak","破功 / 漏出原本男声"],["noise_glitch","键盘杂音 / 爆音怪叫"]],
    prev: "← 上一题", next: "下一题 →", finish: "完成并导出结果",
    done_t: "感谢完成双盲盲听测试！",
    done_d: "请下载结果 JSON 文件（或点击提交）发回给测试发起人即可。",
    dl_btn: "下载投票结果 (.json)", cp_btn: "复制结果文本", post_btn: "在线提交结果",
    copied: "已复制到剪贴板！", post_ok: "提交成功！", post_err: "在线提交失败，请改为下载 JSON 发送："
  }}
}};

let lang = {json.dumps(default_lang)} in I18N ? {json.dumps(default_lang)} : "en";
document.getElementById("lang_sel").value = lang;

function shuffle(arr) {{
  const a = arr.slice();
  for (let i = a.length - 1; i > 0; i--) {{
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }}
  return a;
}}

// Randomize trial presentation order & L/R assignment uniquely per participant
const PID = "p_" + Math.random().toString(36).slice(2, 10);
const QUIZ = shuffle(RAW_TRIALS).map(t => {{
  const swap = Math.random() < 0.5;
  return {{
    trial_id: t.trial_id,
    left_src: swap ? t.b_audio : t.a_audio,
    right_src: swap ? t.a_audio : t.b_audio,
    swapped: swap,
    heard_L: 0, heard_R: 0,
    vote: null, tags: []
  }};
}});
let idx = 0;

function trackPlayback(aud, side) {{
  let lastT = null;
  aud.addEventListener("timeupdate", () => {{
    if (!aud.paused && lastT !== null) {{
      const dt = Math.max(0, Math.min(1.0, aud.currentTime - lastT));
      QUIZ[idx][side === "L" ? "heard_L" : "heard_R"] += dt;
      syncGate();
    }}
    lastT = aud.currentTime;
  }});
  aud.addEventListener("play", () => {{
    lastT = aud.currentTime;
    const other = document.getElementById(side === "L" ? "aud_R" : "aud_L");
    if (!other.paused) other.pause();
  }});
  aud.addEventListener("pause", () => {{ lastT = null; }});
}}
trackPlayback(document.getElementById("aud_L"), "L");
trackPlayback(document.getElementById("aud_R"), "R");

function setLang(l) {{
  lang = l in I18N ? l : "en";
  render();
}}

function syncGate() {{
  const q = QUIZ[idx];
  const T = I18N[lang];
  const rL = Math.max(0, Math.ceil(MIN_LISTEN_SEC - q.heard_L));
  const rR = Math.max(0, Math.ceil(MIN_LISTEN_SEC - q.heard_R));
  const okL = q.heard_L >= MIN_LISTEN_SEC;
  const okR = q.heard_R >= MIN_LISTEN_SEC;

  document.getElementById("box_L").className = "sample-box" + (okL ? " heard" : "");
  document.getElementById("box_R").className = "sample-box" + (okR ? " heard" : "");
  const sL = document.getElementById("st_L");
  const sR = document.getElementById("st_R");
  sL.textContent = okL ? T.heard : T.wait_s.replace("{{r}}", rL);
  sR.textContent = okR ? T.heard : T.wait_s.replace("{{r}}", rR);
  sL.className = "badge" + (okL ? " ok" : "");
  sR.className = "badge" + (okR ? " ok" : "");

  const unlocked = okL && okR;
  document.getElementById("q_hint").textContent = unlocked ? T.listen_ok : T.listen_need.replace("{{s}}", MIN_LISTEN_SEC);
  ["btn_vL", "btn_vT", "btn_vR"].forEach(id => document.getElementById(id).disabled = !unlocked);
  document.getElementById("btn_next").disabled = !q.vote;
}}

function pickVote(v) {{
  QUIZ[idx].vote = v;
  renderButtons();
}}

function toggleTag(code) {{
  const tags = QUIZ[idx].tags;
  const pos = tags.indexOf(code);
  if (pos >= 0) tags.splice(pos, 1); else tags.push(code);
  renderTags();
}}

function renderButtons() {{
  const q = QUIZ[idx];
  document.getElementById("btn_vL").className = "vote-btn" + (q.vote === "L" ? " active" : "");
  document.getElementById("btn_vT").className = "vote-btn" + (q.vote === "TIE" ? " active" : "");
  document.getElementById("btn_vR").className = "vote-btn" + (q.vote === "R" ? " active" : "");
  document.getElementById("btn_next").disabled = !q.vote;
}}

function renderTags() {{
  const T = I18N[lang];
  const cur = new Set(QUIZ[idx].tags);
  const el = document.getElementById("tag_list");
  el.innerHTML = "";
  for (const [code, label] of T.tags) {{
    const span = document.createElement("span");
    span.className = "tag" + (cur.has(code) ? " active" : "");
    span.textContent = label;
    span.onclick = () => toggleTag(code);
    el.appendChild(span);
  }}
}}

function render() {{
  const T = I18N[lang];
  const q = QUIZ[idx];
  document.getElementById("prog_fill").style.width = `${{Math.round(((idx + 1) / QUIZ.length) * 100)}}%`;
  document.getElementById("q_counter").textContent = T.q_fmt.replace("{{i}}", idx + 1).replace("{{n}}", QUIZ.length);
  document.getElementById("q_prompt").textContent = T.prompt;
  document.getElementById("q_sub").textContent = T.sub;
  document.getElementById("lbl_a").textContent = T.sample_a;
  document.getElementById("lbl_b").textContent = T.sample_b;
  document.getElementById("btn_vL").textContent = T.vote_a;
  document.getElementById("btn_vT").textContent = T.vote_tie;
  document.getElementById("btn_vR").textContent = T.vote_b;
  document.getElementById("lbl_reason").textContent = T.reason_q;
  document.getElementById("btn_prev").textContent = T.prev;
  document.getElementById("btn_prev").disabled = idx === 0;
  document.getElementById("btn_next").textContent = idx === QUIZ.length - 1 ? T.finish : T.next;

  const audL = document.getElementById("aud_L");
  const audR = document.getElementById("aud_R");
  if (audL.getAttribute("src") !== q.left_src) {{ audL.setAttribute("src", q.left_src); audL.load(); }}
  if (audR.getAttribute("src") !== q.right_src) {{ audR.setAttribute("src", q.right_src); audR.load(); }}
  renderButtons();
  renderTags();
  syncGate();
}}

function buildPayload() {{
  return {{
    participant_id: PID,
    ui_language: lang,
    submitted_at: new Date().toISOString(),
    answers: QUIZ.map(q => ({{
      trial_id: q.trial_id,
      swapped: q.swapped,
      vote: q.vote,
      reasons: q.tags,
      heard_left_sec: Number(q.heard_L.toFixed(1)),
      heard_right_sec: Number(q.heard_R.toFixed(1))
    }}))
  }};
}}

function go(step) {{
  document.getElementById("aud_L").pause();
  document.getElementById("aud_R").pause();
  if (idx + step < 0) return;
  if (idx + step >= QUIZ.length) {{
    document.getElementById("view_quiz").classList.add("hidden");
    document.getElementById("view_done").classList.remove("hidden");
    const T = I18N[lang];
    document.getElementById("done_title").textContent = T.done_t;
    document.getElementById("done_desc").textContent = T.done_d;
    document.getElementById("btn_dl").textContent = T.dl_btn;
    document.getElementById("btn_cp").textContent = T.cp_btn;
    if (SUBMIT_URL) {{
      const sb = document.getElementById("btn_submit_hook");
      sb.textContent = T.post_btn;
      sb.classList.remove("hidden");
    }}
    document.getElementById("raw_json").value = JSON.stringify(buildPayload(), null, 2);
    return;
  }}
  idx += step;
  render();
}}

function downloadJson() {{
  const blob = new Blob([JSON.stringify(buildPayload(), null, 2)], {{ type: "application/json" }});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `votes_${{PID}}.json`;
  a.click();
}}

function copyJson() {{
  navigator.clipboard.writeText(document.getElementById("raw_json").value);
  document.getElementById("submit_msg").textContent = I18N[lang].copied;
}}

async function postWebhook() {{
  if (!SUBMIT_URL) return;
  const T = I18N[lang];
  try {{
    const res = await fetch(SUBMIT_URL, {{
      method: "POST",
      headers: {{ "Content-Type": "application/json" }},
      body: JSON.stringify(buildPayload())
    }});
    if (!res.ok) throw new Error("HTTP " + res.status);
    document.getElementById("submit_msg").textContent = T.post_ok;
  }} catch (e) {{
    document.getElementById("submit_msg").textContent = T.post_err + e.message;
  }}
}}

render();
</script>
</body>
</html>
"""


def export_blind_web_bundle(
    systems: List[Tuple[str, str | Path]],
    out_dir: str | Path,
    title: str = "Gaming Voice Quality Blind Test",
    default_lang: str = "en",
    source_dir: Optional[str | Path] = None,
    max_pairs: int = 8,
    min_listen_sec: float = 3.0,
    submit_url: str = "",
    seed: int = 42,
    *,
    include_aa_control: bool = False,
) -> Dict[str, Any]:
    """Generate a static zero-backend H5 double-blind test bundle (`site/`) + private `answer_key.json`."""
    if len(systems) < 2:
        raise ValueError("Provide at least 2 systems to generate A/B blind pairs.")

    rng = random.Random(seed)
    out_root = Path(out_dir).resolve()
    site_dir = out_root / "site"
    audio_dir = site_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    sys_maps = [(name, _index_audio_files(Path(folder).resolve())) for name, folder in systems]
    common_stems = sorted(set.intersection(*(set(m.keys()) for _, m in sys_maps)))
    if not common_stems:
        raise ValueError("No matching clip stems found across the provided system directories.")

    if len(common_stems) > max_pairs:
        idxs = np.linspace(0, len(common_stems) - 1, max_pairs, dtype=int)
        chosen_stems = [common_stems[i] for i in idxs]
    else:
        chosen_stems = common_stems

    public_trials: List[Dict[str, Any]] = []
    answer_key_trials: List[Dict[str, Any]] = []
    t_counter = 0

    for i in range(len(sys_maps)):
        for j in range(i + 1, len(sys_maps)):
            sys_a, map_a = sys_maps[i]
            sys_b, map_b = sys_maps[j]
            for stem in chosen_stems:
                t_counter += 1
                tid = f"t{t_counter:03d}"
                pa, pb = map_a[stem], map_b[stem]
                wa = _normalize_to_target_rms(_load_24k_mono(pa, sr=24000), sr=24000, target_db=-22.0)
                wb = _normalize_to_target_rms(_load_24k_mono(pb, sr=24000), sr=24000, target_db=-22.0)

                tok_a = f"{tid}_{rng.randint(100000, 999999)}"
                tok_b = f"{tid}_{rng.randint(100000, 999999)}"
                fn_a = _write_web_audio(wa, 24000, audio_dir / tok_a)
                fn_b = _write_web_audio(wb, 24000, audio_dir / tok_b)

                public_trials.append({"trial_id": tid, "a_audio": f"audio/{fn_a}", "b_audio": f"audio/{fn_b}"})
                answer_key_trials.append(
                    {
                        "trial_id": tid,
                        "is_anchor": False,
                        "expected": None,
                        "stem": stem,
                        "sys_a": sys_a,
                        "sys_b": sys_b,
                        "a_path": str(pa),
                        "b_path": str(pb),
                    }
                )

    # Inject 1 automatic spam-filter quality-control anchor trial (clean speech vs 2kHz muffled/buzzy anchor)
    anchor_stem = chosen_stems[0]
    anchor_src_path: Optional[Path] = None
    if source_dir:
        smap = _index_audio_files(Path(source_dir).resolve())
        anchor_src_path = smap.get(anchor_stem) or (next(iter(smap.values()), None))
    if anchor_src_path is None:
        anchor_src_path = sys_maps[0][1][anchor_stem]

    clean_anchor = _normalize_to_target_rms(_load_24k_mono(anchor_src_path, sr=24000), sr=24000, target_db=-22.0)
    bad_anchor = _make_anchor_degraded(clean_anchor, sr=24000)
    tid_anc = "t_anchor_01"
    fn_anc_ok = _write_web_audio(clean_anchor, 24000, audio_dir / f"anc_{rng.randint(100000, 999999)}")
    fn_anc_bad = _write_web_audio(bad_anchor, 24000, audio_dir / f"anc_{rng.randint(100000, 999999)}")

    public_trials.append({"trial_id": tid_anc, "a_audio": f"audio/{fn_anc_ok}", "b_audio": f"audio/{fn_anc_bad}"})
    answer_key_trials.append(
        {
            "trial_id": tid_anc,
            "is_anchor": True,
            "expected": "A",
            "stem": anchor_stem,
            "sys_a": "__anchor_clean__",
            "sys_b": "__anchor_degraded__",
            "a_path": str(anchor_src_path),
            "b_path": "",
        }
    )

    anchor_count = 1
    if include_aa_control:
        tid_aa = "t_anchor_aa"
        public_trials.append({"trial_id": tid_aa, "a_audio": f"audio/{fn_anc_ok}", "b_audio": f"audio/{fn_anc_ok}"})
        answer_key_trials.append(
            {
                "trial_id": tid_aa,
                "is_anchor": True,
                "anchor_kind": "aa_identical",
                "expected": "TIE",
                "stem": anchor_stem,
                "sys_a": "__anchor_aa__",
                "sys_b": "__anchor_aa__",
                "a_path": str(anchor_src_path),
                "b_path": str(anchor_src_path),
            }
        )
        anchor_count += 1

    html = _render_html(
        title=title,
        trials_json=json.dumps(public_trials, ensure_ascii=False),
        default_lang=default_lang,
        min_listen_sec=min_listen_sec,
        submit_url=submit_url,
    )
    html_path = site_dir / "index.html"
    html_path.write_text(html, encoding="utf-8")

    key_path = out_root / "answer_key.json"
    with open(key_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "title": title,
                "systems": [n for n, _ in systems],
                "trials": answer_key_trials,
            },
            f,
            ensure_ascii=False,
            indent=2,
        )

    return {
        "site_dir": str(site_dir),
        "index_html": str(html_path),
        "answer_key_json": str(key_path),
        "real_trials": len(answer_key_trials) - anchor_count,
        "anchor_trials": anchor_count,
    }


def _decode_raw_vote(raw_vote: str, swapped: bool) -> str:
    v = (raw_vote or "").strip().upper()
    if v == "TIE":
        return "TIE"
    if v == "L":
        return "B" if swapped else "A"
    if v == "R":
        return "A" if swapped else "B"
    if v in ("A", "B"):
        return v
    return "TIE"


def _extract_raw_slot(raw_vote: str, swapped: bool) -> str:
    v = (raw_vote or "").strip().upper()
    if v in ("L", "R"):
        return v
    if v == "TIE":
        return "TIE"
    if v == "A":
        return "R" if swapped else "L"
    if v == "B":
        return "L" if swapped else "R"
    return "TIE"


def _extract_signed_preference(ans: Dict[str, Any], winner: str) -> float:
    sa = ans.get("score_a")
    sb = ans.get("score_b")
    if sa is not None and sb is not None:
        try:
            fa = float(sa)
            fb = float(sb)
            if np.isfinite(fa) and np.isfinite(fb):
                return fb - fa
        except (TypeError, ValueError):
            pass
    if winner == "B":
        return 1.0
    if winner == "A":
        return -1.0
    return 0.0


def _load_response_payloads(responses_path: Path) -> List[Dict[str, Any]]:
    skip_names = {"answer_key.json", "blind_analysis.json", "arbitration_queue.json"}
    files = [responses_path] if responses_path.is_file() else sorted(responses_path.rglob("*.json"))
    payloads: List[Dict[str, Any]] = []
    for fp in files:
        if fp.name in skip_names:
            continue
        try:
            obj = json.loads(fp.read_text(encoding="utf-8-sig"))
        except Exception:
            continue
        if isinstance(obj, list):
            payloads.extend(x for x in obj if isinstance(x, dict) and "answers" in x)
        elif isinstance(obj, dict) and "answers" in obj:
            payloads.append(obj)
    return payloads


def analyze_blind_responses(
    key_path: str | Path,
    responses_path: str | Path,
    out_dir: Optional[str | Path] = None,
) -> Dict[str, Any]:
    """Filter spam by anchor trial, run exact binomial tests, and export `calibrate.py`-ready CSV."""
    key_obj = json.loads(Path(key_path).read_text(encoding="utf-8"))
    trial_map = {t["trial_id"]: t for t in key_obj["trials"]}
    payloads = _load_response_payloads(Path(responses_path))
    if not payloads:
        raise ValueError(f"No valid response JSON payloads found under {responses_path}")

    anchor_ids = [tid for tid, t in trial_map.items() if t.get("is_anchor")]
    valid_participants: List[Dict[str, Any]] = []
    filtered_spam = 0
    lang_counts: Counter[str] = Counter()

    for p in payloads:
        ans_by_id = {str(a.get("trial_id")): a for a in p.get("answers", [])}
        anchor_ok = True
        for aid in anchor_ids:
            if aid not in ans_by_id:
                anchor_ok = False
                break
            decoded = _decode_raw_vote(str(ans_by_id[aid].get("vote")), bool(ans_by_id[aid].get("swapped")))
            if decoded != trial_map[aid]["expected"]:
                anchor_ok = False
                break
        if not anchor_ok:
            filtered_spam += 1
            continue
        valid_participants.append(p)
        lang_counts[str(p.get("ui_language", "unknown"))] += 1

    pair_stats: Dict[Tuple[str, str], Dict[str, Any]] = defaultdict(
        lambda: {"a_wins": 0, "b_wins": 0, "ties": 0, "a_flaws": Counter(), "b_flaws": Counter()}
    )
    calib_votes: List[Tuple[str, str, str]] = []
    elo_votes: List[Tuple[str, str, str]] = []
    lang_pair_stats: Dict[str, Dict[Tuple[str, str], Dict[str, int]]] = defaultdict(
        lambda: defaultdict(lambda: {"a_wins": 0, "b_wins": 0, "ties": 0})
    )
    lang_calib_votes: Dict[str, List[Tuple[str, str, str]]] = defaultdict(list)
    trial_votes: Dict[str, List[str]] = defaultdict(list)
    trial_votes_by_rater: Dict[str, Dict[str, str]] = defaultdict(dict)
    rater_records: List[Dict[str, Any]] = []

    for p_idx, p in enumerate(valid_participants):
        r_lang = str(p.get("ui_language", "unknown") or "unknown").lower()
        pid = str(p.get("participant_id") or f"rater_{p_idx + 1:02d}")
        r_votes_by_trial: Dict[str, str] = {}
        r_signed_by_trial: Dict[str, float] = {}
        r_pair: Dict[Tuple[str, str], Dict[str, int]] = defaultdict(lambda: {"a_wins": 0, "b_wins": 0, "ties": 0})
        r_a = r_b = r_t = 0
        raw_l = raw_r = raw_tie = 0
        for ans in p.get("answers", []):
            tid = str(ans.get("trial_id"))
            tmeta = trial_map.get(tid)
            if not tmeta or tmeta.get("is_anchor"):
                continue
            raw_vote_str = str(ans.get("vote"))
            swapped_flag = bool(ans.get("swapped"))
            winner = _decode_raw_vote(raw_vote_str, swapped_flag)
            slot = _extract_raw_slot(raw_vote_str, swapped_flag)
            if slot == "L":
                raw_l += 1
            elif slot == "R":
                raw_r += 1
            else:
                raw_tie += 1
            signed_pref = _extract_signed_preference(ans, winner)
            sa, sb = tmeta["sys_a"], tmeta["sys_b"]
            st = pair_stats[(sa, sb)]
            lst = lang_pair_stats[r_lang][(sa, sb)]
            rst_p = r_pair[(sa, sb)]
            reasons = [str(r) for r in (ans.get("reasons") or []) if r]
            if winner == "A":
                st["a_wins"] += 1
                st["b_flaws"].update(reasons)
                lst["a_wins"] += 1
                rst_p["a_wins"] += 1
                r_a += 1
            elif winner == "B":
                st["b_wins"] += 1
                st["a_flaws"].update(reasons)
                lst["b_wins"] += 1
                rst_p["b_wins"] += 1
                r_b += 1
            else:
                st["ties"] += 1
                lst["ties"] += 1
                rst_p["ties"] += 1
                r_t += 1

            trial_votes[tid].append(winner)
            trial_votes_by_rater[tid][pid] = winner
            r_votes_by_trial[tid] = winner
            r_signed_by_trial[tid] = signed_pref
            calib_votes.append((tmeta["a_path"], tmeta["b_path"], winner))
            elo_votes.append((sa, sb, winner))
            lang_calib_votes[r_lang].append((tmeta["a_path"], tmeta["b_path"], winner))

        total_r_votes = r_a + r_b + r_t
        signed_vals = list(r_signed_by_trial.values())
        median_signed_bias = round(float(np.median(signed_vals)), 4) if signed_vals else 0.0
        raw_decisive = raw_l + raw_r
        raw_slot_bias_rate = round(raw_l / float(raw_decisive) * 100.0, 1) if raw_decisive > 0 else 50.0
        tie_rate_pct = round(r_t / float(max(1, total_r_votes)) * 100.0, 1)

        rater_records.append({
            "participant_id": pid,
            "ui_language": r_lang,
            "a_wins": r_a,
            "b_wins": r_b,
            "ties": r_t,
            "total_votes": total_r_votes,
            "a_win_rate_pct": round(r_a / max(1, r_a + r_b) * 100.0, 1) if (r_a + r_b) > 0 else 50.0,
            "raw_left_clicks": raw_l,
            "raw_right_clicks": raw_r,
            "raw_slot_bias_rate": raw_slot_bias_rate,
            "tie_rate_pct": tie_rate_pct,
            "median_signed_bias": median_signed_bias,
            "pair_win_rates": {
                f"{psa} vs {psb}": round(pst["a_wins"] / max(1, pst["a_wins"] + pst["b_wins"]) * 100.0, 1)
                for (psa, psb), pst in sorted(r_pair.items())
            },
            "_votes_by_trial": r_votes_by_trial,
            "_signed_by_trial": r_signed_by_trial,
        })

    # Compute ordinal Gwet's AC2 (immune to Fleiss prevalence paradox), Krippendorff's alpha & Fleiss' Kappa
    shared_tids = sorted(tid for tid, vs in trial_votes.items() if len(vs) >= 2)
    fleiss_kappa: Optional[float] = None
    gwet_ac2: Optional[float] = None
    krippendorff_alpha: Optional[float] = None
    inter_rater_agreement_pct: Optional[float] = None
    agreement_level = "insufficient_raters"
    majority_choice: Dict[str, str] = {}

    if shared_tids:
        cats = ("A", "TIE", "B")
        # Ordinal weight matrix w_{k,l} = 1 - (k-l)^2 / 4 (A=0, TIE=1, B=2)
        ord_idx = {"A": 0, "TIE": 1, "B": 2}
        ord_w = np.array([
            [1.0, 0.75, 0.0],
            [0.75, 1.0, 0.75],
            [0.0, 0.75, 1.0],
        ], dtype=np.float64)
        cat_totals = Counter()
        p_is: List[float] = []
        p_ord_is: List[float] = []
        maj_ratios: List[float] = []
        total_ratings = 0
        # For Krippendorff's ordinal alpha
        do_num = 0.0
        n_pair_total = 0.0
        for tid in shared_tids:
            # Deduplicate per-participant if caller replayed any trial multiple times
            vs = trial_votes[tid]
            n_i = len(vs)
            c_i = Counter(vs)
            total_ratings += n_i
            for c in cats:
                cat_totals[c] += c_i[c]
            p_i = sum(c_i[c] * (c_i[c] - 1) for c in cats) / float(n_i * (n_i - 1))
            p_is.append(p_i)
            # Observed weighted agreement per trial
            agree_w_sum = 0.0
            for c1 in cats:
                for c2 in cats:
                    if c_i[c1] == 0 or c_i[c2] == 0:
                        continue
                    cnt_pair = (c_i[c1] * (c_i[c1] - 1)) if c1 == c2 else (c_i[c1] * c_i[c2])
                    agree_w_sum += ord_w[ord_idx[c1], ord_idx[c2]] * cnt_pair
                    if c1 != c2:
                        do_num += (1.0 - ord_w[ord_idx[c1], ord_idx[c2]]) * cnt_pair
            n_pair_total += float(n_i * (n_i - 1))
            p_ord_is.append(agree_w_sum / float(n_i * (n_i - 1)))
            top_cat, top_cnt = sorted(c_i.items(), key=lambda x: (-x[1], x[0]))[0]
            majority_choice[tid] = top_cat
            maj_ratios.append(top_cnt / float(n_i))

        p_bar = float(np.mean(p_is))
        p_ord_bar = float(np.mean(p_ord_is))
        p_vec = np.array([cat_totals[c] / float(total_ratings) for c in cats], dtype=np.float64)
        p_e = float(np.sum(p_vec ** 2))
        if 1.0 - p_e < 1e-12:
            kappa_val = 1.0 if p_bar >= 1.0 - 1e-12 else 0.0
        else:
            kappa_val = (p_bar - p_e) / (1.0 - p_e)
        fleiss_kappa = round(float(kappa_val), 4)

        # Gwet's AC2: quadratic ordinal weights with chance agreement e_ac2 = T_w * sum_k p_k (1 - p_k) / (q*(q-1))
        # Normalized constant T_w = sum(ord_w) / q^2 = (1 + 0.75 + 0 + ...)/9
        q = 3.0
        sum_w = float(np.sum(ord_w))
        p_e_ac2 = (sum_w / (q * (q - 1.0))) * float(np.sum(p_vec * (1.0 - p_vec)))
        ac2_val = 1.0 if (1.0 - p_e_ac2 < 1e-12) else (p_ord_bar - p_e_ac2) / (1.0 - p_e_ac2)
        gwet_ac2 = round(float(np.clip(ac2_val, -1.0, 1.0)), 4)

        # Ordinal Krippendorff's alpha
        de_exp = 0.0
        for idx1 in range(3):
            for idx2 in range(3):
                de_exp += (1.0 - ord_w[idx1, idx2]) * float(cat_totals[cats[idx1]]) * float(cat_totals[cats[idx2]])
        de_denom = float(total_ratings * max(1, total_ratings - 1))
        d_o = do_num / max(1.0, n_pair_total)
        d_e = de_exp / max(1.0, de_denom)
        alpha_val = 1.0 if d_e < 1e-12 else (1.0 - d_o / d_e)
        krippendorff_alpha = round(float(np.clip(alpha_val, -1.0, 1.0)), 4)

        inter_rater_agreement_pct = round(float(np.mean(maj_ratios)) * 100.0, 2)

        rel_primary = gwet_ac2
        if rel_primary >= 0.61:
            agreement_level = "substantial"
        elif rel_primary >= 0.41:
            agreement_level = "moderate"
        elif rel_primary >= 0.21:
            agreement_level = "fair"
        else:
            agreement_level = "poor_split"

    signed_maps = {rec["participant_id"]: rec["_signed_by_trial"] for rec in rater_records}
    bias_maps = {rec["participant_id"]: rec["median_signed_bias"] for rec in rater_records}

    per_rater_summaries: List[Dict[str, Any]] = []
    flagged_raters = 0
    for rec in sorted(rater_records, key=lambda x: x["participant_id"]):
        vbt = rec.pop("_votes_by_trial")
        sbt = rec.pop("_signed_by_trial")
        pid_here = rec["participant_id"]
        b_i = bias_maps[pid_here]
        shared_here = [tid for tid in shared_tids if tid in vbt]
        if shared_here:
            agree_cnt = sum(1 for tid in shared_here if vbt[tid] == majority_choice[tid])
            rec["majority_alignment_pct"] = round(agree_cnt / float(len(shared_here)) * 100.0, 1)
        else:
            rec["majority_alignment_pct"] = None

        disagreements: List[float] = []
        for other_pid, other_sbt in signed_maps.items():
            if other_pid == pid_here:
                continue
            b_j = bias_maps[other_pid]
            for tid, v_i in sbt.items():
                if tid in other_sbt:
                    disagreements.append(abs((v_i - b_i) - (other_sbt[tid] - b_j)))
        centered_disagreement_mean = round(float(np.mean(disagreements)), 4) if disagreements else None
        rec["centered_disagreement_mean"] = centered_disagreement_mean

        bias_flags: List[str] = []
        if (rec["raw_left_clicks"] + rec["raw_right_clicks"]) >= 6 and abs(rec["raw_slot_bias_rate"] - 50.0) >= 35.0:
            bias_flags.append("slot_position_bias")
        if rec["total_votes"] >= 6 and rec["tie_rate_pct"] >= 65.0:
            bias_flags.append("excessive_tie")
        if centered_disagreement_mean is not None and len(shared_here) >= 3 and centered_disagreement_mean > 1.0:
            bias_flags.append("high_panel_disagreement")
        if bias_flags:
            flagged_raters += 1
        rec["bias_flags"] = bias_flags
        per_rater_summaries.append(rec)

    # VoiceJudge §3.4 asymmetric trial-level QC classification (deduplicated per rater)
    gold_eval_rows: List[List[Any]] = []
    train_cleaned_rows: List[List[Any]] = []
    arbitration_queue: List[Dict[str, Any]] = []
    gold_eval_count = 0
    train_only_count = 0
    needs_arbitration_count = 0
    dropped_tie_count = 0
    dropped_conflict_tie_count = 0

    for tid in sorted(trial_votes_by_rater.keys()):
        tmeta = trial_map.get(tid)
        if not tmeta or tmeta.get("is_anchor"):
            continue
        rater_map = trial_votes_by_rater[tid]
        counts = Counter(rater_map.values())
        n_a = int(counts.get("A", 0))
        n_b = int(counts.get("B", 0))
        n_tie = int(counts.get("TIE", 0))
        n_total = n_a + n_b + n_tie
        if n_total == 0:
            continue

        if (n_tie == 0 and ((n_a >= 2 and n_b == 0) or (n_b >= 2 and n_a == 0))) or (
            n_total >= 3 and max(n_a, n_b) >= 2 and n_a != n_b and (max(n_a, n_b) / float(n_total)) >= (2.0 / 3.0 - 1e-9)
        ):
            w_tier = "A" if n_a > n_b else "B"
            gold_eval_count += 1
            gold_eval_rows.append([
                tmeta["a_path"], tmeta["b_path"], w_tier, tid,
                tmeta["sys_a"], tmeta["sys_b"], "gold_eval", n_a, n_b, n_tie,
                str(tmeta.get("stem", "") or ""),
            ])
            train_cleaned_rows.append([
                tmeta["a_path"], tmeta["b_path"], w_tier, tid,
                tmeta["sys_a"], tmeta["sys_b"], "gold_eval", 1.0, n_a, n_b, n_tie,
                str(tmeta.get("stem", "") or ""),
            ])
        elif (n_a >= 1 and n_b == 0) or (n_b >= 1 and n_a == 0):
            w_tier = "A" if n_a > 0 else "B"
            train_only_count += 1
            train_cleaned_rows.append([
                tmeta["a_path"], tmeta["b_path"], w_tier, tid,
                tmeta["sys_a"], tmeta["sys_b"], "train_only", 0.5, n_a, n_b, n_tie,
                str(tmeta.get("stem", "") or ""),
            ])
        elif n_a == 1 and n_b == 1 and n_tie >= 1:
            dropped_conflict_tie_count += 1
        elif n_a >= 1 and n_b >= 1:
            needs_arbitration_count += 1
            arbitration_queue.append({
                "trial_id": tid,
                "sys_a": tmeta["sys_a"],
                "sys_b": tmeta["sys_b"],
                "stem": tmeta.get("stem", ""),
                "a_path": tmeta["a_path"],
                "b_path": tmeta["b_path"],
                "votes_a": n_a,
                "votes_b": n_b,
                "votes_tie": n_tie,
                "raters": dict(sorted(rater_map.items())),
                "reason": "opposing_decisive_conflict",
            })
        else:
            dropped_tie_count += 1

    qc_summary = {
        "gold_eval_trials": gold_eval_count,
        "train_only_trials": train_only_count,
        "needs_arbitration_trials": needs_arbitration_count,
        "dropped_tie_trials": dropped_tie_count,
        "dropped_conflict_tie_trials": dropped_conflict_tie_count,
        "flagged_raters": flagged_raters,
    }

    from .human_aligner import fit_bradley_terry_elo

    bt_out = fit_bradley_terry_elo(elo_votes, n_bootstrap=100, seed=42)

    pair_summaries: List[Dict[str, Any]] = []
    for (sa, sb), st in sorted(pair_stats.items()):
        decisive = st["a_wins"] + st["b_wins"]
        if decisive > 0:
            bt = binomtest(st["a_wins"], decisive, p=0.5, alternative="two-sided")
            p_val = round(float(bt.pvalue), 6)
            win_rate_a = round(st["a_wins"] / decisive * 100.0, 2)
        else:
            p_val = 1.0
            win_rate_a = 50.0
        significant = bool(decisive >= 5 and p_val < 0.05)
        pair_summaries.append(
            {
                "sys_a": sa,
                "sys_b": sb,
                "a_wins": st["a_wins"],
                "b_wins": st["b_wins"],
                "ties": st["ties"],
                "decisive_votes": decisive,
                "a_win_rate_pct": win_rate_a,
                "p_value": p_val,
                "significant_p05": significant,
                "a_flaw_tags": dict(st["a_flaws"]),
                "b_flaw_tags": dict(st["b_flaws"]),
            }
        )

    out_root = Path(out_dir).resolve() if out_dir else Path(key_path).resolve().parent
    out_root.mkdir(parents=True, exist_ok=True)

    calib_csv = out_root / "blind_votes_for_calibrate.csv"
    with open(calib_csv, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["sample_a", "sample_b", "human_winner"])
        w.writerows(calib_votes)

    gold_eval_csv = out_root / "blind_votes_gold_eval.csv"
    with open(gold_eval_csv, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow([
            "sample_a", "sample_b", "human_winner", "trial_id",
            "sys_a", "sys_b", "consensus_tier", "votes_a", "votes_b", "votes_tie", "stem",
        ])
        w.writerows(gold_eval_rows)

    train_cleaned_csv = out_root / "blind_votes_train_cleaned.csv"
    with open(train_cleaned_csv, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow([
            "sample_a", "sample_b", "human_winner", "trial_id",
            "sys_a", "sys_b", "consensus_tier", "confidence_weight",
            "votes_a", "votes_b", "votes_tie", "stem",
        ])
        w.writerows(train_cleaned_rows)

    arbitration_queue_json = out_root / "arbitration_queue.json"
    arbitration_queue_json.write_text(
        json.dumps(arbitration_queue, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # Regional / per-language statistical summaries & per-region calibration CSVs
    per_language_summaries: Dict[str, List[Dict[str, Any]]] = {}
    regional_calib_csvs: Dict[str, str] = {}
    reg_dir = out_root / "regional_calib"
    for rl, p_dict in sorted(lang_pair_stats.items()):
        per_language_summaries[rl] = [
            {
                "sys_a": rsa,
                "sys_b": rsb,
                "a_wins": rst["a_wins"],
                "b_wins": rst["b_wins"],
                "ties": rst["ties"],
                "a_win_rate_pct": round(rst["a_wins"] / max(1, rst["a_wins"] + rst["b_wins"]) * 100.0, 1),
            }
            for (rsa, rsb), rst in sorted(p_dict.items())
        ]
        rv = lang_calib_votes.get(rl, [])
        if len(rv) >= 3:
            reg_dir.mkdir(parents=True, exist_ok=True)
            rc_path = reg_dir / f"blind_votes_{rl}.csv"
            with open(rc_path, "w", newline="", encoding="utf-8-sig") as rf:
                rw = csv.writer(rf)
                rw.writerow(["sample_a", "sample_b", "human_winner"])
                rw.writerows(rv)
            regional_calib_csvs[rl] = str(rc_path)

    kappa_str = f"**{fleiss_kappa:.4f}** (`{agreement_level}`)" if fleiss_kappa is not None else "N/A (< 2 raters)"
    ac2_str = f"**{gwet_ac2:.4f}**" if gwet_ac2 is not None else "N/A"
    alpha_str = f"**{krippendorff_alpha:.4f}**" if krippendorff_alpha is not None else "N/A"
    agree_str = f"**{inter_rater_agreement_pct:.1f}%**" if inter_rater_agreement_pct is not None else "N/A"
    report_lines = [
        f"# Double-Blind Human Listening Analysis — {key_obj.get('title', 'Voice Eval Lab')}",
        "",
        f"- Total Respondents: **{len(payloads)}** | Valid Passed Anchor: **{len(valid_participants)}** | Filtered Spam: **{filtered_spam}**",
        f"- Respondent Languages: `{dict(lang_counts)}`",
        f"- Total Real A/B Votes: **{len(calib_votes)}**",
        f"- Inter-Rater Reliability ({len(shared_tids)} shared trials): Gwet's AC2 {ac2_str} | Krippendorff's alpha {alpha_str} | Fleiss' Kappa {kappa_str} | Majority Agreement: {agree_str}",
        "",
    ]
    if agreement_level == "poor_split":
        report_lines.extend([
            "> **WARNING**: Inter-rater agreement is low (`Fleiss' Kappa < 0.21`), indicating strong rater disagreement. Inspect per-rater win rates below before auto-fitting scoring weights.",
            "",
        ])
    report_lines.extend([
        "## Pairwise Statistical Verdicts (Two-Sided Binomial Test)",
        "",
        "| System A | System B | A Wins | B Wins | Ties | A Win Rate (excl. Ties) | p-value | Significant (p < 0.05) |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ])
    for ps in pair_summaries:
        sig_txt = "YES" if ps["significant_p05"] else "No"
        report_lines.append(
            f"| {ps['sys_a']} | {ps['sys_b']} | {ps['a_wins']} | {ps['b_wins']} | {ps['ties']} | {ps['a_win_rate_pct']:.1f}% | `{ps['p_value']:.4f}` | **{sig_txt}** |"
        )
        if ps["a_flaw_tags"] or ps["b_flaw_tags"]:
            report_lines.append(f"  - Flaw Tags → **{ps['sys_a']}**: `{ps['a_flaw_tags']}` | **{ps['sys_b']}**: `{ps['b_flaw_tags']}`")

    if bt_out["elo_ranking"]:
        report_lines.extend([
            "",
            "## Bradley-Terry Elo Human Leaderboard (95% Bootstrap CI)",
            "",
            "| Rank | System | Elo | 95% CI | Win Rate | W-L-T |",
            "| :---: | :--- | :---: | :---: | :---: | :---: |",
        ])
        for er in bt_out["elo_ranking"]:
            report_lines.append(
                f"| #{er['rank']} | {er['name']} | **{er['elo']:.1f}** | [{er['ci_low']:.1f}, {er['ci_high']:.1f}] | {er['win_rate_pct']:.1f}% | {er['wins']}-{er['losses']}-{er['ties']} |"
            )

    if per_rater_summaries:
        report_lines.extend([
            "",
            "## Per-Rater Win-Rate & Panel Alignment",
            "",
            "| Rater ID | Lang | Votes | A Wins | B Wins | Ties | A Win Rate | Panel Alignment |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
        ])
        for rr in per_rater_summaries:
            al_str = f"{rr['majority_alignment_pct']:.1f}%" if rr["majority_alignment_pct"] is not None else "N/A"
            report_lines.append(
                f"| `{rr['participant_id']}` | `{rr['ui_language']}` | {rr['total_votes']} | {rr['a_wins']} | {rr['b_wins']} | {rr['ties']} | {rr['a_win_rate_pct']:.1f}% | {al_str} |"
            )

    report_lines.extend([
        "",
        "## Rater Bias Diagnostics & Asymmetric QC Split",
        "",
        (
            f"- Gold Eval Trials (`>=2` unanimous or `>=2/3` arbitrated): **{qc_summary['gold_eval_trials']}** | "
            f"Train-Only Trials (`single decisive` / `decisive+tie`): **{qc_summary['train_only_trials']}** | "
            f"Needs 3rd-Rater Arbitration: **{qc_summary['needs_arbitration_trials']}** | "
            f"Dropped Tie: **{qc_summary['dropped_tie_trials']}** | "
            f"Dropped Conflict-Tie: **{qc_summary['dropped_conflict_tie_trials']}** | "
            f"Flagged Raters: **{qc_summary['flagged_raters']}**"
        ),
    ])
    if per_rater_summaries:
        report_lines.extend([
            "",
            "| Rater ID | L/R Clicks | Slot L% | Tie% | Median Bias | Centered Disagreement | Flags |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :--- |",
        ])
        for rr in per_rater_summaries:
            cd_str = f"{rr['centered_disagreement_mean']:.3f}" if rr["centered_disagreement_mean"] is not None else "N/A"
            fl_str = ", ".join(rr["bias_flags"]) if rr["bias_flags"] else "-"
            report_lines.append(
                f"| `{rr['participant_id']}` | {rr['raw_left_clicks']}/{rr['raw_right_clicks']} | {rr['raw_slot_bias_rate']:.1f}% | {rr['tie_rate_pct']:.1f}% | {rr['median_signed_bias']:+.3f} | {cd_str} | {fl_str} |"
            )

    if per_language_summaries:
        report_lines.extend(["", "## Regional / Language Breakdown", ""])
        for rl, rows_rl in per_language_summaries.items():
            summary_bits = ", ".join(f"{r['sys_a']} vs {r['sys_b']} ({r['a_win_rate_pct']:.1f}%)" for r in rows_rl)
            report_lines.append(f"- **`{rl}`**: {summary_bits}")

    report_lines.extend(
        [
            "",
            "## Next Step: Calibrate Voice Eval Lab Objective Weights",
            "```bash",
            f"python scripts/calibrate.py --eval-csv results/batch_report.csv --blind-csv {calib_csv} --out config_calibrated.yaml",
            "```",
        ]
    )
    md_path = out_root / "blind_report.md"
    md_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    result = {
        "total_participants": len(payloads),
        "valid_participants": len(valid_participants),
        "filtered_spam": filtered_spam,
        "language_breakdown": dict(lang_counts),
        "total_real_votes": len(calib_votes),
        "shared_trials_count": len(shared_tids),
        "fleiss_kappa": fleiss_kappa,
        "gwet_ac2": gwet_ac2,
        "krippendorff_alpha": krippendorff_alpha,
        "inter_rater_agreement_pct": inter_rater_agreement_pct,
        "agreement_level": agreement_level,
        "qc_summary": qc_summary,
        "arbitration_queue": arbitration_queue,
        "per_rater_summaries": per_rater_summaries,
        "pair_summaries": pair_summaries,
        "elo_ranking": bt_out["elo_ranking"],
        "per_language_summaries": per_language_summaries,
        "regional_calibrate_csvs": regional_calib_csvs,
        "calibrate_csv": str(calib_csv),
        "gold_eval_csv": str(gold_eval_csv),
        "train_cleaned_csv": str(train_cleaned_csv),
        "arbitration_queue_json": str(arbitration_queue_json),
        "report_md": str(md_path),
    }
    json_path = out_root / "blind_analysis.json"
    json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    result["analysis_json"] = str(json_path)
    return result


def export_mushra_web_pack(
    system_dirs: Dict[str, str],
    out_dir: str,
    source_dir: Optional[str] = None,
    title: str = "Voice Eval Lab MUSHRA ITU-R BS.1534 Benchmark",
    max_trials: int = 15,
    seed: Optional[int] = 42,
    ui_lang: str = "en",
    rating_style: str = "5level",
    include_mid_anchor: bool = False,
    orthogonal_2d: bool = False,
) -> Dict[str, Any]:
    """Generate a self-contained static HTML5 ITU-R BS.1534 MUSHRA listening test pack."""
    from .mushra import build_mushra_trial

    rng = random.Random() if seed is None else random.Random(int(seed))
    eff_style = "slider100" if str(rating_style or "").strip().lower() == "slider100" else "5level"
    out_root = Path(out_dir).resolve()
    audio_dir = out_root / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    sys_maps = {name: _index_audio_files(Path(d).resolve()) for name, d in system_dirs.items()}
    common_keys = sorted(set.intersection(*(set(m.keys()) for m in sys_maps.values()))) if sys_maps else []
    if not common_keys:
        raise ValueError("MUSHRA web pack requires matching filenames across all system folders.")
    rng.shuffle(common_keys)
    picked_keys = common_keys[: max(1, int(max_trials))]

    src_map = _index_audio_files(Path(source_dir).resolve()) if source_dir else {}
    anchor_tmp = out_root / "_mushra_anchors_tmp"

    public_trials: List[Dict[str, Any]] = []
    secret_trials: List[Dict[str, Any]] = []
    clip_idx = 0
    for ti, utt_key in enumerate(picked_keys, start=1):
        tid = f"M{ti:02d}"
        cands = [(str(sys_maps[sn][utt_key]), sn) for sn in sorted(sys_maps.keys())]
        sp = str(src_map[utt_key]) if utt_key in src_map else None
        built = build_mushra_trial(
            cands,
            source_path=sp,
            work_dir=anchor_tmp,
            seed=(None if seed is None else int(seed) + ti * 31),
            trial_id=tid,
            include_hidden_anchor=True,
            include_hidden_ref=bool(sp),
            include_mid_anchor=bool(include_mid_anchor),
        )
        pub_stims = []
        sec_stims = []
        for st in built["stimuli"]:
            clip_idx += 1
            wav = _load_24k_mono(Path(st["path"]), sr=24000)
            wav_norm = _normalize_to_target_rms(wav, sr=24000, target_db=-22.0)
            fname = _write_web_audio(wav_norm, 24000, audio_dir / f"m_{clip_idx:04d}")
            pub_stims.append({"id": st["id"], "label": st["blind_label"], "audio": f"audio/{fname}"})
            sec_stims.append({
                "id": st["id"],
                "blind_label": st["blind_label"],
                "system": st["system"],
                "path": st["path"],
                "is_anchor": st["is_anchor"],
                "is_reference": st["is_reference"],
            })

        ref_audio_rel = None
        if sp:
            clip_idx += 1
            rwav = _normalize_to_target_rms(_load_24k_mono(Path(sp), sr=24000), sr=24000, target_db=-22.0)
            rfname = _write_web_audio(rwav, 24000, audio_dir / f"m_{clip_idx:04d}_ref")
            ref_audio_rel = f"audio/{rfname}"

        public_trials.append({
            "trial_id": tid,
            "utt_key": utt_key,
            "ref_audio": ref_audio_rel,
            "stimuli": pub_stims,
        })
        secret_trials.append({
            "trial_id": tid,
            "utt_key": utt_key,
            "source_path": sp,
            "stimuli": sec_stims,
        })

    # Clean temporary anchor WAVs once encoded to audio/
    if anchor_tmp.exists():
        for fp in anchor_tmp.glob("*.wav"):
            try:
                fp.unlink()
            except OSError:
                pass
        try:
            anchor_tmp.rmdir()
        except OSError:
            pass

    key_path = out_root / "mushra_key_secret.json"
    key_path.write_text(
        json.dumps({"format": "mushra_bs1534_v1", "title": title, "trials": secret_trials}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    data_json = json.dumps(
        {
            "title": title,
            "ui_lang": ui_lang,
            "rating_style": eff_style,
            "orthogonal_2d": bool(orthogonal_2d),
            "trials": public_trials,
        },
        ensure_ascii=False,
    )
    html_code = f"""<!doctype html>
<html lang="{ui_lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; max-width: 840px; margin: 24px auto; padding: 0 16px; background: #F8F9FA; color: #202124; }}
  .card {{ background: #fff; border: 1px solid #E0E0E0; border-radius: 12px; padding: 18px; margin-bottom: 16px; }}
  .stim {{ display: grid; grid-template-columns: 110px 1fr; gap: 10px; align-items: center; padding: 8px 0; border-bottom: 1px solid #F1F3F4; }}
  .stim-slider {{ display: grid; grid-template-columns: 110px 1fr 54px; gap: 10px; align-items: center; padding: 8px 0; border-bottom: 1px solid #F1F3F4; }}
  .lvl-wrap {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 6px; }}
  .lvl-btn {{ background: #fff; color: #5F6368; border: 1px solid #DADCE0; border-radius: 8px; padding: 7px 6px; cursor: pointer; font-weight: 500; font-size: 12.5px; }}
  .lvl-btn:hover {{ background: #F1F3F4; color: #202124; }}
  .lvl-btn.active-10 {{ background: #FCE8E6; color: #C5221F; border-color: #F6AEA9; font-weight: 700; }}
  .lvl-btn.active-30 {{ background: #FEF7E0; color: #B06000; border-color: #FDE293; font-weight: 700; }}
  .lvl-btn.active-50 {{ background: #E8F0FE; color: #1967D2; border-color: #AECBFA; font-weight: 700; }}
  .lvl-btn.active-70 {{ background: #E6F4EA; color: #137333; border-color: #A8DAB5; font-weight: 700; }}
  .lvl-btn.active-90 {{ background: #1A73E8; color: #fff; border-color: #1A73E8; font-weight: 700; }}
  .btn {{ background: #1A73E8; color: #fff; border: none; border-radius: 8px; padding: 8px 14px; cursor: pointer; font-weight: 600; }}
  .btn-sec {{ background: #E8F0FE; color: #1967D2; border: none; border-radius: 8px; padding: 7px 12px; cursor: pointer; font-weight: 600; }}
  .btn-pill {{ background: #F1F3F4; color: #3C4043; border: 1px solid #DADCE0; border-radius: 14px; padding: 5px 11px; cursor: pointer; font-size: 12px; font-weight: 600; }}
  .scale {{ display:flex; justify-content:space-between; font-size:11px; color:#5F6368; margin: 4px 0 8px 120px; }}
</style>
</head>
<body>
<div class="card">
  <h2 style="margin:0 0 6px 0;">{title}</h2>
  <p id="sub_desc" style="color:#5F6368;margin:0;font-size:13px;">ITU-R BS.1534 MUSHRA: rate naturalness, clarity &amp; zero metallic/vocoder harshness. Press keys 1-9 to audition stimuli.</p>
</div>
<div id="app" class="card"></div>
<script>
const RAW_PACK = {data_json};
function shuffleArr(arr) {{
  const a = arr.slice();
  for (let i = a.length - 1; i > 0; i--) {{
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }}
  return a;
}}
// Randomize both trial order and stimulus order independently per listener
const PACK = {{
  title: RAW_PACK.title,
  ui_lang: RAW_PACK.ui_lang,
  rating_style: RAW_PACK.rating_style || '5level',
  orthogonal_2d: !!RAW_PACK.orthogonal_2d,
  trials: shuffleArr(RAW_PACK.trials).map(t => ({{
    ...t,
    stimuli: shuffleArr(t.stimuli).map((s, si) => ({{ ...s, label: 'S' + (si + 1) }}))
  }}))
}};
const WEB_L10N = {{
  en: {{ lvl: ['Very Poor', 'Poor', 'Fair', 'Good', 'Excellent'], scale5: ['10 Very Poor', '30 Poor', '50 Fair', '70 Good', '90 Excellent'], scale100: ['0-20 Bad', '20-40 Poor', '40-60 Fair', '60-80 Good', '80-100 Excellent'], ref: 'Play Open Reference', prev: 'Prev', next: 'Next Trial', exp: 'Download MUSHRA JSON', toSlider: 'Switch: 0-100 Slider', to5: 'Switch: 5-Level Quick', alert: 'Please audition all stimuli (1-9) and rate before proceeding.', axNat: 'Naturalness / Clean', axTim: 'Target Timbre Fit' }},
  zh: {{ lvl: ['极差', '较差', '中等', '较好', '极好'], scale5: ['10 极差', '30 较差', '50 中等', '70 较好', '90 极好'], scale100: ['0-20 极差', '20-40 较差', '40-60 一般', '60-80 良好', '80-100 极佳'], ref: '播放原声参考', prev: '上一题', next: '下一题', exp: '下载 MUSHRA 结果 JSON', toSlider: '切换：0-100 精评', to5: '切换：5 级快捷', alert: '请先试听所有音频（可按 1-9 键）并完成打分。', axNat: '真人自然度/纯净度', axTim: '目标音色贴合度' }},
  ja: {{ lvl: ['極めて悪い', '悪い', '普通', '良い', '極めて良い'], scale5: ['10 極めて悪い', '30 悪い', '50 普通', '70 良い', '90 極めて良い'], scale100: ['0-20 不良', '20-40 やや不良', '40-60 普通', '60-80 良', '80-100 優'], ref: '原音リファレンス再生', prev: '前へ', next: '次へ', exp: 'MUSHRA JSON を保存', toSlider: '切替: 0-100 スライダ', to5: '切替: 5段階ボタン', alert: 'すべての音声を試聴（1-9キー）して評価してください。', axNat: '自然さ・劣化なし', axTim: '目標音色適合度' }},
  ko: {{ lvl: ['매우 나쁨', '나쁨', '보통', '좋음', '매우 좋음'], scale5: ['10 매우 나쁨', '30 나쁨', '50 보통', '70 좋음', '90 매우 좋음'], scale100: ['0-20 나쁨', '20-40 미흡', '40-60 보통', '60-80 좋음', '80-100 매우 좋음'], ref: '원본 레퍼런스 재생', prev: '이전', next: '다음 문제', exp: 'MUSHRA JSON 저장', toSlider: '전환: 0-100 슬라이더', to5: '전환: 5단계 빠른 평가', alert: '모든 음성을 청취(1-9 키)하고 채점을 완료해 주세요.', axNat: '자연스러움/청정도', axTim: '목표 음색 일치도' }}
}};
function getLoc() {{
  const code = (PACK.ui_lang || 'en').toLowerCase().slice(0, 2);
  return WEB_L10N[code] || WEB_L10N.en;
}}
let ratingMode = PACK.rating_style === 'slider100' ? 'slider100' : '5level';
let idx = 0;
const answers = {{}};
const timbreAnswers = {{}};
const playedMap = {{}};
const touchedMap = {{}};
const player = new Audio();
function playSrc(src, tid, sid) {{
  player.pause(); player.src = src; player.currentTime = 0; player.play();
  if (tid && sid) {{ playedMap[tid] = playedMap[tid] || {{}}; playedMap[tid][sid] = true; }}
}}
const LEVEL_VALS = [10, 30, 50, 70, 90];
function pickLevel(tid, sid, val, axis) {{
  const store = axis === 'timbre' ? timbreAnswers : answers;
  store[tid] = store[tid] || {{}};
  store[tid][sid] = Number(val);
  touchedMap[tid] = touchedMap[tid] || {{}};
  touchedMap[tid][sid] = true;
  render();
}}
function markTouched(tid, sid, val, axis) {{
  const store = axis === 'timbre' ? timbreAnswers : answers;
  store[tid] = store[tid] || {{}};
  store[tid][sid] = Number(val);
  touchedMap[tid] = touchedMap[tid] || {{}};
  touchedMap[tid][sid] = true;
  const pfx = axis === 'timbre' ? 'vt_' : 'v_';
  const el = document.getElementById(pfx + sid);
  if (el) el.innerText = val;
}}
function toggleRatingMode() {{
  ratingMode = ratingMode === '5level' ? 'slider100' : '5level';
  render();
}}
function trialReady(t) {{
  const pm = playedMap[t.trial_id] || {{}};
  const tm = touchedMap[t.trial_id] || {{}};
  const allPlayed = t.stimuli.every(s => !!pm[s.id]);
  const anyMoved = t.stimuli.some(s => !!tm[s.id]);
  return allPlayed && anyMoved;
}}
function nextTrial() {{
  const t = PACK.trials[idx];
  if (!trialReady(t)) {{ alert(getLoc().alert); return; }}
  idx++; render();
}}
function render() {{
  const loc = getLoc();
  const t = PACK.trials[idx];
  const sc = answers[t.trial_id] || {{}};
  answers[t.trial_id] = sc;
  const tsc = timbreAnswers[t.trial_id] || {{}};
  timbreAnswers[t.trial_id] = tsc;
  const scales = ratingMode === '5level' ? loc.scale5 : loc.scale100;
  const scaleHtml = scales.map(txt => `<span>${{txt}}</span>`).join('');
  let html = `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px;">
    <strong>Trial ${{idx+1}} / ${{PACK.trials.length}} (${{t.trial_id}})</strong>
    <div style="display:flex;gap:8px;align-items:center;">
      <button class="btn-pill" onclick="toggleRatingMode()">${{ratingMode === '5level' ? loc.toSlider : loc.to5}}</button>
      ${{t.ref_audio ? `<button class="btn-sec" onclick="playSrc('${{t.ref_audio}}')">${{loc.ref}}</button>` : ''}}
    </div>
  </div>
  <div class="scale">${{scaleHtml}}</div>`;
  function renderAxisControl(tid, sid, val, axis) {{
    if (ratingMode === '5level') {{
      const nearest = LEVEL_VALS.reduce((a, b) => Math.abs(b - val) < Math.abs(a - val) ? b : a, 50);
      const btns = LEVEL_VALS.map((lv, li) => {{
        const cls = nearest === lv ? `lvl-btn active-${{lv}}` : 'lvl-btn';
        return `<button class="${{cls}}" onclick="pickLevel('${{tid}}','${{sid}}',${{lv}},'${{axis}}')">${{loc.lvl[li]}}</button>`;
      }}).join('');
      return `<div class="lvl-wrap">${{btns}}</div>`;
    }}
    const pfx = axis === 'timbre' ? 'vt_' : 'v_';
    return `<div style="display:grid;grid-template-columns:1fr 48px;gap:8px;align-items:center;">
      <input type="range" min="0" max="100" value="${{val}}" oninput="markTouched('${{tid}}','${{sid}}',this.value,'${{axis}}');">
      <strong id="${{pfx}}${{sid}}" style="text-align:right;">${{val}}</strong>
    </div>`;
  }}
  t.stimuli.forEach((s, si) => {{
    const val = sc[s.id] !== undefined ? sc[s.id] : 50;
    sc[s.id] = val;
    const tval = tsc[s.id] !== undefined ? tsc[s.id] : 50;
    tsc[s.id] = tval;
    if (PACK.orthogonal_2d) {{
      html += `<div class="stim" style="align-items:start;">
        <button class="btn-sec" onclick="playSrc('${{s.audio}}','${{t.trial_id}}','${{s.id}}')">[${{si+1}}] ${{s.label}}</button>
        <div style="display:flex;flex-direction:column;gap:6px;">
          <div><div style="font-size:11px;color:#5F6368;margin-bottom:2px;">1) ${{loc.axNat}}</div>${{renderAxisControl(t.trial_id, s.id, val, 'nat')}}</div>
          <div><div style="font-size:11px;color:#1967D2;margin-bottom:2px;">2) ${{loc.axTim}}</div>${{renderAxisControl(t.trial_id, s.id, tval, 'timbre')}}</div>
        </div>
      </div>`;
    }} else {{
      html += `<div class="stim">
        <button class="btn-sec" onclick="playSrc('${{s.audio}}','${{t.trial_id}}','${{s.id}}')">[${{si+1}}] ${{s.label}}</button>
        ${{renderAxisControl(t.trial_id, s.id, val, 'nat')}}
      </div>`;
    }}
  }});
  html += `<div style="display:flex;justify-content:space-between;margin-top:14px;">
    <button class="btn-sec" onclick="if(idx>0){{idx--;render();}}">${{loc.prev}}</button>
    <div>
      ${{idx < PACK.trials.length - 1 ? `<button class="btn" onclick="nextTrial();">${{loc.next}}</button>` : `<button class="btn" onclick="exportJson()">${{loc.exp}}</button>`}}
    </div>
  </div>`;
  document.getElementById('app').innerHTML = html;
}}
function exportJson() {{
  const t = PACK.trials[idx];
  if (!trialReady(t)) {{ alert(getLoc().alert); return; }}
  const payload = {{
    format: 'mushra_bs1534_result_v1',
    rating_style: ratingMode,
    orthogonal_2d: PACK.orthogonal_2d,
    ui_language: navigator.language || '{ui_lang}',
    ratings: PACK.trials.map(t => ({{
      trial_id: t.trial_id,
      scores: answers[t.trial_id] || {{}},
      ...(PACK.orthogonal_2d ? {{ timbre_scores: timbreAnswers[t.trial_id] || {{}} }} : {{}})
    }}))
  }};
  const blob = new Blob([JSON.stringify(payload, null, 2)], {{type:'application/json'}});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'mushra_result_' + Date.now() + '.json';
  a.click();
}}
window.addEventListener('keydown', (e) => {{
  const n = Number(e.key);
  if (n >= 1 && n <= 9) {{
    const t = PACK.trials[idx];
    const st = t.stimuli[n-1];
    if (st) playSrc(st.audio, t.trial_id, st.id);
  }}
}});
render();
</script>
</body>
</html>
"""
    html_path = out_root / "index.html"
    html_path.write_text(html_code, encoding="utf-8")
    return {
        "html_path": str(html_path),
        "key_path": str(key_path),
        "trial_count": len(public_trials),
    }


def analyze_mushra_web_results(
    key_json_path: str,
    result_files: List[str],
    out_dir: Optional[str] = None,
) -> Dict[str, Any]:
    """Screen ITU-R BS.1534 MUSHRA JSON submissions, compute MOS + Elo, and export calibrate CSV."""
    from .human_aligner import fit_bradley_terry_elo
    from .mushra import mushra_to_votes_and_mos, screen_mushra_assessor

    key_path = Path(key_json_path).resolve()
    key_obj = json.loads(key_path.read_text(encoding="utf-8"))
    secret_map = {t["trial_id"]: t for t in key_obj.get("trials", [])}

    _skip_meta = {"mushra_key_secret.json", "mushra_analysis.json", "blind_analysis.json", "answer_key.json"}
    payloads: List[Dict[str, Any]] = []
    for rf in result_files:
        p = Path(rf)
        if p.is_dir():
            for jf in sorted(p.glob("*.json")):
                if jf.name in _skip_meta or jf.resolve() == key_path:
                    continue
                payloads.append(json.loads(jf.read_text(encoding="utf-8")))
        elif p.is_file():
            if p.resolve() == key_path:
                continue
            payloads.append(json.loads(p.read_text(encoding="utf-8")))

    accepted_trials: List[Dict[str, Any]] = []
    filtered_assessors = 0
    valid_assessors = 0

    for pl in payloads:
        ratings_list = pl.get("ratings") or pl.get("trials") or []
        per_trial_enriched: List[Dict[str, Any]] = []
        for rt in ratings_list:
            tid = str(rt.get("trial_id") or "")
            smeta = secret_map.get(tid)
            if not smeta:
                continue
            per_trial_enriched.append({
                "trial_id": tid,
                "utterance_id": str(smeta.get("utt_key") or smeta.get("utterance_id") or smeta.get("stem") or tid),
                "stimuli": smeta["stimuli"],
                "scores": rt.get("scores") or {},
                "timbre_scores": rt.get("timbre_scores") or {},
            })
        scr = screen_mushra_assessor(
            per_trial_enriched,
            five_level_mode=(str(pl.get("rating_style") or "").lower() == "5level"),
        )
        if not scr["accepted"]:
            filtered_assessors += 1
            continue
        valid_assessors += 1
        accepted_trials.extend(per_trial_enriched)

    conv = mushra_to_votes_and_mos(accepted_trials, tie_margin=5.0)
    bt_out = fit_bradley_terry_elo(conv["votes_by_system"], n_bootstrap=100, seed=42)

    out_root = Path(out_dir).resolve() if out_dir else key_path.parent
    out_root.mkdir(parents=True, exist_ok=True)
    calib_csv = out_root / "mushra_calib_votes.csv"
    rich_votes = conv.get("rich_votes") or []
    with open(calib_csv, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["sample_a", "sample_b", "human_winner", "margin", "utterance_id"])
        if rich_votes:
            for rv in rich_votes:
                w.writerow([
                    rv["a"],
                    rv["b"],
                    rv["winner"],
                    rv.get("margin", ""),
                    rv.get("group_id", ""),
                ])
        else:
            for a_p, b_p, hw in conv["votes"]:
                w.writerow([a_p, b_p, hw, "", ""])

    res = {
        "total_participants": len(payloads),
        "valid_participants": valid_assessors,
        "filtered_assessors": filtered_assessors,
        "total_real_votes": len(conv["votes"]),
        "mushra_leaderboard": conv["leaderboard"],
        "system_mos": conv["system_mos"],
        "has_orthogonal_2d": bool(conv.get("has_orthogonal_2d")),
        "timbre_leaderboard": conv.get("timbre_leaderboard") or [],
        "elo_ranking": bt_out["elo_ranking"],
        "calibrate_csv": str(calib_csv),
    }
    ana_json = out_root / "mushra_analysis.json"
    ana_json.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    res["analysis_json"] = str(ana_json)
    return res

