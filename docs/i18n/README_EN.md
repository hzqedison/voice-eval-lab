<div align="center">

<img src="../../assets/voice_eval_lab.png" width="84" height="84" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**Reproducible, Calibratable Multi-Engine Voice Conversion (VC) & Speech Quality Evaluation Studio**<br>
*Combining open-source perceptual models, psychoacoustic guards, and ITU MUSHRA blind calibration — separating controlled rank-regression checks from independent human listening evaluations.*

[简体中文](../../README.md) | **English** | [日本語](README_JA.md) | [한국어](README_KO.md) | [Русский](README_RU.md) | [Português](README_PT.md) | [Español](README_ES.md)

[![Version](https://img.shields.io/badge/Version-v0.70.1-4B6BFB?style=flat-square)](../CHANGELOG.md)
[![Live Web Demo](https://img.shields.io/badge/Web%20Studio-Live%20Demo-6366F1?style=flat-square)](https://hzqedison.github.io/voice-eval-lab/)
[![Download](https://img.shields.io/badge/Download-Windows%20%7C%20macOS%20Releases-0F9D58?style=flat-square)](https://github.com/hzqedison/voice-eval-lab/releases/latest)
[![Core Elite](https://img.shields.io/badge/Core%20Elite-11%20Models%20(~4.96GB)%20%C2%B7%2021%20Total-4B6BFB?style=flat-square)](#3-21-engine-evolution-roadmap--3-tier-slim-architecture-1184-gb--496-gb)
[![Human Alignment](https://img.shields.io/badge/Alignment-ITU%20MUSHRA%20%2B%20Self--Evolving-6366F1?style=flat-square)](#1-why-voice-eval-lab)
[![License](https://img.shields.io/badge/License-MIT-5F6368?style=flat-square)](../../LICENSE)

<br />

> **⚡ Ready to Run (No Git Required)**: Download `Windows-Portable.zip` or `macOS.zip` from **[GitHub Releases](https://github.com/hzqedison/voice-eval-lab/releases/latest)** → unzip & double-click `VoiceEvalLab.exe` / `VoiceEvalLab.app`. **Built-in 1-click auto-updater preserves all local models & evaluation history.**

<br />

<img src="../../docs/images/en/01_compare_overview.png" width="100%" alt="Voice Eval Lab Pro Compare Overview" />

<sub>▲ **Pro Mode (Default · Cloud Indigo)**: Unified **Cloud Mist Left Sidebar + Electric Indigo Gradient Pills**, persistent top-right **⚡ Pro ↔ 🧭 Guided** zero-jump mode pill, Global Weights & Rules Pill, 11/11 Core Ready badge, auto-update alert, live 4-language UI switcher, Source vs VC Δ, 4-axis radar, 1-click HD Battle Card PNG export, and `-22 dBFS` Equal-Loudness audition</sub>

</div>

---

## 1. Why Voice Eval Lab?

| Capability | What It Solves |
| :--- | :--- |
| **🌐 Zero-Install Web Studio & Desktop Parity** | Browser-native 5-tab workstation ([scripts/web_app.py](../../scripts/web_app.py) · [Live Demo](https://hzqedison.github.io/voice-eval-lab/)) unified with Desktop: **Blind A/B + ITU MUSHRA 2D calibration loop (3.5 kHz anchor + Bradley-Terry Elo)**, clickable DAW anomaly timeline, live global Rules/Weights modal & zero-recompute tuning, **URL hash deep-linking (`#latency`, `#blind/mushra`)**, **unified `results/web_cache/` (`--cache-dir`)**, **LAN GPU queue + token**, and **GitHub Pages CI ([pages.yml](../../.github/workflows/pages.yml))**. |
| **⏱️ End-to-End Voice Latency Lab (WASAPI QPC + Browser Dual-Mic)** | Built-in Web Tab 5 **Latency Lab ([vc_eval/latency/](../../vc_eval/latency/__init__.py))**: loopback-isolated Windows `ctypes` WASAPI dual-endpoint QPC capture locally (with automatic remote host-mic blocking), **pure-browser Web Audio dual-mic capture & zero-host-load JS correlation on HTTPS / GitHub Pages**, **60s 10-phrase prompter (`VEL-MIC-60-v1` / legacy `BM-MIC-60-v1` ZIP)**, Dual-WAV upload & `#latency` link sharing. |
| **📏 12/12 Rank Regression Passed (`0.0000` Drift)** | Robust consensus outlier dampening + Peak-End × DSP coincidence guard deterministically passes **12/12 controlled failure-prototype regression cases (`0.0000` drift)**; tracked strictly as a regression suite, separate from independent human blind-listening studies. |
| **🎨 Cloud Indigo ↔ Obsidian Indigo + Waveform Deck** | Instant Light (**Cloud Indigo**, default) ↔ Dark (**Obsidian Indigo**) theme switch in the TopBar, paired with a **96-bin amplitude waveform transport deck + 1-click `A/B` toggle** and dual-theme **Laboratory Acoustic Certificate** exports. |
| **🔀 Unified Left Sidebar (Pro ↔ Guided)** | Both **⚡ Pro Mode (6-tab workstation, default)** and **🧭 Guided Mode (4-step quality pipeline)** share the unified **Cloud Mist Left Sidebar** with electric indigo gradient pills and switch losslessly via a `340ms` frosted transition veil. |
| **🎯 11 Core Elite Engines (~4.96 GB)** | Zero-overlap SOTA lineup (`UTMOSv2`, `DistillMOS`, `SCOREQ`, `DNSMOS Pro`, unified `Qwen3-ASR 0.6B` across 30+ languages & 22 Chinese dialects, `ReDimNet2-B6`, `emotion2vec+`) — **58% smaller** default footprint, plus 3 on-demand Specialty & 7 archived Legacy models. |
| **🛡️ 15 Perceptual Veto Guards (17 Web Matrix) + Bottleneck Drag & De-ID Cap** | Blocks real-world VC score gaming: **De-ID source-leakage hard cap (`G1 3.30 / G2 2.60`, live Mild Beautify toggle)**, **Praat `CPPS` hoarseness/breathiness guard (source-protected & singing-BGM-exempt)**, **8–35 Hz chunk pumping**, **digital clipping**, **VAD onset/tail chop**, **cross-engine tail collapse**, **non-compensatory bottleneck drag**, bitrate/sample-rate fairness check, metallic harshness, vocoder buzz & octave glitches; dedicated **🗣️ Speech / 🎤 Singing** routing. |
| **🧠 2D Orthogonal Blind Test & ITU MUSHRA** | Native desktop & serverless H5 **ITU-R BS.1534 MUSHRA** (with **Naturalness vs Target Timbre Fit 2D decoupling**, **5-level quick rating / 0–100 sliders** & **7.0 kHz mid-anchor**), powered by **Davidson Bradley-Terry Elo, ordinal Gwet's AC2 & Group-CV promotion gate**. |
| **⚡ GPU / NPU / Apple Silicon Anti-OOM & Live Free-VRAM Guard** | Auto-routes **CUDA FP16 + DirectML / OpenVINO / Qualcomm QNN NPU** on Windows with **live free-VRAM anti-thrash shrinking & Web 60s idle VRAM auto-release**, plus **macOS Unified Memory–safe MPS serialization + CoreML dynamic-shape guard** on Apple Silicon, backed by **hot pools, SHA-256 `0.0s` cache hits & `Fast 5 (~4s)` screening**. |
| **🧪 MVC2 Local Workbench & Anonymous AI Blind Judging** | Built-in SQLite local workbench ([scripts/local_run.py](../../scripts/local_run.py), 6-route dry-voice rendering & failure recovery), anonymous ACP AI blind judging & local dual-track risk screening ([scripts/ai_listen.py](../../scripts/ai_listen.py)), plus strict `CSP` tamper-locked offline packs ([listening.html](../../vc_eval/web/static/listening.html)) seamlessly bridged to Desktop & Web Blind tabs. |
| **🎛️ DAW Diagnostics · Checkpoint · Real VoIP** | 4-track coaxial timeline + **0–16 kHz `A−B` residual Mel heatmap (click-to-seek)**, **4-step Wizard (hardware wire calibration & S1–S8 stress corpus)**, **PyAV `libopus` 5%/10% burst packet-loss simulation**, **batch checkpoint/resume + 5-sheet Excel workbooks**, Holm-Bonferroni stats & CI gates. |

---

## 2. Desktop Visual Tour (11 Screens)

<img src="../../docs/images/en/10_dark_obsidian.png" width="100%" alt="Voice Eval Lab Acoustic Obsidian Dark Mode" />

<sub>▲ **Obsidian Indigo Dark Mode + 96-Bin Transport Deck**: Purpose-built mastering-room indigo dark palette across all tabs, radar, timelines & HTML diagnostics, paired with **96-bin live waveform scrub + `A/B` audition toggle** and dual-theme **Laboratory Acoustic Certificates**:</sub>

<img src="../../docs/images/en/11_lab_certificate.png" width="100%" alt="Laboratory Acoustic Certificate" />

<br />

<img src="../../docs/images/en/08_guided_workflow.png" width="100%" alt="Voice Eval Lab Guided 4-Step Pipeline" />

<sub>▲ **🧭 Guided Mode · 4-Step Quality Pipeline**: Unified Cloud Mist left sidebar with electric indigo active pill + top 4-step progress strip (`Import → Blind Listening → Eval & Calibrate → Final Report`), switchable back to **⚡ Pro** in one click</sub>

<br />

<img src="../../docs/images/en/06_aurora_live_stage.png" width="100%" alt="AI Particle Energy Ring Live Eval Stage" />

<sub>▲ **AI Particle Energy Ring Console**: Luminous swirling indigo particle energy ring, tri-metric white summary deck, real-time engine chip pipeline (`⚡ 0.0s` cache hit / `✓` done / `◉` parallel running) & stage commentary</sub>

<details>
<summary><b>📸 Expand All 6 Deep-Dive Views (Batch Significance & Gates / 2D Orthogonal MUSHRA / 0–16 kHz Residual Mel / DAW Timeline / Model Cache / ASR Diff)</b></summary>

<br />

**1. Multi-Product Batch Benchmark: Merged Top KPI Deck · Borderless-Vertical Table · Holm-Bonferroni Significance · De-ID / S8 Gates · 5-Sheet Excel**
<img src="../../docs/images/en/09_batch_significance.png" width="100%" alt="Batch Benchmark Significance & Gates" />

**2. ITU-R BS.1534 MUSHRA 2D Orthogonal Rating (Naturalness vs Timbre Fit) + 7.0 kHz Mid-Anchor**
<img src="../../docs/images/en/07_mushra_blind.png" width="100%" alt="ITU MUSHRA 2D Orthogonal Calibration" />

**3. 0–16 kHz Full-Band Mel Spectrogram & `A − B` Residual Energy Heatmap (Click-to-Seek)**
<img src="../../docs/images/en/03_mel_spectrogram.png" width="100%" alt="0-16 kHz Mel Spectrogram & Residual" />

**4. DAW-Grade 4-Track Coaxial Timeline (10ms Onset Sync · Hover Callouts · A-B Loop)**
<img src="../../docs/images/en/02_timeline_debug.png" width="100%" alt="DAW Timeline Debug" />

**5. 3-Tier Slim Local Model Cache (11 Core / 3 Specialty / 7 Archived Legacy) & App Update Center**
<img src="../../docs/images/en/05_model_cache.png" width="100%" alt="Model Cache Center" />

**6. 9 Acoustic Artifact Metrics & Multilingual ASR Word-Level Diff Diagnostics**
<img src="../../docs/images/en/04_diagnostics_asr.png" width="100%" alt="ASR Diagnostics" />

</details>

---

## 3. 21-Engine Evolution Roadmap & 3-Tier Slim Architecture (`11.84 GB → ~4.96 GB`)

Voice Eval Lab evolved across **v0.8 → v0.50** by empirically benchmarking all **21 open-source models** on real Voice Conversion runs and actively replacing overlapping or low-variance legacy engines with sharper 2026 SOTA successors — cutting default disk usage by **58%** while preserving all 7 legacy plugins for historical replay:

```mermaid
flowchart LR
    subgraph LEG["📦 Previously Used · Archived Legacy (7 · Off by Default)"]
        direction TB
        L1["FunASR Paraformer-zh (953 MB)<br/>OpenAI Whisper (1.85 GB)<br/>CMU SpeechBERT (386 MB)"]
        L2["Meta Audiobox (793 MB · 15.6s/run)<br/>TU Berlin NISQA-TTS"]
        L3["Microsoft WavLM-SV (386 MB)<br/>Ceiling-Collapsed · False De-ID Caps"]
        L4["MelodyMachine AI Authenticity (361 MB)"]
    end

    subgraph NEW["🚀 2026 Core Elite (11 Default · ~4.96 GB) & Specialty (3)"]
        direction TB
        N1["Qwen3-ASR 0.6B (1.5 GB)<br/>Unified 30+ Langs & 22 Dialects + Acoustic Clarity"]
        N2["UTMOSv2 · Microsoft DistillMOS v7 · SCOREQ ONNX<br/>Faster · Zero Overlap · Sharper Human SRCC"]
        N3["ReDimNet2-B6 (2026 VoIP-Robust) + CAM++ & F0<br/>Accurate Timbre Stability & De-ID Hard Cap"]
        N4["Spectra-AASIST3 (2026 ASVspoof 5 · Specialty)"]
        N5["Retained Non-Overlapping Pillars (5 Core + 2 Singing)<br/>NISQA v2 · DNSMOS · DNSMOS Pro · SQUIM · emotion2vec+<br/>🎤 Singing: SingMOS-Pro · Wide-Range Singing Pitch"]
    end

    L1 -->|"Saves 1.7 GB · Unified ASR"| N1
    L2 -->|"15s+ Faster · Removes Colinearity"| N2
    L3 -->|"Fixes Ceiling Collapse"| N3
    L4 -->|"ASVspoof 5 Upgrade"| N4

    classDef legacy fill:#F1F3F4,stroke:#9AA0A6,stroke-dasharray: 4 3,color:#5F6368
    classDef core fill:#F2F7FF,stroke:#4B6BFB,stroke-width:1.5px,color:#3B5BDB
    classDef spec fill:#E6F4EA,stroke:#137333,stroke-width:1.5px,color:#137333
    class L1,L2,L3,L4 legacy
    class N1,N2,N3,N5 core
    class N4 spec
```

| Dimension | Previously Used (7 Archived Legacy) | Why Replaced | Current Active Lineup (11 Core + 3 Specialty) |
| :--- | :--- | :--- | :--- |
| **G1. Naturalness** | `Meta Audiobox` · `NISQA-TTS` | `Audiobox` was slowest (`15.6s/run`) with lowest variance; `NISQA-TTS` was colinear | **`UTMOSv2`** · **`Microsoft DistillMOS v7`** · **`SCOREQ ONNX`**<br>🎤 Singing: **`SingMOS-Pro`** ｜ 🛡️ Anti-Spoof: **`Spectra-AASIST3`** (replaces `AI Authenticity`) |
| **G2. Acoustics** | *All retained (high complementarity)* | Distinct coverage: coloration, noise, variance & signal-level PESQ/STOI | **`NISQA v2`** · **`Microsoft DNSMOS P.835`** · **`KTH DNSMOS Pro`** · **`TorchAudio SQUIM`** |
| **G3. Clarity / ASR** | `FunASR Paraformer` · `OpenAI Whisper` · `SpeechBERT` | 3 overlapping models (`3.2 GB`), split across `zh` vs overseas | **`Qwen3-ASR 0.6B`** (single unified model across 30+ langs & 22 dialects) + acoustic clarity blend |
| **G4. Timbre & Emotion** | `WavLM-SV` | Ceiling-collapsed (`mean 4.83`), triggered false `G2` De-ID caps | **`ReDimNet2-B6`** (2026 VoIP-robust) · **`CAM++ & F0`** · **`emotion2vec+`**<br>🎤 Singing: **`Singing Pitch`** (65–1100Hz + Auto Key Align + 12-TET) |

> **Grades (Max 5.0)**: **`S` ≥ 4.30** · **`A` ≥ 3.85** · **`B` ≥ 3.30** · **`C` < 3.30** · Presets: **`Core Elite (11)`** / **`Flagship (12)`** / **`Classic 8`** / **`Fast 5 (~4s)`** / **`Singing (11)`**.  
> **Zero-Friction Upgrade**: New users only download the **11 Core Elite (~4.96 GB)** and see **Active (14)** by default in Model Cache; existing users can inspect replacement notes under **Archived Legacy (7)** or reclaim `~4.2 GB` in 1 click.

---

## 4. Quick Start (Windows & macOS)

### Option 1: Portable Release ZIP (Recommended · No Git Needed)
1. Download from **[GitHub Releases](https://github.com/hzqedison/voice-eval-lab/releases/latest)**:
   - **Windows**: `VoiceEvalLab-vX.Y.Z-Windows-Portable.zip` → unzip & double-click **`VoiceEvalLab.exe`** (or **`VoiceTestWizard.exe`**)
   - **macOS (M1–M4 / Intel)**: `VoiceEvalLab-vX.Y.Z-macOS.zip` → unzip & double-click **`VoiceEvalLab.app`** (Apple Silicon M1–M4 gets native MPS GPU + CoreML ANE acceleration and all 11 Core Elite engines including Qwen3-ASR; Intel `x86_64` Mac automatically runs CPU compatibility mode with `torch 2.2.2` + `numpy<2` + `transformers 4.49` and `FunASR`/`Whisper` ASR fallback — or use LAN Web Studio for GPU-backed speed)
2. First launch auto-initializes `.venv` and syncs only the `~4.96 GB` Core Elite models. Future updates appear automatically as a compact **`↑ vX.Y.Z`** pill in the TopBar with 1-click upgrade or offline ZIP import.

### Option 2: Developer Source Checkout
```bash
git clone https://github.com/hzqedison/voice-eval-lab.git
cd voice-eval-lab

# Windows (auto-configures CUDA/DirectML and builds local VoiceEvalLab.exe)
powershell -ExecutionPolicy Bypass -File scripts/setup.ps1

# macOS (auto-configures Apple Silicon MPS/ANE, or Intel x86_64 CPU compat mode + FunASR/Whisper fallback)
bash scripts/setup_mac.sh
```

---

## 5. Documentation & Community

| Document | Details |
| :--- | :--- |
| **[Architecture, CLI, Plugins & CI Gate](../ARCHITECTURE_AND_CLI.md)** | Dual-mode workstation, repo layout, 14 speech profiles, VoIP link parameters, headless CLI/batch/CI commands & plugin authoring |
| **[Audio Acquisition SOP (ZH)](../AUDIO_ACQUISITION_SOP_ZH.md)** | Multi-mic live capture & S1–S8 stress recording workflow |
| **[Changelog](../CHANGELOG.md)** | Full release history from `v0.8.0` to `v0.70.1` |
| **[MVC2 Local Workbench & AI Blind Listening](../mvc2-evaluation/README.md)** | SQLite local workbench ([scripts/local_run.py](../../scripts/local_run.py)), synchronized dual-track listening, acoustic timeline anomalies & human review evidence, anonymous ACP AI judging ([scripts/ai_listen.py](../../scripts/ai_listen.py)) & offline [listening.html](../../vc_eval/web/static/listening.html) pack |
| **[Contributing](../../.github/CONTRIBUTING.md)** · **[Third-Party Licenses](../THIRD_PARTY_LICENSES.md)** | Contribution guide, model attributions & **[MIT License](../../LICENSE)** |
