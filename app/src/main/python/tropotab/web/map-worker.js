// map-worker.js - the flat map's work, away from the page: its squares (the water, the contour lines, the lines), in C
// (tools/map/map.c), as TropoMap.render() has the browser draw them; its names, tracks and pins, by TropoMap's own hands, on a
// canvas of this worker's; and the tiles of the T-Deck's own maps, fetched several at a time and made into pictures here. The topo map
// has more in it here than on the Pi: every stream, the bush, the roads, all of DOC's tracks, the sea's depths (detail.py, tools/topo), where the app has them.
// web/map-fast.js asks, and shows what comes. Two of these run beside the page: whatever they do, the map goes on moving. Round the island's own map, and instead of it from
// far out, lies the world (map.js, World), which the browser itself draws here.
"use strict";
importScripts("/map.js", "/map-wasm.js");
const { BM, RES0, TILE, OX, OY, PACKS, readBasemap, lineClass, contourEvery, contourLook, WORLD, BARE, covers } = TropoMap.lib;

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
// The box that points are in
const boxOf = xy => { const b = [1e9, 1e9, -1e9, -1e9]; for (let i = 0; i < xy.length; i += 2) { b[0] = Math.min(b[0], xy[i]); b[1] = Math.min(b[1], xy[i + 1]); b[2] = Math.max(b[2], xy[i]); b[3] = Math.max(b[3], xy[i + 1]); } return b; };
function spread() {
  if (!rest || !B) return;
  const E = 4e6, more = rest.coasts.map(xy => { const o = new Float32Array(xy.length + 2); o.set(xy); o.set([xy[0], xy[1]], xy.length); return { cls: 0, xy: o }; });          // (each closed, as a line has to be)
  const rings = [{ cls: 0, outline: true, xy: new Float32Array([-E, -E, E, -E, E, E, -E, E]) }, ...B.rings.filter(r => !r.outline), ...more], fresh = rings.filter(r => r.at === undefined);
  const p = { rings: room(32 * rings.length), lines: room(40 * more.length), xy: room(4 * fresh.reduce((s, r) => s + r.xy.length, 0)), start: room(4) }, F = new Float32Array(C.memory.buffer), I = new Int32Array(C.memory.buffer);
  let f = (p.xy - at.xy) / 4;
  for (const r of fresh) { F.set(r.xy, at.xy / 4 + f); r.at = f; r.box = boxOf(r.xy); f += r.xy.length; }
  rings.forEach((r, i) => { const k = p.rings / 4 + 8 * i; F.set(r.box, k); I.set([r.cls, r.outline ? 1 : 0, r.at, r.xy.length / 2], k + 4); });
  I[p.start / 4] = 0; more.forEach((r, i) => { const k = p.lines / 4 + 10 * i; F.set(r.box, k); I.set([BM.COAST, 0, r.at, r.xy.length / 2, (p.start - at.starts) / 4, 1], k + 4); });
  all = { rings: p.rings, nRings: rings.length, lines: p.lines, nLines: more.length, base: Object.assign({}, B, { points: B.points.concat(rest.towns.map(t => { const [x, y] = TropoMap.lib.grid(t.lat, t.lon); return { kind: BM.TOWN, cls: t.cls, x, y, h: 0, name: t.name, la: t.lat, lo: t.lon }; })) }) };
}

