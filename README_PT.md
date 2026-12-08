<div align="center">

<img src="assets/voice_eval_lab.png" width="88" height="88" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**Estúdio Modular Multi-Motor e Multilíngue de Avaliação Objetiva de Voz**  
*Criado para Voice Conversion (VC) em tempo real, TTS e produtos globais — alinhando métricas objetivas ao ouvido humano*

[简体中文](README.md) | [English](README_EN.md) | [日本語](README_JA.md) | [한국어](README_KO.md) | [Русский](README_RU.md) | **Português** | [Español](README_ES.md)

[![Version](https://img.shields.io/badge/Version-v0.27.0-1A73E8?style=flat-square)](CHANGELOG.md)
[![Engines](https://img.shields.io/badge/Open--Source%20Engines-13%20Models%20%C2%B7%209%20Orgs-1A73E8?style=flat-square)](#4-13-motores-open-source-integrados)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20(M1--M4%20%26%20Intel)-137333?style=flat-square)](#6-início-rápido-windows--macos)
[![Determinism](https://img.shields.io/badge/Reproducibility-0.0000%20Zero%20Drift-0F9D58?style=flat-square)](#2-por-que-usar-o-voice-eval-lab)
[![License](https://img.shields.io/badge/License-MIT-5F6368?style=flat-square)](LICENSE)

<br />

<img src="docs/images/en/01_compare_overview.png" width="100%" alt="Visão Geral Voice Eval Lab" />

<sub>▲ Estação desktop Google Material 3: troca dinâmica de idioma (简体中文 / English / 日本語 / 한국어), coluna relativa Δ contra o áudio original, recomendações priorizadas de ajuste, radar em 4 eixos e player com Equal Loudness</sub>

</div>

---

## 1. Principais Destaques

- **13 Motores Open-Source de 9 Organizações**: combina modelos da UTokyo Sarulab, TU Berlin, Meta Research, Microsoft Research (DNSMOS & WavLM-SV), PyTorch, OpenAI, Alibaba DAMO, Sony/Surrey e MelodyMachine (Anti-Spoof) em 4 grupos equilibrados (Naturalidade, Acústica, Inteligibilidade e Estabilidade/Alvo/Emoção).
- **Alinhamento Psicoacústico ao Ouvido Humano**:
  - **Filtro de Fala Ativa (25 ms)**: ignora silêncios iniciais/finais para não gerar quedas falsas de MOS.
  - **Penalidade dos Piores 20% (`p20`)**: combina `0.78×média + 0.22×p20` no `UTMOSv2` e `SCOREQ` para expor falhas breves de vocoder.
  - **Largura de Banda Real (98%) e Nitidez `MidHNR`**: detecta áudios "48 kHz falsos" cortados acima de 3.7 kHz, fala robótica sem variação de F0 e respingos/sopro turvo a cada 0.5 s.
  - **Timeline Estilo DAW em Milissegundos (`MM:SS.mmm`) e Loop A-B**: player com cache PCM sem desvio para MP3/M4A VBR, **salto direto para anomalias (`[` / `]`)**, **seleção de loop A-B por arraste** e **troca instantânea entre modelos mantendo o timestamp (`1–9` / `Tab`)**.
  - **Delta Relativo (`vs Ref Δ`), Slot de Voz Alvo e Sugestões Acionáveis**: suporta **Voz de Referência Alvo (opcional)** pontuada por CAM++ e WavLM-SV, destaca regressões (`Δ ≤ -0.35`), gera recomendações técnicas (traços sintéticos AI, graves 60–300 Hz, F0 achatado, agudos) e usa o ASR do original automaticamente quando nenhum texto manual é informado.
- **Sincronização Paralela em 3 Faixas & Pacote Offline**: benchmark real de espelhos (bloqueando bypass do `hf_xet`), bypass automático de proxy morto, log diagnóstico sanitizado e exportação/importação em 1 clique via `models_cache.zip`.

---

## 2. Por que usar o Voice Eval Lab?

| Desafio Comum | Limitação de Scripts Simples | Solução do Voice Eval Lab |
| :--- | :--- | :--- |
| **Viés de modelo único** | Redução agressiva de ruído soa artificial mas pontua alto no DNSMOS | **Validação cruzada de 13 motores em 4 dimensões (incl. AI Auth & WavLM-SV)** |
| **Quedas por silêncio** | Pausas no início/fim derrubam a janela mínima | **Gate de fala ativa de 25 ms** |
| **Falhas diluídas na média** | Um clique metálico de 2 s desaparece na média de 30 s | **Ponderação `p20` + salto para picos e loop A-B** |
| **Viés de volume no teste cego** | Amostra mais alta parece mais nítida ao ouvido | **Equal Loudness (`-22 dBFS`)** nativo + alerta `≥ 5 dB` |
| **ASR no idioma errado** | ASR chinês em áudio português ou inglês destrói o score | **Roteamento automático por perfil** (`FunASR` zh / `Whisper` 99 idiomas) |

```mermaid
flowchart LR
    A["Entrada de Áudio\nOriginal / Candidatos VC / Lote"] --> B["Decodificação & DSP Completo\nRMS Ativo · Ruído · Banda 98% · F0"]
    B --> C{"Roteador de Idioma\nzh / en / ru / pt / es / ja / ko / global"}
    C --> G1["G1 Naturalidade (30%)\nUTMOSv2 · NISQA-TTS · Audiobox · AI Auth · SCOREQ"]
    C --> G2["G2 Acústica (30%)\nNISQA v2 · DNSMOS · SQUIM"]
    C --> G3["G3 Clareza ASR (20%)\nFunASR (zh) · Whisper (99 Idiomas)"]
    C --> G4["G4 Estabilidade & Alvo (20%)\nCAM++ · WavLM-SV · Prosódia F0 · emotion2vec+"]
    G1 & G2 & G3 & G4 --> D["Fusão Psicoacústica p20\nReprodutibilidade 0.0000 & Ações R&D"]
    D --> E["Entregáveis\nNotas S/A/B/C · Δ · Radar · Timeline DAW · Excel"]
```

---

## 3. Tour Visual pelo Estúdio

<img src="docs/images/en/02_timeline_debug.png" width="100%" alt="Curvas Temporais" />

<img src="docs/images/en/03_mel_spectrogram.png" width="100%" alt="Comparação Mel-Espectrograma" />

<img src="docs/images/en/04_diagnostics_asr.png" width="100%" alt="Diagnóstico e ASR" />

<img src="docs/images/en/05_model_cache.png" width="100%" alt="Cache de Modelos" />

---

## 4. 13 Motores Open-Source Integrados

| Grupo | Peso | Modelos Integrados |
| :--- | :---: | :--- |
| **G1. Naturalidade** | **30%** | **UTMOSv2** (UTokyo) · **NISQA-TTS** (TUB) · **Meta Audiobox** (PQ/CE) · **AI Authenticity** (MelodyMachine) · **SCOREQ ONNX** (Sony/Surrey) |
| **G2. Acústica** | **30%** | **NISQA v2** · **Microsoft DNSMOS P.835** · **TorchAudio SQUIM** (PESQ/STOI/SI-SDR) |
| **G3. Clareza / ASR** | **20%** | **FunASR Paraformer-zh** (`zh` CER) · **OpenAI Whisper-small** (99 idiomas WER/CER) |
| **G4. Estabilidade & Alvo** | **20%** | **CAM++ & Prosódia F0** (3D-Speaker) · **Microsoft WavLM-SV** (locutor multilíngue) · **emotion2vec+** (9 emoções universais) |

---

## 5. Perfis de Idioma Suportados

| Perfil | Código | Motor ASR Ativo | Métrica | Aplicação |
| :--- | :---: | :--- | :---: | :--- |
| **Chinês** | `zh` | FunASR Paraformer-zh | **CER** | VC em chinês, streaming, TTS |
| **Inglês** | `en` | OpenAI Whisper-small | **WER** | VC global, dublagem e agentes de voz |
| **Russo** | `ru` | OpenAI Whisper-small | **WER** (`ё/е`) | Voice chat gamer CIS/Rússia |
| **Português (Brasil)** | `pt` | OpenAI Whisper-small | **WER** (NFC) | Gaming VC Brasil, GTA RP e entretenimento |
| **Espanhol** | `es` | OpenAI Whisper-small | **WER** (NFC) | VC e TTS para América Latina/Espanha |
| **Japonês** | `ja` | OpenAI Whisper-small | **CER** | VC japonês e VTubers |
| **Coreano** | `ko` | OpenAI Whisper-small | **CER** | VC coreano e TTS conversacional |
| **Global** | `global` | OpenAI Whisper-small | **WER / CER** | Clipes multilíngues (99 idiomas) |

---

## 6. Início Rápido (Windows & macOS)

```bash
git clone https://github.com/hzqedison/voice-eval-lab.git
cd voice-eval-lab
```

- **Windows**: clique duas vezes em [`VoiceEvalLab.exe`](VoiceEvalLab.exe) ou [`VoiceTestWizard.exe`](VoiceTestWizard.exe) (configura automaticamente o `.venv` via [`setup.ps1`](setup.ps1)).
- **macOS (M1–M4 / Intel)**: abra [`VoiceEvalLab.app`](VoiceEvalLab.app) ou execute `bash setup_mac.sh && open VoiceEvalLab.app`.

---

## 7. Cache Local, Plugins e CLI

Todos os pesos ficam isolados em `models_cache/` e podem ser compartilhados offline em `models_cache.zip`. Novos motores exigem apenas 1 arquivo em [`vc_eval/engines/`](vc_eval/engines/).

```bash
.venv/bin/python eval_vc.py --lang pt compare cand.wav base.wav --source src.wav --names Cand Base
.venv/bin/python -m unittest discover -s tests -v
```

Licença: **[MIT License](LICENSE)** · Atribuições: **[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)** · Contribuições: **[CONTRIBUTING.md](CONTRIBUTING.md)**
