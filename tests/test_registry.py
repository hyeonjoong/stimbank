import copy
import json
import re

import pytest
from conftest import ROOT

from stimbank import load, load_all, recipe_id, validate_entry
from stimbank.recipe import normalize
from stimbank.registry import check_file
from stimbank.reporting import applicable, methods_text

ENTRIES = load_all()


@pytest.mark.parametrize("key", ENTRIES)
def test_entry_passes_the_ci_check(key):
    r = check_file(ROOT / "registry" / f"{key}.json")
    assert r["problems"] == []


def test_schema_agrees_with_the_validator():
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((ROOT / "spec" / "entry-v1.schema.json").read_text(encoding="utf-8"))
    v = jsonschema.Draft202012Validator(schema)
    v.check_schema(schema)
    for key, e in ENTRIES.items():
        assert not list(v.iter_errors(e)), key


def change(path, value):
    e = copy.deepcopy(ENTRIES["choi-2023-clicks-40hz"])
    *head, last = path
    at = e
    for p in head:
        at = at[p]
    if value is KeyError:
        del at[last]
    else:
        at[last] = value
    return e


@pytest.mark.parametrize("path,value,expect", [
    (["id"], "Bad ID", "id:"), (["id"], "../../etc", "id:"), (["title"], "", "title:"),
    (["license"], "MIT", "license:"), (["origin"], "found", "origin:"),
    (["source", "doi"], "https://doi.org/10.1/x", "source.doi:"), (["source"], KeyError, "source:"),
    (["reporting", "ramps"], KeyError, "reporting.ramps:"),
    (["reporting", "ramps"], {"status": "not_found"}, "reporting.ramps:"),
    (["reporting", "frequency"], {"status": "reported"}, "reporting.frequency:"),
    (["claims"], [], "claims:"), (["claims", 0, "metric"], "vibes", "claims[0]:"),
    (["claims", 0, "tolerance"], float("nan"), "claims[0]:"),
    (["contributors"], [], "contributors:"), (["extra"], 1, "extra:"),
    (["presentation", "level", "value"], 500, "presentation.level:"),
    (["recipe", "layers", 0, "rate_hz"], -1, "recipe.layers[0].rate_hz:"),
])
def test_broken_entries_are_explained(path, value, expect):
    assert any(p.startswith(expect) for p in validate_entry(change(path, value)))


@pytest.mark.parametrize("junk", [None, [], "x", 3, {}, {"recipe": []}, {"recipe": {"layers": [None]}}])
def test_junk_never_crashes_the_validator(junk):
    assert validate_entry(junk)


def test_a_false_claim_fails(tmp_path):
    e = change(["recipe", "layers", 0, "rate_hz"], 41)
    (tmp_path / f"{e['id']}.json").write_text(json.dumps(e))
    assert any("event_rate_hz" in p for p in check_file(tmp_path / f"{e['id']}.json")["problems"])


def test_clipping_fails(tmp_path):
    e = copy.deepcopy(ENTRIES["reference-tone-1khz"])
    e["recipe"]["layers"] *= 11
    (tmp_path / f"{e['id']}.json").write_text(json.dumps(e))
    assert any("full scale" in p for p in check_file(tmp_path / f"{e['id']}.json")["problems"])


def test_wrong_file_name_and_bad_json(tmp_path):
    e = ENTRIES["reference-tone-1khz"]
    (tmp_path / "other.json").write_text(json.dumps(e))
    assert any("must be named" in p for p in check_file(tmp_path / "other.json")["problems"])
    (tmp_path / "bad.json").write_text("{")
    assert "cannot read JSON" in check_file(tmp_path / "bad.json")["problems"][0]


def test_two_studies_share_one_sound():
    a, b = ENTRIES["choi-2023-clicks-40hz"], ENTRIES["nakanishi-2023-clicks-40hz"]
    assert recipe_id(a["recipe"]) == recipe_id(b["recipe"])


def test_methods_text_shows_gaps():
    e = ENTRIES["deng-2024-tone-50ms"]
    text = methods_text(e, recipe_id(e["recipe"]))
    assert "1000 Hz sine tone" in text and "[STATE LEVEL" in text


def test_reporting_covers_exactly_what_applies():
    for e in ENTRIES.values():
        if e["origin"] != "reference":
            assert set(e["reporting"]) == set(applicable(normalize(e["recipe"])))


def test_load_errors_help():
    with pytest.raises(KeyError, match="Did you mean"):
        load("choi-2023")
    with pytest.raises(KeyError, match="not a valid"):
        load("../secrets")


def test_text_uses_plain_characters():
    odd = re.compile("[\u00b7\u2010-\u2027\u2190-\u21ff\u2022\u2460-\u24ff\U0001f000-\U0001ffff]")
    files = [*ROOT.glob("*.md"), *ROOT.glob("docs/*.md"), *ROOT.glob("spec/*"), *ROOT.glob("registry/*.json"),
             *ROOT.glob("web/*.*"), *ROOT.glob("src/**/*.py"), *ROOT.glob(".github/**/*.*")]
    assert not [(f.name, m.group()) for f in files if f.is_file() for m in odd.finditer(f.read_text(encoding="utf-8"))]
