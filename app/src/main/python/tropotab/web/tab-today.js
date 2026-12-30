// tab-today.js - Weather > Today and Weather > Tomorrow: all of it for one place at a glance, each thing a button to the part that has more of it. Under
// that Today has the week by three hours, and the air's pressure; Tomorrow has its own hours. The two are one page, which stands in whichever is open.
// The place is the whole tab's (tab-weather.js): where you are, one from its list, or any spot that is tapped on the map that a button here opens. The
// wind, the rain and the pressure are taken right there; the sea too, but at the nearest place with tides when that is on land. The forecasts are the
// tablet's (fields.py): three days back and seven ahead
"use strict";
(() => {
  const T = window.tabWeather, X = window.tropoField, { make, note, now, clockAt, sunAt, hourAt, keyOf, dayText, Place } = T, { point, knots, kmh, KN, colourAt, inkOn } = X, say = window.tropoSea.say, H = 3600;
  const PARTS = ["today", "next"], ours = () => PARTS.includes(T.live());
  let day = null, at = null, D = {}, J = {}, G = null, t = null, asking = false, id = "";              // day: 0, today; 1, tomorrow

  const top = make(`<div class="card ty-top"><div class="hd"><b id="ty-name">–</b><button id="ty-other">Change place</button><button id="ty-pick" aria-expanded="false">Choose on the map</button></div><p class="note" id="ty-where"></p><p class="note warn" id="ty-bad" hidden></p>
    <div class="ty-map" hidden><div id="ty-mapbox"></div><div class="btns"><button id="ty-here">Use my location</button><button id="ty-shut">Close the map</button></div></div><div class="ty-tiles"></div></div>`), tiles = top.lastChild, chart = top.querySelector(".ty-map"), bad = top.querySelector("#ty-bad");
  const days = make(`<div class="card ty-days"><h2>The week ahead</h2><div class="ty-week"><div class="ty-names"></div><div class="ty-roll"><div class="ty-rows"></div></div></div></div>`), names = days.querySelector(".ty-names"), roll = days.querySelector(".ty-roll"), rows = days.querySelector(".ty-rows");
  const press = make(`<div class="card" id="ty-press"><h2>Air pressure</h2><p id="ty-trend"></p><div class="ty-curve"></div><p class="note"></p></div>`), curve = press.querySelector(".ty-curve"), by = note("");
  const more = T.about("About this forecast", "The wind, the rain and the pressure come from the European weather centre's model, and the sea from Météo-France's and others. They are forecasts, not measurements.",
    "How clear the water is comes from the algae that satellites see in open water. Close in it is often murkier.", "The tides, the sun and the moon are worked out on the tablet, and work offline.");
  const places = Place.picker(top.querySelector("#ty-other"), () => map(false)); chart.before(places); $("wx-today").append(top, days, press, more, by);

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
  // (why there is none stands once, under the place's name)
  const no = k => D[k] ? "No forecast that far ahead" : J[k] && J[k].error || !T.online() ? "" : "Loading…";
  // (into: this page's tiles; or the Summary's, tab-front.js)
  function tile(k, name, big, lines, to, does, pic, under, into = tiles) {
    let e = into.querySelector(`[data-t=${k}]`); if (!e) { e = make("<button class='ty'><small></small><b></b><span></span></button>"); e.dataset.t = k; into.append(e); }
    const key = [big, to === null ? "" : Math.round(to / 5), ...lines, pic ? pic.outerHTML : "", under ? under.outerHTML : ""].join("|"); e.onclick = does; if (e.dataset.k === key) return; e.dataset.k = key;
    e.children[0].replaceChildren(T.icon(k === "sun" ? "sunset" : k), name); e.children[1].replaceChildren(...(pic ? [pic] : to === null ? [] : [arrow(to)]), document.createTextNode(big)); e.children[2].replaceChildren(...lines.filter(Boolean).map(l => { const s = document.createElement("i"); s.textContent = l; return s; })); if (e.children[3]) e.lastChild.remove(); if (under) e.append(under);
  }
  // The pressure from a day ago to two days on, small; the dot is now
  function trace(n) {
    const a = D.air, l = []; for (let t = n - 24 * H; t <= n + 48 * H; t += 3 * H) { const v = val(a, "press", t); if (v !== null) l.push([(t - n) / H, v]); } if (l.length < 6) return null;
    const v = l.map(q => q[1]), up = Math.max(...v), low = Math.min(...v), mid = (up + low) / 2, half = Math.max(4, (up - low) / 2), x = h => (4 + (h + 24) / 72 * 142).toFixed(1), y = v => (24 - (v - mid) / half * 18).toFixed(1);
    return make(`<svg class="ty-trace" viewBox="0 0 150 48" aria-hidden="true"><path d="${l.map(([h, v], i) => (i ? "L" : "M") + x(h) + " " + y(v)).join("")}"/><circle cx="${x(0)}" cy="${y(val(a, "press", n))}" r="3.500"/></svg>`);
  }
  const cap = s => s.charAt(0).toUpperCase() + s.slice(1);
  const sea = l => () => { window.tropoSea.choose(l); T.pick("sea"); };
  // What a place's forecasts have of a thing at a time: [how much, what else, which way it goes], or null. The Summary has these too
  const NOW = {
    wind({ air: a }, n) { const w = val(a, "speed", n), way = near(a, "way", n), g = val(a, "gust", n); return w === null ? null : [w < 2 ? "Calm" : knots(w), [w < 2 ? "" : "from the " + point(way), g === null ? "" : "gusts " + knots(Math.max(g, w))], w < 2 ? null : way + 180]; },
    swell({ sea: s }, n) { const h = val(s, "swell", n), hw = near(s, "swell_way", n), e = val(s, "every", n), c = val(s, "chop", n); return h === null ? null : [say.metres(h), [(e === null ? "" : "every " + say.seconds(e) + ", ") + (hw === null ? "" : "from the " + point(hw)), c === null ? "" : "chop " + say.metres(c)], h < 0.1 || hw === null ? null : hw + 180]; },
    rain({ air: a }, n) {
      const r = sum(a, "rain", n, n + H), cl = val(a, "cloud", n); if (r === null) return null;
      const wetAt = a.rain.findIndex((v, i) => v >= 0.2 && a.from + i * H > n + H), dryAt = r >= 0.1 ? a.rain.findIndex((v, i) => v !== null && v < 0.1 && a.from + i * H > n + H) : -1;
      return [r < 0.1 ? "Dry" : r.toFixed(1) + "\u00a0mm/h", ["cloud " + Math.round(cl) + "\u00a0%", r >= 0.1 ? dryAt < 0 ? "" : "until about " + hour(a.from + dryAt * H) : wetAt < 0 ? "no rain forecast" : "rain from " + hour(a.from + (wetAt - 1) * H)], null];
    },
    tide(i, n) { const l = Tides.turns(i, n - 14 * H, n + 26 * H), k = l.findIndex(x => x.t > n), next = l.slice(k, k + 2); return [next[0].high ? "Rising" : "Falling", next.map(x => (x.high ? "High " : "Low ") + clockAt(x.t) + ", " + x.m.toFixed(1) + "\u00a0m"), next[0].high ? 0 : 180]; },
  };
  function glance() {
    const n = now(), a = D.air, s = D.sea, put = (k, name, q, kind, does) => tile(k, name, q ? q[0] : "–", q ? q[1] : [no(kind)], q ? q[2] : null, does);
    put("wind", "Wind", NOW.wind(D, n), "air", () => T.pick("wind")); put("swell", "Swell", NOW.swell(D, n), "sea", sea("swell"));
    const v = val(s, "current", n), vw = near(s, "current_way", n);
    tile("current", "Current", v === null ? "–" : v < 0.1 ? "None" : knots(v), v === null ? [no("sea")] : [v < 0.1 || vw === null ? "" : "to the " + point(vw), "including the tide"], v === null || v < 0.1 ? null : vw, sea("current"));
    const [go, turns, to] = NOW.tide(at.i, n); tile("tide", "Tide", go, [...turns, T.kindText(T.tideKind(n)).split(",")[0]], to, () => T.pick("tide"));
    const c_ = val(s, "warm", n), gr = greenAt(at.sea), stir = most(s, "swell", n - 72 * H, n), wet = sum(a, "rain", n - 72 * H, n);
    const mud = murk(stir, wet);
    tile("water", "Water", c_ === null ? "–" : c_.toFixed(1) + "\u00a0°C", [c_ === null ? no("sea") : "", gr === null ? "" : cap(say.clearness(gr)), gr === null ? "" : "algae: " + say.algae(gr).split(",")[0], mud], null, sea(gr === null ? "warm" : "algae"));
    put("rain", "Rain and cloud", NOW.rain(D, n), "air", () => T.pick("rain"));
    const p = val(a, "press", n), tr = trend(n);
    tile("press", "Air pressure", p === null ? "–" : Math.round(p) + "\u00a0hPa", p === null ? [no("air")] : tr ? [tr.words.toLowerCase(), (tr.d < 0 ? "−" : "+") + Math.abs(tr.d).toFixed(1) + " in 3 h"] : [], null, () => scrollToEl(press), null, trace(n));
    ring(n); moon(n, keyOf(n), () => T.pick("tide"));
  }
  // What makes the water murky near the shore: a swell, and what the rivers bring, of the three days before
  const murk = (stir, wet) => { const l = [stir !== null && stir >= 2 ? "swell to " + say.metres(stir) : "", wet !== null && wet >= 25 ? Math.round(wet) + "\u00a0mm of rain" : ""].filter(Boolean).join(", "); return l && "murkier inshore: " + l; };
  function moon(n, key, does) {
    const m = T.moonOn(key), ph = SunMoon.phases(n, n + 31 * 86400).find(q => q.k % 2 === 0);
    tile("moon", "Moon", m.name, [Math.round(100 * m.lit) + "\u00a0% lit", ph ? (ph.k ? "full " : "new ") + dayText(keyOf(ph.t)).replace(",", "").toLowerCase().replace(/^(\w{3}) (\d+) (\w)/, (_, a, b, c) => cap(a) + " " + b + " " + c.toUpperCase()) : ""], null, does, null, T.moonPicture(m.gone, 58));
  }
  // The sun's day, as a ring of its 24 hours with noon at the top and midnight below: the day is yellow, the dawn and the dusk orange, the night blue, and
  // the white mark is now. Once it is dark it is tomorrow's; and so it is on Tomorrow, with no mark
  const f24 = new Intl.DateTimeFormat("en-GB", { timeZone: "Pacific/Auckland", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }), turned = t => { const [h, m] = f24.format(t * 1000).split(":"); return (60 * h + Number(m) - 720) / 4; };
  function ring(n) {
    let e = tiles.querySelector("[data-t=sun]"); if (!e) { e = make("<button class='ty ty-sun' data-t='sun'><small>Sun</small></button>"); e.firstChild.prepend(T.icon("sunset")); e.onclick = () => day ? T.tideDays() : T.pick("tide"); tiles.append(e); }
    const today = T.skyOn(keyOf(n), at.at), late = !!day || n > today.dusk, s = late ? T.skyOn(T.keyPlus(keyOf(n), 1), at.at) : today, a = day ? null : turned(n), key = [s.rise, s.set, late, a].join(); if (e.dataset.k === key) return; e.dataset.k = key;
    const R = 112, G = 0.8, p = (d, r) => (r * Math.sin(d * Math.PI / 180)).toFixed(2) + " " + (-r * Math.cos(d * Math.PI / 180)).toFixed(2), arc = (cls, from, to) => `<path class="${cls}" d="M${p(from + G, R)}A${R} ${R} 0 ${((to - from) % 360 + 360) % 360 - 2 * G > 180 ? 1 : 0} 1 ${p(to - G, R)}"/>`;
    const [dawn, rise, set, dusk] = [s.dawn, s.rise, s.set, s.dusk].map(t => turned(t + 30)), noon = turned((s.rise + s.set) / 2), short = t => sunAt(t).replace(/\s?[ap]m$/i, "");
    let hours = ""; for (let h = 0; h < 24; h++) { const [x, y] = p(15 * h - 180, 134).split(" "); hours += `<text class="${h % 12 ? "o" : "o m"}" x="${x}" y="${(Number(y) + 4).toFixed(2)}">${String(h > 12 ? h - 12 : h).padStart(2, "0")}</text>`; }
    const say = (x, y, name, t, big) => `<text class="s" x="${x}" y="${y}">${name}</text><text class="${big ? "t" : "u"}" x="${x}" y="${y + (big ? 33 : 23)}">${short(t)}</text>`;
    const svg = make(`<svg viewBox="-146 -146 292 292" role="img">${arc("night", dusk, dawn)}${arc("dim", dawn, rise)}${arc("day", rise, noon - 2)}${arc("dim", noon - 2, noon + 2)}${arc("day", noon + 2, set)}${arc("dim", set, dusk)}${hours}
      ${a === null ? "" : `<path class="now o" d="M${p(a, 101)}L${p(a, 123)}"/><path class="now" d="M${p(a, 102)}L${p(a, 122)}"/>`}<path class="sun" d="M-19 -62H-12.500M12.500 -62H19M-8.500 -62a8.500 8.500 0 0 1 17 0zM0 -81V-75M-13.400 -75.400L-9.200 -71.200M13.400 -75.400L9.200 -71.200"/>
      <text class="d" x="0" y="-38">${late ? "Tomorrow" : "Today"}</text>${say(-44, -14, "Sunrise", s.rise, true)}${say(44, -14, "Sunset", s.set, true)}${say(-34, 42, "Dawn", s.dawn)}${say(34, 42, "Dusk", s.dusk)}<path class="cut" d="M0 -24V20M0 33V66"/></svg>`);
    svg.setAttribute("aria-label", `The sun ${late ? "tomorrow" : "today"}: dawn ${sunAt(s.dawn)}, sunrise ${sunAt(s.rise)}, sunset ${sunAt(s.set)}, dusk ${sunAt(s.dusk)}`); e.replaceChildren(e.firstChild, svg);
  }
  const hour = t => { const k = keyOf(t), d = keyOf(now()); return hourAt(t) + (k === d ? "" : k === T.keyPlus(d, 1) ? " tomorrow" : " " + T.week(t)); };

  // --- Tomorrow at a glance: what it brings from dawn to dusk ------------------------------------------------------------------------------------
  const RAD = Math.PI / 180, apart = (a, b) => Math.abs(((b - a) % 360 + 540) % 360 - 180), mean = l => l.reduce((a, b) => a + b, 0) / l.length, unit = (n, u) => n + "\u00a0" + u;
  const over = (d, k, hs) => hs.map(t => [t, val(d, k, t)]).filter(q => q[1] !== null), top_ = l => l.reduce((a, b) => b[1] > a[1] ? b : a);          // [[when, how much], ...]; the most of them
  // "6 to 14 knots", or large "6–14 knots", where a line may end before the unit alone; how: such a number as it is written
  const range = (l, how, u, large) => { const v = l.map(q => q[1]), a = how(Math.min(...v)), b = how(Math.max(...v)); return (a === b ? a : a + (large ? "\u2013\u2060" : " to ") + b) + (large ? " " : "\u00a0") + u; }, whole = v => String(Math.round(v));
  // Which way through so many hours, on the whole: the strong ones count for more
  const course = (d, k, much, hs) => { let u = 0, v = 0; for (const t of hs) { const a = near(d, k, t), m = val(d, much, t); if (a !== null && m !== null) { u += m * Math.sin(a * RAD); v += m * Math.cos(a * RAD); } } return Math.hypot(u, v) < 1e-6 ? null : (Math.atan2(u, v) / RAD + 360) % 360; };
  const hourOf = t => hourAt(t).replace(/\s/, "\u00a0").replace(/^12\s?pm$/i, "noon").replace(/^12\s?am$/i, "midnight"), about = t => "about " + hourOf(Math.round(t / H) * H);
  // Its day, sun, noon and end, its full hours of light; and in words what there is of each thing then, or null
  function outlook(n) {
    const key = T.keyPlus(keyOf(n), 1), s = T.skyOn(key, at.at), end = T.dayFrom(T.keyPlus(key, 1)), noon = end - 12 * H, hs = [], a = D.air, w = D.sea, Q = { key, s, end, noon, hs, wind: null, swell: null, current: null, rain: null };
    for (let t = Math.round(s.dawn / H) * H; t <= s.dusk + H / 2; t += H) hs.push(t);
    const am = hs.filter(t => t < noon), pm = hs.filter(t => t >= noon), enough = l => l.length > hs.length * 0.7, v = over(a, "speed", hs), g = over(a, "gust", hs), h = over(w, "swell", hs), c = over(w, "current", hs), k = over(w, "chop", hs), every = over(w, "every", hs), air = over(a, "temp", hs), cloud = over(a, "cloud", hs);
    if (enough(v)) {
      const up = top_(v)[1], low = Math.min(...v.map(q => q[1])), A = course(a, "way", "speed", am), B = course(a, "way", "speed", pm), all = course(a, "way", "speed", hs), same = A === null || B === null || apart(A, B) < 40, calm = up < KN;
      // The hours with the least wind, when that makes a difference: three together, and those beside them that are hardly any windier
      let q = null; for (let i = 0; i + 3 < v.length; i++) { const m = mean(v.slice(i, i + 4).map(x => x[1])); if (!q || m < q.m - 0.01) q = { m, i, j: i + 3 }; }
      while (q.i > 0 && v[q.i - 1][1] < q.m + 1.5 * KN) q.i--; while (q.j + 1 < v.length && v[q.j + 1][1] < q.m + 1.5 * KN) q.j++;
      const gust = g.length ? top_(g) : null;
      Q.wind = { big: calm ? "Calm" : whole(low / KN) === whole(up / KN) ? knots(up) : range(v, x => whole(x / KN), "knots", true), to: calm || !same ? null : all + 180, lines: [calm ? "" : same ? "from the " + point(all) : "from the " + point(A) + ", after noon from the " + point(B),
        gust ? "gusts to " + knots(Math.max(gust[1], up)) + (gust[1] - low < 4 * KN ? "" : ", " + about(gust[0])) : "", up - low >= 3 * KN && q.j - q.i < v.length - 2 ? "lightest " + hourOf(v[q.i][0]) + " to " + hourOf(v[q.j][0]) : ""] };
    }
    if (enough(h)) {
      const hw = course(w, "swell_way", "swell", hs), go = mean(h.slice(-4).map(q => q[1])) - mean(h.slice(0, 4).map(q => q[1])), much = top_(h)[1];
      Q.swell = { big: range(h, x => x.toFixed(1), "m", true), to: hw === null || much < 0.1 ? null : hw + 180, lines: [(every.length ? "every " + say.seconds(mean(every.map(q => q[1]))) + ", " : "") + (hw === null ? "" : "from the " + point(hw)), k.length ? "chop to " + say.metres(top_(k)[1]) : "", go >= 0.3 ? "building through the day" : go <= -0.3 ? "easing through the day" : ""] };
    }
    if (enough(c)) { const [t, v_] = top_(c), way = near(w, "current_way", t); Q.current = { big: v_ < 0.1 ? "None" : "Up to " + knots(v_), lines: [v_ < 0.1 || way === null ? "" : "strongest " + about(t) + ", to the " + point(way), "including the tide"] }; }
    if (enough(air) && a.rain) {
      // The hours that are wet, and whether they are together
      const wet = []; for (let i = 1; i < hs.length; i++) { const r = sum(a, "rain", hs[i - 1], hs[i]); if (r !== null && r >= 0.1) wet.push(i); }
      const all = sum(a, "rain", hs[0], hs[hs.length - 1]) || 0, x = wet[0], z = wet[wet.length - 1], from = x === 1, to = z === hs.length - 1;
      Q.rain = { big: !wet.length ? "Dry" : unit(all < 10 ? Math.max(0.1, all).toFixed(1) : whole(all), "mm"), wet: wet.length > 0, warm: whole(top_(air)[1]), lines: [!wet.length ? "" : wet.length >= 0.85 * (hs.length - 1) ? "most of the day" :
        (z - x + 1 > wet.length + 1 ? "on and off, " : "") + (from ? "until " + hourOf(hs[z]) : to ? "from " + hourOf(hs[x - 1]) : hourOf(hs[x - 1]) + " to " + hourOf(hs[z])), cloud.length ? "cloud " + range(cloud, x_ => whole(x_ / 10) + "0", "%").replace(/\b00\b/g, "0") : "", "air " + range(air, whole, "°C")] };
    }
    return Q;
  }
  function ahead(Q) {
    const { key, noon, hs } = Q, a = D.air, s = D.sea, go = (part, does) => () => { if (does) does(); T.pick(part); window[part === "sea" ? "tropoSea" : "tropoWind"].to(noon); };
    const show = (k, name, q, kind, does) => tile(k, name, q ? q.big : "–", q ? q.lines : [no(kind)], q && q.to !== undefined ? q.to : null, does);
    show("wind", "Wind", Q.wind, "air", go("wind")); show("swell", "Swell", Q.swell, "sea", go("sea", () => window.tropoSea.choose("swell"))); show("current", "Current", Q.current, "sea", go("sea", () => window.tropoSea.choose("current")));
    const rows = make("<div class='ty-turns'></div>");
    for (const x of Tides.turns(at.i, T.dayFrom(key), Q.end)) { const [i, b, m] = [make(`<i class="${x.high ? "hi" : "lo"}">${x.high ? "▲" : "▼"}</i>`), make("<em></em>"), make("<small></small>")]; i.setAttribute("aria-label", x.high ? "high" : "low"); b.textContent = clockAt(x.t); m.textContent = x.m.toFixed(1).replace("-0.0", "0.0") + "\u00a0m"; rows.append(i, b, m); }
    tile("tide", "Tide", "", [T.kindText(T.tideKind(noon)).split(",")[0]], null, () => T.tideDays(), rows);
    const c = val(s, "warm", noon), gr = greenAt(at.sea), seen = G ? dayText(keyOf(G.day)).replace(",", "") : "";
    tile("water", "Water", c === null ? "–" : c.toFixed(1) + "\u00a0°C", [c === null ? no("sea") : "", gr === null ? "" : cap(say.clearness(gr)) + ", as seen " + (/^\w+$/.test(seen) ? seen.toLowerCase() : seen), gr === null ? "" : "algae: " + say.algae(gr).split(",")[0], murk(most(s, "swell", noon - 72 * H, noon), sum(a, "rain", noon - 72 * H, noon))], null, go("sea", () => window.tropoSea.choose("warm")));
    show("rain", "Rain and air", Q.rain, "air", () => scrollToEl(days));
    const p = val(a, "press", noon), p0 = val(a, "press", hs[0]), p1 = val(a, "press", hs[hs.length - 1]);
    tile("press", "Air pressure", p === null ? "–" : unit(whole(p), "hPa"), p === null ? [no("air")] : p0 === null || p1 === null ? [] : [Math.abs(p1 - p0) < 1 ? "steady through the day" : (p1 < p0 ? "falling" : "rising") + ", " + whole(p0) + " to " + whole(p1)], null, () => { T.pick("today"); scrollToEl(press); }, null, p === null ? null : trace(noon));
    ring(now()); moon(now(), key, () => T.tideDays());
  }

  // --- Any spot, on a map ---------------------------------------------------------------------------------------------------------------------
  // The GPS page's map once more (TropoMap), with its layers and your own points: a finger moves it, two zoom it. A tap is the place, for the whole tab: what
  // it is like there stands at the pin, and all of it in the tiles; and another tap is another place
  let M = null, back = null, opened = false, touched = null, tapT = null, pinAt = null, mapKey = "", Q = null;
  const pin = make("<div class='ty-pin' hidden><i></i><span><b></b><small></small></span></div>"), { grid } = TropoMap.lib;
  // (from: the page that asked for it, and has it back once the map is shut)
  function map(yes, from) {
    if (yes && from) go("s-wx"); if (!ours()) T.pick("today"); back = yes ? from || null : null; txt($("ty-shut"), back ? "Done" : "Close the map");
    opened = yes; if (yes) places.show(false); hid(chart, !yes); cls(top, yes ? "card ty-top with-map" : "card ty-top"); cls($("ty-pick"), yes ? "on" : ""); $("ty-pick").setAttribute("aria-expanded", yes); if (!yes) return;
    if (!M) {
      M = new TropoMap($("ty-mapbox"), { key: "tmap.wx", bounds: [-800000, -1150000, 450000, 450000], onPick: () => tapped(touched), onHold: p => tapped(p, "", true), onPlace: id => { const p = PL.list.find(q => q.id === id); if (p) tapped({ lat: p.lat * 1e-7, lon: p.lon * 1e-7 }, p.name); },
        onNoFix: () => toast("No position yet"), onNoSea: () => packHow("sea"), onOldSea: seaOld, onNoAerial: () => packHow("aerial") });
      M.stationAt = (x, y) => { touched = M.whereAt(x, y); return null; };                                        // (there are none on this one: what it is asked with is where the finger was)
      M.draw = function () { TropoMap.prototype.draw.call(this); beside(); };
      if (!PL.v) plLoad().catch(() => {});
      // (to where you are, no closer than one would look at the weather)
      M.el.querySelector("[data-a=me]").addEventListener("click", e => { if (!gfix) return; e.stopPropagation(); M.center(...grid(gfix.lat, gfix.lon), Math.min(M.view.r, 190)); });
      M.cv.after(pin); M.load("/maps/basemap.bin", "/maps/north-island.topo"); Place.load().then(() => T.coasts()).then(c => { widened(c); sight(); }, () => {});
    }
    sight(); scrollToEl(top);
  }
  // It opens where it was left, if the pin is on that; the first time some 100 km across
  function sight() {
    paint(); if (!pinAt) return; const v = M.view, far = Math.abs(pinAt[0] - v.x) > M.w * 0.46 * v.r || Math.abs(pinAt[1] - v.y) > M.h * 0.42 * v.r;
    if (far || !M.restored) { M.center(...pinAt, M.restored ? v.r : 190); M.restored = true; } M.kick();
  }
  // (two taps are a step closer in, and no place; a finger that is held is one at once)
  function tapped(p, name, still) { const r = M.view.r; pinAt = grid(p.lat, p.lon); label("Loading…", ""); M.kick(); clearTimeout(tapT); tapT = setTimeout(() => { tapT = null; if (M.view.r === r) Place.put(p, name); else pinned(); }, name || still ? 0 : 340); }
  function label(big, small, to, why) { const [b, s] = pin.lastChild.children; b.replaceChildren(...(to === undefined || to === null ? [] : [arrow(to)]), big); txt(s, small); hid(s, !small); pin.classList.toggle("why", !!why); }
  function pinned() {
    if (!M || !opened || tapT) return;
    pinAt = grid(at.at.lat, at.at.lon); const n = now(), a = D.air, w = val(a, "speed", n), way = near(a, "way", n), h = at.wet ? val(D.sea, "swell", n) : null, c = val(a, "temp", n), r = sum(a, "rain", n, n + H);
    if (day ? !Q.wind : w === null) { const why = a ? no("air") : J.air && !J.air.busy && J.air.error; label(why ? "No forecast" : T.online() ? "Loading…" : "You are offline", why || "", null, true); }
    else if (day) label(Q.wind.big, [at.wet && Q.swell ? "swell " + Q.swell.big : "", Q.rain ? Q.rain.warm + "\u00a0°C" : "", Q.rain && Q.rain.wet ? "rain" : ""].filter(Boolean).join(", "), Q.wind.to);
    else label(w < 2 ? "Calm" : knots(w), [h === null ? "" : "swell " + say.metres(h), c === null ? "" : Math.round(c) + "\u00a0°C", r >= 0.1 ? "rain" : ""].filter(Boolean).join(", "), w < 2 ? null : way + 180);
    const k = [PL.v, gfix && gfix.lat, gfix && gfix.lon].join(); if (mapKey !== k) { mapKey = k; M.setPlaces(PL.list); M.setOverlay({ fix: gfix || null }); } M.kick();
  }
  // The pin goes with the map as it is drawn
  function beside() {
    const v = M.glide && M.eye || M.view, { w, h } = M, x = pinAt ? (pinAt[0] - v.x) / v.r + w / 2 : -1, y = pinAt ? (v.y - pinAt[1]) / v.r + h / 2 : -1;
    hid(pin, !(x > 0 && x < w && y > 0 && y < h)); pin.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`; pin.classList.toggle("left", x > w - 245 && x > 180);
  }
  // What the GPS page's map hasn't got: the coasts of the weather's maps south of it, the towns there, islands, and the places with tides
  function widened(c) {
    if (!M.widen || !c) return;
    const has = c.names.map(([name, lat, lon, k]) => ({ name, lat, lon, cls: k })), more = [...c.towns.map(t => [t[0], t[1], t[2], 1]), ...Array.from({ length: Tides.count() }, (_, i) => { const p = Tides.place(i); return [p.name.split(/ [-(]/)[0], p.lat, p.lon, 2]; })];
    for (const [name, lat, lon, k] of more) if (!has.some(t => t.name === name || Math.abs(t.lat - lat) + 0.8 * Math.abs(t.lon - lon) < 0.03)) has.push({ name, lat, lon, cls: k });
    const towns = has.filter(t => t.cls !== undefined);
    M.widen(c.land.slice(c.south).map(r => { const o = new Float32Array(r.length); for (let i = 0; i < r.length; i += 2) o.set(grid(r[i + 1], r[i]), i); return o; }), towns);
  }

  // --- The week, every three hours; or tomorrow, every hour --------------------------------------------------------------------------------------
  const TIDE = 84;
  const ROWS = [["wind", "Wind", "knots"], ["gust", "Gusts", "knots"], ["swell", "Swell", "m"], ["every", "Interval", "s"], ["chop", "Chop", "m"], ["current", "Current", "knots"], ["rain", "Rain", "mm"], ["cloud", "Cloud", "%"], ["press", "Pressure", "hPa"], ["temp", "Air", "°C"], ["warm", "Water", "°C"]];
  function table() {
    const n = now(), a = D.air, s = D.sea; if (!a && !s) { hid(days, true); return; } hid(days, false); txt(days.firstChild, day ? "Hour by hour" : "The week ahead");
    const step = day ? H : 3 * H, WIDE = 46, cols = [];
    if (day) { const k = T.keyPlus(keyOf(n), 1), z = T.dayFrom(T.keyPlus(k, 1)); for (let t = T.dayFrom(k); t < z; t += H) cols.push(t); }
    else { let t0 = Math.floor(n / H) * H; const h24 = t => Number(new Intl.DateTimeFormat("en-GB", { timeZone: "Pacific/Auckland", hour: "2-digit", hourCycle: "h23" }).format(t * 1000)); while (h24(t0) % 3) t0 -= H;
    const end = Math.max(a ? a.from + (a.press || a.speed || []).length * H : 0, s ? s.from + (s.swell || s.current || []).length * H : 0); for (let t = t0; t < end - 2 * H && cols.length < 60; t += 3 * H) cols.push(t); }
    const k = [day, cols[0], at.i, a && a.at, s && s.at].join(); if (days.dataset.k === k) return; const kept = roll.scrollLeft, first = days.dataset.day !== String(day); days.dataset.k = k; days.dataset.day = day;
    const night = {}; for (const d of new Set(cols.map(keyOf))) night[d] = T.skyOn(d, at.at); const dark = t => { const q = night[keyOf(t)]; return t + step / 2 < q.rise || t + step / 2 > q.set; };
    const line = cls => { const e = make("<div></div>"); e.className = "ty-line " + cls; e.style.width = cols.length * WIDE + "px"; e.style.gridAutoColumns = WIDE + "px"; return e; }, cell = (text, bg, ink, to) => { const c = make("<span></span>"); if (to !== null && to !== undefined) c.append(arrow(to)); c.append(text); if (bg) { c.style.background = bg; c.style.color = ink; } return c; };
    const out = [], left = [], dayLine = line("ty-d"), hours = line("ty-h"); let i0 = 0;
    cols.forEach((t, i) => { if (i + 1 === cols.length || keyOf(cols[i + 1]) !== keyOf(t)) { const e = make("<b></b>"), n_ = i + 1 - i0; e.textContent = n_ > 2 ? dayText(keyOf(t)).replace(",", "") : n_ > 1 ? T.week(t) : ""; e.style.width = n_ * WIDE + "px"; dayLine.append(e); i0 = i + 1; } hours.append(cell(hourAt(t).replace(" ", "\u200a"))); });
    if (!day) { out.push(dayLine); left.push(make("<span class='ty-d'></span>")); } out.push(hours); left.push(make("<span class='ty-h'></span>"));
    const wash = (f, top) => [colourAt(X.STEPS, f / top), inkOn(X.STEPS, f / top)], blue = v => v < 0.1 ? [null] : X.over([66, 150, 224], Math.min(0.95, 0.25 + v / 8)), grey = v => X.over([190, 202, 210], v / 100 * 0.55);
    const make_ = { wind: t => { const v = val(a, "speed", t), d = near(a, "way", t); return v === null ? null : cell(String(Math.round(v / KN)), ...wash(v, 120), v < 2 ? null : d + 180); }, gust: t => { const v = val(a, "gust", t); return v === null ? null : cell(String(Math.round(v / KN)), ...wash(v, 120)); },
      swell: t => { const v = val(s, "swell", t), d = near(s, "swell_way", t); return v === null ? null : cell(v.toFixed(1), ...wash(v, 6), d === null ? null : d + 180); }, every: t => { const v = val(s, "every", t); return v === null ? null : cell(String(Math.round(v))); },
      chop: t => { const v = val(s, "chop", t); return v === null ? null : cell(v.toFixed(1), ...wash(v, 3)); }, current: t => { const v = val(s, "current", t), d = near(s, "current_way", t); return v === null ? null : cell((v / KN).toFixed(1), ...wash(v, 3 * KN), d); },
      rain: t => { const v = sum(a, "rain", t, t + step); return v === null ? null : cell(v < 0.1 ? "" : v < 10 ? v.toFixed(1) : String(Math.round(v)), ...blue(v < 0.1 ? 0 : v * 3 * H / step)); }, cloud: t => { const v = val(a, "cloud", t + step / 2); return v === null ? null : cell(String(Math.round(v)), ...grey(v)); },
      press: t => { const v = val(a, "press", t); return v === null ? null : cell(String(Math.round(v))); }, temp: t => { const v = val(a, "temp", t); return v === null ? null : cell(String(Math.round(v))); }, warm: t => { const v = val(s, "warm", t); return v === null ? null : cell(v.toFixed(1)); } };
    for (const [id, name, unit] of ROWS) { const l = cols.map(t => make_[id](t)); if (!l.some(Boolean)) continue; const e = line("ty-" + id); l.forEach((c, i) => { c = c || cell("–"); if (dark(cols[i])) c.classList.add("dark"); e.append(c); }); out.push(e); const q = make("<span><b></b><small></small></span>"); q.children[0].textContent = name; q.children[1].textContent = unit; left.push(q); }
    // The tide, as a curve through all of it, with its highs and lows
    const W = cols.length * WIDE, from = cols[0], to = from + cols.length * step, x = t => (t - from) / (to - from) * W, l = Tides.turns(at.i, from - 14 * H, to + 14 * H), up = Math.max(...l.map(q => q.m)), low = Math.min(...l.map(q => q.m)), y = m => 22 + (up - m) / (up - low) * (TIDE - 44); let d = "", svg = "";
    for (let t = from, i = 1; t <= to; t += step / 9) { while (l[i].t < t) i++; d += (d ? "L" : "M") + x(t).toFixed(1) + " " + y(Tides.between(l[i - 1], l[i], t)).toFixed(1); }
    // (a time beside the line of now, not under it)
    const off = v => Math.abs(v - x(n)) < 24 ? x(n) + (v < x(n) ? -24 : 24) : v;
    for (const q of l) if (x(q.t) > 27 && x(q.t) < W - 27) svg += `<text x="${off(x(q.t)).toFixed(1)}" y="${(y(q.m) + (q.high ? -7 : 15)).toFixed(1)}">${clockAt(q.t).replace(/ ([ap])m/, "\u200a$1")}</text>`;
    const e = line("ty-tide"); e.innerHTML = `<svg width="${W}" height="${TIDE}" viewBox="0 0 ${W} ${TIDE}"><path class="w" d="${d}L${W} ${TIDE}L0 ${TIDE}Z"/><path class="l" d="${d}"/>${svg}</svg>`; out.push(e); const q = make("<span class='ty-tide'><b>Tide</b><small></small></span>"); q.children[1].textContent = low.toFixed(1).replace("-0.0", "0.0") + " to " + up.toFixed(1) + " m"; left.push(q);
    if (!day) { const mark = make("<i class='ty-now'></i>"); mark.style.left = x(n).toFixed(1) + "px"; e.append(mark); hours.children[0].classList.add("here"); }
    // (tomorrow from an hour before there is light; what is before that is under a finger)
    names.replaceChildren(...left); rows.replaceChildren(...out); roll.scrollLeft = !first ? kept : day ? Math.max(0, Math.floor((night[keyOf(from)].dawn - from) / H - 0.6)) * WIDE : 0;
  }

  // --- The air's pressure, from a day ago to four days on ------------------------------------------------------------------------------------------
  let spot = null;
  function pressure() {
    const n = now(), a = D.air, tr = trend(n), none = !!day || !a || !a.press || val(a, "press", n) === null; hid(press, none); if (none) return;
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
    txt(press.querySelector(".note"), "Forecast, at sea level. " + (k && k.press_hpa ? "The Kestrel reads " + Math.round(k.press_hpa) + " hPa at its own height. " : "") + "Many anglers find that fish feed while the pressure falls before a front, and go quiet once it rises again.");
  }

  function paint() {
    if (!Tides.ready || !ours()) return;
    if (day && T.picked() !== keyOf(now())) { T.pick("today"); return; }             // (midnight has gone by: this day is today)
    at = Place.now(); const k = [at.i, at.at.lat.toFixed(2), at.at.lon.toFixed(2), at.wet].join(); if (k !== id) { id = k; D = {}; J = {}; days.dataset.k = ""; }
    txt($("ty-name"), at.title); hid($("ty-here"), !at.mine);
    const old = D.air ? now() - D.air.at : 0;
    if (day) Q = outlook(now());
    txt($("ty-where"), (day ? new Date(Q.key + "T12:00:00Z").toLocaleDateString("en-NZ", { timeZone: "UTC", weekday: "long", day: "numeric", month: "long" }).replace(",", "") + ", dawn to dusk. " : "") + (opened && !at.tap ? "Tap anywhere on the map for its weather. " : "") +
      (at.you || at.tap ? (at.tap && !at.tap.name ? "The spot you chose on the map. " : "") + (at.wet ? "Tides from " : "Tides and sea from ") + at.name + ", " + Math.max(1, Math.round(at.km)) + " km away." : at.mine ? "" : "No GPS position yet, so this is for Whitianga."));
    hid($("ty-where"), !$("ty-where").textContent.trim());
    txt(bad, !T.online() && !D.air ? T.offline("The forecast needs the internet.") : !T.online() && old > 5400 ? "You are offline. The forecast is from " + ago(old) + "." : J.air && J.air.error && !D.air ? J.air.error + ". Trying again soon." : ""); hid(bad, !bad.textContent);
    if (day) ahead(Q); else glance(); table(); pressure(); pinned();
    const when = G && dayText(keyOf(G.day)), seen = greenAt(at.sea) === null ? "" : /^\w+$/.test(when) ? " " + when.toLowerCase() : " on " + when; if (by.dataset.k !== seen) { by.dataset.k = seen; by.replaceChildren(T.link("Weather data by Open-Meteo.com", "https://open-meteo.com/"), " (", T.link("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/"), "). ",
      ...(seen ? ["Water clarity from ", T.link("NOAA CoastWatch", "https://coastwatch.noaa.gov/"), seen + ". "] : []), "Tides from LINZ (CC BY 4.0). Not for navigation."); }
  }
  async function look() {
    clearTimeout(t); if (!ours()) return;
    if (!asking) {
      asking = true;
      try { await Place.load(); paint(); } catch (e) { txt($("ty-where"), "The tides didn't load: " + e.message); }
      const was = id, ask = async (kind, p) => { try { const j = await T.api(`/api/tab/weather/place?kind=${kind}&lat=${p.lat.toFixed(4)}&lon=${p.lon.toFixed(4)}`); if (id === was) { J[kind] = j; if (j.data) D[kind] = j.data; } } catch (e) { if (id === was) J[kind] = { error: e.message }; } };
      if (Tides.ready && at) { await Promise.all([ask("air", at.at), ask("sea", at.sea)]); paint(); await green(); paint(); }
      asking = false; if (was !== id) { look(); return; }
    }
    clearTimeout(t); t = setTimeout(look, Object.values(J).some(j => j.busy) ? 600 : 20000);
  }
  // The satellites' map that has the place on it
  let gAt = "";
  async function green() {
    const k = ["n", "i", "z"].find(k => { const [w, s, e, n] = T.VIEWS[k].box; return at.sea.lon > w && at.sea.lon < e && at.sea.lat > s && at.sea.lat < n; }); if (!k) { G = null; return; }
    try { const j = await T.api("/api/tab/weather/algae?map=" + k), v = k + j.maps[k]; J.green = { busy: j.busy }; if (j.maps[k] && gAt !== v) { const r = await fetch(`/tab/map/algae-${k}.json?at=${j.maps[k]}`); if (r.ok) { G = await r.json(); gAt = v; } } } catch (e) { /* it isn't missed much */ }
  }
  // One of the two is opened: the page goes there
  function begin(d) {
    if (d !== day) { day = d; $("wx-" + PARTS[d]).append(top, days, press, more, by); tiles.replaceChildren(); days.dataset.k = by.dataset.k = ""; }
    paint(); look();
  }
  Place.heard(() => { if (ours()) { paint(); look(); } });
  $("ty-pick").onclick = () => map(!opened); $("ty-shut").onclick = () => { const to = back; map(false); if (to) go(to); }; $("ty-here").onclick = () => Place.pick(null);
  addEventListener("resize", () => { if (ours() && at) { days.dataset.k = ""; paint(); } });
  PARTS.forEach((p, d) => T.put(p, { start: () => begin(d), stop() { clearTimeout(t); spot = null; back = null; } }));
  window.tropoToday = { state: () => ({ day, at, D, J, Q, green: at && greenAt(at.sea), busy: asking, map: M }), paint, map, lib: { tile, NOW } };
})();
