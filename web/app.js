import { ITEMS, RecipeError, applicable, normalize, recipeId, render } from "./engine.js";

const REPO = "https://github.com/hyeonjoong/stimbank";
const main = document.getElementById("main");
const SVG = "http://www.w3.org/2000/svg";
const PREVIEW_S = 20;
// A mirror names the main site here, so it shows new entries without a rebuild.
const UPSTREAM = document.querySelector('meta[name="stimbank-upstream"]')?.content;
let index = null;
let drawn = [];

// All registry text reaches the page through text nodes, never as markup.
function h(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k in e && k !== "list") e[k] = v;
    else e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...kids.flat().filter((x) => x !== null && x !== undefined && x !== false));
  return e;
}
const s = (tag, attrs) => { const e = document.createElementNS(SVG, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); return e; };
const num = (x) => String(Number(x.toFixed(4)));
const seconds = (d) => (d < 1 ? `${num(d * 1000)} ms` : d < 120 ? `${num(d)} s` : `${num(d / 60)} min`);

async function data(path) {
  for (const base of UPSTREAM ? [UPSTREAM, ""] : [""]) {
    try {
      const res = await fetch(base + path, base ? { signal: AbortSignal.timeout(6000) } : {});
      if (res.ok) return await res.json();
    } catch { /* try the copy that ships with this page */ }
  }
  return null;
}

// Traces

function windowFor(r) {
  const max = r.duration_s, layers = r.layers;
  const beatPair = layers.filter((l) => l.type === "tone" && l.channel === "both");
  if (layers.some((l) => l.repeat || l.start_s > 0)) return max;
  if (layers.some((l) => l.am)) return Math.min(max, 3 / layers.find((l) => l.am).am.rate_hz);
  if (beatPair.length > 1) return Math.min(max, 3 / (Math.abs(beatPair[0].freq_hz - beatPair[1].freq_hz) || 10));
  const clicks = layers.find((l) => l.type === "clicks");
  if (clicks) return Math.min(max, 6 / clicks.rate_hz);
  const tone = layers.find((l) => l.type === "tone");
  if (tone) return Math.min(max, max < 0.5 ? max : 8 / tone.freq_hz);
  return Math.min(max, 0.12);
}

function traces(recipe) {
  const r = normalize(recipe), span = windowFor(r);
  // Look past the onset ramp when the sound is long enough to have a steady part.
  const skip = r.duration_s > 2 && span < 1 ? Math.min(1, r.duration_s - span) : 0;
  const { left, right } = render(r, skip + span);
  const at = Math.floor(skip * r.sample_rate);
  return { span, left: left.subarray(at), right: right.subarray(at) };
}

function path(x, width, mid, scale) {
  const n = x.length;
  let d = "";
  // Taking one value range per pixel would draw beats that are not in the sound,
  // so short windows are drawn sample by sample.
  if (n <= 24000) {
    for (let i = 0; i < n; i++) d += `${i ? "L" : "M"}${((i / Math.max(1, n - 1)) * width).toFixed(1)} ${(mid - x[i] * scale).toFixed(1)}`;
    return d;
  }
  for (let c = 0; c < width; c++) {
    let lo = Infinity, hi = -Infinity;
    for (let i = Math.floor((c / width) * n); i < Math.floor(((c + 1) / width) * n); i++) { if (x[i] < lo) lo = x[i]; if (x[i] > hi) hi = x[i]; }
    d += `${c ? "L" : "M"}${c} ${(mid - hi * scale).toFixed(1)}L${c} ${(mid - lo * scale + 0.5).toFixed(1)}`;
  }
  return d;
}

function peakOf(...xs) { let p = 0; for (const x of xs) for (const v of x) p = Math.max(p, Math.abs(v)); return p || 1; }

function sparkline(recipe) {
  const t = traces(recipe), svg = s("svg", { viewBox: "0 0 190 52", preserveAspectRatio: "none", "aria-hidden": "true" });
  const scale = 10 / peakOf(t.left, t.right);
  [t.left, t.right].forEach((x, i) => svg.append(s("path", { d: path(x, 190, 14 + i * 24, scale), fill: "none", stroke: "currentColor", "stroke-width": 1.2, "vector-effect": "non-scaling-stroke" })));
  return svg;
}

