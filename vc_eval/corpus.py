"""T3: Multi-language gaming voice corpus fetcher, prompt scripts & 4-condition acoustic synthesizer."""

from __future__ import annotations

import csv
import io
import os
import tarfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import librosa
import numpy as np
import pandas as pd
import soundfile as sf

from .audio_io import AUDIO_EXTS, LOSSLESS_EXTS, load_audio_multi, resample_deterministic
from .net_env import configure_hf_mirror, configure_local_model_cache

FLEURS_LANG_MAP: Dict[str, str] = {
    "zh": "cmn_hans_cn",
    "en": "en_us",
    "en_gb": "en_gb",
    "en_in": "en_in",
    "ru": "ru_ru",
    "pt": "pt_br",
    "es": "es_419",
    "ja": "ja_jp",
    "ko": "ko_kr",
    "fr": "fr_fr",
    "de": "de_de",
    "id": "id_id",
    "vi": "vi_vn",
    "th": "th_th",
    "ar": "ar_eg",
}

CONDITION_DIRS: Tuple[Tuple[str, str], ...] = (
    ("S1", "S1_clean"),
    ("S2", "S2_keyboard"),
    ("S3", "S3_shout"),
    ("S4", "S4_fast"),
)

STRESS_CONDITION_DIRS: Tuple[Tuple[str, str], ...] = (
    ("S5", "S5_whisper_breath"),
    ("S6", "S6_bgm_bleed"),
    ("S7", "S7_vocalization_burst"),
    ("S8", "S8_noise_only"),
)

EXTENDED_CONDITION_DIRS: Tuple[Tuple[str, str], ...] = CONDITION_DIRS + STRESS_CONDITION_DIRS

