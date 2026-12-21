# Third-Party Open-Source Projects & Licenses

Voice Eval Lab registers **22 independent open-source models & deterministic acoustic engines** across a slim 3-tier architecture (**11 Core Elite active by default + 4 Specialty add-ons + 7 Archived Legacy**, with no third-party weights redistributed in Git; all weights cache locally into `models_cache/`).

| # | Engine | Organization / Upstream Project | License | Language / Domain Scope |
| :---: | :--- | :--- | :--- | :--- |
| 1 | **UTMOSv2** | University of Tokyo Sarulab — `https://github.com/sarulab-speech/UTMOSv2` | Apache-2.0 | Multilingual (EN/ZH/JA strong) |
| 2 | **SingMOS-Pro** | South-Twilight / ICASSP VoiceMOS Singing — `https://github.com/South-Twilight/SingMOS` | Apache-2.0 / MIT | Singing / Cover Dedicated |
| 3 | **NISQA v2** | TU Berlin — `https://github.com/gabrielmittag/NISQA` | MIT | Language-independent |
| 4 | **Microsoft DistillMOS (v7)** | Microsoft Research — `https://github.com/microsoft/DistillMOS` (`distillmos`) | MIT | Global Multilingual MOS |
| 5 | **NISQA-TTS** | TU Berlin — `https://github.com/gabrielmittag/NISQA` | MIT | Multilingual (EN strong) |
| 6 | **Meta Audiobox-Aesthetics** | Meta Research — `https://github.com/facebookresearch/audiobox-aesthetics` | CC-BY-NC-4.0 / Research License (verify commercial terms) | Global |
| 7 | **AI Authenticity (Deepfake Detection V2)** | MelodyMachine — `https://huggingface.co/MelodyMachine/Deepfake-audio-detection-V2` | Open-Source (see upstream HuggingFace model card) | Global |
| 8 | **SCOREQ** | Sony / Univ. of Surrey (NeurIPS) — `https://github.com/santi-pdp/scoreq` (ONNX mirror: `vkuzgn/SCOREQ`) | MIT | Global |
| 9 | **DNSMOS P.835** | Microsoft Research — `https://github.com/microsoft/DNS-Challenge` | CC-BY-4.0 / MIT | Language-independent |
| 10 | **DNSMOS Pro** | KTH Royal Institute of Technology / Interspeech — `https://github.com/fcumlin/DNSMOSPro` | MIT | Global (Gaussian MOS + variance) |
| 11 | **TorchAudio SQUIM** | PyTorch / Meta — `https://github.com/pytorch/audio` | BSD-2-Clause | Language-independent |
| 12 | **FunASR SeACo-Paraformer-zh** | Alibaba DAMO Academy — `https://github.com/modelscope/FunASR` | MIT | Chinese (`zh`) |
| 13 | **OpenAI Whisper (`small` / `large-v3-turbo`)** | OpenAI — `https://github.com/openai/whisper` / HuggingFace `openai/whisper-*` | MIT | 99 languages (Global / Overseas) |
| 14 | **SpeechBERTScore (WavLM)** | CMU VERSA / WavLM SSL — `https://github.com/shinjiwlab/versa` | Apache-2.0 / MIT | Global SSL Articulation Fidelity |
| 15 | **FunASR CAM++ (3D-Speaker)** | Alibaba DAMO Academy — `https://github.com/modelscope/3D-Speaker` | Apache-2.0 | General (Chinese-weighted speaker corpus) |
| 16 | **Microsoft WavLM-Base-Plus-SV** | Microsoft Research — `https://huggingface.co/microsoft/wavlm-base-plus-sv` | MIT / Microsoft Attribution | Global Cross-Lingual Speaker Verification |
| 17 | **emotion2vec+** | USTC / Alibaba DAMO — `https://github.com/ddlBoJack/emotion2vec` | MIT | Multilingual emotion (9 classes) |
| 18 | **Singing Pitch Tracker (65–1100 Hz)** | Voice Eval Lab Built-In DSP (`librosa` pYIN / octave-aligned RPA & crack detector) | MIT | Singing / Cover Dedicated (Specialty) |
| 19 | **ReDimNet2-B6 (ONNX)** | PalabraAI / WeSpeaker (`soniqo/ReDimNet2-B6-ONNX-FP32` · `https://github.com/PalabraAI/ReDimNet2`) | Apache-2.0 | Global Compression-Robust Speaker Embedding (Core Elite) |
| 20 | **Qwen3-ASR 0.6B** | Alibaba Qwen Team (`https://huggingface.co/Qwen/Qwen3-ASR-0.6B-hf`) | Apache-2.0 | 30+ Global Languages + 22 Chinese Dialects Unified ASR (Core Elite) |
| 21 | **Spectra-AASIST3** | Lab260 (`https://huggingface.co/lab260/Spectra-AASIST3`) | Apache-2.0 / MIT | Global ASVspoof 5 Neural Vocoder & Diffusion Authenticity (Specialty) |
| 22 | **VoiceJudge (Chinese 5-Dim)** | ASLP-lab (`https://github.com/ASLP-lab/VoiceJudge`) + backbone `TencentGameMate/chinese-hubert-base` (`ASLP-lab/voicejudge-chinese-hubert-base`) | Apache-2.0 | Chinese / Cantonese 5-dim perceptual reward & pairwise/GRPO judge (Specialty) |

## Core Runtime Libraries
- **PySide6 (Qt for Python)**: LGPL-3.0
- **PyAV (FFmpeg / libopus bindings)**: BSD-3-Clause
- **PortAudio / sounddevice**: MIT
- **librosa / numpy / scipy / pandas / matplotlib / onnxruntime / transformers**: Permissive OSI licenses (ISC / BSD / MIT / Apache-2.0)

> Please verify upstream model licenses (in particular Meta Audiobox-Aesthetics) before deploying weights inside commercial SaaS or redistribution pipelines.