function chart(getRecipe, caption) {
  const svg = s("svg", { class: "chart", role: "img", "aria-label": "Waveform of the left and right channel" });
  const draw = () => {
    const W = Math.max(280, svg.clientWidth), H = svg.clientHeight || 260;
    svg.replaceChildren();
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    let t;
    try { t = traces(getRecipe()); } catch { return; }
    const x0 = 46, w = W - x0, step = 14;
    let grid = "";
    for (let x = x0; x <= W; x += step) grid += `M${x + 0.5} 0V${H}`;
    for (let y = 0; y <= H; y += step) grid += `M${x0} ${y + 0.5}H${W}`;
    svg.append(s("path", { d: grid, stroke: "var(--grid)", "stroke-width": 0.6, opacity: 0.75 }));
    let bold = "";
    for (let x = x0; x <= W; x += step * 5) bold += `M${x + 0.5} 0V${H}`;
    svg.append(s("path", { d: bold, stroke: "var(--grid)", "stroke-width": 1.4 }));
    const scale = (H * 0.2) / peakOf(t.left, t.right);
    [["Left", t.left], ["Right", t.right]].forEach(([name, x], i) => {
      const mid = H * (0.26 + i * 0.48), g = s("g", { transform: `translate(${x0} 0)` });
      g.append(s("path", { d: path(x, Math.floor(w), mid, scale), fill: "none", stroke: "currentColor", "stroke-width": 1.8, "stroke-linejoin": "round" }));
      const label = s("text", { x: 0, y: mid + 5, fill: "currentColor", "font-size": 14 });
      label.textContent = name;
      svg.append(g, label);
    });
    if (caption) caption.textContent = `Showing ${seconds(Number(t.span.toPrecision(3)))} of ${seconds(normalize(getRecipe()).duration_s)}`;
  };
  const ro = new ResizeObserver(draw);
  ro.observe(svg);
  drawn.push(ro);
  svg.redraw = draw;
  return svg;
}

// Playback

const player = { ctx: null, node: null, stop() { try { this.node?.stop(); } catch { /* already stopped */ } this.node = null; } };

function transport(getRecipe, name) {
  const status = h("span", { role: "status", className: "sub" });
  const volume = h("input", { type: "range", min: 0, max: 1, step: 0.01, value: 0.25, id: "volume" });
  const play = h("button", { type: "button" }, "Play");
  let gain = null;
  const idle = () => { play.textContent = "Play"; };
  volume.addEventListener("input", () => { if (gain) gain.gain.value = volume.value ** 2; });
  play.addEventListener("click", async () => {
    if (player.node) { player.stop(); idle(); return; }
    try {
      const r = normalize(getRecipe());
      const { left, right, sampleRate } = render(r, PREVIEW_S);
      if (peakOf(left, right) > 1) throw new Error("The mix is louder than full scale. Lower the gain.");
      if (player.ctx?.sampleRate !== sampleRate) { player.ctx?.close(); player.ctx = new AudioContext({ sampleRate }); }
      await player.ctx.resume();
      const buf = player.ctx.createBuffer(2, left.length, sampleRate);
      const cut = r.duration_s > PREVIEW_S, fade = Math.floor(sampleRate * 0.02);
      [left, right].forEach((x, c) => {
        const d = Float32Array.from(x);
        if (cut) for (let i = 0; i < fade; i++) d[d.length - 1 - i] *= i / fade;
        buf.copyToChannel(d, c);
      });
      const node = player.ctx.createBufferSource();
      gain = player.ctx.createGain();
      gain.gain.value = volume.value ** 2;
      node.buffer = buf;
      node.connect(gain).connect(player.ctx.destination);
      node.onended = () => { if (player.node === node) { player.node = null; idle(); } };
      player.node = node;
      node.start();
      play.textContent = "Stop";
      status.textContent = cut ? `Playing the first ${PREVIEW_S} s` : "";
    } catch (e) { status.textContent = e.message; }
  });
  const save = h("button", { type: "button", className: "plain" }, "Download WAV");
  save.addEventListener("click", async () => {
    save.disabled = true;
    try {
      const buffer = await work("wav", normalize(getRecipe()), (p) => { status.textContent = `Rendering ${Math.round(p * 100)}%`; });
      download(new Blob([buffer], { type: "audio/wav" }), `${name() || "stimulus"}.wav`);
      status.textContent = "Saved. The file carries no sound pressure: set the level with a meter.";
    } catch (e) { status.textContent = e.message; }
    save.disabled = false;
  });
  return h("div", { className: "controls" }, play, save, h("label", {}, "Preview volume", volume), status);
}

