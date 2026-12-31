// map_same.js FOLDER - what tools/map/map.c (as web/map-wasm.js has it) makes of the height maps, the Pi's and this tablet's own, and of the sea floor's tiles, against
// what it takes the place of: map.js's decodeTile(), and the pictures map_packs.py has made of the tiles in the folder (test_map.py).
"use strict";
const fs = require("fs"), path = require("path"), PI = path.join(__dirname, "..", "tropo-pi", "pi");
const M = require(path.join(PI, "map.js")), W = require(path.join(__dirname, "..", "app", "src", "main", "python", "tropotab", "web", "map-wasm.js"));
const C = new WebAssembly.Instance(new WebAssembly.Module(Buffer.from(W, "base64"))).exports, dir = process.argv[2];
let top = C.heap() + 15 & ~15;
const room = n => { const p = top; top = p + n + 15 & ~15; const more = Math.ceil((top - C.memory.buffer.byteLength) / 65536); if (more > 0) C.memory.grow(more); return p; };
const out = { heights: 0, heights_off: 0, tiles: 0, tiles_off: [], damaged: 0, c_ms: 0, js_ms: 0 };
const ms = f => { const t = process.hrtime.bigint(), r = f(); return [r, Number(process.hrtime.bigint() - t) / 1e6]; };

for (const file of [path.join(PI, "maps", "north-island.topo"), path.join(__dirname, "..", "app", "src", "main", "assets", "heights.topo")]) {
  const t = fs.readFileSync(file), T = new M.lib.Topo(t.buffer.slice(t.byteOffset, t.byteOffset + t.length)), p = room(t.length);
  new Uint8Array(C.memory.buffer).set(t, p);
  if (!C.topo(p, t.length)) throw new Error("the height map isn't one to it");
  for (let by = 0; by < T.by; by += 3) for (let bx = 0; bx < T.bx; bx += 2) {
    const blk = T.block(bx, by);
    for (let i = -1; i < 9; i++) {
      const [h, a] = ms(() => T.tile(blk, i)), [q, b] = ms(() => C.heights(bx, by, i));
      out.js_ms += a; out.c_ms += b;
      if (!h !== !q) out.heights_off++;
      if (!h || !q) continue;
      out.heights++;
      const g = new Uint16Array(C.memory.buffer, q, h.length);
      if (h.some((v, k) => v !== g[k])) out.heights_off++;
    }
  }
}

const j = JSON.parse(fs.readFileSync(path.join(dir, "jobs.json"))), raw = room(300000);
const colours = o => {                  // as web/map-worker.js writes them
  const q = C.other(), v = new DataView(C.memory.buffer);
  v.setInt32(q, o ? o.map.length : 0, true);
  if (!o) return;
  o.map.forEach(([c, rgb], i) => { v.setUint16(q + 4 + 2 * i, c, true); rgb.forEach((x, k) => v.setUint8(q + 516 + 3 * i + k, x)); });
  [...o.sea, ...o.land].forEach((x, i) => v.setUint8(q + 1284 + i, x));
};
for (const [name, how] of j.jobs) {
  const b = fs.readFileSync(path.join(dir, name + ".raw")), want = fs.readFileSync(path.join(dir, name + ".rgb"));
  colours(how === "plain" ? null : j.colours);
  new Uint8Array(C.memory.buffer).set(b, raw);
  const ok = C.sea(raw, b.length, how === "dark" ? 1 : 0), got = new Uint8Array(C.memory.buffer, C.out(), 262144);
  out.tiles++;
  let off = ok ? 0 : 65536;
  for (let i = 0; ok && i < 65536; i++) if (got[4 * i] !== want[3 * i] || got[4 * i + 1] !== want[3 * i + 1] || got[4 * i + 2] !== want[3 * i + 2]) off++;
  if (off) out.tiles_off.push([name, how, off]);
  // cut short, or with a bit turned over: refused, or at least it comes back
  for (const n of [0, 1, 5, b.length >> 1, b.length - 5]) if (n < b.length - 4 && C.sea(raw, n, 0)) out.damaged++;
  for (let k = 0; k < 40; k++) { const at = raw + 40 + (k * 7919) % Math.max(1, b.length - 40), m = new Uint8Array(C.memory.buffer); m[at] ^= 1 << k % 8; C.sea(raw, b.length, 0); m[at] ^= 1 << k % 8; }
}
console.log(JSON.stringify(out));
