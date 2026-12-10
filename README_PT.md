<div align="center">

<img src="assets/voice_eval_lab.png" width="88" height="88" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**A Estação Definitiva, Alinhada ao Ouvido Humano e Auto-Evolutiva de Avaliação de Voz Open-Source**  
*Reunindo os maiores benchmarks perceptivos do mundo para Voice Conversion (VC), TTS e produtos globais — acabando com "nota alta na máquina, ruim no ouvido"*

[简体中文](README.md) | [English](README_EN.md) | [日本語](README_JA.md) | [한국어](README_KO.md) | [Русский](README_RU.md) | **Português** | [Español](README_ES.md)

[![Version](https://img.shields.io/badge/Version-v0.47.0-1A73E8?style=flat-square)](CHANGELOG.md)
[![Engines](https://img.shields.io/badge/Core%20Elite-11%20Models%20(~4.96GB)%20%C2%B7%2021%20Total-1A73E8?style=flat-square)](#4-18-motores-open-source-integrados)
[![Human Alignment](https://img.shields.io/badge/Human%20Alignment-ITU%20MUSHRA%20%2B%20Self--Evolving-0F9D58?style=flat-square)](#1-por-que-é-referência-em-avaliação-de-voz)
[![Speed](https://img.shields.io/badge/Speed-Fast%205%20(~4s)%20%7C%20Hash%20Cache%200.0s-6366F1?style=flat-square)](#1-por-que-é-referência-em-avaliação-de-voz)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20(M1--M4%20%26%20Intel)-137333?style=flat-square)](#6-início-rápido-windows--macos)
[![License](https://img.shields.io/badge/License-MIT-5F6368?style=flat-square)](LICENSE)

<br />

<img src="docs/images/en/01_compare_overview.png" width="100%" alt="Visão Geral Voice Eval Lab" />

<sub>▲ Estação desktop Google Material 3: pílula global de pesos e regras no topo direito, 18/18 modelos prontos, 4 idiomas de UI, delta relativo Δ, recomendações priorizadas, radar de 4 eixos e Equal Loudness</sub>

</div>

---

## 1. Por que é referência em avaliação de voz

- **21 Motores Open-Source de 15 Organizações**: UTokyo (UTMOSv2), Microsoft (DistillMOS / DNSMOS / WavLM-SV), TU Berlin (NISQA), Meta (Audiobox), KTH (DNSMOS Pro), CMU VERSA (SpeechBERTScore), **PalabraAI/WeSpeaker (2026 ReDimNet2-B6 ONNX)**, **Alibaba Qwen (2026 Qwen3-ASR 0.6B)**, **Lab260 (2026 Spectra-AASIST3 ONNX)**, PyTorch (SQUIM), OpenAI (Whisper), Alibaba DAMO, Sony/Surrey (SCOREQ), South-Twilight (SingMOS-Pro) e MelodyMachine.
- **Auto-Evolução Alinhada ao Ouvido Humano (ITU-R BS.1534 MUSHRA + Bradley-Terry Elo)**: testes cegos **MUSHRA 0–100** desktop e web sem servidor (âncora oculta 3.5 kHz + triagem ITU), banco persistente de votos, correlação **SRCC / Kendall τ** e promoção automática via **CV Gate** + 4 presets globais (Gaming US/EU, VTuber JP/KR, Voice Room CN, Mobile VoIP SEA).
- **10 Guardas Psicoacústicas "Veto" + Porta Anti-Vazamento De-ID + Equidade de Entrada**: teto rígido anti-vazamento (`G1 3.30 / G2 2.60`, modo `mild_beautify`), brilho metálico, zumbido de vocoder, saltos F0, formantes cruzados, cliques 2 ms, corte de agudos, MidHNR, sopro turvo, quedas `p20`, teto configurável de penalidades, alerta de bitrate/SR desigual, estresse `S8_noise_only` e **Wilcoxon pareado + Fleiss' Kappa**.
- **Arquitetura de Velocidade em 4 Níveis & Console AI Aurora**: início `< 0.5 s`, cache residente VRAM LRU (`2x+`, drift `0.0000`), cache SHA-256 (`0.0 s` instantâneo), paralelo CUDA/CPU, preset **`Fast 5 (~4 s)`** e painel animado **AI Aurora** com 18 chips em tempo real.
- **Timeline DAW, Assistente em 4 Passos, VoIP Opus Real & CI Gate**: 14 perfis globais de idioma + roteiros de estresse **S1–S7**, simulação real `libopus` (Discord 32k/64k, Game VoIP 24k, Live 48k), tendência por amostra e portão de regressão para CI.

---

## 2. Por que usar o Voice Eval Lab?

| Desafio | Limitação Comum | Solução Voice Eval Lab |
| :--- | :--- | :--- |
| **Viés de métrica única** | Redução agressiva de ruído soa robótica mas pontua alto | **18 motores + 9 guardas perceptivas de veto** |
| **Desalinhamento humano** | Pesos fixos não refletem jogadores ou criadores reais | **ITU MUSHRA + Elo auto-evolutivo + 4 presets regionais** |
| **Lentidão & ansiedade** | 18 modelos em série travam e parecem congelados | **Cache VRAM + Hash `0.0 s` + Paralelo CPU/GPU + AI Aurora** |

---

## 3. Tour Visual pelo Estúdio

<img src="docs/images/en/06_aurora_live_stage.png" width="100%" alt="Console AI Aurora ao Vivo" />
<img src="docs/images/en/02_timeline_debug.png" width="100%" alt="Curvas Temporais DAW" />
<img src="docs/images/en/03_mel_spectrogram.png" width="100%" alt="Mel-Espectrograma" />
<img src="docs/images/en/04_diagnostics_asr.png" width="100%" alt="Diagnóstico e ASR" />
<img src="docs/images/en/07_mushra_blind.png" width="100%" alt="ITU MUSHRA 0-100" />
<img src="docs/images/en/05_model_cache.png" width="100%" alt="Cache de 18 Modelos" />

---

## 4. 18 Motores Open-Source Integrados

| Grupo | Peso (Fala / Canto) | Modelos (12 Organizações · 18 Motores) |
| :--- | :---: | :--- |
| **G1. Naturalidade** | **30% / 35%** | **UTMOSv2** · **Microsoft DistillMOS v7** · **SingMOS-Pro** (🎤) · **NISQA-TTS** · **Meta Audiobox** · **AI Anti-Spoof** · **SCOREQ ONNX** |
| **G2. Acústica** | **30% / 25%** | **NISQA v2** · **Microsoft DNSMOS P.835** · **DNSMOS Pro** (KTH) · **TorchAudio SQUIM** |
| **G3. Clareza ASR** | **20% / 10%** | **FunASR Paraformer-zh** · **OpenAI Whisper** (`small` / `large-v3-turbo`) · **SpeechBERTScore** (CMU VERSA) + 40% clareza acústica |
| **G4. Estabilidade e Emoção** | **20% / 30%** | **CAM++ & F0** · **Microsoft WavLM-SV** · **emotion2vec+** · **Pitch de Canto** (🎤 65–1100 Hz) |

---

## 5. 14 Idiomas Globais & Simulação VoIP Opus

Suporte nativo a `zh / en / ja / ko / ru / pt / es / fr / de / id / vi / th / ar / global`, pacotes **S1–S7** e simulação real **PyAV `libopus`** (Discord / Game VoIP / Live).

---

## 6. Início Rápido (Windows & macOS)

```bash
git clone https://github.com/hzqedison/voice-eval-lab.git
cd voice-eval-lab
```

- **Windows**: clique duas vezes em [`VoiceEvalLab.exe`](VoiceEvalLab.exe) ou [`VoiceTestWizard.exe`](VoiceTestWizard.exe).
- **macOS (M1–M4 / Intel)**: abra [`VoiceEvalLab.app`](VoiceEvalLab.app) ou execute `bash setup_mac.sh && open VoiceEvalLab.app`.

```bash
.venv/bin/python eval_vc.py --lang pt --voip discord_32k compare ours.mp3 comp.mp3 --source src.wav --names Nosso Concorrente
.venv/bin/python eval_vc.py ci-gate --baseline results/history/run_old.json --current results/history/run_new.json --max-drop 0.05
.venv/bin/python -m unittest discover -s tests -v
```

Licença: **[MIT License](LICENSE)** ｜ Licenças de terceiros: **[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)**
