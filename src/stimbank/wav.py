"""WAV reading and writing. Files written here carry their recipe ID."""
from __future__ import annotations

import struct
from pathlib import Path

import numpy as np
from scipy.io import wavfile

from .recipe import normalize, recipe_id, round_half_up
from .synth import blocks, to_pcm16


def comment_chunk(text: str) -> bytes:
    body = text.encode("ascii") + b"\0"
    body += b"\0" * (len(body) % 2)
    info = b"INFO" + b"ICMT" + struct.pack("<I", len(body)) + body
    return b"LIST" + struct.pack("<I", len(info)) + info


def header(n_samples: int, rate: int, extra: int) -> bytes:
    data = n_samples * 4
    return (b"RIFF" + struct.pack("<I", 36 + data + extra) + b"WAVEfmt "
            + struct.pack("<IHHIIHH", 16, 1, 2, rate, rate * 4, 4, 16)
            + b"data" + struct.pack("<I", data))


def write_wav(path, recipe, max_seconds=None) -> Path:
    """Render a recipe to a 16-bit stereo WAV, one block at a time."""
    r = normalize(recipe)
    seconds = r["duration_s"] if max_seconds is None else min(max_seconds, r["duration_s"])
    n = round_half_up(seconds * r["sample_rate"])
    tail = comment_chunk("stimbank:" + recipe_id(r))
    path = Path(path)
    with path.open("wb") as f:
        f.write(header(n, r["sample_rate"], len(tail)))
        for b in blocks(r, seconds):
            f.write(to_pcm16(b).tobytes())
        f.write(tail)
    return path


def read_wav(path):
    """Return ``(samples, rate)`` with samples as float64 of shape (n, 2)."""
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", wavfile.WavFileWarning)
        rate, x = wavfile.read(path)
    if x.dtype == np.uint8:
        x = (x.astype(np.float64) - 128) / 128
    elif np.issubdtype(x.dtype, np.integer):
        # scipy left-justifies 24-bit data in int32, so full scale still holds.
        x = x.astype(np.float64) / (np.iinfo(x.dtype).max)
    else:
        x = x.astype(np.float64)
    if x.ndim == 1:
        x = np.column_stack([x, x])
    return x[:, :2], int(rate)
