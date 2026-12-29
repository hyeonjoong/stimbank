"""Python and the browser engine must agree to the last bit."""
import hashlib

import pytest
from conftest import INVALID, RECIPES

from stimbank import RecipeError, fingerprint, load_all, normalize, recipe_id, write_wav
from stimbank.reporting import applicable

READ = 'import fs from "node:fs"; import * as E from "./web/engine.js"; const data = JSON.parse(fs.readFileSync(0)); '


@pytest.mark.parametrize("name", RECIPES)
def test_wav_files_are_byte_identical(name, node, tmp_path):
    r = RECIPES[name]
    py = hashlib.sha256(write_wav(tmp_path / "a.wav", r).read_bytes()).hexdigest()
    js = node(READ + "console.log(JSON.stringify({wav: await E.sha256(await E.wav(data)), id: await E.recipeId(data)}))", r)
    assert js == {"wav": py, "id": recipe_id(r)}


def test_every_registry_entry_matches(node):
    entries = {k: e["recipe"] for k, e in load_all().items()}
    js = node(READ + "const o = {}; for (const [k, r] of Object.entries(data)) o[k] = [await E.recipeId(r), await E.fingerprint(r), E.applicable(E.normalize(r))]; console.log(JSON.stringify(o))", entries)
    for k, r in entries.items():
        assert js[k] == [recipe_id(r), fingerprint(r), applicable(normalize(r))], k


def test_both_reject_the_same_recipes_for_the_same_reasons(node):
    js = node(READ + "console.log(JSON.stringify(data.map((r) => { try { E.normalize(r); return null; } catch (e) { return e.problems.map((p) => p.split(':')[0]); } })))", INVALID)
    for recipe, theirs in zip(INVALID, js):
        with pytest.raises(RecipeError) as err:
            normalize(recipe)
        assert [p.split(":")[0] for p in err.value.problems] == theirs, recipe


def test_browser_block_size_does_not_matter(node):
    js = node(READ + """
      const out = data.map((r) => [1 << 16, 1000, 4097].map((size) => {
        let sum = 0; for (const b of E.blocks(r, 2, size)) for (let i = 0; i < b.left.length; i++) sum = (sum * 31 + b.left[i] - b.right[i] / 3) % 1e6;
        return sum; }));
      console.log(JSON.stringify(out));""", list(RECIPES.values()))
    for a, b, c in js:
        assert a == b == c
