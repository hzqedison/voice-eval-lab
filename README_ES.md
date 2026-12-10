<div align="center">

<img src="assets/voice_eval_lab.png" width="88" height="88" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**La Estación Definitiva, Alineada con el Oído Humano y Autoevolutiva para Evaluación de Voz Open-Source**  
*Reúne los mejores benchmarks perceptivos del mundo para Voice Conversion (VC), TTS y productos globales — terminando con "nota alta en máquina, mal sonido al oído"*

[简体中文](README.md) | [English](README_EN.md) | [日本語](README_JA.md) | [한국어](README_KO.md) | [Русский](README_RU.md) | [Português](README_PT.md) | **Español**

[![Version](https://img.shields.io/badge/Version-v0.46.0-1A73E8?style=flat-square)](CHANGELOG.md)
[![Engines](https://img.shields.io/badge/Core%20Elite-11%20Models%20(~4.96GB)%20%C2%B7%2021%20Total-1A73E8?style=flat-square)](#4-18-motores-open-source-integrados)
[![Human Alignment](https://img.shields.io/badge/Human%20Alignment-ITU%20MUSHRA%20%2B%20Self--Evolving-0F9D58?style=flat-square)](#1-por-qué-lidera-la-evaluación-de-voz)
[![Speed](https://img.shields.io/badge/Speed-Fast%205%20(~4s)%20%7C%20Hash%20Cache%200.0s-6366F1?style=flat-square)](#1-por-qué-lidera-la-evaluación-de-voz)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20(M1--M4%20%26%20Intel)-137333?style=flat-square)](#6-inicio-rápido-windows--macos)
[![License](https://img.shields.io/badge/License-MIT-5F6368?style=flat-square)](LICENSE)

<br />

<img src="docs/images/en/01_compare_overview.png" width="100%" alt="Vista General de Voice Eval Lab" />

<sub>▲ Estación desktop Google Material 3: cápsula global de pesos y reglas arriba a la derecha, 18/18 modelos listos, 4 idiomas de interfaz, delta Δ, recomendaciones I+D, radar de 4 ejes y Equal Loudness</sub>

</div>

---

## 1. Por qué lidera la evaluación de voz

- **21 Motores Open-Source de 15 Organizaciones**: UTokyo (UTMOSv2), Microsoft (DistillMOS / DNSMOS / WavLM-SV), TU Berlin (NISQA), Meta (Audiobox), KTH (DNSMOS Pro), CMU VERSA (SpeechBERTScore), **PalabraAI/WeSpeaker (2026 ReDimNet2-B6 ONNX)**, **Alibaba Qwen (2026 Qwen3-ASR 0.6B)**, **Lab260 (2026 Spectra-AASIST3 ONNX)**, PyTorch (SQUIM), OpenAI (Whisper), Alibaba DAMO, Sony/Surrey (SCOREQ), South-Twilight (SingMOS-Pro) y MelodyMachine.
- **Autoevolución Alineada al Oído Humano (ITU-R BS.1534 MUSHRA + Bradley-Terry Elo)**: pruebas ciegas **MUSHRA 0–100** de escritorio y web sin servidor (ancla oculta 3.5 kHz + filtrado ITU), banco persistente de votos, correlación **SRCC / Kendall τ** y promoción automática por **CV Gate** + 4 plantillas globales (Gaming US/EU, VTuber JP/KR, Voice Room CN, Mobile VoIP SEA).
- **10 Guardas Psicoacústicas de Veto + Puerta Anti-Fuga De-ID + Equidad de Entrada**: tope duro contra fuga de voz original (`G1 3.30 / G2 2.60`, modo `mild_beautify`), timbre metálico, zumbido de vocoder, saltos F0, formantes cruzados, clics 2 ms, corte de agudos, MidHNR, aire turbio, caídas `p20`, topes de penalización configurables, alerta de bitrate/SR desigual, estrés `S8_noise_only` y **Wilcoxon pareado + Fleiss' Kappa**.
- **Arquitectura de Velocidad en 4 Niveles & Consola AI Aurora**: arranque `< 0.5 s`, caché VRAM LRU (`2x+`, deriva `0.0000`), caché SHA-256 (`0.0 s` al instante), paralelismo CUDA/CPU, preset **`Fast 5 (~4 s)`** y panel animado **AI Aurora** con los 18 motores en vivo.
- **Timeline DAW, Asistente en 4 Pasos, VoIP Opus Real & CI Gate**: 14 perfiles de idioma + guiones de estrés **S1–S7**, simulación real `libopus` (Discord 32k/64k, Game VoIP 24k, Live 48k), tendencias por muestra y compuerta de regresión para CI.

---

## 2. ¿Por qué usar Voice Eval Lab?

| Problema | Limitación Tradicional | Solución Voice Eval Lab |
| :--- | :--- | :--- |
| **Sesgo de un solo modelo** | Supresión agresiva suena robótica pero sube el puntaje | **18 motores + 9 reglas perceptivas de veto** |
| **Desfase con oyentes reales** | Pesos fijos ignoran gustos regionales o de gaming/VTuber | **ITU MUSHRA + Elo autoevolutivo + 4 perfiles globales** |
| **Ejecución lenta y ansiedad** | 18 modelos en serie tardan y parecen congelados | **Caché VRAM + Hash `0.0 s` + Paralelo CPU/GPU + AI Aurora** |

---

## 3. Recorrido Visual

<img src="docs/images/en/06_aurora_live_stage.png" width="100%" alt="Consola AI Aurora en Vivo" />
<img src="docs/images/en/02_timeline_debug.png" width="100%" alt="Curvas Temporales DAW" />
<img src="docs/images/en/03_mel_spectrogram.png" width="100%" alt="Mel-Espectrograma" />
<img src="docs/images/en/04_diagnostics_asr.png" width="100%" alt="Diagnóstico y ASR" />
<img src="docs/images/en/07_mushra_blind.png" width="100%" alt="ITU MUSHRA 0-100" />
<img src="docs/images/en/05_model_cache.png" width="100%" alt="Caché de 18 Modelos" />

---

## 4. 18 Motores Open-Source Integrados

| Grupo | Peso (Habla / Canto) | Motores (12 Organizaciones · 18 Modelos) |
| :--- | :---: | :--- |
| **G1. Naturalidad** | **30% / 35%** | **UTMOSv2** · **Microsoft DistillMOS v7** · **SingMOS-Pro** (🎤) · **NISQA-TTS** · **Meta Audiobox** · **AI Anti-Spoof** · **SCOREQ ONNX** |
| **G2. Acústica** | **30% / 25%** | **NISQA v2** · **Microsoft DNSMOS P.835** · **DNSMOS Pro** (KTH) · **TorchAudio SQUIM** |
| **G3. Claridad ASR** | **20% / 10%** | **FunASR Paraformer-zh** · **OpenAI Whisper** (`small` / `large-v3-turbo`) · **SpeechBERTScore** (CMU VERSA) + 40% claridad acústica |
| **G4. Estabilidad y Emoción** | **20% / 30%** | **CAM++ & F0** · **Microsoft WavLM-SV** · **emotion2vec+** · **Pitch de Canto** (🎤 65–1100 Hz) |

---

## 5. 14 Idiomas Globales & Simulación VoIP Opus

Perfiles nativos `zh / en / ja / ko / ru / pt / es / fr / de / id / vi / th / ar / global`, pruebas de estrés **S1–S7** y simulación real **PyAV `libopus`** (Discord / Game VoIP / Live).

---

## 6. Inicio Rápido (Windows & macOS)

```bash
git clone https://github.com/hzqedison/voice-eval-lab.git
cd voice-eval-lab
```

- **Windows**: doble clic en [`VoiceEvalLab.exe`](VoiceEvalLab.exe) o [`VoiceTestWizard.exe`](VoiceTestWizard.exe).
- **macOS (M1–M4 / Intel)**: abre [`VoiceEvalLab.app`](VoiceEvalLab.app) o ejecuta `bash setup_mac.sh && open VoiceEvalLab.app`.

```bash
.venv/bin/python eval_vc.py --lang es --voip discord_32k compare ours.mp3 comp.mp3 --source src.wav --names Nuestro Rival
.venv/bin/python eval_vc.py ci-gate --baseline results/history/run_old.json --current results/history/run_new.json --max-drop 0.05
.venv/bin/python -m unittest discover -s tests -v
```

Licencia: **[MIT License](LICENSE)** ｜ Licencias de terceros: **[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)**
