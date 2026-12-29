# stimbank

[![tests](https://github.com/hyeonjoong/stimbank/actions/workflows/tests.yml/badge.svg)](https://github.com/hyeonjoong/stimbank/actions/workflows/tests.yml)
[![site](https://github.com/hyeonjoong/stimbank/actions/workflows/pages.yml/badge.svg)](https://hyeonjoong.github.io/stimbank/)
[![PyPI](https://img.shields.io/pypi/v/stimbank.svg)](https://pypi.org/project/stimbank/)

A registry of reproducible sound stimuli. Share the recipe, get the same sound, and check that it does what it says.

[Open the registry](https://hyeonjoong.github.io/stimbank/) | [Studio](https://hyeonjoong.github.io/stimbank/#/new) | [Hugging Face Space](https://huggingface.co/spaces/jjjooong/stimbank) | [Recipe format](https://github.com/hyeonjoong/stimbank/blob/main/spec/recipe-v1.md) | [한국어](https://github.com/hyeonjoong/stimbank/blob/main/README.ko.md)

[![The stimbank website showing a 7 Hz monaural beat as two waveforms on chart paper](https://raw.githubusercontent.com/hyeonjoong/stimbank/main/docs/screenshot.jpg)](https://hyeonjoong.github.io/stimbank/)

## Why

Papers describe their sounds in a sentence: "a 250 Hz tone in the left ear and 253 Hz in the right, at 60 dB SPL". The next lab has to guess the rest. In a survey of 400 psychology papers, 8.4% shared their stimulus code, against 31.7% that shared data ([doi:10.3758/s13428-024-02390-8](https://doi.org/10.3758/s13428-024-02390-8)). In a review of 187 music intervention studies, fewer than half described the music used, the sound level or the materials ([doi:10.1016/j.ctim.2018.02.008](https://doi.org/10.1016/j.ctim.2018.02.008)).

stimbank stores a sound as a small JSON recipe instead of a sentence or a file.

- Same samples everywhere. Python and the browser render a recipe to the same 16-bit WAV file, byte for byte.
- Same sound, same ID. The ID is computed from the content. Two studies that used one sound share one ID, and the registry links them.
- Claims are measured. Every entry says what its audio must contain. The check renders the sound and measures it with code that never sees the recipe.
- Gaps stay visible. For each study, the entry lists which details the paper states and which had to be assumed.

The first release has 22 entries: 19 sounds rebuilt from 10 open-access papers, and 3 reference signals.

## Use a sound

In the browser: find it, press Play, download the WAV.

In Python 3.10 or newer:

```bash
pip install stimbank
```

```python
import stimbank

entry = stimbank.load("choi-2023-clicks-40hz")
audio = stimbank.render(entry["recipe"])      # float64 array, shape (samples, 2)
stimbank.recipe_id(entry["recipe"])           # 'sb1-6486e85cbd14'
```

On the command line:

```bash
stimbank list pink sleep                          # search
stimbank show an-2022-tone-1khz                   # source, reported details, notes
stimbank render jirakittayakorn-2018-binaural-3hz # write a WAV file
stimbank methods cerny-2026-pink-burst            # draft a methods paragraph
```

## Check a file you already have

Does the WAV on the lab computer match the study you are citing?

```bash
stimbank verify jirakittayakorn-2018-binaural-3hz my-beat.wav --ignore-duration
```

It measures your file and compares it with the entry: frequencies per ear, beat, click rate, burst length, spectral slope. The command exits with 1 if anything differs, so it also works in scripts.

## Add a sound

Use the [Studio](https://hyeonjoong.github.io/stimbank/#/new). It builds the entry and opens a pull request with the file filled in. No installation is needed. [CONTRIBUTING.md](https://github.com/hyeonjoong/stimbank/blob/main/CONTRIBUTING.md) has the details.

If you wrote one of the papers and we got your stimulus wrong, please open an issue. Corrections from authors take priority.

## Build on it

There is no server. The registry is a folder of JSON files, and the site publishes it as a static API:

| Address | Content |
|---|---|
| [`api/v1/index.json`](https://hyeonjoong.github.io/stimbank/api/v1/index.json) | all entries with recipes, IDs and fingerprints |
| `api/v1/entries/<id>.json` | one entry with measurements and methods text |
| [`spec/entry-v1.schema.json`](https://hyeonjoong.github.io/stimbank/spec/entry-v1.schema.json) | JSON Schema |
| [`engine.js`](https://hyeonjoong.github.io/stimbank/engine.js) | the renderer as an ES module with no dependencies |

## Limits

- An entry says that a sound was used. It does not say that the sound works, and none of this is medical advice.
- A file has no loudness of its own. The level at the ear depends on headphones and volume. Set it with a sound level meter; `reference-tone-1khz` and `reference-pink-noise` are there for that.
- Reconstructions come from the main text of each paper. Supplements were not always checked, so "not found" does not mean "not published".
- Closed-loop studies time their sounds to the listener. A recipe holds the sound, not that timing.
- Version 1 covers synthetic tones, noise and clicks. Music, speech and recordings do not fit.
- Byte-identical output is tested with Python on Linux, macOS and Windows and with Node.js, and was checked by hand in Chrome 156. Each entry page has a button that repeats the check in your browser.

## Related tools

[slab](https://github.com/DrMarc/slab), [audiotoolbox](https://github.com/Jencke/audiotoolbox) and [pychoacoustics](https://github.com/sam81/pychoacoustics) generate stimuli and run experiments in code. [DEBUSSY](https://github.com/hyeonjoong/debussy) reports eleven acoustic parameters of a finished sound. stimbank is the shared shelf between them.

## Development

```bash
git clone https://github.com/hyeonjoong/stimbank && cd stimbank
pip install -e ".[test]"
pytest -n auto                       # Node.js is needed for the parity tests
stimbank build-site -o _site
python -m http.server -d _site
```

The Hugging Face Space is a mirror built with `stimbank build-site --space`. It reads the live registry, so it needs a new upload only when the web code changes.

Code is under the [MIT License](https://github.com/hyeonjoong/stimbank/blob/main/LICENSE). Entries in `registry/` are under [CC0](https://github.com/hyeonjoong/stimbank/blob/main/registry/LICENSE.md). The fonts in `web/fonts` are IBM Plex under the SIL Open Font License.
