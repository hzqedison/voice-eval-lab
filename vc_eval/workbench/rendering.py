"""Local inputs and one isolated Voxcore audition per (source, voice)."""
import hashlib
import io
from pathlib import Path
import shutil
import subprocess
import tempfile

import numpy as np
import soundfile as sf
import yaml

from .store import digest

FORMATS = {".m4a": "mov", ".wav": "wav", ".mp3": "mp3", ".flac": "flac",
           ".aac": "aac", ".ogg": "ogg", ".opus": "ogg", ".wma": "asf"}
MAX_BYTES = 64 * 1024**2
MAX_SECONDS = 120
ALIASES = {"shaonvyin-2": "少女音", "aojiaoyin-1": "傲娇音", "3-chengshunanshi": "成熟男士",
           "yuanshen-zhongli": "钟离", "wenrounansheng-4": "温柔男声", "zhiganqingnian-9": "质感青年",
           "rouheyujie-5": "柔和御姐", "fozu": "佛祖"}


def file_hash(path):
    with path.open("rb") as stream:
        sha = hashlib.sha256()
        for block in iter(lambda: stream.read(1024**2), b""):
            sha.update(block)
        return sha.hexdigest()


def inside(root, value):
    path = Path(value)
    if ".." in path.parts or ":" in str(path)[len(path.drive):]:
        raise ValueError("目录无效")
    if path.drive and (path.drive.lower() != root.drive.lower() or not path.is_absolute()):
        raise ValueError("仅允许本机授权目录")
    real = (root / path).resolve()
    if not real.is_relative_to(root):
        raise ValueError("路径超出授权根目录")
    return real


def audio_check(data, output=False):
    try:
        with sf.SoundFile(io.BytesIO(data)) as audio:
            rate = audio.samplerate
            if output:
                if (audio.format != "MP3" or audio.subtype != "MPEG_LAYER_III"
                        or rate not in (44100, 48000) or audio.channels not in (1, 2)):
                    raise ValueError("成品必须是引擎生成的 MP3")
            elif audio.format != "WAV" or rate != 48000 or audio.channels != 1:
                raise ValueError("干声转码格式不符")
            x = audio.read(MAX_SECONDS * rate + 1, dtype="float32", always_2d=True).mean(axis=1)
    except sf.SoundFileError as exc:
        raise ValueError("音频解码失败") from exc
    if not len(x) or not np.isfinite(x).all() or np.ptp(x) < 1 / 32768:
        raise ValueError("无有效音频信号")
    if len(x) > MAX_SECONDS * rate:
        raise ValueError("单条音频超过 120 秒，请分段后重试")
    return len(x) / rate


def check_output(data, seconds, dry_sha, source_sha):
    if digest(data) in (dry_sha, source_sha):
        raise ValueError("产物与干声相同，已拒绝")
    length = audio_check(data, output=True)
    if abs(seconds - length) > min(seconds * 0.30, max(0.4, seconds * 0.02)):
        raise ValueError("成品时长与干声不匹配")
    return length


