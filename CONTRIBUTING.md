# Contributing

## Add a sound

The [Studio](https://hyeonjoong.github.io/stimbank/#/new) writes the file for you and opens a pull request. To do it by hand:

1. Copy a similar file in `registry/` and name it `<id>.json`. IDs follow `firstauthor-year-what-it-is`, for example `kim-2026-tone-1khz`.
2. Describe the sound in `recipe`. The [format](spec/recipe-v1.md) is short.
3. Fill in `reporting`. For each detail say `reported`, `partial` or `not_found`. If the paper does not give a value, write in the note what you assumed. Never fill a gap silently.
4. Add `claims`: what a measurement of the audio should show.
5. Run `stimbank check registry/<id>.json` and open a pull request.

The check runs again on your pull request and prints a table in the job summary.

What gets merged:

- The sound was used in a published study or preprint with a DOI, or it is a reference signal that others need.
- You read the methods section yourself. An abstract is not enough.
- The summary says what the sound is and how it was used. It makes no claim about effects.
- Do not paste sentences from papers. Describe them in your own words.

Entries are released under CC0 so that anyone can use them. List yourself in `contributors`.

## Correct an entry

Open an issue or a pull request. If you are an author of the paper, say so; your correction takes priority. If the recipe changes, its ID changes too, so mention the old ID in the pull request.

## Change the code

- `src/stimbank/synth.py` and `web/engine.js` are twins. Change both, in the same order of arithmetic, and run `pytest tests/test_parity.py`.
- No change may alter the samples or ID of an existing recipe. That needs a new format version.
- `src/stimbank/analysis.py` must not import the synthesiser. It measures sounds without knowing how they were made.
- Text from entries is untrusted. In `web/app.js` it goes through `h()` and never through `innerHTML`.