function work(job, recipe, onProgress) {
  return new Promise((ok, fail) => {
    const w = new Worker(new URL("./worker.js", import.meta.url), { type: "module" });
    w.onerror = (e) => { w.terminate(); fail(new Error(e.message || "The renderer could not start.")); };
    w.onmessage = ({ data }) => {
      if (data.progress !== undefined) { onProgress?.(data.progress); return; }
      w.terminate();
      if (data.error) fail(new Error(data.error)); else ok(data.result);
    };
    w.postMessage({ job, recipe });
  });
}

function download(blob, name) {
  const a = h("a", { href: URL.createObjectURL(blob), download: name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}

function copyBlock(text, label = "Copy") {
  const b = h("button", { type: "button", className: "plain" }, label);
  b.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(text); b.textContent = "Copied"; } catch { b.textContent = "Select the text to copy"; }
    setTimeout(() => { b.textContent = label; }, 1600);
  });
  return b;
}

// Registry

function reportBar(sum) {
  const bar = h("span", { className: "bar", "aria-hidden": "true" });
  for (const k of ["reported", "partial", "not_found"]) for (let i = 0; i < sum[k]; i++) bar.append(h("i", { className: k }));
  return bar;
}

function registryView() {
  const entries = index.entries;
  const hero = entries.find((e) => e.id === "orozco-perez-2020-monaural-7hz") || entries[0];
  const caption = h("span", { className: "sub" });
  const counts = new Map();
  entries.forEach((e) => e.tags.forEach((t) => counts.set(t, (counts.get(t) || 0) + 1)));
  const tags = [...counts].filter(([, n]) => n > 1).sort((a, b) => b[1] - a[1]).slice(0, 10).map(([t]) => t);
  const list = h("ul", { className: "rows" }), count = h("p", { role: "status", className: "sub" });
  const q = h("input", { type: "search", id: "q", placeholder: "Try pink noise, 40 Hz, or an author", autocomplete: "off" });
  let tag = null;
  const rows = entries.map((e) => {
    const sum = e.reporting_summary, src = e.source;
    const hay = [e.id, e.title, e.summary, e.recipe_id, src?.authors, src?.year, src?.doi, ...e.tags].join(" ").toLowerCase();
    const li = h("li", {}, h("a", { className: "row", href: `#/s/${e.id}` },
      sparkline(e.recipe),
      h("span", {}, h("span", { className: "name" }, e.title), h("span", { className: "sub" }, src ? `${src.authors} (${src.year}), ${src.venue}` : "Reference signal")),
      sum.applicable ? h("span", {}, reportBar(sum), h("span", { className: "sub" }, `${sum.reported} of ${sum.applicable} details reported`)) : h("span", { className: "sub" }, "For setting up playback"),
      h("span", { className: "sub len" }, seconds(e.duration_s))));
    return { e, hay, li };
  });
  const show = () => {
    const words = q.value.toLowerCase().split(/\s+/).filter(Boolean);
    const hit = rows.filter((r) => words.every((w) => r.hay.includes(w)) && (!tag || r.e.tags.includes(tag)));
    list.replaceChildren(...hit.map((r) => r.li));
    count.textContent = hit.length ? `${hit.length} of ${rows.length} sounds` : "No sound matches. Clear the search, or add it in the Studio.";
  };
  q.addEventListener("input", show);
  const chips = h("ul", { className: "tags", "aria-label": "Filter by tag" }, tags.map((t) => {
    const b = h("button", { type: "button", "aria-pressed": "false" }, t);
    b.addEventListener("click", () => {
      tag = tag === t ? null : t;
      chips.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", String(x === b && tag === t)));
      show();
    });
    return h("li", {}, b);
  }));
  show();
  return [
    h("div", { className: "band paper" }, h("div", { className: "wrap" },
      h("h1", {}, "The sounds behind the studies, ready to play again"),
      h("p", { className: "lead" }, "Each entry is a short recipe for a sound used in research. Anyone can hear it, download the same samples, and see what the paper left out."),
      chart(() => hero.recipe, caption),
      h("p", { className: "caption" }, h("a", { href: `#/s/${hero.id}` }, hero.title), caption),
      transport(() => hero.recipe, () => hero.id))),
    h("div", { className: "band" }, h("div", { className: "wrap" },
      h("div", { className: "filters" }, h("label", {}, "Search the registry", q), h("a", { className: "btn", href: "#/new" }, "Add a sound")),
      chips, count, list)),
  ];
}

