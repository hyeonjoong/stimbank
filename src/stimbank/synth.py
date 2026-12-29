"""Reference synthesiser.

Every operation here has a twin in ``web/engine.js`` with the same order of
arithmetic, so that both produce the same 16-bit samples.
"""
from __future__ import annotations

import hashlib
import math

import numpy as np
from scipy.signal import lfilter

from .recipe import normalize, round_half_up

FINGERPRINT_S = 10
_BLOCK = 1 << 18
_INC = 0x6D2B79F5

# Paul Kellet's pink filter: six first-order sections, a direct path and a
# one-sample delay. Brown is a leaky integrator.
PINK_POLES = (0.99886, 0.99332, 0.96900, 0.86650, 0.55000, -0.7616)
PINK_GAINS = (0.0555179, 0.0750759, 0.1538520, 0.3104856, 0.5329522, -0.0168980)
PINK_DIRECT = 0.5362
PINK_DELAY = 0.115926
BROWN_POLE = 0.998

# RMS of each colour for unit-range uniform white input. Checked in tests.
NOISE_RMS = {"white": 0.5773502691896258, "pink": 1.7623776005843026, "brown": 9.13327707251985}


def _mix(a: int) -> int:
    a &= 0xFFFFFFFF
    t = ((a ^ (a >> 15)) * (a | 1)) & 0xFFFFFFFF
    t ^= (t + ((t ^ (t >> 7)) * (t | 61))) & 0xFFFFFFFF
    return (t ^ (t >> 14)) & 0xFFFFFFFF


def stream_seed(seed: int, layer_index: int) -> int:
    return _mix(int(seed) ^ (((layer_index + 1) * 0x9E3779B9) & 0xFFFFFFFF))


def white(seed32: int, n: np.ndarray) -> np.ndarray:
    """Counter-based uniform noise in [-1, 1): sample n depends only on n."""
    a = (n + 1).astype(np.uint64).astype(np.uint32) * np.uint32(_INC) + np.uint32(seed32)
    t = (a ^ (a >> np.uint32(15))) * (a | np.uint32(1))
    t = t ^ (t + (t ^ (t >> np.uint32(7))) * (t | np.uint32(61)))
    t = t ^ (t >> np.uint32(14))
    return t.astype(np.float64) / 4294967296.0 * 2.0 - 1.0


class _Noise:
    def __init__(self, color, seed32):
        self.color, self.seed = color, seed32
        self.z = [np.zeros(1) for _ in PINK_POLES] if color == "pink" else np.zeros(1)
        self.prev = 0.0

    def next(self, n):
        w = white(self.seed, n)
        if self.color == "white":
            return w
        if self.color == "brown":
            y, self.z = lfilter([1.0], [1.0, -BROWN_POLE], w, zi=self.z)
            return y
        total = np.zeros(len(w))
        for i, (p, g) in enumerate(zip(PINK_POLES, PINK_GAINS)):
            y, self.z[i] = lfilter([g], [1.0, -p], w, zi=self.z[i])
            total += y
        delayed = np.concatenate(([self.prev], w[:-1]))
        self.prev = w[-1]
        return total + delayed * PINK_DELAY + w * PINK_DIRECT


def _cycles(freq, n, fs, phase_deg=0.0):
    c = freq * n / fs + phase_deg / 360.0
    return c - np.floor(c)


def _event_index(n, period_samples):
    """Event number and position for events starting at round(k * period)."""
    k = np.floor(n / period_samples)
    for step in (1.0, 0.0):
        start = np.floor((k + step) * period_samples + 0.5)
        if step:
            k = np.where(n >= start, k + 1.0, k)
        else:
            k = np.where(n < start, k - 1.0, k)
    return k, n - np.floor(k * period_samples + 0.5)


def _ramp(pos, length, attack, release, shape):
    env = np.ones(len(pos))
    for size, x in ((attack, pos), (release, length - 1 - pos)):
        if size > 0:
            r = np.clip((x + 0.5) / size, 0.0, 1.0)
            env = env * (0.5 - 0.5 * np.cos(math.pi * r) if shape == "cosine" else r)
    return env


