import functools
import http.server
import json
import shutil
import threading

import numpy as np
import pytest
from conftest import ROOT
from scipy.io import wavfile

from stimbank import load, read_wav, recipe_id, render
from stimbank.cli import main
from stimbank.site import build
from stimbank.synth import to_pcm16


def test_render_then_verify(tmp_path, capsys):
    out = tmp_path / "x.wav"
    assert main(["render", "choi-2023-clicks-40hz", "-o", str(out)]) == 0
    assert main(["verify", "choi-2023-clicks-40hz", str(out)]) == 0
    assert main(["verify", "nakanishi-2023-clicks-30hz", str(out)]) == 1
    assert main(["render", "choi-2023-clicks-40hz", "-o", str(out)]) == 2
    assert "already exists" in capsys.readouterr().err


def test_wav_holds_the_samples_and_names_its_recipe(tmp_path):
    e = load("deng-2024-tone-50ms")
    out = tmp_path / "x.wav"
    main(["render", e["id"], "-o", str(out)])
    rate, x = wavfile.read(out)
    assert rate == 48000 and np.array_equal(x, to_pcm16(render(e["recipe"])))
    assert f"stimbank:{recipe_id(e['recipe'])}".encode() in out.read_bytes()


@pytest.mark.parametrize("dtype,scale", [(np.int16, 32767), (np.int32, 2**31 - 1), (np.float32, 1)])
def test_reads_common_wav_types_in_mono(tmp_path, dtype, scale):
    x = 0.5 * np.sin(2 * np.pi * 1000 * np.arange(48000) / 48000)
    wavfile.write(tmp_path / "m.wav", 48000, (x * scale).astype(dtype))
    y, rate = read_wav(tmp_path / "m.wav")
    assert rate == 48000 and y.shape == (48000, 2) and np.allclose(y[:, 0], x, atol=1e-4)


def test_list_show_methods_id(capsys):
    assert main(["list", "pink", "sleep"]) == 0
    assert "cerny-2026-pink-burst" in capsys.readouterr().out
    assert main(["list", "zzz"]) == 1
    assert main(["show", "an-2022-tone-1khz"]) == 0
    assert "200 ms" in capsys.readouterr().out
    assert main(["methods", "cerny-2026-pink-burst"]) == 0
    assert "40 dB(A)" in capsys.readouterr().out
    assert main(["id", str(ROOT / "registry" / "reference-tone-1khz.json")]) == 0
    assert capsys.readouterr().out.startswith("sb1-")


def test_errors_are_short_and_exit_2(tmp_path, capsys):
    assert main(["show", "nope"]) == 2
    assert main(["measure", str(tmp_path / "none.wav")]) == 2
    (tmp_path / "text.wav").write_text("not audio")
    assert main(["measure", str(tmp_path / "text.wav")]) == 2
    assert "Traceback" not in capsys.readouterr().err


def test_site_build_and_remote_load(tmp_path, capsys):
    out = tmp_path / "site"
    n = build(out, ROOT)
    index = json.loads((out / "api/v1/index.json").read_text(encoding="utf-8"))
    assert n == index["count"] == len(list((ROOT / "registry").glob("*.json")))
    choi = next(e for e in index["entries"] if e["id"] == "choi-2023-clicks-40hz")
    assert choi["same_sound"] == ["nakanishi-2023-clicks-40hz"]
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=out)
    handler.log_message = lambda *a: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        e = load("choi-2023-clicks-40hz", remote=True, site=f"http://127.0.0.1:{srv.server_port}/")
    finally:
        srv.shutdown()
    assert e == load("choi-2023-clicks-40hz")


def test_site_can_be_rebuilt_in_place(tmp_path):
    root = tmp_path / "root"
    for part in ("web", "spec"):
        shutil.copytree(ROOT / part, root / part)
    (root / "registry").mkdir()
    shutil.copy(ROOT / "registry" / "an-2022-tone-1khz.json", root / "registry")
    out = tmp_path / "out"
    assert build(out, root, jobs=1) == 1
    assert "stimbank-upstream" not in (out / "index.html").read_text(encoding="utf-8")
    assert not (out / "README.md").exists()
    assert build(out, root, jobs=1, space=True) == 1
    assert (out / "index.html").read_text(encoding="utf-8").count("stimbank-upstream") == 1
    assert (out / "README.md").read_text(encoding="utf-8").startswith("---\ntitle: stimbank")


def test_site_build_refuses_to_delete_other_folders(tmp_path):
    (tmp_path / "keep.txt").write_text("mine")
    with pytest.raises(SystemExit):
        build(tmp_path, ROOT)
    assert (tmp_path / "keep.txt").exists()
    with pytest.raises(SystemExit):
        build(ROOT, ROOT)


def test_versions_agree():
    import re

    import stimbank

    v = stimbank.__version__
    assert f'version = "{v}"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert f"version: {v}" in (ROOT / "CITATION.cff").read_text(encoding="utf-8")
    assert re.search(rf"^## {re.escape(v)} ", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)
