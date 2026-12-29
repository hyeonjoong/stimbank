"""Recipe model: defaults, validation, canonical form and recipe ID.

A recipe is a plain dict describing how to synthesise a sound. Two recipes that
mean the same thing normalise to the same canonical text and so share an ID.
``web/engine.js`` implements the same rules; tests hold the two together.
"""
from __future__ import annotations

import hashlib
import json
import math

SPEC_VERSION = "1"
SAMPLE_RATES = (44100, 48000, 96000)
MAX_DURATION_S = 3600.0
MAX_LAYERS = 16

LAYER_TYPES = ("tone", "noise", "clicks")
CHANNELS = ("both", "left", "right")
COLORS = ("white", "pink", "brown")
RAMPS = ("cosine", "linear")
AM_SHAPES = ("sine", "square")
POLARITIES = ("positive", "alternating")

_COMMON = {"type", "channel", "gain_dbfs", "start_s", "duration_s", "attack_ms",
           "release_ms", "ramp", "repeat", "am"}
_SPECIFIC = {
    "tone": {"freq_hz", "phase_deg"},
    "noise": {"color"},
    "clicks": {"rate_hz", "width_ms", "polarity"},
}


class RecipeError(ValueError):
    """Raised with every problem found, not just the first."""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


def round_half_up(x: float) -> int:
    return math.floor(x + 0.5)


def _is_num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


class _Checker:
    def __init__(self):
        self.problems: list[str] = []

    def num(self, obj, key, path, lo, hi, default=None, required=False):
        if key not in obj or obj[key] is None:
            if required:
                self.problems.append(f"{path}{key}: required")
            return default
        v = obj[key]
        if not _is_num(v):
            self.problems.append(f"{path}{key}: must be a number")
            return default
        if not lo <= v <= hi:
            self.problems.append(f"{path}{key}: {v} is outside {lo} to {hi}")
        elif abs(v * 1e6 - round(v * 1e6)) > 1e-3:
            self.problems.append(f"{path}{key}: use at most 6 decimal places")
        return v

    def choice(self, obj, key, path, options, default=None):
        v = obj.get(key)
        if v is None:
            if default is None:
                self.problems.append(f"{path}{key}: required")
            return default
        if v not in options:
            self.problems.append(f"{path}{key}: must be one of {', '.join(map(str, options))}")
            return default if default is not None else options[0]
        return v

    def extra(self, obj, allowed, path):
        for k in sorted(set(obj) - set(allowed)):
            self.problems.append(f"{path}{k}: unknown field")


def normalize(recipe) -> dict:
    """Validate a recipe and return it with every default written out."""
    c = _Checker()
    if not isinstance(recipe, dict):
        raise RecipeError(["recipe: must be an object"])
    c.extra(recipe, {"sample_rate", "duration_s", "seed", "layers"}, "")
    fs = c.choice(recipe, "sample_rate", "", SAMPLE_RATES, 48000)
    dur = c.num(recipe, "duration_s", "", 0.001, MAX_DURATION_S, 1.0, required=True)
    seed = c.num(recipe, "seed", "", 0, 2**31 - 1, 1)
    if _is_num(seed) and seed != int(seed):
        c.problems.append("seed: must be a whole number")
    layers = recipe.get("layers")
    if not isinstance(layers, list) or not layers:
        c.problems.append("layers: at least one layer is required")
        layers = []
    if len(layers) > MAX_LAYERS:
        c.problems.append(f"layers: at most {MAX_LAYERS}")
    out = {"sample_rate": fs, "duration_s": dur, "seed": seed, "layers": []}
    for i, layer in enumerate(layers[:MAX_LAYERS]):
        out["layers"].append(_layer(c, layer, f"layers[{i}].", fs, dur))
    if c.problems:
        raise RecipeError(c.problems)
    return out


