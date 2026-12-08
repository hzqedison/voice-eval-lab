# Changelog

## Versioning Policy

- Baseline release starts at **`v0.8.0`**.
- Iterative updates increment the minor digit by default (`0.8.0` -> `0.9.0` -> `0.10.0` ...).
- Major digit (`1.0.0`, `2.0.0`, ...) increments only upon explicit product owner confirmation.

---

## [v0.8.0] - 2026-12-08

### Fixed
- **macOS & China Mirror Model Sync Stalls**:
  - Fixed `UTMOSv2` downloading the entire multi-fold HuggingFace repository instead of the single required checkpoint (`fold0_s42_best_model.pth`, ~780 MB).
  - Reduced `openai/whisper-small` sync footprint by ignoring duplicate TensorFlow/Flax/PyTorch legacy binaries (`*.h5`, `*.msgpack`, `pytorch_model.bin`).
  - Live-synced `huggingface_hub.constants.ENDPOINT` on mirror switching, explicitly passed `endpoint=` to downloads/API calls, added automatic fallback to `https://hf-mirror.com`, and added a pre-sync `models_cache/` writability check (catching read-only `/Applications` installs on macOS).
  - Added live written-MB speed telemetry during model sync in the Model Cache tab.

### Added
- **4-Step Visual Beginner Wizard ([`VoiceTestWizard.exe`](VoiceTestWizard.exe))**: Recording studio with 12-line gaming prompt scripts, FLEURS native speech fetcher, 4-condition benchmark synthesizer, VB-Cable loopback capture, 11-engine batch eval handoff, and zero-backend multilingual blind-test web exporter + `p-value` analyzer.
- **Direct Video Container Evaluation (`.mp4` / `.mov` / `.mkv` / ...)**: Audio-only PyAV demuxing for DingTalk/OBS recordings, equal-loudness playable WAV cache, multi-track detection notes, and one-click batch 48 kHz `.wav` extraction.
- **Unified Versioning**: Displayed active version `v0.8.0` in main desktop titlebar, TopBar badge, `vc_eval/__init__.py`, and macOS `VoiceEvalLab.app/Contents/Info.plist`.
