// rain_try.js - what web/rain-worker.js works out, tried by itself: node rain_try.js. test_weather.py runs it, and wants "fine" at the end.
"use strict";
const assert = require("assert"), path = require("path"), W = require(path.join(__dirname, "../app/src/main/python/tropotab/web/rain-worker.js"));
let seed = 5; const dice = (a = 1, b = 0) => { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return b + (a - b) * (seed / 0x7fffffff); };
const dot = (r, g, b, a) => (a << 24 | b << 16 | g << 8 | r) >>> 0, close = (a, b, d, what) => assert(Math.abs(a - b) <= d, `${what}: ${a}, not ${b}`);

// Every colour of RainViewer's, as a canvas gives it back (it keeps colours times their alpha, in 8 bits), is the dBZ it stands for
{
  const list = [["63615914", -10], ["6f6b5f29", -6], ["827b6949", 0], ["88806c54", 2], ["9e93756e", 6], ["b6a97e82", 8], ["cec08796", 10], ["ded097be", 14], ["88ddeeff", 15], ["00a3e0ff", 20], ["005588ff", 30], ["ffee00ff", 35],
    ["ffaa00ff", 40], ["ff4400ff", 45], ["c10000ff", 50], ["ffaaffff", 55], ["ff77ffff", 60], ["ffffffff", 65], ["00000000", -32]];
  const p = Uint32Array.from(list, ([c]) => { const [r, g, b, a] = [0, 2, 4, 6].map(i => parseInt(c.substr(i, 2), 16)), back = v => a ? Math.min(255, Math.round(Math.round(v * a / 255) * 255 / a)) : 0; return dot(back(r), back(g), back(b), a); }), o = new Uint8Array(p.length);
  assert.deepStrictEqual(W.rainViewer(p, p.length, [0, 0, p.length, 1], o, p.length, 0), [15, 0]);
  list.forEach(([c, z], i) => assert.strictEqual(o[i], Math.min(255, Math.max(0, z) * 4), c));
  assert.strictEqual(W.SOLID.length, 51); assert.strictEqual(W.FAINT.length, 25);
  // Colours that are none of theirs are told
  const q = new Uint32Array(4).fill(dot(20, 200, 40, 255)); assert.deepStrictEqual(W.rainViewer(q, 2, [0, 0, 2, 2], new Uint8Array(4), 2, 0), [4, 4]);
  // Rainbow Weather's: dBZ + 32 in red, 128 more for snow; see-through where it isn't known
  const r = Uint32Array.from([dot(175, 0, 0, 255), dot(32 + 40, 0, 0, 255), dot(80, 0, 0, 0), dot(10, 0, 0, 255)]), s = new Uint8Array(16);
  assert.deepStrictEqual(W.rainbow(r, 2, [0, 0, 2, 2], s, 4, 0, 2), [2, 0]); assert.deepStrictEqual([...s], [60, 60, 160, 160, 60, 60, 160, 160, 0, 0, 0, 0, 0, 0, 0, 0]);
}

// The ground of each view: its tiles, of either size, cover it once and all of it, and the view with room to the west lies in it
for (const v of [{ z: 7, x: [125, 127], y: [77, 78], box: [174.4, -38.65, 178.8, -35.95] }, { z: 6, x: [62, 63], y: [38, 40], box: [171.9, -41.85, 179.1, -34.25] }, { z: 5, x: [30, 31], y: [18, 20], box: [160.2, -47.9, 179.9, -30.5] }]) {
  const g = W.ground(v), N = 512 * 2 ** v.z; assert(g.w % 8 === 0 && g.h % 8 === 0 && g.w < 2048 && g.h < 2048);
  for (const size of [512, 256]) { const o = new Uint8Array(g.w * g.h), t = new Uint32Array(size * size).fill(dot(33, 0, 0, 255)); let n = 0; for (const x of g.tiles) { const [of, at, k] = W.part(g, x, size); n += W.rainbow(t, size, of, o, g.w, at, k)[0] * k * k; } assert.strictEqual(n, g.w * g.h); assert(o.every(x => x === 4)); }
  const X = lo => (lo + 180) / 360 * N, Y = la => (1 - Math.asinh(Math.tan(la * Math.PI / 180)) / Math.PI) / 2 * N, [w, s, e, n] = v.box;
  assert(X(w) - g.x > 1.4 / 360 * N && X(e) <= g.x + g.w && Y(n) > g.y + 20 && Y(s) < g.y + g.h - 20, JSON.stringify(g));
}

