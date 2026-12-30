"""The registry's tones, compared with a synthesiser that shares no code here.

synth.py and engine.js are twins, so a mistake made in both would pass the
parity tests. music (https://github.com/ttm/music) computes a tone by
integrating its frequency sample by sample.
"""
import numpy as np
import pytest

from stimbank import load_all, normalize, render
from stimbank.recipe import round_half_up

synths = pytest.importorskip("music.core.synths.frequency_path")

SECONDS = 10
ENTRIES = {key: normalize(e["recipe"]) for key, e in load_all().items()}
TONES = [key for key, r in ENTRIES.items()
         if all(s["type"] == "tone" and "am" not in s and "repeat" not in s and s["phase_deg"] == 0
                for s in r["layers"])]


def independent(recipe):
    """The sound without its ramps, and which samples no ramp touches."""
    fs = recipe["sample_rate"]
    total = round_half_up(min(recipe["duration_s"], SECONDS) * fs)
    out, steady = np.zeros((total, 2)), np.ones(total, dtype=bool)
    for s in recipe["layers"]:
        start = round_half_up(s["start_s"] * fs)
        stop = round_half_up((s["start_s"] + s["duration_s"]) * fs)
        steady[start:start + round_half_up(s["attack_ms"] * fs / 1000)] = False
        steady[max(0, stop - round_half_up(s["release_ms"] * fs / 1000)):stop] = False
        path = np.full(min(stop, total) - start, float(s["freq_hz"]))
        x = synths.bandlimited_frequency_path(path, sample_rate=fs, waveform="sine")
        for c, name in enumerate(("left", "right")):
            if s["channel"] in ("both", name):
                out[start:start + len(x), c] += 10 ** (s["gain_dbfs"] / 20) * x
    return out, steady


def test_there_are_tones_to_compare():
    assert TONES


@pytest.mark.parametrize("key", TONES)
def test_tones_match_an_independent_synthesiser(key):
    expected, steady = independent(ENTRIES[key])
    assert steady.mean() > 0.5
    assert np.allclose(render(ENTRIES[key], SECONDS)[steady], expected[steady], rtol=0, atol=1e-7)
