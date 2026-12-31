// rain-worker.js - the rain radar's pictures worked on away from the page (web/tab-rain.js asks, and shows what comes).
//
//   sharp    RainViewer's tiles are fetched plain, as the radars' own squares. Each colour is turned back into how strong the echo
//            was (dBZ), and the squares into one smooth height of rain: the page draws the edges of its colours out of that at its
//            own dots, as sharp as the screen, where a picture made larger has only its own blur
//   smooth   a picture comes every ten minutes, but for New Zealand it is mostly the same one again for an hour. The ones with
//            something new are told from those that only come again, and from one to the next the rain is carried along with the
//            wind that the forecast has at the height of the clouds; and for a while on from the last
//   ahead    with a key of the tablet's own, Rainbow Weather's prediction: pictures like any other, of times to come
//
// Heights of rain are kept in 8 bits, a quarter of a dBZ each, from 0. tests/rain_try.js has all of it but the fetching run in node.
"use strict";

// --- What the colours say ------------------------------------------------------------------------------------------------------------
// RainViewer's one scheme, "Universal Blue" (rainviewer.com/files/rainviewer_api_colors_table.csv, December 2026): from -10 dBZ to 14
// the more solid the stronger, each with an alpha of its own, and from 15 dBZ to 65 solid
const FAINT = "14 19 1e 24 29 2e 34 39 3e 44 49 4e 54 59 5e 64 6e 78 82 8c 96 a0 aa b4 be".split(" ").map(x => parseInt(x, 16)),
  SOLID = ("88ddee 6cd1eb 51c5e8 36bae5 1baee2 00a3e0 009ad5 0091ca 0088bf 007fb4 0077aa 0070a3 00699c 006295 005b8e 005588 005180 004e78 004a70 004768 " +
    "ffee00 ffe000 ffd200 ffc500 ffb700 ffaa00 ff9f00 ff9500 ff8b00 ff8100 ff4400 f23600 e62800 d91b00 cd0d00 c10000 a80000 8f0000 760000 5d0000 " +
    "ffaaff ff9fff ff95ff ff8bff ff81ff ff77ff ff6cff ff62ff ff58ff ff4eff ffffff").split(" ").map(x => [0, 2, 4].map(i => parseInt(x.substr(i, 2), 16)));
const byAlpha = Uint8Array.from({ length: 256 }, (_, a) => { let k = 0; while (k < 24 && Math.abs(FAINT[k + 1] - a) < Math.abs(FAINT[k] - a)) k++; return a ? Math.max(0, k - 10) * 4 : 0; });
const known = new Map();                // solid colours met before: their height, and 256 more for one that is none of RainViewer's
function bySolid(c) {
  let v = known.get(c);
  if (v !== undefined) return v;
  let near = Infinity, at = 0;
  SOLID.forEach(([r, g, b], i) => { const d = ((c & 255) - r) ** 2 + ((c >> 8 & 255) - g) ** 2 + ((c >> 16 & 255) - b) ** 2; if (d < near) { near = d; at = i; } });
  v = Math.min(255, (15 + at) * 4) + (near > 900 ? 256 : 0);
  if (known.size > 4000) known.clear();
  known.set(c, v);
  return v;
}
// The part [x0, x1) x [y0, y1) of a tile (its dots in 32 bits each, size to a row) as heights, into out from o on (w to a row), each dot k x k.
// Gives how many have rain, and how many of those a colour that isn't RainViewer's
function rainViewer(p, size, [x0, y0, x1, y1], out, w, o, k = 1) {
  let last = 0, v = 0, any = 0, odd = 0;
  for (let y = y0; y < y1; y++) for (let x = x0, i = y * size + x0, j = o + (y - y0) * k * w; x < x1; x++, i++, j += k) {
    const c = p[i];
    if (c !== last) { last = c; v = c >>> 24 === 255 ? bySolid(c & 0xffffff) : byAlpha[c >>> 24]; }
    if (!v) continue;
    any++; if (v > 255) odd++;
    for (let b = 0; b < k; b++) for (let a = 0; a < k; a++) out[j + b * w + a] = v;
  }
  return [any, odd];
}
// Rainbow Weather's plain ones (color=dbz_u8): dBZ + 32 in red, and 128 more for snow; see-through where nothing is known
function rainbow(p, size, [x0, y0, x1, y1], out, w, o, k = 1) {
  let any = 0;
  for (let y = y0; y < y1; y++) for (let x = x0, i = y * size + x0, j = o + (y - y0) * k * w; x < x1; x++, i++, j += k) {
    const c = p[i], v = c >>> 24 ? Math.max(0, Math.min(255, ((c & 127) - 32) * 4)) : 0;
    if (!v) continue;
    any++;
    for (let b = 0; b < k; b++) for (let a = 0; a < k; a++) out[j + b * w + a] = v;
  }
  return [any, 0];
}

