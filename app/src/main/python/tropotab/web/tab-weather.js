// tab-weather.js - the Weather tab, on the bar beside GPS, and what is under its row of buttons: Today and Tomorrow, all of it at a glance
// (web/tab-today.js); the wind and the sea (web/tab-wind.js, web/tab-sea.js); the tides, with the sun and the moon; the rain, by radar (web/tab-rain.js)
// and from the satellite; what is of use to a radio, William Hepburn's ducting maps and the sun's storms, each only once it is switched on under More > Weather
// pages; and the Kestrel as it was under More. The fishing almanac (web/tab-fish.js) goes by the same place and has a page of its own, beside it on the bar.
// A storm that GPS may feel is told over every page until it is closed. It comes after
// the page's script, tab.js, tides.js and sunmoon.js, and uses their functions. The tides, the sun and the moon are worked out here; the rest is
// asked of the panel (weather.py, fields.py) while it is looked at, and the radar's and the satellite's pictures straight of who makes them.
"use strict";
(() => {
  const APP = window.TropoTab || null, NZ = "Pacific/Auckland", sec = $("s-wx");
  const make = html => { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstChild; };
  const note = (...a) => { const p = make("<p class='note'></p>"); p.append(...a); return p; };
  // At the foot of a page: how it works and what to mind, shut until it is wanted. Who the data is from stands under it, in the open
  const about = (name, ...what) => { const c = make("<div class='card'><details class='fold'><summary><span class='h'></span></summary></details></div>"); c.querySelector(".h").textContent = name; c.firstChild.append(...what.map(w => typeof w === "string" ? note(w) : w)); return c; };
  const kept = k => { try { return localStorage.getItem(k); } catch (e) { return null; } };
  const keep = (k, v) => { try { if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch (e) { /* no storage */ } };
  // The buttons, in two rows upright; and under one with several parts, those. What the weather does first, then the sea, then what is of use to a radio
  const GROUPS = [["today", "Today"], ["next", "Tomorrow"], ["wind", "Wind"], ["rain", "Rain", ["rad", "Radar"], ["sat", "Satellite"]], ["kes", "Kestrel"], ["tide", "Tides"], ["sea", "Sea"], ["sun", "Solar"], ["duct", "Ducting"]];
  const MAYBE = { sun: false, duct: false };        // those that aren't there until they are switched on
  const ICONS = { today: '<circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.600 5.600l1.500 1.500M16.900 16.900l1.500 1.500M18.400 5.600l-1.500 1.500M7.100 16.900l-1.500 1.500"/>', next: '<rect x="4" y="5.500" width="16" height="14.500" rx="2"/><path d="M4 10h16M8.500 3v4M15.500 3v4M10 15h5M13 13l2 2-2 2"/>',
    wind: '<path d="M3 9h10.500a2.700 2.700 0 1 0-2.600-3.500M3 13h15a2.700 2.700 0 1 1-2.600 3.500M3 17h7"/>', rain: '<path d="M7.200 14.500h9.300a3.700 3.700 0 0 0 .6-7.350 5.400 5.400 0 0 0-10.300-1.250A4.350 4.350 0 0 0 7.200 14.500zM8.500 18l-1 2.500M12.500 18l-1 2.500M16.500 18l-1 2.500"/>',
    kes: '<path d="M10 14V5a2 2 0 0 1 4 0v9a4 4 0 1 1-4 0z"/><path d="M12 9v7"/>', tide: '<path d="M3 15c2 0 2-1.500 4.500-1.500S10 15 12 15s2.500-1.500 4.500-1.500S19 15 21 15M3 19.500c2 0 2-1.500 4.500-1.500s2.500 1.500 4.500 1.500 2.500-1.500 4.500-1.500 2.500 1.500 4.500 1.500M12 10.500V3M9 6l3-3 3 3"/>',
    sea: '<path d="M3 8c2 0 2-1.500 4.500-1.500S10 8 12 8s2.500-1.500 4.500-1.500S19 8 21 8M3 13c2 0 2-1.500 4.500-1.500S10 13 12 13s2.500-1.500 4.500-1.500S19 13 21 13M3 18c2 0 2-1.500 4.500-1.500S10 18 12 18s2.500-1.500 4.500-1.500S19 18 21 18"/>', fish: '<path d="M3 12c3-4.500 7.500-6 11.500-4.500 2 .8 3 1.800 3.900 2.900L21.500 7.500v9l-3.100-2.900c-.9 1.100-1.900 2.100-3.900 2.900C10.500 18 6 16.500 3 12zM8 11v.01"/>',
    sun: '<path d="M13.500 2.500L5 13.500h6l-1 8 8.500-11.500h-6z"/>', duct: '<circle cx="12" cy="10" r="1.700"/><path d="M12 12v9M8.500 21h7M8.600 13.400a4.800 4.800 0 0 1 0-6.800M15.400 6.600a4.800 4.800 0 0 1 0 6.800M5.800 16.200a8.800 8.800 0 0 1 0-12.400M18.200 3.800a8.800 8.800 0 0 1 0 12.400"/>' };
  // ... and of what has none there
  const MORE = { swell: ICONS.sea, current: '<path d="M4 8h12M12.500 4.500L16 8l-3.500 3.500M20 16H8M11.500 12.500L8 16l3.500 3.500"/>', water: '<path d="M12 3.500c3.500 4.200 5.500 7 5.500 10a5.500 5.500 0 0 1-11 0c0-3 2-5.800 5.500-10z"/>', press: '<path d="M4.800 17.500a8.500 8.500 0 1 1 14.400 0M12 13.500l3.800-4.800"/><circle cx="12" cy="13.500" r="1.200"/>',
    moon: '<path d="M19.500 14.200A8 8 0 1 1 9.800 4.500a6.300 6.300 0 0 0 9.700 9.700z"/>', sunset: '<path d="M3 18.500h18M6.500 18.500a5.500 5.500 0 0 1 11 0M12 5v4M4.800 10.300l1.700 1.700M19.200 10.300l-1.700 1.700"/>' };
  const icon = k => make(`<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">${MORE[k] || ICONS[k]}</svg>`);
  const PARTS = GROUPS.flatMap(([id, name, ...more]) => more.length ? more : [[id, name]]), groupOf = id => GROUPS.find(g => g[0] === id || g.slice(2).some(p => p[0] === id));
  const P = {};                         // what each does when it is opened and left: { start, stop }
  let part = PARTS.some(p => p[0] === kept("wx.part")) ? kept("wx.part") : "today", live = null, online = true, free = false, since = "";

  // The time in New Zealand, wherever the tablet thinks it is: the tides, the maps and the storms are all told by it
  const f12 = new Intl.DateTimeFormat("en-NZ", { timeZone: NZ, hour: "numeric", minute: "2-digit", hour12: true }), fHour = new Intl.DateTimeFormat("en-NZ", { timeZone: NZ, hour: "numeric", hour12: true }),
    fDay = new Intl.DateTimeFormat("en-NZ", { timeZone: NZ, weekday: "short", day: "numeric", month: "short" }), fWeek = new Intl.DateTimeFormat("en-NZ", { timeZone: NZ, weekday: "short" }),
    fKey = new Intl.DateTimeFormat("en-CA", { timeZone: NZ, year: "numeric", month: "2-digit", day: "2-digit" });
  const clockAt = t => f12.format(t * 1000), sunAt = t => clockAt(t + 30), hourAt = t => fHour.format(t * 1000), keyOf = t => fKey.format(t * 1000), now = () => Date.now() / 1000;
  const keyPlus = (k, n) => new Date(Date.parse(k + "T12:00:00Z") + n * 864e5).toISOString().slice(0, 10);
  const dayText = k => { const d = keyOf(now()); return k === d ? "Today" : k === keyPlus(d, 1) ? "Tomorrow" : k === keyPlus(d, -1) ? "Yesterday" :
    new Date(k + "T12:00:00Z").toLocaleDateString("en-NZ", { timeZone: "UTC", weekday: "short", day: "numeric", month: "short" }); };
  const said = t => (keyOf(t) === keyOf(now()) ? "" : keyOf(t) === keyPlus(keyOf(now()), 1) ? "tomorrow " : fWeek.format(t * 1000) + " ") + clockAt(t);
  // From one hour to another: "from 10 am to 7 pm tomorrow", "from Wed 10 am to Thu 7 am"
  const dayWord = k => k === keyOf(now()) ? "today" : k === keyPlus(keyOf(now()), 1) ? "tomorrow" : k === keyPlus(keyOf(now()), -1) ? "yesterday" : "on " + dayText(k).split(",")[0];
  const between = (a, b) => keyOf(a) === keyOf(b - 1) ? `from ${hourAt(a)} to ${keyOf(b) === keyOf(a) ? hourAt(b) : "midnight"} ${dayWord(keyOf(a))}` : `from ${fWeek.format(a * 1000)} ${hourAt(a)} to ${fWeek.format(b * 1000)} ${hourAt(b)}`;
  const span = s => { const m = Math.max(1, Math.round(s / 60)), h = Math.floor(m / 60); return h ? h + " h" + (m % 60 ? " " + m % 60 + " min" : "") : m + " min"; };
  const link = (text, url) => { const a = make("<a target='_blank' rel='noreferrer'></a>"); a.textContent = text; a.href = url; return a; };
  // Where you are: { lat, lon, live: true } while a GPS says it (the radio's, the tablet's own or a phone's: tab-gps.js), else where one last did
  // { lat, lon, t }, else null. The tides go by Whitianga then
  let put = 0;
  function spot() {
    const L = window.drawGpsLink.L || {}, i = L.info || {}, live = !!gfix && (i.flags || []).includes("fix") && (!!L.from || ["connected", "copying", "up to date"].includes(L.state));
    if (live && Math.abs(Date.now() - put) > 60000) { put = Date.now(); keep("wx.at", JSON.stringify({ lat: gfix.lat, lon: gfix.lon, t: Math.round(now()) })); }
    if (gfix) return live ? { lat: gfix.lat, lon: gfix.lon, live } : { lat: gfix.lat, lon: gfix.lon, t: (i.fix || {}).time || null };
    try { const v = JSON.parse(kept("wx.at")); if (v && isFinite(v.lat) && isFinite(v.lon)) return { lat: v.lat, lon: v.lon, t: v.t || null }; } catch (e) { /* none */ } return null;
  }
  const here = () => spot() || { lat: -36.8333, lon: 175.7, guess: true };

  // --- Its place: on the bar, and no longer a row under More ---
  const button = make(`<button data-s="s-wx" id="tab-wx"><svg viewBox="0 0 24 24"><path d="M7.200 19.500h9.300a3.700 3.700 0 0 0 .6-7.350 5.400 5.400 0 0 0-10.300-1.250A4.350 4.350 0 0 0 7.200 19.500z"/>
    <path d="M12.500 5.200a4 4 0 0 1 6.900 3.900M16 2v.9M21.300 4.300l-.7.6M22 9.300h-.9"/></svg>Weather<span class="badge" id="n-wx" hidden>!</span></button>`);
  button.onclick = () => go("s-wx");
  document.querySelector('nav button[data-s="s-gps"]').after(button);
  // ... and beside it the fishing almanac's
  const fish = make(`<button data-s="s-fish" id="tab-fs"><svg viewBox="0 0 24 24">${ICONS.fish}</svg>Fishing</button>`); fish.onclick = () => go("s-fish"); button.after(fish);
  sec.after(make("<section id='s-fish' data-title='Fishing'><div class='wx-part' id='wx-fish'></div></section>"));
  document.querySelector('#s-more a[data-go="s-wx"]').classList.add("tab-gone");       // (the page still writes in it)
  document.querySelector('#nav-more [data-s="s-wx"]').remove();
  delete sec.dataset.tab; sec.dataset.title = "Weather";
  const row = document.querySelector('#s-sum a[data-go="s-wx"]');       // the Summary's line has what the Kestrel reads
  row.addEventListener("click", () => pick("kes"), true);

  const seg = make("<div class='seg3' id='wx-seg' role='tablist'></div>"), sub = make("<div class='seg3' id='wx-sub' role='tablist'></div>"), kes = make("<div class='wx-part' id='wx-kes'></div>");
  kes.append(...sec.childNodes); sec.append(seg, sub);
  const tabButton = (id, name) => { const b = make("<button role='tab'></button>"); b.dataset.p = id; b.textContent = name; b.onclick = () => pick(id); return b; };
  for (const [id, name] of GROUPS) { const b = tabButton(id, name); b.prepend(icon(id)); seg.append(b); }
  for (const [id] of PARTS) sec.append(id === "kes" ? kes : make(`<div class="wx-part" id="wx-${id}"></div>`));
  seg.querySelector("[data-p=sun]").append(make("<span class='badge' id='wx-sunb' hidden>!</span>"));
  P.kes = {};
  // One of the parts; or a button with several, and then the one of them that was open last
  function pick(id) {
    if (id === "fish") { go("s-fish"); return; }
    const g = groupOf(id), more = g.slice(2).map(p => p[0]);
    if (more.length && !more.includes(id)) id = more.includes(kept("wx.last." + g[0])) ? kept("wx.last." + g[0]) : more[0];
    part = id; since = keyOf(now()); keep("wx.part", id === "next" ? "today" : id); if (more.length) keep("wx.last." + g[0], id);
    if (sub.dataset.g !== g[0]) { sub.dataset.g = g[0]; sub.replaceChildren(...g.slice(2).map(p => tabButton(...p))); hid(sub, !more.length); }
    for (const b of [...seg.children, ...sub.children]) { const on = b.dataset.p === id || b.dataset.p === g[0]; b.classList.toggle("on", on); b.setAttribute("aria-selected", on); }
    for (const [p] of PARTS) hid($("wx-" + p), p !== id);
    turn();
  }
  function turn() {
    const on = document.hidden ? null : cur === "s-wx" ? part : cur === "s-fish" ? "fish" : null;
    if (on === "next" && since !== keyOf(now())) { pick("today"); return; }           // (left at that last night: what was tomorrow then is today)
    if (on === live) return;
    if (live && P[live].stop) P[live].stop();
    live = on;
    if (live && P[live].start) P[live].start();
  }
  const offline = what => "You are offline. " + what;

  // --- The place that all of it is for ---------------------------------------------------------------------------------------------
  const POINTS = ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"], point = d => POINTS[Math.round(d / 45) % 8];
  // A spot by the town, or the place with tides, that is nearest: "12 km north of Whitianga"
  function called(p) {
    const far = ([name, la, lo]) => { const y = (p.lat - la) * 111.2, x = (p.lon - lo) * 111.2 * Math.cos(la * Math.PI / 180); return [name, Math.hypot(x, y), (Math.atan2(x, y) * 180 / Math.PI + 360) % 360]; }, l = (coast ? coast.names : []).map(far);
    if (Tides.ready) for (const [i] of Tides.near(p.lat, p.lon).slice(0, 3)) { const q = Tides.place(i); l.push(far([q.name.split(/ [-(]/)[0], q.lat, q.lon])); }
    const near = l.sort((a, b) => a[1] - b[1])[0]; return !near ? "The spot you chose" : near[1] < 2.5 ? "Near " + near[0] : Math.round(near[1]) + " km " + point(near[2]) + " of " + near[0];
  }
  // The one that was picked: one of those that there are tides for, by its name, or a spot, "@latitude,longitude" with its name behind it when it has one: a
  // tap on the map, a point of your own, a town. Else where you are, with the tides of the nearest of those. The sea is taken at the spot itself, or where
  // you are, when that isn't on land. Of the towns that have no tides this one stands in the list always, and the others that the maps know are found by name
  const INLAND = [["Hamilton", -37.787, 175.279]], ALWAYS = new Set(["Slipper Island", "Whangamatā"]);        // (and these, that have tides, however far off)
  const Place = (() => {
    let mine = (kept("wx.tide") || "").replace(" (Whakahau)", "") || null, loading = null; const heard = [];
    const load = () => loading = loading || Promise.all([fetch("/tides.json").then(r => { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); }).then(j => Tides.set(j)), coasts().catch(() => null)]).catch(e => { loading = null; throw e; });
    const spotOf = s => { const m = /^@(-?[\d.]+),(-?[\d.]+)(?: (.*))?$/.exec(s || ""); return m && { lat: Number(m[1]), lon: Number(m[2]), name: m[3] || "" }; };
    // { i, name, lat, lon, by, about: the tides' place; mine: it was picked, tap: as a spot on the map; you: it is where you are; title: what all of it is called; at: where the
    // air is taken; sea: and the sea, wet: that is there and not at the tides' place; km: from there to that }
    const now_ = () => {
      const tap = spotOf(mine), at = tap || here(), k = mine && !tap ? Tides.find(mine) : -1, i = k >= 0 ? k : Tides.near(at.lat, at.lon)[0][0], p = Tides.place(i), you = k < 0 && !tap && !at.guess, q = { lat: p.lat, lon: p.lon };
      const own = tap || you ? { lat: at.lat, lon: at.lon } : q, wet = own !== q && !!coast && !onLand(own);
      return Object.assign({}, p, { i, mine: k >= 0 || !!tap, tap, you, title: tap ? tap.name || called(tap) : you ? "Where you are" : p.name, at: own, sea: wet ? own : q, wet, km: at.guess ? 0 : Tides.km(i, at.lat, at.lon) }); };
    const pick = name => { mine = name; keep("wx.tide", name); for (const f of heard) f(); };
    const kept_ = (p, name) => `@${p.lat.toFixed(4)},${p.lon.toFixed(4)}` + (name ? " " + name : ""), put = (p, name) => pick(kept_(p, name));
    // The list to choose another from, in the card that the button opens and shuts, and is lit up while it is open; opens(): what is to go then
    function picker(button, opens) {
      const card = make("<div class='card td-places' hidden><div class='hd'><h2>Choose a place</h2><button>Choose on the map</button></div><input type='search' placeholder='Search' autocomplete='off' aria-label='Search for a place'><div class='list'></div></div>"), [top, find, list] = card.children;
      card.show = yes => { hid(card, !yes); button.classList.toggle("on", yes); button.setAttribute("aria-expanded", yes); if (!yes) find.value = ""; };
      card.show(false); top.lastChild.onclick = () => { card.show(false); window.tropoToday.map(true, cur === "s-wx" ? null : cur); };
      const b = (name, small, does, on) => { const e = make("<button><span><b></b><small></small></span></button>"); e.querySelector("b").textContent = name; e.querySelector("small").textContent = small; if (on) e.classList.add("sel"); e.onclick = () => { card.show(false); does(); }; return e; };
      const plain = s => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, ""), away = (p, lat, lon) => Math.hypot((p.lat - lat) * 111.2, (p.lon - lon) * 111.2 * Math.cos(lat * Math.PI / 180));
      // Those to choose from, the nearest first: { name, km, key: what is kept of it, more }
      function those(q, at) {
        const l = Tides.near(at.lat, at.lon).map(([i, km]) => { const p = Tides.place(i); return { name: p.name, km, key: p.name, at: p, always: !q && ALWAYS.has(p.name), more: p.by ? ", using the tide at " + p.by : "" }; });
        // (a town that has tides, or was here before, isn't there twice)
        for (const [name, lat, lon] of [...INLAND, ...(q && coast ? coast.names : [])]) { const n = plain(name); if (!n.includes(q) || l.some(p => plain(p.name).startsWith(n) && (!p.at || away(p.at, lat, lon) < 15))) continue;
          l.push({ name, always: !q, km: away(at, lat, lon), key: kept_({ lat, lon }, name), more: ", tides from " + Tides.place(Tides.near(lat, lon)[0][0]).name }); }
        return l.filter(p => plain(p.name).includes(q)).sort((a, b) => a.km - b.km).filter((p, i) => i < (q ? 40 : 20) || p.always);
      }
      function fill() {
        const q = plain(find.value.trim()), at = here(), l = those(q, at);
        list.replaceChildren(...(q ? [] : [b(at.guess ? "Nearest to you" : "Where you are", at.guess ? "Needs a GPS position first" : "Follows you", () => pick(null), !mine)]),
          ...l.map(p => b(p.name, Math.round(p.km) + " km" + p.more, () => pick(p.key), mine === p.key)), ...(l.length ? [] : [note("No place with that name. Choose it on the map instead.")]));
      }
      find.oninput = fill;
      button.onclick = () => { card.show(card.hidden); if (!card.hidden) { if (opens) opens(); fill(); scrollToEl(card); } };
      return card;
    }
    return { load, now: now_, pick, put, picker, heard: f => heard.push(f), mine: () => mine };
  })();

  // Springs and neaps: the tides are biggest a day or two after the moon is new or full, and smallest as long after it is half. { kind, big: they grow }
  // (worked out once: a day's sun and moon are asked for again and again)
  const once = f => { const had = new Map(); return (...a) => { const k = a.join(); if (!had.has(k)) { if (had.size > 200) had.clear(); had.set(k, f(...a)); } return had.get(k); }; };
  const halfDay = once(h => {
    const t = h * 43200, p = SunMoon.phases(t - 9 * 86400, t + 9 * 86400).filter(p => p.k % 2 === 0).sort((a, b) => Math.abs(a.t + 129600 - t) - Math.abs(b.t + 129600 - t))[0], x = p ? (t - p.t) / 86400 - 1.5 : 9;
    return { kind: Math.abs(x) <= 2 ? "spring" : Math.abs(x) >= 5.4 ? "neap" : "between", big: x < 0 };
  }), tideKind = t => halfDay(Math.round(t / 43200));
  const KINDS = { spring: "Spring tides", neap: "Neap tides" }, kindText = k => KINDS[k.kind] || (k.big ? "Between neaps and springs, getting bigger" : "Between springs and neaps, getting smaller");
  // The moon, by what of it is lit; at a day's full, new or half moon that is what the whole day is called
  const MOONS = ["New moon", "First quarter", "Full moon", "Last quarter"], GROWS = ["Waxing crescent", "Waxing gibbous", "Waning gibbous", "Waning crescent"];
  const dayFrom = once(k => { const a = Date.parse(k + "T00:00:00Z") / 1000 - 14 * 3600; let t = a; while (keyOf(t) !== k) t += 1800; return t; });         // (a day here is from midnight here, summer time or not)
  const moonOn = once(k => { const a = dayFrom(k), b = dayFrom(keyPlus(k, 1)), p = SunMoon.phases(a, b)[0], mid = (a + b) / 2, g = SunMoon.gone(mid); return { name: p ? MOONS[p.k] : GROWS[Math.floor(g / 90) % 4], at: p ? p.t : null, main: !!p, gone: g, lit: SunMoon.lit(mid) }; });
  // Drawn as it stands here: a growing moon is lit on its left, south of the line
  function moonPicture(gone, size) {
    const r = 10, x = r * Math.cos(gone * Math.PI / 180), grows = gone < 180, d = grows ? `M0-10A10 10 0 0 0 0 10A${Math.abs(x).toFixed(2)} 10 0 0 ${x > 0 ? 1 : 0} 0-10z` : `M0-10A10 10 0 0 1 0 10A${Math.abs(x).toFixed(2)} 10 0 0 ${x > 0 ? 0 : 1} 0-10z`;
    return make(`<svg class="moon" viewBox="-11 -11 22 22" width="${size}" height="${size}" aria-hidden="true"><circle r="10"/><path d="${d}"/></svg>`);
  }
  // The sun and the moon of a day, there: { rise, set, dawn, dusk, moonrise, moonset }, times or null
  const skyOf = once((k, lat, lon) => {
    const a = dayFrom(k), b = dayFrom(keyPlus(k, 1)), of = (l, up) => (l.find(e => e.up === up) || {}).t || null, s = SunMoon.sun(lat, lon, a, b), d = SunMoon.dusk(lat, lon, a, b), m = SunMoon.moon(lat, lon, a, b);
    return { rise: of(s, true), set: of(s, false), dawn: of(d, true), dusk: of(d, false), moonrise: of(m, true), moonset: of(m, false) };
  }), skyOn = (k, p) => skyOf(k, Math.round(p.lat * 20) / 20, Math.round(p.lon * 20) / 20);

  // --- Tides -----------------------------------------------------------------------------------------------------------------------
  P.tide = (() => {
    const box = $("wx-tide"), top = make(`<div class="card td-top"><div><div class="hd"><b id="td-name">–</b><button id="td-other">Change place</button></div>
      <p class="note" id="td-where"></p><div class="td-next" id="td-next"></div><p id="td-now"></p><p class="note" id="td-kind"></p></div><div id="td-curve"></div></div>`);
    box.append(top, Place.picker(top.querySelector("#td-other")),
      make(`<div class="card" id="td-sky"><h2>Sun and moon</h2><div class="sk"></div></div>`),
      make(`<div class="card"><div class="hd"><h2>Day by day</h2><input type="date" id="td-date" aria-label="Go to a day"></div><div id="td-days"></div>
        <div class="btns"><button id="td-back">Earlier</button><button id="td-today">Today</button><button id="td-on">Later</button></div></div>`),
      about("About these times", "The tides, the sun and the moon are worked out on the tablet, so this page works without internet.",
        "Heights are above chart datum, which is about the lowest tide. Wind and air pressure can make the real tide higher or lower.", "Dawn and dusk are when the sun is 6 degrees below the horizon."),
      note("Tides: LINZ, Toitū Te Whenua Land Information New Zealand (CC BY 4.0). Not for navigation."));
    let place = -1, first = null, t = null, spot = null, P_ = null;
    const choose = () => { P_ = Place.now(); place = P_.i; };

    function draw() {
      const n = now(), p = P_, near = Tides.turns(place, n - 32 * 3600, n + 50 * 3600);
      const k = near.findIndex(x => x.t > n), a = near[k - 1], b = near[k];
      txt($("td-name"), p.name);
      const far = Math.max(1, Math.round(p.km)) + " km away.", which = [p.tap ? "The nearest tides to " + (p.tap.name || "the spot you chose") + ", " + far : p.mine ? "" : !p.you ? "No GPS position yet, so this is for Whitianga." : "Nearest to you, " + far,
        p.by ? "Worked out from the tide at " + p.by + (p.about ? ", roughly." : ".") : ""].filter(Boolean).join(" ");
      txt($("td-where"), which); hid($("td-where"), !which);
      const next = $("td-next"), high = near.find(x => x.t > n && x.high), low = near.find(x => x.t > n && !x.high);
      next.replaceChildren(...[high, low].sort((x, y) => x.t - y.t).map(x => { const d = make("<div><small></small><b></b><span></span></div>");
        d.children[0].textContent = x.high ? "Next high" : "Next low"; d.children[1].textContent = said(x.t); d.children[2].textContent = x.m.toFixed(1) + " m, in " + span(x.t - n); return d; }));
      txt($("td-now"), "Now " + Tides.between(a, b, n).toFixed(1) + " m and " + (b.high ? "rising." : "falling."));
      const day = near.filter(x => Math.abs(x.t - n) < 13.5 * 3600).map(x => x.m);
      txt($("td-kind"), kindText(tideKind(n)) + ". About " + (Math.max(...day) - Math.min(...day)).toFixed(1) + " m from low to high.");
      curve(near, n); heaven();
    }
    // The sun and the moon of the day, there, and which moons come next
    function heaven() {
      const today = keyOf(now()), s = skyOn(today, P_), m = moonOn(today), el = document.querySelector("#td-sky .sk"), k = [today, place, Math.round(m.gone)].join(); if (el.dataset.k === k) return; el.dataset.k = k;
      const row = (name, v) => { const d = make("<div><small></small><b></b></div>"); d.children[0].textContent = name; d.children[1].textContent = v === null ? "–" : typeof v === "number" ? sunAt(v) : v; return d; };
      const sun = make("<div class='sk-row'></div>"), moon = make("<div class='sk-row'></div>"), next = make("<div class='sk-next'></div>"), what = make("<div class='sk-moon'><span><b></b><small></small></span></div>");
      sun.append(row("Dawn", s.dawn), row("Sunrise", s.rise), row("Sunset", s.set), row("Dusk", s.dusk));
      what.prepend(moonPicture(m.gone, 46)); what.querySelector("b").textContent = m.name; what.querySelector("small").textContent = Math.round(100 * m.lit) + " % of it is lit";
      moon.append(what, row("Moonrise", s.moonrise), row("Moonset", s.moonset));
      next.append(...SunMoon.phases(now(), now() + 31 * 86400).slice(0, 4).map(p => { const d = make("<div><span><b></b><small></small></span></div>"); d.prepend(moonPicture(90 * p.k, 24)); d.querySelector("b").textContent = MOONS[p.k]; d.querySelector("small").textContent = dayText(keyOf(p.t)).replace(",", ""); return d; }));
      el.replaceChildren(sun, moon, next);
    }
    // The sea's height from 6 hours ago to 24 on; a finger on it reads it off
    function curve(list, n) {
      const el = $("td-curve"), W = Math.max(280, el.clientWidth || 560), H = 210, L = 30, T = 34, B = 26, from = n - 6 * 3600, to = n + 24 * 3600, X = t => L + (t - from) / (to - from) * (W - L - 8);
      const top = Math.max(...list.map(x => x.m)) + 0.15, bot = Math.min(0, ...list.map(x => x.m)), Y = m => T + (top - m) / (top - bot) * (H - T - B - 26);
      const at = t => { const k = Math.max(1, list.findIndex(x => x.t > t)); return Tides.between(list[k - 1], list[k], t); };
      let d = "", s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="The tide from six hours ago to a day on">`;
      for (let m = 0; m <= top; m++) s += `<line class="g" x1="${L}" x2="${W - 8}" y1="${Y(m)}" y2="${Y(m)}"/><text class="x" x="${L - 8}" y="${Y(m) + 4}" text-anchor="end">${m}</text>`;
      s += `<text class="x" x="${L - 8}" y="14" text-anchor="end">m</text>`;
      for (let t = Math.ceil(from / 3600) * 3600; t < to; t += 3600) { const h = Number(new Intl.DateTimeFormat("en-GB", { timeZone: NZ, hour: "2-digit", hourCycle: "h23" }).format(t * 1000));
        if (h % (W < 420 ? 12 : 6)) continue; s += `<line class="g" x1="${X(t)}" x2="${X(t)}" y1="${T}" y2="${H - B}"/><text class="x" x="${X(t)}" y="${H - 8}" text-anchor="middle">${h === 0 ? fWeek.format(t * 1000) : h === 12 ? "noon" : hourAt(t)}</text>`; }
      for (let t = from; t <= to + 1; t += 600) d += (d ? "L" : "M") + X(t).toFixed(1) + " " + Y(at(t)).toFixed(1);
      s += `<path class="w" d="${d}L${X(to)} ${H - B}L${X(from)} ${H - B}Z"/><path class="l" d="${d}"/>`;
      let word = "middle"; for (const x of list) if (x.t > from + 3000 && x.t < to - 3000 && (spot === null || Math.abs(X(x.t) - X(spot)) > 92)) {
        const y = Y(x.m) + (x.high ? -22 : 18), by = spot === null && Math.abs(X(x.t) - X(n)) < 36 ? x.t < n ? "end" : "start" : "middle";       // (beside the line at now, not under it)
        if (x.high && by !== "middle") word = by === "end" ? "start" : "end";                   // (and "Now" on its other side)
        const o = by === "end" ? X(n) - 7 : by === "start" ? X(n) + 7 : Math.min(W - 40, Math.max(L + 30, X(x.t)));
        s += `<text class="h" x="${o}" y="${y}" text-anchor="${by}">${clockAt(x.t)}</text><text class="x" x="${o}" y="${y + 14}" text-anchor="${by}">${x.m.toFixed(1)} m</text>`; }
      const show = spot === null ? n : spot, m = at(show), o = spot === null ? X(n) + (word === "end" ? 5 : word === "start" ? -5 : 0) : Math.min(W - 70, Math.max(L + 62, X(show)));
      s += `<line class="n" x1="${X(show)}" x2="${X(show)}" y1="18" y2="${H - B}"/><circle class="n" cx="${X(show)}" cy="${Y(m)}" r="5.500"/><text class="h" x="${o}" y="12" text-anchor="${word}">${spot === null ? "Now" : clockAt(show) + ", " + m.toFixed(1) + " m"}</text></svg>`;
      el.innerHTML = s;
      el.onpointerdown = el.onpointermove = e => { if (e.type === "pointermove" && !e.buttons && e.pointerType !== "mouse") return;
        const r = el.getBoundingClientRect(), t = from + ((e.clientX - r.left) / r.width * W - L) / (W - L - 8) * (to - from); if (t > from && t < to) { spot = t; curve(list, n); } };
      el.onpointerup = el.onpointerleave = el.onpointercancel = () => { if (spot !== null) { spot = null; curve(list, now()); } };
    }
    function days() {
      const k0 = first || keyOf(now()), a = Date.parse(k0 + "T00:00:00Z") / 1000 - 13 * 3600, list = Tides.turns(place, a, a + 8 * 86400), by = {};
      for (const x of list) (by[keyOf(x.t)] = by[keyOf(x.t)] || []).push(x);
      $("td-days").replaceChildren(...Array.from({ length: 7 }, (_, i) => { const k = keyPlus(k0, i), r = make("<div class='td-day'><b></b><div></div><p></p></div>"); r.firstChild.textContent = dayText(k);
        for (const x of by[k] || []) { const s = r.children[1].appendChild(make(`<span class="${x.high ? "hi" : "lo"}"><i>${x.high ? "▲" : "▼"}</i><em></em><small></small></span>`)); s.children[1].textContent = clockAt(x.t); s.children[2].textContent = x.m.toFixed(1) + " m"; }
        const s = skyOn(k, P_), m = moonOn(k), kind = tideKind(dayFrom(k) + 43200).kind;
        r.lastChild.append(moonPicture(m.gone, 16), [m.name + (m.main ? " at " + clockAt(m.at) : ""), KINDS[kind], "sun " + sunAt(s.rise) + " to " + sunAt(s.set)].filter(Boolean).join(" · "));
        return r; }));
      if (document.activeElement !== $("td-date")) $("td-date").value = k0;
    }
    const step = n => { first = n === 0 ? null : keyPlus(first || keyOf(now()), n); days(); };
    $("td-back").onclick = () => step(-7); $("td-on").onclick = () => step(7); $("td-today").onclick = () => step(0);
    $("td-date").onchange = e => { if (/^\d{4}-\d\d-\d\d$/.test(e.target.value)) { first = e.target.value; days(); } };
    async function go_() {
      clearTimeout(t);
      try { await Place.load(); } catch (e) { txt($("td-name"), "The tides didn't load: " + e.message); t = setTimeout(go_, 3000); return; }
      if (live !== "tide") return;
      choose(); draw(); days();
      t = setTimeout(go_, 30000);
    }
    addEventListener("resize", () => { if (live === "tide" && Tides.ready) draw(); });
    Place.heard(() => { if (live === "tide") { choose(); draw(); days(); } });
    return { start: go_, stop() { clearTimeout(t); spot = null; }, days() { first = null; pick("tide"); Place.load().then(() => requestAnimationFrame(() => scrollToEl($("td-days").parentNode))); } };
  })();

  // --- The rain radar and the satellite: a simple map with their pictures of the last hours over it ---------------------------------
  // n: the near one, which the radar is for; its box is west, south, east, north. z: the radar's zoom there (as near as it goes, or as few
  // tiles as will do: RainViewer gives nobody more than 100 a minute, and all three are opened one after another), every: which of its frames
  const VIEWS = { n: { name: "Coromandel and Bay of Plenty", box: [174.4, -38.65, 178.8, -35.95], z: 7, every: 1 }, i: { name: "North Island", box: [171.9, -41.85, 179.1, -34.25], z: 5, every: 1 },
    z: { name: "New Zealand", box: [160.2, -47.9, 179.9, -30.5], z: 4, every: 2 } };
  const mercY = la => Math.asinh(Math.tan(la * Math.PI / 180)) * 180 / Math.PI;
  let coast = null;
  const coasts = () => coast ? Promise.resolve(coast) : fetch("/wx-coast.json").then(r => { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); }).then(j => {
    const ring = r => { const o = new Float32Array(r.length); let x = 0, y = 0; for (let i = 0; i < r.length; i += 2) { o[i] = (x += r[i]) / 1000; o[i + 1] = (y += r[i + 1]) / 1000; } return o; };
    return coast = { land: j.land.map(ring), lakes: j.lakes.map(ring), towns: j.towns, names: j.names, south: j.south }; });
  // Pictures from elsewhere, a few at a time, and no more in a minute than whose they are lets anybody have
  function from(most) {
    const wait = []; let on = 0, times = [], later = null;
    function more() {
      const t = Date.now(); times = times.filter(x => t - x < 60000);
      while (wait.length && on < 4) {
        if (times.length >= most) { clearTimeout(later); later = setTimeout(more, 1000); return; }
        const w = wait.shift(); if (!w.wanted()) { w.not(new Error("left")); continue; }
        const im = new Image(); let over = false;
        const end = f => { if (over) return; over = true; clearTimeout(slow); on--; f(); more(); }, slow = setTimeout(() => { im.src = ""; end(() => w.not(new Error("slow"))); }, 45000);
        on++; times.push(t);
        if (w.open) im.crossOrigin = "anonymous";       // (one that is looked into: whether it is a picture at all)
        im.onload = () => end(() => w.done(im)); im.onerror = () => end(() => w.not(new Error("none")));
        im.referrerPolicy = "no-referrer"; im.src = w.url;
      }
    }
    return (url, wanted, open) => new Promise((done, not) => { wait.push({ url, open, wanted, done, not }); more(); });
  }
  const rainPicture = from(95), spacePicture = from(Infinity), MAPS = {};

  // The map in its card, with the views to choose from above it and a bar with the time below. kind: "rad" or "sat"; o: its colours, merc for a
  // Mercator map, cut and lake: the land, and what its lakes are, lie over what is drawn; cover(ctx, frame, wanted) to draw where no radar sees once can() says so, tall: how much of an upright screen's height it may have, by view;
  // show(other): it has to be drawn anew, for another view. Where you are is on each of them
  function chart(kind, o, show) {
    const box = $("wx-" + kind), card = make(`<div class="card sky"><div class="seg3 sky-v"></div><div class="sky-map"><canvas></canvas><canvas></canvas><canvas></canvas><div class="sky-me" hidden><i></i><b></b></div><div class="sky-say" hidden></div></div>
      <div class="sky-bar"><button class="sky-play" aria-label="Play or stop"><svg viewBox="0 0 24 24"><path></path></svg></button><input type="range" min="0" max="0" value="0" aria-label="${o.slide}"><b></b></div><p class="note sky-where" hidden></p></div>`);
    box.append(card);
    const [views, map, bar, where] = card.children, [under, mid, over, me] = map.children, say = map.lastChild, play = bar.children[0], slide = bar.children[1], label = bar.children[2];
    let covered = false;
    const C = { box, card, map, under, mid, over, me, say, bar, play, slide, label, boxes: [], view: VIEWS[kept("wx." + kind)] ? kept("wx." + kind) : "n", W: 0, H: 0 };
    for (const [k, v] of Object.entries(VIEWS)) { const b = make("<button></button>"); b.dataset.v = k; b.textContent = v.name; b.onclick = () => { C.view = k; keep("wx." + kind, k); show(true); }; views.append(b); }
    const box_ = () => VIEWS[C.view].box, Y = la => o.merc ? mercY(la) : la;
    C.X = lo => (lo - box_()[0]) / (box_()[2] - box_()[0]) * C.W; C.Y = la => (Y(box_()[3]) - Y(la)) / (Y(box_()[3]) - Y(box_()[1])) * C.H;
    C.frame = () => ({ view: C.view, W: C.W, H: C.H, X: C.X, Y: C.Y });
    C.marks = () => { for (const b of views.children) b.classList.toggle("on", b.dataset.v === C.view); };
    C.playing = on => play.querySelector("path").setAttribute("d", on ? "M8 5v14M16 5v14" : "M8 5l11 7-11 7z");
    C.size = () => {
      const [x0, y0, x1, y1] = box_(), tall = (Y(y1) - Y(y0)) / (x1 - x0) / (o.merc ? 1 : Math.cos((y0 + y1) / 2 * Math.PI / 180)), most = innerWidth >= 1000 ? innerHeight - 170 : innerWidth > innerHeight ? innerHeight - 230 : innerHeight * (o.tall ? o.tall[C.view] : 0.62);
      const own = getComputedStyle(card); let w = card.clientWidth - parseFloat(own.paddingLeft) - parseFloat(own.paddingRight) - (innerWidth >= 1000 ? 260 : 0); if (w * tall > most) w = Math.max(200, most / tall);
      const k = Math.min(devicePixelRatio || 1, 1.5), a = Math.floor(w * k), b = Math.round(w * tall * k);
      if (a === C.W && b === C.H) return false;
      // (a dot of the picture for a dot of the glass, or it is all a little soft)
      C.W = a; C.H = b; map.style.width = (a / k).toFixed(3) + "px"; map.style.height = (b / k).toFixed(3) + "px";
      for (const c of map.querySelectorAll("canvas")) { c.width = a; c.height = b; }
      return true;
    };
    C.base = () => {
      const { W, H, X: X_, Y: Y_, view } = C, u = under.getContext("2d"), v = over.getContext("2d"), px = W / 570, path = (c, r) => { c.moveTo(X_(r[0]), Y_(r[1])); for (let i = 2; i < r.length; i += 2) c.lineTo(X_(r[i]), Y_(r[i + 1])); c.closePath(); };
      u.fillStyle = o.sea; u.fillRect(0, 0, W, H); v.clearRect(0, 0, W, H);
      u.beginPath(); for (const r of coast.land) path(u, r); u.fillStyle = o.land; u.fill();
      u.beginPath(); for (const r of coast.lakes) path(u, r); u.fillStyle = o.sea; u.fill();
      if (o.cut) { v.beginPath(); for (const r of coast.land) path(v, r); v.fillStyle = o.land; v.fill(); v.beginPath(); for (const r of coast.lakes) path(v, r); v.fillStyle = o.lake; v.fill(); }
      v.lineJoin = "round"; v.beginPath(); for (const r of coast.land) path(v, r); for (const r of coast.lakes) path(v, r);
      if (o.halo) { v.strokeStyle = o.halo; v.lineWidth = 2.6 * px; v.stroke(); } v.strokeStyle = o.line; v.lineWidth = 1.1 * px; v.stroke();
      v.font = `600 ${Math.round(12.5 * px)}px sans-serif`; v.textBaseline = "middle"; C.boxes = [];
      const dot = (x, y, r, fill) => { v.beginPath(); v.arc(x, y, r * px, 0, 7); v.fillStyle = fill; v.strokeStyle = "#000b"; v.lineWidth = 2 * px; v.stroke(); v.fill(); };
      for (const [name, la, lo, on, way_] of coast.towns) if (on.includes(view)) {
        const x = X_(lo), y = Y_(la), w = v.measureText(name).width, over = way_ === "a" || way_ === "b", b = y + (way_ === "a" ? -13 : way_ === "b" ? 14 : 0) * px;
        const a = over ? Math.max(3 * px, Math.min(W - w - 3 * px, x - w / 2)) : (way_ === "r" ? x + w + 8 * px < W : x - w - 8 * px < 0) ? x + 6 * px : x - 6 * px - w;
        C.boxes.push([a, b - 8 * px, a + w, b + 8 * px], [x - 4 * px, y - 4 * px, x + 4 * px, y + 4 * px]);
        dot(x, y, 2.2, "#fff"); v.strokeStyle = "#000b"; v.lineWidth = 3 * px; v.strokeText(name, a, b); v.fillStyle = "#e6eee9"; v.fillText(name, a, b); }
      covered = false; C.cover(); C.moved();
    };
    C.cover = () => { if (o.cover && !covered && o.can()) { covered = true; o.cover(under.getContext("2d"), C.frame(), () => live === kind); } };
    // Where you are: the blue dot of the other maps, by its name, which goes where no town's is; a ring where you only were
    C.on = p => { const x = p ? C.X(p.lon) / C.W : -1, y = p ? C.Y(p.lat) / C.H : -1; return x > 0 && x < 1 && y > 0 && y < 1 ? [x, y] : null; };
    C.moved = () => {
      if (!C.W) return;
      const p = spot(), at = C.on(p), was = !!p && !p.live, name = me.lastChild;
      hid(me, !at); hid(where, !!at && !was);
      if (!p) txt(where, "No position yet, so you aren't on the map. See Your position on the GPS page.");
      else if (!at) { const o = Object.entries(VIEWS).filter(([k, v]) => k !== C.view && p.lon > v.box[0] && p.lon < v.box[2] && p.lat > v.box[1] && p.lat < v.box[3]).map(([, v]) => v.name)[0];
        txt(where, (was ? "Your last position is off this map." : "You are off this map.") + (o ? " Switch to " + o + "." : "")); }
      else if (was) txt(where, "The ring is your last position" + (p.t ? ", " + ago(now() - p.t) : "") + ".");
      if (!at) return;
      const w = map.clientWidth, h = map.clientHeight, x = at[0] * w, y = at[1] * h, k = w / C.W;
      cls(me, was ? "sky-me was" : "sky-me"); me.style.left = x.toFixed(1) + "px"; me.style.top = y.toFixed(1) + "px";
      txt(name, was ? "You were here" : "You");
      const a = name.offsetWidth, b = name.offsetHeight, over_ = (l, t) => (l < 2 || t < 2 || l + a > w - 2 || t + b > h - 2 ? 1e4 : 0) +
        C.boxes.reduce((n, [x0, y0, x1, y1]) => n + Math.max(0, Math.min(l + a, x1 * k) - Math.max(l, x0 * k)) * Math.max(0, Math.min(t + b, y1 * k) - Math.max(t, y0 * k)), 0);
      const best = [0, 7, 14].flatMap(o => [[14 + o, -b / 2], [-14 - o - a, -b / 2], [-a / 2, -15 - o - b], [-a / 2, 15 + o], [10 + o, -11 - o - b], [10 + o, 11 + o], [-10 - o - a, -11 - o - b], [-10 - o - a, 11 + o]])
        .map(([l, t]) => [over_(x + l, y + t), l, t]).reduce((m, c) => c[0] < m[0] - 1 ? c : m);
      name.style.left = Math.round(best[1]) + "px"; name.style.top = Math.round(best[2]) + "px";
      C.mine = [x + best[1], y + best[2], x + best[1] + a, y + best[2] + b].map(v => v / k);
    };
    // Everything of it for the size and the view it has now; false when the coast didn't come
    C.lay = async () => {
      C.marks();
      try { await coasts(); } catch (e) { txt(say, "The map didn't load: " + e.message); hid(say, false); return false; }
      if (live !== kind) return false;
      C.size(); C.base(); return true;
    };
    addEventListener("resize", () => { if (live === kind && coast && C.size()) show(true); });
    return MAPS[kind] = C;
  }

  // Pictures as they come over that map, one after another: kind "rad" or "sat". frames(way) gives { list: [{ t }] }, the newest last
  function sky(kind, o) {
    const C = chart(kind, Object.assign({ slide: "Time of the picture" }, o), other => show(other)), { box, card, map, mid, say, play, slide, label } = C, ways = o.ways || null;
    let way = null, sets = {}, at = -1, playing = !matchMedia("(prefers-reduced-motion: reduce)").matches, t = null, t2 = null, tFree = null, job = null, why = "";
    if (ways) { way = ways.some(w => w[0] === kept("wx." + kind + ".way")) ? kept("wx." + kind + ".way") : ways[0][0]; const s = make("<div class='seg3 sky-w'></div>");
      for (const [k, name] of ways) { const b = make("<button></button>"); b.dataset.w = k; b.textContent = name; b.onclick = () => { way = k; keep("wx." + kind + ".way", k); show(true); }; s.append(b); } map.after(s); }
    // The pictures of this view, drawn for the size it has now: those of the last two looked at are kept
    const setOf = () => { const k = C.view + (way || ""), { W, H } = C; let s = sets[k]; if (!s || s.W !== W || s.H !== H) s = sets[k] = { W, H, frames: [], listed: 0 }; s.used = Date.now();
      const rest = Object.keys(sets).filter(x => x !== k).sort((x, y) => sets[y].used - sets[x].used); for (const x of rest.slice(1)) delete sets[x]; return s; };
    const ready = () => setOf().frames.filter(f => f.pic);
    function paint() {
      const r = ready(), n = r.length, c = mid.getContext("2d"); at = Math.min(at < 0 ? n - 1 : at, n - 1);
      slide.max = Math.max(0, n - 1); slide.value = at; slide.disabled = n < 2; play.disabled = n < 2; C.playing(playing);
      c.clearRect(0, 0, C.W, C.H);
      if (n) { c.globalAlpha = o.alpha; c.drawImage(r[at].pic, 0, 0); c.globalAlpha = 1; txt(label, said(r[at].t) + (at === n - 1 ? ", newest" : "")); } else txt(label, "–");
      const wait = job ? setOf().frames.filter(f => !f.pic && !f.none && !f.bad).length : 0, old = n ? now() - r[n - 1].t : 0;
      const s = !online && !n ? offline(o.needs) : why && !n ? why : !n ? "Loading…" : !online ? "You are offline. These are from " + ago(old) + "." : why ? why : wait ? "Loading " + wait + " more…" : "";
      txt(say, s); hid(say, !s);
    }
    function beat() {
      clearTimeout(t); if (live !== kind) return;
      const n = ready().length;
      if (playing && n > 1) { at = (at + 1) % n; paint(); }
      t = setTimeout(beat, playing && at === n - 1 ? 1800 : 450);
    }
    async function list() {                                     // which pictures there are, and the ones that aren't here yet
      const me = job = {}, wanted = () => job === me && live === kind, v = VIEWS[C.view], s = setOf();
      s.listed = Date.now();
      try {
        const got = await o.frames(way);
        if (!wanted()) return;
        why = ""; C.cover();
        const was = new Map(s.frames.map(f => [f.t, f]));
        s.frames = o.pick(got.list, v).map(f => Object.assign(was.get(f.t) || { t: f.t, pic: null }, { src: f, bad: false }));
        const get = async f => {
          const c = document.createElement("canvas"); c.width = C.W; c.height = C.H;
          const ok = await o.draw(c, got, f.src, C.frame(), wanted);
          if (!wanted()) return;
          const last = at < 0 || at >= ready().length - 1;
          if (ok) { f.pic = c; if (last && !playing) at = -1; } else { f.none = ok === null; f.bad = !f.none; }
          paint();
        };
        // The newest first, then back from there: what is seen first comes first
        const todo = s.frames.filter(f => !f.pic && !f.none).reverse();
        await Promise.all([0, 1, 2].map(async () => { while (todo.length && wanted()) await get(todo.shift()); }));
        if (wanted() && !ready().length) why = o.none;
      } catch (e) { if (wanted()) why = e.message; }
      finally { if (job === me) { job = null; if (live === kind) paint(); } }
    }
    const look = () => { clearTimeout(t2); if (live !== kind) return;
      C.moved(); if (online && !job && Date.now() - setOf().listed > (why ? 60000 : o.again)) list(); else paint();
      t2 = setTimeout(look, 5000); };
    async function show(other) {
      if (other) { job = null; at = -1; why = ""; }
      if (ways) for (const b of card.querySelectorAll(".sky-w button")) b.classList.toggle("on", b.dataset.w === way);
      if (await C.lay()) { paint(); look(); beat(); }
    }
    play.onclick = () => { playing = !playing; if (!playing) at = -1; paint(); beat(); };
    slide.oninput = () => { playing = false; at = Number(slide.value); paint(); };
    map.onclick = () => { if (ready().length > 1) { playing = !playing; paint(); beat(); } };
    P[kind] = { start() { clearTimeout(tFree); show(); }, stop() { job = null; clearTimeout(t); clearTimeout(t2); tFree = setTimeout(() => { sets = {}; at = -1; }, 300000); } };
    box.append(...o.notes());
  }
  const tile = (lo, la, z) => [(lo + 180) / 360 * 2 ** z, (1 - Math.asinh(Math.tan(la * Math.PI / 180)) / Math.PI) / 2 * 2 ** z];
  // The radar's tiles over a map: each drawn where it belongs, as soon as it is here. true when any came
  async function tiles(c, v, z, url, wanted) {
    const b = VIEWS[v.view].box, [x0, y0] = tile(b[0], b[3], z), [x1, y1] = tile(b[2], b[1], z), jobs = [];
    const lon = x => x / 2 ** z * 360 - 180, lat = y => Math.atan(Math.sinh(Math.PI * (1 - 2 * y / 2 ** z))) * 180 / Math.PI;
    for (let x = Math.floor(x0); x < x1; x++) for (let y = Math.floor(y0); y < y1; y++) jobs.push(rainPicture(url(x, y), wanted).then(im => {
      const a = v.X(lon(x)), t = v.Y(lat(y)); c.drawImage(im, a, t, v.X(lon(x + 1)) - a, v.Y(lat(y + 1)) - t); return true; }, () => false));
    return (await Promise.all(jobs)).some(Boolean);
  }
  // The rain radar is web/tab-rain.js's. What it has in common with the plain one here, for where the browser part isn't up to that: RainViewer's
  // own pictures over the map, as they come
  let radarHost = null;
  const RADAR = { merc: true, sea: "#0d151c", land: "#222c34", line: "#9fb0bd", slide: "Time",
    async list() { const j = await api("/api/tab/weather/radar"); if (j.error) throw new Error(j.error); radarHost = j.host; return j; },
    // Where no radar sees, darker (RainViewer's map of that): nothing there doesn't mean no rain
    can: () => !!radarHost,
    cover(u, v, wanted) { const c = document.createElement("canvas"); c.width = v.W; c.height = v.H; const z = Math.min(5, VIEWS[v.view].z);
      tiles(c.getContext("2d"), v, z, (x, y) => `${radarHost}/v2/coverage/0/512/${z}/${x}/${y}/0/0_0.png`, wanted).then(ok => { if (ok && u.canvas.width === v.W && wanted()) { u.globalAlpha = 0.45; u.drawImage(c, 0, 0); u.globalAlpha = 1; } }); } };
  const RADAR_BY = () => note("Radar: ", link("RainViewer", "https://www.rainviewer.com/"), ", with MetService's radars. Coast: LINZ (CC BY 4.0) and Natural Earth.");
  P.rad = {}; P.wind = {}; P.sea = {}; P.today = {}; P.next = {};
  const onLand = p => coast && coast.land.some(r => { let inside = false; for (let i = 0, j = r.length - 2; i < r.length; j = i, i += 2) if ((r[i + 1] > p.lat) !== (r[j + 1] > p.lat) && p.lon < (r[j] - r[i]) * (p.lat - r[i + 1]) / (r[j + 1] - r[i + 1]) + r[i]) inside = !inside; return inside; });
  window.tabWeather = { icon, VIEWS, RADAR, RADAR_BY, api, make, kept, keep, note, link, chart, offline, said, clockAt, sunAt, hourAt, keyOf, keyPlus, dayText, week: t => fWeek.format(t * 1000), spot, mercY, now, online: () => online, free: () => free, live: () => live,
    towns: () => coast ? coast.towns : [], MAPS, Place, point, called, pick, picked: () => since, tideDays: () => P.tide.days(), coasts, onLand, tideKind, kindText, about, moonOn, moonPicture, skyOn, dayFrom,
    put(kind, does) { P[kind] = does; if (live === kind) does.start(); },
    plain() { sky("rad", Object.assign({}, RADAR, { alpha: 0.9, again: 240000, needs: "The radar needs the internet.", none: "The radar didn't load. Trying again in a minute.", slide: "Time of the picture",
      async frames() { const j = await RADAR.list(); return { host: j.host, list: j.frames.map(([t, path]) => ({ t, path })) }; },
      pick: (list, v) => list.filter((_, i) => (list.length - 1 - i) % v.every === 0),
      draw: (c, got, f, v, wanted) => tiles(c.getContext("2d"), v, VIEWS[v.view].z, (x, y) => `${got.host}${f.path}/512/${VIEWS[v.view].z}/${x}/${y}/2/1_1.png`, wanted),
      notes: () => [note("The last two hours. Light rain is blue, heavy rain yellow to red. The darker area is out of the radars' reach. Tap the map to stop or play it."), RADAR_BY()] }));
      if (live === "rad") P.rad.start(); } };

  sky("sat", { merc: false, sea: "#05080b", land: "#10161b", line: "#ffd54f", halo: "#0009", alpha: 1, again: 300000, needs: "The satellite pictures need the internet.", none: "The pictures didn't load. Trying again in a minute.",
    ways: [["ir", "Day and night"], ["day", "Daytime, sharper"]],
    async frames(way) { const j = await api("/api/tab/weather/satellite?kind=" + way); if (j.error) throw new Error(j.error);
      return { wms: j.wms, layer: j.layer, list: Array.from({ length: 7 }, (_, i) => ({ t: j.newest - 1800 * (6 - i) })) }; },
    pick: list => list,
    // One picture for the whole map. One that is all of one shade is no picture: that time hasn't come out yet, or it is night
    async draw(c, got, f, v, wanted) {
      const b = VIEWS[v.view].box, w = Math.min(640, v.W), url = `${got.wms}?service=WMS&version=1.1.1&request=GetMap&layers=${got.layer}&styles=&format=image/jpeg&srs=EPSG:4326&bbox=${b.join(",")}` +
        `&width=${w}&height=${Math.round(w * v.H / v.W)}&time=${new Date(f.t * 1000).toISOString().slice(0, 19)}Z`;
      let im; try { im = await spacePicture(url, wanted, true); } catch (e) { if (!wanted()) return false; try { im = await spacePicture(url, wanted); } catch (e2) { return false; } }
      const x = c.getContext("2d"); x.drawImage(im, 0, 0, v.W, v.H);
      try { const s = document.createElement("canvas"); s.width = s.height = 24; const y = s.getContext("2d"); y.drawImage(im, 0, 0, 24, 24); const d = y.getImageData(0, 0, 24, 24).data; let lo = 255, hi = 0;
        for (let i = 0; i < d.length; i += 4) { const g = d[i] + d[i + 1] + d[i + 2]; lo = Math.min(lo, g / 3); hi = Math.max(hi, g / 3); } if (hi - lo < 5) return null; } catch (e) { /* not to be looked into: taken as it is */ }
      return true;
    },
    notes: () => [about("About these pictures", "Day and night shows how high the clouds are: the brighter, the higher, and the highest are coloured. Daytime is an ordinary photo, so it is dark at night.",
        "There is a picture every half hour for the last three hours. Each comes out 40 to 60 minutes after it was taken.",
        note("From the Japan Meteorological Agency's Himawari satellite, through NASA's ", link("Global Imagery Browse Services", "https://www.earthdata.nasa.gov/gibs"), " (GIBS), part of its Earth Science Data and Information System (ESDIS).")),
      note("Pictures: NASA GIBS and Himawari. Coast: LINZ (CC BY 4.0) and Natural Earth.")] });

  // --- William Hepburn's ducting maps ----------------------------------------------------------------------------------------------
  P.duct = (() => {
    const box = $("wx-duct"), SITE = "https://www.dxinfocentre.com/tropo_aus.html";
    box.append(make(`<div class="card" id="dk-card"><div class="hd"><h2 id="dk-t">–</h2><span class="val" id="dk-n"></span></div>
        <img id="dk-im" alt="The ducting forecast" draggable="false"><div class="dk-by"><p class="note" id="dk-say" hidden></p>
        <div class="sky-bar"><button id="dk-prev" aria-label="Back"><svg viewBox="0 0 24 24"><path d="M15 5l-7 7 7 7"/></svg></button><input type="range" id="dk-slide" min="0" max="0" value="0" aria-label="Which map">
          <button id="dk-next" aria-label="On"><svg viewBox="0 0 24 24"><path d="M9 5l7 7-7 7"/></svg></button></div>
        <div class="dk-days"><small>The past week</small><div id="dk-past"></div></div></div></div>`),
      make(`<div id="dk-notes"><p class="note">Tap the map for the next one. The time on it is in UTC; New Zealand is <span id="dk-utc"></span> hours ahead. The scale runs from 0 (normal) to 10 and over. From about 5, signals carry far over most of that area. U means unsettled.</p>
        <p class="note" id="dk-when"></p><p class="note">© William R. Hepburn, DX Info Centre. For personal hobby use only.</p>
        <div class="btns" style="margin-bottom:14px"><button class="dk-site">Open his site</button></div></div>`));
    let J = null, at = -1, t = null, was = "";
    const all = () => J ? [...(J.past || []), ...(J.maps || [])] : [], src = m => "/tab/ducting/" + m.id + ".png?" + encodeURIComponent(J.made || J.looked || "");
    const ahead = [new Image(), new Image()];
    function draw() {
      const list = all(), n = list.length; if (!J || !J.on) return;
      const mark = list.map(m => m.id).join() + J.made; if (mark !== was) { was = mark; at = -1; }
      if (at < 0 || at >= n) at = Math.min(n - 1, (J.past || []).length);              // the first of the forecast
      const b = J.busy, say = b ? b[1] ? "Loading " + b[0] + " of " + b[1] + " maps…" : "Checking for new maps…" : J.error ? J.error + ". Trying again later." : n ? "" : online ? "Loading…" : offline("The maps need the internet.");
      txt($("dk-say"), say); hid($("dk-say"), !say); cls($("dk-say"), "note" + (J.error && !b ? " warn" : ""));
      hid($("dk-im"), !n); $("dk-slide").max = Math.max(0, n - 1); $("dk-slide").value = Math.max(0, at);
      const there = z => Date.parse(new Date().toLocaleString("en-US", { timeZone: z })); txt($("dk-utc"), Math.round((there(NZ) - there("UTC")) / 36e5));
      txt($("dk-when"), (J.looked ? "Checked " + ago(now() - J.looked) + ". " : "") + (J.next ? "Next check after " + said(J.next) + "." : ""));
      const past = $("dk-past"), pk = (J.past || []).map(p => p.id + p.t).join(); if (past.dataset.k !== pk) { past.dataset.k = pk;
        past.replaceChildren(...(J.past || []).map((p, i) => { const e = make("<button></button>"); e.textContent = p.day.slice(0, 3); e.onclick = () => { at = i; draw(); }; return e; }),
          ...((J.maps || []).length ? [(() => { const e = make("<button>Forecast</button>"); e.onclick = () => { at = J.past.length; draw(); }; return e; })()] : [])); }
      const np = (J.past || []).length; [...past.children].forEach((e, i) => e.classList.toggle("on", i < np ? i === at : at >= np));
      if (!n) { txt($("dk-t"), "Tropospheric ducting"); txt($("dk-n"), ""); return; }
      const m = list[at]; txt($("dk-t"), m.day ? m.day + "'s map" : "Forecast"); txt($("dk-n"), m.day ? "" : (at - np + 1) + " of " + J.maps.length + " · hour " + m.h);
      if ($("dk-im").getAttribute("src") !== src(m)) $("dk-im").src = src(m);
      ahead[0].src = src(list[(at + 1) % n]); ahead[1].src = src(list[(at + n - 1) % n]);
    }
    const step = n => { const k = all().length; if (k) { at = (at + n + k) % k; draw(); } };
    $("dk-im").onclick = $("dk-next").onclick = () => step(1); $("dk-prev").onclick = () => step(-1);
    $("dk-slide").oninput = e => { at = Number(e.target.value); draw(); };
    document.addEventListener("keydown", e => { if (live === "duct" && !e.target.closest("input, textarea") && (e.key === "ArrowRight" || e.key === "ArrowLeft")) step(e.key === "ArrowRight" ? 1 : -1); });
    for (const b of box.querySelectorAll(".dk-site")) b.onclick = () => window.open(SITE, "_blank", "noreferrer");
    async function look() {
      clearTimeout(t); if (live !== "duct") return;
      try { J = await api("/api/tab/weather/ducting"); draw(); } catch (e) { /* the status line says so */ }
      t = setTimeout(look, J && J.on && (J.busy || !all().length) ? 1500 : 30000);
    }
    return { start: look, stop() { clearTimeout(t); } };
  })();

  // --- The sun's storms -------------------------------------------------------------------------------------------------------------
  const STORM = ["quiet", "minor", "moderate", "strong", "severe", "extreme"];
  const FOR_GPS = ["GPS should be fine.", "GPS should be fine.", "GPS should be fine.", "GPS may drop out or wander at times.", "GPS may be poor for hours.", "GPS may be poor for days."];
  const FOR_HF = ["", "", "HF may fade on paths near the poles.", "HF may come and go.", "HF will be patchy.", "HF may be gone in many places for a day or two."];
  const toneOf = g => g >= 4 ? "k4" : g >= 3 ? "k3" : g >= 1 ? "k1" : "k0";
  const stormy = w => (w.level >= 4 ? "A" + (w.level === 5 ? "n extreme" : " severe") : "A strong") + " solar storm " + (w.now ? "is on now" + (w.to && w.to > now() ? ", forecast to last until " + said(w.to) : "") :
    "is forecast " + between(w.from, w.to)) + ". " + FOR_GPS[w.level];
  P.sun = (() => {
    const box = $("wx-sun");
    box.append(make(`<div class="card"><h2>Solar storms</h2><div class="big" id="sn-big" style="font-size:26px">–</div><p id="sn-now" style="margin:4px 0 0"></p>
        <div id="sn-days"></div></div>`),
      make(`<div class="card" id="sn-kpc" hidden><h2>Next three days</h2><div id="sn-kp"></div><p class="note">Kp, the size of the storm. Each bar is three hours.</p></div>`),
      make(`<div class="card"><h2>What a storm does</h2><p style="margin:0">Storms are graded 1 to 5. From 3 up they can upset every GPS at once, and HF radio too. VHF and UHF carry on as normal.</p>
        <p class="note">Check before a trip: warnings only reach the tablet while it is online. A strong flare can black out HF with no warning. Carry a paper map and a compass.</p></div>`),
      make(`<p class="note" id="sn-src"></p>`));
    let J = null, t = null;
    function draw() {
      const s = J && J.sun, w = J && J.warning;
      if (!s) { txt($("sn-big"), J && J.error ? "No forecast" : online ? "Loading…" : "No forecast yet"); txt($("sn-now"), J && J.error ? J.error + "." : online ? "" : offline("The forecast needs the internet.")); return; }
      const n = now(), old = n - s.at, rows = s.kp, ahead = rows.filter(r => r[0] + 10800 > n), top = Math.max(0, ...ahead.map(r => r[2])), gone = !ahead.length, G = old < 3 * 3600 ? s.now.g || 0 : 0;
      txt($("sn-big"), gone ? "The forecast is out of date" : w ? w.now ? "Storm now" : "Storm coming" : top || G ? "Small storm" : "Quiet"); cls($("sn-big"), "big" + (w ? " warn" : ""));
      txt($("sn-now"), gone ? "It was made " + ago(old) + ". " + (online ? "Getting a new one…" : offline("A new one needs the internet.")) : w ? stormy(w) + " " + FOR_HF[w.level] :
        top || G ? "Too small to affect GPS." : "No storm is forecast. GPS should be fine.");
      const d0 = keyOf(n), line = k => { const its = ahead.filter(r => keyOf(r[0]) === k), g = Math.max(0, ...its.map(r => r[2])); return its.length ? [k, g] : null; };
      $("sn-days").replaceChildren(...[0, 1, 2, 3].map(i => line(keyPlus(d0, i))).filter(Boolean).map(([k, g]) => { const r = make(`<div class="sn-day"><i class="${toneOf(g)}"></i><b></b><span></span></div>`);
        r.children[1].textContent = dayText(k); r.children[2].textContent = (g ? STORM[g][0].toUpperCase() + STORM[g].slice(1) + " storm, " + g + " of 5. " : "Quiet. ") + FOR_GPS[g]; return r; }));
      const flare = (s.ahead[0] || {}).blackout3; if (flare !== null && flare !== undefined && old < 86400) { const r = make("<p class='note'></p>"); r.textContent = "Chance of a strong flare in the next day: " + flare + " %. It would black out HF for about an hour in daylight."; $("sn-days").append(r); }
      hid($("sn-kpc"), gone); if (!gone) bars(rows.filter(r => r[0] + 10800 > n - 9 * 3600), n);
      $("sn-src").replaceChildren("Forecast: ", link("NOAA Space Weather Prediction Center", "https://www.swpc.noaa.gov/"), ", updated " + ago(old) + ". " + (J.error ? J.error + "." : ""));
    }
    // Kp, 0 to 9: how much the Earth's field is shaken. The dashed line is where GPS begins to feel it. Each bar is three hours
    function bars(rows, n) {
      const W = Math.max(280, $("sn-kp").clientWidth || 560), H = 190, L = 26, T = 18, B = 24, step = Math.min(26, (W - L - 6) / rows.length), w = Math.min(20, step - 3), Y = k => T + (9 - k) / 9 * (H - T - B), base = Y(0);
      let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="The Kp index, three hours at a time">`;
      for (const k of [0, 3, 6, 9]) s += `<line class="g" x1="${L}" x2="${W - 6}" y1="${Y(k)}" y2="${Y(k)}"/><text class="x" x="${L - 7}" y="${Y(k) + 4}" text-anchor="end">${k}</text>`;
      rows.forEach(([t, k, g, o], i) => {
        const x = L + 4 + i * step, y = Math.min(base - 2, Y(k)), r = Math.min(4, (base - y) / 2);
        if (i && keyOf(t) !== keyOf(rows[i - 1][0])) s += `<line class="g" x1="${x - 1.5}" x2="${x - 1.5}" y1="${T - 6}" y2="${H - B + 6}"/>`;
        if (!i || keyOf(t) !== keyOf(rows[i - 1][0])) if (rows.filter(q => keyOf(q[0]) === keyOf(t)).length > 2) s += x + 62 > W ? `<text class="x" x="${W - 2}" y="${H - 6}" text-anchor="end">${dayText(keyOf(t))}</text>` : `<text class="x" x="${x}" y="${H - 6}">${dayText(keyOf(t))}</text>`;
        s += `<path class="${toneOf(g)}${o === "o" ? " was" : ""}" d="M${x} ${base}V${y + r}a${r} ${r} 0 0 1 ${r} ${-r}h${w - 2 * r}a${r} ${r} 0 0 1 ${r} ${r}V${base}Z"><title>${said(t)}: Kp ${k.toFixed(1)}${g ? ", grade " + g : ""}</title></path>`;
        if (g >= 3 && (!i || rows[i - 1][2] !== g)) s += `<text class="h" x="${x + w / 2}" y="${y - 5}" text-anchor="middle">${g}</text>`;
        if (t <= n && t + 10800 > n) s += `<text class="h" x="${x + w / 2}" y="${Math.min(...rows.slice(Math.max(0, i - 2), i + 3).map(q => Y(q[1]) - (q[2] >= 3 ? 19 : 6)))}" text-anchor="middle">now</text>`;
      });
      const free = side => { const k = Math.ceil(205 / step); return !(side === "end" ? rows.slice(-k) : rows.slice(0, k)).some(r => r[1] > 6); }, side = free("end") ? "end" : free("start") ? "start" : null;
      s += `<line class="r" x1="${L}" x2="${W - 6}" y1="${Y(6.67)}" y2="${Y(6.67)}"/>` + (side ? `<text class="x" x="${side === "end" ? W - 6 : L + 4}" y="${Y(6.67) - 5}" text-anchor="${side}">GPS can be affected above this</text>` : "") + "</svg>";
      $("sn-kp").innerHTML = s;
    }
    async function look() {
      clearTimeout(t); if (live !== "sun") return;
      try { J = await api("/api/tab/weather/sun"); draw(); warn(J.warning); } catch (e) { /* the status line says so */ }
      t = setTimeout(look, J && J.busy ? 1500 : 30000);
    }
    addEventListener("resize", () => { if (live === "sun") draw(); });
    return { start: look, stop() { clearTimeout(t); } };
  })();

  // A storm that GPS may feel: at the top of the Summary, and a mark on the bar, wherever the page is
  const band = make("<div class='portal' id='wx-warn' hidden><b></b><span></span><div class='btns' style='margin-top:10px'><button></button></div></div>");
  $("s-sum").prepend(band);
  const forecast = () => { pick("sun"); go("s-wx"); };
  band.querySelector("button").onclick = () => MAYBE.sun ? forecast() : alarm(W);
  // ... and over whichever page is open, on the tablet itself, until it is closed: once for a storm, and again for one that is worse, hours sooner or another (weather.py)
  const box = make(`<div id="storm" hidden role="alertdialog" aria-modal="true" aria-labelledby="st-t"><div class="ask-box"><div class="hd"><b id="st-t"></b></div><p id="st-p"></p>
    <div class="st-in"><small id="st-k"></small><b id="st-left"></b><small id="st-when"></small></div><p class="note"></p><div class="btns"><button id="st-see">See the forecast</button><button class="primary" id="st-ok">OK, I've read it</button></div></div></div>`);
  box.querySelector(".hd").prepend(icon("sun")); document.body.append(box);
  let W = null, closed = "", tick = null;
  const fLong = new Intl.DateTimeFormat("en-NZ", { timeZone: NZ, weekday: "short", day: "numeric", month: "short" }), dated = t => fLong.format(t * 1000).replace(/^(\w+),? /, "$1 ") + ", " + hourAt(t), stormOf = w => [w.level, w.from, w.to, w.now].join();
  // "from Thu 31 Dec, 10 am to Fri 1 Jan, 7 am", "from Thu 31 Dec, 10 am to 7 pm"
  const dates = (a, b) => "from " + dated(a) + " to " + (keyOf(a) === keyOf(b - 1) ? keyOf(a) === keyOf(b) ? hourAt(b) : "midnight" : dated(b));
  // (from two days on in days and hours, then "31 h 20 min", at last "20 min")
  const toGo = s => { const m = Math.max(1, Math.round(s / 60)), h = Math.floor(m / 60), d = Math.floor(h / 24); return d > 1 ? d + " days" + (h % 24 ? " " + h % 24 + " h" : "") : (h ? h + " h " : "") + m % 60 + " min"; };
  function alarm(w) {
    W = w; const n = now(), on = w.now || w.from <= n;
    txt($("st-t"), on ? "GPS could be disrupted now" : "GPS could be disrupted");
    txt($("st-p"), (w.level === 5 ? "An " : "A ") + STORM[w.level] + " solar storm " + (on ? "is on" : "is forecast") + ", grade " + w.level + " of 5. " + FOR_GPS[w.level] + " That goes for the tablet, the radios and phones alike.");
    txt($("st-k"), on ? "It has started" : "It could start in"); txt($("st-left"), on ? w.to && w.to > n ? "up to " + toGo(w.to - n) + " to go" : "on now" : toGo(w.from - n)); txt($("st-when"), on ? w.to && w.to > n ? "until about " + dated(w.to) : "" : dates(w.from, w.to)); hid($("st-when"), !$("st-when").textContent);
    txt(box.querySelector(".note"), "Take a paper map and a compass, and don't rely on GPS alone. Forecasts change: this one is checked every 3 hours while the tablet is online.");
    hid($("st-see"), !MAYBE.sun); if (box.hidden) { hid(box, false); $("st-ok").focus(); } clearTimeout(tick); tick = setTimeout(() => { if (!box.hidden) alarm(W); }, 5000);
  }
  function read() { hid(box, true); clearTimeout(tick); if (!W) return; closed = stormOf(W); if (APP) api("/api/tab/weather/sun", { body: { closed: true } }).catch(() => { /* it comes up again another time */ }); }
  $("st-ok").onclick = read; $("st-see").onclick = () => { read(); forecast(); };
  function warn(w) {
    const mark = w && MAYBE.sun; hid(band, !w); hid($("n-wx"), !mark); hid($("wx-sunb"), !mark); if (!w) { if (!box.hidden) { hid(box, true); clearTimeout(tick); } W = null; return; }
    txt(band.children[0], w.now ? "Solar storm now. " : "Solar storm coming. "); txt(band.children[1], stormy(w)); txt(band.querySelector("button"), MAYBE.sun ? "See the forecast" : "Details");
    if (!box.hidden) alarm(w); else { W = w; if (APP && w.new && closed !== stormOf(w)) alarm(w); }
  }

  // --- Which of its pages there are: under More > Settings --------------------------------------------------------------------------
  // (the ducting maps only in the tablet's own window: his licence has them passed on to nobody)
  const last = document.querySelector('#s-more a[data-go="s-pi"]');
  last.before(make(`<a href="#" data-go="s-wxset"><svg class="ic" viewBox="0 0 24 24">${MORE.sunset}</svg><span class="grow">Weather pages<small>Show Solar and Ducting</small></span><span class="val" id="mo-wxset"></span><svg class="chev" viewBox="0 0 24 24"><path d="M9 6l6 6-6 6"/></svg></a>`));
  { const side = document.querySelector('#nav-more [data-s="s-pi"]'); if (side) { const b = side.cloneNode(true); b.dataset.s = "s-wxset"; b.classList.remove("on"); b.lastChild.data = "Weather pages"; b.onclick = () => go("s-wxset"); side.before(b); } }
  sec.after(make(`<section id="s-wxset" data-tab="s-more" data-title="Weather pages">
    <div class="card"><div class="check first"><span>Solar<small>Solar storms, three days ahead</small></span><input type="checkbox" id="wp-sun"></div>
      <p class="note">Tropo looks for solar storms every 3 hours whether this is on or not. If one could disrupt GPS within three days, a warning comes up that you have to close.</p></div>
    <div class="card" id="wp-duct-card"><div class="check first"><span>Ducting<small>Where VHF and UHF may carry far beyond the horizon</small></span><input type="checkbox" id="wp-duct"></div>
      <p class="note">The maps are William R. Hepburn's. They are free for personal hobby use only, so please don't share them. While this is on, the tablet gets them from his site twice a day.</p></div></section>`));
  // (what was just tapped stands for a moment, whatever an answer says that was on its way by then)
  let tapped = -1e9;
  const wanted = (k, tell) => { $("wp-" + k).onchange = async e => { const on = e.target.checked, was = MAYBE[k]; tapped = performance.now(); allow(k === "sun" ? on : MAYBE.sun, k === "duct" ? on : MAYBE.duct);
    try { await tell(on); } catch (x) { allow(k === "sun" ? was : MAYBE.sun, k === "duct" ? was : MAYBE.duct); toast(x.message); } }; };
  wanted("sun", on => api("/api/tab/set", { body: { solar: on } })); wanted("duct", on => api("/api/tab/weather/ducting", { body: { on } }));
  function allow(sun, duct) {
    MAYBE.sun = sun; MAYBE.duct = duct; for (const k in MAYBE) hid(seg.querySelector(`[data-p=${k}]`), !MAYBE[k]); seg.classList.toggle("full", sun || duct);
    $("wp-sun").checked = sun; $("wp-duct").checked = duct;
    if (part in MAYBE && !MAYBE[part]) pick("today");
  }

  // --- From the page and from tab.js ---
  const went = window.go, linked = window.drawGpsLink;
  window.go = (id, quiet) => { went(id, quiet); turn(); };
  window.drawGpsLink = L => { linked(L); spot(); };                    // where you are is remembered on whichever page
  document.addEventListener("visibilitychange", turn);
  window.tropoWx = {
    part: () => part, pick, shown: () => ({ ...MAYBE }),
    // How the tablet is, each time tab.js has asked
    tab(j) { online = !!(j.net && j.net.online) || !APP; free = !!(j.net && j.net.online && j.net.free); const s = j.set || {}; if (performance.now() - tapped > 3000) allow(!!s.solar, !!s.ducts && !!j.app); hid($("wp-duct-card"), !j.app); warn(j.sun || null); },
  };
  pick(part);
})();
