"""Dynamic version-pinned manifest, upstream update checker, and explicit one-click sync for N engines & repo.

Automatically reads every registered plugin from `vc_eval/engines/` — adding Engine #12, #13...
automatically inherits version fingerprinting, upstream update checking, and one-click sync!
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from .engines import get_all_plugins
from .net_env import (
    HF_MIRROR_ENDPOINT,
    MODELS_CACHE_DIR,
    ROOT_DIR,
    configure_hf_mirror,
    configure_local_model_cache,
    get_dnsmos_weight_path,
    get_nisqa_weight_path,
    inspect_models_status,
    sanitize_dead_local_proxies,
)

MANIFEST_PATH = MODELS_CACHE_DIR / "manifest.json"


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
    MANIFEST_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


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
                wpath = (
                    get_dnsmos_weight_path()
                    if spec["local_kind"] == "dnsmos"
                    else get_nisqa_weight_path(spec["filename"] or Path(spec["gh_path"]).name)
                )
                gh_sha = rec.get("remote_sha")
                fhash = rec.get("file_sha256") or _file_sha256_short(wpath)
                local_ver = f"{gh_sha[:8]}" if gh_sha else (f"sha:{fhash}" if fhash else "本地已就绪")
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


def pull_repo_update() -> Dict[str, Any]:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    st = subprocess.run(["git", "status", "--porcelain"], cwd=str(ROOT_DIR), capture_output=True, text=True, timeout=8, creationflags=flags)
    if st.stdout.strip():
        return {"ok": False, "message": "检测到本地有未提交的代码改动，为防覆盖已取消自动拉取；请先提交或暂存后再更新。"}
    pull = subprocess.run(["git", "pull", "--ff-only", "origin", "main"], cwd=str(ROOT_DIR), capture_output=True, text=True, timeout=30, creationflags=flags)
    if pull.returncode != 0:
        return {"ok": False, "message": f"拉取失败：\n{(pull.stderr or pull.stdout).strip()}"}

    if sys.platform == "win32":
        build_ps1 = ROOT_DIR / "launcher" / "build_exe.ps1"
        if build_ps1.exists():
            subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(build_ps1)], cwd=str(ROOT_DIR), capture_output=True, text=True, timeout=20, creationflags=flags)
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
                wpath = (
                    get_dnsmos_weight_path()
                    if spec["local_kind"] == "dnsmos"
                    else get_nisqa_weight_path(spec["filename"] or Path(spec["gh_path"]).name)
                )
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
    """Download minimal required HF artifacts (single-file for UTMOSv2/SCOREQ, safetensors-only for Whisper)."""
    from huggingface_hub import HfApi, hf_hub_download, snapshot_download

    hf_cache = str(MODELS_CACHE_DIR / "huggingface" / "hub")
    if key in {"utmos", "scoreq"} and spec.get("key_file"):
        hf_hub_download(
            repo_id=spec["repo_id"],
            filename=spec["key_file"],
            cache_dir=hf_cache,
            endpoint=endpoint,
        )
    elif key == "whisper":
        snapshot_download(
            repo_id=spec["repo_id"],
            cache_dir=hf_cache,
            local_files_only=False,
            ignore_patterns=["*.h5", "*.msgpack", "*.ot", "pytorch_model.bin", "*.tflite"],
            endpoint=endpoint,
        )
    else:
        snapshot_download(
            repo_id=spec["repo_id"],
            cache_dir=hf_cache,
            local_files_only=False,
            endpoint=endpoint,
        )
    info = HfApi(endpoint=endpoint).model_info(spec["repo_id"], timeout=10)
    return str(info.sha or "")


def sync_engine_update(key: str, allow_mirror_fallback: bool = True) -> str:
    """Explicitly pull/refresh upstream weights for one registered engine into `models_cache/`."""
    sanitize_dead_local_proxies()
    configure_local_model_cache()
    reg = _build_registry()
    spec = reg[key]
    stype = spec["source_type"]
    manifest = _load_manifest()
    saved_eng = manifest.setdefault("engines", {})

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
        saved_eng[key] = {"remote_sha": remote_sha, "checked_at": datetime.now(timezone.utc).isoformat()}
        _save_manifest(manifest)
        return f"{spec['name']} 已同步至 {remote_sha[:8]}{fallback_note}"

    if stype == "modelscope":
        from modelscope.hub.api import HubApi
        from modelscope.hub.snapshot_download import snapshot_download as ms_snapshot_download

        ms_snapshot_download(spec["repo_id"], revision="master", cache_dir=str(MODELS_CACHE_DIR / "modelscope"))
        ms_api = HubApi()
        meta = ms_api.get_model(spec["repo_id"])
        _, tags = ms_api.get_model_branches_and_tags(spec["repo_id"])
        latest_tag = tags[0] if tags else "master"
        wf = _find_ms_weight_file(spec["repo_id"], spec["weight_file"])
        saved_eng[key] = {
            "latest_tag": latest_tag,
            "remote_updated_at": _to_unix_ts(meta.get("UpdatedAt")),
            "weight_size": wf.stat().st_size if wf and wf.is_file() else 0,
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }
        _save_manifest(manifest)
        return f"{spec['name']} 已同步至 {latest_tag}"

    if stype == "github_file":
        dst = (
            get_dnsmos_weight_path()
            if spec["local_kind"] == "dnsmos"
            else get_nisqa_weight_path(spec["filename"] or Path(spec["gh_path"]).name)
        )
        dst.parent.mkdir(parents=True, exist_ok=True)
        last_err = None
        for u in spec["download_urls"]:
            try:
                tmp = dst.with_suffix(dst.suffix + ".tmp")
                urllib.request.urlretrieve(u, str(tmp))
                if tmp.stat().st_size > 100_000:
                    tmp.replace(dst)
                    last_err = None
                    break
            except Exception as exc:
                last_err = exc
        if last_err is not None:
            raise RuntimeError(f"下载失败: {last_err}")
        commits = _http_get_json(f"https://api.github.com/repos/{spec['gh_repo']}/commits?path={spec['gh_path']}&per_page=1", timeout=6.0)
        remote_sha = str(commits[0]["sha"]) if commits else ""
        saved_eng[key] = {
            "remote_sha": remote_sha,
            "file_sha256": _file_sha256_short(dst),
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }
        _save_manifest(manifest)
        return f"{spec['name']} 已同步至 {remote_sha[:8]}"

    if stype == "torchaudio":
        from .metrics_squim import SQUIMMetric

        m = SQUIMMetric(device="cpu")
        del m
        return f"{spec['name']} 已校验就绪（随 torchaudio 版本锁定）"

    return f"{spec['name']} 无需更新"
