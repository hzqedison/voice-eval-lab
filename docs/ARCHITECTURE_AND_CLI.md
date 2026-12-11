# Voice Eval Lab — Architecture, CLI, Plugins & CI Reference

> Companion technical guide to the main [`README.md`](../README.md). Covers Dual-Mode desktop architecture, full CLI commands, 14 global speech profiles, VoIP link simulation, plugin authoring, and CI release regression gates.

---

## 1. Repository Layout & Dual-Mode Workstation

- **Desktop Modes & Dual-Theme Studio (`gui_app.py`, `vc_eval/gui/styles.py`, `vc_eval/gui/widgets.py`)**: Instant zero-destruction in-place switching between **⚡ Pro Mode** (classic 6-tab layout: Compare, Batch Bench, Blind Calib, History, Models, Test Wizard) and **🧭 Guided Mode** (collapsible 4-unit sidebar + 4-step pipeline: Import Materials → Blind Listening → Eval & Calibrate with `LiveEvalStageWidget` → Final Report), separated by a `340ms` frosted veil transition (`_ModeTransitionVeil`), paired with instant **Swiss Acoustic Gallery (Light) ↔ Acoustic Obsidian (Dark)** theme switching, a `52px` **96-bin waveform transport deck + 1-click `A/B` toggle**, and dual-theme **Laboratory Acoustic Certificate** exports.
- **Interactive Visualization Upgrades**: `0–16 kHz` full-band Mel spectrogram with signed `A − B` residual energy heatmap & click-to-seek playback, orthogonal **2D MUSHRA** decoupling (*Naturalness/Cleanliness* vs *Target Timbre Fit*) + optional `7.0 kHz` mid-anchor, and **Batch 4-Tab Analytics** (9-col Leaderboard, Condition × Lang × Gender × Bucket Matrix, Pareto Frontier, Holm-Bonferroni Significance + De-ID / S8 Gates) with resumable `.batch_checkpoint.jsonl` and 5-sheet Excel export.

```text
voice-eval-lab/
├── .github/                  # GitHub Actions PR gate + auto-release workflow + CONTRIBUTING.md
├── assets/                   # App icons (.png/.ico/.icns) & Material 3 UI vector glyphs
├── docs/
│   ├── i18n/                 # Multilingual READMEs (EN / JA / KO / RU / PT / ES)
│   ├── images/               # Sanitized EN & ZH 11-screen showcase galleries
│   ├── ARCHITECTURE_AND_CLI.md
│   ├── AUDIO_ACQUISITION_SOP_ZH.md
│   ├── CHANGELOG.md
│   └── THIRD_PARTY_LICENSES.md
├── scripts/
│   ├── launcher/             # Windows native .exe launcher C# source & csc.exe builder
│   ├── macos/                # macOS VoiceEvalLab.app bundle template
│   ├── tools/                # Corpus builder, blind H5 exporter, loopback capture & screenshot tool
│   ├── eval_vc.py            # Main headless CLI (compare / batch / ci-gate)
│   ├── calibrate.py          # Human blind A/B & MUSHRA self-evolution CLI
│   ├── run_easy.py           # Zero-arg folder inbox quick runner
│   ├── setup.ps1             # Windows one-click environment + launcher setup
│   └── setup_mac.sh          # macOS (Apple Silicon & Intel) one-click setup
├── tests/                    # Full offline deterministic & 4-lang GUI integrity suite (68 tests)
├── vc_eval/                  # Core Python package (21 engine plugins, scoring, GUI, updater)
├── config.yaml               # Default weights, De-ID gate, penalty caps & 11 Core Elite defaults
├── gui_app.py                # Desktop workstation entry point (Pro <-> Guided switcher)
└── requirements.txt          # Python runtime dependencies
```

---

## 2. 14 Global Speech Profiles & Real PyAV `libopus` VoIP Simulation

