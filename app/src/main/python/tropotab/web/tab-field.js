// tab-field.js - a map of something that is forecast at so many places, hour by hour: a colour for how much of it there is, and arrows for which
// way it goes, from now to five days on. The wind (web/tab-wind.js) and the sea (web/tab-sea.js) are both this, each with its own layers.
//
// The forecasts are the tablet's (fields.py has them, and keeps them): so many places across and down each map. What lies between them is
// worked out here, in place and in time, so that the map is smooth and goes smoothly through the days. How much there is goes from place to
// place by itself, apart from the way it goes: where two winds meet, the mean of the two would be no wind at all. What is read off a place is of
// the finest map there is of it, whichever is shown.
"use strict";
(() => {
  const T = window.tabWeather, { make, note, now, hourAt, keyOf, dayText } = T, KM = { n: 20, i: 40, z: 100 };
  const RATE = 4 * 3600, HOLD = 1500, N = 600, rgb = c => [0, 2, 4].map(i => parseInt(c.substr(i, 2), 16));        // seconds of weather in a second; how long it rests at the end
  // The wind's colours, which the sea's go by too: blue is little, yellow is to be thought about, red is a gale
  const STEPS = [[0, "24384d"], [0.083, "2b6496"], [0.167, "2f97a8"], [0.242, "48b478"], [0.308, "cfd84c"], [0.383, "f8b830"], [0.458, "f1812d"], [0.542, "dc3a30"], [0.65, "b52468"], [0.767, "8c2ca8"], [1, "ecd0ff"]];
  const WARM = [[0, "20357c"], [0.2, "2f6fc0"], [0.4, "3fb3c4"], [0.55, "8fd08a"], [0.7, "f0d553"], [0.85, "f08a32"], [1, "c8322b"]], GREEN = [[0, "1b2f73"], [0.25, "2a6cb0"], [0.45, "2fa9a5"], [0.6, "4cb457"], [0.75, "b9cf3e"], [0.88, "d98f2b"], [1, "8e3b1f"]];
  const table = steps => { const lut = new Uint32Array(N + 1), b = new Uint8ClampedArray(lut.buffer); for (let i = 0; i <= N; i++) { const v = i / N, k = Math.max(1, steps.findIndex(s => s[0] >= v)), [a, c] = steps[k - 1], [z, d] = steps[k], f = (v - a) / (z - a), p = rgb(c), q = rgb(d);
    for (let j = 0; j < 3; j++) b[4 * i + j] = p[j] + (q[j] - p[j]) * f; b[4 * i + 3] = 255; } return lut; };

  // --- A forecast -----------------------------------------------------------------------------------------------------------------------
  // Between places: a smooth curve through them, and at the edges through the last one twice. [four places, how much of each]
  const between = (x, n) => { const i = Math.max(0, Math.min(n - 2, Math.floor(x))), f = Math.max(0, Math.min(1, x - i)), g = 1 - f;
    return [Math.max(0, i - 1), i, i + 1, Math.min(n - 1, i + 2), -0.5 * f * g * g, 1 + f * f * (1.5 * f - 2.5), f * (0.5 + f * (2 - 1.5 * f)), -0.5 * f * f * g]; };
  const take = (A, nx, X, Y) => { let v = 0; for (let j = 0; j < 4; j++) { const o = Y[j] * nx; v += Y[j + 4] * (A[o + X[0]] * X[4] + A[o + X[1]] * X[5] + A[o + X[2]] * X[6] + A[o + X[3]] * X[7]); } return v; };
  // The order in which the places with nothing (land, on a map of the sea) are filled from those beside them, so that the coast has no edge: [[place, ...from]]
  function gaps(row, nx, ny) {
    const has = row.map(v => v !== null), out = []; let left = has.filter(v => !v).length; if (left === row.length) return null;
    while (left) { const done = []; for (let k = 0; k < has.length; k++) if (!has[k]) { const x = k % nx, y = (k - x) / nx, from = []; for (let j = -1; j < 2; j++) for (let i = -1; i < 2; i++) if (x + i >= 0 && x + i < nx && y + j >= 0 && y + j < ny && has[k + i + j * nx]) from.push(k + i + j * nx);
        if (from.length) done.push([k, ...from]); } for (const d of done) { has[d[0]] = true; out.push(d); left--; } }
    return out;
  }
  function forecast(j) {
    const { nx, ny, box } = j, n = nx * ny, from = j.from || j.day, all = {}, made = {};
    if (j.green) all.green = { step: 1, H: 1, rows: [j.green], by: 1 }; for (const [k, w] of Object.entries(j.what || {})) all[k] = { step: w.step, H: w.rows.length, rows: w.rows, by: w.by };
    // Its numbers, all the hours one after another; log: their logarithm, for what goes from little to a hundred times as much
    const array = (k, log) => { const id = k + (log ? "/log" : ""); if (made[id]) return made[id]; const w = all[k], A = new Float32Array(n * w.H), fill = gaps(w.rows[0], nx, ny) || [];
      for (let h = 0, o = 0; h < w.H; h++, o += n) { for (let i = 0; i < n; i++) { const v = (w.rows[h][i] || 0) / w.by; A[o + i] = log ? Math.log10(Math.max(1e-3, v)) : v; } for (const [k_, ...of] of fill) { let s = 0; for (const f of of) s += A[o + f]; A[o + k_] = s / of.length; } }
      return made[id] = A; };
    // Which way, as the two parts of an arrow that is as long as there is much of it: to the east and to the north. to: it says where it goes to, not where it comes from
    const arrows = (k, much, to) => { const id = "way " + k; if (made[id]) return made[id]; const w = all[k], S = array(much), U = new Float32Array(n * w.H), V = new Float32Array(n * w.H), fill = gaps(w.rows[0], nx, ny) || [], f = to ? 1 : -1;
      for (let h = 0, o = 0; h < w.H; h++, o += n) { for (let i = 0; i < n; i++) { const a = (w.rows[h][i] || 0) * Math.PI / 180, m = Math.max(0.02, S[o + i]); U[o + i] = f * Math.sin(a) * m; V[o + i] = f * Math.cos(a) * m; }
        for (const [k_, ...of] of fill) { let u = 0, v = 0; for (const q of of) { u += U[o + q]; v += V[o + q]; } U[o + k_] = u / of.length; V[o + k_] = v / of.length; } }
      return made[id] = { U, V }; };
    const at = {};                                                     // [when, the numbers of all the places then], by what
    const then = (id, A, w, t) => { let a = at[id]; if (!a) a = at[id] = { t: null, v: new Float32Array(n) }; if (a.t === t) return a.v; a.t = t; const x = Math.max(0, Math.min(w.H - 1, (t - from) / 3600 / w.step)), h = Math.min(Math.max(0, w.H - 2), Math.floor(x)), f = x - h, p = h * n, q = w.H > 1 ? p + n : p;
      for (let i = 0; i < n; i++) a.v[i] = A[p + i] + (A[q + i] - A[p + i]) * f; return a.v; };
    const F = { at: j.at, box, nx, ny, from, to: j.day ? Infinity : from + 3600 * Math.max(...Object.values(all).map(w => (w.H - 1) * w.step)), has: k => !!all[k],
      much: (k, t, log) => then(k + (log ? "/log" : ""), array(k, log), all[k], t), way: (k, much, to, t) => { const { U, V } = arrows(k, much, to); return [then(k + "/u", U, all[k], t), then(k + "/v", V, all[k], t)]; },
      x: lo => between((lo - box[0]) / (box[2] - box[0]) * (nx - 1), nx), y: la => between((box[3] - la) / (box[3] - box[1]) * (ny - 1), ny), in: p => p.lon >= box[0] - 0.05 && p.lon <= box[2] + 0.05 && p.lat >= box[1] - 0.05 && p.lat <= box[3] + 0.05,
      // Read off a place: how much (null, there is none of that), and where it goes to in degrees
      read: (k, p, t) => !all[k] ? null : Math.max(0, take(F.much(k, t), nx, F.x(p.lon), F.y(p.lat))), goes: (k, much, to, p, t) => { if (!all[k] || !all[much]) return null; const [U, V] = F.way(k, much, to, t), X = F.x(p.lon), Y = F.y(p.lat); return (Math.atan2(take(U, nx, X, Y), take(V, nx, X, Y)) * 180 / Math.PI + 360) % 360; } };
    return F;
  }

  // Words that both maps have
  const { point, called } = T, KN = 1.852;
  const knots = v => { const k = v / KN; return (k < 3 && k > 0 ? k.toFixed(1).replace(/\.0$/, "") : Math.round(k)) + "\u00a0knot" + (k.toFixed(1) === "1.0" ? "" : "s"); }, kmh = v => Math.round(v) + "\u00a0km/h";
  // --- The page of one ------------------------------------------------------------------------------------------------------------------
  // o: { kind: its part of the tab; base: chart()'s colours, cut: the land lies over the colours; layers: [{ id, name, of: which of fields.py's kinds, what, log, way, much, to, min, top,
  // steps: its colours by how far between those, legend: [[unit, [[how much, what is written there], ...]], ...] (one above the bar, one under it), most: how much has the longest arrow, calm: how little has none, still: it is one picture, of a day }],
  // ready(): a promise, of what home() needs; home(): the place that is read off when none was tapped, { lat, lon, name }, or null; read(get, layer, p, t): { what, small, v: for the mark on the legend, to: degrees or null }; how(layer): the line under it, about(layer, J, km): [what stands in the fold], by(layer): who it is from; more: what stands under the line with the layer moreFor }
  function page(o) {
    const C = T.chart(o.kind, Object.assign({ merc: true, slide: "Time" }, o.base, { tall: Object.assign({ n: 0.55, i: 0.55, z: 0.55 }, o.base.tall) }), () => show(true)), map = C.map, many = o.layers.length > 2;
    const seg = make("<div class='seg3'></div>"), line = make("<div class='rn-line wn-line'><div class='rn-marks' aria-hidden='true'></div></div>"), when = make("<div class='rn-when'><small></small></div>"), pin = make("<div class='wn-pin' hidden></div>"),
      key = make("<div class='wn-key'><span></span><div></div><span></span><i><u hidden></u></i><span></span><div></div></div>"),
      read = make("<div class='wn-at'><svg viewBox='-16 -16 32 32' aria-hidden='true'><circle r='15.5'/><path d='M-1.700 10V0H-6L0-10.500 6 0H1.700V10z'/></svg><p><small></small><b></b><small></small></p><button hidden aria-label='Remove the pin'>✕</button></div>");
    const saved = "wx." + o.kind + ".way", luts = new Map(o.layers.map(l => [l, table(l.steps)]));
    let Y = o.layers.find(l => l.id === T.kept(saved)) || o.layers[0], at = null, playing = false, held = false, was = 0, rest = 0, raf = 0, t2 = null, tFree = null, J = {}, fault = {}, asking = false, F = {}, L = null, picked = null;
    for (const l of o.layers) { const b = make("<button></button>"); b.dataset.w = l.id; b.textContent = l.name; b.onclick = () => { Y = l; T.keep(saved, l.id); playing = false; marks(); words(); paint(); look(); }; seg.append(b); }
    if (many) { seg.classList.add("sky-w", "many"); map.after(seg); } else read.append(seg);
    C.slide.replaceWith(line); line.prepend(C.slide); C.label.replaceWith(when); when.prepend(C.label); C.bar.after(key, read); C.me.before(pin);
    const how = note(""), by = note(""), fold = T.about("About this map"); C.box.append(how); if (o.more) C.box.append(o.more); C.box.append(fold, by);
    // The colours have a canvas of their own, of a dot for every four of the screen's each way: the browser makes it as large as the map, and smooth
    const field = document.createElement("canvas"), dots_ = field.getContext("2d"); C.under.after(field);
    for (const c of [field, C.mid]) c.addEventListener("contextrestored", () => { L = null; if (T.live() === o.kind) paint(); });       // (the chip's memory was lost)
    const colour = v => { const b = new Uint8Array(luts.get(Y).buffer, 4 * Math.round(part(v) * N), 3); return `rgb(${b[0]}, ${b[1]}, ${b[2]})`; };
    // How far along its colours so much is, 0 to 1
    const lo = l => l.log ? Math.log10(l.min) : l.min || 0, hi = l => l.log ? Math.log10(l.top) : l.top, part = v => Math.max(0, Math.min(1, ((Y.log ? Math.log10(Math.max(1e-3, v)) : v) - lo(Y)) / (hi(Y) - lo(Y))));
    function marks() {
      for (const b of seg.children) b.classList.toggle("on", b.dataset.w === Y.id);
      const [u1, up, , bar, u2, low] = key.children, [a, b] = Y.legend, ticks = (el, l) => el.replaceChildren(...(l ? l[1] : []).map(([v, s]) => { const e = make("<span></span>"), x = part(v); e.textContent = s; e.style.left = 100 * x + "%"; e.className = x < 0.02 ? "a" : x > 0.97 ? "z" : ""; return e; }));
      txt(u1, a[0]); ticks(up, a); txt(u2, b ? b[0] : ""); ticks(low, b); hid(u2, !b); hid(low, !b); bar.style.background = `linear-gradient(90deg, ${Y.steps.map(([v, c]) => "#" + c + " " + (100 * v).toFixed(1) + "%").join(", ")})`;
      hid(C.play, !!Y.still); line.style.visibility = Y.still ? "hidden" : "";
    }

    const file = k => F[Y.of + "-" + k], span = f => { const a = Math.floor(now() / 60) * 60; return f && Y.still ? { a: f.from, b: f.from } : f && a < f.to ? { a, b: f.to } : null; };
    const timeOf = S => Math.max(S.a, Math.min(S.b, at === null ? S.a : at));
    const finest = (of, p) => ["n", "i", "z"].map(k => F[of + "-" + k]).find(f => f && f.in(p) && now() < f.to) || null;

    // What stays the same from one moment to the next, for the size and the map there are now: where its dots and its arrows are in the forecast
    function lay(f) {
      const { W, H, view } = C, k = [f.at, W, H, view, Y.of].join();
      if (L && L.k === k) return L;
      const [w0, s0, e0, n0] = T.VIEWS[view].box, top = T.mercY(n0), low = T.mercY(s0), lon = x => w0 + (e0 - w0) * x / W, lat = y => Math.atan(Math.sinh((top + (low - top) * y / H) * Math.PI / 180)) * 180 / Math.PI;
      const w = field.width = Math.round(W / 4), h = field.height = Math.round(H / 4), px = W / Math.max(1, map.clientWidth), nx = Math.round(W / 42 / px), ny = Math.round(H / 37 / px), arrows = [], cols = [], rows = [];
      for (let i = 0; i < w; i++) cols.push(f.x(lon((i + 0.5) * W / w))); for (let j = 0; j < h; j++) rows.push(f.y(lat((j + 0.5) * H / h)));
      for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {                    // (every other row half a step on; none under a town's name, or on the land where that lies over it)
        const x = (i + (j % 2 ? 0.75 : 0.25)) * W / nx, y = (j + 0.5) * H / ny, r = 9 * px;
        if (!C.boxes.some(([a, b, c, d]) => x > a - r && x < c + r && y > b - r && y < d + r) && !(o.base.cut && T.onLand({ lat: lat(y), lon: lon(x) }))) arrows.push([x, y, f.x(lon(x)), f.y(lat(y))]); }
      const im = dots_.createImageData(w, h);
      return L = { k, w, h, im, is: "", arrow: arrow(px), dots: new Uint32Array(im.data.buffer), cols, rows, row: new Float32Array(f.nx), arrows, px, lon, lat };
    }
    // The arrows, drawn once, twice as large as they are shown: one for each strength, longer for a stronger one, and a dot for as good as none.
    // All point to the right: a map's worth of them is then only laid down, turned, which the graphics chip does in one go
    const LONG = 12;
    function arrow(px) {
      const c = document.createElement("canvas"), S = c.height = Math.ceil(72 * px); c.width = S * (LONG + 1); const m = c.getContext("2d"), z = 2 * px;
      m.lineJoin = "round"; m.strokeStyle = "#0a1014c0"; m.lineWidth = 2.4 * z; m.fillStyle = "#fff";
      for (let i = 0; i <= LONG; i++) {
        m.setTransform(1, 0, 0, 1, (i + 0.5) * S, S / 2); m.beginPath();
        if (!i) m.arc(0, 0, 3 * z, 0, 7);
        else { const v = (i - 1) / (LONG - 1), l = (6.5 + 8.5 * v) * z, g = (0.8 + 0.7 * v) * z, q = l - 7.5 * z, e = 4.2 * z; for (const [x, y] of [[-l, g], [q, g], [q, e], [l, 0], [q, -e], [q, -g], [-l, -g]]) m.lineTo(x, y); m.closePath(); }
        m.stroke(); m.fill();
      }
      return { c, S };
    }
    function draw(f, t) {
      const m = C.mid.getContext("2d");
      if (!f || !f.has(Y.what)) { if (L) { L = null; field.width = field.width; m.clearRect(0, 0, C.W, C.H); } return; }
      if (!(C.W > 3 && C.H > 3)) return;                                              // (the map has no size yet: it is drawn once it has)
      const me = C.mine && !C.me.hidden ? C.mine : null, l_ = lay(f), is = [t, Y.id, me].join();
      if (l_.is === is) return;
      l_.is = is;
      const { w, h, im, dots, cols, rows, row, arrows, px } = l_, nx = f.nx, A = f.much(Y.what, t, Y.log), lut = luts.get(Y), a0 = lo(Y), by_ = N / (hi(Y) - a0);
      for (let j = 0, o_ = 0; j < h; j++) {
        const R = rows[j], a = R[0] * nx, b = R[1] * nx, d = R[2] * nx, e = R[3] * nx;
        for (let i = 0; i < nx; i++) row[i] = A[a + i] * R[4] + A[b + i] * R[5] + A[d + i] * R[6] + A[e + i] * R[7];
        for (let i = 0; i < w; i++, o_++) { const X = cols[i], v = (row[X[0]] * X[4] + row[X[1]] * X[5] + row[X[2]] * X[6] + row[X[3]] * X[7] - a0) * by_ + 0.5 | 0; dots[o_] = lut[v < 0 ? 0 : v > N ? N : v]; }
      }
      dots_.putImageData(im, 0, 0);
      m.setTransform(1, 0, 0, 1, 0, 0); m.clearRect(0, 0, C.W, C.H);
      if (!Y.way || !f.has(Y.way)) return;
      const { c, S } = l_.arrow, [U, V] = f.way(Y.way, Y.much || Y.what, Y.to, t), B = f.much(Y.much || Y.what, t);
      for (const [X, Z, i, j] of arrows) {
        if (me && X > me[0] - 9 * px && X < me[2] + 9 * px && Z > me[1] - 7 * px && Z < me[3] + 7 * px) continue;
        const u = take(U, nx, i, j), v = -take(V, nx, i, j), r = Math.hypot(u, v) || 1, s = take(B, nx, i, j);
        m.setTransform(u / r, v / r, -v / r, u / r, X, Z); m.drawImage(c, S * (s < Y.calm ? 0 : 1 + Math.round(Math.min(1, s / Y.most) * (LONG - 1))), 0, S, S, -S / 4, -S / 4, S / 2, S / 2);
      }
      m.setTransform(1, 0, 0, 1, 0, 0);
    }

    // What is read off: where the map was tapped, else at home
    function reading(t) {
      const p = picked && picked.you ? Object.assign({ name: "Where you are" }, T.spot() || o.home()) : picked || o.home(), [svg, text, off] = read.children, [name, what, small] = text.children, mark = key.querySelector("u"), xy = picked && !picked.you && C.on(picked), get = of => p && finest(of, p);
      hid(pin, !xy); if (xy) { pin.style.left = 100 * xy[0] + "%"; pin.style.top = 100 * xy[1] + "%"; }
      hid(off, !picked); const r = p && o.read(get, Y, p, t) || null;
      txt(name, r ? picked && !picked.you ? called(picked) : p.name : ""); txt(what, r ? r.what : span(file(C.view)) ? "Tap the map to see it there" : ""); txt(small, r ? r.small || "" : "");
      const some = !!r && r.v !== undefined && r.v !== null; svg.style.display = some && r.to !== null && r.to !== undefined ? "" : "none"; hid(mark, !some); if (!some) return;
      svg.firstChild.style.fill = colour(r.v); if (r.to !== null && r.to !== undefined) svg.lastChild.setAttribute("transform", "rotate(" + Math.round(r.to) + ")"); mark.style.left = 100 * part(r.v) + "%";
    }
    function paint() {
      const f = file(C.view), S = span(f), t = S ? timeOf(S) : 0, hour = Math.round(t / 3600) * 3600, is = at === null || !S || t - S.a < 60, shown = is ? t : Math.min(S.b, Math.max(S.a, hour));
      draw(S ? f : null, t);
      C.playing(playing); C.slide.disabled = C.play.disabled = !S; if (!many) hid(seg, !!f && o.layers.some(l => !f.has(l.what)));
      if (S && Y.still) { txt(C.label, dayText(keyOf(f.from)).replace(",", "")); txt(when.lastChild, "by satellite"); reading(f.from); }
      else if (S) {
        if (C.slide.min !== String(S.a)) C.slide.min = S.a; if (C.slide.max !== String(S.b)) C.slide.max = S.b; if (!held) C.slide.value = Math.round(t);
        txt(C.label, is ? "Now" : hourAt(hour)); txt(when.lastChild, is ? "" : dayText(keyOf(hour)).replace(",", ""));
        const say = C.label.textContent + " " + when.lastChild.textContent; if (C.slide.getAttribute("aria-valuetext") !== say) C.slide.setAttribute("aria-valuetext", say);
        days(S); reading(shown);
      } else { txt(C.label, "–"); txt(when.lastChild, ""); reading(now()); }
      const text = says(f, S); txt(C.say, text); hid(C.say, !text);
    }
    // What there is to say over the map, when all isn't as it should be
    function says(f, S) {
      const j = J[Y.of], why = j && j.error || fault[Y.of], busy = j && j.busy;
      if (S && !f.has(Y.what)) return "There is no forecast for this right now";
      if (!S) return !T.online() ? T.offline(f ? "The saved forecast is out of date." : "The forecast needs the internet.") : why && !busy ? why + ". Trying again soon." : "Loading…";
      const old = now() - f.at;
      return !T.online() && old > 5400 && !Y.still ? "You are offline. This forecast is from " + ago(old) + "." : why && old > 8 * 3600 ? why + ". This is from " + ago(old) + "." : "";
    }
    // Under the slider: where one day ends and the next begins, and which they are
    function days(S) {
      const k = [Math.floor(S.a / 600), S.b, line.clientWidth].join(); if (line.dataset.m === k) return; line.dataset.m = k;
      const left = t => `calc(15px + ${((t - S.a) / (S.b - S.a)).toFixed(4)} * (100% - 30px))`, wide = (line.clientWidth - 30) / (S.b - S.a), to = [], cuts = [S.a];
      for (let t = Math.ceil(S.a / 3600) * 3600; t < S.b; t += 3600) if (keyOf(t) !== keyOf(t - 3600)) cuts.push(t); cuts.push(S.b);
      cuts.slice(1).forEach((z, i) => { const a = cuts[i], name = i ? T.week(a + 1800) : "Today";
        if (i) { const e = document.createElement("i"); e.style.left = left(a); to.push(e); }
        if ((z - a) * wide > name.length * 8 + 6) { const e = document.createElement("b"); e.textContent = name; e.style.left = left((a + z) / 2); to.push(e); } });
      line.lastChild.replaceChildren(...to);
    }
    function words() {
      if (o.more) hid(o.more, o.moreFor !== Y.id);
      const f = file(C.view); txt(how, o.how(Y) + (f ? " Updated " + ago(now() - f.at) + "." : ""));
      const k = [J[Y.of] && J[Y.of].best, C.view, Y.id].join(); if (by.dataset.k === k) return; by.dataset.k = k; by.replaceChildren(...o.by(Y));
      const d = fold.firstChild; while (d.children.length > 1) d.lastChild.remove(); d.append(...o.about(Y, J[Y.of] || {}, KM[C.view]).map(s => note(s)));
    }

    function beat(ts) {
      raf = 0; if (T.live() !== o.kind || !playing || held) return;
      if (ts - was < 28) { raf = requestAnimationFrame(beat); return; }
      const S = span(file(C.view)), dt = Math.min(100, ts - was) / 1000; was = ts;
      if (!S) return;
      if (rest <= ts) { let t = timeOf(S); if (t >= S.b) t = S.a; else if ((t += dt * RATE) >= S.b) { t = S.b; rest = ts + HOLD; } at = t; paint(); }
      raf = requestAnimationFrame(beat);
    }
    const go_ = () => { if (!raf) { was = performance.now(); raf = requestAnimationFrame(beat); } };

    // --- Which maps the tablet has, and those that are needed here ---
    async function load(of, k) {
      const id = of + "-" + k, at_ = J[of].maps[k]; if (!at_ || F[id] && F[id].at === at_) return;
      const r = await fetch(`/tab/map/${id}.json?at=${at_}`); if (!r.ok) throw new Error("HTTP " + r.status);
      F[id] = forecast(await r.json());
    }
    const kinds = [...new Set(o.layers.map(l => l.of))];
    async function look() {
      clearTimeout(t2); if (T.live() !== o.kind) return;
      if (!asking) {
        const v = C.view, y = Y; asking = true;
        for (const of of [Y.of, ...kinds.filter(k => k !== Y.of)]) {               // (what is in sight first; the others for what is read off)
          try {
            J[of] = await T.api("/api/tab/weather/" + of + "?map=" + v); fault[of] = "";
            await load(of, v); if (T.live() === o.kind) { C.moved(); paint(); }
            for (const k of ["n", "i"]) { const p = picked && !picked.you ? picked : o.home(), [w, s, e, n] = T.VIEWS[k].box; if (p && p.lon > w && p.lon < e && p.lat > s && p.lat < n) { await load(of, k); break; } }
          } catch (e) { fault[of] = e.message; }
          if (v !== C.view || y !== Y) break;
        }
        asking = false; if (v !== C.view || y !== Y) { look(); return; }
      }
      if (T.live() !== o.kind) return;
      C.moved(); words(); if (!playing) paint();
      clearTimeout(t2); t2 = setTimeout(look, Object.values(J).some(j => j.busy) ? 1200 : 5000);
    }
    async function show(other) {
      if (other) L = null;
      marks(); words();
      if (o.ready) o.ready().then(() => { if (T.live() === o.kind) paint(); }, () => {});
      if (!await C.lay()) return;
      paint(); look(); if (playing) go_();
    }

    // --- Under a finger ---
    // The full hour that is nearest, or now, when that is nearer
    const full = t => { const h = Math.round(t / 3600) * 3600, n = now(); return h <= n || Math.abs(t - n) < Math.abs(h - t) ? null : h; };
    C.play.onclick = () => { if (!span(file(C.view)) || Y.still) return; playing = !playing; held = false; rest = 0; if (!playing && at !== null) at = full(at); paint(); if (playing) go_(); };
    C.slide.addEventListener("input", () => { playing = false; held = true; at = Number(C.slide.value); paint(); });
    C.slide.addEventListener("change", () => { held = false; at = full(Number(C.slide.value)); paint(); });
    map.dataset.sound = "tick";
    map.addEventListener("click", e => {
      const f = file(C.view), r = map.getBoundingClientRect(), x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height; if (!f || !L) return;
      const p = { lon: L.lon(x * C.W), lat: L.lat(y * C.H) }, me = C.on(T.spot()); picked = me && Math.hypot((me[0] - x) * r.width, (me[1] - y) * r.height) < 20 ? { you: true } : p; paint(); look();
    });
    read.children[2].onclick = () => { picked = null; paint(); };

    T.put(o.kind, {
      start() { clearTimeout(tFree); at = null; playing = false; show(); },
      stop() { clearTimeout(t2); cancelAnimationFrame(raf); raf = 0; tFree = setTimeout(() => { F = {}; picked = null; draw(null); }, 300000); },
    });
    return { layers: o.layers, state: () => ({ at, playing, layer: Y.id, maps: Object.keys(F), span: span(file(C.view)), busy: Object.values(J).some(j => j.busy), fault, picked, arrows: L ? L.arrows.map(([x, y]) => [x / C.W, y / C.H]) : [] }),
      to(t) { playing = false; at = t; paint(); }, choose(id, at_) { Y = o.layers.find(l => l.id === id) || Y; T.keep(saved, Y.id); if (at_ !== undefined) at = at_; }, paint };
  }
  // A colour of theirs, so far along, for elsewhere than on a map; and which writing can be read on it
  const mixed = (steps, x) => { const v = Math.max(0, Math.min(1, x)), k = Math.max(1, steps.findIndex(s => s[0] >= v)), [a, c] = steps[k - 1], [z, d] = steps[k], f = (v - a) / (z - a), p = rgb(c), q = rgb(d); return p.map((u, i) => Math.round(u + (q[i] - u) * f)); };
  const colourAt = (steps, x) => `rgb(${mixed(steps, x).join(", ")})`, light = rgb => { const [r, g, b] = rgb.map(v => (v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  // Black or white on a colour, whichever is read better: one of them always has 4.5 : 1. over: a colour that lets so much of a card through
  const inkFor = rgb => light(rgb) > 0.179 ? "#000" : "#fff", inkOn = (steps, x) => inkFor(mixed(steps, x)), over = (rgb, a) => [`rgba(${rgb}, ${a.toFixed(2)})`, inkFor(rgb.map((v, i) => v * a + [24, 33, 42][i] * (1 - a)))];
  window.tropoField = { page, STEPS, WARM, GREEN, point, knots, kmh, KN, colourAt, inkOn, over };
})();
