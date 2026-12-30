// bites.js - when fish are likeliest to feed, by what anglers go by, for the fishing almanac (web/tab-fish.js): the change of light at dawn and
// dusk; the moon overhead and underfoot, and rising and setting (the solunar tables' major and minor times); and the turn of the tide. Each of them
// counts for so much around its time, and where several fall together is the best of a day; how good the day is goes by how the moon's times fall with
// the light, and by how big the tides are. How far that is to be trusted is on the page: studies find that the moon's part is small. Times are Unix seconds. No network, and nothing of the page in here.
"use strict";
const Bites = (() => {
  const M = 60, H = 3600, STEP = 10 * M;
  // How much each counts, how long it is at its full before and after, and in how long it fades away then (minutes)
  const KINDS = { over: [0.46, 60, 60, 60], under: [0.42, 60, 60, 60], moonrise: [0.27, 30, 30, 45], moonset: [0.27, 30, 30, 45], dawn: [0.36, 10, 40, 60], dusk: [0.36, 40, 10, 60], high: [0.22, 45, 45, 60], low: [0.17, 45, 45, 60] };
  const TIDE = ["high", "low"], LEAST = 0.4, GOOD = 0.56, BEST = 0.76, PART = 0.62;        // from here on it is a time to fish at all, a good one, one of the best; and a time is as long as it is so much of its top
  const RATES = [0.4, 0.493, 0.596, 0.669];                         // a day: two fish from the first of these, five from the last

  // marks: what happens, [{ k: one of KINDS, t, and to: for the light, which lasts; w: how much it counts beside 1 }]
  function value(marks, t) {
    let v = 0;
    for (const m of marks) {
      const [w, before, after, fade] = KINDS[m.k], d = t < m.t - before * M ? m.t - before * M - t : t > (m.to || m.t) + after * M ? t - (m.to || m.t) - after * M : 0;
      if (d < fade * M) v += w * (m.w === undefined ? 1 : m.w) * (1 + Math.cos(Math.PI * d / (fade * M))) / 2;
    }
    return Math.min(1, v);
  }
  // How much the moon's times count on a day, by how far it has gone from the sun (degrees): most when it is new or full
  const moonly = gone => 0.7 + 0.3 * Math.abs(Math.cos(gone * Math.PI / 180));
  // A day: { line: how good it is every ten minutes, times: [{ from, to, top: when it is best, v, grade: 0 fair, 1 good, 2 best, night, marks: what makes it }],
  // rate: 1 to 5 }. light: from when to when one would be out: what is best in the night doesn't make the day. (A time that goes over midnight is whole, and of
  // the day that its best is in: so marks are to go on for some hours before and after)
  const MORE = 18;
  function day(from, to, marks, light) {
    const n = Math.round((to - from) / STEP) + 2 * MORE, start = from - MORE * STEP, line = Array.from({ length: n + 1 }, (_, i) => value(marks, start + i * STEP)), free = line.map(() => true), times = [];
    for (;;) {
      let top = -1; line.forEach((v, i) => { if (free[i] && v >= LEAST && (top < 0 || v > line[top] + 1e-9)) top = i; });
      if (top < 0) break;
      const v = line[top], least = Math.max(LEAST, PART * v); let a = top, b = top;
      while (a > 0 && free[a - 1] && line[a - 1] >= least) a--; while (b < n && free[b + 1] && line[b + 1] >= least) b++;
      for (let i = Math.max(0, a - 2); i <= Math.min(n, b + 2); i++) free[i] = false;
      if (b - a < 4) continue;
      // (the middle of its top, which is flat; and what it owes itself to: whatever is at half of its own or more then)
      let c = top; while (c < b && line[c + 1] > v - 1e-6) c++; const at = start + Math.round((top + c) / 2) * STEP, A = start + a * STEP, Z = start + b * STEP;
      if (at < from || at >= to) continue;
      times.push({ from: A, to: Z, top: at, v, grade: v >= BEST ? 2 : v >= GOOD ? 1 : 0, night: !!light && (at < light[0] || at > light[1]), marks: marks.filter(m => value([m], at) >= KINDS[m.k][0] * (m.w === undefined ? 1 : m.w) * 0.4) });
    }
    // (two that all but touch are one, as good as the better of them)
    times.sort((p, q) => p.from - q.from);
    for (let i = 1; i < times.length; i++) { const p = times[i - 1], q = times[i]; if (q.from - p.to > 50 * M || q.to - p.from > 4.5 * H) continue; const o = p.v >= q.v ? p : q; times.splice(--i, 2, Object.assign({}, o, { from: p.from, to: q.to, marks: marks.filter(m => p.marks.includes(m) || q.marks.includes(m)) })); }
    // The day: its best three hours by the moon and the light (at what hour the tide turns is another thing on each coast, and would leave some with no good day
    // at all), and how big its tides are
    const wet = marks.filter(m => TIDE.includes(m.k) && m.t >= from && m.t < to), dry = marks.filter(m => !TIDE.includes(m.k)), size = wet.length ? wet.reduce((s, m) => s + (m.w === undefined ? 1 : m.w), 0) / wet.length : 1;
    const best = []; for (let t = light ? light[0] : from; t <= (light ? light[1] : to); t += STEP) best.push(value(dry, t)); best.sort((p, q) => q - p);
    const mean = best.slice(0, 18).reduce((p, q) => p + q, 0) / 18 + 0.3 * (size - 1);
    return { from, to, line: line.slice(MORE, n - MORE + 1), times, mean, rate: 1 + RATES.filter(r => mean >= r).length };
  }
  // A day at a place, out of the sun's and the moon's paths and the tides (sunmoon.js, tides.js): that day, with its marks, its first and last light and its tides
  const usual = new Map();
  function of(sky, tides, from, to, lat, lon, port) {
    const p = from - 6 * H, q = to + 6 * H, w = moonly(sky.gone((from + to) / 2)), marks = [], sun = sky.sun(lat, lon, p, q), l = tides.turns(port, p - 9 * H, q + 9 * H);
    // (how far the sea goes up and down there on the whole, for how big a tide is beside that)
    if (!usual.has(port)) { const y = tides.turns(port, 1.8e9, 1.8e9 + 29.5 * 24 * H); let s = 0; for (let i = 1; i < y.length; i++) s += Math.abs(y[i].m - y[i - 1].m); usual.set(port, s / (y.length - 1) || 1); }
    for (const x of sky.over(lon, p, q)) marks.push({ k: x.up ? "over" : "under", t: x.t, w });
    for (const x of sky.moon(lat, lon, p, q)) marks.push({ k: x.up ? "moonrise" : "moonset", t: x.t, w });
    for (const x of sky.dusk(lat, lon, p, q)) { const s = sun.find(y => y.up === x.up && Math.abs(y.t - x.t) < 3 * H); if (s) marks.push(x.up ? { k: "dawn", t: x.t, to: s.t } : { k: "dusk", t: s.t, to: x.t }); }
    l.forEach((x, i) => { if (i && x.t > p && x.t < q) marks.push({ k: x.high ? "high" : "low", t: x.t, w: Math.min(1.3, Math.max(0.6, Math.abs(x.m - l[i - 1].m) / usual.get(port))) }); });
    const dawn = marks.find(m => m.k === "dawn" && m.t >= from), dusk = marks.filter(m => m.k === "dusk" && m.to < to).pop(), a = dawn ? dawn.t : null, b = dusk ? dusk.to : null;
    return Object.assign(day(from, to, marks, dawn && dusk ? [a - H, b + 1.5 * H] : null), { marks, dawn: a, dusk: b, tides: l });
  }
  return { day, of, value, moonly, STEP, LEAST, GOOD, BEST };
})();
if (typeof module !== "undefined") module.exports = Bites;
