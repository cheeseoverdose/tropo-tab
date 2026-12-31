// tab-star.js - More > Star fix: where you are, by the stars. Start, and the tablet does the rest but the turning: it waits until it lies still, looks up, says when it
// wants to be turned or lifted, takes a photo again that was no good, and stops when it is as sure as was asked for. The camera, the tilt chip and what is kept are the
// tablet's (starfix.py, Stars.java); the stars are found and named in a worker, and the place worked out in web/starfix.js. A practice goes through all of it indoors: the
// real camera and tilt chip, with a made-up sky over Whitianga in place of what they see. No GPS comes into a fix; where there is some, it is only set beside it after.
// A rough place comes first; by that it is looked up how much gravity leans there, and the place put right (starfix.js). A second whole reading at the same spot can
// then be asked for, and the two are averaged.
"use strict";
(() => {
  const F = window.StarFix, APP = window.TropoTab, make = html => { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstChild; };
  const STAR = '<path d="M12 3.200l2.600 5.700 6.200.700-4.600 4.200 1.300 6.100L12 16.800l-5.500 3.100 1.300-6.100L3.200 9.600l6.200-.700z"/>', CHEV = '<svg class="chev" viewBox="0 0 24 24"><path d="M9 6l6 6-6 6"/></svg>';
  const op = (o, more) => api("/api/tab/star", { body: { op: o, ...more } }), wait = ms => new Promise(r => setTimeout(r, ms));

  // What each level takes. turn: how far round from the photo before it (degrees); lift: which edge has something under it. good: sure enough within so many km (19 times of 20)
  const Q = { turn: 90 }, TOP = { turn: 90, lift: "top" }, SIDE = { turn: 90, lift: "side" }, LEVELS = {
    low: { name: "Low", plan: [{}, { turn: 180 }], long: 6, good: 9, says: "2 photos, about a minute. Usually within 3 km." },
    medium: { name: "Medium", plan: [{}, Q, Q, Q], long: 8, good: 7, says: "4 photos, about 3 minutes. Usually within 2 km." },
    high: { name: "High", plan: [{}, Q, Q, Q, TOP, SIDE], long: 8, good: 2.5, says: "6 photos, about 5 minutes. Usually within 1 km." },
    super: { name: "Super high", plan: [{}, Q, Q, Q, TOP, TOP, SIDE, SIDE, Q, Q, Q, Q], long: 12, good: 1.6, says: "12 photos, about 10 minutes. Usually within half a kilometre." } };
  const EXTRA = 4, PRETEND = { lat: -36.8333, lon: 175.7, name: "Whitianga" };

  // --- The page ------------------------------------------------------------------------------------------------------------------------------------------------

  document.querySelector('#s-more a[data-go="s-pi"]').before(make(`<a href="#" data-go="s-star"><svg class="ic" viewBox="0 0 24 24">${STAR}</svg><span class="grow">Star fix<small>Your position from the stars, with no GPS</small></span><span class="val" id="mo-star"></span>${CHEV}</a>`));
  { const side = document.querySelector('#nav-more [data-s="s-pi"]'); if (side) { const b = side.cloneNode(true); b.dataset.s = "s-star"; b.classList.remove("on"); b.lastChild.data = "Star fix"; b.onclick = () => go("s-star"); side.before(b); } }
  const page = make(`<section id="s-star" data-tab="s-more" data-title="Star fix">
    <div class="card" id="sf-card" hidden><h2 id="sf-title"></h2><b class="sf-at" id="sf-at"></b><p class="sf-sure" id="sf-sure"></p><p class="note" id="sf-gps" hidden></p><p class="note" id="sf-why"></p>
      <div class="btns"><button class="primary" id="sf-map">Show on the map</button><button id="sf-more">Take a second reading</button><button id="sf-copy">Copy readings</button><button id="sf-shut">Close</button></div>
      <p class="note" id="sf-more-n" hidden></p>
      <div class="sf-photos" id="sf-photos"></div><div class="btns" id="sf-end"><button class="danger" id="sf-drop">Delete this fix</button></div></div>
    <div class="card"><h2>Find your position by the stars</h2>
      <p class="note first">The tablet photographs the stars, names them, and works out where you are. It uses no GPS, phone network or internet. All it needs is a clear, dark sky and the right time.</p>
      <h3 class="sf-h">Accuracy</h3><div class="seg" id="sf-level" role="group" aria-label="Accuracy">${Object.entries(LEVELS).map(([k, v]) => `<button data-v="${k}">${v.name}</button>`).join("")}</div><p class="note" id="sf-says"></p>
      <h3 class="sf-h">Camera</h3><div class="seg" id="sf-side" role="group" aria-label="Camera"><button data-v="front">Front (best)</button><button data-v="back">Back</button></div><p class="note" id="sf-sees"></p>
      <div class="btns sf-go"><button class="primary" id="sf-start">Start</button><button id="sf-try">Practice indoors</button></div></div>
    <div class="card"><h2>Before you start</h2><ul class="sf-checks"><li id="sf-clock"><i></i><span><b>Clock</b><small></small></span><button>Check now</button></li><li id="sf-cam"><i></i><span><b>Camera</b><small></small></span></li><li id="sf-chip"><i></i><span><b>Tilt sensor</b><small></small></span></li></ul></div>
    <div class="card"><details class="fold" id="sf-adv"><summary><span class="h">Settings</span><span class="v" id="sf-adv-v"></span></summary>
      <label class="field"><span>Length of each look</span><select id="sf-o-exp"></select></label><label class="field"><span>Sensitivity (ISO)</span><select id="sf-o-iso"></select></label><label class="field"><span>Looking time for each photo</span><select id="sf-o-long"></select></label>
      <p class="note">Automatic takes the longest look the camera has, up to 2 seconds, at the most its chip gives by itself. A longer time for each photo finds fainter stars and reads the tilt sensor for longer.</p>
      <label class="field"><span>Clock is ahead by, in seconds</span><input id="sf-o-ahead" type="text" inputmode="decimal" autocomplete="off" placeholder="0"></label><p class="note">Only used when the tablet hasn't been online since it was started. Hold its clock against a time signal, and type the difference here. If it is behind, put a minus in front.</p>
      <div class="check"><span>Beeps<small>The back camera needs them: the screen is face down</small></span><input type="checkbox" id="sf-o-beep"></div></details></div>
    <div class="card"><h2>How to get a good fix</h2><ol class="sf-how">
      <li><b>Wait for a clear, dark sky.</b> About an hour and a half after sunset. Keep away from lights and trees, and away from a bright Moon if you can.</li>
      <li><b>Find something solid.</b> A table, a deck, a wall or hard ground. Not a boat, and not a car.</li>
      <li><b>Let the tablet cool for 10 minutes</b> where you will use it. Its tilt sensor drifts while it cools.</li>
      <li><b>Tap Start, lay the tablet down and let go.</b> The screen goes black while the camera looks. Until it beeps, don't touch the tablet or the table, and don't lean over the camera.</li>
      <li><b>When it beeps, turn it a quarter turn on the spot and let go.</b> It sees that it lies still and takes the next photo by itself.</li>
      <li><b>For High and Super high, have a book ready</b>, or anything else 1 to 3 cm thick. The tablet says when to put it under one end or side. The stars then show how true the tilt sensor is, and later fixes are better for it.</li></ol>
      <p class="note">The turning matters most. A tilt sensor can be a degree out, which is 111 km. Turning the tablet shows how far out it is, and cancels it.</p>
      <p class="note">Hills and deep sea pull "down" a little sideways, which moves a fix by a few hundred metres. The tablet works out roughly where it is first, looks up how much that is there, and puts the fix right. For the closest fix of all, take a second reading at the same spot when the first is done. The two are averaged.</p>
      <p class="note">With the back camera the tablet lies on its screen, so go by the beeps. One: turn it a quarter turn. Two: turn it half-way round. Three: put the book under one end, then under a long side. A low tone: that photo was no good, so leave it where it is.</p>
      <p class="note">How gravity leans: LINZ, Toitū Te Whenua Land Information New Zealand (CC BY 4.0), and beyond New Zealand EGM2008, of the US National Geospatial-Intelligence Agency.</p></div>
    <div class="card" id="sf-old"><h2>Your fixes</h2><p class="note first" id="sf-none">None yet.</p><div class="rows" id="sf-list"></div></div></section>`);
  $("s-more").after(page);
  // While it goes on: nothing but dark red, as bright light spoils a night's eyes, and the photo
  const run_ = make(`<div id="star-run" role="dialog" aria-modal="true" aria-label="Star fix" hidden><div class="sr-in"><p class="sr-top"><span id="sr-n"></span></p><div class="sr-pic" id="sr-pic"></div><b id="sr-say" aria-live="polite"></b><p id="sr-more"></p><div class="sr-dots" id="sr-dots"></div>
    <div class="sr-btns"><button id="sr-stop">Stop</button><button id="sr-done" hidden>Finish with these</button></div></div></div>`), big = make(`<div id="star-big" hidden><div class="sb-in"></div><button aria-label="Close">✕</button></div>`);
  document.body.append(run_, big);

  let S = null, level = "medium", side = "front", busy = null, shown = null, poll = null, loaded = null;
  // The settings: "" is automatic
  const O = { exp: "", iso: "", long: "", ahead: "", beep: "1" }, LOOKS = [4, 2, 1, 0.5, 0.25, 0.125, 0.0625, 0.033], ahead = () => { const v = parseFloat(String(O.ahead).replace(",", ".")); return Number.isFinite(v) && Math.abs(v) < 86400 ? v : 0; };
  function options() {
    const cam = S && S.cams[side] || {}, fill = (id, list, v) => { const el = $(id), key = JSON.stringify(list); if (el.dataset.k !== key) { el.dataset.k = key; el.replaceChildren(...list.map(([k, w]) => { const o = document.createElement("option"); o.value = k; o.textContent = w; return o; })); } if (document.activeElement !== el) { el.value = v; if (el.selectedIndex < 0) el.value = ""; } };
    fill("sf-o-exp", [["", "Automatic"], ...(cam.manual && cam.exp ? LOOKS.filter(v => v * 1e9 <= cam.exp[1] * 1.02 && v * 1e9 >= cam.exp[0]) : []).map(v => [String(v), seconds(v * 1e9)])], O.exp);
    fill("sf-o-iso", [["", "Automatic"], ...(cam.manual && cam.iso ? [200, 400, 800, 1600, 3200, 6400].filter(v => v >= cam.iso[0] && v <= cam.iso[1]) : []).map(v => [String(v), String(v)])], O.iso);
    fill("sf-o-long", [["", "Automatic"], ...[4, 8, 12, 20, 30].map(v => [String(v), v + " seconds"])], O.long); if (document.activeElement !== $("sf-o-ahead")) $("sf-o-ahead").value = O.ahead; $("sf-o-beep").checked = O.beep !== "0";
    txt($("sf-adv-v"), O.exp || O.iso || O.long || ahead() || O.beep === "0" ? "Changed" : "Automatic");
  }
  const chosen = () => { pickers(); if (S) { options(); checks(); } op("choose", { set: { level, side, ...O } }).catch(() => {}); };
  const pad = (v, n) => String(v).padStart(n, "0"), km = v => v < 0.95 ? Math.round(v * 20) * 50 + " m" : v < 9.95 ? v.toFixed(1) + " km" : Math.round(v) + " km";
  const dm = (v, pos, neg) => { const a = Math.abs(v), d = Math.floor(a + 1e-9), m = (a - d) * 60; return `${d}° ${m.toFixed(1)}' ${v < 0 ? neg : pos}`; }, spot = r => dm(r.lat, "N", "S") + ", " + dm(r.lon, "E", "W");
  const at = s => new Date(s * 1000).toLocaleString("en-NZ", { weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });

  function pickers() {
    for (const b of $("sf-level").children) { b.classList.toggle("on", b.dataset.v === level); b.setAttribute("aria-pressed", b.dataset.v === level); }
    for (const b of $("sf-side").children) { b.classList.toggle("on", b.dataset.v === side); b.setAttribute("aria-pressed", b.dataset.v === side); }
    txt($("sf-says"), LEVELS[level].says + (LEVELS[level].plan.some(p => p.lift) ? " You need a book, or anything else 1 to 3 cm thick." : ""));
    txt($("sf-sees"), side === "front" ? "The tablet lies on its back and you read the screen." : "Sees more stars, which helps through haze or moonlight. The tablet lies on its screen, so you go by the beeps.");
  }
  const seconds = ns => { const s = ns / 1e9; return s >= 0.95 ? s.toFixed(s < 9.95 && Math.abs(s - Math.round(s)) > 0.04 ? 1 : 0) + " s" : "1/" + Math.round(1 / s) + " s"; };
  function checks() {
    const set = (id, how, words) => { $(id).className = how; txt($(id).querySelector("small"), words); }, c = S.clock, cam = S.cams[side], g = S.gain[side];
    if (c.checked === null) set("sf-clock", "sf-no", "Not compared with the internet's clock since the tablet was started. " + (ahead() ? `Your own correction of ${ahead()} s is used.` : "Join Wi-Fi once before you go: a second out moves you 370 m."));
    else set("sf-clock", c.within_ms < 1500 ? "sf-ok" : "sf-no", `Compared with the internet's clock ${ago(c.checked)}. Right to about ${c.within_ms < 950 ? Math.max(0.01, c.within_ms / 1000).toFixed(c.within_ms < 95 ? 2 : 1) : Math.round(c.within_ms / 1000)} s.`);
    if (!cam) set("sf-cam", "sf-no", S.why || "This tablet has no such camera.");
    else set("sf-cam", "sf-ok", cam.manual && cam.exp ? (e => `Looks for ${seconds(e.ns)} at a time, and adds ${e.frames} looks up into each photo.`)(settings(cam, LEVELS[level])) : "It can't be set by hand, so it adds many short looks up into each photo.");
    if (g) set("sf-chip", "sf-ok", `Measured against the stars on ${new Date(g.at * 1000).toLocaleDateString("en-NZ", { day: "numeric", month: "long" })}. Every fix uses that.`);
    else set("sf-chip", "", "Not measured yet. A High or Super high fix does that, and every fix after it is better for it.");
    hid($("sf-start"), !cam); hid($("sf-try"), !cam);
  }
  function list() {
    const rows = S.fixes.map(f => { const r = f.result, a = make(`<a href="#"><svg class="ic" viewBox="0 0 24 24">${STAR}</svg><span class="grow"><span></span><small></small></span><span class="val"></span>${CHEV}</a>`);
      txt(a.querySelector(".grow span"), r ? spot(r) : "No fix"); txt(a.querySelector("small"), `${at(f.at)} · ${(LEVELS[f.level] || LEVELS.low).name}, ${f.photos} photos`); txt(a.querySelector(".val"), r ? "± " + km(r.within) : ""); a.onclick = e => { e.preventDefault(); open(f.id); }; return a; });
    $("sf-list").replaceChildren(...rows); hid($("sf-none"), rows.length > 0); txt($("mo-star"), rows.length ? String(rows.length) : "");
  }
  async function load() { S = await api("/api/tab/star"); if (S.set.level in LEVELS && !loaded) level = S.set.level; if (S.set.side in S.cams && !loaded) side = S.set.side; if (!(side in S.cams)) side = Object.keys(S.cams)[0] || side; if (!loaded) for (const k in O) if (k in S.set) O[k] = S.set[k]; loaded = true; pickers(); options(); checks(); list(); return S; }
  function look() { clearTimeout(poll); if (cur !== "s-star" || busy || document.hidden) return; load().catch(e => { if (!S) toast(e.message); }).finally(() => { clearTimeout(poll); if (cur === "s-star" && !busy) poll = setTimeout(look, 15000); }); }
  $("sf-level").onclick = e => { const b = e.target.closest("button"); if (!b) return; level = b.dataset.v; chosen(); };
  $("sf-side").onclick = e => { const b = e.target.closest("button"); if (!b) return; if (S && !S.cams[b.dataset.v]) return toast("This tablet has no such camera"); side = b.dataset.v; chosen(); };
  for (const k of ["exp", "iso", "long", "ahead"]) $("sf-o-" + k).onchange = e => { O[k] = e.target.value.trim(); chosen(); }; $("sf-o-beep").onchange = e => { O.beep = e.target.checked ? "1" : "0"; chosen(); };
  $("sf-clock").lastElementChild.onclick = async e => { const b = e.target; b.disabled = true; try { S.clock = (await op("clock")).clock; checks(); } catch (x) { toast(x.message); } b.disabled = false; };

  // --- The stars, found and named beside the page -----------------------------------------------------------------------------------------------------------------

  let W = null, asked = 0; const waits = new Map();
  function worker() {
    if (W) return W;
    W = new Worker("/starfix-worker.js"); W.onmessage = e => { const w = waits.get(e.data.id); if (w) { waits.delete(e.data.id); e.data.error ? w[1](new Error(e.data.error)) : w[0](e.data); } };
    W.onerror = () => { for (const w of waits.values()) w[1](new Error("The stars couldn't be worked on")); waits.clear(); W = null; stars = null; };
    return W;
  }
  const work = (m, over) => new Promise((ok, no) => { const id = ++asked; waits.set(id, [ok, no]); worker().postMessage({ id, ...m }, over || []); });
  let stars = null;
  const sky = () => stars = stars || fetch("/stars.json").then(r => { if (!r.ok) throw new Error("The stars couldn't be read"); return r.json(); }).then(async s => { await work({ stars: s }); F.work({ stars: s }); return s; }).catch(e => { stars = null; throw e; });
  /* How a plumb line leans round a place: a piece of the tablet's maps of that (lean.py), which are more than a page should hold. True: that is known now, and wasn't before */
  async function leaning(at) { if (F.upright(at)) return false; try { const r = await fetch(`/star/lean?lat=${at.lat}&lon=${at.lon}`); if (!r.ok) return false; F.plumb(F.leanMap(await r.arrayBuffer())); return true; } catch (e) { return false; } }
  const nameOf = (s, k) => s[k][3] || "";

  // --- Sounds: few and plain, as the screen may be face down ---------------------------------------------------------------------------------------------------------

  // (in the app by the way that keeps them out of a radio's cable, as loud as the tablet goes: Sfx.java. In another browser by that itself)
  let ear = null; const HEARD = { turn: "star1", half: "star2", lift: "star3", again: "starlow", taken: "startaken", done: "stardone" };
  function tones(which) {
    if (O.beep === "0") return;
    if (window.tropoSound && tropoSound.on) { if (HEARD[which]) tropoSound.play(HEARD[which], tropoSound.ASKED, 1, true); return; }
    try {
      ear = ear || new (window.AudioContext || window.webkitAudioContext)(); if (ear.state === "suspended") ear.resume(); const t = ear.currentTime + 0.05;
      for (const [f, from, long] of BEEP[which]) { const o = ear.createOscillator(), g = ear.createGain(); o.frequency.value = f; g.gain.setValueAtTime(0, t + from); g.gain.linearRampToValueAtTime(0.5, t + from + 0.01); g.gain.setValueAtTime(0.5, t + from + long - 0.03); g.gain.linearRampToValueAtTime(0, t + from + long); o.connect(g).connect(ear.destination); o.start(t + from); o.stop(t + from + long + 0.02); }
    } catch (e) { /* no sound here: the screen says it too */ }
  }
  const BEEP = { hush: [[1040, 0, 0.02]], turn: [[1040, 0, 0.35]], half: [[1040, 0, 0.25], [1040, 0.4, 0.25]], lift: [[1040, 0, 0.2], [1040, 0.32, 0.2], [1040, 0.64, 0.2]], again: [[330, 0, 0.7]], taken: [[1560, 0, 0.07]], done: [[780, 0, 0.18], [1040, 0.2, 0.18], [1560, 0.4, 0.5]] };

  // --- What to do next, in a picture: the tablet from above, and the arrow or the book ----------------------------------------------------------------------------------

  const TABLET = '<rect x="-31" y="-46" width="62" height="92" rx="7"/><rect class="g" x="-25" y="-36" width="50" height="72" rx="2"/><circle class="f" cx="0" cy="-41" r="1.8"/>';
  function picture(p, first) {
    const back = busy && busy.side === "back", what = p.lift ? `<g class="b"><rect ${p.lift === "top" ? 'x="-24" y="-60" width="48" height="19"' : 'x="22" y="-24" width="19" height="48"'} rx="2"/></g>` : "";
    const arc = first || p.stay ? "" : p.turn === 180 ? '<path class="a" d="M0 -66A66 66 0 0 1 0 66"/><path class="a" d="M10 57L-1 66L10 75"/>' : '<path class="a" d="M0 -66A66 66 0 0 1 66 0"/><path class="a" d="M57 -10L66 1L75 -10"/>';
    $("sr-pic").innerHTML = `<svg viewBox="-80 -80 160 160" aria-hidden="true">${what}${back ? '<rect x="-31" y="-46" width="62" height="92" rx="7"/><circle class="f" cx="-22" cy="-37" r="3.500"/>' : TABLET}${arc}</svg>`;
  }
  const say = (head, more) => { txt($("sr-say"), head); txt($("sr-more"), more || ""); };
  function dots() {
    const b = busy; if (!b) return; const n = Math.max(b.plan.length, b.shots.length), el = $("sr-dots");
    el.innerHTML = Array.from({ length: n }, (_, i) => { const s = b.shots[i]; return `<i class="${!s ? "" : s.sol ? s.sol.ok ? "ok" : "no" : "on"}">${s && s.sol && s.sol.ok ? s.sol.pairs.length : ""}</i>`; }).join("");
    hid($("sr-done"), good(b).length < 2);
  }
  const good = b => b.shots.filter(s => s.sol && s.sol.ok);

  // --- One fix, from Start to the end --------------------------------------------------------------------------------------------------------------------------------------

  class Stop extends Error { }
  const alive = b => { if (busy !== b || b.stop) throw new Stop(); };
  /* How to set a camera: as long a look as it has up to two seconds (the sky turns a third of a dot in that), as sensitive as its chip is by itself, and as many looks as fill the level's time */
  function settings(cam, lv, dim) {
    const long = +O.long || lv.long; if (!cam.manual || !cam.exp) return { ns: 0, iso: 0, frames: 250, most: long * 1300 };
    const ns = Math.max(cam.exp[0], Math.min(cam.exp[1], O.exp ? O.exp * 1e9 : 2e9) / (dim || 1)), iso = Math.max(cam.iso[0], Math.min(+O.iso || cam.analog || 1600, cam.iso[1])), frames = Math.max(1, Math.min(200, Math.round(long * 1e9 / Math.max(ns, 6.7e7))));
    return { ns, iso, frames, most: Math.round(frames * Math.max(ns / 1e6, 70) * 2.5 + 9000) };
  }
  // The likely focal length in dots: from what the camera says of itself, then about a phone camera's
  const guesses = (cam, k) => { const f = cam.focal && cam.wide ? cam.focal / cam.wide * cam.w : 0, usual = cam.w * 0.8; return [k, f > cam.w * 0.4 && f < cam.w * 2 ? f : 0, usual, usual * 1.22, usual * 0.82].filter(Boolean); };

  const lay = b => { const l = b.flats, n = l.length; if (!n) return [null, 0]; const m = [0, 1].map(k => l.reduce((t, v) => t + v[k], 0) / n); return [m, Math.max(...l.map(v => Math.hypot(v[0] - m[0], v[1] - m[1]))) / 9.8 * 57.3]; };
  /* Until it has been moved, if it has to be, and lies still again */
  async function settle(b, p, first) {
    let moved = first || p.stay, calm = 0, t = performance.now(), nag = t, told = "";
    for (;;) {
      alive(b); const r = await op("now", { ms: 450 }); alive(b); if (b.enough) return null; if (r.error) throw new Error(r.error); if (!r.felt) { if (performance.now() - t > 6000) throw new Error("The tilt sensor says nothing"); await wait(300); continue; }
      if (r.jump < b.floor) b.floor = Math.max(0.004, r.jump);
      const long = (performance.now() - t) / 1000, still = Math.max(0.035, b.floor * 3) * Math.min(4, Math.max(1, long / 12)), z = r.felt[2] / 9.8, right = b.side === "front" ? z : -z;
      if (r.jump > Math.max(0.09, b.floor * 6)) { moved = true; calm = 0; } else if (r.jump < still) calm++; else calm = 0;
      const [flat, slope] = lay(b), apart = flat ? Math.hypot(r.felt[0] - flat[0], r.felt[1] - flat[1]) / 9.8 * 57.3 : null, up = 1 + slope / 2, down = 2 + slope;      // how far it leans from how it lay flat (degrees)
      if (p.lift && apart !== null && apart > up + 0.5 || p.turn && b.last && r.jump < still && Math.hypot(...r.felt.map((v, i) => v - b.last[i])) > 0.02) moved = true;      // (or while the page was still thinking)
      run_.classList.toggle("down", b.side === "back" && right > 0.5);
      const wrong = right < 0.8 ? (b.side === "front" ? "Lay the tablet flat on its back" : "Lay the tablet flat on its screen") : p.lift && calm > 3 && moved && apart !== null && apart < up ? "It isn't lifted enough. Put something thicker under it" : !p.lift && b.lifted && moved && calm > 3 && apart !== null && apart > down ? "Take the book out, and lay the tablet flat" : "";
      if (wrong) { if (told !== wrong) { say(wrong); told = wrong; } if (calm > 3) calm = 3; } else if (told) { told = ""; instruct(b, p, first); }
      if (moved && !wrong && calm >= 4) return r;
      if (!moved && performance.now() - nag > 25000) { nag = performance.now(); beep(p); }
      await wait(330);
    }
  }
  const beep = p => tones(p.stay ? "again" : p.lift && !p.kept ? "lift" : p.turn === 180 ? "half" : "turn");
  function instruct(b, p, first) {
    const face = b.side === "front" ? "on its back" : "on its screen, with the camera looking up", end_ = p.lift === "top" ? "the camera end" : "one long side";
    txt($("sr-n"), `${b.practice ? "Practice. " : ""}Photo ${b.shots.length + 1} of ${Math.max(b.plan.length, b.shots.length + 1)}`); picture(p, first);
    if (first && !p.stay) say("Lay the tablet " + face, "On something solid. Then let go and stand back. Don't lean over it, and don't touch the table.");
    else if (p.stay) say("Leave it where it is", p.why || "That photo was no good. Taking it again.");
    else if (p.lift && p.kept) say("Turn it a quarter turn", `Keep the book where it is, under ${p.lift === "top" ? end_ : "that long side"} of the tablet. Then let go.`);
    else if (p.lift) say(p.lift === "top" ? "Put the book under the camera end" : "Put the book under a long side", `Turn the tablet a quarter turn, with ${end_} lifted 1 to 3 cm. Then let go.`);
    else if (p.flat) say("Take the book out", "Lay the tablet flat, turned a quarter turn. Then let go.");
    else if (p.turn === 180) say("Turn it half-way round", "On the spot. Then let go.");
    else say("Turn it a quarter turn", (p.why ? p.why + " " : "") + "On the spot. Then let go.");
  }
  const near = (a, b) => Math.abs(a[0] - b[0]) < 2.2 && Math.abs(a[1] - b[1]) < 2.2;
  /* What stays at the same spot of the picture while the tablet is turned is a fault of the camera's chip, not a star */
  function faults(b) {
    const all = b.shots.filter(s => s.all), out = [], half = Math.max(1, (all.length - 1) / 2); if (all.length < 2) return out;
    for (const s of all) for (const d of s.all) { if (out.some(f => near(f, d))) continue; let k = 0; for (const o of all) if (o !== s && o.all.some(e => near(e, d)) && ++k >= half) { out.push(d); break; } }
    return out;
  }
  function named(b, s, a) { s.found = a.dots; s.dots = a.dots.map(d => [+d.x.toFixed(2), +d.y.toFixed(2), Math.round(d.light)]); s.sol = a.sol; s.worked = a.took; if (a.sol.ok) b.f = a.sol.lens.f; }
  /* Those that match no stars once more, without the faults of the chip that show by now */
  async function again(b) {
    const bad = b.shots.some(s => s.sol && !s.sol.ok && s.all) ? faults(b) : []; if (!bad.length) return;
    for (const s of b.shots) { if (!s.sol || s.sol.ok || !s.all) continue; const left = s.found.filter(d => !bad.some(f => near(f, [d.x, d.y]))); if (left.length === s.found.length || left.length < 6) continue; const a = await work({ dots: left, W: s.w, H: s.h, ms: s.ms, guess: guesses(b.cam, b.f), sure: !!b.f }); alive(b); if (a.sol.ok) { named(b, s, a); b.faulty = true; } }
    dots();
  }
  /* One photo: what the camera saw, and in the background which stars those are */
  async function photo(b, p) {
    say("Hold still", "The screen goes dark while the camera looks."); await wait(900); alive(b); run_.classList.add("dark"); if (APP && APP.dim) APP.dim(true); await wait(250);
    const n = b.next++, e = b.exposure; let r;
    try { r = await op("look", { frames: e.frames, most: e.most, id: b.practice ? null : b.id, n }); } finally { run_.classList.remove("dark"); if (APP && APP.dim) APP.dim(false); }
    alive(b); tones("taken"); if (!r.felt) throw new Error("The tilt sensor said nothing while the camera looked");
    const s = { n, ms: r.utc, sys: r.ms, up: r.up, felt: r.felt, jump: r.jump, readings: r.n, exp: r.exp, iso: r.iso, frames: r.frames, took: r.took, w: r.w, h: r.h, mean: r.mean, stride: r.stride, rows: r.rows, checked: r.checked, late: r.late, ends: r.ends, lift: p.lift || null };
    b.last = r.felt; b.round += p.turn || 0; let m = { url: `/star/${r.turn}.raw`, W: r.w, H: r.h, frames: r.frames, ms: r.utc, guess: guesses(b.cam, b.f), sure: !!b.f, faults: b.faulty ? faults(b) : [] };
    if (b.practice) {                                          // (the camera's own picture is of a ceiling)
      const f = guesses(b.cam)[0], q = F.pretend({ ms: r.utc, ...PRETEND, round: b.round + (Math.random() - 0.5) * 16, lift: p.lift === "top" ? [5, 0] : p.lift ? [0, 5] : [0, 0], slope: [0.5, -0.3], front: b.side === "front", by: b.cam.turn, W: r.w, H: r.h, f });
      s.real = r.felt; s.felt = q.felt; m = { ...m, url: undefined, dots: q.dots };
    }
    b.shots.push(s); dots();
    s.done = work(m).then(a => { s.all = a.all; s.sky = a.sky; named(b, s, a); }, x => { s.sol = { ok: false, why: "error", said: x.message }; s.dots = []; }).then(() => { if (busy === b) { dots(); if (!b.practice) keep(b).catch(() => {}); } });
    return s;
  }
  const stood = (b, s) => { b.shots.splice(b.shots.indexOf(s), 1); b.lost.push(s); };
  /* In a practice there is light: what the camera sees, to look at after, and whether each row of it is as long as Android says (starfix.py puts that right where it isn't) */
  async function daylight(b) {
    const cam = b.cam, by = cam.manual && cam.exp; let ns = 1.6e7, iso = by ? Math.max(cam.iso[0], Math.min(cam.iso[1], 200)) : 0, r;
    for (let k = 0; k < 7; k++) {
      ns = by ? Math.max(cam.exp[0], Math.min(cam.exp[1], 2.5e8, ns)) : 0; await op("set", { ns, iso, near: 0 }); alive(b); if (!by) await wait(1200);
      r = await op("look", { frames: 1, most: 9000, lit: true, id: "practice", n: 0 }); alive(b);
      const dark = r.mean < 55 && ns < Math.min(cam.exp ? cam.exp[1] : 0, 2.5e8), bright = r.mean > 185 && by && ns > cam.exp[0] * 1.5; if (r.lean) { b.lean = r.lean; continue; } if (!dark && !bright) break;
      ns *= Math.max(0.04, Math.min(14, (112 / Math.max(3, r.mean)) ** 1.9));
    }
    b.light = { mean: r.mean, ns: r.exp, lean: b.lean || r.lean };
  }
  /* The place from the photos there are. Lifted, they show whether the camera's picture lies as Android says: another way round fits far better where it doesn't */
  const lies = b => { const g = S.gain[b.side]; return g && Number.isFinite(g.by) && !b.practice ? g.by : b.cam.turn; };
  function solve(b) {
    const use = good(b), g = S.gain[b.side], c = S.clock; if (!b.practice) for (const s of use) { s.ms = c.checked !== null ? s.up + c.base : s.sys - ahead() * 1000; s.checked = c.checked; }
    const known = g && !b.practice ? { gain: g.gain, sd: g.sd.map(v => Math.hypot(v, 0.0008)) } : null; if (!use.length) return null;
    const with_ = by => F.solvePlace(use.map(s => ({ sol: s.sol, axes: F.axesOf(b.side === "front", by), felt: s.felt, ms: s.ms, frame: F.frameAt(s.ms), n: s.n })), known);
    let r = with_(lies(b)); r.by = lies(b);
    if (use.some(s => s.lift) && use.length > 3 && r.grainDeg > 0.05) for (const k of [90, 180, 270]) { const by = (lies(b) + k) % 360, q = with_(by); if (q.grainDeg < r.grainDeg / 4) { r = q; r.by = by; } }
    return r;
  }
  /* ... roughly first, and then put right by how gravity leans there */
  async function place(b) { const r = solve(b); return r && await leaning(r.rough) ? solve(b) : r; }
  /* One more whole reading at the same spot: the average of that and of those before it */
  const both = (f, r) => { const one = p => ({ lat: p.lat, lon: p.lon, own: p.own || p.within, plumb: p.plumb || null, coarse: !!p.coarse, photos: p.photos }), all = [...(f.result.readings || [one(f.result)]), one(r)]; return { ...r, ...F.average(all), photos: all.reduce((n, p) => n + p.photos, 0), readings: all }; };
  const short = r => r && { lat: r.lat, lon: r.lon, within: r.within, own: r.own, rough: r.rough, plumb: r.plumb && r.plumb.map(v => Math.round(v)), coarse: r.coarse, photos: r.photos, off: r.off, gain: r.gain, gainSd: r.gainSd, drift: r.drift, grain: r.grainDeg, turned: r.turned, by: r.by, slope: r.each.map(e => e.slope.map(v => +v.toFixed(3))), left: r.each.map(e => +e.left.toFixed(3)) };
  const record = b => ({ id: b.id, at: b.at, level: b.level, side: b.side, version: 1, cam: b.cam, set: b.exposure, clock: b.clock, ahead: ahead(), light: b.light, faulty: !!b.faulty, result: b.result || null, said: b.said,
    shots: (b.said ? b.shots.concat(b.lost.slice(-4)).sort((p, q) => p.n - q.n) : b.shots).filter(s => s.sol).map(s => ({ ...s, done: undefined, sol: undefined, all: undefined, found: undefined, seen: s.all ? s.all.length : 0, ok: s.sol.ok, why: s.sol.why, named: s.sol.ok ? s.sol.pairs.map(p => [p.i, p.k]) : [], R: s.sol.ok ? s.sol.R : null, lens: s.sol.ok ? s.sol.lens : null })) });
  const keep = b => op("keep", { fix: record(b) });

  async function run(practice, before) {
    if (busy) return; if (!window.tropoTab.may("camera")) return window.tropoTab.allow("camera", () => run(practice, before)); if (before) { level = before.level; side = before.side; pickers(); } const lv = LEVELS[level], d = new Date(), b = busy = { practice, level, side, plan: lv.plan.map(p => ({ ...p })), shots: [], lost: [], flats: [], said: null, next: 1, round: Math.random() * 360, floor: 0.02, at: d / 1000, cam: null, stop: false,
      id: d.getFullYear() + pad(d.getMonth() + 1, 2) + pad(d.getDate(), 2) + "-" + pad(d.getHours(), 2) + pad(d.getMinutes(), 2) + pad(d.getSeconds(), 2) };
    tones("hush"); clearTimeout(poll); hid(run_, false); run_.className = ""; document.body.classList.add("star-on"); hid($("sr-done"), true); $("sr-dots").innerHTML = ""; $("sr-pic").innerHTML = ""; txt($("sr-n"), practice ? "Practice" : before ? "Star fix, reading " + ((before.result.readings || [1]).length + 1) : "Star fix"); say("Getting ready"); if (APP) APP.keepOn(true);
    let end = null;
    try {
      let [s] = await Promise.all([load(), sky()]); if (practice) await leaning(PRETEND); alive(b);
      if (!practice && (s.clock.checked === null || s.clock.checked > 3600)) { say("Getting ready", "Comparing the clock with the internet's."); await Promise.race([op("clock").catch(() => {}), wait(5000)]); s = await load(); alive(b); }
      b.cam = s.cams[side]; b.clock = s.clock; if (!b.cam) throw new Error("This tablet has no such camera");
      let dim = 1, focus = 0; const set = async () => { b.exposure = settings(b.cam, lv, dim); await op("set", { ns: b.exposure.ns, iso: b.exposure.iso, near: focus }); };
      await op("open", { side }); alive(b); b.beat = setInterval(() => op("now", { ms: 100 }).catch(() => {}), 6000); if (practice) { say("Getting ready", "Trying the camera in this light."); await daylight(b); } await set();
      const todo = b.plan.slice(); let first = true, extra = 0, tries = 0, slow = 0, was = null;
      while (todo.length && !b.enough) {
        const p = todo.shift(); p.kept = !!(p.lift && was && was.lift === p.lift && !p.stay); p.flat = !p.lift && !p.stay && !!(was && was.lift); instruct(b, p, first); if (!first) beep(p);
        if (!await settle(b, p, first)) break; let t;
        try { t = await photo(b, p); } catch (e) {            // (it promised a longer look than it has)
          if (e instanceof Stop || !b.exposure.ns || slow >= 3 || !/no picture|stopped|couldn't be set/i.test(e.message)) throw e;
          slow++; dim *= 4; say("Getting ready", "The camera can't look for that long. Trying a shorter look."); await op("close"); await wait(900); await op("open", { side }); alive(b); await set(); todo.unshift({ ...p, stay: true, why: "Trying a shorter look." }); continue;
        }
        if (b.side === "front" ? t.felt[2] < 0 : t.felt[2] > 0) { stood(b, t); todo.unshift(p); continue; }
        if (t.jump > Math.max(0.12, b.floor * 8)) { stood(b, t); todo.unshift({ ...p, turn: 0, stay: true, why: "The tablet was moved. Taking that one again." }); if (++tries > 12) throw new Error("The tablet doesn't lie still long enough. Put it on something solid"); dots(); continue; }
        if (!p.lift) b.flats.push(t.real || t.felt); else b.lifted = true;
        const LAMPS = "points of light were seen, but they match no stars. Lamps, trees or cloud may be in the way";
        if (first) {                                          // the first one says whether it goes at all
          say("Looking for stars", "This takes a few seconds."); await t.done; alive(b); if (t.sol.why === "error") throw new Error(t.sol.said);
          if (!t.sol.ok && t.all.length < 12) {
            stood(b, t); dots(); tries++; const bright = t.mean > 150;
            if (bright) { dim *= 3; await set(); } else if (tries === 1) { b.exposure.frames = Math.min(250, b.exposure.frames * 2); b.exposure.most *= 2; } else if (b.cam.near) { focus = [0, 0, 0.12, 0.3][tries] || 0; await op("set", { ns: b.exposure.ns, iso: b.exposure.iso, near: focus }); }
            if (tries >= (bright ? 5 : b.cam.near ? 4 : 3)) throw new Error(bright ? "The sky is still too bright. Wait until it is darker, or keep away from lamps" : t.all.length < 8 ? `Only ${t.all.length} stars were seen. Is the sky clear above the tablet, and the lens clean?` : t.all.length + " " + LAMPS);
            todo.unshift({ ...p, stay: true, why: bright ? "The sky was too bright for it. Trying a shorter look." : `${t.all.length} stars were seen, which is too few. Looking again.` }); continue;
          }
          first = false; tries = 0; b.unsure = !t.sol.ok;
        } else if (b.unsure) {                                // what the first one saw matched nothing: now that it was turned, faults of the chip can be told from stars
          say("Looking for stars", "This takes a few seconds."); await t.done; await again(b); alive(b); if (!good(b).length && b.shots.length > 1) throw new Error(t.all.length + " " + LAMPS); b.unsure = false;
        }
        was = p.stay ? { ...p } : p;
        if (!todo.length) {                                   // all of them: are they good, and is that sure enough?
          say("Working it out", "Naming the last stars."); while (b.shots.some(x => !x.sol)) { await Promise.all(b.shots.map(x => x.done)); alive(b); } await again(b); alive(b);
          const r = await place(b); alive(b); for (const x of b.shots.filter(x => !x.sol.ok)) { stood(b, x); if (extra < EXTRA) { extra++; todo.push({ turn: 90, lift: x.lift, why: "One more, as one photo had too few stars." }); } }
          dots(); if (!todo.length && r && r.within > lv.good && extra < EXTRA) { extra++; todo.push({ turn: 90, why: "One more, to be surer." }); }
        }
      }
      say("Working it out"); await Promise.all(b.shots.map(x => x.done)); await again(b); if (!practice) { await load(); b.clock = S.clock; } alive(b); const r = await place(b); if (!r) throw new Error("There were too few stars for a fix"); b.solved = r; b.result = before ? both(before, short(r)) : short(r); tones("done");
      if (!practice) { await keep(b); if (r.gainSd.every((v, i) => i === 2 || v < 0.004)) op("learn", { side, gain: r.gain, sd: r.gainSd, by: r.by }).catch(() => {}); }
      end = b;
    } catch (e) {
      clearInterval(b.beat); op("close").catch(() => {});
      if (!(e instanceof Stop)) { tones("again"); run_.className = ""; $("sr-pic").innerHTML = ""; say("No fix this time", /[.?!]$/.test(e.message) ? e.message : e.message + "."); hid($("sr-done"), true); txt($("sr-stop"), "Close"); b.said = e.message; if (!practice && b.shots.length + b.lost.length) { await keep(b).catch(() => {}); end = b; } await new Promise(r => { $("sr-stop").onclick = r; }); $("sr-stop").onclick = halt; }
      else if (!practice) op("delete", { id: b.id }).catch(() => {});
    }
    clearInterval(b.beat); txt($("sr-stop"), "Stop"); if (APP) { APP.keepOn(false); window.tropoTab.relight(); } op("close").catch(() => {}); hid(run_, true); document.body.classList.remove("star-on"); busy = null;
    if (end) { card(record(end), end); scrollToEl($("sf-card")); } look();
  }
  const halt = () => { if (busy) busy.stop = true; };
  $("sf-start").onclick = () => run(false); $("sf-try").onclick = () => run(true); $("sr-stop").onclick = halt; $("sr-done").onclick = () => { if (busy) { busy.enough = true; hid($("sr-done"), true); say("Working it out"); } };

  // --- What came of it --------------------------------------------------------------------------------------------------------------------------------------------------------

  function card(f, b) {
    const r = f.result, practice = !!(b && b.practice); shown = { f, practice }; hid($("sf-card"), false);
    txt($("sf-title"), practice ? "Practice done" : "Star fix, " + at(f.at)); txt($("sf-at"), r ? spot(r) : "No fix"); txt($("sf-sure"), r ? `Within ${km(r.within)}, 19 times out of 20` : "");
    const few = f.shots.filter(s => s.ok).map(s => s.named.length), notes = [];
    if (practice) { const a = f.shots[0], reads = Math.round(a.readings / Math.max(0.1, a.took / 1000)); notes.push(`The made-up sky was the one over ${PRETEND.name}. The answer came out ${km(Math.max(0.05, F.kmBetween(r, PRETEND)))} from it.`, `The camera took ${a.frames} looks of ${seconds(a.exp)} for each photo, and the tilt sensor was read ${reads} times a second. Below is what the camera saw in this light: it should be a plain picture, with no stripes.`); }
    else if (r) { const many = r.readings; if (many) notes.push(`The average of ${many.length} readings, ${r.photos} photos in all. They came out ${km(Math.max(0.05, ...many.flatMap((p, i) => many.slice(i + 1).map(q => F.kmBetween(p, q)))))} apart.`);
      if (r.plumb) notes.push(`Hills and deep sea pull "down" a little sideways there, which would have moved the fix by ${km(Math.max(0.05, Math.hypot(...r.plumb) / 1000))}. That is taken off${r.coarse ? ", by a map of the whole world, which is coarser than New Zealand's own" : ""}.`);
      else if ("plumb" in r) notes.push("Hills and deep sea pull \"down\" a little sideways. How much wasn't known for there, so it isn't taken off.");
      const lean = Math.hypot(r.off[0], r.off[1]) * 57.3, slope = Math.max(...r.slope.filter((_, i) => !f.shots.filter(s => s.ok)[i].lift).map(s => Math.hypot(...s)), 0); notes.push(`${many ? "In the last one, " : ""}${few.length} photos, ${Math.min(...few)} to ${Math.max(...few)} stars named in each. The tilt sensor was ${lean.toFixed(2)}° out, and the turning cancelled that.`);
      if (slope > 0.8 && !f.shots.some(s => s.lift) && r.gainSd[0] > 0.006) notes.push(`What it lay on slopes by ${slope.toFixed(1)}°. Something more level gives a better fix, and so does High.`); if (f.shots.some(s => s.checked === null)) notes.push(f.ahead ? `The clock was corrected by the ${f.ahead} s you gave.` : "The clock hadn't been compared with the internet's, so it may be further out to the east or west."); }
    else notes.push(/[.?!]$/.test(f.said || "") ? f.said : (f.said || "It was stopped") + ".", "Its photos are below, and Copy readings has all that was measured.");
    txt($("sf-why"), notes.join(" ")); beside(); hid($("sf-end"), practice); hid($("sf-map"), !r);
    const more = r && !practice && Date.now() / 1000 - f.at < 10800, n = r && r.readings ? r.readings.length : 1; hid($("sf-more"), !more); hid($("sf-more-n"), !more);
    txt($("sf-more"), n > 1 ? "Take another reading" : "Take a second reading"); txt($("sf-more-n"), n > 1 ? "Each one more sharpens it a little less than the one before." : "A second reading at this same spot, averaged with this one, brings it about a quarter closer.");
    if (practice) { const p = make(`<img class="sf-lit" alt="What the camera saw">`); p.src = "/star/practice/0.jpg?" + f.id; $("sf-photos").replaceChildren(p); return; }
    $("sf-photos").replaceChildren(...f.shots.map(s => { const p = make(`<button><img alt="" loading="lazy"><small></small></button>`); p.firstChild.src = `/star/${f.id}/${s.n}-s.jpg`; txt(p.lastChild, s.ok ? `${s.n}: ${s.named.length} stars` : `${s.n}: ${s.seen} dots, none named`); p.setAttribute("aria-label", `Photo ${s.n}, ${s.named.length} stars named`); p.onclick = () => large(f, s); return p; }));
  }
  // What GPS says, where there is any: only to compare with
  function beside() { const r = shown && !shown.practice && shown.f.result, g = r && typeof gfix !== "undefined" && gfix && Date.now() / 1000 - shown.f.at < 1800 ? gfix : null; hid($("sf-gps"), !g); if (g) txt($("sf-gps"), `GPS puts you ${km(Math.max(0.05, F.kmBetween(r, g)))} from there. It had no part in the fix.`); }
  async function open(id) { try { card((await api("/api/tab/star/fix/" + id)).fix); scrollToEl($("sf-card")); } catch (e) { toast(e.message); } }
  $("sf-more").onclick = () => { if (shown && shown.f.result) run(false, shown.f); };
  $("sf-shut").onclick = () => { hid($("sf-card"), true); shown = null; };
  $("sf-drop").onclick = async () => { const f = shown && shown.f; if (!f || !await ask("Delete this fix and its photos?", "Delete", true)) return; try { await op("delete", { id: f.id }); if (mark && mark.id === f.id) put(null); hid($("sf-card"), true); shown = null; look(); } catch (e) { toast(e.message); } };
  $("sf-copy").onclick = async () => { if (!shown) return; const text = JSON.stringify(shown.practice ? { practice: true, ...shown.f } : shown.f), t = document.createElement("textarea"); t.value = text; t.style.cssText = "position:fixed;top:0;left:0;opacity:0"; document.body.append(t); t.select(); let ok = false; try { ok = document.execCommand("copy"); } catch (e) { /* below */ } t.remove(); if (!ok) try { await navigator.clipboard.writeText(text); ok = true; } catch (e) { /* no */ } toast(ok ? "Copied. Paste it in a message to have it looked at" : "This tablet didn't let it be copied"); };
  // One photo large, with the names of its stars
  async function large(f, s) {
    const box = big.firstChild; box.innerHTML = `<img alt="Photo ${s.n}" src="/star/${f.id}/${s.n}.jpg"><svg viewBox="0 0 ${s.w} ${s.h}" aria-hidden="true"></svg>`; box.style.aspectRatio = s.w + "/" + s.h; hid(big, false);
    try { const all = await sky(), u = s.w / 1000; box.lastChild.innerHTML = s.named.map(([i, k]) => { const d = s.dots[i], name = nameOf(all, k); return d ? `<circle cx="${d[0]}" cy="${d[1]}" r="${9 * u}"/>` + (name ? `<text x="${d[0] + 14 * u}" y="${d[1] + 6 * u}" font-size="${17 * u}">${name.replace(/[<&]/g, "")}</text>` : "") : ""; }).join(""); } catch (e) { /* the photo by itself */ }
  }
  big.onclick = () => { hid(big, true); big.firstChild.innerHTML = ""; };

  // --- On the GPS page's map: the place, and how sure it is --------------------------------------------------------------------------------------------------------------------------

  let mark = null; try { mark = JSON.parse(localStorage.getItem("star.map")); } catch (e) { /* none kept */ }
  function put(m) { mark = m; try { m ? localStorage.setItem("star.map", JSON.stringify(m)) : localStorage.removeItem("star.map"); } catch (e) { /* for now, then */ } if (gmap) gmap.draw(); }
  const pin = make(`<div class="sf-pin" hidden><i></i><svg viewBox="0 0 24 24" aria-hidden="true">${STAR}</svg><span></span></div>`);
  function over(M) {
    hid(off, !mark); hid(pin, !mark || !M.w); if (!mark || !M.w) return;
    const { grid } = TropoMap.lib, v = M.eye || M.view, [x, y] = grid(mark.lat, mark.lon), [, y2] = grid(mark.lat + mark.within / 111.19, mark.lon), r = Math.abs(y2 - y) / v.r, px = (x - v.x) / v.r + M.w / 2, py = (v.y - y) / v.r + M.h / 2;
    pin.style.transform = `translate(${px.toFixed(1)}px, ${py.toFixed(1)}px)`; const c = pin.firstChild.style; c.width = c.height = 2 * r + "px"; c.left = c.top = -r + "px"; txt(pin.lastChild, `${mark.practice ? "Practice" : "Star fix"}, ${mark.when} · within ${km(mark.within)}`);
  }
  const off = make(`<button id="g-star" hidden>Take the star fix off the map</button>`); off.onclick = () => put(null);
  const maps = window.gpsMap; window.gpsMap = () => { const M = maps(); if (M && !M.star) { M.star = true; const draw = M.draw; M.draw = function () { draw.call(this); over(this); }; M.cv.after(pin); $("g-mapcard").append(off); } return M; };
  $("sf-map").onclick = () => {
    const f = shown && shown.f, r = f && f.result; if (!r) return;
    put({ id: f.id, lat: r.lat, lon: r.lon, within: r.within, practice: shown.practice, when: new Date(f.at * 1000).toLocaleTimeString("en-NZ", { hour: "numeric", minute: "2-digit" }) });
    go("s-gps"); const M = gpsMap(); if (!M) return toast("The map isn't here"); const show = () => { const [x, y] = TropoMap.lib.grid(r.lat, r.lon); M.center(x, y, Math.max(4, r.within * 1000 * 3.4 / Math.max(300, Math.min(M.el.clientWidth, M.el.clientHeight)))); }; show(); setTimeout(show, 350); scrollToEl($("g-mapcard"));
  };

  const went = window.go; window.go = (id, quiet) => { if (busy && id !== "s-star") halt(); went(id, quiet); if (id === "s-star") look(); };
  document.addEventListener("visibilitychange", () => { if (document.hidden && busy) halt(); else look(); });
  window.tropoStar = { state: () => ({ S, busy, shown, mark, level, side }), run, get busy() { return !!busy; }, LEVELS, settings };
  if (cur === "s-star") look();
})();
