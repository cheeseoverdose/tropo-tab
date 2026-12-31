// starfix.js - where you are, by the stars (More > Star fix): the sums. The stars in a picture found and named, and from several of them, with which way
// was down in each and the time, a place on the Earth: no satellites, no phone network, nothing from the internet. The sky and the naming of the stars are
// the user's own page Star fix (30 December 2026), written for photos of an iPhone; the place is worked out here for the tablet's own camera and tilt chip.
// One plain script: for the page, for the worker beside it (starfix-worker.js) and for the tests.
//
//   findStars(grey, W, H)          the dots in a picture, to a small part of one: [{ x, y, light }], the brightest first
//   makeFinder, identify           which stars they are, with no idea where the camera looked, and just how it looked: { ok, pairs, R, lens }
//   solvePlace(shots, known)       the place, how sure it is, and how far out the tilt chip was
//   plumb(map, map...)             how much a plumb line leans (leanMap() of a .lean file, or of a piece of one), the finest first: each place is put right by it
//   average(readings)              several whole readings at one spot, as one place
"use strict";
(root => {
/* sky.js - where the stars and planets are at one moment, and which way the Earth is turned.

   Everything is worked out here from the time alone. Star places are "apparent": carried from the catalogue to
   tonight for precession, nutation and the Earth's own speed. Directions are unit vectors on the Earth's true
   equator of the date, x towards the equinox, z towards the north celestial pole. */

const RAD = Math.PI / 180, SEC = RAD / 3600;
const TT_MINUS_UTC = 69.184;                       // seconds; 37 leap seconds since 2017

/* The Earth doesn't turn quite as evenly as clocks go. It is ahead of UTC by so many seconds (UT1 - UTC), every 30 days from 1 December 2026, as the IERS foretold it on
   28 December (finals2000A, public). A tenth of a second is 37 m to the east or west here. Before those days and after them: the nearest of them. */
const SPIN_FROM = Date.UTC(2026, 11, 1), SPIN = [-0.091, -0.124, -0.152, -0.184, -0.224, -0.264, -0.29, -0.305, -0.304, -0.291, -0.288, -0.297, -0.31];
function spinAhead(ms) { const k = Math.max(0, Math.min(SPIN.length - 1, (ms - SPIN_FROM) / 2592e6)), i = Math.min(SPIN.length - 2, Math.floor(k)); return SPIN[i] + (SPIN[i + 1] - SPIN[i]) * (k - i); }

const sin = Math.sin, cos = Math.cos;

/* The state of the sky's frame at a UTC time in milliseconds. */
function frameAt(ms) {
  const d = ms / 86400000 + 2440587.5 - 2451545;   // days from J2000
  const T = (d + TT_MINUS_UTC / 86400) / 36525;
  // precession, IAU 2006
  const ze = (2.650545 + T * (2306.083227 + T * (0.2988499 + T * 0.01801828))) * SEC;
  const zz = (-2.650545 + T * (2306.077181 + T * (1.0927348 + T * 0.01826837))) * SEC;
  const th = (T * (2004.191903 - T * (0.4294934 + T * 0.04182264))) * SEC;
  const cz = cos(ze), sz = sin(ze), cZ = cos(zz), sZ = sin(zz), ct = cos(th), st = sin(th);
  const P = [cz * ct * cZ - sz * sZ, -sz * ct * cZ - cz * sZ, -st * cZ,
             cz * ct * sZ + sz * cZ, -sz * ct * sZ + cz * cZ, -st * sZ,
             cz * st, -sz * st, ct];
  // nutation, the largest terms (good to half a second of arc)
  const Om = (125.04452 - 1934.136261 * T) * RAD, L = (280.4665 + 36000.7698 * T) * RAD, Lm = (218.3165 + 481267.8813 * T) * RAD;
  const dpsi = (-17.20 * sin(Om) - 1.32 * sin(2 * L) - 0.23 * sin(2 * Lm) + 0.21 * sin(2 * Om)) * SEC;
  const deps = (9.20 * cos(Om) + 0.57 * cos(2 * L) + 0.10 * cos(2 * Lm) - 0.09 * cos(2 * Om)) * SEC;
  const eps = (84381.406 - 46.836769 * T) * SEC + deps, ce = cos(eps), se = sin(eps);
  const N = [1, -dpsi * ce, -dpsi * se, dpsi * ce, 1, -deps, dpsi * se, deps, 1];
  const M = mul(N, P);
  // the Earth's speed round the Sun, as a share of the speed of light
  const m = (357.52911 + 35999.05029 * T) * RAD;
  const sun = (280.46646 + 36000.76983 * T + (1.914602 - 0.004817 * T) * sin(m) + 0.019993 * sin(2 * m) + 0.000289 * sin(3 * m)) * RAD;
  const e = 0.016708634 - 0.000042037 * T, w = (102.93735 + 1.71946 * T) * RAD, k = 20.49552 * SEC;
  const vx = k * (sin(sun) - e * sin(w)), vy = k * (-cos(sun) + e * cos(w));
  const V = [vx, vy * ce, vy * se];
  // how far the Earth has turned: Greenwich apparent sidereal time
  const era = 2 * Math.PI * (0.7790572732640 + 1.00273781191135448 * (d + spinAhead(ms) / 86400));
  const gmst = era + (0.014506 + T * (4612.156534 + T * 1.3915817)) * SEC;
  const gast = wrap(gmst + dpsi * cos(eps) + (0.00264 * sin(Om) + 0.000063 * sin(2 * Om)) * SEC);
  return { ms, T, M, V, gast, eps, sun };
}

function wrap(a) { a %= 2 * Math.PI; return a < 0 ? a + 2 * Math.PI : a; }

/* Catalogue rows [RA deg, Dec deg, magnitude, name] to apparent unit vectors, three numbers a star. */
function apparent(frame, stars) {
  const out = new Float64Array(stars.length * 3), { M, V } = frame;
  for (let i = 0; i < stars.length; i++) {
    const a = stars[i][0] * RAD, d = stars[i][1] * RAD;
    const v = apply(M, [cos(d) * cos(a), cos(d) * sin(a), sin(d)]);
    const x = v[0] + V[0], y = v[1] + V[1], z = v[2] + V[2], n = Math.hypot(x, y, z);
    out[3 * i] = x / n; out[3 * i + 1] = y / n; out[3 * i + 2] = z / n;
  }
  return out;
}

/* The planets bright enough to be taken for stars, and the Moon: [name, unit vector, typical magnitude].
   Planets are good to a few minutes of arc, the Moon to about a degree (it also shifts with where you stand). */
const EL = {   // JPL's approximate elements for 1800-2050: a, e, i, L, perihelion, node, then the change in each per century
  Earth: [1.00000261, 0.01671123, -0.00001531, 100.46457166, 102.93768193, 0, 0.00000562, -0.00004392, -0.01294668, 35999.37244981, 0.32327364, 0],
  Mercury: [0.38709927, 0.20563593, 7.00497902, 252.2503235, 77.45779628, 48.33076593, 0.00000037, 0.00001906, -0.00594749, 149472.67411175, 0.16047689, -0.12534081],
  Venus: [0.72333566, 0.00677672, 3.39467605, 181.9790995, 131.60246718, 76.67984255, 0.0000039, -0.00004107, -0.0007889, 58517.81538729, 0.00268329, -0.27769418],
  Mars: [1.52371034, 0.0933941, 1.84969142, -4.55343205, -23.94362959, 49.55953891, 0.00001847, 0.00007882, -0.00813131, 19140.30268499, 0.44441088, -0.29257343],
  Jupiter: [5.202887, 0.04838624, 1.30439695, 34.39644051, 14.72847983, 100.47390909, -0.00011607, -0.00013253, -0.00183714, 3034.74612775, 0.21252668, 0.20469106],
  Saturn: [9.53667594, 0.05386179, 2.48599187, 49.95424423, 92.59887831, 113.66242448, -0.0012506, -0.00050991, 0.00193609, 1222.49362201, -0.41897216, -0.28867794],
};
const PLANET_MAG = { Mercury: 0, Venus: -4.2, Mars: 0.5, Jupiter: -2.4, Saturn: 0.8 };

function helio(el, T) {
  const [a, e, I, L, w, O] = [0, 1, 2, 3, 4, 5].map(k => el[k] + el[k + 6] * T);
  let M = ((L - w) % 360) * RAD, E = M + e * sin(M);
  for (let k = 0; k < 6; k++) E -= (E - e * sin(E) - M) / (1 - e * cos(E));
  const x = a * (cos(E) - e), y = a * Math.sqrt(1 - e * e) * sin(E), o = (w - O) * RAD, n = O * RAD, i = I * RAD;
  const co = cos(o), so = sin(o), cn = cos(n), sn = sin(n), ci = cos(i), si = sin(i);
  return [(co * cn - so * sn * ci) * x + (-so * cn - co * sn * ci) * y,
          (co * sn + so * cn * ci) * x + (-so * sn + co * cn * ci) * y, so * si * x + co * si * y];
}

function wanderers(frame) {
  const { T, M, V, eps } = frame, e0 = 84381.406 * SEC, out = [];
  const earth = helio(EL.Earth, T);
  for (const name in PLANET_MAG) {
    let p = helio(EL[name], T), g = p.map((c, k) => c - earth[k]);
    p = helio(EL[name], T - Math.hypot(...g) * 0.0057755183 / 36525); g = p.map((c, k) => c - earth[k]);   // light's travel time
    const q = apply(M, [g[0], g[1] * cos(e0) - g[2] * sin(e0), g[1] * sin(e0) + g[2] * cos(e0)]), n = Math.hypot(...q);
    out.push([name, unit(q.map((c, k) => c / n + V[k])), PLANET_MAG[name]]);
  }
  const s = (a, b) => sin((a + b * T) * RAD);
  const lon = (218.32 + 481267.881 * T + 6.29 * s(135, 477198.87) - 1.27 * s(259.3, -413335.36) + 0.66 * s(235.7, 890534.22)
    + 0.21 * s(269.9, 954397.74) - 0.19 * s(357.5, 35999.05) - 0.11 * s(186.5, 966404.03)) * RAD;
  const lat = (5.13 * s(93.3, 483202.02) + 0.28 * s(228.2, 960400.89) - 0.28 * s(318.3, 6003.15) - 0.17 * s(217.6, -407332.21)) * RAD;
  const x = cos(lat) * cos(lon), y = cos(lat) * sin(lon), z = sin(lat);
  out.push(['Moon', [x, y * cos(eps) - z * sin(eps), y * sin(eps) + z * cos(eps)], -12]);
  return out;
}

/* How far the air lifts a star, in radians, by its true distance from overhead (sea level, 1010 hPa, 10 C). */
function refraction(zenithDistance) {
  const h = 90 - zenithDistance / RAD;
  return h < 3 ? 0 : 1.02 / Math.tan((h + 10.3 / (h + 5.11)) * RAD) / 60 * RAD;
}

/* small vector and matrix tools, row-major 3x3 */
function mul(A, B) {
  const C = new Array(9);
  for (let r = 0; r < 3; r++) for (let c = 0; c < 3; c++) C[3 * r + c] = A[3 * r] * B[c] + A[3 * r + 1] * B[3 + c] + A[3 * r + 2] * B[6 + c];
  return C;
}
function apply(A, v) { return [A[0] * v[0] + A[1] * v[1] + A[2] * v[2], A[3] * v[0] + A[4] * v[1] + A[5] * v[2], A[6] * v[0] + A[7] * v[1] + A[8] * v[2]]; }
function flip(A) { return [A[0], A[3], A[6], A[1], A[4], A[7], A[2], A[5], A[8]]; }
function unit(v) { const n = Math.hypot(v[0], v[1], v[2]); return [v[0] / n, v[1] / n, v[2] / n]; }
function dot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
function cross(a, b) { return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]; }
/* a small turn, given as a vector: its direction is the axis and its length the angle */
function turn(w) {
  const a = Math.hypot(w[0], w[1], w[2]);
  if (a < 1e-12) return [1, -w[2], w[1], w[2], 1, -w[0], -w[1], w[0], 1];
  const [x, y, z] = w.map(c => c / a), c = cos(a), s = sin(a), t = 1 - c;
  return [t * x * x + c, t * x * y - s * z, t * x * z + s * y, t * x * y + s * z, t * y * y + c, t * y * z - s * x, t * x * z - s * y, t * y * z + s * x, t * z * z + c];
}
/* solve A x = b for a small symmetric or general system, in place, with pivoting */
function solve(A, b) {
  const n = b.length;
  for (let i = 0; i < n; i++) {
    let p = i; for (let r = i + 1; r < n; r++) if (Math.abs(A[r][i]) > Math.abs(A[p][i])) p = r;
    if (Math.abs(A[p][i]) < 1e-300) return null;
    [A[i], A[p]] = [A[p], A[i]]; [b[i], b[p]] = [b[p], b[i]];
    for (let r = i + 1; r < n; r++) {
      const f = A[r][i] / A[i][i]; if (!f) continue;
      for (let c = i; c < n; c++) A[r][c] -= f * A[i][c];
      b[r] -= f * b[i];
    }
  }
  for (let i = n - 1; i >= 0; i--) { for (let c = i + 1; c < n; c++) b[i] -= A[i][c] * b[c]; b[i] /= A[i][i]; }
  return b;
}
function invert(A) {
  const n = A.length, out = [];
  for (let k = 0; k < n; k++) { const x = solve(A.map(r => r.slice()), A.map((_, i) => i === k ? 1 : 0)); if (!x) return null; out.push(x); }
  return out;                                       // symmetric in, symmetric out: columns are rows
}

/* stars.js - find the stars in a photo, and work out which stars they are.

   findStars: grey picture in, list of star centres out (to a small part of a pixel).
   makeFinder / identify: match the pattern of the brightest dots against the catalogue, with no idea where the camera was
   pointing, then fit the camera's exact direction, its focal length and its lens's bend on every star that agrees.

   Camera axes here: x to the right of the photo as shown, y down it, z out through the lens. */


/* ---------- finding ---------- */

function findStars(grey, W, H) {
  const B = 32, bw = Math.ceil(W / B), bh = Math.ceil(H / B), n = W * H;
  // the sky's level, block by block (the median, so that stars do not count)
  const level = new Float32Array(bw * bh), hist = new Uint32Array(1024);
  const blocks = (img, scale, zero, each) => {
    for (let by = 0; by < bh; by++) for (let bx = 0; bx < bw; bx++) {
      hist.fill(0); let c = 0;
      const x1 = Math.min(W, (bx + 1) * B), y1 = Math.min(H, (by + 1) * B);
      for (let y = by * B; y < y1; y++) for (let x = bx * B, i = y * W + x; x < x1; x++, i++) { hist[Math.max(0, Math.min(1023, (img[i] * scale + zero) | 0))]++; c++; }
      const q = f => { let s = 0, t = f * c; for (let k = 0; k < 1024; k++) { if (s + hist[k] >= t) return k + (t - s) / hist[k]; s += hist[k]; } return 1023; };
      each(by * bw + bx, q);
    }
  };
  blocks(grey, 4, 0, (k, q) => { level[k] = q(0.5) / 4; });
  const at = (a, x, y) => {                                     // smooth between block centres
    const fx = Math.max(0, Math.min(bw - 1.001, x / B - 0.5)), fy = Math.max(0, Math.min(bh - 1.001, y / B - 0.5));
    const i = fx | 0, j = fy | 0, u = fx - i, v = fy - j, i1 = Math.min(i + 1, bw - 1), j1 = Math.min(j + 1, bh - 1);
    return (a[j * bw + i] * (1 - u) + a[j * bw + i1] * u) * (1 - v) + (a[j1 * bw + i] * (1 - u) + a[j1 * bw + i1] * u) * v;
  };
  const flat = grey;                                            // (worked on where it is)
  for (let y = 0, i = 0; y < H; y++) for (let x = 0; x < W; x++, i++) flat[i] = grey[i] - at(level, x, y);
  // a light blur, about the size of a star, lifts stars out of the grain
  const K = [0.0545, 0.2442, 0.4026, 0.2442, 0.0545], tmp = room(1, n), soft = room(2, n); soft.fill(0);
  for (let y = 0; y < H; y++) for (let x = 2, i = y * W + 2; x < W - 2; x++, i++) tmp[i] = K[2] * flat[i] + K[1] * (flat[i - 1] + flat[i + 1]) + K[0] * (flat[i - 2] + flat[i + 2]);
  for (let y = 2; y < H - 2; y++) for (let x = 2, i = y * W + 2; x < W - 2; x++, i++) soft[i] = K[2] * tmp[i] + K[1] * (tmp[i - W] + tmp[i + W]) + K[0] * (tmp[i - 2 * W] + tmp[i + 2 * W]);
  // the grain left, block by block (from the darker side, which stars leave alone)
  const grain = new Float32Array(bw * bh);
  blocks(soft, 16, 256, (k, q) => { grain[k] = Math.max(0.12, (q(0.5) - q(0.16)) / 16); });
  const typical = [...grain].sort((a, b) => a - b)[grain.length >> 2];
  const found = [];
  for (let y = 8; y < H - 8; y++) for (let x = 8, i = y * W + 8; x < W - 8; x++, i++) {
    const s = soft[i];
    if (s < 1 || s < soft[i - 1] || s <= soft[i + 1] || s < soft[i - W] || s <= soft[i + W] || s < soft[i - W - 1] || s < soft[i - W + 1] || s <= soft[i + W - 1] || s <= soft[i + W + 1]) continue;
    const g = at(grain, x, y);
    if (s < 5 * g || s < 5 * typical) continue;
    // plain sky all round it: a gap in a tree or the edge of a roof has none
    let rough = 0, m = 0, bar = 0;
    for (let k = 0; k < 24; k++) { const j = i + Math.round(8 * Math.cos(k * 0.2618)) + W * Math.round(8 * Math.sin(k * 0.2618)); if (j >= 0 && j < n) { const d = Math.abs(soft[j]); if (d > Math.max(4 * typical, 0.18 * s)) rough++; if (soft[j] > 0.4 * s) bar++; m++; } }
    if (rough > m * 0.3 || bar > 1) continue;                     // light running off to one side is a lit edge or a trail
    // its centre, by weighing the light round it a few times
    let cx = x, cy = y, sum = 0, sxx = 0, syy = 0;
    for (let k = 0; k < 6; k++) {
      let w = 0, wx = 0, wy = 0; sxx = syy = 0;
      const ix = Math.round(cx), iy = Math.round(cy);
      for (let dy = -5; dy <= 5; dy++) for (let dx = -5; dx <= 5; dx++) {
        const px = ix + dx, py = iy + dy; if (px < 0 || py < 0 || px >= W || py >= H) continue;
        const ex = px - cx, ey = py - cy, f = flat[py * W + px] * Math.exp(-(ex * ex + ey * ey) / 8); w += f; wx += f * ex; wy += f * ey; sxx += f * ex * ex; syy += f * ey * ey;
      }
      if (w <= 0) { sum = 0; break; }
      sum = w; cx += 1.6 * wx / w; cy += 1.6 * wy / w;
      if (Math.abs(cx - x) > 3 || Math.abs(cy - y) > 3) { sum = 0; break; }
    }
    if (sum <= 0) continue;
    const peak = flat[i], round = (flat[i - 1] + flat[i + 1] + flat[i - W] + flat[i + W]) / 4;
    if (round < 0.2 * peak) continue;                             // one lone bright pixel: a fault in the sensor, not a star
    if ((sxx + syy) / sum > 6.6) continue;                        // too wide to be a star: a lamp, the Moon, cloud
    found.push({ x: cx, y: cy, light: sum, clear: s / g });
  }
  found.sort((a, b) => b.light - a.light);
  // two peaks on one bright star count once
  const kept = [];
  for (const s of found) { if (kept.length >= 260) break; if (!kept.some(k => Math.abs(k.x - s.x) < 7 && Math.abs(k.y - s.y) < 7)) kept.push(s); }
  return kept;
}

/* ---------- identifying ---------- */

/* Everything about tonight's catalogue that every photo needs: `dirs` are the apparent unit vectors, `mags` go with them. */
function makeFinder(dirs, mags) {
  const n = mags.length, P = []; for (let i = 0; i < n && mags[i] < 4.3; i++) P.push(i);
  const m = P.length, WIDEST = Math.cos(78 * RAD), near = [];
  for (let a = 0; a < m; a++) {
    const l = [];
    for (let b = 0; b < m; b++) if (b !== a) { const c = dirs[3 * a] * dirs[3 * b] + dirs[3 * a + 1] * dirs[3 * b + 1] + dirs[3 * a + 2] * dirs[3 * b + 2]; if (c > WIDEST) l.push([Math.acos(Math.min(1, c)), b]); }
    l.sort((p, q) => p[0] - q[0]);
    near.push({ s: Float64Array.from(l, e => e[0]), b: Uint16Array.from(l, e => e[1]) });
  }
  // which catalogue stars are in which small patch of sky, for quick look-ups
  const C = 24, cells = new Map(), key = (x, y, z) => ((x + 1) * C / 2 | 0) * 4096 + ((y + 1) * C / 2 | 0) * 64 + ((z + 1) * C / 2 | 0);
  for (let i = 0; i < n; i++) { const k = key(dirs[3 * i], dirs[3 * i + 1], dirs[3 * i + 2]); if (!cells.has(k)) cells.set(k, []); cells.get(k).push(i); }
  const R = 0.012;                                               // the widest search, about 0.7 of a degree
  const nearest = (v, lim, maxMag) => {
    let best = -1, bd = lim; const seen = new Set();
    for (const dx of [-R, R]) for (const dy of [-R, R]) for (const dz of [-R, R]) {
      const k = key(Math.max(-1, Math.min(0.99999, v[0] + dx)), Math.max(-1, Math.min(0.99999, v[1] + dy)), Math.max(-1, Math.min(0.99999, v[2] + dz)));
      if (seen.has(k)) continue; seen.add(k);
      const c = cells.get(k); if (!c) continue;
      for (const i of c) { if (mags[i] > maxMag) continue; const d = Math.hypot(dirs[3 * i] - v[0], dirs[3 * i + 1] - v[1], dirs[3 * i + 2] - v[2]); if (d < bd) { bd = d; best = i; } }
    }
    return [best, bd];
  };
  return { dirs, mags, count: n, near, bright: m, nearest };
}

/* The lens: a direction in camera axes to a place in the photo (from its middle), and back. */
function project(c, lens) { const X = c[0] / c[2], Y = c[1] / c[2], r = X * X + Y * Y, k = lens.f * (1 + lens.k1 * r + lens.k2 * r * r); return [k * X + lens.cx, k * Y + lens.cy]; }
function unproject(x, y, lens) {
  const X = (x - lens.cx) / lens.f, Y = (y - lens.cy) / lens.f; let k = 1;
  for (let i = 0; i < 6; i++) { const r = (X * X + Y * Y) * k * k; k = 1 / (1 + lens.k1 * r + lens.k2 * r * r); }
  return unit([X * k, Y * k, 1]);
}

const lower = (a, v) => { let l = 0, h = a.length; while (l < h) { const m = (l + h) >> 1; if (a[m] < v) l = m + 1; else h = m; } return l; };

/* Turn that takes three sky directions to three camera directions, as nearly as can be. */
function threeTurn(s, c) {
  const frame = v => { const x = unit([v[0][0] + v[1][0] + v[2][0], v[0][1] + v[1][1] + v[2][1], v[0][2] + v[1][2] + v[2][2]]), z = unit(cross(x, [v[1][0] - v[0][0], v[1][1] - v[0][1], v[1][2] - v[0][2]])), y = cross(z, x); return [...x, ...y, ...z]; };
  return mul(flip(frame(c)), frame(s));                           // rows of sky -> camera
}

/* stars: from findStars. guess: the likely focal length in pixels. limitMs: when to give up. */
function identify(stars, W, H, finder, guess, limitMs = 9000, spread = 7) {
  const t0 = Date.now(), { dirs, near, bright } = finder, pts = stars.map(s => [s.x - W / 2, s.y - H / 2]);
  if (pts.length < 6) return { ok: false, why: 'few', stars: pts.length };
  const steps = [0]; for (let k = 1; k <= spread; k++) steps.push(k * 0.015, -k * 0.015);
  for (const [first, last, mirrored] of [[0, 13, false], [0, 13, true], [13, 22, false]]) {
    const N = Math.min(pts.length, last); if (first >= N) continue;
    const trios = [];
    for (let i = 0; i < N; i++) for (let j = i + 1; j < N; j++) for (let k = j + 1; k < N; k++) if (k >= first) trios.push([i, j, k]);
    trios.sort((p, q) => (p[0] + p[1] + p[2]) - (q[0] + q[1] + q[2]));
    for (const st of steps) {
      const lens = { f: guess * (1 + st), k1: 0, k2: 0, cx: 0, cy: 0 }, cam = pts.slice(0, Math.max(N, 24)).map(p => unproject(mirrored ? -p[0] : p[0], p[1], lens));
      for (const [i, j, k] of trios) {
        if (Date.now() - t0 > limitMs) return { ok: false, why: 'time', stars: pts.length };
        const a = Math.acos(dot(cam[i], cam[j])), b = Math.acos(dot(cam[i], cam[k])), c = dot(cam[j], cam[k]), ca = Math.acos(c);
        if (a < 0.07 || b < 0.07 || ca < 0.07) continue;            // too close together to say much
        const ta = 0.0018 + 0.008 * a, tb = 0.0018 + 0.008 * b, tc = 0.0018 + 0.008 * ca, hand = dot(cross(cam[i], cam[j]), cam[k]);
        if (Math.abs(hand) < 0.002) continue;
        for (let p = 0; p < bright; p++) {
          const q = near[p], a0 = lower(q.s, a - ta), a1 = lower(q.s, a + ta); if (a0 === a1) continue;
          const b0 = lower(q.s, b - tb), b1 = lower(q.s, b + tb); if (b0 === b1) continue;
          const vp = [dirs[3 * p], dirs[3 * p + 1], dirs[3 * p + 2]];
          for (let u = a0; u < a1; u++) for (let v = b0; v < b1; v++) {
            const g = q.b[u], h = q.b[v]; if (g === h) continue;
            const cc = dirs[3 * g] * dirs[3 * h] + dirs[3 * g + 1] * dirs[3 * h + 1] + dirs[3 * g + 2] * dirs[3 * h + 2];
            if (Math.abs(Math.acos(Math.max(-1, Math.min(1, cc))) - ca) > tc) continue;
            const vg = [dirs[3 * g], dirs[3 * g + 1], dirs[3 * g + 2]], vh = [dirs[3 * h], dirs[3 * h + 1], dirs[3 * h + 2]];
            if (dot(cross(vp, vg), vh) * hand < 0) continue;         // the pattern the wrong way round
            const R = threeTurn([vp, vg, vh], [cam[i], cam[j], cam[k]]), back = flip(R);
            let hits = 0; const need = Math.max(7, Math.ceil(Math.min(cam.length, 20) * 0.45)), look = Math.min(cam.length, 20);
            for (let m = 0; m < look && hits + look - m >= need; m++) if (finder.nearest(apply(back, cam[m]), 0.0085, 5.2)[0] >= 0) hits++;
            if (hits < need) continue;
            const r = refine(stars, W, H, finder, R, { ...lens }, mirrored);
            if (r) return { ...r, ok: true, ms: Date.now() - t0, stars: pts.length };
          }
        }
      }
    }
  }
  return { ok: false, why: 'none', stars: pts.length };
}

/* From a rough direction to an exact one: match every dot to the nearest catalogue star, fit, tighten, repeat. */
function refine(stars, W, H, finder, R, lens, mirrored) {
  const pts = stars.map(s => [mirrored ? W / 2 - s.x : s.x - W / 2, s.y - H / 2]), half = Math.hypot(W, H) / 2;
  let pairs = [];
  for (const lim of [0.0085, 0.006, 0.004, 0.0028, 0.002, 0.0015, 0.0015]) {
    const back = flip(R), took = new Map();
    pts.forEach((p, i) => {
      const [k, d] = finder.nearest(apply(back, unproject(p[0], p[1], lens)), lim, lim > 0.003 ? 5.2 : 9);
      if (k >= 0 && (!took.has(k) || took.get(k)[1] > d)) took.set(k, [i, d]);
    });
    pairs = [...took].map(([k, [i]]) => ({ i, k, x: pts[i][0], y: pts[i][1], s: [finder.dirs[3 * k], finder.dirs[3 * k + 1], finder.dirs[3 * k + 2]] }));
    if (pairs.length < 6) return null;
    const far = Math.max(...pairs.map(p => Math.hypot(p.x, p.y))) / half;
    const bend = pairs.length >= 12 && far > 0.55 ? (pairs.length >= 28 && far > 0.75 ? 2 : 1) : 0;
    const fit = fitOne(pairs, R, lens, bend); if (!fit) return null;
    R = fit.R; lens = fit.lens; pairs.rms = fit.rms;
  }
  // how many would agree by luck alone, against how many do
  const lim = Math.max(2.5, 3.5 * pairs.rms), good = pairs.filter(p => { const q = project(apply(R, p.s), lens); return Math.hypot(q[0] - p.x, q[1] - p.y) < lim; });
  let inView = 0; const back = flip(R), zc = [back[2], back[5], back[8]];
  for (let k = 0; k < finder.count; k++) { const s = [finder.dirs[3 * k], finder.dirs[3 * k + 1], finder.dirs[3 * k + 2]]; if (dot(s, zc) > 0.5) { const q = project(apply(R, s), lens); if (Math.abs(q[0]) < W / 2 && Math.abs(q[1]) < H / 2) inView++; } }
  const luck = Math.min(stars.length, 60) * inView * Math.PI * lim * lim / (W * H), top = good.filter(p => p.i < 60).length;
  let odds = -luck; for (let k = 1; k <= top; k++) odds += Math.log(luck / k);     // log of the Poisson chance of this many
  if (top < 7 || odds > -18 || pairs.rms > 0.0016 * lens.f) return null;
  return { R, lens, mirrored, pairs: good, rms: pairs.rms, inView, odds: odds / Math.LN10 };
}

/* Least squares on one photo: three for the direction, one for the focal length, up to two for the lens's bend. */
function fitOne(pairs, R, lens, bend) {
  const np = 4 + bend, use = { ...lens }; let rms = 0;
  if (bend < 2) use.k2 = 0; if (bend < 1) use.k1 = 0;
  const names = ['f', 'k1', 'k2'];
  for (let round = 0; round < 8; round++) {
    const res = pairs.map(p => { const q = project(apply(R, p.s), use); return [p.x - q[0], p.y - q[1]]; });
    const size = res.map(r => Math.hypot(r[0], r[1])).sort((a, b) => a - b), mid = Math.max(0.15, size[size.length >> 1]);
    const A = Array.from({ length: np }, () => new Array(np).fill(0)), b = new Array(np).fill(0); let sw = 0, sr = 0;
    pairs.forEach((p, i) => {
      const e = Math.hypot(...res[i]) / (3 * mid), w = e >= 1 ? 0.02 : (1 - e * e) ** 2 + 0.02, c = apply(R, p.s), q0 = project(c, use), J = [];
      for (let k = 0; k < 3; k++) { const h = 1e-5, d = [0, 0, 0]; d[k] = h; const q = project(apply(turn(d), c), use); J.push([(q[0] - q0[0]) / h, (q[1] - q0[1]) / h]); }
      for (let k = 3; k < np; k++) { const nm = names[k - 3], h = nm === 'f' ? 0.1 : 1e-4, q = project(c, { ...use, [nm]: use[nm] + h }); J.push([(q[0] - q0[0]) / h, (q[1] - q0[1]) / h]); }
      for (let u = 0; u < np; u++) { b[u] += w * (J[u][0] * res[i][0] + J[u][1] * res[i][1]); for (let v = 0; v < np; v++) A[u][v] += w * (J[u][0] * J[v][0] + J[u][1] * J[v][1]); }
      sw += w; sr += w * (res[i][0] ** 2 + res[i][1] ** 2);
    });
    rms = Math.sqrt(sr / sw / 2);
    const x = solve(A, b); if (!x || !x.every(Number.isFinite)) return null;
    R = mul(turn(x.slice(0, 3)), R); for (let k = 3; k < np; k++) use[names[k - 3]] += x[k];
    if (Math.abs(use.k1) > 0.6 || use.f < 50) return null;
    if (Math.hypot(x[0], x[1], x[2]) < 1e-8) break;
  }
  return { R, lens: use, rms };
}

const EARTH_KM = 6371;

/* camera axes (right, down, ahead) to the phone's own axes */
const toPhone = a => [a.right[0], -a.up[0], a.ahead[0], a.right[1], -a.up[1], a.ahead[1], a.right[2], -a.up[2], a.ahead[2]];
const spin = g => { const c = Math.cos(g), s = Math.sin(g); return [c, s, 0, -s, c, 0, 0, 0, 1]; };   // sky axes to Earth axes

/* From several pictures of the stars, with which way was down in each and the time, to a place on the Earth.

   The stars say which way the tablet looked in the sky, to a few hundredths of a degree. Which way is straight up, the tilt chip says; and the point of the sky
   that is straight up from here is the place. A degree there is 111 km, so all depends on the chip, which can be a degree out: more than anything else in this.
   Turned on the spot, the tablet carries that error round with it, and so gives it away: straight up seems to go round in a circle, and the truth is its middle.
   What turning can't show is an error that grows with the slope (the chip's scale, and how straight it was soldered on): it moves the answer by so much of the
   slope of what the tablet lies on. A picture or two with something under one edge shows that too, as the stars say by how much the tablet was lifted; what
   comes of it is kept (gain), for the fixes after that one. So what is solved for, all at once:

     what the chip read / g  =  gain x (straight up at the place)  +  off  +  drift x time        for each picture, all three of the chip's axes

   shots: { sol (from identify), axes (which way the camera's picture lies in the tablet's axes: x to the right of the screen, y to its top, z out of it),
            felt (the chip's reading at rest, in m/s2, so that a tablet on its back reads about +9.8 for z), ms (the picture's middle, UTC) }
   known: { gain: [x, y, z, turn], sd: [the same] } from an earlier fix */
const TILT_OFF = 0.03;             // how far out the chip may be, as a share of g (nearly two degrees), before it is measured
const TILT_GAIN = [0.02, 0.02, 0.02, 0.012];    // ... its scale along x, y and z, and how far round (radians) it sits on its board
const TILT_DRIFT = 0.0006;         // ... and how far it drifts in ten minutes, as it warms or cools
const DRIFT_FROM = 5;              // so many pictures can say how it drifts
const TILT_GRAIN = 0.00015;        // how much one steady reading may differ from the next, before the pictures say
const FLOOR_KM = 0.7;              // what no picture shows (19 of 20): how the Earth's pull leans near hills (some 9" here), and a fifth of a second of the clock
const FLOOR_PLUMB_KM = 0.3;        // ... where it is known how much it leans, and that is taken off
const FLOOR_WORLD_KM = 0.4;        // ... and where only the world's map knows, which has a point every 9 km, and in some mountains few measurements behind it

const gravity = lat => { const s = Math.sin(lat) ** 2; return 9.780327 * (1 + 0.0053024 * s - 0.0000058 * 4 * s * (1 - s)); };

/* Straight up isn't quite where the maps have it: hills draw a plumb line to them, and deep sea lets it go. The tilt chip feels that too, so what the sums give is the
   place whose plumb line, on a smooth Earth, would point where this one does: 280 m from the true one at half the towns of New Zealand, 730 m at Kaikoura, 2 km under
   the Himalaya. By how much it leans is known all over the world, and closer in New Zealand (tools/plumb.py makes maps of it). But that differs from place to place, and
   the place is what is looked for. So, as the user put it (31 December 2026): first a rough place without it, then how much it leans there, and the place put right by that.
   A kilometre wide of the mark it is still right to 16 m at half the places, so the rough one will do, and the same photos: it is looked up a second time where the first
   look has put it. */
let PLUMBS = [];
/* A map of it, or a piece of one, as a .lean file has it: its rows from the south, each point with a byte for the north and one for the east */
function leanMap(buf) {
  const v = new DataView(buf), n = k => v.getInt32(k, true); if (buf.byteLength < 32 || String.fromCharCode(...new Uint8Array(buf, 0, 8)) !== "LEANMAP1" || buf.byteLength !== 32 + 2 * n(8) * n(12)) throw new Error("not a map of plumb lines");
  return { rows: n(8), cols: n(12), lat: n(16) / 3600, lon: n(20) / 3600, step: n(24) / 3600, unit: n(28) / 1000, at: new Int8Array(buf, 32) };
}
function plumb(...maps) { PLUMBS = maps.filter(Boolean); }                // the finest first; none: nothing is known of it
/* How far to the north and to the east the plumb line of a place points, in seconds of arc; null where that isn't known. coarse: only by the world's map */
function plumbAt(lat, lon) {
  for (const m of PLUMBS) {
    const r = (lat - m.lat) / m.step, c = (((lon - m.lon) % 360 + 360) % 360) / m.step; if (!(r >= 0 && r <= m.rows - 1 && c <= m.cols - 1)) continue;
    const i = Math.min(Math.floor(r), m.rows - 2), j = Math.min(Math.floor(c), m.cols - 2), u = r - i, w = c - j, k = 2 * (i * m.cols + j), d = 2 * m.cols, g = m.at, at = k => ((1 - u) * ((1 - w) * g[k] + w * g[k + 2]) + u * ((1 - w) * g[k + d] + w * g[k + d + 2])) * m.unit;
    return Object.assign([at(k), at(k + 1)], { coarse: m.step > 0.05 });
  }
  return null;
}
/* From where the plumb line points to the place itself, and how far that is: [north, east] in metres */
function upright(p) {
  let at = p, l = null; for (let k = 0; k < 2; k++) { l = plumbAt(at.lat, at.lon); if (!l) return null; at = { lat: p.lat - l[0] / 3600, lon: p.lon - l[1] / 3600 / Math.cos(at.lat * RAD) }; }
  return { ...at, by: [...l].map(v => v * SEC * EARTH_KM * 1000), coarse: l.coarse };
}

const floor = l => !l.every(Boolean) ? FLOOR_KM : l.some(p => p.coarse) ? FLOOR_WORLD_KM : FLOOR_PLUMB_KM;       // of places put right by a map, or null for one that wasn't

function solvePlace(shots, known) {
  const use = shots.filter(s => s.sol && s.sol.ok && s.felt);
  if (!use.length) return null;
  const n = use.length, M = use.map(s => toPhone(s.axes)), P = use.map(s => s.sol.pairs.slice(0, 120)), R = use.map(s => s.sol.R.slice());
  const first = use.reduce((a, b) => b.sol.pairs.length > a.sol.pairs.length ? b : a).sol.lens;          // one lens for them all: from the one with the most stars
  const lens = { f: first.f, k1: first.k1, k2: first.k2, px: 0, py: 0 };
  const mid = use.reduce((t, s) => t + s.ms, 0) / n, late = use.map(s => (s.ms - mid) / 6e5), G = use.map(s => spin(s.frame.gast));
  const K = n >= DRIFT_FROM ? 12 : 9, g0 = known && known.gain || [0, 0, 0, 0], gs = TILT_GAIN.map((v, i) => known && known.sd ? Math.min(v, Math.max(known.sd[i], 0.001)) : v);
  const loose = [Infinity, Infinity, TILT_OFF, TILT_OFF, TILT_OFF, ...gs, TILT_DRIFT, TILT_DRIFT, TILT_DRIFT];
  let place = null, cov = null, grain = TILT_GRAIN, gain = g0.slice(), off = [0, 0, 0], drift = [0, 0, 0], left = [], dof = 0;
  const believe = use.map(() => 1);
  const model = (u, i) => [0, 1, 2].map(k => (1 + gain[k]) * u[k] + off[k] + drift[k] * late[i] + (k === 0 ? gain[3] * u[1] : k === 1 ? -gain[3] * u[0] : 0));
  for (let pass = 0; pass < 3; pass++) {
    // where each star really appeared: the air lifts it a little towards overhead
    const sky = P.map((pairs, i) => {
      if (!place) return pairs.map(p => p.s);
      const z = apply(flip(G[i]), place);
      return pairs.map(p => { const c = Math.min(1, dot(p.s, z)), zd = Math.acos(c), r = refraction(zd), s = Math.sin(zd) || 1; return unit(p.s.map((v, k) => v + r * (z[k] - c * v) / s)); });
    });
    together(P, sky, R, M, lens);
    const A = use.map((_, i) => mul(G[i], flip(mul(M[i], R[i])))), B = A.map(flip);                        // the tablet's axes to the Earth's, and back
    if (!place) place = unit(A.reduce((t, a, i) => { const v = apply(a, unit(use[i].felt)); return [t[0] + v[0], t[1] + v[1], t[2] + v[2]]; }, [0, 0, 0]));
    for (let k = 0; k < 8; k++) {
      const axes = level(place), g = gravity(Math.asin(place[2])), N = Array.from({ length: K }, () => new Array(K).fill(0)), b = new Array(K).fill(0);
      use.forEach((s, i) => {
        const u = apply(B[i], place), m = model(u, i), w = believe[i] / (grain * grain), J = [[], [], []];
        axes.forEach((q, a) => { const d = apply(B[i], q); J[0][a] = (1 + gain[0]) * d[0] + gain[3] * d[1]; J[1][a] = (1 + gain[1]) * d[1] - gain[3] * d[0]; J[2][a] = (1 + gain[2]) * d[2]; });
        for (let r = 0; r < 3; r++) {
          for (let c = 0; c < 3; c++) { J[r][2 + c] = r === c ? 1 : 0; J[r][5 + c] = r === c ? u[c] : 0; if (K > 9) J[r][9 + c] = r === c ? late[i] : 0; }
          J[r][8] = r === 0 ? u[1] : r === 1 ? -u[0] : 0;
          const y = s.felt[r] / g - m[r];
          for (let p = 0; p < K; p++) { b[p] += w * J[r][p] * y; for (let c = 0; c < K; c++) N[p][c] += w * J[r][p] * J[r][c]; }
        }
      });
      const now = [0, 0, ...off, ...gain, ...drift], was = [0, 0, 0, 0, 0, ...g0, 0, 0, 0];                 // what is known beforehand pulls towards itself
      for (let c = 2; c < K; c++) { const w = 1 / (loose[c] * loose[c]); N[c][c] += w; b[c] += w * (was[c] - now[c]); }
      cov = invert(N.map(r => r.slice())); const x = solve(N, b);
      place = unit(place.map((c, j) => c + x[0] * axes[0][j] + x[1] * axes[1][j]));
      off = off.map((v, c) => v + x[2 + c]); gain = gain.map((v, c) => v + x[5 + c]); if (K > 9) drift = drift.map((v, c) => v + x[9 + c]);
      // how well the pictures agree says how steady the readings really are; one that stands out (somebody touched the table) counts for less
      const g2 = gravity(Math.asin(place[2])); let sum = 0, count = 0, free = 0;
      left = use.map((s, i) => { const m = model(apply(B[i], place), i); return s.felt.map((v, c) => v / g2 - m[c]); });
      for (let c = 2; c < K; c++) free += 1 - cov[c][c] / (loose[c] * loose[c]);
      const size = left.map(d => Math.hypot(...d)), middle = size.slice().sort((p, q) => p - q)[n >> 1];
      if (n >= 6) size.forEach((v, i) => { const e = v / (4 * Math.max(middle, 0.00006)); believe[i] = e < 1 ? 1 : 1 / (e * e); });
      left.forEach((d, i) => { sum += believe[i] * (d[0] * d[0] + d[1] * d[1] + d[2] * d[2]); count += believe[i]; });
      dof = Math.max(0, 3 * count - 2 - free);
      grain = Math.sqrt((3 * TILT_GRAIN * TILT_GRAIN + sum) / (3 + dof));
      if (k > 1 && Math.hypot(x[0], x[1]) < 1e-9) break;
    }
  }
  const rough = { lat: Math.asin(place[2]) / RAD, lon: ((Math.atan2(place[1], place[0]) / RAD + 540) % 360) - 180 }, up = upright(rough), { lat, lon } = up || rough;
  const s1 = (cov[0][0] + cov[1][1]) / 2, s2 = Math.hypot((cov[0][0] - cov[1][1]) / 2, cov[0][1]);
  const widest = Math.sqrt(s1 + s2) * EARTH_KM, wide = 1 + 1.6 / (3 + dof);
  const [e, no] = level(place);
  const each = use.map((s, i) => {
    const B = mul(mul(M[i], R[i]), flip(G[i])), a = flip(B), u = apply(B, place), t = apply(a, [0, 1, 0]), c = apply(a, s.axes.ahead);
    const h = q => ({ up: Math.asin(Math.max(-1, Math.min(1, dot(q, place)))) / RAD, round: wrap(Math.atan2(dot(q, e), dot(q, no))) / RAD });
    const alone = toLatLon(apply(a, unit(s.felt))); alone.lat += lat - rough.lat; alone.lon += lon - rough.lon;
    return { shot: s, alone, top: h(t), camera: h(c), slope: [Math.asin(u[0]) / RAD, Math.asin(u[1]) / RAD], left: Math.hypot(...left[i]) * EARTH_KM, believe: believe[i] };
  });
  const own = 2.45 * widest * wide;
  return { lat, lon, rough, plumb: up && up.by, coarse: !!up && up.coarse, own, within: Math.hypot(own, floor([up])), photos: n, off, gain, gainSd: [5, 6, 7, 8].map(c => Math.sqrt(cov[c][c])), drift, offDeg: Math.hypot(off[0], off[1]) / RAD, grainDeg: grain / RAD, turned: turned(each), each, lens };
}

/* Several whole readings at one spot, as one: [{ lat, lon, own, plumb }], where own is how sure each is by itself (km, 19 of 20), without what they have in common: the clock,
   and what is known of the plumb line. Each has found for itself how far out the chip was, so it does no harm if the tablet warmed or cooled between them. Where they
   are further apart than they say they can be, the whole is that much less sure. */
function average(list) {
  const o = list[0]; let w = 0, x = 0, y = 0; for (const p of list) { const k = 1 / Math.max(0.05, p.own) ** 2; w += k; x += k * ((p.lon - o.lon + 540) % 360 - 180); y += k * (p.lat - o.lat); }
  const at = { lat: o.lat + y / w, lon: (o.lon + x / w + 540) % 360 - 180 }, far = Math.max(1, ...list.map(p => kmBetween(p, at) / Math.max(0.05, p.own))), own = far / Math.sqrt(w);
  return { ...at, own, within: Math.hypot(own, floor(list.map(p => p.plumb && p))) };
}

const toLatLon = v => { const u = unit(v); return { lat: Math.asin(u[2]) / RAD, lon: Math.atan2(u[1], u[0]) / RAD }; };
const level = p => { const r = Math.hypot(p[0], p[1]) || 1e-9, e = [-p[1] / r, p[0] / r, 0]; return [e, [-p[2] * e[1], p[2] * e[0], r]]; };   // east and north at a place

/* How far round the phone was turned: 360 less the widest gap between the directions its photos were taken in. */
function turned(each) {
  if (each.length < 2) return 0;
  const flat = each.every(s => Math.abs(s.top.up) < 45), a = each.map(s => (flat ? s.top : s.camera).round).sort((p, q) => p - q);
  return 360 - Math.max(...a.map((v, i) => (i ? v - a[i - 1] : v + 360 - a[a.length - 1])));
}

function kmBetween(a, b) {
  const p = a.lat * RAD, q = b.lat * RAD, d = (b.lon - a.lon) * RAD, h = Math.sin((q - p) / 2) ** 2 + Math.cos(p) * Math.cos(q) * Math.sin(d / 2) ** 2;
  return 2 * EARTH_KM * Math.asin(Math.sqrt(h));
}

/* All the photos fitted at once: a direction for each, and one lens (focal length, bend, middle) shared by all. */
function together(P, sky, R, M, lens) {
  const n = P.length, solo = n < 2, total = P.reduce((t, p) => t + p.length, 0), bend = total >= 40 ? 2 : total >= 16 ? 1 : 0;
  const names = ['f', ...['k1', 'k2'].slice(0, bend), ...(solo ? [] : ['px', 'py'])], ns = names.length, size = 3 * n + ns;
  if (bend < 2) lens.k2 = 0; if (bend < 1) lens.k1 = 0;
  // the middle of the picture, in the phone's axes, as each photo's own axes have it
  const inCam = (l, i) => ({ f: l.f, k1: l.k1, k2: l.k2, cx: l.px * M[i][0] + l.py * M[i][3], cy: l.px * M[i][1] + l.py * M[i][4] });
  for (let round = 0; round < 7; round++) {
    const N = Array.from({ length: size }, () => new Array(size).fill(0)), b = new Array(size).fill(0), res = [];
    P.forEach((pairs, i) => { const l = inCam(lens, i); pairs.forEach((p, j) => { const q = project(apply(R[i], sky[i][j]), l); res.push(Math.hypot(p.x - q[0], p.y - q[1])); }); });
    const mid = Math.max(0.15, res.slice().sort((x, y) => x - y)[res.length >> 1]); let t = 0;
    P.forEach((pairs, i) => {
      const l = inCam(lens, i), ls = names.map(nm => { const h = nm === 'f' || nm[0] === 'p' ? 0.1 : 1e-4; return [inCam({ ...lens, [nm]: lens[nm] + h }, i), h]; });
      const tw = [0, 1, 2].map(k => { const d = [0, 0, 0]; d[k] = 1e-5; return turn(d); });
      pairs.forEach((p, j) => {
        const c = apply(R[i], sky[i][j]), q = project(c, l), rx = p.x - q[0], ry = p.y - q[1], e = res[t++] / (3 * mid), w = e >= 1 ? 0.01 : (1 - e * e) ** 2 + 0.01;
        const J = [], at = [];
        for (let k = 0; k < 3; k++) { const v = project(apply(tw[k], c), l); J.push([(v[0] - q[0]) * 1e5, (v[1] - q[1]) * 1e5]); at.push(3 * i + k); }
        ls.forEach(([m, h], k) => { const v = project(c, m); J.push([(v[0] - q[0]) / h, (v[1] - q[1]) / h]); at.push(3 * n + k); });
        for (let u = 0; u < J.length; u++) { b[at[u]] += w * (J[u][0] * rx + J[u][1] * ry); for (let v = 0; v < J.length; v++) N[at[u]][at[v]] += w * (J[u][0] * J[v][0] + J[u][1] * J[v][1]); }
      });
    });
    if (!solo) for (const nm of ['px', 'py']) { const k = 3 * n + names.indexOf(nm), w = (mid * mid) / (0.01 * lens.f) ** 2; N[k][k] += w; b[k] -= w * lens[nm]; }   // the middle is near the middle
    const x = solve(N, b); if (!x || !x.every(Number.isFinite)) return;
    for (let i = 0; i < n; i++) R[i] = mul(turn(x.slice(3 * i, 3 * i + 3)), R[i]);
    names.forEach((nm, k) => { lens[nm] += x[3 * n + k]; });
    if (Math.max(...x.slice(0, 3 * n).map(Math.abs)) < 1e-8) break;
  }
}

/* ---------- all of it for one picture ---------- */

const rooms = []; function room(k, n) { if (!rooms[k] || rooms[k].length < n) rooms[k] = new Float32Array(n); return rooms[k].length === n ? rooms[k] : rooms[k].subarray(0, n); }

/* The dots in what a look saw: raw is the sum of m.frames pictures. by: 2 makes one dot of four, which finds more where the lens isn't sharp */
function seen(m, by) {
  const w = m.W / by | 0, h = m.H / by | 0, n = w * h, raw = m.raw, grey = room(0, n), W = m.W, one = 1 / m.frames / by / by, some = [];
  if (by === 1) for (let i = 0; i < n; i++) grey[i] = raw[i] * one; else for (let y = 0, i = 0; y < h; y++) for (let x = 0, k = 2 * y * W; x < w; x++, i++, k += 2) grey[i] = (raw[k] + raw[k + 1] + raw[k + W] + raw[k + W + 1]) * one;
  // many pictures on top of one another have less grain, so fainter stars: what is even in all of it is taken off, and the rest made as strong as its grain allows
  for (let i = 7; i < n; i += 997) some.push(grey[i]); some.sort((p, q) => p - q); const q = f => some[Math.floor(f * (some.length - 1))], low = q(0.02), k = Math.max(1, Math.min(6, Math.sqrt(m.frames) * by, 180 / Math.max(1, q(0.98) - low))), less = 30 - low * k;
  for (let i = 0; i < n; i++) grey[i] = grey[i] * k + less;
  const dots = findStars(grey, w, h); if (by > 1) for (const d of dots) { d.x = d.x * by + (by - 1) / 2; d.y = d.y * by + (by - 1) / 2; } return { dots, sky: q(0.5) };
}

let list = null, mags = null, finder = null, made = 0;
/* m: { stars } once, then { raw (two bytes a dot) or dots, W, H, frames, ms, guess: [likely focal lengths in dots, the likeliest first], sure (the first of them is right), faults: [[x, y]], limit } */
function work(m) {
  if (m.stars) { list = m.stars; mags = Float64Array.from(list, s => s[2]); finder = null; return { ready: true }; }
  const t = Date.now(); let sets, sky = null;
  const large = m.W * m.H > 6e6;                 // (a large picture is looked at four dots to one: the tablet has little room, and it loses nothing by it)
  if (m.dots) sets = [m.dots]; else { const a = seen(m, large ? 2 : 1); sky = a.sky; sets = [a.dots]; if (a.dots.length < 40 && !large) { const b = seen(m, 2).dots; if (b.length > a.dots.length * 1.15) sets.unshift(b); else sets.push(b); } }
  const found = Date.now() - t, all = sets[0];
  if (m.faults && m.faults.length) sets = sets.map(s => s.filter(d => !m.faults.some(f => Math.abs(f[0] - d.x) < 2.5 && Math.abs(f[1] - d.y) < 2.5)));
  if (!finder || Math.abs(m.ms - made) > 4e7) { finder = makeFinder(apparent(frameAt(m.ms), list), mags); made = m.ms; }   // good for half a day
  let sol = null, dots = sets[0], best = -1; const guess = [].concat(m.guess), limit = m.limit || 15000, tries = [];
  if (m.sure) tries.push([guess[0], limit, 1]); guess.forEach((g, i) => tries.push([g, i || m.sure ? limit * 0.4 : limit, 7]));
  look: for (const [g, ms, spread] of tries) for (const s of sets) { const r = identify(s, m.W, m.H, finder, g, ms, spread); if (!sol || r.ok) { sol = r; dots = s; } if (r.ok) break look; if (r.why === 'few' && s === sets[sets.length - 1] && sets.every(q => q.length < 6)) break look; }
  return { dots, all: all.map(d => [d.x, d.y]), sol, sky, found, took: Date.now() - t };
}

/* Which way the camera's picture lies in the tablet's own axes (x to the right of the screen, y to its top, z out of it), as the camera's chip gives it: turned by so
   many degrees from upright. Seen from behind it, the front camera's picture has the tablet's right on its left */
function axesOf(front, by) {
  const r = front ? [-1, 0, 0] : [1, 0, 0], u = [0, 1, 0], c = Math.round(Math.cos(by * RAD)), s = Math.round(Math.sin(by * RAD));
  return { right: r.map((v, i) => c * v - s * u[i] || 0), up: r.map((v, i) => s * v + c * u[i] || 0), ahead: [0, 0, front ? 1 : -1] };
}

/* A made-up night: what a picture would show, taken at a place with the tablet turned round by so many degrees on something that slopes, one edge of it lifted (degrees about its
   x and y), and what its tilt chip would feel. For the practice and for the tests. o: { ms, lat, lon, round, lift, slope, chip: { off, gain }, front, by, W, H, f, seen (the faintest), any() } */
function pretend(o) {
  const any = o.any || Math.random, bell = () => Math.sqrt(-2 * Math.log(1 - any())) * Math.cos(2 * Math.PI * any()), chip = o.chip || {}, off = chip.off || [0.006, -0.009, 0.004], gain = chip.gain || [0.008, -0.006, 0.004, 0.003];
  const fr = frameAt(o.ms), at = apparent(fr, list || o.stars), lean = plumbAt(o.lat, o.lon) || [0, 0], la = (o.lat + lean[0] / 3600) * RAD, th = fr.gast + (o.lon + lean[1] / 3600 / Math.cos(o.lat * RAD)) * RAD, U = [cos(la) * cos(th), cos(la) * sin(th), sin(la)], E = [-sin(th), cos(th), 0], N = [-sin(la) * cos(th), -sin(la) * sin(th), cos(la)];
  const sky = v => [0, 1, 2].map(k => E[k] * v[0] + N[k] * v[1] + U[k] * v[2]), h = o.round * RAD, T = turn([(o.slope || [0, 0])[0] * RAD, (o.slope || [0, 0])[1] * RAD, 0]), L = turn([(o.lift || [0, 0])[0] * RAD, (o.lift || [0, 0])[1] * RAD, 0]);
  const over = o.front ? 1 : -1;                      // (for the back camera it lies on its screen)
  const D = [[1, 0, 0], [0, 1, 0], [0, 0, 1]].flatMap(v => { v = apply(L, [over * v[0], v[1], over * v[2]]); return sky(apply(T, [v[0] * cos(h) + v[1] * sin(h), -v[0] * sin(h) + v[1] * cos(h), v[2]])); }), C = mul(flip(toPhone(axesOf(o.front, o.by || 0))), D), dots = [], seen = o.seen || 4.2;
  (list || o.stars).forEach((st, k) => {
    const mag = st[2]; if (mag > seen + bell() * 0.2) return; const s0 = [at[3 * k], at[3 * k + 1], at[3 * k + 2]], cz = dot(s0, U); if (cz < 0.05) return;
    const zd = Math.acos(Math.min(1, cz)), r = refraction(zd), sn = sin(zd) || 1, c = apply(C, unit(s0.map((v, j) => v + r * (U[j] - cz * v) / sn))); if (c[2] < 0.25) return;
    const n = 0.3 * (1 + 0.5 * Math.max(0, mag - seen + 2)), p = project(c, { f: o.f, k1: 0.015, k2: -0.004, cx: 6, cy: -4 }), x = p[0] + o.W / 2 + bell() * n, y = p[1] + o.H / 2 + bell() * n;
    if (x > 9 && y > 9 && x < o.W - 9 && y < o.H - 9) dots.push({ x, y, light: 100 * 10 ** (-0.4 * (mag + bell() * 0.12)), clear: 9 });
  });
  dots.sort((a, b) => b.light - a.light);
  const u = apply(D, U), g = gravity(la), felt = [0, 1, 2].map(j => g * ((1 + gain[j]) * u[j] + (j === 0 ? gain[3] * u[1] : j === 1 ? -gain[3] * u[0] : 0) + off[j] + bell() * 8e-5));
  return { dots, felt };
}

root.StarFix = { RAD, EARTH_KM, frameAt, apparent, wanderers, refraction, mul, apply, flip, unit, dot, cross, turn, findStars, makeFinder, identify, project, unproject, solvePlace, kmBetween, gravity, leanMap, plumb, plumbAt, upright, average, work, axesOf, pretend };
if (typeof module !== "undefined" && module.exports) module.exports = root.StarFix;
})(typeof self !== "undefined" ? self : globalThis);