- **14 Native Speech Profiles**: `zh`, `yue`, `en`, `ja`, `ko`, `ru` (`ё/е` normalized), `pt`, `es`, `fr`, `de`, `id`, `vi`, `th` (Thai character-level CER), `ar` (Arabic orthographic normalization), and `global` (30+ languages via unified `Qwen3-ASR 0.6B-hf`, 99+ via optional legacy Whisper).
- **S1–S8 Stress Corpus**: Shouting (`S1`), mechanical keyboard (`S2`), whisper (`S3`), laughter (`S4`), rapid speech (`S5`), BGM bleed (`S6`), plosives (`S7`), and pure noise/keyboard anti-hallucination (`S8_noise_only`).
- **Real `libopus` VoIP Profiles**:
  - `discord_64k`, `discord_32k`, `discord_32k_loss5` (Gilbert-Elliott 5% burst packet loss PLC)
  - `game_voip_24k`, `game_voip_24k_loss10` (10% burst packet loss PLC)
  - `tiktok_live_48k` (TikTok / Douyin live streaming chain)

---

## 3. CLI & CI Release Regression Gate

```bash
# Single comparison with Fast-5 screening or real Discord 32k VoIP simulation
.venv/bin/python scripts/eval_vc.py --lang en --voip discord_32k compare ours_en.mp3 comp_en.mp3 --source src_en.wav --names Ours Comp

# Multi-product Batch Benchmark (5-Sheet Excel + Resume Checkpoint + Paired Wilcoxon + Pareto Frontier + Badcases + HTML Battle Report)
.venv/bin/python scripts/eval_vc.py --lang en batch --system Cand=./data/ours --system Base=./data/base --source-dir ./data/source --checkpoint results/batch.jsonl --resume

# Human Self-Evolution via ITU MUSHRA or Competitor Pack Import (Group-CV OOF Promotion Gate)
.venv/bin/python scripts/calibrate.py --eval-csv results/batch_scores.csv --mushra ./mushra_votes.json --evolve
.venv/bin/python scripts/calibrate.py --eval-csv results/batch_scores.csv --import-pack ./competitor_pack/ --evolve

# Automated CI Release Regression Gate (exits non-zero if target system drops beyond threshold)
.venv/bin/python scripts/eval_vc.py ci-gate --baseline results/history/run_old.json --current results/history/run_new.json --max-drop 0.05

# Export Serverless Multilingual H5 Blind / MUSHRA Listening Test
.venv/bin/python scripts/tools/export_blind_web.py export --system Ours=./data/ours --system Comp=./data/comp --out ./blind_web_out

# Build S1-S8 Gaming Stress Corpus or Fetch Google FLEURS Native Dry Speech
.venv/bin/python scripts/tools/build_gaming_corpus.py build --input ./sample_audio/raw_en --out ./sample_audio/s1_s8 --mode extended
.venv/bin/python scripts/tools/build_gaming_corpus.py fetch --lang en --count 10 --out ./sample_audio/raw_en

# Run Full Offline Deterministic & 6-Tab x 4-Language Native Qt UI Integrity Test Suite
.venv/Scripts/python.exe -m unittest discover -s tests -v
```

---

## 4. Pluggable Engine Architecture (Add Engine #22 in 1 File)

1. Subclass [`BaseEnginePlugin`](../vc_eval/engines/base.py) in a new file under [`vc_eval/engines/`](../vc_eval/engines/) (auto-discovered via `pkgutil`).
2. Declare its `EngineSpec` (`key`, `name`, `source_type`, `score_columns`, `supports_cuda`, `presets`).
3. Assign its tier in [`vc_eval/engines/__init__.py`](../vc_eval/engines/__init__.py) (`CORE_ENGINE_KEYS` / `SPECIALTY_ENGINE_KEYS` / `LEGACY_ENGINE_KEYS`) and register sub-weights in [`config.yaml`](../config.yaml).
4. Add 4-language display metadata in [`vc_eval/i18n.py`](../vc_eval/i18n.py).

The desktop GUI, Global Weight Transparency Dashboard, Model Cache Manager, CLI, and HTML Battle Reports automatically discover and render the new engine.

---

## 5. Zero System-Drive Pollution & Offline Team Cache Packs

All model weights are strictly isolated inside `<project_root>/models_cache/` (never touching `~/.cache` or `C:\Users\...\`).
- **New users** download only the **11 Core Elite models (~4.96 GB)** by default.
- **Team migration**: use **Model Cache -> Export Offline Pack** (`models_cache.zip`) to share the exact verified model bundle offline across teammates.
- **Desktop Auto-Updater**: portable ZIP upgrades verify `SHA256SUMS.txt`, reject ZipSlip, preserve `models_cache/`, `results/`, `.venv/`, and `config.yaml`, and leave unchanged `.exe` launchers untouched.
