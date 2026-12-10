<div align="center">

<img src="../../assets/voice_eval_lab.png" width="84" height="84" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**Estación Multi-Motor de Evaluación de Voz (VC/TTS) Alineada al Oído Humano y Autoevolutiva**

[简体中文](../../README.md) | [English](README_EN.md) | [日本語](README_JA.md) | [한국어](README_KO.md) | [Русский](README_RU.md) | [Português](README_PT.md) | **Español**

[![Version](https://img.shields.io/badge/Version-v0.52.0-1A73E8?style=flat-square)](../CHANGELOG.md)
[![Download](https://img.shields.io/badge/Download-Windows%20%7C%20macOS%20Releases-0F9D58?style=flat-square)](https://github.com/hzqedison/voice-eval-lab/releases/latest)
[![Core Elite](https://img.shields.io/badge/Core%20Elite-11%20Models%20(~4.96GB)%20%C2%B7%2021%20Total-1A73E8?style=flat-square)](#3-evolución-de-21-motores-y-arquitectura-en-3-niveles-1184-gb--496-gb)
[![License](https://img.shields.io/badge/License-MIT-5F6368?style=flat-square)](../../LICENSE)

<br />

> **⚡ Listo para Usar (Sin Git)**: descarga `Windows-Portable.zip` o `macOS.zip` desde **[GitHub Releases](https://github.com/hzqedison/voice-eval-lab/releases/latest)**, descomprime y abre `VoiceEvalLab.exe` / `VoiceEvalLab.app`. **Actualización automática en 1 clic preservando modelos e historial.**

<br />

<img src="../../docs/images/en/01_compare_overview.png" width="100%" alt="Vista General de Voice Eval Lab" />

</div>

---

## 1. Puntos Clave

- **🎯 11 Motores Core Elite (~4.96 GB)**: `UTMOSv2`, `DistillMOS`, `SCOREQ`, `DNSMOS Pro`, `Qwen3-ASR 0.6B` unificado para 30+ idiomas, `ReDimNet2-B6` y `emotion2vec+` (**-58%** en disco), más 3 especializados y 7 legados archivados.
- **🛡️ 10 Guardas Psicoacústicos + Límite De-ID**: evita falsas puntuaciones altas en passthrough (`G1 3.30 / G2 2.60`), alerta desigualdad de bitrate/frecuencia y separa evaluación de **Habla vs Canto**.
- **🧠 ITU MUSHRA 0–100 y Autoevolución**: pruebas ciegas de escritorio y H5 sin servidor con **Davidson Bradley-Terry Elo, Gwet's AC2 y Group-CV**.
- **⚡ Aceleración GPU / NPU / Apple Silicon (6–9×)**: CUDA + DirectML/NPU en Windows, MPS + CoreML ANE en macOS, caché SHA-256 (`0.0s`) y preselección `Fast 5 (~4s)`.

---

## 2. Inicio Rápido

- **Paquete Portátil (Recomendado)**: descarga el ZIP en **[GitHub Releases](https://github.com/hzqedison/voice-eval-lab/releases/latest)** y ejecuta `VoiceEvalLab.exe` / `VoiceEvalLab.app`.
- **Desde Código Fuente**: `git clone https://github.com/hzqedison/voice-eval-lab.git` → `scripts/setup.ps1` (Windows) o `bash scripts/setup_mac.sh` (macOS).

---

## 3. Evolución de 21 Motores y Arquitectura en 3 Niveles (`11.84 GB → ~4.96 GB`)

```mermaid
flowchart LR
    L1["Legado ASR: FunASR / Whisper / SpeechBERT"] -->|"Unificado"| N1["Qwen3-ASR 0.6B (30+ idiomas)"]
    L2["Legado MOS: Meta Audiobox / NISQA-TTS"] -->|"Más rápido"| N2["UTMOSv2 · DistillMOS · SCOREQ"]
    L3["Legado SV: WavLM-SV"] -->|"Anti-VoIP"| N3["ReDimNet2-B6 (2026) + CAM++"]
    L4["Legado Spoof: AI Authenticity"] -->|"ASVspoof 5"| N4["Spectra-AASIST3 (Specialty)"]
```

- **Core Elite (11 · activados · ~4.96 GB)**: `UTMOSv2`, `DistillMOS`, `SCOREQ`, `NISQA v2`, `DNSMOS`, `DNSMOS Pro`, `SQUIM`, `Qwen3-ASR 0.6B`, `CAM++`, `ReDimNet2-B6`, `emotion2vec+`
- **Specialty (3 · bajo demanda)**: `SingMOS-Pro`, `Singing Pitch`, `Spectra-AASIST3`
- **Archived Legacy (7 · ocultos por defecto)**: conservados solo para reproducibilidad histórica, con limpieza en 1 clic

---

## 4. Documentación

- [Arquitectura, CLI, Plugins y CI Gate](../ARCHITECTURE_AND_CLI.md)
- [Historial de Cambios (CHANGELOG)](../CHANGELOG.md) · [Contribuir](../../.github/CONTRIBUTING.md) · [Licencias de Terceros](../THIRD_PARTY_LICENSES.md) · [Licencia MIT](../../LICENSE)