async function entryView(id) {
  const d = await data(`api/v1/entries/${encodeURIComponent(id)}.json`);
  if (!d) throw new Error(`The entry ${id} could not be loaded. Check the name or try again.`);
  const e = d.entry, src = e.source, p = e.presentation || {};
  document.title = `${e.title} | stimbank`;
  const caption = h("span", { className: "sub" });
  const dichotic = normalize(e.recipe).layers.some((l) => l.channel !== "both");
  const verify = h("button", { type: "button", className: "plain" }, "Check in this browser"), verdict = h("p", { role: "status" });
  verify.addEventListener("click", async () => {
    verify.disabled = true; verdict.textContent = "Rendering ten seconds of sound.";
    try {
      const got = await work("fingerprint", e.recipe);
      verdict.textContent = got === d.fingerprint ? "Identical: your browser made exactly the same samples as the reference." : "Different: your browser rounded some samples differently. Please report your browser version on GitHub.";
      verdict.className = got === d.fingerprint ? "pass" : "fail";
    } catch (err) { verdict.textContent = err.message; }
    verify.disabled = false;
  });
  const json = JSON.stringify(e.recipe, null, 2);
  const cli = `stimbank render ${e.id}\nstimbank verify ${e.id} my-file.wav`;
  const facts = [["Level", p.level && `${num(p.level.value)} ${p.level.unit}`], ["Played through", p.transducer], ["Schedule", p.schedule]].filter(([, v]) => v);
  return [
    h("div", { className: "band paper" }, h("div", { className: "wrap" },
      h("h1", {}, e.title), h("p", { className: "lead" }, e.summary),
      chart(() => e.recipe, caption), h("p", { className: "caption" }, caption, dichotic && h("span", {}, "Use headphones: each ear gets its own sound.")),
      transport(() => e.recipe, () => e.id))),
    h("div", { className: "band" }, h("div", { className: "wrap split" },
      h("div", {},
        src && h("section", {}, h("h2", {}, "Source"),
          h("p", {}, `${src.authors} (${src.year}). ${src.title}. ${src.venue}. `, h("a", { href: `https://doi.org/${encodeURI(src.doi)}` }, src.doi)),
          h("p", { className: "sub" }, e.origin === "reconstruction" ? "Rebuilt from the published text by the registry, not supplied by the authors." : "Supplied by the authors.")),
        facts.length > 0 && h("section", {}, h("h2", {}, "How it was played"), h("table", {}, facts.map(([k, v]) => h("tr", {}, h("th", { scope: "row" }, k), h("td", {}, v))))),
        e.reporting && h("section", {}, h("h2", {}, `The paper reports ${d.reporting_summary.reported} of ${d.reporting_summary.applicable} details`),
          h("table", {}, Object.entries(e.reporting).map(([k, v]) => h("tr", {}, h("td", {}, ITEMS[k] || k, v.note && h("span", { className: "sub" }, v.note)), h("td", { className: v.status }, { reported: "Reported", partial: "Partly", not_found: "Not found" }[v.status]))))),
        e.notes?.length > 0 && h("section", {}, h("h2", {}, "Notes"), e.notes.map((n) => h("p", {}, n)))),
      h("div", {},
        h("section", {}, h("h2", {}, "Measured from the audio"),
          h("table", {}, h("tr", {}, ["Property", "Expected", "Measured"].map((t) => h("th", { scope: "col" }, t))),
            d.claims.map((c) => h("tr", {}, h("td", {}, metricName(c.metric)), h("td", {}, num(c.value)), h("td", { className: c.pass ? "pass" : "fail" }, num(c.measured)))))),
        h("section", {}, h("h2", {}, "Identity"),
          h("p", {}, "Recipe ", h("code", {}, d.recipe_id)),
          d.same_sound.length > 0 && h("p", {}, "The same sound also appears in: ", d.same_sound.flatMap((i, n) => [n ? ", " : "", h("a", { href: `#/s/${i}` }, i)])),
          verify, verdict),
        h("section", {}, h("h2", {}, "Methods paragraph"), h("p", { className: "sub" }, "Describes this recipe as the study used it. Change the level, headphones and schedule to match your own setup."), h("div", { className: "block" }, h("p", {}, d.methods), copyBlock(d.methods))),
        h("section", {}, h("h2", {}, "Command line"), h("div", { className: "block" }, h("pre", {}, cli), copyBlock(cli))),
        h("section", {}, h("h2", {}, "Recipe"), h("div", { className: "block" }, h("pre", {}, json), copyBlock(json), " ", h("a", { className: "btn plain", style: "min-height:36px;font-size:14px;padding:0 12px", href: `#/new?from=${e.id}` }, "Open in Studio")))))),
  ];
}

