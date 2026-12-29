"""Command line interface."""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from . import __version__
from .analysis import check_claims, measure
from .recipe import RecipeError, normalize, recipe_id
from .registry import check_file, load, load_all, registry_dir
from .reporting import ITEMS, methods_text, summary
from .wav import read_wav, write_wav


def _table(rows, head):
    rows = [[str(c) for c in r] for r in [head, *rows]]
    widths = [max(len(r[i]) for r in rows) for i in range(len(head))]
    for r in rows:
        print("  ".join(c.ljust(w) for c, w in zip(r, widths)).rstrip())


def cmd_list(a):
    rows = []
    for e in load_all().values():
        hay = " ".join([e["id"], e["title"], e["summary"], *e.get("tags", [])]).lower()
        if all(w.lower() in hay for w in a.words):
            s = summary(e)
            rows.append([e["id"], recipe_id(e["recipe"]),
                         f"{s['reported']}/{s['applicable']}" if s["applicable"] else "-", e["title"]])
    if not rows:
        print("No entry matches.")
        return 1
    _table(rows, ["ID", "RECIPE", "REPORTED", "TITLE"])
    return 0


def cmd_show(a):
    e = load(a.entry, a.remote)
    if a.json:
        print(json.dumps(e, ensure_ascii=False, indent=2))
        return 0
    print(f"{e['title']}\n{e['id']}  {recipe_id(e['recipe'])}\n\n{e['summary']}")
    if src := e.get("source"):
        print(f"\nSource: {src['authors']} ({src['year']}). {src['title']}. {src['venue']}. "
              f"https://doi.org/{src['doi']}")
    if rep := e.get("reporting"):
        print()
        _table([[ITEMS[k], v["status"].replace("_", " "), v.get("note", "")] for k, v in rep.items()],
               ["DETAIL", "STATUS", "NOTE"])
    for n in e.get("notes", []):
        print(f"\nNote: {n}")
    return 0


def cmd_render(a):
    e = load(a.entry, a.remote)
    out = Path(a.output or f"{e['id']}.wav")
    if out.exists() and not a.force:
        print(f"{out} already exists; pass --force to replace it", file=sys.stderr)
        return 2
    write_wav(out, e["recipe"], a.seconds)
    print(f"Wrote {out} ({recipe_id(e['recipe'])})")
    level = (e.get("presentation") or {}).get("level")
    if level:
        print(f"Set playback to {level['value']:g} {level['unit']} with a sound level meter. "
              "The file itself carries no sound pressure.")
    return 0


def cmd_measure(a):
    x, rate = read_wav(a.wav)
    print(json.dumps(measure(x, rate), indent=2))
    return 0


def cmd_verify(a):
    e = load(a.entry, a.remote)
    x, rate = read_wav(a.wav)
    claims = e["claims"]
    if a.ignore_duration:
        claims = [c for c in claims if c["metric"] != "duration_s"]
    rows = check_claims(measure(x, rate), claims)
    _table([["pass" if r["pass"] else "FAIL", r["metric"], f"{r['value']:g} +/- {r['tolerance']:g}",
             "not found" if r["measured"] is None else r["measured"]] for r in rows],
           ["", "METRIC", "EXPECTED", "MEASURED"])
    failed = sum(not r["pass"] for r in rows)
    print(f"\n{a.wav} " + (f"differs from {e['id']} on {failed} of {len(rows)} checks."
                           if failed else f"matches {e['id']} on all {len(rows)} checks."))
    return 1 if failed else 0


def cmd_check(a):
    files = [Path(f) for f in a.files] or sorted(registry_dir().glob("*.json"))
    if len(files) > 3:
        with ProcessPoolExecutor() as pool:
            results = list(pool.map(check_file, files))
    else:
        results = [check_file(f) for f in files]
    if a.markdown:
        print("| Entry | Recipe | Result |\n|---|---|---|")
    bad = 0
    for r in results:
        bad += bool(r["problems"])
        rid = r["report"]["recipe_id"] if r["report"] else "-"
        name = r["id"] or Path(r["file"]).name
        if a.markdown:
            cell = "<br>".join(r["problems"]).replace("|", "/").replace("`", "'") or "ok"
            print(f"| {str(name).replace('|', '/')} | {rid} | {cell} |")
        else:
            print(f"{'FAIL' if r['problems'] else 'ok  '} {name}  {rid}")
            for p in r["problems"]:
                print(f"       {p}")
    print(f"\n{len(results) - bad} of {len(results)} entries pass.")
    return 1 if bad else 0


def cmd_id(a):
    data = json.loads(Path(a.file).read_text(encoding="utf-8"))
    print(recipe_id(normalize(data.get("recipe", data))))
    return 0


def cmd_methods(a):
    e = load(a.entry, a.remote)
    print(methods_text(e, recipe_id(e["recipe"])))
    return 0


def cmd_site(a):
    from .site import build

    print(f"Built {build(a.output, a.root, space=a.space)} entries into {a.output}")
    return 0


def parser():
    p = argparse.ArgumentParser(prog="stimbank", description="Reproducible sound stimuli for research.")
    p.add_argument("--version", action="version", version=f"stimbank {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    def add(name, fn, text, entry=False):
        s = sub.add_parser(name, help=text, description=text)
        s.set_defaults(fn=fn)
        if entry:
            s.add_argument("entry", help="entry ID or path to an entry JSON file")
            s.add_argument("--remote", action="store_true", help="read the entry from the live registry")
        return s

    s = add("list", cmd_list, "List entries, optionally filtered by words.")
    s.add_argument("words", nargs="*")
    s = add("show", cmd_show, "Show one entry.", True)
    s.add_argument("--json", action="store_true")
    s = add("render", cmd_render, "Write an entry to a WAV file.", True)
    s.add_argument("-o", "--output")
    s.add_argument("--seconds", type=float, help="write only the first N seconds")
    s.add_argument("--force", action="store_true", help="replace an existing file")
    s = add("measure", cmd_measure, "Measure any WAV file.")
    s.add_argument("wav")
    s = add("verify", cmd_verify, "Compare your own WAV file with an entry.", True)
    s.add_argument("wav")
    s.add_argument("--ignore-duration", action="store_true")
    add("methods", cmd_methods, "Print a methods paragraph for an entry.", True)
    s = add("check", cmd_check, "Validate registry files the way CI does.")
    s.add_argument("files", nargs="*")
    s.add_argument("--markdown", action="store_true")
    s = add("id", cmd_id, "Print the recipe ID of a recipe or entry file.")
    s.add_argument("file")
    s = add("build-site", cmd_site, "Build the website and JSON API.")
    s.add_argument("-o", "--output", default="_site")
    s.add_argument("--root")
    s.add_argument("--space", action="store_true", help="add what a static Hugging Face Space needs")
    return p


def main(argv=None) -> int:
    a = parser().parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        # Author names must not crash consoles with a narrow character set.
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    try:
        return a.fn(a)
    except RecipeError as err:
        print("The recipe is not valid:\n  " + "\n  ".join(err.problems), file=sys.stderr)
    except KeyError as err:
        print(f"Error: {err.args[0]}", file=sys.stderr)
    except (OSError, ValueError, urllib.error.URLError) as err:
        print(f"Error: {err}", file=sys.stderr)
    return 2
