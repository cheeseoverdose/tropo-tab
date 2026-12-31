// star_try.js - Star fix's sums (web/starfix.js) tried in node on made-up nights:  node star_try.js                 what each level comes to, and pictures drawn, looked at and solved
//                                                                                  node star_try.js poses LEVEL SIDE LAT LON      what the pretend tablet is to see and feel (fake_tablet.py); LEVEL may be two readings: low+low
"use strict";
const fs = require("fs"), path = require("path"), web = path.join(__dirname, "../app/src/main/python/tropotab/web"), S = require(path.join(web, "starfix.js"));
const stars = JSON.parse(fs.readFileSync(path.join(web, "stars.json"))); S.work({ stars });
const lean = n => { const b = fs.readFileSync(path.join(__dirname, "../app/src/main/assets", n + ".lean")); return S.leanMap(b.buffer.slice(b.byteOffset, b.byteOffset + b.length)); };
S.plumb(lean("new-zealand"), lean("world"));         // (gravity leans in every made-up night, too: what the tablet feels is not quite where the maps have down)
let seed = 4; const any = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; }, bell = () => Math.sqrt(-2 * Math.log(1 - any())) * Math.cos(2 * Math.PI * any());
const W = 2560, H = 1920, LENS = { front: 2.3 / 1.12e-3, back: 3.0 / 1.12e-3 }, BY = { front: 270, back: 90 };
const PLAN = { low: [[0], [180]], medium: [[0], [90], [180], [270]], high: [[0], [90], [180], [270], [360, [5, 0]], [450, [0, 5]]],
  super: [[0], [90], [180], [270], [360, [5, 0]], [450, [5, 0]], [540, [0, 5]], [630, [0, 5]], [720], [810], [900], [990]] };
const at = (r, f) => r.slice().sort((a, b) => a - b)[Math.min(r.length - 1, Math.floor(f * r.length))];

function night(level, side, { lat = -36.75, lon = 175.8, ms = Date.UTC(2026, 11, 30, 10, 30), slope = [0.7, -0.4], chip, seen } = {}) {
  const from = any() * 360;
  return PLAN[level].map(([round, lift], i) => { const t = ms + i * 45000; return { ms: t, lift, ...S.pretend({ ms: t, lat, lon, round: from + round + (any() - 0.5) * 16, lift, slope, chip, seen, front: side === "front", by: BY[side], W, H, f: LENS[side], any }) }; });
}
const solve = (shots, side) => S.solvePlace(shots.map(s => ({ sol: s.sol, axes: S.axesOf(side === "front", BY[side]), felt: s.felt, ms: s.ms, frame: S.frameAt(s.ms) })));