function metricName(m) {
  const [ch, key] = m.includes(".") ? m.split(".") : ["", m];
  const names = { duration_s: "Duration, s", binaural_beat_hz: "Difference between ears, Hz", freq_hz: "frequency, Hz", slope_db_oct: "spectral slope, dB per octave", event_count: "number of events", event_ms: "event length, ms", event_rate_hz: "event rate, Hz", envelope_hz: "envelope rate, Hz", envelope_depth: "envelope depth", rms_dbfs: "RMS, dBFS", peak_dbfs: "peak, dBFS" };
  return (ch ? `${ch === "left" ? "Left" : "Right"} ` : "") + (names[key] || key);
}

// Studio

const START = { sample_rate: 48000, duration_s: 10, seed: 1, layers: [{ type: "tone", channel: "left", freq_hz: 250, gain_dbfs: -20, attack_ms: 50, release_ms: 50 }, { type: "tone", channel: "right", freq_hz: 256, gain_dbfs: -20, attack_ms: 50, release_ms: 50 }] };
const DEFAULTS = {
  tone: { type: "tone", channel: "both", freq_hz: 440, gain_dbfs: -20, attack_ms: 20, release_ms: 20 },
  noise: { type: "noise", channel: "both", color: "pink", gain_dbfs: -26, attack_ms: 20, release_ms: 20 },
  clicks: { type: "clicks", channel: "both", rate_hz: 40, width_ms: 1, gain_dbfs: -12 },
};

