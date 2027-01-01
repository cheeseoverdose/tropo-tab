// map-fast.js - the flat maps (the GPS page's, the APRS page's, the weather's), so that they move under a finger on a tablet: TropoMap, as the
// Pi's map.js has it, with its drawing taken over. There the page's own thread draws every square, every name and every photo anew
// for each picture, and on this tablet that is a tenth of a second and more, each time. Here
//
//   the graphics chip     has the squares and the photos as they are, and lays them where they go: a picture is some fifty of those
//   two workers           make them meanwhile (web/map-worker.js, and tools/map/map.c in it), the nearest first; what isn't there
//                         yet, the same place from further out or closer in stands in for
//   the names, the tracks and the pins    are one picture too, made by a worker, and move with the map until the next is there
//
// What is drawn, the files, the layers, fingers and buttons stay map.js's. A browser that can't do this has the map as the Pi has it.
"use strict";
(() => {
  const M = window.TropoMap;
  if (!M) return;
  const P = M.prototype, { RES0, TILE, ZMAX, SEA_DETAIL, SEA, AERIAL, PACKS, Pack, tileX, tileY, tileLat, tileLon, grid, ungrid, BARE, AROUND, meters } = M.lib;
  const was = {}, packWas = {};
  for (const n of ["draw", "resize", "flush", "load", "zoomAt", "moved", "wanted", "drawPack", "lay"]) was[n] = P[n];
  for (const n of ["fetch", "forget", "want"]) packWas[n] = Pack.prototype[n];
  const ROOM = 40 << 20;                // of the squares' pictures, in bytes
  const AT_ONCE = 8;                    // photos to a request
  const OVER = ["tracks", "waypoints", "stations", "sel", "places", "place", "fix"];
  const mod = (a, n) => ((a % n) + n) % n;

  let on = null, why = "";              // null: no map yet; "soon"; true; false: this browser can't
  let ready = null, lost = false, naming = false, need = [], colourKeys = new WeakMap();
  const all = new Set(), hands = [], asked = new Map(), come = [], told = {};
  let rest = null;                      // of the country, for a map that goes beyond the basemap's: widen()
  let home = null;                      // the box that the basemap is of, on the grid: round it, and from far out, is the world

  // --- The glass: one canvas for all the maps on the page, in the one that shows ---
  const glass = document.createElement("canvas");
  glass.style.cssText = "position:absolute; left:0; top:0; pointer-events:none";
  let gl = null, U = null, unit = null, W = 0, H = 0;
  const squares = new Map(), meshes = new Map(), spare = new Map(), sides = new Map();
  let held = 0;                         // bytes of squares

  function light() {
    gl = gl || glass.getContext("webgl2", { alpha: false, antialias: false, depth: false, stencil: false, powerPreference: "high-performance" });
    if (!gl) return false;
    const part = (kind, text) => { const s = gl.createShader(kind); gl.shaderSource(s, text); gl.compileShader(s); return s; };
    const p = gl.createProgram();
    // to: where the mesh's corner comes on the glass, and its scale; of: which part of the picture is on it; hair: how far its edges go beyond their place
    gl.attachShader(p, part(gl.VERTEX_SHADER, "#version 300 es\nlayout(location = 0) in vec2 at; layout(location = 1) in vec2 p; uniform vec4 to, of; uniform vec2 hair; out highp vec2 q;\n" +
      "void main() { gl_Position = vec4(at * to.zw + to.xy + (step(vec2(1), p) - step(p, vec2(0))) * hair, 0, 1); q = of.xy + p * of.zw; }"));
    gl.attachShader(p, part(gl.FRAGMENT_SHADER, "#version 300 es\nprecision mediump float; uniform sampler2D t; in highp vec2 q; out vec4 c;\nvoid main() { c = texture(t, q); }"));
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) return false;
    gl.useProgram(p);
    U = { to: gl.getUniformLocation(p, "to"), of: gl.getUniformLocation(p, "of"), hair: gl.getUniformLocation(p, "hair") };
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    sides.clear();
    unit = net(1, new Float32Array([0, 0, 0, 0, 1, 0, 1, 0, 0, 1, 0, 1, 1, 1, 1, 1]));
    W = H = 0;
    return true;
  }
  // n x n pieces, corner by corner: where each is, and where on the picture
  function net(n, corners) {
    const vao = gl.createVertexArray(), b = gl.createBuffer();
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, corners, gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 16, 0);
    gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 2, gl.FLOAT, false, 16, 8);
    if (!sides.has(n)) {
      const i = [];
      for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) { const a = y * (n + 1) + x, c = a + n + 1; i.push(a, a + 1, c, c, a + 1, c + 1); }
      const e = gl.createBuffer();
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, e); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(i), gl.STATIC_DRAW);
      sides.set(n, e);
    } else gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, sides.get(n));
    return { vao, b, n: 6 * n * n };
  }
  // A picture onto the chip: data (px x py dots), a bitmap, or room for one. Those that are done with are used again
  function picture(px, py, data, bitmap) {
    const kept = spare.get(px + "x" + py), t = kept && kept.length ? kept.pop() : gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, t);
    if (!t.is) {
      t.is = px + "x" + py;
      gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA8, px, py);
      for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]])
        gl.texParameteri(gl.TEXTURE_2D, k, v);
    }
    if (data) gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, px, py, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(data));
    else if (bitmap) gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, gl.RGBA, gl.UNSIGNED_BYTE, bitmap);
    return t;
  }
  function done(t) {
    if (!t || lost) return;
    const kept = spare.get(t.is) || [];
    spare.set(t.is, kept);
    if (kept.length < 6) kept.push(t); else gl.deleteTexture(t);
  }
  const lay = (t, m, x, y, kx, ky, u, v, du, dv, hair = 0) => {
    gl.bindTexture(gl.TEXTURE_2D, t); gl.bindVertexArray(m.vao);
    gl.uniform4f(U.to, 2 * x / W - 1, 1 - 2 * y / H, 2 * kx / W, 2 * ky / H); gl.uniform4f(U.of, u, v, du, dv); gl.uniform2f(U.hair, 2 * hair / W, -2 * hair / H);
    gl.drawElements(gl.TRIANGLES, m.n, gl.UNSIGNED_SHORT, 0);
  };
  // A Web Mercator tile's place on the map's grid, in as many pieces as it bends (Pack.pieces). It is laid three quarters of a dot of the screen over its edges, so
  // no line shows between two (and no more than that from close by, where a photo's own dots are large)
  function mesh(z, x, y) {
    const key = z + "/" + x + "/" + y;
    let m = meshes.get(key);
    if (m) { m.used = performance.now(); return m; }
    const n = Pack.pieces(z), c = new Float32Array(4 * (n + 1) * (n + 1)), [ox, oy] = grid(tileLat(y, z), tileLon(x, z));
    for (let j = 0, i = 0; j <= n; j++) for (let k = 0; k <= n; k++, i += 4) {
      const u = k / n, v = j / n, [gx, gy] = grid(tileLat(y + v, z), tileLon(x + u, z));
      c[i] = gx - ox; c[i + 1] = gy - oy; c[i + 2] = u; c[i + 3] = v;
    }
    m = Object.assign(net(n, c), { ox, oy, used: performance.now() });
    meshes.set(key, m);
    if (meshes.size > 500) for (const [k, q] of [...meshes].sort((a, b) => a[1].used - b[1].used).slice(0, 200)) {
      gl.deleteVertexArray(q.vao); gl.deleteBuffer(q.b); meshes.delete(k);
    }
    return m;
  }
  glass.addEventListener("webglcontextlost", e => {     // (Android takes it away when it is short of memory)
    e.preventDefault(); lost = true; naming = false; come.length = 0; held = 0;
    for (const m of [squares, meshes, spare]) m.clear();
    for (const k in PACKS) packWas.forget.call(PACKS[k]);
    for (const m of all) m.sheet = m.dot = null;
    setTimeout(() => { if (lost) fail("the graphics chip was taken away"); }, 8000);
  });
  glass.addEventListener("webglcontextrestored", () => {
    if (on === false) return;
    lost = false;
    if (!light()) { fail("the graphics chip didn't come back"); return; }
    for (const m of all) m.last = null;
    wake();
  });

  // --- The workers ---
  const later = () => { let ok, no; const p = new Promise((a, b) => { ok = a; no = b; }); p.catch(() => {}); return Object.assign(p, { ok, no }); };
  function start(base, topo) {
    if (on !== null) return;
    on = "soon"; ready = { up: later(), base: later(), topo: later() };
    try {
      if (typeof Worker === "undefined" || typeof OffscreenCanvas === "undefined" || typeof WebAssembly === "undefined") throw new Error("an old browser");
      if (!light()) throw new Error("no WebGL 2");
      for (let i = 0; i < 2; i++) {
        const h = { w: new Worker("/map-worker.js"), jobs: 0, most: i ? 3 : 2, tiles: 0, has: {} };
        h.w.onmessage = e => heard(h, e.data);
        h.w.onerror = e => { e.preventDefault(); fail(e.message || "the worker didn't start"); };
        h.w.postMessage({ do: "begin", base, topo });
        if (rest) h.w.postMessage(rest);
        hands.push(h);
      }
      setTimeout(() => { if (on === "soon") fail("the workers didn't start"); }, 20000);
    } catch (e) { fail(e.message); }
  }
  // It isn't to be: every map as the Pi has it
  function fail(what) {
    if (on === false) return;
    on = false; why = what;
    for (const h of hands.splice(0)) h.w.terminate();
    glass.remove();
    for (const k in PACKS) packWas.forget.call(PACKS[k]);
    for (const m of all) {
      if (m.ruler) { m.ruler.remove(); m.aimer.remove(); }
      m.cv.style.opacity = ""; m.base = m.topo = null; m.tiles.clear();
      was.resize.call(m);
      if (m.urls) was.load.call(m, ...m.urls);
    }
    ready.up.ok();
  }
  function heard(h, j) {
    if (on === false) return;
    if (j.up || "base" in j || j.topo) {
      const k = j.up ? "up" : j.topo ? "topo" : "base";
      h.has[k] = true;
      if (!hands.every(q => q.has[k])) return;
      if (k === "up") on = true;
      ready[k].ok(j[k]); wake();
    } else if (j.baseFault || j.topoFault) ready[j.baseFault ? "base" : "topo"].no(new Error(j.baseFault || j.topoFault));
    else if (j.detail) document.documentElement.classList.add("topo-detail", ...(j.sea ? ["topo-sea"] : []));
    else if (j.square) { h.jobs--; asked.delete(j.square); come.push(j); feed(); wake(); }
    else if (j.names !== undefined) { h.jobs--; come.unshift(j); feed(); wake(); }
    else if (j.tile) { come.push(j); wake(); }
    else if (j.tiled) { h.tiles--; for (const k in PACKS) PACKS[k].fetch(); }
    else if (j.again) { for (const s of squares.values()) s.look = ""; wake(); }          // (the world's map can be had again: those that were drawn without)
    else if (j.fault) fail(j.fault);
  }
  const wake = () => { for (const m of all) { m.dirty = true; if (!m.away) m.kick(); } };
  // What a picture still wants, to whoever has nothing to do (not more than gets onto the chip: what is wanted changes as the map moves)
  function feed() {
    for (const q of come.length > 5 ? [] : need) {
      if (asked.has(q.key)) continue;
      const h = hands.reduce((a, b) => b.most - b.jobs > a.most - a.jobs ? b : a);
      if (h.jobs >= h.most) return;
      asked.set(q.key, q.look); h.jobs++;
      h.w.postMessage(q);
    }
  }
  // Something a worker made, onto the chip
  function take(j) {
    if (j.square) {
      const had = squares.get(j.square);
      if (had) { done(had.t); held -= had.bytes; }
      squares.set(j.square, { t: picture(j.px, j.px, j.data), look: j.look, bytes: 4 * j.px * j.px, used: performance.now() });
      held += 4 * j.px * j.px;
    } else if (j.tile) {
      const p = PACKS[j.name], t = j.turn === p.turn ? p.tiles.get(j.tile) : null;
      if (t && (j.data || j.picture)) t.img = { t: j.data ? picture(256, 256, j.data) : picture(j.picture.width, j.picture.height, null, j.picture) };
      else if (t) { t.failed = performance.now(); setTimeout(() => p.show(), 4100); }
      if (j.picture) j.picture.close();
    } else {                            // the names: a big picture, so a quarter of it at a time, and seen once it is whole
      const b = j.picture, w = b.width, h = b.height, y = j.y || 0, n = Math.min(h - y, Math.ceil(h / 4));
      if (!j.t) j.t = picture(w, h); else gl.bindTexture(gl.TEXTURE_2D, j.t);
      gl.pixelStorei(gl.UNPACK_SKIP_ROWS, y);
      gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, y, w, n, gl.RGBA, gl.UNSIGNED_BYTE, b);
      gl.pixelStorei(gl.UNPACK_SKIP_ROWS, 0);
      if ((j.y = y + n) < h) { come.unshift(j); return false; }
      b.close(); naming = false;
      for (const m of all) if (m.id === j.names) { if (m.sheet) done(m.sheet.t); m.sheet = { t: j.t, w, h, view: j.view }; }
    }
    return true;
  }

  // --- The map's own, in their places ---
  P.load = async function (baseUrl, topoUrl) {
    if (on === false) return was.load.call(this, baseUrl, topoUrl);
    if (!all.has(this)) { this.id = all.size + 1; all.add(this); }
    this.urls = [baseUrl, topoUrl];
    this.say("Loading the map…");
    if (on === null) start(baseUrl, topoUrl);
    await ready.up;
    if (on === false) return;           // (then it is loading the Pi's way)
    for (const k in PACKS) PACKS[k].maps.add(this);
    M.packs().catch(() => { /* a map without its button */ });
    try {
      const box = await ready.base;
      home = box;
      this.base = { rings: [], lines: [], points: [], spots: [] };
      // A first look with no day picked: where the radio is, else the whole North Island
      if (!this.restored && !this.over.tracks.length && !this.fitted) {
        if (this.over.fix) this.center(this.over.fix[0], this.over.fix[1], 32);
        else if (box) this.fitBox(...box, 5000);
      }
      this.flush(); this.say("");
    } catch (e) { this.say("No map: " + e.message); return; }
    try {
      this.say("Loading the contour lines…");
      await ready.topo;
      this.topo = true;
      this.flush(); this.say("");
    } catch (e) { this.say("No contour lines: " + e.message); }
  };
  // From here on this map has the sea all round, with what lies in it beyond the basemap: coasts, [Float32Array of the grid's x, y, x, y ...], and
  // towns, [{ name, lat, lon, cls }] (the weather's map, where a spot is picked: web/tab-today.js)
  P.widen = function (coasts, towns) {
    this.wide = true; rest = { do: "widen", coasts, towns };
    for (const h of hands) h.w.postMessage(rest);
    this.flush();
  };
  P.resize = function () {
    if (on === false) return was.resize.call(this);
    const w = this.el.clientWidth, h = this.el.clientHeight, cv = this.cv;
    this.away = !w || !h;
    if (this.away) return;
    this.dpr = Math.min(window.devicePixelRatio || 1, 3); this.tdpr = Math.min(this.dpr, 2);
    this.w = w; this.h = h;
    // (the map's own canvas has the fingers, and nothing on it)
    if (cv.width !== 1) cv.width = cv.height = 1;
    cv.style.width = w + "px"; cv.style.height = h + "px"; cv.style.opacity = "0";
    this.dirty = true; this.kick();
  };
  P.flush = function () {
    if (on === false) return was.flush.call(this);
    this.dirty = true; this.kick();
  };
  P.moved = function () {
    this.movedAt = performance.now();
    was.moved.call(this);
    const v = this.view, g = this.glide;
    if (g && g.to.r === v.r) { g.from.x += v.x - g.to.x; g.from.y += v.y - g.to.y; g.to = { ...v }; } else this.glide = null;     // (dragged on the way)
  };
  // A step in or out goes there in a fifth of a second, round the place it is about
  P.zoomAt = function (px, py, k) {
    const from = this.eye && on === true ? { ...this.eye } : null;
    was.zoomAt.call(this, px, py, k);
    this.glide = from && (k <= 0.6 || k >= 1.6) && this.view.r !== from.r ? { from, to: { ...this.view }, at: performance.now() } : null;
  };
  // What of a map is seen now: its view, or on the way there
  function eye(m, now) {
    const v = m.view, g = m.glide;
    if (g) {
      const t = Math.min(1, (now - g.at) / 200), s = 1 - Math.pow(1 - t, 3), a = g.from;
      if (t < 1) {
        const r = a.r * Math.pow(v.r / a.r, s), q = (r - a.r) / (v.r - a.r);
        m.kick();
        return { x: a.x + (v.x - a.x) * q, y: a.y + (v.y - a.y) * q, r };
      }
      m.glide = null;
    }
    return { x: v.x, y: v.y, r: v.r };
  }

  const colours = c => {
    let k = colourKeys.get(c);
    if (!k) colourKeys.set(c, k = [c.nodata, c.land, c.water, c.shore, c.river, c.highway, c.road, c.track].join(""));
    return k;
  };
  P.draw = function () {
    if (on === false) return was.draw.call(this);
    if (on !== true || lost || this.away || !this.w) return;
    const now = performance.now(), d = this.dpr;
    if (glass.parentNode !== this.el) this.el.insertBefore(glass, this.el.firstChild);
    const w = Math.round(this.w * d), h = Math.round(this.h * d);
    if (W !== w || H !== h) {
      if (glass.width !== w) glass.width = w;
      if (glass.height !== h) glass.height = h;
      glass.style.width = this.w + "px"; glass.style.height = this.h + "px";
      W = w; H = h;
      gl.viewport(0, 0, w, h);
    }
    // What has come, some of it to each picture: little while the map moves, for then it is the moving that is seen
    const room = this.ptrs.size || this.glide ? 4 : 12;
    while (come.length && take(come.shift()) && performance.now() - now < room);
    const v = this.eye = eye(this, now), c = this.c, nd = parseInt(c.nodata.slice(1), 16);
    gl.disable(gl.BLEND);
    gl.clearColor((nd >> 16) / 255, (nd >> 8 & 255) / 255, (nd & 255) / 255, 1); gl.clear(gl.COLOR_BUFFER_BIT);
    const z = Math.max(0, Math.min(ZMAX, Math.round(Math.log2(v.r / RES0)))), T = TILE * RES0 * Math.pow(2, z), hw = this.w / 2 * v.r, hh = this.h / 2 * v.r;
    const at = [Math.floor((v.x - hw) / T), Math.floor((v.x + hw) / T), Math.floor((v.y - hh) / T), Math.floor((v.y + hh) / T)];
    if (squares.size) this.lots(z, T, at, now);
    this.covered = this.close = false;
    this.drawing = true;
    if (this.pack) this.drawPack();
    this.drawing = false;
    gl.enable(gl.BLEND);
    const n = this.sheet, s = n ? n.view.r / v.r : 0;
    if (s > 0.3 && s < 3.3) {
      const x = ((n.view.x - v.x) / v.r + this.w / 2 * (1 - s)) * d, y = ((v.y - n.view.y) / v.r + this.h / 2 * (1 - s)) * d, still = Math.abs(s - 1) < 1e-9;
      lay(n.t, unit, still ? Math.round(x) : x, still ? Math.round(y) : y, n.w * s, -n.h * s, 0, 0, 1, 1);
    }
    if (this.over.fix) this.spot(v);
    if (this.base) this.plan(z, T, at, now);
    this.names(now);
    this.edges();
    this.dirty = false;
    if (come.length) this.kick();
  };
  // The squares in sight, each where it goes in whole dots; where one isn't there yet, what there is from further out, and over
  // that what there is from closer in
  P.lots = function (z, T, [x0, x1, y0, y1], now) {
    const v = this.eye, d = this.dpr, k = d / v.r, ox = this.w / 2 * d - v.x * k, oy = this.h / 2 * d + v.y * k;
    const X = x => Math.round(ox + x * k), Y = y => Math.round(oy - y * k);
    for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) {
      const s = squares.get(z + "/" + x + "/" + y), xa = X(x * T), xb = X((x + 1) * T), ya = Y((y + 1) * T), yb = Y(y * T);
      if (s) { s.used = now; lay(s.t, unit, xa, ya, xb - xa, ya - yb, 0, 0, 1, 1); continue; }
      for (let i = 1; i <= 5 && z + i <= ZMAX; i++) {
        const n = 1 << i, p = squares.get((z + i) + "/" + Math.floor(x / n) + "/" + Math.floor(y / n));
        if (!p) continue;
        p.used = now;
        lay(p.t, unit, xa, ya, xb - xa, ya - yb, mod(x, n) / n, (n - 1 - mod(y, n)) / n, 1 / n, 1 / n);
        break;
      }
      if (z) for (let i = 0; i < 4; i++) {
        const cx = 2 * x + (i & 1), cy = 2 * y + (i >> 1), p = squares.get((z - 1) + "/" + cx + "/" + cy), q = T / 2;
        if (!p) continue;
        p.used = now;
        const xc = X(cx * q), yc = Y((cy + 1) * q);
        lay(p.t, unit, xc, yc, X((cx + 1) * q) - xc, yc - Y(cy * q), 0, 0, 1, 1);
      }
    }
  };
  // Which squares to have made: those in sight, the middle first, unless the photos cover them all; then, while there is nothing
  // better to do, a few from further out, and those round the edge: for where the map is dragged to next
  P.plan = function (z, T, [x0, x1, y0, y1], now) {
    const bare = !!this.pack && !this.close || !this.topo, wide = !!this.wide, look = (bare ? "b" : "t") + (wide ? "w" : "") + this.tdpr + colours(this.c), v = this.eye;
    need = []; this.missing = 0;
    const all_ = look, t = T / Math.pow(2, z), air = this.pack === AERIAL ? "a" : "", beyond = (z, x, y) => {        // (where the world is in it, which looks another way round the photos)
      const q = t * Math.pow(2, z), b = home;
      return !wide && air && (RES0 * Math.pow(2, z) > BARE || !b || x * q < b[0] || (x + 1) * q > b[2] || y * q < b[1] || (y + 1) * q > b[3]);
    };
    const add = (z, x, y) => {
      const key = z + "/" + x + "/" + y, s = squares.get(key), look = all_ + (beyond(z, x, y) ? air : "");
      if (s) s.used = now;
      if (!s || s.look !== look) need.push({ do: "square", key, look, z, tx: x, ty: y, d: this.tdpr, bare, wide, c: this.c, world: this.look, off: Math.hypot((x + 0.5) * T - v.x, (y + 0.5) * T - v.y) });
    };
    if (!this.covered) {
      for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) add(z, x, y);
      need.sort((a, b) => a.off - b.off);
      this.missing = need.length;
      if (!need.length && z < ZMAX) {
        const i = Math.min(2, ZMAX - z), n = 1 << i, mx = x1 - x0 + 1 >> 1, my = y1 - y0 + 1 >> 1;
        for (let y = Math.floor((y0 - my) / n); y <= Math.floor((y1 + my) / n); y++) for (let x = Math.floor((x0 - mx) / n); x <= Math.floor((x1 + mx) / n); x++) add(z + i, x, y);
      }
      if (!need.length && !this.glide) {
        for (let x = x0 - 1; x <= x1 + 1; x++) { add(z, x, y0 - 1); add(z, x, y1 + 1); }
        for (let y = y0; y <= y1; y++) { add(z, x0 - 1, y); add(z, x1 + 1, y); }
      }
    }
    feed();
    const seen = (x1 - x0 + 3) * (y1 - y0 + 3) * 4 * Math.pow(Math.round(TILE * this.tdpr), 2), most = Math.max(ROOM, 1.5 * seen);
    if (held > most) for (const [k, s] of [...squares].sort((a, b) => a[1].used - b[1].used)) {
      if (held < 0.85 * most || s.used === now) break;
      done(s.t); held -= s.bytes; squares.delete(k);
    }
  };

  // --- The photos and the sea floor ---
  // As TropoMap.wanted() has it, for what is seen now; all: how many places there are for one
  P.wanted = function () {
    if (on === false) return was.wanted.call(this);
    const K = this.pack, v = this.drawing ? this.eye : this.view, w = this.w / 2 * v.r, h = this.h / 2 * v.r, mid = ungrid(v.x, v.y);
    const z = K.zoom(v.r, mid[0], this.dpr), want = [], under = [];
    const at = [[-w, h], [w, h], [-w, -h], [w, -h]].map(p => ungrid(v.x + p[0], v.y + p[1]));
    const xs = at.map(p => tileX(p[1], z)), ys = at.map(p => tileY(p[0], z)), cx = tileX(mid[1], z) - 0.5, cy = tileY(mid[0], z) - 0.5;
    const x0 = Math.floor(Math.min(...xs)), x1 = Math.floor(Math.max(...xs)), y0 = Math.floor(Math.min(...ys)), y1 = Math.floor(Math.max(...ys));
    for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) {
      if (K.has(z, x, y)) { want.push([x, y]); continue; }
      if (K !== SEA) { const d = K.further(z, x, y); if (d) under.push([x, y, d]); continue; }
      for (let d = 1; d <= z - SEA_DETAIL + 1; d++) if (SEA.has(z - d, x >> d, y >> d)) { under.push([x, y, d]); break; }
    }
    want.sort((a, b) => Math.hypot(a[0] - cx, a[1] - cy) - Math.hypot(b[0] - cx, b[1] - cy));
    return { z, want, under, all: (x1 - x0 + 1) * (y1 - y0 + 1), at: [x0, x1, y0, y1] };
  };
  // The photos can go closer in one part than in the rest (cards.py, reach()): everywhere else the closest there is stands in, as it does past the last zoom. How many
  // zooms further out that is, for a tile they don't have; 0: nothing there but sea
  Pack.prototype.further = function (z, x, y) {
    const { whole, gaps } = this.info;
    if (!(z >= whole)) return 0;
    for (let d = 1; z - d >= whole; d++) if (this.has(z - d, x >> d, y >> d)) return d;
    const d = z - whole + 1, px = x >> d, py = y >> d;          // (where that zoom isn't all there yet, none of the four that make up a tile of the one before is)
    return gaps && this.has(whole - 1, px, py) && ![0, 1, 2, 3].some(i => this.has(whole, 2 * px + (i & 1), 2 * py + (i >> 1))) ? d : 0;
  };
  P.drawPack = function () {
    if (on === false) return was.drawPack.call(this);
    const K = this.pack, { z, want, under, all: places, at: [x0, x1, y0, y1] } = this.wanted(), keys = [];
    if (this.seaOn) this.seaZ = z;
    const from = (x, y, i) => {         // a tile's place filled from one i zooms further out
      const t = K.tile(z - i, x >> i, y >> i), n = 1 << i;
      if (t) this.lay(t.img, (x % n) * 256 / n, (y % n) * 256 / n, 256 / n, z, x, y);
      return !!t;
    };
    let missing = 0;
    for (const [x, y, i] of under) {
      if (!from(x, y, i)) {
        missing++;
        for (let j = i + 1; j <= i + 5 && z - j >= K.info.zmin; j++) if (from(x, y, j)) break;
      }
      const key = (z - i) + "/" + (x >> i) + "/" + (y >> i);
      if (!keys.includes(key)) keys.push(key);
    }
    for (const [x, y] of want) {
      const t = K.tile(z, x, y);
      if (t) { this.lay(t.img, 0, 0, 256, z, x, y); continue; }
      missing++;
      for (let i = 1; i <= 5 && z - i >= K.info.zmin; i++) if (from(x, y, i)) break;
      for (let i = 0; i < 4 && z < K.info.zmax; i++) {
        const cx = 2 * x + (i & 1), cy = 2 * y + (i >> 1), c = K.tile(z + 1, cx, cy);
        if (c) this.lay(c.img, 0, 0, 256, z + 1, cx, cy);
      }
    }
    this.covered = want.length + under.length === places;
    const list = want.map(([x, y]) => z + "/" + x + "/" + y).concat(keys);
    if (!missing && !this.glide) {      // all of it is here: those round the edge next
      const more = (x, y) => { if (K.has(z, x, y)) list.push(z + "/" + x + "/" + y); };
      for (let x = x0 - 1; x <= x1 + 1; x++) { more(x, y0 - 1); more(x, y1 + 1); }
      for (let y = y0; y <= y1; y++) { more(x0 - 1, y); more(x1 + 1, y); }
    }
    K.want(this, list);
  };
  P.lay = function (img, sx, sy, side, z, x, y) {
    if (on === false) return was.lay.call(this, img, sx, sy, side, z, x, y);
    const m = mesh(z, x, y), v = this.eye, k = this.dpr / v.r;
    lay(img.t, m, (m.ox - v.x) * k + this.w / 2 * this.dpr, (v.y - m.oy) * k + this.h / 2 * this.dpr, k, k, sx / 256, sy / 256, side / 256, side / 256, 0.75);
  };
  Pack.prototype.want = function (map, keys) { this.most = Math.max(80, keys.length + 40); packWas.want.call(this, map, keys); };
  Pack.prototype.fetch = function () {
    if (on === false) return packWas.fetch.call(this);
    if (on !== true || !this.info) return;
    tell(this);
    while (this.queue.length) {
      const h = hands.find(q => !q.tiles);
      if (!h) break;
      const keys = [];
      while (this.queue.length && keys.length < AT_ONCE) {
        const { key } = this.queue.shift(), had = this.tiles.get(key);
        if (had && !had.failed) continue;
        this.tiles.set(key, { img: null, used: performance.now(), failed: 0 });
        keys.push(key);
      }
      if (!keys.length) break;
      h.tiles++;
      h.w.postMessage({ do: "tiles", name: this.name, keys, dark: !!this.other, turn: this.turn });
    }
    if (this.tiles.size > this.most) {
      const old = [...this.tiles.entries()].filter(e => e[1].img).sort((a, b) => a[1].used - b[1].used);
      for (const [k, t] of old.slice(0, this.tiles.size - this.most + 10)) { done(t.img.t); this.tiles.delete(k); }
    }
  };
  Pack.prototype.forget = function () {
    if (on === true) for (const t of this.tiles.values()) if (t.img) done(t.img.t);
    packWas.forget.call(this);
  };
  // The workers have to know which map it is: its names, and where it has tiles
  function tell(p) {
    const k = (p.info ? p.info.v : "") + (p.dark ? " dark" : "");
    if (told[p.name] === k) return;
    told[p.name] = k;
    const sea = p === SEA;
    for (const h of hands) h.w.postMessage({ do: "pack", name: p.name, info: p.info, dark: p.dark, blocks: sea ? p.blocks : null, names: sea ? p.names : null });
  }

  // --- On top ---
  // The names, the tracks and the pins, from a worker: anew when something is new, and as the map moves: while it does only once it
  // has gone a good way, for they go with it meanwhile
  P.names = function (now) {
    if (naming) return;
    const v = this.view, l = this.last, o = this.over, over = {};
    const page = [this.w, this.h, this.dpr, this.layerId, SEA.dark, SEA.info && SEA.info.v, this.close, this.seaOn ? this.seaZ : "", !!this.base, !!this.topo, !!this.wide].join();
    let news = !l || l.page !== page;
    for (const k of OVER) {
      if (l && l.over[k] === o[k]) continue;
      if (l && k === "fix" && o.fix && l.over.fix && Math.hypot(o.fix[0] - l.over.fix[0], o.fix[1] - l.over.fix[1]) < 6 * v.r) continue;     // (names keep clear of the dot)
      over[k] = o[k]; news = true;
    }
    if (!news) {
      const off = Math.hypot(v.x - l.view.x, v.y - l.view.y) / v.r, by = v.r / l.view.r;
      if (!off && by === 1) return;
      if (off < Math.min(this.w, this.h) / 5 && by > 0.88 && by < 1.14 && now - (this.movedAt || 0) < 70) {
        clearTimeout(this.namesT); this.namesT = setTimeout(() => { this.dirty = true; this.kick(); }, 80);
        return;
      }
    }
    if (this.pack) tell(this.pack);
    naming = true;
    this.last = { page, view: { ...v }, over: { ...(l ? l.over : null), ...over } };
    const h = hands[0], P = this.pack && !this.close ? this.pack.name : "";
    h.jobs++;
    h.w.postMessage({ do: "names", id: this.id, view: this.last.view, w: this.w, h: this.h, d: this.dpr, c: this.c, pack: P, seaZ: this.seaZ, wide: !!this.wide, over,
      credit: [this.credit.offsetWidth, this.credit.offsetHeight], layer: this.layer.offsetWidth });
  };
  // Where you are: the dot of TropoMap.pins(), a small picture of its own
  P.spot = function (v) {
    const d = this.dpr, [x, y] = this.over.fix, S = 15;
    if (!this.dot || this.dot.c !== this.c || this.dot.d !== d) {
      const cv = document.createElement("canvas"), px = Math.round(2 * S * d), ctx = (cv.width = cv.height = px, cv.getContext("2d"));
      ctx.scale(px / (2 * S), px / (2 * S));
      P.pins.call({ ctx, c: this.c, w: 2 * S, h: 2 * S, sx: () => S, sy: () => S, over: { waypoints: [], places: [], stations: [], sel: null, place: null, fix: [0, 0] } });
      if (this.dot) done(this.dot.t);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
      this.dot = { t: picture(px, px, null, cv), px, c: this.c, d };
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    }
    const p = this.dot.px;
    const off = x - v.x - Math.round((x - v.x) / AROUND) * AROUND;         // (the nearer way round the world)
    lay(this.dot.t, unit, Math.round((off / v.r + this.w / 2) * d - p / 2), Math.round(((v.y - y) / v.r + this.h / 2) * d - p / 2), p, -p, 0, 0, 1, 1);
  };
  // What stays in its place while the map moves: the scale, and the cross while a spot is picked. Each on a small canvas of its own
  P.edges = function () {
    const d = this.dpr;
    if (!this.ruler) {
      const small = () => { const c = document.createElement("canvas"); c.style.cssText = "position:absolute; pointer-events:none"; this.cv.after(c); return c; };
      this.ruler = small(); this.aimer = small(); this.aimer.hidden = true;
    }
    const on = (cv, w, h, left, top, draw) => {
      cv.width = Math.round(w * d); cv.height = Math.round(h * d);
      cv.style.width = w + "px"; cv.style.height = h + "px"; cv.style.left = left + "px"; cv.style.top = top + "px";
      const ctx = cv.getContext("2d");
      ctx.setTransform(d, 0, 0, d, -left * d, -top * d);
      draw.call(Object.assign(Object.create(this), { ctx }));
    };
    const v = this.view, k = [v.r.toPrecision(4), v.r > 200 ? meters(v.x, v.y).toFixed(3) : 1, this.h, d, this.layerId, this.c === P.c, SEA.dark, !!this.topo].join();       // (far off a dot isn't as many meters)
    if (this.rule !== k) { this.rule = k; on(this.ruler, 260, 40, 0, this.h - 40, P.scale); }
    const a = this.aim ? [this.w, this.h, d].join() : "";
    if (this.cross_ !== a) {
      this.cross_ = a; this.aimer.hidden = !a;
      if (a) on(this.aimer, 60, 60, Math.round(this.w / 2) - 30, Math.round(this.h / 2) - 30, P.cross);
    }
  };

  // For the tests: whether it is all there
  window.mapFast = { state: () => ({ on, why, need: need.length, asked: asked.size, come: come.length, naming, squares: squares.size, bytes: held,
    tiles: hands.reduce((n, h) => n + h.tiles, 0), photos: Object.fromEntries(Object.keys(PACKS).map(k => [k, [...PACKS[k].tiles.values()].filter(t => t.img).length])) }) };
})();