# Ready-to-read 12-line gaming voice acting scripts (covering S1/S2/S3/S4 + phonetic edge cases)
GAMING_SCRIPTS: Dict[str, List[Dict[str, str]]] = {
    "zh": [
        {"id": "zh_01", "cond": "S1", "gender": "M", "text": "兄弟们，今晚这把排位咱们稳一点打，先拿中路视野，别单独去野区瞎逛。"},
        {"id": "zh_02", "cond": "S1", "gender": "M", "text": "我这边刚换了一套麦克风和声卡参数，你帮我仔细听听看像不像真人说话，有没有闷罐或者电流声。"},
        {"id": "zh_03", "cond": "S1", "gender": "F", "text": "欢迎来到语音实验室测试，今天天气还挺舒服的，一会儿下播一起去吃火锅吧，记得叫上老陈。"},
        {"id": "zh_04", "cond": "S2", "gender": "M", "text": "B点包匪已经进沙地了，等下我闪光弹弹墙之后直接拉出去清点，烟雾弹封在警家过道。"},
        {"id": "zh_05", "cond": "S2", "gender": "M", "text": "等等，我先敲一下配置把键位改回来，键盘声音有点大你别介意，能听清我报点就行。"},
        {"id": "zh_06", "cond": "S2", "gender": "F", "text": "我技能全在冷却中，还有五秒钟好，你们先拉扯别硬接团，我绕后帮你们补个控制。"},
        {"id": "zh_07", "cond": "S3", "gender": "M", "text": "漂亮漂亮！这波反杀太帅了哈哈哈！对面打野肯定没想到我蹲在草里，快推高地别回家！"},
        {"id": "zh_08", "cond": "S3", "gender": "M", "text": "左边两个左边两个！大残大残！快奶我一口啊兄弟！他没子弹了直接冲脸干掉他！"},
        {"id": "zh_09", "cond": "S3", "gender": "F", "text": "哇塞这个残局一打三居然都能翻盘！笑死我了，刚才手都在抖，差点以为要被刀了！"},
        {"id": "zh_10", "cond": "S4", "gender": "M", "text": "中路消失两个可能往小道摸了，狙击手盯好二楼窗台，我小声摸过去偷他们背身别出声。"},
        {"id": "zh_11", "cond": "S4", "gender": "M", "text": "三十秒转A大，两颗闪光一颗火全往包点里灌，打完第一枪立刻拉回掩体别贪枪。"},
        {"id": "zh_12", "cond": "S4", "gender": "F", "text": "嘘别说话，我听到包点箱子后面有切枪的脚步声了，就在右手边贴墙蹲着，准备三二一一起拉。"},
    ],
    "en": [
        {"id": "en_01", "cond": "S1", "gender": "M", "text": "Hey team, let's play slow around mid control this round and save utility for the late execute."},
        {"id": "en_02", "cond": "S1", "gender": "F", "text": "Testing my new voice setup on Discord right now, let me know if it sounds natural without metallic harshness."},
        {"id": "en_03", "cond": "S2", "gender": "M", "text": "One lit eighty heaven, rotating toward A site through connector, dropping smoke for the cross."},
        {"id": "en_04", "cond": "S3", "gender": "M", "text": "Watch left watch left! He is one shot behind the box! Nice clutch, let's go!"},
        {"id": "en_05", "cond": "S4", "gender": "F", "text": "Whispering right now so listen closely, two footsteps creeping quietly up short stairs, swing on three two one."},
    ],
    "ru": [
        {"id": "ru_01", "cond": "S1", "gender": "M", "text": "Ребята, давайте сыграем спокойно через центр карты и сохраним гранаты для выхода на точку."},
        {"id": "ru_02", "cond": "S2", "gender": "M", "text": "Один на миде с маленьким здоровьем, даю флешку и сразу выхожу проверять правый угол."},
        {"id": "ru_03", "cond": "S3", "gender": "M", "text": "Красавчик! Просто лучший клатч, ха-ха-ха! Осторожно слева, он уже без патронов, добивай его быстрее!"},
        {"id": "ru_04", "cond": "S4", "gender": "F", "text": "Тише, я слышу шаги за ящиком на точке Б, держим прицел и выходим строго на счёт три."},
    ],
    "pt": [
        {"id": "pt_01", "cond": "S1", "gender": "M", "text": "Galera, vamos jogar com calma dominando o meio primeiro e guardar as granadas para entrar no bomb."},
        {"id": "pt_02", "cond": "S2", "gender": "M", "text": "Tem um miado no céu da A, tô jogando a smoke e rotacionando rápido pelo corredor."},
        {"id": "pt_03", "cond": "S3", "gender": "M", "text": "Boa mano, que jogada absurda, hahaha! Olha a esquerda, ele tá sem bala, avança logo!"},
        {"id": "pt_04", "cond": "S4", "gender": "F", "text": "Fala baixo agora, ouvi dois passos atrás da caixa, vamos abrir juntos no três dois um."},
    ],
    "es": [
        {"id": "es_01", "cond": "S1", "gender": "M", "text": "Equipo, juguemos tranquilo por medio esta ronda y guardemos utilidades para entrar al sitio."},
        {"id": "es_02", "cond": "S2", "gender": "F", "text": "Uno tocado en cielo de A, tiro humo en conector y roto rápido por corta."},
        {"id": "es_03", "cond": "S3", "gender": "M", "text": "¡Buenísimo clutch, jajaja! ¡Cuidado izquierda, está a un tiro detrás de la caja, empújenlo!"},
        {"id": "es_04", "cond": "S4", "gender": "F", "text": "Shh habla bajito, escuché dos pasos subiendo las escaleras, salimos en tres dos uno."},
    ],
    "ja": [
        {"id": "ja_01", "cond": "S1", "gender": "F", "text": "みんな、このラウンドはミッドの視界を取ってからゆっくり動こう、スキルは温存ね。"},
        {"id": "ja_02", "cond": "S2", "gender": "M", "text": "Aヘブン残りわずか、スモーク焚いてショートからカバー入るからちょっと待って。"},
        {"id": "ja_03", "cond": "S3", "gender": "F", "text": "ナイスナイス！今のクラッチやばすぎハハハ！左にまだ一人いる、そのまま押し切って！"},
        {"id": "ja_04", "cond": "S4", "gender": "M", "text": "しーっ小声で、箱の裏に足音二つ聞こえた、カウント三二一で同時にピークしよう。"},
    ],
    "ko": [
        {"id": "ko_01", "cond": "S1", "gender": "F", "text": "다들 이번 라운드는 미드 시야 먼저 잡고 천천히 들어가자, 스킬 아껴둬."},
        {"id": "ko_02", "cond": "S2", "gender": "M", "text": "A 헤븐 한 명 반피야, 연막 던지고 숏으로 빠르게 백업 갈게 잠깐만."},
        {"id": "ko_03", "cond": "S3", "gender": "F", "text": "나이스 클러치! 미쳤다 하하하! 왼쪽 한 명 남았어 총알 없으니까 바로 밀어!"},
        {"id": "ko_04", "cond": "S4", "gender": "M", "text": "조용히 해봐, 박스 뒤에 발소리 두 명 들렸어, 셋 둘 하나 하면 동시에 피킹하자."},
    ],
    "fr": [
        {"id": "fr_01", "cond": "S1", "gender": "M", "text": "Les gars, on joue calme au mid cette manche et on garde nos fumigènes pour l'entrée sur site."},
        {"id": "fr_02", "cond": "S2", "gender": "F", "text": "Un joueur touché sur A, je mets une smoke et je décale par le couloir maintenant."},
        {"id": "fr_03", "cond": "S3", "gender": "M", "text": "Incroyable ce clutch, hahaha ! Attention à gauche derrière la caisse, il n'a plus de balles !"},
        {"id": "fr_04", "cond": "S4", "gender": "F", "text": "Chut parle doucement, deux pas sur les escaliers, on décale ensemble à trois deux un."},
    ],
    "de": [
        {"id": "de_01", "cond": "S1", "gender": "M", "text": "Leute, wir spielen diese Runde ruhig über die Mitte und sparen die Granaten für den späten Push."},
        {"id": "de_02", "cond": "S2", "gender": "F", "text": "Einer low auf A, ich werfe die Smoke und rotiere sofort durch den Gang."},
        {"id": "de_03", "cond": "S3", "gender": "M", "text": "Mega Clutch, hahaha! Pass links auf hinter der Kiste, er hat keine Munition mehr!"},
        {"id": "de_04", "cond": "S4", "gender": "F", "text": "Psst ganz leise, ich höre zwei Schritte auf der Treppe, wir peeken bei drei zwei eins."},
    ],
    "id": [
        {"id": "id_01", "cond": "S1", "gender": "M", "text": "Teman-teman, ronde ini main pelan dulu kontrol mid dan simpan skill buat masuk site nanti."},
        {"id": "id_02", "cond": "S2", "gender": "F", "text": "Satu low di site A, aku lempar smoke dulu terus rotasi cepat lewat mid."},
        {"id": "id_03", "cond": "S3", "gender": "M", "text": "Gila clutch banget haha! Awas kiri di balik kotak, pelurunya udah habis gas terus!"},
        {"id": "id_04", "cond": "S4", "gender": "F", "text": "Sttt pelan-pelan, aku dengar langkah kaki di tangga, siap rush bareng tiga dua satu."},
    ],
    "vi": [
        {"id": "vi_01", "cond": "S1", "gender": "M", "text": "Anh em ơi vòng này đánh chậm kiểm soát đường giữa rồi giữ kỹ năng để vào site sau nhé."},
        {"id": "vi_02", "cond": "S2", "gender": "F", "text": "Một đứa yếu máu ở khu A, mình ném khói rồi xoay sang hỗ trợ ngay đây."},
        {"id": "vi_03", "cond": "S3", "gender": "M", "text": "Quá đỉnh pha clutch luôn hahaha! Coi chừng bên trái sau thùng, nó hết đạn rồi đẩy lên!"},
        {"id": "vi_04", "cond": "S4", "gender": "F", "text": "Suỵt nói nhỏ thôi, nghe tiếng bước chân trên cầu thang rồi, chuẩn bị ba hai một đẩy."},
    ],
    "th": [
        {"id": "th_01", "cond": "S1", "gender": "F", "text": "ทุกคนรอบนี้เล่นช้าคุมกลางก่อนนะ เก็บสกิลไว้ใช้ตอนเข้าจุดทีหลัง"},
        {"id": "th_02", "cond": "S2", "gender": "M", "text": "มีตัวเจ็บหนักตรงจุดเอ กำลังปาสโมคแล้วหมุนไปช่วยทันที"},
        {"id": "th_03", "cond": "S3", "gender": "F", "text": "สวยมากคลัตช์สุดยอด ฮ่าๆๆ ระวังซ้ายหลังกล่อง กระสุนหมดแล้วบุกเลย"},
        {"id": "th_04", "cond": "S4", "gender": "M", "text": "ชู่ว์เบาเสียงหน่อย ได้ยินเสียงฝีเท้าบนบันได เตรียมพร้อมสามสองหนึ่งออกพร้อมกัน"},
    ],
    "ar": [
        {"id": "ar_01", "cond": "S1", "gender": "M", "text": "يا شباب لنلعب بهدوء في الوسط هذه الجولة ونحتفظ بالأدوات للهجوم المتأخر."},
        {"id": "ar_02", "cond": "S2", "gender": "F", "text": "هناك لاعب مصاب في الموقع أ، سألقي الدخان وأتحرك بسرعة من الممر."},
        {"id": "ar_03", "cond": "S3", "gender": "M", "text": "لقطة رائعة جدا هههه! انتبه على اليسار خلف الصندوق، لقد نفدت ذخيرته تقدموا!"},
        {"id": "ar_04", "cond": "S4", "gender": "F", "text": "اخفضوا الصوت، أسمع خطوات على الدرج، نستعد للهجوم معاً عند ثلاثة اثنان واحد."},
    ],
}


