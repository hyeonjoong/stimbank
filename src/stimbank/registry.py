"""Registry entries: loading, validation and the checks CI runs on each one."""
from __future__ import annotations

import hashlib
import json
import re
import urllib.request
from pathlib import Path

from .analysis import check_claims, measure
from .recipe import RecipeError, _is_num, normalize, recipe_id, round_half_up
from .reporting import STATUSES, applicable
from .synth import FINGERPRINT_S, render, to_pcm16

SITE = "https://hyeonjoong.github.io/stimbank/"
CHECK_S = 60
ORIGINS = ("reconstruction", "author", "reference")
LEVEL_UNITS = ("dB SPL", "dB(A)", "dB", "dB HL", "dB SL")
METRICS = re.compile(
    r"^(duration_s|binaural_beat_hz|(left|right)\.(freq_hz|slope_db_oct|event_count|event_ms|"
    r"event_rate_hz|envelope_hz|envelope_depth|rms_dbfs|peak_dbfs))$")
_FIELDS = {"stimbank", "id", "title", "summary", "tags", "set", "origin", "source", "recipe",
           "presentation", "reporting", "claims", "notes", "contributors", "license"}
_SOURCE = {"authors", "year", "title", "venue", "doi", "pmcid"}


def registry_dir() -> Path:
    here = Path(__file__).resolve()
    for d in (here.parent / "_registry", here.parents[2] / "registry"):
        if d.is_dir():
            return d
    raise FileNotFoundError("no registry found next to the package")


def load_all(folder=None) -> dict[str, dict]:
    out = {}
    for path in sorted(Path(folder or registry_dir()).glob("*.json")):
        entry = json.loads(path.read_text(encoding="utf-8"))
        out[entry["id"]] = entry
    return out


def load(ref: str, remote: bool = False, site: str = SITE) -> dict:
    """Load an entry by ID, by path to a JSON file, or from the live registry."""
    if ref.endswith(".json"):
        return json.loads(Path(ref).read_text(encoding="utf-8"))
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", ref):
        raise KeyError(f"'{ref}' is not a valid entry ID")
    if remote:
        with urllib.request.urlopen(f"{site.rstrip('/')}/api/v1/entries/{ref}.json", timeout=20) as r:
            return json.load(r)["entry"]
    path = registry_dir() / f"{ref}.json"
    if not path.exists():
        near = [k for k in load_all() if ref in k][:5]
        hint = f" Did you mean: {', '.join(near)}?" if near else " Run 'stimbank list'."
        raise KeyError(f"no entry called '{ref}'.{hint}")
    return json.loads(path.read_text(encoding="utf-8"))


