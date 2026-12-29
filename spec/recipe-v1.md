# Recipe format, version 1

A recipe is JSON that fully determines a stereo sound. Two independent implementations, `src/stimbank/synth.py` and `web/engine.js`, must produce the same 16-bit samples from it. Tests enforce this.

## Recipe

| Field | Default | Meaning |
|---|---|---|
| `sample_rate` | 48000 | 44100, 48000 or 96000 |
| `duration_s` | required | 0.001 to 3600 |
| `seed` | 1 | whole number that selects the noise |
| `layers` | required | 1 to 16 layers, added together |

## Fields every layer has

| Field | Default | Meaning |
|---|---|---|
| `type` | required | `tone`, `noise` or `clicks` |
| `channel` | `both` | `both`, `left` or `right` |
| `gain_dbfs` | -20 | peak level for tones and clicks, RMS level for noise |
| `start_s`, `duration_s` | 0, to the end | when the layer is active |
| `attack_ms`, `release_ms` | 0 | onset and offset ramps, applied to every burst if the layer repeats |
| `ramp` | `cosine` | `cosine` (raised cosine) or `linear` |
| `repeat` | none | `{"period_ms", "event_ms"}`: a burst of `event_ms` every `period_ms`; tones and noise only |
| `am` | none | `{"rate_hz", "depth", "shape"}`: amplitude modulation, `sine` or `square` |

## Fields by type

- `tone`: `freq_hz` (required), `phase_deg` (0). Phase restarts at the start of every burst.
- `noise`: `color` (required): `white`, `pink` or `brown`. The noise runs on through the gaps, so every burst is different.
- `clicks`: `rate_hz` and `width_ms` (required), `polarity` (`positive` or `alternating`). Clicks are rectangular.

Numbers have at most 6 decimal places.

## How samples are made

- Times become sample positions with `floor(t * rate + 0.5)`. Burst or click `k` starts at `floor(k * period + 0.5)`.
- A tone is `sin(2 * pi * frac(freq * n / rate + phase / 360))`.
- Sine modulation multiplies by `(1 + depth * sin(2 * pi * rate * t)) / (1 + depth)`, so the peak never rises. Square modulation keeps the first half of each cycle and lowers the second half to `1 - depth`.
- White noise is a counter-based generator (the mulberry32 mixing function applied to `seed + (n + 1) * 0x6D2B79F5`), uniform in [-1, 1). Each layer derives its own seed.
- Pink noise passes white noise through Paul Kellet's filter. The filter was tuned for 44.1 kHz; its slope is within 0.3 dB per octave of -3 from 100 Hz to 10 kHz at 48 kHz. Brown noise is a leaky integrator with a pole at 0.998.
- 16-bit samples are `floor(x * 32767 + 0.5 + 1e-6)`, without dither.

## Recipe ID

Write out every default, sort the keys, print numbers with up to 6 decimals and no trailing zeros, remove spaces, and take SHA-256. The ID is `sb1-` and the first 12 hex digits. Leaving out a default or writing it in gives the same ID.

The fingerprint is the SHA-256 of the 16-bit samples of the first ten seconds.

## Entry

An entry wraps a recipe with where it came from. `entry-v1.schema.json` describes the shape; `stimbank check` applies the full rules.

- `origin`: `reconstruction` (rebuilt from a paper), `author` (from the people who used it) or `reference` (calibration).
- `reporting`: for every detail that applies, `reported`, `partial` or `not_found`. Anything but `reported` needs a note saying what was assumed.
- `claims`: what a measurement of the audio must show, for example `{"metric": "binaural_beat_hz", "value": 3, "tolerance": 0.02}`.

Metrics: `duration_s`, `binaural_beat_hz`, and for `left.` or `right.`: `freq_hz`, `slope_db_oct`, `event_count`, `event_ms`, `event_rate_hz`, `envelope_hz`, `envelope_depth`, `rms_dbfs`, `peak_dbfs`.

## Changes

Version 1 will not change in a way that alters any existing ID or sample. New features that would do so become version 2.
