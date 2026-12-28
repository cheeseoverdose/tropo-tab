#!/usr/bin/env node
// weather_data.js - makes what the Weather tab has with it on the tablet, so that it needs no network for it:
//
//   web/tides.json      the tides' waves at 87 ports of New Zealand and how 105 more places go by those
//   web/wx-coast.json   the coast, the large lakes and some towns, for the radar and the satellite pictures to lie under
//
//   node tools/weather_data.js <tidedata.inc> <land-10m.json>
//
// tidedata.inc is Tropo Deck's (main/p4/ on its branch t-display-p4, where tools/tides.py works it out of LINZ's tide tables and
// Nautical Almanac, CC BY 4.0). land-10m.json is Natural Earth's land, public domain, from npm's world-atlas 2: it is used for all
// but the North Island, whose coast is the app's own map's (tropo-pi/pi/maps/basemap.bin: LINZ, CC BY 4.0).
"use strict";
const fs = require("fs"), path = require("path");
const TOP = path.dirname(__dirname), WEB = path.join(TOP, "app/src/main/python/tropotab/web");
const L = require(path.join(TOP, "tropo-pi/pi/map.js")).lib;

// --- The tides ---
function tides(file) {
  const text = fs.readFileSync(file, "utf8"), part = name => {
    const at = text.indexOf(name), from = text.indexOf("= {", at) + 2;
    if (at < 0) throw new Error("no " + name + " in " + file);
    return text.slice(from, text.indexOf("\n};", from) + 2).replace(/\/\/.*$/gm, "");
  };
  // C's lists as JSON's: braces are brackets, a float has no f, and no list ends with a comma
  const read = name => JSON.parse(part(name).replace(/\{/g, "[").replace(/\}/g, "]").replace(/(\d)f\b/g, "$1").replace(/,(\s*\])/g, "$1"));
  const node = read("node[KINDS][3]"), wave = read("wave[WAVES]"), port = read("port[PORTS][WAVES][2]"), place = read("place[PLACES]");
  if (wave.length !== 64 || port.length !== 87 || place.length !== 192 || port.some(p => p.length !== 64)) throw new Error("the tides aren't as they were");
  return {
    credit: "Worked out of LINZ's tide tables and Nautical Almanac (Toitū Te Whenua Land Information New Zealand, CC BY 4.0)",
    node, wave: wave.map(w => [...w.slice(0, 5), w[5]]), port: port.map(p => p.flat()),
    place: place.map(([name, la, lo, ref, hw, lw, mean, ratio, about]) => [name, Math.round(la / 1e3) / 1e4, Math.round(lo / 1e3) / 1e4, ref, hw, lw, mean, ratio, about ? 1 : 0]),
  };
}

// --- The coast ---
// A line with no more points than it needs to be within that many degrees of itself (Douglas and Peucker's)
function thin(xy, off) {
  const keep = new Uint8Array(xy.length), todo = [[0, xy.length - 1]];
  keep[0] = keep[xy.length - 1] = 1;
  while (todo.length) {
    const [a, b] = todo.pop(), [ax, ay] = xy[a], [bx, by] = xy[b], k = Math.cos(ay * Math.PI / 180), dx = (bx - ax) * k, dy = by - ay, d2 = dx * dx + dy * dy;
    let far = 0, at = -1;
    for (let i = a + 1; i < b; i++) {
      const px = (xy[i][0] - ax) * k, py = xy[i][1] - ay, t = d2 ? Math.max(0, Math.min(1, (px * dx + py * dy) / d2)) : 0, d = Math.hypot(px - t * dx, py - t * dy);
      if (d > far) { far = d; at = i; }
    }
    if (far > off) { keep[at] = 1; todo.push([a, at], [at, b]); }
  }
  return xy.filter((_, i) => keep[i]);
}
// In thousandths of a degree, the first point and then the steps
function pack(xy) {
  const out = [];
  let x = 0, y = 0;
  for (const [lo, la] of xy) {
    const X = Math.round(lo * 1000), Y = Math.round(la * 1000);
    if (out.length && X === x && Y === y) continue;
    out.push(X - x, Y - y); x = X; y = Y;
  }
  return out;
}
const area = xy => Math.abs(xy.reduce((s, [x, y], i) => { const [u, v] = xy[(i + 1) % xy.length]; return s + x * v - u * y; }, 0)) / 2;       // (square degrees: 1 is some 9800 km² here)
const within = ([x, y], xy) => xy.reduce((on, [ax, ay], i) => { const [bx, by] = xy[(i + 1) % xy.length]; return (ay > y) !== (by > y) && x < (bx - ax) * (y - ay) / (by - ay) + ax ? !on : on; }, false);
const box = xy => xy.reduce((b, [x, y]) => [Math.min(b[0], x), Math.min(b[1], y), Math.max(b[2], x), Math.max(b[3], y)], [999, 999, -999, -999]);

