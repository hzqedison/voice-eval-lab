<div align="center">

<img src="assets/voice_eval_lab.png" width="88" height="88" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**プラグイン型マルチエンジン · クロスリンガル音声品質客観評価ラボ**  
*リアルタイムボイスチェンジャー（VC）・TTS・グローバル音声製品向けに、客観スコアを人間の耳に近づける統合スタジオ*

[简体中文](README.md) | [English](README_EN.md) | **日本語** | [한국어](README_KO.md) | [Русский](README_RU.md) | [Português](README_PT.md) | [Español](README_ES.md)

[![Version](https://img.shields.io/badge/Version-v0.32.0-1A73E8?style=flat-square)](CHANGELOG.md)
[![Engines](https://img.shields.io/badge/Open--Source%20Engines-13%20Models%20%C2%B7%209%20Orgs-1A73E8?style=flat-square)](#4-内蔵-13-オープンソース評価エンジン)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20(M1--M4%20%26%20Intel)-137333?style=flat-square)](#6-クイックスタートwindows--macos)
[![Determinism](https://img.shields.io/badge/Reproducibility-0.0000%20Zero%20Drift-0F9D58?style=flat-square)](#2-なぜ-voice-eval-lab-が必要か)
[![License](https://img.shields.io/badge/License-MIT-5F6368?style=flat-square)](LICENSE)

<br />

<img src="docs/images/en/01_compare_overview.png" width="100%" alt="Voice Eval Lab 比較ワークスペース" />

<sub>▲ Google Material 3 デスクトップワークベンチ：English / 简体中文 / 日本語 / 한국어 のリアルタイム UI 切替、原音基準の相対差 Δ 表示、優先チューニング提案カード、4 軸レーダーチャート、等ラウドネス試聴、AI デバッグログ出力を搭載</sub>

</div>

---

## 1. 主な特長

- **9 研究機関 · 13 種のオープンソース評価エンジンによる多角評価**：UTokyo Sarulab・TU Berlin・Meta・Microsoft（DNSMOS & WavLM-SV）・PyTorch・OpenAI・Alibaba DAMO・Sony/Surrey・MelodyMachine（AI真偽判定）の 13 モデルを 4 つの評価軸（自然さ / 音響再現 / 明瞭度 / 音色安定・目標一致・感情）で統合し、単一モデルの偏りを排除します。
- **人間の聴覚（心理音響）に密着した計測**：
  - **発話区間フレームゲーティング**：25 ms 単位の有音判定で冒頭・末尾の無音による誤スコア低下を防止。
  - **最悪 20% テールペナルティ（`p20`）**：`UTMOSv2` / `SCOREQ` に `0.78×平均 + 0.22×下位20%` を導入し、瞬間的な音割れやボコーダーノイズを見逃しません。
  - **実効帯域・F0 抑揚・0.5 秒明瞭度（`MidHNR`）**：98% 実効帯域幅、`0.7–3.5 kHz` 中域 HNR、湿り・息こもり（`Smear`）を検出し、時系列グラフ上に赤い `×` でマーキング。
  - **DAW グレードのミリ秒同期 & 同位置 A/B 切替**：再生バー（`MM:SS.mmm`、MP3/M4A 等の VBR 音源も PCM キャッシュでズレゼロ）と 3 トラック曲線を 1:1 同期。**異常点クイックジャンプ（`[`/`]`）**、**ドラッグで A-B ループ**、**`1–9` / `Tab` での同位置リアルタイムモデル切替**に対応。
  - **「基準差 Δ」＆ ターゲット話者参照スロット＆優先チューニング提案**：基準原音に対する Δ 値表示と劣化項目（`Δ ≤ -0.35`）の赤色強調に加え、任意の**ターゲット話者参照音声スロット**（CAM++ / WavLM-SV 一致度）と AI 合成感・低域こもり・帯域不足などの改善策を自動生成。原音 ASR を使った自動 CER/WER 参照比較にも対応。
- **高速 3 レーン並列モデル同期 ＆ オフラインパック**：実測スループットに基づくミラー自動選択（`hf_xet` のミラー回避抑止）、脱敏ダウンロード診断ログ出力、`models_cache.zip` によるオフライン配布に対応。

---

## 2. なぜ Voice Eval Lab が必要か？

| 従来の評価課題 | 従来スクリプトの限界 | Voice Eval Lab の解決策 |
| :--- | :--- | :--- |
| **単一モデルのスコア偏り** | 過度なノイズ除去でこもった音ほど高得点になる | **4 グループ 13 エンジンのクロス検証（AI真偽 & WavLM-SV 含む）** |
| **無音区間での誤判定** | 録音前後の無音を含めて低スコア化する | **25 ms 有音フレームゲート** で発話部のみ評価 |
| **瞬間ノイズの埋没** | 30 秒全体平均では一瞬の音割れが消える | **`p20` テール加重 + 異常点ジャンプ・A-B ループ** |
| **ラウドネスバイアス** | 音量が大きい候補がブラインドテストで有利になる | **等ラウドネス試聴（`-22 dBFS` 自動揃い）** |
| **誤った言語の ASR 適用** | 海外音声に中国語 ASR を掛けて誤認識する | **言語プロファイル自動ルーティング** |

```mermaid
flowchart LR
    A["音声入力\n原音 / 候補 VC / バッチフォルダ"] --> B["標準デコード & DSP\n有音RMS · ノイズ床 · 98%帯域 · F0動態"]
    B --> C{"言語プロファイル\nzh / en / ja / ko / ru / pt / es / global"}
    C --> G1["G1 自然さ (30%)\nUTMOSv2 · NISQA-TTS · Audiobox · AI真偽 · SCOREQ"]
    C --> G2["G2 音響・ノイズ (30%)\nNISQA v2 · DNSMOS · SQUIM"]
    C --> G3["G3 明瞭度・ASR (20%)\nFunASR (zh) · Whisper (99言語)"]
    C --> G4["G4 安定・目標·感情 (20%)\nCAM++ · WavLM-SV · F0韻律 · emotion2vec+"]
    G1 & G2 & G3 & G4 --> D["心理音響 p20 融合\n誤差 0.0000 決定論スコア & 改善提案"]
    D --> E["出力\nS/A/B/C · 基準差Δ · レーダー · DAW時系列 · Excel"]
```

---

## 3. デスクトップ画面ガイド

<img src="docs/images/en/02_timeline_debug.png" width="100%" alt="時系列デバッグ曲線" />

<img src="docs/images/en/03_mel_spectrogram.png" width="100%" alt="メルスペクトログラム比較" />

<img src="docs/images/en/04_diagnostics_asr.png" width="100%" alt="診断およびASR差分" />

<img src="docs/images/en/05_model_cache.png" width="100%" alt="モデルキャッシュ管理" />

---

## 4. 内蔵 13 オープンソース評価エンジン

| グループ | 重み | 内蔵エンジン |
| :--- | :---: | :--- |
| **G1. 自然さ** | **30%** | **UTMOSv2** (東京大学) · **NISQA-TTS** (TUB) · **Meta Audiobox** (PQ/CE) · **AI 擬真検出** (MelodyMachine) · **SCOREQ ONNX** (Sony/Surrey) |
| **G2. 音響再現** | **30%** | **NISQA v2** · **Microsoft DNSMOS P.835** · **TorchAudio SQUIM** (PESQ/STOI/SI-SDR) |
| **G3. 明瞭度** | **20%** | **FunASR Paraformer-zh** (`zh` CER) · **OpenAI Whisper-small** (99 言語 WER/CER) |
| **G4. 安定・目標・感情** | **20%** | **CAM++ & F0 韻律** (3D-Speaker) · **Microsoft WavLM-SV** (多言語話者検証) · **emotion2vec+** (9 クラス感情) |

---

## 5. 対応言語プロファイル

| 言語 | コード | 有効 ASR | 指標 | 用途 |
| :--- | :---: | :--- | :---: | :--- |
| **中国語** | `zh` | FunASR Paraformer-zh | **CER** | 中国語 VC・配信・TTS |
| **英語** | `en` | OpenAI Whisper-small | **WER** | 英語 VC・吹替・音声対話 |
| **ロシア語** | `ru` | OpenAI Whisper-small | **WER** | ロシア語ゲーム VC |
| **ポルトガル語** | `pt` | OpenAI Whisper-small | **WER** | ブラジル向け VC |
| **スペイン語** | `es` | OpenAI Whisper-small | **WER** | スペイン語圏 VC・TTS |
| **日本語** | `ja` | OpenAI Whisper-small | **CER** | 日本語 VC・VTuber 音声 |
| **韓国語** | `ko` | OpenAI Whisper-small | **CER** | 韓国語 VC・TTS |
| **グローバル** | `global` | OpenAI Whisper-small | **WER / CER** | 多言語混在音声（99 言語） |

---

## 6. クイックスタート（Windows & macOS）

```bash
git clone https://github.com/hzqedison/voice-eval-lab.git
cd voice-eval-lab
```

- **Windows**: [`VoiceEvalLab.exe`](VoiceEvalLab.exe) または 4 ステップ導入ウィザード [`VoiceTestWizard.exe`](VoiceTestWizard.exe) をダブルクリック（初回は自動で [`setup.ps1`](setup.ps1) を案内）。
- **macOS (M1–M4 / Intel)**: [`VoiceEvalLab.app`](VoiceEvalLab.app) をダブルクリック、または `bash setup_mac.sh && open VoiceEvalLab.app`。

---

## 7. ローカルキャッシュ・拡張・CLI

すべての重みはプロジェクト配下の `models_cache/` に隔離保存され、GUI から `models_cache.zip` として共有できます。新しいエンジンは [`vc_eval/engines/`](vc_eval/engines/) に 1 ファイル追加するだけで自動認識されます。

```bash
.venv/bin/python eval_vc.py --lang ja compare cand.wav base.wav --source src.wav --names Cand Base
.venv/bin/python -m unittest discover -s tests -v
```

ライセンス: **[MIT License](LICENSE)** · 謝辞: **[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)** · コントリビュート: **[CONTRIBUTING.md](CONTRIBUTING.md)**
