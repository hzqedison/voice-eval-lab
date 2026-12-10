<div align="center">

<img src="assets/voice_eval_lab.png" width="88" height="88" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**The Ultimate Human-Aligned, Self-Evolving Multi-Engine Voice Quality Evaluation Workstation**  
*Uniting the world's top perceptual benchmarks for real-time Voice Conversion (VC), TTS, and global voice products — ending "high machine score, bad human ear" forever.*

[简体中文](README.md) | **English** | [日本語](README_JA.md) | [한국어](README_KO.md) | [Русский](README_RU.md) | [Português](README_PT.md) | [Español](README_ES.md)

[![Version](https://img.shields.io/badge/Version-v0.46.0-1A73E8?style=flat-square)](CHANGELOG.md)
[![Engines](https://img.shields.io/badge/Core%20Elite-11%20Models%20(~4.96GB)%20%C2%B7%2021%20Total-1A73E8?style=flat-square)](#4-21-built-in-open-source-evaluation-engines)
[![Human Alignment](https://img.shields.io/badge/Human%20Alignment-ITU%20MUSHRA%20%2B%20Self--Evolving-0F9D58?style=flat-square)](#1-why-voice-eval-lab-sets-the-benchmark)
[![Speed](https://img.shields.io/badge/Speed-Fast%205%20(~4s)%20%7C%20Hash%20Cache%200.0s-6366F1?style=flat-square)](#1-why-voice-eval-lab-sets-the-benchmark)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20(M1--M4%20%26%20Intel)-137333?style=flat-square)](#6-quick-start-windows--macos)
[![UI Languages](https://img.shields.io/badge/UI%20i18n-EN%20%C2%B7%20%E4%B8%AD%E6%96%87%20%C2%B7%20%E6%97%A5%E6%9C%AC%E8%AA%9E%20%C2%B7%20%ED%95%9C%EA%B5%AD%EC%96%B4-4285F4?style=flat-square)](#3-desktop-studio-visual-tour)
[![Speech Languages](https://img.shields.io/badge/Global%20Speech-14%20Profiles%20%C2%B7%2099%2B%20Langs-F9AB00?style=flat-square)](#5-14-global-speech-profiles--real-voip-simulation)
[![License](https://img.shields.io/badge/License-MIT-5F6368?style=flat-square)](LICENSE)

[Why It Leads](#1-why-voice-eval-lab-sets-the-benchmark) · [Pitfalls & Architecture](#2-ending-high-machine-score-bad-human-ear) · [Visual Tour](#3-desktop-studio-visual-tour) · [21 Engines](#4-21-built-in-open-source-evaluation-engines) · [14 Languages & VoIP](#5-14-global-speech-profiles--real-voip-simulation) · [Quick Start](#6-quick-start-windows--macos) · [Plugins](#8-pluggable-n-engine-architecture) · [CLI & CI Gate](#9-ai-debugging-logs-cli--ci-release-gate)

<br />

<img src="docs/images/en/01_compare_overview.png" width="100%" alt="Voice Eval Lab Compare Overview" />

<sub>▲ Google Material 3 flagship desktop workstation: persistent top-right Global Scoring Weights & Rules Pill (⚖ Default 30/30/20/20), **11/11 Core Ready badge (~4.96 GB slim default covering 30+ languages)**, live 4-language UI switcher, draggable vertical split, 1-click Full Rank expansion, **1-click HD Full-Length Battle Card PNG**, Source vs VC Δ deltas, 4-axis radar, Equal-Loudness audition bar, and AI debug log export</sub>

</div>

---

## 1. Why Voice Eval Lab Sets the Benchmark

- **21 Authoritative Open-Source Engines from 15 Research Organizations**: Cross-validates models from **UTokyo Sarulab, Microsoft Research (DistillMOS / DNSMOS / WavLM-SV), TU Berlin, Meta Research, KTH (DNSMOS Pro), CMU VERSA (SpeechBERTScore), PalabraAI/WeSpeaker (2026 ReDimNet2-B6 ONNX), Alibaba Qwen (2026 Qwen3-ASR 0.6B), Lab260 (2026 Spectra-AASIST3 ONNX), PyTorch, OpenAI, Alibaba DAMO, Sony/Surrey (NeurIPS), South-Twilight (SingMOS-Pro), and MelodyMachine** across 4 balanced capability groups — eliminating single-metric blind spots.
- **Closed-Loop Human Alignment & Self-Evolution (ITU-R BS.1534 MUSHRA + Bradley-Terry Elo)**:
  - Native desktop & serverless HTML5 **ITU-R BS.1534 MUSHRA 0–100** multi-stimulus blind tests (auto-generated 3.5 kHz hidden low-pass anchor + ITU assessor screening) alongside **A/B blind calibration** and 1-click competitor pack import;
  - Every human vote accumulates in a persistent **Human Alignment Bank**, tracking per-engine **Spearman SRCC / Kendall τ** and promoting cross-validated weights automatically via a **CV Promotion Gate** — getting closer to your listeners' ears on every iteration;
  - Persistent **Global Top-Right Weight & Rules Pill** opens a 3-tab transparent dashboard showing exact re-normalized per-engine total-score shares, all **10 perceptual veto & De-ID hard-cap rules (with live Standard / Mild Beautify toggle)**, capped penalty limits, live evolution bank status, and 1-click global regional templates (**US/EU Gaming, JP/KR VTuber, CN Voice Room, SEA Mobile VoIP**).
- **10 Psychoacoustic "Perceptual Veto" Guards, De-ID Hard Cap & Input Fairness Pre-Check**:
  - Catches real-world VC artifacts and score gaming: **De-ID source-leakage hard cap (`G1 3.30 / G2 2.60`), metallic comb-filter harshness, vocoder buzz, F0 octave-jump glitches, cross-gender formant/chest-leak mismatch, 2ms streaming chunk clicks, muffled HF cutoffs, 0.7–3.5 kHz MidHNR muddiness, wet-breath smear, and worst-20% tail drops (`p20`)** — with configurable group penalty caps and deep-male-voice `boom_pen` protection;
  - Automatic **Input Encoding / Bitrate / Sample-Rate Fairness Pre-Check** (`< 64 kbps` lossy, `≥ 2×` bitrate gap, mismatched `orig_sr`) plus 1-click **🗣️ Speech VC / 🎤 Singing VC** domain routing.
- **4-Level Speed Architecture & AI Aurora Acoustic-Wave Console**:
  - **`< 0.5s` lazy startup** + lightweight **AI Aurora cold-start splash** driven by real initialization milestones;
  - **Cross-Platform GPU + NPU + macOS Apple Silicon Acceleration (`6×–9×` Faster, `~100s → ~12–15s` warm across 14 engines)**: Windows auto-routes **CUDA Tensor Cores (FP16/BF16/TF32) + DirectML / OpenVINO Intel AI Boost NPU / Qualcomm QNN NPU** in parallel; macOS Apple Silicon (M1–M4) unlocks **8 PyTorch MPS GPU engines + CoreML Apple Neural Engine (ANE NPU) + Unified Memory caching**;
  - **Two-Tier GPU VRAM + Host RAM Hot Standby Pool (`~0.15s` PCIe restore on 8 GB GPUs)** + **SHA-256 Content-Hash Eval Cache (`0.0s` instant hit)** + calibrated **`Fast 5 (~4s)`** screening preset (`SRCC +0.95` vs full suite);
  - Live **AI Aurora Acoustic-Wave Eval Stage** renders 30fps multi-layer sine waves, a real-time 18-engine pipeline wall (`⚡ 0.0s` cached / `✓` done / `◉` parallel running), smart ETA, and human-friendly explanations of what each engine is inspecting right now.
- **DAW-Grade Diagnostics, 4-Step Beginner Wizard & Real Opus VoIP Simulation**:
  - 4-track `sharex` coaxial timeline (UTMOSv2 / 0.5s Clarity / Speaker Stability / **1:1 Waveform Scrub Bar**) with **10ms energy cross-correlation onset sync**, in-chart red-`×` hover diagnosis cards, `[` / `]` anomaly jumps, A-B looping, and `1–9` / `Tab` in-place switching;
  - **4-Step Beginner Wizard** supporting **simultaneous multi-mic capture** (speak once to capture dry mic + multiple live voice changers perfectly aligned!), **14 global speech profiles + S1–S8 stress scripts (including `S8_noise_only` anti-hallucination testing)**, and **real PyAV `libopus` VoIP link simulation** (Discord 32k/64k, Game VoIP 24k, Live 48k + **5%/10% burst packet loss PLC**);
  - **Holm-Bonferroni paired Wilcoxon signed-rank tests + 95% Bootstrap CI**, **conversion difficulty buckets (`M2F/F2M/M2M/F2F`)**, **ordinal Gwet's AC2 / Krippendorff's alpha / Fleiss' Kappa inter-rater agreement**, **Group-CV OOF evolution gate**, per-sample cross-version trends, **Badcase Auto-Miner**, standalone **HTML Battle Reports**, and automated **CI Release Regression Gates**.

---

## 2. Ending "High Machine Score, Bad Human Ear"

| Industry Evaluation Pitfall | Why Naive Scripts Fail | How Voice Eval Lab Solves It |
| :--- | :--- | :--- |
| **1. Single-Metric / Passthrough Gaming** | Aggressive denoising or near-passthrough audio fools naive MOS | **18-engine cross-validation + 10 Perceptual Veto & De-ID Hard Cap Guards** + input bitrate/SR fairness alerts + capped penalties |
| **2. Misalignment With Real Users** | Hard-coded weights miss regional & scenario preferences | **ITU MUSHRA + Bradley-Terry Elo Self-Evolution** + CV Gate + 4 global market weight profiles |
| **3. Silence Drops & Averaged Glitches** | Pauses tank min MOS; 2s clicks vanish in 30s averages | **25ms active-speech frame gate + `0.78 mean + 0.22 p20`** + DAW anomaly jumps & A-B loop audition |
| **4. Blind-Test Loudness Bias** | Louder clips unfairly feel richer to human ears | Built-in **`-22 dBFS` Equal-Loudness** playback + `≥ 5 dB` alerts + dual PortAudio/Qt audio engine |
| **5. Slow 18-Engine Runs & Wait Anxiety** | Serial cold loads take minutes; static bars look frozen | **VRAM LRU Cache + `0.0s` Hash Cache + CPU/GPU Parallel + `Fast 5 (~4s)`** + AI Aurora Live Stage |
| **6. Wrong-Language ASR Pollution** | Running Chinese ASR on global voices ruins scores | **14 Global Speech Profiles** auto-routing `FunASR (zh)` vs `Whisper (small / large-v3-turbo)` |

```mermaid
flowchart LR
    A["Multi-Source Input\nSource / Candidates / Video\nMulti-Mic / Batch Dirs"] --> B["Standardized Decode & VoIP Sim\nPyAV libopus · 25ms VAD\n9 Artifact & Spectral DSP Scans"]
    B --> C{"14-Lang & Speech/Singing Router\nSHA-256 Cache 0.0s · CPU/GPU Parallel"}
    C --> G1["G1 Naturalness (30%/35%)\nUTMOSv2 · DistillMOS · SingMOS-Pro\nNISQA-TTS · Audiobox · AI Auth · SCOREQ"]
    C --> G2["G2 Acoustic & Denoise (30%/25%)\nNISQA v2 · DNSMOS P.835\nDNSMOS Pro · TorchAudio SQUIM"]
    C --> G3["G3 Clarity & ASR (20%/10%)\nFunASR (zh CER) · Whisper-v3-turbo\nSpeechBERTScore · 40% Acoustic Clarity"]
    C --> G4["G4 Stability, Pitch & Emotion (20%/30%)\nCAM++ & F0 · WavLM-SV\nemotion2vec+ · Singing Pitch"]
    G1 & G2 & G3 & G4 --> D["9 Perceptual Veto Guards + p20 Tail\n0.0000 Deterministic Scoring & Global Weight Pill"]
    H["Human Blind / ITU MUSHRA\nBradley-Terry Elo & CV Gate"] -. Self-Evolving Weights .-> D
    D --> E["Deliverables\nS/A/B/C · vs Ref Δ · Radar · DAW Timelines\nBadcase Slices · HTML Battle Report · Trends · CI Gate"]
```

---

## 3. Desktop Studio Visual Tour

Built with PySide6 in a crisp Google Material 3 aesthetic across **6 workspaces** (Compare, Batch Bench, Blind Calib, History, Model Cache, Guided Wizard), auto-matching OS locale across **English / 简体中文 / 日本語 / 한국어** and regression-tested at `1280×720` & `1080×660`:

#### ▸ AI Aurora Acoustic-Wave Live Evaluation Stage (CPU/GPU Parallel Pipeline & Cache Hits)
<img src="docs/images/en/06_aurora_live_stage.png" width="100%" alt="AI Aurora Live Evaluation Stage" />

#### ▸ DAW-Grade 4-Track Coaxial Timeline (Onset Sync · Red-× Callouts · A-B Loop · Tab Flip)
<img src="docs/images/en/02_timeline_debug.png" width="100%" alt="Second-Level Timeline Curves" />

#### ▸ Mel-Spectrogram Comparison & 9-Guard Perceptual Diagnostics
<img src="docs/images/en/03_mel_spectrogram.png" width="100%" alt="Mel-Spectrogram Comparison" />
<img src="docs/images/en/04_diagnostics_asr.png" width="100%" alt="Diagnostics and ASR Diff" />

#### ▸ ITU-R BS.1534 MUSHRA 0–100 Blind Test & Human Self-Evolution
<img src="docs/images/en/07_mushra_blind.png" width="100%" alt="ITU MUSHRA 0-100 Calibration" />

#### ▸ 3-Tier Slim Local Model Cache (11 Core Elite · 3 Specialty · 7 Archived Legacy) & 1-Click Cleanup
<img src="docs/images/en/05_model_cache.png" width="100%" alt="Model Cache and Version Control Center" />

---

## 4. 21 Built-In Open-Source Evaluation Engines

| Group | Weight (Speech / Singing) | Built-In Open-Source Engines (15 Orgs · 21 Models) |
| :--- | :---: | :--- |
| **G1. Naturalness & Aesthetics** | **30% / 35%** | **UTMOSv2** (UTokyo) · **Microsoft DistillMOS v7** (High Human SRCC) · **SingMOS-Pro** (🎤 Singing) · **NISQA-TTS** (TU Berlin) · **Meta Audiobox** (PQ/CE) · **AI Authenticity** (MelodyMachine Wav2Vec2) · **Spectra-AASIST3** (2026 ASVspoof 5 KAN-AASIST ONNX) · **SCOREQ ONNX** (Sony/Surrey) |
| **G2. Acoustic & Denoise** | **30% / 25%** | **NISQA v2** (COL/DIS/NOI/MOS) · **Microsoft DNSMOS** (ITU-T P.835) · **DNSMOS Pro** (KTH Gaussian MOS + variance) · **TorchAudio SQUIM** (PESQ/STOI/SI-SDR) |
| **G3. Clarity & ASR** | **20% / 10%** | **FunASR Paraformer-zh** (`zh` CER + hotwords) · **OpenAI Whisper** (`small` / `large-v3-turbo` 99-lang) · **Qwen3-ASR 0.6B** (2026 Alibaba 30+ langs & 22 Chinese dialects) · **SpeechBERTScore** (CMU VERSA WavLM SSL F1) + **40% Acoustic Clarity Blend** |
| **G4. Stability, Pitch & Emotion** | **20% / 30%** | **CAM++ & F0 Prosody** (timbre, De-ID & target match) · **Microsoft WavLM-SV** (cross-lingual speaker) · **ReDimNet2-B6** (2026 VoIP-robust speaker ONNX + De-ID Gate) · **emotion2vec+** (9-class emotion) · **Singing Pitch** (🎤 65–1100 Hz octave-aligned RPA/crack) |

> **v0.46 Slim Core Architecture (`-58%` default disk footprint: `11.84 GB → ~4.96 GB`)**: **Core Elite (11)** default ON (unified `Qwen3-ASR 0.6B` across 30+ languages & 22 Chinese dialects) · **Specialty Add-ons (3)** on-demand (`SingMOS-Pro`, `Singing Pitch`, `Spectra-AASIST3`) · **Archived Legacy (7)** collapsed off by default with **1-click safe cleanup** (`~4.7 GB` reclaimable) inside **Model Cache**.

---

## 5. 14 Global Speech Profiles & Real VoIP Simulation

- **14 Native Speech Profiles**: `zh`, `en`, `ja`, `ko`, `ru` (`ё/е`-norm), `pt`, `es`, `fr`, `de`, `id`, `vi`, `th` (Thai character-level CER), `ar`, and `global` (99+ auto-detect) — bundled with **13-language gaming callout scripts & S1–S7 extreme stress scenarios** (shouting, whisper, laughter, rapid speech, plosives, singing, mechanical keyboard noise).
- **Real PyAV `libopus` VoIP Chain**: simulate **Discord 32k / 64k**, **In-Game VoIP 24k**, and **TikTok Live 48k** roundtrip compression directly inside Compare and Batch workflows.

---

## 6. Quick Start (Windows & macOS)

```bash
git clone https://github.com/hzqedison/voice-eval-lab.git
cd voice-eval-lab
```

- **Windows**: Double-click [`VoiceEvalLab.exe`](VoiceEvalLab.exe) (full studio with AI Aurora splash) or [`VoiceTestWizard.exe`](VoiceTestWizard.exe) (4-step guided wizard; auto-runs [`setup.ps1`](setup.ps1) if `.venv` is missing).
- **macOS (Apple Silicon M1–M4 / Intel)**: Double-click [`VoiceEvalLab.app`](VoiceEvalLab.app) or run `bash setup_mac.sh && open VoiceEvalLab.app`.

---

## 7. Zero System-Drive Pollution & Offline Packs

All 18 engine weights stay strictly inside `models_cache/`. Export a single `models_cache.zip` archive in **Model Cache → Export Offline Pack** to clone the complete 18-engine environment across teammates with zero internet downloads.

---

## 8. Pluggable N-Engine Architecture

Drop a new [`BaseEnginePlugin`](vc_eval/engines/base.py) subclass into [`vc_eval/engines/`](vc_eval/engines/) and register defaults in [`config.yaml`](config.yaml) — auto-discovered by GUI, Weight Breakdown Dashboard, and CLI.

---

## 9. AI Debugging Logs, CLI & CI Release Gate

```bash
# Compare with Fast-5 screening or real Discord 32k VoIP simulation
.venv/bin/python eval_vc.py --lang en --voip discord_32k compare ours_en.mp3 comp_en.mp3 --source src_en.wav --names Ours Comp

# Multi-product Batch Benchmark (Excel + Condition Matrix + Pareto Frontier + Badcase Slices + HTML Battle Report)
.venv/bin/python eval_vc.py --lang en batch --system Cand=./data/ours --system Base=./data/base --source-dir ./data/source

# Human Self-Evolution via ITU MUSHRA or Competitor Pack Import
.venv/bin/python calibrate.py --mushra ./mushra_votes.json --evolve
.venv/bin/python calibrate.py --import-pack ./competitor_pack/ --evolve

# Automated CI Release Regression Gate (non-zero exit code on score regression)
.venv/bin/python eval_vc.py ci-gate --baseline results/history/run_old.json --current results/history/run_new.json --max-drop 0.05

# Full 50-test deterministic & 6-tab x 4-language UI integrity suite
.venv/bin/python -m unittest discover -s tests -v
```

Released under the **[MIT License](LICENSE)**. See **[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)** and **[CONTRIBUTING.md](CONTRIBUTING.md)**.
