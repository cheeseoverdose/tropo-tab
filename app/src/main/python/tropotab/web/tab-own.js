// tab-own.js - the tablet's own pages, where Tropo has the tablet to itself (Owner.java; Tropo OS): under More, Wi-Fi, Screen and
// sound, Clock; and on The tablet its power, and giving it back. It comes after tab.js, which tells it what the tablet is
// (tropoOwn.tab). Elsewhere, and in another device's browser, none of it shows.
"use strict";
(() => {
  const APP = window.TropoTab || null;
  if (!APP) return;
  let has = null, O = null, loading = false, t = null, open = null, held = 0, os = null;
  const make = html => { const e = document.createElement("template"); e.innerHTML = html.trim(); return e.content.firstChild; };
  const IC = { wifi: "M4 9.5a12 12 0 0 1 16 0M7 13a7.500 7.500 0 0 1 10 0M10 16.4a3.200 3.200 0 0 1 4 0M12 19.500v.01",
    disp: "M4 5h16v11H4zM9 20h6M12 16v4", clk: "M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16zM12 8v4.500l3 1.800" };
  const row = (id, name) => make(`<a href="#" data-go="s-${id}" class="own-row"><svg class="ic" viewBox="0 0 24 24"><path d="${IC[id]}"/></svg>
    <span class="grow">${name}</span><span class="val" id="mo-${id}"></span><svg class="chev" viewBox="0 0 24 24"><path d="M9 6l6 6-6 6"/></svg></a>`);
  const page = (id, title, html) => make(`<section id="s-${id}" data-tab="s-more" data-title="${title}">${html}</section>`);

  // --- Their places: rows in More above "The tablet", and a page each ---
  const last = document.querySelector('#s-more a[data-go="s-pi"]'), pi = $("s-pi");
  const rows = [row("wifi", "Wi-Fi"), row("disp", "Screen and sound"), row("clk", "Clock")];
  pi.before(
    page("wifi", "Wi-Fi", `
      <div class="card"><div class="check first"><span>Wi-Fi</span><input type="checkbox" id="ow-on"></div>
        <div class="kv" id="ow-now" hidden><div>Network</div><div id="ow-name"></div><div>Speed</div><div id="ow-speed"></div>
          <div>Address</div><div id="ow-addr"></div></div>
        <p class="note warn" id="ow-bad" hidden></p></div>
      <div class="card" id="ow-nearc"><h2>Networks here</h2><div id="ow-near"></div><p class="note" id="ow-none"></p></div>
      <div class="card" id="ow-farc"><h2>Kept, not here now</h2><div id="ow-far"></div></div>
      <div class="card"><div class="check first"><span>Bluetooth<small>For the Kestrel DROP</small></span><input type="checkbox" id="ow-bt"></div></div>
      <div class="card"><button class="wide" id="ow-more">Android's Wi-Fi settings</button>
        <p class="note">For a hidden network, one that wants a user name, a fixed address, or the tablet as a hotspot.</p></div>`),
    page("disp", "Screen and sound", `
      <div class="card"><h2>Screen</h2>
        <label class="field"><span>Brightness</span><input type="range" id="os-bright" min="0" max="100"></label>
        <label class="field"><span>Goes off by itself after</span><select id="os-off"></select></label>
        <p class="note" style="margin:-4px 0 12px">While the radio is on the cable it stays on, unless that is turned off under The tablet.</p>
        <div class="seg three" id="os-turn" style="margin-bottom:0"><button data-t="auto">Turns<small>with the tablet</small></button>
          <button data-t="up">Upright<small>always</small></button><button data-t="side">Sideways<small>always</small></button></div>
        <p class="note" id="os-over" hidden>Press it once more for the other way round.</p></div>
      <div class="card"><h2>Sound</h2>
        <label class="field"><span>Voice memos and test tones, on the tablet's speaker</span><input type="range" id="os-media" min="0" max="100"></label>
        <label class="field" style="margin-bottom:0"><span>Warnings</span><input type="range" id="os-warnings" min="0" max="100"></label></div>`),
    page("clk", "Clock", `
      <div class="card"><div class="big" id="oc-time">–</div><p class="note" id="oc-date" style="margin-top:2px"></p></div>
      <div class="card"><div class="check first"><span>Sets itself<small>From the internet; away from it, from the radio's GPS on the cable</small></span>
          <input type="checkbox" id="oc-auto"></div>
        <div id="oc-hand" hidden><div class="row" style="margin-top:12px"><input type="date" id="oc-d"><input type="time" id="oc-t"></div>
          <button class="primary wide" id="oc-set" style="margin-top:10px">Set the clock</button></div></div>
      <div class="card"><label class="field" style="margin-bottom:0"><span>Time zone</span><select id="oc-zone"></select></label></div>`));
  const power = make(`<div class="card"><h2>Power</h2><div class="row"><button id="op-again">Restart</button><button class="danger" id="op-off">Switch off</button></div>
    <p class="note" id="op-note"></p></div>`);
  const back = make(`<div class="card"><h2 id="ob-t">Tropo has this tablet</h2><div class="kv" id="ob-os" hidden><div>Tropo OS</div><div id="ob-ver"></div>
      <div>Stands on</div><div id="ob-base"></div></div>
    <div class="btns"><button id="ob-set">Android's settings</button><button class="danger" id="ob-back">Give the tablet back</button></div>
    <p class="note" id="ob-note"></p></div>`);

  // --- What the tablet says, and is told ---
  const slow = f => { let w = null; return (...a) => { clearTimeout(w); w = setTimeout(() => f(...a), 150); }; };
  async function tell(body, quiet) {
    try { const j = await api("/api/tab/own", { body }); if (j.wifi) { O = j; draw(); } return true; }
    catch (e) { if (!quiet) toast(e.message); look(true); return false; }
  }
  const on = () => has && ["s-wifi", "s-disp", "s-clk", "s-more"].includes(cur) && !document.hidden;
  async function look(now) {
    clearTimeout(t);
    if (!has) return;
    if (!on() && !now) { t = setTimeout(look, 30000); return; }
    if (!loading) {
      loading = true;
      try { O = await api("/api/tab/own" + (cur === "s-wifi" ? "?look=1" : "")); draw(); } catch (e) { /* the status line says so */ }
      loading = false;
    }
    clearTimeout(t); t = setTimeout(look, cur === "s-wifi" ? (O && O.wifi.joining ? 700 : 2500) : on() ? 4000 : 30000);
  }

  // --- Wi-Fi ---
  const bars = n => { const s = make('<svg class="ow-bars" viewBox="0 0 20 16"></svg>');
    for (let i = 0; i < 4; i++) { const r = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      r.setAttribute("x", 5 * i); r.setAttribute("width", 3.5); r.setAttribute("rx", 1); r.setAttribute("y", 12 - 4 * i); r.setAttribute("height", 4 + 4 * i);
      if (i < n) r.setAttribute("class", "in"); s.appendChild(r); } return s; };
  function net(n, w) {
    const mine = w.now && w.now.name === n.name, joining = w.joining === n.name, r = make('<div class="ow-net"><button type="button"><span></span></button></div>'), b = r.firstChild;
    b.firstChild.textContent = n.name;
    b.firstChild.appendChild(document.createElement("small")).textContent = joining ? "Joining…" : mine ? "The tablet is on this one" :
      w.failed && w.failed.name === n.name ? w.failed.why : n.saved ? "Kept" : n.wants === "open" ? "Open: anybody can join" : n.wants === "other" ? "Wants more than a password" : "Wants a password";
    if (mine) b.classList.add("mine"); if (w.failed && w.failed.name === n.name) b.classList.add("failed");
    b.appendChild(bars(n.level));
    b.onclick = () => { open = open === n.name ? null : n.name; $("ow-near").dataset.k = ""; drawNear(); };
    if (open === n.name && !joining) r.appendChild(under(n, mine));
    return r;
  }
  function under(n, mine) {
    const u = make('<div class="ow-under"></div>'), go = (text, cls, does) => { const b = u.appendChild(document.createElement("button")); b.type = "button"; b.className = cls; b.textContent = text; b.onclick = does; return b; };
    if (n.wants === "other" && !n.saved) { go("Join it in Android's settings", "", () => APP.settings("wifi")); return u; }
    const join = password => { open = null; tell({ join: { name: n.name, password } }).then(() => look(true)); };
    if (!mine && !n.saved && n.wants !== "open") {
      const p = u.appendChild(make('<input type="password" placeholder="Its password" autocomplete="off" autocapitalize="off" spellcheck="false" maxlength="64">'));
      const show = u.appendChild(make('<label class="ow-show"><input type="checkbox"> Show it</label>'));
      show.firstChild.onchange = e => { p.type = e.target.checked ? "text" : "password"; };
      p.onkeydown = e => { if (e.key === "Enter") join(p.value); };
      go("Join", "primary", () => join(p.value)); setTimeout(() => p.focus(), 50);
    } else {
      if (!mine) go("Join", "primary", () => join(null));
      if (n.saved) go("Forget it", "danger", async () => { if (await ask("Forget " + n.name + "? The tablet won't join it by itself any more, and wants its password again.", "Forget it", true)) { open = null; tell({ forget: n.name }); } });
    }
    return u;
  }
  function drawNear() {
    const w = O.wifi, el = $("ow-near"), a = document.activeElement;
    // (not under a finger, or a password half typed)
    if (a && a.closest && a.closest(".ow-under") && open && a.tagName === "INPUT" && !w.joining) return;
    const k = JSON.stringify([w.near, w.now && w.now.name, w.joining, w.failed, open]);
    if (el.dataset.k !== k) { el.dataset.k = k; el.replaceChildren(...w.near.map(n => net(n, w))); }
    const far = $("ow-far"), fk = JSON.stringify(w.saved);
    if (far.dataset.k !== fk) { far.dataset.k = fk; far.replaceChildren(...w.saved.map(n => { const r = make("<div class='tab-row'><span></span><button class='danger'>Forget</button></div>");
      r.firstChild.textContent = n; r.lastChild.onclick = async () => { if (await ask("Forget " + n + "?", "Forget it", true)) tell({ forget: n }); }; return r; })); }
    hid($("ow-farc"), !w.saved.length);
    txt($("ow-none"), w.near.length ? "" : "Looking…"); hid($("ow-none"), !!w.near.length);
  }
  function drawWifi() {
    const w = O.wifi, n = w.now;
    if (!w.has) return;
    $("ow-on").checked = w.on; hid($("ow-now"), !n); hid($("ow-nearc"), !w.on);
    if (n) { txt($("ow-name"), n.name); txt($("ow-speed"), n.mbps > 0 ? n.mbps + " Mbit/s, on " + n.ghz + " GHz" : "–"); txt($("ow-addr"), n.address); }
    const f = w.failed; txt($("ow-bad"), f ? f.name + ": " + f.why : ""); hid($("ow-bad"), !f);
    hid(hello, !w.on || !!n || !!w.joining || w.saved.length > 0 || w.near.some(x => x.saved));
    txt($("mo-wifi"), !w.on ? "Off" : n ? n.name : w.joining ? "Joining…" : "Not on one");
    if (w.on) drawNear(); else hid($("ow-farc"), true);
  }
  $("ow-on").onchange = e => tell({ wifi: e.target.checked });
  $("ow-bt").onchange = e => tell({ set: { bluetooth: e.target.checked } }).then(() => setTimeout(() => look(true), 1500));
  $("ow-more").onclick = () => APP.settings("wifi");

  // --- Screen and sound ---
  const OFF = [[30, "30 seconds"], [60, "1 minute"], [120, "2 minutes"], [300, "5 minutes"], [600, "10 minutes"], [1800, "30 minutes"], [3600, "1 hour"], [86400, "Never"]];
  for (const [s, n] of OFF) $("os-off").add(new Option(n, s));
  // A slider goes where the finger is, not back to where the tablet still was
  for (const k of ["bright", "media", "warnings"]) { const el = $("os-" + k), send = slow(v => tell({ set: { [k]: v } }, true)); el.oninput = () => { held = Date.now(); send(Number(el.value)); }; }
  $("os-off").onchange = e => tell({ set: { off_s: Number(e.target.value) } });
  for (const b of $("os-turn").children) b.onclick = () => tell({ set: { turn: b.dataset.t } });
  function drawDisp() {
    const c = O.controls;
    if (Date.now() - held > 1500) for (const k of ["bright", "media", "warnings"]) $("os-" + k).value = c[k];
    const near = OFF.reduce((a, o) => Math.abs(o[0] - c.off_s) < Math.abs(a[0] - c.off_s) ? o : a);
    if (document.activeElement !== $("os-off")) $("os-off").value = near[0];
    for (const b of $("os-turn").children) b.classList.toggle("on", b.dataset.t === c.turn);
    hid($("os-over"), c.turn === "auto" || !os);
    hid($("ow-bt").closest(".card"), c.bluetooth === null); $("ow-bt").checked = !!c.bluetooth;
  }

  // --- Clock ---
  let ahead = 0;          // the tablet's clock is this page's own; the panel's is the same one
  const said = (o, d) => new Intl.DateTimeFormat(undefined, Object.assign({ timeZone: O.controls.zone }, o)).format(d);
  function tick() {
    if (!has || !O || cur !== "s-clk") return;
    const d = new Date(Date.now() + ahead);
    txt($("oc-time"), said({ hour: "numeric", minute: "2-digit", second: "2-digit" }, d)); txt($("oc-date"), said({ weekday: "long", day: "numeric", month: "long", year: "numeric" }, d) + ", " + O.controls.zone_name);
  }
  setInterval(tick, 500);
  function drawClk() {
    const c = O.controls, z = $("oc-zone"), k = JSON.stringify(O.zones);
    if (z.dataset.k !== k) { z.dataset.k = k; z.replaceChildren(...O.zones.map(([id, n]) => new Option(n, id))); }
    if (document.activeElement !== z) z.value = c.zone;
    $("oc-auto").checked = c.auto_time; hid($("oc-hand"), c.auto_time);
    ahead = Math.abs(c.now - Date.now()) > 1500 ? c.now - Date.now() : 0;
    const d = new Date(Date.now() + ahead);
    if (!$("oc-d").value) { $("oc-d").value = new Intl.DateTimeFormat("en-CA", { timeZone: c.zone }).format(d); $("oc-t").value = new Intl.DateTimeFormat("en-GB", { timeZone: c.zone, hour: "2-digit", minute: "2-digit" }).format(d); }
    txt($("mo-clk"), said({ hour: "numeric", minute: "2-digit" }, d)); tick();
  }
  $("oc-auto").onchange = e => { $("oc-d").value = ""; tell({ set: { auto_time: e.target.checked } }); };
  $("oc-zone").onchange = e => { $("oc-d").value = ""; tell({ set: { zone: e.target.value } }); };
  $("oc-set").onclick = async () => {
    const m = /^(\d+)-(\d+)-(\d+)$/.exec($("oc-d").value), h = /^(\d+):(\d+)/.exec($("oc-t").value);
    if (!m || !h) { toast("Give the date and the time"); return; }
    if (await tell({ set: { now: Date.UTC(m[1], m[2] - 1, m[3], h[1], h[2]) - O.controls.zone_h * 3600000 } })) toast("The clock is set");
  };

  // --- Power, and giving the tablet back (on The tablet) ---
  $("tab-box").firstElementChild.after(power); pi.append(back);
  $("op-again").onclick = async () => await ask("Restart the tablet? Take the cable out of the radio first, if it is in.", "Restart") && tell({ power: "restart" });
  $("op-off").onclick = async () => await ask("Switch the tablet off? Take the cable out of the radio first, if it is in: without power the cable can hold the radio on the air.", "Switch off", true) && tell({ power: "off" });
  $("ob-set").onclick = () => APP.settings("all");
  $("ob-back").onclick = async () => {
    if (has) { if (await ask("Give the tablet back? Its own home screen and everything else on it come back, and Tropo is an app among them. " + (os ? "This page can take the tablet again." :
      "To take it again it needs a computer."), "Give it back", true)) tell({ give_back: true }); } else if (await ask("Restart the tablet, for Tropo to have it to itself again?", "Restart")) tell({ power: "again" });
  };

  // --- A new tablet on no Wi-Fi yet: what it is for, on the Summary ---
  const hello = make(`<div class="portal" id="ow-hello" hidden>The tablet isn't on a Wi-Fi yet. On your home's it fetches the radio's newest firmware, the repeater
    maps, the band plans and the 3D sea floor by itself.<div class="btns" style="margin-top:10px"><button class="primary">Join a Wi-Fi</button></div></div>`);
  $("s-sum").prepend(hello);
  hello.querySelector("button").onclick = () => go("s-wifi");

  // --- From tab.js, each time it has asked how the tablet is ---
  window.tropoOwn = {
    tab(j) {
      const o = j.own || {}, was = has; os = o.os; has = !!o.has;
      hid(power, !has); hid(back, !has && !os);
      if (has !== was) {
        document.documentElement.classList.toggle("tab-own", has);
        for (const r of rows) if (has) last.before(r); else r.remove();
        if (!has && ["s-wifi", "s-disp", "s-clk"].includes(cur)) go("s-more", true);
        txt($("ob-t"), has ? "Tropo has this tablet" : "Tropo has given this tablet back"); hid($("ob-set"), !has);
        cls($("ob-back"), has ? "danger" : "primary"); txt($("ob-back"), has ? "Give the tablet back" : "Take it again");
        for (const b of document.querySelectorAll(".brand b")) txt(b, has && os ? "Tropo OS" : "Tropo Tab");
        look(true);
      }
      hid($("op-off"), !os); txt($("op-note"), os ? "The power button does it too: hold it." : "To switch it off, hold the power button.");
      hid($("ob-os"), !os); if (os) { txt($("ob-ver"), os.version || "–"); txt($("ob-base"), os.base ? "LineageOS " + os.base.replace(/-UNOFFICIAL.*/, "") : "–"); }
      txt($("ob-note"), has ? "Tropo starts with the tablet, and nothing else shows. Android's settings have what isn't on Tropo's own pages." :
        "It restarts, and starts into Tropo again.");
    },
  };
  const went = window.go;
  window.go = (id, quiet) => { went(id, quiet); if (id !== "s-wifi") open = null; if (has && on()) look(); };
  document.addEventListener("visibilitychange", () => { if (!document.hidden) look(); });
  function draw() { drawWifi(); drawDisp(); drawClk(); }
})();
