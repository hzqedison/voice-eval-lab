# Changelog

## Versioning Policy (`a.b.c`)

- Baseline release starts at **`v0.8.0`**.
- **Feature / capability changes (`b + 1`, `c` reset to `0`)**: new features, compatibility expansion, or engine/scoring/UI updates (`0.65.0 -> 0.66.0`).
- **Bug fixes (`c + 1`)**: pure defect/regression hotfixes with no feature changes (`0.66.0 -> 0.66.1`).
- **Major (`a + 1`)**: increments (`1.0.0`, `2.0.0`, ...) only upon explicit product owner confirmation.

---

## [v0.72.3] - 2026-12-29

### Standalone Workbench Headless Audit Fixes & Kettu Visual Polish
- **Same-Origin Favicon & Kettu Brand Mark (`vc_eval/workbench/static/favicon.svg`, `vc_eval/workbench/server.py`, `vc_eval/workbench/static/index.html`)**:
  - Served same-origin `/favicon.svg` in the `server.py` static asset allowlist (compatible with strict `Content-Security-Policy: default-src 'self'`), eliminating `/favicon.ico` 404 console errors on every workbench load.
  - Replaced the legacy `#4B6BFB -> #6A63FF` SVG header logo with the Kettu dark squircle (`#18181B`) + white side bars + Fox Orange (`#F2581B`) center bar.
- **Duplicate Submit Race & Stateful Button Gating (`vc_eval/workbench/static/app.js`)**:
  - Added `submittingDraft` plus `location.hash === "#draft"` route gating in `refreshGroups()` and `act("submit")`, closing both slow-create mid-flight refreshes and fast-create/delayed-detail transitions where the old submit button remains in the DOM; failed submits cleanly restore retryability.
  - Updated `selection()` to accurately disable `all`, `none`, and both `draft` buttons (counting deduplicated `output` versions `1..32`, not raw asset count) with descriptive tooltips, and stopped the global click handler `finally` from unconditionally resetting stateful buttons (`#dry-start`, `submit`, `all`/`none`/`draft`) to `disabled = false`.
- **Dry-Run UX & Legacy Indigo Cleanup (`vc_eval/workbench/static/dry.js`, `listening.js`, `style.css`, `listening.css`)**:
  - Wrapped `drySummary()` links in `<div class="row">` and added a disabled-state `title` tooltip on `#dry-pitch` in `speech` mode.
  - Switched the output waveform track (`listening.js`) from `#4b62ed` to crisp Kettu charcoal `#27272A` and replaced remaining legacy indigo/blue hexes across `style.css` and `listening.css`.
- **Silent Release Gate & Continuity (`.github/scripts/notify_dingtalk_release.py`)**:
  - Added `SKIP_NOTIFY_TAGS = frozenset({"v0.72.3"})` in the shared release notifier so both `release.yml` and `notify-dingtalk.yml` silently skip `v0.72.3` while keeping other tags unchanged.
  - Kept `SCORING_VERSION = "0.71.1"` untouched.

## [v0.72.2] - 2026-12-29

### Live-Verified UI Interaction, Domain-Isolated Calibration & Tablet Responsive Fixes
- **Web Studio Blind Calibration & Cross-Domain Integrity (`vc_eval/web/static/app.js`, `vc_eval/web/server.py`, `vc_eval/web/static/styles.css`)**:
  - Disabled `#runCalibrateBtn` at `0` A/B votes and unrated (`null`-initialized) MUSHRA sessions while preserving legitimate `0`-point scores (`hasCurrentBlindRatings()`), synchronously cleared old MUSHRA trials/scores before async rebuild fetches, and locked calibration during in-flight requests to block double-submit races.
  - Made Web blind calibration strictly domain-aware (`speech` vs `singing`, rejecting `mixed` on both client and `/api/blind/calibrate` server BEFORE record normalization): submits the blind dataset's real `content_type` and domain-matched baseline weights instead of mutated opposite-domain sidebar weights, reconciles `evalContentSelect`/`evalPresetSelect` on `#applyCalibratedWeightsBtn` so calibrated weights actually recompute matching results, and blocks cross-domain weight application or applying while an evaluation is running.
  - Locked `.remove-chip-btn`, `#micDrawerToggleBtn`, `#micTargetSelect`, dropzones (`.is-disabled` + click/drop guards), and `#applyCalibratedWeightsBtn` while `state.evalRunning` is active; disabled empty `#clearEvalBtn` and 0-anomaly Timeline Prev/Next buttons.
  - Fixed `<=1380px` `.status-chip` mid-label truncation (`● 本地推理 15/22`) and `768px` tablet bottom transport dock right-edge timecode clipping.
- **Desktop PySide6 Domain-Isolated Calibration & Stale Preview Cleanup (`vc_eval/gui/tab_blind.py`, `vc_eval/gui/tab_compare.py`, `vc_eval/gui/workflow_pages.py`, `vc_eval/mushra.py`, `gui_app.py`)**:
  - Cleared stale calibration reports from both `BlindCalibrationTab.txt_cal` and Guided Step 3 `WorkflowEvalCalibPage.txt_preview` on invalidation (without clobbering machine evaluation summaries from `set_done()`).
  - Added monotonic `_calib_seq` + active mode/domain guards on background `EvalWorker` completion/error callbacks so mid-flight mode/domain switches or edits never commit stale calibration results.
  - Preserved per-row `content_type` (`speech` / `singing`) when importing Compare items or close-pair blind handoffs into A/B or MUSHRA (`get_loaded_vc_items_with_types()` + `build_mushra_trial()`), isolated `eval_cache` per domain (`_eval_cache_by_domain`), rejected mixed speech+singing combined calibration, fitted against the matching domain's baseline weights, and exported/applied calibrated weights strictly to the matching domain (`weights` vs `singing_weights`) while guarding active Compare runs.
- **Scoring & Checkpoint Continuity**:
  - Kept `SCORING_VERSION = "0.71.1"` untouched.

## [v0.72.1] - 2026-12-29

### UI Interaction & State Logic Hardening (Desktop PySide6 + Web Studio)
- **Desktop PySide6 Clickability & State Sync (`gui_app.py`, `vc_eval/gui/tab_blind.py`, `vc_eval/gui/workflow_pages.py`, `vc_eval/gui/tab_batch.py`, `vc_eval/gui/tab_compare.py`, `vc_eval/gui/tab_history.py`, `vc_eval/gui/styles.py`)**:
  - Fixed invisible white active sidebar nav icons on Kettu Light theme (`_switch_page` now uses `tok["ink"]` consistently with `_apply_sidebar_visual_state`).
  - Synchronized Blind Tab A/B ↔ MUSHRA mode switching (`set_eval_mode`): refreshes trial table, question banner, and empty-state buttons (`btn_mushra_save_next` starts disabled), preventing stale rows or dead enabled buttons.
  - Unified Desktop calibration gating across A/B, MUSHRA, and Guided Mode Step 3: enforces promotion/screening gates (`can_apply_calibration()`), invalidates stale `last_fit` on vote/rating/rating-style/2D-mode edits, disables reveal during background calibration, and reliably re-enables retry after calibration failure.
  - Fixed Batch Tab `_on_err()` rollback to restore `btn_export_badcases`, `btn_open_html`, and `btn_open_wb` when previous results/reports exist.
  - Fixed Compare Tab `_restore_after_aborted_or_failed_run()` so single-clip evidence buttons (`btn_open_blind_pair`, `btn_replay_segment`, `btn_ev_jump_tl`) match exact peer/path eligibility instead of enabling dead controls.
  - Fixed History Tab `_compare_selected()` to switch back to the Details sub-tab automatically and `_delete_selected()` to clear stale deleted details; resolved `PrimaryBtn` `min-height` conflict with compact 23px/32px buttons.
- **Web Studio Clickability, Transport & Cross-Domain Protection (`vc_eval/web/static/app.js`, `index.html`, `styles.css`)**:
  - Fixed bottom transport `⇄ A/B 瞬切` (`toggleSourceCandidateAB`) getting stuck on itself in Direct PK and Blind A/B modes (added `this.lastCandidateKey !== this.activeKey`), and synced `dockPlayBtn`/`dockStopBtn`/`dockAbFlashBtn` disabled states with track count.
  - Preserved Blind Session A/B votes, MUSHRA ratings, and Calibration Report when switching across `session` / `report` / `audit` sub-views unless dataset/protocol/anchor changes or user clicks Shuffle/Rebuild.
  - Hardened Web calibration gating: editing A/B votes, MUSHRA ratings, 2D toggle, or 5-level ↔ 0–100 rating style invalidates stale reports and in-flight requests (`blindCalibSeq`), and `canApplyCalibrationReport()` enforces both screening pass and promotion gate on button state and click handler.
  - Connected sidebar `evalPresetSelect` (`voip_comm` ↔ `clarity_first`, `singing_pro`, etc.) and `evalContentSelect` bidirectionally with weight presets and rules, locked all config controls during active evaluation, and isolated cross-domain pending configs (`pendingCrossDomain`) so switching Speech ↔ Singing never recomputes old-domain results or mislabels exported certificates/logs.
  - Fixed dead/unclickable-looking buttons across mobile rerun/retry, empty Blind/MUSHRA ref controls, empty/waveform-only/static Latency actions, initial `Kettu Light` label, and added unified `:disabled` CSS states.
  - Hardened Windows loopback `Connection: close` responses in `vc_eval/web/server.py` (`WebEvalServer.shutdown_request`) to drain peer EOF briefly before `SHUT_WR`, preventing sporadic `WSAECONNRESET (10054)` on multi-KB API responses.
- **Scoring & Checkpoint Continuity**:
  - Kept `SCORING_VERSION = "0.71.1"` untouched.

---

## [v0.72.0] - 2026-12-29

### Kettu Workbench UI Overhaul (Desktop PySide6 + Web Studio + Mobile + Workbench & Listening)
- **Kettu Design System (`vc_eval/gui/styles.py`, `vc_eval/web/static/styles.css`)**:
  - Rebuilt Light (default) and Dark palettes around Kettu's quiet gray desk (`#F0F0F2`) + floating rounded white sheets (`#FFFFFF`) in Light and pure achromatic charcoal (`#0E0E10` / `#161618` / `#1D1D20` / `#2A2A2D`, zero blue tint) in Dark.
  - Adopted surgical Fox Orange (`#F2581B`) beacons, solid near-black (`#18181B`) / near-white (`#F4F4F5`) primary CTAs, tactile neutral segmented controls, and soft macOS semantic washes.
- **Desktop PySide6 Floating Shell & Contrast Fixes (`gui_app.py`, `vc_eval/gui/shell.py`, `vc_eval/gui/widgets.py`, `vc_eval/gui/eval_stage.py`)**:
  - Wrapped workspace in `QFrame#FloatingWorkspaceSheet` with frameless left sidebar and floating rounded `AudioPlayerBar` capsule featuring crisp ink waveform bars and Fox Orange playhead needle.
  - Fixed active sidebar/mode/transport icon and text contrast for Kettu neutral surfaces, updated `AcousticScoreSeal` and brand squircle, and swept legacy blue/navy hexes across `eval_stage.py`, `tab_compare.py`, `tab_blind.py`, `tab_wizard.py`, `debug_charts.py`, `battle_card.py`, `guides.py`, and `splash.py`.
- **Batch Table Truncation Fix (`vc_eval/gui/tab_batch.py`)**:
  - Unified initialization and populated dynamic column widths (covering mixed speech/singing and paired source columns) via `_apply_sum_table_column_widths(...)` so 3-decimal metrics and `PASS` gate labels never truncate.
- **Web Studio, Mobile, Workbench & Listening Sync**:
  - Switched Web Studio desktop shell to floating rounded workspace sheet on quiet desk, defaulted `state.theme` to `"light"` while preserving saved user preference, verified tablet/mobile breakpoints (`<= 960px` / `<= 900px` / `<= 640px`), and synced `workbench/static/` and `web/static/listening.html`.
- **Scoring & Checkpoint Continuity**:
  - Kept `SCORING_VERSION = "0.71.1"` untouched so existing `v0.71.1` batch checkpoints resume seamlessly under `v0.72.0`.

---

## [v0.71.1] - 2026-12-27

### Bugfixes (Codex Audit `VEL-20261227-01-AUDIT`)
- **Web Singing Weight Override (`vc_eval/web/server.py`)**: Route `weights_override` and serialized certificate / rules breakdown weights to `cfg["singing_weights"]` and `singing_weights_override` when `content_type == "singing"` so live singing slider updates affect actual scores, grades, and rankings.
- **Batch Engine-Failure Accounting & Retry Preservation (`vc_eval/gui/workers.py`, `vc_eval/batch_analytics.py`)**: Inspect `get_result_eval_coverage()` before marking a batch item `ok`; record engine-failed items as errors and keep the checkpoint file for retry. Also treat legacy `status="ok"` checkpoint rows carrying `has_failed_engines=True` as pending on reload.
- **Batch Checkpoint Input Fingerprinting (`vc_eval/batch_analytics.py`)**: Include streaming SHA-256 content fingerprints of the candidate audio, paired source audio, optional target audio, plus `ref_text` and `hotwords` inside `batch_item_key()` so replacing audio or editing text/hotwords invalidates only the affected clips instead of reusing stale scores.

---

## [v0.71.0] - 2026-12-25

### Single-Clip Workflow, Plain-Language Evidence, Honest Attribution & Mobile Zero-Upload UX
- **Non-Blocking Single-Clip & Optional-Source Workflow (`vc_eval/gui/tab_compare.py`, `vc_eval/gui/workflow_pages.py`)**:
  - Allowed running Mode 1 evaluations with optional source reference directly from the Professional Workbench (`D-1=B`), added dynamic run button labeling, and highlighted skipping blind listening in Guided Single mode (`n == 1`).
  - Single-clip re-tests («复测本条», `D-3=A`) keep the full left candidate list, per-item speech/singing types, and history intact while displaying the single-clip result with an explicit notice banner and restoring previous export state/buttons cleanly on cancel or all-failed runs.
- **Plain-Language Evidence Summary, Aligned Jump-to-Listen & Duplicate-Name Safety (`vc_eval/scoring.py`, `vc_eval/audio_io.py`, `vc_eval/gui/debug_charts.py`, `vc_eval/gui/tab_compare.py`)**:
  - Added a persistent top `evidence_banner_card` (visible even when the rank table is expanded) showing plain verdict, 3-bucket evidence boundaries (including 3-state target reference tracking with legacy fallback), and one-click aligned jump-to-listen.
  - Added bidirectional short-segment expansion (`min_win = min(0.8, dur)`) without inventing timestamps beyond audio duration, and keyed onset offsets, series artists, anomalies, and playback targets by unique `sample_uid` to eliminate duplicate-basename collisions.
- **Honest Unattributed Defect Bucket & Per-Domain Weight Isolation (`vc_eval/scoring.py`, `vc_eval/diagnostics_ai.py`, `vc_eval/html_report.py`, `vc_eval/gui/tab_batch.py`, `vc_eval/gui/tab_compare.py`, `vc_eval/gui/battle_card.py`)**:
  - Added `unattributed_or_unknown` so missing-source runs, engine errors, unmapped diagnostics, and missing source baselines are never mislabeled as model defects or false healthy summaries; fixed `_source_supports_diagnostic` to check actual metric keys (`effective_bw98_hz`, `peak_db`, `nisqa_*`, `utmosv2_min`, `singmos_min`, `clip_pct`, `mid_hnr_db`, `cpps_db`).
  - Isolated per-domain weights (`_build_eval_cfg()` / `_get_weight_pill_summary`), fixed single-clip `Single` / 5-state delta labels, and elided long dual-domain battle-card weight pills cleanly.
- **Close-Score Blind A/B Entry (`vc_eval/scoring.py`, `vc_eval/gui/tab_blind.py`, `gui_app.py`)**:
  - Added `find_closest_comparable_peer` (`BLIND_SUGGEST_MARGIN = 0.08`), fixed `_sync_player_ab_pair` against `total_score=None` crashes, and added `import_specific_pair_and_start` switching directly into A/B mode with the exact close-score pair.
- **Web Static/Mobile Zero-Upload First-Screen UX & Async Guards (`vc_eval/web/server.py`, `vc_eval/web/showcase.py`, `vc_eval/web/static/index.html`, `vc_eval/web/static/styles.css`, `vc_eval/web/static/app.js`)**:
  - Added explicit runtime mode markers (`<meta name="vc-eval-runtime-mode" content="static" />` + `window.__VC_EVAL_RUNTIME_MODE__`) and strict `state.mode === "server" && state.modeConfirmed` guards so static, broken, or unconfirmed pages never `POST /api/evaluate` (`D-2=A`).
  - Added mobile first-screen outcome/error focus (`focusMobileOutcome`), persistent error/retry banner, mobile action bar, monotonic `evalSessionSeq` / `blindSessionSeq` / `_deckVersion` guards, frozen run input snapshots, unified `recomputeDebounce` cancellation, and strict blind candidate eligibility filtering (excluding demo bundles, `invalid_silence`, and `invalid_short_noise` without falling back to Showcase).

## [v0.70.1] - 2026-12-25

### Evaluation Reliability, Comparability, Mode-Sync & Batch Source Pairing Hotfix
- **Static Web Signal Check Guardrails, Raw Measurement Units & Clipboard Safety (`vc_eval/web/static/app.js`, `vc_eval/web/static/index.html`)**:
  - Blocked silent and short-noise inputs from receiving fake perceptual scores, S/A/B/C grades, ranks, or acoustic certificates; multi-channel analysis ensures unilateral stereo voice is never misclassified as all-silent and low energy only raises a weak-signal notice.
  - Restricted browser-only DSP (`browser_dsp`) strictly to raw physical signal measurements (`RMS dBFS`, `Peak dBFS`, `Clip %`, `Crest dB` with guarded `peak / max(rms, 1e-6)` invariant under gain attenuation, `LF %`, `HF %`) and prevented weight recomputation, re-renders, or exports from restoring fake scores.
  - Fixed De-ID gate pass-rate accounting so only verified `G0_PASS`/`PASS` entries count as passed while `DSP-PRE`, `G_NA`, `G_EXEMPT`, and missing fields are tracked separately.
  - Made share-link copying await `navigator.clipboard.writeText`, fall back to manual copy on rejection, and clarify that links reference only the page view without uploading or sharing local audio/results.
- **Evidence Completeness & Cross-Scope Isolation (`vc_eval/scoring.py`, `vc_eval/engine.py`, `vc_eval/gui/workers.py`, `vc_eval/batch_analytics.py`, `vc_eval/history.py`, `vc_eval/report.py`, `vc_eval/html_report.py`, `vc_eval/diagnostics_ai.py`, `vc_eval/gui/tab_compare.py`, `vc_eval/gui/tab_batch.py`, `vc_eval/gui/tab_history.py`, `vc_eval/gui/battle_card.py`, `vc_eval/web/server.py`)**:
  - Added per-sample `eval_coverage` metadata (`succeeded_engines`, `failed_engines`, `active_dims`, `missing_dims`, `comparable_scope`, `scoring_version`, `evidence_status`, `rank_eligible`) with legacy cache fallback.
  - Zero-evidence and engine-failed runs now report explicit failure counts and output `N/A` (never `0.000 / C`); incomplete/partial samples keep per-dimension sub-scores visible but are excluded from composite grades, winners, relative retention %, history bests, and cross-scope batch/Wilcoxon ranking.
- **Mixed Speech/Singing Task-Grouped Scoring (`vc_eval/engine.py`, `vc_eval/scoring.py`, `vc_eval/gui/tab_compare.py`, `vc_eval/report.py`, `vc_eval/html_report.py`, `vc_eval/web/server.py`)**:
  - Generated domain-matched source baselines (`speech` and `singing`) for mixed runs with a shared source, ensured `recompute_all` never pairs across domains, grouped mixed summaries/rankings by task without declaring a cross-domain overall winner, and hid `relative_to_source` when no same-task source exists.
- **Bidirectional Speech/Singing Type Sync (`vc_eval/gui/widgets.py`, `vc_eval/gui/workflow_pages.py`, `gui_app.py`)**:
  - Upgraded `add_named_items`, mode switches (`Pro ↔ Guided`), skip-blind-test sync, and UI language rebuild snapshots to preserve 3-tuple `(path, name, content_type)` entries while remaining backward-compatible with legacy 2-tuples.
- **Directory-First Batch Source Pairing & Stable Paired Keys (`vc_eval/gui/tab_batch.py`, `vc_eval/engine.py`, `vc_eval/batch_analytics.py`)**:
  - Updated `_build_source_index` / `_match_source_detailed` to match within the same relative directory first, allow cross-directory matches only when globally unique, and flag cross-directory collisions as ambiguous (skipping attribution and paired Wilcoxon tests).
  - Updated `_paired_clip_key`, `batch_item_key`, and `compute_batch_config_sig` to key on stable relative source paths and pairing/scoring state so stale mis-paired checkpoints cannot be reused silently.
- **Accurate Evidence Wording (`README.md`, `docs/i18n/README_*.md`, `vc_eval/rank_audit.py`, `vc_eval/web/static/app.js`, `vc_eval/web/static/index.html`)**:
  - Clarified `12/12` as 12 controlled synthetic rank-regression cases (`0.0000` drift), strictly separate from real human blind-test evaluations.

---

## [v0.70.0] - 2026-12-23

### Mixed Speech/Singing Eval, Relative-to-Source Attribution, 4-Lang-Family G1 Weights & Smart Batch Pairing (PR #2)
- **Per-Sample Mixed Speech + Singing Evaluation (`vc_eval/engine.py`, `vc_eval/scoring.py`, `vc_eval/gui/tab_compare.py`, `vc_eval/gui/tab_batch.py`, `vc_eval/gui/widgets.py`, `config.yaml`)**:
  - Merged PR #2 (`nemow0218-dotcom`): added independent per-sample Speech/Singing selectors in Compare (`MultiAudioDropList` 4-column table) and Batch (unified clip manifest + keyword auto-detect + bulk re-tag), dual `weights` / `singing_weights` (`35/25/10/30`), selective engine routing (running `singmos`/`sing_pitch` only on singing clips), domain-split batch summary columns, and checkpoint invalidation on clip-type change.
- **Relative-to-Source Retention Tiering & 3-Bucket Defect Attribution (`vc_eval/scoring.py`, `vc_eval/diagnostics_ai.py`, `vc_eval/html_report.py`, `vc_eval/report.py`)**:
  - Added 4-tier relative judgment (`enhanced` / `preserved` / `mild_loss` / `degraded`) with retention %, low-baseline source callouts (`< 3.50`), and softened C-grade badge styling for mild loss on low-quality sources.
  - Added symmetric penalty exemption and 3-bucket attribution (`model_issues` / `source_inherited` / `model_improved`) with ±1.2s timeline alignment across Compare, Batch Tab 5 (`样本明细与归因`), HTML, JSON, and CSV exports.
