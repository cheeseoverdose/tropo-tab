// tab-wind.js - the wind (Weather > Wind): a colour for how strong it is, and arrows for which way it blows, from now to five days on.
//
// The forecast is the tablet's (weather.py has it of Open-Meteo, and keeps it): so many places across and down each map, hour by hour. What
// lies between them is worked out here, in place and in time, so the map is smooth and goes smoothly through the days. How strong it is
// goes from place to place by itself, apart from the way: where two winds meet, the mean of the two would be no wind at all.
// What is read off, where you are or where the map was tapped, is of the finest forecast there is of that place, whichever map is shown.
"use strict";
(() => {
  const T = window.tabWeather, { make, note, link, now, hourAt, keyOf, dayText } = T;
  // From how many km/h on, which colour. 37 are 20 knots, 46 are 25; a gale begins at 63, a storm at 89
  const STEPS = [[0, "24384d"], [10, "2b6496"], [20, "2f97a8"], [29, "48b478"], [37, "cfd84c"], [46, "f8b830"], [55, "f1812d"], [65, "dc3a30"], [78, "b52468"], [92, "8c2ca8"], [120, "ecd0ff"]];
  const TOP = 120, KN = 1.852, rgb = c => [0, 2, 4].map(i => parseInt(c.substr(i, 2), 16));
  const RATE = 4 * 3600, HOLD = 1500, ways = [["wind", "Wind"], ["gust", "Gusts"]];                 // seconds of weather in a second; how long it rests at the end
  const LUT = new Uint32Array(601);       // a colour for each fifth of a km/h
  { const b = new Uint8ClampedArray(LUT.buffer); for (let i = 0; i < LUT.length; i++) { const v = i / 5, k = Math.max(1, STEPS.findIndex(s => s[0] >= v)), [a, c] = STEPS[k - 1], [z, d] = STEPS[k], f = (v - a) / (z - a), p = rgb(c), q = rgb(d);
    for (let j = 0; j < 3; j++) b[4 * i + j] = p[j] + (q[j] - p[j]) * f; b[4 * i + 3] = 255; } }
  const colourOf = v => { const b = new Uint8Array(LUT.buffer, 4 * Math.round(Math.max(0, Math.min(TOP, v)) * 5), 3); return `rgb(${b[0]}, ${b[1]}, ${b[2]})`; };

  // --- A forecast -----------------------------------------------------------------------------------------------------------------------
  // Between places: a smooth curve through them, and at the edges through the last one twice. [four places, how much of each]
  const between = (x, n) => { const i = Math.max(0, Math.min(n - 2, Math.floor(x))), f = Math.max(0, Math.min(1, x - i)), g = 1 - f;
    return [Math.max(0, i - 1), i, i + 1, Math.min(n - 1, i + 2), -0.5 * f * g * g, 1 + f * f * (1.5 * f - 2.5), f * (0.5 + f * (2 - 1.5 * f)), -0.5 * f * f * g]; };
  function forecast(j) {
    const { nx, ny, box, from } = j, n = nx * ny, H = j.speed.length, all = () => new Float32Array(n * H), S = all(), U = all(), V = all(), G = j.gust ? all() : null;
    for (let h = 0, o = 0; h < H; h++) for (let k = 0; k < n; k++, o++) { const s = S[o] = j.speed[h][k] / 10, a = j.way[h][k] * Math.PI / 180, m = Math.max(0.1, s); U[o] = -Math.sin(a) * m; V[o] = -Math.cos(a) * m; if (G) G[o] = Math.max(s, j.gust[h][k] / 10); }
    const F = { at: j.at, box, nx, ny, from, to: from + 3600 * (H - 1), gusts: !!G, S: new Float32Array(n), U: new Float32Array(n), V: new Float32Array(n), G: new Float32Array(n), t: null,
      // All of its places at that time
      set(t) { if (F.t === t) return; F.t = t; const x = Math.max(0, Math.min(H - 1, (t - from) / 3600)), h = Math.min(H - 2, Math.floor(x)), f = x - h, a = h * n, b = a + n;
        for (const [to, of] of [[F.S, S], [F.U, U], [F.V, V], [F.G, G || S]]) for (let k = 0; k < n; k++) to[k] = of[a + k] + (of[b + k] - of[a + k]) * f; },
      x: lo => between((lo - box[0]) / (box[2] - box[0]) * (nx - 1), nx), y: la => between((box[3] - la) / (box[3] - box[1]) * (ny - 1), ny),
      has: p => p.lon >= box[0] && p.lon <= box[2] && p.lat >= box[1] && p.lat <= box[3] };
    return F;
  }
  const take = (A, nx, X, Y) => { let v = 0; for (let j = 0; j < 4; j++) { const o = Y[j] * nx; v += Y[j + 4] * (A[o + X[0]] * X[4] + A[o + X[1]] * X[5] + A[o + X[2]] * X[6] + A[o + X[3]] * X[7]); } return v; };
  function readAt(F, p, t) { F.set(t); const X = F.x(p.lon), Y = F.y(p.lat), of = A => take(A, F.nx, X, Y), s = Math.max(0, of(F.S)); return { s, g: F.gusts ? Math.max(s, of(F.G)) : null, from: (Math.atan2(of(F.U), of(F.V)) * 180 / Math.PI + 540) % 360 }; }

  // --- The page -------------------------------------------------------------------------------------------------------------------------
  const C = T.chart("wind", { merc: true, sea: "#24384d", land: "#24384d", line: "#f4f8fa", halo: "#0a1014b0", slide: "What time", tall: 0.55 }, () => show(true)), map = C.map;
  const seg = make("<div class='seg3'></div>"), line = make("<div class='rn-line wn-line'><div class='rn-marks' aria-hidden='true'></div></div>"), when = make("<div class='rn-when'><small></small></div>"), pin = make("<div class='wn-pin' hidden></div>"),
    key = make("<div class='wn-key'><span>km/h</span><div></div><span></span><i><u hidden></u></i><span>knots</span><div></div></div>"),
    read = make("<div class='wn-at'><svg viewBox='-16 -16 32 32' aria-hidden='true'><circle r='15.5'/><path d='M-1.700 10V0H-6L0-10.500 6 0H1.700V10z'/></svg><p><small></small><b></b><small></small></p><button hidden aria-label='Take the mark off the map'>✕</button></div>");
  let way = kept("way") || "wind", at = null, playing = false, held = false, was = 0, rest = 0, raf = 0, t2 = null, tFree = null, J = null, fault = "", asking = false, F = {}, L = null, picked = null;
  function kept(k) { return T.kept("wx.wind." + k); }
  for (const [k, name] of ways) { const b = make("<button></button>"); b.dataset.w = k; b.textContent = name; b.onclick = () => { way = k; T.keep("wx.wind.way", k); marks(); paint(); }; seg.append(b); }
  const marks = () => { for (const b of seg.children) b.classList.toggle("on", b.dataset.w === way); };
  read.append(seg); C.slide.replaceWith(line); line.prepend(C.slide); C.label.replaceWith(when); when.prepend(C.label); C.bar.after(key, read); C.me.before(pin);
  { const [, up, , bar, , low] = key.children, tick = (el, v, of) => { const s = make("<span></span>"); s.textContent = v; s.style.left = 100 * v * of / TOP + "%"; if (!v) s.className = "a"; el.append(s); };
    for (let v = 0; v < TOP; v += 20) tick(up, v, 1); for (let v = 0; v <= 60; v += 10) tick(low, v, KN);
    bar.style.background = `linear-gradient(90deg, ${STEPS.map(([v, c]) => "#" + c + " " + (100 * v / TOP).toFixed(1) + "%").join(", ")})`; }
  const how = note(""), by = note("");
  C.box.append(how, by);
  // The colours have a canvas of their own, of a dot for every four of the screen's each way: the browser makes it as large as the map, and smooth
  const field = document.createElement("canvas"), dots_ = field.getContext("2d"); C.under.after(field);
  for (const c of [field, C.mid]) c.addEventListener("contextrestored", () => { L = null; if (T.live() === "wind") paint(); });       // (the chip's memory was lost)

  // The finest forecast that has the place: the near map's before the island's before the country's
  const finest = p => ["n", "i", "z"].map(k => F[k]).find(f => f && f.has(p) && now() < f.to) || null;
  const span = f => { const a = Math.floor(now() / 60) * 60; return f && a < f.to ? { a, b: f.to } : null; };
  const timeOf = S => Math.max(S.a, Math.min(S.b, at === null ? S.a : at));

  // What stays the same from one moment to the next, for the size and the map there are now: where its dots and its arrows are in the forecast
  function lay(f) {
    const { W, H, view } = C, k = f.at + "," + W + "," + H + "," + view;
    if (L && L.k === k) return L;
    const [w0, s0, e0, n0] = T.VIEWS[view].box, top = T.mercY(n0), low = T.mercY(s0), lon = x => w0 + (e0 - w0) * x / W, lat = y => Math.atan(Math.sinh((top + (low - top) * y / H) * Math.PI / 180)) * 180 / Math.PI;
    const w = field.width = Math.round(W / 4), h = field.height = Math.round(H / 4);
    const px = W / Math.max(1, map.clientWidth), dx = 42 * px, dy = 37 * px, nx = Math.round(W / dx), ny = Math.round(H / dy), arrows = [], cols = [], rows = [];
    for (let i = 0; i < w; i++) cols.push(f.x(lon((i + 0.5) * W / w))); for (let j = 0; j < h; j++) rows.push(f.y(lat((j + 0.5) * H / h)));
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {                    // (every other row half a step on; none under a town's name)
      const x = (i + (j % 2 ? 0.75 : 0.25)) * W / nx, y = (j + 0.5) * H / ny, r = 9 * px;
      if (!C.boxes.some(([a, b, c, d]) => x > a - r && x < c + r && y > b - r && y < d + r)) arrows.push([x, y, f.x(lon(x)), f.y(lat(y))]); }
    const im = dots_.createImageData(w, h);
    return L = { k, w, h, im, is: "", arrow: arrow(px), dots: new Uint32Array(im.data.buffer), cols, rows, row: new Float32Array(f.nx), arrows, px, lon, lat };
  }
  // The arrows, drawn once, twice as large as they are shown: one for each strength, longer for a stronger wind, and a dot for as good as none.
  // All point to the right: a map's worth of them is then only laid down, turned, which the graphics chip does in one go
  const KINDS = 12;
  function arrow(px) {
    const c = document.createElement("canvas"), S = c.height = Math.ceil(72 * px); c.width = S * (KINDS + 1); const m = c.getContext("2d"), z = 2 * px;
    m.lineJoin = "round"; m.strokeStyle = "#0a1014c0"; m.lineWidth = 2.4 * z; m.fillStyle = "#fff";
    for (let i = 0; i <= KINDS; i++) {
      m.setTransform(1, 0, 0, 1, (i + 0.5) * S, S / 2); m.beginPath();
      if (!i) m.arc(0, 0, 3 * z, 0, 7);
      else { const v = (i - 1) / (KINDS - 1), l = (6.5 + 8.5 * v) * z, g = (0.8 + 0.7 * v) * z, q = l - 7.5 * z, e = 4.2 * z; for (const [x, y] of [[-l, g], [q, g], [q, e], [l, 0], [q, -e], [q, -g], [-l, -g]]) m.lineTo(x, y); m.closePath(); }
      m.stroke(); m.fill();
    }
    return { c, S };
  }
  function draw(f, t) {
    const m = C.mid.getContext("2d");
    if (!f) { if (L) { L = null; field.width = field.width; m.clearRect(0, 0, C.W, C.H); } return; }
    const me = C.mine && !C.me.hidden ? C.mine : null, l_ = lay(f), is = [t, way, me].join();
    if (l_.is === is) return;
    l_.is = is; f.set(t);
    const { w, h, im, dots, cols, rows, row, arrows, px } = l_, nx = f.nx, A = way === "gust" && f.gusts ? f.G : f.S, most = LUT.length - 1;
    for (let j = 0, o = 0; j < h; j++) {
      const Y = rows[j], a = Y[0] * nx, b = Y[1] * nx, d = Y[2] * nx, e = Y[3] * nx;
      for (let i = 0; i < nx; i++) row[i] = A[a + i] * Y[4] + A[b + i] * Y[5] + A[d + i] * Y[6] + A[e + i] * Y[7];
      for (let i = 0; i < w; i++, o++) { const X = cols[i], v = 5 * (row[X[0]] * X[4] + row[X[1]] * X[5] + row[X[2]] * X[6] + row[X[3]] * X[7]) + 0.5 | 0; dots[o] = LUT[v < 0 ? 0 : v > most ? most : v]; }
    }
    dots_.putImageData(im, 0, 0);
    m.setTransform(1, 0, 0, 1, 0, 0); m.clearRect(0, 0, C.W, C.H);
    const { c, S } = l_.arrow;
    for (const [X, Y, i, j] of arrows) {
      if (me && X > me[0] - 9 * px && X < me[2] + 9 * px && Y > me[1] - 7 * px && Y < me[3] + 7 * px) continue;
      const u = take(f.U, nx, i, j), v = -take(f.V, nx, i, j), r = Math.hypot(u, v) || 1, s = take(f.S, nx, i, j);
      m.setTransform(u / r, v / r, -v / r, u / r, X, Y); m.drawImage(c, S * (s < 2 ? 0 : 1 + Math.round(Math.min(1, s / 70) * (KINDS - 1))), 0, S, S, -S / 4, -S / 4, S / 2, S / 2);
    }
    m.setTransform(1, 0, 0, 1, 0, 0);
  }

  const POINTS = ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"], point = d => POINTS[Math.round(d / 45) % 8];
  const kmh = v => Math.round(v) + "\u00a0km/h", knots = v => Math.round(v / KN) + "\u00a0knots";
  // A place by the town that is nearest: "12 km north of Whitianga"
  function called(p) {
    const far = ([, la, lo]) => { const y = (p.lat - la) * 111.2, x = (p.lon - lo) * 111.2 * Math.cos(la * Math.PI / 180); return [Math.hypot(x, y), (Math.atan2(x, y) * 180 / Math.PI + 360) % 360]; };
    const near = T.towns().map(t => [t[0], ...far(t)]).sort((a, b) => a[1] - b[1])[0];
    return !near ? "Where you tapped" : near[1] < 2.5 ? near[0] : Math.round(near[1]) + " km " + point(near[2]) + " of " + near[0];
  }
  function reading(t) {
    const p = picked || T.spot(), f = p && finest(p), [svg, text, off] = read.children, [name, what, small] = text.children, mark = key.querySelector("u"), xy = picked && C.on(picked);
    hid(pin, !xy); if (xy) { pin.style.left = 100 * xy[0] + "%"; pin.style.top = 100 * xy[1] + "%"; }
    hid(off, !picked); svg.style.display = f ? "" : "none"; hid(mark, !f);
    if (!f) { txt(name, ""); txt(what, span(F[C.view]) ? "Tap the map to read the wind there" : ""); txt(small, ""); return; }
    const r = readAt(f, p, t), v = way === "gust" && r.g !== null ? r.g : r.s, calm = r.s < 2;
    txt(name, picked ? called(picked) : p.live ? "Where you are" : "Where you were last"); txt(what, calm ? "Calm" : kmh(r.s) + " from the " + point(r.from));
    txt(small, [calm ? "" : knots(r.s), r.g === null ? "" : "gusts " + kmh(r.g) + " (" + knots(r.g) + ")"].filter(Boolean).join(", "));
    svg.firstChild.style.fill = colourOf(v); svg.lastChild.setAttribute("transform", "rotate(" + Math.round(r.from + 180) + ")"); svg.lastChild.style.display = calm ? "none" : ""; mark.style.left = 100 * Math.min(1, v / TOP) + "%";
  }

  function paint() {
    const f = F[C.view], S = span(f), t = S ? timeOf(S) : 0, hour = Math.round(t / 3600) * 3600, is = at === null || !S || t - S.a < 60, shown = is ? t : Math.min(S.b, Math.max(S.a, hour));
    draw(S ? f : null, t);
    C.playing(playing); C.slide.disabled = C.play.disabled = !S; hid(seg, !!f && !f.gusts);
    if (S) {
      if (C.slide.min !== String(S.a)) C.slide.min = S.a; if (C.slide.max !== String(S.b)) C.slide.max = S.b; if (!held) C.slide.value = Math.round(t);
      txt(C.label, is ? "Now" : hourAt(hour)); txt(when.lastChild, is ? "" : dayText(keyOf(hour)).replace(",", ""));
      const say = C.label.textContent + " " + when.lastChild.textContent; if (C.slide.getAttribute("aria-valuetext") !== say) C.slide.setAttribute("aria-valuetext", say);
      days(S); reading(shown);
    } else { txt(C.label, "–"); txt(when.lastChild, ""); reading(now()); }
    const text = says(f, S); txt(C.say, text); hid(C.say, !text);
  }
  // What there is to say over the map, when all isn't as it should be
  function says(f, S) {
    const why = J && J.error || fault, busy = J && J.busy;
    if (!S) return !T.online() ? T.offline(f ? "The forecast that was here has run out." : "The wind needs it once: then five days of it stay here.") : why && !busy ? why + ". Trying again in a while." : "Fetching the forecast…";
    const old = now() - f.at;
    return !T.online() && old > 5400 ? "Not on the internet: this forecast is from " + ago(old) : why && old > 4 * 3600 ? why + ". This forecast is from " + ago(old) + "." : "";
  }
  // Under the slider: where one day ends and the next begins, and which they are
  function days(S) {
    const k = [Math.floor(S.a / 600), S.b, line.clientWidth].join(); if (line.dataset.m === k) return; line.dataset.m = k;
    const left = t => `calc(11px + ${((t - S.a) / (S.b - S.a)).toFixed(4)} * (100% - 22px))`, wide = (line.clientWidth - 22) / (S.b - S.a), to = [], cuts = [S.a];
    for (let t = Math.ceil(S.a / 3600) * 3600; t < S.b; t += 3600) if (keyOf(t) !== keyOf(t - 3600)) cuts.push(t); cuts.push(S.b);
    cuts.slice(1).forEach((z, i) => { const a = cuts[i], name = i ? T.week(a + 1800) : "Today";
      if (i) { const e = document.createElement("i"); e.style.left = left(a); to.push(e); }
      if ((z - a) * wide > name.length * 8 + 6) { const e = document.createElement("b"); e.textContent = name; e.style.left = left((a + z) / 2); to.push(e); } });
    line.lastChild.replaceChildren(...to);
  }
  function words(f) {
    txt(how, "The arrows point the way the wind blows, and a longer one is a stronger wind. It is a forecast for 10 metres above the ground, not a measurement: behind hills, in valleys, in bays and between islands the real wind can be quite different." +
      (f ? " Fetched " + ago(now() - f.at) + ", and kept for when there is no internet." : ""));
    const k = [J && J.best, C.view].join(); if (by.dataset.k === k) return; by.dataset.k = k;
    by.replaceChildren(link("Weather data by Open-Meteo.com", "https://open-meteo.com/"), " (", link("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/"), J && J.best ? "), the best of the weather services' models for here." : "), from the worldwide model of the European weather centre, ECMWF: new every six hours.",
      ` On this map it is taken every ${{ n: 17, i: 40, z: 100 }[C.view]} km or so, and worked out in between. Coast: LINZ (CC BY 4.0) and Natural Earth.`);
  }

  function beat(ts) {
    raf = 0; if (T.live() !== "wind" || !playing || held) return;
    if (ts - was < 28) { raf = requestAnimationFrame(beat); return; }
    const S = span(F[C.view]), dt = Math.min(100, ts - was) / 1000; was = ts;
    if (!S) return;
    if (rest <= ts) { let t = timeOf(S); if (t >= S.b) t = S.a; else if ((t += dt * RATE) >= S.b) { t = S.b; rest = ts + HOLD; } at = t; paint(); }
    raf = requestAnimationFrame(beat);
  }
  const go_ = () => { if (!raf) { was = performance.now(); raf = requestAnimationFrame(beat); } };

  // --- Which forecasts the tablet has, and those that are needed here ---
  async function load(k) {
    const at_ = J.maps[k]; if (!at_ || F[k] && F[k].at === at_) return;
    const r = await fetch(`/tab/wind/${k}.json?at=${at_}`); if (!r.ok) throw new Error("HTTP " + r.status);
    F[k] = forecast(await r.json());
  }
  async function look() {
    clearTimeout(t2); if (T.live() !== "wind") return;
    if (!asking) {
      const v = C.view; asking = true;
      try {
        J = await T.api("/api/tab/weather/wind?map=" + v); fault = "";
        await load(v); if (T.live() === "wind") { C.moved(); paint(); }
        for (const k of ["n", "i"]) { const p = picked || T.spot(), [w, s, e, n] = T.VIEWS[k].box; if (p && p.lon > w && p.lon < e && p.lat > s && p.lat < n) { await load(k); break; } }
      } catch (e) { fault = e.message; }
      asking = false; if (v !== C.view) { look(); return; }
    }
    if (T.live() !== "wind") return;
    C.moved(); words(F[C.view]); if (!playing) paint();
    clearTimeout(t2); t2 = setTimeout(look, J && J.busy ? 1200 : 5000);
  }
  async function show(other) {
    if (other) L = null;
    marks(); words(F[C.view]);
    if (!await C.lay()) return;
    paint(); look(); if (playing) go_();
  }

  // --- Under a finger ---
  // The full hour that is nearest, or now, when that is nearer
  const full = t => { const h = Math.round(t / 3600) * 3600, n = now(); return h <= n || Math.abs(t - n) < Math.abs(h - t) ? null : h; };
  C.play.onclick = () => { if (!span(F[C.view])) return; playing = !playing; held = false; rest = 0; if (!playing && at !== null) at = full(at); paint(); if (playing) go_(); };
  C.slide.addEventListener("input", () => { playing = false; held = true; at = Number(C.slide.value); paint(); });
  C.slide.addEventListener("change", () => { held = false; at = full(Number(C.slide.value)); paint(); });
  map.addEventListener("click", e => {
    const f = F[C.view], r = map.getBoundingClientRect(), x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height; if (!f || !L) return;
    const p = { lon: L.lon(x * C.W), lat: L.lat(y * C.H) }, me = C.on(T.spot()); picked = me && Math.hypot((me[0] - x) * r.width, (me[1] - y) * r.height) < 20 ? null : p; paint(); look();
  });
  read.children[2].onclick = () => { picked = null; paint(); };

  T.put("wind", {
    start() { clearTimeout(tFree); at = null; playing = false; show(); },
    stop() { clearTimeout(t2); cancelAnimationFrame(raf); raf = 0; tFree = setTimeout(() => { F = {}; picked = null; draw(null); }, 300000); },
  });
  window.tropoWind = { STEPS, state: () => ({ at, playing, maps: Object.keys(F), span: span(F[C.view]), busy: !!(J && J.busy), fault, picked, arrows: L ? L.arrows.map(([x, y]) => [x / C.W, y / C.H]) : [] }), to(t) { playing = false; at = t; paint(); }, read: (p, t) => { const f = finest(p); return f && readAt(f, p, t); }, paint };
})();
