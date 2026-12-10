<div align="center">

<img src="assets/voice_eval_lab.png" width="88" height="88" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**世界最強クラスの「人間の耳と一致し、自己進化する」プラグイン型マルチエンジン音声品質評価ラボ**  
*リアルタイムボイスチェンジャー（VC）・TTS・グローバル音声製品のために、「機械スコアは高いのに聴くと不自然」を終わらせる統合スタジオ*

[简体中文](README.md) | [English](README_EN.md) | **日本語** | [한국어](README_KO.md) | [Русский](README_RU.md) | [Português](README_PT.md) | [Español](README_ES.md)

[![Version](https://img.shields.io/badge/Version-v0.47.0-1A73E8?style=flat-square)](CHANGELOG.md)
[![Engines](https://img.shields.io/badge/Core%20Elite-11%20Models%20(~4.96GB)%20%C2%B7%2021%20Total-1A73E8?style=flat-square)](#4-内蔵-18-オープンソース評価エンジン)
[![Human Alignment](https://img.shields.io/badge/Human%20Alignment-ITU%20MUSHRA%20%2B%20Self--Evolving-0F9D58?style=flat-square)](#1-なぜ業界最高峰の音声評価ワークステーションなのか)
[![Speed](https://img.shields.io/badge/Speed-Fast%205%20(~4s)%20%7C%20Hash%20Cache%200.0s-6366F1?style=flat-square)](#1-なぜ業界最高峰の音声評価ワークステーションなのか)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20(M1--M4%20%26%20Intel)-137333?style=flat-square)](#6-クイックスタートwindows--macos)
[![License](https://img.shields.io/badge/License-MIT-5F6368?style=flat-square)](LICENSE)

<br />

<img src="docs/images/en/01_compare_overview.png" width="100%" alt="Voice Eval Lab 比較ワークスペース" />

<sub>▲ Google Material 3 デスクトップワークベンチ：右上に常駐する「グローバル重み＆ルールカプセル」、18/18 モデル準備バッジ、日本語 / English / 简体中文 / 한국어 のリアルタイム切替、原音基準の Δ 表示、優先チューニング提案、4 軸レーダー、等ラウドネス試聴を搭載</sub>

</div>

---

## 1. なぜ業界最高峰の音声評価ワークステーションなのか

- **15 研究機関 · 21 オープンソース評価エンジンの多角クロス検証**：UTokyo Sarulab（UTMOSv2）・Microsoft（DistillMOS / DNSMOS / WavLM-SV）・TU Berlin（NISQA）・Meta（Audiobox）・KTH（DNSMOS Pro）・CMU VERSA（SpeechBERTScore）・**PalabraAI/WeSpeaker（2026 ReDimNet2-B6 ONNX）**・**Alibaba Qwen（2026 Qwen3-ASR 0.6B）**・**Lab260（2026 Spectra-AASIST3 ONNX）**・PyTorch（SQUIM）・OpenAI（Whisper）・Alibaba DAMO（FunASR / CAM++ / emotion2vec+）・Sony/Surrey（SCOREQ）・South-Twilight（SingMOS-Pro）・MelodyMachine を 4 軸で統合。
- **人間の聴覚に自己進化するクローズドループ（ITU-R BS.1534 MUSHRA + Bradley-Terry Elo）**：
  - デスクトップ & サーバレス Web 版の **ITU MUSHRA 0–100 国際盲聴評価**（3.5 kHz 隠しアンカー自動生成 + 評価者スクリーニング）および **A/B ブラインド較正** を内蔵；
  - 投票データを永続バンクに蓄積し、各エンジンの人耳相関（**Spearman SRCC / Kendall τ**）と **CV 昇格ゲート** で最適重みを自己進化。**日韓 VTuber / 欧米ゲーム / 中国ボイスルーム / 東南アジア VoIP** の地域プリセットもワンクリック切替。
- **10 種の心理音響「一票否決」＋原音漏れハードキャップ＋入力公平性チェック**：原音漏れ上限ゲート（`G1 3.30 / G2 2.60`・微補正免除切替）・金属音/コムフィルタ刺さり・ボコーダバズ・F0 オクターブ跳び・性別間フォルマント不整合・2ms ストリーミングクリック・高域カット・中域 HNR こもり・湿り気息・`p20` 急落を検知し、グループ減点上限・低音男声保護・低ビットレート/サンプルレート不一致警告・`S8_noise_only` 誤発声検出・**ペア Wilcoxon 検定 + Fleiss' Kappa** を完備。
- **4 段階高速化アーキテクチャ & AI Aurora リアルタイム波形コンソール**：
  - `< 0.5s` 遅延起動 + **AI Aurora コールドスタート画面** + **VRAM 常駐 LRU キャッシュ（2倍以上高速・誤差 `0.0000`）** + **SHA-256 ハッシュキャッシュ（未変更音声 `0.0s` 秒過）** + **CUDA/CPU 並列実行** + **`Fast 5 (~4s)` 高速スクリーニング**；
  - 評価実行中は **AI Aurora 音響波形 & 18 エンジンパイプラインウォール** が並列進捗とキャッシュヒットをリアルタイム表示。
- **DAW 級 4 トラック同軸波形・4 ステップ初心者ウィザード・実 Opus VoIP 再現**：10ms 開口自動揃え、赤い `×` ホバー診断、複数マイク同時録音、**14 言語プロファイル + S1–S7 ストレステスト**、**PyAV `libopus` VoIP 圧縮再現**（Discord 32k/64k・ゲーム 24k・配信 48k）、**単一サンプル別バージョン推移グラフ**、**CI リグレッションゲート**を完備。

---

## 2. なぜ Voice Eval Lab が必要か？

| 従来の評価課題 | 従来スクリプトの限界 | Voice Eval Lab の決定打 |
| :--- | :--- | :--- |
| **単一モデルのスコア偏り** | 過度なノイズ除去で金属音・こもりが出ても高得点になる | **18 エンジン多角検証 + 9 種の一票否決ガード** |
| **人間の耳との乖離** | 固定重みでは配信者・VTuber・ゲーム用途の好みに合わない | **ITU MUSHRA + Elo 自己進化重み + 地域プリセット** |
| **無音低下 & 瞬間ノイズ埋没** | 無音区間でスコア急落、瞬間音割れは平均に埋没 | **25ms 発話ゲート + `p20` テール加重 + DAW A-B ループ** |
| **重たい実行 & 待ち時間の不安** | 18 モデル直列実行が遅く進捗が止まって見える | **VRAM 常駐 + `0.0s` キャッシュ + CPU/GPU 並列 + AI Aurora コンソール** |

---

## 3. デスクトップ画面ガイド

<img src="docs/images/en/06_aurora_live_stage.png" width="100%" alt="AI Aurora リアルタイム評価コンソール" />
<img src="docs/images/en/02_timeline_debug.png" width="100%" alt="時系列デバッグ曲線" />
<img src="docs/images/en/03_mel_spectrogram.png" width="100%" alt="メルスペクトログラム比較" />
<img src="docs/images/en/04_diagnostics_asr.png" width="100%" alt="診断およびASR差分" />
<img src="docs/images/en/07_mushra_blind.png" width="100%" alt="ITU MUSHRA 0-100 盲聴較正" />
<img src="docs/images/en/05_model_cache.png" width="100%" alt="18 エンジンモデルキャッシュ管理" />

---

## 4. 内蔵 18 オープンソース評価エンジン

| グループ | 重み (話 / 歌) | 内蔵エンジン（12 機関 · 18 モデル） |
| :--- | :---: | :--- |
| **G1. 自然さ・美観** | **30% / 35%** | **UTMOSv2** · **Microsoft DistillMOS v7** · **SingMOS-Pro** (🎤) · **NISQA-TTS** · **Meta Audiobox** · **AI 真偽判定** · **SCOREQ ONNX** |
| **G2. 音響・抗ノイズ** | **30% / 25%** | **NISQA v2** · **Microsoft DNSMOS P.835** · **DNSMOS Pro** (KTH) · **TorchAudio SQUIM** |
| **G3. 明瞭度・ASR** | **20% / 10%** | **FunASR Paraformer-zh** · **OpenAI Whisper** (`small` / `large-v3-turbo`) · **SpeechBERTScore** (CMU VERSA) + 40% 音響明瞭度 |
| **G4. 音色・音程・感情** | **20% / 30%** | **CAM++ & F0** · **Microsoft WavLM-SV** · **emotion2vec+** · **歌唱広音域ピッチ** (🎤 65–1100 Hz) |

---

## 5. 14 言語プロファイル & 実 VoIP 圧縮再現

`zh / en / ja / ko / ru / pt / es / fr / de / id / vi / th / ar / global` の **14 プロファイル** と **S1–S7 ストレス台本**、さらに PyAV `libopus` による Discord 32k/64k・ゲーム 24k・配信 48k 再現に対応。

---

## 6. クイックスタート（Windows & macOS）

```bash
git clone https://github.com/hzqedison/voice-eval-lab.git
cd voice-eval-lab
```

- **Windows**: [`VoiceEvalLab.exe`](VoiceEvalLab.exe)（メインスタジオ）または [`VoiceTestWizard.exe`](VoiceTestWizard.exe)（4 ステップウィザード）をダブルクリック。
- **macOS (M1–M4 / Intel)**: [`VoiceEvalLab.app`](VoiceEvalLab.app) を起動（または `bash setup_mac.sh && open VoiceEvalLab.app`）。

```bash
.venv/bin/python eval_vc.py --lang ja --voip discord_32k compare ours.mp3 comp.mp3 --source src.wav --names 自社 競合
.venv/bin/python eval_vc.py ci-gate --baseline results/history/run_old.json --current results/history/run_new.json --max-drop 0.05
.venv/bin/python -m unittest discover -s tests -v
```

ライセンス: **[MIT License](LICENSE)** ｜ サードパーティ一覧: **[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)**