def validate_entry(e, filename: str | None = None) -> list[str]:
    """Return every structural problem in an entry; an empty list means valid."""
    bad: list[str] = []
    if not isinstance(e, dict):
        return ["entry: must be an object"]
    bad += [f"{k}: unknown field" for k in sorted(set(e) - _FIELDS)]
    if e.get("stimbank") != "1":
        bad.append('stimbank: must be "1"')

    def text(obj, key, path, lo, hi, required=True):
        v = obj.get(key)
        if v is None and not required:
            return
        if not isinstance(v, str) or not lo <= len(v.strip()) <= hi:
            bad.append(f"{path}{key}: text of {lo} to {hi} characters required")

    text(e, "title", "", 4, 100)
    text(e, "summary", "", 10, 400)
    text(e, "set", "", 2, 80, required=False)
    ident = e.get("id")
    if not isinstance(ident, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,63}", ident):
        bad.append("id: 3 to 64 lowercase letters, digits and hyphens")
    elif filename and filename != f"{ident}.json":
        bad.append(f"id: file must be named {ident}.json")
    if e.get("license") != "CC0-1.0":
        bad.append('license: entries are shared as "CC0-1.0"')
    for key in ("tags", "notes"):
        v = e.get(key, [])
        if not isinstance(v, list) or not all(isinstance(t, str) and 0 < len(t) <= 400 for t in v):
            bad.append(f"{key}: must be a list of short texts")
    who = e.get("contributors")
    if not isinstance(who, list) or not who or not all(
            isinstance(w, dict) and isinstance(w.get("github"), str)
            and re.fullmatch(r"[A-Za-z0-9-]{1,39}", w["github"]) and set(w) == {"github"} for w in who):
        bad.append('contributors: list at least one {"github": "username"}')

    origin = e.get("origin")
    if origin not in ORIGINS:
        bad.append(f"origin: must be one of {', '.join(ORIGINS)}")
    src = e.get("source")
    if origin in ("reconstruction", "author"):
        if not isinstance(src, dict):
            bad.append("source: required for sounds that come from a study")
        else:
            bad += [f"source.{k}: unknown field" for k in sorted(set(src) - _SOURCE)]
            for k in ("authors", "title", "venue"):
                text(src, k, "source.", 2, 400)
            if not isinstance(src.get("year"), int) or not 1850 <= src["year"] <= 2100:
                bad.append("source.year: four-digit year required")
            if not isinstance(src.get("doi"), str) or not re.fullmatch(r"10\.\d{4,9}/\S+", src["doi"]):
                bad.append("source.doi: bare DOI required, such as 10.1000/xyz")
            if src.get("pmcid") is not None and not re.fullmatch(r"PMC\d+", str(src["pmcid"])):
                bad.append("source.pmcid: must look like PMC1234567")

    pres = e.get("presentation", {})
    if not isinstance(pres, dict):
        bad.append("presentation: must be an object")
    else:
        bad += [f"presentation.{k}: unknown field"
                for k in sorted(set(pres) - {"level", "transducer", "schedule"})]
        text(pres, "transducer", "presentation.", 2, 200, required=False)
        text(pres, "schedule", "presentation.", 2, 400, required=False)
        level = pres.get("level")
        if level is not None and (not isinstance(level, dict) or set(level) != {"value", "unit"}
                                  or not _is_num(level["value"]) or not -20 <= level["value"] <= 130
                                  or level["unit"] not in LEVEL_UNITS):
            bad.append(f"presentation.level: needs value and unit ({', '.join(LEVEL_UNITS)})")

    try:
        r = normalize(e.get("recipe"))
    except RecipeError as err:
        return bad + [f"recipe.{p}" for p in err.problems]

    rep = e.get("reporting")
    if origin in ("reconstruction", "author"):
        want = applicable(r)
        if not isinstance(rep, dict):
            bad.append(f"reporting: required, covering {', '.join(want)}")
        else:
            bad += [f"reporting.{k}: missing" for k in want if k not in rep]
            bad += [f"reporting.{k}: does not apply to this recipe" for k in sorted(set(rep) - set(want))]
            for k, v in rep.items():
                if not isinstance(v, dict) or v.get("status") not in STATUSES or set(v) - {"status", "note"}:
                    bad.append(f"reporting.{k}: needs status ({', '.join(STATUSES)}) and an optional note")
                elif v["status"] != "reported" and not v.get("note"):
                    bad.append(f"reporting.{k}: say what was assumed or left open in note")

    claims = e.get("claims")
    if not isinstance(claims, list) or not claims:
        bad.append("claims: at least one measurable claim is required")
    else:
        for i, c in enumerate(claims):
            if (not isinstance(c, dict) or set(c) != {"metric", "value", "tolerance"}
                    or not METRICS.match(str(c.get("metric")))
                    or not _is_num(c["value"]) or not _is_num(c["tolerance"]) or c["tolerance"] < 0):
                bad.append(f"claims[{i}]: needs a known metric, a value and a tolerance")
    return bad


def inspect(e: dict) -> dict:
    """Render the first minute once, then measure, fingerprint and claim-check it."""
    r = normalize(e["recipe"])
    x = render(r, CHECK_S)
    result = measure(x, r["sample_rate"])
    result["duration_s"] = r["duration_s"]
    head = to_pcm16(x[: round_half_up(FINGERPRINT_S * r["sample_rate"])])
    return {"recipe_id": recipe_id(r), "fingerprint": hashlib.sha256(head.tobytes()).hexdigest(),
            "peak": float(abs(x).max()), "measured": result, "claims": check_claims(result, e["claims"])}


def check_file(path) -> dict:
    """Everything CI asks of one registry file."""
    path = Path(path)
    try:
        e = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        return {"file": str(path), "id": None, "problems": [f"cannot read JSON: {err}"], "report": None}
    problems = validate_entry(e, path.name)
    report = None
    if not problems:
        report = inspect(e)
        for c in report["claims"]:
            if not c["pass"]:
                problems.append(f"claim {c['metric']}: expected {c['value']} within {c['tolerance']}, "
                                f"measured {c['measured']}")
        if report["peak"] > 1.0:
            problems.append("recipe: the mix exceeds full scale; lower gain_dbfs")
    return {"file": str(path), "id": e.get("id") if isinstance(e, dict) else None,
            "problems": problems, "report": report}
