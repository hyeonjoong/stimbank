// Browser twin of src/stimbank/recipe.py, synth.py and wav.py.
// Keep the order of arithmetic the same as in Python: tests compare bytes.

export const SAMPLE_RATES = [44100, 48000, 96000];
export const FINGERPRINT_S = 10;
const MAX_DURATION_S = 3600;
const MAX_LAYERS = 16;
const COMMON = ["type", "channel", "gain_dbfs", "start_s", "duration_s", "attack_ms", "release_ms", "ramp", "repeat", "am"];
const SPECIFIC = { tone: ["freq_hz", "phase_deg"], noise: ["color"], clicks: ["rate_hz", "width_ms", "polarity"] };

export class RecipeError extends Error {
  constructor(problems) { super(problems.join("; ")); this.problems = problems; }
}

const half = (x) => Math.floor(x + 0.5);
const isNum = (x) => typeof x === "number" && Number.isFinite(x);
const isObj = (x) => x !== null && typeof x === "object" && !Array.isArray(x);

export function normalize(recipe) {
  const bad = [];
  const num = (o, k, p, lo, hi, dflt, required) => {
    const v = o[k];
    if (v === undefined || v === null) { if (required) bad.push(`${p}${k}: required`); return dflt; }
    if (!isNum(v)) { bad.push(`${p}${k}: must be a number`); return dflt; }
    if (!(lo <= v && v <= hi)) bad.push(`${p}${k}: ${v} is outside ${lo} to ${hi}`);
    else if (Math.abs(v * 1e6 - Math.round(v * 1e6)) > 1e-3) bad.push(`${p}${k}: use at most 6 decimal places`);
    return v;
  };
  const choice = (o, k, p, options, dflt) => {
    const v = o[k];
    if (v === undefined || v === null) { if (dflt === undefined) bad.push(`${p}${k}: required`); return dflt; }
    if (!options.includes(v)) { bad.push(`${p}${k}: must be one of ${options.join(", ")}`); return dflt ?? options[0]; }
    return v;
  };
  const extra = (o, allowed, p) => Object.keys(o).filter((k) => !allowed.includes(k)).sort().forEach((k) => bad.push(`${p}${k}: unknown field`));

  if (!isObj(recipe)) throw new RecipeError(["recipe: must be an object"]);
  extra(recipe, ["sample_rate", "duration_s", "seed", "layers"], "");
  const fs = choice(recipe, "sample_rate", "", SAMPLE_RATES, 48000);
  const dur = num(recipe, "duration_s", "", 0.001, MAX_DURATION_S, 1, true);
  const seed = num(recipe, "seed", "", 0, 2 ** 31 - 1, 1);
  if (isNum(seed) && !Number.isInteger(seed)) bad.push("seed: must be a whole number");
  let layers = recipe.layers;
  if (!Array.isArray(layers) || !layers.length) { bad.push("layers: at least one layer is required"); layers = []; }
  if (layers.length > MAX_LAYERS) bad.push(`layers: at most ${MAX_LAYERS}`);

  const out = { sample_rate: fs, duration_s: dur, seed, layers: [] };
  layers.slice(0, MAX_LAYERS).forEach((layer, i) => {
    const p = `layers[${i}].`;
    if (!isObj(layer)) { bad.push(`layers[${i}]: must be an object`); return; }
    const type = choice(layer, "type", p, ["tone", "noise", "clicks"]);
    if (!type) return;
    extra(layer, [...COMMON, ...SPECIFIC[type]], p);
    const o = {
      type,
      channel: choice(layer, "channel", p, ["both", "left", "right"], "both"),
      gain_dbfs: num(layer, "gain_dbfs", p, -96, 0, -20),
      start_s: num(layer, "start_s", p, 0, MAX_DURATION_S, 0),
      attack_ms: num(layer, "attack_ms", p, 0, 600000, 0),
      release_ms: num(layer, "release_ms", p, 0, 600000, 0),
      ramp: choice(layer, "ramp", p, ["cosine", "linear"], "cosine"),
    };
    o.duration_s = num(layer, "duration_s", p, 0.0001, MAX_DURATION_S, Number((dur - o.start_s).toFixed(6)));
    if (o.start_s + o.duration_s > dur + 1e-9 || o.duration_s <= 0) bad.push(`${p}duration_s: the layer runs past the end of the recipe`);
    if (type === "tone") {
      o.freq_hz = num(layer, "freq_hz", p, 1, fs * 0.45, 440, true);
      o.phase_deg = num(layer, "phase_deg", p, 0, 360, 0);
    } else if (type === "noise") {
      o.color = choice(layer, "color", p, ["white", "pink", "brown"]);
    } else {
      o.rate_hz = num(layer, "rate_hz", p, 0.1, 1000, 1, true);
      o.width_ms = num(layer, "width_ms", p, 0.01, 100, 1, true);
      o.polarity = choice(layer, "polarity", p, ["positive", "alternating"], "positive");
      if (o.rate_hz * o.width_ms >= 1000) bad.push(`${p}width_ms: clicks overlap at this rate`);
    }
    let span = o.duration_s * 1000;
    const rep = layer.repeat;
    if (rep !== undefined && rep !== null) {
      if (!isObj(rep)) bad.push(`${p}repeat: must be an object`);
      else {
        const rp = `${p}repeat.`;
        extra(rep, ["period_ms", "event_ms"], rp);
        const period_ms = num(rep, "period_ms", rp, 1, 600000, 1000, true);
        const event_ms = num(rep, "event_ms", rp, 0.1, 600000, 100, true);
        if (event_ms > period_ms) bad.push(`${rp}event_ms: longer than period_ms`);
        if (type === "clicks") bad.push(`${p}repeat: not available for clicks`);
        o.repeat = { period_ms, event_ms };
        span = event_ms;
      }
    }
    if (o.attack_ms + o.release_ms > span + 1e-9) bad.push(`${p}attack_ms: attack and release do not fit in the event`);
    const am = layer.am;
    if (am !== undefined && am !== null) {
      if (!isObj(am)) bad.push(`${p}am: must be an object`);
      else {
        const ap = `${p}am.`;
        extra(am, ["rate_hz", "depth", "shape"], ap);
        o.am = {
          rate_hz: num(am, "rate_hz", ap, 0.01, 1000, 1, true),
          depth: num(am, "depth", ap, 0, 1, 1),
          shape: choice(am, "shape", ap, ["sine", "square"], "sine"),
        };
      }
    }
    out.layers.push(o);
  });
  if (bad.length) throw new RecipeError(bad);
  return out;
}