// Rain to try with: showers of all sizes, turned and carried; at a dot's place
const showers = Array.from({ length: 70 }, () => [dice(760, -40), dice(560, -40), dice(28, 5), dice(18, 5), dice(50, 22), dice(3)]);
const rain = (w, h, dx, dy, turn = 0) => { const o = new Uint8Array(w * h), c = Math.cos(turn), s = Math.sin(turn), X = w / 2, Y = h / 2;
  for (const [x0, y0, a, b, z, q] of showers) { const x = X + (x0 - X) * c - (y0 - Y) * s + dx, y = Y + (x0 - X) * s + (y0 - Y) * c + dy, R = 1.3 * Math.max(a, b), cq = Math.cos(q + turn), sq = Math.sin(q + turn);
    for (let j = Math.max(0, Math.floor(y - R)); j < Math.min(h, y + R); j++) for (let i = Math.max(0, Math.floor(x - R)); i < Math.min(w, x + R); i++) { const u = ((i - x) * cq + (j - y) * sq) / a, v = ((j - y) * cq - (i - x) * sq) / b, k = z * (1.25 - u * u - v * v) * 4; if (k > o[j * w + i] && k > 40) o[j * w + i] = Math.min(255, k); } }
  return o; };
const w = 720, h = 520, off = (a, b) => { let s = 0, n = 0; for (let i = 0; i < a.length; i++) if (a[i] || b[i]) { s += Math.abs(a[i] - b[i]); n++; } return s / n / 4; };

// Squares are measured, and made into what they were made of: nearer to it than the squares are, no higher than its peaks, and dry where it was
{
  const t = rain(w, h, 0, 0);
  for (const k of [1, 2, 3, 4]) {
    const f = new Uint8Array(w * h); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const a = Math.min(w - 1, Math.floor(x / k) * k + (k >> 1)), b = Math.min(h - 1, Math.floor(y / k) * k + (k >> 1)); f[y * w + x] = Math.round(t[b * w + a] / 20) * 20; }
    assert.strictEqual(W.squares(f, w, h), k); const s = W.smooth(f, w, h, k); if (k > 1) assert(off(s, t) < off(f, t) * 0.9, `${k}: ${off(s, t)} for ${off(f, t)}`);
    close(Math.max(...s.subarray(0, 60000)), Math.max(...f.subarray(0, 60000)), 26, "the peaks"); }
  const one = new Uint8Array(w * h); for (let y = 200; y < 204; y++) one.fill(160, y * w + 300, y * w + 304); const s = W.smooth(one, w, h, 4); assert(s[202 * w + 302] > 105, "a single square: " + s[202 * w + 302]); assert.strictEqual(s[150 * w + 302], 0);
  const q = W.softer(t, w, h, 10); assert.deepStrictEqual([q.w, q.h, q.a.length], [180, 130, 23400]); close(q.a.reduce((a, b) => a + b) * 16 / t.reduce((a, b) => a + b), 1, 0.05, "softer keeps the rain");
}

