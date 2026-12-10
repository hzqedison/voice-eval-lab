"""GitHub Releases dual-channel self-updater for Voice Eval Lab (Git + Portable ZIP + Local Offline ZIP).

Design principles:
- Zero startup blocking: background check with tight timeout and clean offline fallback.
- Dual-channel upgrade:
    * Channel A (`git` repo): safe `git pull --ff-only` with dirty-tree guard.
    * Channel B (`portable` ZIP install or manual offline ZIP import): SHA-256 verification,
      strict ZipSlip guard, and strict preservation of `models_cache/`, `results/`, `.venv/`,
      and user `config.yaml`.
- Antivirus-friendly launcher policy: `VoiceEvalLab.exe` / `VoiceTestWizard.exe` are ONLY touched
  if the incoming ZIP contains a different SHA-256 binary; when changed, they are staged as `.new`
  and swapped atomically on exit via a tiny post-exit script.
- Dependency sync: compares `requirements.txt` SHA-256 before vs after extraction so `.venv` pip
  only runs incrementally when dependencies actually changed.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from . import __version__
from .model_updater import pull_repo_update
from .net_env import ROOT_DIR, sanitize_dead_local_proxies

GITHUB_REPO = "hzqedison/voice-eval-lab"
GITHUB_RELEASES_WEB = f"https://github.com/{GITHUB_REPO}/releases"
USER_PREFS_PATH = ROOT_DIR / "results" / ".user_prefs.json"

PROTECTED_TOP_LEVEL = frozenset({
    "models_cache",
    "results",
    ".venv",
    ".git",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    "captured",
    "captured_live",
    "captured_imports",
    "sample_audio",
})
PROTECTED_FILES = frozenset({
    "config.yaml",
    "config_calibrated.yaml",
    ".user_prefs.json",
})
LAUNCHER_EXES = frozenset({
    "VoiceEvalLab.exe",
    "VoiceTestWizard.exe",
})

_SEMVER_RE = re.compile(r"(\d+)(?:\.(\d+))?(?:\.(\d+))?")


def parse_semver(ver: str) -> Tuple[int, int, int]:
    """Parse version/tag string (e.g. 'v0.47.0', '0.46.1-beta') into a comparable 3-tuple."""
    raw = str(ver or "").strip().lstrip("vV")
    m = _SEMVER_RE.search(raw)
    if not m:
        return (0, 0, 0)
    return (int(m.group(1) or 0), int(m.group(2) or 0), int(m.group(3) or 0))


def is_newer_version(remote_ver: str, local_ver: str = __version__) -> bool:
    """Return True strictly when `remote_ver` is newer than `local_ver`."""
    return parse_semver(remote_ver) > parse_semver(local_ver)


def normalize_mirror_prefix(prefix: str) -> str:
    """Normalize an optional GitHub download mirror prefix (empty string means direct GitHub)."""
    p = str(prefix or "").strip()
    if not p:
        return ""
    if not (p.startswith("https://") or p.startswith("http://")):
        return ""
    return p.rstrip("/") + "/"


def apply_github_mirror(url: str, mirror_prefix: str = "") -> str:
    """Apply optional user-supplied mirror prefix to `https://github.com/...` download URLs."""
    u = str(url or "").strip()
    pref = normalize_mirror_prefix(mirror_prefix)
    if not pref or not u:
        return u
    if u.startswith(pref):
        return u
    if u.startswith("https://github.com/") or u.startswith("https://objects.githubusercontent.com/"):
        return f"{pref}{u}"
    return u


def load_updater_prefs(prefs_path: Path = USER_PREFS_PATH) -> Dict[str, str]:
    """Read local updater preferences from untracked `results/.user_prefs.json`."""
    out = {"ignored_version": "", "mirror_prefix": ""}
    if not prefs_path.is_file():
        return out
    try:
        raw = json.loads(prefs_path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            out["ignored_version"] = str(raw.get("ignored_update_version") or "").strip()
            out["mirror_prefix"] = normalize_mirror_prefix(str(raw.get("github_mirror_prefix") or ""))
    except Exception:
        pass
    return out


def save_updater_prefs(
    prefs_path: Path = USER_PREFS_PATH,
    *,
    ignored_version: Optional[str] = None,
    mirror_prefix: Optional[str] = None,
) -> Dict[str, str]:
    """Merge updater preferences into untracked `results/.user_prefs.json` without touching `config.yaml`."""
    data: Dict[str, Any] = {}
    if prefs_path.is_file():
        try:
            loaded = json.loads(prefs_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except Exception:
            data = {}
    if ignored_version is not None:
        data["ignored_update_version"] = str(ignored_version).strip()
    if mirror_prefix is not None:
        data["github_mirror_prefix"] = normalize_mirror_prefix(mirror_prefix)
    prefs_path.parent.mkdir(parents=True, exist_ok=True)
    prefs_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return load_updater_prefs(prefs_path)


def detect_install_mode(root_dir: Path = ROOT_DIR) -> str:
    """Return `'git'` if running inside a Git checkout, else `'portable'` (Release ZIP install)."""
    return "git" if (Path(root_dir) / ".git").exists() else "portable"


def compute_file_sha256(file_path: Path) -> str:
    """Compute lowercase SHA-256 hex digest of a local file."""
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        while True:
            chunk = f.read(1 << 20)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest().lower()


def compute_bytes_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().lower()


def verify_file_sha256(file_path: Path, expected_hex: str) -> bool:
    exp = str(expected_hex or "").strip().lower()
    if len(exp) != 64:
        return False
    return compute_file_sha256(file_path) == exp


def parse_sha256sums(text: str) -> Dict[str, str]:
    """Parse GNU `sha256sum` formatted text (`<64-hex>  <filename>`) into `{basename: hex}`."""
    out: Dict[str, str] = {}
    for line in str(text or "").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        parts = s.split(None, 1)
        if len(parts) != 2:
            continue
        digest = parts[0].strip().lower()
        fname = parts[1].strip().lstrip("*").replace("\\", "/")
        if len(digest) == 64 and all(c in "0123456789abcdef" for c in digest) and fname:
            out[fname] = digest
            out[Path(fname).name] = digest
    return out


def select_platform_release_asset(
    assets: Sequence[Dict[str, Any]],
    platform_name: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """Select the best matching platform portable ZIP asset and optional `SHA256SUMS.txt` asset."""
    plat = (platform_name or sys.platform).lower()
    checksum_asset: Optional[Dict[str, Any]] = None
    zip_assets: List[Dict[str, Any]] = []

    for a in assets or []:
        if not isinstance(a, dict):
            continue
        name = str(a.get("name") or "")
        low = name.lower()
        if low in ("sha256sums.txt", "checksums.txt") or "sha256" in low:
            checksum_asset = a
        elif low.endswith(".zip"):
            zip_assets.append(a)

    chosen: Optional[Dict[str, Any]] = None
    if plat.startswith("win"):
        for a in zip_assets:
            low = str(a.get("name") or "").lower()
            if "win" in low or "portable" in low:
                chosen = a
                break
    elif plat == "darwin" or "mac" in plat:
        for a in zip_assets:
            low = str(a.get("name") or "").lower()
            if "mac" in low or "darwin" in low or "osx" in low:
                chosen = a
                break
    if chosen is None and zip_assets:
        chosen = zip_assets[0]
    return chosen, checksum_asset


def _http_get_bytes(url: str, timeout: float = 5.0, headers: Optional[Dict[str, str]] = None) -> bytes:
    req_headers = {
        "User-Agent": f"VoiceEvalLab/{__version__}",
        "Accept": "application/vnd.github+json",
    }
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def check_github_release_update(
    repo: str = GITHUB_REPO,
    current_version: str = __version__,
    timeout: float = 4.0,
    mirror_prefix: str = "",
    ignore_version: str = "",
    platform_name: Optional[str] = None,
    root_dir: Path = ROOT_DIR,
) -> Dict[str, Any]:
    """Query GitHub Releases `/releases/latest` and return structured update metadata."""
    sanitize_dead_local_proxies()
    mode = detect_install_mode(root_dir)
    api_url = f"https://api.github.com/repos/{repo}/releases/latest"
    web_url = f"https://github.com/{repo}/releases"
    base: Dict[str, Any] = {
        "ok": False,
        "status": "offline",
        "update_available": False,
        "current_version": str(current_version),
        "latest_version": str(current_version),
        "tag_name": f"v{str(current_version).lstrip('vV')}",
        "release_name": "",
        "release_notes": "",
        "published_at": "",
        "html_url": web_url,
        "asset_name": "",
        "asset_url": "",
        "asset_size_mb": 0.0,
        "checksums_url": "",
        "install_mode": mode,
        "message": "",
    }

    try:
        raw_bytes = _http_get_bytes(api_url, timeout=timeout)
        payload = json.loads(raw_bytes.decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            base["ok"] = True
            base["status"] = "no_release"
            base["message"] = "No published GitHub Release yet."
            return base
        base["message"] = f"HTTP {exc.code}: {exc.reason}"
        return base
    except Exception as exc:
        base["message"] = str(exc)
        return base

    tag = str(payload.get("tag_name") or "").strip()
    latest_clean = tag.lstrip("vV") or str(current_version)
    assets = payload.get("assets") or []
    asset, csum = select_platform_release_asset(assets, platform_name=platform_name)
    raw_asset_url = str((asset or {}).get("browser_download_url") or "")
    raw_csum_url = str((csum or {}).get("browser_download_url") or "")
    if not raw_asset_url and payload.get("zipball_url"):
        raw_asset_url = str(payload.get("zipball_url") or "")

    base.update({
        "ok": True,
        "latest_version": latest_clean,
        "tag_name": tag or f"v{latest_clean}",
        "release_name": str(payload.get("name") or tag or f"v{latest_clean}"),
        "release_notes": str(payload.get("body") or "").strip(),
        "published_at": str(payload.get("published_at") or ""),
        "html_url": str(payload.get("html_url") or web_url),
        "asset_name": str((asset or {}).get("name") or ""),
        "raw_asset_url": raw_asset_url,
        "asset_url": apply_github_mirror(raw_asset_url, mirror_prefix),
        "asset_size_mb": round(float((asset or {}).get("size") or 0) / (1024 * 1024), 2),
        "raw_checksums_url": raw_csum_url,
        "checksums_url": apply_github_mirror(raw_csum_url, mirror_prefix) if raw_csum_url else "",
    })

    if is_newer_version(latest_clean, current_version):
        ign = str(ignore_version or "").strip().lstrip("vV")
        if ign and parse_semver(ign) == parse_semver(latest_clean):
            base["status"] = "ignored"
            base["update_available"] = False
            base["message"] = f"v{latest_clean} skipped by user."
        else:
            base["status"] = "update_available"
            base["update_available"] = True
            base["message"] = f"Update available: v{current_version} -> v{latest_clean}"
    else:
        base["status"] = "up_to_date"
        base["update_available"] = False
        base["message"] = f"Already up to date (v{current_version})."
    return base


def download_release_asset(
    url: str,
    dst_path: Path,
    timeout: float = 60.0,
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> Path:
    """Stream-download a GitHub Release ZIP asset with live percentage updates."""
    sanitize_dead_local_proxies()
    dst_path = Path(dst_path)
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dst_path.with_suffix(dst_path.suffix + ".part")
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": f"VoiceEvalLab/{__version__}",
            "Accept": "application/octet-stream",
        },
    )
    if progress_cb:
        progress_cb(5, f"Connecting: {url.split('/')[-1]}...")
    downloaded = 0
    with urllib.request.urlopen(req, timeout=timeout) as resp, open(tmp_path, "wb") as f_out:
        total = int(resp.headers.get("Content-Length") or 0)
        while True:
            chunk = resp.read(256 * 1024)
            if not chunk:
                break
            f_out.write(chunk)
            downloaded += len(chunk)
            if progress_cb:
                mb = downloaded / (1024 * 1024)
                if total > 0:
                    pct = 5 + int((downloaded / total) * 65)
                    tot_mb = total / (1024 * 1024)
                    progress_cb(min(70, pct), f"Downloading ({mb:.1f} / {tot_mb:.1f} MB)...")
                else:
                    progress_cb(35, f"Downloading ({mb:.1f} MB)...")
    os.replace(tmp_path, dst_path)
    return dst_path


def _detect_common_zip_prefix(names: Sequence[str]) -> str:
    """Detect if all non-empty ZIP entries live under one single root directory (e.g. `VoiceEvalLab-v0.47.0/`)."""
    tops = set()
    for raw in names:
        norm = raw.replace("\\", "/").lstrip("/")
        if not norm:
            continue
        parts = [p for p in norm.split("/") if p]
        if len(parts) < 2:
            return ""
        tops.add(parts[0])
        if len(tops) > 1:
            return ""
    if len(tops) == 1:
        top = next(iter(tops))
        # Do not strip if the lone top folder IS a real repo subfolder like `vc_eval`
        if top not in {"vc_eval", "assets", "docs", "scripts", "launcher", "tests", "VoiceEvalLab.app"}:
            return top + "/"
    return ""


def write_launcher_swap_script(
    root_dir: Path,
    staged_launchers: Sequence[str],
    relaunch_exe: str = "VoiceEvalLab.exe",
) -> Optional[Path]:
    """Generate a tiny post-exit Windows batch script to atomically swap updated `.exe.new` launchers and relaunch."""
    if not staged_launchers:
        return None
    root = Path(root_dir).resolve()
    script_dir = root / "results"
    script_dir.mkdir(parents=True, exist_ok=True)
    script_path = script_dir / "_apply_launcher_swap.cmd"
    lines = [
        "@echo off",
        "chcp 65001 >nul",
        "setlocal",
        "ping 127.0.0.1 -n 2 >nul",
        f'cd /d "{root}"',
    ]
    for exe_name in staged_launchers:
        safe_name = Path(exe_name).name
        if safe_name not in LAUNCHER_EXES:
            continue
        lines.append(f'if exist "{safe_name}.new" move /Y "{safe_name}.new" "{safe_name}" >nul')
    safe_relaunch = Path(relaunch_exe).name
    if safe_relaunch in LAUNCHER_EXES:
        lines.append(f'if exist "{safe_relaunch}" start "" "{root / safe_relaunch}"')
    lines.append('del "%~f0" >nul 2>&1')
    script_path.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
    return script_path


def apply_portable_zip_update(
    zip_path: str | Path,
    root_dir: Path = ROOT_DIR,
    expected_sha256: Optional[str] = None,
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> Dict[str, Any]:
    """Safely extract a Voice Eval Lab release ZIP onto `root_dir`, strictly preserving user data & unchanged EXEs."""
    zpath = Path(zip_path)
    if not zpath.is_file():
        raise FileNotFoundError(f"Update archive not found: {zpath}")

    if expected_sha256:
        if progress_cb:
            progress_cb(72, "Verifying SHA-256 checksum...")
        if not verify_file_sha256(zpath, expected_sha256):
            raise ValueError("SHA-256 checksum mismatch! Aborted update to protect installation.")

    root = Path(root_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    req_path = root / "requirements.txt"
    req_sha_before = compute_file_sha256(req_path) if req_path.is_file() else ""

    updated_files = 0
    skipped_protected = 0
    skipped_unchanged_exe = 0
    staged_launchers: List[str] = []

    with zipfile.ZipFile(zpath, "r") as zf:
        members = [m for m in zf.infolist() if not m.is_dir()]
        prefix = _detect_common_zip_prefix([m.filename for m in members])

        # First pass: validate EVERY archive path before writing anything (atomic ZipSlip defense)
        validated: List[Tuple[zipfile.ZipInfo, str, Path]] = []
        for m in members:
            raw_name = m.filename.replace("\\", "/")
            if raw_name.startswith("/") or ":" in raw_name.split("/")[0]:
                raise ValueError(f"Unsafe absolute archive path rejected: {m.filename}")
            rel = raw_name[len(prefix):] if (prefix and raw_name.startswith(prefix)) else raw_name
            rel = rel.lstrip("/")
            if not rel or rel.endswith("/"):
                continue
            parts = [p for p in rel.split("/") if p]
            if any(p == ".." for p in parts):
                raise ValueError(f"Unsafe ZipSlip path rejected: {m.filename}")
            target = (root / rel).resolve()
            try:
                target.relative_to(root)
            except ValueError as exc:
                raise ValueError(f"Unsafe ZipSlip target outside root rejected: {m.filename}") from exc
            validated.append((m, rel, target))

        total = max(1, len(validated))
        for idx, (m, rel, target) in enumerate(validated):
            parts = rel.split("/")
            top = parts[0]
            # Strict preservation of user caches, results, venv, git history & local config.yaml
            if top in PROTECTED_TOP_LEVEL or (len(parts) == 1 and top in PROTECTED_FILES and target.exists()):
                skipped_protected += 1
                continue

            data = zf.read(m)
            # AV-friendly launcher rule: never touch unchanged .exe; stage changed .exe as .new
            if len(parts) == 1 and top in LAUNCHER_EXES:
                if target.is_file() and compute_file_sha256(target) == compute_bytes_sha256(data):
                    skipped_unchanged_exe += 1
                    continue
                if target.is_file():
                    staged = root / f"{top}.new"
                    staged.write_bytes(data)
                    staged_launchers.append(top)
                    updated_files += 1
                    continue

            target.parent.mkdir(parents=True, exist_ok=True)
            tmp_out = target.with_name(f".{target.name}.upd_tmp")
            tmp_out.write_bytes(data)
            os.replace(tmp_out, target)
            if os.name != "nt":
                unix_mode = (int(getattr(m, "external_attr", 0)) >> 16) & 0o777
                if unix_mode & 0o111:
                    os.chmod(target, unix_mode | 0o644)
                elif rel.endswith(".sh") or rel.endswith("VoiceEvalLab.app/Contents/MacOS/VoiceEvalLab"):
                    os.chmod(target, 0o755)
            updated_files += 1

            if progress_cb and (idx % 12 == 0 or idx + 1 == total):
                pct = 74 + int(((idx + 1) / total) * 20)
                progress_cb(min(94, pct), f"Updating files ({idx + 1}/{total})...")

    req_sha_after = compute_file_sha256(req_path) if req_path.is_file() else ""
    deps_changed = bool(req_sha_after and req_sha_after != req_sha_before)
    swap_script = write_launcher_swap_script(root, staged_launchers) if staged_launchers else None

    if progress_cb:
        progress_cb(96, f"Extracted {updated_files} files cleanly.")

    return {
        "ok": True,
        "updated_files": updated_files,
        "skipped_protected": skipped_protected,
        "skipped_unchanged_exe": skipped_unchanged_exe,
        "staged_launchers": staged_launchers,
        "deps_changed": deps_changed,
        "swap_script": str(swap_script) if swap_script else "",
        "message": (
            f"Updated {updated_files} files safely (preserved {skipped_protected} user-data paths"
            + (f", staged launcher swap: {', '.join(staged_launchers)}" if staged_launchers else "")
            + ")."
        ),
    }


def _run_incremental_pip_sync(root_dir: Path, progress_cb: Optional[Callable[[int, str], None]] = None) -> Tuple[bool, str]:
    """Run incremental `pip install -r requirements.txt` inside `.venv` when requirements changed."""
    sanitize_dead_local_proxies()
    root = Path(root_dir).resolve()
    req_file = root / "requirements.txt"
    if not req_file.is_file():
        return True, ""
    venv_py = (
        root / ".venv" / "Scripts" / "python.exe"
        if sys.platform == "win32"
        else root / ".venv" / "bin" / "python"
    )
    py_exe = str(venv_py) if venv_py.is_file() else sys.executable
    if progress_cb:
        progress_cb(97, "Syncing updated Python dependencies (pip)...")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    cmd_base = [py_exe, "-m", "pip", "install", "-r", str(req_file), "--disable-pip-version-check"]
    env = os.environ.copy()
    try:
        proc = subprocess.run(
            cmd_base,
            cwd=str(root),
            env=env,
            capture_output=True,
            text=True,
            timeout=300,
            creationflags=flags,
        )
        if proc.returncode != 0:
            proc = subprocess.run(
                cmd_base + ["-i", "https://pypi.tuna.tsinghua.edu.cn/simple"],
                cwd=str(root),
                env=env,
                capture_output=True,
                text=True,
                timeout=300,
                creationflags=flags,
            )
        if proc.returncode != 0:
            return False, (proc.stderr or proc.stdout).strip()[-500:]
        return True, "Python dependencies synced."
    except Exception as exc:
        return False, str(exc)


def perform_app_update(
    release_info: Optional[Dict[str, Any]] = None,
    local_zip_path: Optional[str | Path] = None,
    root_dir: Path = ROOT_DIR,
    mirror_prefix: str = "",
    run_pip_if_needed: bool = True,
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> Dict[str, Any]:
    """Execute unified app update via Local ZIP, Git fast-forward pull, or GitHub Releases ZIP."""
    root = Path(root_dir).resolve()

    # Path 1: Explicit offline/local Release ZIP import
    if local_zip_path:
        res = apply_portable_zip_update(local_zip_path, root_dir=root, progress_cb=progress_cb)
        if res.get("deps_changed") and run_pip_if_needed:
            ok_pip, pip_msg = _run_incremental_pip_sync(root, progress_cb=progress_cb)
            res["pip_ok"] = ok_pip
            res["pip_message"] = pip_msg
        if progress_cb:
            progress_cb(100, "Update ready — restart to apply.")
        return res

    # Path 2: Git checkout fast-forward pull (Channel A)
    if detect_install_mode(root) == "git":
        if progress_cb:
            progress_cb(25, "Running git pull --ff-only origin main...")
        req_path = root / "requirements.txt"
        req_before = compute_file_sha256(req_path) if req_path.is_file() else ""
        pull_res = pull_repo_update(root_dir=root)
        if not pull_res.get("ok"):
            return {"ok": False, "channel": "git", "message": pull_res.get("message", "git pull failed.")}
        req_after = compute_file_sha256(req_path) if req_path.is_file() else ""
        deps_changed = bool(req_after and req_after != req_before)
        pip_msg = ""
        if deps_changed and run_pip_if_needed:
            _, pip_msg = _run_incremental_pip_sync(root, progress_cb=progress_cb)
        if progress_cb:
            progress_cb(100, "Git update complete — restart to apply.")
        return {
            "ok": True,
            "channel": "git",
            "deps_changed": deps_changed,
            "swap_script": "",
            "message": pull_res.get("message", "Updated cleanly.") + (f"\n{pip_msg}" if pip_msg else ""),
        }

    # Path 3: Portable ZIP Release download + SHA-256 verify + safe extract (Channel B)
    info = release_info or check_github_release_update(mirror_prefix=mirror_prefix, root_dir=root)
    base_asset_url = str(info.get("raw_asset_url") or info.get("asset_url") or "").strip()
    if not base_asset_url:
        return {
            "ok": False,
            "channel": "portable",
            "message": "No downloadable Release ZIP asset found. Please download manually from GitHub Releases.",
        }
    asset_url = apply_github_mirror(base_asset_url, mirror_prefix) if mirror_prefix else str(info.get("asset_url") or base_asset_url).strip()

    tmp_dir = root / "results" / "_update_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    zip_name = str(info.get("asset_name") or f"VoiceEvalLab-{info.get('tag_name', 'latest')}.zip")
    dst_zip = tmp_dir / zip_name

    expected_sha: Optional[str] = None
    base_csum_url = str(info.get("raw_checksums_url") or info.get("checksums_url") or "").strip()
    csum_url = (
        apply_github_mirror(base_csum_url, mirror_prefix)
        if (base_csum_url and mirror_prefix)
        else str(info.get("checksums_url") or base_csum_url).strip()
    )
    if csum_url:
        try:
            if progress_cb:
                progress_cb(3, "Fetching SHA256SUMS.txt...")
            csum_text = _http_get_bytes(csum_url, timeout=10.0).decode("utf-8", errors="ignore")
            csum_map = parse_sha256sums(csum_text)
            expected_sha = csum_map.get(zip_name)
        except Exception:
            expected_sha = None
        if not expected_sha:
            shutil.rmtree(tmp_dir, ignore_errors=True)
            return {
                "ok": False,
                "channel": "portable",
                "message": "Failed to fetch or verify SHA256SUMS.txt for update archive; aborted for safety.",
            }

    try:
        download_release_asset(asset_url, dst_zip, progress_cb=progress_cb)
        res = apply_portable_zip_update(
            dst_zip,
            root_dir=root,
            expected_sha256=expected_sha,
            progress_cb=progress_cb,
        )
        res["channel"] = "portable"
        res["verified_sha256"] = bool(expected_sha)
        if res.get("deps_changed") and run_pip_if_needed:
            ok_pip, pip_msg = _run_incremental_pip_sync(root, progress_cb=progress_cb)
            res["pip_ok"] = ok_pip
            res["pip_message"] = pip_msg
        if progress_cb:
            progress_cb(100, "Portable ZIP update complete — restart to apply.")
        return res
    finally:
        try:
            shutil.rmtree(tmp_dir, ignore_errors=True)
        except Exception:
            pass


def schedule_app_restart(
    root_dir: Path = ROOT_DIR,
    swap_script: Optional[str | Path] = None,
    wizard_mode: bool = False,
) -> bool:
    """Spawn detached relaunch process (via launcher swap script if `.exe` changed, else direct relaunch)."""
    root = Path(root_dir).resolve()
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    try:
        if sys.platform == "win32" and swap_script and Path(swap_script).is_file():
            subprocess.Popen(
                ["cmd.exe", "/c", str(swap_script)],
                cwd=str(root),
                creationflags=flags,
                close_fds=True,
            )
            return True

        if sys.platform == "win32":
            exe_name = "VoiceTestWizard.exe" if wizard_mode else "VoiceEvalLab.exe"
            exe_p = root / exe_name
            if exe_p.is_file():
                subprocess.Popen([str(exe_p)], cwd=str(root), creationflags=flags, close_fds=True)
                return True

        cmd = [sys.executable, str(root / "gui_app.py")]
        if wizard_mode:
            cmd.append("--wizard")
        subprocess.Popen(cmd, cwd=str(root), creationflags=flags if sys.platform == "win32" else 0, close_fds=True)
        return True
    except Exception:
        return False


__all__ = [
    "GITHUB_RELEASES_WEB",
    "GITHUB_REPO",
    "LAUNCHER_EXES",
    "PROTECTED_FILES",
    "PROTECTED_TOP_LEVEL",
    "USER_PREFS_PATH",
    "apply_github_mirror",
    "apply_portable_zip_update",
    "check_github_release_update",
    "compute_file_sha256",
    "detect_install_mode",
    "download_release_asset",
    "is_newer_version",
    "load_updater_prefs",
    "normalize_mirror_prefix",
    "parse_semver",
    "parse_sha256sums",
    "perform_app_update",
    "save_updater_prefs",
    "schedule_app_restart",
    "select_platform_release_asset",
    "verify_file_sha256",
    "write_launcher_swap_script",
]
