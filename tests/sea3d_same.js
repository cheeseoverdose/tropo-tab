// sea3d_same.js - the two ways a square of the 3D sea floor is read (web/sea3d-reader.js): in JavaScript, and in C
// (tools/sea3d/reader.c, as web/sea3d-wasm.js has it). Both read the squares in a folder, and how far apart they come out is
// printed as JSON, with how long each took. test_page.py asks; by hand, on the real map's:
//
//   node tests/sea3d_same.js FOLDER [every so many of them]
"use strict";
const fs = require("fs"), path = require("path");
const TOP = path.dirname(__dirname), WEB = path.join(TOP, "app", "src", "main", "python", "tropotab", "web");
const script = (text, more = {}) => {
  const m = { exports: {} };
  new Function("module", ...Object.keys(more), text)(m, ...Object.values(more));
  return m.exports;
};
const [, , folder, every = 1] = process.argv, S = 525, N = S * S;
const reader = script(fs.readFileSync(path.join(TOP, "tropo-pi", "pi", "sea3d", "reader.js"), "utf8")
  .replace("return { bytes, heights };", "return { bytes, heights, even, leans };"));
const light = script(fs.readFileSync(path.join(WEB, "sea3d-reader.js"), "utf8").replace(/^if \(typeof document.*importScripts.*$/m, ""),
  { SquareReader: reader });
const half = h => (h & 0x8000 ? -1 : 1) * (h >> 10 & 31 ? (1 + (h & 1023) / 1024) * 2 ** ((h >> 10 & 31) - 15) : 0);
const signed = b => b << 24 >> 24;
(async () => {
  const c = await light.quick(script(fs.readFileSync(path.join(WEB, "sea3d-wasm.js"), "utf8")));
  if (!c) throw new Error("this node can't run it");
  const out = { squares: 0, cells: 0, c_ms: 0, js_ms: 0, worst: {}, off: {} };
  const note = (what, d, limit = 0) => {
    out.worst[what] = Math.max(out.worst[what] || 0, d);
    out.off[what] = (out.off[what] || 0) + (d > limit ? 1 : 0);
  };
  const files = fs.readdirSync(folder).filter(f => f.endsWith(".png")).sort().filter((_, i) => i % every === 0);
  for (const f of files) {
    const b = fs.readFileSync(path.join(folder, f)), buf = b.buffer.slice(b.byteOffset, b.byteOffset + b.length);
    const level = parseInt(f, 10), step = level < 3 ? 0.01 : level < 6 ? 0.02 : 0.1, zero = level < 3 ? 299 : level < 6 ? 600 : 3000;
    let t = performance.now();
    const p = c.read(await light.rows(buf), level, step, zero);
    out.c_ms += performance.now() - t;
    t = performance.now();
    const q = light.light(reader.heights(await reader.bytes(buf), level, step, zero), level, step, zero);
    out.js_ms += performance.now() - t;
    for (const k of ["h", "k", "even", "lean", "low", "high", "holes"]) {
      if (p[k].length !== q[k].length) throw new Error(k + " is another length");
      for (let i = 0; i < p[k].length; i++) note(k, Math.abs(p[k][i] - q[k][i]));
    }
    note("base", Math.abs(p.base - q.base));
    for (let i = 0; i < 16; i++) note("strays", Math.abs(p.off[i] - q.off[i]) / Math.max(1, q.off[i]), 0.02);
    for (let i = 0; i < N; i++) if (p.even[i] === q.even[i]) note("tall", Math.abs(half(p.tall[i]) - q.tall[i]) / Math.max(1, Math.abs(q.tall[i])), 0.0007);
    for (let i = 0; i < p.mesh.length; i += 2) {
      note("corner", Math.abs(p.mesh[i] - q.mesh[i]));
      const a = p.mesh[i + 1], z = q.mesh[i + 1];
      note("slope", Math.max(Math.abs(signed(a) - signed(z)), Math.abs(signed(a >> 8) - signed(z >> 8))));
    }
    const again = c.again(p.h, p.k, level, step, zero);
    for (const k of ["even", "lean"]) for (let i = 0; i < p[k].length; i++) note("again", Math.abs(again[k][i] - p[k][i]));
    out.squares++;
    out.cells += N;
  }
  out.c_ms /= out.squares;
  out.js_ms /= out.squares;
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
