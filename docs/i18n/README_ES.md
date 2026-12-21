<div align="center">

<img src="../../assets/voice_eval_lab.png" width="84" height="84" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**Estación Multi-Motor de Evaluación de Voz (VC/TTS) Alineada al Oído Humano y Autoevolutiva**

[简体中文](../../README.md) | [English](README_EN.md) | [日本語](README_JA.md) | [한국어](README_KO.md) | [Русский](README_RU.md) | [Português](README_PT.md) | **Español**

[![Version](https://img.shields.io/badge/Version-v0.67.2-4B6BFB?style=flat-square)](../CHANGELOG.md)
[![Live Web Demo](https://img.shields.io/badge/Web%20Studio-Live%20Demo-6366F1?style=flat-square)](https://hzqedison.github.io/voice-eval-lab/)
[![Download](https://img.shields.io/badge/Download-Windows%20%7C%20macOS%20Releases-0F9D58?style=flat-square)](https://github.com/hzqedison/voice-eval-lab/releases/latest)
[![Core Elite](https://img.shields.io/badge/Core%20Elite-11%20Models%20(~4.96GB)%20%C2%B7%2021%20Total-4B6BFB?style=flat-square)](#3-evolución-de-21-motores-y-arquitectura-en-3-niveles-1184-gb--496-gb)
[![License](https://img.shields.io/badge/License-MIT-5F6368?style=flat-square)](../../LICENSE)

<br />

> **⚡ Listo para Usar (Sin Git)**: descarga `Windows-Portable.zip` o `macOS.zip` desde **[GitHub Releases](https://github.com/hzqedison/voice-eval-lab/releases/latest)**, descomprime y abre `VoiceEvalLab.exe` / `VoiceEvalLab.app`. **Actualización automática en 1 clic preservando modelos e historial.**

<br />

<img src="../../docs/images/en/01_compare_overview.png" width="100%" alt="Vista General de Voice Eval Lab" />

<sub>▲ **Modo Pro (Predeterminado · Cloud Indigo)**: barra lateral Cloud Mist con cápsulas gradiente Indigo, selector instantáneo **⚡ Pro ↔ 🧭 Guided**, panel global de pesos y reglas, 11/11 motores listos, Δ frente a original, radar 4D y escucha `-22 dBFS`</sub>

</div>

---

## 1. Puntos Clave

- **🌐 Web Studio Sin Instalación (5 Pestañas, Paridad Total)**: servidor [scripts/web_app.py](../../scripts/web_app.py) (caché único `results/web_cache/`, cola GPU LAN) y [Demo Online](https://hzqedison.github.io/voice-eval-lab/) con **Laboratorio de Latencia WASAPI QPC aislado + captura Dual-Mic en navegador bajo HTTPS**, **protección anti-OOM en macOS Apple Silicon**, **enlaces directos (`#latency`)**, **calibración MUSHRA 2D** y **línea temporal DAW**.
- **🎨 Tema Dual Cloud Indigo / Obsidian Indigo y Transporte de Onda 96-bin**: alterna al instante entre **Cloud Indigo ↔ Obsidian Indigo**, usa la barra **96-bin + conmutador `A/B`** y exporta el **Certificado Acústico de Laboratorio**.
- **🔀 Barra Lateral Unificada (Pro ↔ Guided)**: cambia con transición suave (`340ms`) entre la estación de 6 pestañas (**⚡ Pro**) y el flujo guiado de 4 pasos (**🧭 Guided**) compartiendo la barra lateral unificada Cloud Mist.
- **🎯 11 Motores Core Elite (~4.96 GB)**: `UTMOSv2`, `DistillMOS`, `SCOREQ`, `DNSMOS Pro`, `Qwen3-ASR 0.6B` unificado para 30+ idiomas, `ReDimNet2-B6` y `emotion2vec+` (**-58%** en disco), más 3 especializados y 7 legados archivados.
- **🛡️ 15 Guardas Psicoacústicos (17 en Web) + Cuello de Botella + Límite De-ID**: evita falsas notas altas en passthrough (`G1 3.30 / G2 2.60`), **Praat `CPPS` (protege voz base y canto con música BGM)**, **bombeo 8–35 Hz**, **clipping digital**, **recortes VAD**, **penalización por cuello de botella (`bottleneck_drag`)**, alerta de bitrate y separación **Habla vs Canto**.
- **🧠 MUSHRA 2D, Estación Local MVC2 y Prueba Ciega Anónima con IA**: pruebas ciegas desktop/H5 (**Bradley-Terry Elo, Gwet's AC2, Group-CV**) junto a estación SQLite persistente ([scripts/local_run.py](../../scripts/local_run.py)), evaluación anónima ACP ([scripts/ai_listen.py](../../scripts/ai_listen.py)) y paquetes offline con CSP estricto ([listening.html](../../vc_eval/web/static/listening.html)).
- **⚡ Aceleración GPU / NPU / Apple Silicon y Guardia de VRAM**: CUDA + DirectML/NPU en Windows (**control de VRAM libre en vivo y liberación tras 60s en Web**), MPS + CoreML ANE en macOS, caché SHA-256 (`0.0s`), espectrograma `0–16 kHz A−B`, VoIP `libopus` (5%/10% pérdida), reanudación por checkpoint, Excel de 5 hojas y Holm-Bonferroni.

---

## 2. Recorrido Visual de Escritorio (11 Vistas)

<img src="../../docs/images/en/10_dark_obsidian.png" width="100%" alt="Acoustic Obsidian Dark Mode" />

<sub>▲ **Obsidian Indigo Dark + Transporte 96-bin y Certificado de Laboratorio**</sub>

<img src="../../docs/images/en/11_lab_certificate.png" width="100%" alt="Laboratory Acoustic Certificate" />

<br />

<img src="../../docs/images/en/08_guided_workflow.png" width="100%" alt="Guided Mode 4-Step Pipeline" />

<sub>▲ **🧭 Modo Guiado · Pipeline de 4 Pasos**: barra lateral unificada Cloud Mist con cápsula Indigo y progreso guiado para evaluaciones sin margen de error</sub>

<br />

<img src="../../docs/images/en/06_aurora_live_stage.png" width="100%" alt="AI Particle Ring Live Eval Stage" />

<sub>▲ **Consola Acústica AI Aurora**: anillo luminoso de partículas Indigo, panel de 3 métricas y chips de progreso por motor (`⚡ 0.0s` caché instantánea)</sub>

<details>
<summary><b>📸 Desplegar 6 Vistas Adicionales (Significancia en Lote / MUSHRA 2D / Mel 0–16 kHz / Línea Temporal DAW / Caché / Diagnóstico ASR)</b></summary>

<br />

**1. Benchmark por Lotes: Tarjeta KPI Integrada · Tabla sin Líneas Verticales · Significancia Holm-Bonferroni · Límite De-ID / S8 · Excel 5 Hojas**
<img src="../../docs/images/en/09_batch_significance.png" width="100%" alt="Batch Significance & Gates" />

**2. ITU-R BS.1534 MUSHRA Ortogonal 2D (Naturalidad vs Timbre) + Ancla de 7.0 kHz**
<img src="../../docs/images/en/07_mushra_blind.png" width="100%" alt="ITU MUSHRA 2D Orthogonal" />

**3. Espectrograma Mel 0–16 kHz y Mapa Residual `A − B` (Clic para Escuchar)**
<img src="../../docs/images/en/03_mel_spectrogram.png" width="100%" alt="Mel Spectrogram & Residual" />

**4. Línea Temporal DAW de 4 Pistas (Alineación 10ms · Bucle A-B · Salto a Anomalías)**
<img src="../../docs/images/en/02_timeline_debug.png" width="100%" alt="DAW Timeline Debug" />

**5. Caché de Modelos en 3 Niveles (11 Core / 3 Specialty / 7 Archived) y Centro de Actualización**
<img src="../../docs/images/en/05_model_cache.png" width="100%" alt="Model Cache Center" />

**6. 9 Métricas de Artefactos Acústicos y Diff ASR Palabra por Palabra**
<img src="../../docs/images/en/04_diagnostics_asr.png" width="100%" alt="ASR Diagnostics" />

</details>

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

## 4. Inicio Rápido y Documentación

- **Paquete Portátil (Recomendado)**: descarga el ZIP en **[GitHub Releases](https://github.com/hzqedison/voice-eval-lab/releases/latest)** y ejecuta `VoiceEvalLab.exe` / `VoiceEvalLab.app`.
- **Desde Código Fuente**: `git clone https://github.com/hzqedison/voice-eval-lab.git` → `scripts/setup.ps1` (Windows) o `bash scripts/setup_mac.sh` (macOS).
- [Arquitectura, CLI, Plugins y CI Gate](../ARCHITECTURE_AND_CLI.md) · [Historial de Cambios (CHANGELOG)](../CHANGELOG.md) · [Contribuir](../../.github/CONTRIBUTING.md) · [Licencias de Terceros](../THIRD_PARTY_LICENSES.md) · [Licencia MIT](../../LICENSE)