const formatNumber = (x) => {
  const s = x.toFixed(6).replace(/0+$/, "").replace(/\.$/, "");
  return s === "-0" ? "0" : s;
};

export function canonical(v) {
  if (Array.isArray(v)) return `[${v.map(canonical).join(",")}]`;
  if (isObj(v)) return `{${Object.keys(v).sort().map((k) => `${JSON.stringify(k)}:${canonical(v[k])}`).join(",")}}`;
  return typeof v === "string" ? JSON.stringify(v) : formatNumber(v);
}

export async function sha256(bytes) {
  const d = await globalThis.crypto.subtle.digest("SHA-256", bytes);
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export async function recipeId(recipe) {
  return `sb1-${(await sha256(new TextEncoder().encode(canonical(normalize(recipe))))).slice(0, 12)}`;
}

const INC = 0x6d2b79f5;
const POLES = [0.99886, 0.99332, 0.969, 0.8665, 0.55, -0.7616];
const GAINS = [0.0555179, 0.0750759, 0.153852, 0.3104856, 0.5329522, -0.016898];
const NOISE_RMS = { white: 0.5773502691896258, pink: 1.7623776005843026, brown: 9.13327707251985 };

function mix(a) {
  a |= 0;
  let t = Math.imul(a ^ (a >>> 15), a | 1);
  t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
  return (t ^ (t >>> 14)) >>> 0;
}

function noiseSource(color, seed) {
  const z = new Float64Array(6);
  let prev = 0, y = 0;
  return (n) => {
    const w = (mix((Math.imul(n + 1, INC) + seed) | 0) / 4294967296) * 2 - 1;
    if (color === "white") return w;
    if (color === "brown") { y = w + 0.998 * y; return y; }
    let total = 0;
    for (let i = 0; i < 6; i++) { z[i] = GAINS[i] * w + POLES[i] * z[i]; total += z[i]; }
    total = total + prev * 0.115926 + w * 0.5362;
    prev = w;
    return total;
  };
}

function cycles(freq, n, fs, phase = 0) {
  const c = (freq * n) / fs + phase / 360;
  return c - Math.floor(c);
}

function eventAt(n, period) {
  let k = Math.floor(n / period);
  if (n >= Math.floor((k + 1) * period + 0.5)) k += 1;
  if (n < Math.floor(k * period + 0.5)) k -= 1;
  return [k, n - Math.floor(k * period + 0.5)];
}

function rampGain(x, size, shape) {
  const r = Math.min(1, Math.max(0, (x + 0.5) / size));
  return shape === "cosine" ? 0.5 - 0.5 * Math.cos(Math.PI * r) : r;
}

function makeLayer(s, index, r) {
  const fs = r.sample_rate;
  const start = half(s.start_s * fs);
  const stop = Math.min(half((s.start_s + s.duration_s) * fs), half(r.duration_s * fs));
  const attack = half((s.attack_ms * fs) / 1000), release = half((s.release_ms * fs) / 1000);
  let amp = 10 ** (s.gain_dbfs / 20), noise = null;
  if (s.type === "noise") {
    amp /= NOISE_RMS[s.color];
    noise = noiseSource(s.color, mix(r.seed ^ Math.imul(index + 1, 0x9e3779b9)) | 0);
  }
  const period = s.repeat ? (s.repeat.period_ms * fs) / 1000 : 0;
  const length = s.repeat ? Math.max(1, half((s.repeat.event_ms * fs) / 1000)) : stop - start;
  const width = s.type === "clicks" ? Math.max(1, half((s.width_ms * fs) / 1000)) : 0;
  return (left, right, t0) => {
    const hi = Math.min(stop, t0 + left.length);
    for (let t = Math.max(start, t0); t < hi; t++) {
      const n = t - start;
      const pos = s.repeat ? eventAt(n, period)[1] : n;
      let x;
      if (s.type === "tone") x = Math.sin(2 * Math.PI * cycles(s.freq_hz, pos, fs, s.phase_deg));
      else if (noise) x = noise(n);
      else {
        const [k, at] = eventAt(n, fs / s.rate_hz);
        x = at < width ? 1 : 0;
        if (s.polarity === "alternating" && k % 2) x = -x;
      }
      if (pos >= length) continue;
      x *= amp;
      if (attack || release) {
        let env = 1;
        if (attack) env *= rampGain(pos, attack, s.ramp);
        if (release) env *= rampGain(length - 1 - pos, release, s.ramp);
        x *= env;
      }
      if (s.am) {
        const c = cycles(s.am.rate_hz, n, fs), d = s.am.depth;
        if (s.am.shape === "sine") x *= (1 + d * Math.sin(2 * Math.PI * c)) / (1 + d);
        else if (c >= 0.5) x *= 1 - d;
      }
      if (s.channel !== "right") left[t - t0] += x;
      if (s.channel !== "left") right[t - t0] += x;
    }
  };
}

export function* blocks(recipe, maxSeconds = Infinity, size = 1 << 16) {
  const r = normalize(recipe);
  const total = Math.min(half(r.duration_s * r.sample_rate), half(maxSeconds * r.sample_rate));
  const layers = r.layers.map((s, i) => makeLayer(s, i, r));
  for (let t0 = 0; t0 < total; t0 += size) {
    const n = Math.min(size, total - t0);
    const left = new Float64Array(n), right = new Float64Array(n);
    for (const add of layers) add(left, right, t0);
    yield { left, right, done: (t0 + n) / total };
  }
}

export function render(recipe, maxSeconds) {
  const parts = [...blocks(recipe, maxSeconds)];
  const n = parts.reduce((a, b) => a + b.left.length, 0);
  const left = new Float64Array(n), right = new Float64Array(n);
  let at = 0;
  for (const b of parts) { left.set(b.left, at); right.set(b.right, at); at += b.left.length; }
  return { left, right, sampleRate: normalize(recipe).sample_rate };
}

const pcm = (x) => Math.min(32767, Math.max(-32768, Math.floor(x * 32767 + 0.5 + 1e-6)));

function fillPcm(view, at, b) {
  for (let i = 0; i < b.left.length; i++, at += 4) {
    view.setInt16(at, pcm(b.left[i]), true);
    view.setInt16(at + 2, pcm(b.right[i]), true);
  }
  return at;
}

export async function fingerprint(recipe) {
  const parts = [...blocks(recipe, FINGERPRINT_S)];
  const view = new DataView(new ArrayBuffer(4 * parts.reduce((a, b) => a + b.left.length, 0)));
  let at = 0;
  for (const b of parts) at = fillPcm(view, at, b);
  return sha256(view.buffer);
}

export async function wav(recipe, onProgress, maxSeconds = Infinity) {
  const r = normalize(recipe);
  const n = half(Math.min(maxSeconds, r.duration_s) * r.sample_rate), data = n * 4;
  let text = `stimbank:${await recipeId(r)}\0`;
  if (text.length % 2) text += "\0";
  const tail = 20 + text.length;
  const view = new DataView(new ArrayBuffer(44 + data + tail));
  const str = (at, s) => { for (let i = 0; i < s.length; i++) view.setUint8(at + i, s.charCodeAt(i)); };
  const u32 = (at, v) => view.setUint32(at, v, true), u16 = (at, v) => view.setUint16(at, v, true);
  str(0, "RIFF"); u32(4, 36 + data + tail); str(8, "WAVEfmt "); u32(16, 16); u16(20, 1); u16(22, 2);
  u32(24, r.sample_rate); u32(28, r.sample_rate * 4); u16(32, 4); u16(34, 16); str(36, "data"); u32(40, data);
  let at = 44;
  for (const b of blocks(r, maxSeconds)) { at = fillPcm(view, at, b); if (onProgress) onProgress(b.done); }
  str(at, "LIST"); u32(at + 4, tail - 8); str(at + 8, "INFOICMT"); u32(at + 16, text.length); str(at + 20, text);
  return view.buffer;
}

export function applicable(r) {
  const need = new Set(["duration", "ramps", "level", "level_weighting", "transducer", "schedule", "sample_rate"]);
  for (const s of r.layers) {
    need.add({ tone: "frequency", noise: "noise_spectrum", clicks: "pulse_width" }[s.type]);
    if (s.type === "clicks" || s.repeat) need.add("repetition_rate");
    if (s.am) need.add("modulation");
    if (s.channel !== "both") need.add("ear_assignment");
  }
  return Object.keys(ITEMS).filter((k) => need.has(k));
}

export const ITEMS = {
  duration: "Duration", frequency: "Tone frequency", ear_assignment: "Which ear gets what",
  noise_spectrum: "Noise spectrum", pulse_width: "Click width", repetition_rate: "Repetition rate",
  modulation: "Modulation rate and depth", ramps: "Onset and offset ramps", level: "Presentation level",
  level_weighting: "Level weighting or reference", transducer: "Headphones or speaker",
  schedule: "Trial or exposure schedule", sample_rate: "Sample rate",
};
