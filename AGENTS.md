# Voice Eval Lab — Repository Engineering & Release Guide

## MVC2 evaluation roadmap

For changes on the [MVC2 evaluation roadmap](docs/mvc2-evaluation/README.md), discuss the details with the owner first. Prepare and validate an OpenSpec proposal, design, delta specs and tasks, then confirm the proposal before implementation. For **each change**, after implementation and tests, start a **new read-only reviewer agent with no inherited conversation**. Give it the requirements, baseline and full change set. Record findings, fixes and independent rechecks before closing or archiving the change. A phase checklist alone does not authorize implementation.

For MVC2 acoustic detector changes, follow the [independent acoustic review protocol](docs/mvc2-evaluation/ACOUSTIC_REVIEW.md). Keep the scope, evidence, coverage gaps and independent rechecks in the audit record.

## Antigravity × Codex Plan Review Protocol

For non-trivial feature designs, architectural changes, multi-file refactors, bugfixes with tradeoffs, or PR merge decisions, **Antigravity** (as Proposer) follows the [Codex plan review protocol](docs/CODEX_PLAN_REVIEW_PROTOCOL.md) with local read-only **Codex** review:
- **Chat-visible supervision**: Present every Codex review round directly in the user-facing chat in concise dialogue format (`🤖 Codex（Round N）审核：` + `🛠️ Antigravity 回应：`).
- **High-signal only, max 2 rounds**: Codex surfaces only the **1–3 highest-impact issues** (crashes, wrong results, data loss, privacy/security, severe regressions) and must NOT block `APPROVED` on minor pixel spacing, wording polish, or test-style nitpicks. Default cap is **2 rounds**.
- **Self-evolving default + plain-language before/after confirmation**: Iterate autonomously without frequent micro-confirmations; when final confirmation or a `[D-x]` decision is needed, present a plain-language **改前 vs 改后** diff and a concise **To-Do** checklist.
- **Read-only Reviewer**: **Codex** does not recursively invoke itself or edit repository files. Keep per-task review drafts in the agent's conversation scratch folder (never commit them to this repository).
- **Version release GitHub sync**: Every version update/release MUST be synced to GitHub (`git commit`, `git tag -a vX.Y.Z`, `git push origin main --tags`, storefront docs & screenshots in sync) once review passes.

## 0. Mandatory Git Sync & Smart Merge Workflow (Before Every New Iteration!)
- **Before starting any new version iteration (and immediately after completing an iteration)**:
  1. Run `git fetch --all --prune` and check `git status -sb` + `git log HEAD..origin/main --oneline` (and any active feature/PR branches if present).
  2. **If remote `origin/main` has new commits ahead of local `HEAD`**:
     - Inspect the remote diff (`git log -p HEAD..origin/main`) and analyze whether the upstream changes should be integrated cleanly (`git pull --rebase` or `git merge origin/main`), resolved selectively if conflicting with local WIP, or flagged if unexpected/breaking.
     - Re-run `unittest` after merging any upstream changes before starting new feature edits.
  3. **Only begin the next version iteration on top of an up-to-date, cleanly merged workspace.**

## 1. Versioning Policy (`a.b.c`)
- **Feature / capability changes (`b + 1`, `c` reset to `0`)**: new features, platform/compatibility expansion, engine/scoring/UI upgrades (`0.65.0 -> 0.66.0`).
- **Bug fixes (`c + 1`)**: pure defect/regression hotfixes with no feature changes (`0.66.0 -> 0.66.1`).
- **Major (`a + 1`)**: increments only upon explicit product owner confirmation (`1.0.0`).

## 2. Mandatory GitHub Storefront Sync Checklist (Every Release!)
GitHub `README` pages and screenshots are the public storefront of the project. Every release commit MUST verify all 5 items below before `git push`:

1. **Version & Changelog Sync**:
   - Bump `__version__` in [`vc_eval/__init__.py`](vc_eval/__init__.py).
   - Bump `CFBundleShortVersionString` & `CFBundleVersion` in [`scripts/macos/VoiceEvalLab.app/Contents/Info.plist`](scripts/macos/VoiceEvalLab.app/Contents/Info.plist).
   - Prepend a clear `## [vX.Y.Z]` entry in [`docs/CHANGELOG.md`](docs/CHANGELOG.md).
   - Prepend matching Simplified Chinese release highlights in [`docs/CHANGELOG_ZH.md`](docs/CHANGELOG_ZH.md) (used by DingTalk release notifications).
2. **Clean GitHub Root & Multilingual READMEs in Sync**:
   - Keep repository root ultra-clean (`<= 15` tracked entries; zero tracked `.exe` binaries — distributed via GitHub Releases workflow `.github/workflows/release.yml`).
   - [`README.md`](README.md) is the sole root storefront (Simplified Chinese); keep all 6 localized READMEs in [`docs/i18n/`](docs/i18n/) (`README_EN.md`, `README_JA.md`, `README_KO.md`, `README_RU.md`, `README_PT.md`, `README_ES.md`) in sync for version badges, engine tiers, Releases links, and cross-language switcher links.
3. **Refresh EN & ZH Showcase Screenshots (`docs/images/`)**:
   - Whenever visible UI, engine counts, tabs, or primary workflows change, regenerate all sanitized showcase images (`docs/images/zh/01..07.png` & `docs/images/en/01..07.png`) via:
     ```powershell
     $env:VC_EVAL_NO_SPLASH='1'; $env:VC_EVAL_NO_UPDATE_CHECK='1'; Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue
     .venv\Scripts\python.exe scripts\tools\refresh_readme_screenshots.py
     ```
   - Inspect generated screenshots visually to confirm crisp native fonts, sanitized `<VoiceEvalLab>\models_cache` paths, and zero clipping/overlap.