function studioView(from) {
  let recipe = structuredClone(from?.recipe || START);
  const meta = from ? {} : { origin: "author" };
  const reporting = {};
  const errors = h("p", { className: "errors", role: "status" }), rid = h("code", {}), caption = h("span", { className: "sub" });
  const layersBox = h("div"), reportBox = h("div", { className: "grid" }), out = h("pre");
  const graph = chart(() => recipe, caption);
  let timer = 0;

  const field = (label, input) => h("label", {}, label, input);
  const number = (obj, key, label, props = {}) => {
    const i = h("input", { type: "number", step: "any", value: obj[key] ?? "", ...props });
    i.addEventListener("input", () => { if (i.value === "") delete obj[key]; else obj[key] = Number(i.value); changed(); });
    return field(label, i);
  };
  const pick = (obj, key, label, options, after, wide) => {
    const i = h("select", {}, options.map((o) => { const [v, t] = Array.isArray(o) ? o : [o, o]; return h("option", { value: v, selected: String(obj[key] ?? "") === String(v) }, t); }));
    i.addEventListener("change", () => { obj[key] = typeof obj[key] === "number" ? Number(i.value) : i.value; after?.(); changed(); });
    const f = field(label, i);
    if (wide) f.className = "wide";
    return f;
  };
  const text = (key, label, props = {}) => {
    const i = h(props.long ? "textarea" : "input", { value: meta[key] || "", id: `m-${key}`, placeholder: props.placeholder });
    i.addEventListener("input", () => { meta[key] = i.value.trim(); changed(); });
    const f = field(label, i);
    if (props.wide || props.long) f.className = "wide";
    return f;
  };

  function layerForm(l, i) {
    const own = { tone: () => [number(l, "freq_hz", "Frequency, Hz")], noise: () => [pick(l, "color", "Colour", ["white", "pink", "brown"])], clicks: () => [number(l, "rate_hz", "Clicks per second"), number(l, "width_ms", "Click width, ms"), pick(l, "polarity", "Polarity", ["positive", "alternating"])] };
    const toggle = (key, label, init) => {
      const box = h("input", { type: "checkbox", checked: !!l[key], style: "width:22px;min-height:22px;margin:0" });
      box.addEventListener("change", () => { if (box.checked) l[key] = { ...init }; else delete l[key]; drawLayers(); changed(); });
      return h("label", { style: "display:flex;gap:8px;align-items:center;min-height:44px" }, box, label);
    };
    const remove = h("button", { type: "button", className: "plain", disabled: recipe.layers.length < 2, onclick: () => { recipe.layers.splice(i, 1); drawLayers(); changed(); } }, "Remove");
    return h("fieldset", {}, h("legend", {}, `Layer ${i + 1}: ${l.type}`), h("div", { className: "grid" },
      own[l.type](), pick(l, "channel", "Ear", [["both", "Both"], ["left", "Left"], ["right", "Right"]]),
      number(l, "gain_dbfs", l.type === "noise" ? "RMS gain, dBFS" : "Peak gain, dBFS"),
      number(l, "attack_ms", "Onset ramp, ms"), number(l, "release_ms", "Offset ramp, ms"),
      l.type !== "clicks" && toggle("repeat", "Repeat as bursts", { period_ms: 1000, event_ms: 200 }),
      l.repeat && [number(l.repeat, "event_ms", "Burst length, ms"), number(l.repeat, "period_ms", "Burst every, ms")],
      toggle("am", "Modulate loudness", { rate_hz: 10, depth: 1, shape: "sine" }),
      l.am && [number(l.am, "rate_hz", "Modulation, Hz"), number(l.am, "depth", "Depth, 0 to 1"), pick(l.am, "shape", "Shape", ["sine", "square"])],
      remove));
  }
  function drawLayers() { layersBox.replaceChildren(...recipe.layers.map(layerForm)); }

  function drawReport(items) {
    if (reportBox.dataset.items === items.join()) return;
    reportBox.dataset.items = items.join();
    reportBox.replaceChildren(...items.flatMap((k) => {
      reporting[k] ??= { status: "reported" };
      const note = h("input", { value: reporting[k].note || "", placeholder: "What was assumed or left open", "aria-label": `${ITEMS[k]} note` });
      note.addEventListener("input", () => { if (note.value.trim()) reporting[k].note = note.value.trim(); else delete reporting[k].note; changed(); });
      return [h("div", {}, pick(reporting[k], "status", ITEMS[k], [["reported", "Reported"], ["partial", "Partly"], ["not_found", "Not found"]]), note)];
    }));
  }

  function entry(r) {
    const e = { stimbank: "1", id: meta.id || "", title: meta.title || "", summary: meta.summary || "", tags: (meta.tags || "").split(",").map((t) => t.trim()).filter(Boolean), origin: meta.origin || "reconstruction" };
    if (e.origin !== "reference") e.source = { authors: meta.authors || "", year: Number(meta.year) || 0, title: meta.paper || "", venue: meta.venue || "", doi: (meta.doi || "").replace(/^https?:\/\/(dx\.)?doi\.org\//, "") };
    e.recipe = recipe;
    const p = {};
    if (meta.level) p.level = { value: Number(meta.level), unit: meta.unit || "dB SPL" };
    if (meta.transducer) p.transducer = meta.transducer;
    if (meta.schedule) p.schedule = meta.schedule;
    if (Object.keys(p).length) e.presentation = p;
    if (e.origin !== "reference") e.reporting = Object.fromEntries(applicable(r).map((k) => [k, reporting[k] || { status: "reported" }]));
    e.claims = claimsFor(r);
    e.contributors = [{ github: meta.github || "" }];
    e.license = "CC0-1.0";
    return e;
  }
  function missing(e) {
    const m = [];
    if (!/^[a-z0-9][a-z0-9-]{2,63}$/.test(e.id)) m.push("an ID of lowercase letters, digits and hyphens");
    if (e.title.length < 4) m.push("a title");
    if (e.summary.length < 10) m.push("a summary");
    if (!/^[A-Za-z0-9-]{1,39}$/.test(e.contributors[0].github)) m.push("your GitHub username");
    if (e.source) {
      for (const [k, t] of [["authors", "the authors"], ["title", "the paper title"], ["venue", "the journal"]]) if (e.source[k].length < 2) m.push(t);
      if (e.source.year < 1850) m.push("the year");
      if (!/^10\.\d{4,9}\/\S+$/.test(e.source.doi)) m.push("a DOI");
      for (const [k, v] of Object.entries(e.reporting)) if (v.status !== "reported" && !v.note) m.push(`a note for "${ITEMS[k]}"`);
    }
    return m;
  }

  const todo = h("p", { role: "status" });
  const open = h("button", { type: "button" }, "Open a pull request on GitHub");
  const save = h("button", { type: "button", className: "plain" }, "Download JSON");
  open.addEventListener("click", () => {
    const e = entry(normalize(recipe));
    const url = `${REPO}/new/main?filename=${encodeURIComponent(`registry/${e.id}.json`)}&value=${encodeURIComponent(`${JSON.stringify(e, null, 2)}\n`)}`;
    if (url.length > 7800) { todo.textContent = "This entry is too long for a link. Download the JSON and upload it to the registry folder on GitHub."; return; }
    window.open(url, "_blank", "noopener");
  });
  save.addEventListener("click", () => { const e = entry(normalize(recipe)); download(new Blob([`${JSON.stringify(e, null, 2)}\n`], { type: "application/json" }), `${e.id || "entry"}.json`); });

  function changed() { clearTimeout(timer); timer = setTimeout(update, 120); }
  async function update() {
    try {
      const r = normalize(recipe);
      errors.textContent = "";
      drawReport(applicable(r));
      const e = entry(r), m = missing(e);
      sourceBox.hidden = reportSet.hidden = e.origin === "reference";
      out.textContent = JSON.stringify(e, null, 2);
      todo.textContent = m.length ? `Before you can submit, add ${m.join(", ")}.` : "Ready. GitHub will show you the file before anything is sent.";
      open.disabled = m.length > 0; save.disabled = false;
      graph.redraw();
      rid.textContent = await recipeId(recipe);
      const twin = index.entries.find((x) => x.recipe_id === rid.textContent);
      match.replaceChildren(...(twin ? ["This sound is already registered as ", h("a", { href: `#/s/${twin.id}` }, twin.title), "."] : []));
    } catch (err) {
      errors.textContent = err instanceof RecipeError ? err.problems.join("\n") : err.message;
      open.disabled = save.disabled = true;
      rid.textContent = "";
    }
  }
  const match = h("span");
  const add = h("div", { className: "controls" }, Object.keys(DEFAULTS).map((t) => h("button", { type: "button", className: "plain", onclick: () => { recipe.layers.push(structuredClone(DEFAULTS[t])); drawLayers(); changed(); } }, `Add ${t}`)));
  const sourceBox = h("fieldset", {}, h("legend", {}, "Study"), h("div", { className: "grid" }, text("authors", "Authors", { wide: true, placeholder: "Kim A, Lee B" }), text("paper", "Paper title", { wide: true }), text("venue", "Journal"), text("year", "Year"), text("doi", "DOI", { placeholder: "10.1000/xyz" }), text("level", "Level"), pick(meta, "unit", "Unit", ["dB SPL", "dB(A)", "dB", "dB HL", "dB SL"]), text("transducer", "Headphones or speaker", { wide: true }), text("schedule", "Schedule", { wide: true, placeholder: "200 trials, 500 ms apart" })));
  const reportSet = h("fieldset", {}, h("legend", {}, "What the paper states"), reportBox);
  meta.origin ??= "reconstruction";
  drawLayers();
  queueMicrotask(update);
  return [
    h("div", { className: "band paper" }, h("div", { className: "wrap" },
      h("h1", {}, "Studio"), h("p", { className: "lead" }, from ? `Started from ${from.title}. Change anything and listen.` : "Build a sound, listen to it, and add it to the registry."),
      graph, h("p", { className: "caption" }, caption, rid, match), errors, transport(() => recipe, () => meta.id))),
    h("div", { className: "band" }, h("div", { className: "wrap split" },
      h("div", {},
        h("fieldset", {}, h("legend", {}, "Sound"), h("div", { className: "grid" }, number(recipe, "duration_s", "Duration, s"), pick(recipe, "sample_rate", "Sample rate", [[44100, "44.1 kHz"], [48000, "48 kHz"], [96000, "96 kHz"]]), number(recipe, "seed", "Noise seed"))),
        layersBox, add),
      h("div", {},
        h("h2", {}, "Add it to the registry"),
        h("fieldset", {}, h("legend", {}, "Entry"), h("div", { className: "grid" },
          pick(meta, "origin", "Where it comes from", [["author", "My own study"], ["reconstruction", "Rebuilt from a paper"], ["reference", "Reference signal"]], null, true),
          text("id", "ID", { placeholder: "kim-2026-tone-1khz" }), text("github", "Your GitHub username"),
          text("title", "Title", { wide: true }), text("summary", "Summary", { long: true }), text("tags", "Tags, separated by commas", { wide: true }))),
        sourceBox, reportSet, todo, h("div", { className: "controls" }, open, save),
        h("details", { style: "margin-top:20px" }, h("summary", {}, "Entry file"), out)))),
  ];
}

function claimsFor(r) {
  const c = [{ metric: "duration_s", value: r.duration_s, tolerance: 0.001 }];
  const steady = r.layers.filter((l) => !l.repeat && !l.am && l.duration_s >= 1);
  const only = (ear) => steady.filter((l) => l.channel === "both" || l.channel === ear);
  for (const ear of ["left", "right"]) {
    const all = r.layers.filter((l) => l.channel === "both" || l.channel === ear), mine = only(ear);
    if (all.length === 1 && mine.length === 1 && mine[0].type === "tone") c.push({ metric: `${ear}.freq_hz`, value: mine[0].freq_hz, tolerance: 0.1 });
    if (all.length === 1 && all[0].type === "clicks" && all[0].rate_hz * all[0].duration_s >= 3) c.push({ metric: `${ear}.event_rate_hz`, value: all[0].rate_hz, tolerance: Number((all[0].rate_hz * 0.005).toFixed(4)) });
    if (all.length === 1 && mine.length === 1 && mine[0].type === "noise") c.push({ metric: `${ear}.slope_db_oct`, value: { white: 0, pink: -3, brown: -6 }[mine[0].color], tolerance: 0.5 });
  }
  return c;
}

function aboutView() {
  return [
    h("div", { className: "band paper" }, h("div", { className: "wrap" }, h("h1", {}, "A recipe, not a recording"), h("p", { className: "lead" }, "Papers describe sounds in a sentence. The next lab fills the gaps by guessing. stimbank stores the full instructions, so the gaps are visible and the sound comes out the same everywhere."))),
    h("div", { className: "band" }, h("div", { className: "wrap split" },
      h("div", {},
        h("h2", {}, "What happens to an entry"),
        h("ol", { className: "steps" },
          h("li", {}, "Someone describes a sound as layers of tones, noise and clicks, by hand or in the Studio."),
          h("li", {}, "The recipe gets an ID computed from its content. Two studies that used the same sound end up with the same ID."),
          h("li", {}, "A pull request adds the file. An automatic check renders the audio and measures it without looking at the recipe. A 3 Hz beat has to show up as 3 Hz."),
          h("li", {}, "Once merged, it appears here and in the API. Python and your browser produce the same samples, down to the last bit of a 16-bit file.")),
        h("h2", {}, "What the bars mean"),
        h("p", {}, "For each study, the bar counts the details another lab would need. Filled means the paper states it, faded means partly, and empty means it was not found in the main text. Supplements were not always checked. It describes the reporting of one sound and does not grade the study.")),
      h("div", {},
        h("h2", {}, "What it cannot do"),
        h("p", {}, "A file has no loudness of its own. The level at the ear depends on headphones and volume, so set it with a sound level meter. The calibration tone in the registry is there for that."),
        h("p", {}, "Only synthetic sounds fit the current format. Music, speech and recordings do not."),
        h("p", {}, "An entry says that a sound was used. It does not say that the sound works."),
        h("h2", {}, "Use it from Python"),
        h("div", { className: "block" }, h("pre", {}, "pip install git+https://github.com/hyeonjoong/stimbank\n\nimport stimbank\nentry = stimbank.load(\"choi-2023-clicks-40hz\")\naudio = stimbank.render(entry[\"recipe\"])"))))),
  ];
}

// Routing

async function route() {
  player.stop();
  drawn.forEach((r) => r.disconnect());
  drawn = [];
  document.title = "stimbank";
  const [path, query] = location.hash.replace(/^#\/?/, "").split("?");
  if (location.hash === "#main") return;
  try {
    index ??= await data("api/v1/index.json");
    if (!index) throw new Error("The registry could not be loaded. Reload the page to try again.");
    let view;
    if (path.startsWith("s/")) view = await entryView(decodeURIComponent(path.slice(2)));
    else if (path === "new") view = studioView(index.entries.find((e) => e.id === new URLSearchParams(query).get("from")));
    else if (path === "about") view = aboutView();
    else view = registryView();
    main.replaceChildren(...view);
  } catch (e) {
    main.replaceChildren(h("div", { className: "band" }, h("div", { className: "wrap" }, h("h1", {}, "That did not load"), h("p", {}, e.message), h("a", { className: "btn", href: "#/" }, "Back to the registry"))));
  }
  document.querySelectorAll("nav a").forEach((a) => { if (a.getAttribute("href") === `#/${path === "new" || path === "about" ? path : ""}`) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); });
  window.scrollTo(0, 0);
}
// Inside a frame, other sites refuse to load, so open them in a new tab.
if (window.self !== window.top) document.addEventListener("click", (ev) => {
  const a = ev.target.closest?.("a[href^='http']");
  if (a) { a.target = "_blank"; a.rel = "noopener"; }
});
window.addEventListener("hashchange", route);
route();