// Which pictures are new: one an hour, shown six times, and a quarter of an hour old when it came; the country missing from some; ten-minute ones; and since when the first has been there
{
  const pic = (s, n = 5000) => { const a = new Uint8Array(20000); let k = s; for (let i = 0; i < n; i++) { k = (k * 1103515245 + 12345) & 0x7fffffff; a[k % 20000] = 40 + k % 100; } return a; }, dry = new Uint8Array(20000);
  const is = (f, want) => { const r = W.kinds(Array.from({ length: 13 }, (_, i) => { const a = f(i); return { t: 1e9 + 600 * i, a: [a], n: a.filter(Boolean).length }; })); assert.strictEqual(r.of.map(g => (g.t - 1e9) / 60 + "x" + g.all.length).join(" ") + " every " + r.every / 60, want); }, hour = i => Math.floor((i + 4) / 6);
  is(i => pic(1 + hour(i)), "-55x2 5x6 65x5 every 60"); is(i => i % 6 === 4 ? dry : pic(1 + hour(i)), "-55x2 5x5 65x4 every 60"); is(i => (i + 4) % 6 > 1 ? dry : pic(1 + hour(i)), "-55x1 5x2 65x2 85x2 every 60");
  is(i => pic(1 + i), Array.from({ length: 13 }, (_, i) => i * 10 + "x1").join(" ") + " every 10"); is(i => dry, "0x13 every 0"); is(i => i === 12 ? dry : pic(1 + hour(i)), "-55x2 5x6 65x4 every 60");
  is(i => { const a = pic(1 + hour(i)); for (let k = i; k < 20000; k += 1200) a[k] = 41 + i; return a; }, "-55x2 5x6 65x5 every 60");
  is(i => i < 6 ? pic(1 + i, 60) : dry, "0x1 10x1 20x1 30x1 40x1 50x1 60x7 every 10"); is(i => pic(i < 7 ? 1 : 2), "-15x7 55x6 every 70"); assert.deepStrictEqual(W.kinds([]), { of: [], every: 0 });
}

// Which way it went: carried, turned, ten minutes and an hour apart; half-way there it is what it was, much nearer than one fading into the other
const half = (A, B, F, q = 8) => { const o = new Uint8Array(w * h); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { let u = 0, v = 0; if (F) { u = W.level(F.u, F.w, F.h, (x + .5) / q - .5, (y + .5) / q - .5) * q; v = W.level(F.v, F.w, F.h, (x + .5) / q - .5, (y + .5) / q - .5) * q; }
  const at = (P, X, Y) => P[Math.max(0, Math.min(h - 1, Math.round(Y))) * w + Math.max(0, Math.min(w - 1, Math.round(X)))]; o[y * w + x] = (at(A, x - u / 2, y - v / 2) + at(B, x + u / 2, y + v / 2)) / 2; } return o; };