4. **Third-Party Attribution**:
   - Update [`docs/THIRD_PARTY_LICENSES.md`](docs/THIRD_PARTY_LICENSES.md) whenever open-source engines or core runtime dependencies are added or replaced.
5. **Public Hygiene & Full Test Verification**:
   - Keep all Git-tracked filenames **100% pure ASCII** (`test_i18n_and_ascii_repo_structure` & `test_v0170_multilingual_github_readmes`).
   - Keep unit tests 100% offline/deterministic and never commit local audio samples, user home paths, or private logs.
   - Run `.venv\Scripts\python.exe -m unittest discover -s tests -v` before tagging (`git tag -a vX.Y.Z`) and pushing (`git push origin main --tags`).

## 3. Mandatory GUI Layout Guardrails & Visual Verification Gate (Zero UI Regression Policy!)
Every change touching `gui_app.py` or `vc_eval/gui/*.py` MUST obey all 5 guardrails below before committing or pushing:

1. **4 Hard Qt / Matplotlib Coding Redlines**:
   - **Never combine `QSizePolicy.Ignored` + `setWordWrap(True)` with `stretch=0`** inside an `QHBoxLayout` (especially beside `addStretch(1)` — Qt squeezes it to `0px` wide and wraps 1 char per line into a `250px+` invisible pillar that crushes tables below). Always pass `stretch=1` or use single-line `setWordWrap(False)` with `QSizePolicy.Fixed` height.
   - **Always wrap multi-section / table / form pages in `QScrollArea(widgetResizable=True, frameShape=QFrame.NoFrame)`** with `QSizePolicy.Maximum` on top header cards and explicit `setMinimumHeight(...)` on primary `QTableWidget` / `QTextBrowser` areas. Never hard-code tight `setMaximumHeight(...)` caps on a `QStackedWidget` page holding dynamic or multi-part content (set `16777215` for tall/dynamic modes instead).
   - **Always detach dynamic widgets synchronously before rebuilding**: call `w.hide(); w.setParent(None); w.deleteLater()` (never bare `deleteLater()`), and set explicit `setFixedHeight(...)` on dynamically created rows/chips/buttons so layouts never squish or ghost-overlap.
   - **Matplotlib CJK & Symbol Safety**: declare the CJK-safe `matplotlib.rcParams["font.sans-serif"]` list and `axes.unicode_minus = False` in every chart module, and **never** use Emoji / warning glyphs (`⚠`, etc.) inside Matplotlib titles, legends, or annotations (use clean plain ASCII/localized brackets like `[Config changed]`).
   - **Wheel-Scroll Safety**: keep global `ModernComboBoxFilter` wheel pass-through active for closed `QComboBox` and unfocused `QSlider` widgets so scrolling over controls never traps page scroll or mutates selections.
2. **Test Populated Real-Data States (Never Empty-State Only)**:
   - Whenever modifying any tab, sub-tab, dialog, or wizard step, verify it populated with realistic multi-item data (e.g., 3+ Compare samples, 14+ engine chips, 6 MUSHRA sliders, 18 cached models, multi-run history snapshots), not just empty default widgets.
3. **Check Sibling States Inside Shared Containers**:
   - Editing any page inside a `QStackedWidget` (e.g., `Blind` `A/B` ↔ `MUSHRA`, `Compare` `Results` ↔ `LiveEvalStage`) or `QTabWidget` requires verifying **all sibling pages** in the same container.
4. **Mandatory `1280×720` Visual Screenshot Inspection Before Push**:
   - For every GUI change, render real `1280×720` screenshots (into conversation scratch space, never committed to repo unless refreshing `docs/images/`) of every touched view + populated state and visually inspect them to verify zero overlap, zero clipped text/rows, zero missing glyphs, and crisp spacing.
5. **Mandatory Automated UI Integrity Gate**:
   - Run and pass `test_v0370_all_tabs_vertical_scroll_and_no_crushed_widgets`, `test_v0380_deep_subtabs_mushra_wizard_dialogs_ui_integrity`, and `test_v0490_combobox_popup_tail_table_selection_and_zero_truncation_gate` (covering all 6 tabs, all Compare sub-tabs, 6-slider MUSHRA, all 4 Wizard steps, EnginePickerDialog, 3-tab Rules Dialog, **opened `QComboBox` popup height/alignment**, **full-row `QTableWidget` selection styling**, and **zero table header/cell truncation or CJK leaks** across `zh / en / ja / ko` at `1280×720` & `1080×660`) alongside the full `unittest` suite before pushing. Whenever adding a new GUI view or mode, extend these gates to cover it.
6. **Interactive-State Visual Audit (Never Closed/Static-State Only)**:
   - Visual verification MUST include **interactive states**: opening `QComboBox` popups (especially edge-aligned combos like `TopLangCombo` and `PlayerDeviceCombo` to catch Qt6 empty bottom void), clicking/selecting table rows (to catch harsh OS native single-cell highlight overrides), and checking real-data populated rows (including `Missing` / uncached states to catch unlocalized strings or `.locks` paths).

## 4. Mandatory Visual-First PR Review Policy (GUI / UX Changes)
- Whenever reviewing an external PR or proposing any redesign that changes **UI layout, navigation structure, colors/typography, or interactive animations**:
  1. Never review or recommend merging solely from source diffs or text descriptions.
  2. Check out / stage the PR locally (or render its exact pages in scratch space), launch real Qt windows at `1280×720` populated with realistic multi-item data, and capture **Before vs. After** screenshots across all affected screens and animations.
  3. Present those screenshots directly alongside any technical audit so the product owner can judge visual aesthetics and workflow feel firsthand before deciding whether to merge, adapt, or pair with Dual-Mode compatibility.


