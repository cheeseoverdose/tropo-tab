#!/usr/bin/env node
// weather_data.js - makes what the Weather tab has with it on the tablet, so that it needs no network for it:
//
//   web/tides.json      the tides' waves at 87 ports of New Zealand and how 182 more places go by those
//   web/wx-coast.json   the coast, the large lakes and some towns, for the radar and the satellite pictures to lie under
//
//   node tools/weather_data.js <tidedata.inc> <secondary ports.csv> <land-10m.json>
//
// tidedata.inc is Tropo Deck's (main/p4/ on its branch t-display-p4, where tools/tides.py works it out of LINZ's tide tables, CC BY
// 4.0): of it the 87 ports are taken. secondary ports.csv is the table of LINZ's Nautical Almanac (CC BY 4.0) for the places in
// between, as its page of tide predictions has it, "Secondary ports 2026-27". land-10m.json is Natural Earth's land, public domain, from
// npm's world-atlas 2: it is used for all but the North Island, whose coast is the app's own map's (tropo-pi/pi/maps/basemap.bin: LINZ, CC BY 4.0).
"use strict";
const fs = require("fs"), path = require("path");
const TOP = path.dirname(__dirname), WEB = path.join(TOP, "app/src/main/python/tropotab/web");
const L = require(path.join(TOP, "tropo-pi/pi/map.js")).lib;

// --- The tides ---
function tides(file, more) {
  const text = fs.readFileSync(file, "utf8"), part = name => {
    const at = text.indexOf(name), from = text.indexOf("= {", at) + 2;
    if (at < 0) throw new Error("no " + name + " in " + file);
    return text.slice(from, text.indexOf("\n};", from) + 2).replace(/\/\/.*$/gm, "");
  };
  // C's lists as JSON's: braces are brackets, a float has no f, and no list ends with a comma
  const read = name => JSON.parse(part(name).replace(/\{/g, "[").replace(/\}/g, "]").replace(/(\d)f\b/g, "$1").replace(/,(\s*\])/g, "$1"));
  const node = read("node[KINDS][3]"), wave = read("wave[WAVES]"), port = read("port[PORTS][WAVES][2]"), place = read("place[PLACES]");
  if (wave.length !== 64 || port.length !== 87 || place.length !== 192 || port.some(p => p.length !== 64)) throw new Error("the tides aren't as they were");
  // (some of them are known by the island they are on)
  const ON = { "Huruhi Harbour": "Great Mercury Island", "Korotiti Bay": "Great Barrier Island", "Rangatira Point": "Kapiti Island", "Man o'War Bay": "Waiheke Island", "Matiatia Bay": "Waiheke Island", "Flour Cask Bay": "Stewart Island" };
  const own = place.slice(0, port.length).map(([name, la, lo, , , , mean]) => [ON[name] ? name + " - " + ON[name] : name, Math.round(la / 1e3) / 1e4, Math.round(lo / 1e3) / 1e4, -1, 0, 0, mean, 1, 0]);
  return {
    credit: "Worked out of LINZ's tide tables and Nautical Almanac (Toitū Te Whenua Land Information New Zealand, CC BY 4.0)",
    node, wave: wave.map(w => [...w.slice(0, 5), w[5]]), port: port.map(p => p.flat()), place: [...own, ...between(more, own)],
  };
}
// The places in between, each by the port that the Almanac has it under: so many minutes later at high and at low water, its mean level, how
// large its tide is next to that port's, and whether that is only roughly known. Those with no such numbers are left out; so are those
// that lie beside a port with tides of its own, or beside each other, and the islands far to the south
const AREA = { "Awanui River": 1, "Banks Peninsula": 1, "Bay of Islands": 1, "Cavalli Islands": 1, "Chatham Islands": 1, "Cook Strait": 1, "Cook Strait - North Island": "Cook Strait", "Cook Strait - South Island": "Cook Strait",
  "Croisilles Harbour": 1, "Doubtful Sound / Patea": "Doubtful Sound", "Great Barrier Island (Aotea Island)": "Great Barrier Island", "Hokianga Harbour": 1, "Houhora Harbour": 1, "Kaikiekie / Bradshaw Sound": "Bradshaw Sound", "Kaipara Harbour": 1,
  "Kawau Island": 1, "Kenepuru Sound": 1, "Kermadec Islands - Raoul Island": "Raoul Island", "Manawatāwhi / Three Kings Islands": "Three Kings Islands", "Manukau Harbour": 1, "Milford Sound / Piopiotahi": "Milford Sound", "Mokohinau Islands": 1,
  "Pārengarenga Harbour": 1, "Pelorus Sound / Te Hoiere": "Pelorus Sound", "Queen Charlotte Sound / Tōtaranui": "Queen Charlotte Sound", "Rakituma / Preservation Inlet": "Preservation Inlet", "Rangaunu Harbour": 1,
  "Rangitoto ki te Tonga / D’Urville Island": "D'Urville Island", "Stewart Island / Rakiura": "Stewart Island", "Taiari / Chalky Inlet": "Chalky Inlet", "Tamatea / Dusky Sound": "Dusky Sound", "Tasman Bay / Te Tai-o-Aorere": "Tasman Bay",
  "Te Aumiti / French Pass": "French Pass", "Te Awa-o-Tū / Thompson Sound": "Thompson Sound", "Te Awaroa / Long Sound": "Long Sound", "Te Puaitaha / Breaksea Sound": "Breaksea Sound", "Whangaruru Harbour": 1 };
