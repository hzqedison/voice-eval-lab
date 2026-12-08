<div align="center">

<img src="assets/voice_eval_lab.png" width="88" height="88" alt="Voice Eval Lab Logo" />

# Voice Eval Lab

**Модульная мультиязычная лаборатория объективной оценки качества речи**  
*Создана для Voice Conversion (VC), синтеза речи (TTS) и международных голосовых продуктов — приближает объективные метрики к живому слуху*

[简体中文](README.md) | [English](README_EN.md) | [日本語](README_JA.md) | [한국어](README_KO.md) | **Русский** | [Português](README_PT.md) | [Español](README_ES.md)

[![Version](https://img.shields.io/badge/Version-v0.26.0-1A73E8?style=flat-square)](CHANGELOG.md)
[![Engines](https://img.shields.io/badge/Open--Source%20Engines-13%20Models%20%C2%B7%209%20Orgs-1A73E8?style=flat-square)](#4-13-встроенных-open-source-моделей-оценки)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20(M1--M4%20%26%20Intel)-137333?style=flat-square)](#6-быстрый-старт-windows--macos)
[![Determinism](https://img.shields.io/badge/Reproducibility-0.0000%20Zero%20Drift-0F9D58?style=flat-square)](#2-зачем-нужен-voice-eval-lab)
[![License](https://img.shields.io/badge/License-MIT-5F6368?style=flat-square)](LICENSE)

<br />

<img src="docs/images/en/01_compare_overview.png" width="100%" alt="Обзор интерфейса Voice Eval Lab" />

<sub>▲ Десктоп-станция на базе Google Material 3: горячее переключение UI (简体中文 / English / 日本語 / 한국어), относительный столбец Δ к оригиналу, приоритизированные R&D-рекомендации, радар по 4 осям, выровненное прослушивание и экспорт AI-лога</sub>

</div>

---

## 1. Ключевые возможности

- **13 авторитетных open-source движков от 9 организаций**: объединяет модели UTokyo Sarulab, TU Berlin, Meta Research, Microsoft Research (DNSMOS & WavLM-SV), PyTorch, OpenAI, Alibaba DAMO, Sony/Surrey и MelodyMachine (антиспуфинг/AI-детекция) по 4 осям (Естественность, Акустика, Разборчивость, Стабильность/Целевой тембр/Эмоции).
- **Психоакустическое выравнивание под слух человека**:
  - **Контроль активной речи (VAD 25 мс)**: паузы в начале и конце записи не занижают оконные оценки MOS.
  - **Штраф худших 20% фрагментов (`p20`)**: формула `0.78×среднее + 0.22×p20` на `UTMOSv2` и `SCOREQ` отлавливает даже короткие срывы вокодера.
  - **Эффективная полоса 98% и чёткость `MidHNR`**: выявляет «глухие» апсемплы 48 кГц с обрезом выше 3.7 кГц, монотонную интонацию (F0) и хриплое/смазанное дыхание на сетке 0.5 с.
  - **DAW-таймлайн с точностью до миллисекунд (`MM:SS.mmm`) и A-B лупом**: кэширование VBR MP3/M4A в точный PCM исключает рассинхрон плеера; доступны **переход к предыдущему/следующему артефакту (`[` / `]`)**, **выделение области цикла A-B мышью** и **мгновенное переключение модели без сброса позиции (`1–9` / `Tab`)**.
  - **Столбец `Δ к оригиналу`, слот целевого голоса и R&D-рекомендации**: добавлен опциональный слот **Target Reference Voice** (сверка тембра через CAM++ и WavLM-SV), авто-подсветка провалов (`Δ ≤ -0.35`), советы по синтетическим артефактам, басу 60–300 Гц и спаду F0, а также автоматический ASR оригинала при отсутствии ручного текста.
- **Ускоренная 3-поточная загрузка моделей и офлайн-пакеты**: замер реальной скорости зеркал (с защитой от обхода `hf_xet`), автоматический обход нерабочих локальных прокси, диагностический лог без утечки личных путей и экспорт/импорт `models_cache.zip`.

---

## 2. Зачем нужен Voice Eval Lab?

| Проблема оценки | Ограничение обычных скриптов | Решение в Voice Eval Lab |
| :--- | :--- | :--- |
| **Перекос одной метрики** | Сильное шумоподавление «как из бочки» завышает DNSMOS | **Кросс-валидация 13 моделей в 4 группах (включая AI-антиспуфинг и WavLM-SV)** |
| **Провалы на тишине** | Паузы портят минимальный скользящий MOS | **Порог активной речи по кадрам 25 мс** |
| **Сглаживание артефактов** | Краткий сбой на 2 с не виден в среднем за 30 с | **Взвешивание `p20` + прыжок по меткам и A-B цикл** |
| **Искажение громкостью** | Более громкий вариант кажется субъективно лучше | **Выравнивание громкости (`-22 dBFS`)** при прослушивании |
| **Ошибочный язык ASR** | Запуск китайского ASR на русской/английской речи | **Автомаршрутизация языка**: Whisper WER/CER с нормализацией `ё/е` |

```mermaid
flowchart LR
    A["Входное аудио\nОригинал / Кандидаты VC / Пакетные папки"] --> B["Декодирование и полный DSP\nRMS · Шум · 98% полоса · F0 динамика"]
    B --> C{"Языковой профиль\nzh / en / ru / pt / es / ja / ko / global"}
    C --> G1["G1 Естественность (30%)\nUTMOSv2 · NISQA-TTS · Audiobox · AI Auth · SCOREQ"]
    C --> G2["G2 Акустика и шум (30%)\nNISQA v2 · DNSMOS · SQUIM"]
    C --> G3["G3 Разборчивость ASR (20%)\nFunASR (zh) · Whisper (99 языков)"]
    C --> G4["G4 Тембр, цель и эмоции (20%)\nCAM++ · WavLM-SV · F0 просодия · emotion2vec+"]
    G1 & G2 & G3 & G4 --> D["Психоакустика p20\nДетерминизм 0.0000 и рекомендации"]
    D --> E["Отчёты\nS/A/B/C · Δ к базе · Радар · DAW таймлайн · Excel"]
```

---

## 3. Обзор интерфейса

<img src="docs/images/en/02_timeline_debug.png" width="100%" alt="Посекундный таймлайн" />

<img src="docs/images/en/03_mel_spectrogram.png" width="100%" alt="Мел-спектрограмма" />

<img src="docs/images/en/04_diagnostics_asr.png" width="100%" alt="Диагностика и ASR" />

<img src="docs/images/en/05_model_cache.png" width="100%" alt="Кэш моделей" />

---

## 4. 13 встроенных open-source моделей оценки

| Группа | Вес | Движки |
| :--- | :---: | :--- |
| **G1. Естественность** | **30%** | **UTMOSv2** (UTokyo) · **NISQA-TTS** (TUB) · **Meta Audiobox** (PQ/CE) · **AI Authenticity** (MelodyMachine Wav2Vec2) · **SCOREQ ONNX** (Sony/Surrey) |
| **G2. Акустика** | **30%** | **NISQA v2** · **Microsoft DNSMOS P.835** · **TorchAudio SQUIM** (PESQ/STOI/SI-SDR) |
| **G3. Разборчивость** | **20%** | **FunASR Paraformer-zh** (`zh` CER) · **OpenAI Whisper-small** (99 языков WER/CER) |
| **G4. Стабильность и цель** | **20%** | **CAM++ & F0 просодия** (3D-Speaker) · **Microsoft WavLM-SV** (кросс-языковой x-vector) · **emotion2vec+** (9 универсальных эмоций) |

---

## 5. Поддерживаемые языковые профили речи

| Профиль | Код | Активный ASR | Метрика | Сценарий |
| :--- | :---: | :--- | :---: | :--- |
| **Китайский** | `zh` | FunASR Paraformer-zh | **CER** | Китайский VC, стриминг, TTS |
| **Английский** | `en` | OpenAI Whisper-small | **WER** | Английский VC и озвучка |
| **Русский** | `ru` | OpenAI Whisper-small | **WER** (норм. `ё/е`) | Голосовой чат в FPS/играх на русском |
| **Португальский (Бр.)** | `pt` | OpenAI Whisper-small | **WER** (NFC) | Бразильский VC, GTA RP |
| **Испанский** | `es` | OpenAI Whisper-small | **WER** (NFC) | Латам и испаноязычный VC / TTS |
| **Японский** | `ja` | OpenAI Whisper-small | **CER** | Японский VC и VTuber |
| **Корейский** | `ko` | OpenAI Whisper-small | **CER** | Корейский VC и TTS |
| **Мультиязычный** | `global` | OpenAI Whisper-small | **WER / CER** | Смешанная речь на 99 языках |

---

## 6. Быстрый старт (Windows & macOS)

```bash
git clone https://github.com/hzqedison/voice-eval-lab.git
cd voice-eval-lab
```

- **Windows**: запустите [`VoiceEvalLab.exe`](VoiceEvalLab.exe) или 4-шаговый мастер [`VoiceTestWizard.exe`](VoiceTestWizard.exe) (при первом запуске автоматически настроит `.venv` через [`setup.ps1`](setup.ps1)).
- **macOS (Apple Silicon / Intel)**: откройте [`VoiceEvalLab.app`](VoiceEvalLab.app) или выполните `bash setup_mac.sh && open VoiceEvalLab.app`.

---

## 7. Локальный кэш, плагины и CLI

Все веса хранятся строго внутри `models_cache/`. Используйте экспорт/импорт `models_cache.zip` во вкладке кэша для переноса команде без интернета. Добавление новой модели — 1 файл в [`vc_eval/engines/`](vc_eval/engines/).

```bash
.venv/bin/python eval_vc.py --lang ru compare cand.wav base.wav --source src.wav --names Cand Base
.venv/bin/python -m unittest discover -s tests -v
```

Лицензия: **[MIT License](LICENSE)** · Благодарности: **[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)** · Вклад: **[CONTRIBUTING.md](CONTRIBUTING.md)**
