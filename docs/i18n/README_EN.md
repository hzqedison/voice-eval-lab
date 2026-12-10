<div align="center">

<img src="../../assets/voice_eval_lab.png" width="84" height="84" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**Human-Aligned, Self-Evolving Multi-Engine Voice Conversion (VC) & Speech Quality Evaluation Studio**  
*Combining authoritative open-source models, psychoacoustic "Perceptual Veto" hard guards, and ITU MUSHRA self-evolution to end "high machine score, bad human ear" forever.*

[简体中文](../../README.md) | **English** | [日本語](README_JA.md) | [한국어](README_KO.md) | [Русский](README_RU.md) | [Português](README_PT.md) | [Español](README_ES.md)

[![Version](https://img.shields.io/badge/Version-v0.49.0-1A73E8?style=flat-square)](../CHANGELOG.md)
[![Download](https://img.shields.io/badge/Download-Windows%20%7C%20macOS%20Releases-0F9D58?style=flat-square)](https://github.com/hzqedison/voice-eval-lab/releases/latest)
[![Core Elite](https://img.shields.io/badge/Core%20Elite-11%20Models%20(~4.96GB)%20%C2%B7%2021%20Total-1A73E8?style=flat-square)](#3-three-tier-slim-engine-matrix-11-core-elite--3-specialty--7-archived)
[![Human Alignment](https://img.shields.io/badge/Alignment-ITU%20MUSHRA%20%2B%20Self--Evolving-6366F1?style=flat-square)](#1-why-voice-eval-lab)
[![License](https://img.shields.io/badge/License-MIT-5F6368?style=flat-square)](../../LICENSE)

<br />

> **⚡ Ready to Run (No Git Required)**: Download `Windows-Portable.zip` or `macOS.zip` from **[GitHub Releases](https://github.com/hzqedison/voice-eval-lab/releases/latest)** → unzip & double-click `VoiceEvalLab.exe` / `VoiceEvalLab.app`. **Built-in 1-click auto-updater preserves all local models & evaluation history.**

<br />

<img src="../../docs/images/en/01_compare_overview.png" width="100%" alt="Voice Eval Lab Compare Overview" />

<sub>▲ Google Material 3 workstation: persistent top-right Global Weights & Rules Pill, 11/11 Core Ready badge, auto-update alert, live 4-language UI switcher, Source vs VC Δ, 4-axis radar, 1-click HD Battle Card PNG export, and `-22 dBFS` Equal-Loudness audition</sub>

</div>

---

## 1. Why Voice Eval Lab?

| Capability | What It Solves |
| :--- | :--- |
| **🎯 11 Core Elite Engines (~4.96 GB)** | Zero-overlap SOTA lineup (`UTMOSv2`, `DistillMOS`, `SCOREQ`, `DNSMOS Pro`, unified `Qwen3-ASR 0.6B` across 30+ languages & 22 Chinese dialects, `ReDimNet2-B6`, `emotion2vec+`) — **58% smaller** default footprint, plus 3 on-demand Specialty & 7 archived Legacy models. |
| **🛡️ 10 Perceptual Veto Guards & De-ID Cap** | Blocks real-world VC score gaming: **De-ID source-leakage hard cap (`G1 3.30 / G2 2.60`, with live Mild Beautify toggle)**, input bitrate/sample-rate fairness pre-check, metallic comb-filter harshness, vocoder buzz, F0 octave-jump glitches, cross-gender formant mismatch, 2ms chunk clicks, muddiness & `p20` tail drops; dedicated **🗣️ Speech / 🎤 Singing** routing. |
| **🧠 ITU MUSHRA 0–100 & Self-Evolution** | Native desktop & serverless H5 **ITU-R BS.1534 MUSHRA** + double-blind A/B powered by **Davidson Bradley-Terry Elo, ordinal Gwet's AC2 & Group-CV promotion gate** — continuously aligning weights to your listeners' ears, with 4 global regional presets. |
| **⚡ GPU / NPU / Apple Silicon (6–9× Faster)** | Auto-routes **CUDA FP16 + DirectML / OpenVINO / Qualcomm QNN NPU** on Windows and **PyTorch MPS GPU + CoreML ANE NPU** on macOS Apple Silicon, backed by **VRAM+RAM hot pool, SHA-256 `0.0s` cache hits & `Fast 5 (~4s)` screening**. |
| **🎛️ DAW Diagnostics · Multi-Mic · Real VoIP** | 4-track coaxial timeline (10ms onset sync / red-`×` hover callouts / A-B loop / `Tab` switching), **4-step Wizard (simultaneous multi-mic capture)**, **PyAV `libopus` VoIP burst packet-loss simulation**, paired Wilcoxon stats & CI regression gates. |

---

## 2. Desktop Visual Tour

<img src="../../docs/images/en/06_aurora_live_stage.png" width="100%" alt="AI Aurora Live Eval Stage" />

<sub>▲ **AI Aurora Acoustic-Wave Console**: 30fps multi-layer sine waves, real-time engine chip pipeline (`⚡ 0.0s` cache hit / `✓` done / `◉` parallel running) & plain-language stage commentary</sub>

<details>
<summary><b>📸 Expand More Screenshots (DAW Timeline / MUSHRA Calibration / 3-Tier Model Cache / Spectrogram & ASR Diff)</b></summary>

<br />

**1. DAW-Grade 4-Track Coaxial Timeline (10ms Onset Sync · Hover Callouts · A-B Loop)**
<img src="../../docs/images/en/02_timeline_debug.png" width="100%" alt="DAW Timeline Debug" />

**2. ITU-R BS.1534 MUSHRA 0–100 Blind Test & Human Self-Evolution**
<img src="../../docs/images/en/07_mushra_blind.png" width="100%" alt="ITU MUSHRA Calibration" />

**3. 3-Tier Slim Local Model Cache (11 Core / 3 Specialty / 7 Archived Legacy) & App Update Center**
<img src="../../docs/images/en/05_model_cache.png" width="100%" alt="Model Cache Center" />

**4. Mel Spectrogram Comparison & 9-Artifact / Word-Level ASR Diagnostics**
<img src="../../docs/images/en/03_mel_spectrogram.png" width="100%" alt="Mel Spectrogram" />
<img src="../../docs/images/en/04_diagnostics_asr.png" width="100%" alt="ASR Diagnostics" />

</details>

---

## 3. Three-Tier Slim Engine Matrix (11 Core Elite + 3 Specialty + 7 Archived)

| Tier | Default | Built-In Open-Source Engines (21 Total · Isolated in `models_cache/`) |
| :--- | :---: | :--- |
| **Core Elite (11 · ~4.96 GB)** | **ON** | **G1 Naturalness**: `UTMOSv2` · `Microsoft DistillMOS v7` · `SCOREQ ONNX`<br>**G2 Acoustics**: `NISQA v2` · `Microsoft DNSMOS P.835` · `KTH DNSMOS Pro` · `TorchAudio SQUIM`<br>**G3 Clarity**: `Qwen3-ASR 0.6B` (unified 30+ langs & 22 Chinese dialects) + acoustic clarity blend<br>**G4 Stability & Emotion**: `CAM++ & F0` · `ReDimNet2-B6` (2026 VoIP-robust speaker + De-ID Gate) · `emotion2vec+` |
| **Specialty Add-ons (3)** | **On-Demand** | 🎤 Singing Mode: `SingMOS-Pro` · `Singing Pitch (65–1100Hz + Auto Key Align + 12-TET)`<br>🛡️ Flagship Anti-Spoof: `Spectra-AASIST3` (2026 ASVspoof 5 vocoder detector ONNX) |
| **Archived Legacy (7)** | **Collapsed OFF** | `WavLM-SV` · `Meta Audiobox` · `Whisper` · `FunASR Paraformer` · `AI Authenticity` · `NISQA-TTS` · `SpeechBERT` (kept for historical replay; 1-click **Clean Legacy Cache** frees `~4.2 GB`) |

> **Grades (Max 5.0)**: **`S` ≥ 4.30** · **`A` ≥ 3.85** · **`B` ≥ 3.30** · **`C` < 3.30** · Presets: **`Core Elite (11)`** / **`Flagship (12)`** / **`Classic 8`** / **`Fast 5 (~4s)`** / **`Singing (11)`**.

---

## 4. Quick Start (Windows & macOS)

### Option 1: Portable Release ZIP (Recommended · No Git Needed)
1. Download from **[GitHub Releases](https://github.com/hzqedison/voice-eval-lab/releases/latest)**:
   - **Windows**: `VoiceEvalLab-vX.Y.Z-Windows-Portable.zip` → unzip & double-click **`VoiceEvalLab.exe`** (or **`VoiceTestWizard.exe`**)
   - **macOS (M1–M4 / Intel)**: `VoiceEvalLab-vX.Y.Z-macOS.zip` → unzip & double-click **`VoiceEvalLab.app`**
2. First launch auto-initializes `.venv` and syncs only the `~4.96 GB` Core Elite models. Future updates appear automatically as a compact **`↑ vX.Y.Z`** pill in the TopBar with 1-click upgrade or offline ZIP import.

### Option 2: Developer Source Checkout
```bash
git clone https://github.com/hzqedison/voice-eval-lab.git
cd voice-eval-lab

# Windows (auto-configures CUDA/DirectML and builds local VoiceEvalLab.exe)
powershell -ExecutionPolicy Bypass -File scripts/setup.ps1

# macOS (auto-configures Apple Silicon MPS/ANE and VoiceEvalLab.app)
bash scripts/setup_mac.sh
```

---

## 5. Documentation & Community

| Document | Details |
| :--- | :--- |
| **[Architecture, CLI, Plugins & CI Gate](../ARCHITECTURE_AND_CLI.md)** | Repo layout, 14 speech profiles, VoIP link parameters, headless CLI/batch/CI commands & plugin authoring |
| **[Audio Acquisition SOP (ZH)](../AUDIO_ACQUISITION_SOP_ZH.md)** | Multi-mic live capture & S1–S8 stress recording workflow |
| **[Changelog](../CHANGELOG.md)** | Full release history from `v0.8.0` to `v0.48.0` |
| **[Contributing](../../.github/CONTRIBUTING.md)** · **[Third-Party Licenses](../THIRD_PARTY_LICENSES.md)** | Contribution guide, model attributions & **[MIT License](../../LICENSE)** |