// Natural Earth's: rings of arcs, the arcs in steps (TopoJSON)
function world(file) {
  const t = JSON.parse(fs.readFileSync(file, "utf8")), [kx, ky] = t.transform.scale, [tx, ty] = t.transform.translate;
  const arcs = t.arcs.map(a => { let x = 0, y = 0; return a.map(([dx, dy]) => [(x += dx) * kx + tx, (y += dy) * ky + ty]); });
  const rings = [];
  for (const g of t.objects.land.geometries || [t.objects.land]) for (const poly of g.type === "Polygon" ? [g.arcs] : g.arcs) for (const ring of poly)
    rings.push(ring.flatMap((i, n) => { const a = i < 0 ? arcs[~i].slice().reverse() : arcs[i]; return n ? a.slice(1) : a; }));
  return rings;
}

function coast(land) {
  const b = fs.readFileSync(path.join(TOP, "tropo-pi/pi/maps/basemap.bin")), m = L.readBasemap(b.buffer.slice(b.byteOffset, b.byteOffset + b.length));
  const ll = r => { const o = []; for (let i = 0; i < r.xy.length; i += 2) { const [la, lo] = L.ungrid(r.xy[i], r.xy[i + 1]); o.push([lo, la]); } return o; };
  // A ring inside the island's own is a lake: those of 10 km² and more that aren't a river held back. One outside it is an island
  const all = m.rings.filter(r => !r.outline).map(ll).sort((p, q) => q.length - p.length), isle = r => r === all[0] || !within(r[0], all[0]), size = r => { const q = box(r); return (q[2] - q[0]) * (q[3] - q[1]); };
  const north = all.filter(r => isle(r) && area(r) > 0.00004), lakes = all.filter(r => !isle(r) && area(r) > Math.max(0.001, 0.2 * size(r)));
  // The rest of the country, and what else is in the widest picture: not what the North Island's own map has
  const its = north.map(box), south = world(land).filter(r => {
    const q = box(r), mx = (q[0] + q[2]) / 2, my = (q[1] + q[3]) / 2;
    return q[0] > 157 && q[2] < 180 && q[3] > -50 && q[1] < -27 && !its.some(i => mx > i[0] && mx < i[2] && my > i[1] && my < i[3] && !(mx < 174.45 && my < -40.4));
  });
  // The Aldermen, which its map leaves out: a ring of about the right size at the right place
  const round = (la, lo, km) => Array.from({ length: 11 }, (_, i) => { const a = i * Math.PI / 5; return [lo + km / 111.3 / Math.cos(la * Math.PI / 180) * Math.sin(a), la + km / 111.3 * Math.cos(a)]; });
  const small = [round(-36.97, 176.09, 1.0)];
  return {
    credit: "The North Island's coast and lakes: LINZ, CC BY 4.0. The rest: Natural Earth",
    land: [...north.map(r => pack(thin(r, 0.002))), ...small.map(pack), ...south.map(r => pack(thin(r, 0.008)))],
    lakes: lakes.map(r => pack(thin(r, 0.003))),
    // [name, latitude, longitude, on which maps: n the near one, i the North Island's, z New Zealand's, where its name goes: to the
    // right, to the left, above, below]
    towns: [["Whitianga", -36.833, 175.70, "ni", "r"], ["Coromandel", -36.761, 175.496, "n", "l"], ["Thames", -37.138, 175.54, "n", "l"], ["Whangamatā", -37.21, 175.874, "n", "r"],
      ["Tauranga", -37.68, 176.168, "ni", "r"], ["Whakatāne", -37.957, 176.983, "n", "a"], ["Whakatāne", -37.957, 176.983, "i", "r"], ["Ōpōtiki", -38.007, 177.287, "n", "b"], ["Rotorua", -38.132, 176.248, "ni", "r"], ["Hamilton", -37.778, 175.29, "ni", "l"],
      ["Auckland", -36.848, 174.763, "n", "b"], ["Auckland", -36.848, 174.763, "iz", "l"], ["Te Kaha", -37.74, 177.68, "n", "r"], ["Hicks Bay", -37.59, 178.31, "n", "l"], ["Whangārei", -35.726, 174.323, "i", "l"], ["Taupō", -38.693, 176.077, "i", "r"], ["Gisborne", -38.663, 178.018, "i", "l"],
      ["Napier", -39.49, 176.926, "i", "l"], ["New Plymouth", -39.056, 174.075, "i", "r"], ["Whanganui", -39.933, 175.039, "i", "r"], ["Wellington", -41.292, 174.777, "iz", "r"],
      ["Nelson", -41.271, 173.284, "z", "l"], ["Christchurch", -43.532, 172.636, "z", "r"], ["Dunedin", -45.874, 170.504, "z", "r"], ["Invercargill", -46.413, 168.347, "z", "r"], ["Whitianga", -36.833, 175.70, "z", "r"]],
  };
}

const [, , inc, land] = process.argv;
if (!inc || !land) { console.error("node tools/weather_data.js <tidedata.inc> <land-10m.json>"); process.exit(2); }
for (const [name, v] of [["tides.json", tides(inc)], ["wx-coast.json", coast(land)]]) {
  const text = JSON.stringify(v) + "\n";
  fs.writeFileSync(path.join(WEB, name), text);
  console.log(name, text.length, "bytes");
}