class Renderer:
    def __init__(self, voxcore, sources):
        self.base = Path(voxcore).resolve()
        self.root = Path(sources).resolve()
        self.exe = self.base / "build64_dual/engine/Release/enginecli.exe"
        self.ffmpeg = shutil.which("ffmpeg")

    def scan(self, folder):
        path = inside(self.root, folder)
        if not path.is_dir():
            raise ValueError("请选择存在的干声目录")
        files, folders, ignored = [], [], []
        oversized = False
        for index, item in enumerate(path.iterdir()):
            if index == 1000:
                oversized = True
                files.clear()
                ignored.clear()
            if item.is_symlink() or (oversized and not item.is_dir()):
                continue
            if not item.resolve().is_relative_to(self.root):
                continue
            if item.is_dir():
                folders.append(item.name)
            elif (item.suffix.lower() in FORMATS and item.is_file()
                  and 0 < item.stat().st_size <= MAX_BYTES):
                files.append(item.name)
            else:
                ignored.append(item.name)
        return dict(folder=path.relative_to(self.root).as_posix(), files=sorted(files),
                    folders=sorted(folders), ignored=sorted(ignored), oversized=oversized)

    def source(self, name, expected=None):
        path = inside(self.root, name)
        if path.suffix.lower() not in FORMATS or not path.is_file() or not 0 < path.stat().st_size <= MAX_BYTES:
            raise ValueError("干声无效或超过 64 MiB")
        data = path.read_bytes()
        if expected and digest(data) != expected:
            raise ValueError("干声已变更，请新建实验")
        return data

    def preset(self, path, scene):
        obj = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
        m = obj["mvc2"]
        if (m.get("enabled") is not True or m.get("vocoder_type") != "vocos"
                or "master_hex" in m or m.get("model_encrypted") is not True):
            raise ValueError("须使用标准 Vocos 加密预设且不含密钥")
        if (m.get("dit") not in {"models/common_models/mvc2/dit_base_vanilla.enc",
                                 "models/common_models/mvc2/dit_base.enc"} or m.get("dit_f0")):
            raise ValueError("专属 DiT 不能替换为公共 F0 基座")
        if any(k in obj for k in ("meanvc", "neural")):
            raise ValueError("预设必须只启用 MVC2")
        assets = inside(self.base, m["assets_dir"])
        expected_assets = path.parent / "assets"
        if assets != expected_assets.resolve() or expected_assets.is_symlink() or assets.is_symlink():
            raise ValueError("预设与音色资产不匹配")
        m.update(mode="sing" if scene == "singing" else "speech",
                 dit="models/common_models/mvc2/dit_base.enc", dit_vanilla=False)
        m.pop("expressive_mode", None)
        for field in ("encoder", "vocoder", "pitch", "dit"):
            if not inside(self.base, m[field]).is_file():
                raise ValueError("缺少模型 " + field)
        if not all((assets / key).is_file() for key in ("spk_emb.enc", "register.enc")):
            raise ValueError("缺少音色资产")
        return yaml.safe_dump(obj, allow_unicode=True, sort_keys=False).encode()

    def voices(self):
        result, skipped = {}, {}
        for path in sorted((self.base / "models/voices").glob("*/mvc2_*_rt.yaml")):
            key = path.relative_to(self.base).as_posix()
            code = path.stem[5:-3]
            try:
                self.preset(inside(self.base, path), "singing")
                result[key] = f"{ALIASES[code]} · {code}" if code in ALIASES else code
            except (ValueError, OSError, KeyError, TypeError, AttributeError, yaml.YAMLError) as exc:
                skipped[key] = str(exc) if type(exc) is ValueError else "预设格式无效"
        return result, skipped

    def resources(self, preset, memo=None):
        """Snapshot shared files just once per submission, verify again per job."""
        memo = {} if memo is None else memo
        obj = yaml.safe_load(preset)
        m = obj["mvc2"]
        files = [self.exe.with_name("libmeanvc.dll")]
        files.extend(Path(m[k]) for k in ("encoder", "dit", "vocoder", "pitch"))
        files.extend(Path(m["assets_dir"]) / k for k in ("register.enc", "spk_emb.enc", "tgt_formant_321.enc"))
        files.extend(Path(m["coeff_dir"]) / k for k in ("eq_a.npy", "eq_b.npy", "resample_taps.npy"))
        if obj.get("denoise", {}).get("enabled"):
            files.append(Path(obj["denoise"]["model_path"]))
        hashes = {}
        for f in files:
            path = inside(self.base, f)
            if path not in memo:
                if not path.is_file() and path.name != "tgt_formant_321.enc":
                    raise ValueError("缺少依赖文件 " + path.name)
                memo[path] = file_hash(path) if path.is_file() else None
            hashes[path.relative_to(self.base).as_posix()] = memo[path]
        return hashes

    def engine(self):
        if not self.ffmpeg or not self.exe.is_file():
            raise ValueError("需要 FFmpeg 与 build64_dual 的 enginecli.exe")
        return file_hash(self.exe)

    def render(self, config, job, work):
        raw = self.source(job["source"], job["source_sha"])
        preset = self.preset(inside(self.base, job["voice"]), config["scene"])
        if digest(preset) != job["preset_sha"] or self.engine() != config["engine"]:
            raise ValueError("预设或引擎已变更，请新建实验")
        if self.resources(preset) != job["resources"]:
            raise ValueError("模型或音色资产已变更，请新建实验")
        with tempfile.TemporaryDirectory(dir=work) as tmp:
            tmp = Path(tmp)
            suffix = Path(job["source"]).suffix.lower()
            source = tmp / ("in" + suffix)
            source.write_bytes(raw)
            dry = tmp / "dry.wav"
            # Fixed demuxer and local protocol, never probe arbitrary playlists.
            ff = subprocess.run([self.ffmpeg, "-nostdin", "-v", "error", "-protocol_whitelist", "file",
                                 "-f", FORMATS[suffix], "-i", str(source), "-map", "0:a:0", "-vn",
                                 "-t", str(MAX_SECONDS + 1), "-ar", "48000", "-ac", "1", "-c:a",
                                 "pcm_s16le", str(dry)], capture_output=True, timeout=60)
            if ff.returncode:
                raise ValueError("FFmpeg 无法解码干声")
            data = dry.read_bytes()
            seconds = audio_check(data)
            yaml_path = tmp / "preset.yaml"
            yaml_path.write_bytes(preset)
            proc = subprocess.run([str(self.exe), "--preset", str(yaml_path), "--audition-file",
                                   str(dry), "--temp-dir", str(tmp)], cwd=self.base,
                                  capture_output=True, timeout=1200)
            prefix, req = (("3_HighQuality_F0_Mode3_", "3001") if config["calibrate"]
                           else ("2_RealtimeDefault_F0_Mode2_", "3002"))
            out = tmp / (prefix + "dry.mp3")
            marker = ("离线A/B渲染完成] req=" + req + " ").encode()
            if proc.returncode or marker not in proc.stdout or not out.is_file():
                raise ValueError("Voxcore 未成功生成指定成品，请检查模型、预设与引擎版本")
            if self.resources(preset) != job["resources"]:
                raise ValueError("渲染期间模型或音色资产已变更，请新建实验")
            result = out.read_bytes()
            length = check_output(result, seconds, digest(data), job["source_sha"])
            return data, result, seconds, length
