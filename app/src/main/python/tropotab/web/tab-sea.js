// tab-sea.js - the sea (Weather > Sea): the swell, the chop, the current, how warm the water is and how much algae is in it, on the map of
// web/tab-field.js; and the words for all of them, which Weather > Today has too
"use strict";
(() => {
  const T = window.tabWeather, X = window.tropoField, { point, knots, KN } = X;
  const metres = v => (v < 0.05 ? "0" : v.toFixed(1)) + "\u00a0m", seconds = v => Math.round(v) + "\u00a0s", one = v => v.toFixed(1);
  // How deep a white disc can be seen in open water, by the algae in it alone: Morel and others 2007 (Remote Sensing of Environment 111), equation 17
  const clear = green => { const x = Math.log10(Math.max(0.03, Math.min(20, green))); return 8.5 - 12.6 * x + 7.36 * x * x - 1.43 * x * x * x; };
  const GREEN = [[0.2, "very little"], [1, "a little, as usual"], [3, "plenty"], [10, "a lot, a bloom"], [1e9, "very much, a thick bloom"]], algae = v => GREEN.find(g => v < g[0])[1];
  // Each in a few words
  const say = {
    metres, seconds, clear, algae,
    swell: (h, to, every) => h < 0.1 ? "Hardly any swell" : "Swell " + metres(h) + (to === null ? "" : " from the " + point(to + 180)) + (every ? ", every " + seconds(every) : ""),
    chop: (h, to, every) => h < 0.05 ? "No chop" : "Chop " + metres(h) + (to === null ? "" : " from the " + point(to + 180)) + (every ? ", every " + seconds(every) : ""),
    current: (v, to) => v < 0.1 ? "Hardly any current" : "Current " + knots(v) + (to === null ? "" : " to the " + point(to)),
    warm: v => "Water " + one(v) + "\u00a0°C", green: v => "Algae: " + algae(v), clearness: v => "Clear to about " + Math.round(clear(v)) + "\u00a0m",
  };
  const ticks = (from, to, step, by = 1) => { const l = []; for (let v = from; v <= to + 1e-9; v += step) l.push([v * by, String(Math.round(v * 10) / 10)]); return l; };
  const layers = [
    { id: "swell", name: "Swell", of: "sea", what: "swell", way: "swell_way", to: false, top: 6, steps: X.STEPS, legend: [["metres", ticks(0, 6, 1)]], most: 4, calm: 0.1 },
    { id: "chop", name: "Chop", of: "sea", what: "chop", way: "chop_way", to: false, top: 3, steps: X.STEPS, legend: [["metres", ticks(0, 3, 0.5)]], most: 2, calm: 0.05 },
    { id: "current", name: "Current", of: "sea", what: "current", way: "current_way", to: true, top: 3 * KN, steps: X.STEPS, legend: [["knots", ticks(0, 3, 0.5, KN)]], most: 2 * KN, calm: 0.1 },
    { id: "warm", name: "Temp", of: "sea", what: "warm", min: 8, top: 26, steps: X.WARM, legend: [["°C", ticks(8, 26, 2)]] },
    { id: "algae", name: "Algae", of: "algae", what: "green", log: true, min: 0.05, top: 20, still: true, steps: X.GREEN, legend: [["mg/m³", [0.1, 0.3, 1, 3, 10].map(v => [v, v])], ["", [[0.1, "Clear"], [0.45, "Usual"], [1.75, "Plenty"], [7, "Bloom"]]]] },
  ];
  const more = T.make("<div class='btns' style='margin-bottom:12px'><button>MPI's shellfish warnings</button></div>");
  more.firstChild.onclick = () => window.open("https://www.mpi.govt.nz/fishing-aquaculture/recreational-fishing/where-unsafe-to-collect-shellfish/shellfish-biotoxin-alerts", "_blank", "noreferrer");
  // [the line under the map, what stands in the fold]
  const HOW = {
    swell: ["Waves that come from far away. The arrows point the way they roll.", "The interval is the time from one wave to the next. The longer it is, the more power they have."],
    chop: ["Short, steep waves that the wind makes here. The arrows point the way they go.", "Chop comes on top of the swell."],
    current: ["Which way the water moves and how fast, including the tide.", "The model works in squares of 8 km. In harbours, channels and around headlands the real current can be stronger, and go another way."],
    warm: ["The temperature of the water at the surface."],
    algae: ["How much algae the satellites see. They can't tell toxic from harmless, so check MPI's warnings before you collect shellfish.", "Gaps from cloud are filled in from the days around it.",
      "How clear the water is comes from the algae in it, out in the open. Close in, surf and river mud make it murkier."],
  };
  window.tropoSea = X.page({
    kind: "sea", base: { sea: "#1a2834", land: "#2b343c", lake: "#222a31", line: "#dfe7eb", halo: "#0a1014a0", cut: true, tall: { n: 0.44 } }, layers, more, moreFor: "algae", ready: () => T.Place.load(),
    // Where you are when that is on the water; else off the place that the tides are for
    home() { const p = T.spot(); if (p && p.live && !T.onLand(p) && !T.Place.mine()) return { lat: p.lat, lon: p.lon, name: "Where you are" }; if (!Tides.ready) return null; const q = T.Place.now(); return { lat: q.sea.lat, lon: q.sea.lon, name: q.wet ? q.title : "Off " + q.name }; },
    read(get, l, p, t) {
      if (T.onLand(p) && !p.name) return { what: "That is land" };
      const f = get("sea"), a = get("algae"), has = k => f && f.has(k), much = k => has(k) ? f.read(k, p, t) : null, goes = (k, of, to) => has(k) ? f.goes(k, of, to, p, t) : null, green = a && a.read("green", p, a.from);
      const swell = has("swell") && say.swell(much("swell"), goes("swell_way", "swell", false), much("every")), chop = has("chop") && say.chop(much("chop"), null, much("chop_every")), current = has("current") && say.current(much("current"), goes("current_way", "current", true)), warm = has("warm") && say.warm(much("warm"));
      const both = (...l) => l.filter(Boolean).join(". ") || " ";
      if (l.id === "swell" && swell) return { what: swell, small: both(chop, current), v: much("swell"), to: much("swell") < 0.1 ? null : goes("swell_way", "swell", false) };
      if (l.id === "chop" && chop) return { what: say.chop(much("chop"), goes("chop_way", "chop", false), much("chop_every")), small: both(swell), v: much("chop"), to: much("chop") < 0.05 ? null : goes("chop_way", "chop", false) };
      if (l.id === "current" && current) return { what: current, small: both(swell, chop), v: much("current"), to: much("current") < 0.1 ? null : goes("current_way", "current", true) };
      if (l.id === "warm" && warm) return { what: warm, small: both(a && say.clearness(green)), v: much("warm") };
      if (l.id === "algae" && a) return { what: say.green(green), small: both(say.clearness(green), warm), v: green };
      return null;
    },
    how: l => HOW[l.id][0],
    about: (l, j, km) => [...HOW[l.id].slice(1), ...(l.still ? [] : ["This is a forecast, not a measurement. It is from the weather services' worldwide models; the current and the temperature are Météo-France's.", `On this map it has a point every ${km} km or so, and is filled in between. It is saved for when you are offline.`])],
    by: l => [...(l.of === "algae" ? ["Algae: chlorophyll from the VIIRS satellites, by ", T.link("NOAA CoastWatch", "https://coastwatch.noaa.gov/"), ". "] : [T.link("Weather data by Open-Meteo.com", "https://open-meteo.com/"), " (", T.link("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/"), "). "]),
      "Coast: LINZ (CC BY 4.0) and Natural Earth. Not for navigation."],
  });
  Object.assign(window.tropoSea, { say });
})();
