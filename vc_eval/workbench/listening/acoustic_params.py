"""Single source of truth for review-only thresholds. No effect on report scores."""
import math

VERSION = "acoustic-1"
# label, unit, min, max, step, affected stage
FIELDS = {
    "click": ("咔哒局部倍数", "倍", 2, 16, .5, "clicks"),
    "hf": ("高频杂声门限", "倍", .5, 2, .05, "hiss,buzz"),
    "period": ("沙哑周期性上限", "", .6, .99, .01, "rough"),
    "high": ("相对高音抬升", "半音", 2, 12, .5, "high"),
    "duration": ("持续杂声最短时长", "ms", 60, 400, 20, "rough,hiss,buzz"),
    "contrast": ("双轨差异门限", "倍", .5, 2, .05, "origin"),
}

DEFAULT = dict(click=9.5, hf=1., period=.91, high=4., duration=120, contrast=1.)
PRESETS = {
    "conservative": dict(click=12., hf=1.3, period=.84, high=6., duration=180, contrast=1.3),
    "balanced": DEFAULT,
    "sensitive": dict(click=4., hf=.75, period=.95, high=3., duration=80, contrast=.75),
}
SCHEMA = dict(version=VERSION, fields=FIELDS, presets=PRESETS)


def resolve(request):
    if (not isinstance(request, dict) or set(request) - {"preset", "version", "overrides"}
            or request.get("version", VERSION) != VERSION):
        raise ValueError("检测参数格式或版本无效")
    preset = request.get("preset", "balanced")
    overrides = request.get("overrides", {})
    if (not isinstance(preset, str) or preset not in PRESETS or not isinstance(overrides, dict)
            or set(overrides) - FIELDS.keys()):
        raise ValueError("检测档位或参数名无效")
    values = PRESETS[preset].copy()
    for key, value in overrides.items():
        label, _, lo, hi, step, _ = FIELDS[key]
        if (type(value) not in (int, float) or not lo <= value <= hi or not math.isfinite(value)
                or abs(value/step - round(value/step)) > 1e-8):
            raise ValueError(label + "超出范围或步长不符")
        values[key] = round(round(value / step) * step, 2)
    return dict(version=VERSION, preset=preset, values=values)