// --- From squares to a smooth height ------------------------------------------------------------------------------------------------
// How many dots wide the radars' own squares are: no two changes along a row are less than one apart, but for a few by the way they were laid
function squares(f, w, h) {
  const n = new Int32Array(17); let all = 0;
  for (let y = 0; y < h; y += 2) for (let x = 1, o = y * w, from = 0, was = f[o]; x < w; x++) { const v = f[o + x]; if (v === was) continue; if (from && (was || v)) { n[Math.min(16, x - from)]++; all++; } from = x; was = v; }
  if (all < 200) return 2;
  for (let i = 1, s = 0; i < 17; i++) if ((s += n[i]) >= all * 0.1) return i;
  return 2;
}
// f with the weights k (the middle one, and those to either side of it) along its rows and then its columns, in 8 bits; what is dry is passed over
function weighed(f, w, h, k) {
  const r = k.length - 1, t = new Float32Array(w * h), o = new Uint8ClampedArray(w * h), row = new Float32Array(w + 2 * r), wet = new Uint8Array(h);
  for (let y = 0; y < h; y++) { const p = y * w; let any = 0; for (let x = 0; x < w; x++) any |= row[r + x] = f[p + x]; if (!any) continue;
    wet[y] = 1; row.fill(f[p], 0, r); row.fill(f[p + w - 1], r + w);
    for (let x = 0; x < w; x++) { const c = x + r; let v = row[c] * k[0]; for (let i = 1; i <= r; i++) v += (row[c - i] + row[c + i]) * k[i]; t[p + x] = v; } }
  const s = new Float32Array(w);
  for (let y = 0; y < h; y++) { let any = false; s.fill(0);
    for (let i = -r; i <= r; i++) { const a = Math.max(0, Math.min(h - 1, y + i)); if (!wet[a]) continue; any = true; const p = a * w, q = k[Math.abs(i)]; for (let x = 0; x < w; x++) s[x] += t[p + x] * q; }
    if (any) o.set(s, y * w); }
  return new Uint8Array(o.buffer);
}
const bell = (s, r) => { const k = Float32Array.from({ length: r + 1 }, (_, i) => Math.exp(-i * i / (2 * s * s))), all = 2 * k.reduce((x, y) => x + y) - k[0]; return k.map(x => x / all); };
// The squares made smooth without their peaks lost: a blur, and what it took given back, blurred, twice; which in one is this
function smooth(f, w, h, square) {
  const s = Math.max(0.6, square * 0.55), r = Math.ceil(4 * s), a = bell(s, r), b = bell(s * Math.SQRT2, r), c = bell(s * Math.sqrt(3), r); return weighed(f, w, h, a.map((x, i) => 3 * x - 3 * b[i] + c[i]));
}
// A blur s dots wide, of a picture a quarter as large each way: { a, w, h }
function softer(f, w, h, s) {
  const W = w >> 2, H = h >> 2, q = new Uint8Array(W * H); for (let y = 0, o = 0; y < H; y++) for (let x = 0; x < W; x++, o++) { let v = 0; for (let j = 0; j < 4; j++) for (let i = 0, p = (4 * y + j) * w + 4 * x; i < 4; i++) v += f[p + i]; q[o] = v >> 4; }
  s = Math.max(0.6, s / 4); return { a: weighed(q, W, H, bell(s, Math.ceil(2.6 * s))), w: W, h: H };
}

// --- Which pictures are pictures of their own -----------------------------------------------------------------------------------------
// l: small tiles of each of RainViewer's times, oldest first: { t, a: [each one's heights], n: how many dots have rain }. The same picture often
// comes six times until the radars' next is there, and now and then the whole country is missing from one. Gives { of, every }: of, the
// ones with something new, { t, all: [every time it came] }, where t is when it was taken; every, how many seconds are usually between.
// That is when it came first; but the picture an hour that New Zealand's come in is a quarter of an hour old by then (held against
// MetService's own on 31 December 2026: 13:05's, 14:05's and 15:05's came as 13:20's, 14:20's and 15:20's, and lay within 2 km of theirs)
function kinds(l) {
  const HOUR = 4200, LATE = 900, much = 300;
  // Missing: next to nothing in it, where the one before and the one after it are full of rain (for the newest, the one before alone)
  const near = (i, d) => { for (let j = i + d; l[j] && Math.abs(l[j].t - l[i].t) <= HOUR; j += d) if (l[j].n >= much) return l[j].n; return 0; };
  const there = l.filter((p, i) => { const a = near(i, -1), b = near(i, 1), m = i === l.length - 1 ? a : i === 0 ? b : Math.min(a, b); return !(m >= much && p.n < m * 0.04); });
  // Another: real ones ten minutes apart differ in more than half of the dots with rain, and one of New Zealand's ten radars is a tenth of them
  const other = (p, q) => { let d = 0; const most = Math.max(4, Math.min(p.n, q.n) * 0.06); return p.a.some((a, k) => { const b = q.a[k]; for (let i = 0; i < a.length; i++) if (a[i] !== b[i] && ++d > most) return true; return false; }); };
  const of = [];
  for (const p of there) { const g = of[of.length - 1]; if (g && !other(g.p, p)) g.all.push(p.t); else of.push({ t: p.t, all: [p.t], p }); }
  const gaps = of.slice(2).map((g, i) => g.t - of[i + 1].t).sort((a, b) => a - b), last = l.length ? l[l.length - 1].t : 0;
  let every = gaps.length ? gaps[gaps.length >> 1] : 0;
  if (!every && of.length === 2) { const m = Math.max(of[1].t - of[0].t, last - of[1].t); every = m >= 1200 ? Math.max(3600, m) : m || 600; }
  // The first one was there before the first time here: it is as much older than the second as they are apart
  if (of.length > 1 && every) of[0].t = Math.min(of[0].t, of[1].t - every);
  const late = every >= 3000 ? LATE : 0;
  return { of: of.map(({ t, all }) => ({ t: t - late, all })), every };
}

