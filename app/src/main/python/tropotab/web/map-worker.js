// map-worker.js - the flat map's work, away from the page: its squares (the water, the contour lines, the lines), in C
// (tools/map/map.c), as TropoMap.render() has the browser draw them; its names, tracks and pins, by TropoMap's own hands, on a
// canvas of this worker's; and the tiles of the T-Deck's own maps, fetched several at a time and made into pictures here.
// web/map-fast.js asks, and shows what comes. Two of these run beside the page: whatever they do, the map goes on moving.
"use strict";
importScripts("/map.js", "/map-wasm.js");
const { BM, RES0, TILE, OX, OY, PACKS, readBasemap, lineClass, contourEvery, contourLook } = TropoMap.lib;

let C = null, top = 0, B = null, heights = false, rest = null, all = null;
const at = {};                          // where the lines and the rings lie in the C's memory
const bytes = () => new Uint8Array(C.memory.buffer);
// Room in the C's memory, for good
function room(n) {
  const p = top;
  top = p + n + 15 & ~15;
  const more = Math.ceil((top - C.memory.buffer.byteLength) / 65536);
  if (more > 0) C.memory.grow(more);
  return p;
}
const rgba = c => { const n = parseInt(c.slice(1), 16); return (0xff000000 | (n & 255) << 16 | n & 0xff00 | n >> 16) >>> 0; };
const get = async url => { const r = await fetch(url); if (!r.ok) throw new Error(r.status === 404 ? "the tablet has no " + url.split("/").pop() : "HTTP " + r.status); return r; };

async function begin(q) {
  C = (await WebAssembly.instantiate(Uint8Array.from(atob(MAP_WASM), c => c.charCodeAt(0)))).instance.exports;
  top = C.heap() + 15 & ~15;
  const c = new OffscreenCanvas(8, 8), x = c.getContext("2d");
  x.fillText("a", 1, 7);
  if (!c.transferToImageBitmap) throw new Error("no pictures from a worker here");
  postMessage({ up: true });
  let what = "base";
  try {
    B = readBasemap(await (await get(q.base)).arrayBuffer());
    write(); spread();
    const o = B.rings.find(g => g.outline);
    postMessage({ base: o ? o.box : null });
    what = "topo";
    const t = new Uint8Array(await (await get(q.topo)).arrayBuffer()), p = room(t.length);
    bytes().set(t, p);
    if (!C.topo(p, t.length)) throw new Error("that isn't a height map of version 1");
    heights = true;
    postMessage({ topo: true });
  } catch (e) { postMessage({ [what + "Fault"]: e.message }); }
}
// The basemap's lines and rings, as map.c's struct line and struct ring have them
function write() {
  const n = B.lines.length, g = B.rings.length, floats = a => a.reduce((s, l) => s + l.xy.length, 0);
  Object.assign(at, { lines: room(40 * n), nLines: n, rings: room(32 * g), nRings: g, xy: room(4 * (floats(B.lines) + floats(B.rings))),
    starts: room(4 * B.lines.reduce((s, l) => s + l.start.length, 0)) });
  const F = new Float32Array(C.memory.buffer), I = new Int32Array(C.memory.buffer);
  let f = 0, s = 0;
  B.lines.forEach((l, i) => {
    const p = at.lines / 4 + 10 * i;
    F.set(l.box, p); I.set([l.kind, l.cls, f, l.n, s, l.start.length], p + 4);
    F.set(l.xy, at.xy / 4 + f); I.set(l.start, at.starts / 4 + s);
    f += l.xy.length; s += l.start.length;
  });
  B.rings.forEach((r, i) => {
    const p = at.rings / 4 + 8 * i;
    F.set(r.box, p); I.set([r.cls, r.outline ? 1 : 0, f, r.xy.length / 2], p + 4);
    F.set(r.xy, at.xy / 4 + f);
    r.at = f; f += r.xy.length;
  });
}
// The same for a map that has the rest of the country too (map-fast.js, widen()): one edge round everything in place of the basemap's own, so that
// it is sea all round; the other coasts in it, as rings and as lines; and their towns among the basemap's
function widen(q) { rest = q; all = null; spread(); }
function spread() {
  if (!rest || !B) return;
  const boxOf = xy => { const b = [1e9, 1e9, -1e9, -1e9]; for (let i = 0; i < xy.length; i += 2) { b[0] = Math.min(b[0], xy[i]); b[1] = Math.min(b[1], xy[i + 1]); b[2] = Math.max(b[2], xy[i]); b[3] = Math.max(b[3], xy[i + 1]); } return b; };
  const E = 4e6, more = rest.coasts.map(xy => { const o = new Float32Array(xy.length + 2); o.set(xy); o.set([xy[0], xy[1]], xy.length); return { cls: 0, xy: o }; });          // (each closed, as a line has to be)
  const rings = [{ cls: 0, outline: true, xy: new Float32Array([-E, -E, E, -E, E, E, -E, E]) }, ...B.rings.filter(r => !r.outline), ...more], fresh = rings.filter(r => r.at === undefined);
  const p = { rings: room(32 * rings.length), lines: room(40 * more.length), xy: room(4 * fresh.reduce((s, r) => s + r.xy.length, 0)), start: room(4) }, F = new Float32Array(C.memory.buffer), I = new Int32Array(C.memory.buffer);
  let f = (p.xy - at.xy) / 4;
  for (const r of fresh) { F.set(r.xy, at.xy / 4 + f); r.at = f; r.box = boxOf(r.xy); f += r.xy.length; }
  rings.forEach((r, i) => { const k = p.rings / 4 + 8 * i; F.set(r.box, k); I.set([r.cls, r.outline ? 1 : 0, r.at, r.xy.length / 2], k + 4); });
  I[p.start / 4] = 0; more.forEach((r, i) => { const k = p.lines / 4 + 10 * i; F.set(r.box, k); I.set([BM.COAST, 0, r.at, r.xy.length / 2, (p.start - at.starts) / 4, 1], k + 4); });
  all = { rings: p.rings, nRings: rings.length, lines: p.lines, nLines: more.length, base: Object.assign({}, B, { points: B.points.concat(rest.towns.map(t => { const [x, y] = TropoMap.lib.grid(t.lat, t.lon); return { kind: BM.TOWN, cls: t.cls, x, y, h: 0, name: t.name, la: t.lat, lo: t.lon }; })) }) };
}