for (const [dx, dy, turn, s, most] of [[12, 5, 0, 600, 0.4], [-9, -14, 0, 600, 0.4], [70, -20, 0, 3600, 0.3], [-55, 60, 0, 3600, 0.3], [40, 10, 0.12, 3600, 0.6]]) {
  const A = rain(w, h, -dx / 2, -dy / 2, -turn / 2), B = rain(w, h, dx / 2, dy / 2, turn / 2), M = rain(w, h, 0, 0), F = W.movement(W.cells(A, w, h, 8), W.cells(B, w, h, 8), 3.9, s); let e = 0, n = 0;
  for (let y = 0; y < F.h; y++) for (let x = 0; x < F.w; x++) { const k = M[(8 * y + 4) * w + 8 * x + 4]; if (!k) continue; const X = 8 * x + 4 - w / 2, Y = 8 * y + 4 - h / 2; e += k * Math.hypot(8 * F.u[y * F.w + x] - (dx - Y * turn), 8 * F.v[y * F.w + x] - (dy + X * turn)); n += k; }
  close(e / n, 0, 1.5 + 0.08 * Math.hypot(dx, dy) + 100 * turn, `carried ${dx}, ${dy}, turned ${turn}`); assert(off(half(A, B, F), M) < most * off(half(A, B), M), `half-way ${dx}, ${dy}: ${off(half(A, B, F), M)} for ${off(half(A, B), M)}`);
  // On from B it is where it will be by then
  const D = W.drift(F), C = rain(w, h, dx, dy, turn), on = new Uint8Array(w * h); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { let p = (x + .5) / 8 - .5, q = (y + .5) / 8 - .5; for (let i = 0; i < 4; i++) { const u = W.level(D.u, D.w, D.h, p, q), v = W.level(D.v, D.w, D.h, p, q); p -= u / 8; q -= v / 8; } const X = Math.round((p + .5) * 8 - .5), Y = Math.round((q + .5) * 8 - .5); on[y * w + x] = X < 0 || Y < 0 || X >= w || Y >= h ? 0 : B[Y * w + X]; }
  assert(off(on, C) < 0.75 * off(B, C), `on from there ${dx}, ${dy}: ${off(on, C)} for ${off(B, C)}`);
}
{ const A = W.cells(rain(w, h, 0, 0), w, h, 8), F = W.movement(A, A, 3.9, 3600), D = W.cells(new Uint8Array(w * h), w, h, 8), G = W.movement(D, D, 3.9, 3600), H = W.movement(A, D, 3.9, 600);
  assert(F.u.every(x => Math.abs(x) < 0.9) && F.v.every(x => Math.abs(x) < 0.9) && F.u.reduce((a, b) => a + Math.abs(b), 0) < 0.08 * F.u.length, "what stands still"); for (const f of [G, H]) assert(f.u.every(Number.isFinite) && Math.max(...f.u.map(Math.abs)) < 8, "none at all"); }
