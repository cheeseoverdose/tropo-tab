// tab-front.js - the front page: the Summary begins with what one wants to know before going out, for the place that the Weather tab is set to. The wind, the
// swell and the rain now are of the place's forecast (fields.py keeps it on the tablet, so it is there without internet too, for as long as it reaches); the
// tide, the day's fishing and the sun are worked out here. Each is a button to the page that has more of it.
"use strict";
(() => {
  const T = window.tabWeather, F = window.tropoFish, { tile, NOW } = window.tropoToday.lib, { make, now, clockAt, sunAt, keyOf, keyPlus, Place } = T, H = 3600, FRESH = 900;
  const card = make(`<div class="card" id="fp" hidden><div class="hd"><h2></h2><button id="fp-all">All weather</button></div><div class="ty-tiles"></div><p class="note" hidden></p></div>`), [head, tiles, note] = card.children;
  let at = null, id = "", D = {}, J = {}, asked = 0, asking = false, t = null, on = false;
  $("wx-warn").after(card);

  const open = (part, first) => () => { if (first) first(); T.pick(part); go("s-wx"); }, put = (k, name, q, does, under) => tile(k, name, q[0], q[1], q[2] === undefined ? null : q[2], does, null, under, tiles);
  $("fp-all").onclick = open("today");
  // The sun: when it goes down and when it is dark then; or when it comes up next
  function sun(n) {
    const s = T.skyOn(keyOf(n), at.at), in_ = u => { const m = Math.round((u - n) / 60), h = Math.floor(m / 60); return "in " + (h ? h + " h " : "") + m % 60 + " min"; };
    if (n < s.rise) return ["Rises " + sunAt(s.rise), ["first light " + sunAt(s.dawn), in_(s.rise)]]; if (n < s.set) return ["Sets " + sunAt(s.set), ["dark by " + sunAt(s.dusk), in_(s.set)]];
    const m = T.skyOn(keyPlus(keyOf(n), 1), at.at); return ["Rises " + sunAt(m.rise), ["first light " + sunAt(m.dawn), n < s.dusk ? "dark by " + sunAt(s.dusk) : "tomorrow"]];
  }
  // The day's fishing: how good, and its best time that is still to come
  function fishing(n) {
    const d = F.of(at, keyOf(n)), left = d.times.filter(b => !b.night && b.to > n), is = left.find(b => n >= b.from), best = left.sort((p, q) => q.v - p.v)[0];
    return [[F.DAYS[d.rate - 1], [best ? (best === is ? "best now, until " + clockAt(best.to) : "best " + F.range(best.from, best.to)) : "no more good times today"]], F.fishes(d.rate, 21)];
  }
  function draw() {
    if (!Tides.ready) return;
    at = Place.now(); const n = now(), k = [at.i, at.at.lat.toFixed(3), at.at.lon.toFixed(3)].join(); if (k !== id) { id = k; D = {}; J = {}; asked = 0; }
    txt(head.firstChild, at.title);
    // (none of the forecast, and none to be had now: then the three that need none, and a line that says so)
    const got = [["wind", "Wind", "air", open("wind")], ["swell", "Swell", "sea", open("sea", () => window.tropoSea.choose("swell"))], ["rain", "Rain", "air", open("rain")]].map(([k, name, kind, does]) => { const q = NOW[k](D, n); put(k, name, q || ["–", [J[kind] && !J[kind].busy ? "" : "Loading…"]], does); return !!q; }), none = !got.some(Boolean) && ["air", "sea"].every(k => J[k] && !J[k].busy);
    for (const e of [...tiles.children].slice(0, 3)) hid(e, none); hid(note, !none); txt(note, none ? "Wind, swell and rain show here once the tablet has had internet." : "");
    put("tide", "Tide", NOW.tide(at.i, n), open("tide")); const [q, under] = fishing(n); put("fish", "Fishing", q, () => go("s-fish"), under); put("sun", "Sun", sun(n), open("tide")); hid(card, false);
  }
  async function ask() {
    if (asking || !at || now() - asked < FRESH) return; asking = true; const was = id;
    for (const [kind, p] of [["air", at.at], ["sea", at.sea]]) { let j; try { j = await T.api(`/api/tab/weather/place?kind=${kind}&lat=${p.lat.toFixed(4)}&lon=${p.lon.toFixed(4)}`); } catch (e) { j = { error: e.message }; } if (id !== was) break; J[kind] = j; if (j.data) D[kind] = j.data; }
    asking = false; if (id === was && ["air", "sea"].every(k => J[k] && !J[k].busy)) asked = now() - (D.air && D.sea ? 0 : FRESH - 60);           // (what didn't come is asked for again in a minute)
  }
  async function tick() {
    clearTimeout(t); if (!on) return; const next = s => { clearTimeout(t); if (on) t = setTimeout(tick, s); };
    try { await Place.load(); } catch (e) { next(3000); return; }
    draw(); if (!at.you && !at.mine && performance.now() < 8000) { next(500); return; }           // (a GPS is given a moment first, or the forecast would be asked for two places)
    await ask(); if (!on) return; draw(); next(!asked ? 900 : at.you || at.mine ? 30000 : 3000);              // (a GPS that starts is soon seen)
  }
  function turn() { const is = cur === "s-sum" && !document.hidden; if (is === on) return; on = is; clearTimeout(t); if (on) t = setTimeout(tick, at ? 0 : 150); }
  const went = window.go; window.go = (id, quiet) => { went(id, quiet); turn(); };
  document.addEventListener("visibilitychange", turn); Place.heard(() => { if (on) tick(); }); turn();
  window.tropoFront = { state: () => ({ at, D, J, asked }), draw };
})();
