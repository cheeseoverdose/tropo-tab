// map-worker.js - the flat map's work, away from the page: its squares (the water, the contour lines, the lines), in C
// (tools/map/map.c), as TropoMap.render() has the browser draw them; its names, tracks and pins, by TropoMap's own hands, on a
// canvas of this worker's; and the tiles of the T-Deck's own maps, fetched several at a time and made into pictures here. The topo map
// has more in it here than on the Pi: every stream, the bush, the roads (detail.py, tools/topo/detail.py), where the app has them.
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
const mix = (a, b, k) => "#" + [1, 3, 5].map(i => Math.round(parseInt(a.slice(i, i + 2), 16) * (1 - k) + parseInt(b.slice(i, i + 2), 16) * k).toString(16).padStart(2, "0")).join("");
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
    try { await detail(); } catch (e) { D = null; }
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
  Object.assign(at, { lines: room(40 * n), nLines: n, rings: room(32 * g), nRings: g, xy: room(4 * (floats(B.lines) + floats(B.rings) + 8)), beyond: room(64),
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
  // (what is beyond the map's outline, as two rings one in the other)
  const o = B.rings.find(r => r.outline), E = 4e6;
  if (o) {
    F.set([-E, -E, E, -E, E, E, -E, E], at.xy / 4 + f);
    F.set([-E, -E, E, E], at.beyond / 4); I.set([0, 0, f, 4], at.beyond / 4 + 4);
    F.set(o.box, at.beyond / 4 + 8); I.set([0, 0, o.at, o.xy.length / 2], at.beyond / 4 + 12);
  }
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

// --- The detail: the North Island's own cells of it, fetched as they are wanted and kept while there is room. What a cell is: tools/topo/detail.py ---
const CANAL = 4, ROAD = 8, ALONG = 12, LAND = 16, WATER = 17, NATIVE = 18, FORESTRY = 19, SCRUB = 20, MANUKA = 21, FELLED = 22, MANGROVE = 23;
// What grows there: what it is filled with, and the line where it ends. The mangroves stand in what is water at high tide: over that
const GREEN = [[SCRUB, "#202c23", "#3d5042"], [FELLED, "#2a251a", "#65573a"], [FORESTRY, "#2a2f15", "#7a7a3c"], [MANUKA, "#22371f", "#5f8049"], [NATIVE, "#143323", "#3f7a4f"]], MARSH = "#1c4a40";
const CELLS = 12 << 20;                 // bytes of them kept
let D = null, desk = 0, fits = 0;       // its head; where a cell's lines are written for the C, and how many bytes fit there
const cells = new Map(), coming = new Map();
const unpacked = b => new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream("deflate-raw"))).arrayBuffer();
async function pieces(keys) {
  const b = await (await get("/tab/detail?c=" + keys.join(","))).arrayBuffer(), v = new DataView(b), out = [];
  let p = 0;
  for (const _ of keys) { const n = v.getUint32(p, true); out.push(n ? new Uint8Array(b, p + 4, n) : null); p += 4 + n; }
  return Promise.all(out.map(c => c && unpacked(c)));
}
async function detail() {
  if (typeof DecompressionStream === "undefined") return;
  const r = await fetch("/tab/detail.json");
  if (!r.ok) return;
  const j = await r.json(), { huts, lakes } = JSON.parse(new TextDecoder().decode((await pieces(["places"]))[0]));
  // (DOC's whole list, where it has one: the basemap's huts are those that were in it when that was made)
  if (huts.length) B.points = B.points.filter(p => p.kind !== BM.HUT).concat(huts.map(([x, y, name]) => { const [la, lo] = TropoMap.lib.ungrid(x, y); return { kind: BM.HUT, cls: 2, x, y, h: 0, name, la, lo }; }));
  for (const p of B.points) if (p.kind === BM.HUT) p.cls = 2;           // (all of them from 100 m a dot)
  j.lakes = lakes;
  D = j;
  postMessage({ detail: true });
}
const levelAt = r => D ? D.levels.findIndex(l => r <= l.upto) : -1;
// A cell: { x, y (its south-west corner), unit, b (its bytes), names, groups: what: [where, how many bytes] }
function cell(L, c, r, buf) {
  const b = new Uint8Array(buf), names = [], groups = {}, text = new TextDecoder();
  let p = 0;
  const count = () => { let v = 0, s = 0, a; do { a = b[p++]; v |= (a & 127) << s; s += 7; } while (a > 127); return v; };
  for (let n = count(); n > 0; n--) { const k = count(); names.push(text.decode(b.subarray(p, p + k))); p += k; }
  while (p < b.length) { const what = b[p++], n = count(); groups[what] = [p, n]; p += n; }
  return { x: c * L.cell, y: r * L.cell, unit: L.unit, b, names, groups };
}
// Those of a level in a box of the map
async function within(l, x0, y0, x1, y1) {
  const L = D.levels[l], of = (v, at, n) => Math.max(at, Math.min(at + n - 1, Math.floor(v / L.cell))), all = [], miss = [];
  if (x1 < L.col * L.cell || x0 >= (L.col + L.cols) * L.cell || y1 < L.row * L.cell || y0 >= (L.row + L.rows) * L.cell) return [];
  for (let r = of(y0, L.row, L.rows); r <= of(y1, L.row, L.rows); r++) for (let c = of(x0, L.col, L.cols); c <= of(x1, L.col, L.cols); c++) {
    const key = l + "/" + c + "/" + r, has = cells.get(key);
    all.push(key);
    if (has !== undefined) { cells.delete(key); cells.set(key, has); } else if (!coming.has(key)) miss.push([key, c, r]);
  }
  for (let i = 0; i < miss.length; i += 48) {
    const some = miss.slice(i, i + 48), got = pieces(some.map(m => m[0])).then(p => some.forEach(([key, c, r], k) => cells.set(key, p[k] && cell(L, c, r, p[k]))))
      .finally(() => some.forEach(m => coming.delete(m[0])));
    for (const m of some) coming.set(m[0], got);
  }
  await Promise.all(new Set(all.map(k => coming.get(k)).filter(Boolean)));
  const here = all.map(k => cells.get(k));
  let held = 0;
  for (const c of cells.values()) held += c ? c.b.length : 0;
  if (held > CELLS) for (const [k, c] of cells) { if (held <= CELLS * 0.8 || all.includes(k)) break; held -= c ? c.b.length : 0; cells.delete(k); }
  return here.filter(Boolean);
}
// Their groups of one kind, each through the C
function through(some, what, f) {
  let any = false;
  for (const c of some) {
    const g = c.groups[what];
    if (!g) continue;
    if (g[1] > fits) { fits = Math.max(g[1], 400000); desk = room(fits); }
    bytes().set(c.b.subarray(g[0], g[0] + g[1]), desk);
    f(desk, g[1], c.x, c.y, c.unit);
    any = true;
  }
  return any;
}

