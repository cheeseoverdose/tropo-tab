// tides.js - high and low water round New Zealand for any day, worked out in the page with no network: Tropo Deck's tidecalc.c in
// JavaScript, by the same waves (tides.json, made by tools/weather_data.js). A tide is a sum of 64 waves, each at a speed of the
// moon's or the sun's; 87 ports have waves of their own, fitted to LINZ's tables, and 105 more places go by one of those, so many
// minutes earlier or later. Times are Unix seconds, heights metres above chart datum.
"use strict";
const Tides = (() => {
  const EPOCH = 946684800, STEP = 600, PIECE = 864000, PAD = 43200, WOBBLE = 0.015, DAY = 86400, R = Math.PI / 180;
  let D = null;

  // The waves of a port as they stand at t (seconds since 2000): how high each is, how high it was a quarter of a turn ago, and
  // the turn it makes in a step. The moon's node, which swells them and holds them back, is taken as still for ten days
  function setOff(p, t, mid) {
    const n = D.wave.length, v = new Float64Array(n), s = new Float64Array(n), w = new Float64Array(n), c = new Float64Array(n), q = new Float64Array(n);
    const d = mid / DAY - 0.5, moon = 218.3164477 + 13.17639648 * d, sun = 280.4664567 + 0.98564736 * d, near = 83.3532465 + 0.11140353 * d,
      p1 = 282.93768 + 0.00004708 * d, tau = 360 * ((mid % DAY) / DAY) + sun - moon, node = (125.0445479 - 0.05295377 * d) % 360 * R,
      cn = Math.cos(node), sn = Math.sin(node), port = D.port[p];
    for (let i = 0; i < n; i++) {
      const [l, m, h, a, b, by] = D.wave[i];
      let f = 1, u = 0;
      for (let k = 0; k < by.length; k++) for (let j = 0; j < by[k]; j++) { f *= D.node[k][0] + D.node[k][1] * cn; u += D.node[k][2] * sn; }
      w[i] = (l * (360 + 0.98564736 - 13.17639648) + m * 13.17639648 + h * 0.98564736 + a * 0.11140353 + b * 0.00004708) * R / DAY;
      const at = (l * tau + m * moon + h * sun + a * near + b * p1 + u) * R + w[i] * (t - mid), C = f * port[2 * i] * 1e-4, S = f * port[2 * i + 1] * 1e-4,
        ca = Math.cos(at), sa = Math.sin(at);
      v[i] = C * ca + S * sa; s[i] = S * ca - C * sa;
      c[i] = Math.cos(w[i] * STEP); q[i] = Math.sin(w[i] * STEP);
    }
    return { n, v, s, w, c, q };
  }

  // Where its slope is nothing within the step from here: [seconds on, how high it is then]
  function top(z, at) {
    let h = 0;
    for (let turn = 0; turn < 4; turn++) {
      let s = 0, b = 0; h = 0;
      for (let i = 0; i < z.n; i++) {
        const w = z.w[i], c = Math.cos(w * at), n = Math.sin(w * at), q = z.v[i] * c + z.s[i] * n;
        h += q; s += w * (z.s[i] * c - z.v[i] * n); b -= w * w * q;
      }
      if (turn === 3 || Math.abs(b) < 1e-12) break;
      at = Math.max(0, Math.min(STEP, at - s / b));
    }
    return [at, h];
  }

  // A port's own highs and lows, and no wobbles. Each ten days are gone through from their beginning whatever was asked for, so
  // that a tide is the same to the second wherever it is shown
  function found(p, from, to) {
    const out = [];
    for (let a = from - from % PIECE; a < to; a += PIECE) {
      const z = setOff(p, a, a + PIECE / 2), { n, v, s, w, c, q } = z;
      let was = 0;
      for (let i = 0; i < n; i++) was += w[i] * s[i];
      for (let t = a; t < a + PIECE + STEP && t < to; t += STEP) {
        let now = 0;
        for (let i = 0; i < n; i++) now += w[i] * (s[i] * c[i] - v[i] * q[i]);
        if ((was > 0) !== (now > 0) && t + STEP > from) {
          const [at, m] = top(z, STEP * was / (was - now)), one = { t: t + Math.floor(at + 0.5), m: m + D.place[p][6], high: was > 0 };
          if (out.length && out[out.length - 1].high === one.high) out[out.length - 1] = one; else out.push(one);
        }
        for (let i = 0; i < n; i++) { const x = v[i] * c[i] + s[i] * q[i]; s[i] = s[i] * c[i] - v[i] * q[i]; v[i] = x; }
        was = now;
      }
    }
    while (out.length > 3) {                    // the least of the rises and falls that is only a wobble goes, and both its ends with it
      let k = 0;
      for (let i = 1; i + 1 < out.length; i++) if (Math.abs(out[i + 1].m - out[i].m) < Math.abs(out[k + 1].m - out[k].m)) k = i;
      if (Math.abs(out[k + 1].m - out[k].m) > WOBBLE) break;
      out.splice(k, 2);
    }
    return out;
  }

  return {
    set(d) { D = d; },
    get ready() { return !!D; },
    get credit() { return D ? D.credit : ""; },
    count: () => D.place.length,
    // A place: its name, where it is, the port it goes by (or none) and whether LINZ calls it approximate
    place(i) { const p = D.place[i]; return p && { i, name: p[0], lat: p[1], lon: p[2], by: p[3] < 0 ? null : D.place[p[3]][0], about: !!p[8] }; },
    find: name => D.place.findIndex(p => p[0] === name),
    km(i, lat, lon) {
      const p = D.place[i], a = (lat - p[1]) * R, b = ((lon - p[2] + 540) % 360 - 180) * R, h = Math.sin(a / 2) ** 2 + Math.cos(lat * R) * Math.cos(p[1] * R) * Math.sin(b / 2) ** 2;
      return 12742 * Math.asin(Math.min(1, Math.sqrt(h)));
    },
    // Every place, the nearest first: [[its number, how far], ...]
    near(lat, lon) { return D.place.map((_, i) => [i, this.km(i, lat, lon)]).sort((a, b) => a[1] - b[1]); },
    // The highs and lows from one time to another, in order: [{ t, m, high }]
    turns(i, from, to) {
      const p = D.place[i], a = Math.floor(from) - EPOCH, b = Math.floor(to) - EPOCH, by = p[3] < 0 ? i : p[3];
      if (a < PAD || b <= a) return [];
      return found(by, a - PAD, b + PAD).map(t => p[3] < 0 ? t : { t: t.t + 60 * (t.high ? p[4] : p[5]), m: (t.m - D.place[by][6]) * p[7] + p[6], high: t.high })
        .filter(t => t.t >= a && t.t < b).map(t => ({ t: t.t + EPOCH, m: t.m, high: t.high }));
    },
    // How high it is between one and the next, as LINZ has it worked out: half a wave from one to the other
    between(a, b, t) { const x = b.t > a.t ? Math.max(0, Math.min(1, (t - a.t) / (b.t - a.t))) : 0; return a.m + (b.m - a.m) * (1 - Math.cos(Math.PI * x)) / 2; },
  };
})();
if (typeof module !== "undefined") module.exports = Tides;
