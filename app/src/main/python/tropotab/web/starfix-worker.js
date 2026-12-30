// starfix-worker.js - the stars in a photo found and named beside the page (More > Star fix), which goes on leading its user meanwhile: web/starfix.js has the sums.
// Asked { id, stars } once, then { id, url (what the look saw) or dots, W, H, frames, ms, guess, limit }; answers { id, ... } or { id, error }
"use strict";
importScripts("/starfix.js");
let turn = Promise.resolve();
self.onmessage = e => { const m = e.data; turn = turn.then(async () => {
  try {
    if (m.url) { const r = await fetch(m.url); if (!r.ok) throw new Error("The photo is gone"); m.raw = new Uint16Array(await r.arrayBuffer()); if (m.raw.length !== m.W * m.H) throw new Error("The photo came in part"); }
    const a = self.StarFix.work(m); if (a.sol) { delete a.sol.stars; }
    self.postMessage({ id: m.id, ...a });
  } catch (x) { self.postMessage({ id: m.id, error: String(x && x.message || x) }); }
}); };