if (process.argv[2] === "poses") {
  const [level, side, lat, lon] = process.argv.slice(3);
  console.log(JSON.stringify(level.split("+").flatMap((l, i) => night(l, side, { lat: +lat, lon: +lon, ms: Date.UTC(2026, 11, 30, 10, 30 + 15 * i) })).map(p => ({ ms: p.ms, felt: p.felt, dots: p.dots.map(d => [+d.x.toFixed(2), +d.y.toFixed(2), +d.light.toFixed(3)]) }))));
  process.exit(0);
}
const out = { levels: {}, pictures: {} };
// What each level comes to over many nights and places, with tilt chips as bad as they come: how far out, and how often within what it says
for (const level of Object.keys(PLAN)) {
  const N = +(process.argv[2] || 16), r = [];
  for (let k = 0; k < N; k++) {
    const lat = -45 + any() * 10, lon = 168 + any() * 10, shots = night(level, k % 2 ? "back" : "front", { lat, lon, ms: Date.UTC(2026, 11, 30, 9, 40) + (any() * 340 | 0) * 864e5 + any() * 5 * 36e5, slope: [bell() * 0.7, bell() * 0.7], chip: { off: [bell() * 0.02, bell() * 0.02, bell() * 0.02], gain: [bell() * 0.015, bell() * 0.015, bell() * 0.015, bell() * 0.009] } });
    for (const s of shots) s.sol = S.work({ dots: s.dots, W, H, ms: s.ms, guess: [LENS[k % 2 ? "back" : "front"] * (0.97 + 0.06 * any())] }).sol;
    const a = solve(shots, k % 2 ? "back" : "front"); r.push({ km: S.kmBetween(a, { lat, lon }), says: a.within, all: shots.every(s => s.sol.ok) });
  }
  out.levels[level] = { half: +at(r.map(x => x.km), 0.5).toFixed(2), most: +at(r.map(x => x.km), 0.94).toFixed(2), says: +at(r.map(x => x.says), 0.5).toFixed(2), inside: r.filter(x => x.km <= x.says).length / N, named: r.filter(x => x.all).length / N };
}
// Pictures as the camera's chip would give them, with faults of its own, which stay where they are while the tablet is turned: the whole way from two bytes a dot to a place
function draw(dots, faults, frames, blur) {
  const raw = new Uint16Array(W * H); for (let i = 0; i < raw.length; i++) raw[i] = frames * 18 + Math.sqrt(frames) * 7.6 * (any() + any() + any() - 1.5);
  const spot = (x, y, a, b) => { const r = Math.ceil(b * 3.5); for (let v = Math.round(y) - r; v <= Math.round(y) + r; v++) for (let u = Math.round(x) - r; u <= Math.round(x) + r; u++) if (u >= 0 && v >= 0 && u < W && v < H) raw[v * W + u] = Math.min(65535, raw[v * W + u] + a * frames * Math.exp(-((u - x) ** 2 + (v - y) ** 2) / 2 / b / b)); };
  for (const d of dots) spot(d.x, d.y, Math.min(210, d.light * 40 / blur / blur), blur); for (const [x, y] of faults) spot(x, y, 190, 0.9); return raw;
}
for (const [name, side, blur, count] of [["sharp", "front", 1.1, 0], ["soft", "back", 2.4, 0], ["faulty", "front", 1.3, 60]]) {
  const shots = night("medium", side), faults = Array.from({ length: count }, () => [any() * (W - 40) + 20, any() * (H - 40) + 20]), found = [];
  for (const [i, s] of shots.entries()) {
    const raw = draw(s.dots, faults, 16, blur); Object.assign(s, S.work({ raw, W, H, frames: 16, ms: s.ms, guess: [LENS[side] * 1.03], limit: count ? 1500 : 15000 })); found.push(s.all.length);
    if (count && i) { const same = s.all.filter(d => shots[0].all.some(e => Math.abs(e[0] - d[0]) < 2.2 && Math.abs(e[1] - d[1]) < 2.2)); for (const q of shots.slice(0, i + 1)) if (!q.sol.ok) q.sol = S.work({ dots: q.dots, faults: same, W, H, ms: q.ms, guess: [LENS[side] * 1.03] }).sol; out.faults = same.length; }
  }
  const a = solve(shots, side); out.pictures[name] = { found, named: shots.map(s => s.sol.ok ? s.sol.pairs.length : s.sol.why), km: a ? +S.kmBetween(a, { lat: -36.75, lon: 175.8 }).toFixed(2) : null, says: a && +a.within.toFixed(1) };
}
// Gravity's lean: how it is known in some places (metres to the north and east, from LINZ's own map), and a place put right by it, from as far out as it would be without
out.plumb = [["Hamilton", -37.787, 175.283], ["Whitianga", -36.833, 175.7], ["Kaikoura", -42.4, 173.68], ["Invercargill", -46.413, 168.347]].map(([name, lat, lon]) => {
  const l = S.plumbAt(lat, lon), from = { lat: lat + l[0] / 3600, lon: lon + l[1] / 3600 / Math.cos(lat * S.RAD) }, to = S.upright(from); return { name, north: l[0] * 30.887, east: l[1] * 30.887, was: S.kmBetween(from, { lat, lon }), is: S.kmBetween(to, { lat, lon }) };
});
// ... and beyond New Zealand, the Chathams by either way of saying where they are, and with no map at all
out.away = [[-33.87, 151.21], [-43.95, -176.56], [-43.95, 183.44], [-18.14, 178.44], [40.71, -74.01], [40.01, -105.27], [27.71, 85.32], [90, 0], [-90, 77]].map(p => { const l = S.plumbAt(...p); return l && [...l, l.coarse]; });
out.near = [S.plumbAt(-37.787, 175.283).coarse, S.plumbAt(-46.413, 168.347).coarse, S.upright({ lat: 27.71, lon: 85.32 }).coarse];
{ const all = [lean("new-zealand"), lean("world")]; out.meet = [[-37.787, 175.283], [-41.29, 174.78], [-43.53, 172.64], [-36.6, 176.4]].map(p => all.map(m => { S.plumb(m); return [...S.plumbAt(...p)]; })); S.plumb(); out.none = [S.plumbAt(-37.787, 175.283), S.upright({ lat: 0, lon: 0 })]; S.plumb(...all); }
// Two whole readings at one spot, the tablet warmed by a hand between them so that its chip is out by another amount, averaged; and one of them from somewhere else
{ const one = [], two = [], N = +(process.argv[2] || 16); let inside = 0, last;
  for (let k = 0; k < N; k++) {
    const lat = -45 + any() * 9, lon = 168.5 + any() * 9, ms = Date.UTC(2026, 11, 30, 9, 40) + (any() * 340 | 0) * 864e5 + any() * 4 * 36e5, off = [bell() * 0.02, bell() * 0.02, bell() * 0.02], gain = [bell() * 0.015, bell() * 0.015, bell() * 0.015, bell() * 0.009];
    const r = [0, 1].map(i => { const shots = night("high", "front", { lat, lon, ms: ms + i * 12e5, slope: [bell() * 0.7, bell() * 0.7], chip: { off: off.map(v => v + i * bell() * 0.002), gain } }); for (const s of shots) s.sol = S.work({ dots: s.dots, W, H, ms: s.ms, guess: [LENS.front] }).sol; return solve(shots, "front"); });
    const a = S.average(r); one.push(S.kmBetween(r[0], { lat, lon })); two.push(S.kmBetween(a, { lat, lon })); inside += two[k] <= a.within; last = r;
  }
  const elsewhere = S.average([last[0], { ...last[1], lat: last[1].lat + 0.09 }]);
  out.twice = { one: +at(one, 0.5).toFixed(2), two: +at(two, 0.5).toFixed(2), most: +at(two, 0.94).toFixed(2), inside: inside / N, elsewhere: +elsewhere.within.toFixed(1) }; }
console.log(JSON.stringify(out));
