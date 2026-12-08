# Voice Eval Lab — Repository Engineering & Release Guide

## 1. Versioning Policy
- Iterative feature releases increment the **minor** digit by default (`0.17.0 -> 0.18.0 -> 0.19.0 ...`).
- Major digit (`1.0.0`) increments only upon explicit product owner confirmation.

## 2. Mandatory GitHub Storefront Sync Checklist (Every Release!)
GitHub `README` pages and screenshots are the public storefront of the project. Every release commit MUST verify all 5 items below before `git push`:

1. **Version & Changelog Sync**:
   - Bump `__version__` in [`vc_eval/__init__.py`](vc_eval/__init__.py).
   - Bump `CFBundleShortVersionString` & `CFBundleVersion` in [`VoiceEvalLab.app/Contents/Info.plist`](VoiceEvalLab.app/Contents/Info.plist).
   - Prepend a clear `## [vX.Y.Z]` entry in [`CHANGELOG.md`](CHANGELOG.md).
2. **All 8 Multilingual READMEs in Sync**:
   - [`README.md`](README.md) defaults to **Simplified Chinese** and must stay byte-identical to [`README_ZH.md`](README_ZH.md).
   - Update all supported language READMEs cleanly (`README.md`, `README_ZH.md`, `README_EN.md`, `README_JA.md`, `README_KO.md`, `README_RU.md`, `README_PT.md`, `README_ES.md`): version badge, engine count badge, key highlights, engine matrix, Mermaid architecture diagram, and cross-language switcher links.
3. **Refresh EN & ZH Showcase Screenshots (`docs/images/`)**:
   - Whenever visible UI, engine counts, tabs, or primary workflows change, regenerate all 10 sanitized showcase images (`docs/images/zh/01..05.png` & `docs/images/en/01..05.png`) via:
     ```powershell
     $env:VC_EVAL_NO_SPLASH='1'; Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue
     .venv\Scripts\python.exe tools\refresh_readme_screenshots.py
     ```
   - Inspect generated screenshots visually to confirm crisp native fonts, sanitized `<VoiceEvalLab>\models_cache` paths, and zero clipping/overlap.
4. **Third-Party Attribution**:
   - Update [`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md) whenever open-source engines or core runtime dependencies are added or replaced.
5. **Public Hygiene & Full Test Verification**:
   - Keep all Git-tracked filenames **100% pure ASCII** (`test_i18n_and_ascii_repo_structure` & `test_v0170_multilingual_github_readmes`).
   - Keep unit tests 100% offline/deterministic and never commit local audio samples, user home paths, or private logs.
   - Run `.venv\Scripts\python.exe -m unittest discover -s tests -v` before tagging (`git tag -a vX.Y.Z`) and pushing (`git push origin main --tags`).
