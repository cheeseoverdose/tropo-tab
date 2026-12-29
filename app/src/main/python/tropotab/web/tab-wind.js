// tab-wind.js - the wind (Weather > Wind) and its gusts: what of them web/tab-field.js shows on its map, and what is said of a place
"use strict";
(() => {
  const T = window.tabWeather, X = window.tropoField, { point, knots, kmh, KN } = X;
  // Kept in km/h. A gale begins at 34 knots, a storm at 48
  const legend = [["knots", [0, 10, 20, 30, 40, 50, 60].map(v => [v * KN, v])], ["km/h", [0, 20, 40, 60, 80, 100].map(v => [v, v])]];
  const layer = (id, name, what) => ({ id, name, what, of: "wind", way: "way", much: "speed", to: false, top: 120, steps: X.STEPS, legend, most: 70, calm: 2 });
  window.tropoWind = X.page({
    kind: "wind", base: { sea: "#24384d", land: "#24384d", line: "#f4f8fa", halo: "#0a1014b0" }, layers: [layer("wind", "Wind", "speed"), layer("gust", "Gusts", "gust")], ready: () => T.Place.load(),
    // The place that was picked for the whole tab, else where you are
    home() { const p = T.spot(), q = T.Place.mine() && Tides.ready ? T.Place.now() : null; return q && q.mine ? { lat: q.at.lat, lon: q.at.lon, name: q.title } : p && { lat: p.lat, lon: p.lon, name: p.live ? "Where you are" : "Where you were last" }; },
    read(get, l, p, t) {
      const f = get("wind"); if (!f) return null;
      const s = f.read("speed", p, t), g = f.has("gust") ? Math.max(s, f.read("gust", p, t)) : null, to = f.goes("way", "speed", false, p, t), calm = s < 2;
      return { what: calm ? "Calm" : knots(s) + " from the " + point(to + 180), small: [calm ? "" : kmh(s), g === null ? "" : "gusts " + knots(g) + " (" + kmh(g) + ")"].filter(Boolean).join(", "), v: l.id === "gust" && g !== null ? g : s, to: calm ? null : to };
    },
    how: () => "The arrows point the way the wind blows, and a longer one is a stronger wind. It is a forecast for 10 metres above the ground, not a measurement: behind hills, in valleys, in bays and between islands the real wind can be quite different.",
    by: (l, j, km) => [T.link("Weather data by Open-Meteo.com", "https://open-meteo.com/"), " (", T.link("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/"), j.best ? "), the best of the weather services' models for here." : "), from the worldwide model of the European weather centre, ECMWF: new every six hours.",
      ` On this map it is taken every ${km} km or so, and worked out in between. Coast: LINZ (CC BY 4.0) and Natural Earth.`],
  });
})();
