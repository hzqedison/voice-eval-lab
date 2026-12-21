<div align="center">

<img src="../../assets/voice_eval_lab.png" width="84" height="84" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**Estação Multi-Motor de Avaliação de Voz (VC/TTS) Alinhada ao Ouvido Humano e Auto-Evolutiva**

[简体中文](../../README.md) | [English](README_EN.md) | [日本語](README_JA.md) | [한국어](README_KO.md) | [Русский](README_RU.md) | **Português** | [Español](README_ES.md)

[![Version](https://img.shields.io/badge/Version-v0.67.2-4B6BFB?style=flat-square)](../CHANGELOG.md)
[![Live Web Demo](https://img.shields.io/badge/Web%20Studio-Live%20Demo-6366F1?style=flat-square)](https://hzqedison.github.io/voice-eval-lab/)
[![Download](https://img.shields.io/badge/Download-Windows%20%7C%20macOS%20Releases-0F9D58?style=flat-square)](https://github.com/hzqedison/voice-eval-lab/releases/latest)
[![Core Elite](https://img.shields.io/badge/Core%20Elite-11%20Models%20(~4.96GB)%20%C2%B7%2021%20Total-4B6BFB?style=flat-square)](#3-evolução-dos-21-motores-e-arquitetura-em-3-camadas-1184-gb--496-gb)
[![License](https://img.shields.io/badge/License-MIT-5F6368?style=flat-square)](../../LICENSE)

<br />

> **⚡ Pronto para Usar (Sem Git)**: baixe `Windows-Portable.zip` ou `macOS.zip` em **[GitHub Releases](https://github.com/hzqedison/voice-eval-lab/releases/latest)**, extraia e abra `VoiceEvalLab.exe` / `VoiceEvalLab.app`. **Atualizador automático em 1 clique preserva modelos locais e histórico.**

<br />

<img src="../../docs/images/en/01_compare_overview.png" width="100%" alt="Visão Geral Voice Eval Lab" />

<sub>▲ **Modo Pro (Padrão · Cloud Indigo)**: barra lateral Cloud Mist com pílulas gradiente Indigo, alternador **⚡ Pro ↔ 🧭 Guided** sem perda de estado, painel global de pesos e regras, 11/11 modelos prontos, Δ vs original, radar de 4 eixos e audição `-22 dBFS`</sub>

</div>

---

## 1. Destaques Principais

- **🌐 Web Studio Zero-Install (5 Abas, Paridade Total)**: servidor [scripts/web_app.py](../../scripts/web_app.py) (cache único `results/web_cache/`, fila GPU LAN) e [Demo Online](https://hzqedison.github.io/voice-eval-lab/) com **Laboratório de Latência WASAPI QPC isolado + captura Dual-Mic pura no navegador em HTTPS**, **proteção anti-OOM para macOS Apple Silicon**, **links diretos (`#latency`)**, **calibração MUSHRA 2D** e **linha do tempo DAW**.
- **🎨 Tema Duplo Cloud Indigo / Obsidian Indigo & Deck de Onda 96-bin**: alterne instantaneamente entre **Cloud Indigo (padrão) ↔ Obsidian Indigo**, use a barra **96-bin + botão `A/B`** e exporte o **Certificado Acústico de Laboratório**.
- **🔀 Barra Lateral Unificada (Pro ↔ Guided)**: alterne com transição suave (`340ms`) entre a bancada de 6 abas (**⚡ Pro**) e o fluxo guiado em 4 etapas (**🧭 Guided**) compartilhando a barra lateral Cloud Mist unificada.
- **🎯 11 Motores Core Elite (~4,96 GB)**: `UTMOSv2`, `DistillMOS`, `SCOREQ`, `DNSMOS Pro`, `Qwen3-ASR 0.6B` unificado para 30+ idiomas, `ReDimNet2-B6` e `emotion2vec+` (**-58%** de disco), mais 3 especializados e 7 legados arquivados.
- **🛡️ 15 Guardas Psicoacústicos (17 no Web) + Gargalo & Trava De-ID**: bloqueia áudio quase sem conversão (`G1 3.30 / G2 2.60`), **Praat `CPPS` (proteção da voz original e isenção BGM)**, **bombeamento 8–35 Hz**, **clipping digital**, **corte VAD**, **arrasto de gargalo (`bottleneck_drag`)**, alerta de bitrate e roteamento **Fala vs Canto**.
- **🧠 MUSHRA 2D, Bancada Local MVC2 e Teste Cego Anônimo com IA**: testes cegos desktop/H5 (**Bradley-Terry Elo, Gwet's AC2, Group-CV**) somados à bancada SQLite persistente ([scripts/local_run.py](../../scripts/local_run.py)), julgamento anônimo via ACP ([scripts/ai_listen.py](../../scripts/ai_listen.py)) e pacotes offline com CSP estrito ([listening.html](../../vc_eval/web/static/listening.html)).
- **⚡ Aceleração GPU / NPU / Apple Silicon & Proteção de VRAM**: CUDA + DirectML/NPU no Windows (**monitoramento ao vivo de VRAM livre & liberação em 60s no Web**), MPS + CoreML ANE no macOS, cache SHA-256 (`0.0s`), espectrograma `0–16 kHz A−B`, VoIP `libopus` (5%/10% perda), retomada por checkpoint, Excel de 5 abas e Holm-Bonferroni.

---

## 2. Tour Visual do Desktop (11 Telas)

<img src="../../docs/images/en/10_dark_obsidian.png" width="100%" alt="Acoustic Obsidian Dark Mode" />

<sub>▲ **Obsidian Indigo Dark + Barra de Onda 96-bin e Certificado de Laboratório**</sub>

<img src="../../docs/images/en/11_lab_certificate.png" width="100%" alt="Laboratory Acoustic Certificate" />

<br />

<img src="../../docs/images/en/08_guided_workflow.png" width="100%" alt="Guided Mode 4-Step Pipeline" />

<sub>▲ **🧭 Modo Guiado · Pipeline de 4 Etapas**: barra lateral Cloud Mist unificada com pílula Indigo + barra de progresso guiada para fluxos sem erro</sub>

<br />

<img src="../../docs/images/en/06_aurora_live_stage.png" width="100%" alt="AI Particle Energy Ring Live Eval Stage" />

<sub>▲ **Palco Acústico AI Particle Ring**: anel luminoso de partículas Indigo, deck branco tri-métrico e chips dos motores em execução paralela (`⚡ 0.0s` cache hit)</sub>

<details>
<summary><b>📸 Ver Mais 6 Telas (Significância em Lote / MUSHRA 2D / Mel 0–16 kHz / Linha do Tempo DAW / Cache / Diagnóstico ASR)</b></summary>

<br />

**1. Benchmark Multi-Produto: Card KPI Integrado · Tabela Sem Bordas Verticais · Significância Holm-Bonferroni · Trava De-ID / S8 · Excel 5 Abas**
<img src="../../docs/images/en/09_batch_significance.png" width="100%" alt="Batch Significance & Gates" />

**2. ITU-R BS.1534 MUSHRA Ortogonal 2D (Naturalidade vs Timbre) + Âncora 7,0 kHz**
<img src="../../docs/images/en/07_mushra_blind.png" width="100%" alt="ITU MUSHRA 2D Orthogonal" />

**3. Espectrograma Mel 0–16 kHz e Mapa Residual `A − B` (Clique para Ouvir)**
<img src="../../docs/images/en/03_mel_spectrogram.png" width="100%" alt="Mel Spectrogram & Residual" />

**4. Linha do Tempo DAW em 4 Faixas (Alinhamento 10ms · Loop A-B · Pulo de Anomalias)**
<img src="../../docs/images/en/02_timeline_debug.png" width="100%" alt="DAW Timeline Debug" />

**5. Cache de Modelos em 3 Camadas (11 Core / 3 Specialty / 7 Archived) & Auto-Updater**
<img src="../../docs/images/en/05_model_cache.png" width="100%" alt="Model Cache Center" />

**6. 9 Métricas de Artefatos Acústicos & Diff ASR Palavra por Palavra**
<img src="../../docs/images/en/04_diagnostics_asr.png" width="100%" alt="ASR Diagnostics" />

</details>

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

## 4. Início Rápido e Documentação

- **Pacote Portátil (Recomendado)**: baixe o ZIP em **[GitHub Releases](https://github.com/hzqedison/voice-eval-lab/releases/latest)** e abra `VoiceEvalLab.exe` / `VoiceEvalLab.app`.
- **Via Código-Fonte**: `git clone https://github.com/hzqedison/voice-eval-lab.git` → `scripts/setup.ps1` (Windows) ou `bash scripts/setup_mac.sh` (macOS).
- [Arquitetura, CLI, Plugins e CI Gate](../ARCHITECTURE_AND_CLI.md) · [Changelog](../CHANGELOG.md) · [Contribuir](../../.github/CONTRIBUTING.md) · [Licenças de Terceiros](../THIRD_PARTY_LICENSES.md) · [Licença MIT](../../LICENSE)
