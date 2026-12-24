<div align="center">

<img src="../../assets/voice_eval_lab.png" width="84" height="84" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**재현 가능하고 보정 가능한 멀티 엔진 음성 변조(VC)·음질 평가 스튜디오**<br>
*최신 오픈소스 모델, 심리음향 가드, ITU MUSHRA 맹검 보정을 통합하고 12개 제어 순위 회귀 테스트와 독립된 실제 청취 평가를 구분해 관리*

[简体中文](../../README.md) | [English](README_EN.md) | [日本語](README_JA.md) | **한국어** | [Русский](README_RU.md) | [Português](README_PT.md) | [Español](README_ES.md)

[![Version](https://img.shields.io/badge/Version-v0.70.1-4B6BFB?style=flat-square)](../CHANGELOG.md)
[![Live Web Demo](https://img.shields.io/badge/Web%20Studio-Live%20Demo-6366F1?style=flat-square)](https://hzqedison.github.io/voice-eval-lab/)
[![Download](https://img.shields.io/badge/Download-Windows%20%7C%20macOS%20Releases-0F9D58?style=flat-square)](https://github.com/hzqedison/voice-eval-lab/releases/latest)
[![Core Elite](https://img.shields.io/badge/Core%20Elite-11%20Models%20(~4.96GB)%20%C2%B7%2021%20Total-4B6BFB?style=flat-square)](#3-21개-엔진-세대-교체-및-3계층-슬림-구성-1184-gb--496-gb)
[![License](https://img.shields.io/badge/License-MIT-5F6368?style=flat-square)](../../LICENSE)

<br />

> **⚡ 바로 실행 (Git 불필요)**: **[GitHub Releases 최신판](https://github.com/hzqedison/voice-eval-lab/releases/latest)** 에서 `Windows-Portable.zip` 또는 `macOS.zip` 을 내려받아 압축 해제 후 `VoiceEvalLab.exe` / `VoiceEvalLab.app` 실행. **모델 캐시와 기록을 유지한 채 원클릭 자동 업데이트를 지원합니다.**

<br />

<img src="../../docs/images/en/01_compare_overview.png" width="100%" alt="Voice Eval Lab 메인 비교 화면" />

<sub>▲ **프로 모드(기본값 · Cloud Indigo) 워크벤치**: 통합 클라우드 미스트 좌측 사이드바 & 인디고 그라데이션 필, 우측 상단 **⚡ Pro ↔ 🧭 Guided** 무손실 전환 배지, 글로벌 가중치·규칙 대시보드, 11/11 핵심 모델 준비 배지, 4개 언어 전환, 원본 대비 Δ, 4축 레이더 탑재</sub>

</div>

---

## 1. 핵심 강점

- **🌐 무설치 5탭 Web 스튜디오 (데스크톱 완전 통합)**: [scripts/web_app.py](../../scripts/web_app.py)(LAN GPU 대기열·단일 캐시 `results/web_cache/`) 및 [라이브 데모](https://hzqedison.github.io/voice-eval-lab/) 에서 **호스트 마이크 격리 WASAPI QPC + HTTPS 순수 브라우저 듀얼 마이크 지연 측정(`BM-MIC-60-v1` 호환)**, **macOS 통합 메모리 OOM 방지**, **URL 해시 딥링크(`#latency` 등)**, **ITU MUSHRA 2D 맹검 보정**, **DAW 이상 타임라인**을 제공합니다.
- **🎨 Cloud Indigo ↔ Obsidian Indigo & 96-bin 파형 트랜스포트**: 우측 상단 버튼으로 **Cloud Indigo(라이트·기본) ↔ Obsidian Indigo(다크)** 를 즉시 전환하고, **96-bin 실시간 파형 스크럽 + 원클릭 `A/B` 비교** 및 **음향 연구소 인증서(Certificate)** PNG를 내보냅니다.
- **🔀 통합 좌측 사이드바 기반 프로 ↔ 가이드 무손실 전환**: 6개 탭 **⚡ Pro** 와 4단계 **🧭 Guided** 모드가 통합 좌측 클라우드 미스트 사이드바를 공유하며 `340ms` 프로스트 전환 애니메이션으로 오갑니다.
- **🎯 핵심 11개 정예 엔진 (~4.96 GB)**: `UTMOSv2`·`DistillMOS`·`SCOREQ`·`DNSMOS Pro`·30+ 언어 통합 `Qwen3-ASR 0.6B`·`ReDimNet2-B6`·`emotion2vec+` 등 중복 없이 정선(기본 용량 **-58%**).
- **🛡️ 15가지 심리음향 거부권(Web 17항목) · 약점 드래그 · 원음 누설 하드 캡**: 변조 없는 점수 악용을 `G1 3.30 / G2 2.60` 으로 차단(미세 보정 모드 지원). **Praat `CPPS` 쉰소리/기식음(원음 보호·BGM 면제)**, **8–35 Hz 펌핑**, **디지털 클리핑**, **VAD 앞/뒤 절단**, **비보상성 병목 감점(Bottleneck Drag)**, 입력 비트레이트 공정성 경고 및 말하기/가창 전용 라우팅 제공.
- **🧠 2D 직교 MUSHRA · 자기 진화 보정 · 익명 AI 맹검 / MVC2 워크벤치**: 데스크톱 및 H5 맹검(**자연스러움 vs 타깃 음색 2D 분리** + **7.0 kHz 앵커**)과 **Bradley-Terry Elo · Gwet's AC2 · Group-CV** 는 물론, 영속 SQLite 로컬 워크벤치([scripts/local_run.py](../../scripts/local_run.py)), 익명 ACP AI 맹검([scripts/ai_listen.py](../../scripts/ai_listen.py)), 엄격한 CSP 오프라인 청취 팩([listening.html](../../vc_eval/web/static/listening.html))까지 통합 제공합니다.
- **⚡ GPU / NPU / Apple Silicon 가속 & 실시간 VRAM 보호**: Windows CUDA + DirectML/NPU(**실시간 가용 VRAM 방어 & Web 60초 유휴 자동 해제**), macOS MPS + CoreML ANE, `0–16 kHz A−B` 잔차 멜, PyAV `libopus` VoIP, 체크포인트 이어하기 + 5시트 Excel · Holm-Bonferroni 검정 지원.

---

## 2. 데스크톱 주요 화면 (11개 실전 뷰)

<img src="../../docs/images/en/10_dark_obsidian.png" width="100%" alt="Acoustic Obsidian Dark Mode" />

<sub>▲ **Obsidian Indigo 다크 테마 · 96-bin 파형 트랜스포트 및 연구소 인증서 출력**</sub>

<img src="../../docs/images/en/11_lab_certificate.png" width="100%" alt="Laboratory Acoustic Certificate" />

<br />

<img src="../../docs/images/en/08_guided_workflow.png" width="100%" alt="Guided Mode 4-Step Pipeline" />

<sub>▲ **🧭 가이드 모드 · 4단계 품질 파이프라인**: 통합 클라우드 미스트 사이드바와 상단 4단계 진행 바를 통해 초보자도 실수 없이 전체 평가와 보정을 완주합니다</sub>

<br />

<img src="../../docs/images/en/06_aurora_live_stage.png" width="100%" alt="AI Particle Ring Live Eval Stage" />

<sub>▲ **AI 발광 입자 에너지 링 실시간 스테이지**: 회전하는 인디고 발광 입자 링, 3열 화이트 지표 데크 및 병렬 엔진 파이프라인(`⚡ 0.0s` 캐시 즉시 완료)</sub>

<details>
<summary><b>📸 나머지 6개 심층 화면 펼치기 (배치 유의성·게이트 / 2D 직교 MUSHRA / 0–16 kHz 잔차 멜 / DAW 타임라인 / 모델 캐시 / ASR 진단)</b></summary>

<br />

**1. 멀티 제품 배치 벤치마크: 통합형 상단 KPI 카드 · 세로선 없는 여유 행간 테이블 · Holm-Bonferroni 통계 유의성 · De-ID / S8 게이트 · 5시트 Excel**
<img src="../../docs/images/en/09_batch_significance.png" width="100%" alt="Batch Significance & Gates" />

**2. ITU-R BS.1534 MUSHRA 2D 직교 평가 (자연스러움 vs 타깃 음색) + 7.0 kHz 중간 앵커**
<img src="../../docs/images/en/07_mushra_blind.png" width="100%" alt="ITU MUSHRA 2D Orthogonal" />

**3. 0–16 kHz 멜 스펙트로그램 비교 & `A − B` 잔차 히트맵 (클릭 구간 재생)**
<img src="../../docs/images/en/03_mel_spectrogram.png" width="100%" alt="Mel Spectrogram & Residual" />

**4. DAW 수준 4트랙 동축 타임라인 (10ms 발화 정렬 · 호버 주석 · A-B 구간 반복)**
<img src="../../docs/images/en/02_timeline_debug.png" width="100%" alt="DAW Timeline Debug" />

**5. 3계층 슬림 모델 캐시 (핵심 11 / 특화 3 / 보관 7) & 자동 업데이트 센터**
<img src="../../docs/images/en/05_model_cache.png" width="100%" alt="Model Cache Center" />

**6. 9가지 음향 아티팩트 지표 & 다국어 ASR 단어 누락/오류 진단**
<img src="../../docs/images/en/04_diagnostics_asr.png" width="100%" alt="ASR Diagnostics" />

</details>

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

## 4. 빠른 시작 & 상세 문서

- **포터블 패키지 (권장)**: **[GitHub Releases](https://github.com/hzqedison/voice-eval-lab/releases/latest)** 에서 ZIP 다운로드 → 압축 해제 후 `VoiceEvalLab.exe` (Windows) 또는 `VoiceEvalLab.app` (macOS) 실행.
- **소스 코드 실행**: `git clone https://github.com/hzqedison/voice-eval-lab.git` → `scripts/setup.ps1` (Windows) 또는 `bash scripts/setup_mac.sh` (macOS).
- [아키텍처 · CLI · 플러그인 확장 · CI 게이트](../ARCHITECTURE_AND_CLI.md) · [변경 이력 (CHANGELOG)](../CHANGELOG.md) · [기여 가이드](../../.github/CONTRIBUTING.md) · [서드파티 라이선스](../THIRD_PARTY_LICENSES.md) · [MIT 라이선스](../../LICENSE)