// --- Which way the rain went -----------------------------------------------------------------------------------------------------------
// The picture in cells of q x q dots, 0 to 1 by how hard it rains there
function cells(f, w, h, q) {
  const W = Math.floor(w / q), H = Math.floor(h / q), a = new Float32Array(W * H), k = 1 / (q * q * 160);
  for (let y = 0; y < H * q; y++) for (let x = 0, i = y * w, o = Math.floor(y / q) * W; x < W; x++) { let s = 0; for (let j = 0; j < q; j++, i++) if (f[i] > 28) s += f[i] - 28; a[o + x] += s * k; }
  return { w: W, h: H, a };
}
const half = p => { const w = p.w >> 1, h = p.h >> 1, a = new Float32Array(w * h); for (let y = 0, o = 0; y < h; y++) for (let x = 0; x < w; x++, o++) { const i = 2 * y * p.w + 2 * x; a[o] = (p.a[i] + p.a[i + 1] + p.a[i + p.w] + p.a[i + p.w + 1]) / 4; } return { w, h, a }; };
// Each cell the sum of those up to r away
function sums(a, w, h, r, t) {
  for (let y = 0; y < h; y++) { const o = y * w; let s = 0; for (let x = 0; x < Math.min(r, w); x++) s += a[o + x]; for (let x = 0; x < w; x++) { if (x + r < w) s += a[o + x + r]; t[o + x] = s; if (x >= r) s -= a[o + x - r]; } }
  const s = new Float32Array(w); for (let y = 0; y < Math.min(r, h); y++) for (let x = 0; x < w; x++) s[x] += t[y * w + x];
  for (let y = 0; y < h; y++) { const i = y * w, on = (y + r) * w, off = (y - r) * w; if (y + r < h) for (let x = 0; x < w; x++) s[x] += t[on + x]; for (let x = 0; x < w; x++) a[i + x] = s[x]; if (y >= r) for (let x = 0; x < w; x++) s[x] -= t[off + x]; }
}
// The shapes in it alone, less the mean of what is up to r cells round them: the edge of what the radars reach stands still, showers don't
function shapes(p, r) {
  const { w, h } = p, n = w * h, m = Float32Array.from(p.a), t = new Float32Array(n), a = new Float32Array(n); sums(m, w, h, r, t);
  for (let y = 0, i = 0; y < h; y++) { const b = Math.min(h - 1, y + r) - Math.max(0, y - r) + 1; for (let x = 0; x < w; x++, i++) a[i] = p.a[i] - m[i] / (b * (Math.min(w - 1, x + r) - Math.max(0, x - r) + 1)); }
  return { w, h, a };
}
// p where it lies half a cell on (s = 1) or back (s = -1): along x, along y, along both
function halves(p, s) {
  const { w, h, a } = p, o = [a, 0, 0, 0].map((x, i) => i ? new Float32Array(w * h) : x);
  for (let y = 0, i = 0; y < h; y++) { const up = Math.max(0, Math.min(h - 1, y - s)) * w; for (let x = 0; x < w; x++, i++) { const l = Math.max(0, Math.min(w - 1, x - s)), c = a[i], b = a[y * w + l], d = a[up + x]; o[1][i] = (c + b) / 2; o[2][i] = (c + d) / 2; o[3][i] = (c + b + d + a[up + l]) / 4; } }
  return o;
}
// p with every cell taken from k times the movement (u, v) away
function moved(p, u, v, k) {
  const { w, h, a } = p, o = new Float32Array(w * h);
  for (let y = 0, i = 0; y < h; y++) for (let x = 0; x < w; x++, i++) o[i] = level(a, w, h, x + k * u[i], y + k * v[i]);
  return { w, h, a: o };
}
function level(a, w, h, X, Y) {
  X = X < 0 ? 0 : X > w - 1.001 ? w - 1.001 : X; Y = Y < 0 ? 0 : Y > h - 1.001 ? h - 1.001 : Y;
  const x = X | 0, y = Y | 0, p = X - x, q = Y - y, j = y * w + x;
  return (a[j] * (1 - p) + a[j + 1] * p) * (1 - q) + (a[j + w] * (1 - p) + a[j + w + 1] * p) * q;
}
// Movements tried one after another, by whole cells, A's half of the way on and B's half of it back. How like the two are then, from -1 to 1:
// everywhere at once; and for those that do nearly as well as the best, near each cell (r1) and wider about it (r2) as well. The movement of
// a cell is the one best in all three together. pairs: [A, B, how much it counts]: what came before or after goes the same way, mostly
function search(pairs, R, near, r1, r2, weigh, far) {
  const { w, h } = pairs[0][0], n = w * h, t = new Float32Array(n), S = 2 * R + 1, P = pairs.map(([a, b, k]) => {
    const e = [a, b].map(q => { const l = q.a.map(x => x * x / 2), m = Float32Array.from(l); sums(l, w, h, r1, t); sums(m, w, h, r2, t); return [l, m]; });
    let s = 1e-6; for (let i = 0; i < n; i++) s += (a.a[i] ** 2 + b.a[i] ** 2) / 2; return { a: halves(a, 1), b: halves(b, -1), k, e, s }; });
  // every cell's likeness for one movement, into c; gives their sum
  const like = (p, dx, dy, c) => { const k = (dx & 1) + 2 * (dy & 1), A = p.a[k], B = p.b[k], mx = dx >> 1, my = dy >> 1, y0 = Math.max(my, -my), x0 = Math.max(mx, -mx); let s = 0;
    if (c) c.fill(0); for (let y = y0; y < h - y0; y++) { const i = (y - my) * w - mx, j = (y + my) * w + mx, o = y * w; if (c) for (let x = x0; x < w - x0; x++) s += c[o + x] = A[i + x] * B[j + x]; else for (let x = x0; x < w - x0; x++) s += A[i + x] * B[j + x]; } return s; };
  const all = new Float32Array(S * S).fill(-9); let top = -9, g = [0, 0];
  for (let y = -R; y <= R; y++) for (let x = -R; x <= R; x++) { const d = (x * x + y * y) / (R * R); if (d > 1) continue; let s = -far * d; for (const p of P) s += p.k * like(p, x, y) / p.s; all[(y + R) * S + x + R] = s; if (s > top) { top = s; g = [x, y]; } }
  const u = new Float32Array(n).fill(g[0]), v = new Float32Array(n).fill(g[1]), sure = new Float32Array(n), best = new Float32Array(n).fill(-9), at = new Int16Array(n).fill(-1), N = Math.min(near, R), T = 2 * N + 1, of = [], c = new Float32Array(n), d = new Float32Array(n);
  const f1 = 5e-4 * (2 * r1 + 1) ** 2, f2 = 5e-4 * (2 * r2 + 1) ** 2, full = P.reduce((s, p) => s + p.k, 0) * (2 + weigh);
  for (let y = -N; y <= N; y++) for (let x = -N; x <= N; x++) {
    const X = g[0] + x, Y = g[1] + y, G = Math.abs(X) > R || Math.abs(Y) > R ? -9 : all[(Y + R) * S + X + R];
    if (G <= -9 || x * x + y * y > (N + 0.5) ** 2) { of.push(null); continue; }
    const s = new Float32Array(n).fill(weigh * G), k = of.push(s) - 1;
    // (measured by how much rain there is where each of the two was taken from: else a strong shower near by would draw everything to it)
    const mx = X >> 1, my = Y >> 1, in_ = (a, m) => a < 0 ? 0 : a >= m ? m - 1 : a;
    for (const p of P) { like(p, X, Y, c); d.set(c); sums(c, w, h, r1, t); sums(d, w, h, r2, t); const [[a1, a2], [b1, b2]] = p.e;
      for (let y = 0, i = 0; y < h; y++) { const ya = in_(y - my, h) * w, yb = in_(y + my, h) * w; for (let x = 0; x < w; x++, i++) { const a = ya + in_(x - mx, w), b = yb + in_(x + mx, w); s[i] += p.k * (c[i] / (a1[a] + b1[b] + f1) + d[i] / (a2[a] + b2[b] + f2)); } } }
    for (let i = 0; i < n; i++) if (s[i] > best[i]) { best[i] = s[i]; at[i] = k; }
  }
  // Between whole cells, by how the ones beside the best do; and how surely it is known: where there is rain to go by, and it fits
  for (let i = 0; i < n; i++) {
    const k = at[i]; if (k < 0) continue;
    const y = Math.floor(k / T), x = k % T, m = best[i], q = (a, b) => a < 0 || b < 0 || a >= T || b >= T || !of[b * T + a] ? null : of[b * T + a][i];
    const part = (a, b) => { const c = a === null || b === null ? 0 : a + b - 2 * m; return c < -1e-9 ? Math.max(-0.5, Math.min(0.5, (a - b) / (2 * c))) : 0; };
    u[i] = g[0] + x - N + part(q(x - 1, y), q(x + 1, y)); v[i] = g[1] + y - N + part(q(x, y - 1), q(x, y + 1));
    sure[i] = Math.max(0, Math.min(1, m / full)) ** 2 * Math.min(1, (P[0].e[0][0][i] + P[0].e[1][0][i]) / (2 * f1));
  }
  return { u, v, sure, g };
}
// The movement where it is known; and from there on, smoothly, to where it isn't; far from any, the one that everything has
function settle(M, w, h, g, turns = 50) {
  const { u: U, v: V, sure } = M, u = Float32Array.from(U), v = Float32Array.from(V), SM = 1, PULL = 0.01;
  for (let i = 0; i < u.length; i++) { u[i] = g[0] + (U[i] - g[0]) * sure[i]; v[i] = g[1] + (V[i] - g[1]) * sure[i]; }
  for (let t = 0; t < turns; t++) for (let b = 0; b < h; b++) { const y = t & 1 ? h - 1 - b : b; for (let a = 0; a < w; a++) { const x = t & 1 ? w - 1 - a : a, i = y * w + x, l = x ? i - 1 : i, r = x < w - 1 ? i + 1 : i, o = y ? i - w : i, d = y < h - 1 ? i + w : i, s = sure[i], k = 1 / (s + SM + PULL);
    u[i] = (s * U[i] + SM * (u[l] + u[r] + u[o] + u[d]) / 4 + PULL * g[0]) * k; v[i] = (s * V[i] + SM * (v[l] + v[r] + v[o] + v[d]) / 4 + PULL * g[1]) * k; } }
  return { u, v };
}
// From A to B, pictures in cells of km kilometres: { w, h, u, v }, how many cells each goes, as where it is half-way. s: seconds between the
// two; others: [A, B] of what came before and after, as long apart. Nothing goes faster than 120 km/h. By the pictures alone: for two that
// are near in time, where the forecast's wind isn't to be had
function movement(A, B, km, s, others = []) {
  let a = A, b = B, k = km, ot = others; const coarse = km < 5.5 && Math.min(A.w, A.h) >= 48, r = x => Math.max(1, Math.round(x / k)), sh = p => shapes(p, r(40));
  if (coarse) { a = half(A); b = half(B); k = 2 * km; ot = others.map(p => p.map(half)); }
  const R = Math.max(1, Math.ceil(120 * s / 3600 / k)), M = search([[sh(a), sh(b), 1], ...ot.map(p => [sh(p[0]), sh(p[1]), 0.5])], R, Math.max(2, Math.ceil(R * 0.45)), r(20), r(60), 4, 0.05);
  let F = settle(M, a.w, a.h, M.g); if (!coarse) return { w: a.w, h: a.h, u: F.u, v: F.v, g: M.g };
  // Twice as fine, and what is over then looked for once more, near by
  const { w, h } = A, n = w * h, u = new Float32Array(n), v = new Float32Array(n); k = km;
  for (let y = 0, i = 0; y < h; y++) for (let x = 0; x < w; x++, i++) { u[i] = 2 * level(F.u, a.w, a.h, (x - 0.5) / 2, (y - 0.5) / 2); v[i] = 2 * level(F.v, a.w, a.h, (x - 0.5) / 2, (y - 0.5) / 2); }
  const m = search([[moved(sh(A), u, v, -0.5), moved(sh(B), u, v, 0.5), 1]], 2, 2, r(14), r(28), 0, 0), g = [2 * M.g[0], 2 * M.g[1]];
  for (let i = 0; i < n; i++) { m.u[i] += u[i]; m.v[i] += v[i]; }
  F = settle(m, w, h, g); return { w, h, u: F.u, v: F.v, g };
}

