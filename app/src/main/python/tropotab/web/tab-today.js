// tab-today.js - Weather > Today: all of it for one place at a glance, each thing a button to the part that has more of it; under that the week hour by
// hour; and the air's pressure. The place is the whole tab's (tab-weather.js); the wind, the rain and the pressure are taken where you are when none
// was picked, and what is of the sea at the nearest place with tides. The forecasts are the tablet's (fields.py): three days back and seven ahead
"use strict";
(() => {
  const T = window.tabWeather, X = window.tropoField, { make, note, now, clockAt, hourAt, keyOf, dayText, Place } = T, { point, knots, kmh, KN, colourAt, inkOn } = X, say = window.tropoSea.say, H = 3600;
  let at = null, D = {}, J = {}, G = null, t = null, asking = false, id = "";

  const box = $("wx-today"), top = make(`<div class="card ty-top"><div class="hd"><b id="ty-name">–</b><button id="ty-other">Another place</button></div><p class="note" id="ty-where"></p><div class="ty-tiles"></div></div>`), tiles = top.lastChild;
  const days = make(`<div class="card ty-days"><h2>The week ahead</h2><div class="ty-week"><div class="ty-names"></div><div class="ty-roll"><div class="ty-rows"></div></div></div></div>`), names = days.querySelector(".ty-names"), roll = days.querySelector(".ty-roll"), rows = days.querySelector(".ty-rows");
  const press = make(`<div class="card" id="ty-press"><h2>Air pressure</h2><p id="ty-trend"></p><div class="ty-curve"></div><p class="note"></p></div>`), curve = press.querySelector(".ty-curve"), by = note("");
  box.append(top, Place.picker(top.querySelector("#ty-other")), days, press, by);

  // --- What a forecast says at a time: how much, between two hours; which way, of the nearer one -------------------------------------------------
  const x_ = (d, t) => (t - d.from) / H, val = (d, k, t) => { if (!d || !d[k]) return null; const x = x_(d, t), i = Math.floor(x), a = d[k][i], b = d[k][i + 1]; return a === undefined || a === null ? null : b === undefined || b === null ? a : a + (b - a) * (x - i); };
  const near = (d, k, t) => { if (!d || !d[k]) return null; const v = d[k][Math.round(x_(d, t))]; return v === undefined ? null : v; }, sum = (d, k, a, b) => { if (!d || !d[k]) return null; let s = 0, n = 0; for (let i = Math.floor(x_(d, a)) + 1; i <= x_(d, b); i++) if (d[k][i] !== null && d[k][i] !== undefined) { s += d[k][i]; n++; } return n ? s : null; };
  const most = (d, k, a, b) => { if (!d || !d[k]) return null; const l = d[k].slice(Math.max(0, Math.floor(x_(d, a))), Math.ceil(x_(d, b))).filter(v => v !== null); return l.length ? Math.max(...l) : null; };
  // The satellites' green nearest to a place; not when it is of long ago
  function greenAt(p) { if (!G || now() - G.day > 14 * 86400) return null; let best = null, far = 0.09; G.green.forEach((v, k) => { if (v === null) return; const i = k % G.nx, j = (k - i) / G.nx, y = G.box[3] - (G.box[3] - G.box[1]) * j / (G.ny - 1), x = G.box[0] + (G.box[2] - G.box[0]) * i / (G.nx - 1), d = (y - p.lat) ** 2 + ((x - p.lon) * 0.8) ** 2; if (d < far) { far = d; best = v; } }); return best; }
  // Which way the pressure goes: by the Met Office's words for so much in three hours
  function trend(t) { const a = val(D.air, "press", t - 3 * H), b = val(D.air, "press", t); if (a === null || b === null) return null; const d = b - a, n = Math.abs(d); return { d, words: n < 0.15 ? "Steady" : (d > 0 ? "Rising" : "Falling") + (n < 1.55 ? " slowly" : n < 3.55 ? "" : n < 6 ? " quickly" : " very rapidly") }; }

  // --- At a glance -----------------------------------------------------------------------------------------------------------------------
  const arrow = to => { const s = make("<svg class='ty-way' viewBox='-12 -12 24 24' aria-hidden='true'><path d='M-1.700 9V0H-6L0-10 6 0H1.700V9z'/></svg>"); s.firstChild.setAttribute("transform", "rotate(" + Math.round(to) + ")"); return s; };
  function tile(k, name, big, lines, to, does, pic) {
    let e = tiles.querySelector(`[data-t=${k}]`); if (!e) { e = make("<button class='ty'><small></small><b></b><span></span></button>"); e.dataset.t = k; tiles.append(e); }
    const key = [big, to === null ? "" : Math.round(to / 5), ...lines].join("|"); e.onclick = does; if (e.dataset.k === key) return; e.dataset.k = key;
    e.children[0].textContent = name; e.children[1].replaceChildren(...(pic ? [pic] : to === null ? [] : [arrow(to)]), document.createTextNode(big)); e.children[2].replaceChildren(...lines.filter(Boolean).map(l => { const s = document.createElement("i"); s.textContent = l; return s; }));
  }
  const cap = s => s.charAt(0).toUpperCase() + s.slice(1);
  const sea = l => () => { window.tropoSea.choose(l); T.pick("sea"); };
  function glance() {
    const n = now(), a = D.air, s = D.sea, no = k => J[k] && J[k].error && !D[k] ? J[k].error : !T.online() && !D[k] ? "Not on the internet" : "…";
    const w = val(a, "speed", n), way = near(a, "way", n), g = val(a, "gust", n);
    tile("wind", "Wind", w === null ? "–" : w < 2 ? "Calm" : knots(w), w === null ? [no("air")] : [w < 2 ? "" : "from the " + point(way), g === null ? "" : "gusts " + knots(Math.max(g, w))], w === null || w < 2 ? null : way + 180, () => T.pick("wind"));
    const h = val(s, "swell", n), hw = near(s, "swell_way", n), e = val(s, "every", n), c = val(s, "chop", n);
    tile("swell", "Swell", h === null ? "–" : say.metres(h), h === null ? [no("sea")] : [(e === null ? "" : "every " + say.seconds(e) + ", ") + (hw === null ? "" : "from the " + point(hw)), c === null ? "" : "chop " + say.metres(c)], h === null || h < 0.1 || hw === null ? null : hw + 180, sea("swell"));
    const v = val(s, "current", n), vw = near(s, "current_way", n);
    tile("current", "Current", v === null ? "–" : v < 0.1 ? "None" : knots(v), v === null ? [no("sea")] : [v < 0.1 || vw === null ? "" : "to the " + point(vw), "tide included"], v === null || v < 0.1 ? null : vw, sea("current"));
    const l = Tides.turns(at.i, n - 14 * H, n + 26 * H), k = l.findIndex(x => x.t > n), next = l.slice(k, k + 2), kind = T.kindText(T.tideKind(n));
    tile("tide", "Tide", next[0].high ? "Rising" : "Falling", [...next.map(x => (x.high ? "High " : "Low ") + clockAt(x.t) + ", " + x.m.toFixed(1) + "\u00a0m"), kind.split(",")[0]], next[0].high ? 0 : 180, () => T.pick("tide"));
    const c_ = val(s, "warm", n), gr = greenAt(at), stir = most(s, "swell", n - 72 * H, n), wet = sum(a, "rain", n - 72 * H, n);
    const mud = [stir !== null && stir >= 2 ? "swell to " + say.metres(stir) : "", wet !== null && wet >= 25 ? Math.round(wet) + "\u00a0mm of rain" : ""].filter(Boolean).join(", ");
    tile("water", "Water", c_ === null ? "–" : c_.toFixed(1) + "\u00a0°C", [c_ === null ? no("sea") : "", gr === null ? "" : cap(say.clearness(gr)), gr === null ? "" : "algae: " + say.algae(gr).split(",")[0], mud && "murkier inshore: " + mud], null, sea(gr === null ? "warm" : "algae"));
    const r = sum(a, "rain", n, n + H), cl = val(a, "cloud", n), wetAt = a && a.rain ? a.rain.findIndex((v, i) => v >= 0.2 && a.from + i * H > n + H) : -1, dryAt = a && a.rain && r >= 0.1 ? a.rain.findIndex((v, i) => v !== null && v < 0.1 && a.from + i * H > n + H) : -1;
    tile("rain", "Rain and cloud", r === null ? "–" : r < 0.1 ? "Dry" : r.toFixed(1) + "\u00a0mm/h", r === null ? [no("air")] : ["cloud " + Math.round(cl) + "\u00a0%", r >= 0.1 ? dryAt < 0 ? "" : "until about " + hour(a.from + dryAt * H) : wetAt < 0 ? "no rain in sight" : "rain from " + hour(a.from + (wetAt - 1) * H)], null, () => T.pick("rain"));
    const p = val(a, "press", n), tr = trend(n);
    tile("press", "Air pressure", p === null ? "–" : Math.round(p) + "\u00a0hPa", p === null ? [no("air")] : tr ? [tr.words.toLowerCase(), (tr.d < 0 ? "−" : "+") + Math.abs(tr.d).toFixed(1) + " in 3 h"] : [], null, () => scrollToEl(press));
    const day = keyOf(n), sk = T.skyOn(day, at), m = T.moonOn(day), up = n < sk.rise, dark = n > sk.set, to = up || dark ? T.skyOn(keyOf(n + (up ? 0 : 86400)), at) : sk;
    tile("sun", "Sun", up || dark ? "Rises " + clockAt(to.rise) : "Sets " + clockAt(sk.set), up || dark ? ["first light " + clockAt(to.dawn), "sets " + clockAt(to.set)] : ["rose " + clockAt(sk.rise), "last light " + clockAt(sk.dusk)], null, () => T.pick("tide"));
    const ph = SunMoon.phases(n, n + 31 * 86400).find(q => q.k % 2 === 0);
    tile("moon", "Moon", m.name, [Math.round(100 * m.lit) + "\u00a0% lit", ph ? (ph.k ? "full " : "new ") + dayText(keyOf(ph.t)).replace(",", "").toLowerCase().replace(/^(\w{3}) (\d+) (\w)/, (_, a, b, c) => cap(a) + " " + b + " " + c.toUpperCase()) : ""], null, () => T.pick("tide"), T.moonPicture(m.gone, 20));
  }
  const hour = t => { const k = keyOf(t), d = keyOf(now()); return hourAt(t) + (k === d ? "" : k === keyOf(now() + 86400) ? " tomorrow" : " " + T.week(t)); };

  // --- The week, every three hours ------------------------------------------------------------------------------------------------------------
  const WIDE = 42, TIDE = 84;
  const ROWS = [["wind", "Wind", "knots"], ["gust", "Gusts", "knots"], ["swell", "Swell", "m"], ["every", "Interval", "s"], ["chop", "Chop", "m"], ["current", "Current", "knots"], ["rain", "Rain", "mm"], ["cloud", "Cloud", "%"], ["press", "Pressure", "hPa"], ["temp", "Air", "°C"], ["warm", "Water", "°C"]];
  function week() {
    const n = now(), a = D.air, s = D.sea; if (!a && !s) { hid(days, true); return; } hid(days, false);
    const cols = []; let t0 = Math.floor(n / H) * H; const h24 = t => Number(new Intl.DateTimeFormat("en-GB", { timeZone: "Pacific/Auckland", hour: "2-digit", hourCycle: "h23" }).format(t * 1000)); while (h24(t0) % 3) t0 -= H;
    const end = Math.max(a ? a.from + (a.press || a.speed || []).length * H : 0, s ? s.from + (s.swell || s.current || []).length * H : 0); for (let t = t0; t < end - 2 * H && cols.length < 60; t += 3 * H) cols.push(t);
    const k = [t0, at.i, a && a.at, s && s.at].join(); if (days.dataset.k === k) return; const kept = roll.scrollLeft; days.dataset.k = k;
    const night = {}; for (const d of new Set(cols.map(keyOf))) night[d] = T.skyOn(d, at); const dark = t => { const q = night[keyOf(t)]; return t + 1.5 * H < q.rise || t + 1.5 * H > q.set; };
    const line = cls => { const e = make("<div></div>"); e.className = "ty-line " + cls; e.style.width = cols.length * WIDE + "px"; return e; }, cell = (text, bg, ink, to) => { const c = make("<span></span>"); if (to !== null && to !== undefined) c.append(arrow(to)); c.append(text); if (bg) { c.style.background = bg; c.style.color = ink; } return c; };
    const out = [], left = [], dayLine = line("ty-d"), hours = line("ty-h"); let i0 = 0;
    cols.forEach((t, i) => { if (i + 1 === cols.length || keyOf(cols[i + 1]) !== keyOf(t)) { const e = make("<b></b>"), n_ = i + 1 - i0; e.textContent = n_ > 2 ? dayText(keyOf(t)).replace(",", "") : n_ > 1 ? T.week(t) : ""; e.style.width = n_ * WIDE + "px"; dayLine.append(e); i0 = i + 1; } hours.append(cell(hourAt(t).replace(" ", "\u200a"))); });
    out.push(dayLine, hours); left.push(make("<span class='ty-d'></span>"), make("<span class='ty-h'></span>"));
    const wash = (f, top) => [colourAt(X.STEPS, f / top), inkOn(X.STEPS, f / top)], blue = v => v < 0.1 ? [null] : [`rgba(66, 150, 224, ${Math.min(0.95, 0.25 + v / 8).toFixed(2)})`, "#fff"], grey = v => [`rgba(190, 202, 210, ${(v / 100 * 0.55).toFixed(2)})`, v > 70 ? "#0c1216" : "#e6eee9"];
    const make_ = { wind: t => { const v = val(a, "speed", t), d = near(a, "way", t); return v === null ? null : cell(String(Math.round(v / KN)), ...wash(v, 120), v < 2 ? null : d + 180); }, gust: t => { const v = val(a, "gust", t); return v === null ? null : cell(String(Math.round(v / KN)), ...wash(v, 120)); },
      swell: t => { const v = val(s, "swell", t), d = near(s, "swell_way", t); return v === null ? null : cell(v.toFixed(1), ...wash(v, 6), d === null ? null : d + 180); }, every: t => { const v = val(s, "every", t); return v === null ? null : cell(String(Math.round(v))); },
      chop: t => { const v = val(s, "chop", t); return v === null ? null : cell(v.toFixed(1), ...wash(v, 3)); }, current: t => { const v = val(s, "current", t), d = near(s, "current_way", t); return v === null ? null : cell((v / KN).toFixed(1), ...wash(v, 3 * KN), d); },
      rain: t => { const v = sum(a, "rain", t, t + 3 * H); return v === null ? null : cell(v < 0.1 ? "" : v < 10 ? v.toFixed(1) : String(Math.round(v)), ...blue(v)); }, cloud: t => { const v = val(a, "cloud", t + 1.5 * H); return v === null ? null : cell(String(Math.round(v)), ...grey(v)); },
      press: t => { const v = val(a, "press", t); return v === null ? null : cell(String(Math.round(v))); }, temp: t => { const v = val(a, "temp", t); return v === null ? null : cell(String(Math.round(v))); }, warm: t => { const v = val(s, "warm", t); return v === null ? null : cell(v.toFixed(1)); } };
    for (const [id, name, unit] of ROWS) { const l = cols.map(t => make_[id](t)); if (!l.some(Boolean)) continue; const e = line("ty-" + id); l.forEach((c, i) => { c = c || cell("–"); if (dark(cols[i])) c.classList.add("dark"); e.append(c); }); out.push(e); const q = make("<span><b></b><small></small></span>"); q.children[0].textContent = name; q.children[1].textContent = unit; left.push(q); }
    // The tide, as a curve through all of it, with its highs and lows
    const W = cols.length * WIDE, from = cols[0], to = from + cols.length * 3 * H, x = t => (t - from) / (to - from) * W, l = Tides.turns(at.i, from - 14 * H, to + 14 * H), up = Math.max(...l.map(q => q.m)), low = Math.min(...l.map(q => q.m)), y = m => 22 + (up - m) / (up - low) * (TIDE - 44); let d = "", svg = "";
    for (let t = from, i = 1; t <= to; t += 1200) { while (l[i].t < t) i++; d += (d ? "L" : "M") + x(t).toFixed(1) + " " + y(Tides.between(l[i - 1], l[i], t)).toFixed(1); }
    // (a time beside the line of now, not under it)
    const off = v => Math.abs(v - x(n)) < 24 ? x(n) + (v < x(n) ? -24 : 24) : v;
    for (const q of l) if (q.t > from + 2 * H && q.t < to - 2 * H) svg += `<text x="${off(x(q.t)).toFixed(1)}" y="${(y(q.m) + (q.high ? -7 : 15)).toFixed(1)}">${clockAt(q.t).replace(/ ([ap])m/, "\u200a$1")}</text>`;
    const e = line("ty-tide"); e.innerHTML = `<svg width="${W}" height="${TIDE}" viewBox="0 0 ${W} ${TIDE}"><path class="w" d="${d}L${W} ${TIDE}L0 ${TIDE}Z"/><path class="l" d="${d}"/>${svg}</svg>`; out.push(e); const q = make("<span class='ty-tide'><b>Tide</b><small></small></span>"); q.children[1].textContent = low.toFixed(1) + " to " + up.toFixed(1) + " m"; left.push(q);
    const mark = make("<i class='ty-now'></i>"); mark.style.left = x(n).toFixed(1) + "px"; e.append(mark); hours.children[0].classList.add("here");
    names.replaceChildren(...left); rows.replaceChildren(...out); roll.scrollLeft = kept;
  }

  // --- The air's pressure, from a day ago to four days on ------------------------------------------------------------------------------------------
  let spot = null;
  function pressure() {
    const n = now(), a = D.air, tr = trend(n); hid(press, !a || !a.press); if (!a || !a.press) return;
    const p = val(a, "press", n), later = val(a, "press", n + 24 * H), k = S && S.bridge && S.bridge.reading;
    txt($("ty-trend"), Math.round(p) + " hPa. " + (tr ? tr.words + (tr.words === "Steady" ? "." : ": " + Math.abs(tr.d).toFixed(1) + " in the last 3 hours.") : "") + (later === null ? "" : " " + Math.round(later) + " by this time tomorrow."));
    const L = 40, Hi = 170, T_ = 26, B = 24, wide = Math.max(280, curve.clientWidth || 545), from = n - 24 * H, to = Math.min(n + 96 * H, a.from + (a.press.length - 1) * H), x = t => L + (t - from) / (to - from) * (wide - L - 8), l = a.press.map((v, i) => [a.from + i * H, v]).filter(([t, v]) => v !== null && t >= from - H && t <= to + H);
    const up = Math.ceil((Math.max(...l.map(q => q[1])) + 1) / 5) * 5, low = Math.floor((Math.min(...l.map(q => q[1])) - 1) / 5) * 5, y = v => T_ + (up - v) / (up - low) * (Hi - T_ - B); let s = `<svg viewBox="0 0 ${wide} ${Hi}" role="img" aria-label="The air pressure from a day ago to four days on">`;
    for (let v = low; v <= up; v += up - low > 25 ? 10 : 5) s += `<line class="g" x1="${L}" x2="${wide - 8}" y1="${y(v)}" y2="${y(v)}"/><text class="x" x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${v}</text>`;
    for (let t = Math.ceil(from / H) * H; t < to; t += H) if (keyOf(t) !== keyOf(t - H)) s += `<line class="g" x1="${x(t)}" x2="${x(t)}" y1="${T_}" y2="${Hi - B}"/>` + (x(t) + 20 < wide - 8 ? `<text class="x" x="${x(t) + 5}" y="${Hi - 8}">${T.week(t + H)}</text>` : "");
    const d = l.filter(([t]) => t >= from && t <= to).map(([t, v], i) => (i ? "L" : "M") + x(t).toFixed(1) + " " + y(v).toFixed(1)).join(""), t = spot === null ? n : spot, v = val(a, "press", t), o = Math.min(wide - 70, Math.max(L + 60, x(t)));
    s += `<path class="l" d="${d}"/><line class="n" x1="${x(t)}" x2="${x(t)}" y1="18" y2="${Hi - B}"/><circle class="n" cx="${x(t)}" cy="${y(v)}" r="5.500"/><text class="h" x="${o}" y="12" text-anchor="middle">${spot === null ? "Now" : dayText(keyOf(t)).split(",")[0] + " " + hourAt(Math.round(t / H) * H)}, ${Math.round(v)} hPa</text></svg>`;
    curve.innerHTML = s;
    curve.onpointerdown = curve.onpointermove = e => { if (e.type === "pointermove" && !e.buttons && e.pointerType !== "mouse") return; const r = curve.getBoundingClientRect(), q = from + ((e.clientX - r.left) / r.width * wide - L) / (wide - L - 8) * (to - from); if (q > from && q < to) { spot = q; pressure(); } };
    curve.onpointerup = curve.onpointerleave = curve.onpointercancel = () => { if (spot !== null) { spot = null; pressure(); } };
    txt(press.querySelector(".note"), "At sea level, by the forecast. " + (k && k.press_hpa ? "The Kestrel measures " + Math.round(k.press_hpa) + " hPa, at its own height. " : "") + "Many anglers find that fish feed while it falls ahead of a front, and go quiet once it has passed and it climbs. Whether they feel it in the swim bladder is argued about: 10 hPa is no more than 10 cm of water.");
  }

  function paint() {
    if (!Tides.ready || T.live() !== "today") return;
    at = Place.now(); const k = [at.i, at.at.lat.toFixed(2), at.at.lon.toFixed(2)].join(); if (k !== id) { id = k; D = {}; J = {}; days.dataset.k = ""; }
    txt($("ty-name"), at.you ? "Where you are" : at.name);
    const old = D.air ? now() - D.air.at : 0;
    txt($("ty-where"), (at.you ? "The tides and the sea are " + at.name + "'s, " + Math.max(1, Math.round(at.km)) + " km away." : at.mine ? "The place you picked, for the whole tab." : "No GPS position yet, so this is Whitianga's.") +
      (!T.online() && !D.air ? " " + T.offline("The forecast comes once it is.") : !T.online() && old > 5400 ? " Not on the internet: the forecast is from " + ago(old) + "." : J.air && J.air.error && !D.air ? " " + J.air.error + ". Trying again in a while." : ""));
    glance(); week(); pressure();
    const day = G && dayText(keyOf(G.day)), seen = greenAt(at) === null ? "" : /^\w+$/.test(day) ? " " + day.toLowerCase() : " on " + day; if (by.dataset.k !== seen) { by.dataset.k = seen; by.replaceChildren("Forecasts, not measurements. ", T.link("Weather data by Open-Meteo.com", "https://open-meteo.com/"), " (", T.link("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/"), "): the air by the European weather centre's model, the sea by Météo-France's and others. How clear the water is follows from the algae that ",
      T.link("NOAA CoastWatch", "https://coastwatch.noaa.gov/"), "'s satellites saw" + seen + ", in open water. The tides, the sun and the moon are worked out on the tablet. Not for navigation."); }
  }
  async function look() {
    clearTimeout(t); if (T.live() !== "today") return;
    if (!asking) {
      asking = true;
      try { await Place.load(); paint(); } catch (e) { txt($("ty-where"), "The tides didn't load: " + e.message); }
      const was = id, ask = async (kind, p) => { try { const j = await T.api(`/api/tab/weather/place?kind=${kind}&lat=${p.lat.toFixed(4)}&lon=${p.lon.toFixed(4)}`); if (id === was) { J[kind] = j; if (j.data) D[kind] = j.data; } } catch (e) { if (id === was) J[kind] = { error: e.message }; } };
      if (Tides.ready && at) { await Promise.all([ask("air", at.at), ask("sea", at)]); paint(); await green(); paint(); }
      asking = false; if (was !== id) { look(); return; }
    }
    clearTimeout(t); t = setTimeout(look, Object.values(J).some(j => j.busy) ? 1200 : 20000);
  }
  // The satellites' map that has the place on it
  let gAt = "";
  async function green() {
    const k = ["n", "i", "z"].find(k => { const [w, s, e, n] = T.VIEWS[k].box; return at.lon > w && at.lon < e && at.lat > s && at.lat < n; }); if (!k) { G = null; return; }
    try { const j = await T.api("/api/tab/weather/algae?map=" + k), v = k + j.maps[k]; J.green = { busy: j.busy }; if (j.maps[k] && gAt !== v) { const r = await fetch(`/tab/map/algae-${k}.json?at=${j.maps[k]}`); if (r.ok) { G = await r.json(); gAt = v; } } } catch (e) { /* it isn't missed much */ }
  }
  Place.heard(() => { if (T.live() === "today") { paint(); look(); } });
  addEventListener("resize", () => { if (T.live() === "today" && at) { days.dataset.k = ""; paint(); } });
  T.put("today", { start: look, stop() { clearTimeout(t); spot = null; } });
  window.tropoToday = { state: () => ({ at, D, J, green: at && greenAt(at), busy: asking }), paint };
})();