- **4 Acoustic Language-Family G1 Sub-Weights & New Languages (`config.yaml`, `vc_eval/scoring.py`, `vc_eval/metrics_{qwen3_asr,whisper}.py`, `vc_eval/engines/p22_voicejudge.py`)**:
  - Added `sub_weights_by_lang_group` (`en` factory baseline; `tonal` raising `distillmos` to `0.55` and enabling `g1_voicejudge: 0.30` on `zh`/`zh-tw`/`yue` per product decision **1A**; `east_asian_jk`; `euro_eurasian`), non-English outlier dampening exemptions for `distillmos`/`voicejudge`, and added `zh-tw` (Traditional Chinese) and `tr` (Turkish, with `İ/ı` normalization).
- **Smart Batch Source Pairing & Pre-Eval Cache (`vc_eval/gui/tab_batch.py`, `vc_eval/gui/workers.py`, `vc_eval/batch_analytics.py`)**:
  - Supports prefix-tolerant source filename matching, paired source pre-evaluation caching, `paired_source_stem` Wilcoxon pairing, and `vs Source` summary column.
- **Post-Review Polish & Bug Fixes**:
  - Auto-collapsed empty Batch `clip_type_card` action controls until folders are added; fixed `_on_clip_row_type_changed` wiping source-pairing counts & `✓ / ✗` badges; localized all new Batch strings across `en / zh / ja / ko`; aligned `tab_compare.py` `active_specs` with `engine.py` singing-routing logic; surfaced visible progress warning when batch source pre-evaluation fails; updated VoiceJudge tooltips and regression tests for `1A`.

---

## [v0.69.2] - 2026-12-22

### Deep Audit Follow-Up Bugfixes (CLI Calibrator Crash, VoiceJudge Auto-Download & Custom `.pt` Loading, Full Rich-Vote Propagation)
- **CLI Calibrator Crash Fix (`scripts/calibrate.py`)**:
  - Fixed `UnboundLocalError` on `Path(args.blind_csv)` when invoking `scripts/calibrate.py --eval-csv ... --blind-csv ...` without `--blind-analysis` (caused by a redundant shadowing `from pathlib import Path` inside `if args.blind_analysis:`).
- **VoiceJudge Auto-Download, Cache Config & Custom `.pt` Weight Loading (`vc_eval/engines/p22_voicejudge.py`, `vc_eval/metrics_voicejudge.py`, `scripts/tools/voicejudge_eval.py`)**:
  - Fixed `VoiceJudgePlugin.run_stage()` unconditionally hardcoding `local_files_only=True` (breaking on-demand HuggingFace downloads and `engine.py` online retry fallback); now respects `HF_HUB_OFFLINE` and calls `configure_local_model_cache()` inside `VoiceJudgeMetric.__init__`.
  - Fixed `load_voicejudge_head_from_dir()` and `VoiceJudgeMetric` so passing a renamed `.pt`/`.pth`/`.bin` custom head file (not literally named `model.pt`) loads that exact weight file alongside sibling `config.json`, and updated `voicejudge_custom_head_fingerprint()` to also hash `config.json` stat.
  - Updated `scripts/tools/voicejudge_eval.py` table headers to reflect actual evaluated public dimension counts when `--dims` selects a subset.
- **Complete MUSHRA & Blind QC Rich-Vote Propagation (`vc_eval/mushra.py`, `vc_eval/blind_web.py`, `vc_eval/human_aligner.py`, `vc_eval/gui/tab_blind.py`)**:
  - Fixed `import_real_competitor_pack()` crashing with `KeyError: 0` on rich-vote JSON dicts and silently dropping `margin`/`confidence_weight`/`stem` on CSV packs (`blind_votes_train_cleaned.csv` / `mushra_calib_votes.csv`).
  - Fixed `analyze_mushra_web_results()` to forward `utt_key`/`utterance_id` and write `margin` + `utterance_id` columns into `mushra_calib_votes.csv`; prioritized `utterance_id`/`utt_key`/`stem` before `trial_id` in `_collect_mushra_axis()`.
  - Fixed `append_votes_to_bank()` and `suggest_active_blind_pairs()` crashing (`ValueError: too many values to unpack`) when passed rich vote dicts, and preserved rich vote metadata (`margin`, `weight`, `group_id`, `utterance_id`) across GUI `BlindCalibrationTab` pack imports.
- **Trainer & AI Judge Hardening (`vc_eval/voicejudge_trainer.py`, `vc_eval/ai_judge/report.py`)**:
  - Added upfront empty `ssl_layer_indices` validation and consistent `str(...)` path normalization (preventing `KeyError` on `Path` objects) in `voicejudge_trainer.py`.
  - Completed `(group, scene)` scoping in `vc_eval/ai_judge/report.py` `summarize()` and `export()` so single-clip common scores across different scenes never overwrite each other in `report.csv` / `report.md`.
- **Tests (`tests/test_aligner_and_probes.py`)**:
  - Added `test_v0692_deep_audit_bugfixes` verifying `scripts/calibrate.py` CLI subprocess execution, rich-vote JSON/CSV pack import, `analyze_mushra_web_results()` margin/utterance CSV round-trip, `append_votes_to_bank`/`suggest_active_blind_pairs` rich votes, non-`model.pt` custom head loading & `config.json` fingerprint invalidation, `HF_HUB_OFFLINE` forwarding, trainer `Path`/empty-layer guards, and cross-scene `ai_judge/report.py` export.

---

## [v0.69.1] - 2026-12-22

### Deep Audit Bugfix & Stability Hardening (VoiceJudge Cache/Standby, Blind QC CSV/MUSHRA Wiring, Trainer Memory & GUI i18n)
- **Blind QC CSV & MUSHRA Continuous Margin End-to-End Fix (`vc_eval/human_aligner.py`, `vc_eval/blind_web.py`, `vc_eval/mushra.py`, `scripts/calibrate.py`, `vc_eval/gui/tab_blind.py`)**:
  - Fixed `parse_rich_votes()` failing to parse `sample_a` / `sample_b` / `human_winner` / `confidence_weight` / `stem` columns produced by `blind_votes_train_cleaned.csv` and `blind_votes_gold_eval.csv` (which previously caused `load_blind_qc_votes_csv()` and `train_voicejudge_head.py` to read 0 rows on real `blind_web` exports).
  - Appended utterance `stem` column to `blind_votes_gold_eval.csv` and `blind_votes_train_cleaned.csv` so downstream calibration and custom-head training automatically split by prompt group with zero leakage.
  - Added `rich_votes` (`margin` + utterance `group_id`) to `mushra_to_votes_and_mos()` / `import_real_competitor_pack()` and wired both `scripts/calibrate.py` and GUI MUSHRA calibration to preserve continuous margin weights and prompt groups.
- **VoiceJudge Standby Offload, Timeline Isolation & Eval Cache Correctness (`vc_eval/metrics_voicejudge.py`, `vc_eval/engines/p22_voicejudge.py`, `vc_eval/engine.py`, `vc_eval/net_env.py`)**:
  - Fixed `VoiceJudgeMetric.move_to_device()` returning `None` instead of `True`, which broke `ModelResidentCache` GPU↔Host-RAM standby offload/restore.
  - Fixed `_timeline` curve averaging in `VoiceJudgeMetric.evaluate()` so attaching a custom VC head no longer contaminates the public 5-dim timeline curve, and added explicit guards for empty dimensions and colliding head names.
  - Fixed `EvalResultHashCache` key isolation for `voicejudge` (`voicejudge_mode` `win6s`/`full` + custom head `model.pt` size/mtime fingerprint), stripped batch-relative keys (`vj_group_vote*`, `vj_delta_*`, `vj_winner_vs_ref`, `vj_ref_label`) before caching, and recomputed cross-sample GRPO votes & Pairwise Δ across the full current batch on both cache hits and misses.
  - Hardened `inspect_models_status()` to require `config.json` inside the VoiceJudge SSL backbone cache before marking ready.
- **Custom VC Head Trainer Memory & Safety (`vc_eval/voicejudge_trainer.py`)**:
  - Replaced full-epoch autograd graph accumulation with mathematically identical per-pair gradient accumulation (`O(1)` peak memory instead of `O(N_pairs)`), added upfront missing-audio & SSL layer-index checks, and freed the internally loaded HuBERT backbone VRAM immediately after feature extraction.
- **GUI & CLI Polish (`vc_eval/i18n.py`, `vc_eval/gui/tab_compare.py`, `vc_eval/gui/tab_batch.py`, `vc_eval/gui/tab_blind.py`, `vc_eval/gui/debug_charts.py`, `gui_app.py`, `vc_eval/ai_judge/report.py`, `scripts/tools/*.py`)**:
  - Fixed truncated `VoiceJudge Mode` dropdown in `EnginePickerDialog` (`AdjustToContents` + `240px` min width), persisted `voicejudge_mode` across UI language/theme switches, and synced it explicitly to `BatchTab` and `BlindCalibrationTab`.
  - Localized all 3 VoiceJudge diagnostics across `en / ja / ko` (zero CJK leaks) and expanded 4-lang dimension pill labels.
  - Hardened `debug_charts._refresh_waveform_track()` against `None` `duration_sec`, scene-qualified `pair_key` in `ai_judge/report.py`, and added UTF-8 console reconfiguration & graceful missing-model handling to `voicejudge_eval.py`, `run_waveform_probes.py`, and `train_voicejudge_head.py`.
- **Tests (`tests/test_aligner_and_probes.py`)**:
  - Added `test_v0691_deep_hardening_bugfixes` verifying end-to-end `blind_web` QC CSV ingestion, MUSHRA `rich_votes`, `move_to_device()`, timeline isolation, `EvalResultHashCache` mode/batch isolation, trainer missing-file guards, and 4-language diagnostic localization.

---

## [v0.69.0] - 2026-12-22

### Anti-Leakage Macro CV Aligner, 6-Defect Waveform Probe Gate & 6.8 MB Custom VC Head Trainer
- **Pillar 1 — Anti-Leakage Prompt/Speaker Macro CV & MUSHRA Continuous Margin Weighting (`vc_eval/human_aligner.py`)**:
  - Added `parse_rich_votes()`, `compute_pair_confidence_weights()` (bounded `[0.25, 2.5]`; legacy binary votes keep exact `1.0`), and `load_blind_qc_votes_csv()` for direct ingestion of `blind_votes_train_cleaned.csv` / `blind_votes_gold_eval.csv`.
  - Threaded optional `sample_weights` / `pair_weights` into `fit_bradley_terry_elo()`, `_fit_weights_simplex()`, and `_fit_perceptual_weights_with_rank_loss()`.
  - Added anti-leakage `prompt_speaker_group` CV splitting (graceful fallback to `pair_disjoint`), `intra_cv_*`, `inter_cv_*`, `macro_cv_*` telemetry, `margin_weighted` flag, and a Macro CV regression guard in `evolve_alignment_profile()` and `optimize_perceptual_rank_profile()`.
- **Pillar 2 — Controlled 6-Defect Waveform Probe Regression Gate (`vc_eval/waveform_probes.py`, `scripts/tools/run_waveform_probes.py`)**:
  - Added a standalone, 100% torchless waveform probe suite (keeping `rank_audit.py` 12/12 untouched) with a deterministic 48 kHz clean speech synthesizer and 6 controlled defect injectors (`metallic_comb`, `vocoder_buzz`, `chunk_stutter`, `narrowband_muffle`, `hard_clipping`, `intra_sentence_pause`).
  - Runs all 7 production DSP extractors from `vc_eval/engine.py` + `compute_scores()` (`6/6 PASS`) with optional real-WAV (`--wav`) and Layer-2 neural (`--with-engines voicejudge`) verification.
- **Pillar 3 — Complete 6.8 MB Custom VC `TransformerHead` Trainer & Seamless Loading (`vc_eval/voicejudge_trainer.py`, `scripts/tools/train_voicejudge_head.py`, `vc_eval/metrics_voicejudge.py`, `vc_eval/engines/p22_voicejudge.py`, `scripts/tools/voicejudge_eval.py`)**:
  - Added lazy-torch training pipeline extracting frozen Chinese HuBERT layers `(8, 12)` once per unique audio, splitting strictly by prompt/speaker group, training with margin-weighted Bradley-Terry pairwise logistic loss + cosine LR, saving `weights_only=True` `model.pt` (~6.8 MB) + `config.json` + `training_report.json`, and verifying strict reload.
  - Added `custom_heads` shared-SSL inference in `VoiceJudgeMetric`, `runtime.voicejudge_custom_head` in `config.yaml` & `VoiceJudgePlugin` (with cache-key isolation + delta & GRPO votes), `--custom-head` / `--only-custom` CLI flags in `voicejudge_eval.py`, and GUI/AI diagnostic telemetry display.
- **Tests (`tests/test_aligner_and_probes.py`)**:
  - Added end-to-end offline tests for all 3 pillars (Macro CV & margin weighting, 6/6 torchless waveform probes, custom head train → `weights_only=True` reload → inference & plugin integration).

---

## [v0.68.0] - 2026-12-22

### VoiceJudge Chinese 5-Dim Specialty Engine (#22), Standalone CLI & Blind QC Upgrades
- **Engine #22 — `VoiceJudge 中文5维` (`vc_eval/metrics_voicejudge.py`, `vc_eval/engines/p22_voicejudge.py`)**:
  - Integrated `ASLP-lab/VoiceJudge` (frozen `chinese-hubert-base` + 5 public `TransformerHead` checkpoints: `naturalness`, `intelligibility`, `expressiveness`, `punctuation_pause`, `in_sentence_pause`, ~394 MB total, Apache-2.0) with lazy `torch` imports (torchless `--export-static`), `weights_only=True` strict checkpoint loading, and `move_to_device()` Host-RAM standby support.
  - Added as an optional Chinese/Cantonese specialty engine (`default_enabled=False`, `g1_voicejudge=0.00` — zero perturbation to existing G1–G4 total scores when combined with core engines; automatic solo fallback when run standalone).
  - Defaults to `win6s` (6s active-windowed inference cutting 60s VRAM by ~56% and silence drift by 62%–83%) with selectable `full` upstream single-pass mode in the GUI Engine Picker (`cmb_vj_mode`), cross-sample order-invariant pairwise Δ vs source/leader, GRPO graded group votes, 6-repo Model Manager download & readiness verification, 4-language (`en/zh/ja/ko`) i18n, AI diagnostics telemetry, and Web Showcase catalog (`22` engines).
- **Standalone Callable CLI (`scripts/tools/voicejudge_eval.py`)**:
  - Supports multi-file 5-dim scoring, order-invariant `--compare A B`, GRPO `--group-votes` (`graded` / `binary`), `--mode win6s|full`, `--download` / `--offline`, `--cache-dir`, and structured `.json` / `.csv` exports without launching the GUI.
- **AI Judge & Blind Listening QC Upgrades (`vc_eval/ai_judge/report.py`, `vc_eval/blind_web.py`)**:
  - Added bidirectional reverse-order consistency audits & position-bias metrics (`b_preference_rate`, `tie_collapse_rate`), single-score diff vs pairwise agreement (`single_tie_tau=6.25`), per-rater slot bias & `centered_disagreement_mean` flags, asymmetric trial classification (`gold_eval`, `train_only`, `needs_arbitration`, `dropped_conflict_tie`, `dropped_tie`), and exports for `blind_votes_gold_eval.csv`, `blind_votes_train_cleaned.csv`, and `arbitration_queue.json`.
- **Attribution & Tests (`docs/THIRD_PARTY_LICENSES.md`, `tests/test_voicejudge_plugin.py`, `tests/test_voicejudge_qc_upgrades.py`)**:
  - Added Apache-2.0 attribution for `ASLP-lab/VoiceJudge` and `TencentGameMate/chinese-hubert-base`, full offline unit/CLI/isolation tests, and updated engine-count assertions (`21 → 22`).

---

## [v0.67.2] - 2026-12-21

### BatchTab Export & Report Open Hotfix (macOS & Windows)
- **Fix `open_in_file_manager()` Crash on Existing Files (`vc_eval/net_env.py`)**:
  - Fixed `open_in_file_manager()` unconditionally calling `Path.mkdir(exist_ok=True)` on existing `.html` / `.xlsx` file paths (which raised `FileExistsError` silently inside Qt slots), restoring click-to-open for **HTML Report** (`HTML战报`) and **Excel Workbook** (`多Sheet工作簿`) on both macOS (`open`) and Windows (`os.startfile`), while returning `False` cleanly without creating bogus folders for missing files.
- **Async Badcase Export & Fault Isolation (`vc_eval/gui/tab_batch.py`, `vc_eval/gui/tab_compare.py`, `vc_eval/badcase_miner.py`, `gui_app.py`)**:
  - Moved Batch **Badcase Export** (`坏例切片`) onto a background `QThread` (`_BadcaseExportWorker`) with reentrancy guard, window-close retirement (`_stop_all_background_activity` / `_has_active_background_workers`), bound QObject slots, and explicit warning/error dialogs so clicks never freeze or fail silently.
  - Isolated per-clip decode/slice/write errors in `export_badcase_bundle()` so a single corrupt audio or reference file no longer aborts the entire batch export.
- **Regression Coverage (`tests/test_perf_and_crash_hardening.py`)**:
  - Added `test_open_in_file_manager_and_batch_export_buttons` verifying cross-platform file/dir opening, missing-file safety, corrupt-clip tolerance, and async `BatchTab` worker cleanup.

---
## [v0.67.1] - 2026-12-20

### Deep Performance, Memory, Concurrency & Crash Hardening
- **Long-Audio OOM Prevention & DSP / WAV Speedups (`vc_eval/diagnostics_ai.py`, `vc_eval/voice_diagnostics.py`, `vc_eval/latency/analyzer.py`, `vc_eval/audio_io.py`, `vc_eval/metrics_audiobox.py`)**:
  - Refactored `compute_vocal_clarity_profile` and `compute_noise_hallucination_metrics` to zero-copy strided frame views and chunked FFT/autocorrelation with cross-chunk spectral-flux continuity and low-sample-rate guards (60s peak RAM dropped from 332.4 MB to 72.9 MB, 3.7x faster, bit-exact score parity).
  - Vectorized chunked NumPy WAV decoding in `_read_wav_envelope_5ms` (6.2x faster on 60s 48 kHz stereo WAV), added `fmt` chunk size (`<= 65536`) and truncated-file bounds checks, and guarded `np.corrcoef` against `NaN`.
  - Added `load_audio_single` and migrated single-rate callers (`audio_player.py`, `badcase_miner.py`, `blind_web.py`, `corpus.py`, `html_report.py`, `mushra.py`, `gui/widgets.py`, `gui/tab_wizard.py`) to eliminate redundant dual 16k/48k resampling; fixed `resample_deterministic(0, 0)` validation order, empty-array RMS guards, and Windows `PermissionError` races in `ensure_playable_audio_path`.
  - Wrapped `AudioboxAestheticsMetric` inference in `torch.inference_mode()` to avoid unnecessary autograd graphs.
- **Full GPU Model Pinning & Concurrency Safety (`vc_eval/runtime_cache.py`, `vc_eval/engines/p{04,08,09,12,13,18}_*.py`, `vc_eval/capture.py`, `vc_eval/latency/service.py`, `vc_eval/workbench/listening/acoustic_jobs.py`)**:
  - Fixed `ModelResidentCache.acquire()` / `pin()` to unpin the exact `_CacheEntry` instance across concurrent `clear()` calls and pruned idle `_key_locks`.
  - Migrated the remaining 6 GPU-backed engine plugins (`p04_audiobox`, `p08_asr`, `p09_whisper`, `p12_authenticity`, `p13_wavlm_sv`, `p18_speech_bert`) to `acquire_cached_model(...)` so all 20 model-backed plugins pin VRAM atomically during inference.
  - Added `barrier.abort()` and buffer cleanup in `vc_eval/capture.py`, streaming 256 MB uncompressed ZIP-bomb cap + non-blocking operation lock in `vc_eval/latency/service.py`, and locked state snapshot read in `vc_eval/workbench/listening/acoustic_jobs.py`.
- **PySide6 Desktop Lifecycle & Reentrancy Hardening (`gui_app.py`, `vc_eval/gui/{debug_charts,styles,tab_batch,tab_blind,tab_compare,tab_env,tab_wizard,widgets}.py`)**:
  - Disconnected widget-bound slots before detaching slow `QThread`s in `_retire_qthread`, bound receiver `QObject`s to every `QTimer.singleShot` across `gui_app.py` and `vc_eval/gui/*`, replaced bare worker-signal lambdas with bound QObject slots, added `isRunning()` reentrancy guards and safe post-exit `_delete_finished_worker()` cleanup across all worker tabs and `AppUpdateDialog`, and wired `destroyed` cleanup for `BlindCalibrationTab`'s lazy temp directory.
- **Web Studio & Browser Audio Hardening (`vc_eval/web/server.py`, `vc_eval/workbench/server.py`, `vc_eval/web/static/app.js`, `tests/test_perf_and_crash_hardening.py`)**:
  - Hardened HTTP/1.1 keep-alive framing (`_headers_sent` tracking, file open before sending headers, closing connection on truncation or unread oversized bodies) and extended `_sanitize_json` for `NaN`/`Inf` and NumPy 2.x scalars.
  - Hardened browser dual-mic capture (`toggleMicRecording` / `startBrowserDualCapture` reentrancy + error cleanup), `stopBrowserDualCapture` buffer/callback cleanup + `history` pruning + Blob URL revocation on 12-session eviction, and `listenJobProgress` 404/410 poll termination.
  - Added 20 targeted regression tests in `tests/test_perf_and_crash_hardening.py` (315/315 total unit tests passing with 0 `ResourceWarning`s).

---
## [v0.67.0] - 2026-12-19

### MVC2 Synchronized Dual-Track Listening, Acoustic Timeline Analysis & Human Review Evidence
- **Synchronized Dual-Track Listening Workbench (`vc_eval/workbench/listening/`, `vc_eval/workbench/static/{listening.js,timeline.js,transport.js,listening.css}`, `vc_eval/workbench/server.py`)**:
  - Added dual-track synchronized playback (`dry` vs `output`), revision-locked bookmarks, graceful `WorkbenchServer` shutdown drain (`Condition`), and lock-free `DryRuns.audio()` verification (path boundary, size cap, and SHA-256 digest).
- **Acoustic Timeline Anomaly Detection & Calibration Tooling (`events.py`, `acoustic_jobs.py`, `alignment.py`, `pulse_matching.py`, `scripts/tools/acoustic_{blind,calibration}.py`)**:
  - Added timeline anomaly extraction, resumable background analysis jobs, and offline blind/calibration scripts with 100%-backward-compatible optional hooks in `vc_eval/diagnostics_ai.py` (`frame_evidence`), `vc_eval/voice_diagnostics.py` (`click_ratio`), and `vc_eval/metrics_sing_pitch.py` (`extract_singing_frames`, `singing_shift`).
- **Append-Only Human Review Evidence & Export (`reviews.py`, `evidence.py`, `human.js`)**:
  - Added independent/debug/review human judgment logging (strictly append-only) and sample-accurate ZIP evidence export.
- **Release & Windows Hardening (`vc_eval/workbench/listening/levels.py`, `.github/workflows/release.yml`)**:
  - Added `CREATE_NO_WINDOW` when invoking `ffmpeg` loudness probing on Windows, and excluded internal `docs/mvc2-evaluation/audits/` probes from end-user portable ZIP releases while keeping full audit history in Git.

---

## [v0.66.0] - 2026-12-18