const KNOWN = ["Kerikeri", "Russell", "Waitangi", "Kohukohu", "Ōmāpere", "Rawene", "Motueka", "Cape Campbell", "Cape Palliser / Mātakitaki-a-Kupe"];         // (these need nothing after them)
function between(file, own) {
  const cells = l => { const out = [""]; let quoted = false; for (const c of l) if (c === '"') quoted = !quoted; else if (c === "," && !quoted) out.push(""); else out[out.length - 1] += c; return out.map(c => c.replace(/\s+/g, " ").trim()); };
  const lines = fs.readFileSync(file, "utf8").replace(/^\ufeff/, "").split(/\r?\n/).slice(3).map(cells), out = [], far = (a, b) => Math.hypot((a[1] - b[1]) * 111.2, (((a[2] - b[2] + 540) % 360) - 180) * 111.2 * Math.cos((a[1] + b[1]) * Math.PI / 360));
  const minutes = s => { const m = /^([+-]?)(\d\d)(\d\d)$/.exec(s); return m ? (m[1] === "-" ? -1 : 1) * (60 * m[2] + Number(m[3])) : null; }, metres = s => /^\d+(\.\d+)?$/.test(s) ? Number(s) : null, four = v => Math.round(v * 1e4) / 1e4;
  let by = -1, area = "";
  for (const c of lines) {
    if (!c[0]) { area = c[1] || area; continue; }
    const la = -(Number(c[2]) + c[3] / 60), lo = (Number(c[4]) + parseFloat(c[5]) / 60) * (/W/.test(c[5]) ? -1 : 1);
    if (/^hhmm/.test(c[6])) { by = own.findIndex(p => p[0] === c[1]); area = ""; if (by < 0) throw new Error("no port " + c[1]); continue; }
    const at = [minutes(c[6]), minutes(c[8]), metres(c[14]), metres(c[15])]; if (at.includes(null) || la < -49) continue;
    if (c[1] === "Paparoa Point") continue;             // (of Pelorus Sound, but its longitude there is one 75 km from it)
    const its = AREA[area] === 1 ? area : AREA[area], name = its && !KNOWN.includes(c[1]) && !c[1].includes(its.startsWith("Bay") ? its : its.split(" ")[0]) ? c[1].split(" - ")[0] + " - " + its : c[1], p = [name, four(la), four(lo), by, at[0], at[1], at[2], at[3], c.slice(12, 20).some(x => x.includes("*")) ? 1 : 0];
    if (!own.some(q => far(p, q) <= 4 || q[0] === p[0]) && !out.some(q => far(p, q) <= 2)) out.push(p);
  }
  if (out.length < 150 || new Set([...own, ...out].map(p => p[0])).size !== own.length + out.length) throw new Error("the secondary ports aren't as they were: " + out.length);
  return out;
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

// Names to tell a spot by, "12 km north of Whitianga": the towns of the app's own map, as they are spelt now; islands; and the towns of the rest of
// the country. What that map hasn't got has a fourth: how large it is (0 the largest), for the map that a spot is picked on
const SPELT = { "Hawera": "Hāwera", "Kororareka": "Russell", "Kumeu": "Kumeū", "Matata": "Matatā", "Ngaruawahia": "Ngāruawāhia", "Oakura": "Ōakura", "Opotiki": "Ōpōtiki", "Opunake": "Ōpunake", "Otaki": "Ōtaki", "Paekakariki": "Paekākāriki",
  "Pokeno": "Pōkeno", "Putaruru": "Putāruru", "Taupo": "Taupō", "Tirau": "Tīrau", "Turangi": "Tūrangi", "Waihi": "Waihī", "Whakatane": "Whakatāne", "Whangamata": "Whangamatā", "Whangaparaoa": "Whangaparāoa", "Whangarei": "Whangārei" };
const SUBURB = ["Flat Bush", "Manukau", "North Shore", "Temple View", "Te Whai-taranui-a-Whare-", "Waitakere", "Wharewaka"];
const SOUTH = [["Christchurch", -43.532, 172.636, 0], ["Dunedin", -45.874, 170.504, 0], ["Invercargill", -46.413, 168.347, 0], ["Nelson", -41.271, 173.284, 0], ["Queenstown", -45.031, 168.663, 0], ["Blenheim", -41.514, 173.96, 1], ["Greymouth", -42.45, 171.208, 0],
  ["Kaikōura", -42.4, 173.681, 1], ["Westport", -41.753, 171.6, 1], ["Timaru", -44.397, 171.255, 1], ["Oamaru", -45.098, 170.971, 1], ["Te Anau", -45.414, 167.718, 1], ["Wānaka", -44.703, 169.132, 1], ["Haast", -43.881, 169.042, 1], ["Oban", -46.899, 168.128, 1], ["Milford Sound", -44.671, 167.926, 1],
  ["Picton", -41.29, 174.008, 1], ["Hokitika", -42.717, 170.967, 1], ["Franz Josef", -43.388, 170.183, 2], ["Ashburton", -43.9, 171.747, 1], ["Alexandra", -45.249, 169.38, 2], ["Cromwell", -45.046, 169.2, 2], ["Balclutha", -46.234, 169.75, 2], ["Gore", -46.103, 168.944, 2], ["Motueka", -41.108, 173.011, 2],
  ["Tākaka", -40.859, 172.806, 2], ["Murchison", -41.803, 172.325, 2], ["Hanmer Springs", -42.523, 172.829, 2], ["Akaroa", -43.804, 172.968, 2], ["Twizel", -44.258, 170.1, 2]];
const ISLES = [["Aldermen Islands", -36.967, 176.092, 1], ["Cuvier Island", -36.435, 175.771, 2], ["Great Barrier Island", -36.2, 175.42, 1], ["Great Mercury Island", -36.617, 175.785, 1], ["Hen and Chicken Islands", -35.93, 174.73, 2], ["Kapiti Island", -40.855, 174.915, 2],
  ["Kawau Island", -36.42, 174.85, 2], ["Little Barrier Island", -36.199, 175.083, 2], ["Mayor Island", -37.287, 176.253, 1], ["Mōtītī Island", -37.632, 176.42, 2], ["Poor Knights Islands", -35.478, 174.736, 1], ["Red Mercury Island", -36.627, 175.935, 2], ["Waiheke Island", -36.8, 175.1, 2]];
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
    land: [...north.map(r => pack(thin(r, 0.002))), ...small.map(pack), ...south.map(r => pack(thin(r, 0.008)))], south: north.length + small.length,         // (from there on it is what the app's own map hasn't got)
    lakes: lakes.map(r => pack(thin(r, 0.003))),
    names: [...m.points.filter(p => p.kind === 0 && p.cls <= 2 && !SUBURB.includes(p.name)).map(p => [SPELT[p.name] || p.name, Math.round(p.la * 1000) / 1000, Math.round(p.lo * 1000) / 1000]), ...ISLES, ...SOUTH],
    // [name, latitude, longitude, on which maps: n the near one, i the North Island's, z New Zealand's, where its name goes: to the
    // right, to the left, above, below]
    towns: [["Whitianga", -36.833, 175.70, "ni", "r"], ["Coromandel", -36.761, 175.496, "n", "l"], ["Thames", -37.138, 175.54, "n", "l"], ["Whangamatā", -37.21, 175.874, "n", "r"],
      ["Tauranga", -37.68, 176.168, "ni", "r"], ["Whakatāne", -37.957, 176.983, "n", "a"], ["Whakatāne", -37.957, 176.983, "i", "r"], ["Ōpōtiki", -38.007, 177.287, "n", "b"], ["Rotorua", -38.132, 176.248, "ni", "r"], ["Hamilton", -37.778, 175.29, "ni", "l"],
      ["Auckland", -36.848, 174.763, "n", "b"], ["Auckland", -36.848, 174.763, "iz", "l"], ["Te Kaha", -37.74, 177.68, "n", "r"], ["Hicks Bay", -37.59, 178.31, "n", "l"], ["Whangārei", -35.726, 174.323, "i", "l"], ["Taupō", -38.693, 176.077, "i", "r"], ["Gisborne", -38.663, 178.018, "i", "l"],
      ["Napier", -39.49, 176.926, "i", "l"], ["New Plymouth", -39.056, 174.075, "i", "r"], ["Whanganui", -39.933, 175.039, "i", "r"], ["Wellington", -41.292, 174.777, "iz", "r"],
      ["Nelson", -41.271, 173.284, "z", "l"], ["Christchurch", -43.532, 172.636, "z", "r"], ["Dunedin", -45.874, 170.504, "z", "r"], ["Invercargill", -46.413, 168.347, "z", "r"], ["Whitianga", -36.833, 175.70, "z", "r"]],
  };
}

const [, , inc, ports, land] = process.argv;
if (!inc || !ports || !land) { console.error("node tools/weather_data.js <tidedata.inc> <secondary ports.csv> <land-10m.json>"); process.exit(2); }
for (const [name, v] of [["tides.json", tides(inc, ports)], ["wx-coast.json", coast(land)]]) {
  const text = JSON.stringify(v) + "\n";
  fs.writeFileSync(path.join(WEB, name), text);
  console.log(name, text.length, "bytes");
}