def export_recording_script_md(out_path: str | Path, lang: str = "zh") -> Path:
    """Export clean, ready-to-read gaming voice acting prompts to Markdown."""
    code = (lang or "zh").lower()
    rows = GAMING_SCRIPTS.get(code, GAMING_SCRIPTS["zh"])
    lines = [
        f"# Voice Eval Lab · Recording Script ({code.upper()})",
        "",
        "> 建议录制规范：用你日常游戏耳机/桌面麦，安静环境下以 `.wav`（48 kHz 16-bit 或 24-bit）录成单独文件，`S1` 安静说完，`S2` 边打机械键盘边说，`S3` 真情实感大喊/大笑，`S4` 加快语速或气声报点；每个文件名对应左侧 `ID`（如 `zh_01.wav`）。",
        "",
        "| File ID | Condition | Voice | Acting Tip | Script Text (照着念即可) |",
        "| :--- | :---: | :---: | :--- | :--- |",
    ]
    cond_tips = {
        "S1": "安静麦·正常自然语速语调",
        "S2": "机械键盘·边敲键盘/点鼠标边说",
        "S3": "团战爆发·高音量喊麦与自然大笑",
        "S4": "快语速报点·急促连读 / 结尾轻声",
    }
    for r in rows:
        lines.append(f"| `{r['id']}.wav` | **{r['cond']}** | {r['gender']} | {cond_tips.get(r['cond'], '')} | {r['text']} |")

    fp = Path(out_path)
    fp.parent.mkdir(parents=True, exist_ok=True)
    fp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return fp