// With the wind, an hour apart, on a day when most showers have gone by then and others have formed: carried as the forecast says, and as much faster or slower as all of it went; the
// pictures by themselves say something else each time. And two of a quarter of an hour: there each part goes its own way as well
{
  const v7 = { z: 7, x: [125, 127], y: [77, 78], box: [174.4, -38.65, 178.8, -35.95] }, g = W.ground(v7), w = g.w, h = g.h, km = g.km, k = 1 / 3600 / km, box = [160.2, -47.9, 179.9, -30.5];
  const air = (E, N) => ({ from: 0, box, nx: 7, ny: 7, u: Array.from({ length: 18 }, () => new Array(49).fill(E)), v: Array.from({ length: 18 }, () => new Array(49).fill(N)) });
  // How far that is, in cells of eight dots; between two hours, and past the last one
  const P = W.carried(air(45, -5), g, 3600, 7200), mid = Math.floor(P.u.length / 2 + g.w / 16); close(P.u[mid] * 8 * km, 45, 0.8, "to the east in an hour"); close(P.v[mid] * 8 * km, 5, 0.2, "and to the south");
  const two = air(0, 0); two.u[3].fill(40); two.u[4].fill(60); close(W.carried(two, g, 3 * 3600, 4 * 3600).u[mid] * 8 * km, 50, 0.9, "from one hour to the next"); close(W.carried(two, g, 90 * 3600, 91 * 3600).u[mid], 0, 1e-6, "after the last");
  const east = air(0, 0); for (const r of east.u) for (let i = 0; i < 49; i++) r[i] = 10 * (i % 7); const e = W.carried(east, g, 0, 3600), W8 = g.w / 8; for (const x of [5, 80, 150]) close(e.u[40 * W8 + x] * 8 * km, 10 * (((g.x + 8 * x + 4) / 65536 * 360 - 180 - box[0]) / (box[2] - box[0]) * 6), 1, "from place to place");
  const north = air(0, 0); for (const r of north.u) for (let i = 0; i < 49; i++) r[i] = 10 * Math.floor(i / 7); const o = W.carried(north, g, 0, 3600), lat = y => Math.atan(Math.sinh(Math.PI * (1 - 2 * (g.y + 8 * y + 4) / 65536))) * 180 / Math.PI;
  for (const y of [5, 60, 100]) close(o.u[y * W8 + 70] * 8 * 40075 * Math.cos(lat(y) * Math.PI / 180) / 65536, 10 * (box[3] - lat(y)) / (box[3] - box[1]) * 6, 0.05, "from north to south");
  // Showers: { x, y, how large, from when to when }; where they are at a time (hours), as they go E km/h to the east and N to the north
  const day = (n, lasts) => Array.from({ length: n }, () => { const t = dice(5, -1); return [dice(w * 1.4, -w * 0.4), dice(h * 1.1, -h * 0.1), dice(14, 4), t, t + dice(lasts, lasts / 3)]; });
  const sky = (l, t, E, N) => { const o = new Uint8Array(w * h); for (const [x0, y0, r, a, b] of l) { if (t < a || t > b) continue; const x = x0 + E * t / km, y = y0 - N * t / km, q = r * Math.sin(Math.PI * (t - a) / (b - a)) ** 0.5; if (!(q > 1)) continue;
    for (let j = Math.max(0, Math.ceil(y - q)); j < Math.min(h, y + q); j++) for (let i = Math.max(0, Math.ceil(x - q)); i < Math.min(w, x + q); i++) { const d = Math.hypot(i - x, j - y) / q; if (d < 1) o[j * w + i] = Math.max(o[j * w + i], 60 + 90 * (1 - d)); } } return o; };
  const mean = a => a.reduce((x, y) => x + y) / a.length * 8 * km, off = []; let own = 0;
  for (let turn = 0; turn < 5; turn++) { const l = day(900, 0.8), A = W.cells(sky(l, 1, 43, -5), w, h, 8), B = W.cells(sky(l, 2, 43, -5), w, h, 8), F = W.along(A, B, 8 * km, 3600, W.carried(air(46, -3), g, 3600, 7200)); off.push(Math.hypot(mean(F.u) - 43, mean(F.v) - 5));
    const M = W.movement(A, B, 8 * km, 3600); own = Math.max(own, Math.hypot(M.g[0] * 8 * km - 43, M.g[1] * 8 * km - 5)); }
  assert(Math.max(...off) < 6, "showers that come and go, with the wind: " + off.map(x => x.toFixed(1))); assert(own > 25, "and by themselves: " + own);
  // A band of rain that goes slower than the wind and stays what it is: the pictures have their say
  { const l = day(260, 60).map(x => [x[0], x[1], x[2] * 1.5, -40, 40]), F = W.along(W.cells(sky(l, 1, 38, 6), w, h, 8), W.cells(sky(l, 2, 38, 6), w, h, 8), 8 * km, 3600, W.carried(air(48, 0), g, 3600, 7200)); close(mean(F.u), 38, 3.5, "a band, to the east"); close(-mean(F.v), 6, 3.5, "a band, to the north");
    close(F.more[0] * 8 * km, -10, 4, "on top of the wind"); }
  // Ten minutes apart, where the lower half of the sky goes faster than the wind has it: 64 km/h, not 40
  { const l = day(700, 60).map(x => [x[0], x[1], x[2], -40, 40]), halves = (up, low) => { const o = sky(l, up, 40, 0); o.set(sky(l, low, 40, 0).subarray((h >> 1) * w), (h >> 1) * w); return W.cells(o, w, h, 8); };
    const F = W.along(halves(1, 1), halves(1 + 1 / 6, 1 + 1.6 / 6), 8 * km, 600, W.carried(air(44, 0), g, 3600, 4200)), row = y => { let s = 0; for (let x = 20; x < W8 - 20; x++) s += F.u[y * W8 + x]; return s / (W8 - 40) * 8 * km * 6; };
    close(row(20), 40, 7, "the upper half"); close(row(h / 8 - 20), 64, 10, "the lower half"); }
  const still = W.along(W.cells(new Uint8Array(w * h), w, h, 8), W.cells(new Uint8Array(w * h), w, h, 8), 8 * km, 3600, P); assert(still.more.every(x => x === 0) && still.u.every((x, i) => x === P.u[i]), "no rain at all: the wind");
}
console.log("fine");