// --- A square, as TropoMap.render() draws it: {key, z, tx, ty, d (dots to a pixel), c (the colours), bare (no contour lines), wide (the rest of the country too)} ---
function square(q) {
  const r = RES0 * Math.pow(2, q.z), T = TILE * r, px = Math.round(TILE * q.d), k = px / T, d = px / TILE, pad = 30 * r, c = q.c, lc = lineClass(r);
  const R = q.wide && all || at;
  C.begin(px, q.tx * T, (q.ty + 1) * T, k, rgba(c.nodata));
  if (C.rings(R.rings, R.nRings, at.xy, lc, 1, pad)) C.ink(0, rgba(c.land));
  if (C.rings(R.rings, R.nRings, at.xy, lc, 0, pad)) C.ink(0, rgba(c.water));
  const every = heights && !q.bare ? contourEvery(r) : 0;
  if (every) {
    const [thin, w, thick, wi] = contourLook(r, c);
    C.contours(every, r <= 16 ? 1 : 0, w * d, wi * d, OX, OY);
    C.ink(0, rgba(thin)); C.ink(1, rgba(thick));
  }
  const line = (kinds, most, color, width, on = 0, off = 0) => {
    if (C.strokes(at.lines, at.nLines, at.xy, at.starts, kinds.reduce((a, b) => a | 1 << b, 0), most, width * d, on * d, off * d, pad)) C.ink(0, rgba(color));
  };
  line([BM.COAST, BM.LAKE], lc, c.shore, 0.8);
  if (R === all && C.strokes(R.lines, R.nLines, at.xy, at.starts, 1 << BM.COAST, lc, 0.8 * d, 0, 0, pad)) C.ink(0, rgba(c.shore));
  line([BM.RIVER], Math.min(lc, 1), c.river, r < 100 ? 1.6 : 1.1);
  if (lc >= 2) line([BM.RIVER], 3, c.river, r < 20 ? 1.1 : 0.8);
  line([BM.ROAD], lc, c.road, 1.2, 4, 3);
  line([BM.HIGHWAY], lc, c.highway, r < 200 ? 1.8 : 1.2);
  line([BM.TRACK], Math.min(lc, 2), c.track, r < 50 ? 1.8 : 1.3, 3, 2.5);
  if (lc >= 3) line([BM.TRACK], 3, c.track, 1.2, 2, 2.5);
  const data = bytes().slice(C.out(), C.out() + px * px * 4).buffer;
  postMessage({ square: q.key, look: q.look, px, data }, [data]);
}