// On from the last picture: the movement of the last two, as it lies where the rain is by now, half their time later
function drift(F) {
  const n = F.w * F.h, u = new Float32Array(n), v = new Float32Array(n);
  for (let y = 0, i = 0; y < F.h; y++) for (let x = 0; x < F.w; x++, i++) { u[i] = level(F.u, F.w, F.h, x - F.u[i] / 2, y - F.v[i] / 2); v[i] = level(F.v, F.w, F.h, x - F.u[i] / 2, y - F.v[i] / 2); }
  return { w: F.w, h: F.h, u, v };
}

// --- With the wind -----------------------------------------------------------------------------------------------------------------------
// On a day of showers two pictures an hour apart have little in common: most of what was there has gone, and others have formed. What looks
// alike in them says nothing of the way they went (on 31 December 2026, over a day of MetService's own pictures, the search above sent
// them north at 53 km/h once, and down to the south-east the hour before, when they went east all day). Rain goes with the wind some 1.5 to
// 3 km up, and the forecast has that, right to a few km/h all of that day: fields.py's aloft(), { from, box, nx, ny, u, v }, by the hour, km/h to the
// east and to the north. How far it takes each cell of the ground g between two times, in cells: { u, v }
function carried(wind, g, t0, t1) {
  const w = g.w / Q, h = g.h / Q, N = SIZE * 2 ** g.z, [W, S, E, T] = wind.box, { nx, ny } = wind, u = new Float32Array(w * h), v = new Float32Array(w * h), end = wind.u.length - 1;
  const at = Math.max(0, Math.min(end, ((t0 + t1) / 2 - wind.from) / 3600)), a = Math.floor(at), b = Math.min(end, a + 1), f = at - a;
  for (let y = 0, i = 0; y < h; y++) {
    const la = Math.atan(Math.sinh(Math.PI * (1 - 2 * (g.y + (y + 0.5) * Q) / N))), Y = (T - la * 180 / Math.PI) / (T - S) * (ny - 1), k = (t1 - t0) / 3600 * N / (40075 * Math.cos(la) * Q);
    for (let x = 0; x < w; x++, i++) {
      const X = ((g.x + (x + 0.5) * Q) / N * 360 - 180 - W) / (E - W) * (nx - 1), of = r => level(r[a], nx, ny, X, Y) * (1 - f) + level(r[b], nx, ny, X, Y) * f;
      u[i] = of(wind.u) * k; v[i] = -of(wind.v) * k;
    }
  }
  return { u, v };
}
// How much farther than that, or less far, all of it went together: the one movement, up to R cells, that makes the pairs most alike; far: how much more alike it has to make them for
// being R away. pairs: [A, B, how much it counts], each carried to half-way already
function together(pairs, R, far) {
  const S = 2 * R + 1, all = new Float32Array(S * S), of = pairs.map(([a, b, k]) => { let s = 1e-6; for (let i = 0; i < a.a.length; i++) s += (a.a[i] ** 2 + b.a[i] ** 2) / 2; return { a: halves(a, 1), b: halves(b, -1), k, s, w: a.w, h: a.h }; });
  let top = R * S + R;
  for (let y = -R; y <= R; y++) for (let x = -R; x <= R; x++) {
    let s = -far * (x * x + y * y) / (R * R || 1); const mx = x >> 1, my = y >> 1, k = (x & 1) + 2 * (y & 1), y0 = Math.max(my, -my), x0 = Math.max(mx, -mx);
    for (const p of of) { const A = p.a[k], B = p.b[k]; let q = 0; for (let b = y0; b < p.h - y0; b++) { const i = (b - my) * p.w - mx, j = (b + my) * p.w + mx; for (let a = x0; a < p.w - x0; a++) q += A[i + a] * B[j + a]; } s += p.k * q / p.s; }
    all[(y + R) * S + x + R] = s;
  }
  for (let i = 0; i < all.length; i++) if (all[i] > all[top]) top = i;
  const x = top % S, y = Math.floor(top / S), part = (a, b) => { const c = a + b - 2 * all[top]; return c < -1e-9 ? Math.max(-0.5, Math.min(0.5, (a - b) / (2 * c))) : 0; };
  return [x - R + (x && x < S - 1 ? part(all[top - 1], all[top + 1]) : 0), y - R + (y && y < S - 1 ? part(all[top - S], all[top + S]) : 0)];
}
// From A to B, s seconds apart, with that wind: { w, h, u, v }, and more, the [u, v] that all of it went on top of the wind. others: [A, B, their wind] of what came before
// or after, as long apart. Two that are near in time do have the same showers in them: there each part is looked for by itself as well
const NEAR = 1500;
function along(A, B, km, s, P, others = []) {
  const { w, h } = A, r = x => Math.max(1, Math.round(x / km)), way = (a, b, u, v) => [moved(shapes(a, r(40)), u, v, -0.5), moved(shapes(b, r(40)), u, v, 0.5)];
  const R = Math.max(1, Math.ceil(18 * s / 3600 / km)), more = together([[...way(A, B, P.u, P.v), 1], ...others.map(([a, b, p]) => [...way(a, b, p.u, p.v), 0.5])], R, 0.4);
  const u = P.u.map(a => a + more[0]), v = P.v.map(a => a + more[1]); if (s > NEAR) return { w, h, u, v, more };
  const F = settle(search([[...way(A, B, u, v), 1]], 2, 2, r(16), r(40), 1, 0.05), w, h, [0, 0]);
  return { w, h, u: u.map((a, i) => a + F.u[i]), v: v.map((a, i) => a + F.v[i]), more };
}

