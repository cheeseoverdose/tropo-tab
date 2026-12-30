// tab-fish.js - Fishing, on the bar beside Weather: an almanac. A day's best times to fish and how good the day is (web/bites.js, by the light, the moon and the tide), with the wind
// and the swell then once the forecast reaches it; a month at a time to pick a day from; what is caught round there in that month, on the Coromandel and in the Bay of
// Plenty, each with a photograph (web/fish/), by its most common name, what of it one may keep and how heavy it is (web/fish.json); all the limits; and where nobody may fish. The place is the Weather tab's. But for the wind and the swell all of it is worked out here, with no internet.
"use strict";
(() => {
  const T = window.tabWeather, X = window.tropoField, { make, note, link, now, clockAt, sunAt, hourAt, keyOf, keyPlus, dayText, Place } = T, { point, knots } = X, H = 3600;
  const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  const DAYS = ["Slow day", "Fair day", "Good day", "Very good day", "Excellent day"], GRADES = ["Fair", "Good", "Best"];
  const RULES = "https://www.mpi.govt.nz/fishing-aquaculture/recreational-fishing/fishing-rules/auckland-kermadec-fishing-rules";
  let at = null, picked = null, month = null, area = null, book = null, F = {}, id = "", t = null, asking = false, spot = null;

  const top = make(`<div class="card fs-top"><div class="hd"><b id="fs-name">–</b><button id="fs-other">Change place</button></div><p class="note" id="fs-where"></p>
    <div class="fs-day"><button id="fs-back" aria-label="The day before">‹</button><div><b id="fs-date"></b><span id="fs-rate"></span></div><button id="fs-on" aria-label="The day after">›</button></div>
    <p id="fs-say"></p><div id="fs-curve"></div><div id="fs-times"></div><p class="note" id="fs-moon"></p></div>`);
  const cal = make(`<div class="card fs-cal"><div class="hd"><button id="fs-mb" aria-label="The month before">‹</button><h2 id="fs-month"></h2><button id="fs-mn" aria-label="The month after">›</button></div>
    <div class="fs-week">${["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map(d => `<span>${d}</span>`).join("")}</div><div class="fs-days"></div><p class="note">The greener a day and the more fish, the better. Tap one to see its times.</p></div>`);
  const what = make(`<div class="card fs-what"><h2></h2><select id="fs-area" aria-label="Which stretch of coast"></select><p class="note" id="fs-about"></p><p class="note">Tap a fish for a larger photo, where and how to catch it, how many come in along the coast, and how heavy. The brighter a month, the better.</p><div class="fs-list"></div><details class="fold"><summary><span class="h">Out of season</span></summary><div class="fs-list"></div></details>
    <details class="fold" id="fs-club"><summary><span class="h">What the clubs have caught here</span></summary><p class="note"></p><div class="fs-bars"></div><p class="note"></p></details></div>`);
  const limits = make(`<div class="card fs-lims"><h2>Size and daily limits</h2><p class="note">What one person may keep on the Coromandel and in the Bay of Plenty, as far as Cape Runaway: <b></b>. These have limits of their own:</p><div class="fs-two"></div>
    <p class="note">Kahawai, John Dory, marlin, the other tunas and most other fish have none, but count in the 20. Baitfish (50 a day) and eels (6) are apart from it.</p><p class="note" id="fs-more"></p><p class="note">Measure from the tip of the nose to the V in the tail. There are no weight limits for fish.</p><p class="note" id="fs-when"></p><div class="btns"></div></div>`);
  const shut = make(`<div class="card fs-shut"><h2>Closed to fishing</h2><ul></ul><p class="note">These are the ones known here, not every rule, and they change: check before you go.</p><div class="btns"></div></div>`);
  const how = make(`<div class="card"><details class="fold"><summary><span class="h">How this is worked out</span></summary>
    <p class="note">A time counts for more when several of these fall together: first and last light, the moon overhead or underfoot, moonrise and moonset, and the turn of the tide. The tablet works it out, so it needs no internet.</p>
    <p class="note">A day goes by the moon first, as in most New Zealand fishing calendars: best in the three or four days either side of the new moon, slowest around the full moon. It gains when its best times fall at first or last light, and when the tides are big.</p>
    <p class="note">How far to trust it: University of Auckland studies of thousands of snapper trips found that the moon makes a real difference, but a small one, and calendars don't all agree. Let the weather decide first.</p>
    <div id="fs-from"></div></details></div>`);
  const picker = Place.picker(top.querySelector("#fs-other"));
  $("wx-fish").append(top, picker, cal, what, limits, shut, how); top.after(picker);
  for (const [card, name, url] of [[limits, "Fishing rules (MPI)", RULES], [shut, "Closed areas (MPI)", RULES + "#rules"]]) { const a = link(name, url); a.className = "btn"; card.lastChild.append(a); }

  // --- The day ------------------------------------------------------------------------------------------------------------------------------
  const once = f => { const had = new Map(); return (...a) => { const k = a.join(); if (!had.has(k)) { if (had.size > 400) had.clear(); had.set(k, f(...a)); } return had.get(k); }; };
  const dayOf = once((k, i, lat, lon) => Bites.of(SunMoon, Tides, T.dayFrom(k), T.dayFrom(keyPlus(k, 1)), lat, lon, i)), dayAt = k => dayOf(k, at.i, Math.round(at.at.lat * 20) / 20, Math.round(at.at.lon * 20) / 20);
  const shown = () => picked || keyOf(now()), isToday = () => shown() === keyOf(now());

  const FISH = "M1 7c3-4.300 8-6.200 13-4.600 2.100.7 3.700 1.900 4.900 3.300L23 2.200v9.600l-4.100-3.500c-1.200 1.400-2.800 2.600-4.900 3.300C9 13.200 4 11.300 1 7z";
  const fishes = (n, size) => make(`<span class="fs-n" role="img" aria-label="${n} of 5">${Array.from({ length: 5 }, (_, i) => `<svg viewBox="0 0 24 14" width="${size}" class="${i < n ? "on" : ""}"><path d="${FISH}"/></svg>`).join("")}</span>`);
  // "7:30 to 9:40 pm", "11:30 am to 2:10 pm"
  const range = (a, b) => { const p = clockAt(a), q = clockAt(b), s = p.slice(-2) === q.slice(-2); return (s ? p.slice(0, -3) : p) + " to " + q; };
  const NAMES = { dawn: m => "sunrise " + sunAt(m.to), dusk: m => "sunset " + sunAt(m.t), over: m => "moon overhead " + clockAt(m.t), under: m => "moon underfoot " + clockAt(m.t), moonrise: m => "moonrise " + sunAt(m.t), moonset: m => "moonset " + sunAt(m.t),
    high: m => "high tide " + clockAt(m.t), low: m => "low tide " + clockAt(m.t) }, ORDER = ["dawn", "dusk", "over", "under", "moonrise", "moonset", "high", "low"];
  const because = b => b.marks.slice().sort((p, q) => ORDER.indexOf(p.k) - ORDER.indexOf(q.k)).map(m => NAMES[m.k](m).replace(/\s([ap]m)$/, "\u00a0$1")).join(", "), cap = s => s.charAt(0).toUpperCase() + s.slice(1);
  const span = s => { const m = Math.max(1, Math.round(s / 60)), h = Math.floor(m / 60); return h ? h + "\u00a0h" + (m % 60 ? " " + m % 60 + "\u00a0min" : "") : m + "\u00a0min"; };
  // What the forecast has for a time: the wind and the swell in its middle, and whether that is much for a small boat (20 knots, or a swell of 2 m)
  const val = (d, k, x) => { if (!d || !d[k]) return null; const i = (x - d.from) / H, a = d[k][Math.floor(i)], b = d[k][Math.floor(i) + 1]; return a === undefined || a === null ? null : b === undefined || b === null ? a : a + (b - a) * (i - Math.floor(i)); };
  const near = (d, k, x) => { if (!d || !d[k]) return null; const v = d[k][Math.round((x - d.from) / H)]; return v === undefined ? null : v; };
  function weather(b) {
    const m = (b.from + b.to) / 2, w = val(F.air, "speed", m), g = val(F.air, "gust", m), s = val(F.sea, "swell", m), way = near(F.air, "way", m);
    return [[w === null ? "" : w < 2 ? "calm" : "wind " + knots(w) + (way === null ? "" : " from the " + point(way)) + (g !== null && g > w + 9 ? ", gusts " + knots(g) : ""), s === null ? "" : "swell " + window.tropoSea.say.metres(s)].filter(Boolean).join(", "), w >= 37 || g >= 46 || s >= 2];
  }

  function drawDay() {
    const k = shown(), d = dayAt(k), n = now(), today = isToday();
    txt($("fs-name"), at.title);
    txt($("fs-where"), !at.mine && !at.you ? "No GPS position yet, so this is for Whitianga." : at.i >= 0 && (at.you || at.tap) ? "Tides for " + at.name + ", " + Math.max(1, Math.round(at.km)) + " km away." : "");
    hid($("fs-where"), !$("fs-where").textContent);
    txt($("fs-date"), (today || k === keyPlus(keyOf(n), 1) || k === keyPlus(keyOf(n), -1) ? dayText(k) + ", " : "") + new Date(k + "T12:00:00Z").toLocaleDateString("en-NZ", { timeZone: "UTC", weekday: today ? undefined : "short", day: "numeric", month: "long" }).replace(",", ""));
    $("fs-rate").replaceChildren(fishes(d.rate, 24), DAYS[d.rate - 1]);
    // In a line: what is on now, or what is best of what is left; of another day the best there is
    const by_ = (p, q) => q.v - p.v, day = d.times.filter(b => !b.night), left = today ? day.filter(b => b.to > n) : day, on = today && d.times.find(b => n >= b.from && n < b.to), best = left.slice().sort(by_)[0];
    txt($("fs-say"), on ? GRADES[on.grade] + " fishing time now, until " + clockAt(on.to) + "." + (best && best !== on && best.v > on.v ? " Better still: " + range(best.from, best.to) + "." : "") :
      best ? (today ? "Best time left today: " : "Best time: ") + range(best.from, best.to) + (today && best.from > n ? ", in " + span(best.from - n) : "") + "." : today ? "No more good times today. Tomorrow has its own." : "No time stands out this day.");
    $("fs-times").replaceChildren(...d.times.map(b => {
      const e = make("<div class='fs-t'><b></b><i></i><p></p><p class='fs-wx'></p></div>"), [w, rough] = weather(b); e.classList.add("g" + b.grade); if (today && b.to <= n) e.classList.add("past"); if (b.night) e.classList.add("night"); if (b === on) e.classList.add("now");
      e.children[0].textContent = range(b.from, b.to); e.children[1].textContent = b === on ? "Now" : GRADES[b.grade]; e.children[2].textContent = cap(because(b)); e.children[3].textContent = cap(w); e.lastChild.classList.toggle("warn", rough); if (!w) e.lastChild.remove(); return e; }));
    const m = T.moonOn(k), [name, , said] = night(k) || [], kind = T.kindText(T.tideKind(T.dayFrom(k) + 12 * H));
    $("fs-moon").replaceChildren(T.moonPicture(m.gone, 17), " " + m.name + ". " + kind + ".", ...(name ? [document.createElement("br"), "Maramataka: ", Object.assign(document.createElement("b"), { textContent: name }), ", " + said + "."] : []));
    curve(d, n);
  }

  // The day drawn: how good each hour is, and under it the tide; the night is darker. A finger on it reads it off
  function curve(d, n) {
    const el = $("fs-curve"), W = Math.max(280, el.clientWidth || 545), A = 78, G = 14, B = 66, F_ = 20, Hi = 16 + A + G + B + F_, x = u => (u - d.from) / (d.to - d.from) * W, y = v => 16 + A - v * A, l = d.tides, up = Math.max(...l.map(q => q.m)), low = Math.min(...l.map(q => q.m)), y0 = 16 + A + G, z = m => y0 + 18 + (up - m) / (up - low) * (B - 34);
    const tide = u => { const i = Math.max(1, l.findIndex(q => q.t > u)); return Tides.between(l[i - 1], l[i], u); };
    let o = `<svg viewBox="0 0 ${W} ${Hi}" role="img" aria-label="How good each hour of the day is, and the tide">`;
    for (const [a, b] of [[d.from, d.dawn], [d.dusk, d.to]]) if (a !== null && b !== null) o += `<rect class="dark" x="${x(a).toFixed(1)}" y="16" width="${Math.max(0, x(b) - x(a)).toFixed(1)}" height="${A + G + B}"/>`;
    const hourOf = u => Number(new Intl.DateTimeFormat("en-GB", { timeZone: "Pacific/Auckland", hour: "2-digit", hourCycle: "h23" }).format(u * 1000));
    for (let u = d.from + H; u < d.to; u += H) { const h = hourOf(u); if (h % 3 === 0 && h) o += `<line class="g" x1="${x(u)}" x2="${x(u)}" y1="16" y2="${16 + A + G + B}"/><text class="x" x="${x(u)}" y="${Hi - 5}">${h === 12 ? "noon" : hourAt(u).replace(" ", "\u200a")}</text>`; }
    const line = d.line.map((v, i) => [x(d.from + i * Bites.STEP), y(v)]), path = p => p.map(([a, b], i) => (i ? "L" : "M") + a.toFixed(1) + " " + b.toFixed(1)).join("");
    o += `<path class="all" d="${path(line)}L${W} ${y(0)}L0 ${y(0)}Z"/>`;
    for (const b of d.times) { const i = Math.max(0, Math.round((b.from - d.from) / Bites.STEP)), j = Math.min(d.line.length - 1, Math.round((b.to - d.from) / Bites.STEP)), p = line.slice(i, j + 1); if (p.length > 1) o += `<path class="g${b.grade}" d="${path(p)}L${p[p.length - 1][0].toFixed(1)} ${y(0)}L${p[0][0].toFixed(1)} ${y(0)}Z"/>`; }
    let c = ""; for (let u = d.from; u <= d.to; u += 600) c += (c ? "L" : "M") + x(u).toFixed(1) + " " + z(tide(u)).toFixed(1);
    o += `<path class="l" d="${c}"/>`;
    for (const q of l) if (q.t > d.from + 1500 && q.t < d.to - 1500) { const a = Math.min(W - 27, Math.max(27, x(q.t))); o += `<text class="h" x="${a.toFixed(1)}" y="${(z(q.m) + (q.high ? -6 : 16)).toFixed(1)}">${clockAt(q.t).replace(/ ([ap])m/, "\u200a$1m")}</text>`; }
    const u = spot !== null ? spot : isToday() ? n : null;
    if (u !== null && u >= d.from && u <= d.to) { const v = Bites.value(d.marks, u), a = Math.min(W - 60, Math.max(60, x(u))), w = v >= Bites.BEST ? "best" : v >= Bites.GOOD ? "good" : v >= Bites.LEAST ? "fair" : "slow";
      o += `<line class="n" x1="${x(u).toFixed(1)}" x2="${x(u).toFixed(1)}" y1="16" y2="${16 + A + G + B}"/><circle class="n" cx="${x(u).toFixed(1)}" cy="${y(v).toFixed(1)}" r="5"/><text class="h" x="${a}" y="11">${spot === null ? "Now" : clockAt(u) + ": " + w + ", tide " + tide(u).toFixed(1) + " m"}</text>`; }
    el.innerHTML = o + "</svg>";
    el.onpointerdown = el.onpointermove = e => { if (e.type === "pointermove" && !e.buttons && e.pointerType !== "mouse") return; const r = el.getBoundingClientRect(); spot = Math.max(d.from, Math.min(d.to - 1, d.from + (e.clientX - r.left) / r.width * (d.to - d.from))); curve(d, now()); };
    el.onpointerup = el.onpointerleave = el.onpointercancel = () => { if (spot !== null) { spot = null; curve(d, now()); } };
  }

  // The night of the moon: its name, how good it is and what is said of it
  const night = once(k => {
    if (!book) return null; const mid = T.dayFrom(k) + 12 * H, no = q => Date.parse(q) / 864e5;
    const i = Bites.night(no(k), SunMoon.phases(mid - 32 * 86400, mid + 32 * 86400).filter(p => p.k === 0 || p.k === 2).map(p => ({ full: p.k === 2, day: no(keyOf(p.t)) }))); return i === null ? null : book.nights[i];
  });

  // --- The month ----------------------------------------------------------------------------------------------------------------------------
  let filling = 0;
  function drawMonth() {
    const m = month || shown().slice(0, 7), [Y, M] = m.split("-").map(Number), n = new Date(Date.UTC(Y, M, 0)).getUTCDate(), first = (new Date(Date.UTC(Y, M - 1, 1)).getUTCDay() + 6) % 7, today = keyOf(now()), box = cal.querySelector(".fs-days"), mine = ++filling;
    txt($("fs-month"), MONTHS[M - 1] + " " + Y);
    const key = [m, at.i, at.at.lat.toFixed(1), at.at.lon.toFixed(1)].join(), again = box.dataset.k === key; box.dataset.k = key;
    if (!again) box.replaceChildren(...Array.from({ length: first }, () => document.createElement("i")), ...Array.from({ length: n }, (_, i) => { const k = m + "-" + String(i + 1).padStart(2, "0"), b = make("<button><b></b><span></span></button>"); b.dataset.k = k; b.firstChild.textContent = i + 1; b.onclick = () => { pickDay(k); scrollToEl(top); }; return b; }));
    for (const b of box.querySelectorAll("button")) { b.classList.toggle("today", b.dataset.k === today); b.classList.toggle("sel", b.dataset.k === shown()); b.classList.toggle("past", b.dataset.k < today); }
    if (again && !box.dataset.half) return; box.dataset.half = "1";
    // (a few at a time: a month is some 30 000 places of the moon)
    const todo = [...box.querySelectorAll("button")].filter(b => !b.dataset.r); (function more() {
      if (mine !== filling || T.live() !== "fish") return; const end = performance.now() + 14;
      while (todo.length && performance.now() < end) { const b = todo.shift(), k = b.dataset.k, d = dayAt(k), p = T.moonOn(k); b.dataset.r = d.rate; b.lastChild.replaceWith(fishes(d.rate, 11)); if (p.main) b.append(T.moonPicture(p.gone, 15)); b.setAttribute("aria-label", dayText(k) + ": " + DAYS[d.rate - 1] + (p.main ? ", " + p.name.toLowerCase() : "")); }
      if (todo.length) requestAnimationFrame(more); else delete box.dataset.half; })();
  }

  // --- What is about ------------------------------------------------------------------------------------------------------------------------
  const away = (a, p) => Math.hypot((p.lat - a.lat) * 111.2, (p.lon - a.lon) * 111.2 * Math.cos(a.lat * Math.PI / 180)), el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = String(text).replace(/(\d) (k?m|cm|k?g)\b/g, "$1\u00a0$2"); return e; };
  const CLUB = "Mercury Bay Game Fishing Club", open = new Set();
  // Whose photograph it is, with its licence, as each asks for
  const DEED = l => l === "CC0" ? "https://creativecommons.org/publicdomain/zero/1.0/" : /^CC BY/.test(l) ? "https://creativecommons.org/licenses/" + l.slice(3).toLowerCase().replace(" ", "/") + "/" : "";
  function photo(f, large) {
    const i = el("img", large ? "" : "fs-pic"); i.width = 720; i.height = 360; i.loading = "lazy"; i.decoding = "async"; i.alt = large ? f.name : ""; i.src = "/fish/" + f.id + ".webp"; if (!large) { i.onerror = () => i.remove(); return i; }
    const e = el("figure", "fs-photo"), [by, lic, page] = f.photo, c = el("figcaption"), deed = DEED(lic); i.onerror = () => e.remove(); c.append("Photo: ", link(by, page), ", ", deed ? link(lic, deed) : lic, ", cropped"); e.append(i, c); return e;
  }
  // "600 g", "1.2 kg", "31 kg"
  const heavy = w => w < 0.975 ? Math.round(w * 20) * 50 + " g" : (w < 9.95 ? Number(w.toFixed(1)) : Math.round(w)) + " kg";
  // What of a fish one may keep: its least length and how many a day, lit up, or that it has no such limit; and where it is another past Cape Runaway, for the stretch that goes on there
  function keepOf(f, here) {
    const e = el("div", "fs-keep"), [name, cm, day] = book.limits.list.find(q => q[3] === f.id) || [], p = here.past && book.limits.past[name], all = "counts in the " + book.limits.all + " a day"; if (cm) e.append(el("span", "on", cm + " cm or longer")); if (day) e.append(el("span", "on", day + " a day"));
    if (!cm || !day) e.append(el("span", "", cm ? all : day ? "any size" : "No limit of its own, " + all)); if (p) e.append(el("span", "", `past Cape Runaway ${p[0]} cm${p[1] ? ", " + p[1] + " a day" : ""}`)); return e;
  }
  // Where along the coast it is caught: what a hundred people brought home at each ramp, or what each place's clubs weigh and tag in a season; lit where this stretch is
  const mean = l => { const k = l.filter(v => v !== null); return k.reduce((p, q) => p + q, 0) / k.length; }, many = n => n > 0 && n < 1 ? "<1" : String(Math.round(n)), AT = { mercury: "whitianga", mayor: "tauranga" };
  function along(f, here) {
    const mine = AT[here.id] || here.id, ramps = book.ramps.filter(r => r[3][f.id]).map(([at, area, n, c]) => [at, area === mine, c[f.id] / n * 100]), l = ramps.length ? ramps : book.clubs.list.filter(c => c.catch[f.id]).map(c => [c.at, (c.areas[0] || "tauranga") === mine, mean(c.catch[f.id])]);
    if (!l.length) return []; const e = el("div", "fs-at"); e.append(...l.map(([at, on, n]) => { const c = el("div", on ? "on" : ""); c.append(el("small", "", at), el("b", "", many(n))); return c; }));
    return [el("p", "", ramps.length ? "Brought home by every 100 people, at the ramps:" : "Weighed or tagged in an average season, by the clubs at:"), e];
  }
  // What has been caught on a stretch: by its clubs in a season, on the whole and in the leanest and the best; at Mayor Island and off Tauranga, what Tauranga's club wrote down as from there
  function drawCaught(here) {
    const box = $("fs-club"), [, about, bars, more] = box.children, name = id => (book.fish.find(f => f.id === id) || { name: id === "black" ? "Black marlin" : id }).name, c = book.clubs.list.find(q => q.areas.includes(here.id)), s = book.spots.from[here.id], WORDS = ["", "", "two", "three", "four", "five"];
    const low = q => /^(John|Hāp)/.test(q) ? q : q.charAt(0).toLowerCase() + q.slice(1), l = c ? Object.entries(c.catch).map(([id, k]) => { const h = k.filter(v => v !== null); return [name(id), mean(k), many(mean(k)), Math.min(...h) + " to " + Math.max(...h)]; }) : Object.entries(s).map(([id, n]) => [name(id), n, n, "of " + book.spots.of[id]]);
    l.sort((p, q) => q[1] - p[1]); const top_ = l[0][1], said = Object.entries(c && s || {}).filter(q => q[1] > 2).map(([id, n]) => n + " " + low(name(id)));
    txt(about, c ? `What ${c.name} weighed or tagged in an average season, and beside it the leanest and the best of ${WORDS[Object.values(c.catch)[0].filter(v => v !== null).length]} between 2020 and 2026.` + (here.id === "eastcape" ? " Te Kaha's last one isn't in it." : " Fish from farther off are in it too: most southern bluefin tuna come from off Waihau Bay.")
      : "Tauranga Sport Fishing Club writes down where each fish came from. These came from here in four seasons between 2020 and 2026, of all that it had a place for.");
    bars.replaceChildren(...l.map(([a, n, b, small]) => { const e = make("<div><span></span><i><u></u></i><b></b><small></small></div>"); e.children[0].textContent = a; e.querySelector("u").style.width = Math.max(1, n / top_ * 100) + "%"; e.children[2].textContent = b; e.children[3].textContent = small; return e; }));
    txt(more, said.length ? "Tauranga's club wrote down as from here, in four seasons: " + said.join(", ").replace(/, ([^,]*)$/, " and $1") + "." : ""); hid(more, !said.length);
  }
  function row({ f, much, when }, here, m) {
    const e = make("<details class='fs-f'><summary><div><b></b></div><div class='fs-m' role='img'></div></summary><div class='fs-more'><div></div></div></details>"), [name, months] = e.firstChild.children, more = e.lastChild, say = more.lastChild, l = book.limits.list.find(q => q[3] === f.id);
    name.firstChild.textContent = f.name; if (much === 1) name.append(" ", el("small", "", "at times")); if (f.also) name.append(" ", el("span", "fs-also", f.also)); e.firstChild.prepend(photo(f)); e.firstChild.append(keepOf(f, here));
    months.append(...[...f.months].map((v, i) => el("i", "m" + v + (i === m ? " on" : ""), MONTHS[i][0]))); months.setAttribute("aria-label", "Best in " + ([...f.months].map((v, i) => v === "3" ? MONTHS[i] : "").filter(Boolean).join(", ") || "no month above others"));
    say.append(el("p", "", f.where + " " + f.how), ...along(f, here)); if (l && l[4]) say.append(el("p", "", l[4]));
    if (f.w) { const by = el("div", "fs-by"); by.append(...f.by.map(cm => { const c = el("div"); c.append(el("small", "", cm + " cm"), el("b", "", heavy(f.w[0] * cm ** f.w[1] / 1000))); return c; })); say.append(by); }
    const big = (f.big || []).map(([kg, year, who]) => `${who ? who + " " : ""}${kg} kg, in ${year}`).join("; "), said = [f.kg ? "Usually about " + heavy(f.kg) + "." : "", big ? `The biggest at ${CLUB}: ${big}.` : ""].filter(Boolean).join(" "); if (said) say.append(el("p", "", said));
    // (the large photograph comes with the first look at it)
    const show = () => { if (e.open && !e.querySelector(".fs-photo")) more.prepend(photo(f, true)); }; e.open = open.has(f.id); show(); e.ontoggle = () => { show(); if (e.open) open.add(f.id); else open.delete(f.id); }; return e;
  }
  function drawWhat() {
    if (!book) return;
    const m = Number(shown().slice(5, 7)) - 1, close = book.areas.slice().sort((p, q) => away(p, at.at) - away(q, at.at))[0], here = book.areas.find(a => a.id === area) || close, far = !area && away(close, at.at) > 130, k = [m, here.id, far].join(); if (what.dataset.k === k) return; what.dataset.k = k;
    txt(what.firstChild, "What's about in " + MONTHS[m]);
    const sel = $("fs-area"); if (!sel.options.length) { sel.append(...book.areas.map(a => new Option(a.name, a.id))); sel.onchange = () => { area = sel.value; drawWhat(); }; } if (sel.value !== here.id) sel.value = here.id;
    txt($("fs-about"), (far ? "There is only a list for the Coromandel and the Bay of Plenty so far. " : "") + here.about);
    const own = here.months || {}, mine = book.fish.filter(f => here.fish[f.id]).map(f => own[f.id] ? { ...f, months: own[f.id] } : f).map(f => ({ f, much: here.fish[f.id], when: Number(f.months[m]) })).sort((p, q) => q.when + q.much - p.when - p.much || q.much - p.much), rows = l => l.map(q => row(q, here, m));
    // (what one goes out for first, then what is nearer in)
    const [in_, out] = what.querySelectorAll(".fs-list"), KINDS = [["game", "Game fish"], ["reef", "Reef and inshore"], ["deep", "Deep bottom"]];
    in_.replaceChildren(...KINDS.flatMap(([k, name]) => { const l = mine.filter(q => q.when >= 2 && q.f.kind === k); return l.length ? [el("h3", "", name), ...rows(l)] : []; })); const rest = mine.filter(q => q.when < 2); out.replaceChildren(...rows(rest)); hid(out.parentNode, !rest.length);
    drawCaught(here);
    // The limits, in two halves beside each other; and what is closed there
    const L = book.limits, two = limits.querySelector(".fs-two"), past = Object.entries(L.past).map(([name, [cm, day]]) => `${name.toLowerCase()} ${cm} cm${day ? " and " + day + " a day" : ""}`).join(", ");
    if (!two.firstChild) { const half = Math.ceil(L.list.length / 2); txt(limits.querySelector("b"), L.all + " fish a day in all"); for (const l of [L.list.slice(0, half), L.list.slice(half)]) { const t = make("<table><thead><tr><th>Fish</th><th>Smallest</th><th>A day</th></tr></thead><tbody></tbody></table>"); t.lastChild.append(...l.map(([name, cm, day]) => { const r = el("tr"); r.append(el("td", "", name), el("td", "", cm ? cm + " cm" : "–"), el("td", "", day || "–")); return r; })); two.append(t); }
      txt($("fs-when"), `MPI's limits since ${L.since}, read on ${L.read}. They change: check before you go, or text the fish's name to 9889, which is free. Crayfish and shellfish have their own.`); }
    txt($("fs-more"), L.list.filter(l => l[4]).map(l => l[0] + ": " + l[4].charAt(0).toLowerCase() + l[4].slice(1)).join(" ") + (here.past ? " Past Cape Runaway: " + past + "." : ""));
    hid(shut, !here.shut.length); shut.querySelector("ul").replaceChildren(...here.shut.map(s => { const l = el("li"), [text, name, url] = [].concat(s); l.textContent = text; if (url) l.append(" ", link(name, url), "."); return l; }));
    const from = $("fs-from"), web = (name, url) => link(name, url); if (!from.firstChild) from.append(
      note("What is caught where, and when: what each club weighed and tagged in five seasons, from the New Zealand Sport Fishing Council's ", web("yearbooks", "https://www.nzsportfishing.co.nz/nzsfc-yearbooks-previous-years/"), "; ", web("Tauranga's lists", "https://www.tsfc.co.nz/wp-content/uploads/2026/07/Full-Catch-25-26.pdf"), ", with the day and the place of each fish; what people had at the ", web("boat ramps", "https://fs.fish.govt.nz/Doc/24707/FAR-2019-23-Aerial-access-survey-recreational-FMA1.pdf.ashx"), " on 47 days of 2017–18; Fisheries New Zealand's reports on ", web("game fish", "https://fs.fish.govt.nz/Doc/26186/FAR-2025-53-New-Zealand-billfish-and-gamefish-tagging-2022-23-to-2024-25.pdf.ashx"), " and ", web("southern bluefin tuna", "https://fs.fish.govt.nz/Doc/26187/FAR-2025-52-Recreational-harvest-southern-bluefin-tuna-New-Zealand-2024-25.pdf.ashx"), "; and local skippers, in ", web("NZ Fishing News", "https://www.fishing.net.nz/fishing-destinations/new-zealand/bay-of-plenty-east-cape/fishing-the-bay-of-plenty-new-zealand/"), ". A guide, not a promise: some years bring ten times the fish of others."),
      note("Limits: ", web("MPI's notice", "https://www.mpi.govt.nz/dmsdocument/72810-Fisheries-Recreational-Management-Controls-Notice-No.2-2026"), " for recreational fishing. Usual weights, and weights by length: ", web("a survey of what people kept", "https://www.mpi.govt.nz/dmsdocument/64284-FAR-202428-Mean-weight-estimates-for-recreational-fisheries-in-2022-23"), " in 2022–23. Biggest: the club's ", web("records", "https://mbgfc.co.nz/records/"), "."),
      note("The nights of the moon: Ngāti Kahungunu's names, from Elsdon Best, 1922, as on ", web("Te Ara", "https://teara.govt.nz/en/maramataka-the-lunar-calendar/page-2"), ". Other iwi have their own."));
  }

  // --- All of it ----------------------------------------------------------------------------------------------------------------------------
  function pickDay(k) { picked = k === keyOf(now()) ? null : k; spot = null; month = shown().slice(0, 7); draw(); ask(); }
  function draw() {
    if (!Tides.ready || T.live() !== "fish") return;
    at = Place.now(); const k = [at.i, at.at.lat.toFixed(2), at.at.lon.toFixed(2)].join(); if (k !== id) { id = k; F = {}; area = null; }
    drawDay(); drawMonth(); drawWhat();
  }
  // The wind and the swell, for the days that the forecast has
  async function ask() {
    if (asking || !at) return; const d = Date.parse(shown() + "T00:00:00Z") / 1000 - now(); if (d > 7.5 * 86400 || d < -2 * 86400 || F.air && now() - F.asked < 900) return;
    asking = true; const was = id; let busy = false;
    for (const [kind, p] of [["air", at.at], ["sea", at.sea]]) try { const j = await T.api(`/api/tab/weather/place?kind=${kind}&lat=${p.lat.toFixed(4)}&lon=${p.lon.toFixed(4)}`); if (id === was && j.data) F[kind] = j.data; busy = busy || j.busy; } catch (e) { /* it does without */ }
    asking = false; if (id === was && !busy) F.asked = now(); if (T.live() !== "fish") return; if (id === was) drawDay(); clearTimeout(t); t = setTimeout(id === was && !busy ? tick : ask, id === was && !busy ? 30000 : 900);
  }
  function tick() { clearTimeout(t); if (T.live() !== "fish") return; draw(); t = setTimeout(tick, 30000); ask(); }
  async function start() {
    clearTimeout(t);
    try { await Place.load(); if (!book) { const r = await fetch("/fish.json"); if (!r.ok) throw new Error("HTTP " + r.status); book = await r.json(); } } catch (e) { txt($("fs-say"), "The almanac didn't load: " + e.message); t = setTimeout(start, 3000); return; }
    if (T.live() !== "fish") return; month = shown().slice(0, 7); tick();
  }
  const step = n => { const [Y, M] = (month || shown().slice(0, 7)).split("-").map(Number), d = new Date(Date.UTC(Y, M - 1 + n, 1)); month = d.toISOString().slice(0, 7); drawMonth(); };
  $("fs-back").onclick = () => pickDay(keyPlus(shown(), -1)); $("fs-on").onclick = () => pickDay(keyPlus(shown(), 1)); $("fs-mb").onclick = () => step(-1); $("fs-mn").onclick = () => step(1);
  Place.heard(() => { if (T.live() === "fish") tick(); }); addEventListener("resize", () => { if (T.live() === "fish" && at) drawDay(); });
  T.put("fish", { start, stop() { clearTimeout(t); spot = null; picked = null; } });
  window.tropoFish = { state: () => ({ at, key: shown(), day: at && dayAt(shown()), month, area, night: night(shown()), F }), pick: pickDay, DAYS, fishes, range, of: (p, k) => dayOf(k, p.i, Math.round(p.at.lat * 20) / 20, Math.round(p.at.lon * 20) / 20) };
})();
