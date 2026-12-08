<div align="center">

<img src="assets/voice_eval_lab.png" width="88" height="88" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**Pluggable Multi-Engine, Cross-Lingual Speech Quality Benchmark Studio**  
*Built for real-time Voice Conversion (VC), Text-to-Speech (TTS), and global voice products — bringing objective metrics in line with human ears.*

[简体中文](README.md) | **English** | [日本語](README_JA.md) | [한국어](README_KO.md) | [Русский](README_RU.md) | [Português](README_PT.md) | [Español](README_ES.md)

[![Version](https://img.shields.io/badge/Version-v0.34.0-1A73E8?style=flat-square)](CHANGELOG.md)
[![Engines](https://img.shields.io/badge/Open--Source%20Engines-15%20Models%20%C2%B7%2010%20Orgs-1A73E8?style=flat-square)](#4-15-built-in-open-source-evaluation-engines)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20(M1--M4%20%26%20Intel)-137333?style=flat-square)](#6-quick-start-windows--macos)
[![UI Languages](https://img.shields.io/badge/UI%20i18n-EN%20%C2%B7%20%E4%B8%AD%E6%96%87%20%C2%B7%20%E6%97%A5%E6%9C%AC%E8%AA%9E%20%C2%B7%20%ED%95%9C%EA%B5%AD%EC%96%B4-4285F4?style=flat-square)](#3-desktop-studio-visual-tour)
[![Speech Languages](https://img.shields.io/badge/Speech%20Profiles-ZH%20%C2%B7%20EN%20%C2%B7%20JA%20%C2%B7%20KO%20%C2%B7%20RU%20%C2%B7%20PT%20%C2%B7%20ES%20%C2%B7%2099%2B-F9AB00?style=flat-square)](#5-cross-lingual-speech-profiles)
[![Determinism](https://img.shields.io/badge/Reproducibility-0.0000%20Zero%20Drift-0F9D58?style=flat-square)](#2-why-voice-eval-lab)
[![License](https://img.shields.io/badge/License-MIT-5F6368?style=flat-square)](LICENSE)

[Highlights](#1-key-highlights) · [Why Voice Eval Lab](#2-why-voice-eval-lab) · [Visual Tour](#3-desktop-studio-visual-tour) · [15 Engines](#4-15-built-in-open-source-evaluation-engines) · [Cross-Lingual](#5-cross-lingual-speech-profiles) · [Quick Start](#6-quick-start-windows--macos) · [Plugins](#8-pluggable-n-engine-architecture) · [AI Debug & CLI](#9-ai-debugging-logs--cli)

<br />

<img src="docs/images/en/01_compare_overview.png" width="100%" alt="Voice Eval Lab Compare Overview" />

<sub>▲ Google Material 3 native desktop workstation: live 4-language UI switcher, Source vs VC relative Δ deltas, prioritized R&D tuning cards, 4-axis capability radar, Equal-Loudness audition bar, and one-click AI debug log export</sub>

</div>

---

## 1. Key Highlights

- **13 Authoritative Open-Source Engines from 9 Organizations**: Combines independent models from UTokyo Sarulab, TU Berlin, Meta Research, Microsoft Research (DNSMOS & WavLM-SV), PyTorch, OpenAI, Alibaba DAMO, Sony/Univ. of Surrey (NeurIPS), and MelodyMachine (Wav2Vec2 Anti-Spoof) across 4 balanced capability groups — preventing single-model blind spots.
- **Psychoacoustic Human-Ear Alignment**:
  - **Active Speech Frame Gating**: Every sliding-window engine skips leading/trailing silence so pauses never trigger bogus `0.40` MOS dips.
  - **Worst-20% Tail Penalty (`p20`)**: Blends `0.78 × mean + 0.22 × p20` on `UTMOSv2` and `SCOREQ` to surface brief metallic glitches.
  - **Effective Bandwidth, Pitch/Accent Drift & Micro-Glitch Detection**: Computes 98% spectral bandwidth (`effective_bw98_hz`), `0.80 F0 + 0.20 Energy` prosody fidelity (`prosody_f0_corr`), `0.7–3.5 kHz` mid-band HNR (`mid_hnr_db`), wet-breath smear, `4kHz+` impulse glitches (`hf_glitch_per_10s`), and near-0 dBFS limiter stress (`0.0000` drift).
  - **DAW-Grade 1:1 Coaxial Waveform Scrub Bar & Speech-Onset Alignment**: Adds a 4th `sharex` **Active Waveform & 1:1 Synced Progress Bar** directly beneath the 3 timeline curves (exact pixel-locked vertical blue cursor & draggable scrub knob) plus a **`Sync Onset`** toggle using 10ms energy cross-correlation so clips with different pre-roll silence align word-for-word during `Tab` A/B flipping.
  - **Speech / Singing Evaluation Domain & Dedicated Singing Engines (`SingMOS-Pro` + 65–1100 Hz Pitch/Crack)**: Switch to **🎤 Singing / Cover** in one click to auto-enable **ICASSP / VoiceMOS `SingMOS-Pro`** and **65–1100 Hz octave-aligned intonation & vocal crack detection**, paired with the `35/25/10/30` singing weight preset and relaxed singing guards.
  - **In-Chart Floating Red-× Anomaly Hover Callouts**: Hovering directly over any red `×` dip inside Timeline Curves (or top anomaly chips) highlights the point with a halo and pops a dark contextual diagnosis card right beside the marker; clicking rewinds `0.4s` for instant A/B auditioning.
  - **Cross-Platform Dual-Engine Audition Architecture (macOS Core Audio / Windows WASAPI + QtMultimedia Fallback)**: Primary stereo PortAudio playback with live output device switching, hot-plug refresh, bidirectional `-22 dBFS` equal-loudness normalization + soft limiter, and hardened stereo `PCM_16` Qt fallback with explicit error telemetry.
- **Fast Model Sync & Team Offline Pack**: Real byte-range endpoint speed benchmarking (disabling `hf_xet` bypass on mirrors), 3-lane concurrent model sync, sanitized download diagnostic logs, and one-click `models_cache.zip` offline pack export/import.
- **Bit-Exact `0.0000` Reproducibility & Pluggable N-Engine Design**: Pure-ASCII repo, live UI switching across **English / 简体中文 / 日本語 / 한국어**, native **Windows** & **macOS** launchers, and 1-file plugin auto-discovery under [`vc_eval/engines/`](vc_eval/engines/).

---

## 2. Why Voice Eval Lab?

| Common Evaluation Pitfall | Why Naive Scripts Fail | How Voice Eval Lab Solves It |
| :--- | :--- | :--- |
| **1. Single-Model Gaming** | Over-aggressive denoising sounds synthetic yet boosts DNSMOS | **4-group, 13-engine cross-validation** (including AI Authenticity & global WavLM-SV) |
| **2. Silence-Window Crashes** | Leading/trailing pauses tank sliding-window min MOS | **25 ms active-speech frame gate** evaluates only real voiced speech |
| **3. Averaging Away Glitches** | A 2 s glitch inside a 30 s clip barely moves the overall mean | **`0.78 mean + 0.22 p20`** tail penalty + clickable anomaly chips & A-B loop inspection |
| **4. Fake 48 kHz Muffling** | Upsampled files mask a 3.7 kHz vocoder cutoff or flat pitch | **98% Effective Bandwidth**, **0–8 kHz Mel-Spectrogram**, and **Actionable R&D Insights** |
| **5. Loudness Bias in Blind Tests** | A louder sample feels richer in casual listening | Built-in **Equal Loudness (`-22 dBFS`)** playback + `≥ 5 dB` mismatch alerts |
| **6. Wrong-Language ASR Pollution** | Chinese ASR on overseas speech wrecks scores | Auto-routes between **FunASR (zh)** and **Whisper (99 langs)** |

```mermaid
flowchart LR
    A["Audio Input\nSource Ref / Candidates / Batch Dirs"] --> B["Standardized Decode & Full-Band DSP\nActive RMS · Noise Floor · 98% BW · F0 Dyn"]
    B --> C{"Language Profile Router\nzh / en / ja / ko / ru / pt / es / global"}
    C --> G1["G1 Naturalness (30%)\nUTMOSv2 · NISQA-TTS\nAudiobox · AI Auth · SCOREQ"]
    C --> G2["G2 Acoustic & Denoise (30%)\nNISQA v2 · DNSMOS\nTorchAudio SQUIM"]
    C --> G3["G3 Clarity & ASR (20%)\nFunASR (zh CER)\nOpenAI Whisper (99 Langs WER/CER)"]
    C --> G4["G4 Stability & Target (20%)\nCAM++ · WavLM-SV\nF0 Prosody · emotion2vec+"]
    G1 & G2 & G3 & G4 --> D["Perceptual p20 Tail Blending\n0.0000 Deterministic Scoring & Insights"]
    D --> E["Deliverables\nS/A/B/C · vs Ref Δ · Radar · DAW Timelines\nMel-Spectrogram · Excel · AI Debug Log"]
```

---

## 3. Desktop Studio Visual Tour

Built with PySide6 in a clean Google Material 3 aesthetic across **6 workspaces** (Compare, Batch Bench, Blind Calib, History, Model Cache, Guided Wizard):

<img src="docs/images/en/02_timeline_debug.png" width="100%" alt="Second-Level Timeline Curves" />

<img src="docs/images/en/03_mel_spectrogram.png" width="100%" alt="Mel-Spectrogram Comparison" />

<img src="docs/images/en/04_diagnostics_asr.png" width="100%" alt="Diagnostics and ASR Diff" />

<img src="docs/images/en/05_model_cache.png" width="100%" alt="Model Cache and Version Control Center" />

---

## 4. 15 Built-In Open-Source Evaluation Engines

| Group | Weight (Speech / Singing) | Built-In Open-Source Engines (10 Orgs · 15 Models) |
| :--- | :---: | :--- |
| **G1. Naturalness** | **30% / 35%** | **UTMOSv2** (UTokyo) · **SingMOS-Pro** (🎤 ICASSP/VoiceMOS Singing) · **NISQA-TTS** (TU Berlin) · **Meta Audiobox** (PQ/CE) · **AI Authenticity** (MelodyMachine Wav2Vec2) · **SCOREQ ONNX** (Sony/Surrey) |
| **G2. Acoustic & Denoise** | **30% / 25%** | **NISQA v2** (COL/DIS/NOI/MOS) · **Microsoft DNSMOS** (ITU-T P.835) · **TorchAudio SQUIM** (PESQ/STOI/SI-SDR) |
| **G3. Clarity & ASR** | **20% / 10%** | **FunASR Paraformer-zh** (`zh` CER + hotwords) · **OpenAI Whisper-small** (99-lang WER/CER + auto Source ASR) |
| **G4. Stability, Pitch & Emotion** | **20% / 30%** | **CAM++ & F0 Prosody** (3D-Speaker timbre, De-ID & target match) · **Microsoft WavLM-SV** (global cross-lingual speaker match) · **emotion2vec+** (9-class universal emotion) · **Singing Pitch** (🎤 65–1100 Hz octave-aligned RMSE/RPA/crack) |

---

## 5. Cross-Lingual Speech Profiles

| Profile | Code | Active ASR Engine | Error Metric | Best For |
| :--- | :---: | :--- | :---: | :--- |
| **Chinese** | `zh` | FunASR Paraformer-zh | **CER** | Chinese VC, livestreaming, TTS |
| **English** | `en` | OpenAI Whisper-small | **WER** | English VC, dubbing, voice agents |
| **Russian** | `ru` | OpenAI Whisper-small | **WER** (`ё/е`-norm) | CIS/Russian FPS gaming VC |
| **Portuguese (Brazil)** | `pt` | OpenAI Whisper-small | **WER** (NFC-norm) | Brazil gaming VC, GTA RP |
| **Spanish** | `es` | OpenAI Whisper-small | **WER** (NFC-norm) | LATAM & Spanish VC / TTS |
| **Japanese** | `ja` | OpenAI Whisper-small | **CER** | Japanese VC, VTuber & anime voice |
| **Korean** | `ko` | OpenAI Whisper-small | **CER** | Korean VC & conversational TTS |
| **Global** | `global` | OpenAI Whisper-small (Auto) | **WER / CER** | Multilingual & 99-lang clips |

---

## 6. Quick Start (Windows & macOS)

```bash
git clone https://github.com/hzqedison/voice-eval-lab.git
cd voice-eval-lab
```

- **Windows**: Double-click [`VoiceEvalLab.exe`](VoiceEvalLab.exe) (full studio) or [`VoiceTestWizard.exe`](VoiceTestWizard.exe) (4-step guided wizard; auto-runs [`setup.ps1`](setup.ps1) if `.venv` is missing).
- **macOS (Apple Silicon M1–M4 / Intel)**: Double-click [`VoiceEvalLab.app`](VoiceEvalLab.app) or run `bash setup_mac.sh && open VoiceEvalLab.app`.

---

## 7. Zero System-Drive Pollution & Offline Packs

All weights stay strictly inside `models_cache/`. Export a single `models_cache.zip` archive in **Model Cache → Export Offline Pack** to clone the complete 11-engine environment across teammates in seconds.

---

## 8. Pluggable N-Engine Architecture

Drop a new [`BaseEnginePlugin`](vc_eval/engines/base.py) subclass into [`vc_eval/engines/`](vc_eval/engines/) and register defaults in [`config.yaml`](config.yaml).

---

## 9. AI Debugging Logs & CLI

```bash
.venv/bin/python eval_vc.py --lang en compare ours_en.mp3 comp_en.mp3 --source src_en.wav --names Ours Comp
.venv/bin/python eval_vc.py --lang en batch --system Cand=./data/ours --system Base=./data/base --source-dir ./data/source
.venv/bin/python -m unittest discover -s tests -v
```

Released under the **[MIT License](LICENSE)**. See **[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)** and **[CONTRIBUTING.md](CONTRIBUTING.md)**.
