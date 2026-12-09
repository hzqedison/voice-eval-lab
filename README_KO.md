<div align="center">

<img src="assets/voice_eval_lab.png" width="88" height="88" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**플러그인 기반 멀티 엔진 · 다국어 음성 품질 객관 평가 스튜디오**  
*실시간 음성 변조(VC), TTS 및 글로벌 음성 제품을 위해 객관 점수를 실제 사람의 귀에 맞춥니다*

[简体中文](README.md) | [English](README_EN.md) | [日本語](README_JA.md) | **한국어** | [Русский](README_RU.md) | [Português](README_PT.md) | [Español](README_ES.md)

[![Version](https://img.shields.io/badge/Version-v0.37.0-1A73E8?style=flat-square)](CHANGELOG.md)
[![Engines](https://img.shields.io/badge/Open--Source%20Engines-13%20Models%20%C2%B7%209%20Orgs-1A73E8?style=flat-square)](#4-내장-13개-오픈소스-평가-엔진)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20(M1--M4%20%26%20Intel)-137333?style=flat-square)](#6-빠른-시작-windows--macos)
[![Determinism](https://img.shields.io/badge/Reproducibility-0.0000%20Zero%20Drift-0F9D58?style=flat-square)](#2-왜-voice-eval-lab이-필요할까요)
[![License](https://img.shields.io/badge/License-MIT-5F6368?style=flat-square)](LICENSE)

<br />

<img src="docs/images/en/01_compare_overview.png" width="100%" alt="Voice Eval Lab 메인 비교 화면" />

<sub>▲ Google Material 3 데스크톱 워크벤치: 简体中文 / English / 日本語 / 한국어 실시간 UI 전환, 원본 대비 Δ 편차 열, 우선 튜닝 제안 카드, 4축 역량 레이더, 동일 음량 청취 및 AI 디버그 로그 원클릭 복사 지원</sub>

</div>

---

## 1. 핵심 기능

- **9개 기관 · 13개 오픈소스 엔진 교차 검증**: 도쿄대(UTMOSv2), 베를린공대(NISQA), Meta Audiobox, Sony/Surrey(SCOREQ), MelodyMachine(AI 진위 판별), Microsoft DNSMOS & WavLM-SV, TorchAudio SQUIM, OpenAI Whisper, 알리바바 DAMO(FunASR/CAM++/emotion2vec+) 모델을 4개 그룹으로 통합해 단일 모델 편향을 제거합니다.
- **사람의 청각에 맞춘 심리음향 정밀 평가**:
  - **유효 발화 프레임 게이트**: 25 ms 활성 음성 감지로 앞뒤 묵음 구간의 왜곡된 점수 하락을 방지합니다.
  - **하위 20% 테일 페널티(`p20`)**: 평균 점수에 가려지는 순간적인 기계음·깨짐을 즉각 반영합니다.
  - **98% 유효 대역폭 · F0 억양 · 0.5초 명료도(`MidHNR`)**: 가짜 48kHz 뭉개짐과 탁한 호흡 노이즈를 0.5초 단위로 추적합니다.
  - **DAW급 밀리초 동기화 및 현 위치 A/B 전환**: 하단 플레이어(`MM:SS.mmm`, VBR MP3/M4A 자동 PCM 캐시)와 3트랙 곡선이 1:1 동기화되며, **이상 구간 점프(`[`, `]`)**, **드래그 A-B 루프 반복**, **`1–9` / `Tab` 모델 즉시 전환**을 지원합니다.
  - **기준 대비 Δ · 목표 화자 참조 슬롯 & R&D 튜닝 가이드**: 선택형 **목표 화자 음색 참조** 슬롯(CAM++ / WavLM-SV 일치도)과 AI 합성음 탐지·저역 뭉침·F0 평탄화·대역폭 부족 등을 자동 진단하고, 참조 대본이 없어도 원본 음성의 ASR 전사를 자동 활용해 발음 오류율(CER/WER)을 계산합니다.
- **3레인 병렬 모델 다운로드 & 오프라인 팩**: 실시간 속도 측정 기반 미러 라우팅(`hf_xet` 우회 차단), 프라이버시 마스킹 다운로드 진단 로그, `models_cache.zip` 오프라인 내보내기/가져오기를 제공합니다.

---

## 2. 왜 Voice Eval Lab이 필요할까요?

| 기존 평가의 문제점 | 기존 스크립트의 한계 | Voice Eval Lab 해결 방식 |
| :--- | :--- | :--- |
| **단일 모델 과적합** | 과도한 노이즈 제거로 먹먹한 소리가 오히려 높은 점수를 받음 | **4개 영역 13개 엔진 다각 검증 (AI 진위 & WavLM-SV 포함)** |
| **묵음 구간 점수 급락** | 문장 앞뒤 정적이 슬라이딩 윈도우에 포함되어 최저점 발생 | **25 ms 활성 음성 프레임 게이트** 적용 |
| **순간 깨짐 평균 희석** | 30초 오디오 중 2초 깨짐이 전체 평균에 묻힘 | **`p20` 하위 구간 가중 + 이상 구간 점프/A-B 루프** |
| **블라인드 음량 편향** | 소리가 더 큰 샘플이 무의식중에 더 좋게 들림 | **동일 음량 청취(`-22 dBFS`)** 기본 제공 |
| **언어 불일치 ASR 오염** | 외국어 음성에 중국어 ASR 실행 시 엉뚱한 텍스트 출력 | **음성 언어 프로필 기반 ASR 자동 라우팅** |

```mermaid
flowchart LR
    A["오디오 입력\n원본 / 변조 후보 / 배치 폴더"] --> B["표준 디코딩 & DSP\n유효 음량 · 노이즈 · 98% 대역폭 · F0"]
    B --> C{"언어 프로필 라우터\nzh / en / ja / ko / ru / pt / es / global"}
    C --> G1["G1 자연스러움 (30%)\nUTMOSv2 · NISQA-TTS · Audiobox · AI진위 · SCOREQ"]
    C --> G2["G2 음향 품질 (30%)\nNISQA v2 · DNSMOS · SQUIM"]
    C --> G3["G3 명료도/ASR (20%)\nFunASR (zh) · Whisper (99개 언어)"]
    C --> G4["G4 음색/목표/감정 (20%)\nCAM++ · WavLM-SV · F0 운율 · emotion2vec+"]
    G1 & G2 & G3 & G4 --> D["심리음향 p20 융합\n0.0000 결정론적 점수 및 튜닝 제안"]
    D --> E["결과물\nS/A/B/C · 기준 대비 Δ · 레이더 · DAW 타임라인 · Excel"]
```

---

## 3. 데스크톱 스튜디오 화면 둘러보기

<img src="docs/images/en/02_timeline_debug.png" width="100%" alt="시간축 디버그 곡선" />

<img src="docs/images/en/03_mel_spectrogram.png" width="100%" alt="멜 스펙트로그램 비교" />

<img src="docs/images/en/04_diagnostics_asr.png" width="100%" alt="진단 및 ASR 비교" />

<img src="docs/images/en/05_model_cache.png" width="100%" alt="모델 캐시 및 버전 관리" />

---

## 4. 내장 13개 오픈소스 평가 엔진

| 그룹 | 가중치 | 포함 엔진 |
| :--- | :---: | :--- |
| **G1. 자연스러움** | **30%** | **UTMOSv2** (도쿄대) · **NISQA-TTS** (TUB) · **Meta Audiobox** (PQ/CE) · **AI 진위 감지** (MelodyMachine) · **SCOREQ ONNX** (Sony/Surrey) |
| **G2. 음향 복원** | **30%** | **NISQA v2** · **Microsoft DNSMOS P.835** · **TorchAudio SQUIM** (PESQ/STOI/SI-SDR) |
| **G3. 명료도/ASR** | **20%** | **FunASR Paraformer-zh** (`zh` CER) · **OpenAI Whisper-small** (99개 언어 WER/CER) |
| **G4. 안정성/목표/감정** | **20%** | **CAM++ & F0 운율** (3D-Speaker) · **Microsoft WavLM-SV** (글로벌 다국어 화자 검증) · **emotion2vec+** (9종 감정 보존) |

---

## 5. 지원 음성 언어 프로필

| 언어 프로필 | 코드 | 활성 ASR 엔진 | 지표 | 추천 용도 |
| :--- | :---: | :--- | :---: | :--- |
| **중국어** | `zh` | FunASR Paraformer-zh | **CER** | 중국어 실시간 VC 및 TTS |
| **영어** | `en` | OpenAI Whisper-small | **WER** | 글로벌 영어 VC, 더빙, 음성 에이전트 |
| **러시아어** | `ru` | OpenAI Whisper-small | **WER** | 러시아어권 게임 VC |
| **포르투갈어(브라질)** | `pt` | OpenAI Whisper-small | **WER** | 브라질 게임 보이스 채팅 |
| **스페인어** | `es` | OpenAI Whisper-small | **WER** | 라틴/스페인어 VC 및 TTS |
| **일본어** | `ja` | OpenAI Whisper-small | **CER** | 일본어 VC, 버튜버 음성 |
| **한국어** | `ko` | OpenAI Whisper-small | **CER** | 한국어 실시간 VC 및 TTS |
| **다국어/글로벌** | `global` | OpenAI Whisper-small | **WER / CER** | 99개 언어 혼합 평가 |

---

## 6. 빠른 시작 (Windows & macOS)

```bash
git clone https://github.com/hzqedison/voice-eval-lab.git
cd voice-eval-lab
```

- **Windows**: [`VoiceEvalLab.exe`](VoiceEvalLab.exe) 또는 4단계 테스트 마법사 [`VoiceTestWizard.exe`](VoiceTestWizard.exe) 더블 클릭(`.venv` 없을 시 [`setup.ps1`](setup.ps1) 자동 안내).
- **macOS (Apple Silicon M1–M4 / Intel)**: [`VoiceEvalLab.app`](VoiceEvalLab.app) 실행 또는 `bash setup_mac.sh && open VoiceEvalLab.app`.

---

## 7. 로컬 캐시 · 플러그인 확장 · CLI

모든 가중치는 프로젝트 폴더 내 `models_cache/`에만 격리 저장되며, **오프라인 팩 내보내기/가져오기**로 팀원 간 원클릭 복제가 가능합니다. 새 엔진은 [`vc_eval/engines/`](vc_eval/engines/)에 플러그인 1개만 추가하면 자동 등록됩니다.

```bash
.venv/bin/python eval_vc.py --lang ko compare cand.wav base.wav --source src.wav --names Cand Base
.venv/bin/python -m unittest discover -s tests -v
```

라이선스: **[MIT License](LICENSE)** · 출처: **[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)** · 기여 안내: **[CONTRIBUTING.md](CONTRIBUTING.md)**