// --- The detail: the North Island's own cells of it, fetched as they are wanted and kept while there is room. What a cell is: tools/topo/detail.py; three files of them, the land's, the
// sea's (tools/topo/depths.py) and DOC's tracks (tools/topo/tracks.py) ---
const CANAL = 4, ROAD = 8, ALONG = 12, LAND = 16, WATER = 17, NATIVE = 18, FORESTRY = 19, SCRUB = 20, MANUKA = 21, FELLED = 22, MANGROVE = 23;
// (those of the sea: areas, and lines of so many metres, a survey's or an estimate's, and a survey's in between)
const KNOWN = 32, DRIES = 33, DEEP = 40, SURE = 0, BETWEEN = 1, ABOUT = 4;
// DOC's tracks: a walk, a tramping track, a route; and CLOSED more where it is. How long the dashes of each are, and the gaps between
const WALK = 0, TRAMP = 1, ROUTE = 2, CLOSED = 4, DASHES = { [WALK]: [4.5, 1.8], [TRAMP]: [3, 2.5], [ROUTE]: [1.6, 2.8] };
// What grows there: what it is filled with, and the line where it ends. The mangroves stand in what is water at high tide: over that
const GREEN = [[SCRUB, "#202c23", "#3d5042"], [FELLED, "#2a251a", "#65573a"], [FORESTRY, "#2a2f15", "#7a7a3c"], [MANUKA, "#22371f", "#5f8049"], [NATIVE, "#143323", "#3f7a4f"]], MARSH = "#1c4a40";
// The sea where its depth is known: to 2 m, what dries at low water, and from 2, 5, 10, 20, 30, 50, 100, 200, 500, 1000 and 2000 m (the file says which depths those are)
const SHALLOW = "#2f7389", DRY = "#4c4a36", DEEPER = ["#28657f", "#225873", "#1b4b66", "#163f58", "#12344b", "#0f2a3f", "#0c2234", "#0a1b2a", "#081522", "#06111b", "#050e16"], LINE = "#8ccbe6";
const CELLS = 12 << 20;                 // bytes of them kept
let D = null, SEA = null, WAYS = null, desk = 0, fits = 0, list = 0;        // the heads of the three; where a cell's lines are written for the C, how many bytes fit there, and where it lists them
const cells = new Map(), coming = new Map();
const unpacked = b => new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream("deflate-raw"))).arrayBuffer();
async function pieces(of, keys) {
  const b = await (await get("/tab/detail/" + of + "?c=" + keys.join(","))).arrayBuffer(), v = new DataView(b), out = [];
  let p = 0;
  for (const _ of keys) { const n = v.getUint32(p, true); out.push(n ? new Uint8Array(b, p + 4, n) : null); p += 4 + n; }
  return Promise.all(out.map(c => c && unpacked(c)));
}
async function head(of) {
  const r = await fetch("/tab/detail/" + of + ".json");
  if (!r.ok) return null;
  const j = await r.json();
  return Object.assign(j, { of }, JSON.parse(new TextDecoder().decode((await pieces(of, ["places"]))[0])));
}
async function detail() {
  if (typeof DecompressionStream === "undefined") return;
  const [land, sea, ways] = await Promise.all(["land", "sea", "tracks"].map(of => head(of).catch(() => null))), huts = [ways, land].map(m => m && m.huts).find(h => h && h.length);
  WAYS = ways;
  // (DOC's whole list, where it has one: the basemap's huts are those that were in it when that was made)
  if (huts) B.points = B.points.filter(p => p.kind !== BM.HUT).concat(huts.map(([x, y, name, shut]) => { const [la, lo] = TropoMap.lib.ungrid(x, y); return { kind: BM.HUT, cls: 2, x, y, h: 0, name: name + (shut ? " (closed)" : ""), la, lo }; }));
  if (!land) return;
  for (const p of B.points) if (p.kind === BM.HUT) p.cls = 2;           // (all of them from 100 m a dot)
  D = land; SEA = sea;
  postMessage({ detail: true, sea: !!SEA });
}
const levelAt = (M, r) => M ? M.levels.findIndex(l => r <= l.upto) : -1;
// A cell: { x, y (its south-west corner), side, unit, b (its bytes), names, groups: what: [where, how many bytes] }
function cell(L, c, r, buf) {
  const b = new Uint8Array(buf), names = [], groups = {}, text = new TextDecoder();
  let p = 0;
  const count = () => { let v = 0, s = 0, a; do { a = b[p++]; v |= (a & 127) << s; s += 7; } while (a > 127); return v; };
  for (let n = count(); n > 0; n--) { const k = count(); names.push(text.decode(b.subarray(p, p + k))); p += k; }
  while (p < b.length) { const what = b[p++], n = count(); groups[what] = [p, n]; p += n; }
  return { x: c * L.cell, y: r * L.cell, side: L.cell, unit: L.unit, b, names, groups };
}
// Those of one file, at the level for so many metres a dot, in a box of the map; none: where it has nothing that far out
async function within(M, r, x0, y0, x1, y1) {
  const l = levelAt(M, r);
  if (l < 0) return [];
  const L = M.levels[l], of = (v, at, n) => Math.max(at, Math.min(at + n - 1, Math.floor(v / L.cell))), all = [], miss = [];
  if (x1 < L.col * L.cell || x0 >= (L.col + L.cols) * L.cell || y1 < L.row * L.cell || y0 >= (L.row + L.rows) * L.cell) return [];
  for (let r = of(y0, L.row, L.rows); r <= of(y1, L.row, L.rows); r++) for (let c = of(x0, L.col, L.cols); c <= of(x1, L.col, L.cols); c++) {
    const at = l + "/" + c + "/" + r, key = M.of + at, has = cells.get(key);
    all.push(key);
    if (has !== undefined) { cells.delete(key); cells.set(key, has); } else if (!coming.has(key)) miss.push([key, c, r, at]);
  }
  for (let i = 0; i < miss.length; i += 48) {
    const some = miss.slice(i, i + 48), got = pieces(M.of, some.map(m => m[3])).then(p => some.forEach(([key, c, r], k) => cells.set(key, p[k] && cell(L, c, r, p[k]))))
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
// Their groups of one kind, each through the C: all of it, or of a cell that lies only partly in the box what does itself
function through(some, what, f, box) {
  let any = false;
  for (const c of some) {
    const g = c.groups[what];
    if (!g) continue;
    if (g[1] > fits) { fits = Math.max(g[1], 400000); desk = room(fits); list = room(8 * fits); }       // (a line or an area is three bytes at the least, and 24 in the list of them)
    const b = c.b.subarray(g[0], g[0] + g[1]), u = c.unit;
    let n = g[1];
    if (n < 300 || c.x >= box[0] && c.y >= box[1] && c.x + c.side <= box[2] && c.y + c.side <= box[3]) bytes().set(b, desk);
    else {
      if (!g[2]) { bytes().set(b, desk); const k = C.boxes(desk, n, what < LAND ? 1 : 0, list); g[2] = new Int32Array(C.memory.buffer, list, 6 * k).slice(); }
      const k = g[2], w = (box[0] - c.x) / u, s = (box[1] - c.y) / u, e = (box[2] - c.x) / u, o = (box[3] - c.y) / u, to = bytes(), off = i => k[i + 2] > e || k[i + 4] < w || k[i + 3] > o || k[i + 5] < s;
      n = 0;
      for (let i = 0; i < k.length; i += 6) {
        if (off(i)) continue;
        const from = k[i];                              // (what lies together there goes together)
        while (i + 6 < k.length && !off(i + 6)) i += 6;
        to.set(b.subarray(from, k[i + 1]), desk + n); n += k[i + 1] - from;
      }
      if (!n) continue;
    }
    f(desk, n, c.x, c.y, u);
    any = true;
  }
  return any;
}

// --- The world under it all: what of it a square needs is fetched first. box: the square's on the grid; r: meters a dot of the page; d: dots to one of those ---
const waiting = new Set();
WORLD.maps.add({ kick() { const all = [...waiting]; waiting.clear(); for (const go of all) go(); }, flush() { postMessage({ again: true }); } });
// What of it there is to draw, all of it here; false: nothing, as the island's own map covers the square, or the world's can't be had just now
async function under(box, r, d) {
  if (!B || r <= BARE && covers(B, box)) return false;
  for (;;) {
    if (performance.now() < WORLD.off) return false;
    if (WORLD.at) { const u = WORLD.under(box, r / d); if (WORLD.ready(u)) return u; } else WORLD.load("/maps/world.map");
    await new Promise(go => waiting.add(go));
  }
}
const slates = [];                      // two canvases of this worker's, for the squares it draws with the browser's hands
function slate(i, px) {
  const c = slates[i] = slates[i] || new OffscreenCanvas(px, px), x = c.getContext("2d", { willReadFrequently: true });
  if (c.width !== px) c.width = c.height = px;
  return x;
}
const shown = (q, px, x) => { const data = x.getImageData(0, 0, px, px).data.buffer; postMessage({ square: q.key, look: q.look, px, data }, [data]); };
// From far out the world is all there is, with the island's coast and main roads on it: as the Pi has it
function far(q, px, u) {
  const x = slate(0, px), m = Object.assign(Object.create(TropoMap.prototype), { tdpr: q.d, c: q.c, look: q.world, base: B, topo: null, pack: null });
  m.render({ z: q.z, tx: q.tx, ty: q.ty, cv: x.canvas }, u);
  shown(q, px, x);
}
// Round the island's own map: the world, and that on it as far as it goes (data: the square with what it has)
function round(q, px, u, box, data) {
  const x = slate(0, px), own = slate(1, px), k = px / (box[2] - box[0]), edge = B.rings.find(g => g.outline), p = new Path2D();
  WORLD.paint(x, px, box, u, q.world);
  if (edge && data) {
    for (let i = 0; i < edge.xy.length; i += 2) p[i ? "lineTo" : "moveTo"]((edge.xy[i] - box[0]) * k, (box[3] - edge.xy[i + 1]) * k);
    p.closePath();
    own.putImageData(new ImageData(new Uint8ClampedArray(data), px, px), 0, 0);
    x.setTransform(1, 0, 0, 1, 0, 0); x.save(); x.clip(p); x.drawImage(own.canvas, 0, 0); x.restore();
    x.strokeStyle = q.c.water; x.lineWidth = 1.6 * px / TILE; x.stroke(p);          // (that edge runs through the sea, and isn't seen there)
  }
  shown(q, px, x);
}

// --- A square, as TropoMap.render() draws it: {key, z, tx, ty, d (dots to a pixel), c (the colours), world (how the world looks: LOOKS), bare (no contour lines), wide (the rest of the country too, and no world)} ---
async function square(q) {
  const r = RES0 * Math.pow(2, q.z), T = TILE * r, mine = [q.tx * T, q.ty * T, (q.tx + 1) * T, (q.ty + 1) * T], around = q.wide ? false : await under(mine, r, q.d);
  if (around) {
    const o = B.rings.find(g => g.outline), b = o && o.box;
    if (r > BARE) { far(q, Math.round(TILE * q.d), around); return; }
    if (!b || b[0] > mine[2] || b[2] < mine[0] || b[1] > mine[3] || b[3] < mine[1]) { round(q, Math.round(TILE * q.d), around, mine, null); return; }
  }
  const l = q.bare ? -1 : levelAt(D, r), e = 2 * r, box = [q.tx * T - e, q.ty * T - e, (q.tx + 1) * T + e, (q.ty + 1) * T + e];
  let near = null, deep = [], ways = null;
  if (l >= 0) try { [near, deep] = await Promise.all([within(D, r, ...box), within(SEA, r, ...box)]); } catch (x) { /* without */ }
  if (levelAt(WAYS, r) >= 0) try { ways = await within(WAYS, r, ...box); } catch (x) { /* the basemap's */ }
  const px = Math.round(TILE * q.d), k = px / T, d = px / TILE, pad = 30 * r, c = q.c, lc = lineClass(r), R = q.wide && all || at;
  // The detail's own coast, lakes and rivers take the basemap's place where the square lies in it, all of it. Then all is land first, with the bush and the contour
  // lines on it, and the water comes over that: whatever isn't land, or is a lake's or a wide river's. So its edge is drawn once, and not across a river's mouth
  const L = near && D.levels[l], fine = !!L && !!L.land && q.tx * T >= L.col * L.cell && (q.tx + 1) * T <= (L.col + L.cols) * L.cell && q.ty * T >= L.row * L.cell && (q.ty + 1) * T <= (L.row + L.rows) * L.cell;
  const dry = fine && near.some(o => o.groups[LAND]);
  const areas = (what, sign = 1, some = near) => through(some, what, (p, n, x, y, u) => C.ground(p, n, x, y, u, sign), box);
  // How deep it is: the bands' colours, and the lines, whole ones where there was a survey and dashes where it is an estimate. part: only where the water is that was in the first
  // mask when both were kept (C.keep()); else all of the square is
  const depths = part => {
    const put = color => { if (part) C.through(); C.ink(0, rgba(color)); };
    const fill = (what, color) => { if (areas(what, 1, deep) && C.spread(0, 0)) put(color); };
    const runs = (what, width, on = 0, off = 0) => { if (through(deep, what, (p, n, x, y, u) => C.trace(p, n, x, y, u, width * d, on * d, off * d), box)) put(LINE); };
    fill(KNOWN, r <= 40 ? SHALLOW : r <= 260 ? DEEPER[0] : DEEPER[1]);          // (further out the first band is all to 5 m, and then all to 20)
    SEA.bands.forEach((m, i) => fill(DEEP + i, DEEPER[i]));
    fill(DRIES, DRY);
    if (r <= 10) runs(SURE + BETWEEN, 0.16);
    if (r <= 130) { const w = r <= 16 ? 0.42 : r <= 40 ? 0.32 : 0.2; runs(ABOUT, w, 5, 4); runs(SURE, w); }
    if (part) C.back();
  };
  C.begin(px, q.tx * T, (q.ty + 1) * T, k, rgba(dry ? c.land : fine ? c.water : c.nodata));
  if (!fine) {
    if (C.rings(R.rings, R.nRings, at.xy, lc, 1, pad)) C.ink(0, rgba(c.land));
    if (C.rings(R.rings, R.nRings, at.xy, lc, 0, pad)) {
      const wet = deep.length && C.any();
      if (wet) C.keep();
      C.ink(0, rgba(c.water));
      if (wet) depths(true);
    }
  } else if (!dry && deep.length) depths(false);
  // (its edge fades the further out it is, where there is more edge than bush)
  if (near) for (const [what, fill, rim] of GREEN) if (areas(what) && C.spread(0, r < 100 ? 1 : 0)) {
    C.ink(0, rgba(fill));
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
    const thin = (what, color, width) => { if (width && through(near, what, (p, n, x, y, u) => C.trace(p, n, x, y, u, width * d, 0, 0), box)) C.ink(0, rgba(color)); };
    if (dry) {
      areas(LAND); areas(WATER, -1);
      const wet = C.spread(1, 1) && deep.length;
      if (wet) C.keep();
      C.ink(0, rgba(c.water));                          // (its edge waits in the other mask)
      if (wet) depths(true);
    }
    if (areas(MANGROVE) && C.spread(0, 0)) C.ink(0, rgba(MARSH));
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
  if (ways) {
    // (a closed one under an open one; the short walks, as on the basemap, not from far out)
    const w = r <= 4 ? 2.2 : r < 50 ? 1.8 : 1.3, way = (what, [on, off], color) => { if (through(ways, what, (p, n, x, y, u) => C.trace(p, n, x, y, u, w * d, on * d, off * d), box)) C.ink(0, rgba(color)); };
    for (const [more, color] of [[CLOSED, SHUT], [0, c.track]]) for (const k of lc >= 3 ? [ROUTE, WALK, TRAMP] : [ROUTE, TRAMP]) way(k + more, DASHES[k], color);
  } else {
    line([BM.TRACK], Math.min(lc, 2), c.track, r < 50 ? 1.8 : 1.3, 3, 2.5);
    if (lc >= 3) line([BM.TRACK], 3, c.track, 1.2, 2, 2.5);
  }
  if (fine && !q.wide && C.rings(at.beyond, 2, at.xy, lc, 0, pad)) C.ink(0, rgba(c.nodata));
  const data = bytes().slice(C.out(), C.out() + px * px * 4).buffer;
  if (around) { const u = await under(mine, r, q.d); if (u) { round(q, px, u, mine, data); return; } }          // (asked again: it may have gone from here meanwhile)
  postMessage({ square: q.key, look: q.look, px, data }, [data]);
}

// --- The names of the rivers, the roads and the tracks, along them, and of the lakes, where the map's other names leave room: the great ones' from far out, a small stream's from close by ---
const WET = "#8ecbf6", PAVED = "#d9d4c6", SHORE = "#d3dcd5", ROCK = "#f3c08a", SHUT = "#f4a7a0", FATHOM = "#b5dcee";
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
      if (xy) c.named.push({ what, road: what >= ROAD && what < ALONG, cls: what & 3, name: c.names[name - 1], xy, box: boxOf(xy) });
    }
  }
  return c.named;
}
// Called by TropoMap.marks() (page.py), once the towns, the peaks and the huts have theirs. free: whether a box is; placed: those that are taken; width: of a name in a font
function along(m, some, deep, ways, free, placed, width) {
  const ctx = m.ctx, r = m.view.r, by = new Map(), done = new Map(), spots = [], sans = " system-ui, sans-serif";
  const shows = l => l.road ? l.cls === 0 || r <= (l.cls === 1 ? 14 : 6) : l.cls <= (r <= 22 ? 2 : r <= 90 ? 1 : 0);
  const write = (text, x, y, font, color) => { ctx.font = font; ctx.lineJoin = "round"; ctx.lineWidth = 3; ctx.strokeStyle = m.c.halo; ctx.strokeText(text, x, y); ctx.fillStyle = color; ctx.fillText(text, x, y); };
  const box = (x, y, w, h) => { const b = [x, y - h, x + w, y + 3]; if (!free(...b)) return false; placed.push(b); return true; };
  for (const [x, y, name, size] of some ? D.lakes : []) {
    if (size < 26 * r) break;                           // (the largest come first)
    const px = m.sx(x), py = m.sy(y), font = (size > 5000 ? "italic 600 13px" : "italic 11.5px") + sans, w = width(name, font);
    if (px < 0 || py < 0 || px > m.w || py > m.h || w > 2 * size / r || !box(px - w / 2, py + 4, w, 11)) continue;
    write(name, px - w / 2, py + 4, font, WET);
  }
  // What is in the water and by it: a bay's or a channel's name over its place, a rock's or a reef's (or how deep the top of a pinnacle is) beside its cross, an island's or a point's, or a
  // marine reserve's, over its place
  for (const [x, y, name, how, upto] of some && SEA ? SEA.names : []) {
    if (upto < r) break;                                // (those that show from furthest out come first)
    const px = m.sx(x), py = m.sy(y);
    if (px < 0 || py < 0 || px > m.w || py > m.h) continue;
    const font = (how === 0 ? upto >= 100 ? "italic 600 13px" : "italic 11.5px" : "11px") + sans, w = width(name, font);
    if (how === 0) { if (box(px - w / 2, py + 4, w, 11)) write(name, px - w / 2, py + 4, font, WET); continue; }
    if (how === 2 || how === 5) { if (box(px - w / 2, py + 4, w, 10)) write(name, px - w / 2, py + 4, font, how === 5 ? SHUT : SHORE); continue; }
    // (the top of a pinnacle only where there is some room round it, and for its depth)
    const by = how === 4 ? [22, 12] : [5, 5], at = [px + 8, px - 8 - w].find(at => name && free(at, py - 6, at + w, py + 7));
    if (!free(px - by[0], py - by[1], px + by[0], py + by[1]) || how === 4 && at === undefined) continue;
    const cross = how === 3 ? [[-4, -2, 4, -2], [-4, 2, 4, 2]] : [[-4, 0, 4, 0], [0, -4, 0, 4]], ink = how === 3 ? WET : ROCK;      // (a waterfall: two bars across the stream)
    for (const [color, w] of [[m.c.halo, 4], [ink, 1.6]]) {
      ctx.strokeStyle = color; ctx.lineWidth = w; ctx.lineCap = "round"; ctx.beginPath();
      for (const [a, b, c, d] of cross) { ctx.moveTo(px + a, py + b); ctx.lineTo(px + c, py + d); }
      ctx.stroke();
    }
    placed.push([px - 5, py - 5, px + 5, py + 5]);
    if (at !== undefined && box(at, py + 4, w, 10)) write(name, at, py + 4, font, ink);
  }
  const W = m.w * r / 2, H = m.h * r / 2, seen = ({ box: b }) => b[0] < m.view.x + W && b[2] > m.view.x - W && b[1] < m.view.y + H && b[3] > m.view.y - H;
  for (const c of some || []) for (const l of named(c)) if (shows(l) && seen(l)) { const k = l.road + "/" + l.cls + l.name; if (!by.has(k)) by.set(k, []); by.get(k).push(l); }
  // (a track's from where there is room for it)
  if (r <= 8) for (const c of ways) for (const l of named(c)) if (seen(l)) { const k = "way/" + l.what + l.name; if (!by.has(k)) by.set(k, []); by.get(k).push({ way: true, cls: 1.4, name: l.name + (l.what & CLOSED ? " (closed)" : ""), shut: !!(l.what & CLOSED), xy: l.xy }); }
  for (const lines of by.values()) {
    const { road, cls, name, way, shut } = lines[0], sign = road && cls === 0 && /^SH/.test(name), font = (sign ? "600 10px" : road ? "11px" : way ? "11px" : cls ? "italic 11.5px" : "italic 600 13px") + sans;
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
        if (far > (way ? 0.72 : 0.86)) spots.push({ road, way, shut, cls: sign ? 0.5 : road ? cls + 1.5 : cls, sign, name, font, w, far, xa, ya, xb, yb });
      }
    }
  }
  // How deep it is, on the lines themselves: few, and past 50 m only from close by; those in between closer still
  if (r <= 64) for (const c of deep) for (const l of named(c)) {
    const { what, name, xy } = l, depth = +name, between = what === SURE + BETWEEN;
    if (!seen(l) || depth > (r <= 8 ? 1e4 : 50) || depth < (r <= 16 ? 2 : r <= 32 ? 5 : 10) || between && r > 3) continue;
    const n = xy.length / 2, w = 22;
    for (let i = 0; i < n - 1; i += 2) {
      const xa = m.sx(xy[2 * i]), ya = m.sy(xy[2 * i + 1]);
      if (xa < 8 || ya < 12 || xa > m.w - 8 || ya > m.h - 8) continue;
      let j = i, xb = xa, yb = ya, go = 0;
      while (go < w && ++j < n) { const x = m.sx(xy[2 * j]), y = m.sy(xy[2 * j + 1]), s = Math.hypot(x - xb, y - yb), f = Math.min(1, (w - go) / (s || 1)); xb += (x - xb) * f; yb += (y - yb) * f; go += s * f; }
      if (go < w - 1) break;
      const far = Math.hypot(xb - xa, yb - ya) / w;
      if (far > 0.93) spots.push({ deep: true, cls: between ? 6 : 5, name, font: "600 10px" + sans, w, far, xa, ya, xb, yb });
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
      const ux = Math.cos(a), uy = Math.sin(a), up = s.deep ? -3.5 : 4, x0 = mx + uy * up, y0 = my - ux * up, n = Math.ceil(s.w / 11);
      for (let i = 0; i < n; i++) { const t = (i + 0.5) / n * s.w - s.w / 2, x = x0 + ux * t + uy * 4, y = y0 + uy * t - ux * 4; boxes.push([x - 7, y - 7, x + 7, y + 7]); }
      if (!boxes.every(b => free(...b))) continue;
      ctx.save();
      ctx.translate(x0, y0); ctx.rotate(a); ctx.textAlign = "center";
      write(s.name, 0, 0, s.font, s.deep ? FATHOM : s.way ? s.shut ? SHUT : m.c.track : s.road ? PAVED : WET);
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
  const v = q.view, hw = q.w / 2 * v.r, hh = q.h / 2 * v.r, box = [v.x - hw, v.y - hh, v.x + hw, v.y + hh], l = q.pack ? -1 : levelAt(D, v.r);
  let some = [], deep = [], ways = [];
  if (!q.pack && v.r <= 8) try { ways = await within(WAYS, v.r, ...box); } catch (x) { /* without */ }
  if (l >= 0 && D.levels[l].land) try { [some, deep] = await Promise.all([within(D, v.r, ...box), v.r <= 64 ? within(SEA, v.r, ...box) : []]); } catch (x) { /* without */ }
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
  m.more = l >= 0 && (D.levels[l].land || SEA) ? (...a) => along(m, some, deep, ways, ...a) : ways.length ? (...a) => along(m, null, deep, ways, ...a) : null;      // (furthest out only the largest waters)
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
        const one = new Uint8Array(b, from, n);                 // (a JPEG, or of the closest ones a WebP)
        try { a.picture = await createImageBitmap(new Blob([one], { type: one[0] === 0x52 ? "image/webp" : "image/jpeg" }), loose); } catch (e) { /* a damaged one */ }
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
