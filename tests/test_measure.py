"""The measuring code is tested on signals made here, not by the synthesiser."""
import ast
from pathlib import Path

import numpy as np
import pytest

import stimbank.analysis as m

FS = 48000
T = np.arange(FS * 4) / FS


def test_measure_never_imports_the_synthesiser():
    tree = ast.parse(Path(m.__file__).read_text(encoding="utf-8"))
    names = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert names <= {"__future__", "scipy.fft", "scipy.signal"}


def test_binaural_beat():
    r = m.measure(np.column_stack([np.sin(2 * np.pi * 250 * T), np.sin(2 * np.pi * 253 * T)]) * 0.1, FS)
    assert r["binaural_beat_hz"] == pytest.approx(3, abs=0.01)
    assert r["left"]["peak_dbfs"] == pytest.approx(-20, abs=0.01)
    assert r["left"]["a_weighted_dbfs"] == pytest.approx(-23.01 - 8.67, abs=0.1)


def test_swapped_labels_would_be_caught():
    r = m.measure(np.sin(2 * np.pi * 250 * T), FS)
    assert "binaural_beat_hz" not in r
    assert not m.check_claims(r, [{"metric": "binaural_beat_hz", "value": 3, "tolerance": 0.1}])[0]["pass"]


@pytest.mark.parametrize("rate", [0.5, 2, 4, 7, 40, 80])
def test_amplitude_modulation(rate):
    t = np.arange(FS * 12) / FS
    r = m.measure((1 + np.sin(2 * np.pi * rate * t)) * np.sin(2 * np.pi * 1000 * t) * 0.2, FS)
    assert r["left"]["event_count"] == 1
    assert r["left"]["envelope_hz"] == pytest.approx(rate, abs=0.05)
    assert r["left"]["envelope_depth"] == pytest.approx(1, abs=0.05)


def test_plain_tone_and_noise_have_no_modulation():
    rng = np.random.default_rng(0)
    assert "envelope_hz" not in m.measure(np.sin(2 * np.pi * 440 * T), FS)["left"]
    r = m.measure(rng.normal(0, 0.1, len(T)), FS)["left"]
    assert "envelope_hz" not in r and "freq_hz" not in r
    assert r["slope_db_oct"] == pytest.approx(0, abs=0.2)


def test_clicks():
    x = np.zeros(FS)
    for k in range(40):
        x[k * 1200:k * 1200 + 48] = 0.5
    r = m.measure(x, FS)["left"]
    assert (r["event_count"], r["event_ms"], r["event_rate_hz"]) == (40, 1.0, 40.0)


def test_silence_and_very_short_input():
    assert m.measure(np.zeros(FS), FS)["left"]["event_count"] == 0
    assert m.measure(np.ones(8) * 0.1, FS)["left"]["event_count"] == 1


def test_clipping_is_counted():
    assert m.measure(np.clip(np.sin(2 * np.pi * 100 * T) * 2, -1, 1), FS)["clipped_samples"] > 1000
