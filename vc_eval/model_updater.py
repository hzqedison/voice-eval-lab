"""Dynamic version-pinned manifest, upstream update checker, and explicit one-click sync for N engines & repo.

Automatically reads every registered plugin from `vc_eval/engines/` — adding Engine #12, #13...
automatically inherits version fingerprinting, upstream update checking, and one-click sync!
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Set

from .engines import (
    CORE_ENGINE_KEYS,
    LEGACY_ENGINE_KEYS,
    SPECIALTY_ENGINE_KEYS,
    get_all_plugins,
    get_default_engines_for_language,
)
from .net_env import (
    HF_MIRROR_ENDPOINT,
    MODELS_CACHE_DIR,
    ROOT_DIR,
    configure_hf_mirror,
    configure_local_model_cache,
    get_dnsmos_pro_weight_path,
    get_dnsmos_weight_path,
    get_nisqa_weight_path,
    get_singmos_weight_path,
    inspect_models_status,
    invalidate_models_status_cache,
    sanitize_dead_local_proxies,
)

MANIFEST_PATH = MODELS_CACHE_DIR / "manifest.json"
_MANIFEST_LOCK = threading.Lock()


def _build_registry() -> Dict[str, Dict[str, Any]]:
    reg: Dict[str, Dict[str, Any]] = {}
    for p in get_all_plugins():
        s = p.spec
        cs = s.cache_spec
        reg[s.key] = {
            "name": s.name,
            "source_type": s.source_type,
            "repo_id": s.repo_id,
            "hf_dir_name": cs.get("hf_dir_name", ""),
            "sub_hf_dirs": list(cs.get("sub_hf_dirs", [])),
            "key_file": cs.get("key_file", ""),
            "weight_file": cs.get("weight_file", ""),
            "gh_repo": cs.get("gh_repo", s.repo_id),
            "gh_path": cs.get("gh_path", ""),
            "local_kind": cs.get("local_kind", ""),
            "filename": cs.get("filename", ""),
            "download_urls": cs.get("download_urls", []),
            "language_badge": s.language_badge,
        }
    return reg


# Dynamically exposed for backward compatibility and tests
MODEL_REGISTRY: Dict[str, Dict[str, Any]] = _build_registry()


def _load_manifest() -> Dict[str, Any]:
    if not MANIFEST_PATH.exists():
        return {"engines": {}, "last_checked_at": None}
    try:
        data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("engines", {})
            return data
    except Exception:
        pass
    return {"engines": {}, "last_checked_at": None}


def _save_manifest(data: Dict[str, Any]) -> None:
    MODELS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = MANIFEST_PATH.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(str(tmp_path), str(MANIFEST_PATH))


def _file_sha256_short(path: Path, length: int = 8) -> Optional[str]:
    if not path.is_file():
        return None
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:length]


def _read_hf_local_sha(hf_dir_name: str) -> Optional[str]:
    if not hf_dir_name:
        return None
    ref_main = MODELS_CACHE_DIR / "huggingface" / "hub" / hf_dir_name / "refs" / "main"
    if ref_main.is_file():
        txt = ref_main.read_text(encoding="utf-8", errors="ignore").strip()
        if txt:
            return txt
    snap_dir = MODELS_CACHE_DIR / "huggingface" / "hub" / hf_dir_name / "snapshots"
    if snap_dir.is_dir():
        snaps = [p.name for p in sorted(snap_dir.iterdir()) if p.is_dir()]
        if snaps:
            return snaps[-1]
    return None


def _resolve_github_weight_path(spec: Dict[str, Any]) -> Path:
    lk = spec.get("local_kind", "")
    if lk == "dnsmos":
        return get_dnsmos_weight_path()
    if lk == "dnsmos_pro":
        return get_dnsmos_pro_weight_path(spec.get("filename") or "model_best.pt")
    if lk == "singmos":
        return get_singmos_weight_path(spec.get("filename") or "singmos_pro.pth")
    return get_nisqa_weight_path(spec.get("filename") or Path(spec.get("gh_path", "nisqa.tar")).name)


def _find_ms_weight_file(repo_id: str, weight_file: str) -> Optional[Path]:
    ms_dir = MODELS_CACHE_DIR / "modelscope"
    if not ms_dir.exists() or not weight_file:
        return None
    slug = repo_id.replace("/", "--")
    for candidate_dir in (
        ms_dir / "models" / slug,
        ms_dir / "models" / repo_id,
    ):
        if candidate_dir.exists():
            hits = list(candidate_dir.rglob(weight_file))
            if hits:
                return hits[0]
    return None


def _to_unix_ts(val: Any) -> int:
    if isinstance(val, datetime):
        return int(val.timestamp())
    if isinstance(val, (int, float)):
        return int(val)
    if isinstance(val, str) and val.strip():
        try:
            return int(datetime.fromisoformat(val.replace("Z", "+00:00")).timestamp())
        except Exception:
            return 0
    return 0


def _http_get_json(url: str, timeout: float = 6.0) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": "voice-eval-lab/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="ignore"))


def get_local_model_manifest() -> Dict[str, Dict[str, Any]]:
    """Fast, 100% offline version fingerprint for ALL registered engine plugins."""
    configure_local_model_cache()
    reg = _build_registry()
    saved = _load_manifest().get("engines", {})
    statuses = {x["key"]: x for x in inspect_models_status()}
    out: Dict[str, Dict[str, Any]] = {}

    for key, spec in reg.items():
        st = statuses.get(key, {})
        ready = bool(st.get("ready", False))
        stype = spec["source_type"]
        rec = saved.get(key, {})
        local_ver = "未下载"

        if ready:
            if stype == "huggingface":
                sha = _read_hf_local_sha(spec["hf_dir_name"])
                local_ver = sha[:8] if sha else "本地已就绪"
            elif stype == "modelscope":
                wf = _find_ms_weight_file(spec["repo_id"], spec["weight_file"])
                tag = rec.get("latest_tag")
                if tag:
                    local_ver = str(tag)
                elif wf and wf.is_file():
                    dt = datetime.fromtimestamp(wf.stat().st_mtime).strftime("%Y-%m-%d")
                    local_ver = f"master ({dt})"
                else:
                    local_ver = "本地已就绪"
            elif stype == "github_file":
                wpath = _resolve_github_weight_path(spec)
                gh_sha = rec.get("remote_sha")
                fhash = rec.get("file_sha256") or _file_sha256_short(wpath)
                local_ver = f"{gh_sha[:8]}" if gh_sha else (f"sha:{fhash}" if fhash else "本地已就绪")
            elif stype == "builtin":
                local_ver = "内置确定性引擎"
            elif stype == "torchaudio":
                try:
                    import torchaudio

                    ta_ver = torchaudio.__version__.split("+")[0]
                except Exception:
                    ta_ver = "unknown"
                local_ver = f"torchaudio {ta_ver}"

        out[key] = {
            "name": spec["name"],
            "ready": ready,
            "local_version": local_ver,
            "source_type": stype,
            "repo_id": spec.get("repo_id") or spec.get("gh_repo") or "torchaudio",
            "language_badge": spec.get("language_badge", "全球通用"),
            "size_mb": st.get("size_mb", 0.0),
        }
    return out


def check_repo_update(timeout: int = 8) -> Dict[str, Any]:
    res: Dict[str, Any] = {
        "status": "unknown",
        "local_sha": "-",
        "remote_sha": "-",
        "message": "非 Git 仓库或未配置远端",
        "can_pull": False,
    }
    if not (ROOT_DIR / ".git").exists():
        return res
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        loc = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=str(ROOT_DIR), capture_output=True, text=True, timeout=5, creationflags=flags)
        local_full = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(ROOT_DIR), capture_output=True, text=True, timeout=5, creationflags=flags)
        if loc.returncode != 0:
            return res
        res["local_sha"] = loc.stdout.strip()
        local_hash = local_full.stdout.strip()

        rem = subprocess.run(["git", "ls-remote", "origin", "refs/heads/main"], cwd=str(ROOT_DIR), capture_output=True, text=True, timeout=timeout, creationflags=flags)
        if rem.returncode != 0 or not rem.stdout.strip():
            res["status"] = "offline"
            res["message"] = f"本地 {res['local_sha']}（远端检测超时或离线）"
            return res
        remote_hash = rem.stdout.strip().split()[0]
        res["remote_sha"] = remote_hash[: len(res["local_sha"])]
        if remote_hash == local_hash:
            res["status"] = "up_to_date"
            res["message"] = f"已是最新 ({res['local_sha']})"
        else:
            res["status"] = "update_available"
            res["can_pull"] = True
            res["message"] = f"发现代码/新引擎更新：{res['local_sha']} → {res['remote_sha']}"
    except Exception as exc:
        res["status"] = "offline"
        res["message"] = f"本地 {res['local_sha']}（检测异常：{exc}）"
    return res


def pull_repo_update(root_dir: Path = ROOT_DIR) -> Dict[str, Any]:
    root = Path(root_dir).resolve()
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    st = subprocess.run(["git", "status", "--porcelain"], cwd=str(root), capture_output=True, text=True, timeout=8, creationflags=flags)
    if st.stdout.strip():
        return {"ok": False, "message": "检测到本地有未提交的代码改动，为防覆盖已取消自动拉取；请先提交或暂存后再更新。"}
    pull = subprocess.run(["git", "pull", "--ff-only", "origin", "main"], cwd=str(root), capture_output=True, text=True, timeout=30, creationflags=flags)
    if pull.returncode != 0:
        return {"ok": False, "message": f"拉取失败：\n{(pull.stderr or pull.stdout).strip()}"}

    if sys.platform == "win32":
        for cand in (root / "scripts" / "launcher" / "build_exe.ps1", root / "launcher" / "build_exe.ps1"):
            if cand.exists():
                subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(cand)], cwd=str(root), capture_output=True, text=True, timeout=20, creationflags=flags)
                break
    return {"ok": True, "message": f"仓库已同步至最新！如新增了引擎依赖，请运行 setup 脚本刷新环境。\n\n{pull.stdout.strip()}"}


def check_all_updates(
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> Dict[str, Any]:
    """Query upstream metadata for repo + ALL registered engine plugins."""
    sanitize_dead_local_proxies()
    configure_local_model_cache()
    reg = _build_registry()
    manifest = _load_manifest()
    saved_eng = manifest.setdefault("engines", {})
    local_info = get_local_model_manifest()

    if progress_cb:
        progress_cb(6, "检查 Voice Eval Lab 仓库代码与新引擎更新...")
    repo_res = check_repo_update()

    results: Dict[str, Dict[str, Any]] = {}
    keys = list(reg.keys())
    hf_api = None
    ms_api = None

    for idx, key in enumerate(keys):
        spec = reg[key]
        loc = local_info[key]
        stype = spec["source_type"]
        pct = 12 + int((idx + 1) / max(1, len(keys)) * 84)
        if progress_cb:
            progress_cb(pct, f"检查 [{idx + 1}/{len(keys)}] {spec['name']} 远端版本...")

        entry: Dict[str, Any] = {
            "key": key,
            "name": spec["name"],
            "ready": loc["ready"],
            "local_version": loc["local_version"],
            "remote_version": "-",
            "status": "not_installed" if not loc["ready"] else "unknown",
            "status_text": "待下载" if not loc["ready"] else "检测中",
            "update_available": False,
        }

        # Skip upstream network checks for retired/archived legacy engines (faster & zero false offline alarms)
        if key in LEGACY_ENGINE_KEYS:
            entry["status"] = "deprecated_cached" if loc["ready"] else "deprecated"
            entry["status_text"] = "建议清理" if loc["ready"] else "已被替代"
            entry["update_available"] = False
            results[key] = entry
            continue

        try:
            if stype == "huggingface":
                if hf_api is None:
                    from huggingface_hub import HfApi

                    hf_api = HfApi(endpoint=os.environ.get("HF_ENDPOINT") or None)
                info = hf_api.model_info(spec["repo_id"], timeout=8)
                remote_sha = str(info.sha or "")
                entry["remote_version"] = remote_sha[:8] if remote_sha else "-"
                local_sha = _read_hf_local_sha(spec["hf_dir_name"]) or ""
                entry["local_version"] = local_sha[:8] if local_sha else "未下载"
                if not loc["ready"]:
                    entry["status"] = "not_installed"
                    entry["status_text"] = f"待下载 ({entry['remote_version']})"
                elif remote_sha and local_sha == remote_sha:
                    entry["status"] = "up_to_date"
                    entry["status_text"] = "已是最新"
                    saved_eng[key] = {"remote_sha": remote_sha, "checked_at": datetime.now(timezone.utc).isoformat()}
                else:
                    entry["status"] = "update_available"
                    entry["update_available"] = True
                    entry["status_text"] = f"有新版本 ({entry['local_version']} → {entry['remote_version']})"

            elif stype == "modelscope":
                if ms_api is None:
                    from modelscope.hub.api import HubApi

                    ms_api = HubApi()
                meta = ms_api.get_model(spec["repo_id"])
                remote_ts = _to_unix_ts(meta.get("UpdatedAt"))
                _, tags = ms_api.get_model_branches_and_tags(spec["repo_id"])
                latest_tag = tags[0] if tags else "master"
                files = ms_api.get_model_files(spec["repo_id"], revision="master")
                remote_size = None
                for f in files:
                    if str(f.get("Path", "")).endswith(spec["weight_file"]):
                        remote_size = int(f.get("Size") or 0)
                        break

                entry["remote_version"] = latest_tag
                if not loc["ready"]:
                    entry["status"] = "not_installed"
                    entry["status_text"] = f"待下载 ({latest_tag})"
                else:
                    wf = _find_ms_weight_file(spec["repo_id"], spec["weight_file"])
                    local_size = wf.stat().st_size if wf and wf.is_file() else 0
                    local_mtime = int(wf.stat().st_mtime) if wf and wf.is_file() else 0
                    rec_ts = int(saved_eng.get(key, {}).get("remote_updated_at") or 0)
                    effective_local_ts = max(local_mtime, rec_ts)
                    size_mismatch = remote_size is not None and local_size > 0 and local_size != remote_size
                    ts_newer = remote_ts > 0 and effective_local_ts > 0 and remote_ts > (effective_local_ts + 120)

                    if size_mismatch or ts_newer:
                        entry["status"] = "update_available"
                        entry["update_available"] = True
                        entry["status_text"] = f"有新版本 ({latest_tag})"
                    else:
                        entry["status"] = "up_to_date"
                        entry["status_text"] = f"已是最新 ({latest_tag})"
                        saved_eng[key] = {
                            "latest_tag": latest_tag,
                            "remote_updated_at": remote_ts,
                            "weight_size": local_size,
                            "checked_at": datetime.now(timezone.utc).isoformat(),
                        }
                        entry["local_version"] = latest_tag

            elif stype == "github_file":
                url = f"https://api.github.com/repos/{spec['gh_repo']}/commits?path={spec['gh_path']}&per_page=1"
                commits = _http_get_json(url, timeout=6.0)
                remote_sha = str(commits[0]["sha"]) if commits else ""
                entry["remote_version"] = remote_sha[:8] if remote_sha else "-"
                wpath = _resolve_github_weight_path(spec)
                if not loc["ready"]:
                    entry["status"] = "not_installed"
                    entry["status_text"] = "待下载"
                else:
                    rec = saved_eng.get(key, {})
                    rec_sha = rec.get("remote_sha")
                    fhash = rec.get("file_sha256") or _file_sha256_short(wpath)
                    if not rec_sha:
                        saved_eng[key] = {
                            "remote_sha": remote_sha,
                            "file_sha256": fhash,
                            "checked_at": datetime.now(timezone.utc).isoformat(),
                        }
                        entry["local_version"] = remote_sha[:8] if remote_sha else f"sha:{fhash}"
                        entry["status"] = "up_to_date"
                        entry["status_text"] = "已是最新（标准基线）"
                    elif remote_sha and rec_sha != remote_sha:
                        entry["local_version"] = rec_sha[:8]
                        entry["status"] = "update_available"
                        entry["update_available"] = True
                        entry["status_text"] = f"有新版本 ({rec_sha[:8]} → {remote_sha[:8]})"
                    else:
                        entry["local_version"] = rec_sha[:8]
                        entry["status"] = "up_to_date"
                        entry["status_text"] = "已是最新（标准基线）"

            elif stype == "builtin":
                entry["local_version"] = "内置确定性"
                entry["remote_version"] = "免下载"
                entry["status"] = "up_to_date"
                entry["status_text"] = "内置就绪"
            elif stype == "torchaudio":
                import torchaudio

                cur_ta = torchaudio.__version__.split("+")[0]
                entry["local_version"] = f"torchaudio {cur_ta}"
                entry["remote_version"] = "随 PyTorch 锁定"
                entry["status"] = "up_to_date" if loc["ready"] else "not_installed"
                entry["status_text"] = "标准锁定基线" if loc["ready"] else "待下载"
        except Exception as exc:
            entry["status"] = "offline" if loc["ready"] else "not_installed"
            entry["status_text"] = f"离线/未连上 ({type(exc).__name__})"

        results[key] = entry

    manifest["last_checked_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    _save_manifest(manifest)

    if progress_cb:
        progress_cb(100, "全部版本检查完成。")

    return {"repo": repo_res, "engines": results, "checked_at": manifest["last_checked_at"]}


def _download_hf_engine_weights(key: str, spec: Dict[str, Any], endpoint: Optional[str]) -> str:
    """Download minimal required HF artifacts with multi-worker threads and metadata fault tolerance."""
    from huggingface_hub import HfApi, hf_hub_download, snapshot_download

    hf_cache = str(MODELS_CACHE_DIR / "huggingface" / "hub")
    if key in {"utmos", "scoreq", "redimnet2", "aasist3"} and spec.get("key_file"):
        hf_hub_download(
            repo_id=spec["repo_id"],
            filename=spec["key_file"],
            cache_dir=hf_cache,
            endpoint=endpoint,
        )
        if key == "utmos":
            # Pre-fetch hidden UTMOSv2 backbone sub-repos so first offline evaluation never fails
            for sub_repo in ("facebook/wav2vec2-base", "timm/tf_efficientnetv2_s.in21k_ft_in1k"):
                snapshot_download(
                    repo_id=sub_repo,
                    cache_dir=hf_cache,
                    local_files_only=False,
                    ignore_patterns=["*.h5", "*.msgpack", "*.ot", "flax_model*", "tf_model*"],
                    max_workers=4,
                    endpoint=endpoint,
                )
    elif key == "voicejudge":
        from .metrics_voicejudge import VOICEJUDGE_DIM_REPOS, VOICEJUDGE_PUBLIC_DIMS, VOICEJUDGE_SSL_REPO

        snapshot_download(
            repo_id=VOICEJUDGE_SSL_REPO,
            cache_dir=hf_cache,
            local_files_only=False,
            allow_patterns=["config.json", "pytorch_model.bin", "model.safetensors", "preprocessor_config.json"],
            max_workers=4,
            endpoint=endpoint,
        )
        for dim in VOICEJUDGE_PUBLIC_DIMS:
            snapshot_download(
                repo_id=VOICEJUDGE_DIM_REPOS[dim],
                cache_dir=hf_cache,
                local_files_only=False,
                allow_patterns=["config.json", "model.pt"],
                max_workers=4,
                endpoint=endpoint,
            )
    elif key in {"whisper", "qwen3_asr"}:
        snapshot_download(
            repo_id=spec["repo_id"],
            cache_dir=hf_cache,
            local_files_only=False,
            ignore_patterns=["*.h5", "*.msgpack", "*.ot", "pytorch_model.bin", "*.tflite"],
            max_workers=8,
            endpoint=endpoint,
        )
    elif key == "audiobox":
        snapshot_download(
            repo_id=spec["repo_id"],
            cache_dir=hf_cache,
            local_files_only=False,
            ignore_patterns=["*.pt", "*.bin", "*.h5", "*.msgpack", "*.onnx"],
            max_workers=8,
            endpoint=endpoint,
        )
    elif key == "authenticity":
        snapshot_download(
            repo_id=spec["repo_id"],
            cache_dir=hf_cache,
            local_files_only=False,
            ignore_patterns=["*.bin", "*.h5", "*.msgpack", "training_args.bin"],
            max_workers=8,
            endpoint=endpoint,
        )
    elif key in {"wavlm_sv", "speech_bert"}:
        snapshot_download(
            repo_id=spec["repo_id"],
            cache_dir=hf_cache,
            local_files_only=False,
            ignore_patterns=["*.h5", "*.msgpack", "*.ot"],
            max_workers=8,
            endpoint=endpoint,
        )
    else:
        snapshot_download(
            repo_id=spec["repo_id"],
            cache_dir=hf_cache,
            local_files_only=False,
            max_workers=8,
            endpoint=endpoint,
        )
    try:
        info = HfApi(endpoint=endpoint).model_info(spec["repo_id"], timeout=10)
        return str(info.sha or "")
    except Exception:
        return _read_hf_local_sha(spec["hf_dir_name"]) or "local"


def _stream_download_file(url: str, tmp_path: Path, timeout: float = 20.0) -> int:
    req = urllib.request.Request(url, headers={"User-Agent": "voice-eval-lab/0.14"})
    written = 0
    with urllib.request.urlopen(req, timeout=timeout) as resp, open(tmp_path, "wb") as out:
        while True:
            chunk = resp.read(262144)
            if not chunk:
                break
            out.write(chunk)
            written += len(chunk)
    return written


def _update_manifest_entry(key: str, entry: Dict[str, Any]) -> None:
    with _MANIFEST_LOCK:
        manifest = _load_manifest()
        manifest.setdefault("engines", {})[key] = entry
        _save_manifest(manifest)


def sync_engine_update(key: str, allow_mirror_fallback: bool = True) -> str:
    """Explicitly pull/refresh upstream weights for one registered engine into `models_cache/`."""
    sanitize_dead_local_proxies()
    configure_local_model_cache()
    reg = _build_registry()
    spec = reg[key]
    stype = spec["source_type"]

    if stype == "huggingface":
        endpoint = os.environ.get("HF_ENDPOINT") or None
        fallback_note = ""
        try:
            remote_sha = _download_hf_engine_weights(key, spec, endpoint=endpoint)
        except Exception:
            if allow_mirror_fallback and (endpoint or "").rstrip("/") != HF_MIRROR_ENDPOINT:
                configure_hf_mirror("mirror")
                endpoint = HF_MIRROR_ENDPOINT
                remote_sha = _download_hf_engine_weights(key, spec, endpoint=endpoint)
                fallback_note = "（已自动切换 hf-mirror.com）"
            else:
                raise
        _update_manifest_entry(
            key,
            {"remote_sha": remote_sha, "checked_at": datetime.now(timezone.utc).isoformat()},
        )
        invalidate_models_status_cache()
        return f"{spec['name']} 已同步至 {remote_sha[:8]}{fallback_note}"

    if stype == "modelscope":
        from modelscope.hub.api import HubApi
        from modelscope.hub.snapshot_download import snapshot_download as ms_snapshot_download

        ms_snapshot_download(
            spec["repo_id"],
            revision="master",
            cache_dir=str(MODELS_CACHE_DIR / "modelscope"),
            max_workers=8,
        )
        latest_tag = "master"
        remote_ts = 0
        try:
            ms_api = HubApi()
            meta = ms_api.get_model(spec["repo_id"])
            _, tags = ms_api.get_model_branches_and_tags(spec["repo_id"])
            latest_tag = tags[0] if tags else "master"
            remote_ts = _to_unix_ts(meta.get("UpdatedAt"))
        except Exception:
            pass
        wf = _find_ms_weight_file(spec["repo_id"], spec["weight_file"])
        _update_manifest_entry(
            key,
            {
                "latest_tag": latest_tag,
                "remote_updated_at": remote_ts,
                "weight_size": wf.stat().st_size if wf and wf.is_file() else 0,
                "checked_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        invalidate_models_status_cache()
        return f"{spec['name']} 已同步至 {latest_tag}"

    if stype == "github_file":
        lk = str(spec.get("local_kind") or "")
        if lk == "dnsmos":
            dst = MODELS_CACHE_DIR / "dnsmos" / "sig_bak_ovr.onnx"
        elif lk == "dnsmos_pro":
            dst = MODELS_CACHE_DIR / "dnsmos_pro" / (spec.get("filename") or "model_best.pt")
        elif lk == "singmos":
            dst = MODELS_CACHE_DIR / "singmos" / (spec.get("filename") or "singmos_pro.pth")
        else:
            fn = str(spec.get("filename") or Path(str(spec.get("gh_path") or "nisqa.tar")).name)
            dst = MODELS_CACHE_DIR / "nisqa" / fn
        dst.parent.mkdir(parents=True, exist_ok=True)
        urls = list(spec["download_urls"])
        if (os.environ.get("HF_ENDPOINT") or "").rstrip("/") == HF_MIRROR_ENDPOINT:
            mirrors = [u for u in urls if "github.com" not in u.split("/")[2] and "raw.githubusercontent.com" not in u.split("/")[2]]
            raws = [u for u in urls if u not in mirrors]
            urls = mirrors + raws

        min_bytes = 10_000_000 if spec.get("local_kind") == "singmos" else 100_000
        dl_timeout = 180.0 if spec.get("local_kind") == "singmos" else 20.0
        last_err = None
        for u in urls:
            tmp = dst.with_suffix(dst.suffix + ".tmp")
            try:
                _stream_download_file(u, tmp, timeout=dl_timeout)
                if tmp.stat().st_size > min_bytes:
                    os.replace(str(tmp), str(dst))
                    last_err = None
                    break
                raise RuntimeError(f"下载文件大小异常: {tmp.stat().st_size} bytes")
            except Exception as exc:
                last_err = exc
                tmp.unlink(missing_ok=True)
        if last_err is not None:
            raise RuntimeError(f"下载失败: {last_err}")

        remote_sha = ""
        try:
            commits = _http_get_json(
                f"https://api.github.com/repos/{spec['gh_repo']}/commits?path={spec['gh_path']}&per_page=1",
                timeout=6.0,
            )
            remote_sha = str(commits[0]["sha"]) if commits else ""
        except Exception:
            remote_sha = ""

        fhash = _file_sha256_short(dst)
        _update_manifest_entry(
            key,
            {
                "remote_sha": remote_sha,
                "file_sha256": fhash,
                "checked_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        invalidate_models_status_cache()
        ver_lbl = remote_sha[:8] if remote_sha else f"sha:{fhash}"
        return f"{spec['name']} 已同步至 {ver_lbl}"

    if stype == "builtin":
        return f"{spec['name']} 为内置确定性引擎（无需下载）"

    if stype == "torchaudio":
        from .metrics_squim import SQUIMMetric

        m = SQUIMMetric(device="cpu")
        del m
        invalidate_models_status_cache()
        return f"{spec['name']} 已校验就绪（随 torchaudio 版本锁定）"

    return f"{spec['name']} 无需更新"


def filter_targets_for_language(keys: List[str], speech_lang: str) -> List[str]:
    """Filter engine target keys using `get_default_engines_for_language` so unused ASR models can be skipped."""
    enabled = get_default_engines_for_language(speech_lang or "zh", preset="all")
    return [k for k in keys if enabled.get(k, True)]


def filter_core_sync_targets(
    keys: Sequence[str],
    include_specialty: bool = False,
    include_legacy: bool = False,
) -> List[str]:
    """Keep only Core Elite engine keys by default (slim ~4.96 GB core), skipping archived legacy & optional add-ons."""
    from .accelerator import is_qwen3_asr_supported

    allowed: Set[str] = set(CORE_ENGINE_KEYS)
    if not is_qwen3_asr_supported():
        allowed.discard("qwen3_asr")
        allowed.update({"asr", "whisper"})
    if include_specialty:
        allowed |= set(SPECIALTY_ENGINE_KEYS)
    if include_legacy:
        allowed |= set(LEGACY_ENGINE_KEYS)
    return [k for k in keys if k in allowed]


def _dir_or_file_bytes(path: Path) -> int:
    if path.is_file():
        return int(path.stat().st_size)
    if path.is_dir():
        total = 0
        seen: Set[Path] = set()
        for f in path.rglob("*"):
            if f.is_file() and ".locks" not in f.parts:
                try:
                    rp = f.resolve()
                except OSError:
                    rp = f
                if rp in seen:
                    continue
                seen.add(rp)
                try:
                    total += int(rp.stat().st_size)
                except OSError:
                    pass
        return total
    return 0


def _collect_referenced_hf_blobs(cache_root: Path, exclude_dirs: Optional[Set[Path]] = None) -> Set[Path]:
    """Return resolved target Paths of every blob file referenced by kept `huggingface/hub/models--*` repos."""
    hub_dir = cache_root / "huggingface" / "hub"
    refs: Set[Path] = set()
    if not hub_dir.is_dir():
        return refs
    excl = {p.resolve() for p in (exclude_dirs or set())}
    for mdir in hub_dir.iterdir():
        if not mdir.is_dir() or not mdir.name.startswith("models--"):
            continue
        if _is_same_or_nested(mdir.resolve(), excl):
            continue
        for f in mdir.rglob("*"):
            if (f.is_file() or f.is_symlink()) and ".locks" not in f.parts:
                try:
                    refs.add(f.resolve())
                except OSError:
                    pass
    return refs


def _find_orphan_hf_blobs(cache_root: Path, exclude_dirs: Optional[Set[Path]] = None) -> List[Path]:
    """Locate unreferenced real files in `huggingface/hub/blobs` left behind by older legacy cleanups."""
    blobs_dir = cache_root / "huggingface" / "hub" / "blobs"
    if not blobs_dir.is_dir():
        return []
    refs = _collect_referenced_hf_blobs(cache_root, exclude_dirs=exclude_dirs)
    orphans: List[Path] = []
    for f in sorted(blobs_dir.rglob("*")):
        if not f.is_file() or f.name.startswith("."):
            continue
        if f.suffix == ".refs":
            target_blob = f.with_suffix("")
            try:
                if target_blob.resolve() in refs or target_blob in refs:
                    continue
            except OSError:
                pass
        try:
            rp = f.resolve()
            rp.relative_to(cache_root)
        except (ValueError, OSError):
            continue
        if rp not in refs and rp.stat().st_size > 0:
            orphans.append(f)
    return orphans


def _collect_engine_cache_paths(key: str, spec: Dict[str, Any], cache_root: Path) -> List[Path]:
    """Resolve concrete local cache directories/files owned by an engine inside `cache_root`."""
    paths: List[Path] = []
    stype = spec.get("source_type", "")
    if stype == "huggingface":
        hfd = str(spec.get("hf_dir_name") or "").strip()
        if hfd:
            p = cache_root / "huggingface" / "hub" / hfd
            if p.exists():
                paths.append(p)
        for sub_hfd in spec.get("sub_hf_dirs") or []:
            sp = cache_root / "huggingface" / "hub" / str(sub_hfd).strip()
            if sp.exists():
                paths.append(sp)
        if key == "whisper":
            p_turbo = cache_root / "huggingface" / "hub" / "models--openai--whisper-large-v3-turbo"
            if p_turbo.exists():
                paths.append(p_turbo)
    elif stype == "modelscope":
        rid = str(spec.get("repo_id") or "").strip()
        if rid:
            slug = rid.replace("/", "--")
            for cand in (
                cache_root / "modelscope" / "models" / slug,
                cache_root / "modelscope" / "models" / rid,
                cache_root / "modelscope" / "hub" / slug,
                cache_root / "modelscope" / "hub" / rid,
            ):
                if cand.exists():
                    paths.append(cand)
    elif stype == "github_file":
        lk = str(spec.get("local_kind") or "")
        fn = str(spec.get("filename") or Path(str(spec.get("gh_path") or "")).name)
        if fn:
            sub = "dnsmos" if lk == "dnsmos" else ("dnsmos_pro" if lk == "dnsmos_pro" else ("singmos" if lk == "singmos" else "nisqa"))
            cand = cache_root / sub / fn
            if cand.exists():
                paths.append(cand)
    return paths


def _is_same_or_nested(path: Path, ancestors: Set[Path]) -> bool:
    return any(path == anc or anc in path.parents for anc in ancestors)


def inspect_legacy_cache_reclaimable(cache_root: Optional[Path] = None) -> Dict[str, Any]:
    """Scan `models_cache/` for cached weights belonging strictly to retired legacy engines (safe to purge)."""
    root = Path(cache_root or MODELS_CACHE_DIR).resolve()
    reg = _build_registry()

    # Protect every path referenced by Core or Specialty engines so shared weights are never deleted
    protected: Set[Path] = set()
    for pk in CORE_ENGINE_KEYS | SPECIALTY_ENGINE_KEYS:
        if pk in reg:
            for pp in _collect_engine_cache_paths(pk, reg[pk], root):
                protected.add(pp.resolve())

    counted_resolved: Set[Path] = set()
    seen_raw: Set[Path] = set()
    entries: List[Dict[str, Any]] = []
    total_bytes = 0
    for lk in sorted(LEGACY_ENGINE_KEYS):
        spec = reg.get(lk)
        if not spec:
            continue
        raw_cands = _collect_engine_cache_paths(lk, spec, root)
        # Process real (non-symlink) shallower directories before symlinks/subdirectories
        raw_cands.sort(key=lambda x: (1 if x.is_symlink() else 0, len(x.parts)))
        own_paths: List[Path] = []
        own_bytes = 0
        for p in raw_cands:
            try:
                rp = p.resolve()
                rp.relative_to(root)
                Path(os.path.abspath(str(p))).relative_to(root)
            except (ValueError, OSError):
                continue
            if _is_same_or_nested(rp, protected) or any(rp in pp.parents for pp in protected):
                continue
            raw_abs = Path(os.path.abspath(str(p)))
            if raw_abs in seen_raw:
                continue
            seen_raw.add(raw_abs)
            if p.is_symlink():
                # Record symlink for clean unlinking alongside its real target, without double-counting disk bytes
                own_paths.append(raw_abs)
                continue
            if _is_same_or_nested(rp, counted_resolved):
                continue
            sz = _dir_or_file_bytes(rp)
            if sz > 0:
                counted_resolved.add(rp)
                own_paths.append(raw_abs)
                own_bytes += sz
        if own_bytes > 0 and own_paths:
            total_bytes += own_bytes
            entries.append({
                "key": lk,
                "name": spec["name"],
                "size_mb": round(own_bytes / (1024 * 1024), 1),
                "paths": [str(x) for x in own_paths],
            })

    legacy_dirs: Set[Path] = set()
    for ent in entries:
        for xp in ent.get("paths") or []:
            legacy_dirs.add(Path(xp))
    orphans = _find_orphan_hf_blobs(root, exclude_dirs=legacy_dirs)
    orphan_bytes = sum(int(o.stat().st_size) for o in orphans if o.exists())
    if orphan_bytes > 0 and orphans:
        total_bytes += orphan_bytes
        entries.append({
            "key": "hf_orphan_blobs",
            "name": "HF 孤儿缓存块（已删旧模型残留）",
            "size_mb": round(orphan_bytes / (1024 * 1024), 1),
            "paths": [str(o) for o in orphans],
        })

    return {
        "total_mb": round(total_bytes / (1024 * 1024), 1),
        "entries": entries,
    }


def purge_legacy_model_caches(
    keys: Optional[Sequence[str]] = None,
    cache_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Safely delete cached weights for archived legacy engines + orphan HF blobs inside `models_cache/` only."""
    root = Path(cache_root or MODELS_CACHE_DIR).resolve()
    allow_keys = (
        (set(LEGACY_ENGINE_KEYS) | {"hf_orphan_blobs"})
        if keys is None
        else ((set(keys) & set(LEGACY_ENGINE_KEYS)) | {"hf_orphan_blobs"})
    )
    scan = inspect_legacy_cache_reclaimable(cache_root=root)

    freed_bytes = 0
    removed_keys: List[str] = []
    errors: List[str] = []

    for ent in scan["entries"]:
        if ent["key"] not in allow_keys:
            continue
        ent_ok = True
        # Unlink symlinks first before removing real backing directories
        raw_list = [Path(rp) for rp in ent["paths"]]
        raw_list.sort(key=lambda x: (0 if x.is_symlink() else 1, -len(x.parts)))
        for p in raw_list:
            abs_p = Path(os.path.abspath(str(p)))
            try:
                abs_p.relative_to(root)
                if not p.is_symlink():
                    p.resolve().relative_to(root)
            except (ValueError, OSError):
                errors.append(f"Rejected unsafe path outside cache root: {p}")
                ent_ok = False
                continue
            if not p.exists() and not p.is_symlink():
                continue
            try:
                if p.is_symlink():
                    p.unlink()
                elif p.is_dir():
                    sz = _dir_or_file_bytes(p)
                    shutil.rmtree(p)
                    freed_bytes += sz
                else:
                    sz = _dir_or_file_bytes(p)
                    p.unlink()
                    freed_bytes += sz
            except Exception as exc:
                errors.append(f"{ent['key']}: {exc}")
                ent_ok = False
        if ent_ok:
            removed_keys.append(ent["key"])

    if cache_root is None and removed_keys:
        with _MANIFEST_LOCK:
            manifest = _load_manifest()
            eng_map = manifest.setdefault("engines", {})
            for rk in removed_keys:
                eng_map.pop(rk, None)
            _save_manifest(manifest)
        invalidate_models_status_cache()

    return {
        "freed_mb": round(freed_bytes / (1024 * 1024), 1),
        "removed_keys": removed_keys,
        "errors": errors,
    }


