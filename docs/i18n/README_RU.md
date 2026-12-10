<div align="center">

<img src="../../assets/voice_eval_lab.png" width="84" height="84" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**Самообучающаяся мультидвижковая лаборатория оценки качества голоса и Voice Conversion (VC), выровненная под слух человека**

[简体中文](../../README.md) | [English](README_EN.md) | [日本語](README_JA.md) | [한국어](README_KO.md) | **Русский** | [Português](README_PT.md) | [Español](README_ES.md)

[![Version](https://img.shields.io/badge/Version-v0.50.0-1A73E8?style=flat-square)](../CHANGELOG.md)
[![Download](https://img.shields.io/badge/Download-Windows%20%7C%20macOS%20Releases-0F9D58?style=flat-square)](https://github.com/hzqedison/voice-eval-lab/releases/latest)
[![Core Elite](https://img.shields.io/badge/Core%20Elite-11%20Models%20(~4.96GB)%20%C2%B7%2021%20Total-1A73E8?style=flat-square)](#3-эволюция-21-движка-и-трёхуровневая-архитектура-1184-гб--496-гб)
[![License](https://img.shields.io/badge/License-MIT-5F6368?style=flat-square)](../../LICENSE)

<br />

> **⚡ Быстрый старт (без Git)**: скачайте `Windows-Portable.zip` или `macOS.zip` в **[GitHub Releases](https://github.com/hzqedison/voice-eval-lab/releases/latest)**, распакуйте и запустите `VoiceEvalLab.exe` / `VoiceEvalLab.app`. **Встроенное автообновление в 1 клик сохраняет все локальные модели и историю.**

<br />

<img src="../../docs/images/en/01_compare_overview.png" width="100%" alt="Обзор интерфейса Voice Eval Lab" />

</div>

---

## 1. Ключевые возможности

- **🎯 11 базовых элитных движков (~4.96 ГБ)**: `UTMOSv2`, `DistillMOS`, `SCOREQ`, `DNSMOS Pro`, единый мультиязычный `Qwen3-ASR 0.6B`, `ReDimNet2-B6`, `emotion2vec+` (**-58%** объёма по умолчанию), плюс 3 спецмодели и 7 архивных.
- **🛡️ 10 психоакустических правил вето и жёсткий порог De-ID**: защита от накрутки «без преобразования» (`G1 3.30 / G2 2.60`), проверка честности битрейта/частоты, детекция звона/щелчков/срыва F0, режимы **Речь / Вокал**.
- **🧠 ITU MUSHRA 0–100 и самообучение весов**: десктопные и H5-слепые тесты с **Davidson Bradley-Terry Elo, Gwet's AC2 и Group-CV**.
- **⚡ Ускорение GPU / NPU / Apple Silicon (в 6–9×)**: CUDA + DirectML/NPU, macOS MPS + CoreML ANE, кэш SHA-256 (`0.0s`) и быстрый пресет `Fast 5 (~4s)`.

---

## 2. Запуск

- **Портативный архив (рекомендуется)**: скачайте релиз на **[GitHub Releases](https://github.com/hzqedison/voice-eval-lab/releases/latest)** → запустите `VoiceEvalLab.exe` / `VoiceEvalLab.app`.
- **Из исходников**: `git clone https://github.com/hzqedison/voice-eval-lab.git` → `scripts/setup.ps1` (Windows) или `bash scripts/setup_mac.sh` (macOS).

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

## 4. Документация

- [Архитектура, CLI, плагины и CI-гейт](../ARCHITECTURE_AND_CLI.md)
- [История версий (CHANGELOG)](../CHANGELOG.md) · [Contributing](../../.github/CONTRIBUTING.md) · [Лицензии моделей](../THIRD_PARTY_LICENSES.md) · [MIT](../../LICENSE)
