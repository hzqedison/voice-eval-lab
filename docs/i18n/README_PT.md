<div align="center">

<img src="../../assets/voice_eval_lab.png" width="84" height="84" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**Estação Multi-Motor de Avaliação de Voz (VC/TTS) Alinhada ao Ouvido Humano e Auto-Evolutiva**

[简体中文](../../README.md) | [English](README_EN.md) | [日本語](README_JA.md) | [한국어](README_KO.md) | [Русский](README_RU.md) | **Português** | [Español](README_ES.md)

[![Version](https://img.shields.io/badge/Version-v0.55.0-1A73E8?style=flat-square)](../CHANGELOG.md)
[![Download](https://img.shields.io/badge/Download-Windows%20%7C%20macOS%20Releases-0F9D58?style=flat-square)](https://github.com/hzqedison/voice-eval-lab/releases/latest)
[![Core Elite](https://img.shields.io/badge/Core%20Elite-11%20Models%20(~4.96GB)%20%C2%B7%2021%20Total-1A73E8?style=flat-square)](#3-evolução-dos-21-motores-e-arquitetura-em-3-camadas-1184-gb--496-gb)
[![License](https://img.shields.io/badge/License-MIT-5F6368?style=flat-square)](../../LICENSE)

<br />

> **⚡ Pronto para Usar (Sem Git)**: baixe `Windows-Portable.zip` ou `macOS.zip` em **[GitHub Releases](https://github.com/hzqedison/voice-eval-lab/releases/latest)**, extraia e abra `VoiceEvalLab.exe` / `VoiceEvalLab.app`. **Atualizador automático em 1 clique preserva modelos locais e histórico.**

<br />

<img src="../../docs/images/en/01_compare_overview.png" width="100%" alt="Visão Geral Voice Eval Lab" />

</div>

---

## 1. Destaques Principais

- **🎯 11 Motores Core Elite (~4,96 GB)**: `UTMOSv2`, `DistillMOS`, `SCOREQ`, `DNSMOS Pro`, `Qwen3-ASR 0.6B` unificado para 30+ idiomas, `ReDimNet2-B6` e `emotion2vec+` (**-58%** de disco), mais 3 especializados e 7 legados arquivados.
- **🛡️ 10 Guardas Psicoacústicos + Trava De-ID**: bloqueia áudio quase sem conversão (`G1 3.30 / G2 2.60`), alerta desequilíbrio de bitrate/taxa de amostragem e separa avaliação de **Fala vs Canto**.
- **🧠 ITU MUSHRA 0–100 e Auto-Evolução**: testes cegos desktop e H5 sem servidor com **Davidson Bradley-Terry Elo, Gwet's AC2 e Group-CV**.
- **⚡ Aceleração GPU / NPU / Apple Silicon (6–9×)**: CUDA + DirectML/NPU no Windows, MPS + CoreML ANE no macOS, cache SHA-256 (`0.0s`) e triagem `Fast 5 (~4s)`.

---

## 2. Início Rápido

- **Pacote Portátil (Recomendado)**: baixe o ZIP em **[GitHub Releases](https://github.com/hzqedison/voice-eval-lab/releases/latest)** e abra `VoiceEvalLab.exe` / `VoiceEvalLab.app`.
- **Via Código-Fonte**: `git clone https://github.com/hzqedison/voice-eval-lab.git` → `scripts/setup.ps1` (Windows) ou `bash scripts/setup_mac.sh` (macOS).

---

## 3. Evolução dos 21 Motores e Arquitetura em 3 Camadas (`11,84 GB → ~4,96 GB`)

```mermaid
flowchart LR
    L1["Legado ASR: FunASR / Whisper / SpeechBERT"] -->|"Unificado"| N1["Qwen3-ASR 0.6B (30+ idiomas)"]
    L2["Legado MOS: Meta Audiobox / NISQA-TTS"] -->|"Mais rápido"| N2["UTMOSv2 · DistillMOS · SCOREQ"]
    L3["Legado SV: WavLM-SV"] -->|"Anti-VoIP"| N3["ReDimNet2-B6 (2026) + CAM++"]
    L4["Legado Spoof: AI Authenticity"] -->|"ASVspoof 5"| N4["Spectra-AASIST3 (Specialty)"]
```

- **Core Elite (11 · padrão ON · ~4,96 GB)**: `UTMOSv2`, `DistillMOS`, `SCOREQ`, `NISQA v2`, `DNSMOS`, `DNSMOS Pro`, `SQUIM`, `Qwen3-ASR 0.6B`, `CAM++`, `ReDimNet2-B6`, `emotion2vec+`
- **Specialty (3 · sob demanda)**: `SingMOS-Pro`, `Singing Pitch`, `Spectra-AASIST3`
- **Archived Legacy (7 · ocultos por padrão)**: mantidos para replay histórico, com limpeza em 1 clique

---

## 4. Documentação

- [Arquitetura, CLI, Plugins e CI Gate](../ARCHITECTURE_AND_CLI.md)
- [Changelog](../CHANGELOG.md) · [Contribuir](../../.github/CONTRIBUTING.md) · [Licenças de Terceiros](../THIRD_PARTY_LICENSES.md) · [Licença MIT](../../LICENSE)
