"""Measure a sound without looking at the recipe that made it.

This module must never import the synthesiser. Its job is to say what is in the
samples, so that a claim such as "3 Hz binaural beat" is tested on the audio.
"""
from __future__ import annotations

import numpy as np
from scipy.fft import next_fast_len
from scipy.signal import hilbert, welch

ANALYSIS_S = 30.0
_FLOOR = 1e-3      # -60 dB relative to peak counts as silence
_GAP_S = 0.004     # shorter gaps are waveform zero crossings, not silence


def _db(x) -> float | None:
    return round(float(20 * np.log10(x)), 2) if x > 0 else None


def _events(x, rate):
    peak = np.max(np.abs(x)) if len(x) else 0.0
    if peak == 0:
        return []
    active = np.flatnonzero(np.abs(x) > peak * _FLOOR)
    gaps = np.diff(active)
    cuts = np.flatnonzero(gaps > _GAP_S * rate)
    # A slow, fully modulated tone touches zero for about 2 percent of each
    # cycle. That is one sound with a dip, not a series of sounds.
    if len(cuts) > 1 and np.median(gaps[cuts]) < 0.03 * np.median(np.diff(active[cuts])):
        cuts = cuts[:0]
    starts = np.concatenate(([active[0]], active[cuts + 1]))
    ends = np.concatenate((active[cuts], [active[-1]])) + 1
    return list(zip(starts.tolist(), ends.tolist()))


def _dominant(x, rate):
    if len(x) < 32:
        return None
    n = max(1 << 16, 1 << int(np.ceil(np.log2(len(x) * 2))))
    mag = np.abs(np.fft.rfft((x - x.mean()) * np.hanning(len(x)), n))
    k = int(np.argmax(mag))
    if k == 0 or k == len(mag) - 1 or mag[k] == 0:
        return None
    a, b, c = np.log(mag[k - 1:k + 2] + 1e-300)
    return (k + 0.5 * (a - c) / (a - 2 * b + c)) * rate / n


def _tonality(x, rate, f):
    """Share of power within 2 percent of the strongest frequency."""
    if f is None:
        return 0.0
    p = np.abs(np.fft.rfft((x - x.mean()) * np.hanning(len(x)))) ** 2
    freqs = np.fft.rfftfreq(len(x), 1 / rate)
    width = max(f * 0.02, 3 * rate / len(x))
    return float(p[np.abs(freqs - f) <= width].sum() / p.sum())


def _envelope(x, rate):
    env = np.abs(hilbert(x, next_fast_len(len(x)))[: len(x)])
    trim = int(0.05 * rate)
    env = env[trim:-trim] if len(env) > 4 * trim else env
    step = max(1, rate // 2000)
    env = env[: len(env) // step * step].reshape(-1, step).mean(axis=1)
    er = rate / step
    if len(env) < 64 or env.mean() == 0:
        return None, 0.0
    f = _dominant(env, er)
    if f is None:
        return None, 0.0
    t = np.arange(len(env)) / er
    w = np.hanning(len(env))
    amp = 2 * np.abs(np.sum((env - env.mean()) * w * np.exp(-2j * np.pi * f * t))) / w.sum()
    return f, float(amp / env.mean())


def _slope(x, rate):
    f, p = welch(x, rate, nperseg=min(len(x), 8192))
    keep = (f >= 100) & (f <= 10000) & (p > 0)
    if keep.sum() < 16:
        return None
    lf, lp = np.log2(f[keep]), 10 * np.log10(p[keep])
    edges = np.arange(lf[0], lf[-1], 1 / 3)
    idx = np.digitize(lf, edges)
    pts = [(lf[idx == i].mean(), lp[idx == i].mean()) for i in np.unique(idx)]
    return float(np.polyfit(*zip(*pts), 1)[0])


def _a_weighted_rms(x, rate):
    f2 = np.fft.rfftfreq(len(x), 1 / rate) ** 2
    ra = (12194**2 * f2**2) / ((f2 + 20.6**2) * np.sqrt((f2 + 107.7**2) * (f2 + 737.9**2))
                               * (f2 + 12194**2))
    y = np.fft.irfft(np.fft.rfft(x) * ra * 10 ** (2.0 / 20), len(x))
    return float(np.sqrt(np.mean(y**2)))


def _channel(x, rate):
    ev = _events(x, rate)
    out = {"peak_dbfs": _db(np.max(np.abs(x))) if len(x) else None,
           "rms_dbfs": _db(np.sqrt(np.mean(x**2))),
           "a_weighted_dbfs": _db(_a_weighted_rms(x, rate)),
           "event_count": len(ev)}
    if not ev:
        return out
    a, b = max(ev[:8], key=lambda e: e[1] - e[0])
    seg = x[a:b]
    out["event_ms"] = round(float(np.median([(q - p) for p, q in ev])) * 1000 / rate, 3)
    if len(ev) > 1:
        gap = float(np.median(np.diff([p for p, _ in ev])))
        out["event_rate_hz"] = round(rate / gap, 4)
    strongest = _dominant(seg, rate)
    if _tonality(seg, rate, strongest) > 0.45:
        out["freq_hz"] = round(strongest, 3)
    elif len(seg) >= 1024:
        s = _slope(seg if len(ev) == 1 else np.concatenate([x[p:q] for p, q in ev]), rate)
        if s is not None:
            out["slope_db_oct"] = round(s, 2)
    if len(seg) >= rate / 2:
        f, depth = _envelope(seg, rate)
        # Noise has a rough envelope of its own, so ask for a clearer peak there.
        if f and depth > (0.3 if "slope_db_oct" in out else 0.1):
            out["envelope_hz"], out["envelope_depth"] = round(f, 3), round(depth, 3)
    return out


def measure(samples, rate, max_seconds=ANALYSIS_S) -> dict:
    """Describe a stereo signal. Level figures are digital, not sound pressure."""
    x = np.asarray(samples, dtype=np.float64)
    if x.ndim == 1:
        x = np.column_stack([x, x])
    total = len(x) / rate
    clipped = int(np.sum(np.abs(x) >= 0.99995))
    x = x[: int(max_seconds * rate)]
    same = np.array_equal(x[:, 0], x[:, 1])
    left = _channel(x[:, 0], rate)
    right = dict(left) if same else _channel(x[:, 1], rate)
    out = {"duration_s": round(total, 4), "sample_rate": int(rate),
           "analysed_s": round(len(x) / rate, 4), "clipped_samples": clipped,
           "left": left, "right": right,
           "channels": "identical" if same else "different"}
    fl, fr = left.get("freq_hz"), right.get("freq_hz")
    if fl and fr and out["channels"] == "different" and 0.05 < abs(fl - fr) <= 60:
        out["binaural_beat_hz"] = round(abs(fl - fr), 3)
    return out


def lookup(result: dict, metric: str):
    """Read ``left.freq_hz`` style paths from a measurement."""
    value = result
    for part in metric.split("."):
        value = value.get(part) if isinstance(value, dict) else None
    return value


def check_claims(result: dict, claims: list) -> list[dict]:
    rows = []
    for c in claims:
        got = lookup(result, c["metric"])
        ok = isinstance(got, (int, float)) and abs(got - c["value"]) <= c["tolerance"]
        rows.append({**c, "measured": got, "pass": bool(ok)})
    return rows
