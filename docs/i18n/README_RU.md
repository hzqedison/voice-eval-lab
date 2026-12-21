<div align="center">

<img src="../../assets/voice_eval_lab.png" width="84" height="84" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**Самообучающаяся мультидвижковая лаборатория оценки качества голоса и Voice Conversion (VC), выровненная под слух человека**

[简体中文](../../README.md) | [English](README_EN.md) | [日本語](README_JA.md) | [한국어](README_KO.md) | **Русский** | [Português](README_PT.md) | [Español](README_ES.md)

[![Version](https://img.shields.io/badge/Version-v0.69.2-4B6BFB?style=flat-square)](../CHANGELOG.md)
[![Live Web Demo](https://img.shields.io/badge/Web%20Studio-Live%20Demo-6366F1?style=flat-square)](https://hzqedison.github.io/voice-eval-lab/)
[![Download](https://img.shields.io/badge/Download-Windows%20%7C%20macOS%20Releases-0F9D58?style=flat-square)](https://github.com/hzqedison/voice-eval-lab/releases/latest)
[![Core Elite](https://img.shields.io/badge/Core%20Elite-11%20Models%20(~4.96GB)%20%C2%B7%2021%20Total-4B6BFB?style=flat-square)](#3-эволюция-21-движка-и-трёхуровневая-архитектура-1184-гб--496-гб)
[![License](https://img.shields.io/badge/License-MIT-5F6368?style=flat-square)](../../LICENSE)

<br />

> **⚡ Быстрый старт (без Git)**: скачайте `Windows-Portable.zip` или `macOS.zip` в **[GitHub Releases](https://github.com/hzqedison/voice-eval-lab/releases/latest)**, распакуйте и запустите `VoiceEvalLab.exe` / `VoiceEvalLab.app`. **Встроенное автообновление в 1 клик сохраняет все локальные модели и историю.**

<br />

<img src="../../docs/images/en/01_compare_overview.png" width="100%" alt="Обзор интерфейса Voice Eval Lab" />

<sub>▲ **Режим Pro (по умолчанию · Cloud Indigo)**: единая левая панель Cloud Mist с градиентными капсулами Indigo, переключатель **⚡ Pro ↔ 🧭 Guided**, панель весов и правил, 11/11 готовых моделей, сравнение с оригиналом Δ, 4-осевой радар и равная громкость `-22 dBFS`</sub>

</div>

---

## 1. Ключевые возможности

- **🌐 5-вкладочная Веб-студия без установки**: сервер [scripts/web_app.py](../../scripts/web_app.py) (единый кэш `results/web_cache/`, LAN GPU-очередь) и [Live Demo](https://hzqedison.github.io/voice-eval-lab/) с **изолированным хост-микрофоном WASAPI QPC + браузерным Dual-Mic замером задержки на HTTPS**, **защитой от OOM на macOS Apple Silicon**, **URL-хэш ссылками (`#latency`)**, **ITU MUSHRA 2D калибровкой** и **DAW-таймлайном**.
- **🎨 Две темы (Cloud Indigo / Obsidian Indigo) и 96-биновая волна**: мгновенное переключение **Cloud Indigo (по умолчанию) ↔ Obsidian Indigo**, **96-биновая полоса прокрутки формы волны + `A/B` тумблер** и экспорт **Лабораторного сертификата**.
- **🔀 Единая боковая панель (Pro ↔ Guided)**: мгновенное переключение с `340ms` матовым переходом между 6-вкладочным режимом **⚡ Pro** и 4-шаговым мастером **🧭 Guided** с общей навигацией Cloud Mist.
- **🎯 11 базовых элитных движков (~4.96 ГБ)**: `UTMOSv2`, `DistillMOS`, `SCOREQ`, `DNSMOS Pro`, единый мультиязычный `Qwen3-ASR 0.6B` (30+ языков), `ReDimNet2-B6`, `emotion2vec+` (**-58%** объёма по умолчанию), плюс 3 спецмодели и 7 архивных.
- **🛡️ 15 психоакустических правил вето (17 в Web) + порог De-ID**: защита от накрутки «без преобразования» (`G1 3.30 / G2 2.60`), **Praat `CPPS` (защита оригинала и освобождение для музыки/BGM)**, **памп-артефакты 8–35 Гц**, **цифровой клиппинг**, **обрезка VAD краёв**, **штраф за слабое звено (`bottleneck_drag`)**, проверка битрейта и режимы **Речь / Вокал**.
- **🧠 2D MUSHRA, самообучение, локальный стенд MVC2 и анонимный ИИ-тест**: десктопные/H5 слепые тесты (**Bradley-Terry Elo, Gwet's AC2, Group-CV**) дополнены SQLite-стендом [scripts/local_run.py](../../scripts/local_run.py), анонимной ACP-оценкой ИИ [scripts/ai_listen.py](../../scripts/ai_listen.py) и офлайн-пакетами с жёстким CSP ([listening.html](../../vc_eval/web/static/listening.html)).
- **⚡ Ускорение GPU / NPU / Apple Silicon и автоконтроль VRAM**: CUDA + DirectML/NPU (**динамический лимит свободной VRAM и автосброс через 60с в Web**), macOS MPS + CoreML ANE, кэш SHA-256 (`0.0s`), `0–16 кГц A−B` мел-спектрограмма, `libopus` 5%/10% потерь, чекпоинты, 5-листовой Excel и Холм — Бонферрони.

---

## 2. Галерея интерфейса (11 экранов)

<img src="../../docs/images/en/10_dark_obsidian.png" width="100%" alt="Acoustic Obsidian Dark Mode" />

<sub>▲ **Obsidian Indigo Dark + 96-биновый транспорт и Лабораторный сертификат**</sub>

<img src="../../docs/images/en/11_lab_certificate.png" width="100%" alt="Laboratory Acoustic Certificate" />

<br />

<img src="../../docs/images/en/08_guided_workflow.png" width="100%" alt="Guided Mode 4-Step Pipeline" />

<sub>▲ **🧭 Guided Mode · 4-шаговый конвейер**: единая левая панель Cloud Mist с подсветкой Indigo и сквозной процесс Импорт → Слепой тест → Оценка и калибровка → Итоговый отчёт</sub>

<br />

<img src="../../docs/images/en/06_aurora_live_stage.png" width="100%" alt="AI Particle Energy Ring Live Eval Stage" />

<sub>▲ **Акустическая консоль AI Particle Ring**: светящееся кольцо частиц Indigo, трёхколоночная панель метрик и статусы движков (`⚡ 0.0s` попадание в кэш)</sub>

<details>
<summary><b>📸 Развернуть ещё 6 экранов (Значимость и пороги / 2D MUSHRA / 0–16 кГц Mel / DAW-таймлайн / Кэш моделей / ASR-разбор)</b></summary>

<br />

**1. Пакетное сравнение продуктов: Объединённая KPI-панель · Таблица без вертикальных границ · Holm-Bonferroni · De-ID / S8 · 5-листовой Excel**
<img src="../../docs/images/en/09_batch_significance.png" width="100%" alt="Batch Significance & Gates" />

**2. 2D-ортогональный тест ITU-R BS.1534 MUSHRA + средний якорь 7.0 kHz**
<img src="../../docs/images/en/07_mushra_blind.png" width="100%" alt="ITU MUSHRA 2D Orthogonal" />

**3. Мел-спектрограмма 0–16 кГц и разностная тепловая карта `A − B` с прослушиванием по клику**
<img src="../../docs/images/en/03_mel_spectrogram.png" width="100%" alt="Mel Spectrogram & Residual" />

**4. 4-дорожечный DAW-таймлайн (выравнивание 10 мс, A-B цикл, клики по аномалиям)**
<img src="../../docs/images/en/02_timeline_debug.png" width="100%" alt="DAW Timeline Debug" />

**5. Трёхуровневый кэш моделей (11 Core / 3 Specialty / 7 Legacy) и центр обновлений**
<img src="../../docs/images/en/05_model_cache.png" width="100%" alt="Model Cache Center" />

**6. 9 акустических артефактов и пословный ASR-анализ пропусков речи**
<img src="../../docs/images/en/04_diagnostics_asr.png" width="100%" alt="ASR Diagnostics" />

</details>

---

## 3. Эволюция 21 движка и трёхуровневая архитектура (`11.84 ГБ → ~4.96 ГБ`)

```mermaid
flowchart LR
    L1["Архив ASR: FunASR / Whisper / SpeechBERT"] -->|"Единая модель"| N1["Qwen3-ASR 0.6B (30+ языков)"]
    L2["Архив MOS: Meta Audiobox / NISQA-TTS"] -->|"Быстрее и точнее"| N2["UTMOSv2 · DistillMOS · SCOREQ"]
    L3["Архив SV: WavLM-SV"] -->|"Без ложных кэпов"| N3["ReDimNet2-B6 (2026) + CAM++"]
    L4["Архив Spoof: AI Authenticity"] -->|"ASVspoof 5"| N4["Spectra-AASIST3 (Specialty)"]
```

- **Core Elite (11 · вкл. по умолчанию · ~4.96 ГБ)**: `UTMOSv2`, `DistillMOS`, `SCOREQ`, `NISQA v2`, `DNSMOS`, `DNSMOS Pro`, `SQUIM`, `Qwen3-ASR 0.6B`, `CAM++`, `ReDimNet2-B6`, `emotion2vec+`
- **Specialty (3 · по запросу)**: `SingMOS-Pro`, `Singing Pitch`, `Spectra-AASIST3`
- **Archived Legacy (7 · скрыты по умолчанию)**: сохранены для воспроизведения старых прогонов; очистка кэша в 1 клик

---

## 4. Запуск и документация

- **Портативный архив (рекомендуется)**: скачайте релиз на **[GitHub Releases](https://github.com/hzqedison/voice-eval-lab/releases/latest)** → запустите `VoiceEvalLab.exe` / `VoiceEvalLab.app`.
- **Из исходников**: `git clone https://github.com/hzqedison/voice-eval-lab.git` → `scripts/setup.ps1` (Windows) или `bash scripts/setup_mac.sh` (macOS).
- [Архитектура, CLI, плагины и CI-гейт](../ARCHITECTURE_AND_CLI.md) · [История версий (CHANGELOG)](../CHANGELOG.md) · [Contributing](../../.github/CONTRIBUTING.md) · [Лицензии моделей](../THIRD_PARTY_LICENSES.md) · [MIT](../../LICENSE)
