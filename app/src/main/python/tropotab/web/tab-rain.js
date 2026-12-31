// tab-rain.js - the rain radar (Weather > Radar), sharp and smooth, and carried on ahead.
//
// web/rain-worker.js makes heights of rain out of RainViewer's tiles, and works out which way the rain went from one picture to the
// next, by the forecast's wind at the height of the clouds. Here the graphics chip draws them, anew for every time asked for: between two pictures each of them is carried along that way, as far
// as it is due, and the one passes into the other; at the time of a real picture it is that picture and nothing else. What colour a dot
// is, is decided last, so every edge is as sharp as the screen. After the last picture the rain is carried on as it was going, up to an hour
// ahead of now; or, with a key of the tablet's own, Rainbow Weather's prediction is shown there, four hours of it. Which times are real,
// worked out or predicted is always said. Where the browser part isn't up to it, the plain radar is shown as before (tab-weather.js)
"use strict";
(() => {
  const T = window.tabWeather, { make, note, link, clockAt, said, now } = T, KEY = "/api/tab/weather/rainbow";
  // The tiles of each view: as fine as RainViewer has them where that is worth it; and small ones that tell one picture from another
  const FINE = { n: { z: 7, x: [125, 127], y: [77, 78], tell: [[5, 31, 19]] }, i: { z: 6, x: [62, 63], y: [38, 40], tell: [[5, 31, 19]] },
    z: { z: 5, x: [30, 31], y: [18, 20], tell: [[5, 31, 19], [4, 15, 10]] } };
  // From how many dBZ on, which colour, and how solid: light rain blue, heavy rain yellow to red, the worst purple and white
  const STEPS = [[8, "5b7f95", 0.38], [15, "2f7db3", 0.8], [20, "2f97dd", 0.88], [25, "43b9f5", 0.92], [30, "8be0ff", 0.95], [35, "ffe84a", 0.96], [40, "ffb527", 0.97], [45, "ff7a1c", 0.98],
    [50, "ee2a24", 1], [55, "d53ad6", 1], [61, "ffffff", 1]].map(([z, c, a]) => ({ z, c, rgba: [0, 2, 4].map(i => parseInt(c.substr(i, 2), 16) / 255 * a).concat(a) }));
  const RATE = 1500, HOLD = 1600, GOES_ON = 7200, AHEAD = 3600;       // seconds of weather in a second; how long it rests at the end; how long after the last picture it can be carried on, and after now

  // --- The graphics chip's part ----------------------------------------------------------------------------------------------------------
  const N = STEPS.length, HEAD = `#version 300 es
    precision highp float; precision highp sampler2D;
    in vec2 q; out vec4 o; uniform sampler2D A, B, M; uniform float s, soft; uniform float T[${N}]; uniform vec4 C[${N}];
    float height(sampler2D t, vec2 p) { return texture(t, p).r * 63.75; }
    float known(vec2 p) { vec2 d = min(p, 1. - p) * 60.; return clamp(min(d.x, d.y), 0., 1.); }
    vec4 look(float f, float w) { float g = max(fwidth(f) + w, .02); vec4 c = vec4(0.); for (int i = 0; i < ${N}; i++) c = mix(c, C[i], clamp((f - T[i]) / g + .5, 0., 1.)); return c; }`;
  // From A to B, s of the way: each carried along the movement M, as far as it is due; what would come from outside of one is taken from the other.
  // Where the two differ, a colour passes into the next over a sixteenth of the time: whole patches of one height would jump, else
  const BETWEEN = HEAD + `
    void main() { vec2 m = texture(M, q).rg, a = q - s * m, b = q + (1. - s) * m; float x = (1. - s) * known(a), y = s * known(b), z = x + y, u = height(A, a), v = height(B, b);
      o = look(z > 0. ? (u * x + v * y) / z : 0., abs(u - v) * .06 * min(1., 12. * min(s, 1. - s))); }`;
  // On from A by s times the movement, in four steps along it; and the less is known the smoother (B is A, blurred)
  const ON = HEAD + `
    void main() { vec2 p = q; for (int i = 0; i < 4; i++) p -= s * .25 * texture(M, p).rg; o = look(mix(height(A, p), height(B, p), soft) * known(p), 0.); }`;
  const PLACE = `#version 300 es
    in vec2 p; out vec2 q; uniform vec4 at; void main() { q = at.xy + at.zw * (p * vec2(.5, -.5) + .5); gl_Position = vec4(p, 0., 1.); }`;
  function glass(el) {
    const gl = el.getContext("webgl2", { antialias: false, depth: false, stencil: false });
    if (!gl) return null;
    let progs = null;
    const program = f => {
      const p = gl.createProgram(); for (const [k, text] of [[gl.VERTEX_SHADER, PLACE], [gl.FRAGMENT_SHADER, f]]) { const x = gl.createShader(k); gl.shaderSource(x, text); gl.compileShader(x); gl.attachShader(p, x); }
      gl.bindAttribLocation(p, 0, "p"); gl.linkProgram(p); if (!gl.getProgramParameter(p, gl.LINK_STATUS) && !gl.isContextLost()) throw new Error(gl.getProgramInfoLog(p) || "no program");
      gl.useProgram(p); ["A", "B", "M"].forEach((n, i) => gl.uniform1i(gl.getUniformLocation(p, n), i));
      return { p, at: gl.getUniformLocation(p, "at"), s: gl.getUniformLocation(p, "s"), soft: gl.getUniformLocation(p, "soft"), T: gl.getUniformLocation(p, "T"), C: gl.getUniformLocation(p, "C") };
    };
    const begin = () => { progs = [program(BETWEEN), program(ON)]; gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
      gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0); gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1); gl.disable(gl.BLEND); };
    begin();
    const texture = (w, h, inside, format, type, a) => { const t = gl.createTexture(); gl.activeTexture(gl.TEXTURE3); gl.bindTexture(gl.TEXTURE_2D, t); gl.texImage2D(gl.TEXTURE_2D, 0, inside, w, h, 0, format, type, a);
      for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v); return t; };
    return { begin, end: () => { const x = gl.getExtension("WEBGL_lose_context"); if (x) x.loseContext(); }, lost: () => gl.isContextLost(), free: t => t && gl.deleteTexture(t),
      heights: (a, w, h) => texture(w, h, gl.R8, gl.RED, gl.UNSIGNED_BYTE, a), movement: (a, w, h) => texture(w, h, gl.RG16F, gl.RG, gl.FLOAT, a),
      draw(on, a, b, m, s, soft, at, levels) {
        gl.viewport(0, 0, el.width, el.height); if (!a) { gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); return; }
        const p = progs[on ? 1 : 0]; gl.useProgram(p.p); [a, b, m].forEach((t, i) => { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, t); });
        gl.uniform4fv(p.at, at); gl.uniform1f(p.s, s); if (p.soft) gl.uniform1f(p.soft, soft); gl.uniform1fv(p.T, levels); gl.uniform4fv(p.C, STEPS.flatMap(x => x.rgba)); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      } };
  }

  // --- The page -------------------------------------------------------------------------------------------------------------------------
  const C = T.chart("rad", T.RADAR, () => show(true)), line = make("<div class='rn-line'><div class='rn-marks' aria-hidden='true'></div></div>"), when = make("<div class='rn-when'><small></small></div>"), kind = when.firstChild,
    tag = make("<div class='rn-tag' hidden>Prediction</div>"), key = make("<div class='rn-key' aria-label='Light rain is blue, heavy rain yellow to red'><span>Light</span><i></i><span>Heavy</span></div>");
  C.slide.replaceWith(line); line.prepend(C.slide); C.label.replaceWith(when); when.prepend(C.label); C.map.append(tag); C.bar.after(key);
  key.children[1].append(...STEPS.slice(1, 10).map(x => { const b = document.createElement("b"); b.style.background = "#" + x.c; return b; }));
  const how = note(""), latest = make("<div class='btns' style='margin-bottom:12px'><button>Open MetService's site</button></div>");
  latest.firstChild.onclick = () => window.open("https://www.metservice.com/", "_blank", "noreferrer");
  const card = make(`<div class="card" id="rn-key"><h2>Four-hour prediction</h2><p id="rn-say" style="margin:0"></p><p class="note" id="rn-note"></p>
      <form id="rn-form"><input type="text" id="rn-in" placeholder="Paste your key here" autocomplete="off" autocapitalize="off" spellcheck="false" aria-label="Rainbow Weather key"><button class="primary">Save</button></form>
      <div class="btns"><button id="rn-get">Get a free key</button><button id="rn-out">Remove the key</button></div></div>`);
  const fold = T.about("About the radar", ""), gaps = fold.querySelector("p");
  fold.firstChild.append(note("The darker area is out of the radars' reach."), note("New Zealand's radars look every 7½ minutes, but MetService shares a free picture only about once an hour, and it gets here 15 minutes later. For the very latest, open its site and choose the rain radar."));
  C.box.append(how, latest, card, fold, T.RADAR_BY());

  let sets = {}, at = null, playing = !matchMedia("(prefers-reduced-motion: reduce)").matches, G = null, worker = null, asks = 0, job = null, t2 = null, tFree = null, raf = 0, was = 0, rest = 0, held = false, J = null, plain = false;
  const EMPTY = () => ({ list: [], pics: new Map(), moves: new Map(), listed: 0, done: false, fault: "", every: 0, asOf: 0, ground: null, most: new Float64Array(64), levels: null, old: 0, asked: null, quiet: false });
  const setOf = () => { const k = C.view, s = sets[k] = sets[k] || EMPTY(); s.used = Date.now(); for (const x of Object.keys(sets).filter(x => x !== k).sort((x, y) => sets[y].used - sets[x].used).slice(1)) { drop(sets[x]); delete sets[x]; } return s; };
  const free = p => { if (G) { G.free(p.tex); G.free(p.tex2); } p.tex = p.tex2 = null; };
  function drop(s) { [...s.pics.values(), ...s.moves.values()].forEach(free); s.pics.clear(); s.moves.clear(); }
  const reals = s => s.list.filter(p => p.real), newest = s => { const r = reals(s); return r[r.length - 1]; }, minute = () => Math.floor(now() / 60) * 60;

  // How far the rain can be carried on from the last picture: null, or { from, by: its movement, step: how many seconds that is for }
  function goesOn(s) {
    const r = reals(s), z = r[r.length - 1], y = r[r.length - 2], m = y && s.moves.get(y.k + ">" + z.k);
    return z && y && m && m.on && s.pics.has(z.k) && now() - z.t < 0.75 * GOES_ON ? { from: z, by: m, step: z.t - y.t } : null;
  }
  // From when to when there is something to show; and how new the newest real one is: a dry one that keeps coming is as new as it came last
  function span(s) {
    const l = s.list; if (!l.length) return null;
    const z = newest(s), e = l[l.length - 1], on = goesOn(s), p = z && s.pics.get(z.k), upTo = !z ? l[0].t : p && p.dry ? Math.max(z.t, s.asOf) : z.t;
    return { a: l[0].t, b: Math.max(e.t, upTo, e === z && on ? Math.min(minute() + AHEAD, z.t + GOES_ON) : 0), upTo, dry: !!p && p.dry };
  }

  // The rain at the time t
  function draw(s, t) {
    if (!G || G.lost()) return;
    const l = s.list, g = s.ground, L = s.levels;
    if (!g || !l.some(p => s.pics.has(p.k))) { G.draw(false, null); return; }
    const x = lo => (lo + 180) / 360 * g.N, y = la => (1 - Math.asinh(Math.tan(la * Math.PI / 180)) / Math.PI) / 2 * g.N, [w, so, e, n] = T.VIEWS[C.view].box, frame = [(x(w) - g.x) / g.w, (y(n) - g.y) / g.h, (x(e) - x(w)) / g.w, (y(so) - y(n)) / g.h];
    let i = -1; while (i + 1 < l.length && l[i + 1].t <= t) i++;
    const a = l[i], b = l[i + 1], on = a && !b && t > a.t ? goesOn(s) : null, tex = (p, k = "tex") => p[k];
    if (on) { const p = s.pics.get(on.from.k), late = t - on.from.t; G.draw(true, tex(p), p.tex2 || p.tex, on.by.tex2, late / on.step, Math.max(0, Math.min(0.8, (late - 900) / 3600)), frame, L); return; }
    const m = a && b && s.moves.get(a.k + ">" + b.k);
    if (m && s.pics.has(a.k) && s.pics.has(b.k)) { G.draw(false, tex(s.pics.get(a.k)), tex(s.pics.get(b.k)), m.tex, (t - a.t) / (b.t - a.t), 0, frame, L); return; }
    // Not all here yet: the nearest there is, as it is
    const p = s.pics.get(l.filter(p => s.pics.has(p.k)).sort((p, q) => Math.abs(p.t - t) - Math.abs(q.t - t))[0].k); G.draw(false, p.tex, p.tex, still(), 0, 0, frame, L);
  }
  let stillness = null; const still = () => stillness = stillness || G.movement(new Float32Array(8), 2, 2);
  // Where one colour ends and the next begins. The radars' own steps may be few: then half-way between two of those that are there, or an edge
  // would run to and fro along one that lies just on it
  function levels(s) {
    const all = s.most.reduce((x, y, i) => i > 6 ? x + y : x, 0), there = []; s.most.forEach((n, z) => { if (z > 6 && n > all * 0.002) there.push(z); });
    if (!all || there.length > 26) return Float32Array.from(STEPS, x => x.z);
    return Float32Array.from(STEPS, ({ z }) => { const up = there.find(x => x >= z), low = there.filter(x => x < z).pop() || 0; return up === undefined ? Math.max(z, low + 1) : (low + up) / 2; });
  }

  function paint() {
    const s = setOf(), S = span(s), t = S ? Math.max(S.a, Math.min(S.b, at === null ? now() : at)) : 0, n = S ? s.list.filter(p => !s.pics.has(p.k)).length : 0, some = s.pics.size > 0, z = newest(s);
    draw(s, t);
    C.playing(playing); C.slide.disabled = C.play.disabled = !S || S.b <= S.a;
    if (S) {
      if (C.slide.min !== String(S.a)) C.slide.min = S.a; if (C.slide.max !== String(S.b)) C.slide.max = S.b; if (document.activeElement !== C.slide || !held) C.slide.value = Math.round(t);
      const real = s.list.find(p => p.real && Math.abs(p.t - t) < 100), later = t > now() + 90, m = marks(s, S), is = !some ? "" : real || t > z.t && t <= S.upTo ? "radar picture" : later ? "prediction" : "filled in";
      if (m !== line.dataset.m) { line.dataset.m = m; lay(s, S); }
      txt(C.label, !some ? "–" : Math.abs(t - now()) < 90 && !real ? "Now" : clockAt(real ? real.t : Math.round(t / 300) * 300)); txt(kind, is); cls(kind, later ? "later" : ""); if (C.slide.getAttribute("aria-valuetext") !== C.label.textContent + ", " + is) C.slide.setAttribute("aria-valuetext", C.label.textContent + ", " + is); hid(tag, !(some && later));
    } else { txt(C.label, "–"); txt(kind, ""); hid(tag, true); }
    const text = !T.online() && !some ? T.offline("The radar needs the internet.") : s.fault && !some ? s.fault + ". Trying again in a minute." : !some ? "Loading…" :
      !T.online() ? "You are offline. The newest is from " + ago(now() - S.upTo) + "." : s.old && now() - s.old > 600 && !s.fault ? "From " + ago(now() - s.old) + ". Getting the newest…" : now() - S.upTo > 6300 && s.done ? "No newer picture since " + said(S.upTo) : n && !s.done ? "Loading " + n + " more…" : s.fault ? s.fault : S.dry ? "No rain on the radar at " + clockAt(S.upTo) : "";
    txt(C.say, text); hid(C.say, !text);
  }
  const marks = (s, S) => [S.a, S.b, Math.floor(now() / 60), ...s.list.map(p => p.k + (s.pics.has(p.k) ? "+" : ""))].join();
  // Under the slider: a dot for each real picture, a line for now, and what is still to come in another colour
  function lay(s, S) {
    const f = t => Math.max(0, Math.min(1, (t - S.a) / (S.b - S.a || 1))), left = t => `calc(15px + ${f(t).toFixed(4)} * (100% - 30px))`, n = now(), to = [];
    for (const p of reals(s)) { const i = document.createElement("i"); i.style.left = left(p.t); if (!s.pics.has(p.k)) i.className = "no"; to.push(i); }
    if (S.b > n + 300) { const b = document.createElement("b"); b.textContent = "now"; b.style.left = left(n); to.push(b); }
    line.lastChild.replaceChildren(...to); line.style.setProperty("--now", left(n));
    const e = Math.round(s.every / 60), own = !s.list.some(p => !p.real), some = goesOn(s);
    txt(how, "The dots are real radar pictures" + (e >= 10 && reals(s).length > 1 ? ", about " + (e >= 55 && e <= 65 ? "an hour" : e + " minutes") + " apart here" : "") + ". Tap the map to stop or play it.");
    txt(gaps, "Between the pictures Tropo moves the rain with the forecast's wind at cloud height. " + (!own ? "Everything after now is Rainbow Weather's prediction, up to four hours of it." :
      some ? "After the last picture it moves the rain on for up to an hour. That is a guess: it is good for a front, but showers can form or fade." : ""));
  }

  function beat(ts) {
    raf = 0; if (T.live() !== "rad" || plain) return;
    if (ts - was < 28) { raf = requestAnimationFrame(beat); return; }           // (thirty a second are smooth: rain goes a dot in each)
    const s = setOf(), S = span(s), dt = Math.min(100, ts - was) / 1000; was = ts;
    if (!playing || held || !S || !s.done || S.b <= S.a) return;
    if (rest > ts) { raf = requestAnimationFrame(beat); return; }
    let t = at === null ? Math.max(S.a, Math.min(S.b, now())) : at;
    if (t >= S.b) t = S.a; else if ((t += dt * RATE) >= S.b) { t = S.b; rest = ts + HOLD; }
    at = t; paint(); raf = requestAnimationFrame(beat);
  }
  const go_ = () => { if (!raf) { was = performance.now(); raf = requestAnimationFrame(beat); } };

  // --- What comes from the worker ---
  function hear({ data: m }) {
    if (m.old !== undefined) { back(m); return; }
    if (!job || m.n !== job.n) return;
    const s = job.s; if (sets[job.view] !== s) return;
    put(s, m);
    if (m.fault && m.code === "odd") { give(); return; }
    // A prediction of which too little came, less than Tropo's own goes: then that is shown
    if (m.done) { const a = s.list.filter(p => !p.real), has = a.filter(p => s.pics.has(p.k)), e = has[has.length - 1]; if (has.length < a.length) s.list = s.list.filter(p => p.real || e && e.t >= now() + AHEAD && has.includes(p)); }
    if (m.fault) s.fault = m.fault; if (m.done || m.fault) { s.done = m.done || s.pics.size > 0; if (m.done && !m.fault) s.old = 0; job = null; if (!m.fault) s.fault = ""; if (J && J.rainbow.on && T.live() === "rad") keyView(); go_(); }
    if (T.live() === "rad") paint();
  }
  // What there was of a view the last time, straight away: { list }, each { pic } and { move }, and { end }. The newest is fetched meanwhile
  const olds = {};
  function back(m) {
    const o = olds[m.old]; if (!o) return; const s = o.s;
    if (sets[m.old] === s && !s.listed) put(s, m); else if (m.end === undefined) return;
    if (m.end !== undefined) { delete olds[m.old]; if (m.end && sets[m.old] === s && s.pics.size) { s.done = true; s.old = m.end; } o.done(); if (T.live() === "rad") { paint(); go_(); } }
  }
  const before = () => { const v = C.view, s = setOf(); if (s.asked || s.pics.size) return s.asked || Promise.resolve(); return s.asked = new Promise(done => { olds[v] = { s, done }; worker.postMessage({ kept: Object.assign({ name: v, box: T.VIEWS[v].box }, FINE[v]) }); setTimeout(done, 2500); }); };
  function put(s, m) {
    if (m.now) { const p = s.pics.get(m.now[0]); if (p && m.now[0] !== m.now[1]) { s.pics.delete(m.now[0]); s.pics.set(m.now[1], p); s.list = s.list.map(q => q.k === m.now[0] ? Object.assign({}, q, { k: m.now[1] }) : q); } }      // (it has been there for longer: another name)
    else if (m.list) {
      s.list = m.list; s.every = m.every; s.asOf = m.asOf; s.ground = m.ground; const has = new Set(m.list.map(p => p.k));
      for (const [k, p] of s.pics) if (!has.has(k)) { free(p); s.pics.delete(k); p.most.forEach((n, i) => { s.most[i] -= n; }); }
      for (const [k, p] of s.moves) if (k.split(">").some(x => !has.has(x))) { free(p); s.moves.delete(k); }
    } else if (m.pic) { if (s.pics.has(m.pic)) return; const p = { a: m.a, soft: m.soft, most: m.most, dry: !m.most.some((n, z) => z > 9 && n > 3) }; up(s, p); s.pics.set(m.pic, p); m.most.forEach((n, i) => { s.most[i] += n; }); s.levels = levels(s); }
    else if (m.move) { const p = { m: m.a, on: m.on, w: m.w, h: m.h, led: m.led }; free(s.moves.get(m.move) || {}); up(s, p); s.moves.set(m.move, p); }
    else if (m.ahead) { if (J) J.rainbow.say = m.ahead; keyCard(); }
  }
  // Into the graphics chip's memory (once more, too, when that was lost)
  function up(s, p) { if (!G) return; if (p.a) { p.tex = G.heights(p.a, s.ground.w, s.ground.h); p.tex2 = p.soft ? G.heights(p.soft.a, p.soft.w, p.soft.h) : null; } else { p.tex = G.movement(p.m, p.w, p.h); p.tex2 = p.on ? G.movement(p.on, p.w, p.h) : null; } }
  // This browser part isn't up to it: RainViewer's own pictures, then, as they are
  function give() { if (plain) return; plain = true; stop(true); C.box.replaceChildren(); T.plain(); }

  const helper = () => {
    if (!worker) { worker = new Worker("/rain-worker.js"); worker.onmessage = hear; worker.onerror = e => { if (!setOf().pics.size) give(); else job = null; e.preventDefault(); }; } };
  function begin() {
    helper();
    if (!G) {
      const el = document.createElement("canvas"); el.width = C.W; el.height = C.H; (C.map.querySelector(".rn-rain") || C.mid).replaceWith(el); el.className = "rn-rain"; C.mid = el; stillness = null;
      G = glass(el); if (!G) throw new Error("no WebGL2");
      for (const s of Object.values(sets)) for (const p of [...s.pics.values(), ...s.moves.values()]) up(s, p);
      el.addEventListener("webglcontextlost", e => e.preventDefault()); el.addEventListener("webglcontextrestored", () => { if (C.mid !== el) return; G.begin(); stillness = null; for (const s of Object.values(sets)) for (const p of [...s.pics.values(), ...s.moves.values()]) up(s, p); paint(); });
    }
  }
  // quiet: the page isn't looked at, so what costs calls of a key is left alone
  async function list(quiet) {
    const s = setOf(), v = C.view, me = job = { n: ++asks, s, view: v }; s.listed = Date.now(); s.done = s.done && s.pics.size > 0;
    try {
      J = await T.RADAR.list(); if (job !== me) return;
      if (!quiet) { C.cover(); keyCard(); }
      worker.postMessage({ n: me.n, host: J.host, frames: J.frames, ahead: !quiet && J.ahead || null, view: Object.assign({ name: v, box: T.VIEWS[v].box }, FINE[v]), have: { pics: [...s.pics.keys()], moves: [...s.moves].filter(([, p]) => p.led).map(([k]) => k) } });
    } catch (e) { if (job !== me) return; job = null; s.fault = e.message; paint(); }
  }
  const look = () => { clearTimeout(t2); if (T.live() !== "rad" || plain) return;
    const s = setOf(); C.moved(); if (T.online() && !job && Date.now() - s.listed > (s.fault || !s.done ? 60000 : s.quiet ? 0 : 240000)) { s.quiet = false; list(); } else if (!playing || !raf) paint();
    go_(); t2 = setTimeout(look, 5000); };
  const leave = () => { if (!job) return; job.s.listed = 0; job = null; if (worker) worker.postMessage({ n: ++asks }); };       // what is under way, for something else
  async function show(other) {
    if (other) { leave(); at = null; rest = 0; }
    if (!await C.lay() || plain) return;
    try { begin(); } catch (e) { give(); return; }
    paint(); go_(); await before(); if (T.live() === "rad") look();
  }
  // While Tropo is in front, on a Wi-Fi that costs nothing, the radar is kept up to date without being looked at: so it is all there when its page is opened
  async function warm() {
    if (!document.hidden && T.online() && T.free() && T.live() !== "rad" && !plain && !job && Date.now() - setOf().listed > 540000) { helper(); await before(); if (T.live() !== "rad" && !job) { setOf().quiet = true; list(true); } }
    setTimeout(warm, 30000);
  }
  setTimeout(warm, 15000);
  function stop(all) {
    leave(); clearTimeout(t2); clearTimeout(tFree); cancelAnimationFrame(raf); raf = 0;
    // (after a while only the graphics chip's memory is given back: the pictures themselves are little)
    const rest_ = () => { for (const s of Object.values(sets)) [...s.pics.values(), ...s.moves.values()].forEach(free); at = null; if (G) G.end(); G = null; };
    if (all) { for (const s of Object.values(sets)) drop(s); sets = {}; rest_(); if (worker) worker.terminate(); worker = null; } else tFree = setTimeout(rest_, 300000);
  }

  // --- Rainbow Weather's key ---
  const keyView = async () => { try { J.rainbow = (await api(KEY)).rainbow; keyCard(); } catch (e) { /* the next time */ } };
  function keyCard() {
    const r = J && J.rainbow; if (!r) return;
    hid(card, !r.can && !r.on); hid($("rn-form"), r.on || !r.can); hid($("rn-get"), r.on || !r.can); hid($("rn-out"), !r.on || !r.can);
    txt($("rn-say"), r.on ? r.say ? r.say + "." : "On. The map shows Rainbow Weather's prediction, up to four hours ahead." : "See rain up to four hours ahead, from Rainbow Weather, in place of Tropo's own guess. It needs a free key.");
    txt($("rn-note"), r.on ? "Used " + r.used.toLocaleString("en-NZ") + " of " + r.most.toLocaleString("en-NZ") + " free calls this month. Weather by Rainbow.ai." :
      "A free account is enough for about four looks a day. The key stays on this tablet.");
    cls($("rn-say"), r.on && r.say ? "warn" : "");
  }
  const save = async k => { try { J.rainbow = (await api(KEY, { body: { key: k } })).rainbow; $("rn-in").value = ""; keyCard(); setOf().listed = 0; look(); } catch (e) { txt($("rn-say"), e.message); cls($("rn-say"), "warn"); } };
  card.addEventListener("submit", e => { e.preventDefault(); const k = $("rn-in").value.trim(); if (k) save(k); });
  card.querySelector("#rn-out").onclick = () => save(""); card.querySelector("#rn-get").onclick = () => window.open("https://developer.rainbow.ai/signup/", "_blank", "noreferrer");

  // --- Under a finger ---
  C.play.onclick = C.map.onclick = () => { if (!span(setOf())) return; playing = !playing; held = false; rest = 0; paint(); go_(); };
  C.slide.addEventListener("input", () => { playing = false; held = true; at = Number(C.slide.value); paint(); });
  C.slide.addEventListener("change", () => { held = false; const p = reals(setOf()).find(p => Math.abs(p.t - at) < 240); if (p) at = p.t; paint(); });

  T.put("rad", { start() { clearTimeout(tFree); at = null; show(); }, stop() { stop(false); } });
  window.tropoRain = { state: () => { const s = sets[C.view]; return s ? { at, playing, done: s.done, pics: s.pics.size, moves: s.moves.size, list: s.list, every: s.every, fault: s.fault, old: s.old, span: span(s), plain } : { plain, pics: 0 }; }, to(t) { playing = false; at = t; paint(); } };
})();