def _load_mono_at_sr(path: str | Path, sr: int = 48000) -> np.ndarray:
    p = Path(path)
    if p.suffix.lower() in LOSSLESS_EXTS:
        try:
            data, orig_sr = sf.read(str(p), dtype="float32", always_2d=True)
            mono = np.clip(data.mean(axis=1).astype(np.float32), -1.0, 1.0)
            return resample_deterministic(mono, int(orig_sr), sr)
        except Exception:
            pass
    orig, _, wav_48k, orig_sr = load_audio_multi(str(p))
    if sr == 48000:
        return np.asarray(wav_48k, dtype=np.float32).reshape(-1)
    return resample_deterministic(orig, int(orig_sr), sr)


def _active_speech_rms(wav: np.ndarray, sr: int) -> float:
    arr = np.asarray(wav, dtype=np.float32).reshape(-1)
    frame_len = max(1, int(0.025 * sr))
    n_f = len(arr) // frame_len
    if n_f > 0:
        f_rms = np.sqrt(np.mean(arr[: n_f * frame_len].reshape(n_f, frame_len) ** 2, axis=1) + 1e-10)
        act = f_rms[f_rms > 0.01]
        if len(act):
            return float(np.sqrt(np.mean(act ** 2) + 1e-10))
    return float(np.sqrt(np.mean(arr ** 2) + 1e-10))


def synthesize_mechanical_keyboard_noise(
    n_samples: int,
    sr: int = 48000,
    clicks_per_sec: float = 6.0,
    seed: int = 42,
) -> np.ndarray:
    """Synthesize realistic deterministic mechanical-switch keyclicks + mouse micro-clicks."""
    rng = np.random.default_rng(seed)
    out = np.zeros(n_samples, dtype=np.float32)
    dur = n_samples / float(sr)
    n_clicks = max(1, int(round(dur * clicks_per_sec)))

    # Cluster click timestamps into typing bursts plus occasional mouse double-clicks
    raw_times = np.sort(rng.uniform(0.05, max(0.06, dur - 0.08), size=n_clicks))
    click_len = int(0.045 * sr)
    tc = np.arange(click_len, dtype=np.float32) / float(sr)

    for t_s in raw_times:
        st = int(round(t_s * sr))
        ed = min(n_samples, st + click_len)
        m = ed - st
        if m <= 0:
            continue
        t_sub = tc[:m]
        # Crisp tactile click transient (2.5-6.5 kHz) + housing thock (420-880 Hz)
        f_hi = float(rng.uniform(2600.0, 6200.0))
        f_lo = float(rng.uniform(420.0, 880.0))
        amp = float(rng.uniform(0.45, 1.0))
        transient = (
            0.70 * np.exp(-t_sub / 0.0022) * np.sin(2.0 * np.pi * f_hi * t_sub + rng.uniform(0, 6.28))
            + 0.45 * np.exp(-t_sub / 0.0085) * np.sin(2.0 * np.pi * f_lo * t_sub)
            + 0.28 * np.exp(-t_sub / 0.0035) * rng.normal(0.0, 1.0, size=m)
        ).astype(np.float32)
        out[st:ed] += amp * transient

        # ~18% chance of mouse double-click / key release clack 22ms later
        if rng.random() < 0.18:
            st2 = st + int(0.022 * sr)
            ed2 = min(n_samples, st2 + m)
            if ed2 > st2:
                out[st2:ed2] += 0.52 * transient[: ed2 - st2]

    # Subtle room mic self-noise floor (-58 dBFS relative)
    out += rng.normal(0.0, 0.0025, size=n_samples).astype(np.float32)
    peak = float(np.max(np.abs(out)) + 1e-8)
    return (out / peak * 0.85).astype(np.float32)


