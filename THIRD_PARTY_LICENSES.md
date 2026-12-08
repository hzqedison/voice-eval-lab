# Third-Party Open-Source Projects & Licenses

Voice Eval Lab integrates **13 independent open-source models from 9 organizations** (no third-party model weights are redistributed inside this Git repository; all weights are downloaded locally into `models_cache/` at runtime or setup).

| # | Engine | Organization / Upstream Project | License | Language Scope |
| :---: | :--- | :--- | :--- | :--- |
| 1 | **UTMOSv2** | University of Tokyo Sarulab — `https://github.com/sarulab-speech/UTMOSv2` | Apache-2.0 | Multilingual (EN/ZH/JA strong) |
| 2 | **NISQA v2** | TU Berlin — `https://github.com/gabrielmittag/NISQA` | MIT | Language-independent |
| 3 | **NISQA-TTS** | TU Berlin — `https://github.com/gabrielmittag/NISQA` | MIT | Multilingual (EN strong) |
| 4 | **Meta Audiobox-Aesthetics** | Meta Research — `https://github.com/facebookresearch/audiobox-aesthetics` | CC-BY-NC-4.0 / Research License (check upstream for commercial use) | Global |
| 5 | **AI Authenticity (Deepfake Detection V2)** | MelodyMachine — `https://huggingface.co/MelodyMachine/Deepfake-audio-detection-V2` | Open-Source (see upstream HuggingFace model card) | Global |
| 6 | **SCOREQ** | Sony / Univ. of Surrey (NeurIPS) — `https://github.com/santi-pdp/scoreq` (ONNX mirror: `vkuzgn/SCOREQ`) | MIT | Global |
| 7 | **DNSMOS P.835** | Microsoft Research — `https://github.com/microsoft/DNS-Challenge` | CC-BY-4.0 / MIT | Language-independent |
| 8 | **TorchAudio SQUIM** | PyTorch / Meta — `https://github.com/pytorch/audio` | BSD-2-Clause | Language-independent |
| 9 | **FunASR SeACo-Paraformer-zh** | Alibaba DAMO Academy — `https://github.com/modelscope/FunASR` | MIT | Chinese (`zh`) |
| 10 | **OpenAI Whisper (`whisper-small`)** | OpenAI — `https://github.com/openai/whisper` / `openai/whisper-small` | MIT | 99 languages (Global / Overseas) |
| 11 | **FunASR CAM++ (3D-Speaker)** | Alibaba DAMO Academy — `https://github.com/modelscope/3D-Speaker` | Apache-2.0 | General (Chinese-weighted speaker corpus) |
| 12 | **Microsoft WavLM-Base-Plus-SV** | Microsoft Research — `https://huggingface.co/microsoft/wavlm-base-plus-sv` | MIT / Microsoft Attribution | Global (Multilingual Speaker Verification) |
| 13 | **emotion2vec+** | USTC / Alibaba DAMO — `https://github.com/ddlBoJack/emotion2vec` | MIT | Multilingual emotion (9 classes) |

## Core Runtime Libraries
- **PySide6 (Qt for Python)**: LGPL-3.0
- **PyAV (FFmpeg bindings)**: BSD-3-Clause
- **librosa / numpy / scipy / pandas / matplotlib / onnxruntime / transformers**: Permissive OSI licenses (ISC / BSD / MIT / Apache-2.0)

> Please verify upstream model licenses (in particular Meta Audiobox-Aesthetics) before deploying weights inside commercial SaaS or redistribution pipelines.
