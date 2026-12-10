<div align="center">

<img src="../../assets/voice_eval_lab.png" width="84" height="84" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**人間の耳と一致し、自己進化するマルチエンジン音声品質・リアルタイムボイチェン（VC）評価スタジオ**  
*最先端オープンソースモデル・心理音響「拒否権ガード」・ITU MUSHRA 盲聴自己進化を統合し、「機械スコアは高いのに聴くと不自然」を解消*

[简体中文](../../README.md) | [English](README_EN.md) | **日本語** | [한국어](README_KO.md) | [Русский](README_RU.md) | [Português](README_PT.md) | [Español](README_ES.md)

[![Version](https://img.shields.io/badge/Version-v0.51.0-1A73E8?style=flat-square)](../CHANGELOG.md)
[![Download](https://img.shields.io/badge/Download-Windows%20%7C%20macOS%20Releases-0F9D58?style=flat-square)](https://github.com/hzqedison/voice-eval-lab/releases/latest)
[![Core Elite](https://img.shields.io/badge/Core%20Elite-11%20Models%20(~4.96GB)%20%C2%B7%2021%20Total-1A73E8?style=flat-square)](#3-21-エンジンの世代交代と-3-階層スリム構成1184-gb--496-gb)
[![License](https://img.shields.io/badge/License-MIT-5F6368?style=flat-square)](../../LICENSE)

<br />

> **⚡ すぐ使える（Git 不要）**：**[GitHub Releases 最新版](https://github.com/hzqedison/voice-eval-lab/releases/latest)** から `Windows-Portable.zip` または `macOS.zip` をダウンロードして解凍し、`VoiceEvalLab.exe` / `VoiceEvalLab.app` をダブルクリック。**ローカルモデルと履歴を保護したワンクリック自動更新に対応。**

<br />

<img src="../../docs/images/en/01_compare_overview.png" width="100%" alt="Voice Eval Lab 比較ワークスペース" />

<sub>▲ Google Material 3 デスクトップ環境：グローバル重み＆ルールカプセル、11/11 コア精鋭準備バッジ、自動更新通知、4 言語 UI 切替、原音基準 Δ、4 軸レーダー、等ラウドネス試聴を搭載</sub>

</div>

---

## 1. 主な特長

- **🎯 11 コア精鋭エンジン（約 4.96 GB）**：`UTMOSv2`・`DistillMOS`・`SCOREQ`・`DNSMOS Pro`・30+ 言語対応 `Qwen3-ASR 0.6B`・`ReDimNet2-B6`・`emotion2vec+` 等を重複ゼロで厳選（既定容量 **-58%**）。特化 3 種と旧版 7 種は任意選択。
- **🛡️ 10 の心理音響ガード & 原音漏れハード門控**：無変換/原音透通による高スコア詐欺を `G1 3.30 / G2 2.60` で厳格封頂（同声線微補正モード切替可）。入力ビットレート不公平警告、金属音・ボコーダ歪み・オクターブ跳躍・歌唱自動移調評価に対応。
- **🧠 ITU-R BS.1534 MUSHRA & 自己進化重み**：デスクトップ & サーバーレス H5 盲聴から **Davidson Bradley-Terry Elo / Gwet's AC2 / Group-CV** で人間聴感へ自動学習（JP/KR VTuber テンプレート内蔵）。
- **⚡ GPU / NPU / Apple Silicon 最大 6–9 倍高速化**：Windows CUDA + DirectML/NPU、macOS MPS + CoreML ANE NPU、SHA-256 `0.0s` キャッシュ & `Fast 5 (~4s)` 高速スクリーニング。

---

## 2. クイックスタート

- **ポータブル版（推奨）**：**[GitHub Releases](https://github.com/hzqedison/voice-eval-lab/releases/latest)** から ZIP を取得 → 解凍して `VoiceEvalLab.exe`（Windows）または `VoiceEvalLab.app`（macOS）を起動。
- **ソースから起動**：
```bash
git clone https://github.com/hzqedison/voice-eval-lab.git
cd voice-eval-lab
# Windows: powershell -ExecutionPolicy Bypass -File scripts/setup.ps1
# macOS  : bash scripts/setup_mac.sh
```

---

## 3. 21 エンジンの世代交代と 3 階層スリム構成（`11.84 GB → ~4.96 GB`）

```mermaid
flowchart LR
    L1["旧版 ASR: FunASR / Whisper / SpeechBERT"] -->|"統一・軽量化"| N1["Qwen3-ASR 0.6B (30+ 言語)"]
    L2["旧版 MOS: Meta Audiobox / NISQA-TTS"] -->|"高速・高相関"| N2["UTMOSv2 · DistillMOS · SCOREQ"]
    L3["旧版 話者: WavLM-SV"] -->|"誤封頂解消"| N3["ReDimNet2-B6 (2026) + CAM++"]
    L4["旧版 鑑偽: AI Authenticity"] -->|"ASVspoof 5"| N4["Spectra-AASIST3 (特化拡張)"]
```

- **コア精鋭（11 · 既定オン · 約 4.96 GB）**：`UTMOSv2` / `DistillMOS` / `SCOREQ` / `NISQA v2` / `DNSMOS` / `DNSMOS Pro` / `SQUIM` / `Qwen3-ASR 0.6B` / `CAM++` / `ReDimNet2-B6` / `emotion2vec+`
- **特化拡張（3 · 任意）**：`SingMOS-Pro` / `歌唱ワイド音程` / `Spectra-AASIST3`
- **旧版アーカイブ（7 · 既定オフ）**：上記 7 種は履歴再現のためコード保持、既定では非表示＆ワンクリック削除対応

---

## 4. 詳細ドキュメント

- [アーキテクチャ・CLI・プラグイン拡張・CI ゲート](../ARCHITECTURE_AND_CLI.md)
- [変更履歴 (CHANGELOG)](../CHANGELOG.md) · [コントリビュートガイド](../../.github/CONTRIBUTING.md) · [サードパーティライセンス](../THIRD_PARTY_LICENSES.md) · [MIT ライセンス](../../LICENSE)
