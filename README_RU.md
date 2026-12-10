<div align="center">

<img src="assets/voice_eval_lab.png" width="88" height="88" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**Флагманская самообучающаяся мультидвижковая лаборатория оценки качества голоса, выровненная под слух человека**  
*Создана для Voice Conversion (VC), TTS и глобальных голосовых продуктов — навсегда решает проблему «высокий машинный балл, плохой звук на слух»*

[简体中文](README.md) | [English](README_EN.md) | [日本語](README_JA.md) | [한국어](README_KO.md) | **Русский** | [Português](README_PT.md) | [Español](README_ES.md)

[![Version](https://img.shields.io/badge/Version-v0.46.0-1A73E8?style=flat-square)](CHANGELOG.md)
[![Engines](https://img.shields.io/badge/Core%20Elite-11%20Models%20(~4.96GB)%20%C2%B7%2021%20Total-1A73E8?style=flat-square)](#4-18-встроенных-open-source-моделей-оценки)
[![Human Alignment](https://img.shields.io/badge/Human%20Alignment-ITU%20MUSHRA%20%2B%20Self--Evolving-0F9D58?style=flat-square)](#1-почему-это-эталонная-станция-оценки-голоса)
[![Speed](https://img.shields.io/badge/Speed-Fast%205%20(~4s)%20%7C%20Hash%20Cache%200.0s-6366F1?style=flat-square)](#1-почему-это-эталонная-станция-оценки-голоса)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20(M1--M4%20%26%20Intel)-137333?style=flat-square)](#6-быстрый-старт-windows--macos)
[![License](https://img.shields.io/badge/License-MIT-5F6368?style=flat-square)](LICENSE)

<br />

<img src="docs/images/en/01_compare_overview.png" width="100%" alt="Обзор интерфейса Voice Eval Lab" />

<sub>▲ Десктоп-станция Google Material 3: глобальная капсула весов и правил в правом верхнем углу, 18/18 готовых моделей, 4 языка UI, Δ к оригиналу, R&D-рекомендации, радар и прослушивание Equal Loudness</sub>

</div>

---

## 1. Почему это эталонная станция оценки голоса

- **21 open-source движок от 15 исследовательских организаций**: UTokyo (UTMOSv2), Microsoft (DistillMOS / DNSMOS / WavLM-SV), TU Berlin (NISQA), Meta (Audiobox), KTH (DNSMOS Pro), CMU VERSA (SpeechBERTScore), **PalabraAI/WeSpeaker (2026 ReDimNet2-B6 ONNX)**, **Alibaba Qwen (2026 Qwen3-ASR 0.6B)**, **Lab260 (2026 Spectra-AASIST3 ONNX)**, PyTorch (SQUIM), OpenAI (Whisper), Alibaba DAMO, Sony/Surrey (SCOREQ), South-Twilight (SingMOS-Pro) и MelodyMachine.
- **Самоэволюция под живой слух (ITU-R BS.1534 MUSHRA + Bradley-Terry Elo)**: встроенные десктоп- и веб-тесты **MUSHRA 0–100** (скрытый якорь 3.5 кГц + отсев небрежных оценщиков), постоянный банк голосов, расчёт **Spearman SRCC / Kendall τ** и автоматическое продвижение весов через **CV Gate**.
- **10 психоакустических «вето-барьеров» + жёсткий порог De-ID + проверка справедливости входа**: защита от утечки исходного голоса (`G1 3.30 / G2 2.60`, режим `mild_beautify`), металлический звон, гул вокодера, скачки F0, сбой формант, 2 мс клики, обрез ВЧ, MidHNR, хрипы, `p20`, потолок штрафов, предупреждение о разном битрейте/SR, стресс-тест `S8_noise_only` и **парный тест Уилкоксона + Fleiss' Kappa**.
- **4-уровневое ускорение и живая консоль AI Aurora**: ленивый старт `< 0.5 с`, резидентный LRU-кэш VRAM (`2x+` быстрее, дрейф `0.0000`), хэш-кэш SHA-256 (`0.0 с` на неизменённых файлах), параллелизм CUDA+CPU, пресет **`Fast 5 (~4 с)`** и анимированная стена прогресса 18 движков.
- **DAW-таймлайн, 4-шаговый мастер, реальный Opus VoIP и CI-гейт**: 14 языковых профилей (включая `ru` с нормализацией `ё/е`), эмуляция **Discord 32k/64k / Game VoIP 24k / Live 48k** через `libopus`, тренды по конкретной модели, нарезка badcase и CI-проверка регрессий.

---

## 2. Преимущества над обычными скриптами

| Проблема | Обычные скрипты | Voice Eval Lab |
| :--- | :--- | :--- |
| **Завышение на «синтетике»** | Жёсткий шумодав звучит как робот, но набирает высокий DNSMOS | **18 движков + 9 психоакустических вето-правил** |
| **Разные вкусы рынков** | Жёстко зашитые веса не подходят для FPS/VTuber/вокала | **ITU MUSHRA + Elo самообучение + 4 региональных пресета** |
| **Долгий прогон и «зависание»** | Последовательная загрузка 18 моделей медленная | **VRAM LRU + хэш-кэш `0.0 с` + CUDA/CPU параллелизм + AI Aurora** |

---

## 3. Обзор интерфейса

<img src="docs/images/en/06_aurora_live_stage.png" width="100%" alt="Живая консоль AI Aurora" />
<img src="docs/images/en/02_timeline_debug.png" width="100%" alt="Посекундный таймлайн" />
<img src="docs/images/en/03_mel_spectrogram.png" width="100%" alt="Мел-спектрограмма" />
<img src="docs/images/en/04_diagnostics_asr.png" width="100%" alt="Диагностика и ASR" />
<img src="docs/images/en/07_mushra_blind.png" width="100%" alt="ITU MUSHRA 0-100" />
<img src="docs/images/en/05_model_cache.png" width="100%" alt="Кэш 18 моделей" />

---

## 4. 18 встроенных open-source моделей оценки

| Группа | Вес (Речь / Вокал) | Движки (12 организаций · 18 моделей) |
| :--- | :---: | :--- |
| **G1. Естественность** | **30% / 35%** | **UTMOSv2** · **Microsoft DistillMOS v7** · **SingMOS-Pro** (🎤) · **NISQA-TTS** · **Meta Audiobox** · **AI Anti-Spoof** · **SCOREQ ONNX** |
| **G2. Акустика и шум** | **30% / 25%** | **NISQA v2** · **Microsoft DNSMOS P.835** · **DNSMOS Pro** (KTH) · **TorchAudio SQUIM** |
| **G3. Разборчивость ASR** | **20% / 10%** | **FunASR Paraformer-zh** · **OpenAI Whisper** (`small` / `large-v3-turbo`) · **SpeechBERTScore** (CMU VERSA) + 40% акустическая чёткость |
| **G4. Тембр, тон и эмоции** | **20% / 30%** | **CAM++ & F0** · **Microsoft WavLM-SV** · **emotion2vec+** · **Вокальный питч** (🎤 65–1100 Гц) |

---

## 5. 14 языковых профилей и эмуляция VoIP

Поддержка `zh / en / ja / ko / ru / pt / es / fr / de / id / vi / th / ar / global`, стресс-набор **S1–S7** и реальное перекодирование **PyAV `libopus`** (Discord / Game VoIP / Live).

---

## 6. Быстрый старт (Windows & macOS)

```bash
git clone https://github.com/hzqedison/voice-eval-lab.git
cd voice-eval-lab
```

- **Windows**: запустите [`VoiceEvalLab.exe`](VoiceEvalLab.exe) или [`VoiceTestWizard.exe`](VoiceTestWizard.exe).
- **macOS (M1–M4 / Intel)**: откройте [`VoiceEvalLab.app`](VoiceEvalLab.app) или выполните `bash setup_mac.sh && open VoiceEvalLab.app`.

```bash
.venv/bin/python eval_vc.py --lang ru --voip discord_32k compare ours.mp3 comp.mp3 --source src.wav --names Наша Конкурент
.venv/bin/python eval_vc.py ci-gate --baseline results/history/run_old.json --current results/history/run_new.json --max-drop 0.05
.venv/bin/python -m unittest discover -s tests -v
```

Лицензия: **[MIT License](LICENSE)** ｜ Список моделей: **[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)**
