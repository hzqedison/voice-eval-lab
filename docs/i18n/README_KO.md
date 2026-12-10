<div align="center">

<img src="../../assets/voice_eval_lab.png" width="84" height="84" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**인간의 귀와 일치하며 스스로 진화하는 멀티 엔진 음성 변조(VC)·음질 평가 스튜디오**  
*최신 오픈소스 모델, 심리음향 거부권 가드, ITU MUSHRA 맹검 자기 진화를 하나로 통합*

[简体中文](../../README.md) | [English](README_EN.md) | [日本語](README_JA.md) | **한국어** | [Русский](README_RU.md) | [Português](README_PT.md) | [Español](README_ES.md)

[![Version](https://img.shields.io/badge/Version-v0.51.0-1A73E8?style=flat-square)](../CHANGELOG.md)
[![Download](https://img.shields.io/badge/Download-Windows%20%7C%20macOS%20Releases-0F9D58?style=flat-square)](https://github.com/hzqedison/voice-eval-lab/releases/latest)
[![Core Elite](https://img.shields.io/badge/Core%20Elite-11%20Models%20(~4.96GB)%20%C2%B7%2021%20Total-1A73E8?style=flat-square)](#3-21개-엔진-세대-교체-및-3계층-슬림-구성-1184-gb--496-gb)
[![License](https://img.shields.io/badge/License-MIT-5F6368?style=flat-square)](../../LICENSE)

<br />

> **⚡ 바로 실행 (Git 불필요)**: **[GitHub Releases 최신판](https://github.com/hzqedison/voice-eval-lab/releases/latest)** 에서 `Windows-Portable.zip` 또는 `macOS.zip` 을 내려받아 압축 해제 후 `VoiceEvalLab.exe` / `VoiceEvalLab.app` 실행. **모델 캐시와 기록을 유지한 채 원클릭 자동 업데이트를 지원합니다.**

<br />

<img src="../../docs/images/en/01_compare_overview.png" width="100%" alt="Voice Eval Lab 메인 비교 화면" />

<sub>▲ Google Material 3 데스크톱 스튜디오: 글로벌 가중치·규칙 대시보드, 11/11 핵심 모델 준비 배지, 자동 업데이트 알림, 4개 언어 UI 전환, 원본 대비 Δ, 4축 레이더, 동일 음량 청취</sub>

</div>

---

## 1. 핵심 강점

- **🎯 핵심 11개 정예 엔진 (~4.96 GB)**: `UTMOSv2`·`DistillMOS`·`SCOREQ`·`DNSMOS Pro`·30+ 언어 통합 `Qwen3-ASR 0.6B`·`ReDimNet2-B6`·`emotion2vec+` 등 중복 없이 정선(기본 용량 **-58%**).
- **🛡️ 10가지 심리음향 거부권 & 원음 누설 하드 캡**: 변조 없이 높은 점수를 노리는 꼼수를 `G1 3.30 / G2 2.60` 으로 차단(미세 보정 모드 전환 지원). 입력 비트레이트 공정성 경고 및 말하기/가창 전용 도메인 라우팅 제공.
- **🧠 ITU MUSHRA 0–100 & 자기 진화 보정**: 데스크톱 및 서버리스 H5 맹검으로 **Davidson Bradley-Terry Elo · Gwet's AC2 · Group-CV** 기반 자동 가중치 진화(JP/KR VTuber 프리셋 포함).
- **⚡ GPU / NPU / Apple Silicon 6–9배 가속**: Windows CUDA + DirectML/NPU, macOS MPS + CoreML ANE NPU, SHA-256 `0.0s` 캐시 적중 및 `Fast 5 (~4초)` 초고속 스크리닝.

---

## 2. 빠른 시작

- **포터블 패키지 (권장)**: **[GitHub Releases](https://github.com/hzqedison/voice-eval-lab/releases/latest)** 에서 ZIP 다운로드 → 압축 해제 후 `VoiceEvalLab.exe` (Windows) 또는 `VoiceEvalLab.app` (macOS) 실행.
- **소스 코드 실행**:
```bash
git clone https://github.com/hzqedison/voice-eval-lab.git
cd voice-eval-lab
# Windows: powershell -ExecutionPolicy Bypass -File scripts/setup.ps1
# macOS  : bash scripts/setup_mac.sh
```

---

## 3. 21개 엔진 세대 교체 및 3계층 슬림 구성 (`11.84 GB → ~4.96 GB`)

```mermaid
flowchart LR
    L1["구버전 ASR: FunASR / Whisper / SpeechBERT"] -->|"통합·경량화"| N1["Qwen3-ASR 0.6B (30+ 언어)"]
    L2["구버전 MOS: Meta Audiobox / NISQA-TTS"] -->|"고속·고상관"| N2["UTMOSv2 · DistillMOS · SCOREQ"]
    L3["구버전 화자: WavLM-SV"] -->|"오탐 해소"| N3["ReDimNet2-B6 (2026) + CAM++"]
    L4["구버전 위변조: AI Authenticity"] -->|"ASVspoof 5"| N4["Spectra-AASIST3 (특화 확장)"]
```

- **핵심 정예 (11종 · 기본 켜짐 · ~4.96 GB)**: `UTMOSv2` / `DistillMOS` / `SCOREQ` / `NISQA v2` / `DNSMOS` / `DNSMOS Pro` / `SQUIM` / `Qwen3-ASR 0.6B` / `CAM++` / `ReDimNet2-B6` / `emotion2vec+`
- **특화 확장 (3종 · 선택)**: `SingMOS-Pro` / `가창 광역 음정` / `Spectra-AASIST3`
- **보관된 구버전 (7종 · 기본 꺼짐)**: 기록 재현용으로만 보존되며 기본 숨김 및 원클릭 캐시 정리 지원

---

## 4. 상세 문서

- [아키텍처 · CLI · 플러그인 확장 · CI 게이트](../ARCHITECTURE_AND_CLI.md)
- [변경 이력 (CHANGELOG)](../CHANGELOG.md) · [기여 가이드](../../.github/CONTRIBUTING.md) · [서드파티 라이선스](../THIRD_PARTY_LICENSES.md) · [MIT 라이선스](../../LICENSE)
