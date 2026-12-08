<div align="center">

<img src="assets/voice_eval_lab.png" width="88" height="88" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**Estudio Modular Multimotor y Multilingüe de Evaluación Objetiva de Voz**  
*Diseñado para Voice Conversion (VC) en tiempo real, TTS y productos globales — alineando las métricas objetivas con el oído humano*

[简体中文](README.md) | [English](README_EN.md) | [日本語](README_JA.md) | [한국어](README_KO.md) | [Русский](README_RU.md) | [Português](README_PT.md) | **Español**

[![Version](https://img.shields.io/badge/Version-v0.19.0-1A73E8?style=flat-square)](CHANGELOG.md)
[![Engines](https://img.shields.io/badge/Open--Source%20Engines-13%20Models%20%C2%B7%209%20Orgs-1A73E8?style=flat-square)](#4-13-motores-open-source-integrados)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20(M1--M4%20%26%20Intel)-137333?style=flat-square)](#6-inicio-rápido-windows--macos)
[![Determinism](https://img.shields.io/badge/Reproducibility-0.0000%20Zero%20Drift-0F9D58?style=flat-square)](#2-por-qué-usar-voice-eval-lab)
[![License](https://img.shields.io/badge/License-MIT-5F6368?style=flat-square)](LICENSE)

<br />

<img src="docs/images/en/01_compare_overview.png" width="100%" alt="Vista General de Voice Eval Lab" />

<sub>▲ Estación de escritorio Google Material 3: selector de idioma UI en vivo (简体中文 / English / 日本語 / 한국어), columna Δ relativa a la voz original, tarjetas con recomendaciones de ajuste, radar de 4 ejes y reproductor Equal Loudness</sub>

</div>

---

## 1. Puntos Clave

- **13 Motores Open-Source de 9 Organizaciones**: integra modelos de UTokyo Sarulab, TU Berlin, Meta Research, Microsoft Research (DNSMOS & WavLM-SV), PyTorch, OpenAI, Alibaba DAMO, Sony/Surrey y MelodyMachine (Anti-Spoof) en 4 dimensiones equilibradas (Naturalidad, Acústica, Claridad y Estabilidad/Objetivo/Emoción).
- **Alineación Psicoacústica con el Oído Humano**:
  - **Compuerta de Voz Activa (25 ms)**: omite pausas iniciales y finales para evitar falsas caídas de MOS.
  - **Penalización del Peor 20% (`p20`)**: combina `0.78×media + 0.22×p20` en `UTMOSv2` y `SCOREQ` para detectar fallos metálicos breves.
  - **Ancho de Banda Real (98%) y Claridad `MidHNR`**: descubre "falsos 48 kHz" cortados sobre 3.7 kHz, entonación monótona (F0) y aire/soplo turbio en rejilla de 0.5 s.
  - **Línea Temporal DAW en Milisegundos (`MM:SS.mmm`) y Bucle A-B**: reproducción PCM exacta para MP3/M4A VBR sin desfase, **salto rápido entre anomalías (`[` / `]`)**, **bucle A-B por arrastre** y **cambio instantáneo de modelo sin perder el milisegundo actual (`1–9` / `Tab`)**.
  - **Columna `vs Ref Δ`, Ranura de Voz Objetivo y Diagnóstico Accionable**: añade una ranura opcional de **Voz de Referencia Objetivo** (evaluada por CAM++ y WavLM-SV), resalta regresiones (`Δ ≤ -0.35`), propone ajustes (trazas sintéticas AI, graves 60–300 Hz, F0 plano, agudos) y usa el ASR del audio original automáticamente si no se introduce texto manual.
- **Descarga Paralela en 3 Carriles & Paquete Offline**: selección de espejo por velocidad real (bloqueando bypass `hf_xet`), bypass automático de proxies caídos, log diagnóstico anonimizado y exportación/importación con `models_cache.zip`.

---

## 2. ¿Por qué usar Voice Eval Lab?

| Problema Común | Limitación de Scripts Clásicos | Solución de Voice Eval Lab |
| :--- | :--- | :--- |
| **Sesgo de un solo modelo** | Supresión de ruido agresiva suena sintética pero sube DNSMOS | **Validación cruzada de 13 motores en 4 grupos (incl. AI Auth & WavLM-SV)** |
| **Caídas por silencios** | Los silencios iniciales hunden la ventana mínima | **Compuerta de voz activa de 25 ms** |
| **Fallos ocultos en promedios** | Un fallo de 2 s desaparece en una media de 30 s | **Ponderación `p20` + salto a anomalías y bucle A-B** |
| **Sesgo de volumen** | El sistema con más dB parece mejor en pruebas ciegas | **Equal Loudness (`-22 dBFS`)** integrado + aviso `≥ 5 dB` |
| **ASR en idioma erróneo** | Usar ASR chino en audio español o inglés arruina el score | **Enrutamiento automático** (`FunASR` zh / `Whisper` 99 idiomas) |

```mermaid
flowchart LR
    A["Entrada de Audio\nOriginal / Candidatos VC / Lotes"] --> B["Decodificación & DSP Completo\nRMS Activo · Ruido · Banda 98% · F0"]
    B --> C{"Enrutador de Idioma\nzh / en / ru / pt / es / ja / ko / global"}
    C --> G1["G1 Naturalidad (30%)\nUTMOSv2 · NISQA-TTS · Audiobox · AI Auth · SCOREQ"]
    C --> G2["G2 Acústica (30%)\nNISQA v2 · DNSMOS · SQUIM"]
    C --> G3["G3 Claridad ASR (20%)\nFunASR (zh) · Whisper (99 Idiomas)"]
    C --> G4["G4 Estabilidad y Objetivo (20%)\nCAM++ · WavLM-SV · Prosodia F0 · emotion2vec+"]
    G1 & G2 & G3 & G4 --> D["Fusión Psicoacústica p20\nReproducibilidad 0.0000 y Acciones I+D"]
    D --> E["Resultados\nNotas S/A/B/C · Δ · Radar · Timeline DAW · Excel"]
```

---

## 3. Recorrido Visual

<img src="docs/images/en/02_timeline_debug.png" width="100%" alt="Curvas Temporales" />

<img src="docs/images/en/03_mel_spectrogram.png" width="100%" alt="Comparación Mel-Espectrograma" />

<img src="docs/images/en/04_diagnostics_asr.png" width="100%" alt="Diagnóstico y ASR" />

<img src="docs/images/en/05_model_cache.png" width="100%" alt="Caché de Modelos" />

---

## 4. 13 Motores Open-Source Integrados

| Grupo | Peso | Motores |
| :--- | :---: | :--- |
| **G1. Naturalidad** | **30%** | **UTMOSv2** (UTokyo) · **NISQA-TTS** (TUB) · **Meta Audiobox** (PQ/CE) · **AI Authenticity** (MelodyMachine) · **SCOREQ ONNX** (Sony/Surrey) |
| **G2. Acústica** | **30%** | **NISQA v2** · **Microsoft DNSMOS P.835** · **TorchAudio SQUIM** (PESQ/STOI/SI-SDR) |
| **G3. Claridad / ASR** | **20%** | **FunASR Paraformer-zh** (`zh` CER) · **OpenAI Whisper-small** (99 idiomas WER/CER) |
| **G4. Estabilidad y Objetivo** | **20%** | **CAM++ & Prosodia F0** (3D-Speaker) · **Microsoft WavLM-SV** (verificación multilingüe) · **emotion2vec+** (9 emociones universales) |

---

## 5. Perfiles de Idioma Soportados

| Perfil | Código | Motor ASR Activo | Métrica | Caso de Uso |
| :--- | :---: | :--- | :---: | :--- |
| **Chino** | `zh` | FunASR Paraformer-zh | **CER** | VC chino, streaming, TTS |
| **Inglés** | `en` | OpenAI Whisper-small | **WER** | VC global, doblaje y agentes |
| **Ruso** | `ru` | OpenAI Whisper-small | **WER** (`ё/е`) | Gaming VC en ruso/CIS |
| **Portugués (Brasil)** | `pt` | OpenAI Whisper-small | **WER** (NFC) | Gaming VC Brasil, GTA RP |
| **Español** | `es` | OpenAI Whisper-small | **WER** (NFC) | Gaming VC y TTS en español/LATAM |
| **Japonés** | `ja` | OpenAI Whisper-small | **CER** | VC japonés y VTubers |
| **Coreano** | `ko` | OpenAI Whisper-small | **CER** | VC coreano y TTS |
| **Global** | `global` | OpenAI Whisper-small | **WER / CER** | Clips multilingües (99 idiomas) |

---

## 6. Inicio Rápido (Windows & macOS)

```bash
git clone https://github.com/hzqedison/voice-eval-lab.git
cd voice-eval-lab
```

- **Windows**: doble clic en [`VoiceEvalLab.exe`](VoiceEvalLab.exe) o [`VoiceTestWizard.exe`](VoiceTestWizard.exe) (instala `.venv` automáticamente vía [`setup.ps1`](setup.ps1)).
- **macOS (M1–M4 / Intel)**: abre [`VoiceEvalLab.app`](VoiceEvalLab.app) o ejecuta `bash setup_mac.sh && open VoiceEvalLab.app`.

---

## 7. Caché Local, Plugins y CLI

Todos los pesos permanecen aislados en `models_cache/` y pueden compartirse mediante `models_cache.zip`. Añadir otro motor solo requiere 1 archivo en [`vc_eval/engines/`](vc_eval/engines/).

```bash
.venv/bin/python eval_vc.py --lang es compare cand.wav base.wav --source src.wav --names Cand Base
.venv/bin/python -m unittest discover -s tests -v
```

Licencia: **[MIT License](LICENSE)** · Créditos: **[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)** · Contribuir: **[CONTRIBUTING.md](CONTRIBUTING.md)**
