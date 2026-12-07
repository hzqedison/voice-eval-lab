# Third-Party Open-Source Licenses & Acknowledgements

`Voice Eval Lab` integrates and orchestrates the following open-source projects and pre-trained models (installed locally at setup time; weights are not bundled in this repository):

| Project / Model | Upstream Repository | License | Role in VC-Eval |
| :--- | :--- | :--- | :--- |
| **UTMOSv2** | https://github.com/sarulab-speech/UTMOSv2 | Apache-2.0 | Naturalness MOS prediction & timeline scoring |
| **NISQA v2 & NISQA-TTS** | https://github.com/gabrielmittag/NISQA | MIT | Multi-dimensional speech quality (`MOS/NOI/COL/DIS/LOUD`) & synthetic naturalness |
| **Meta Audiobox-Aesthetics** | https://github.com/facebookresearch/audiobox-aesthetics | CC-BY-NC-4.0 / Meta License | Production Quality (`PQ`) & Content Enjoyment (`CE`) aesthetic scoring (check upstream license for commercial redistribution) |
| **Microsoft DNSMOS P.835** | https://github.com/microsoft/DNS-Challenge | CC-BY-4.0 / MIT | Real-time speech (`SIG`), background (`BAK`) & overall (`OVR`) quality |
| **TorchAudio SQUIM** | https://github.com/pytorch/audio | BSD-2-Clause | Reference-free `PESQ`, `STOI`, and `SI-SDR` estimation |
| **FunASR (Paraformer-zh & CAM++)** | https://github.com/modelscope/FunASR | MIT | Chinese ASR intelligibility (`CER`), phoneme diff, and speaker verification embeddings |
| **PySide6 (Qt for Python)** | https://www.qt.io/qt-for-python | LGPL-3.0 | Native cross-platform desktop GUI |
| **PyAV / FFmpeg** | https://github.com/PyAV-Org/PyAV | BSD-3-Clause / LGPL | Full-fidelity deterministic audio decoding (avoids VBR MP3 truncation) |
| **librosa / SciPy / Matplotlib** | PyPI ecosystem | ISC / BSD | F0 pitch prosody correlation, Mel-spectrogram rendering, and weight calibration |

> **Note for commercial redistribution**: Model weights are downloaded locally by each user via `setup.ps1` / runtime caches and are NOT redistributed inside this repository. If you package weights into an offline distribution, please review each upstream model's license terms (especially Meta Audiobox-Aesthetics).
