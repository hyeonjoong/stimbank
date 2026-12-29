import numpy as np
import pytest
from conftest import INVALID, RECIPES

from stimbank import RecipeError, normalize, recipe_id, render
from stimbank.recipe import canonical, format_number
from stimbank.synth import NOISE_RMS, blocks, to_pcm16, white


def tone(**k):
    return {"type": "tone", "freq_hz": 1000, **k}


def test_defaults_do_not_change_the_id():
    short = {"duration_s": 1, "layers": [tone()]}
    assert recipe_id(short) == recipe_id(normalize(short))
    assert recipe_id(short) == recipe_id({"duration_s": 1.0, "layers": [tone(gain_dbfs=-20.0)], "seed": 1})
    assert recipe_id(short) != recipe_id({"duration_s": 1, "layers": [tone(gain_dbfs=-21)]})


def test_the_id_is_frozen():
    # If this fails, existing citations break. Bump the spec version instead.
    assert recipe_id({"duration_s": 1, "layers": [tone()]}) == "sb1-bcd3e30c2c92"


def test_normalize_does_not_touch_its_input():
    r = {"duration_s": 1, "layers": [tone()]}
    normalize(r)
    assert r == {"duration_s": 1, "layers": [tone()]}


def test_number_format():
    assert [format_number(x) for x in (3, 3.0, 0.1, 1e-6, -0.0, 1e-9, 857.142857)] == \
        ["3", "3", "0.1", "0.000001", "0", "0", "857.142857"]
    assert canonical({"b": [1, "x"], "a": 2.50}) == '{"a":2.5,"b":[1,"x"]}'


@pytest.mark.parametrize("recipe", INVALID)
def test_invalid_recipes(recipe):
    with pytest.raises(RecipeError):
        normalize(recipe)


@pytest.mark.parametrize("name", RECIPES)
def test_blocks_join_without_seams(name):
    whole = render(RECIPES[name])
    parts = np.concatenate(list(blocks(RECIPES[name], block=1013)))
    assert np.array_equal(whole, parts)


@pytest.mark.parametrize("color", NOISE_RMS)
def test_noise_level_is_calibrated(color):
    x = render({"duration_s": 60, "layers": [{"type": "noise", "color": color, "gain_dbfs": -20}]})
    assert 20 * np.log10(np.sqrt(np.mean(x[:, 0] ** 2))) == pytest.approx(-20, abs=0.4)


def test_white_noise_is_flat_uniform_and_uncorrelated():
    x = white(12345, np.arange(1 << 20))
    assert abs(x.mean()) < 0.003 and x.min() >= -1 and x.max() < 1
    counts, _ = np.histogram(x, 64, (-1, 1))
    expected = len(x) / 64
    assert ((counts - expected) ** 2 / expected).sum() < 110  # chi-square, 63 df
    for lag in (1, 2, 3, 100, 48000):
        assert abs(np.corrcoef(x[:-lag], x[lag:])[0, 1]) < 0.005


def test_layers_and_seeds_get_different_noise():
    n = {"type": "noise", "color": "white"}
    x = render({"duration_s": 1, "layers": [{**n, "channel": "left"}, {**n, "channel": "right"}]})
    y = render({"duration_s": 1, "seed": 2, "layers": [n]})
    assert abs(np.corrcoef(x[:, 0], x[:, 1])[0, 1]) < 0.02
    assert abs(np.corrcoef(x[:, 0], y[:, 0])[0, 1]) < 0.02


def test_ramps_start_and_end_near_zero_and_are_symmetric():
    x = np.abs(render({"duration_s": 0.1, "layers": [tone(freq_hz=12000, phase_deg=45, gain_dbfs=0,
                                                         attack_ms=10, release_ms=10)]})[:, 0])
    assert x[0] < 1e-3 and x[-1] < 1e-3
    assert np.allclose(x, x[::-1], atol=1e-9)


def test_pcm_conversion_saturates():
    assert to_pcm16(np.array([-2.0, -1, 0, 1, 2])).tolist() == [-32768, -32767, 0, 32767, 32767]
