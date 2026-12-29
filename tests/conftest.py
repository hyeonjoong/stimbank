import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

# One of everything the format can express, plus values that sit on edges.
RECIPES = {
    "dichotic": {"duration_s": 1.3, "layers": [
        {"type": "tone", "freq_hz": 250, "channel": "left", "attack_ms": 50, "release_ms": 50},
        {"type": "tone", "freq_hz": 253.25, "channel": "right", "phase_deg": 33}]},
    "half_scale": {"duration_s": 0.5, "layers": [{"type": "tone", "freq_hz": 1000, "gain_dbfs": -6.0206}]},
    "full_scale": {"duration_s": 0.2, "layers": [{"type": "tone", "freq_hz": 12000, "gain_dbfs": 0}]},
    "white": {"duration_s": 1, "seed": 7, "layers": [{"type": "noise", "color": "white"}]},
    "pink_44k": {"duration_s": 7, "sample_rate": 44100, "seed": 2147483647, "layers": [
        {"type": "noise", "color": "pink", "attack_ms": 5, "release_ms": 5, "ramp": "linear",
         "repeat": {"period_ms": 333.3, "event_ms": 50}}]},
    "brown_96k": {"duration_s": 1, "sample_rate": 96000, "seed": 0, "layers": [
        {"type": "noise", "color": "brown", "gain_dbfs": -30, "start_s": 0.25, "duration_s": 0.5}]},
    "clicks": {"duration_s": 2, "layers": [
        {"type": "clicks", "rate_hz": 33.3, "width_ms": 1, "polarity": "alternating"}]},
    "modulated": {"duration_s": 2, "layers": [
        {"type": "tone", "freq_hz": 1000, "am": {"rate_hz": 40}},
        {"type": "tone", "freq_hz": 500, "am": {"rate_hz": 7, "depth": 0.4, "shape": "square"}}]},
    "tone_bursts": {"duration_s": 3.1, "layers": [
        {"type": "tone", "freq_hz": 440, "attack_ms": 100, "release_ms": 200,
         "repeat": {"period_ms": 857.142857, "event_ms": 600}}]},
}

INVALID = [
    {}, {"duration_s": 1}, {"duration_s": 1, "layers": []},
    {"duration_s": 0, "layers": [{"type": "tone", "freq_hz": 1}]},
    {"duration_s": 1, "layers": [{"type": "tone"}]},
    {"duration_s": 1, "layers": [{"type": "tone", "freq_hz": "440"}]},
    {"duration_s": 1, "layers": [{"type": "tone", "freq_hz": True}]},
    {"duration_s": 1, "layers": [{"type": "tone", "freq_hz": 30000}]},
    {"duration_s": 1, "layers": [{"type": "tone", "freq_hz": 1.23456789}]},
    {"duration_s": 1, "layers": [{"type": "tone", "freq_hz": 440, "gain_dbfs": 3}]},
    {"duration_s": 1, "layers": [{"type": "tone", "freq_hz": 440, "color": "pink"}]},
    {"duration_s": 1, "layers": [{"type": "tone", "freq_hz": 440, "start_s": 1}]},
    {"duration_s": 1, "layers": [{"type": "tone", "freq_hz": 440, "start_s": 0.5, "duration_s": 0.6}]},
    {"duration_s": 0.01, "layers": [{"type": "tone", "freq_hz": 440, "attack_ms": 8, "release_ms": 8}]},
    {"duration_s": 1, "layers": [{"type": "noise", "color": "blue"}]},
    {"duration_s": 1, "layers": [{"type": "speech"}]}, {"duration_s": 1, "layers": ["tone"]},
    {"duration_s": 1, "layers": [{"type": "clicks", "rate_hz": 1000, "width_ms": 2}]},
    {"duration_s": 1, "layers": [{"type": "clicks", "rate_hz": 10, "width_ms": 1,
                                  "repeat": {"period_ms": 10, "event_ms": 5}}]},
    {"duration_s": 1, "layers": [{"type": "noise", "color": "pink", "repeat": {"period_ms": 10, "event_ms": 50}}]},
    {"duration_s": 1, "layers": [{"type": "tone", "freq_hz": 440, "am": {"depth": 1}}]},
    {"duration_s": 1, "seed": 1.5, "layers": [{"type": "noise", "color": "pink"}]},
    {"duration_s": 1, "sample_rate": 22050, "layers": [{"type": "noise", "color": "pink"}]},
    {"duration_s": 1, "tempo": 60, "layers": [{"type": "noise", "color": "pink"}]},
    {"duration_s": 1, "layers": [{"type": "noise", "color": "pink"}] * 17},
]


@pytest.fixture(scope="session")
def node():
    exe = shutil.which("node")
    if not exe:
        pytest.skip("node is not installed")

    def run(script, data):
        p = subprocess.run([exe, "--input-type=module", "-e", script], input=json.dumps(data),
                           capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=120)
        assert p.returncode == 0, p.stderr
        return json.loads(p.stdout)

    return run
