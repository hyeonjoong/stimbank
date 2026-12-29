import { wav, fingerprint } from "./engine.js";

self.onmessage = async ({ data }) => {
  try {
    if (data.job === "wav") {
      let last = 0;
      const buffer = await wav(data.recipe, (p) => { if (p - last > 0.02) { last = p; self.postMessage({ progress: p }); } });
      self.postMessage({ result: buffer }, [buffer]);
    } else {
      self.postMessage({ result: await fingerprint(data.recipe) });
    }
  } catch (e) {
    self.postMessage({ error: e.message });
  }
};