def synthesize_noise_only_clip(
    duration_sec: float = 10.0,
    sr: int = 48000,
    seed: int = 42,
) -> np.ndarray:
    """Synthesize deterministic 10s pure non-speech stress clip (mechanical keyboard + mouse double-clicks + subtle fan floor).

    Used for S8_noise_only anti-hallucination testing: any voiced human-like output after a VC model indicates false triggering.
    """
    from scipy import signal as sps

    n_samples = max(sr, int(round(duration_sec * sr)))
    rng = np.random.default_rng(seed + 808)

    # 1. Mechanical keyboard typing bursts (zero vocal speech)
    kb = synthesize_mechanical_keyboard_noise(n_samples, sr=sr, clicks_per_sec=5.5, seed=seed + 81)
    out = (kb * 0.32).astype(np.float32)

    # 2. Explicit mouse double-clicks (crisp 3.2-7.5 kHz micro-switch pairs, 22ms apart)
    n_mouse = max(3, int(round(duration_sec * 0.7)))
    m_times = np.sort(rng.uniform(0.35, max(0.5, duration_sec - 0.35), size=n_mouse))
    c_len = int(0.012 * sr)
    tm = np.arange(c_len, dtype=np.float32) / float(sr)
    gap_dbl = int(0.024 * sr)
    for t_s in m_times:
        f_sw = float(rng.uniform(3400.0, 7200.0))
        pulse = (
            0.75 * np.exp(-tm / 0.0014) * np.sin(2.0 * np.pi * f_sw * tm)
            + 0.35 * np.exp(-tm / 0.0020) * rng.normal(0.0, 1.0, size=c_len)
        ).astype(np.float32)
        pulse = pulse / (float(np.max(np.abs(pulse))) + 1e-8) * float(rng.uniform(0.18, 0.34))
        for offset in (0, gap_dbl):
            st = int(round(t_s * sr)) + offset
            ed = min(n_samples, st + c_len)
            if ed > st:
                out[st:ed] += pulse[: ed - st]

    # 3. Gentle PC case fan broadband floor (band-limited 120-1600 Hz, ~-44 dBFS, aperiodic)
    raw_fan = rng.normal(0.0, 1.0, size=n_samples).astype(np.float64)
    sos_fan = sps.butter(2, [120.0, min(1600.0, sr * 0.4)], btype="bandpass", fs=sr, output="sos")
    fan = sps.sosfiltfilt(sos_fan, raw_fan).astype(np.float32)
    fan_rms = float(np.sqrt(np.mean(fan ** 2) + 1e-12))
    out += (fan / fan_rms * 0.0065).astype(np.float32)

    return np.clip(out, -0.85, 0.85).astype(np.float32)


def mix_at_active_snr(speech: np.ndarray, noise: np.ndarray, sr: int, snr_db: float = 12.0) -> np.ndarray:
    """Mix background/transient noise into `speech` at exact target active-speech SNR (dB)."""
    sp = np.asarray(speech, dtype=np.float32).reshape(-1)
    nz = np.asarray(noise, dtype=np.float32).reshape(-1)
    if len(nz) < len(sp):
        reps = int(np.ceil(len(sp) / max(1, len(nz))))
        nz = np.tile(nz, reps)
    nz = nz[: len(sp)]

    sp_rms = max(1e-6, _active_speech_rms(sp, sr=sr))
    nz_rms = max(1e-6, float(np.sqrt(np.mean(nz * nz) + 1e-10)))
    target_nz_rms = sp_rms / (10.0 ** (float(snr_db) / 20.0))
    scaled_nz = nz * (target_nz_rms / nz_rms)

    mixed = sp + scaled_nz
    peak = float(np.max(np.abs(mixed)))
    if peak > 0.94:
        mixed = mixed * (0.94 / peak)
    return np.clip(mixed, -1.0, 1.0).astype(np.float32)


def apply_shout_burst(speech: np.ndarray, sr: int, boost_db: float = 7.5) -> np.ndarray:
    """Simulate sudden teamfight callout shout / near-clipping dynamic surge in the middle third."""
    sp = np.asarray(speech, dtype=np.float32).copy().reshape(-1)
    n = len(sp)
    if n < int(0.5 * sr):
        return sp

    gain_env = np.ones(n, dtype=np.float32)
    c1, c2 = int(0.32 * n), int(0.72 * n)
    ramp = max(1, int(0.08 * sr))
    peak_gain = float(10.0 ** (float(boost_db) / 20.0))

    if c2 > c1 + 2 * ramp:
        gain_env[c1 : c1 + ramp] = np.linspace(1.0, peak_gain, ramp, dtype=np.float32)
        gain_env[c1 + ramp : c2 - ramp] = peak_gain
        gain_env[c2 - ramp : c2] = np.linspace(peak_gain, 1.0, ramp, dtype=np.float32)

    boosted = sp * gain_env
    # Soft-clip limiter peaking around -0.8 dBFS (0.91) to emulate loud gaming mic excitation
    threshold = 0.72
    over = np.abs(boosted) > threshold
    if np.any(over):
        sign = np.sign(boosted[over])
        excess = np.abs(boosted[over]) - threshold
        boosted[over] = sign * (threshold + 0.19 * np.tanh(excess / 0.35))
    return np.clip(boosted, -0.95, 0.95).astype(np.float32)


def apply_fast_callout(speech: np.ndarray, sr: int, rate: float = 1.18) -> np.ndarray:
    """Apply pitch-preserving time stretch (1.18x) to emulate rapid gaming callouts."""
    sp = np.asarray(speech, dtype=np.float32).reshape(-1)
    if len(sp) < int(0.4 * sr) or abs(float(rate) - 1.0) < 1e-3:
        return sp
    stretched = librosa.effects.time_stretch(sp, rate=float(rate)).astype(np.float32)
    return np.clip(stretched, -0.98, 0.98).astype(np.float32)