// --- What goes on top, as TropoMap.draw() has it, but for the position's dot (that moves by itself) ---
const maps = new Map();
let sheet = null, pen = null;
function names(q) {
  let m = maps.get(q.id);
  if (!m) { m = Object.create(TropoMap.prototype); m.widths = new Map(); m.over = {}; maps.set(q.id, m); }
  Object.assign(m.over, q.over);
  Object.assign(m, { view: q.view, w: q.w, h: q.h, dpr: q.d, c: q.c, base: q.wide && all ? all.base : B, topo: heights, pack: q.pack ? PACKS[q.pack] : null, seaOn: q.pack === "sea",
    seaZ: q.seaZ, credit: { offsetWidth: q.credit[0], offsetHeight: q.credit[1] }, layer: { offsetWidth: q.layer } });
  const w = Math.round(q.w * q.d), h = Math.round(q.h * q.d);
  if (!sheet || sheet.width !== w || sheet.height !== h) {
    sheet = new OffscreenCanvas(w, h);
    pen = sheet.getContext("2d", { willReadFrequently: true });
  }
  m.ctx = pen;
  pen.setTransform(1, 0, 0, 1, 0, 0); pen.clearRect(0, 0, w, h); pen.setTransform(q.d, 0, 0, q.d, 0, 0);
  m.tracks(); m.trails();
  if (B || m.over.stations.length || m.pack) m.marks();
  const fix = m.over.fix;
  m.over.fix = null; m.pins(); m.over.fix = fix;
  const picture = sheet.transferToImageBitmap();
  postMessage({ names: q.id, view: q.view, turn: q.turn, picture }, [picture]);
}

// --- The T-Deck's own maps ---
const loose = { premultiplyAlpha: "none", colorSpaceConversion: "none" };
let colours = null, raw = 0;
function pack(q) {
  const P = PACKS[q.name];
  Object.assign(P, { info: q.info, blocks: q.blocks || new Map(), names: q.names || [], dark: q.dark });
  if (q.name !== "sea" || colours && colours.v === (q.info || {}).v) return;
  colours = { v: (q.info || {}).v, got: q.info ? get("/tab/tiles/sea").then(r => r.json()).then(j => palette(j.colours)).catch(() => palette(null)) : Promise.resolve() };
}
function palette(o) {                   // (map.c's `other`)
  const p = C.other(), v = new DataView(C.memory.buffer);
  v.setInt32(p, o ? o.map.length : 0, true);
  if (!o) return;
  o.map.forEach(([c, rgb], i) => { v.setUint16(p + 4 + 2 * i, c, true); rgb.forEach((x, k) => v.setUint8(p + 516 + 3 * i + k, x)); });
  [...o.sea, ...o.land].forEach((x, i) => v.setUint8(p + 1284 + i, x));
}
async function tiles(q) {               // {name, keys, dark, turn}
  let left = q.keys;
  try {
    const b = await (await get("/tab/tiles/" + q.name + "?t=" + q.keys.join(","))).arrayBuffer(), v = new DataView(b);
    if (q.name === "sea" && colours) await colours.got;
    let p = 0;
    for (const key of q.keys) {
      const is = v.getUint32(p, true), n = is & 0xffffff, from = p + 4, a = { tile: key, name: q.name, turn: q.turn };
      p = from + n;
      if (!n) { postMessage(a); left = left.slice(1); continue; }
      if (is >>> 24 === 1) {
        try { a.picture = await createImageBitmap(new Blob([new Uint8Array(b, from, n)], { type: "image/jpeg" }), loose); } catch (e) { /* a damaged one */ }
        postMessage(a, a.picture ? [a.picture] : []);
      } else {
        if (n > raw) { raw = Math.max(n, 100000); at.raw = room(raw); }
        bytes().set(new Uint8Array(b, from, n), at.raw);
        if (C.sea(at.raw, n, q.dark ? 1 : 0)) a.data = bytes().slice(C.out(), C.out() + 262144).buffer;
        postMessage(a, a.data ? [a.data] : []);
      }
      left = left.slice(1);
    }
  } catch (e) { for (const key of left) postMessage({ tile: key, name: q.name, turn: q.turn }); }
  postMessage({ tiled: true });
}

const DO = { begin, widen, square, names, pack, tiles };
onmessage = e => { const q = e.data, r = DO[q.do](q); if (r && r.catch) r.catch(x => postMessage({ fault: String(x && x.message || x) })); };