// --- The ground it is worked out for ---------------------------------------------------------------------------------------------------
// A view and what can come into it from outside within the hour, as far as its tiles go: a frame of dots of the world at its zoom, 512 to a
// tile. Q dots are a cell of the movement
const Q = 8, SIZE = 512;
function ground({ z, x: [x0, x1], y: [y0, y1], box: [w, s, e, n] }) {
  const N = SIZE * 2 ** z, X = lo => (lo + 180) / 360 * N, Y = la => (1 - Math.asinh(Math.tan(la * Math.PI / 180)) / Math.PI) / 2 * N;
  const l = Math.max(x0 * SIZE, Math.floor(X(w - 1.6))), t = Math.max(y0 * SIZE, Math.floor(Y(n + 1))), r = Math.min((x1 + 1) * SIZE, Math.ceil(X(e + 0.9))) & ~1, b = Math.min((y1 + 1) * SIZE, Math.ceil(Y(s - 1))) & ~1;
  const W = r - l & -Q, H = b - t & -Q, g = { z, x: r - W, y: b - H, w: W, h: H, km: 40075 * Math.cos((n + s) / 2 * Math.PI / 180) / N, tiles: [] };
  for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) if ((x + 1) * SIZE > g.x && x * SIZE < r && (y + 1) * SIZE > g.y && y * SIZE < b) g.tiles.push([x, y]);
  return g;
}
// What of a tile lies in it: [the part of the tile, in its own dots; where that begins in the frame's]
function part(g, [tx, ty], size) {
  const k = SIZE / size, a = Math.max(g.x, tx * SIZE), b = Math.max(g.y, ty * SIZE), c = Math.min(g.x + g.w, (tx + 1) * SIZE), d = Math.min(g.y + g.h, (ty + 1) * SIZE);
  return [[(a - tx * SIZE) / k, (b - ty * SIZE) / k, (c - tx * SIZE) / k, (d - ty * SIZE) / k], (b - g.y) * g.w + a - g.x, k];
}