// --- A square, as TropoMap.render() draws it: {key, z, tx, ty, d (dots to a pixel), c (the colours), bare (no contour lines), wide (the rest of the country too)} ---
async function square(q) {
  const r = RES0 * Math.pow(2, q.z), T = TILE * r, l = q.bare ? -1 : levelAt(r), e = 2 * r;
  let near = null;
  if (l >= 0) try { near = await within(l, q.tx * T - e, q.ty * T - e, (q.tx + 1) * T + e, (q.ty + 1) * T + e); } catch (x) { /* without */ }
  const px = Math.round(TILE * q.d), k = px / T, d = px / TILE, pad = 30 * r, c = q.c, lc = lineClass(r), R = q.wide && all || at;
  // The detail's own coast, lakes and rivers take the basemap's place where the square lies in it, all of it. Then all is land first, with the bush and the contour
  // lines on it, and the water comes over that: whatever isn't land, or is a lake's or a wide river's. So its edge is drawn once, and not across a river's mouth
  const L = near && D.levels[l], fine = !!L && !!L.land && q.tx * T >= L.col * L.cell && (q.tx + 1) * T <= (L.col + L.cols) * L.cell && q.ty * T >= L.row * L.cell && (q.ty + 1) * T <= (L.row + L.rows) * L.cell;
  const dry = fine && near.some(o => o.groups[LAND]);
  C.begin(px, q.tx * T, (q.ty + 1) * T, k, rgba(dry ? c.land : fine ? c.water : c.nodata));
  if (!fine) {
    if (C.rings(R.rings, R.nRings, at.xy, lc, 1, pad)) C.ink(0, rgba(c.land));
    if (C.rings(R.rings, R.nRings, at.xy, lc, 0, pad)) C.ink(0, rgba(c.water));
  }
  const areas = (what, sign = 1) => through(near, what, (p, n, x, y, u) => C.ground(p, n, x, y, u, sign));
  // (its edge fades the further out it is, where there is more edge than bush)
  if (near) for (const [what, fill, rim] of GREEN) if (areas(what)) {
    C.spread(0, r < 100 ? 1 : 0); C.ink(0, rgba(fill));
    if (r < 100) C.ink(1, rgba(r <= 16 ? rim : mix(fill, rim, r <= 32 ? 0.7 : 0.4)));
  }
  const every = heights && !q.bare ? contourEvery(r) : 0;
  if (every) {
    const [thin, w, thick, wi] = contourLook(r, c);
    C.contours(every, r <= 16 ? 1 : 0, w * d, wi * d, OX, OY);
    C.ink(0, rgba(thin)); C.ink(1, rgba(thick));
  }
  const line = (kinds, most, color, width, on = 0, off = 0) => {
    if (C.strokes(at.lines, at.nLines, at.xy, at.starts, kinds.reduce((a, b) => a | 1 << b, 0), most, width * d, on * d, off * d, pad)) C.ink(0, rgba(color));
  };
  if (fine) {
    const thin = (what, color, width) => { if (width && through(near, what, (p, n, x, y, u) => C.trace(p, n, x, y, u, width * d))) C.ink(0, rgba(color)); };
    if (dry) { areas(LAND); areas(WATER, -1); C.spread(1, 1); C.ink(0, rgba(c.water)); }     // (its edge waits in the other mask)
    if (areas(MANGROVE)) { C.spread(0, 0); C.ink(0, rgba(MARSH)); }
    // (the less important first, thinner and further into the background the further out)
    const w = r <= 4 ? [3, 2.2, 1.7, 1.3] : r <= 8 ? [2.6, 2, 1.5, 1.1] : r <= 16 ? [2.4, 1.8, 1.3, 0.8] : r <= 32 ? [2.2, 1.6, 1, 0.5] : r <= 64 ? [1.9, 1.3, 0.7] : r <= 128 ? [1.7, 1, 0.4] : [1.5, 0.7, 0];
    for (let i = 3; i >= 0; i--) { thin(i + CANAL, c.river, w[i]); thin(i, c.river, w[i]); }
    if (dry) C.ink(1, rgba(c.shore));
    const t = r <= 4 ? [3, 2, 1.5] : r <= 8 ? [2.6, 1.8, 1.2] : r <= 16 ? [2.2, 1.4, 0.8] : r <= 32 ? [2, 1, 0.45] : r <= 64 ? [1.8, 0.6, 0] : r <= 128 ? [1.6, 0.3, 0] : [1.3, 0, 0];
    thin(ROAD + 3, c.road, t[2]); thin(ROAD + 1, c.road, t[1]); thin(ROAD, c.highway, t[0]);
  } else {
    line([BM.COAST, BM.LAKE], lc, c.shore, 0.8);
    if (R === all && C.strokes(R.lines, R.nLines, at.xy, at.starts, 1 << BM.COAST, lc, 0.8 * d, 0, 0, pad)) C.ink(0, rgba(c.shore));
    line([BM.RIVER], Math.min(lc, 1), c.river, r < 100 ? 1.6 : 1.1);
    if (lc >= 2) line([BM.RIVER], 3, c.river, r < 20 ? 1.1 : 0.8);
  }
  if (!fine) {
    line([BM.ROAD], lc, c.road, 1.2, 4, 3);
    line([BM.HIGHWAY], lc, c.highway, r < 200 ? 1.8 : 1.2);
  }
  line([BM.TRACK], Math.min(lc, 2), c.track, r < 50 ? 1.8 : 1.3, 3, 2.5);
  if (lc >= 3) line([BM.TRACK], 3, c.track, 1.2, 2, 2.5);
  if (fine && !q.wide && C.rings(at.beyond, 2, at.xy, lc, 0, pad)) C.ink(0, rgba(c.nodata));
  const data = bytes().slice(C.out(), C.out() + px * px * 4).buffer;
  postMessage({ square: q.key, look: q.look, px, data }, [data]);
}