def export_models_cache_pack(
    dst_zip: str | Path,
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> Dict[str, Any]:
    """Package `<project_root>/models_cache/` into a fast uncompressed (ZIP_STORED) team sharing archive."""
    t0 = time.perf_counter()
    cache_root = MODELS_CACHE_DIR.resolve()
    dst = Path(dst_zip)
    dst.parent.mkdir(parents=True, exist_ok=True)
    skip_suffixes = (".tmp", ".incomplete", ".lock")

    hub_dir = (cache_root / "huggingface" / "hub").resolve()
    hub_blobs_dir = (hub_dir / "blobs").resolve()
    snapshot_targets: Set[Path] = set()
    if hub_dir.is_dir():
        for sf_p in hub_dir.glob("models--*/snapshots/**/*"):
            if sf_p.is_file() or sf_p.is_symlink():
                try:
                    snapshot_targets.add(sf_p.resolve())
                except OSError:
                    pass
    files: List[Path] = []
    seen_export: Set[Path] = set()
    for f in sorted(cache_root.rglob("*")):
        if not f.is_file() or f.name == ".write_probe" or f.name.endswith(skip_suffixes) or ".locks" in f.parts:
            continue
        abs_f = Path(os.path.abspath(str(f)))
        if _is_same_or_nested(abs_f, {hub_blobs_dir}):
            continue
        try:
            rp = f.resolve()
        except OSError:
            rp = f
        if hub_dir.is_dir() and "blobs" in abs_f.parts and _is_same_or_nested(abs_f, {hub_dir}) and rp in snapshot_targets:
            continue
        if rp in seen_export:
            continue
        seen_export.add(rp)
        files.append(f)
    total_bytes = sum(f.stat().st_size for f in files)
    written_bytes = 0

    if progress_cb:
        progress_cb(2, f"准备打包 {len(files)} 个缓存文件（{total_bytes / (1024 * 1024):.1f} MB）...")

    with zipfile.ZipFile(dst, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as zf:
        for idx, f in enumerate(files):
            rel = f.relative_to(cache_root).as_posix()
            zf.write(f, arcname=f"models_cache/{rel}")
            written_bytes += f.stat().st_size
            if progress_cb and (idx % 5 == 0 or idx + 1 == len(files)):
                pct = 5 + int((written_bytes / max(1, total_bytes)) * 93)
                progress_cb(pct, f"正在打包 ({idx + 1}/{len(files)})：{written_bytes / (1024 * 1024):.1f} MB")

    elapsed = round(time.perf_counter() - t0, 2)
    if progress_cb:
        progress_cb(100, f"离线模型包导出完成：{len(files)} 个文件")
    return {
        "zip_path": str(dst),
        "file_count": len(files),
        "total_mb": round(total_bytes / (1024 * 1024), 1),
        "elapsed_sec": elapsed,
    }


def import_models_cache_pack(
    src_zip: str | Path,
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> Dict[str, Any]:
    """Safely extract a team `models_cache` zip archive into `<project_root>/models_cache/` with ZipSlip guards."""
    t0 = time.perf_counter()
    cache_root = MODELS_CACHE_DIR.resolve()
    cache_root.mkdir(parents=True, exist_ok=True)
    src = Path(src_zip)
    extracted_files = 0
    extracted_bytes = 0

    with zipfile.ZipFile(src, "r") as zf:
        members = [m for m in zf.infolist() if not m.is_dir()]
        total_bytes = sum(max(0, int(m.file_size)) for m in members)
        if progress_cb:
            progress_cb(2, f"准备导入 {len(members)} 个缓存文件（{total_bytes / (1024 * 1024):.1f} MB）...")

        for idx, m in enumerate(members):
            raw_name = m.filename.replace("\\", "/")
            if raw_name.startswith("/") or ":" in raw_name.split("/")[0]:
                raise ValueError(f"Unsafe archive path rejected: {m.filename}")
            rel = raw_name[len("models_cache/"):] if raw_name.startswith("models_cache/") else raw_name
            if not rel or rel.endswith("/"):
                continue
            target = (cache_root / rel).resolve()
            try:
                target.relative_to(cache_root)
            except ValueError as exc:
                raise ValueError(f"Unsafe ZipSlip path rejected: {m.filename}") from exc

            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(m, "r") as z_in, open(target, "wb") as f_out:
                while True:
                    chunk = z_in.read(1 << 20)
                    if not chunk:
                        break
                    f_out.write(chunk)
                    extracted_bytes += len(chunk)
            extracted_files += 1
            if progress_cb and (idx % 5 == 0 or idx + 1 == len(members)):
                pct = 5 + int((extracted_bytes / max(1, total_bytes)) * 90)
                progress_cb(pct, f"正在解压 ({idx + 1}/{len(members)})：{extracted_bytes / (1024 * 1024):.1f} MB")

    invalidate_models_status_cache()
    statuses = inspect_models_status()
    core_ok = sum(1 for s in statuses if s.get("ready") and s["key"] in CORE_ENGINE_KEYS)
    spec_ok = sum(1 for s in statuses if s.get("ready") and s["key"] in SPECIALTY_ENGINE_KEYS)
    ready_cnt = sum(1 for s in statuses if s.get("ready"))
    elapsed = round(time.perf_counter() - t0, 2)
    if progress_cb:
        progress_cb(
            100,
            f"离线模型包导入完成：核心 {core_ok}/{len(CORE_ENGINE_KEYS)} · 专项 {spec_ok}/{len(SPECIALTY_ENGINE_KEYS)}",
        )
    return {
        "file_count": extracted_files,
        "total_mb": round(extracted_bytes / (1024 * 1024), 1),
        "elapsed_sec": elapsed,
        "ready_count": ready_cnt,
        "core_ready": core_ok,
        "core_total": len(CORE_ENGINE_KEYS),
        "specialty_ready": spec_ok,
        "specialty_total": len(SPECIALTY_ENGINE_KEYS),
        "total_engines": len(statuses),
    }


def get_optional_whisper_turbo_status() -> Dict[str, Any]:
    """Inspect whether optional high-accuracy `openai/whisper-large-v3-turbo` is cached locally."""
    configure_local_model_cache()
    hf_hub = MODELS_CACHE_DIR / "huggingface" / "hub"
    d = hf_hub / "models--openai--whisper-large-v3-turbo"
    ready = d.is_dir() and (any(d.rglob("*.safetensors")) or any(d.rglob("*.bin")))
    sha = _read_hf_local_sha("models--openai--whisper-large-v3-turbo") if ready else None
    size_mb = 0.0
    if d.is_dir():
        size_mb = round(sum(f.stat().st_size for f in d.rglob("*") if f.is_file()) / (1024 * 1024), 1)
    return {
        "repo_id": "openai/whisper-large-v3-turbo",
        "ready": bool(ready),
        "local_version": sha[:8] if sha else "-",
        "size_mb": size_mb,
        "path": str(d),
    }


def download_optional_whisper_turbo(progress_cb: Optional[Callable[[int, str], None]] = None) -> str:
    """Download optional `openai/whisper-large-v3-turbo` safely into `models_cache/` with mirror fallback."""
    sanitize_dead_local_proxies()
    configure_local_model_cache()
    configure_hf_mirror("auto")
    if progress_cb:
        progress_cb(15, "Downloading openai/whisper-large-v3-turbo (High-Accuracy Multilingual ASR)...")
    from huggingface_hub import snapshot_download

    hf_cache = str(MODELS_CACHE_DIR / "huggingface" / "hub")
    endpoint = os.environ.get("HF_ENDPOINT") or None
    note = ""
    try:
        snapshot_download(
            repo_id="openai/whisper-large-v3-turbo",
            cache_dir=hf_cache,
            local_files_only=False,
            ignore_patterns=["*.h5", "*.msgpack", "*.ot", "pytorch_model.bin", "*.tflite"],
            max_workers=8,
            endpoint=endpoint,
        )
    except Exception:
        if (endpoint or "").rstrip("/") != HF_MIRROR_ENDPOINT:
            configure_hf_mirror("mirror")
            snapshot_download(
                repo_id="openai/whisper-large-v3-turbo",
                cache_dir=hf_cache,
                local_files_only=False,
                ignore_patterns=["*.h5", "*.msgpack", "*.ot", "pytorch_model.bin", "*.tflite"],
                max_workers=8,
                endpoint=HF_MIRROR_ENDPOINT,
            )
            note = " (via hf-mirror.com)"
        else:
            raise
    invalidate_models_status_cache()
    if progress_cb:
        progress_cb(100, "openai/whisper-large-v3-turbo ready.")
    return f"openai/whisper-large-v3-turbo ready{note}"
