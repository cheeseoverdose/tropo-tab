// sea3d-light.js - the 3D map as this tablet draws it. The Pi's own page (view.js, shaders.js) works out the light,
// the colours and the depth lines of every dot afresh for every picture: a phone's or a computer's graphics chip does that
// without effort, and the small one of this tablet made a few pictures a second of it. So here it goes as on the
// T-Display P4:
//   - each square of the map is painted once, by the Pi's own program, a strip at a time; from then on it is only shown;
//   - the depth lines are found from the heights, as thin and as sharp from near as from far, a few sums to a dot;
//   - the ground's shape is worked out beforehand (sea3d-reader.js), and drawn in quarters of a square: some fifty pieces to
//     a picture instead of two hundred;
//   - while it moves there are names on it and no depth numbers, and what of them shows is looked at three times a second.
//   - what the laser measured on land, every metre or half metre, is painted with the aerial photos over it (sea3d-ground.js), and the
//     buildings and trees that stand there are put on that ground as a square is read: as high as they are, however much the
//     ground's own ups and downs are stretched. Each of those four can be left out: the laser's own ground too, and then it is as
//     smooth there as the map is round it.
// Everything else is the Pi's page: the same map, names, places, tracks and fingers. (Its classes are taken over here,
// before app.js makes any of them.)
"use strict";
window.SEA3D_READER = "/sea3d-reader.js";
{
  const { STEPS, OFF, PER } = SquareLight, QUARTER = CELLS / 2, SIZES = STEPS.map(s => QUARTER / s);
  // A square is painted a step at a time: so many to bring what it is painted from, then strips of so many rows, then two more
  const LAID = 3, BAND = 66;
  const again = () => { if (window.sea3d) window.sea3d.dirty(); };
  if (window.TropoTab && typeof window.TropoTab.keepOn === "function") window.TropoTab.keepOn(true);        // the screen stays on for the map (web/tab.js)

  // What was kept from before this way of drawing: how coarse a picture the tablet had to do with
  try {
    if (!localStorage.getItem("sea3d-light")) {
      const v = JSON.parse(localStorage.getItem("sea3d") || "{}") || {};
      delete v.pace;
      if (v.at === "Mayor Island") delete v.at; // (where it opened until then, and nobody had picked)
      localStorage.setItem("sea3d", JSON.stringify(v));
      localStorage.setItem("sea3d-light", "1");
    }
  } catch (e) { /* nothing is kept here, then */ }

  // --- How it is drawn on the graphics chip ----------------------------------------------------------------------
  // A square's picture is painted by the Pi's own program for the ground (shaders.js), without what depends on where it is
  // seen from. A dot of it for each cell; and how strongly depth lines go on it: none on land, fainter ones on an estimate
  const PAINT_V = `#version 300 es
precision highp float;
uniform vec4 uAt; uniform vec3 uFrom; out vec2 vT; out vec3 vP; out float vS;
void main() {
  vec2 q = vec2(gl_VertexID & 1, gl_VertexID >> 1);
  // in the middle of a dot: its cell (and a trifle over, not to fall short of it). uFrom: the first cell, and how many to a dot
  vT = uFrom.xy + (q * ${SIDE}.0 - 0.484) * uFrom.z;
  vP = vec3(uAt.x + (vT.x - ${EDGE}.0) * uAt.z, uAt.y - (vT.y - ${EDGE}.0) * uAt.z, 0.0);
  vS = 0.0;
  gl_Position = vec4(q * 2.0 - 1.0, 0.0, 1.0);
}`;
  const paint = () => {
    const was = "  o = vec4(mix(c * rim, uSky, fog), 1.0);\n", red = "  if (uShow.y > 0.5 && sea && kind != 8u) {\n    vec2 q = closed(clean);\n    c = ";
    const text = ground(true), main = "void main() {\n  vec2 b = floor(vT)", rough = "  } else if (uReal > 0.5 && kind == 9u) {\n";
    if (![was, red, main, rough].every(q => text.includes(q))) throw new Error("the ground's program has changed");
    const deep = "  uint kind = KIND(0,0);\n";
    if (!text.includes(deep)) throw new Error("the ground's program has changed");
    // (a quarry that goes down past the sea's level isn't sea)
    return text.replace(deep, deep + `  if (kind == ${LASER}u || kind == ${WATERS}u) sea = false;\n`).replace(main, Air.WORDS + main).replace(rough, Air.BRANCH + rough).replace(was, `  o = vec4(c, sea && !blank && kind != 8u ? guess > 0.5 ? 0.6 : coarse > 0.75 ? 0.58 : coarse > 0.0 ? 0.7 : 1.0 : 0.0);
`).replace(red, "  if (uBare > 0.5 && sea && kind != 8u) c = uSky;\n" + red).replace("uniform vec3 uBlank;", "uniform float uBare; uniform vec3 uBlank;");
  };
  // A piece of the ground: its corners as they were worked out, faded by how far off each is. For its depth lines, how
  // strongly each of four sorts shows there: by how far off it is, how deep, and whether there is room between them
  // (shaders.js, lines(): the same figures, by the corner and not by the dot)
  const PIECE_V = lines => `#version 300 es
precision highp float;
layout(location=0) in vec4 a;           // column, row, 1 for the skirt round its edge
layout(location=1) in float g;          // its height, as the square counts them
layout(location=2) in vec2 e;           // how it rises to the east and to the north there
uniform mat4 uM; uniform vec3 uEye; uniform vec2 uFog; uniform vec4 uRim;
uniform vec4 uP[3];                     // west, north, metres from one corner to the next, the skirt's depth; the piece's place
                                        // on the square's picture, and a step there; a height's step, its nought, the stretch
out vec2 vT; out float vF;
${lines ? "uniform vec4 uL[7]; uniform vec2 uDot; out vec4 vA;" : ""}
void main() {
  float h = g * uP[2].x - uP[2].y;
  vec3 p = vec3(uP[0].x + a.x * uP[0].z, uP[0].y - a.y * uP[0].z, h * uP[2].z), d = uEye - p;
  float far = length(d), fog = far / uFog.x, dim = far / uFog.y;
  fog = max(1.0 - exp(-fog * fog), min(0.35, 1.0 - exp(-dim * dim)));
  float rim = 1.0 - smoothstep(uRim.z, uRim.w, max(abs(p.x - uRim.x), abs(p.y - uRim.y)));
  vF = 1.0 - (1.0 - fog) * rim;
  vT = uP[1].xy + a.xy * uP[1].z;
${lines ? `  vec2 s = e * abs(e) * ${(4 / 127 / 127).toExponential(8)};
  float off = far * uDot.y, facing = dot(d / far, vec3(-s * uP[2].z, 1.0));
  float to = length(s) * far * uDot.x / max(facing, 0.06);      // metres of height to a point of the screen
  float deep = smoothstep(60.0, 120.0, -h), deeper = smoothstep(220.0, 420.0, -h);
  vec4 q = mix(vec4(deep), vec4(deeper), uL[6]);
  vec4 there = 1.0 - smoothstep(mix(uL[2], uL[3], q), mix(uL[4], uL[5], q), vec4(off));
  vec4 room = 1.0 - smoothstep(uL[0] / mix(13.0, 18.0, deep), uL[0] / mix(7.0, 10.0, deep), vec4(to));
  vA = uL[1] * there * room * smoothstep(0.0625, 0.125, facing);` : ""}
  gl_Position = uM * vec4(p.xy, p.z - a.z * uP[0].w, 1.0);
}`;
  const PIECE_F = (lines, holes, fine) => `#version 300 es
precision mediump float;
in highp vec2 vT; in float vF; uniform sampler2D uC; uniform vec3 uSky; out vec4 o;
${lines || holes ? "uniform highp sampler2D uH;" : ""}
${lines ? `in vec4 vA; uniform highp vec4 uEvery; uniform highp float uBase; uniform vec4 uHalf; uniform vec3 uInk;
highp float tall() {
${fine ? `  // where a cell is several dots wide: along a smooth curve through the sixteen round it, in four looks
  highp vec2 p = vT * ${SIDE}.0 - 0.5, i = floor(p), f = p - i, q = 1.0 - f;
  highp vec2 w0 = q * q * q / 6.0, w3 = f * f * f / 6.0, w1 = (4.0 - 6.0 * f * f + 3.0 * f * f * f) / 6.0, w2 = 1.0 - w0 - w1 - w3;
  highp vec2 g0 = w0 + w1, g1 = w2 + w3, a = (i - 0.5 + w1 / g0) / ${SIDE}.0, b = (i + 1.5 + w3 / g1) / ${SIDE}.0;
  return g0.y * (g0.x * texture(uH, a).r + g1.x * texture(uH, vec2(b.x, a.y)).r) +
    g1.y * (g0.x * texture(uH, vec2(a.x, b.y)).r + g1.x * texture(uH, b).r);` : "  return texture(uH, vT).r;"}
}` : ""}
void main() {
${lines ? "  highp float h = tall();" : holes ? "  highp float h = texture(uH, vT).r;" : ""}
${holes ? "  if (h < -6000.0) discard;" : ""}
  vec4 c = texture(uC, vT);
${lines ? `  h += uBase;
  highp float w = max(fwidth(h), 1e-4);
  highp vec4 e = abs(fract(h / uEvery + 0.5) - 0.5) * uEvery / w;
  vec4 t = vA * (1.0 - smoothstep(uHalf - 0.55, uHalf + 0.55, e)) * (1.0 - smoothstep(0.15, 0.28, w / uEvery));
  if (uEvery.x < 2.0 && c.a < 0.9) t.x = 0.0;           // (an estimate has no lines every metre)
  c.rgb = mix(c.rgb, uInk, 0.96 * c.a * max(max(t.x, t.y), max(t.z, t.w)));` : ""}
  o = vec4(mix(c.rgb, uSky, vF), 1.0);
}`;

  // The shore, the tracks and the rest that lies on the ground as a line (shaders.js: LINE_V), with soft edges of their own
  const soft = (text, ...pairs) => pairs.reduce((s, [was, now]) => {
    if (!s.includes(was)) throw new Error("the lines' program has changed");
    return s.replace(was, now);
  }, text);
  const SOFT_V = soft(LINE_V, ["out float vA;", "out float vA; out vec2 vW;"],
    ["* uHow.x / uScreen * o.w;", "* (uHow.x + 0.6) / uScreen * o.w;\n  vW = vec2(k.y * (uHow.x + 0.6), uHow.x) * o.w;"]);
  const SOFT_F = soft(LINE_F, ["in float vA;", "in float vA; in vec2 vW;"],
    ["uC.a * vA", "uC.a * vA * clamp(vW.y * gl_FragCoord.w + 0.5 - abs(vW.x * gl_FragCoord.w), 0.0, 1.0)"]);

  // The sorts of depth lines (shaders.js, lines()): every so many metres; half their width, in points; how strong; up to
  // how far off they are all there, and from where on they aren't; the same for deep water; and what counts for deep there,
  // past 60 m or past 220. A piece has four of them, by how far off it begins
  const LINES = [[1, 0.45, 0.50, 2400, 4600, 1200, 2400, 0], [5, 0.52, 0.78, 3600, 7000, 2400, 4600, 0],
    [10, 0.62, 1, 15000, 30000, 6500, 13000, 0], [50, 0.95, 1, 26000, 46000, 14000, 28000, 1],
    [250, 1, 1, 34000, 64000, 34000, 64000, 0], [1000, 0.9, 0.9, 38000, 68000, 38000, 68000, 0]];
  const FROM = [0, 4600, 7000], LAST = 68000;

  // What it manages here, told at the foot of Layers: milliseconds to a picture, and of the page's own to it; how many
  // pieces it had and how fine it was; and to read a square
  const speed = { of: 0, own: 0, pieces: 0, fine: 1, read: 0 };

  // --- The squares --------------------------------------------------------------------------------------------------
  // The level whose squares stand in for the ground where the laser's isn't to show: 32 m to a cell, as coarse as the map's rough land is
  const WIDE = () => Math.min(5, LEVELS - 1);
  Reader = class extends Reader {
    // How a square is to be read just now: times: how many times as high as they are its buildings and trees are put on it, 0 for none (the picture is stretched
    // after); show: which of them, 1 the trees, 2 the buildings, 3 both; plain: without what the laser measured
    how(t) {
      const show = this.old || !t.tops ? 0 : this.show || 0;
      return { times: show ? this.times || 0 : 0, show, plain: !this.old && !!this.plain && !!t.laser && t.l < WIDE() };
    }
    static same(a, b) { return !!a && a.times === b.times && a.show === b.show && a.plain === b.plain; }
    async read(buf, t) {
      const how = this.how(t), plain = how.plain && this.round ? this.round(t) : null;
      const r = this.old ? await super.read(buf, t) : await this.ask({ buf, level: t.l, step: t.step, zero: t.zero, times: how.times, show: how.show, plain }, [buf]);
      if (r.took) speed.read = speed.read ? speed.read * 0.9 + r.took * 0.1 : r.took;
      return Object.assign(r.mesh ? r : SquareLight.light(r, t.l, t.step, t.zero), { how, times: how.times }); // (a browser too old for the workers)
    }
    ask(m, files = []) {
      return new Promise((ok, no) => {
        const id = m.id = ++this.n;
        this.jobs.set(id, [ok, no]);
        this.workers[id % this.workers.length].postMessage(m, files);
      });
    }
    // What a square is painted from, once more: it was let go when it had been
    again(t) {
      if (this.old) {
        const even = SquareReader.even(t.h, t.k, t.l, t.step, t.zero);
        return Promise.resolve({ even, lean: SquareReader.leans(t.h, t.k, t.l, t.step) });
      }
      return this.ask({ again: true, h: t.h, k: t.k, up: t.up, trees: t.trees, level: t.l, step: t.step, zero: t.zero, times: t.times });
    }
  };

  // A square on the graphics chip (t.on): {picture, tall: its heights, corners: of its meshes, ways: how each is read, as:
  // what it is painted as}. And close up, where there are closer photos than its own picture can show, parts of it have a picture of their own, as large as the whole
  // square's: a quarter of it, a quarter of that, and once more, which is a 64th (t.near: what closer() says of each)
  const NEAR = 34, CLOSE = 1.5; // so many of those pictures at once; and each where a dot of the one before it would be as many of the screen's
  const DEEPEST = 3, PARTS = 1 << (DEEPEST - 1); // how many times a square is halved for them; and so how many such parts to a side of a quarter
  // A quarter's 16 parts in the order that its meshes have them in, each four of them together (Morton's): which column and row each is
  const ORDER = Array.from({ length: PARTS * PARTS }, (_, i) => [i & 1 | i >> 1 & 2, i >> 1 & 1 | i >> 2 & 2]);
  Terrain = class extends Terrain {
    constructor(gl, url, onChange) {
      super(gl, url, onChange);
      this.keep = 60;
      this.finest = 1;
      this.todo = []; // the squares this picture would show if they were painted, or painted afresh
      this.job = null; // the one that is being painted: {t, at: how far it has got}
      this.asking = 0;
      this.room = 0; // how many more squares it could have here before it lets the oldest go (tidy())
      this.close = []; // the parts of squares that this picture would show finer if they were painted
      this.nears = []; // ... and those that are
      this.asks = 0; // how many of them this picture has use for
      this.held = new Set(); // squares whose heights are here once more, for parts of them to be painted from
      this.as = "";
      this.air = new Air();
      this.areas = []; // where the laser's ground is (about.json: ground)
      this.over = ""; // which photos lie on it: "" for none
      this.mine = ""; // ... and what else its colours go by
      this.apart = false; // whether its trees are told from its buildings
      this.asked = 0;
      this.renew = 0; // squares that are being read once more
      this.first = 0; // the finest level there is: -1 where some of it is every half metre
      this.grid[-1] = { i: 0, j: 0, w: 0, h: 0, t: [] };
      this.reader.round = t => this.round(t);
    }
    // (a row with a 1 at its end is a square of the laser's ground. Where that has squares of 1 m they are drawn as well, and those of half a metre, which are level -1)
    index(rows) {
      const fine = rows.filter(r => r[0] < 0);
      super.index(fine.length ? rows.filter(r => r[0] >= 0) : rows);
      if (fine.length) {
        const g = this.grid[-1], cell = 0.5, side = CELLS * cell, from = Math.floor(FROM_ / side), most = k => fine.reduce((a, r) => Math.max(a, r[k]), -Infinity), least = k => fine.reduce((a, r) => Math.min(a, r[k]), Infinity);
        Object.assign(g, { i: least(1) + from, j: least(2) + from, w: most(1) - least(1) + 1, h: most(2) - least(2) + 1 });
        g.t = new Array(g.w * g.h).fill(null);
        for (const [l, ni, nj, lo, hi] of fine) {
          const i = ni + from, j = nj + from;
          const t = { key: l + "_" + ni + "_" + nj, l, i, j, cell, side, x: SCENE.x + i * side, y: SCENE.y + j * side, lo, hi, step: STEP[0], zero: OFFSET[0], h: null, k: null, used: 0 };
          this.tiles.push(t);
          g.t[(j - g.j) * g.w + i - g.i] = t;
        }
        this.first = -1;
        this.size = this.tiles.length;
      }
      this.laser = 0;
      for (const [l, i, j, , , , laser] of rows) {
        if (!laser) continue;
        const from = l < 0 ? Math.floor(FROM_ / (CELLS / 2)) : nameShift(l), t = this.tile(l, i + from, j + from), over = l > 0 ? null : this.tile(l + 1, t.i >> 1, t.j >> 1);
        t.laser = true;
        t.tops = laser > 1; // (something stands on it)
        this.laser++;
        if (over) over.deep = true;
      }
    }
    under(l, x, y) { return l < 0 ? this.tile(l, Math.floor((x - SCENE.x) / (CELLS / 2)), Math.floor((y - SCENE.y) / (CELLS / 2))) : super.under(l, x, y); }
    at(x, y, finest = 0) { return super.at(x, y, finest || this.first); }
    // What stands at a place: {m: how tall it is, tree: whether that is a tree, or null where nobody knows}; null where nothing does, or nobody has measured it, or it
    // isn't shown
    stands(x, y) {
      for (let l = this.first; l < LEVELS; l++) {
        const t = this.under(l, x, y);
        if (!t || !t.h) continue;
        if (!t.up) return null;
        const i = (Math.round((t.y + t.side - y) / t.cell) + EDGE) * SIDE + Math.round((x - t.x) / t.cell) + EDGE, m = SquareLight.stands(t.up[i]);
        return m ? { m, tree: this.apart ? (t.trees[i >> 3] >> (i & 7) & 1) === 1 : null } : null;
      }
      return null;
    }
    // What the map has of the ground round a square without the laser, for the reader (sea3d-reader.js, rough()): its heights every 32 m
    round(t) {
      const big = this.under(WIDE(), t.x + t.side / 2, t.y + t.side / 2);
      if (!big || !big.h) return null;
      const s = t.cell / big.cell, x = (t.x - big.x) / big.cell + EDGE - EDGE * s, y = (big.y + big.side - t.y - t.side) / big.cell + EDGE - EDGE * s;
      const i = Math.floor(x) - 1, j = Math.floor(y) - 1, w = Math.floor(x + (SIDE - 1) * s) + 3 - i, n = Math.floor(y + (SIDE - 1) * s) + 3 - j;
      if (i < 0 || j < 0 || i + w > SIDE || j + n > SIDE) return null;
      const h = new Float32Array(w * n);
      for (let b = 0; b < n; b++) {
        for (let a = 0; a < w; a++) {
          const v = big.h[(j + b) * SIDE + i + a];
          if (v === NONE) return null;
          h[b * w + a] = v * big.step - big.zero;
        }
      }
      return { h, w, x: x - i, y: y - j, s };
    }
    kindOf(k) { return k === LASER || k === WATERS ? { kind: KIND.LAND, bush: 0, ground: this.reader.plain ? "rough" : k === LASER ? "laser" : "water" } : super.kindOf(k); }
    // What a square is painted as, just now
    wants(t) { return t.laser ? this.as + this.mine + this.over : this.as; }
    // A part of a square close up: its column and row of 2^n: {t, n, a, b, f: the part as a square of its own, is: whether there are closer photos for it, picture: once that
    // is painted, as: what as, air, asking: its photos, as a square's}; null while there is nothing closer to show. No more are asked for than there is room for
    closer(t, n, a, b, off) {
      if (!this.over || !t.laser || t.cell > 1 || this.asks >= NEAR) return null;
      const all = t.near || (t.near = new Map()), key = n << 6 | a << 3 | b;
      let q = all.get(key);
      if (!q) all.set(key, q = { t, n, a, b, f: Air.part(t, n, a, b), is: false, of: null, picture: null, as: "", used: 0, off: 0, air: undefined, asking: false });
      if (q.of !== this.over) {
        q.of = this.over;
        q.is = this.air.closer(q.f, this.areas);
        if (!(this.job && this.job.near === q)) Air.done(q.air);
        q.air = undefined;
      }
      if (!q.is) return null;
      this.asks++;
      q.used = this.frame;
      q.off = off;
      if (q.as !== this.wants(t)) this.close.push(q);
      return q.picture ? q : null;
    }
    ready(t) {
      if (!t || !t.h) return false;
      t.used = this.frame;
      if (t.laser && !Reader.same(t.how, this.reader.how(t)) && !this.reader.old) this.anew(t);
      if (!t.on || t.on.as !== this.wants(t)) this.todo.push(t);
      return !!t.on;
    }
    // A square read once more, with its buildings, its trees, its laser's ground or without: as it was it goes on being shown until that is painted
    async anew(t) {
      if (t.anew || this.renew >= 3) return;
      t.anew = true;
      this.renew++;
      try {
        const r = await fetch(this.url + t.key + ".png");
        if (!r.ok) throw new Error(t.key + ": " + r.status);
        const v = await this.reader.read(await r.arrayBuffer(), t);
        if (t.h && !(this.job && this.job.t === t)) {
          Object.assign(t, v);
          if (t.on) t.on.as = "";
          if (t.near) for (const n of t.near.values()) n.as = "";
        }
      } catch (e) { console.warn(e); }
      this.renew--;
      t.anew = false;
      again();
    }
    // The photos under a square, before it is painted: t.air, null where the tablet has none. Or under a part of one
    photos(t, n = null) {
      if (this.asked >= 3) return;
      const it = n || t, of = this.over;
      this.asked++;
      it.asking = true;
      this.air.get(n ? n.f : t, this.areas).catch(e => { console.warn(e); return null; }).then(p => {
        this.asked--;
        it.asking = false;
        if (t.h && (!n || t.near && t.near.get(n.n << 6 | n.a << 3 | n.b) === n && n.of === of)) it.air = p;
        else Air.done(p);
        again();
      });
    }
    upload() { /* (View.paint) */ }
    tidy() {
      super.tidy();
      this.room = this.keep - this.tiles.reduce((n, t) => n + (t.h && t.l < LEVELS - 2 ? 1 : 0), 0);
      for (const t of this.held) { // (no part of it waits any more)
        if (this.close.some(n => n.t === t) || this.job && this.job.t === t) continue;
        this.held.delete(t);
        if (t.on && t.on.as === this.wants(t)) t.even = t.lean = null;
      }
      if (this.nears.length <= NEAR) return;
      this.nears.sort((a, b) => b.used - a.used);
      while (this.nears.length > NEAR && this.nears[this.nears.length - 1].used < this.frame - 2) {
        const n = this.nears.pop();
        this.gl.deleteTexture(n.picture);
        n.picture = null;
        n.as = "";
      }
    }
    forget(on) {
      const gl = this.gl;
      for (const x of [on.picture, on.tall]) if (x) gl.deleteTexture(x);
      if (on.corners) gl.deleteBuffer(on.corners);
      for (const v of on.ways) if (v) gl.deleteVertexArray(v);
    }
    drop(t, gone) {
      const j = this.job;
      if (j && j.t === t) {
        this.job = null;
        if (!gone && j.picture) this.gl.deleteTexture(j.picture);
      }
      if (t.on && !gone) this.forget(t.on);
      Air.done(t.air);
      t.air = undefined;
      for (const n of t.near ? t.near.values() : []) {
        if (n.picture && !gone) this.gl.deleteTexture(n.picture);
        Air.done(n.air);
      }
      if (t.near) this.nears = this.nears.filter(n => n.t !== t);
      this.held.delete(t);
      t.on = t.h = t.k = t.up = t.trees = t.even = t.lean = t.tall = t.mesh = t.near = t.how = null;
    }
  };

  // --- The picture ----------------------------------------------------------------------------------------------------
  View = class extends View {
    constructor(canvas, url, onChange) {
      const get = canvas.getContext;
      // (no smoothing of edges by the chip: with it every picture is four times as much to carry to and fro)
      canvas.getContext = (what, how) => get.call(canvas, what, { ...how, antialias: false });
      super(canvas, url, onChange);
      this.count = 0;
      this.took = 0;
    }
    // Whether a place is in sight, or behind a hill. On the move it is looked at again only now and then: it is two dozen
    // heights to look up, for every name
    seen(x, y, z, ease) {
      const key = x * 4194304 + y, now = performance.now(), had = this.sight.get(key);
      if (this.moving && had && now - had.when < 900) return had.yes;
      if (this.sight.size > 3000) this.sight.clear();
      const yes = super.seen(x, y, z, ease);
      this.sight.set(key, { when: now, yes });
      return yes;
    }
    setup() {
      const gl = this.gl;
      this.sight = new Map();
      this.plain = this.program(PLAIN_V, PLAIN_F);
      this.thin = this.program(SOFT_V, SOFT_F);
      for (const l of this.lines) l.vao = null;
      this.rings = [1, 2].map(() => ({ data: null, colour: [1, 1, 1, 1], width: 1.8, near: 0.0006, upto: Infinity, shown: () => true }));
      this.corner = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, this.corner);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0, -1, 1, -1, 0, 1, 1, 1]), gl.STATIC_DRAW);
      this.free = gl.createVertexArray();
      this.freeBuf = gl.createBuffer();
      gl.bindVertexArray(this.free);
      gl.bindBuffer(gl.ARRAY_BUFFER, this.freeBuf);
      gl.enableVertexAttribArray(0);
      gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 28, 0);
      gl.enableVertexAttribArray(1);
      gl.vertexAttribPointer(1, 4, gl.FLOAT, false, 28, 12);
      gl.bindVertexArray(null);
      this.grids = SIZES.map(n => this.grid(n));
      this.ways = []; // the programs for a piece, made when they are first needed: 1 with lines, 2 with holes, 4 close up
      this.easel = null;
      this.list = [];
    }
    // A mesh n pieces to a side, and its skirt: which corner is where, and the triangles between them (view.js, mesh()). Those come part after part, as ORDER has them, and
    // the skirt's last, so that a part can be drawn by itself: each of as many corners as part says
    grid(n) {
      const gl = this.gl, m = this.mesh(n), get = (what, which) => gl.getVertexAttrib(what, which), q = [], s = n / PARTS;
      gl.bindVertexArray(m.vao);
      const at = get(0, gl.VERTEX_ATTRIB_ARRAY_BUFFER_BINDING), order = gl.getParameter(gl.ELEMENT_ARRAY_BUFFER_BINDING);
      for (const [c, r] of ORDER) {
        for (let y = r * s; y < (r + 1) * s; y++) for (let x = c * s, a = y * (n + 1) + x; x < (c + 1) * s; x++, a++) q.push(a, a + n + 1, a + 1, a + 1, a + n + 1, a + n + 2);
      }
      gl.bufferSubData(gl.ELEMENT_ARRAY_BUFFER, 0, new Uint16Array(q));
      gl.bindVertexArray(null);
      return { at, order, count: m.count, part: 6 * s * s };
    }
    // How a mesh of a quarter is read off a square's corners: kept with the square, made when it is first drawn
    way(on, q, k) {
      const gl = this.gl, i = 4 * q + k, m = this.grids[k];
      if (on.ways[i]) { gl.bindVertexArray(on.ways[i]); return m; }
      gl.bindVertexArray(on.ways[i] = gl.createVertexArray());
      gl.bindBuffer(gl.ARRAY_BUFFER, m.at);
      gl.enableVertexAttribArray(0);
      gl.vertexAttribPointer(0, 4, gl.UNSIGNED_BYTE, false, 0, 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, on.corners);
      const from = 4 * (q * PER + OFF[k]);
      gl.enableVertexAttribArray(1);
      gl.vertexAttribPointer(1, 1, gl.UNSIGNED_SHORT, false, 4, from);
      gl.enableVertexAttribArray(2);
      gl.vertexAttribPointer(2, 2, gl.BYTE, false, 4, from + 2);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, m.order);
      return m;
    }

    // Which pieces to draw, nearest first: quarters of the squares whose cells come to about a dot, each with the coarsest
    // mesh that strays from the ground by no more than shows (view.js, choose()). They are left in this.list, this.count of
    // them: {t: the square, q: which quarter, k: which mesh, skirt, holes, off: how far off it begins, line: it has sea with
    // lines, fine: its cells are several dots wide}
    choose() {
      const T = this.land, e = this.eye, m = this.m, Z = this.stretch, list = this.list, stray = this.stray;
      const whole = this.h * this.full / 2 / this.ty, focal = this.h * this.dpr / 2 / this.ty;
      T.frame++;
      T.todo.length = T.close.length = T.asks = 0;
      this.count = 0;
      const planes = [[0, 1], [0, -1], [1, 1], [1, -1], [2, 1]].map(([b, s]) =>
        [0, 1, 2, 3].map(i => m[i * 4 + 3] + s * m[i * 4 + b]));
      const out = this.outside = (x0, y0, z0, x1, y1, z1) => {
        for (let i = 0; i < 5; i++) {
          const p = planes[i], a = p[0], b = p[1], c = p[2];
          if (a * (a > 0 ? x1 : x0) + b * (b > 0 ? y1 : y0) + c * (c > 0 ? z1 : z0) + p[3] < 0) return true;
        }
        return false;
      };
      const off = (x0, y0, z0, x1, y1, z1) => {
        const x = Math.max(x0 - e[0], 0, e[0] - x1), y = Math.max(y0 - e[1], 0, e[1] - y1), z = Math.max(z0 - e[2], 0, e[2] - z1);
        return Math.max(1, Math.sqrt(x * x + y * y + z * z));
      };
      const piece = (t, q) => {
        const lo = t.low[q], hi = t.high[q];
        if (lo > hi) return;
        const s = t.side / 2, x = t.x - SCENE.cx + (q & 1) * s, y = t.y + t.side - SCENE.cy - ((q >> 1) + 1) * s;
        const low = lo * t.step - t.zero, high = hi * t.step - t.zero;
        if (out(x, y, low * Z, x + s, y + s, high * Z)) return;
        const d = off(x, y, low * Z, x + s, y + s, high * Z), dots = focal / d, sea = low < HIGH_WATER;
        // (houses and trees stray a long way from any mesh: with the finest wherever that shows, a town would be a million triangles)
        const most = (sea ? stray : t.up ? 5 * stray : 2 * stray) / (t.step * Z * dots);
        let k = 3;
        while (k > 0 && t.off[4 * q + k] > most) k--;
        const p = list[this.count] || (list[this.count] = {});
        this.count++;
        p.t = t;
        p.q = q;
        p.k = k;
        p.skirt = Math.max(3 * t.cell, (high - low) * Z * 0.12);
        p.holes = !!t.holes[q];
        p.off = d;
        p.line = sea;
        p.fine = t.cell * dots > 2.2;
        // Close up, which of its parts have a picture of their own: p.near, for each of the 16 (ORDER) the finest there is, or null. Each part is looked at from as near as
        // it comes itself: a quarter is a hundred metres and more across, and its far side may do with what it has
        p.near = null;
        if (t.cell > 1 || sea || p.holes || !T.over || dots * t.cell < CLOSE) return;
        const parts = p.parts || (p.parts = new Array(PARTS * PARTS)), zl = low * Z, zh = high * Z;
        parts.fill(null);
        const look = (n, a, b, from, many) => {
          const w = t.side / (1 << n), x0 = t.x - SCENE.cx + a * w, y0 = t.y + t.side - SCENE.cy - (b + 1) * w, far = n > 1 ? off(x0, y0, zl, x0 + w, y0 + w, zh) : d;
          if (focal / far * t.cell / (1 << (n - 1)) < CLOSE || n > 1 && out(x0, y0, zl, x0 + w, y0 + w, zh)) return;
          const g = T.closer(t, n, a, b, far);
          if (g) {
            parts.fill(g, from, from + many);
            p.near = parts;
          }
          if (n < DEEPEST) for (let i = 0; i < 4; i++) look(n + 1, 2 * a + (i & 1), 2 * b + (i >> 1), from + i * many / 4, many / 4);
        };
        look(1, q & 1, q >> 1, 0, PARTS * PARTS);
      };
      const visit = t => {
        t.used = T.frame;
        const x0 = t.x - SCENE.cx, y0 = t.y - SCENE.cy, zl = t.lo * Z, zh = t.hi * Z, half = t.side / 2;
        if (out(x0, y0, zl, x0 + t.side, y0 + t.side, zh)) return;
        const d = off(x0, y0, zl, x0 + t.side, y0 + t.side, zh), finer = t.l > T.finest ? t.cell * whole / d > 1.5 : !!t.deep && t.cell * whole / d > 2;
        const near = (e[0] > x0 + half ? 1 : 0) + (e[1] < y0 + half ? 2 : 0); // the quarter nearest the eye: 1 for its east, 2 for its south
        for (let i = 0; i < 4; i++) {
          const q = near ^ i, c = finer ? T.tile(t.l - 1, t.i * 2 + (q & 1), t.j * 2 + 1 - (q >> 1)) : null;
          if (c) {
            // (one that isn't in the picture isn't fetched, but for those just beside it while there is nothing else to do, and
            // room for them without letting others go)
            const x = c.x - SCENE.cx, y = c.y - SCENE.cy, s = c.side, more = s * 0.3;
            if (out(x, y, c.lo * Z, x + s, y + s, c.hi * Z)) {
              if (!this.moving && !c.h && T.room > T.going && !out(x - more, y - more, c.lo * Z, x + s + more, y + s + more, c.hi * Z)) T.want(c, 1e8 + d);
              continue;
            }
            if (T.ready(c)) { visit(c); continue; }
            T.want(c, d - s * 4);
          }
          piece(t, q);
        }
      };
      const root = T.tile(LEVELS - 1, 0, 0);
      if (!root) return list;
      // The squares over the middle of the view, of every size there: all asked for at once, so that a new place doesn't come
      // up one size after another
      const c = this.cam, least = Math.max(T.first, Math.floor(Math.log2(1.5 * c.dist / whole)));
      for (let l = LEVELS - 1; l >= least; l--) {
        const t = T.under(l, c.x + SCENE.cx, c.y + SCENE.cy);
        if (l < T.finest && !(t && t.laser)) break;
        if (t && t.h) t.used = T.frame;
        else if (t) T.want(t, -1e9 + (LEVELS - l) * 1e6);
      }
      if (T.ready(root)) visit(root);
      else T.want(root, -1e9);
      this.spare(list);
      T.pump();
      this.missing = T.going;
      return list;
    }

    // The middle of a town close up comes to a quarter of a million triangles. While the map moves it has to do with fewer: the pieces that are furthest
    // off, of those with houses or trees on them, each get the next coarser mesh until it does
    spare(list) {
      const of = k => 2 * (128 >> k) * (128 >> k) + 8 * (128 >> k), most = this.moving ? 90000 : 300000;
      let all = 0;
      for (let i = 0; i < this.count; i++) all += of(list[i].k);
      for (let turn = 0; turn < 3 && all > most; turn++) {
        for (let i = this.count - 1; i >= 0 && all > most; i--) {
          const p = list[i];
          if (!p.t.up || p.k > turn) continue;
          all += of(p.k + 1) - of(p.k);
          p.k++;
        }
      }
    }

    // A program for the pieces, with what all of them have in common
    use(kind) {
      const gl = this.gl;
      let g = this.ways[kind];
      if (!g) {
        g = this.ways[kind] = this.program(PIECE_V(kind & 1), PIECE_F(kind & 1, kind & 2, kind & 4));
        gl.useProgram(g.p);
        gl.uniform1i(g.u.uC, 0);
        if (g.u.uH) gl.uniform1i(g.u.uH, 1);
      } else gl.useProgram(g.p);
      if (g.of === this.land.frame) return g;
      g.of = this.land.frame;
      g.sort = -1;
      const u = g.u, c = v => v.map(x => x / 255), dist = this.cam.dist;
      gl.uniformMatrix4fv(u.uM, false, this.m);
      gl.uniform3fv(u.uEye, this.eye);
      gl.uniform2f(u.uFog, this.far, Math.max(dist * 2.6, Math.min(26000, dist * PAL.dim)));
      const mid = SCENE.side / 2, edge = this.edged ? SCENE.side : 1e9;
      gl.uniform4f(u.uRim, SCENE.x + mid - SCENE.cx, SCENE.y + mid - SCENE.cy, 0.4211 * edge, 0.4913 * edge);
      gl.uniform3fv(u.uSky, c(PAL.sky));
      if (kind & 1) {
        const px = this.ty * 2 / (this.h * this.dpr) * this.dpr; // metres to a point of the screen, a metre off
        gl.uniform2f(u.uDot, px, 1 / Math.max(0.9, Math.min(1.6, Math.sqrt(0.00175 / px))));
        gl.uniform3fv(u.uInk, c(PAL.ink));
      }
      return g;
    }
    // Which four sorts of lines a piece has
    sort(g, i) {
      if (g.sort === i) return;
      g.sort = i;
      const gl = this.gl, four = LINES.slice(i, i + 4), v = new Float32Array(28), bare = this.show.bed === false;
      four.forEach((q, k) => {
        // (without the seabed's surface the lines are all there is of it: those that show from far off stay for longer)
        const more = bare ? q[0] >= 250 ? 1 / 0.35 : q[0] === 50 ? 1 / 0.65 : 1 : 1;
        [q[0], q[2], q[3] * more, q[5] * more, q[4] * more, q[6] * more, q[7]].forEach((x, n) => { v[4 * n + k] = x; });
      });
      gl.uniform4fv(g.u.uL, v);
      gl.uniform4fv(g.u.uEvery, four.map(q => q[0]));
      gl.uniform4fv(g.u.uHalf, four.map(q => q[1] * this.dpr * PAL.bold));
    }
    pieces() {
      const gl = this.gl, Z = this.stretch, P = this.P || (this.P = new Float32Array(12)), lines = this.show.lines;
      const scale = 1 / Math.max(0.9, Math.min(1.6, Math.sqrt(0.00175 / (this.ty * 2 / this.h)))), last = this.show.bed === false ? LAST * 3 : LAST;
      let was = -1, g = null, on = null;
      for (let i = 0; i < this.count; i++) {
        const p = this.list[i], t = p.t, d = p.off * scale, line = lines && p.line && d < last;
        const kind = (line ? 1 : 0) | (p.holes ? 2 : 0) | (line && p.fine ? 4 : 0);
        if (kind !== was) {
          g = this.use(was = kind);
          on = null;
        }
        if (t !== on) {
          on = t;
          gl.activeTexture(gl.TEXTURE0);
          gl.bindTexture(gl.TEXTURE_2D, t.on.picture);
          if (kind & 3) {
            gl.activeTexture(gl.TEXTURE1);
            gl.bindTexture(gl.TEXTURE_2D, t.on.tall);
          }
          if (line) gl.uniform1f(g.u.uBase, t.base);
        }
        if (line) this.sort(g, d < FROM[1] ? 0 : d < FROM[2] ? 1 : 2);
        const m = this.way(t.on, p.q, p.k), s = STEPS[p.k];
        P[0] = t.x - SCENE.cx + (p.q & 1) * QUARTER * t.cell;
        P[1] = t.y + t.side - SCENE.cy - (p.q >> 1) * QUARTER * t.cell;
        P[2] = s * t.cell;
        P[3] = p.skirt;
        P[8] = t.step;
        P[9] = t.zero;
        P[10] = Z;
        // (its place on a picture of the square itself, or of a part of it, in which a cell is 2^n dots)
        const lay = (from, count, n) => {
          const k = n ? 1 << n.n : 1, x = (p.q & 1) * QUARTER - (n ? n.a * CELLS / k : 0), y = (p.q >> 1) * QUARTER - (n ? n.b * CELLS / k : 0);
          P[4] = (EDGE + x * k + 0.5) / SIDE;
          P[5] = (EDGE + y * k + 0.5) / SIDE;
          P[6] = k * s / SIDE;
          gl.uniform4fv(g.u.uP, P);
          gl.drawElements(gl.TRIANGLES, count, gl.UNSIGNED_SHORT, 2 * from);
        };
        if (!p.near) lay(0, m.count, null);
        else {
          gl.activeTexture(gl.TEXTURE0);
          for (let a = 0, b; a < p.near.length; a = b) {
            for (b = a + 1; b < p.near.length && p.near[b] === p.near[a]; b++);
            gl.bindTexture(gl.TEXTURE_2D, p.near[a] ? p.near[a].picture : t.on.picture);
            lay(a * m.part, (b - a) * m.part, p.near[a]);
          }
          gl.bindTexture(gl.TEXTURE_2D, t.on.picture);      // (the skirt, by the square's own)
          lay(p.near.length * m.part, m.count - p.near.length * m.part, null);
        }
        this.drawn += m.count / 3;
      }
    }

    // --- Painting: so many steps of it. -> true when there is more to do -----------------------------------------
    paint(steps) {
      const T = this.land, gl = this.gl;
      let done = false;
      while (steps-- > 0) {
        if (!T.job) {
          let next = null, near = null;
          const heights = (t, held) => {
            if (t.asked || T.asking >= 2 || held && T.held.size >= 3) return;
            t.asked = true;
            T.asking++;
            T.reader.again(t).then(r => {
              if (!t.h) return;
              Object.assign(t, r);
              if (held) T.held.add(t);
            }, e => console.warn(e)).then(() => {
              t.asked = false;
              T.asking--;
              again();
            });
          };
          for (const t of T.todo) {
            if (!t.h || t.on && t.on.as === T.wants(t)) continue;
            const waits = t.laser && (T.over === null || T.over !== "" && t.air === undefined); // (for its photo)
            if (waits && T.over && !t.asking) T.photos(t);
            if (t.even) {
              if (waits) continue;
              next = t;
              break;
            }
            heights(t);
          }
          // (when every square is there: the parts that could be finer, the larger ones first and the nearest of those, and those of one square together)
          if (!next && T.close.length) {
            const here = n => !!n.t.even && !!this.easel && n.t.even === this.easel.of;
            T.close.sort((a, b) => a.n - b.n || here(b) - here(a) || a.off - b.off);
            for (const n of T.close) {
              const t = n.t;
              if (!t.h || !t.on || t.on.as !== T.wants(t) || n.as === T.wants(t) || !t.near || t.near.get(n.n << 6 | n.a << 3 | n.b) !== n) continue;
              if (n.air === undefined) {
                if (!n.asking) T.photos(t, n);
                continue;
              }
              if (n.air && t.even) {
                next = t;
                near = n;
                break;
              }
              if (n.air) heights(t, true);
            }
          }
          if (!next) return done;
          const air = near ? near.air : next.laser && T.over ? next.air : null;
          T.job = { t: next, near, at: 0, as: T.wants(next), picture: null, air, more: air ? Math.ceil(air.pics.length / 4) + 1 : 0 };
        }
        const j = T.job;
        if (this.step(j)) {
          T.job = null;
          done = true;
        }
      }
      gl.bindVertexArray(null);
      return done || !!T.job;
    }
    // One step: about as much as fits between two pictures of a moving map
    step(j) {
      const gl = this.gl, T = this.land, t = j.t, E = this.easel || (this.easel = this.stand()), at = j.at++;
      const put = (x, f, type, data, from = 0, rows = SIDE) => {
        gl.activeTexture(gl.TEXTURE0);
        gl.bindTexture(gl.TEXTURE_2D, x);
        gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
        gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, from, SIDE, rows, f, type, data);
      };
      if (at === 0) {
        if (j.near && E.of === t.even) { // (its square's are there from the part before)
          j.at = LAID;
          j.picture = this.store(gl.RGBA8, 5, gl.LINEAR_MIPMAP_LINEAR);
          return false;
        }
        E.of = null;
        put(E.h, gl.RED_INTEGER, gl.UNSIGNED_SHORT, t.even);
        return false;
      }
      if (at < LAID) { // (the biggest of them in halves)
        const half = SIDE >> 1, from = at === 1 ? 0 : half, rows = at === 1 ? half : SIDE - half;
        put(E.l, gl.RGBA, gl.UNSIGNED_BYTE, t.lean.subarray(4 * SIDE * from, 4 * SIDE * (from + rows)), from, rows);
        if (at > 1) {
          E.of = t.even;
          return false;
        }
        put(E.k, gl.RED_INTEGER, gl.UNSIGNED_BYTE, t.k);
        j.picture = this.store(gl.RGBA8, 5, gl.LINEAR_MIPMAP_LINEAR);
        return false;
      }
      // The photo, a few of its tiles at a time, and then laid on the square
      if (at < LAID + j.more) {
        const A = E.air || (E.air = Air.stand(this)), i = at - LAID;
        if (i < j.more - 1) { Air.put(gl, A, j.air, 4 * i, 4); return false; }
        gl.bindFramebuffer(gl.FRAMEBUFFER, E.frame);
        gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, E.photo || (E.photo = this.store(gl.RGBA8, 1, gl.LINEAR)), 0);
        Air.lay(gl, A, j.near ? j.near.f : t, j.air);
        gl.bindFramebuffer(gl.FRAMEBUFFER, null);
        Air.done(j.air);
        if ((j.near || t).air === j.air) (j.near || t).air = undefined;
        return false;
      }
      const bands = Math.ceil(SIDE / BAND), first = LAID + j.more;
      if (at < first + bands) {
        const g = E.g, u = g.u;
        this.common(g);
        gl.uniform1i(u.uPart, 0);
        gl.uniform1f(u.uFaint, 1);
        gl.uniform1f(u.uFine, 0);
        gl.uniform1f(u.uDpr, 1.7); // (how wide the reserve's red lines are, in its dots)
        gl.uniform1f(u.uPx, 1e6); // (it is seen from straight above, as far as that goes)
        gl.uniform1f(u.uBare, this.show.bed === false ? 1 : 0);
        gl.uniform4f(u.uMe, 0, 0, 0, 0);
        gl.uniform4f(u.uPick, 0, 0, 0, 0);
        const x = t.x - SCENE.cx, y = t.y - SCENE.cy, r = this.span;
        const red = this.show.reserve && r && x < r[2] && x + t.side > r[0] && y < r[3] && y + t.side > r[1];
        gl.uniform4f(u.uShow, 0, red ? 1 : 0, 0, 0);
        gl.uniform4f(u.uAt, x, y + t.side, t.cell, 0);
        if (j.near) {
          const { n, a, b } = j.near, k = 1 << n;
          gl.uniform3f(u.uFrom, a * CELLS / k + EDGE - EDGE / k, b * CELLS / k + EDGE - EDGE / k, 1 / k);
        }
        else gl.uniform3f(u.uFrom, 0, 0, 1);
        gl.uniform4f(u.uZ, t.step, t.zero, this.stretch, 0);
        gl.uniform1i(u.uAir, 3);
        gl.uniform1f(u.uAirOn, j.more ? 1 : 0);
        gl.uniform1f(u.uLaser, this.show.lidar === false ? 0 : 1);
        if (t.laser) Air.hues(gl, u, T.areas.find(a => t.x < a.box[2] && t.x + t.side > a.box[0] && t.y < a.box[3] && t.y + t.side > a.box[1]));
        [E.h, E.k, E.l, j.more ? E.photo : E.l].forEach((q, i) => {
          gl.activeTexture(gl.TEXTURE0 + i);
          gl.bindTexture(gl.TEXTURE_2D, q);
        });
        gl.bindFramebuffer(gl.FRAMEBUFFER, E.frame);
        gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, j.picture, 0);
        gl.viewport(0, 0, SIDE, SIDE);
        gl.disable(gl.DEPTH_TEST);
        gl.disable(gl.BLEND);
        gl.enable(gl.SCISSOR_TEST);
        gl.scissor(0, (at - first) * BAND, SIDE, BAND);
        gl.clearColor(PAL.sky[0] / 255, PAL.sky[1] / 255, PAL.sky[2] / 255, 0);
        gl.clear(gl.COLOR_BUFFER_BIT);
        gl.bindVertexArray(E.nothing);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        gl.disable(gl.SCISSOR_TEST);
        gl.bindFramebuffer(gl.FRAMEBUFFER, null);
        return false;
      }
      if (at === first + bands) {
        gl.activeTexture(gl.TEXTURE0);
        gl.bindTexture(gl.TEXTURE_2D, j.picture);
        gl.generateMipmap(gl.TEXTURE_2D);
        if (j.near) {
          const n = j.near;
          if (n.picture) gl.deleteTexture(n.picture);
          else T.nears.push(n);
          n.picture = j.picture;
          n.as = j.as;
          return true; // (its heights stay for its other parts: tidy())
        }
        if (T.close.some(n => n.t === t)) T.held.add(t);
        else t.even = t.lean = null;
        if (!t.on || t.mesh) return false; // (its shape is a new one too)
        gl.deleteTexture(t.on.picture); // painted afresh
        t.on.picture = j.picture;
        t.on.as = j.as;
        return true;
      }
      const on = { picture: j.picture, tall: null, corners: null, ways: new Array(16).fill(null), as: j.as }, was = t.on;
      if (t.lo < HIGH_WATER || t.holes.some(h => h)) { // (land has no lines to be found by its heights)
        on.tall = this.store(gl.R16F, 1, gl.LINEAR);
        gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, SIDE, SIDE, gl.RED, t.tall instanceof Uint16Array ? gl.HALF_FLOAT : gl.FLOAT, t.tall);
      }
      on.corners = gl.createBuffer();
      gl.bindVertexArray(null);
      gl.bindBuffer(gl.ARRAY_BUFFER, on.corners);
      gl.bufferData(gl.ARRAY_BUFFER, t.mesh, gl.STATIC_DRAW);
      t.on = on;
      t.tall = t.mesh = null;
      if (was) T.forget(was);
      return true;
    }
    store(fmt, levels, how) {
      const gl = this.gl, x = gl.createTexture();
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, x);
      gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
      gl.texStorage2D(gl.TEXTURE_2D, levels, fmt, SIDE, SIDE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, how);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, how === gl.NEAREST ? gl.NEAREST : gl.LINEAR);
      for (const p of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, p, gl.CLAMP_TO_EDGE);
      return x;
    }
    stand() {
      const gl = this.gl;
      return { h: this.store(gl.R16UI, 1, gl.NEAREST), k: this.store(gl.R8UI, 1, gl.NEAREST), l: this.store(gl.RGBA8, 1, gl.LINEAR),
        frame: gl.createFramebuffer(), nothing: gl.createVertexArray(), g: this.program(PAINT_V, paint()) };
    }

    // A ring on the ground round a place, so many dots of the screen out
    circle(l, q, dots) {
      if (!q) { l.data = null; return; }
      const r = dots * this.metres(this.project(q.x, q.y, q.z * this.stretch)[2]), n = 30, v = new Float32Array(6 * n);
      for (let i = 0; i <= n; i++) {
        const a = 2 * Math.PI * i / n, x = q.x + r * Math.cos(a), y = q.y + r * Math.sin(a), g = this.land.at(x + SCENE.cx, y + SCENE.cy);
        const z = (g ? g.h : q.z) + 0.3;
        if (i < n) v.set([x, y, z], 6 * i);
        if (i) v.set([x, y, z], 6 * i - 3);
      }
      l.data = v;
      l.fresh = true;
      l.colour = [...PAL.ring.map(c => c / 255), 1];
    }
    thinLines() {
      const me = this.me, own = this.lines;
      this.circle(this.rings[0], me && me.floor !== null && { x: me.x, y: me.y, z: me.floor }, 13);
      this.circle(this.rings[1], this.pick, 9);
      for (const l of own) { // (a little further forward: the ground's mesh is coarser here than on the Pi's page)
        if (l.up) continue;
        l.up = true;
        l.near *= 2.5;
      }
      this.lines = [...own, ...this.rings];
      super.thinLines();
      this.lines = own;
    }
    draw() {
      const t0 = performance.now(), gl = this.gl, s = this.show;
      // (null: which photos the tablet has isn't known yet, and the laser's ground waits for that)
      this.land.over = !this.land.laser || s.photo === false ? "" : !this.land.air.known ? null : this.land.air.info ? "," + this.land.air.info.v : "";
      this.land.as = [PAL.name, s.bed !== false, s.tint !== false, s.lit !== false, !!s.real, !!s.reserve && !!this.span].join();
      // (without the photos the ground of the laser's squares is coloured otherwise when that isn't to show: Air.BRANCH)
      this.land.mine = !this.land.over && s.lidar === false ? ",plain" : "";
      const R = this.land.reader;
      R.show = (s.trees === false ? 0 : 1) | (s.houses === false ? 0 : 2);
      R.times = R.show ? 1 / (this.steady || this.stretch) : 0;
      R.plain = s.lidar === false;
      this.aim();
      this.choose();
      gl.viewport(0, 0, this.cv.width, this.cv.height);
      gl.clearColor(PAL.sky[0] / 255, PAL.sky[1] / 255, PAL.sky[2] / 255, 1);
      gl.depthMask(true);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.DEPTH_TEST);
      gl.depthFunc(gl.LEQUAL);
      gl.disable(gl.BLEND);
      this.drawn = 0;
      this.pieces();
      this.thinLines();
      this.over();
      gl.bindVertexArray(null);
      this.land.tidy();
      if (this.paint(this.moving ? 1 : 16)) again();
      this.took = performance.now() - t0;
    }
  };

  // --- Names -----------------------------------------------------------------------------------------------------------
  // Fewer of them than on the Pi: a depth of more than 50 m, and a pinnacle or a reef whose top is deeper than 60, only once
  // the map is right in, a point of the screen a metre or so (what is in the picture then is about a kilometre across)
  const DEPTHS = 50, TOPS = 60, RIGHT_IN = 1.2;
  Labels = class extends Labels {
    draw(q) {
      const now = performance.now();
      if (q.moving && this.when && now - this.looked < 330) this.when = now;
      this.fast = !!q.moving;
      super.draw(q);
    }
    lay(names, spots, boxes, now) {
      this.looked = performance.now();
      this.near = this.v.metres(this.v.cam.dist) < RIGHT_IN * (this.near ? 1.06 : 1);
      if (this.ruled !== this.names) { // (the page has just read them)
        this.ruled = this.names;
        for (const n of this.names) {
          if (n.kind !== "p" && n.kind !== "r" && n.kind !== "s") continue;
          const lets = n.shown, says = n.kind === "p" ? parseFloat(n.second) : null;
          n.shown = () => (!lets || lets()) && (this.near || (says === null ? -this.height(n) : says) < TOPS + 1);
        }
      }
      super.lay(names, spots && !this.fast, boxes, now);
    }
    laySpots(...a) {
      const all = this.spots;
      if (this.few !== all) {
        this.few = all;
        this.shallow = all.filter(s => s.d < DEPTHS + 1);
      }
      if (!this.near) this.spots = this.shallow;
      super.laySpots(...a);
      this.spots = all;
    }
  };

  // --- How fine a moving picture is, and how fast it goes ---------------------------------------------------------
  // As on the Pi (pace.js): as many pictures a second as the screen can show, and as fine as that leaves room for; but it may
  // go coarser here. It is sharp again as soon as it is still. What it came to is counted for the line in Layers
  Pace = class extends Pace {
    constructor(kept) {
      super(kept);
      this.steps = [1, 0.8, 0.64, 0.5, 0.4];
      this.all = { n: 0, sum: 0, own: 0, was: 0 };
    }
    tick(t) {
      const q = this.all, gap = q.was ? t - q.was : 0, v = window.sea3d && window.sea3d.view;
      q.was = t;
      if (gap && gap < 260) {
        q.n++;
        q.sum += gap;
        if (v) q.own += v.took;
        if (q.n >= 20) {
          Object.assign(speed, { of: q.sum / q.n, own: q.own / q.n, pieces: v ? v.count : 0, fine: this.scale });
          q.n = q.sum = q.own = 0;
          tell();
        }
      }
      return super.tick(t);
    }
  };
  // At the foot of Layers: what it manages here
  const tell = () => {
    const panel = document.getElementById("panel");
    if (!panel) return;
    let p = document.getElementById("speed");
    if (!p) {
      p = document.createElement("p");
      p.id = "speed";
      p.className = "small";
      panel.append(p);
    }
    p.textContent = `While you move it: ${Math.round(1000 / speed.of)} pictures a second (${speed.pieces} pieces, ${Math.round(speed.own)} ms ` +
      `of the processor's, ${Math.round(100 * speed.fine)}% fine).` + (speed.read ? ` New ground: ${Math.round(speed.read)} ms a square.` : "");
  };
}