class _Layer:
    def __init__(self, spec, index, recipe):
        fs = recipe["sample_rate"]
        self.s, self.fs = spec, fs
        self.start = round_half_up(spec["start_s"] * fs)
        self.stop = min(round_half_up((spec["start_s"] + spec["duration_s"]) * fs),
                        round_half_up(recipe["duration_s"] * fs))
        self.amp = 10.0 ** (spec["gain_dbfs"] / 20.0)
        self.attack = round_half_up(spec["attack_ms"] * fs / 1000)
        self.release = round_half_up(spec["release_ms"] * fs / 1000)
        if spec["type"] == "noise":
            self.amp /= NOISE_RMS[spec["color"]]
            self.noise = _Noise(spec["color"], stream_seed(recipe["seed"], index))

    def add(self, out, t0):
        lo, hi = max(self.start, t0), min(self.stop, t0 + len(out))
        if hi <= lo:
            return
        s, fs = self.s, self.fs
        n = np.arange(lo - self.start, hi - self.start, dtype=np.int64)
        nf = n.astype(np.float64)
        pos, length, gate = nf, self.stop - self.start, None
        if "repeat" in s:
            _, pos = _event_index(nf, s["repeat"]["period_ms"] * fs / 1000)
            length = max(1, round_half_up(s["repeat"]["event_ms"] * fs / 1000))
            gate = pos < length
        if s["type"] == "tone":
            x = np.sin(2.0 * math.pi * _cycles(s["freq_hz"], pos, fs, s["phase_deg"]))
        elif s["type"] == "noise":
            x = self.noise.next(n)
        else:
            k, at = _event_index(nf, fs / s["rate_hz"])
            x = (at < max(1, round_half_up(s["width_ms"] * fs / 1000))).astype(np.float64)
            if s["polarity"] == "alternating":
                x = x * (1.0 - 2.0 * (k % 2))
        x = x * self.amp
        if self.attack or self.release:
            x = x * _ramp(pos, length, self.attack, self.release, s["ramp"])
        if gate is not None:
            x = np.where(gate, x, 0.0)
        if "am" in s:
            c, d = _cycles(s["am"]["rate_hz"], nf, fs), s["am"]["depth"]
            if s["am"]["shape"] == "sine":
                x = x * ((1.0 + d * np.sin(2.0 * math.pi * c)) / (1.0 + d))
            else:
                x = np.where(c < 0.5, x, x * (1.0 - d))
        a, b = lo - t0, hi - t0
        if s["channel"] != "right":
            out[a:b, 0] += x
        if s["channel"] != "left":
            out[a:b, 1] += x


def blocks(recipe, max_seconds=None, block=_BLOCK):
    """Yield float64 stereo blocks of shape (n, 2)."""
    r = normalize(recipe)
    total = round_half_up(r["duration_s"] * r["sample_rate"])
    if max_seconds is not None:
        total = min(total, round_half_up(max_seconds * r["sample_rate"]))
    layers = [_Layer(s, i, r) for i, s in enumerate(r["layers"])]
    for t0 in range(0, total, block):
        out = np.zeros((min(block, total - t0), 2))
        for layer in layers:
            layer.add(out, t0)
        yield out


def render(recipe, max_seconds=None) -> np.ndarray:
    """Render to a float64 array of shape (samples, 2)."""
    return np.concatenate(list(blocks(recipe, max_seconds)))


def to_pcm16(x: np.ndarray) -> np.ndarray:
    # The 1e-6 nudge moves the rounding threshold off values such as 0.5 that
    # recipes hit exactly, where a last-digit difference would flip a sample.
    return np.clip(np.floor(x * 32767.0 + 0.5 + 1e-6), -32768, 32767).astype("<i2")


def fingerprint(recipe) -> str:
    """SHA-256 of the 16-bit stereo samples of the first ten seconds."""
    h = hashlib.sha256()
    for b in blocks(recipe, FINGERPRINT_S):
        h.update(to_pcm16(b).tobytes())
    return h.hexdigest()
