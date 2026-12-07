"""Serial VRAM-safe 8-engine deterministic voice conversion evaluation orchestrator."""

from __future__ import annotations

import gc
import random
import tempfile
import threading
from pathlib import Path
from typing import Callable, Dict, List, Optional

import numpy as np
import torch

from .audio_io import AudioData, compute_dsp_stats, prepare_audio
from .diagnostics_ai import compute_spectral_profile
from .net_env import (
    configure_hf_mirror,
    configure_local_model_cache,
    get_dnsmos_weight_path,
    get_nisqa_weight_path,
)
from .scoring import SampleEvalResult, compute_scores

configure_local_model_cache()

ROOT_DIR = Path(__file__).resolve().parent.parent

# Metadata for GUI checkboxes and progress display
ENGINE_CATALOG = [
    ("utmos", "UTMOSv2", "自然度 MOS（东大 VoiceMOS）", True),
    ("nisqa", "NISQA v2", "声学重建：去闷/防卡顿/抗底噪", True),
    ("nisqa_tts", "NISQA-TTS", "合成/变声专用自然度", True),
    ("audiobox", "Meta Audiobox", "制作质感 PQ & 听感愉悦 CE", True),
    ("dnsmos", "微软 DNSMOS", "实时语音人声 SIG & 背景降噪 BAK", True),
    ("squim", "TorchAudio SQUIM", "无参考 PESQ / STOI / SI-SDR", True),
    ("asr", "FunASR 中文ASR", "中文清晰度字错率 CER & 吞字检测", True),
    ("speaker", "CAM++ & F0韵律", "音色稳定性、去原声度与语调保真", True),
]


def set_deterministic(seed: int = 42) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False


def resolve_device(pref: str) -> str:
    if pref == "auto":
        return "cuda:0" if torch.cuda.is_available() else "cpu"
    return pref


def _release_vram() -> None:
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


