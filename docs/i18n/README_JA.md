<div align="center">

<img src="../../assets/voice_eval_lab.png" width="84" height="84" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**再現可能で較正可能なマルチエンジン音声品質・リアルタイムボイチェン（VC）評価スタジオ**<br>
*最先端オープンソースモデル・心理音響ガード・ITU MUSHRA 盲聴較正を統合し、12 項目の制御順位回帰チェックと独立した実聴評価を明確に分離して管理*

[简体中文](../../README.md) | [English](README_EN.md) | **日本語** | [한국어](README_KO.md) | [Русский](README_RU.md) | [Português](README_PT.md) | [Español](README_ES.md)

[![Version](https://img.shields.io/badge/Version-v0.70.1-4B6BFB?style=flat-square)](../CHANGELOG.md)
[![Live Web Demo](https://img.shields.io/badge/Web%20Studio-Live%20Demo-6366F1?style=flat-square)](https://hzqedison.github.io/voice-eval-lab/)
[![Download](https://img.shields.io/badge/Download-Windows%20%7C%20macOS%20Releases-0F9D58?style=flat-square)](https://github.com/hzqedison/voice-eval-lab/releases/latest)
[![Core Elite](https://img.shields.io/badge/Core%20Elite-11%20Models%20(~4.96GB)%20%C2%B7%2021%20Total-4B6BFB?style=flat-square)](#3-21-エンジンの世代交代と-3-階層スリム構成1184-gb--496-gb)
[![License](https://img.shields.io/badge/License-MIT-5F6368?style=flat-square)](../../LICENSE)

<br />

> **⚡ すぐ使える（Git 不要）**：**[GitHub Releases 最新版](https://github.com/hzqedison/voice-eval-lab/releases/latest)** から `Windows-Portable.zip` または `macOS.zip` をダウンロードして解凍し、`VoiceEvalLab.exe` / `VoiceEvalLab.app` をダブルクリック。**ローカルモデルと履歴を保護したワンクリック自動更新に対応。**

<br />

<img src="../../docs/images/en/01_compare_overview.png" width="100%" alt="Voice Eval Lab 比較ワークスペース" />

<sub>▲ **プロモード（既定 · Cloud Indigo）ワークベンチ**：統一された左クラウドミスト・サイドバー＋インディゴグラデーションピル、右上の **⚡ Pro ↔ 🧭 Guided** ワンクリック無損失切替、重み・ルール一覧、11/11 コア精鋭準備バッジ、4 言語 UI、原音基準 Δ、4 軸レーダーを搭載</sub>

</div>

---

## 1. 主な特長

- **🌐 インストール不要 5 タブ Web スタジオ（デスクトップ完全同期）**：[scripts/web_app.py](../../scripts/web_app.py)（LAN GPU キュー＋単一キャッシュ `results/web_cache/`）＆ [公開デモ](https://hzqedison.github.io/voice-eval-lab/) にて **ホスト分離付き WASAPI QPC ＋ HTTPS ブラウザ純 JS デュアルマイク遅延測定（`BM-MIC-60-v1` ZIP 互換）**・**macOS Apple Silicon 統合メモリ OOM 対策**・**URL ハッシュ直リンク（`#latency` 等）**・**ITU MUSHRA 2D 盲聴較正**・**DAW 異常タイムライン**を統合提供。
- **🎨 Cloud Indigo ↔ Obsidian Indigo & 96-bin 波形トランスポート**：右上ピルで **Cloud Indigo（明·既定）↔ Obsidian Indigo（暗）** を瞬時切替。下部 **96-bin ライブ波形シーク + ワンクリック `A/B` 切替** と **音響ラボ鑑定書（Certificate）** 出力を搭載。
- **🔀 統一左サイドバーでプロ ↔ ガイド無損失切替**：6 タブ操作の **⚡ Pro** と ①素材投入→②盲聴→③評価・較正→④結論の **🧭 Guided** が左サイドバーを共有し、`340ms` フロスト遷移で瞬時に切替可能。
- **🎯 11 コア精鋭エンジン（約 4.96 GB）**：`UTMOSv2`・`DistillMOS`・`SCOREQ`・`DNSMOS Pro`・30+ 言語対応 `Qwen3-ASR 0.6B`・`ReDimNet2-B6`・`emotion2vec+` 等を重複ゼロで厳選（既定容量 **-58%**）。特化 3 種と旧版 7 種は任意選択。
- **🛡️ 15 の心理音響ガード（Web 17 項目）& 短所ドラッグ & 原音漏れ門控**：無変換/原音透通を `G1 3.30 / G2 2.60` で厳格封頂（同声線微補正モード可）。**Praat `CPPS` 嗄声/気息（原声保護・伴奏BGM免除）**・**`8–35 Hz` ブロックポンピング**・**デジタルクリッピング**・**VAD 語頭/語尾切れ**・**非補償的ボトルネック減点（短所ドラッグ）**・入力ビットレート不公平警告・金属音・ボコーダ歪み・歌唱自動移調に対応。
- **🧠 2D 直交 MUSHRA & 自己進化重み & 匿名 AI 盲聴 / MVC2 ワークベンチ**：デスクトップ & サーバーレス H5 盲聴（**自然度 vs 目標音色フィット** + **7.0 kHz 中間アンカー**）と **Davidson Bradley-Terry Elo / Gwet's AC2 / Group-CV** に加え、SQLite ローカルワークベンチ（[scripts/local_run.py](../../scripts/local_run.py)）・匿名 ACP AI 盲聴（[scripts/ai_listen.py](../../scripts/ai_listen.py)）・厳格 CSP オフライン試聴パック（[listening.html](../../vc_eval/web/static/listening.html)）を統合。
- **⚡ GPU / NPU / Apple Silicon 高速化 & リアルタイム VRAM 保護**：Windows CUDA + DirectML/NPU（**リアルタイム空き VRAM 監視 & Web 60 秒アイドル自動解放**）、macOS MPS + CoreML ANE、`0–16 kHz A−B` 残差メル、PyAV `libopus` 5%/10% 損失 VoIP、バッチ再開（Checkpoint）＋ 5 シート Excel・Holm-Bonferroni 検定に対応。

---

## 2. デスクトップ画面ギャラリー（全 11 ビュー）

<img src="../../docs/images/en/10_dark_obsidian.png" width="100%" alt="Acoustic Obsidian Dark Mode" />

<sub>▲ **Obsidian Indigo ダークテーマ + 96-bin 波形シーク & 鑑定書出力**</sub>

<img src="../../docs/images/en/11_lab_certificate.png" width="100%" alt="Laboratory Acoustic Certificate" />

<br />

<img src="../../docs/images/en/08_guided_workflow.png" width="100%" alt="Guided Mode 4-Step Pipeline" />

<sub>▲ **🧭 ガイドモード · 4 ステップ評価パイプライン**：統一クラウドミスト左サイドバー＋上部 4 段階プログレスバーで迷わず完結、右上ピルからいつでもプロモードへ復帰</sub>

<br />

<img src="../../docs/images/en/06_aurora_live_stage.png" width="100%" alt="AI Particle Energy Ring Live Eval Stage" />

<sub>▲ **AI 発光粒子エネルギーリング・リアルタイムステージ**：インディゴ発光粒子リング＋ 3 列ホワイトメトリックデッキ＋並列エンジン進捗ウォール（`⚡ 0.0s` キャッシュ即時完了）</sub>

<details>
<summary><b>📸 さらに 6 画面を展開（バッチ統計・門控 / 2D 直交 MUSHRA / 0–16 kHz 残差メル / DAW 曲線 / モデルキャッシュ / 発音診断）</b></summary>

<br />

**1. マルチ製品バッチ評価：統合 KPI カード · 縦罫線レス見開き表 · Holm-Bonferroni 有意差検定 · De-ID / S8 門控 · 5 シート Excel**
<img src="../../docs/images/en/09_batch_significance.png" width="100%" alt="Batch Significance & Gates" />

**2. ITU-R BS.1534 MUSHRA 2D 直交評価（自然度 vs 目標音色）+ 7.0 kHz 中間アンカー**
<img src="../../docs/images/en/07_mushra_blind.png" width="100%" alt="ITU MUSHRA 2D Orthogonal" />

**3. 0–16 kHz メルスペクトログラム比較 & `A − B` 残差ヒートマップ（クリック試聴対応）**
<img src="../../docs/images/en/03_mel_spectrogram.png" width="100%" alt="Mel Spectrogram & Residual" />

**4. DAW 級 4 トラック同軸タイムライン（10ms 発話頭揃え・ホバー注釈・A-B ループ）**
<img src="../../docs/images/en/02_timeline_debug.png" width="100%" alt="DAW Timeline Debug" />

**5. 3 階層スリム・モデルキャッシュ（11 コア / 3 特化 / 7 旧版）& ワンクリック更新センター**
<img src="../../docs/images/en/05_model_cache.png" width="100%" alt="Model Cache Center" />

**6. 9 種音響アーティファクト & 多言語 ASR 単語レベル脱落診断**
<img src="../../docs/images/en/04_diagnostics_asr.png" width="100%" alt="ASR Diagnostics" />

</details>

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

## 4. クイックスタート & 詳細ドキュメント

- **ポータブル版（推奨）**：**[GitHub Releases](https://github.com/hzqedison/voice-eval-lab/releases/latest)** から ZIP を取得 → 解凍して `VoiceEvalLab.exe`（Windows）または `VoiceEvalLab.app`（macOS）を起動。
- **ソースから起動**：`git clone https://github.com/hzqedison/voice-eval-lab.git` → `scripts/setup.ps1`（Windows）または `bash scripts/setup_mac.sh`（macOS）。
- [アーキテクチャ・CLI・プラグイン拡張・CI ゲート](../ARCHITECTURE_AND_CLI.md) · [変更履歴 (CHANGELOG)](../CHANGELOG.md) · [コントリビュートガイド](../../.github/CONTRIBUTING.md) · [サードパーティライセンス](../THIRD_PARTY_LICENSES.md) · [MIT ライセンス](../../LICENSE)
