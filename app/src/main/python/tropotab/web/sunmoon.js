// sunmoon.js - when the sun and the moon rise and set, how much of the moon is lit, and when it is new, full or half; worked out in the page
// with no network, by Jean Meeus's Astronomical Algorithms (chapters 25 and 47, the moon by its larger terms). Good to a minute for the sun
// and two for the moon (tests/test_weather.py holds it against PyEphem). Times are Unix seconds, places degrees, south and west negative.
"use strict";
const SunMoon = (() => {
  const R = Math.PI / 180, DAY = 86400, sin = d => Math.sin(d * R), cos = d => Math.cos(d * R), turn = d => (d % 360 + 360) % 360;
  // (dynamical time runs ahead of the clock by some 70 seconds in these years)
  const century = t => ((t + 70) / DAY + 2440587.5 - 2451545) / 36525;

  // Where the sun is on the sky: [longitude, latitude, how far in km]
  function sun(t) {
    const T = century(t), M = 357.52911 + 35999.05029 * T, w = 125.04 - 1934.136 * T;
    return [turn(280.46646 + 36000.76983 * T + (1.914602 - 0.004817 * T) * sin(M) + 0.019993 * sin(2 * M) + 0.000289 * sin(3 * M) - 0.00569 - 0.00478 * sin(w)), 0, 149597870];
  }
  // The moon's larger terms: how much, by D, M, M' and F. In longitude and distance; in latitude
  const LONG = [[6288774, -20905355, 0, 0, 1, 0], [1274027, -3699111, 2, 0, -1, 0], [658314, -2955968, 2, 0, 0, 0], [213618, -569925, 0, 0, 2, 0], [-185116, 48888, 0, 1, 0, 0], [-114332, -3149, 0, 0, 0, 2],
    [58793, 246158, 2, 0, -2, 0], [57066, -152138, 2, -1, -1, 0], [53322, -170733, 2, 0, 1, 0], [45758, -204586, 2, -1, 0, 0], [-40923, -129620, 0, 1, -1, 0], [-34720, 108743, 1, 0, 0, 0], [-30383, 104755, 0, 1, 1, 0],
    [15327, 10321, 2, 0, 0, -2], [-12528, 0, 0, 0, 1, 2], [10980, 79661, 0, 0, 1, -2], [10675, -34782, 4, 0, -1, 0], [10034, -23210, 0, 0, 3, 0], [8548, -21636, 4, 0, -2, 0], [-7888, 24208, 2, 1, -1, 0], [-6766, 30824, 2, 1, 0, 0],
    [-5163, -8379, 1, 0, -1, 0], [4987, -16675, 1, 1, 0, 0], [4036, -12831, 2, -1, 1, 0], [3994, -10445, 2, 0, 2, 0], [3861, -11650, 4, 0, 0, 0], [3665, 14403, 2, 0, -3, 0], [-2689, -7003, 0, 1, -2, 0], [2390, 10056, 2, -1, -2, 0], [-2348, 6322, 1, 0, 1, 0],
    [2236, -9884, 2, -2, 0, 0]];
  const LAT = [[5128122, 0, 0, 0, 1], [280602, 0, 0, 1, 1], [277693, 0, 0, 1, -1], [173237, 2, 0, 0, -1], [55413, 2, 0, -1, 1], [46271, 2, 0, -1, -1], [32573, 2, 0, 0, 1], [17198, 0, 0, 2, 1], [9266, 2, 0, 1, -1], [8822, 0, 0, 2, -1],
    [8216, 2, -1, 0, -1], [4324, 2, 0, -2, -1], [4200, 2, 0, 1, 1], [-3359, 2, 1, 0, -1], [2463, 2, -1, -1, 1], [2211, 2, -1, 0, 1], [2065, 2, -1, -1, -1]];
  function moon(t) {
    const T = century(t), L = 218.3164477 + 481267.88123421 * T - 0.0015786 * T * T, D = 297.8501921 + 445267.1114034 * T - 0.0018819 * T * T, M = 357.5291092 + 35999.0502909 * T, N = 134.9633964 + 477198.8675055 * T + 0.0087414 * T * T,
      F = 93.272095 + 483202.0175233 * T - 0.0036539 * T * T, E = 1 - 0.002516 * T, much = m => m ? E ** Math.abs(m) : 1;
    let l = 3958 * sin(119.75 + 131.849 * T) + 1962 * sin(L - F), r = 0, b = -2235 * sin(L) + 382 * sin(313.45 + 481266.484 * T);
    for (const [a, c, d, m, n, f] of LONG) { const x = d * D + m * M + n * N + f * F; l += a * much(m) * sin(x); r += c * much(m) * cos(x); }
    for (const [a, d, m, n, f] of LAT) b += a * much(m) * sin(d * D + m * M + n * N + f * F);
    return [turn(L + l * 1e-6 - 0.00478 * sin(125.04 - 1934.136 * T)), b * 1e-6, 385000.56 + r * 1e-3];
  }

  // Where it is as seen from there: how far it is north of the equator, how far it has turned past due north or south (its hour angle), how far away
  function seen(what, t, lon) {
    const [l, b, far] = what(t), T = century(t), e = 23.439291 - 0.0130042 * T, d = Math.asin(sin(b) * cos(e) + cos(b) * sin(e) * sin(l)) / R, a = Math.atan2(sin(l) * cos(e) - Math.tan(b * R) * sin(e), cos(l)) / R;
    return [d, 280.46061837 + 360.98564736629 * (t / DAY + 2440587.5 - 2451545) + lon - a, far];
  }
  // How high it stands there, in degrees, less the height at which it is called risen: the sun's upper edge (or how far under the horizon its
  // middle is to be); the moon's upper edge, which is seen lower than from the Earth's middle
  function above(what, t, lat, lon, low) {
    const [d, h, far] = seen(what, t, lon), high = Math.asin(sin(lat) * sin(d) + cos(lat) * cos(d) * cos(h)) / R;
    return high - (low !== undefined ? low : 0.7275 * Math.asin(6378.14 / far) / R - 0.5667);
  }
  // When the moon stands highest there, and when it is right under one's feet, between two times: [{ t, up }]. It goes round in 24 h 50 min
  function over(lon, from, to) {
    const out = [], at = t => turn(seen(moon, t, lon)[1]), RATE = 360 / 89428;
    for (let t = from + turn(-at(from)) % 180 / RATE; t < to + 3600; t += 180 / RATE) {
      const up = Math.round(at(t) / 180) % 2 === 0; let x = t; for (let i = 0; i < 4; i++) x -= (((at(x) - (up ? 0 : 180)) + 540) % 360 - 180) / RATE;
      if (x >= from && x < to) out.push({ t: Math.round(x), up }); t = x;
    }
    return out;
  }
  // When it comes up and goes down between two times: [{ t, up }]
  function turns(what, lat, lon, from, to, low) {
    const out = [], f = t => above(what, t, lat, lon, low);
    for (let t = from, a = f(t); t < to; t += 600) {
      const b = f(t + 600);
      if ((a > 0) !== (b > 0)) { let x = t, y = t + 600; for (let i = 0; i < 12; i++) { const m = (x + y) / 2; if ((f(m) > 0) === (a > 0)) x = m; else y = m; } if (x < to) out.push({ t: Math.round((x + y) / 2), up: b > 0 }); }
      a = b;
    }
    return out;
  }
  const gone = t => turn(moon(t)[0] - sun(t)[0]);           // how far the moon has gone from the sun: 0 new, 90 half and growing, 180 full
  return {
    gone,
    lit: t => (1 - cos(gone(t))) / 2,
    sun: (lat, lon, from, to) => turns(sun, lat, lon, from, to, -0.833), dusk: (lat, lon, from, to) => turns(sun, lat, lon, from, to, -6), moon: (lat, lon, from, to) => turns(moon, lat, lon, from, to), over,
    // New (0), half and growing (1), full (2), half and going (3), between two times: [{ t, k }]
    phases(from, to) {
      const out = [];
      for (let t = from, a = gone(t); t < to; t += DAY) {
        const b = gone(t + DAY), k = Math.floor(b / 90) % 4;
        if (Math.floor(a / 90) !== Math.floor(b / 90)) { let x = t, y = t + DAY; const past = s => turn(gone(s) - 90 * k) < 180; for (let i = 0; i < 14; i++) { const m = (x + y) / 2; if (past(m)) y = m; else x = m; } if (y < to) out.push({ t: Math.round(y), k }); }
        a = b;
      }
      return out;
    },
  };
})();
if (typeof module !== "undefined") module.exports = SunMoon;
