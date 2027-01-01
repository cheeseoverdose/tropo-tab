// sea3d-reader.js - what this tablet's own drawing of the 3D map (sea3d-light.js) has worked out of a square
// beforehand, on top of what the Pi's reader.js does. Run as a worker in the place of that one, which it loads; and on the
// page itself in a browser too old for that. All of it is there once more in C (tools/sea3d/reader.c), several times as fast,
// for the browsers that can run it: quick().
//
// Of each quarter of a square, 256 cells wide: the corners of four meshes over it, of 128, 64, 32 and 16 pieces to a side
// (each corner the mean of the cells round it, as the Pi's page has the graphics chip work out for every picture), with how
// the ground rises round each, which says how many depth lines there is room for; its lowest and highest; how far each mesh
// strays from the ground; and whether it has holes. And the heights as they are, in metres from the square's middle one.
"use strict";
if (typeof document === "undefined") importScripts("/3d/reader.js", "/sea3d-wasm.js");
const SquareLight = (() => {
  const CELLS = 512, EDGE = 6, S = CELLS + 1 + 2 * EDGE, NONE = 65535, QUARTER = CELLS / 2, STEPS = [2, 4, 8, 16];
  const HOLE = -32000; // what a height is where there is none
  // where each mesh starts, in corners from its quarter's first: its own corners row by row, then those of its skirt
  const OFF = [];
  let PER = 0;
  for (const s of STEPS) {
    const n = QUARTER / s;
    OFF.push(PER);
    PER += (n + 1) * (n + 1) + 4 * (n + 1);
  }

  // How wide a cell of a level is, in metres: 1, 2, 4... and half a metre for the one before the first (the Pi's reader has none of those: it is told that they
  // are the first's, and the heights twice as far apart where it is how steep the ground is that is wanted)
  const wide = level => 2 ** level, pis = level => Math.max(0, level);
  const leaning = (h, k, level, step) => SquareReader.leans(h, k, pis(level), level < 0 ? step / wide(level) : step);

  // Four bytes to a corner: its height, as the square counts them, and how the ground rises round it to the east and to
  // the north, a byte each: the root of that over 4, so that the sea floor's gentle slopes aren't all nought
  function meshes(v, low, level, step) {
    const out = new Uint16Array(2 * 4 * PER), steep = step / (16 * wide(level)) / 4, last = S - 1;
    const byte = d => {
      const a = d < 0 ? -d : d, q = Math.round(127 * Math.sqrt(a * steep > 1 ? 1 : a * steep));
      return (d < 0 ? -q : q) & 255;
    };
    for (let q = 0; q < 4; q++) {
      const x0 = EDGE + (q & 1) * QUARTER, y0 = EDGE + (q >> 1) * QUARTER, lo = low[q];
      for (let k = 0; k < 4; k++) {
        const s = STEPS[k], n = QUARTER / s, half = Math.min(s >> 1, EDGE), up = half * S;
        const from = 2 * (q * PER + OFF[k]);
        let o = from;
        for (let y = 0; y <= n; y++) {
          const cy = y0 + y * s, above = Math.max(0, cy - 8) * S, under = Math.min(last, cy + 8) * S;
          for (let x = 0; x <= n; x++) {
            const cx = x0 + x * s, i = cy * S + cx;
            const c = v[i];
            let a = c, w = 1;
            if (k || c === NONE) { // (the finest has the cells as they are)
              const l = v[i - half], r = v[i + half], t = v[i - up], b = v[i + up];
              const tl = v[i - up - half], tr = v[i - up + half], bl = v[i + up - half], br = v[i + up + half];
              a = w = 0;
              if (c !== NONE) { a += 4 * c; w += 4; }
              if (l !== NONE) { a += 2 * l; w += 2; }
              if (r !== NONE) { a += 2 * r; w += 2; }
              if (t !== NONE) { a += 2 * t; w += 2; }
              if (b !== NONE) { a += 2 * b; w += 2; }
              if (tl !== NONE) { a += tl; w++; }
              if (tr !== NONE) { a += tr; w++; }
              if (bl !== NONE) { a += bl; w++; }
              if (br !== NONE) { a += br; w++; }
            }
            out[o++] = w ? a / w + 0.5 : lo;
            const e = v[cy * S + Math.min(last, cx + 8)], f = v[cy * S + Math.max(0, cx - 8)], g = v[above + cx], h = v[under + cx];
            out[o++] = byte(e === NONE || f === NONE ? 0 : e - f) | byte(g === NONE || h === NONE ? 0 : g - h) << 8;
          }
        }
        // the skirt: the corners along each side once more, in the order that view.js has them (mesh)
        const put = i => { out[o++] = out[from + 2 * i]; out[o++] = out[from + 2 * i + 1]; };
        for (let i = 0; i <= n; i++) put(i);
        for (let i = 0; i <= n; i++) put(n * (n + 1) + i);
        for (let i = 0; i <= n; i++) put(i * (n + 1));
        for (let i = 0; i <= n; i++) put(i * (n + 1) + n);
      }
    }
    return out;
  }

  // What stands on the ground of a square, buildings and trees (tools/ground/make.py): a byte to a cell, and how many metres it stands for
  const stands = c => c <= 120 ? c * 0.05 : c <= 200 ? 6 + (c - 120) * 0.125 : 16 + (c - 200);
  // A square's heights with that on them, so many times as high as it is
  function standing(h, up, step, times) {
    const more = Float32Array.from({ length: 256 }, (_, c) => stands(c) * times / step), out = new Uint16Array(h.length);
    for (let i = 0; i < h.length; i++) out[i] = h[i] === NONE ? NONE : Math.min(NONE - 1, h[i] + more[up[i]] + 0.5);
    return out;
  }
  // What of it is shown: 1 the trees, 2 the buildings, 3 both. is says which is which (tools/ground/make.py): 0 a tree, 1 a building, and from 2 on how high the roof
  // is that a tree hangs over; null where nobody knows, and then it all counts as buildings. -> what shows, and a bit for each cell of which that is a tree
  function shown(up, is, show) {
    const out = new Uint8Array(up.length), trees = new Uint8Array((up.length + 7) >> 3), all = is ? show : 2;
    for (let i = 0; i < up.length; i++) {
      const w = is ? is[i] : 1, tree = w !== 1 && (all & 1) === 1;
      out[i] = tree ? up[i] : !(all & 2) || w === 0 ? 0 : w === 1 ? up[i] : w;
      if (tree && out[i]) trees[i >> 3] |= 1 << (i & 7);
    }
    return { up: out, trees };
  }
  // Which way its cells lean then; and how high it is there, in the bush's place: half a metre of the picture to a step, twice that number, and one more for a tree
  function leansOf(h, k, up, trees, level, step, times) {
    const out = leaning(h, k, level, step), more = Uint8Array.from({ length: 256 }, (_, c) => 2 * Math.floor(Math.min(127, stands(c) * times * 2 + 0.5)));
    for (let i = 0; i < up.length; i++) if (!(k[i] >= 16 && k[i] < 251)) out[4 * i + 3] = more[up[i]] ? more[up[i]] | trees[i >> 3] >> (i & 7) & 1 : 0;
    return out;
  }
  // What reader.js says of a square, said of it with all that on it. h stays the ground
  function raised(r, up, trees, level, step, zero, times) {
    const h = standing(r.h, up, step, times), even = SquareReader.even(h, r.k, pis(level), step, zero);
    return { h: r.h, k: r.k, up, trees, even, lean: leansOf(h, r.k, up, trees, level, step, times), ...SquareReader.parts(h, even, r.k) };
  }

  // A square's heights as they would be had no laser been there: along a smooth curve (a cubic B-spline) through what the map has every 32 m. p: {h: those heights, in
  // metres, w: how many to a row, x, y: where among them the square's first cell is, s: how far it is from there to the next}
  function rough(h, p, step, zero) {
    const n = p.h.length / p.w, out = new Uint16Array(h.length), part = new Float32Array(n * S), at = new Int32Array(S), of = new Float32Array(4 * S);
    const along = from => {
      for (let i = 0; i < S; i++) {
        const q = from + i * p.s, f = Math.floor(q), u = q - f, v = 1 - u;
        at[i] = f - 1;
        of.set([v * v * v / 6, (3 * u * u * u - 6 * u * u + 4) / 6, (3 * v * v * v - 6 * v * v + 4) / 6, u * u * u / 6], 4 * i);
      }
    };
    along(p.x);
    for (let j = 0; j < n; j++) {
      for (let i = 0; i < S; i++) {
        const a = j * p.w + at[i], b = 4 * i;
        part[j * S + i] = p.h[a] * of[b] + p.h[a + 1] * of[b + 1] + p.h[a + 2] * of[b + 2] + p.h[a + 3] * of[b + 3];
      }
    }
    along(p.y);
    for (let j = 0; j < S; j++) {
      const a = at[j] * S, b = 4 * j, w = of[b], x = of[b + 1], y = of[b + 2], z = of[b + 3];
      for (let i = 0, o = j * S; i < S; i++, o++) {
        const v = part[a + i] * w + part[a + S + i] * x + part[a + 2 * S + i] * y + part[a + 3 * S + i] * z;
        out[o] = h[o] === NONE ? NONE : Math.max(0, Math.min(NONE - 1, (v + zero) / step + 0.5));
      }
    }
    return out;
  }

  // From what reader.js says of a square ({h, k, even, lean, mm, holes, off}) to what the tablet draws it with
  function light(r, level, step, zero) {
    const v = r.even, n = S * S, low = new Uint16Array(4), high = new Uint16Array(4), off = new Float32Array(16), holes = new Uint8Array(4);
    let lo = NONE, hi = 0;
    for (let q = 0; q < 4; q++) {
      low[q] = NONE;
      for (let p = 0; p < 4; p++) {
        const i = ((q >> 1) * 2 + (p >> 1)) * 4 + (q & 1) * 2 + (p & 1);
        if (r.mm[2 * i] > r.mm[2 * i + 1]) { holes[q] = 1; continue; } // (nothing there at all)
        low[q] = Math.min(low[q], r.mm[2 * i]);
        high[q] = Math.max(high[q], r.mm[2 * i + 1]);
        for (let k = 0; k < 4; k++) off[4 * q + k] = Math.max(off[4 * q + k], r.off[4 * i + k]);
        if (r.holes[i]) holes[q] |= 2;
      }
      if (holes[q] === 2) { // (reader.js counts the plain map's cells among them as well)
        const x0 = EDGE + (q & 1) * QUARTER, y0 = EDGE + (q >> 1) * QUARTER;
        holes[q] = 0;
        for (let y = y0; y <= y0 + QUARTER && !holes[q]; y++) {
          for (let i = y * S + x0, e = i + QUARTER; i <= e; i++) if (v[i] === NONE) { holes[q] = 1; break; }
        }
      } else if (holes[q]) holes[q] = 1;
      if (low[q] <= high[q]) {
        lo = Math.min(lo, low[q]);
        hi = Math.max(hi, high[q]);
      }
    }
    const base = lo <= hi ? Math.round((lo + hi) / 2 * step - zero) : 0, tall = new Float32Array(n);
    for (let i = 0; i < n; i++) tall[i] = v[i] === NONE ? HOLE : v[i] * step - zero - base;
    return { h: r.h, k: r.k, up: r.up || null, trees: r.trees || null, even: v, lean: r.lean, tall, base, mesh: meshes(v, low, level, step), low, high, off, holes };
  }

  // A grey PNG's rows as they are in its file, unpacked: each with the number of its filter before it (reader.js, bytes()). And, if it is wanted, those of what
  // stands on that ground, and of what that is, which the tablet has put into the same file as chunks of its own (ground.py): {raw, up, is}, null where there is none
  async function rows(buf, wanted) {
    const v = new DataView(buf), u = new Uint8Array(buf), parts = [], tops = [], what = [];
    const open = async (what, tall) => {
      const out = new Uint8Array(await new Response(new Blob(what).stream().pipeThrough(new DecompressionStream("deflate"))).arrayBuffer());
      if (out.length !== tall * S * (S + 1)) throw new Error("not all there");
      return out;
    };
    let right = false;
    for (let i = 8; i + 8 <= u.length; i += 12 + v.getUint32(i)) {
      const n = v.getUint32(i), t = v.getUint32(i + 4);
      if (t === 0x49484452) right = v.getUint32(i + 8) === S && v.getUint32(i + 12) === 3 * S && u[i + 16] === 8 && u[i + 17] === 0;
      if (t === 0x49444154) parts.push(u.subarray(i + 8, i + 8 + n));
      if (t === 0x61625665 && wanted) tops.push(u.subarray(i + 8, i + 8 + n)); // abVe
      if (t === 0x77684174 && wanted) what.push(u.subarray(i + 8, i + 8 + n)); // whAt
    }
    if (!right) throw new Error("not the kind of picture expected");
    const [raw, up, is] = await Promise.all([open(parts, 3), tops.length ? open(tops, 1) : null, tops.length && what.length ? open(what, 1) : null]);
    return { raw, up, is };
  }
  // Those rows as the bytes they stand for (reader.js, bytes(), does it for a picture of its own)
  function plain(raw, tall) {
    const out = new Uint8Array(tall * S);
    for (let y = 0; y < tall; y++) {
      const f = raw[y * (S + 1)], a = y * (S + 1) + 1, o = y * S, up = o - S;
      for (let x = 0; x < S; x++) {
        const l = x ? out[o + x - 1] : 0, t = y ? out[up + x] : 0, c = x && y ? out[up + x - 1] : 0, q = l + t - c;
        const d = Math.abs(q - l), e = Math.abs(q - t), g = Math.abs(q - c);
        out[o + x] = raw[a + x] + [0, l, t, (l + t) >> 1, d <= e && d <= g ? l : e <= g ? t : c][f];
      }
    }
    return out;
  }

  // The C, from its bytes in base64: {read, again}, or null in a browser that can't run it
  async function quick(code) {
    if (typeof WebAssembly === "undefined") return null;
    const bytes = Uint8Array.from(atob(code), c => c.charCodeAt(0)), n = S * S;
    if (!WebAssembly.validate(bytes)) return null;
    const c = (await WebAssembly.instantiate(bytes)).instance.exports, of = c.memory.buffer;
    const at = (name, T, n) => new T(of, c[name](), n), take = (name, T, n) => at(name, T, n).slice();
    return {
      read({ raw, up, is }, level, step, zero, times, show = 3, plain = null) {
        at("raw", Uint8Array, raw.length).set(raw);
        if (up) at("rawup", Uint8Array, up.length).set(up);
        if (is) at("rawis", Uint8Array, is.length).set(is);
        c.open(up ? 1 : 0, is ? 1 : 0, show);
        if (plain) at("h", Uint16Array, n).set(rough(take("h", Uint16Array, n), plain, step, zero));
        c.work(level, step, zero, up ? times : 0);
        return { h: take("h", Uint16Array, n), k: take("k", Uint8Array, n), up: up ? take("up", Uint8Array, n) : null, trees: up ? take("trees", Uint8Array, (n + 7) >> 3) : null,
          even: take("even", Uint16Array, n), lean: take("lean", Uint8Array, 4 * n),
          tall: take("tall", Uint16Array, n), base: c.base(), mesh: take("mesh", Uint16Array, 2 * 4 * PER), low: take("low", Uint16Array, 4),
          high: take("high", Uint16Array, 4), off: take("off", Float32Array, 16), holes: take("holes", Uint8Array, 4) };
      },
      again(h, k, up, trees, level, step, zero, times) {
        at("h", Uint16Array, n).set(h);
        at("k", Uint8Array, n).set(k);
        if (up) at("up", Uint8Array, n).set(up);
        if (up) at("trees", Uint8Array, trees.length).set(trees);
        c.again(level, step, zero, up ? times : 0);
        return { even: take("even", Uint16Array, n), lean: take("lean", Uint8Array, 4 * n) };
      },
    };
  }
  // The same without the C: a square read, and once more what it is painted from
  function slow({ raw, up, is }, level, step, zero, times, show = 3, as = null) {
    const r = SquareReader.heights(plain(raw, 3 * S), pis(level), step, zero);
    if (as) r.h = rough(r.h, as, step, zero);
    if (as || level < 0) {
      const even = as ? SquareReader.even(r.h, r.k, pis(level), step, zero) : r.even;
      Object.assign(r, { even, lean: leaning(r.h, r.k, level, step) }, as ? SquareReader.parts(r.h, even, r.k) : {});
    }
    if (!up) return light(r, level, step, zero);
    const q = shown(plain(up, S), is && plain(is, S), show);
    return light(raised(r, q.up, q.trees, level, step, zero, times), level, step, zero);
  }
  function slowAgain(h, k, up, trees, level, step, zero, times) {
    const v = up ? standing(h, up, step, times) : h;
    return { even: SquareReader.even(v, k, pis(level), step, zero), lean: up ? leansOf(v, k, up, trees, level, step, times) : leaning(v, k, level, step) };
  }
  return { light, rows, quick, slow, slowAgain, stands, STEPS, OFF, PER, HOLE };
})();

if (typeof document === "undefined" && typeof postMessage === "function") {
  const quick = SquareLight.quick(SEA3D_WASM).catch(x => { console.warn(x); return null; });
  onmessage = async e => {
    // (times: how high the buildings and trees are to be, 0: none; show: which of them; plain: the ground is to be as if no laser had been there, rough())
    const { id, buf, again, h, k, up, trees, level, step, zero, times, show, plain } = e.data;
    try {
      const c = await quick, t0 = performance.now();
      let r;
      if (again) { // (the colours it is painted in have changed: what the painting needs, from what the page has kept)
        r = (c ? c.again : SquareLight.slowAgain)(h, k, up, trees, level, step, zero, times);
      } else r = (c ? c.read : SquareLight.slow)(await SquareLight.rows(buf, times > 0), level, step, zero, times, show, plain);
      const files = Object.values(r).filter(a => a && a.buffer).map(a => a.buffer);
      r.took = performance.now() - t0;
      r.quick = !!c;
      postMessage({ id, r }, files);
    } catch (x) {
      postMessage({ id, bad: String(x) });
    }
  };
}
if (typeof module !== "undefined") module.exports = SquareLight; // the tests