class SerialMultiEngineEvaluator:
    """Runs each enabled open-source project sequentially and releases GPU memory after every stage.

    Supports both:
      - Mode 1: Source vs VC_1 vs VC_2 ... (source is evaluated as ceiling reference & used for de-id / prosody)
      - Mode 2: VC_1 vs VC_2 ... (direct blind comparison without source)
    """

    def __init__(
        self,
        cfg: dict,
        selected_engines: Optional[Dict[str, bool]] = None,
    ) -> None:
        self.cfg = cfg
        rt = cfg.get("runtime", {})
        self.seed = int(rt.get("seed", 42))
        self.device = resolve_device(str(rt.get("device", "auto")))
        self.vram_safe = bool(rt.get("serial_vram_safe", True))
        self.mirror_mode = str(rt.get("hf_mirror", "auto"))
        configure_hf_mirror(self.mirror_mode)

        default_eng = rt.get("engines", {})
        self.engines: Dict[str, bool] = {}
        for key, _, _, default_on in ENGINE_CATALOG:
            if selected_engines is not None and key in selected_engines:
                self.engines[key] = bool(selected_engines[key])
            else:
                self.engines[key] = bool(default_eng.get(key, default_on))

    def evaluate_items(
        self,
        items: List[Dict[str, Optional[str]]],
        progress_cb: Optional[Callable[[int, str], None]] = None,
        cancel_event: Optional[threading.Event] = None,
        include_source_baseline: bool = True,
    ) -> List[SampleEvalResult]:
        """Run all enabled open-source models serially across all items.

        Each item dict: {path, name, group, ref_text, hotwords, source_path, target_path, is_source}
        """
        set_deterministic(self.seed)

        def _emit(pct: int, msg: str) -> None:
            if progress_cb:
                progress_cb(pct, msg)
            else:
                print(f"[vc-eval {pct:3d}%] {msg}")

        def _check_cancel() -> None:
            if cancel_event is not None and cancel_event.is_set():
                raise InterruptedError("用户已取消评测任务")

        # If Mode 1 provides a single shared source_path and it isn't already in items, prepend it as baseline row
        eval_items = [dict(it) for it in items]
        if include_source_baseline:
            src_paths = {
                str(Path(str(it["source_path"])).resolve())
                for it in eval_items
                if it.get("source_path") and not it.get("is_source")
            }
            existing_paths = {str(Path(str(it["path"])).resolve()) for it in eval_items}
            if len(src_paths) == 1:
                sp = next(iter(src_paths))
                if sp not in existing_paths:
                    first_it = eval_items[0]
                    eval_items.insert(
                        0,
                        {
                            "path": sp,
                            "name": f"原声基准 ({Path(sp).stem})",
                            "group": "原声基准",
                            "ref_text": first_it.get("ref_text"),
                            "hotwords": first_it.get("hotwords"),
                            "source_path": None,
                            "target_path": None,
                            "is_source": True,
                        },
                    )

        enabled_list = [k for k, _, _, _ in ENGINE_CATALOG if self.engines.get(k, False)]
        total_steps = max(1, len(enabled_list) + 2)
        step_idx = 0

        with tempfile.TemporaryDirectory(prefix="vc_eval_work_") as work_dir:
            _emit(3, f"解码并统一重采样 {len(eval_items)} 个音频文件 (PyAV/FFmpeg)...")
            _check_cancel()

            audios: List[AudioData] = []
            results: List[SampleEvalResult] = []
            audio_by_resolved: Dict[str, AudioData] = {}

            for it in eval_items:
                _check_cancel()
                a = prepare_audio(str(it["path"]), work_dir, alias=it.get("name"))
                audios.append(a)
                audio_by_resolved[str(Path(str(it["path"])).resolve())] = a
                r = SampleEvalResult(
                    name=a.name,
                    path=a.path,
                    group=str(it.get("group") or a.name),
                    is_source=bool(it.get("is_source", False)),
                )
                r.dsp = compute_dsp_stats(
                    a, edge_window_sec=float(self.cfg.get("boundary_check", {}).get("edge_window_sec", 1.5))
                )
                r.dsp.update(compute_spectral_profile(a.waveform_16k))
                results.append(r)

            # Prepare any additional source/target reference audios not already in audio_by_resolved
            for it in eval_items:
                for ref_key in ("source_path", "target_path"):
                    rp = it.get(ref_key)
                    if rp:
                        res_p = str(Path(str(rp)).resolve())
                        if res_p not in audio_by_resolved:
                            audio_by_resolved[res_p] = prepare_audio(res_p, work_dir)

            step_idx += 1

            # --- Stage 1: UTMOSv2 ---
            if self.engines.get("utmos"):
                _check_cancel()
                _emit(int(step_idx / total_steps * 95), "运行开源引擎 [1/8] UTMOSv2（自然度 MOS）...")
                try:
                    from .metrics_utmos import UTMOSv2Metric

                    m_utmos = UTMOSv2Metric(device=self.device, seed=self.seed)
                    for a, r in zip(audios, results):
                        _check_cancel()
                        u_out = m_utmos.evaluate(a.wav16k_path, a.waveform_16k)
                        tl = u_out.pop("_timeline", [])
                        r.raw_metrics.update(u_out)
                        r.timelines["utmos"] = list(tl)
                    del m_utmos
                except Exception as exc:
                    _emit(int(step_idx / total_steps * 95), f"[警告] UTMOSv2 跳过: {exc}")
                finally:
                    if self.vram_safe:
                        _release_vram()
                step_idx += 1

            # --- Stage 2: NISQA v2 ---
            if self.engines.get("nisqa"):
                _check_cancel()
                _emit(int(step_idx / total_steps * 95), "运行开源引擎 [2/8] NISQA v2（去闷/防卡顿/底噪）...")
                try:
                    from .metrics_nisqa import NISQAMetric

                    m_nisqa = NISQAMetric(
                        str(ROOT_DIR / "vendor" / "NISQA"),
                        weights_path=str(get_nisqa_weight_path("nisqa.tar")),
                    )
                    nmap = m_nisqa.evaluate_batch([a.wav48k_path for a in audios])
                    for a, r in zip(audios, results):
                        key = str(Path(a.wav48k_path).resolve())
                        if key in nmap:
                            r.raw_metrics.update(nmap[key])
                    del m_nisqa
                except Exception as exc:
                    _emit(int(step_idx / total_steps * 95), f"[警告] NISQA v2 跳过: {exc}")
                finally:
                    if self.vram_safe:
                        _release_vram()
                step_idx += 1

            # --- Stage 3: NISQA-TTS ---
            if self.engines.get("nisqa_tts"):
                _check_cancel()
                _emit(int(step_idx / total_steps * 95), "运行开源引擎 [3/8] NISQA-TTS（合成自然度）...")
                try:
                    from .metrics_nisqa_tts import NISQATTSMetric

                    m_ntts = NISQATTSMetric(
                        str(ROOT_DIR / "vendor" / "NISQA"),
                        weights_path=str(get_nisqa_weight_path("nisqa_tts.tar")),
                    )
                    ntmap = m_ntts.evaluate_batch([a.wav48k_path for a in audios])
                    for a, r in zip(audios, results):
                        key = str(Path(a.wav48k_path).resolve())
                        if key in ntmap:
                            r.raw_metrics.update(ntmap[key])
                    del m_ntts
                except Exception as exc:
                    _emit(int(step_idx / total_steps * 95), f"[警告] NISQA-TTS 跳过: {exc}")
                finally:
                    if self.vram_safe:
                        _release_vram()
                step_idx += 1

            # --- Stage 4: Meta Audiobox-Aesthetics ---
            if self.engines.get("audiobox"):
                _check_cancel()
                _emit(int(step_idx / total_steps * 95), "运行开源引擎 [4/8] Meta Audiobox-Aesthetics（制作质感/听感）...")
                try:
                    from .metrics_audiobox import AudioboxAestheticsMetric

                    m_aes = AudioboxAestheticsMetric(device=self.device)
                    for a, r in zip(audios, results):
                        _check_cancel()
                        r.raw_metrics.update(m_aes.evaluate(a.waveform_16k))
                    del m_aes
                except Exception as exc:
                    _emit(int(step_idx / total_steps * 95), f"[警告] Meta Audiobox 跳过: {exc}")
                finally:
                    if self.vram_safe:
                        _release_vram()
                step_idx += 1

            # --- Stage 5: Microsoft DNSMOS P.835 ---
            if self.engines.get("dnsmos"):
                _check_cancel()
                _emit(int(step_idx / total_steps * 95), "运行开源引擎 [5/8] 微软 DNSMOS P.835（人声/背景降噪）...")
                try:
                    from .metrics_dnsmos import DNSMOSMetric

                    m_dns = DNSMOSMetric(str(get_dnsmos_weight_path()))
                    for a, r in zip(audios, results):
                        _check_cancel()
                        r.raw_metrics.update(m_dns.evaluate(a.waveform_16k))
                    del m_dns
                except Exception as exc:
                    _emit(int(step_idx / total_steps * 95), f"[警告] DNSMOS 跳过: {exc}")
                step_idx += 1

            # --- Stage 6: TorchAudio SQUIM ---
            if self.engines.get("squim"):
                _check_cancel()
                _emit(int(step_idx / total_steps * 95), "运行开源引擎 [6/8] TorchAudio SQUIM（PESQ/STOI/SI-SDR）...")
                try:
                    from .metrics_squim import SQUIMMetric

                    m_sq = SQUIMMetric(device=self.device)
                    for a, r in zip(audios, results):
                        _check_cancel()
                        r.raw_metrics.update(m_sq.evaluate(a.waveform_16k))
                    del m_sq
                except Exception as exc:
                    _emit(int(step_idx / total_steps * 95), f"[警告] SQUIM 跳过: {exc}")
                finally:
                    if self.vram_safe:
                        _release_vram()
                step_idx += 1

            # --- Stage 7: FunASR Paraformer-zh ---
            if self.engines.get("asr"):
                _check_cancel()
                _emit(int(step_idx / total_steps * 95), "运行开源引擎 [7/8] FunASR Paraformer-zh（中文清晰度/吞字）...")
                try:
                    from .metrics_asr import FunASRMetric

                    m_asr = FunASRMetric(device=self.device)
                    for it, a, r in zip(eval_items, audios, results):
                        _check_cancel()
                        asr_out = m_asr.evaluate(
                            a.wav16k_path,
                            ref_text=it.get("ref_text"),
                            hotwords=it.get("hotwords"),
                        )
                        r.asr_text = str(asr_out.get("asr_text") or "")
                        r.asr_diff = list(asr_out.get("asr_diff") or [])
                        r.raw_metrics["asr_cer"] = asr_out.get("asr_cer")
                    del m_asr
                except Exception as exc:
                    _emit(int(step_idx / total_steps * 95), f"[警告] FunASR 跳过: {exc}")
                finally:
                    if self.vram_safe:
                        _release_vram()
                step_idx += 1

            # --- Stage 8: FunASR CAM++ & Prosody F0/Energy ---
            if self.engines.get("speaker"):
                _check_cancel()
                _emit(int(step_idx / total_steps * 95), "运行开源引擎 [8/8] FunASR CAM++ 声纹与 F0 韵律保真...")
                try:
                    from .metrics_prosody import compute_prosody_preservation
                    from .metrics_speaker import SpeakerCAMPP

                    m_spk = SpeakerCAMPP(device=self.device)
                    emb_cache: Dict[str, np.ndarray] = {}
                    for it in eval_items:
                        for ref_key in ("source_path", "target_path"):
                            rp = it.get(ref_key)
                            if rp:
                                res_p = str(Path(str(rp)).resolve())
                                if res_p not in emb_cache and res_p in audio_by_resolved:
                                    emb_cache[res_p] = m_spk.extract_embedding(audio_by_resolved[res_p].wav16k_path)

                    for it, a, r in zip(eval_items, audios, results):
                        _check_cancel()
                        src_p = str(Path(str(it["source_path"])).resolve()) if it.get("source_path") else None
                        tgt_p = str(Path(str(it["target_path"])).resolve()) if it.get("target_path") else None
                        src_emb = emb_cache.get(src_p) if (src_p and not r.is_source) else None
                        tgt_emb = emb_cache.get(tgt_p) if (tgt_p and not r.is_source) else None
                        spk_out = m_spk.evaluate(a.wav16k_path, a.waveform_16k, src_emb=src_emb, tgt_emb=tgt_emb)
                        tl_spk = spk_out.pop("_timeline", [])
                        r.raw_metrics.update(spk_out)
                        r.timelines["timbre"] = list(tl_spk)
                        src_wav = audio_by_resolved[src_p].waveform_16k if (src_p and not r.is_source and src_p in audio_by_resolved) else None
                        r.raw_metrics.update(compute_prosody_preservation(a.waveform_16k, src_wav))
                    del m_spk
                except Exception as exc:
                    _emit(int(step_idx / total_steps * 95), f"[警告] CAM++/韵律 跳过: {exc}")
                finally:
                    if self.vram_safe:
                        _release_vram()
                step_idx += 1

            _emit(98, "汇总 8 引擎指标并计算加权综合评分...")
            for r in results:
                compute_scores(r, self.cfg)
            _emit(100, "全部开源评测引擎运行完成！")
            return results