def apply_whisper_breath(speech: np.ndarray, sr: int = 48000, seed: int = 42) -> np.ndarray:
    """S5: Emulate intimate breathy whisper / ASMR close-mic speech (attenuated pitch + aspiration noise)."""
    from scipy import signal as sps

    sp = np.asarray(speech, dtype=np.float32).reshape(-1)
    if len(sp) < int(0.2 * sr):
        return sp
    rng = np.random.default_rng(seed)
    # Attenuate chest fundamental (<260 Hz) while extracting envelope-following aspiration hiss (1.2-6 kHz)
    sos_hp = sps.butter(4, 280.0, btype="highpass", fs=sr, output="sos")
    sp_hp = sps.sosfiltfilt(sos_hp, sp.astype(np.float64)).astype(np.float32)

    win = max(1, int(0.020 * sr))
    env = np.convolve(np.abs(sp_hp), np.ones(win, dtype=np.float32) / float(win), mode="same")
    white = rng.normal(0.0, 1.0, size=len(sp_hp)).astype(np.float64)
    sos_air = sps.butter(3, [1100.0, min(6500.0, sr * 0.42)], btype="bandpass", fs=sr, output="sos")
    air = sps.sosfiltfilt(sos_air, white).astype(np.float32)
    air = air / (float(np.std(air)) + 1e-6)
    whisper = 0.36 * sp_hp + 0.55 * env * air
    # Whisper sits roughly 8-9 dB quieter than normal conversational speech
    cur = max(1e-6, _active_speech_rms(whisper, sr=sr))
    tgt = 10.0 ** (-30.0 / 20.0)
    out = whisper * (tgt / cur)
    return np.clip(out, -0.85, 0.85).astype(np.float32)


def synthesize_game_bgm_bleed(n_samples: int, sr: int = 48000, seed: int = 42) -> np.ndarray:
    """S6 helper: Synthesize deterministic game soundtrack + synth combat pulse bed for speaker-bleed stress."""
    rng = np.random.default_rng(seed)
    t = np.arange(n_samples, dtype=np.float64) / float(sr)
    # Warm low-mid synth pad chord + 125 BPM rhythmic pulse + crisp hi-hat burst
    chord = (
        0.35 * np.sin(2.0 * np.pi * 130.81 * t)
        + 0.25 * np.sin(2.0 * np.pi * 196.00 * t)
        + 0.20 * np.sin(2.0 * np.pi * 246.94 * t)
        + 0.15 * np.sin(2.0 * np.pi * 329.63 * t)
    )
    beat = 0.55 + 0.45 * np.maximum(0.0, np.sin(2.0 * np.pi * (125.0 / 60.0) * t)) ** 4
    hihat = rng.normal(0.0, 0.08, size=n_samples) * (np.maximum(0.0, np.sin(2.0 * np.pi * (250.0 / 60.0) * t)) ** 12)
    bed = (chord * beat + hihat).astype(np.float32)
    peak = float(np.max(np.abs(bed)) + 1e-8)
    return (bed / peak * 0.80).astype(np.float32)