def _layer(c: _Checker, layer, p: str, fs: int, dur: float) -> dict:
    if not isinstance(layer, dict):
        c.problems.append(f"{p[:-1]}: must be an object")
        return {}
    kind = c.choice(layer, "type", p, LAYER_TYPES)
    if kind not in LAYER_TYPES:
        return {}
    c.extra(layer, _COMMON | _SPECIFIC[kind], p)
    out = {
        "type": kind,
        "channel": c.choice(layer, "channel", p, CHANNELS, "both"),
        "gain_dbfs": c.num(layer, "gain_dbfs", p, -96, 0, -20),
        "start_s": c.num(layer, "start_s", p, 0, MAX_DURATION_S, 0),
        "attack_ms": c.num(layer, "attack_ms", p, 0, 600000, 0),
        "release_ms": c.num(layer, "release_ms", p, 0, 600000, 0),
        "ramp": c.choice(layer, "ramp", p, RAMPS, "cosine"),
    }
    start = out["start_s"]
    out["duration_s"] = c.num(layer, "duration_s", p, 0.0001, MAX_DURATION_S,
                              round(dur - start, 6))
    if start + out["duration_s"] > dur + 1e-9 or out["duration_s"] <= 0:
        c.problems.append(f"{p}duration_s: the layer runs past the end of the recipe")
    if kind == "tone":
        out["freq_hz"] = c.num(layer, "freq_hz", p, 1, fs * 0.45, 440, required=True)
        out["phase_deg"] = c.num(layer, "phase_deg", p, 0, 360, 0)
    elif kind == "noise":
        out["color"] = c.choice(layer, "color", p, COLORS)
    else:
        out["rate_hz"] = c.num(layer, "rate_hz", p, 0.1, 1000, 1, required=True)
        out["width_ms"] = c.num(layer, "width_ms", p, 0.01, 100, 1, required=True)
        out["polarity"] = c.choice(layer, "polarity", p, POLARITIES, "positive")
        if out["rate_hz"] * out["width_ms"] >= 1000:
            c.problems.append(f"{p}width_ms: clicks overlap at this rate")
    span_ms = out["duration_s"] * 1000
    rep = layer.get("repeat")
    if rep is not None:
        if not isinstance(rep, dict):
            c.problems.append(f"{p}repeat: must be an object")
        else:
            rp = p + "repeat."
            c.extra(rep, {"period_ms", "event_ms"}, rp)
            period = c.num(rep, "period_ms", rp, 1, 600000, 1000, required=True)
            event = c.num(rep, "event_ms", rp, 0.1, 600000, 100, required=True)
            if event > period:
                c.problems.append(f"{rp}event_ms: longer than period_ms")
            if kind == "clicks":
                c.problems.append(f"{p}repeat: not available for clicks")
            out["repeat"] = {"period_ms": period, "event_ms": event}
            span_ms = event
    if out["attack_ms"] + out["release_ms"] > span_ms + 1e-9:
        c.problems.append(f"{p}attack_ms: attack and release do not fit in the event")
    am = layer.get("am")
    if am is not None:
        if not isinstance(am, dict):
            c.problems.append(f"{p}am: must be an object")
        else:
            ap = p + "am."
            c.extra(am, {"rate_hz", "depth", "shape"}, ap)
            out["am"] = {
                "rate_hz": c.num(am, "rate_hz", ap, 0.01, 1000, 1, required=True),
                "depth": c.num(am, "depth", ap, 0, 1, 1),
                "shape": c.choice(am, "shape", ap, AM_SHAPES, "sine"),
            }
    return out


def format_number(x) -> str:
    """Fixed-point text with trailing zeros removed, identical in Python and JS."""
    s = f"{x:.6f}".rstrip("0").rstrip(".")
    return "0" if s == "-0" else s


def canonical(value) -> str:
    if isinstance(value, dict):
        return "{" + ",".join(f"{json.dumps(k)}:{canonical(value[k])}" for k in sorted(value)) + "}"
    if isinstance(value, list):
        return "[" + ",".join(canonical(v) for v in value) + "]"
    if isinstance(value, str):
        return json.dumps(value)
    return format_number(value)


def recipe_id(recipe) -> str:
    """Content address of a recipe, for example ``sb1-3f9a0c12be47``."""
    text = canonical(normalize(recipe))
    return f"sb{SPEC_VERSION}-" + hashlib.sha256(text.encode()).hexdigest()[:12]