// --- Fetching --------------------------------------------------------------------------------------------------------------------------
// RainViewer gives nobody more than 100 tiles a minute, and the page fetches a few of its own
const line = most => ({ most, on: 0, wait: [], times: [], shut: 0, later: null }), RV = line(88), RB = line(Infinity);
function next(l) {
  const t = Date.now(); l.times = l.times.filter(x => t - x < 60000);
  while (l.wait.length && l.on < (l === RV && way === 1 ? 12 : 6)) {
    if (l.times.length >= l.most || t < l.shut) { clearTimeout(l.later); l.later = setTimeout(next, 1000, l); return; }
    const w = l.wait.shift(); if (w.left()) { w.not(LEFT); continue; }
    l.on++; l.times.push(t); w.run().then(w.done, w.not).finally(() => { l.on--; next(l); });
  }
}
const inLine = (l, left, run) => new Promise((done, not) => { l.wait.push({ left, run, done, not }); next(l); });
const LEFT = new Error("left"), fault = (text, code) => Object.assign(new Error(text), { code });
// The forecast's wind at the height of the clouds, which the tablet's own program has; null where it isn't to be had
let aloft = null, aloftAt = -1e9;
async function windAloft() {
  if (aloft && performance.now() - aloftAt < 18e5) return aloft;
  const stop = new AbortController(), slow = setTimeout(() => stop.abort(), 20000);
  try { const r = await fetch("/api/tab/weather/aloft", { signal: stop.signal }), j = await r.json(); if (r.ok && j.u && j.u.length && j.v.length === j.u.length) { aloft = j; aloftAt = performance.now(); } }
  catch (e) { /* the one there was, or none */ } finally { clearTimeout(slow); }
  return aloft;
}
let easel = null, way = 0;              // way: 1, tiles from RainViewer itself; 2, through the tablet, where theirs aren't for a page to look into
async function dots(url) {              // a picture's dots, 32 bits each: { p, size }
  const stop = new AbortController(), slow = setTimeout(() => stop.abort(), 25000);
  try {
    const r = await fetch(url, { signal: stop.signal, referrerPolicy: "no-referrer" });
    if (!r.ok) throw fault(r.headers.get("X-Tropo") ? await r.text() : "HTTP " + r.status, r.status);
    const im = await createImageBitmap(await r.blob(), { premultiplyAlpha: "none", colorSpaceConversion: "none" }), { width: w, height: h } = im;
    if (w !== h || w > 1024) throw fault("That isn't a tile", 1);
    if (!easel || easel.canvas.width !== w) easel = new OffscreenCanvas(w, h).getContext("2d", { willReadFrequently: true });
    easel.clearRect(0, 0, w, h); easel.drawImage(im, 0, 0); im.close();
    return { p: new Uint32Array(easel.getImageData(0, 0, w, h).data.buffer), size: w };
  } catch (e) { throw e.code && e.name !== "AbortError" ? e : fault(e.name === "AbortError" ? "It took too long" : e.message, 0); }
  finally { clearTimeout(slow); }
}
async function rainTile(q, t, path, z, x, y, left) {
  for (let turn = 0; ; turn++) {
    const own = way ? way === 2 : turn & 1, url = own ? `/tab/rain/${t}/${z}/${x}/${y}.png` : `${q.host}${path}/${SIZE}/${z}/${x}/${y}/2/0_0.png`;
    try { const d = await inLine(RV, left, () => dots(url)); way = way || (own ? 2 : 1); return d; }
    catch (e) {
      if (e === LEFT || left()) throw LEFT;
      if (e.code === 429 && turn < 4) { RV.shut = Date.now() + 15000; continue; }
      if (turn || way && e.code) throw e;
    }
  }
}

// --- What was worked out before ----------------------------------------------------------------------------------------------------------
// All that the page has been given of a view, kept in the browser part's own store: the next time there is something to look at at once, and only what is new
// has to be fetched and worked on. book: by view, { list (the message), pics: key -> { a, soft, most }, moves: key -> { a, on, w, h, led } }
const book = new Map(), KEPT = 2;
const base = () => new Promise((ok, no) => { const r = indexedDB.open("tropo-rain", 1); r.onupgradeneeded = () => r.result.createObjectStore("views"); r.onsuccess = () => ok(r.result); r.onerror = r.onblocked = () => no(r.error); });
const within = async (how, f) => { const b = await base(); try { return await new Promise((ok, no) => { const r = f(b.transaction("views", how).objectStore("views")); r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error); }); } finally { b.close(); } };
async function keep(name) {
  const b = book.get(name), c = store.get(name); if (!b || !b.list || !b.pics.size) return;
  try { await within("readwrite", o => o.put({ v: KEPT, at: Date.now(), list: b.list, pics: [...b.pics], moves: [...b.moves], cells: [...c] }, name)); } catch (e) { /* the next time from the start, then */ }
}
// { kept: a view } asks for it: { old, list }, each { old, pic } and { old, move }, and { old, end: when that was, or 0 }
async function before({ kept: view }) {
  const say = (m, own) => postMessage(Object.assign({ old: view.name }, m), own || []); let at = 0;
  try {
    const k = book.has(view.name) ? null : await within("readonly", o => o.get(view.name)), g = ground(view), n = Date.now() / 1000;
    if (k && k.v === KEPT && k.list.ground.w === g.w && k.list.ground.h === g.h && k.list.ground.x === g.x && k.list.ground.y === g.y && Date.now() - k.at < 864e5 && !book.has(view.name)) {
      // (what was predicted for a time that has gone by says nothing any more)
      const list = Object.assign({}, k.list, { list: k.list.list.filter(p => p.real || p.t > n) }), has = new Set(list.list.map(p => p.k)), pics = new Map(k.pics.filter(([x]) => has.has(x))), moves = new Map(k.moves.filter(([x]) => x.split(">").every(y => has.has(y))));
      book.set(view.name, { list, pics, moves }); store.set(view.name, new Map(k.cells.filter(([x]) => has.has(x)))); at = k.at / 1000;
      say(list); for (const [x, p] of pics) say(Object.assign({ pic: x }, p)); for (const [x, p] of moves) say(Object.assign({ move: x }, p));
    }
  } catch (e) { /* there is none, or none to be had here */ }
  say({ end: at });
}