// --- The names of the rivers and the roads, along them, and of the lakes, where the map's other names leave room: the great ones' from far out, a small stream's from close by ---
const WET = "#8ecbf6", PAVED = "#d9d4c6";
// The named lines of a cell, their points on the map's grid: [{ what, cls, name, xy }], once
function named(c) {
  if (c.named) return c.named;
  c.named = [];
  for (const k in c.groups) {
    const what = +k, g = c.groups[k], b = c.b;
    if (what >= LAND || what === 3 || what === CANAL + 3) continue;
    let p = g[0];
    const count = () => { let v = 0, s = 0, a; do { a = b[p++]; v |= (a & 127) << s; s += 7; } while (a > 127); return v >>> 0; }, step = () => { const v = count(); return v >>> 1 ^ -(v & 1); };
    while (p < g[0] + g[1]) {
      const name = count(), n = count(), xy = name ? new Float32Array(2 * n) : null;
      let x = 0, y = 0;
      for (let i = 0; i < n; i++) { x += step(); y += step(); if (xy) { xy[2 * i] = c.x + x * c.unit; xy[2 * i + 1] = c.y + y * c.unit; } }
      if (xy) c.named.push({ road: what >= ROAD && what < ALONG, cls: what & 3, name: c.names[name - 1], xy });
    }
  }
  return c.named;
}
// Called by TropoMap.marks() (page.py), once the towns, the peaks and the huts have theirs. free: whether a box is; placed: those that are taken; width: of a name in a font
function along(m, some, free, placed, width) {
  const ctx = m.ctx, r = m.view.r, by = new Map(), done = new Map(), spots = [], sans = " system-ui, sans-serif";
  const shows = l => l.road ? l.cls === 0 || r <= (l.cls === 1 ? 14 : 6) : l.cls <= (r <= 22 ? 2 : r <= 90 ? 1 : 0);
  const write = (text, x, y, font, color) => { ctx.font = font; ctx.lineJoin = "round"; ctx.lineWidth = 3; ctx.strokeStyle = m.c.halo; ctx.strokeText(text, x, y); ctx.fillStyle = color; ctx.fillText(text, x, y); };
  for (const [x, y, name, size] of D.lakes) {
    if (size < 26 * r) break;                           // (the largest come first)
    const px = m.sx(x), py = m.sy(y), font = (size > 5000 ? "italic 600 13px" : "italic 11.5px") + sans, w = width(name, font) / 2;
    if (px < 0 || py < 0 || px > m.w || py > m.h || w > size / r || !free(px - w, py - 7, px + w, py + 6)) continue;
    placed.push([px - w, py - 7, px + w, py + 6]);
    write(name, px - w, py + 4, font, WET);
  }
  for (const c of some) for (const l of named(c)) if (shows(l)) { const k = l.road + "/" + l.cls + l.name; if (!by.has(k)) by.set(k, []); by.get(k).push(l); }
  for (const lines of by.values()) {
    const { road, cls, name } = lines[0], sign = road && cls === 0 && /^SH/.test(name), font = (sign ? "600 10px" : road ? "11px" : cls ? "italic 11.5px" : "italic 600 13px") + sans;
    const w = sign ? 26 : width(name, font) + 6;
    for (const { xy } of lines) {
      const n = xy.length / 2, X = i => m.sx(xy[2 * i]), Y = i => m.sy(xy[2 * i + 1]);
      // Every stretch as long as the name: how straight it is there
      for (let i = 0; i < n - 1; i++) {
        const xa = X(i), ya = Y(i);
        if (xa < 6 || ya < 12 || xa > m.w - 6 || ya > m.h - 6) continue;
        let j = i, go = 0, xb = xa, yb = ya;
        while (go < w && ++j < n) { const x = X(j), y = Y(j), s = Math.hypot(x - xb, y - yb), f = Math.min(1, (w - go) / (s || 1)); xb += (x - xb) * f; yb += (y - yb) * f; go += s * f; }
        if (go < w - 1) break;                          // (what is left of the line is too short)
        const far = Math.hypot(xb - xa, yb - ya) / w;
        if (far > 0.86) spots.push({ road, cls: sign ? 0.5 : road ? cls + 1.5 : cls, sign, name, font, w, far, xa, ya, xb, yb });
      }
    }
  }
  spots.sort((a, b) => a.cls - b.cls || b.far - a.far || (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));
  for (const s of spots) {
    const had = done.get(s.name) || [], mx = (s.xa + s.xb) / 2, my = (s.ya + s.yb) / 2;
    if (had.some(([x, y]) => Math.hypot(x - mx, y - my) < (s.sign ? 260 : 420))) continue;
    let boxes = [];
    if (s.sign) {                                       // a state highway's number, as on its signs
      const w = width(s.name, s.font) / 2 + 4;
      boxes = [[mx - w - 2, my - 9, mx + w + 2, my + 9]];
      if (!free(...boxes[0])) continue;
      ctx.fillStyle = "#1a211d"; ctx.strokeStyle = m.c.highway; ctx.lineWidth = 1; ctx.beginPath(); ctx.roundRect(mx - w, my - 7, 2 * w, 14, 3); ctx.fill(); ctx.stroke();
      ctx.font = s.font; ctx.fillStyle = PAVED; ctx.fillText(s.name, mx - w + 4, my + 3.6);
    } else {
      let a = Math.atan2(s.yb - s.ya, s.xb - s.xa);
      if (Math.abs(a) > Math.PI / 2) a += a > 0 ? -Math.PI : Math.PI;
      // (a little above the line, and what it takes up as boxes along it)
      const ux = Math.cos(a), uy = Math.sin(a), x0 = mx + uy * 4, y0 = my - ux * 4, n = Math.ceil(s.w / 11);
      for (let i = 0; i < n; i++) { const t = (i + 0.5) / n * s.w - s.w / 2, x = x0 + ux * t + uy * 4, y = y0 + uy * t - ux * 4; boxes.push([x - 7, y - 7, x + 7, y + 7]); }
      if (!boxes.every(b => free(...b))) continue;
      ctx.save();
      ctx.translate(x0, y0); ctx.rotate(a); ctx.textAlign = "center";
      write(s.name, 0, 0, s.font, s.road ? PAVED : WET);
      ctx.restore();
    }
    placed.push(...boxes);
    done.set(s.name, had.concat([[mx, my]]));
  }
}

// --- What goes on top, as TropoMap.draw() has it, but for the position's dot (that moves by itself) ---
const maps = new Map();
let sheet = null, pen = null;
async function names(q) {
  const v = q.view, l = q.pack ? -1 : levelAt(v.r), hw = q.w / 2 * v.r, hh = q.h / 2 * v.r;
  let some = [];
  if (l >= 0 && D.levels[l].land) try { some = await within(l, v.x - hw, v.y - hh, v.x + hw, v.y + hh); } catch (x) { /* without */ }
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
  m.more = some.length ? (...a) => along(m, some, ...a) : null;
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
