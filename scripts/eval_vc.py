"""Deterministic Multi-Engine Voice Conversion Benchmark CLI (shares core with PySide6 GUI)."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pandas as pd
import yaml

from vc_eval.net_env import configure_local_model_cache

configure_local_model_cache()
from vc_eval.audio_io import AUDIO_EXTS
from vc_eval.badcase_miner import export_badcase_bundle
from vc_eval.batch_analytics import (
    BatchCheckpointStore,
    batch_item_key,
    build_batch_analytics,
    compute_batch_config_sig,
    export_batch_analytics_files,
    parse_sample_metadata,
)
from vc_eval.engine import SerialMultiEngineEvaluator
from vc_eval.engines import LANGUAGE_PROFILES, get_all_plugins, get_default_engines_for_language
from vc_eval.history import evaluate_regression_gate
from vc_eval.i18n import resolve_speech_language
from vc_eval.report import export_artifacts, print_console_summary
from vc_eval.voip_sim import VOIP_PROFILES


def _load_texts_file(path: str) -> Dict[str, str]:
    p = Path(path)
    sep = "\t" if p.suffix.lower() == ".tsv" else ","
    df = pd.read_csv(p, sep=sep, header=None)
    mapping: Dict[str, str] = {}
    for _, row in df.iterrows():
        if len(row) < 2 or pd.isna(row[0]) or pd.isna(row[1]):
            continue
        k = str(row[0]).strip()
        v = str(row[1]).strip()
        if k.lower() in {"file", "filename", "id", "name"}:
            continue
        mapping[k] = v
        mapping[Path(k).stem] = v
    return mapping


def _selected_engines_from_preset(
    preset: Optional[str],
    cfg: dict,
    engines_csv: Optional[str] = None,
) -> Optional[Dict[str, bool]]:
    if engines_csv:
        all_keys = [p.spec.key for p in get_all_plugins()]
        valid = set(all_keys)
        req = [x.strip() for x in str(engines_csv).split(",") if x.strip()]
        unknown = [x for x in req if x not in valid]
        if unknown:
            raise SystemExit(f"Unknown engine key(s): {', '.join(unknown)}. Available: {', '.join(sorted(valid))}")
        req_set = set(req)
        return {k: (k in req_set) for k in all_keys}
    if not preset:
        return None
    rt = cfg.get("runtime", {})
    lang = resolve_speech_language(str(rt.get("language", "auto")))
    ctype = str(rt.get("content_type", "speech"))
    return get_default_engines_for_language(lang, preset=preset, content_type=ctype)


def _post_eval_actions(args: argparse.Namespace, results, out_files: dict, analytics: Optional[dict] = None) -> None:
    if getattr(args, "export_badcases", False):
        bc_dir = Path(args.out_dir) / f"{args.prefix}_badcases"
        bc_res = export_badcase_bundle(results, bc_dir, top_k=int(getattr(args, "badcase_topk", 5)))
        print(f"Badcases exported ({bc_res['exported_count']} slices): {bc_res['readme_md']}")

    baseline_path = getattr(args, "baseline", None)
    if baseline_path:
        base_doc = json.loads(Path(baseline_path).read_text(encoding="utf-8"))
        curr_doc = analytics if analytics is not None else json.loads(Path(out_files["ai_debug_json"]).read_text(encoding="utf-8"))
        gate = evaluate_regression_gate(
            baseline=base_doc,
            current=curr_doc,
            max_drop=float(getattr(args, "max_drop", 0.05)),
            max_dim_drop=float(getattr(args, "max_dim_drop", 0.08)),
            max_latency_ms=getattr(args, "max_latency_ms", None),
            target_system=getattr(args, "target_system", None),
        )
        gate_path = Path(args.out_dir) / f"{args.prefix}_gate.json"
        gate_path.write_text(json.dumps(gate, ensure_ascii=False, indent=2), encoding="utf-8")
        print("\n" + gate["summary_md"])
        print(f"Gate report: {gate_path}")
        if not gate["passed"]:
            raise SystemExit(2)


def run_compare(args: argparse.Namespace, cfg: dict) -> None:
    names = args.names or [Path(f).stem for f in args.files]
    if len(names) != len(args.files):
        raise SystemExit("--names 数量必须与音频文件数量一致")

    items = [
        {
            "path": f,
            "name": n,
            "group": n,
            "ref_text": args.text,
            "hotwords": args.hotwords,
            "source_path": args.source,
            "target_path": args.target,
            "is_source": False,
        }
        for f, n in zip(args.files, names)
    ]

    sel_eng = _selected_engines_from_preset(
        getattr(args, "preset", None),
        cfg,
        engines_csv=getattr(args, "engines", None),
    )
    evaluator = SerialMultiEngineEvaluator(cfg, selected_engines=sel_eng, language=cfg.get("runtime", {}).get("language", "zh"))
    results = evaluator.evaluate_items(items, include_source_baseline=bool(args.source))
    print_console_summary(results, cfg)

    out_files = export_artifacts(
        results,
        cfg,
        out_dir=args.out_dir,
        prefix=args.prefix,
        ref_text=args.text,
        source_path=args.source,
    )
    print("\n已导出报告文件:")
    for k, v in out_files.items():
        if v:
            print(f"  - {k.upper():12s}: {v}")
    _post_eval_actions(args, results, out_files, analytics=None)


def run_batch(args: argparse.Namespace, cfg: dict) -> None:
    sys_dirs: Dict[str, Path] = {}
    for spec in args.system:
        if "=" not in spec:
            raise SystemExit(f"--system 格式应为 名称=目录路径，收到: {spec}")
        name, d = spec.split("=", 1)
        p = Path(d).resolve()
        if not p.is_dir():
            raise SystemExit(f"目录不存在: {p}")
        sys_dirs[name.strip()] = p

    source_map: Dict[str, str] = {}
    if args.source_dir:
        src_root = Path(args.source_dir).resolve()
        for f in src_root.rglob("*"):
            if f.is_file() and f.suffix.lower() in AUDIO_EXTS:
                rel_src = str(f.relative_to(src_root)).replace("\\", "/")
                source_map[rel_src] = str(f.resolve())
                source_map[f.stem] = str(f.resolve())
                source_map[f.name] = str(f.resolve())

    text_map = _load_texts_file(args.texts) if args.texts else {}

    items: List[Dict[str, Optional[str]]] = []
    for sys_name, folder in sys_dirs.items():
        for f in sorted(folder.rglob("*")):
            if not f.is_file() or f.suffix.lower() not in AUDIO_EXTS:
                continue
            rel = str(f.relative_to(folder)).replace("\\", "/")
            items.append(
                {
                    "path": str(f.resolve()),
                    "name": f"{sys_name}/{rel}",
                    "group": sys_name,
                    "ref_text": text_map.get(rel) or text_map.get(f.name) or text_map.get(f.stem),
                    "hotwords": args.hotwords,
                    "source_path": source_map.get(rel) or source_map.get(f.name) or source_map.get(f.stem),
                    "target_path": None,
                    "is_source": False,
                }
            )

    if not items:
        raise SystemExit("未在指定目录中找到任何音频文件。")

    sel_eng = _selected_engines_from_preset(
        getattr(args, "preset", None),
        cfg,
        engines_csv=getattr(args, "engines", None),
    )
    evaluator = SerialMultiEngineEvaluator(cfg, selected_engines=sel_eng, language=cfg.get("runtime", {}).get("language", "zh"))
    ckpt_arg = getattr(args, "checkpoint", None)
    if ckpt_arg:
        sig = compute_batch_config_sig(cfg, sel_eng)
        store = BatchCheckpointStore(ckpt_arg, config_sig=sig)
        if not getattr(args, "resume", False):
            store.clear()
        done_res, pending_items = store.split_pending(items, retry_failed=True)
        print(f"Checkpoint 启用: {ckpt_arg} (已完成 {len(done_res)} 条，待评测 {len(pending_items)} 条)")
        results = list(done_res)
        for it in pending_items:
            try:
                sub = evaluator.evaluate_items([it], include_source_baseline=False)
                if sub:
                    store.record_ok(batch_item_key(it), sub[0])
                    results.append(sub[0])
            except Exception as exc_it:
                print(f"[!] 跳过失败样本 ({it['name']}): {exc_it}")
                store.record_error(batch_item_key(it), str(exc_it))
        if not store.get_errors() and len(results) >= len(items):
            store.clear()
    else:
        results = evaluator.evaluate_items(items, include_source_baseline=False)

    analytics = build_batch_analytics(results, system_dirs={k: str(v) for k, v in sys_dirs.items()})
    out_files = export_artifacts(
        results,
        cfg,
        out_dir=args.out_dir,
        prefix=args.prefix,
        batch_analytics=analytics,
    )
    an_files = export_batch_analytics_files(analytics, out_dir=args.out_dir, prefix=args.prefix, results=results)

    df = pd.read_csv(out_files["csv"])
    vc_df = df[df["is_source"] == False] if "is_source" in df.columns else df
    # Isolate S8 noise-only clips from speech quality group averages so clean-silence systems are never penalized
    if len(vc_df) > 0 and "name" in vc_df.columns:
        non_s8_mask = vc_df.apply(
            lambda row: parse_sample_metadata(str(row.get("name", "")), str(row.get("path", "")))["condition"] != "S8",
            axis=1,
        )
        if bool(non_s8_mask.any()):
            vc_df = vc_df[non_s8_mask]
    base_cols = [
        "total_score",
        "dim_naturalness",
        "dim_acoustic",
        "dim_intelligibility",
        "dim_stability",
    ]
    eng_cols = [
        c
        for c in vc_df.columns
        if str(c).startswith("eng_") and vc_df[c].notna().any()
    ]
    extra_cols = ["asr_cer", "qwen3_asr_err", "src_speaker_sim", "redimnet2_src_sim"]
    grp_cols: List[str] = []
    for c in base_cols + eng_cols + extra_cols:
        if c in vc_df.columns and c not in grp_cols:
            grp_cols.append(c)
    summary = vc_df.groupby("group")[grp_cols].mean().round(4).sort_values("total_score", ascending=False)
    print("\n=== 各产品批量语音测试集均值汇总（100% 确定性 · 已隔离 S8 纯噪样本） ===")
    print(summary.to_string())

    s8_sum = analytics.get("noise_hallucination_summary") or []
    if s8_sum:
        print("\n=== S8 纯噪防鬼畜误触发专项汇总 ===")
        for row_s8 in s8_sum:
            st = "PASS" if row_s8.get("pass_clean") else "TRIGGERED"
            print(
                f"  - {row_s8['system']:16s}: clips={row_s8['s8_count']} | "
                f"voiced={row_s8['avg_hallucination_voiced_pct']:.2f}% | "
                f"dur={row_s8['avg_false_trigger_sec']:.3f}s | peak={row_s8['max_false_trigger_peak_db']:.1f}dB | {st}"
            )

    summary_csv = os.path.join(args.out_dir, f"{args.prefix}_summary.csv")
    summary.to_csv(summary_csv, encoding="utf-8-sig")
    print(f"\n已导出批量汇总表: {summary_csv}")
    wb_msg = f" | Excel工作簿: {an_files['workbook_xlsx']}" if an_files.get("workbook_xlsx") else ""
    print(f"拆解矩阵与 Pareto: {an_files['breakdown_csv']} | {an_files['analytics_json']}{wb_msg}")
    print(f"交互式战报 HTML: {out_files['html']} | Markdown: {out_files['md']}")
    _post_eval_actions(args, results, out_files, analytics=analytics)


def run_ci_gate(args: argparse.Namespace) -> None:
    base_doc = json.loads(Path(args.baseline).read_text(encoding="utf-8"))
    curr_doc = json.loads(Path(args.current).read_text(encoding="utf-8"))
    gate = evaluate_regression_gate(
        baseline=base_doc,
        current=curr_doc,
        max_drop=float(args.max_drop),
        max_dim_drop=float(args.max_dim_drop),
        max_latency_ms=args.max_latency_ms,
        target_system=args.target_system,
    )
    if args.out:
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(gate, ensure_ascii=False, indent=2), encoding="utf-8")
    print(gate["summary_md"])
    if not gate["passed"]:
        raise SystemExit(2)


def _add_shared_post_args(subparser: argparse.ArgumentParser) -> None:
    subparser.add_argument("--preset", default=None, choices=["all", "standard", "flagship", "fast", "singing"], help="引擎档位 (standard=黄金均衡 | flagship=旗舰全开)")
    subparser.add_argument("--domain", default=None, choices=["speech", "singing"], help="评测领域 (speech=说话 | singing=唱歌)")
    subparser.add_argument("--engines", default=None, help="逗号分隔的自定义引擎 key 列表 (覆盖 --preset)")
    subparser.add_argument("--export-badcases", action="store_true", help="自动裁切并导出 Top-K 坏例片段诊断包")
    subparser.add_argument("--badcase-topk", type=int, default=5, help="每个样本导出的坏例窗口数量")
    subparser.add_argument("--baseline", default=None, help="基线快照路径 (ai_debug.json 或 analytics.json) 用于 CI 防劣化门禁")
    subparser.add_argument("--max-drop", type=float, default=0.05, help="总分最大允许回退阈值")
    subparser.add_argument("--max-dim-drop", type=float, default=0.08, help="单维度/单工况最大允许回退阈值")
    subparser.add_argument("--max-latency-ms", type=float, default=None, help="端到端延迟上限预算 (ms)")
    subparser.add_argument("--target-system", default=None, help="门禁检查的目标产品名称")


def main() -> None:
    for _st in (sys.stdout, sys.stderr):
        if hasattr(_st, "reconfigure"):
            try:
                _st.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    parser = argparse.ArgumentParser(description="多引擎跨语种语音客观标准化评测工具 (Voice Eval Lab)")
    parser.add_argument("--config", default=str(ROOT_DIR / "config.yaml"), help="配置文件路径")
    parser.add_argument("--device", default=None, help="覆盖设备设置 (auto | cuda:0 | mps | cpu)")
    p_lang_codes = [code for code, _, _ in LANGUAGE_PROFILES]
    parser.add_argument(
        "--lang",
        default=None,
        choices=p_lang_codes,
        help=f"测评语种 ({' / '.join(p_lang_codes)})",
    )
    parser.add_argument("--voip", default=None, choices=list(VOIP_PROFILES.keys()), help="VoIP 实网压缩仿真 (discord_32k 等)")
    parser.add_argument("--whisper-model", default=None, choices=["small", "large-v3-turbo"], help="多语 Whisper 精度档位")
    parser.add_argument("--no-cache", action="store_true", help="禁用跨轮样本内容哈希缓存，强制全量重新推理")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_cmp = sub.add_parser("compare", help="模式一（原声 vs 多变声）或模式二（多变声 PK）")
    p_cmp.add_argument("files", nargs="+", help="待测变声音频文件（支持 mp3/wav/m4a/flac）")
    p_cmp.add_argument("--names", nargs="+", default=None, help="自定义样本展示名")
    p_cmp.add_argument("--source", default=None, help="可选（模式一）：对应原声路径")
    p_cmp.add_argument("--target", default=None, help="可选：目标参考音色路径")
    p_cmp.add_argument("--text", default=None, help="可选：标准文案文本（测中文吞字 CER）")
    p_cmp.add_argument("--hotwords", default=None, help="可选：专有名词热词（空格分隔，如：产品名 术语）")
    p_cmp.add_argument("--out-dir", default=str(ROOT_DIR / "results"), help="报告输出目录")
    p_cmp.add_argument("--prefix", default="compare_report", help="报告文件名前缀")
    _add_shared_post_args(p_cmp)

    p_bat = sub.add_parser("batch", help="按目录批量对比自家与竞品测试集")
    p_bat.add_argument("--system", action="append", required=True, help="产品名=目录路径（可重复）")
    p_bat.add_argument("--source-dir", default=None, help="可选：原声目录（按同名自动配对）")
    p_bat.add_argument("--texts", default=None, help="可选：参考文本 TSV/CSV（两列：文件名、文本）")
    p_bat.add_argument("--hotwords", default=None, help="可选：专有名词热词")
    p_bat.add_argument("--out-dir", default=str(ROOT_DIR / "results"), help="报告输出目录")
    p_bat.add_argument("--prefix", default="batch_report", help="报告文件名前缀")
    p_bat.add_argument("--checkpoint", default=None, help="可选：批量断点续评 JSONL 文件路径")
    p_bat.add_argument("--resume", action="store_true", help="配合 --checkpoint 跳过已完成样本继续评测")
    _add_shared_post_args(p_bat)

    p_gate = sub.add_parser("ci-gate", help="独立 CI 回归门禁对比（对比 baseline 与 current JSON）")
    p_gate.add_argument("--baseline", required=True, help="基线快照 JSON (ai_debug.json 或 analytics.json)")
    p_gate.add_argument("--current", required=True, help="当前待检快照 JSON (ai_debug.json 或 analytics.json)")
    p_gate.add_argument("--max-drop", type=float, default=0.05, help="总分最大允许回退阈值")
    p_gate.add_argument("--max-dim-drop", type=float, default=0.08, help="单维度/单工况最大允许回退阈值")
    p_gate.add_argument("--max-latency-ms", type=float, default=None, help="端到端延迟上限预算 (ms)")
    p_gate.add_argument("--target-system", default=None, help="门禁检查的目标产品名称")
    p_gate.add_argument("--out", default=None, help="可选：输出门禁结果 JSON 路径")

    args = parser.parse_args()
    if args.cmd == "ci-gate":
        run_ci_gate(args)
        return

    with open(args.config, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    if args.device:
        cfg.setdefault("runtime", {})["device"] = args.device
    if args.lang:
        cfg.setdefault("runtime", {})["language"] = args.lang
    if args.voip:
        cfg.setdefault("runtime", {})["voip_profile"] = args.voip
    if args.whisper_model:
        cfg.setdefault("runtime", {})["whisper_model"] = args.whisper_model
    if getattr(args, "no_cache", False):
        cfg.setdefault("runtime", {})["enable_eval_cache"] = False
    if getattr(args, "domain", None):
        cfg.setdefault("runtime", {})["content_type"] = args.domain
    elif getattr(args, "preset", None) == "singing":
        cfg.setdefault("runtime", {})["content_type"] = "singing"

    if args.cmd == "compare":
        run_compare(args, cfg)
    elif args.cmd == "batch":
        run_batch(args, cfg)


if __name__ == "__main__":
    main()
