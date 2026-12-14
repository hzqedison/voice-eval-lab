# Voice Eval Lab — Architecture, CLI, Plugins & CI Reference

> Companion technical guide to the main [`README.md`](../README.md). Covers Dual-Mode desktop architecture, full CLI commands, 14 global speech profiles, VoIP link simulation, plugin authoring, and CI release regression gates.

---

## 1. Repository Layout & Dual-Mode Workstation

- **Desktop Modes & Dual-Theme Studio (`gui_app.py`, `vc_eval/gui/styles.py`, `vc_eval/gui/widgets.py`)**: Instant zero-destruction in-place switching between **⚡ Pro Mode** (6-tab layout: Compare, Batch Bench, Blind Calib, History, Models, Test Wizard) and **🧭 Guided Mode** (4-step pipeline: Import Materials → Blind Listening → Eval & Calibrate with `LiveEvalStageWidget` → Final Report), sharing the unified **Cloud Mist Left Sidebar**, separated by a `340ms` frosted veil transition (`_ModeTransitionVeil`), paired with instant **Cloud Indigo Soft-SaaS (Light, default) ↔ Obsidian Indigo (Dark)** theme switching, a `52px` **96-bin waveform transport deck + 1-click `A/B` toggle**, live free-VRAM guards, 15/17 perceptual veto rules, and dual-theme **Laboratory Acoustic Certificate** exports.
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
│   ├── mvc2-evaluation/      # MVC2 local workbench, AI blind listening & risk screening specs
│   └── THIRD_PARTY_LICENSES.md
├── scripts/
│   ├── launcher/             # Windows native .exe launcher C# source & csc.exe builder
│   ├── macos/                # macOS VoiceEvalLab.app bundle template
│   ├── tools/                # Corpus builder, blind H5 exporter, loopback capture & screenshot tool
│   ├── eval_vc.py            # Main headless CLI (compare / batch / ci-gate)
│   ├── calibrate.py          # Human blind A/B & MUSHRA self-evolution CLI
│   ├── ai_listen.py          # Anonymous ACP AI blind judging, risk screening & offline listening packs
│   ├── local_run.py          # Persistent SQLite MVC2 local workbench & dry-voice runner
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

---

## 6. Web Studio Deployment (LAN Sharing, GitHub Pages & External HTTPS Tunnel)

Voice Eval Lab ships a zero-dependency Python 3.12 HTTP/SSE Web Studio (`scripts/web_app.py`) with a single-concurrency GPU serialization queue (`_eval_sem`), automatic 1-hour / 30-job temp directory pruning, and optional token protection:

1. **Company LAN Sharing (Full Multi-Engine GPU Server)**:
   ```powershell
   # Bind all interfaces so teammates on the LAN can evaluate directly on this GPU host
   .venv\Scripts\python.exe scripts\web_app.py --host 0.0.0.0 --port 8766

   # Open Windows Defender Firewall inbound TCP port (run once in elevated PowerShell)
   New-NetFirewallRule -DisplayName "VoiceEvalLab Web 8766" -Direction Inbound -Protocol TCP -LocalPort 8766 -Action Allow
   ```
   Concurrent `POST /api/evaluate` uploads automatically enter a FIFO queue (`status: "queued"` with live `queue_position`) so an 8 GB VRAM GPU never OOMs under simultaneous team usage.

2. **Zero-Cost Public GitHub Pages Static Deployment (`.github/workflows/pages.yml`)**:
   - Every push to `main` (or manual `workflow_dispatch`) runs `python scripts/web_app.py --export-static _site` using only lightweight Python dependencies (`numpy`, `scipy`, `pyyaml`, `soundfile` — zero `torch` or `PySide6`) and publishes the standalone static arena, 21-engine whitepaper, 12-archetype rank audit, and browser-side Web Audio DSP pre-evaluation to GitHub Pages.

3. **External HTTPS GPU Tunneling (Token-Protected)**:
   ```powershell
   # Protect GPU evaluation uploads with a shared team token (header X-Access-Token or ?token=...)
   .venv\Scripts\python.exe scripts\web_app.py --host 127.0.0.1 --port 8766 --access-token "your-team-secret"

   # Expose securely over HTTPS via Cloudflare Tunnel (or Nginx reverse proxy with TLS + SSE buffering off)
   cloudflared tunnel --url http://127.0.0.1:8766
   ```
   Public read-only endpoints (`/`, `/api/health`, `/api/showcase`, `/api/engines`, `/api/rank-audit`, `/api/blind/vote`) stay accessible without a token, while `POST /api/evaluate` returns `401 Unauthorized` unless a valid `X-Access-Token` is provided.