### Intel Mac (`x86_64`) Local Compatibility Mode & Automatic ASR Fallback
- **Pinned Intel Mac (`x86_64`) Dependency Manifest (`scripts/constraints-macos-intel.txt`, `scripts/requirements-macos-intel.txt`, `scripts/setup_mac.sh`, `.gitattributes`)**:
  - Added automatic `uname -m == x86_64` branching in `scripts/setup_mac.sh` alongside `/usr/local/bin/python3.11` / `3.10` Homebrew lookup, installing ABI-safe `torch==2.2.2` / `torchaudio==2.2.2` / `torchvision==0.17.2` + `numpy<2` + `transformers<4.50` + `onnxruntime<=1.23.2` in CPU-only compatibility mode (with LF enforced in `.gitattributes`) while keeping Apple Silicon M1–M4 on native latest MPS + CoreML ANE dependencies.
- **CPU-Safe Hardware Detection & Torch-Free Static Export Guard (`vc_eval/accelerator.py`, `vc_eval/engines/__init__.py`)**:
  - Added `is_intel_mac()` and `is_qwen3_asr_supported()` (plus pure-stdlib `_is_qwen3_asr_supported_no_torch()` fallback when `torch` is blocked during static web export), forcing clean CPU / `CPUExecutionProvider` routing and displaying `Intel Mac CPU (...T · Compat)` in the hardware badge.
- **Automatic `FunASR` / `Whisper` Fallback, Model Sync Routing & Intel-Aware Tests (`vc_eval/engine.py`, `vc_eval/metrics_qwen3_asr.py`, `vc_eval/model_updater.py`, `vc_eval/gui/tab_compare.py`, `vc_eval/gui/tab_env.py`, `vc_eval/i18n.py`, `tests/test_core.py`, `tests/test_web_and_rank.py`)**:
  - Automatically replaces `qwen3_asr` with `FunASR` (`asr`, Chinese) or `Whisper` (`whisper`, multilingual) across default presets, `SerialMultiEngineEvaluator`, model sync targets, and `CompareTab` language switching when `Qwen3-ASR` is unsupported, with clear 4-language UI labeling (`cmp.asr_intel_mac_unavail_tag`), friendly diagnostics, and Intel-Mac-aware test suite (`test_v0660_intel_mac_compat_fallback`).

---

## [v0.65.0] - 2026-12-15

### MVC2 Local Evaluation Workbench, Anonymous AI Blind Listening & Windows CI Hardening
- **MVC2 Persistent Local Workbench (`vc_eval/workbench/`, `scripts/local_run.py`, `docs/mvc2-evaluation/`)**:
  - Added local-only SQLite workbench (`http://127.0.0.1:8769`) with 6 hash routes (`#home`, `#dry`, `#library`, `#runs`, `#queue`, `#reports`), folder picker dialog, CPPS-weight cache isolation, Voxcore dry-voice audition rendering (`vc_eval/workbench/rendering.py`), failure recovery, and Windows 8.3 short-path normalization (`expected_assets.resolve()`).
- **Anonymous ACP AI Blind Judging & Offline Risk Screening (`vc_eval/ai_judge/`, `scripts/ai_listen.py`, `vc_eval/web/static/listening.html`)**:
  - Added randomized blind evaluation with explicit upload opt-in (`--allow-upload`), resumable batch scheduling, pure-local dual-track anomaly screening (`--local-risk-only`), tamper-locked offline `blind.html` / `reveal.html` packs with strict `default-src 'none'` CSP & WAV RIFF/WAVE validation, plus Desktop (`vc_eval/gui/tab_blind.py`) and Web Studio (`blind.ai_pack`) entry points.
- **Cloud Indigo Soft-SaaS UI Sync & Core Memory Optimization (`vc_eval/metrics_dnsmos.py`, `vc_eval/gui/{shell,styles,tab_blind,tab_compare}.py`)**:
  - Unified `listening.html`, the MVC2 local workbench UI, and Desktop `btn_ai_pack` (`MiniBtn`) onto the Cloud Indigo visual system (`#F7F8FC`, `#4B6BFB -> #6A63FF`, `16px` card radius) with 4-language `blind.ai_pack` parity.
  - Optimized `DNSMOSMetric` (`max_batch_size = 32` lazy chunk stacking) to lower peak memory on long audio, prevented long English header subtitles from clipping action pills (`StudioPageHeader` `QSizePolicy.Ignored`), reclaimed ~20px vertical margin on Windows 96 DPI `CompareTab` (`test_v0390`), and bound `btn_copy_card` reset `QTimer` to `self`.

---

## [v0.64.0] - 2026-12-13

### Psychoacoustic Perceptual-Alignment Upgrade & Cloud Indigo UI Micro-Polish
- **5-Layer Human-Ear Sound Quality Alignment (`vc_eval/scoring.py`, `vc_eval/human_aligner.py`, `vc_eval/engines/p05_scoreq.py`, `vc_eval/web/showcase.py`, `config.yaml`)**:
  - **Clinical CPPS Periodicity & Breathiness Alignment**: Integrated Praat linear-power `cpps_db` into G3 acoustic clarity (`ac_clarity`) and added source-protected & singing-BGM-exempt `cpps_pen` (`< 9.5 dB` speech / `< 8.5 dB` singing, protecting naturally breathy source speakers and accompanied singing) + consistent actionable R&D guidance.
  - **Outlier-Safe Cross-Engine Tail Collapse Protection**: Added `scoreq_min < 1.85` catastrophic-window penalty in `SCOREQPlugin.normalize_scores()` (aligned with `UTMOSv2` & `DistillMOS`), upgraded `local_pen` and `Worst-Window Salience & Coincidence Guard` across `UTMOSv2 / SCOREQ / DistillMOS` while explicitly excluding uncorroborated single-engine outliers dampened by Robust Consensus Fusion (`g1_outliers`).
  - **Direct Audible Defect Penalties (`pump_pen`, `clip_pen`, `edge_pen`)**: Added bounded direct penalties for 8–35 Hz streaming chunk pumping (`chunk_pumping_index >= 28`), digital hard-clipping distortion (`clip_pct > 0.25%`) across both G1 & G2, and abrupt VAD onset/tail syllable chop or loud non-speech edge leaks.
  - **Non-Compensatory Bottleneck Drag ("短板效应") & HumanAligner Parity**: Added bounded weakest-link drag (`rank_alignment.bottleneck_pull_max: 0.28`) triggering strictly on catastrophic single-dimension collapse (`min_dim < 2.45` with `gap >= 0.85`), mirrored it in `human_aligner._compute_record_total()` and `_fit_perceptual_weights_with_rank_loss()` (zero calibration drift), and expanded `diagnose_rank_disagreements()` to attribute all 5 new `v0.64.0` penalties.
  - **Web `/api/recompute` DSP Parity, Aligned Grade Thresholds & 17-Guard 4-Language Rules Matrix**: Added `cpps_db`, `chunk_pumping_index`, `clip_pct`, `peak_db`, `wet_smear_*`, `band_low_60_300_pct`, `formant_issue`, and VAD/edge keys to `_COMPACT_DSP_KEYS` so live weight recomputation matches full evaluation identically; derived `RULES_GRADE_THRESHOLDS` directly from `GRADE_BANDS` (`S: 4.30, A: 3.85, B: 3.30, C: 0.0`); expanded `PERCEPTUAL_VETO_RULES` (15 core guards) & Web Studio Veto Matrix (17 guards including `cpps`, `chunk_pumping`, `clipping`, `vad_edge`, `bottleneck_drag`, and cross-engine `tail_dip`) with full `zh/en/ja/ko` i18n parity; and surfaced localized `Coincidence`, `Bottleneck`, `Outlier Dampened`, and `CPPS` telemetry across Desktop and Web Studio.
- **Cloud Indigo Soft-SaaS UI Micro-Polish (`gui_app.py`, `vc_eval/i18n.py`, `vc_eval/gui/{styles,eval_stage,tab_batch,tab_compare,tab_env,widgets,debug_charts}.py`, `vc_eval/web/static/{styles.css,app.js,index.html}`)**:
  - Hid the orphaned `TopBarDivider` in Pro mode (shown strictly beside `GuidedModeChip` in Guided mode).
  - Enlarged `AuroraWaveCanvas` luminous energy orb (`ring_r = 60px`), tightened particles onto the outer rim (`<= 4.5px`), and fitted inner badge text cleanly inside the clear chord across Chinese & English; restyled `lbl_warmup_hint` into Cloud Indigo Warm Apricot.
  - Upgraded `BatchTab` `#MergedKpiCellActive` to a flush luminous electric indigo (`#4B6BFB` + `#F2F7FF` tint) compartment with vertical `#TriMetricDivider` hairlines, fixed `#Hairline` native sunken bevel, widened `cmb_voip` (`minimumContentsLength=15`), and escaped `&&` across 11 English Qt button/tab i18n labels (`Leaderboard & Perf`, `Significance & Gates`, `3. Eval & Calibrate`, `Finish Blind & Next Step →`, etc.) so Qt no longer strips `&`.
  - Unified `CompareTab` 2×2 Hero Action Grid (`btn_open_dir` -> `MiniBtn`), prevented EN `#KpiTitle` orphan wrap (`14px`), tightened `SubTabs` horizontal padding (`7px 11px`), rebuilt `Priority R&D` insight cards as unified Qt-native HTML tables (eliminating split-box gaps in Light & Dark modes), upgraded `RadarChartWidget` legend to display-width-aware truncation (full `Candidate v2.4` / `Baseline v2.1` labels), widened `EnvModelsTab` Col 6 (`占用体积` -> `106px`), and replaced hardcoded Light-only anomaly counter colors in `TimelineChartWidget` with semantic theme tokens + `hspace=0.46`.
  - Fixed Web Studio `#evalKpiGatePass` De-ID pass counting (`G0_PASS`/`G_NA` no longer miscounted as `0 / N`), added `white-space: nowrap` & compact padding to `.subtab-btn` to eliminate mid-word CJK wrapping at `1024px`, added vertical/2×2 responsive hairline dividers & hover polish to `.merged-kpi-cell`, and fixed `.icon-btn.icon-btn-sq` padding cascade and `<= 960px` `.merged-kpi-card .merged-kpi-cell.merged-kpi-cell-active` specificity so the share-link icon and 2×2 active KPI accent bar render crisply in Light & Dark themes.

---

## [v0.63.0] - 2026-12-13

### Cloud Indigo Soft-SaaS UI Overhaul (Desktop PySide6 + Web Studio SPA)
- **Cloud Indigo (Light Default) & Obsidian Indigo (Dark Harmonized) Design System (`vc_eval/gui/{styles,shell,widgets,battle_card,debug_charts}.py`, `vc_eval/web/static/{index.html,styles.css,app.js}`)**:
  - Replaced `Swiss Light` tokens with crisp **Cloud Indigo** Soft-SaaS aesthetics: `#F7F8FC` cloud-mist sidebar surface, `#FFFFFF` pure canvas, `#4B6BFB -> #6A63FF` electric indigo gradient active navigation pills and primary CTAs, `#F2F7FF` / `#4E93E6` soft ice-blue active selection states, `#FFF7E8` / `#F5DFB8` warm apricot notice banners, and `16px` rounded studio cards.
  - Co-tuned Dark mode into **Obsidian Indigo** (`#0B0E17` canvas, `#121726` surface, `#6382FF -> #8178FF` indigo glow accents) and switched Web Studio SPA default theme to `"light"` (`Cloud Indigo`).
- **Unified Left Cloud-Mist Navigation Skeleton (`gui_app.py`, `vc_eval/web/static/{index.html,styles.css}`)**:
  - Upgraded Desktop (`VCEvalMainWindow`) and Web Studio SPA to share a unified left cloud-mist navigation rail (`AppNavSidebar` / `.app-sidebar`) with electric indigo gradient active pills in both **Pro** (6 tabs) and **Guided** (4 steps) modes while preserving the compact utility TopBar.
- **4 Signature SaaS Components (`vc_eval/gui/{eval_stage,tab_batch,tab_compare}.py`, `gui_app.py`, `vc_eval/web/static/*`)**:
  - **C1**: Luminous glowing indigo particle energy ring canvas (`AuroraWaveCanvas` / `#auroraCanvas`) paired with a crisp 3-cell white metric deck (`#TriMetricDeck` / `.tri-metric-deck`).
  - **C2**: Integrated 4-column summary card (`#MergedKpiCard` / `.merged-kpi-card`) with active bottom indigo underline indicator, paired with borderless-vertical generous-row-height (`38–46px`) tables.
  - **C3**: `16px` large-radius white cards, ice-blue active item styling, and warm apricot notice strips (`#ApricotNotice` / `.apricot-notice` / `lbl_fairness_banner`).
  - **C4**: `20px` rounded dialog shells (`AppUpdateDialog`, `#rulesModal`) featuring numbered step-progression cards (`#StepListCard` / `.step-list-card`) and soft callout footnotes (`#DialogFootNote` / `.dialog-footnote`).

---

## [v0.62.0] - 2026-12-12

### Live Free-VRAM Anti-Thrash Guard, Web 60s Idle VRAM Release & 1024px UI / 7-Min Green CI Overhaul
- **Live Free-VRAM Budget Contraction & Anti-Shared-Memory Thrash Guard (`vc_eval/runtime_cache.py`, `vc_eval/engine.py`)**:
  - Added `detect_gpu_free_vram_gb()` (`torch.cuda.mem_get_info(0)`) and live free-VRAM scaling in `get_resident_budget()` (`_apply_live_free_vram_guard`) that reserves >= `1.2 GB` headroom for active tensors and WDDM/DWM compositing, dynamically capping GPU residency when external desktop/remote-control software consumes VRAM (and dropping `max_gpu_mb = 0` below `1.8 GB` free).
  - Updated `ModelResidentCache._get_or_load_internal()` to pre-evict GPU models when free VRAM drops below `est_mb + 900 MB`, added `release_idle_gpu_models()`, and ensured `SerialMultiEngineEvaluator.evaluate_items()` automatically falls back to serial per-stage device cleanup below `2.2 GB` free VRAM and safe CPU fallback with clear user diagnostics below `0.9 GB` free VRAM (eliminating 100× Windows Shared GPU Memory paging stalls).
- **Web Server 60s Idle VRAM Auto-Release (`vc_eval/web/server.py`)**:
  - Added `idle_vram_release_sec` (`VC_EVAL_WEB_IDLE_VRAM_SEC`, default `60.0`s) to `WebEvalServer` so idle LAN servers automatically invoke `get_model_cache().release_idle_gpu_models(keep_in_ram=False)` 60 seconds after the last evaluation finishes, while exposing live `gpu_free_vram_gb` and `idle_vram_release_sec` on `GET /api/health`.
- **1024px CompareTab Compact KPI Grid, Zero Qt Widget Leaks & 17× Faster Green CI (`vc_eval/gui/{tab_compare,styles,debug_charts}.py`, `vc_eval/web/server.py`, `tests/{test_core,test_web_and_rank}.py`, `.github/workflows/pr_check.yml`)**:
  - Switched `CompareTab` `kpi_actions` back to a compact `2×2 QGridLayout` (`26px` buttons) and pinned `lbl_hero_score` size policy (`Fixed`), fixing 1024px vertical label wrapping bloat and leaderboard compression (`test_v0380` & `test_v0390`).
  - Made `apply_app_theme()` idempotent when theme/QSS is unchanged, added `tearDown()` `QEvent.DeferredDelete` + `QTimer.stop()` cleanup across tests, added `shutdown(SHUT_WR)` graceful TCP FIN in SSE `/events` plus `refresh_clearance` delete guard, and added `timeout-minutes: 25` to `windows-unit-and-gui-gate` — cutting full Windows CI runtime from `2h+` crashes to **~7 minutes 100% green**.

---

## [v0.61.0] - 2026-12-12

### Evaluation Precision Overhaul, Anti-Aliased DSP Diagnostics, Sparse-Speech Active Windowing, Multi-Source ASR Isolation & OOF Aligner Gate
- **Anti-Aliased Vocoder Buzz, Deep-Male Chunk Pumping & Narrowband/NaN Safety (`vc_eval/voice_diagnostics.py`, `vc_eval/audio_io.py`)**:
  - Applied a 120 Hz 4th-order Butterworth lowpass anti-aliasing filter before 500 Hz envelope decimation, strictly restricting `vocoder_buzz_index` / `chunk_pumping_index` to continuous active-speech segments with dual-band depth/power validation (preventing 135–285 Hz vocal harmonics and pause-stitching false positives).
  - Applied genuine 65–125 Hz fundamental `f0_notch` (verified at >= 8% acoustic energy share) consistently to both numerator and denominator so deep male speech retains full 8–35 Hz chunk pumping and 35–105 Hz buzz sensitivity; added Nyquist clamping for 8 kHz narrowband clips, odd-length FFT scaling fixes, and `np.nan_to_num` sanitization at audio decode & DSP entry points.
- **Praat Linear-Power CPPS & SingPitch Timeline Fidelity (`vc_eval/diagnostics_ai.py`)**:
  - Computed `cpps_db` smoothing in linear power-cepstrum domain (`ceps_raw ** 2`) prior to `10 * log10` conversion, eliminating `-120 dB` log-zero singularities that inflated 0 dB noisy speech by `+3.6 dB`, and ensured `detect_timeline_anomalies` displays `Break %` alongside `err_st` on `SingPitch` pitch breaks.
- **Thai / Combining-Mark CER & Exact Unicode Normalization (`vc_eval/metrics_whisper.py`, `vc_eval/metrics_asr.py`)**:
  - Replaced regex `\W` stripping with `NFKC` + Unicode category filtering retaining letters, digits, and combining marks (`L`/`N`/`M`) while removing punctuation, protecting Thai vowels/tone marks and Southeast Asian diacritics; disabled `SequenceMatcher(autojunk=False)` in `metrics_asr.py`.
- **Unified Sparse-Speech Active Windowing Across All 11 Windowed Engines (`vc_eval/audio_io.py`, `vc_eval/metrics_*.py`)**:
  - Extracted `select_active_window_starts()` filtering ALL candidate sliding windows for active speech before uniform subsampling (with full-clip loudest fallback), preventing sparse short utterances embedded in long silence from being skipped across `UTMOSv2`, `DistillMOS`, `DNSMOS Pro`, `SQUIM`, `SingMOS`, `Spectra-AASIST3`, `CAM++`, `ReDimNet2`, `WavLM-SV`, `Authenticity`, and `emotion2vec+`; aligned `WavLM-SV` short-clip baseline (`0.85`) and `Authenticity` worst-20% CVaR `auth_real_p20`.
- **Multi-Source Batch Isolation, OOF Aligner Gate & Scoring Hygiene (`vc_eval/engine.py`, `vc_eval/engines/p08_asr.py`, `vc_eval/engines/p09_whisper.py`, `vc_eval/engines/p20_qwen3_asr.py`, `vc_eval/human_aligner.py`, `vc_eval/scoring.py`, `vc_eval/engines/p13_wavlm_sv.py`, `vc_eval/badcase_miner.py`, `vc_eval/batch_analytics.py`)**:
  - Isolated per-engine `raw_metrics[f"{pkey}_text"]` and routed multi-source ASR references & `EvalResultHashCache` keys strictly by each sample's own `source_path` (matching `compute_scores(..., source_ref=...)` per sample).
  - Aligned `HumanAligner` training pairwise loss (`_fit_perceptual_weights_with_rank_loss`) with full missing-dimension renormalization + `dsp_deid_gate_cap` and enforced pure out-of-fold (`oof_corr_gain` / `oof_margin`) promotion gates.
  - Separated `WavLM-SV` similarity thresholds from `CAM++`/`ReDimNet2` in `generate_plain_summary`, added `DNSMOS` downward exemption & `target_source_margin` finiteness guards, prioritized `SingPitch`/`AASIST3`/`SingMOS` in `badcase_miner.py`, and included `singing`/`sub_weights_singing` in `compute_batch_config_sig`.
- **4-Language TopBar & EnvModelsTab UI Gate Fixes (`vc_eval/gui/styles.py`, `gui_app.py`, `vc_eval/gui/tab_env.py`, `tests/test_web_and_rank.py`)**:
  - Widened `EnvModelsTab` Col 1 (`Languages`) from `140px` to `156px` and tightened `TopBar` compact pill/nav padding so all 4 UI languages (`zh`/`en`/`ja`/`ko`) stay `<= 1240px` with zero clipping (`test_v0340` & `test_v0490` green); locked all precision & multi-source regressions in `tests/test_web_and_rank.py`.

---

## [v0.60.0] - 2026-12-12

### macOS Apple Silicon Unified Memory Anti-OOM Overhaul & Browser-Local Dual-Mic Latency Isolation
- **macOS Apple Silicon Unified Memory Anti-OOM & CoreML Guard (`vc_eval/{accelerator,engine,runtime_cache,net_env}.py`, `vc_eval/metrics_{scoreq,redimnet2,aasist3,utmos,distillmos,squim}.py`)**:
  - Opted dynamic-shape ONNX models (`SCOREQ`, `ReDimNet2`, `Spectra-AASIST3`) out of `CoreMLExecutionProvider` (`allow_coreml=False`) to prevent ANE/CoreML dynamic-shape graph recompilation spikes (`54+ GB` RSS blowups), and restricted `opts.enable_mem_pattern = False` strictly to Windows DirectML (`DmlExecutionProvider`).
  - Configured safe default macOS MPS watermarks (`PYTORCH_MPS_HIGH_WATERMARK_RATIO=0.7`, `LOW=0.5`), serialized `device == "mps"` execution stages to prevent 3-engine parallel thrashing on Apple Unified Memory (preserving CUDA+CPU overlap), enforced `torch.mps.synchronize()` + `empty_cache()` after every MPS stage, and added per-stage RSS memory telemetry (`eval_stage_rss_mb`) in `engine.py`.
  - Tuned Unified Memory cache budgets in `runtime_cache.py` (`max_ram_offload_mb = 0`, `max_gpu_models = 2`, `max_gpu_mb = 2400` on 24 GB / `1800` on 16 GB) and bounded mini-batch / window chunking peaks in `net_env.py` (`utmos_bs=4, hf_bs=4`), `metrics_utmos.py`, `metrics_distillmos.py`, and `metrics_squim.py`.
- **Host Mic Loopback Isolation & Browser-Local Dual-Mic Latency Lab (`vc_eval/web/server.py`, `vc_eval/web/static/{index.html,styles.css,app.js}`)**:
  - Enforced strict `_is_loopback_client()` checking peer address AND proxy forwarding headers (`X-Forwarded-For`, `X-Real-IP`, `CF-Connecting-IP`): remote LAN/reverse-proxy visitors receive `is_local_client: false`, `capture_supported: false`, `devices: []`, redacted host filesystem paths, and `HTTP 403` on `POST /api/latency/{start,stop,reset}` (while `history`, `import`, `analyze`, and `summary.csv` stay available).
  - Implemented 3 automatic frontend Latency Lab modes: `wasapi_local` (host loopback), `browser_dual` (HTTPS / GitHub Pages pure Web Audio stereo/dual-mic capture + JS `analyzeBrowserDualPcm` zero-host-load evaluation), and `remote_http_guide` (plain-HTTP LAN warning banner with 1-click link to `https://hzqedison.github.io/voice-eval-lab/#latency` and Dual-WAV/ZIP upload).

