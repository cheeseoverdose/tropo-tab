// tab.js - what the page has on a tablet that it hasn't on a Pi. It comes after the page's own script and uses its functions
// ($, txt, hid, cls, api, toast, ask, go, poll): the tablet's cards on More > The tablet, the maps from the memory card, a
// memo recorded in the page, which camera, and the cable that Android wants to be asked about. window.TropoTab is the app
// around the page (Web.java); in another browser it isn't there, and what only the app can do isn't shown.
"use strict";
(() => {
  const APP = window.TropoTab || null;
  let T = null, askedFor = {}, loading = false, tabT = null;
  const make = html => { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstChild; };
  const mbs = n => n >= 1e9 ? (n / 1e9).toFixed(1) + " GB" : Math.max(1, Math.round(n / 1e6)) + " MB";

  // --- What the app tells the page, and asks of it (MainActivity.java, Web.java) ---
  // What is open over the pages: the button that closes it
  const open_ = id => $(id) && !$(id).hidden, over = () => !$("ask").hidden ? $("ask-no") : open_("cw-ask") ? $("cw-no") : open_("cap-view") ? $("cv-x") : open_("cap") ? $("cap-x") : open_("star-big") ? $("star-big") : open_("star-run") ? $("sr-stop") : !$("place").hidden ? $("pl-x") : $("view").classList.contains("on") ? $("v-close") : document.querySelector(".tmap.tm-full .tm-btns [data-a=full]");
  window.tropoTab = {
    // Back: what is open closes, else back from a page under another, else to the Summary; true when it did something
    back() {
      const x = over() || !$("back").hidden && $("back"); if (x) { x.click(); return true; }
      if (cur !== "s-sum") { go("s-sum"); return true; }
      return false;
    },
    // The tablet's Home button, with this in front already: the Summary, with nothing open over it
    home() { for (let x, n = 0; n < 5 && (x = over()); n++) x.click(); go("s-sum"); },
    // Whether Android lets the app have the camera, or the like, as far as is known; and its question, with what is to go on then
    may: what => !APP || !T || !!(T.now.may || {})[what], allow: (what, then) => allow(what, then),
    shown(yes) { if (yes) { poll(); look(true); } },
    // A page that was open over this one has closed. RadioFoundry's editor had the radio's cable: given back
    closed(path) { if (path.startsWith("/editor")) api("/api/link/close?any=1", { body: {} }).catch(() => {}); },
    allowed(what, yes, never) {
      const then = askedFor[what]; delete askedFor[what];
      if (yes) { if (then) then(); look(true); } else if (never)
        ask("Android won't ask about this again. Allow it in Android's settings, under Permissions.", "Open settings")
          .then(ok => ok && APP.settings("app"));
    },
    cable() { look(true); poll(); },
  };
  const LILYGO = 0x303A;        // whose USB port it is: Espressif's, the maker of the chip in such a radio. It can't be held on the air by a dead cable
  const allow = (what, then) => { if (!APP) return; askedFor[what] = then || null; APP.allow(what); };

  // --- On the bar with the pages: the tablet's web browser. It opens over Tropo, with what was open in it ---
  if (APP && APP.browser()) {
    const web = make(`<button id="tab-web"><svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8.5"/>
      <path d="M3.5 12h17M12 3.5c5 5 5 12 0 17M12 3.5c-5 5-5 12 0 17"/></svg>Web</button>`);
    web.onclick = () => APP.browse();
    document.querySelector('nav button[data-s="s-more"]').before(web);
    document.documentElement.classList.add("tab-has-web");
  }

  // --- The tablet's own page: what isn't a tablet's goes, and its cards come ---
  const pi = $("s-pi"), its = pi.querySelectorAll(".card");
  for (const c of its) if (c.querySelector("#p-upd, #p-wifi, #reboot") || c.contains($("p-clock"))) c.classList.add("tab-gone");
  const box = make("<div id='tab-box'></div>");
  pi.insertBefore(box, pi.firstChild);
  box.append(
    make(`<div class="card"><h2>This tablet</h2><div class="kv">
      <div>Battery</div><div id="tab-bat">–</div>
      <div>Free space</div><div id="tab-free">–</div>
      <div>Headset jack</div><div id="tab-jack">–</div>
      <div>Model</div><div id="tab-model">–</div></div></div>`),
    make(`<div class="card"><h2>Radio cable</h2><div id="tab-cables"></div>
      <details class="fold" id="tab-plug" style="margin-top:6px"><summary><span class="h">How to plug a radio in</span></summary>
      <h3 class="sub">DM-32UV</h3><p class="note">Use its programming cable with a USB-C to USB-A adapter (an "OTG" adapter). When you unplug it, take the radio's end out first: a cable left in the radio without power can make it transmit.</p>
      <h3 class="sub">T-Beam, T-Deck and T-Display P4</h3><p class="note">Use an ordinary USB-C cable that carries data. The T-Beam runs from the tablet, but only charges from it if you turn that on in its settings.</p></details></div>`),
    make(`<div class="card" id="tab-may-card"><h2>Permissions</h2><div id="tab-may"></div></div>`),
    make(`<div class="card"><h2>Other devices</h2>
      <div class="check first"><span>Let other devices in<small>A phone or computer on the same Wi-Fi can then use Tropo too</small></span>
        <input type="checkbox" id="tab-others"></div>
      <div id="tab-others-on" hidden><p class="note" style="margin-bottom:2px">Open this in its browser:</p><div class="tab-addr" id="tab-addr"></div>
        <p class="note" style="margin-bottom:0">and type this code when it asks:</p><div class="tab-code" id="tab-code"></div></div>
      <p class="note">Anyone with the code can do everything here, and that includes transmitting. Turn this off to shut them all out.</p></div>`),
    make(`<div class="card"><h2>While it runs</h2>
      <div class="check first"><span>Keep the screen on with a radio<small>Without this it only stays on for the GPS page and the 3D map</small></span><input type="checkbox" id="tab-screen"></div>
      <div class="check tab-notown"><span>Keep running in the background<small>Otherwise it stops after 15 minutes with no radio connected</small></span><input type="checkbox" id="tab-stay"></div>
      <div class="check tab-notown"><span>Start when the tablet starts</span><input type="checkbox" id="tab-boot"></div>
      <button class="danger wide tab-notown" id="tab-quit" style="margin-top:12px">Stop Tropo Tab</button></div>`),
    make(`<div class="card"><h2>Updates</h2><div class="kv"><div>Installed</div><div id="tab-ver">–</div><div>Newest</div><div id="tab-new">–</div></div>
      <div class="bar" id="tab-upbar" hidden style="margin:12px 0 0"><i></i></div>
      <div class="btns"><button class="primary" id="tab-up" hidden>Update</button><button id="tab-look">Check for updates</button></div>
      <p class="note" id="tab-upnote" hidden></p></div>`));
  if (!APP) for (const id of ["tab-screen", "tab-stay", "tab-boot", "tab-quit", "tab-up"]) $(id).closest(".check, button").classList.add("tab-gone");

  // Over every page: a cable that Android asks about, a battery that is running out with the cable in
  const head = $("cablenote");
  const cableNote = make(`<div class="portal" id="tab-cable" hidden><span></span><div class="btns"><button class="primary">Allow</button></div></div>`);
  const lowNote = make(`<div class="portal" id="tab-low" hidden></div>`);
  head.before(lowNote, cableNote);
  cableNote.querySelector("button").onclick = () => { if (APP) APP.askCable(); };

  const set = async (what, el) => {
    try { draw(await api("/api/tab/set", { body: what })); } catch (e) { toast(e.message); if (el) el.checked = !el.checked; }
  };
  $("tab-others").onchange = async e => {
    if (e.target.checked && !await ask("Let other devices on this Wi-Fi use Tropo? Anyone with the code can use the radio too.", "Let them in")) {
      e.target.checked = false; return;
    }
    set({ others: e.target.checked }, e.target);
  };
  for (const [k, id] of [["lit", "screen"], ["stay", "stay"], ["boot", "boot"]]) $("tab-" + id).onchange = e => set({ [k]: e.target.checked }, e.target);
  $("tab-quit").onclick = async () => await ask("Stop Tropo Tab? The radio is disconnected until you open it again.", "Stop", true) && APP.quit();
  $("tab-look").onclick = async () => {
    $("tab-look").disabled = true; txt($("tab-look"), "Checking…");
    try { const j = await api("/api/tab/update", { body: { op: "look" } }); T.update = j.update; drawUp(); } catch (e) { toast(e.message); }
    $("tab-look").disabled = false; txt($("tab-look"), "Check for updates");
  };
  let installed = null;
  const own = () => !!(T && T.own && T.own.has);         // the tablet is Tropo's: its updates go in by themselves (update.py)
  $("tab-up").onclick = async () => {
    const g = T && T.update.get;
    if (g && g.file && !own()) { APP.install(g.file); return; }
    try { const j = await api("/api/tab/update", { body: g && g.file ? { op: "put", file: g.file } : { op: "get" } }); T.update = j.update; drawUp(); look(true); } catch (e) { toast(e.message); }
  };

  function row(name, small, value, tone, button, does) {
    const r = make("<div class='tab-row'><span></span></div>"), s = r.firstChild;
    s.textContent = name;
    if (small) s.appendChild(document.createElement("small")).textContent = small;
    if (value) { const v = r.appendChild(document.createElement("span")); v.className = tone || ""; v.style.flex = "none"; v.textContent = value; }
    if (button) { const b = r.appendChild(document.createElement("button")); b.textContent = button; b.onclick = does; }
    return r;
  }
  // Rows drawn again only when they say something else: a button isn't swapped under the finger on it
  const rows = (el, key, list) => { if (el.dataset.k !== key) { el.dataset.k = key; el.replaceChildren(...list()); } };

  function drawUp() {
    const u = T.update, g = u.get || {}, n = u.new;
    txt($("tab-ver"), u.version || "–");
    txt($("tab-new"), u.newer ? n.name + (n.date ? ", " + new Date(n.date).toLocaleDateString("en-NZ", { day: "numeric", month: "short" }) : "") :
      n ? "Up to date" : u.checked ? "–" : "Not checked yet");
    hid($("tab-up"), !u.newer || g.running); txt($("tab-up"), g.file ? "Install" : "Update");
    hid($("tab-upbar"), !g.running); if (g.running && g.total) $("tab-upbar").firstChild.style.width = 100 * g.done / g.total + "%";
    const note = g.running ? mbs(g.done) + " of " + mbs(g.total) : g.error || (g.file ? (own() ? "Installing. Tropo starts again by itself." :
      "Android asks before it installs.") + " Nothing you have saved is lost." :
      u.newer ? n.subject : u.error || "");
    txt($("tab-upnote"), note || ""); hid($("tab-upnote"), !note); cls($("tab-upnote"), "note" + (g.error || (!u.newer && u.error) ? " warn" : ""));
    if (g.file && installed !== g.file && APP && !own()) { installed = g.file; APP.install(g.file); }     // once by itself, then by the button
  }

  function draw(j) {
    T = j;
    const n = j.now, a = j.about, may = n.may || {};
    txt($("tab-bat"), n.battery < 0 ? "–" : n.battery + " %" + (n.charging ? ", charging" : "")); cls($("tab-bat"), n.battery <= 15 && !n.charging ? "warn" : "");
    txt($("tab-free"), n.free_mb > 2048 ? (n.free_mb / 1024).toFixed(1) + " GB" : n.free_mb + " MB"); cls($("tab-free"), n.free_mb < 700 ? "warn" : "");
    txt($("tab-jack"), n.jack ? (n.jack === "Headset jack" ? "In use" : n.jack) + (n.listen ? "" : ", sound out only") : "Nothing plugged in");
    txt($("tab-model"), (a.model || "") + ", Android " + (a.android || ""));
    $("tab-cables").parentNode.classList.toggle("tab-bare", !j.cables.length);          // (with no radio attached it goes then)
    rows($("tab-cables"), JSON.stringify(j.cables), () => j.cables.length ? j.cables.map(c => row(c.vid === LILYGO ? "T-Beam, T-Deck or P4" : "DM-32UV's programming cable", c.vid === LILYGO ? "" : c.chip + " chip",
      c.allowed ? "In use" : "", "good", c.allowed || !APP ? "" : "Allow", () => APP.askCable())) :
      [row("No radio cable is plugged in", a.has_usb_host === false ? "This tablet's USB port can't run a radio" : "", "", "")]);
    // What Android lets the app use: only what is missing has a button
    const wants = [["location", "Location", "For the Kestrel, a radio by Bluetooth, and the tablet's own GPS. It never leaves the tablet"],
      ["microphone", "Microphone", "For voice memos, and to hear the radio through the headset jack"],
      ["camera", "Camera", "For taking pictures to send"], ["files", "Files", "To load maps from the memory card, and to save to Downloads"]];
    hid($("tab-may-card"), !APP || j.own && j.own.has && !n.bluetooth && Object.values(may).every(Boolean));
    rows($("tab-may"), JSON.stringify([may, n.bluetooth]), () => wants.map(([k, name, why]) => {
      const off = k === "location" && may.location && n.bluetooth;       // allowed, but switched off on the tablet
      return row(name, off ? n.bluetooth + "." : why, may[k] && !off ? "Allowed" : "", "good", may[k] && !off ? "" : off ? "Settings" : "Allow",
        () => off ? APP.settings(/^Location/.test(n.bluetooth) ? "location" : "bluetooth") : allow(k));
    }));
    $("tab-others").checked = j.others.on; hid($("tab-others-on"), !j.others.on);
    txt($("tab-addr"), j.others.addresses.join("  ") || "The tablet isn't on Wi-Fi"); txt($("tab-code"), j.others.code || "");
    $("tab-screen").checked = j.set.lit; $("tab-stay").checked = j.set.stay;
    $("tab-boot").checked = j.boot;
    if (window.tropoOwn) tropoOwn.tab(j);
    if (window.tropoUnit) tropoUnit.tab(j.set);
    if (window.tropoShelf) { tropoShelf.draw(j.maps.card); tropoShelf.look = () => look(true); }
    if (window.tropoCloser) { tropoCloser.draw(j.maps.closer, j.maps.card); tropoCloser.look = () => look(true); }
    if (window.tropoWx) tropoWx.tab(j);
    if (window.tropoSounds) tropoSounds.tab(j);
    if (window.tropoGps) tropoGps.tab(j);
    drawUp(); drawMaps(); drawBle(); drawDrop(); drawSide();
  }
  // Asked for often on the pages that show it, seldom otherwise
  async function look(now) {
    clearTimeout(tabT);
    if (loading) { tabT = setTimeout(look, 500); return; }
    loading = true;
    try { draw(await api("/api/tab" + (cur === "s-wx" && tropoWx.part() === "kes" && !document.hidden ? "?on=wx" : ""))); } catch (e) { /* the status line says so */ }
    loading = false;
    const l = T && T.maps.load, fast = l && l.running || T && (T.update.get.running || T.maps.card.job.running);
    tabT = setTimeout(look, document.hidden ? 15000 : fast ? 700 : T && T.maps.closer && T.maps.closer.fetch.running ? 1500 : ["s-pi", "s-gps", "s-wx", "s-fish", "s-cam", "s-msg"].includes(cur) ? 3000 : 10000);
  }

  // --- From the page's own status, each second: the cable, the battery, the screen ---
  let lit = null;
  window.tropoTab.relight = () => { lit = null; };       // (another page of it has said on or off itself: said again)
  const drawn = window.drawPi;
  window.drawPi = p => {
    drawn(p);
    const t = p.tab; if (!t) return;
    const not = t.cables.length && !t.cables.some(c => c.allowed);
    hid(cableNote, !not); txt(cableNote.firstChild, APP ? "A radio cable is plugged in. Android needs your permission to use it." :
      "A radio cable is plugged in. Tap Allow on the tablet itself."); hid(cableNote.lastChild, !APP);
    const low = t.battery >= 0 && t.battery <= 15 && !t.charging && t.cables.some(c => c.vid !== LILYGO);
    hid(lowNote, !low); txt(lowNote, "The tablet is at " + t.battery + " %. Unplug the cable from the radio before it goes flat, or the radio could be left transmitting.");
    txt($("mo-pi"), t.battery >= 0 ? t.battery + " %" : "");
    // The screen goes off when nobody has touched it for as long as Android is told, 30 seconds to begin with (Owner.java). It stays on for the map: on the GPS page, and in the
    // 3D map, which says so itself (web/sea3d-light.js). Else only for what that would spoil: a star fix, which goes on for minutes, a film of the screen, something being written
    // to a radio or a board, Claude let in, which may have a question; and while a radio is connected, for who wants that
    const held = !!(T && T.set.lit) && ["connected", "copying", "up to date"].includes((S.bridge.gps || {}).state), film = window.tropoTab.filming;
    const lit_ = cur === "s-gps" || cur === "s-gpsnow" || held || !!t.working || !!t.claude || !!(window.tropoStar && window.tropoStar.busy) || !!(film && film());
    if (APP && lit_ !== lit) { lit = lit_; APP.keepOn(lit_); }
  };

  // --- The maps from the T-Deck's card, in the tablet's own slot (cards.py). In another browser the page's own way stays:
  // the card in that computer, and its folder picked
  const NAME = { sea: "sea floor map", aerial: "aerial photos" };
  let mapJob = null;
  if (APP) for (const k of ["sea", "aerial"]) {
    const how = $("g-" + k + "-how").querySelector("ol");
    how.replaceChildren(...["Put the T-Deck's memory card in the tablet's card slot, under the flap on its side.",
      "Tap Load. " + (k === "sea" ? "It takes a few minutes." : "Only the wider views are loaded: all of them would fill the tablet."),
      "When it's done, put the card back in the T-Deck."].map(t => { const li = document.createElement("li"); li.textContent = t; return li; }));
    const add = $("g-" + k + "-add"), b = make("<button class='btn primary' type='button'></button>");
    b.append($("g-" + k + "-addt")); b.id = "tab-load-" + k;
    add.style.display = "none"; add.after(b);           // (by its style: the page writes its classes anew when there is a map)
    b.onclick = () => mapLoad(k);
    const stop = $("g-" + k + "-stop"), was = stop.onclick;
    stop.onclick = () => { if (T && T.maps.load.running) api("/api/tab/load", { body: { stop: true } }).catch(() => {}); else if (was) was(); };
  }
  async function mapLoad(k) {
    if (T && !(T.now.may || {}).files) { allow("files", () => mapLoad(k)); return; }
    try { const j = await api("/api/tab/load", { body: { kind: k } }); T.maps = j.maps; mapJob = k; drawMaps(); look(true); }
    catch (e) { toast(e.message); }
  }
  function drawMaps() {
    if (!APP || !T) return;
    const l = T.maps.load, cards = T.maps.cards;
    for (const k of ["sea", "aerial"]) {
      const mine = l.kind === k, on = mine && l.running, id = "g-" + k;
      hid($(id + "-bar"), !on); hid($(id + "-stop"), !on); hid($("tab-load-" + k), l.running);
      if (on) { $(id + "-bar").firstChild.style.width = l.total ? 100 * l.done / l.total + "%" : "0"; txt($(id + "-st"), "Loading"); }
      const got = cards.some(c => c[k]), note = on ? (l.total ? mbs(l.done) + " of " + mbs(l.total) : "Reading the card…") : mine && l.error ? l.error :
        got ? "The card in the tablet has the " + NAME[k] + "." : cards.length && !TropoMap.lib[k === "sea" ? "SEA" : "AERIAL"].info && !T.maps.card.set ? "The card in the tablet doesn't have the " + NAME[k] + " (looked in maps/" + k + ")." : "";
      txt($(id + "-now"), note); hid($(id + "-now"), !note);
    }
    if (mapJob && !l.running) {
      const k = mapJob; mapJob = null;
      if (!l.error) { try { localStorage.setItem("tmap." + k, "0"); } catch (e) { /* no storage */ }
        toast(k === "sea" ? "Sea floor map loaded" : "Aerial photos loaded");
        TropoMap.packs().then(() => { if (gmap && cur === "s-gps") { gmap.pickLayer(k); scrollToEl($("g-mapcard")); } }).catch(() => {}); }
      packCards().catch(() => {});
    }
  }

  // --- The Kestrel: why the tablet can't look for it, where that is so ---
  const ble = make("<div class='portal' id='tab-ble' hidden><span></span><div class='btns' style='margin-top:10px'><button class='primary'></button></div></div>");
  $("s-wx").prepend(ble);
  function drawBle() {
    const why = T.now.bluetooth, may = (T.now.may || {}).location;
    hid(ble, !why); if (!why) return;
    txt(ble.firstChild, why + (/has no Bluetooth/.test(why) ? ", which the Kestrel needs." : may ? ". Turn it on to use the Kestrel." : ". Allow it to use the Kestrel."));
    hid(ble.lastChild, !APP || /has no Bluetooth/.test(why)); const b = ble.querySelector("button");
    txt(b, may ? "Open settings" : "Allow");
    b.onclick = () => may ? APP.settings(/^Location/.test(why) ? "location" : "bluetooth") : allow("location");
  }

  // While it looks: what it hears, so that nobody waits for a DROP that something else has, or whose battery is empty
  const drop = make("<p class='note' id='tab-drop' style='margin:10px 0 0' hidden></p>");
  $("w-drop").parentElement.after(drop);
  function drawDrop() {
    const k = T.kestrel, b = S && S.bridge;
    hid(drop, !k || !b || b.service !== "active" || !!T.now.bluetooth || k.doing === "connected" || k.doing === "looking" && !k.why && k.heard === null);
    if (drop.hidden) return;
    txt(drop, k.doing === "connecting" ? "Found it. Connecting…" : k.why ? "Found it, but it didn't connect: " + k.why + ". Trying again." :
      !k.heard ? "No Bluetooth devices found yet." :
      "No Kestrel DROP nearby yet. It talks to one device at a time, so close the app on your phone and stop anything else that uses it. Then press its button: a green light means its battery is good.");
  }

  // --- The Camera page: which of the tablet's cameras, and Android's leave to use them ---
  const side = make("<div class='seg' style='margin:12px 0 0'><button data-c='back'>Back camera</button><button data-c='front'>Front camera</button></div>");
  $("cam-take").parentElement.before(side);
  for (const b of side.children) b.onclick = async () => { await set({ camera: b.dataset.c }); cmLoad(true).catch(() => {}); };
  function drawSide() { for (const b of side.children) b.classList.toggle("on", b.dataset.c === T.set.camera); }
  const take = $("cam-take"), takes = take.onclick;
  take.onclick = e => { if (APP && T && !(T.now.may || {}).camera) allow("camera", () => takes.call(take, e)); else return takes.call(take, e); };
  // What the camera sees is there for as long as this page is: no button for it. One that didn't start is tried again, with why
  // it didn't left standing till it does (lv, lvSet and CM are the page's own: its live view)
  hid($("cam-live-b"), true);
  const camErr = $("cam-live-err"); let camAt = 0, camAsked = false;
  function camLive() {
    if (cur !== "s-cam" || document.hidden) { camAsked = camAsked && cur === "s-cam"; return; }
    if (lv) { if (!camErr.hidden && $("cam-live-c").width && !$("cam-live-t").textContent) hid(camErr, true); return; }
    if (!T || !CM || !CM.camera.kind || Date.now() - camAt < 4000) return;
    if (APP && !(T.now.may || {}).camera) { if (!camAsked) { camAsked = true; allow("camera", () => { camAt = 0; look(true); }); } return; }
    camAt = Date.now(); const why = camErr.hidden ? "" : camErr.textContent, up = innerHeight > innerWidth;
    lvSet(true); lvTurned(up ? 480 : 640, up ? 640 : 480); if (why) hid(camErr, false);
  }
  setInterval(camLive, 500);
  // The same for listening through the headset jack
  const rxOn = $("rx-on"), listens = rxOn.onchange || rxOn.onclick;
  if (APP && rxOn.onchange) rxOn.onchange = e => {
    if (rxOn.checked && T && !(T.now.may || {}).microphone) { rxOn.checked = false; allow("microphone", () => { rxOn.checked = true; listens.call(rxOn, e); }); }
    else listens.call(rxOn, e);
  };

  // --- PDFs: the browser part of Android shows none, so they come as pages (panel.py, /tab/pdf) ---
  document.addEventListener("click", e => {
    const a = e.target.closest && e.target.closest("a[href]"), m = a && /^\/nzart\/([^/]+\.pdf)$/i.exec(new URL(a.href, location.href).pathname);
    if (!m || !APP) return;
    e.preventDefault(); window.open("/tab/pdf/" + m[1], "_blank");
  }, true);

  // --- A voice memo recorded here: the microphone's sound as it is, to a WAV. Only where a browser lets a page have the
  // microphone (the app's window; not another device's, over plain http)
  const media = navigator.mediaDevices && navigator.mediaDevices.getUserMedia;
  const add = $("v-file").closest("label"), rec = make("<button class='primary wide' id='tab-rec' type='button'>Record a memo</button>"),
    meter = make("<div id='tab-meter' hidden><i></i></div>");
  let R = null;
  if (media) { add.classList.remove("primary"); add.style.marginTop = "10px"; add.before(rec, meter); }
  rec.onclick = async () => {
    if (R) { R.end(); return; }
    let stream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: true } }); }
    catch (e) { toast(e.name === "NotAllowedError" ? "Tropo isn't allowed to use the microphone" : "No microphone: " + e.message); return; }
    const most = Number($("v-max").textContent) || 60, ctx = new (window.AudioContext || window.webkitAudioContext)(), src = ctx.createMediaStreamSource(stream),
      tap = ctx.createScriptProcessor(4096, 1, 1), parts = []; let n = 0;
    const end = async keep => {
      if (!R) return; R = null;
      tap.disconnect(); src.disconnect(); stream.getTracks().forEach(t => t.stop()); const rate = ctx.sampleRate; ctx.close();
      rec.classList.remove("on"); txt(rec, "Record a memo"); hid(meter, true);
      if (keep === false || n < rate / 4) return;
      const b = new DataView(new ArrayBuffer(44 + 2 * n)), str = (at, t) => [...t].forEach((c, i) => b.setUint8(at + i, c.charCodeAt(0)));
      str(0, "RIFF"); b.setUint32(4, 36 + 2 * n, true); str(8, "WAVEfmt "); b.setUint32(16, 16, true); b.setUint16(20, 1, true); b.setUint16(22, 1, true);
      b.setUint32(24, rate, true); b.setUint32(28, 2 * rate, true); b.setUint16(32, 2, true); b.setUint16(34, 16, true); str(36, "data"); b.setUint32(40, 2 * n, true);
      let at = 44; for (const p of parts) for (const v of p) { b.setInt16(at, Math.max(-1, Math.min(1, v)) * 32767, true); at += 2; }
      const f = new FormData(); f.append("audio", new Blob([b.buffer], { type: "audio/wav" }), "Recording " + new Date().toLocaleTimeString("en-NZ", { hour: "numeric", minute: "2-digit" }).replace(":", ".").replace(/\s/, " ") + ".wav");
      try { const r = await fetch("/api/memos", { method: "POST", headers: { "X-Tropo": "1" }, body: f }), j = await r.json();
        if (!r.ok || !j.ok) throw new Error(j.error || "It wasn't saved"); V.sel = j.recording.id; vLoad(true); }
      catch (e) { toast(e.message); }
    };
    R = { end };
    tap.onaudioprocess = e => {
      const x = e.inputBuffer.getChannelData(0); parts.push(new Float32Array(x)); n += x.length;
      let top = 0; for (const v of x) top = Math.max(top, Math.abs(v));
      meter.firstChild.style.width = Math.min(100, 140 * top) + "%"; txt(rec, "Stop: " + Math.floor(n / ctx.sampleRate) + " of " + most + " s");
      if (n / ctx.sampleRate >= most) end();
    };
    src.connect(tap); tap.connect(ctx.destination);
    rec.classList.add("on"); txt(rec, "Stop"); hid(meter, false);
  };

  const went = window.go;
  window.go = (id, quiet) => { went(id, quiet); if (T) look(true); camAt = 0; camLive(); if (R && cur !== "s-msg") R.end(false); };
  document.addEventListener("visibilitychange", () => { if (!document.hidden) look(true); else if (R) R.end(); });
  look(true); poll();
})();