def apply_vocalization_burst(speech: np.ndarray, sr: int = 48000, seed: int = 42) -> np.ndarray:
    """S7: Stress non-speech vocalization bursts (rapid ha-ha staccato pulses + cough/exhale transient)."""
    from scipy import signal as sps

    sp = np.asarray(speech, dtype=np.float32).copy().reshape(-1)
    n = len(sp)
    if n < int(0.8 * sr):
        return sp
    rng = np.random.default_rng(seed)

    # Inject 4 rapid laugh-like AM pulses at ~0.35s..0.75s region + breathy cough transient at 0.82*n
    burst_dur = min(int(0.55 * sr), n // 3)
    st = int(0.18 * n)
    t_b = np.arange(burst_dur, dtype=np.float64) / float(sr)
    # 5.5 Hz ha-ha syllable gate + high harmonic energy boost
    mod = 0.55 + 0.85 * np.maximum(0.0, np.sin(2.0 * np.pi * 5.5 * t_b))
    sp[st : st + burst_dur] = sp[st : st + burst_dur] * mod.astype(np.float32)

    cough_len = min(int(0.16 * sr), n // 6)
    c_st = min(n - cough_len, int(0.76 * n))
    tc = np.arange(cough_len, dtype=np.float64) / float(sr)
    raw_c = rng.normal(0.0, 1.0, size=cough_len)
    sos_c = sps.butter(2, [350.0, min(3800.0, sr * 0.4)], btype="bandpass", fs=sr, output="sos")
    cough = sps.sosfiltfilt(sos_c, raw_c) * np.exp(-tc / 0.045)
    cough = cough / (float(np.max(np.abs(cough))) + 1e-8) * max(0.18, _active_speech_rms(sp, sr=sr) * 2.2)
    sp[c_st : c_st + cough_len] += cough.astype(np.float32)
    return np.clip(sp, -0.95, 0.95).astype(np.float32)


def _load_texts_csv(path: Optional[Path]) -> Dict[str, str]:
    if not path or not path.exists():
        return {}
    df = pd.read_csv(path, header=None)
    out: Dict[str, str] = {}
    for _, row in df.iterrows():
        if len(row) < 2 or pd.isna(row[0]) or pd.isna(row[1]):
            continue
        k = str(row[0]).strip()
        v = str(row[1]).strip()
        if k.lower() in {"file", "filename", "id", "name", "stem"}:
            continue
        out[k] = v
        out[Path(k).stem] = v
    return out


def build_gaming_corpus(
    input_dir: str | Path,
    out_dir: str | Path,
    language: str = "zh",
    sr: int = 48000,
    noise_wav: Optional[str | Path] = None,
    snr_db: float = 12.0,
    mode: str = "all",
    texts_map: Optional[Dict[str, str]] = None,
    seed: int = 42,
    conditions: Optional[Tuple[Tuple[str, str], ...]] = None,
) -> Dict[str, Any]:
    """Build 48 kHz gaming & voice-chat stress corpus (`mode='all'` -> S1..S4; `mode='extended'` -> S1..S7)."""
    in_root = Path(input_dir).resolve()
    out_root = Path(out_dir).resolve()
    out_root.mkdir(parents=True, exist_ok=True)

    dry_files = sorted(
        p for p in in_root.rglob("*") if p.is_file() and p.suffix.lower() in AUDIO_EXTS
    )
    if not dry_files:
        raise FileNotFoundError(f"No audio files found under {in_root}")

    auto_texts: Dict[str, str] = {}
    for cand in (in_root / "texts.csv", in_root / "manifest.csv"):
        if cand.exists():
            if cand.name == "manifest.csv":
                try:
                    mdf = pd.read_csv(cand)
                    if "filename" in mdf.columns and "ref_text" in mdf.columns:
                        for _, r in mdf.iterrows():
                            fn, tx = str(r["filename"]), str(r["ref_text"])
                            auto_texts[fn] = tx
                            auto_texts[Path(fn).stem] = tx
                except Exception:
                    pass
            else:
                auto_texts.update(_load_texts_csv(cand))
    if texts_map:
        auto_texts.update(texts_map)

    custom_noise = _load_mono_at_sr(noise_wav, sr=sr) if noise_wav else None
    script_lookup = {s["id"]: s["text"] for s in GAMING_SCRIPTS.get(language.lower(), [])}

    manifest_rows: List[Dict[str, Any]] = []
    texts_rows: List[Tuple[str, str]] = []

    for idx, fp in enumerate(dry_files):
        dry = _load_mono_at_sr(fp, sr=sr)
        # Align dry peak cleanly around -3 dBFS while preserving quiet/normal contrast
        dry_rms = max(1e-6, _active_speech_rms(dry, sr=sr))
        target_dry_rms = 10.0 ** (-22.0 / 20.0)
        dry = np.clip(dry * (target_dry_rms / dry_rms), -0.92, 0.92).astype(np.float32)

        ref_text = auto_texts.get(fp.name) or auto_texts.get(fp.stem) or script_lookup.get(fp.stem, "")
        if conditions is not None:
            conds = tuple(conditions)
        elif mode == "extended":
            conds = EXTENDED_CONDITION_DIRS
        elif mode == "all":
            conds = CONDITION_DIRS
        else:
            conds = (CONDITION_DIRS[idx % len(CONDITION_DIRS)],)

        for cond_code, sub_name in conds:
            if cond_code == "S1":
                proc = dry
            elif cond_code == "S2":
                nz = custom_noise if custom_noise is not None else synthesize_mechanical_keyboard_noise(
                    len(dry), sr=sr, clicks_per_sec=6.0, seed=seed + idx
                )
                proc = mix_at_active_snr(dry, nz, sr=sr, snr_db=snr_db)
            elif cond_code == "S3":
                proc = apply_shout_burst(dry, sr=sr, boost_db=7.5)
            elif cond_code == "S4":
                proc = apply_fast_callout(dry, sr=sr, rate=1.18)
            elif cond_code == "S5":
                proc = apply_whisper_breath(dry, sr=sr, seed=seed + idx)
            elif cond_code == "S6":
                bgm = synthesize_game_bgm_bleed(len(dry), sr=sr, seed=seed + idx)
                proc = mix_at_active_snr(dry, bgm, sr=sr, snr_db=10.0)
            elif cond_code == "S7":
                proc = apply_vocalization_burst(dry, sr=sr, seed=seed + idx)
            elif cond_code == "S8":
                proc = synthesize_noise_only_clip(duration_sec=10.0, sr=sr, seed=seed + idx)
            else:
                proc = dry

            clip_ref_text = "" if cond_code == "S8" else ref_text
            out_sub = out_root / sub_name
            out_sub.mkdir(parents=True, exist_ok=True)
            out_name = f"{fp.stem}_{cond_code}.wav"
            out_wav = out_sub / out_name
            sf.write(str(out_wav), proc, sr, subtype="PCM_16")

            manifest_rows.append(
                {
                    "relative_path": f"{sub_name}/{out_name}",
                    "filename": out_name,
                    "source_stem": fp.stem,
                    "condition": cond_code,
                    "language": language,
                    "duration_sec": round(len(proc) / float(sr), 3),
                    "ref_text": clip_ref_text,
                }
            )
            if clip_ref_text:
                texts_rows.append((out_name, clip_ref_text))

    m_path = out_root / "manifest.csv"
    with open(m_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["relative_path", "filename", "source_stem", "condition", "language", "duration_sec", "ref_text"],
        )
        w.writeheader()
        w.writerows(manifest_rows)

    t_path = out_root / "texts.csv"
    with open(t_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        for fn, tx in texts_rows:
            w.writerow([fn, tx])

    return {
        "input_files": len(dry_files),
        "generated_clips": len(manifest_rows),
        "out_dir": str(out_root),
        "manifest_csv": str(m_path),
        "texts_csv": str(t_path),
    }


def fetch_fleurs_corpus(
    language: str,
    out_dir: str | Path,
    count: int = 12,
    male_ratio: float = 0.67,
    min_sec: float = 6.0,
    max_sec: float = 15.0,
    split: str = "dev",
    mirror_mode: str = "auto",
    sr: int = 48000,
) -> Dict[str, Any]:
    """Download native real-speaker clips + exact transcripts from Google FLEURS (`models_cache/`)."""
    configure_local_model_cache()
    configure_hf_mirror(mirror_mode)

    code = (language or "en").lower()
    if code not in FLEURS_LANG_MAP:
        raise ValueError(f"Unsupported FLEURS language {language!r}; choose from {sorted(FLEURS_LANG_MAP)}")
    cfg_name = FLEURS_LANG_MAP[code]

    from huggingface_hub import hf_hub_download

    tsv_path = hf_hub_download(
        repo_id="google/fleurs",
        repo_type="dataset",
        filename=f"data/{cfg_name}/{split}.tsv",
    )
    tar_path = hf_hub_download(
        repo_id="google/fleurs",
        repo_type="dataset",
        filename=f"data/{cfg_name}/audio/{split}.tar.gz",
    )

    # Parse FLEURS metadata TSV (id, filename, raw_text, norm_text, char_seq, num_samples_16k, gender)
    candidates: List[Dict[str, Any]] = []
    seen_texts: set[str] = set()
    with open(tsv_path, "r", encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 7:
                continue
            fname, raw_text, num_samples_s, gender = parts[1].strip(), parts[2].strip(), parts[5].strip(), parts[6].strip().upper()
            try:
                dur_s = int(num_samples_s) / 16000.0
            except ValueError:
                continue
            if dur_s < min_sec or dur_s > max_sec:
                continue
            if raw_text in seen_texts:
                continue
            seen_texts.add(raw_text)
            candidates.append(
                {
                    "archive_wav": fname,
                    "text": raw_text,
                    "duration_sec": round(dur_s, 2),
                    "gender": "M" if "MALE" == gender else ("F" if "FEMALE" == gender else "U"),
                }
            )

    want_male = int(round(count * float(male_ratio)))
    want_female = max(0, count - want_male)
    males = [c for c in candidates if c["gender"] == "M"][:want_male]
    females = [c for c in candidates if c["gender"] == "F"][:want_female]
    selected = males + females
    if len(selected) < count:
        used = {s["archive_wav"] for s in selected}
        for c in candidates:
            if c["archive_wav"] not in used:
                selected.append(c)
                used.add(c["archive_wav"])
                if len(selected) >= count:
                    break

    wanted_map = {s["archive_wav"]: s for s in selected}
    out_root = Path(out_dir).resolve()
    out_root.mkdir(parents=True, exist_ok=True)

    saved_rows: List[Dict[str, Any]] = []
    with tarfile.open(tar_path, "r:gz") as tf:
        for member in tf:
            if not member.isfile():
                continue
            bname = os.path.basename(member.name)
            if bname not in wanted_map:
                continue
            meta = wanted_map[bname]
            fobj = tf.extractfile(member)
            if fobj is None:
                continue
            raw_bytes = fobj.read()
            wav, orig_sr = sf.read(io.BytesIO(raw_bytes), dtype="float32", always_2d=True)
            mono = wav.mean(axis=1).astype(np.float32)
            wav_out = resample_deterministic(mono, int(orig_sr), sr)

            idx_num = len(saved_rows) + 1
            out_name = f"{code}_{idx_num:02d}_{meta['gender']}.wav"
            sf.write(str(out_root / out_name), wav_out, sr, subtype="PCM_16")
            saved_rows.append(
                {
                    "filename": out_name,
                    "gender": meta["gender"],
                    "duration_sec": round(len(wav_out) / float(sr), 2),
                    "language": code,
                    "ref_text": meta["text"],
                    "source_dataset": f"google/fleurs:{cfg_name}/{split}/{bname}",
                }
            )
            if len(saved_rows) >= len(selected):
                break

    m_path = out_root / "manifest.csv"
    with open(m_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["filename", "gender", "duration_sec", "language", "ref_text", "source_dataset"])
        w.writeheader()
        w.writerows(saved_rows)

    t_path = out_root / "texts.csv"
    with open(t_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        for r in saved_rows:
            w.writerow([r["filename"], r["ref_text"]])

    return {
        "language": code,
        "fleurs_config": cfg_name,
        "fetched_clips": len(saved_rows),
        "out_dir": str(out_root),
        "manifest_csv": str(m_path),
        "texts_csv": str(t_path),
    }
