// sea3d_same.js - the two ways a square of the 3D sea floor is read (web/sea3d-reader.js): in JavaScript, and in C
// (tools/sea3d/reader.c, as web/sea3d-wasm.js has it). Both read the squares in a folder, and how far apart they come out is
// printed as JSON, with how long each took: as they are, with made-up buildings and trees on them, both or one of the two, without the laser's ground, and as
// if their cells were half a metre wide. test_page.py asks; by hand, on the real map's:
//
//   node tests/sea3d_same.js FOLDER [every so many of them]
"use strict";
const fs = require("fs"), path = require("path"), zlib = require("zlib");
const TOP = path.dirname(__dirname), WEB = path.join(TOP, "app", "src", "main", "python", "tropotab", "web");
const script = (text, more = {}) => {
  const m = { exports: {} };
  new Function("module", ...Object.keys(more), text)(m, ...Object.values(more));
  return m.exports;
};
const [, , folder, every = 1] = process.argv, S = 525, N = S * S;
const reader = script(fs.readFileSync(path.join(TOP, "tropo-pi", "pi", "sea3d", "reader.js"), "utf8")
  .replace("return { bytes, heights };", "return { bytes, heights, even, leans, parts };"));
const light = script(fs.readFileSync(path.join(WEB, "sea3d-reader.js"), "utf8").replace(/^if \(typeof document.*importScripts.*$/m, ""),
  { SquareReader: reader });
const half = h => (h & 0x8000 ? -1 : 1) * (h >> 10 & 31 ? (1 + (h & 1023) / 1024) * 2 ** ((h >> 10 & 31) - 15) : 0);
const signed = b => b << 24 >> 24;
// The same file with something standing on every other piece of it, 13 cells wide and as high as its number says; and with what each is: a tree, a building, or a roof
// with a tree over it. In rows as a PNG has them, each by another of its filters
const tops = (x, y) => (x + y * 3) % 26 < 13 && y % 40 > 6 ? (x * 7 + (y >> 4) * 31) % 256 : 0, kinds = (x, y) => tops(x, y) ? (y >> 3) % 3 === 2 ? 40 : (y >> 3) % 3 : 0;
function chunk(name, at) {
  const rows = Buffer.alloc(S * (S + 1));
  for (let y = 0; y < S; y++) {
    const f = y % 5;
    rows[y * (S + 1)] = f;
    for (let x = 0; x < S; x++) {
      const l = x ? at(x - 1, y) : 0, t = y ? at(x, y - 1) : 0, c = x && y ? at(x - 1, y - 1) : 0, q = l + t - c;
      const d = Math.abs(q - l), e = Math.abs(q - t), g = Math.abs(q - c);
      rows[y * (S + 1) + 1 + x] = at(x, y) - [0, l, t, (l + t) >> 1, d <= e && d <= g ? l : e <= g ? t : c][f];
    }
  }
  const data = zlib.deflateSync(rows), head = Buffer.alloc(8);
  head.writeUInt32BE(data.length);
  head.write(name, 4, "latin1");
  return Buffer.concat([head, data, Buffer.alloc(4)]);
}
const built = b => Buffer.concat([b.subarray(0, b.length - 12), chunk("abVe", tops), chunk("whAt", kinds), b.subarray(b.length - 12)]);
// What the map has every 32 m round a square, made up: a few hills
const wide = s => {
  const w = Math.ceil(525 * s) + 6;
  return { h: Float32Array.from({ length: w * w }, (_, i) => 60 + 25 * Math.sin(i % w / 2) * Math.cos(Math.floor(i / w) / 3)), w, x: 1.3, y: 1.6, s };
};
(async () => {
  const c = await light.quick(script(fs.readFileSync(path.join(WEB, "sea3d-wasm.js"), "utf8")));
  if (!c) throw new Error("this node can't run it");
  const out = { squares: 0, cells: 0, c_ms: 0, js_ms: 0, worst: {}, off: {} };
  const note = (what, d, limit = 0) => {
    out.worst[what] = Math.max(out.worst[what] || 0, d);
    out.off[what] = (out.off[what] || 0) + (d > limit ? 1 : 0);
  };
  const files = fs.readdirSync(folder).filter(f => f.endsWith(".png")).sort().filter((_, i) => i % every === 0);
  for (const f of files) for (const [times, show, as, half_] of [[0, 3, null, 0], [0.5, 3, null, 0], [0.5, 2, null, 0], [0.5, 1, wide(1 / 32), 0], [0.5, 3, null, 1]]) {
    const own = fs.readFileSync(path.join(folder, f)), b = times ? built(own) : own, buf = b.buffer.slice(b.byteOffset, b.byteOffset + b.length);
    const own_ = parseInt(f, 10), step = own_ < 3 ? 0.01 : own_ < 6 ? 0.02 : 0.1, zero = own_ < 3 ? 299 : own_ < 6 ? 600 : 3000, level = half_ ? -1 : own_;
    let t = performance.now();
    const p = c.read(await light.rows(buf, times > 0), level, step, zero, times, show, as);
    out.c_ms += performance.now() - t;
    t = performance.now();
    const q = light.slow(await light.rows(buf, times > 0), level, step, zero, times, show, as);
    out.js_ms += performance.now() - t;
    if (!times) { // (and as the Pi's own reader has it)
      const r = light.light(reader.heights(await reader.bytes(buf), level, step, zero), level, step, zero);
      for (const k of ["h", "k", "even", "lean"]) for (let i = 0; i < q[k].length; i++) note("the Pi's", Math.abs(r[k][i] - q[k][i]));
    }
    if (!!p.up !== times > 0 || !!q.up !== times > 0) throw new Error("what stands on it is lost");
    if (times) { // (what shows of it, cell by cell, and which of that is a tree)
      for (let i = 0; i < N; i++) {
        const top = tops(i % S, Math.floor(i / S)), w = kinds(i % S, Math.floor(i / S)), want = show === 3 ? top : show === 2 ? (w === 1 ? top : w) : w === 1 ? 0 : top;
        if (p.up[i] !== want || (p.trees[i >> 3] >> (i & 7) & 1) !== (want && (show & 1) && w !== 1 ? 1 : 0)) throw new Error("not what was to show, " + show + ": cell " + i + " is " + p.up[i] + " and not " + want);
      }
    }
    for (const k of times ? ["h", "k", "up", "trees", "even", "lean", "low", "high", "holes"] : ["h", "k", "even", "lean", "low", "high", "holes"]) {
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
    const again = c.again(p.h, p.k, p.up, p.trees, level, step, zero, times), slow = light.slowAgain(p.h, p.k, p.up, p.trees, level, step, zero, times);
    for (const k of ["even", "lean"]) for (let i = 0; i < p[k].length; i++) { note("again", Math.abs(again[k][i] - p[k][i])); note("slow again", Math.abs(slow[k][i] - p[k][i])); }
    out.squares++;
    out.cells += N;
  }
  out.c_ms /= out.squares;
  out.js_ms /= out.squares;
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
