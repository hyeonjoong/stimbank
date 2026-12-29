"""Which stimulus details a paper needs to state, and how to write them up."""
from __future__ import annotations

ITEMS = {
    "duration": "Duration",
    "frequency": "Tone frequency",
    "ear_assignment": "Which ear gets what",
    "noise_spectrum": "Noise spectrum",
    "pulse_width": "Click width",
    "repetition_rate": "Repetition rate",
    "modulation": "Modulation rate and depth",
    "ramps": "Onset and offset ramps",
    "level": "Presentation level",
    "level_weighting": "Level weighting or reference",
    "transducer": "Headphones or speaker",
    "schedule": "Trial or exposure schedule",
    "sample_rate": "Sample rate",
}
STATUSES = ("reported", "partial", "not_found")


def applicable(recipe: dict) -> list[str]:
    """Items that apply to a normalised recipe, in display order."""
    need = {"duration", "ramps", "level", "level_weighting", "transducer", "schedule",
            "sample_rate"}
    for s in recipe["layers"]:
        need.add({"tone": "frequency", "noise": "noise_spectrum", "clicks": "pulse_width"}[s["type"]])
        if s["type"] == "clicks" or "repeat" in s:
            need.add("repetition_rate")
        if "am" in s:
            need.add("modulation")
        if s["channel"] != "both":
            need.add("ear_assignment")
    return [k for k in ITEMS if k in need]


def summary(entry: dict) -> dict:
    items = entry.get("reporting") or {}
    counts = {s: sum(1 for v in items.values() if v["status"] == s) for s in STATUSES}
    return {**counts, "applicable": len(items)}


def _n(x) -> str:
    return f"{x:g}"


def _layer_text(s: dict) -> str:
    ear = {"both": "to both ears", "left": "to the left ear", "right": "to the right ear"}[s["channel"]]
    if s["type"] == "tone":
        text = f"a {_n(s['freq_hz'])} Hz sine tone"
    elif s["type"] == "noise":
        text = f"{s['color']} noise"
    else:
        text = f"{_n(s['width_ms'])} ms rectangular clicks at {_n(s['rate_hz'])} Hz"
        if s["polarity"] == "alternating":
            text += " with alternating polarity"
    if "repeat" in s:
        text += (f" in {_n(s['repeat']['event_ms'])} ms bursts every "
                 f"{_n(s['repeat']['period_ms'])} ms")
    if "am" in s:
        text += (f", amplitude modulated at {_n(s['am']['rate_hz'])} Hz "
                 f"({s['am']['shape']}, depth {_n(s['am']['depth'] * 100)}%)")
    if s["attack_ms"] or s["release_ms"]:
        text += f", {_n(s['attack_ms'])} ms onset and {_n(s['release_ms'])} ms offset {s['ramp']} ramps"
    return f"{text}, {ear}"


def methods_text(entry: dict, rid: str) -> str:
    """A methods paragraph with visible gaps where the entry has no value."""
    from .recipe import normalize

    r = normalize(entry["recipe"])
    p = entry.get("presentation") or {}
    level = p.get("level")
    parts = [
        "Stimuli were synthesised digitally "
        f"({r['sample_rate'] / 1000:g} kHz, 16 bit, stereo; stimbank recipe {entry['id']}, {rid}).",
        "The sound consisted of " + "; ".join(_layer_text(s) for s in r["layers"]) + ".",
        f"Each rendered file lasted {_n(r['duration_s'])} s.",
        (f"Presentation level was {_n(level['value'])} {level['unit']}."
         if level else "Presentation level was [STATE LEVEL, WEIGHTING AND WHERE MEASURED]."),
        f"Sounds were delivered through {p.get('transducer') or '[STATE HEADPHONE OR SPEAKER MODEL]'}.",
        f"Schedule: {p.get('schedule') or '[STATE TRIALS, INTERVALS OR TOTAL EXPOSURE]'}.",
    ]
    return " ".join(parts)