// --- What the page asks for ------------------------------------------------------------------------------------------------------------
// { kept: a view }: what was worked out of it before (before()). Then
// { n, host, frames: [[t, path]...], view: { name, z, x, y, box, tell: [[z, x, y]...] }, ahead: { at, steps } or null, have: { pics, moves } }.
// It gets { n, list } first, and then each { n, pic } and { n, move } it hasn't yet, as they come, and { n, done } or { n, fault } at the end.
// Another n, or a message without frames, and what was under way for the one before is left. A move says whether it was led by the wind: one that wasn't is
// not among those that the page has, and is worked out again when there is some
let asked = 0; const seen = new Map(), store = new Map();       // small tiles by place and time; cells of pictures by view and time
// The tiles that tell one time's picture from another's, put together: { t, a, n, odd }
const put = (t, l) => ({ t, a: l.map(s => s.a), n: l.reduce((s, x) => s + x.n, 0), odd: l.reduce((s, x) => s + x.odd, 0) });
async function small(q, [t, path], left) {
  return put(t, await Promise.all(q.view.tell.map(async ([z, x, y]) => {
    const k = [z, x, y, t].join("/"); let s = seen.get(k);
    if (!s) { const { p, size } = await rainTile(q, t, path, z, x, y, left), a = new Uint8Array(size * size), [n, odd] = rainViewer(p, size, [0, 0, size, size], a, size, 0); seen.set(k, s = { t, a, n, odd }); }
    return s; })));
}
// Those of times that were seen earlier and are no longer listed: by them it is known since when the first of the present ones has been there
function earlier(tell, start) {
  const out = []; for (const t of new Set([...seen.values()].map(s => s.t))) { const l = tell.map(k => seen.get([...k, t].join("/"))); if (t < start && l.every(Boolean)) out.push(put(t, l)); }
  return out;
}
async function answer(q) {
  const left = () => asked !== q.n, say = (m, own) => postMessage(Object.assign({ n: q.n }, m), own || []);
  try {
    let air; const wind = windAloft().then(w => { air = w; });
    const g = ground(q.view), path = new Map(q.frames), start = q.frames[0][0], frames = q.frames.slice().reverse(), told = []; let wrong = null;
    if (!store.has(q.view.name)) store.set(q.view.name, new Map());
    if (!book.has(q.view.name)) book.set(q.view.name, { list: null, pics: new Map(), moves: new Map() });
    // The newest picture by itself, shown before it is known what the others are; what was worked out for it serves again
    let first = null, listed = false; const land = { x: g.x, y: g.y, w: g.w, h: g.h, N: SIZE * 2 ** g.z, km: g.km };
    const worked = raw => { const most = new Uint32Array(64), a = smooth(raw, g.w, g.h, squares(raw, g.w, g.h)); for (let i = 0; i < raw.length; i += 5) most[raw[i] >> 2]++; return { raw, most, a }; };
    const alone = async t => {
      const l = await Promise.all(g.tiles.map(([x, y]) => early.get([t, x, y].join()))); if (left() || listed || l.some(d => !d)) return;
      const raw = new Uint8Array(g.w * g.h); l.forEach((d, i) => { const [of, o, k] = part(g, g.tiles[i], d.size); rainViewer(d.p, d.size, of, raw, g.w, o, k); });
      first = Object.assign(worked(raw), { t }); const soft = softer(first.a, g.w, g.h, 5 / g.km);
      say({ list: [{ k: "r" + t, t, real: true }], every: 0, asOf: t, ground: land }); say({ pic: "r" + t, a: first.a.slice(), most: first.most, soft }); };
    const mine = store.get(q.view.name), all_ = book.get(q.view.name), early = new Map(); for (const [k, s] of seen) if (s.t < start - 5400) seen.delete(k);
    const tell = f => small(q, f, left).then(s => told.push(s), e => { if (e === LEFT) throw e; wrong = e; });
    // One alone first, which finds the way to them; two, for the newest may not be out everywhere yet
    for (const f of frames.slice(0, 2)) if (!told.length) await tell(f);
    if (!told.length) throw wrong;
    // What is seen first is most likely this one: its fine tiles come while it is still found out which of the others are pictures of their own
    { const t = told[0].t; if (![...mine.keys()].some(k => k === "r" + t) && !q.have.pics.length) for (const [x, y] of g.tiles) early.set([t, x, y].join(), rainTile(q, t, path.get(t), g.z, x, y, left).catch(() => null));
      if (early.size) alone(t).catch(() => {}); }
    await Promise.all(frames.filter(([t]) => t !== told[0].t).map(tell)); if (left()) return;
    const good = [...earlier(q.view.tell, start), ...told].sort((a, b) => a.t - b.t);
    const any = good.reduce((s, x) => s + x.n, 0); if (any > 500 && good.reduce((s, x) => s + x.odd, 0) > any * 0.2) throw fault("These colours aren't RainViewer's", "odd");
    const { of, every } = kinds(good), last = of[of.length - 1]; wrong = null;
    // What is to be shown, by time: the ones with something new, and what is predicted from the last of them on
    const want = of.map(p => ({ k: "r" + p.all[0], t: p.t, real: true, from: p.all.filter(t => path.has(t)).pop() })).filter(p => p.from);
    if (q.ahead) for (const s of q.ahead.steps) if (q.ahead.at + s > last.t + 300) want.push({ k: "a" + q.ahead.at + "+" + s, t: q.ahead.at + s, real: false, step: s });
    listed = true; const shown = first && want.find(p => p.from === first.t); if (shown) say({ now: ["r" + first.t, shown.k] });
    say(all_.list = { list: want.map(({ k, t, real }) => ({ k, t, real })), every, asOf: frames[0][0], ground: land });
    const wanted = new Set(want.map(p => p.k)); for (const m of [mine, all_.pics]) for (const k of m.keys()) if (!wanted.has(k)) m.delete(k); for (const k of all_.moves.keys()) if (!k.split(">").every(x => wanted.has(x))) all_.moves.delete(k);

    const make = async p => {
      if (mine.has(p.k) && q.have.pics.includes(p.k)) return;
      const old = all_.pics.get(p.k); if (old && mine.has(p.k)) { say(Object.assign({ pic: p.k }, old)); return; }        // (the page let go of it)
      const same = p.real && first && first.t === p.from ? first : null, raw = same ? same.raw : new Uint8Array(g.w * g.h);
      if (!same) await Promise.all(g.tiles.map(async ([x, y]) => {
        const { p: d, size } = p.real ? await early.get([p.from, x, y].join()) || await rainTile(q, p.from, path.get(p.from), g.z, x, y, left) : await inLine(RB, left, () => dots(`/tab/rainbow/${q.ahead.at}/${p.step}/${g.z}/${x}/${y}.png`)), [of, o, k] = part(g, [x, y], size);
        (p.real ? rainViewer : rainbow)(d, size, of, raw, g.w, o, k); }));
      if (left()) throw LEFT;
      const { most, a } = same || worked(raw);
      const m = { pic: p.k, a, most }, own = [a.buffer];
      if (p.real && p.t === last.t) { m.soft = softer(a, g.w, g.h, 5 / g.km); own.push(m.soft.a.buffer); }
      mine.set(p.k, cells(raw, g.w, g.h, Q)); all_.pics.set(p.k, { a: a.slice(), most, soft: m.soft && { a: m.soft.a.slice(), w: m.soft.w, h: m.soft.h } }); say(m, own);
    };
    // Movements, from the i-th to the next: once both are here and the wind is, and the two before them, which mostly went the same way (at the end, without)
    const been = new Set(q.have.moves), here = i => want[i] && mine.has(want[i].k), pairs = F => { const a = new Float32Array(2 * F.w * F.h); for (let i = 0; i < F.u.length; i++) { a[2 * i] = F.u[i] / F.w; a[2 * i + 1] = F.v[i] / F.h; } return a; };
    const moves = end => { if (air === undefined) return; for (let i = want.length - 2; i >= 0; i--) {
      const a = want[i], b = want[i + 1], k = a.k + ">" + b.k, s = b.t - a.t; if (been.has(k) || !here(i) || !here(i + 1) || !end && !(i ? here(i - 1) : !want[2] || here(2))) continue;
      been.add(k); const near = [[i - 1, i], [i + 1, i + 2]].filter(([p, r]) => here(p) && here(r) && Math.abs(want[r].t - want[p].t - s) < 0.3 * s)[0];
      const A = mine.get(a.k), B = mine.get(b.k), by = near && near.map(p => mine.get(want[p].k)), km = g.km * Q, final = b.real && b.t === last.t; let F, on = null;
      if (air) {
        F = along(A, B, km, s, carried(air, g, a.t, b.t), near ? [[...by, carried(air, g, want[near[0]].t, want[near[1]].t)]] : []);
        // (on from the last one: with the wind of the next hour)
        if (final) { const P = carried(air, g, b.t + 1800 - s / 2, b.t + 1800 + s / 2); on = { w: F.w, h: F.h, u: P.u.map(x => x + F.more[0]), v: P.v.map(x => x + F.more[1]) }; }
      } else if (s <= NEAR) { F = movement(A, B, km, s, near ? [by] : []); if (final) on = drift(F); }
      else F = { w: A.w, h: A.h, u: new Float32Array(A.w * A.h), v: new Float32Array(A.w * A.h) };       // (no way of telling: the one passes into the other where it is)
      const m = { move: k, a: pairs(F), w: F.w, h: F.h, led: !!air }, own = [m.a.buffer]; if (on) { m.on = pairs(on); own.push(m.on.buffer); }
      all_.moves.set(k, { a: m.a.slice(), on: m.on && m.on.slice(), w: m.w, h: m.h, led: m.led }); say(m, own); if (left()) return; } };
    // The newest real one first, for that is what is seen first; then the others, by how near they are to it
    const todo = want.slice().sort((a, b) => Math.abs(a.t - last.t) - Math.abs(b.t - last.t));
    const pull = async () => { while (todo.length) { const p = todo.shift(); if (left()) throw LEFT;
      try { await make(p); } catch (e) { if (e === LEFT) throw e; if (p.real) wrong = e; else { say({ ahead: e.message, code: e.code || 0 }); for (let i = todo.length - 1; i >= 0; i--) if (!todo[i].real) todo.splice(i, 1); } }
      moves(false); } };
    await Promise.all([pull(), pull()]); await wind; if (left()) return; moves(true);
    if (!left()) { say({ done: true, fault: wrong ? wrong.message : "" }); if (early.size || want.some(p => !q.have.pics.includes(p.k))) await keep(q.view.name); }
  } catch (e) { if (e !== LEFT && !left()) say({ fault: e.message || String(e), code: e.code || 0 }); }
}
if (typeof importScripts === "function") onmessage = e => { if (e.data.kept) return void before(e.data); asked = e.data.n; if (e.data.frames) answer(e.data); };
else module.exports = { SOLID, FAINT, rainViewer, rainbow, squares, smooth, softer, kinds, cells, movement, drift, ground, part, level, carried, together, along };