---

## [v0.59.0] - 2026-12-12

### End-to-End Voice Latency Lab (WASAPI QPC + Dual-WAV), URL Hash Deep-Linking & Unified Web Cache
- **Web Studio Tab 5 — Voice Latency Lab (`vc_eval/latency/{__init__,protocol,analyzer,recorder,service}.py`, `vc_eval/web/{server,showcase}.py`)**:
  - Ported pure-Python `ctypes` Windows WASAPI dual-endpoint QPC packet capture (`vc_eval/latency/recorder.py`, safely stubbed on non-Windows hosts) with physical-vs-virtual mic endpoint guard and live dual dBFS VU meters.
  - Integrated the `v2.0.2` three-tier latency analyzer (`vc_eval/latency/analyzer.py`): 5 ms RMS envelope extraction, QPC counter-wrap auto-correction (`qpc_wraps`), `+15 / +20 / +25 dB` multi-threshold onset matching with coverage/ambiguity/sensitivity rejection gates, full 60s 10-phrase prompt-window alignment (`VEL-MIC-60-v1` + backward compatibility for importing historical `BM-MIC-60-v1` ZIP bundles), plus a new cross-platform **Dual-Track WAV Envelope Cross-Correlation** mode (`analyze_dual_wav_pair`) for remote browsers, macOS, and Linux.
  - Added REST endpoints `/api/latency/{state,devices,history,summary.csv,protocol.txt,session/<name>,session/<name>/report.html,session/<name>/export.zip,session/<name>/media/(input|output).wav}` and token-protected `POST /api/latency/{start,stop,reset,analyze,import}` (with ZipSlip & 160 MB / 256 MB bounds), dual-track audition on the docked 96-bin transport deck, and embedded `latency_demo` inside `--export-static` bundles.
- **Bidirectional URL Hash Deep-Linking & 1-Click Share Links (`vc_eval/web/static/{index.html,styles.css,app.js}`)**:
  - Added full-site URL hash routing supporting `#eval[/subtab]`, `#blind[/session|ab|mushra|report|audit]`, `#audit`, `#engines[/tier]`, `#arena[/scenario]`, and `#latency[/session_id]` (including `#/` aliases and browser Back/Forward history sync) plus 1-click **Copy Share Link** buttons in TopBar and Latency Lab (`zh/en/ja/ko` i18n complete, `52px` single-row TopBar preserved across 5 tabs at `1280×720`).
- **Unified Single Web Storage Directory (`vc_eval/web/{showcase,server}.py`, `scripts/web_app.py`)**:
  - Consolidated all Web uploads, latency recordings, demo showcase audio, and blind votes into a single root directory `results/web_cache/` (`uploads/`, `latency/`, `demo_media/`, `blind_votes.jsonl`), configurable via `--cache-dir` or `VC_EVAL_WEB_CACHE_DIR`.

---

## [v0.58.0] - 2026-12-11

### Web-Desktop Parity, Unified Blind MUSHRA Calibration Loop, DAW Anomaly Timeline & Authoritative Methodology
- **Unified Double-Blind & ITU-R BS.1534 MUSHRA Calibration Loop (`vc_eval/web/server.py`, `vc_eval/web/static/{index.html,app.js,styles.css}`)**:
  - Consolidated fragmented Rank Alignment and blind listening flows into a unified **Blind Calibration (`双盲校准`)** tab matching Desktop `BlindCalibrationTab` with 3 sub-views: **Double-Blind A/B & ITU-R BS.1534 MUSHRA**, **Calibration Report & Self-Evolution**, and **12-Archetype Perceptual Benchmark Audit**.
  - Added `POST /api/blind/mushra-trial` generating real server-side 3.5 kHz (and optional 7.0 kHz) low-pass hidden anchors via `vc_eval.mushra.build_mushra_trial()` served securely under `/api/job-media/mushra_<id>/`, with randomized blind labels (`S1–Sn`), **5-level quick rating / 0–100 sliders**, **2D orthogonal decoupling (Naturalness × Target Timbre Fit)**, Reference audition, and `1–9` keyboard switching.
  - Added `POST /api/blind/calibrate` running `screen_mushra_assessor`, `mushra_to_votes_and_mos`, `fit_bradley_terry_elo`, `fit_weights_from_votes(..., persist=False)`, `diagnose_rank_disagreements`, and Before-vs-After rank shift previews with 1-click **Apply Calibrated Weights** back to the Compare Studio (`Tab 1`).
- **Global Weights/Rules Pill, Live Weight Recompute & CompareTab Parity (`vc_eval/web/showcase.py`, `vc_eval/web/server.py`, `vc_eval/web/static/*`)**:
  - Added TopBar **Global Weight Pill** + **`?` Help/Shortcuts** + **3-Tab Scoring Rules Modal** backed by `GET /api/rules` (`compute_effective_weight_breakdown()`, real per-engine group/total share %, 21-engine SVG icons, live `deid_mode` switch, and methodology formulas).
  - Upgraded Web **Compare Studio** with Desktop-aligned **7-profile VoIP chain simulation** (`voip_profile`), **De-ID Gate Mode toggle** (`standard` vs `mild_beautify`), **`POST /api/recompute`** zero-re-inference live ranking/radar sliders (`权重调优`), **DAW Multi-Track Anomaly Timeline** (`秒级排障曲线` with red `×` collapse markers, prev/next jump, and click-to-seek on the transport deck), 3-step quick-start guide, **1-click Import to Blind Calibration**, and **Copy AI Debug Log**.
- **Authority & Multi-Language Parity (`vc_eval/web/*`, `tests/test_web_and_rank.py`)**:
  - Added a 5-stage deterministic scoring pipeline diagram in `Engine Matrix` synced live with active `/api/rules` weights, unified Product Arena blind controls with a direct ITU MUSHRA bridge CTA, embedded `rules_breakdown` & `timelines.anomalies` in `--export-static` bundles, completed `zh/en/ja/ko` i18n parity, and added full HTTP/static regression coverage in `tests/test_web_and_rank.py`.

---

## [v0.57.0] - 2026-12-11

### 12/12 Perceptual Rank Alignment, Zero-Install Web Studio (LAN + GitHub Pages) & Unified 21-Engine SVG Logos
- **Multi-Dimensional Perceptual Rank-Alignment Optimization (`config.yaml`, `vc_eval/scoring.py`, `vc_eval/human_aligner.py`, `vc_eval/rank_audit.py`)**:
  - Added deterministic **Robust Consensus Fusion** (`_robust_weighted_avg` / `_robust_weighted_avg_with_diag`) inside `G1`/`G2` with DSP-corroborated exemption so isolated single-engine outliers cannot invert human-audible rankings, plus a **Worst-Window Salience & Cross-Signal Coincidence Guard** capping localized Peak-End glitch penalties (`coincidence_max_penalty: 0.35`, recorded to `raw_metrics["rank_diagnostics"]`).
  - Added `diagnose_rank_disagreements()` (exact inversion attribution + leave-one-engine-out Kendall τ impact) and `optimize_perceptual_rank_profile()` (pairwise margin + Kendall/Spearman optimization with L2 shrinkage & Group-CV promotion gate).
  - Created offline 12-archetype perceptual rank audit (`run_perceptual_rank_audit()`) passing **12/12** with **`Kendall τ = 1.0`**, **`100.0%`** pairwise agreement, and **`0.0000`** repeatability drift.
- **Zero-Install Web Studio, Engine Arsenal & LAN/External Deployment (`vc_eval/web/*`, `scripts/web_app.py`, `.github/workflows/pages.yml`, `docs/ARCHITECTURE_AND_CLI.md`)**:
  - Built zero-external-dep Python 3.12 stdlib `ThreadingHTTPServer + SSE` studio + lightweight `--export-static` static exporter & GitHub Pages CI workflow (`.github/workflows/pages.yml`), serving REST/SSE `/api/showcase`, `/api/engines` (all 21 models + 12 veto guards), `/api/rank-audit`, `/api/blind/vote`, `/api/evaluate`, and HTTP `Range` media streaming.
  - Designed the Obsidian Dark / Swiss Light SPA matching Desktop v0.56.0: docked 96-bin Web Audio `-22 dBFS` waveform transport deck with synchronized mid-sentence `A/B` switching, collapsible 310px sidebar with 10s browser PCM16 WAV mic recorder, 60fps `AnalyserNode` FFT oscilloscope, Aurora evaluation stage, 21-engine institution badge wall, and configurable Product Comparison & Blind Arena.
  - Hardened multi-user LAN & external hosting with a single-concurrency GPU semaphore queue (`status: "queued"`, live `queue_position`), automatic expired job cleanup (`_prune_old_jobs`), CORS preflight support, and optional `--access-token` (`X-Access-Token`) evaluation gate.
- **Unified 21-Engine Institutional/Model Inline SVG Logos & Updater UX Fix (`vc_eval/gui/shell.py`, `tab_env.py`, `eval_stage.py`, `tab_compare.py`, `gui_app.py`)**:
  - Synced crisp 2× HiDPI `QSvgRenderer` emblems for all 21 models across `EnvModelsTab`, `LiveEvalStageWidget`, `EnginePickerDialog`, `CompareTab` engine breakdown, and `ScoringRulesAndWeightsDialog` in both Light & Dark themes.
  - Fixed `AppUpdateDialog` to hide `Update & Restart` cleanly when already on the latest version, synced dark palette tokens, and cleared stray focus rings (`cbd8be5`).

---

## [v0.56.0] - 2026-12-11

### Swiss Acoustic Gallery & Acoustic Obsidian Dual-Theme Studio, 96-Bin Waveform Transport Deck & Laboratory Certificates
- **Global Surface Transparency & Instant Light ↔ Dark Theme Switcher (`vc_eval/gui/styles.py`, `vc_eval/gui/shell.py`, `vc_eval/gui/session.py`, `gui_app.py`)**:
  - Replaced legacy stone-grey backing leaks in `TopBar` and nested panels with a root-transparent `QWidget` architecture (painting canvas surfaces solely on root containers) and per-theme `accent_fg` high-contrast primary foreground tokens (`#FFFFFF` on Light, `#0B1220` dark obsidian ink on Dark).
  - Added an instant Light (**Swiss Acoustic Gallery**) ↔ Dark (**Acoustic Obsidian**) toggle button in the top-right bar with `.user_prefs.json` persistence (`ui_theme`) and full 4-language (`en`/`zh`/`ja`/`ko`) localization (`vc_eval/i18n.py`).
- **TopBar Refinement & Focus-Mode Live Evaluation Stage (`gui_app.py`, `vc_eval/gui/tab_compare.py`, `vc_eval/gui/eval_stage.py`)**:
  - Upgraded the `TopBar` brand emblem to a `22×22` cobalt acoustic squircle badge + crisp divider and `30px` floating pill nav tabs; automatically hides the idle KPI bar whenever `LiveEvalStageWidget` takes center stage.
- **Studio Transport Deck Bottom Bar (`vc_eval/gui/widgets.py`)**:
  - Upgraded the bottom audition player into a `52px` Studio Transport Deck featuring a live **96-bin amplitude waveform scrub bar**, vector play/stop controls, and a 1-click **`A/B` quick-toggle** (`Source vs Top 1`) synced directly to equal-loudness playback.
- **Dual-Theme Laboratory Acoustic Certificate & Full-App Visual Polish (`vc_eval/gui/battle_card.py`, `vc_eval/gui/debug_charts.py`, `vc_eval/gui/tab_*.py`, `vc_eval/gui/workflow_pages.py`)**:
  - Redesigned HD Battle Card exports into **Laboratory Acoustic Certificates** (Light Swiss Ceramic & Dark Acoustic Obsidian) with tri-color calibration trim, `LAB ID`, double-ring vector grade seal, monospace totals, clean radar padding, and numbered `01/02/03` R&D takeaways.
  - Propagated live `apply_theme()` across all 6 Pro tabs, Guided 4-step workflow, 2D MUSHRA, DAW charts, Matplotlib figures, 4-step Test Wizard, and idle hairline separators in `BatchTab`.

---

## [v0.55.0] - 2026-12-10

### Package C Full-Stack Evolution: Orthogonal 2D Blind Test, Batch Checkpoint/Workbook, 16 kHz Residual Mel & End-to-End Parity
- **Last-Mile UI & Report Parity (`config.yaml`, `vc_eval/scoring.py`, `vc_eval/report.py`, `vc_eval/html_report.py`, `vc_eval/gui/`)**:
  - Exposed **VoIP Burst Packet-Loss Profiles** (`discord_32k_loss5`, `game_voip_24k_loss10`) across `CompareTab`, `BatchTab`, and `WorkflowImportPage` dropdowns with full 4-language (`en`/`zh`/`ja`/`ko`) parity.
  - Cleaned legacy archived engine placeholders (`g1_audiobox: 0.00`, `g4_wavlm_sv: 0.00`) from `config.yaml` `sub_weights_singing` and normalized active singing weights cleanly to `1.00`.
  - Surfaced **`chunk_pumping_index`** (8–35 Hz streaming modulation pumping) and **`cpps_db`** (clinical harmonic cepstral prominence) across `scoring.py` diagnostics, `CompareTab` detail cards, Markdown & HTML reports, and 4-language `localize_diagnostic()`.
  - Upgraded **`BatchTab`**, **`html_report.py`**, and **`report.py`** with a 9-column leaderboard (including `G4 Stab` & `Gate/Perf`), a dedicated **Significance & Gates (Tab 4)** displaying Holm-Bonferroni `wilcoxon_p_adj`, `practical_significant`, `underpowered_n_lt_6` warnings, and De-ID (`G1/G2`) + `S8` anti-hallucination gate summaries.
  - Exposed hardware **`wire_baseline_ms`** loopback calibration and **`xrun_count`** drop telemetry in `WizardTab` Step 2 (`perf_latency.csv` + `capture_summary.json`).
  - Exposed **MUSHRA 7.0 kHz Mid-Anchor** toggle (`chk_mid_anchor`) and **Gwet's AC2 / Krippendorff's α** inter-rater reliability cards on Desktop (`BlindCalibrationTab`) and exported H5 packs (`export_mushra_web_pack`).
- **Core Product & Algorithm Upgrades (`vc_eval/mushra.py`, `vc_eval/blind_web.py`, `vc_eval/batch_analytics.py`, `vc_eval/gui/`, `scripts/`)**:
  - **Orthogonal 2D MUSHRA Blind Listening**: decoupled **Axis 1 (Naturalness & Cleanliness)** from **Axis 2 (Target Timbre Fit)** on both Desktop (`btn_mushra_2d`) and standalone HTML5 web packs (`orthogonal_2d=True`), adding `timbre_leaderboard` and `timbre_bias_delta` (>= 12-pt preference bias alert) to `mushra_to_votes_and_mos()`.
  - **Batch Checkpoint/Resume & 5-Sheet Excel Workbook**: added `BatchCheckpointStore` (atomic JSONL progress recovery + failed-item retry across GUI `BatchTab` and CLI `eval_vc.py batch --checkpoint --resume`) and `export_batch_excel_workbook()` (`System_Summary`, `Slice_Matrix`, `Pairwise_Significance`, `S8_Anti_Hallucination`, `Clip_Details`).
  - **Interactive 0–16 kHz Mel-Spectrogram & `A − B` Residual Heatmap**: upgraded `SpectrogramCompareWidget` with automatic refresh on selection change, `0–16 kHz` high-frequency sibilance view (`wav_48k`), bidirectional `RdBu_r` `A − B` dB difference map, and click-anywhere audio audition seek.
  - **Extended S1–S8 Stress Corpus CLI**: opened `--mode extended` (all `S1..S8` scenarios) and `--conditions` subset filtering in `scripts/tools/build_gaming_corpus.py`.

---

## [v0.54.0] - 2026-12-10

### Prominent Dual-Mode Entry, Zero-Jump In-Place Transition Veil & Release CI Fix
- **High-Contrast Color-Coded Dual-Mode Switcher (`vc_eval/gui/styles.py`, `vc_eval/i18n.py`, `gui_app.py`)**:
  - Upgraded the TopBar mode toggle to a `34px` high-visibility pill with distinct brand accents: `⚡ Pro Mode` (`#1A73E8` Blue) vs. `🧭 Guided Mode` (`#5B5CE6` Indigo) across all 4 languages (`en` / `zh` / `ja` / `ko`) while keeping full `TopBar <= 1240px` headroom and `106px` language selector width.
- **Zero-Destruction In-Place Switching + Frosted Transition Veil (`gui_app.py`)**:
  - Refactored `set_ui_mode()` to swap Pro TopBar tabs <-> Guided Left Sidebar + Stepper in place without destroying `centralWidget`, `CompareTab`, or `AudioPlayerBar` (completely eliminating window jump/flicker and preserving active playback).
  - Added `_ModeTransitionVeil`: a `340ms` hardware-smooth frosted glass transition card (`QVariantAnimation`) that gently buffers the layout reflow underneath before dissolving into the target mode.
- **GitHub Releases Workflow Fix (`.github/workflows/release.yml`)**:
  - Fixed NISQA gitless source staging URL from `refs/heads/main.zip` (404) to `refs/heads/master.zip`, unblocking automated Windows Portable + macOS Release builds.

---

## [v0.53.0] - 2026-12-10

### Dual-Mode Cohesive Studio: Classic Pro Workbench (Default) <-> Guided Pipeline + Live Engine Stage
- **Restored Classic Pro Mode as Default (`gui_app.py`, `vc_eval/gui/session.py`, `vc_eval/gui/styles.py`, `vc_eval/i18n.py`)**:
  - Restored the original 6-tab horizontal TopBar (`Compare`, `Batch Bench`, `Blind Calib`, `History`, `Model Manager`, `Test Wizard`) with full parameter sidebars, 5-level/0–100 dual MUSHRA listening, and full animation stages as **Pro Mode** (`"pro"`), set as the out-of-the-box startup default.
  - Added a segmented top-right pill switch (`Pro` / `Guided`, localized in `en` / `zh` / `ja` / `ko`) that performs instant, lossless switching between Pro Mode and Guided Mode while preserving loaded samples, batch folders, transcripts, weights, results, MUSHRA ratings, and player settings via unified `_snapshot_ui_state()` / `_restore_ui_state()`, and persists the user's preferred mode (`ui_mode`) to local `.user_prefs.json`.
- **Upgraded Guided Step 3 with Live Aurora Engine Stage (`vc_eval/gui/workflow_pages.py`)**:
  - Replaced Guided Step 3's plain progress bar with `FluidWaveProgressBar` + embedded `LiveEvalStageWidget` (`body_stack`), wiring real-time `stage_event` telemetry, hardware accelerator badges, elapsed/ETA counters, live stage peek toggle (`wf.btn_peek_stage`), and direct access to Scoring Rules & Weights from Step 3.
- **Visual-First PR Review Policy (`AGENTS.md`)**:
  - Formalized Section 4 requiring real `1280×720` Before/After visual captures whenever reviewing or shipping UI/UX changes.

---

## [v0.52.0] - 2026-12-10

