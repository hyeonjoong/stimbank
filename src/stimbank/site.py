"""Build the static website and its JSON API."""
from __future__ import annotations

import json
import shutil
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from . import __version__
from .recipe import normalize
from .registry import SITE, check_file
from .reporting import ITEMS, methods_text, summary


SPACE_CARD = """---
title: stimbank
colorFrom: red
colorTo: indigo
sdk: static
app_file: index.html
pinned: false
license: mit
short_description: Reproducible sound stimuli for research
tags:
  - audio
  - psychoacoustics
  - neuroscience
  - reproducibility
---

# stimbank

A registry of reproducible sound stimuli. Share the recipe, get the same sound, and check that it does what it says.

Hear the sounds used in published studies, download the same samples as WAV files, and see which details each paper left out. Everything runs in your browser.

This Space mirrors {site} and reads the live registry from there. Code, format and contributions: https://github.com/hyeonjoong/stimbank

An entry says that a sound was used. It does not say that the sound works, and none of this is medical advice.
"""


def build(out, root=None, jobs=None, space=False) -> int:
    """Write the site to ``out`` and return the number of entries.

    With ``space=True`` the folder is ready to upload as a static Hugging Face Space.
    """
    root = Path(root) if root else Path(__file__).resolve().parents[2]
    out = Path(out)
    if out.resolve() in (root.resolve(), *root.resolve().parents):
        raise SystemExit("refusing to build over the source folder")
    if out.exists():
        if not (out / "api" / "v1" / "index.json").exists() and any(out.iterdir()):
            raise SystemExit(f"{out} exists and is not a stimbank site; choose another folder")
        shutil.rmtree(out)
    shutil.copytree(root / "web", out)
    shutil.copytree(root / "spec", out / "spec")
    api = out / "api" / "v1"
    (api / "entries").mkdir(parents=True)

    files = sorted((root / "registry").glob("*.json"))
    with ProcessPoolExecutor(jobs) as pool:
        results = list(pool.map(check_file, files))
    broken = [f"{r['file']}: {p}" for r in results for p in r["problems"]]
    if broken:
        raise SystemExit("registry has problems:\n" + "\n".join(broken))

    shared: dict[str, list[str]] = {}
    for r in results:
        shared.setdefault(r["report"]["recipe_id"], []).append(r["id"])
    index = []
    for path, r in zip(files, results):
        e = json.loads(path.read_text(encoding="utf-8"))
        rid = r["report"]["recipe_id"]
        same = [i for i in shared[rid] if i != e["id"]]
        full = {"entry": e, **r["report"], "same_sound": same, "reporting_summary": summary(e),
                "methods": methods_text(e, rid)}
        _dump(api / "entries" / f"{e['id']}.json", full)
        src = e.get("source") or {}
        index.append({
            "id": e["id"], "title": e["title"], "summary": e["summary"], "tags": e.get("tags", []),
            "set": e.get("set"), "origin": e["origin"], "recipe_id": rid,
            "fingerprint": r["report"]["fingerprint"], "same_sound": same,
            "source": {k: src[k] for k in ("authors", "year", "venue", "doi") if k in src} or None,
            "duration_s": normalize(e["recipe"])["duration_s"],
            "reporting_summary": summary(e), "recipe": e["recipe"],
        })
    _dump(api / "index.json", {"stimbank": "1", "version": __version__, "count": len(index),
                               "items": ITEMS, "entries": index})
    (out / ".nojekyll").touch()
    if space:
        page = out / "index.html"
        head = f'<meta name="stimbank-upstream" content="{SITE}">\n<link rel="canonical" href="{SITE}">\n</head>'
        page.write_text(page.read_text(encoding="utf-8").replace("</head>", head, 1), encoding="utf-8")
        (out / "README.md").write_text(SPACE_CARD.format(site=SITE), encoding="utf-8")
    return len(index)


def _dump(path: Path, data) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
