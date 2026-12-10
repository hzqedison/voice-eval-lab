<div align="center">

<img src="assets/voice_eval_lab.png" width="88" height="88" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**인간의 귀와 완벽히 일치하고 스스로 진화하는 최강 오픈소스 멀티 엔진 음성 평가 스튜디오**  
*실시간 음성 변조(VC)·TTS·글로벌 보이스 제품을 위해 「기계 점수는 높지만 귀로 들으면 어색한」 한계를 끝냅니다*

[简体中文](README.md) | [English](README_EN.md) | [日本語](README_JA.md) | **한국어** | [Русский](README_RU.md) | [Português](README_PT.md) | [Español](README_ES.md)

[![Version](https://img.shields.io/badge/Version-v0.47.0-1A73E8?style=flat-square)](CHANGELOG.md)
[![Engines](https://img.shields.io/badge/Core%20Elite-11%20Models%20(~4.96GB)%20%C2%B7%2021%20Total-1A73E8?style=flat-square)](#4-내장-18개-오픈소스-평가-엔진)
[![Human Alignment](https://img.shields.io/badge/Human%20Alignment-ITU%20MUSHRA%20%2B%20Self--Evolving-0F9D58?style=flat-square)](#1-왜-업계-최정상급-음성-평가-워크스테이션인가)
[![Speed](https://img.shields.io/badge/Speed-Fast%205%20(~4s)%20%7C%20Hash%20Cache%200.0s-6366F1?style=flat-square)](#1-왜-업계-최정상급-음성-평가-워크스테이션인가)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20(M1--M4%20%26%20Intel)-137333?style=flat-square)](#6-빠른-시작-windows--macos)
[![License](https://img.shields.io/badge/License-MIT-5F6368?style=flat-square)](LICENSE)

<br />

<img src="docs/images/en/01_compare_overview.png" width="100%" alt="Voice Eval Lab 메인 비교 화면" />

<sub>▲ Google Material 3 데스크톱 스튜디오: 우측 상단 상시 표시 「글로벌 가중치·규칙 대시보드 알약」, 18/18 모델 준비 배지, 한국어 / English / 简体中文 / 日本語 실시간 전환, 원본 대비 Δ, 우선 튜닝 제안, 4축 레이더, 동일 음량 청취 지원</sub>

</div>

---

## 1. 왜 업계 최정상급 음성 평가 워크스테이션인가

- **15개 연구 기관 · 21개 오픈소스 엔진 교차 검증**: 도쿄대(UTMOSv2), Microsoft(DistillMOS / DNSMOS / WavLM-SV), 베를린공대(NISQA), Meta(Audiobox), KTH(DNSMOS Pro), CMU VERSA(SpeechBERTScore), **PalabraAI/WeSpeaker(2026 ReDimNet2-B6 ONNX)**, **Alibaba Qwen(2026 Qwen3-ASR 0.6B)**, **Lab260(2026 Spectra-AASIST3 ONNX)**, PyTorch(SQUIM), OpenAI(Whisper), 알리바바 DAMO(FunASR / CAM++ / emotion2vec+), Sony/Surrey(SCOREQ), South-Twilight(SingMOS-Pro), MelodyMachine 21개 엔진을 4개 축으로 통합합니다.
- **인간 청감 자가 진화 루프(ITU-R BS.1534 MUSHRA + Bradley-Terry Elo)**:
  - 데스크톱 & 서버리스 웹 **ITU MUSHRA 0–100 다중 자극 블라인드 평가**(3.5 kHz 숨김 저음질 앵커 + 평가자 스크리닝) 및 **A/B 블라인드 보정** 내장;
  - 청감 투표가 영구 뱅크에 누적되어 엔진별 **Spearman SRCC / Kendall τ** 와 **교차 검증 승격 게이트(CV Gate)** 로 가중치가 스스로 진화합니다. **한·일 VTuber / 북미·유럽 게이밍 / 중국 보이스룸 / 동남아 VoIP** 글로벌 프리셋 원클릭 전환 지원.
- **10종 심리음향 「거부권(Veto)」 + 원본 누출 하드 상한 + 입력 공정성 검증**: 원본 누출 하드 상한 게이트(`G1 3.30 / G2 2.60`, 미세 보정 면제 전환)·금속음·보코더 버즈·F0 옥타브 튐·포먼트 불일치·2ms 클릭·고역 컷오프·중역 HNR·습한 호흡·`p20` 급락 적발, 그룹 감점 상한·저음 남성 오탐 방지·저비트레이트/샘플레이트 경고·`S8_noise_only` 순수 소음 오발화 검사·**쌍대 Wilcoxon 검정 + Fleiss' Kappa** 지원.
- **4단계 초고속 아키텍처 & AI Aurora 실시간 음파 콘솔**: `< 0.5s` 지연 시작, **VRAM 상주 LRU 캐시(2배+ 가속 · 오차 `0.0000`)**, **SHA-256 해시 캐시(미변경 오디오 `0.0s` 통과)**, **CUDA/CPU 병렬 실행**, **`Fast 5 (~4s)` 초고속 선별**, 18개 엔진이 실시간 점등되는 **AI Aurora 실시간 평가 콘솔** 탑재.
- **DAW 4트랙 동축 타임라인 · 4단계 초보자 마법사 · 실제 Opus VoIP 시뮬레이션**: 10ms 발화 정렬, 빨간 `×` 호버 진단, 다중 가상 마이크 동시 녹음, **14개 글로벌 언어 + S1–S7 극한 스트레스 대본**, **PyAV `libopus` VoIP 압축**(Discord 32k/64k, 게임 24k, 라이브 48k), **단일 샘플별 버전 추세 그래프**, **CI 릴리스 회귀 게이트**를 모두 제공합니다.

---

## 2. 왜 Voice Eval Lab이 필요할까요?

| 기존 평가의 한계 | 일반 스크립트의 문제 | Voice Eval Lab의 해결책 |
| :--- | :--- | :--- |
| **단일 모델 과대평가** | 과도한 노이즈 제거로 금속음/먹먹함이 생겨도 높은 점수 | **18개 엔진 다각 검증 + 9종 청감 거부권 가드** |
| **실제 청취자와 괴리** | 고정 가중치는 게임·버튜버·보이스룸 취향을 반영 불가 | **ITU MUSHRA + Elo 자가 진화 가중치 + 4대 글로벌 프리셋** |
| **느린 실행 & 대기 불안** | 18개 모델 직렬 실행이 느리고 멈춘 것처럼 보임 | **VRAM 상주 + `0.0s` 해시 캐시 + CPU/GPU 병렬 + AI Aurora 콘솔** |

---

## 3. 데스크톱 스튜디오 화면 둘러보기

<img src="docs/images/en/06_aurora_live_stage.png" width="100%" alt="AI Aurora 실시간 평가 콘솔" />
<img src="docs/images/en/02_timeline_debug.png" width="100%" alt="시간축 디버그 곡선" />
<img src="docs/images/en/03_mel_spectrogram.png" width="100%" alt="멜 스펙트로그램 비교" />
<img src="docs/images/en/04_diagnostics_asr.png" width="100%" alt="진단 및 ASR 비교" />
<img src="docs/images/en/07_mushra_blind.png" width="100%" alt="ITU MUSHRA 0-100 블라인드 보정" />
<img src="docs/images/en/05_model_cache.png" width="100%" alt="18개 엔진 모델 캐시 관리" />

---

## 4. 내장 18개 오픈소스 평가 엔진

| 그룹 | 가중치 (말/노래) | 포함 엔진 (12개 기관 · 18개 모델) |
| :--- | :---: | :--- |
| **G1. 자연스러움·미학** | **30% / 35%** | **UTMOSv2** · **Microsoft DistillMOS v7** · **SingMOS-Pro** (🎤) · **NISQA-TTS** · **Meta Audiobox** · **AI 진위 판별** · **SCOREQ ONNX** |
| **G2. 음향·노이즈** | **30% / 25%** | **NISQA v2** · **Microsoft DNSMOS P.835** · **DNSMOS Pro** (KTH) · **TorchAudio SQUIM** |
| **G3. 명료도·ASR** | **20% / 10%** | **FunASR Paraformer-zh** · **OpenAI Whisper** (`small` / `large-v3-turbo`) · **SpeechBERTScore** (CMU VERSA) + 40% 음향 명료도 |
| **G4. 음색·음정·감정** | **20% / 30%** | **CAM++ & F0** · **Microsoft WavLM-SV** · **emotion2vec+** · **가창 광음역 피치** (🎤 65–1100 Hz) |

---

## 5. 글로벌 14개 언어 & 실제 VoIP 압축 테스트

`zh / en / ja / ko / ru / pt / es / fr / de / id / vi / th / ar / global` 14개 프로필과 **S1–S7 스트레스 대본**, PyAV `libopus` 기반 Discord/게임/라이브 압축 시뮬레이션 지원.

---

## 6. 빠른 시작 (Windows & macOS)

```bash
git clone https://github.com/hzqedison/voice-eval-lab.git
cd voice-eval-lab
```

- **Windows**: [`VoiceEvalLab.exe`](VoiceEvalLab.exe) 또는 [`VoiceTestWizard.exe`](VoiceTestWizard.exe) 더블 클릭.
- **macOS (M1–M4 / Intel)**: [`VoiceEvalLab.app`](VoiceEvalLab.app) 실행 (또는 `bash setup_mac.sh && open VoiceEvalLab.app`).

```bash
.venv/bin/python eval_vc.py --lang ko --voip discord_32k compare ours.mp3 comp.mp3 --source src.wav --names 자사 경쟁사
.venv/bin/python eval_vc.py ci-gate --baseline results/history/run_old.json --current results/history/run_new.json --max-drop 0.05
.venv/bin/python -m unittest discover -s tests -v
```

라이선스: **[MIT License](LICENSE)** ｜ 서드파티 엔진 목록: **[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)**