### Guided 4-Step Quality Pipeline, Collapsible 4-Unit Sidebar & Dual-Mode Blind Listening (Enhanced Fusion of PR #1)
- **Architectural Fusion with Full Regression & Bug Prevention (`gui_app.py`, `vc_eval/gui/workflow_pages.py`, `vc_eval/gui/styles.py`, `vc_eval/gui/tab_batch.py`, `vc_eval/gui/tab_compare.py`)**:
  - Replaced the horizontal 6-tab bar with a collapsible left **AppNavSidebar** (`158px <-> 52px`, 4 core units: `Quality Eval`, `History`, `Model Manager`, `Material Studio`) while preserving all 4 right-side **TopBar** global status pills (`btn_update_pill`, `btn_weight_pill`, `lbl_model_pill`, `cmb_ui_lang`) across every unit.
  - Added the 4-step **QualityStepperBar** & guided pipeline launching at Step 1 (`WorkflowImportPage`, unified Multi-Product Batch + Single-Clip Detail with Flagship (12), Customize 21 Engines..., Target Voice Reference, Reference Transcript / Hotwords, Video WAV extract, and auto Mode-2 switching when no source audio is provided) -> Step 2 (Double-Blind Listening) -> Step 3 (`WorkflowEvalCalibPage`, Machine Eval & Self-Evolution Weight Calibration with non-locking validation, Stop/Cancel support, failure diagnostics, and instant weight presets) -> Step 4 (`Final Report`, auto-collapsing `CompareTab`'s left sidebar and streamlining `BatchTab` with one-click Batch/Single switching).
  - Kept `VCEvalMainWindow(..., initial_page: int = 0)` backward compatible for tests while defaulting desktop app startup in `main()` to Step 1 Guided Import (`initial_page=6`), and preserved Step 1 materials, workflow step progress, and blind rating mode across live UI language switches.
- **True Double-Blind Randomization & Dual-Mode Desktop/Web MUSHRA (`vc_eval/gui/tab_blind.py`, `vc_eval/mushra.py`, `vc_eval/blind_web.py`, `vc_eval/i18n.py`)**:
  - Added **5-Level Quick Rating (`10 / 30 / 50 / 70 / 90`)** by default with a 1-click toggle to **0–100 Precision Slider** on both Desktop (`BlindCalibrationTab`) and exported HTML (`export_mushra_web_pack`), paired with `five_level_mode=True` ITU-adapted listener screening in `screen_mushra_assessor()`.
  - Enabled true randomization (`seed=None`) for interactive Desktop/Web MUSHRA sessions & shuffled utterance presentation (`PK01`, `WF01`) while preserving deterministic `seed=42` defaults on library APIs (`build_mushra_trial`, `export_mushra_web_pack`); added client-side per-listener `shuffleArr(trials)` & `shuffleArr(stimuli)` in Web MUSHRA packs plus 4-language (`en`/`zh`/`ja`/`ko`) parity across all new keys (`SelectRows`, `QComboBox` popup tail fixes, and paired `unpolish()`/`polish()`).
  - Absorbed and upgraded UX concepts contributed by `@nemow0218-dotcom` in PR #1 (`feat/sidebar-workflow`).

---

## [v0.51.0] - 2026-12-10

### Multi-Agent Full-Stack Hardening: DirectML Concurrency Fix, Engine Alignment, Blind/MUSHRA & CLI/Updater Upgrade
- **Windows DirectML Concurrency & Cache/Offline Guard Fixes (`vc_eval/accelerator.py`, `vc_eval/runtime_cache.py`, `vc_eval/net_env.py`, `vc_eval/engine.py`)**:
  - Added global `_DML_EXEC_LOCK` and `_LockedOnnxSession` around DirectML ONNX Runtime session creation, probing, and `.run()` calls plus sequential scheduling for GPU ONNX stages (`scoreq`, `redimnet2`, `aasist3`) under `directml`, eliminating native `0xc0000374` (`STATUS_HEAP_CORRUPTION`) crashes during parallel CPU/GPU execution.
  - Migrated all engine stages to atomic `acquire_cached_model()` pinning with raised CPU resident standby headroom (`1600 MB`) and explicit DirectML VRAM tracking; switched all `torch.load` compat shims to a single reentrant `unsafe_torch_load_guard()`; fixed `amp_autocast("mps")` exception propagation.
  - Fixed `local_hf_offline_guard` to restore `hf_consts.HF_HUB_OFFLINE` and `transformers.utils.hub._is_offline_mode` even when `huggingface_hub` was lazily imported inside the guard; pre-synced UTMOSv2 `wav2vec2-base` and `timm` backbones; excluded `.huggingface-shared-blobs` and active `.refs` from orphan cleanup and skipped `hub/blobs/` symlinks during offline pack ZIP export.
- **Engine, Mode 1 ASR & Collaborative De-ID Hardening (`vc_eval/metrics_*.py`, `vc_eval/engines/`, `vc_eval/scoring.py`, `vc_eval/human_aligner.py`, `vc_eval/diagnostics_ai.py`)**:
  - Fixed Mode 1 cross-run eval cache key poisoning so source clean transcripts always resolve before VC scoring; kept clean source audio separate from VoIP degradation; fixed `Qwen3ASRMetric` FP16/BF16 dtype alignment, Pascal compute capability fallback, `processor.parse_output()`, Cantonese `yue` routing, and exponential WER/CER scoring parity; hardened `SQUIMMetric`, `audio_io.compute_dsp_stats`, `metrics_prosody.py`, `NISQA`/`NISQA-TTS` short-clip & silence safety, and `SingPitchMetric` `±24 st` wide-range search.
  - Upgraded `deid_gate` with `CAM++` + `ReDimNet2` collaborative anti-false-cap protection, exempted `G_EXEMPT` from de-ID alerts, synchronized `g1_aasist3: 0.00` in singing weights, updated AI debug logs & human aligner telemetry for all 21 models, and aligned `Tab_Env` selective sync filters (`include_specialty`, `lang_only` limited to `legacy`).
- **GUI, MUSHRA, i18n & Crash-Prevention Polish (`vc_eval/mushra.py`, `vc_eval/gui/`, `gui_app.py`, `vc_eval/i18n.py`)**:
  - Unwrapped `TemporaryDirectory.name` cleanly in `BlindCalibrationTab` & `mushra.py`; added `play_mushra_index()` for keys `1–9`, `cleanup()`, accurate `btn_reveal` gating, VoIP/Whisper passthrough, and missing `is_source` cache metadata.
  - Hardened `VCEvalMainWindow`: added `_has_active_background_workers()` guard & full MUSHRA/engine/reference state preservation across live UI language switches, fixed `AppUpdateDialog` cleanup before restart, added `unpolish()` before `polish()`, fixed `ScoringRulesAndWeightsDialog` Tab 3 ON/OFF badges via `col_key` in all 4 languages, widened `BattleCard` tag pills, filtered empty columns in horizontal engine breakdown, and completed 4-language (`en`/`zh`/`ja`/`ko`) i18n keys including `lang.yue` & localized Batch/Blind/Wizard views.
- **CLI, Updater, Release CI & Documentation (`scripts/`, `vc_eval/app_updater.py`, `.github/workflows/release.yml`, `requirements.txt`, `docs/`)**:
  - Added `eval_vc.py ci-gate`, `--domain`, `--engines`, and `calibrate.py --evolve`; updated portable updater with strict `SHA256SUMS.txt` abort guards, protected capture/calibrated paths, `chcp 65001 >nul`, POSIX `+x` permission restoration, dead-proxy cleanup, and PyPI mirror retry.
  - Upgraded `.github/workflows/release.yml` to bundle gitless `vendor/NISQA/nisqa` source and preserve Unix `+x` bits via Python `zipfile`; updated `requirements.txt` (`transformers>=5.27.0`, HTTP ZIP `utmosv2`), `setup.ps1`/`setup_mac.sh`, and `THIRD_PARTY_LICENSES.md` (all 21 engines).
  - Added `.github/workflows/pr_check.yml` automated PR quality gate (`py_compile`, YAML syntax, root hygiene `<=15` items, 4-language i18n parity, `torch`-before-`PySide6` DLL order, and full Windows unit/GUI regression suite).

---

## [v0.50.0] - 2026-12-10

### Model Cache UX Clarity: Active-14 Default View, Archived/Deprecated Badges & Zero-Confusion Missing Counter
- **Active-First Default Model View (`vc_eval/gui/tab_env.py`, `vc_eval/i18n.py`)**:
  - Switched the default `Model Cache` tab filter to **`Active (14)` / `当前在用 (14)`** (11 Core Elite + 3 Specialty Add-ons) and grouped table rows cleanly by tier (`Core -> Specialty -> Archived Legacy`) so new users never see superseded legacy models cluttering their initial view.
  - Archived Legacy models (`7`) are excluded from **`Missing (N)`** and show calm muted-gray **`Archived` (`已废弃 (免下)`)** or **`Archived (Old)` (`已废弃 (可清理)`)** status badges plus **`Superseded` / `Safe to Clean`** with explicit per-engine replacement tooltips (e.g., `Qwen3-ASR 0.6B`, `ReDimNet2-B6 + CAM++`, `Spectra-AASIST3`) — never alarming amber `Pending` warnings.
  - Updated the readiness summary to match the TopBar green pill (`Core Elite: 11/11 ready · Specialty: 3/3 ready`), auto-hid `Clean Legacy Cache` once zero reclaimable cache remains, and moved legacy Whisper-only controls (`Whisper Turbo`, `Sync current speech language only`) into the `Archived Legacy (7)` view.
- **Faster Update Checks (`vc_eval/model_updater.py`)**:
  - `check_all_updates()` now skips upstream HTTP/Hub queries for all 7 archived legacy engines (`status="deprecated"` / `"deprecated_cached"`), cutting update-check latency by ~33% and eliminating false offline warnings on retired engines.

---

## [v0.49.0] - 2026-12-10

### Interactive UI Polish: Zero QComboBox Empty Tail, Material 3 Full-Row Table Selection & Zero Column Truncation
- **Eliminated Qt6 `QComboBox` Popup Empty Bottom Void (`vc_eval/gui/styles.py`)**:
  - Added `_ModernComboItemDelegate` (uniform 30px item height, `0px` vertical padding mismatch) and post-show `_sync_combo_popup_geometry()` using actual `QListView.visualRect` bounds without double-counting `frameWidth`, eliminating the `34px` (`TopLangCombo`) to `82px` (`PlayerDeviceCombo`) blank white void below the last dropdown option and clamping edge popups cleanly inside screen bounds.
- **Global Material 3 Full-Row Table Selection (`vc_eval/gui/styles.py`)**:
  - Added explicit `QTableWidget::item:selected` (`#E8F0FE` / `#1967D2`), `:selected:!active`, and `:focus` rules plus automatic `polish_table()` (`SelectRows`) across all tables — eliminating harsh Windows native `#0078D7` single-cell highlight blocks.
- **Model Cache & History Table Zero-Truncation & Hygiene (`vc_eval/gui/tab_env.py`, `vc_eval/gui/tab_history.py`, `vc_eval/gui/tab_compare.py`, `vc_eval/net_env.py`, `vc_eval/i18n.py`)**:
  - Filtered HuggingFace `.locks/` directories out of `_find_first()` in `net_env.py` so lock directories never appear in `Cache Path` or hijack cache scans.
  - Rebalanced `EnvModelsTab` 8-column widths, tightened `env.upd_pinned` (`已锁定版本` / `Pinned (Local)`), localized missing/built-in version labels in English (`Built-in`, `-` — zero CJK leak), displayed compact project-relative cache paths (`models_cache\...` / `vendor\...` with full absolute path on tooltip), and tucked the retired `Whisper large-v3-turbo` optional bar away unless cached or browsing Archived Legacy.
  - Formatted `HistoryTab` timestamps cleanly (`YYYY-MM-DD HH:MM`, full ISO in tooltip) with balanced splitter widths so `Time | Mode | Best Sample | Grade | Score` all display untruncated; ensured `CompareTab` Engine Breakdown headers (`DNSMOS Pro`) never clip.
- **Permanent Interactive-State Regression Gate (`tests/test_core.py`, `AGENTS.md`)**:
  - Added `test_v0490_combobox_popup_tail_table_selection_and_zero_truncation_gate` verifying live opened `QComboBox` popup height (`dead_tail <= 10px`), global `SelectRows`, zero `.locks` leaks, zero EN CJK leaks on missing models, and zero non-path column clipping.

---

## [v0.48.0] - 2026-12-10

### GitHub Storefront Overhaul: Ultra-Clean Root Layout (34 -> 14 Items), Releases-First README & Refreshed UI Showcase
- **Repository Root Slimming (`34 -> 14` Top-Level Entries, `-59%` Visual Noise)**:
  - Consolidated all 6 non-default multilingual READMEs into `docs/i18n/` (keeping only the primary `README.md` in root; removed duplicate `README_ZH.md`).
  - Moved `CHANGELOG.md` and `THIRD_PARTY_LICENSES.md` into `docs/`, moved `CONTRIBUTING.md` into GitHub-native `.github/CONTRIBUTING.md`, and removed the placeholder `sample_audio/` directory (auto-created on demand & ignored via `.gitignore`).
  - Unified `launcher/`, `tools/`, `setup.ps1`, `setup_mac.sh`, `run_easy.py`, `eval_vc.py`, `calibrate.py`, and macOS `VoiceEvalLab.app` template under `scripts/` (moving `fit_weights_from_votes` cleanly into `vc_eval/human_aligner.py`).
  - Untracked compiled Windows `.exe` binaries from Git root (distributed automatically via `.github/workflows/release.yml` in **GitHub Releases** portable ZIPs, and auto-built locally by `scripts/setup.ps1`).
- **Flagship README Storefront & Refreshed `v0.48` Showcase Screenshots (`README.md`, `docs/i18n/`, `docs/ARCHITECTURE_AND_CLI.md`, `docs/images/`)**:
  - Redesigned `README.md` and `docs/i18n/README_*.md` for instant above-the-fold clarity with a prominent **GitHub Releases 1-Click Download** callout, concise 3-tier engine matrix (`11 Core Elite ~4.96 GB`), and offloaded deep CLI/CI/plugin developer reference into `docs/ARCHITECTURE_AND_CLI.md`.
  - Regenerated all 14 sanitized `zh` & `en` showcase screenshots reflecting the slim `11/11 Core Ready` pill, 5-chip Model Cache filter + 1-click legacy purge, and `App Update` center.
  - Added permanent `test_v0480_clean_github_root_and_storefront_links` regression guard enforcing `<= 15` tracked root entries, zero tracked root `.exe` binaries, and 100% valid cross-language/image/doc links.

---

## [v0.47.0] - 2026-12-10

### GitHub Releases Dual-Channel Auto-Updater, Offline ZIP Import & Automated Release Pipeline
- **Dual-Channel Self-Updater Core (`vc_eval/app_updater.py`)**:
  - Added non-blocking GitHub Releases version check (`check_github_release_update()` against `/repos/hzqedison/voice-eval-lab/releases/latest`) with 3.5s background timeout, clean offline/404 fallback, per-version skip preference, and optional user-supplied GitHub download mirror prefix stored strictly in untracked `results/.user_prefs.json`.
  - **Channel A (Git repo)**: runs safe `git pull --ff-only` with dirty-tree guard and automatic incremental `.venv` `pip install -r requirements.txt` only when `requirements.txt` SHA-256 changes.
  - **Channel B (Portable ZIP & Manual Offline ZIP Import)**: downloads platform ZIP (`Windows-Portable.zip` / `macOS.zip`) + `SHA256SUMS.txt`, enforces SHA-256 verification and atomic ZipSlip rejection, **strictly preserves `models_cache/`, `results/`, `.venv/`, and user `config.yaml`**, never touches unchanged `VoiceEvalLab.exe` / `VoiceTestWizard.exe` (minimizing antivirus false positives), and stages atomic `.exe.new` post-exit swap scripts only when launcher binaries actually change.
- **Desktop Update Center UI (`gui_app.py`, `vc_eval/gui/tab_env.py`, `vc_eval/gui/styles.py`, `vc_eval/i18n.py`)**:
  - Added compact TopBar `↑ 新版 vX.Y.Z` / `↑ vX.Y.Z` update pill (hidden when up-to-date, zero clutter), **App Update** button in `EnvModelsTab`, and full 4-language (`en / zh / ja / ko`) `AppUpdateDialog` offering **1-Click Update & Restart**, **Import Local Update ZIP**, **Open GitHub Releases**, and **Skip This Version**.
- **Automated GitHub Releases Packaging Workflow (`.github/workflows/release.yml`)**:
  - Pushing any `v*` tag automatically verifies version parity, builds clean Windows native `.exe` launchers, packages `VoiceEvalLab-<tag>-Windows-Portable.zip` and `VoiceEvalLab-<tag>-macOS.zip` (excluding caches/results/venv), generates `SHA256SUMS.txt`, extracts matching `CHANGELOG.md` notes, and publishes a GitHub Release automatically.

---

## [v0.46.0] - 2026-12-10

### Model Slimming & 3-Tier Engine Architecture (11 Core Elite ~4.96 GB · Unified Qwen3-ASR · 1-Click Legacy Cache Purge)
- **3-Tier Engine Partition (`vc_eval/engines/__init__.py`, `config.yaml`)**:
  - Slimmed default local model footprint by **58%** (**`11.84 GB` (21 models) -> `~4.96 GB` (11 Core Elite)**) while preserving 100% of registered 21 plugins for historical replay and explicit opt-in:
    - **Core Elite (11, default ON)**: `UTMOSv2`, `DistillMOS`, `SCOREQ`, `NISQA`, `DNSMOS`, `DNSMOS Pro`, `SQUIM`, `Qwen3-ASR 0.6B-hf` (unified across 30+ languages & 22 Chinese dialects), `CAM++`, `ReDimNet2-B6`, `emotion2vec+`.
    - **On-Demand Specialty Add-ons (3, auto-enabled only in Singing / Flagship mode)**: `SingMOS-Pro`, `Singing Pitch`, `Spectra-AASIST3`.
    - **Archived / Superseded Legacy (7, default OFF & never auto-downloaded)**: `WavLM-SV` (ceiling-collapsed / false `G2` triggers), `Meta Audiobox` (793 MB, 15.6s/run, lowest variance `std=0.145`), `OpenAI Whisper` (`1.85 GB`, unified into `Qwen3-ASR`), `FunASR Paraformer-zh` (`953 MB`, unified into `Qwen3-ASR`), `AI Authenticity` (superseded by `Spectra-AASIST3`), `NISQA-TTS` (colinear with `UTMOSv2/DistillMOS/NISQA`), `SpeechBERTScore` (redundant WavLM embedding).
  - Updated `fast` preset to 5 ultra-fast Core Elite engines (`nisqa`, `distillmos`, `dnsmos_pro`, `squim`, `speaker`, removing slow legacy `audiobox`) and `standard` preset to 8 Core Elite engines (`+utmos`, `scoreq`, `qwen3_asr`).
- **Core-First Sync & Safe 1-Click Legacy Cache Purge (`vc_eval/model_updater.py`, `vc_eval/gui/tab_env.py`, `gui_app.py`)**:
  - Added `filter_core_sync_targets()`, `inspect_legacy_cache_reclaimable()`, and `purge_legacy_model_caches()` with strict `relative_to(models_cache)` containment guards and Core/Specialty path protection (safely reclaims `~4.73 GB` of superseded legacy caches without touching Core or Singing/AASIST3 weights).
  - Updated TopBar model readiness pill to track **Core Elite readiness (`11/11 核心模型就绪` / `11/11 Core Ready`)** with a 3-tier hover breakdown; added `Archived Legacy (7)` filter chip and 1-click **Clean Legacy Cache** button in `EnvModelsTab`.
  - Collapsed the 7 retired engines into a bottom `CollapsibleSection` (`expanded=False`) inside `EnginePickerDialog` across `en / zh / ja / ko`.

---

## [v0.45.0] - 2026-12-10

### Singing Evaluation Overhaul: Key Transposition, Speech-Penalty Isolation, Mode-2 Musicality & BGM Pre-Check
- **Singing Weight Rebalancing & Speech-Bias Isolation (`config.yaml`, `vc_eval/scoring.py`)**:
  - Elevated `SingMOS-Pro` to the true primary naturalness driver (`g1_singmos: 0.62`, cutting low-variance `Audiobox: 0.14` and speech-biased `UTMOSv2: 0.08`) and elevated wide-range singing pitch (`g4_sing_pitch: 0.48`, lowering inflated `WavLM-SV: 0.06` and speech `prosody: 0.05`) inside `sub_weights_singing`.
  - Rebalanced G3 clarity in singing mode to **65% acoustic vocal clarity (SIG/STOI/MidHNR) + 35% ASR** (vs 40%/60% in speech) with relaxed `0.25` ASR cap threshold so vibrato and sustained vowels no longer collapse clarity scores, mirrored identically in `compute_effective_weight_breakdown()`.
- **Eliminated False Speech Diagnostics & Penalties in Singing Mode (`vc_eval/scoring.py`)**:
  - Suppressed speech-only diagnostic false alarms when `content_type == "singing"` (`utmosv2_min < 2.0`, 650Hz-capped `pitch_glitch`, speech-register `formant_issue`), relaxed singing thresholds for `mud_pen` (`-1.0 dB`), `bak_pen` (`3.10` / cap `0.18`, zeroed when accompaniment is detected), `peak_pen` (`-0.15 dBFS` protecting mastered vocals), and `metal_pen` (`65/50` @ `0.6×` protecting Singer's Formant harmonics).
  - Added configurable `singing.deid_headroom` (`+0.06`) to `deid_gate` thresholds in singing mode (preventing melody-correlated cover vocals or `WavLM-SV` alone from falsely triggering `G2` caps) with an actionable `mild_beautify` hint.
- **Smart Auto Key-Transposition, Mode-2 12-TET Musicality & BGM/Reverb Pre-Check (`vc_eval/metrics_sing_pitch.py`, `vc_eval/engines/p15_sing_pitch.py`, `vc_eval/i18n.py`)**:
  - Wired `singing.pitch_align_mode: auto` into `SingingPitchPlugin`: automatically locks onto clean full-song non-octave key transpositions (e.g., `+5` semitones up when `>=78%` of frames lock within `±0.65 st` & median `<=0.40 st`) while strictly catching partial or wobbly off-key singing.
  - Added tuning-offset-invariant **12-TET equal-temperament deviation (`sing_scale_dev_cents`)** and **flatline melody detection (`sing_melody_flat_flag`)** so Mode-2 (no-reference) no longer hands `4.8` to flatlined pitch-locked vocoder outputs.
  - Added deterministic `detect_singing_accompaniment_or_reverb()` and wired `kind="singing_bgm"` warnings into `check_input_fairness()` (surfacing automatically in CompareTab amber banner, Battle Card PNG, CLI, Markdown & HTML reports across `en / zh / ja / ko`).
- **4-Language Parity & Regression Gate (`vc_eval/i18n.py`, `tests/test_core.py`)**:
  - Added 4-language translations for `fair.singing_bgm`, `fair.singing_bgm_advice`, singing BGM/flatline diagnostics, and `[De-ID Gate G1/G2]` diagnostics, plus `test_v0450_singing_overhaul_key_align_mode2_bgm_and_speech_exemptions`.

---

## [v0.44.0] - 2026-12-10

### Multi-Model Diagnostic Audit Overhaul: Determinism, Acoustic Physics, Psychometric Rigor & VoIP Simulation
- **P0 Cache Isolation, Thread Safety & Determinism (`vc_eval/runtime_cache.py`, `vc_eval/engine.py`, `vc_eval/net_env.py`, `vc_eval/model_updater.py`, `vc_eval/metrics_utmos.py`, `vc_eval/metrics_nisqa.py`)**:
  - Removed `"sing_pitch"` from `REFERENCE_FREE_PLUGINS` (fixing source-reference poisoning in singing cache), expanded `build_eval_cache_key()` schema (`v2`) with `precision_mode`, `device`, `code_version`, `audio48k_digest`, and `ui_language`, raised cache capacity (`800 -> 4000`), fixed Windows temp-file replacement race via `NamedTemporaryFile` + `os.replace`, and added progressive per-stage cache flushing.
  - Added `ModelResidentCache.pin()` / `pin_cached_model()` active-inference guard to prevent concurrent eviction UAF, fixed `p14_singmos` MPS GPU pool accounting, protected `torch.load` monkey-patching and reference-counted `local_hf_offline_guard` with `RLock`, skipped global offline override during parallel uncached runs, propagated `InterruptedError` without triggering MPS->CPU reruns, wired `invalidate_models_status_cache()`, and localized the CPU-only fallback string in `net_env.py`.
- **Acoustic Physics, DSP & Scoring Math Calibration (`config.yaml`, `vc_eval/scoring.py`, `vc_eval/voice_diagnostics.py`, `vc_eval/diagnostics_ai.py`, `vc_eval/metrics_speech_bert.py`, `vc_eval/metrics_sing_pitch.py`, `p06_dnsmos.py`, `p04_audiobox.py`, `p08_asr.py`, `p09_whisper.py`)**:
  - Added explicit `sub_weights_singing` block in `config.yaml` (eliminating fragile `g1_utmos == 0.32` sentinel), balanced `g1_distillmos` / `g2_dnsmos_pro` colinearity, switched FunASR/Whisper scoring to smooth exponential curves (`cer_exp_scale`, `wer_penalty_scale`) with Arabic orthographic normalization, and added utterance-level CMVN to `SpeechBERTScore` to remove speaker-timbre bias.
  - Upgraded `deid_gate` to collaborative CAM++ + WavLM-SV confirmation (preserving single-metric ReDimNet2/WavLM fallbacks and adding `target_source_margin`), fixed `pitch_break_pen` (`pg_cnt >= 3`), exempted 650Hz speech YIN breaks in singing mode, prevented UTMOS tail double-counting on G1, and made `bak_pen` / `boom_pen` source-relative.
  - Refactored `vocoder_buzz_index` (`220-4500 Hz` bandpass + pre-notch F0 denominator + `chunk_pumping_index` `8-35 Hz`), soprano harmonic attenuation in `metallic_harshness_index`, F0-adaptive LPC formants (`order=12/18`) with log-`F3` + symmetric F2M guard + sub-harmonic `male_chest_leak`, dynamic `-56 dBFS` whisper thresholds, clinical `cpps_db`, Boersma parabolic `MidHNR`, sibilant-safe `wet_smear`, S8 breathy babble + stationary fan-hum exemption, `nacf`-gated singing frames + optional semitone transposition.
- **Psychometrics, MUSHRA Compliance & Alignment Gate (`vc_eval/human_aligner.py`, `vc_eval/blind_web.py`, `vc_eval/mushra.py`, `calibrate.py`, `vc_eval/gui/tab_blind.py`)**:
  - Upgraded Bradley-Terry Elo to Davidson tie-parameter BT with connected-component zero-centering & cluster bootstrap, switched `fit_weights_from_votes` CV to pair/utterance GroupKFold with OOF SRCC promotion gating & canonical `(min, max, rater_id)` vote bank deduplication, and balanced G1–G4 active pair acquisition by Fisher norm.
  - Added ordinal **Gwet's `AC2`** (eliminating Fleiss' Kappa prevalence paradox) and **Krippendorff's `alpha`** to `analyze_blind_responses()`, enforced ITU-R BS.1534 per-trial `< 90` screening & optional `7.0 kHz` mid-anchor in `mushra.py`, enforced H5 MUSHRA listen-before-submit & skipped secret JSON files, blocked spam/HOLD promotion persistence in `tab_blind.py` and `calibrate.py`.
- **Batch Rigor, Capture/VoIP Realism & UI Preset Alignment (`vc_eval/batch_analytics.py`, `vc_eval/history.py`, `vc_eval/capture.py`, `vc_eval/voip_sim.py`, `vc_eval/gui/tab_compare.py`)**:
  - Added condition prefixes to `_paired_clip_key`, Holm-Bonferroni corrected Wilcoxon (`wilcoxon_p_adj`, `practical_significant`, `underpowered_n_lt_6`), strict `s8_only` isolation, and `ValueError` on misspelled CI `--target-system`.
  - Added `wire_baseline_ms` & xrun counters + barrier-gated multi-mic sync in `capture.py`, Gilbert-Elliott burst packet-loss profiles (`discord_32k_loss5`, `game_voip_24k_loss10`) & active-speech Opus delay alignment in `voip_sim.py`, and fixed `tab_compare.py` regional preset keys (`jp_kr_vtuber`, `cn_voiceroom`, `sea_mobile_voip`).

---

## [v0.43.0] - 2026-12-10

### Next-Gen 2026 Engine Trio (18 → 21 Engines): ReDimNet2-B6, Qwen3-ASR 0.6B & Spectra-AASIST3
- **Engine #19 — `ReDimNet2-B6` Next-Gen Speaker Verification (`vc_eval/metrics_redimnet2.py`, `vc_eval/engines/p19_redimnet2.py`, `config.yaml`, `vc_eval/scoring.py`)**:
  - Integrated the MIT-licensed ONNX export (`soniqo/ReDimNet2-B6-ONNX-FP32`, 48.9 MB, cosine `1.0000` parity with PalabraAI/ReDimNet2 B6 `vb2+vox2_v0-lm.pt`) running via accelerated ONNX Runtime (`DirectML` GPU/NPU, macOS `CoreML` ANE, `OpenVINO` NPU, `QNN`, or CPU) with **zero extra pip dependencies**.
  - Enabled by default (`all` / `standard` presets) inside G4 (`stability`) and directly wired into **`deid_gate`** (`redimnet2_mild: 0.55`, `redimnet2_severe: 0.70`) alongside `CAM++` and `WavLM-SV` for channel/VoIP-robust de-identification protection & target speaker matching.
- **Engine #20 — `Qwen3-ASR 0.6B` Multilingual & 22-Dialect ASR (`vc_eval/metrics_qwen3_asr.py`, `vc_eval/engines/p20_qwen3_asr.py`)**:
  - Integrated Alibaba's 2026 flagship lightweight ASR (`Qwen/Qwen3-ASR-0.6B-hf`, Apache-2.0) natively via installed `transformers` (`Qwen3ASRForConditionalGeneration` + `Qwen3ASRProcessor`), supporting **30+ global languages, 22 Chinese dialects, hotword prompting, CUDA/MPS acceleration, and Host-RAM hot standby**.
  - Available in 1 click or via `Flagship` preset inside G3 (`intelligibility`), wired into high-ASR-error caps, diff chips, and R&D swallowed-syllable diagnostics.
- **Engine #21 — `Spectra-AASIST3` Next-Gen Neural Vocoder Artifact Detector (`vc_eval/metrics_aasist3.py`, `vc_eval/engines/p21_aasist3.py`)**:
  - Integrated the Apache-2.0 official upgraded successor to AASIST3 (`lab260/Spectra-AASIST3`, self-contained `spectra-aasist3.onnx`, XLS-R-300M + KAN-AASIST graph attention) with exact upstream preprocessing (`0.97` preemphasis + deterministic `64,600`-sample active windows + DirectML/CoreML/CPU ONNX Runtime).
  - Available in 1 click or via `Flagship` preset inside G1 (`naturalness`) to detect modern Flow-Matching / Diffusion / HiFi-GAN neural vocoder artifacts.
- **DirectML Numerical Parity Guard & Single-GPU Scheduling (`vc_eval/accelerator.py`, `vc_eval/engine.py`, `vc_eval/runtime_cache.py`)**:
  - Added per-model `graph_opt` control to `create_onnx_session()` (`ORT_DISABLE_ALL` for opset-18 `ReDimNet2-B6` -> `cos_vs_cpu = 1.000000`, `ORT_ENABLE_BASIC` for XLS-R+KAN `Spectra-AASIST3` -> `max_diff_vs_cpu = 0.000000`), preventing silent DirectML graph-fusion drift while preserving 2.5×–12× GPU speedup.
  - Scheduled heavy DirectML ONNX workloads (`redimnet2`, `aasist3`) sequentially in the GPU lane on single-GPU Windows CUDA hosts to eliminate WDDM VRAM thrashing (while keeping true hardware-parallel NPU execution on Apple CoreML ANE / Intel OpenVINO NPU), added `"aasist3"` to `REFERENCE_FREE_PLUGINS`, and wired `_auto_src_ref` cache propagation for `qwen3_asr`.
- **Model Updater, 4-Language Parity & Regression Gate (`vc_eval/model_updater.py`, `vc_eval/gui/tab_env.py`, `vc_eval/i18n.py`, `tests/test_core.py`)**:
  - Added single-file minimal HF downloads for `redimnet2` and `aasist3` (saving `> 1.3 GB` duplicate blobs), added full `en / zh / ja / ko` translations & diagnostics for all 3 engines, updated UI filters (`16 Core + 5 Flagship & Singing = 21`) & 8 multilingual READMEs (`18 → 21` engines), and added `test_v0430_redimnet2_qwen3_asr_and_spectra_aasist3`.

---

## [v0.42.0] - 2026-12-10

### Complete Loop Closure: S8 Speech-Score Isolation, CI Regression Gates, Mixed-Codec Fairness & Alignment Diagnostics
- **`S8_noise_only` Speech-Average Isolation (`vc_eval/batch_analytics.py`, `eval_vc.py`)**:
  - Excluded `S8_noise_only` clips from speech `system_summary.total_score` / `dim_*` averages, `condition_matrix`, and `compute_pairwise_significance()` (`exclude_s8=True` by default), keeping pure-noise anti-hallucination strictly isolated in `noise_hallucination_summary` and CLI S8 summary so clean-silence models are never penalized by low silent MOS scores.
  - Added `speech_count`, `s8_count`, `s8_hallucination_pct`, `s8_pass_clean`, `deid_g1_count`, and `deid_g2_count` fields to `system_summary`.
- **CI Regression Gate Linked to S8 & De-ID Severe Leakage (`vc_eval/history.py`)**:
  - Upgraded `_extract_gate_snapshot()` & `evaluate_regression_gate()` with `max_s8_hallucination_rise=3.0` and `fail_on_deid_severe=True` so CI fails automatically (`exit code 2`) whenever `S8` false-trigger regresses or new `G2_SEVERE` source-voice leakage appears.
- **Mixed Lossless vs Lossy Codec Fairness Guard (`vc_eval/scoring.py`, `vc_eval/i18n.py`)**:
  - Extended `check_input_fairness()` with `mixed_lossless_lossy` detection across `en / zh / ja / ko` (raises `warning` when any lossy sample is `< 128 kbps`, `info` otherwise).
- **Human Aligner Flagged Engines & Low-Kappa Promotion Guard (`vc_eval/human_aligner.py`, `calibrate.py`)**:
  - Added `flagged_engines` diagnostics (identifying negative-SRCC or `< 55%` agreement engines) and `inter_rater_kappa < 0.21` auto-promotion blocking (`--blind-analysis` CLI support) to prevent calibrating weights on severely split human ratings.

---

## [v0.41.0] - 2026-12-09

### Evaluation Fairness Hardening, De-ID Hard Cap Gate, S8 Anti-Hallucination & Statistical Rigor
- **De-ID Leakage Hard Cap Gate (`config.yaml`, `vc_eval/scoring.py`, `gui_app.py`, `tab_compare.py`, `battle_card.py`, `report.py`, `html_report.py`)**:
  - Added configurable `deid_gate` block (`enabled`, `mode: standard | mild_beautify`, `campp_mild: 0.58`, `campp_severe: 0.72`, `wavlm_mild: 0.78`, `wavlm_severe: 0.86`, `mild_cap: 3.30`, `severe_cap: 2.60`) to prevent minimal-VC / near-passthrough samples from scoring `4.3+ (S)`.
  - Automatically assigns `G2_SEVERE` / `G1_MILD` / `G0_PASS` / `G_NA` / `G_EXEMPT`, caps `total_score`, preserves `raw_total_score`, recomputes `grade`, and appends high-priority alerts.
  - Registered `deid_gate` as the **10th Perceptual Veto Rule** with a live enable/mode switcher (`Standard` vs `Mild Beautify`) inside `ScoringRulesAndWeightsDialog` Tab 2, plus prominent `G1/G2` badges across `CompareTab`, HD Battle Card PNG, Markdown, CLI, and interactive HTML reports.
- **Input Encoding / Bitrate / Sample-Rate Fairness Pre-Check (`vc_eval/scoring.py`, `report.py`, `html_report.py`, `tab_compare.py`, `battle_card.py`)**:
  - Added deterministic `check_input_fairness(results)` checking non-source samples for low-bitrate lossy audio (`< 64 kbps`), `≥ 2.0×` lossy bitrate gaps, mismatched `orig_sr` (e.g., `16 kHz` vs `48 kHz`), and `≥ 6 dB` active RMS spreads.
  - Surfaces actionable lossless-WAV re-export advisories in `generate_plain_summary()`, CLI console, Markdown/HTML reports, `CompareTab` top amber banner, and HD Battle Card PNG.
- **Capped Configurable Penalties & Deep-Voice `boom_pen` Anti-False-Positive (`config.yaml`, `vc_eval/scoring.py`)**:
  - Added `penalties` caps (`g1_max_pen: 1.25`, `g2_max_pen: 1.25`, `g4_max_pen: 0.90`, `enabled: true`) preventing chained penalties from crushing mid/low samples to the `1.0` floor, and persisted full per-term `penalty_breakdown` in `result.dsp`.
  - Refined `boom_pen` (`60–300 Hz > 58%`) to require corroborating evidence (`mid_hnr < 0.0 dB` OR `f0_median_hz > 145 Hz` OR `≥ +18%` low-end buildup vs source), eliminating false penalties on clean resonant deep male voices.
- **`S8_noise_only` Anti-Hallucination Stress Condition & Noise-Resilient Prosody (`vc_eval/corpus.py`, `voice_diagnostics.py`, `metrics_prosody.py`, `engine.py`, `batch_analytics.py`)**:
  - Extended `STRESS_CONDITION_DIRS` with `("S8", "S8_noise_only")` and added deterministic 10s `synthesize_noise_only_clip()` (mechanical keyboard + mouse double-clicks + subtle fan floor, zero speech).
  - Added `compute_noise_hallucination_metrics(wav_16k)` measuring `hallucination_voiced_pct`, `false_trigger_sec`, and `false_trigger_peak_db`, aggregated separately per system in `batch_analytics.py`.
  - Upgraded `metrics_prosody.py` with frame-level unbiased normalized autocorrelation periodicity confidence + spectral flatness gating so `S2` keyboard impulses and `S6` BGM bleed no longer pollute voiced F0 contours.
- **Paired Batch Significance, Conversion Difficulty Buckets & Blind Inter-Rater Reliability (`vc_eval/batch_analytics.py`, `blind_web.py`, `report.py`, `html_report.py`)**:
  - Added deterministic pairwise **Wilcoxon signed-rank `p-value`**, **95% Bootstrap CI** (`n=1000, seed=42`), and clip-level **Win / Tie / Loss** statistics when `≥ 2` systems share `≥ 5` paired clips, exported to `analytics.json`, Markdown, and HTML battle reports.
  - Extended `parse_sample_metadata()` and `_breakdown_matrix.csv` with the `Bucket` conversion difficulty axis (`M2M / M2F / F2M / F2F / SameGender / CrossGender / Unspecified`).
  - Added **Fleiss' Kappa**, **majority-vote inter-rater agreement %**, and **per-rater win-rate & panel alignment** breakdown into `analyze_blind_responses()`, `blind_report.md`, and `blind_analysis.json`.
- **4-Language Parity & Regression Suite (`vc_eval/i18n.py`, `tests/test_core.py`)**:
  - Added full `en / zh / ja / ko` translations and `test_v0410_deid_gate_fairness_penalties_s8_and_stats` validating all 5 subsystems with strict `0.0000` forward/reverse determinism.

---

## [v0.40.0] - 2026-12-09

### Cross-Platform GPU + NPU + macOS Apple Silicon (MPS & ANE) Heterogeneous Acceleration (`6×–9×` Faster)
- **Unified Heterogeneous Accelerator Router (`vc_eval/accelerator.py`, `vc_eval/net_env.py`)**:
  - Auto-detects and routes PyTorch & ONNX Runtime workloads across **Windows NVIDIA CUDA Tensor Cores (FP16/BF16/TF32)**, **DirectML (`DmlExecutionProvider` for NVIDIA/AMD/Intel GPUs & NPUs)**, **Intel OpenVINO (`OpenVINOExecutionProvider` for AI Boost NPU & iGPU)**, **Qualcomm Hexagon (`QNNExecutionProvider`)**, and **macOS Apple Silicon Metal GPU (`mps`) + Apple Neural Engine NPU (`CoreMLExecutionProvider`, `MLComputeUnits=ALL`)**, with automatic zero-crash CPU fallback.
  - Added `precision_mode` (`fast_fp16` default vs `strict_fp32` bit-exact scientific mode) in `config.yaml`, `EnvModelsTab` (`tab_env.py`), and `LiveEvalStageWidget` (`eval_stage.py`).
- **Two-Tier GPU VRAM + Host RAM Hot Standby Pool & macOS Unified Memory (`vc_eval/runtime_cache.py`)**:
  - Eliminated cold disk model reloads on 6–8 GB GPUs by offloading evicted models via `move_to_device("cpu")` into a Host RAM Hot Standby Pool (`~0.15s` PCIe restore instead of `10–35s` disk reload!).
  - Added dedicated **Apple Silicon Unified Memory** caching tiers (`16GB+` -> 6 resident MPS models / 4500 MB) so macOS Macs no longer reload weights every run.
- **macOS Apple Silicon MPS + ANE NPU Full Unlock (`vc_eval/engine.py`, `vc_eval/engines/*.py`)**:
  - Sets `PYTORCH_ENABLE_MPS_FALLBACK=1` automatically on macOS, unlocks MPS GPU acceleration across **8 PyTorch engines** (`UTMOSv2`, `SingMOS-Pro`, `Meta Audiobox`, `Authenticity`, `WavLM-SV`, `DistillMOS`, `DNSMOS Pro`, `SpeechBERT`) + **2 CoreML ANE NPU ONNX engines** (`SCOREQ`, `DNSMOS`), enables MPS + ANE/CPU true parallel scheduling in `engine.py`, and guards every MPS stage with automatic CPU retry fallback.
- **Heavyweight Single-Engine Bottleneck Eliminations (Measured `~100s → ~12–15s` on RTX 3060 Ti)**:
  - **`UTMOSv2` (`metrics_utmos.py`)**: Eliminated duplicate `num_frames` identical STFTs, disk temp-WAV roundtrips, and single-threaded CPU preprocessing via parallel in-memory `InMemoryData` extraction (`35–42s → 2.7s`, `~13×` faster!).
  - **`DNSMOS` & `SCOREQ` (`metrics_dnsmos.py`, `metrics_scoreq.py`)**: Dynamic window batching + DirectML/CoreML/OpenVINO/QNN ONNX routing (`DNSMOS 7.7×` faster, `SCOREQ 4.9×` faster, `<0.00001` diff).
  - **`Meta Audiobox`, `emotion2vec+`, `FunASR`, `WavLM-SV`, `Authenticity`, `DistillMOS`, `DNSMOS Pro` (`metrics_*.py`)**: Batched sample/window inference (removing 60+ per-segment temp WAV files in `emotion2vec+`), Tensor Core BF16/FP16 autocast, and clean Host-RAM standby offloading.
- **Dependencies, Installers & Regression Gate (`requirements.txt`, `setup.ps1`, `setup_mac.sh`, `tests/test_core.py`)**:
  - Switched Windows `requirements.txt` marker to `onnxruntime-directml` (keeping `onnxruntime` with CoreML ANE on macOS) and added `test_v0400_gpu_npu_macos_mps_accelerator_ram_standby_and_ui`.

---

## [v0.39.0] - 2026-12-09

### Multi-Sample Comparison Ergonomics: Draggable Vertical Split, 1-Click Full Rank, HD Battle Card PNG & Anti-Clutter Radar
- **Draggable Vertical Splitter & Smart Auto-Density (`vc_eval/gui/tab_compare.py`, `vc_eval/gui/styles.py`)**:
  - Replaced the rigid `2:4` vertical split in `CompareTab` (`Overview & Radar`) with a sleek draggable `QSplitter(Qt.Vertical)` (`ov_splitter`) featuring a Material 3 pill handle.
  - Automatically compacts row height (`34px → 28px`) when comparing `≥ 6` rows and expands the top leaderboard up to `56%` of available height so 6–8 samples stay legible right away without clipping the bottom radar/insights panel.
- **1-Click Full-Rank Expand Mode (`vc_eval/gui/tab_compare.py`)**:
  - Added `▼ Full Rank / ▲ Restore Split` (`btn_expand_rank`) right below `tbl_rank` to hide the bottom radar/insights drawer on demand so the ranking table fills 100% of the overview canvas (15+ samples visible at once for side-by-side review & screenshots).
- **1-Click HD Full-Length Battle Card Generator (`vc_eval/gui/battle_card.py`, `tab_compare.py`)**:
  - Added `📷 Copy Card PNG` (`btn_copy_card`) rendering a crisp, full-length high-DPI `QPixmap` with Aurora top accent bar, active scoring weight pill, ALL `N` evaluated rows unclipped (zero scrollbars), high-DPI radar chart, and top R&D tuning takeaways — copies directly to system clipboard AND saves `results/comparison_card_<ts>.png`.
- **Anti-Clutter Multi-Sample Radar (`vc_eval/gui/widgets.py`)**:
  - Expanded `GOOGLE_PALETTE` to 8 distinct colors and upgraded `RadarChartWidget.plot_results()` to cap clutter cleanly when comparing `> 4` VC samples (Source + Top 4 + dynamic bold overlay of any clicked `#5+` row), with compact 2-column truncated legends and clean localized top-N caption.
- **4-Language Parity & Automated Regression Coverage (`vc_eval/i18n.py`, `tests/test_core.py`)**:
  - Added 8 new keys across `en / zh / ja / ko` and `test_v0390_multi_sample_splitter_expand_battle_card_and_radar` validating 8-sample compact density, 1-click Full Rank expansion, dynamic `#5+` radar overlay, and full-length HD Battle Card clipboard export.

---

## [v0.38.0] - 2026-12-09

### Full-App Sub-View, MUSHRA & Dialog UI Integrity Audit + Deep Automated Gate
- **Fixed MUSHRA 0–100 Multi-Stimulus Slider Overlap (`vc_eval/gui/tab_blind.py`)**:
  - Removed tight `aud_stack` height cap in `mushra` mode, fixed `mushra_scroll` height (`196px`), pinned each stimulus row (`34px`, play button `104×28`, score badge `38×28`), and cleanly detached old widgets on re-render so sliders and the `Save & Next` footer never collide or squish buttons.
- **Fixed CompareTab `Engine Breakdown` Matrix Squeeze & `None dBFS` Guard (`vc_eval/gui/tab_compare.py`)**:
  - Wrapped `Engine Breakdown` (`tab_det`) in a smooth `QScrollArea`, compacted the Top-2 A/B diff table (`170px`), and set `tbl_eng.setMinimumHeight(280)` so the 18-engine matrix is spacious and scrollable at `1280×720`.
  - Guarded missing DSP duration/RMS/noise fields in `Diagnostics` so `None dBFS` never appears in rendered HTML.
- **Global Polish & Consistency (`vc_eval/gui/styles.py`, `tab_batch.py`, `gui_app.py`, `i18n.py`)**:
  - Extended `ModernComboBoxFilter` to also prevent unfocused `QSlider`s from hijacking parent `QScrollArea` wheel scrolling.
  - Added CJK-safe Matplotlib font configuration to `BatchTab` Pareto charts, aligned Grade & Veto tables to 100% width inside `ScoringRulesAndWeightsDialog`, and updated all remaining `"15 engines"` UI copy to `"18 engines"` across `en / zh / ja / ko`.
- **Deep Full-App Automated UI Integrity Gate (`tests/test_core.py`)**:
  - Added `test_v0380_deep_subtabs_mushra_wizard_dialogs_ui_integrity` inspecting every Compare sub-tab (populated), Blind MUSHRA with 6 sliders, all 4 Wizard steps, EnginePickerDialog, and all 3 Rules Dialog tabs across `zh / en / ja / ko` for zero collapsed/bloated labels, zero squished buttons (`h < 18`), zero crushed tables (`h < 85`), and zero MUSHRA slider/footer overlap.

---

## [v0.37.0] - 2026-12-09

### Full-App Vertical Layout & Scroll Fix + Permanent 6-Tab Anti-Collapse Regression Gate
- **Fixed Models Cache (`EnvModelsTab`) Giant Header & Unscrollable Table Bug (`vc_eval/gui/tab_env.py`)**:
  - Root cause: `lbl_repo` used `QSizePolicy.Ignored` + `setWordWrap(True)` with `stretch=0` beside `addStretch(1)` inside an `QHBoxLayout`, collapsing `lbl_repo` to `0px` wide × `255px` tall and crushing the 18-model table down to `58px` (half a row, unscrollable).
  - Fixed `top_hdr` with single-line right-aligned `stretch=1`, locked `hw_card` to `QSizePolicy.Maximum` height, gave the 18-model table `minHeight=280` (`~290px+` visible at `1280×720`), and wrapped the page in a smooth `QScrollArea`.
- **Fixed Vertical Squeeze & Scroll Safety Across `BatchTab`, `BlindCalibrationTab`, `CompareTab` (`tab_batch.py`, `tab_blind.py`, `tab_compare.py`)**:
  - Wrapped `BatchTab` (`minH` previously `695px > 622px` viewport) and `BlindCalibrationTab` in `QScrollArea(widgetResizable=True)`, dynamically sized `BlindCalibrationTab.aud_stack` (`96px` in A/B vs `245px` in MUSHRA — eliminating `120px` of dead whitespace and growing `tbl_trials` from `78px → 300px`), and lifted `CompareTab.tbl_rank` to `minHeight=124`.
- **Global Anti-Wheel-Hijack Guard (`vc_eval/gui/styles.py`)**:
  - Updated `ModernComboBoxFilter` so mouse wheel events over a closed `QComboBox` are ignored and pass smoothly to parent `QScrollArea` without accidentally mutating dropdown selections.
- **Permanent 6-Tab × 4-Language Layout & Scroll Gate (`tests/test_core.py`)**:
  - Added `test_v0370_all_tabs_vertical_scroll_and_no_crushed_widgets` enforcing zero `Ignored+wordWrap` collapse bombs, minimum visible table heights, `minH <= 600` / `QScrollArea` safety at both `1280×720` and `1080×660`, and closed-combo wheel pass-through across all 6 tabs and all 4 UI languages.

---

## [v0.36.0] - 2026-12-09

### Per-Sample Cross-Version Trend Selector, 4-Language Chart Localization & Interactive Hover Callout
- **True Per-Sample Historical Tracking (`vc_eval/history.py`)**:
  - Added `list_history_sample_names()` and upgraded `build_history_trend_series(..., sample_name=...)` to extract any specific voice/product sample across all archived runs (even when it did not rank #1 in a given run), recording exact rank, grade, active engine count, compact weights (`30/30/20/20`), `MM-DD HH:MM` timestamps, and `config_changed` provenance markers.
- **Upgraded History Multi-Version Trend UI (`vc_eval/gui/tab_history.py`, `vc_eval/i18n.py`)**:
  - Added 1-click **Sample Selector Dropdown** (`cmb_trend_sample`) with occurrence counts alongside keyword filtering, plus an automatic mixed-sample warning pill whenever multiple distinct voices are plotted together.
  - Localized chart titles, axis labels, legends, and tooltips across all 4 UI languages (`en`/`zh`/`ja`/`ko`) with CJK-safe Matplotlib font families and clear `MM-DD HH:MM` X-axis ticks.
  - Added interactive hover crosshair + auto-positioned detail callout card (showing full timestamp, sample name, total/grade/rank, 4-dimension scores, engine count, weights, and config-change alerts) plus click-to-select sync with the left History table.

---

## [v0.35.0] - 2026-12-09

### AI Aurora Acoustic-Wave Startup Splash & Anti-Anxiety Live Evaluation Console
- **Cold-Start AI Aurora Splash (`vc_eval/gui/splash.py`, `gui_app.py`)**:
  - Replaced the static 3-dot startup popup with a lightweight (`~0.15s`, stdlib `tkinter` zero-bloat) `480×248` Light-Aurora acoustic wave splash card featuring 3 layered flowing sine waves, 28 animated spectrum bars, a smooth gradient shimmer progress bar, and a 4-stage milestone strip (`Cache → PyTorch → Workspace → Ready`) localized across `zh / en / ja / ko`.
  - Connected `gui_app.py` to push real initialization milestones (`12% → 30% → 64% → 82% → 100%`) via atomic JSON state IPC so progress reflects real PyTorch/CUDA and UI readiness with zero frozen states.
- **Homepage Fluid Progress Bar & Real-Time Evaluation Stage (`vc_eval/gui/eval_stage.py`, `vc_eval/gui/tab_compare.py`, `vc_eval/engine.py`, `vc_eval/gui/workers.py`)**:
  - Upgraded CompareTab's sticky footer bar into `FluidWaveProgressBar` (`QPainter` 30fps Aurora blue-indigo-cyan shimmer gradient + live 3-bar equalizer pulse + mint-cyan cache-hit spark + zero background CPU when idle).
  - Added `LiveEvalStageWidget` on CompareTab's right canvas (`right_stack`): automatically presented when an evaluation starts and returns to the leaderboard on completion, with a 1-click **View Previous Results / Return to Live Progress** toggle (`btn_peek_results` / `btn_back_to_stage`).
  - Displays a 30fps `AuroraWaveCanvas`, real-time elapsed timer + smart ETA, human-friendly **"What AI is listening for right now"** guidance mapped to all 18 engines, a gentle 10-second warmup reassurance tip, and a live 3-column **Engine Pipeline Wall** driven by structured `event_cb` / `EvalWorker.stage_event` telemetry (`queued → running [parallel] → ✓ done / ⚡ cached`).

---

## [v0.34.0] - 2026-12-09

### Global Top-Right Scoring Weights & Rules Pill + Transparent 3-Tab Dashboard
- **Live Global Weight & Rules Pill (`gui_app.py`, `vc_eval/gui/styles.py`, `vc_eval/gui/tab_compare.py`)**:
  - Upgraded the persistent TopBar right-side entry into a live, color-coded clickable status pill (`⚖ <Profile> <N>/<A>/<I>/<S>`, e.g. `⚖ 均衡 30/30/20/20`) visible across all 6 workspaces (`Compare`, `Batch`, `Blind`, `History`, `Models`, `Wizard`).
  - Automatic semantic styling by active state: Blue (`WeightPillDefault`) for built-in presets, Green (`WeightPillCalibrated`) for Human Blind-Test / Saved calibrated weights, Amber (`WeightPillCustom`) for manual slider overrides, and Rose (`WeightPillSinging`) for Singing VC mode.
  - Real-time 2-way synchronization whenever weights, presets, content type, or active engine toggles change (`weights_changed` & `engines_changed` signals), with hover tooltips showing exact 4-dimension percentages and active engine count (`N/18`).
- **3-Tab Transparent Scoring Rules & Weights Dashboard (`ScoringRulesAndWeightsDialog`, `vc_eval/scoring.py`)**:
  - **Tab 1 — Active Weights & Real Per-Engine Contribution**: displays live 4-dimension percentage bars, 1-click 8-preset switcher (including global regional presets), and a dynamically computed **Effective Weight Share Table** (`compute_effective_weight_breakdown()`) showing exact in-group share and real total-score share (`%`) after re-normalizing disabled engines and accounting for the G3 60% ASR + 40% Acoustic Clarity blend.
  - **Tab 2 — Grade Bands & Perceptual Veto Rules**: exposes all 9 active anti-inflation perceptual veto rules (`PERCEPTUAL_VETO_RULES`: metallic harshness, vocoder buzz, F0 octave glitch, formant mismatch, streaming clicks, bandwidth/liveness loss, mid-band HNR, wet smear, tail decay) with exact trigger thresholds, target dimensions, and maximum deductions.
  - **Tab 3 — 18 Engines & Self-Evolution Status**: surfaces live persistent Human Alignment Bank status (accumulated votes, evolution runs, latest PASS/HOLD gate & SRCC) plus the full 18-engine encyclopedia with live `ON` / `OFF` status badges.
  - Footer 1-click deep links straight to **Weight Tuning Sliders** and **Human Blind Test / MUSHRA Calibration**, with full 4-language (`en`/`zh`/`ja`/`ko`) parity and `1280×720` TopBar fit.

---

## [v0.33.0] - 2026-12-09

### 4-Level Speed Architecture, 18-Engine UI Redesign, ITU MUSHRA & Default Perceptual Promotion
- **Promoted High-Alignment Engines to Defaults**:
  - `Microsoft DistillMOS` (`SRCC +0.983`, `0.2s`) and `DNSMOS Pro` (`SRCC +0.900`, `0.2s`) promoted into default `all` / `standard` preset (14 active speech engines) and `fast` screening preset.
  - Calibrated `Fast 5 (~4s)` screening preset (`distillmos`, `nisqa`, `audiobox`, `dnsmos_pro`, `speaker`) skipping heavyweight ASR/UTMOSv2 during rapid R&D tuning.
- **4-Level Performance Architecture (`vc_eval/runtime_cache.py`, `vc_eval/engine.py`, `vc_eval/metrics_utmos.py`)**:
  - **Lazy Tab Loading**: `gui_app.py` defers importing/constructing tabs 1–5 and async model cache scanning, cutting `MainWindow` initialization to `< 0.5s`.
  - **VRAM-Aware Resident LRU Cache (`ModelResidentCache`)**: keeps hot PyTorch/ONNX/FunASR models resident within automatic GPU/CPU memory bounds (`>=10GB` / `6–10GB` / `<6GB`), with automatic OOM eviction + retry.
  - **Persistent Content-Hash Eval Cache (`EvalResultHashCache`)**: stores SHA-256 keyed sample results in `results/.eval_cache/eval_cache_v1.json` (plus `--no-cache` CLI flag) so unchanged source/competitor clips skip redundant inference (`0.0s`).
  - **CPU/GPU Parallel Overlap & Batched UTMOSv2**: pure-CPU ONNX engines run on background worker threads concurrently with CUDA engines, and `UTMOSv2Metric.evaluate_batch()` merges all sample windows into one batched forward pass.
- **Deep 18-Engine UI Redesign & 1280×720 4-Language Zero Overflow**:
  - Streamlined Compare sidebar with compact `2×2` preset grid and categorized `EnginePickerDialog` across 5 functional cards.
  - Redesigned **Engine Breakdown** into a default **Transposed Vertical Comparison Matrix** (grouped rows, best/worst green/red highlights, `Spread Δ`, category + diff-only `Δ≥0.15` filter pills, 1-click Horizontal toggle) and wrapped Weight Tuning in a `QScrollArea`.
  - Fixed English/CJK `minimumSizeHint` overflow across all 6 tabs so all 4 UI languages (`zh`, `en`, `ja`, `ko`) fit comfortably within `1280×720`, and added filter pills (`All`, `Core`, `Flagship & Singing`, `Missing`) in `EnvModelsTab`.
- **ITU-R BS.1534 MUSHRA & Competitor Pack Self-Evolution (`vc_eval/mushra.py`, `vc_eval/blind_web.py`, `vc_eval/gui/tab_blind.py`, `calibrate.py`)**:
  - Full MUSHRA `0–100` multi-stimulus audition mode in Desktop GUI and self-contained HTML5 web packs (`export_mushra_web_pack`, `analyze_mushra_web_results`) with 3.5 kHz hidden low-pass anchor, ITU post-screening, and 1-click Competitor Pack folder/JSON/CSV import into persistent self-evolution (`--mushra`, `--import-pack`).

---

## [v0.32.0] - 2026-12-08

### Human-Aligned Self-Evolution Loop, 18 Perceptual Engines & Full Global VC R&D Suite
- **3 New International Perceptual Benchmarks (Expanding Registry to 18 Engines)**:
  - **Engine #16 `Microsoft DistillMOS`**: XLS-R distilled multilingual perceptual MOS (`distillmos_mos`, `distillmos_p20`, `distillmos_min`), stronger alignment on non-English speech.
  - **Engine #17 `DNSMOS Pro`**: Interspeech Gaussian MOS + uncertainty variance (`dnsmos_pro_mos`, `dnsmos_pro_var`), sensitive to neural denoiser & vocoder instability.
  - **Engine #18 `SpeechBERTScore`**: CMU VERSA WavLM layer-8 SSL articulation F1 (`speech_bert_f1`) reusing locally cached WavLM weights (zero extra download).
  - Tiered presets (`standard` Golden Balanced default vs 1-click `flagship` Full Alignment + optional `openai/whisper-large-v3-turbo` tier with 1-click download in Model Cache).
- **Robotic/Metallic Veto, Cross-Gender Formants & Streaming Clicks (`vc_eval/voice_diagnostics.py`, `scoring.py`, `diagnostics_ai.py`)**:
  - Added metallic ringing & vocoder buzz detection (`metallic_harshness_index`, `vocoder_buzz_index`), F0 octave-jump glitch detection, LPC F1/F2/F3 cross-gender formant-to-F0 coherence & male chest-leak detection, and 2ms streaming chunk-click / VAD edge-clipping diagnostics with transparent perceptual veto scoring guards and 4-language localized alerts.
- **Self-Evolving Human-Perception Aligner (`vc_eval/human_aligner.py`, `calibrate.py`, `tab_blind.py`, `blind_web.py`)**:
  - Added Bradley-Terry / Elo solver with 95% bootstrap CIs, Spearman SRCC / Kendall KTAU / Pearson LCC correlation reporting, Leave-One-Out / 5-Fold Cross-Validation Promotion Gate, persistent `vote_bank.json` & `evolution_log.json`, Active Disagreement Pair Picker (`Smart Pick`), and per-language regional blind calibration CSVs.
- **Global Markets, Stress Corpus, VoIP Sim, Badcases, Pareto, CI Gate & Interactive HTML Battle Report**:
  - Expanded speech profiles to **14 global languages** (`+ fr, de, id, vi, th, ar`) and `GAMING_SCRIPTS` across all 13 concrete languages, plus **S5 (Whisper/ASMR)**, **S6 (Game BGM Bleed)**, and **S7 (Laugh/Cough Burst)** stress conditions (`mode="extended"`).
  - Added real-time PyAV `libopus` **VoIP Link Simulator** (`discord_32k`, `discord_64k`, `game_voip_24k`, `tiktok_live_48k`).
  - Added **Badcase Auto-Miner** (`vc_eval/badcase_miner.py`), **Batch Multi-Dim Breakdown & Quality-Latency-CPU Pareto** (`vc_eval/batch_analytics.py`), **History Multi-Version Trend & CLI CI Regression Gate** (`eval_vc.py --baseline`, exit code 2), **Regional Aesthetic Weight Presets**, and offline **Single-File Interactive HTML Battle Report** (`vc_eval/html_report.py`).

---

## [v0.31.0] - 2026-12-08

### Beginner-Friendly Test Wizard Overhaul, Synchronized Multi-Mic Capture & 1-Click Compare Handoff
- **Synchronized Multi-Mic & Multi-Loopback Capture Engine (`vc_eval/capture.py`)**:
  - Added `LiveMultiMicSession` (barrier-synchronized live recording of physical Source Mic + multiple voice changer virtual mics in a single spoken take with automatic silent/low-level track alerts).
  - Added `run_multi_loopback_clip()` (simultaneous multi-virtual-cable loopback capture in one playback pass) and `probe_loopback_signal()` (3-second test-tone signal verifier).
- **Beginner-First Guided Wizard UI & Direct Compare Handoff (`vc_eval/gui/tab_wizard.py`, `widgets.py`, `tab_compare.py`, `gui_app.py`, `i18n.py`)**:
  - Streamlined Step 1 with a top quick-skip button straight to Live Multi-Mic, direct audio file import, and a collapsed Advanced section for FLEURS downloads and 4-condition noise corpus synthesis.
  - Upgraded Step 2 with a zero-cable **Mode A (Live Synced Multi-Mic)** default alongside **Mode B (Virtual Cable Loopback + live driver badge + 3s Signal Check + optional 2nd changer)**, plus a shared 6-column captured list with per-row audition buttons.
  - Upgraded Step 3 with a **Same-Phrase Quick Audition** bar and a prominent **1-Click Send to [Compare]** handoff (`load_from_wizard` + `add_named_items`), preserving `[Batch Bench]` for multi-clip benchmarks and labeling Step 4 clearly as optional.

---

## [v0.30.0] - 2026-12-08

### Cross-Platform OS Locale Auto-Detection, Speech Language Sync & Local User Preferences
- **Ordered BCP 47 OS Locale Matching with English Fallback (`vc_eval/i18n.py`)**:
  - Added cross-platform `get_system_preferred_languages()` reading `QLocale.system().uiLanguages()` first (and falling back cleanly to Win32 `GetUserDefaultUILanguage()`, macOS `AppleLanguages`, POSIX `LANGUAGE`/`LC_ALL`/`LC_MESSAGES`/`LANG`, and `locale.getlocale()`).
  - Normalized tags to RFC 4647 / Unicode CLDR base subtags (so `zh-Hans-CN`, `zh-TW`, `zh_HK.UTF-8` map to `zh`, `en-GB`/`en-US` map to `en`, `pt-BR` maps to `pt`, etc.), matching the first supported language in OS preference order and defaulting to `"en"` when unmatched.
- **Automatic Speech Language & ASR Routing Alignment (`config.yaml`, `engine.py`, `tab_compare.py`, `tab_env.py`, `tab_wizard.py`)**:
  - Set factory `runtime.language: auto` alongside `runtime.ui_language: auto`, routing first-time users directly to their OS speech language profile (`zh` → Paraformer, non-Chinese → OpenAI Whisper) while keeping manual overrides intact.
- **Topbar "Auto (OS)" Option & Untracked Local Preference Persistence (`vc_eval/gui/session.py`, `gui_app.py`)**:
  - Added localized **Auto (OS) / 跟随系统** as the first entry in `cmb_ui_lang` (with active-language/mode tooltip) and moved manual UI language persistence to untracked `results/.user_prefs.json` so tracked `config.yaml` and its documentation comments stay untouched.

---

## [v0.29.0] - 2026-12-08

### Timeline Focus Locking, Normal-Node Callouts & 3-Row Triage Layout
- **Strict Active-Voice Focus Locking (`vc_eval/gui/debug_charts.py`)**:
  - Prioritized explicitly selected `_playhead_name` in `_active_focus_name()`, `_on_mouse_move()`, `_find_nearest_axis_anomaly()`, and `_on_click()` so hovering or clicking along curves never steals focus or leaks background sample tooltips/anomalies once a voice is selected.
  - Hidden background dimmed red-× scatter markers when focusing a single sample to eliminate visual clutter.
- **In-Chart Hover Callout for All Nodes & Step-by-Step Dip Triage (`vc_eval/gui/debug_charts.py`, `styles.py`, `i18n.py`, `guides.py`)**:
  - Extended floating chart callouts to inspect normal trajectory nodes (UTMOS window score & delta vs mean, MidHNR & wet smear %, CAM++ timbre similarity) alongside anomalous red-× dips.
  - Replaced duplicate sample dropdown + pill rows with a streamlined 3-row header (`Sample Pills + Solo Active + Show All + A/B Flip + Guide` · `Prev / 2/6 Progress Badge / Next + Dip Chips` · `Live Readout + Cond. A/B Only + Sync Onset + A/B Loop`), removed the 190ms pill click timer, highlighted `MiniBtn:checked`, highlighted active anomaly chips while auto-displaying their in-chart callout on Prev/Next step, and increased bottom margin (`0.115`) so the 4th track X-axis label never clips.

---

## [v0.28.0] - 2026-12-08

### Full 4-Language Localization (`en` / `zh` / `ja` / `ko`) & Anti-Clipping Responsive Layout Overhaul
- **Zero-Leak 4-Language Parity (`vc_eval/i18n.py`, `vc_eval/gui/guides.py`, all 6 GUI tabs & `scoring.py`)**:
  - Backfilled all 129 missing Japanese & Korean translation keys and localized every previously hardcoded Chinese string across **Batch Benchmark**, **Double-Blind Calibration**, **Evaluation History**, **Test Wizard (Steps 1–4)**, **Model Cache**, **Compare / Diagnostics / A-B Matrix**, and **Metrics Guide Dialog** (`565` matching keys across `en`/`zh`/`ja`/`ko`).
  - Added localized engine descriptions/headers for all 15 engines + 16 score columns (`tr_engine_meta`, `tr_score_col`), localized 6-workspace hover guides (`_JA_GUIDES`, `_KO_GUIDES`), and localized canonical acoustic/AI diagnostic alerts at display time (`localize_diagnostics()`).
- **Zero-Clipping Responsive Cross-Language Layout (`widgets.py`, `tab_compare.py`, `tab_batch.py`, `tab_blind.py`, `tab_history.py`, `tab_env.py`, `tab_wizard.py`)**:
  - Split crowded sidebar controls (`MultiAudioDropList` 2-row header, compact drop card buttons), expanded `tbl_rank` / `tbl_dirs` / `tbl_history` / `tbl_prompts` fixed column widths so English, Japanese, Korean, and Chinese headers fit cleanly without truncation.
  - Replaced cramped single-row Weight Tuning preset buttons with a balanced 2×2 grid, stacked the Insights header cleanly, enabled word-wrapping on long banners, and dynamically prioritized language-appropriate Matplotlib font stacks (`Malgun Gothic` for Korean, `Yu Gothic`/`Meiryo` for Japanese).

---

## [v0.27.0] - 2026-12-08

### Modern Material 3 `QComboBox` Styling Across Windows & macOS
- **Vector SVG Chevrons & Clean Combo Surfaces (`assets/chevron_*.svg`, `vc_eval/gui/styles.py`)**:
  - Replaced Qt's default bevelled `::drop-down` square and vertical divider line with custom 12×12 vector SVG chevrons (`chevron_down.svg`, `chevron_down_blue.svg`, `chevron_up_blue.svg`, `chevron_down_disabled.svg`) resolved cleanly across Windows, macOS Retina, and frozen bundles.
  - Added dedicated pill variants (`#TopLangCombo` in TopBar and `#PlayerDeviceCombo` in the bottom Player Bar) alongside smooth hover, focus/open upward-chevron transitions, and disabled styling.
- **Rounded Floating Popup Menus & Auto-Expanded Item Widths (`vc_eval/gui/styles.py`, `gui_app.py`, `vc_eval/gui/widgets.py`, `vc_eval/gui/tab_compare.py`)**:
  - Added `polish_combobox()`, `ModernComboBoxFilter`, and `apply_app_theme()` so every `QComboBox` automatically uses a `QStyledItemDelegate` (honoring rounded 6px item pills, 28px item row height, subtle hover highlights, and `#E8F0FE` active selection pills), opaque `#FFFFFF` viewport inside a `WA_TranslucentBackground` frameless popup with zero dark corner artifacts, and dynamic minimum popup width expansion to prevent truncating long audio endpoint or language names.

---

## [v0.26.0] - 2026-12-08

### Singing Evaluation Domain (`SingMOS-Pro` + Wide-Range Pitch/Crack) & In-Chart Red-× Anomaly Hover Callouts
- **2 Dedicated Singing Voice Engines (Expanding Registry to 15 Engines) & Singing Weights (`vc_eval/metrics_singmos.py`, `vc_eval/engines/p14_singmos.py`, `vc_eval/metrics_sing_pitch.py`, `vc_eval/engines/p15_sing_pitch.py`)**:
  - **Engine #14 `SingMOS-Pro`**: Official ICASSP / VoiceMOS Singing MOS predictor (`South-Twilight/SingMOS`, `wav2vec2_large_ll60k` + domain embedding) reconstructed in pure PyTorch + `torchaudio` with zero `s3prl`/`fairseq` dependency and strict state-dict key loading; cached cleanly in `models_cache/singmos/singmos_pro.pth`.
  - **Engine #15 `Singing Pitch & Acoustics`**: Built-in deterministic `65–1100 Hz` wide-range F0 analyzer supporting automatic `±12/24 st` cross-octave key alignment, semitone RMSE, `±50 cents` Raw Pitch Accuracy (RPA), and sudden vocal crack / octave-jump detection (`sing_break_pct`).
  - Added **Speech vs Singing** selector (`cmp.content_speech` / `cmp.content_singing`) and **`🎤 Singing / Cover (35/25/10/30)`** weight preset (`vc_eval/gui/session.py`, `vc_eval/gui/tab_compare.py`, `vc_eval/scoring.py`) with singing sub-weight routing and off-key / crack penalty guards.
- **In-Chart Floating Red-× Hover Callouts (`vc_eval/gui/debug_charts.py`)**:
  - Hovering over any red `×` marker directly on the curve tracks (or over top anomaly chips) now highlights the marker with a red halo and pops an edge-clamped dark callout card showing the exact timestamp, root cause, metric values, and click-to-rewind-0.4s shortcut.

---

## [v0.25.0] - 2026-12-08

### Cross-Platform PortAudio Playback Architecture, Weight Presets & Guided Blind Calibration Bridge
- **Dual-Engine Cross-Platform Audio Playback (`vc_eval/audio_player.py`, `vc_eval/audio_io.py`, `vc_eval/gui/widgets.py`, `gui_app.py`)**:
  - Added pure-Python `PortAudioPlayer` using `sounddevice` directly over **macOS Core Audio** and **Windows WASAPI / DirectSound / MME** (automatically filtering out unstable WDM-KS endpoints), with stereo float32 track LRU caching, bidirectional `-22 dBFS` equal-loudness gain (`[0.20, 3.0]`) + soft-knee limiter, sample-accurate A-B loops, and 5ms anti-pop fade ramps.
  - Upgraded `AudioPlayerBar` with hot-plug `QMediaDevices.audioOutputsChanged` monitoring, an output device picker dropdown (`🔊 System Default` + live endpoints + `↻ Refresh Audio Devices`), and automatic fallback to hardened `QMediaPlayer` + `QAudioOutput` (now enforcing stereo `PCM_16` WAV conversion for float32/high-SR/compressed files, deferred seek on `LoadedMedia`, and visible `errorOccurred` reporting; sets `QT_MEDIA_BACKEND=darwin` early on macOS).
- **Weight Tuning UX & Guided Double-Blind Calibration Bridge (`vc_eval/gui/tab_compare.py`, `vc_eval/gui/tab_blind.py`)**:
  - Added scenario weight presets (**Balanced 30/30/20/20**, **Entertainment/Streaming 40/20/15/25**, **Gaming Clarity 25/30/25/20**), an explicit weight-source status badge, wide word-wrapped slider descriptions (fixing label truncation), and an inline Double-Blind Calibration bridge card that shows loaded pair counts and opens & auto-imports Compare samples in 1 click.
  - Enhanced Blind Calibration auditioning with active play/pause toggle highlighting, clickable trial rows, and keyboard shortcuts (`A`/`1`, `B`/`2`, `Space`, `Left`/`Right`).
- **Session State Isolation & Unified Lifecycle Cleanup (`vc_eval/gui/session.py`, `vc_eval/gui/tab_wizard.py`, `gui_app.py`)**:
  - Added `AppSessionState` and `save_ui_language_only()` so language rebuilds never overwrite `config.yaml` with temporary blind-calibrated weights while preserving session weights, device choice, and blind state.
  - Stopped active audio playback automatically when starting mic/loopback capture, cleared Tab-1 A-B loop bounds when switching tabs, and unified worker + stream teardown in `_stop_all_background_activity()`.

---

## [v0.24.0] - 2026-12-08

### Interactive Hover Tutorial Popovers & Blind Calibration Before/After Preview
- **Reusable `? Guide & Impact` Hover Cards (`vc_eval/gui/guides.py`, `vc_eval/gui/widgets.py`, `vc_eval/gui/styles.py`, `vc_eval/i18n.py`)**:
  - Added `HoverGuideButton` + `HoverGuidePopover` (screen-clamped floating rich-text card that stays open while cursor moves inside, plus click-to-pin dialog) across all 6 key workspaces: **Blind Calibration**, **Timeline Curves**, **Weight Tuning**, **Batch Benchmark**, **History**, and **Model Cache**.
  - Each guide explains workflow steps alongside a concrete **Before vs After** impact comparison table (clarifying e.g. that Blind Calibration only adjusts group weight ratios and never alters raw engine scores or default `config.yaml`).
- **Blind Calibration Real-Time Score & Rank Change Preview (`vc_eval/gui/tab_blind.py`)**:
  - Added `build_blind_before_after_rows()` and Section 4 preview table inside `_finish_calibration()`, showing exact pre- vs post-calibration composite totals, rank shifts (`↑`/`↓`), and score deltas before applying calibrated weights.

---

## [v0.23.0] - 2026-12-08

### 1:1 Coaxial Waveform Scrub Bar & Speech-Onset Alignment
- **4th Coaxial Waveform Progress Track (`vc_eval/gui/debug_charts.py`, `vc_eval/audio_io.py`, `vc_eval/i18n.py`)**:
  - Added `extract_waveform_envelope()` and a 4th matplotlib track sharing exact `sharex` X-axis alignment with UTMOSv2, 0.5s Clarity, and CAM++ Timbre curves, rendering a 1:1 vertical blue playhead, shaded clip boundaries (`Clip End`), clickable seek, and direct drag scrubbing.
- **Automatic Speech-Onset Alignment (`Sync Onset`) for Precision A/B Comparison**:
  - Added `compute_speech_onset_offsets()` using 10ms normalized RMS energy cross-correlation (`[-4.5s, +4.5s]`, with `head_lead_sec` fallback) so tracks with mismatched pre-roll silence line up visually and acoustically — pressing `Tab` for A/B flip automatically seeks to the exact corresponding word timestamp across samples.
  - Hid the duplicate sidebar-collapse button inside `TimelineChartWidget` now handled cleanly by the global top-bar control.

---

## [v0.22.0] - 2026-12-08

### Overview UX Redesign (Plan A) & Accent/Micro-Noise Scoring Calibration
- **Full-Width Overview Table, Two-Way Sidebar Sync & Global Sidebar Toggle (`vc_eval/gui/tab_compare.py`, `vc_eval/gui/widgets.py`, `vc_eval/i18n.py`)**:
  - Replaced the cramped top ranking-vs-radar split with a full-width 9-column ranking table at the top (giving sample filenames full breathing room without ellipsis truncation) paired below with a side-by-side Radar Chart and R&D Tuning Insights panel.
  - Removed the redundant per-row "Play" button column from the results table in favor of double-click row audition (`Double-Click -> Play`) plus left-sidebar `[Listen]` controls.
  - Added color-coded `#1/#2/...` rank pill icons on sidebar rows with one-click **`By Rank`** sorting, live two-way selection sync across Sidebar ↔ Rank Table ↔ Tuning Insights, non-clipped adaptive single-column radar legends, and a global top-bar **`Hide/Show Sidebar`** toggle available across all workspace sub-tabs.
- **Chinese Tone/Accent Drift, High-CER Cap, Local Breakdown & HF Glitch Calibration (`vc_eval/audio_io.py`, `vc_eval/scoring.py`, `vc_eval/engines/`, `config.yaml`)**:
  - Reweighted `SpeakerCAMPPPlugin` prosody scoring from `0.50 F0 + 0.50 Energy` to **`0.80 F0 + 0.20 Energy`**, added G1 pitch/accent drift penalties (`prosody_f0_corr < 0.42`), and raised prosody diagnostic alerts for non-native intonation drift.
  - Tightened `cer_penalty_scale` (`2.5 -> 4.0`) and prevented bright acoustic clarity from pulling G3 above `asr + 0.25` when `CER/WER >= 5%`.
  - Added local worst-window penalties (`utmosv2_min < 1.60` / `< 1.50` and non-source `auth_real_min < 0.20`), background micro-noise / limiter stress penalties (`dns_bak < 4.05`, `peak_db > -0.8 dBFS`), and deterministic `hf_glitch_per_10s` DSP detection surfaced in R&D tuning cards & AI debug logs.

---

## [v0.21.0] - 2026-12-08

### Performance, UX Polish & Calibration
- **Instant Async Startup & Zero-Zombie Single-Instance Handshake (`gui_app.py`, `vc_eval/net_env.py`)**:
  - Moved `configure_hf_mirror("auto")` off the startup main thread into a post-window daemon thread so the desktop studio opens immediately.
  - Added `VCEvalMainWindow.closeEvent()` to cleanly release `QLocalServer`, stop `AudioPlayerBar`, and cancel background workers, plus a two-way `ACTIVATE -> OK` handshake in `_try_activate_existing_instance()` so stale closing processes never block re-launching.
  - Added 15s TTL caching to `inspect_models_status()` and 10m caching to mirror speed benchmarks (`invalidate_models_status_cache()` on manual refresh/sync).
- **Zero-Network Cached Inference, Parallel Prep & Adaptive Mini-Batching (`vc_eval/engine.py`, `vc_eval/metrics_*.py`, `vc_eval/diagnostics_ai.py`)**:
  - Added `get_optimal_inference_profile(device)` across low-VRAM CUDA (≤5 GB), high-VRAM CUDA, Apple MPS, and multi-core CPU; runs audio decode/DSP prep in parallel (`ThreadPoolExecutor`), executes cached engines inside `local_hf_offline_guard(True)` with automatic retry fallback, batches equal-length chunks in `AuthenticityMetric` & `WavLMSpeakerMetric`, and logs `eval_stage_timings_sec` in AI debug Markdown.
- **High-Contrast Tooltips, Player Label & Expressive Emotion Floor (`vc_eval/gui/styles.py`, `vc_eval/gui/widgets.py`, `vc_eval/engines/p11_emotion.py`)**:
  - Explicitly styled `QToolTip`, `QMenu`, and `QComboBox QAbstractItemView` to eliminate black-on-black tooltips on Windows 11.
  - Removed stale static seek offset from `AudioPlayerBar.lbl_now`.
  - Added non-robotic cross-timbre floor in `Emotion2VecPlugin` for genuinely expressive samples (`f0_std >= 3.0 st` & `energy_corr >= 0.75`).

---

## [v0.20.0] - 2026-12-08

### Calibrated & Improved
- **Unified Source-vs-VC Scoring Rulers & Acoustic Fidelity Guards (`vc_eval/scoring.py`, `vc_eval/engines/p11_emotion.py`, `vc_eval/engines/p12_authenticity.py`, `config.yaml`)**:
  - **Unified G3 Intelligibility Ruler (`0.60 × ASR + 0.40 × Acoustic Clarity`)**: Both Source Reference (when acting as `source_asr` reference in Mode 1) and VC samples are scored on the same `0.60 × ASR + 0.40 × (SIG + STOI + MidHNR)` scale, eliminating the +0.15 phantom bonus where VC samples scored 5.0 while the Source fell back to ~4.25.
  - **Physics-Grounded Acoustic Fidelity Guards**: Added deterministic anti-inflation guards for narrow HF bandwidth cutoff (`< 5.2 kHz`), muddy mid-band harmonics (`MidHNR < +0.5 dB`), low-end buildup (`60–300 Hz > 58%`), and excessive wet-breath smear (`> 20%`), preventing over-denoised / muffled VC pipelines from outscoring crisp full-band speech solely due to `-100 dBFS` noise-gated pauses.
  - **Aligned Source Emotion Baseline & Rebalanced `g1_authenticity`**: Source `emotion` score aligns with its self-reference baseline (`0.65 × 5.0 + 0.35 × s_cons`), and `g1_authenticity` weight was tuned to `0.06` (rebalancing G1 to `0.32/0.24/0.19/0.19/0.06`) so English-TTS anti-spoof saturation cannot reward smooth synthetic VC voices over genuine mic recordings.

---

## [v0.19.0] - 2026-12-08

### Fixed & Polished
- **Zero-Occlusion Horizontal Scroll Strips & Global UI Layout Refinements (`vc_eval/gui/styles.py`, `vc_eval/gui/debug_charts.py`, `vc_eval/gui/tab_compare.py`, `vc_eval/gui/widgets.py`)**:
  - Added Material 3 slim 6px `QScrollBar:horizontal` styling in `APP_QSS` so horizontal scrollbars never fall back to thick ~17px native Windows chrome.
  - Replaced static-height scroll areas in `TimelineChartWidget` with `_HorizontalStripScrollArea`, automatically reserving dedicated clearance below both the interactive sample pill bar and the anomaly quick-jump chip bar whenever horizontal overflow occurs — completely eliminating scrollbar occlusion of buttons/chips, plus smooth mouse-wheel horizontal scrolling and auto-scroll (`ensureWidgetVisible`) on `Prev Dip` / `Next Dip`.
  - Widened `tbl_rank` fixed columns, `MultiAudioDropList` Play/Del columns, `AudioPlayerBar` transport buttons, `CollapsibleSection` padding, `RadarChartWidget` margins, and `lbl_eng_hint` minimum height to eliminate English/HiDPI label truncation across tabs.
  - Added `test_v0190_ui_no_clipping_and_scroll_clearance` in `tests/test_core.py` to guard against future scrollbar or button clipping regressions.

---

## [v0.18.0] - 2026-12-08

### Added & Enhanced
- **13 Open-Source Engine Suite (+2 Zero-Dependency HF Engines: AI Authenticity & Global WavLM-SV)**:
  - **Engine #12 — AI Authenticity / Anti-Spoofing (`vc_eval/metrics_authenticity.py`, `vc_eval/engines/p12_authenticity.py`)**: Integrates `MelodyMachine/Deepfake-audio-detection-V2` (`Wav2Vec2ForSequenceClassification`) across deterministic 4s sliding windows with 25ms active speech gating (`auth_real_prob`, `auth_real_p20`, `auth_real_min`), catching "clean yet AI/vocoder-sounding" voice conversion artifacts under G1 Naturalness (`g1_authenticity: 0.16`).
  - **Engine #13 — Global Multilingual Speaker Verification (`vc_eval/metrics_wavlm_sv.py`, `vc_eval/engines/p13_wavlm_sv.py`)**: Integrates `microsoft/wavlm-base-plus-sv` (`WavLMForXVector`) under G4 Stability (`g4_wavlm_sv: 0.25`) to complement Chinese-leaning `CAM++` with cross-lingual speaker consistency (`wavlm_consistency_mean`, `wavlm_consistency_min`), source de-identification (`wavlm_src_sim`), and target voice matching (`wavlm_tgt_sim`).
- **Optional Target Reference Voice (`目标音色参考`) Comparison Slot (`vc_eval/gui/widgets.py`, `vc_eval/gui/tab_compare.py`, `vc_eval/engines/p10_speaker.py`)**:
  - Added a collapsible compact `SingleAudioDropCard` (`TargetRefCard`) in `CompareTab` available in both Mode 1 and Mode 2; when loaded, passes `target_path` into `eval_items` and blends target speaker cosine similarity into both `CAM++` and `WavLM-SV` stability scores.
  - Added R&D bottleneck recommendation rules in `vc_eval/scoring.py` (`build_actionable_recommendations()`) for AI vocoder synthetic trace warnings and low target speaker similarity alerts, plus surfaced authenticity and target-match metrics in Diagnostics HTML and AI debug Markdown.

---

## [v0.17.0] - 2026-12-08

### Changed & Added
- **Default Simplified Chinese GitHub Homepage & Full 7-Language README Parity (`README.md`, `README_ZH.md`, `README_EN.md`, `README_JA.md`, `README_KO.md`, `README_RU.md`, `README_PT.md`, `README_ES.md`)**:
  - Switched the default GitHub landing page (`README.md`) to Simplified Chinese (kept in exact sync with `README_ZH.md`) and updated it with `v0.11.0–v0.16.0` highlights (DAW timeline, relative delta & R&D tuning insights, 3-lane download & offline packs).
  - Created full native-language READMEs covering every explicit UI & speech profile language supported by the product (**Simplified Chinese, English, Japanese, Korean, Russian, Portuguese (Brazil), Spanish**), linked via a unified 7-language switcher bar at the top of each document.

---

## [v0.16.0] - 2026-12-08

### Added
- **Actionable R&D Tuning Insights, Relative Baseline Delta (Δ) & Auto Source-ASR CER (`vc_eval/scoring.py`, `vc_eval/diagnostics_ai.py`, `vc_eval/gui/tab_compare.py`, `vc_eval/engines/p08_asr.py`, `vc_eval/engines/p09_whisper.py`)**:
  - Added prioritized R&D recommendation extractor `build_actionable_recommendations()` covering low-frequency buildup / negative MidHNR muddiness, F0/emotion drift, swallowed syllables (`CER`/`WER`), source leakage, narrow HF bandwidth cutoff, localized UTMOS dip windows, and wet smear artifacts — surfaced in Overview HTML cards (`[高优必改]` / `[建议优化]` / `[保持优势]`) with a one-click **`Inspect Timeline ↗`** button and exported into AI debug JSON/Markdown logs.
  - Added **vs Ref Δ (`相对基准Δ`)** column on the Overview ranking table (10 columns) showing relative retention (`Δ` and `%` vs Source or #1), explanatory ceiling tooltip on Source, and automatic soft-red highlighting on severe dimension regressions (`Δ ≤ -0.35`).
  - Enabled automatic Source-ASR pseudo-reference when evaluating Source vs VC without manual `ref_text`, unlocking real `CER`/`WER` & swallowed-word diffs automatically.

---

## [v0.15.0] - 2026-12-08

### Added & Improved
- **DAW-Grade Listening Inspection, Anomaly Quick-Jump, A-B Loop & Seamless In-Place Switch (`vc_eval/audio_io.py`, `vc_eval/gui/widgets.py`, `vc_eval/gui/debug_charts.py`, `vc_eval/gui/tab_compare.py`, `gui_app.py`)**:
  - Extended `ensure_playable_audio_path()` to transcode lossy/VBR containers (`.mp3`, `.m4a`, `.aac`, `.ogg`, `.opus`, `.wma`) to cached PCM16 WAV via PyAV so `QMediaPlayer` duration and millisecond seeking stay 100% locked to the timeline.
  - Upgraded `_SamplePill` with index badges (`1..N`), **single-click main pill = seamless in-place sample switching** (preserving exact millisecond position & active loop), **eye icon / right-click = show/hide**, and **double-click = Solo**.
  - Added playback auto-focus spotlighting on the active sample, scrollable clickable **Anomaly Quick-Jump Chips** (`◀ Prev Dip` / `Next Dip ▶` seeking `-0.4s` ahead of merged red-× dips), **A-B Region Loop** (drag-select on timeline or `Set A` / `Set B` / `Clear Loop`, plus live player badge & wrap enforcement), **`A/B Flip (Tab)`** & **`A/B Only`**, collapsible left sidebar (`◀ Focus`), scoped DAW shortcuts (`Space`, `1`–`9`, `Tab`, `[` / `]`, `R`, `Esc`), and removed duplicate version text from the top navigation bar.

---

## [v0.14.0] - 2026-12-08

### Added & Improved
- **Real-Throughput Mirror Routing & Anti-XET Bypass (`vc_eval/net_env.py`, `vc_eval/model_updater.py`)**:
  - Replaced metadata-only mirror probing with concurrent 128 KB byte-range throughput benchmarking (`benchmark_hf_endpoints`) so slow/throttled official CDNs automatically route to `hf-mirror.com`.
  - Automatically enforces `HF_HUB_DISABLE_XET=1` whenever using `hf-mirror.com` so `hf_xet` cannot bypass the mirror back to throttled upstream endpoints.
  - Optimized Meta Audiobox download to fetch only `model.safetensors` + config (skipping redundant `.pt` weights), set `max_workers=8` for ModelScope/HF snapshots, added 20s streaming timeouts and mirror-first ordering for GitHub files, and serialized `manifest.json` updates under `_MANIFEST_LOCK`.
- **3-Lane Concurrent Sync, Language-Scoped Download, Diagnostics Log & Offline Pack (`vc_eval/download_diag.py`, `vc_eval/gui/tab_env.py`)**:
  - Grouped sync targets into 3 parallel source lanes (`huggingface`, `modelscope`, `github/torch`) with live `MB/s` throughput readout and 20s low-speed stall warnings.
  - Persisted privacy-sanitized telemetry (`results/model_sync_diag.log`) with a one-click **Copy Download Diag Log** button (`Read/Probe`) for instant troubleshooting across teammates.
  - Added **Sync current speech language only** option (skipping unused cross-language ASR) and **Export / Import Offline Pack** (`ZIP_STORED` with strict ZipSlip path validation).

---

## [v0.13.0] - 2026-12-08

### Added
- **DAW-Grade Millisecond Playhead Sync (`vc_eval/gui/widgets.py`, `vc_eval/gui/debug_charts.py`, `gui_app.py`)**:
  - Upgraded the bottom audition bar to millisecond time readout (`MM:SS.mmm`), added direct click-to-seek slider navigation, and added a 50ms high-frequency `position_updated` telemetry stream.
  - Synchronized the 3-track timeline's blue playhead line and readout bar in real time with audio playback and slider scrubbing, locked X-axis bounds cleanly to `[0.0, duration_sec]`, removed the hidden `-0.8s` click offset so clicking plays at the exact clicked millisecond, and improved dark-text contrast on focused colored sample pills.

---

## [v0.12.0] - 2026-12-08

### Fixed
- **Full-Stack Dead Local Proxy Auto-Bypass (`vc_eval/net_env.py`, `vc_eval/model_updater.py`, `vc_eval/gui/tab_env.py`, `setup_mac.sh`)**:
  - Automatically detects dead loopback proxies (e.g., leftover `127.0.0.1:7890` in macOS System Preferences or shell env vars after Clash/VPN exits) that caused `[Errno 61] Connection refused` across `urllib` (SQUIM), `requests` (ModelScope FunASR/CAM++/emotion2vec+), and `httpx` (HuggingFace UTMOSv2/Audiobox/SCOREQ/Whisper).
  - Clears dead env vars, sets `NO_PROXY=*`, bypasses dead OS `_scproxy` getters, closes stale `huggingface_hub` client sessions so mirror/direct connections recover immediately without restarting, and restores cleanly if the proxy comes back online later.

---

## [v0.11.0] - 2026-12-08

### Added
- **Interactive Timeline Curves (`vc_eval/gui/debug_charts.py`)**:
  - Added interactive colored sample pill bar above the 3-track timeline (`UTMOSv2`, `0.5s` MidHNR Clarity, `CAM++`): hover to spotlight & bold a curve while dimming others, click to toggle show/hide, double-click to Solo a single sample, plus `Show All` reset.
  - Added synchronized 3-track vertical crosshair, live numeric readout bar (`0.5s` MidHNR / Wet Smear / UTMOS / Timbre at the hovered second), nearest-curve auto-focus, and a blue audition position marker on click-to-seek.

---

## [v0.10.0] - 2026-12-08

### Improved
- **Language-Aware Engine Selector UX (`vc_eval/gui/tab_compare.py`, `vc_eval/i18n.py`)**:
  - Replaced the misleading `10/11` denominator with language-optimal framing (`已选 10/10（已按语种满配）` / `Optimal`) so users are never tempted to force-enable incompatible ASR models.
  - Separated cross-lingual general engines from the auto-routed **Speech ASR** section with inline tags (`（当前推荐）`, `（中英混说按需）`, `（仅支持中文）`).
  - Automatically unchecks and disables Chinese-only `FunASR 中文ASR` whenever an overseas speech language (`en`, `ru`, `pt`, `es`, `ja`, `ko`, `global`) is selected.

---

## [v0.9.0] - 2026-12-08

### Added
- **0.5s Vocal Clarity & Phlegm-Smear Detector (`compute_vocal_clarity_profile`, 0.0000 deterministic drift)**:
  - Measures Boersma (1993) window-compensated HNR in both full-band and the articulation-critical `0.7–3.5 kHz` mid-band (`mid_hnr_db`, `mid_hnr_p20_db`), plus unvoiced `400–3200 Hz` wet-breath / phlegm smear detection (`wet_smear_sec`, `wet_smear_pct`).
  - Upgraded **Timeline Curves** (`vc_eval/gui/debug_charts.py`) to a 3-track interactive plot adding a `0.5s` Vocal Clarity track with clickable red `×` markers that pinpoint sub-second muddy/phlegmy spots directly.
  - Added localized diagnostic alerts, merged 0.5s anomaly intervals, and an anti-inflation penalty in `compute_scores` so silent-background clips with severe mid-band harmonic smear cannot score artificially high with zero alerts.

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
