// tab-air.js - More > Radio by Bluetooth: a T-Beam Supreme or a T-Deck with no cable in (air.py). It is paired once: with the radio on the cable by one press, else
// with the six digits that are on its screen. Then it comes and goes by itself, and a cable that is plugged in goes before it. With more than one paired, the one
// that is about is used. It comes after the page's script, tab.js and tab-unit.js.
"use strict";
(() => {
  const make = html => { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstChild; };
  const NAME = "Radio by Bluetooth", ICON = `<svg class="ic" viewBox="0 0 24 24"><path d="M7 7.500l10 9L12 21V3l5 4.500-10 9"/></svg>`;
  const row = make(`<a href="#" data-go="s-air">${ICON}<span class="grow">${NAME}<small>A T-Beam or T-Deck without the cable</small></span><span class="val" id="mo-air"></span><svg class="chev" viewBox="0 0 24 24"><path d="M9 6l6 6-6 6"/></svg></a>`);
  const by = document.querySelector('#s-more a[data-go="s-tbfw"]'), side = document.querySelector('#nav-more [data-s="s-tbfw"]'); by.before(row);
  if (side) { const b = side.cloneNode(true); b.dataset.s = "s-air"; b.classList.remove("on"); b.lastChild.data = NAME; b.onclick = () => go("s-air"); side.before(b); }
  $("s-tbfw").before(make(`<section id="s-air" data-tab="s-more" data-title="${NAME}">
    <div class="card"><h2>${NAME}</h2><div class="big" id="ar-state" style="font-size:20px">–</div><p class="note" id="ar-how"></p>
      <div class="list" id="ar-all" style="margin-top:10px" hidden></div><p class="note" id="ar-which-in" hidden>The one that is near is used. Tap one to have it first.</p>
      <div class="btns" id="ar-do" hidden><button id="ar-on"></button><button id="ar-more" hidden>Pair another</button><button id="ar-forget">Forget</button></div>
      <div class="btns" id="ar-power" hidden><button type="button"></button></div></div>
    <div class="card" id="ar-pair"><h2 id="ar-ph"></h2>
      <div id="ar-cable"><p class="note" style="margin-top:0"></p><div class="btns"><button class="primary" id="ar-go">Pair</button><button id="ar-fw" hidden>Update firmware</button></div></div>
      <div id="ar-air"><p class="note" style="margin-top:0" id="ar-steps">Open the radio's Bluetooth page. It shows a six-digit code for two minutes. Then tap Search.</p>
        <div class="kv" id="ar-where"><div>On a T-Beam</div><div>Menu &gt; Bluetooth</div><div>On a T-Deck</div><div>Settings &gt; Tablet or Pi &gt; Pair a tablet</div></div>
        <div class="btns"><button class="primary" id="ar-look">Search</button></div><div class="list" id="ar-list" style="margin-top:10px"></div>
        <div id="ar-ask" hidden><p id="ar-which" style="margin:14px 0 8px; font-weight:600"></p><div class="ar-code"><input type="text" id="ar-code" inputmode="numeric" autocomplete="off" maxlength="7" placeholder="000 000" aria-label="The code on the radio's screen"><button class="primary" id="ar-put">Pair</button></div></div></div>
      <p class="note" id="ar-step" hidden style="font-weight:600"></p><p class="note warn" id="ar-err" hidden></p></div>
    <div class="card"><h2>Good to know</h2>
      <p class="note" style="margin-top:0">Everything works as it does over the cable, up to about ten metres away, firmware updates too. Only charging needs the cable.</p>
      <p class="note">Messages that come while you are out of range wait on the radio, up to 40 of them.</p>
      <p class="note">A Kestrel connects to one device at a time. If your T-Deck reads it, the tablet can't.</p>
      <p class="note">The tablet stays awake while it is connected, which uses more battery.</p></div></section>`));
  // The way there from the Summary, where the radio is picked
  const link = make(`<div class="btns" id="ar-link"><button>${NAME}</button></div>`); $("tab-unit-ask").after(link); link.firstChild.onclick = () => go("s-air");
  let A = null, pick = null, t = null, more = null;       // (more: another one is to be paired while this one is connected)
  const api_ = body => api("/api/tab/air", body ? { body } : undefined), act = async body => { try { A = await api_(body); draw(); } catch (e) { toast(e.message); } look(); };

  function draw() {
    const a = A, name = a.name || "radio", c = a.cable, busy = !!a.doing, d = $("ar-do"), off = !a.there && !a.open && gone();        // (off: it was switched off from here, and isn't back)
    txt($("ar-state"), a.there ? name + " connected" : off ? name + " switched off" : !a.address ? "Not paired yet" : !a.on ? "Disconnected" : c ? "Connected by cable" : a.open ? "Connecting\u2026" : "Looking for the " + name);
    txt($("ar-how"), a.trouble ? a.trouble + "." : a.there ? "" : off ? off : !a.address ? "Pair it once. After that it connects by itself." : !a.on ? "The " + name + " is paired. Tap Connect to use it without its cable." :
      c ? (c.same || !c.bt ? "Bluetooth takes over when you unplug it." : "This " + c.kind + " isn't paired yet.") : a.open ? "" : "It connects by itself when it is near, switched on, and has Bluetooth on." + (/paired/.test(a.why || "") ? " " + a.why.replace(/^.*?: (?=The)/, "") + ". Pair it again." : ""));
    hid(d, !a.address); txt($("ar-on"), a.on ? "Disconnect" : "Connect"); $("ar-on").className = a.on ? "" : "primary"; $("ar-on").disabled = $("ar-forget").disabled = busy;
    // To pair: down the cable where it is on it, else by its code
    if (!a.there || more !== a.address) more = null;
    hid($("ar-more"), !a.there || !!more); $("ar-more").disabled = busy; hid($("ar-pair"), a.there && !busy && !a.error && !more); txt($("ar-ph"), a.address ? "Pair another one" : c ? "Pair your " + c.kind : "Pair your radio"); hid($("ar-cable"), !c); hid($("ar-air"), !!c);
    if (c) { txt($("ar-cable").firstChild, c.crashed ? "The " + c.kind + " switched its Bluetooth off after two crashes. Pairing turns it on again." :
      c.bt ? "It is plugged in, so there is no code to type. It takes a few seconds." : "Update its firmware first. This version has no Bluetooth."); hid($("ar-go"), !c.bt); hid($("ar-fw"), c.bt); $("ar-go").disabled = busy; }
    $("ar-look").disabled = busy; $("ar-look").className = a.heard.length || a.address ? "" : "primary"; $("ar-go").className = a.address ? "" : "primary"; txt($("ar-look"), a.doing === "looking" ? "Searching\u2026" : a.looked ? "Search again" : "Search");
    if (pick && !a.heard.some(h => h.address === pick)) pick = null;
    if (!pick && a.heard.length === 1) pick = a.heard[0].address;
    const key = JSON.stringify([a.heard.map(h => [h.address, h.name]), pick]), list = $("ar-list");
    if (list.dataset.k !== key) { list.dataset.k = key; list.replaceChildren(...a.heard.map(h => { const b = make("<button type='button'><b></b><small></small></button>"); b.firstChild.textContent = h.name; b.lastChild.textContent = h.address; b.classList.toggle("on", h.address === pick); b.onclick = () => { pick = h.address; draw(); $("ar-code").focus(); }; return b; })); }
    const on = a.heard.find(h => h.address === pick); hid($("ar-ask"), !on || a.doing === "looking"); if (on) txt($("ar-which"), "Type the code on the " + on.name + "'s screen");
    $("ar-put").disabled = $("ar-code").disabled = busy;
    // More than one: which of them
    const all = $("ar-all"), many = a.paired.length > 1, ak = JSON.stringify([a.paired, a.address, a.there]);
    hid(all, !many); hid($("ar-which-in"), !many);
    if (all.dataset.k !== ak) { all.dataset.k = ak; all.replaceChildren(...a.paired.map(p => { const b = make("<button type='button'><b></b><small></small></button>"), on = p.address === a.address; b.firstChild.textContent = p.name;
      b.lastChild.textContent = on ? a.there ? "Connected" : "First" : "Paired"; b.classList.toggle("on", on); b.onclick = () => { if (!on) act({ op: "use", address: p.address }); }; return b; })); }
    for (const b of all.children) b.disabled = busy;
    txt($("ar-step"), a.step ? a.step + "\u2026" : ""); hid($("ar-step"), !a.step); txt($("ar-err"), a.error ? a.error + "." : ""); hid($("ar-err"), !a.error || busy);
    mark();
  }
  // What the rows and the Summary's button say, from what every page is told
  let set = {}; const told = tropoUnit.tab; tropoUnit.tab = s => { set = s; told(s); mark(); };
  const air = j => /^ble:/.test(((j || S || {}).bridge || {}).cable || ""), up = j => ["connected", "copying", "up to date"].includes((((j || S || {}).bridge || {}).gps || {}).state);
  function mark() {
    const there = air() && up();
    txt($("mo-air"), there ? "Connected" : set.air && !set.air_on ? "Disconnected" : set.air ? "Paired" : "");
    switches();
    hid(link, row.classList.contains("tab-off"));         // (another radio's pages are shown)
  }
  // The radio itself switched off, from its own page or from here, by its cable or without: it says how it is switched on again, and that stays in sight until it is back
  const own = $("ly-note").parentElement; own.append(make(`<div class="btns" id="ly-power" hidden><button type="button"></button></div>`));
  const power = ["ar-power", "ly-power"].map(id => $(id)); let asked = false;
  const offs = () => ((S || {}).bridge || {}).off || {}, gone = () => offs().state === "done" ? offs().says || "Switch it on again with its own button." : "";
  const its = () => { const r = (((S || {}).bridge || {}).gps || {}).radio || {}; return { "T-BEAM-SUPREME": "T-Beam", "T-BEAM-1W": "T-Beam 1W", "T-DECK": "T-Deck", "T-DISPLAY-P4": "T-Display P4" }[r.board] || "radio"; };
  function switches() {
    for (const e of power) { hid(e, !up() || !offs().can || offs().state === "done"); txt(e.firstChild, asked ? "Switching off\u2026" : "Switch off the " + its()); e.firstChild.disabled = asked; }
  }
  for (const e of power) e.firstChild.onclick = async () => {
    const name = its();
    if (!await ask("Switch the " + name + " off? It stops receiving, and recording its track, until somebody presses its own button. It can't be switched on from here.", "Switch off", true)) return;
    asked = true; switches();
    try {
      const { t } = await api("/api/tab/off", { body: {} }), end = Date.now() + 20000; let o = {};
      while (o.t !== t || o.state === "asked") { if (Date.now() > end) throw new Error("The " + name + " didn't answer. Is it still on?"); await new Promise(f => setTimeout(f, 400)); o = (await api("/api/tab/off")).off; }
      if (o.state !== "done") throw new Error(o.says);
      if (S && S.bridge) S.bridge.off = o;
      toast("The " + name + " is off. " + o.says);
    } catch (x) { toast(x.message); }
    asked = false; switches(); look();
  };
  // What the page says of how the radio is connected
  const says = (id, ...words) => { const e = $(id); let s = e.textContent; for (const [was, now] of words) s = s.replace(was, now); txt(e, s); };
  const sum = window.drawSum, gl = window.drawGpsLink;
  window.drawSum = j => { sum(j); if (air(j)) { says("u-radio", [/, connected$/, " by Bluetooth"], [/^Connected$/, "Connected by Bluetooth"]); says("w-cable", [/^Connected$/, "By Bluetooth"]); } };
  window.drawGpsLink = L => { gl(L); if (/^ble:/.test(L.port || "") && L.state !== "no cable") says("g-state", [/^Connected/, "Connected by Bluetooth"]); };
  $("ar-more").onclick = () => { more = A.address; draw(); $("ar-pair").scrollIntoView({ block: "nearest" }); };
  $("ar-go").onclick = () => act({ op: "cable" }); $("ar-fw").onclick = () => go("s-tbfw"); $("ar-look").onclick = () => { pick = null; act({ op: "look" }); };
  $("ar-put").onclick = () => { const c = $("ar-code").value.replace(/\D/g, ""); if (c.length !== 6) { toast("The code is six digits"); return; } $("ar-code").blur(); $("ar-code").value = ""; act({ op: "pair", address: pick, code: c }); };
  $("ar-code").onkeydown = e => { if (e.key === "Enter") $("ar-put").click(); };
  $("ar-on").onclick = () => act({ op: "set", on: !A.on }); $("ar-forget").onclick = async () => { if (await ask("Forget the " + (A.name || "radio") + "? You will have to pair it again to connect.", "Forget", true)) act({ op: "forget" }); };
  async function look() {
    clearTimeout(t); if (cur !== "s-air" || document.hidden) return;
    try { A = await api_(); draw(); } catch (e) { txt($("ar-how"), e.message); }
    clearTimeout(t); t = setTimeout(look, A && A.doing ? 400 : 1500);
  }
  const drawn = window.drawKind; window.drawKind = j => { drawn(j); mark(); };
  const went = window.go; window.go = (id, quiet) => { went(id, quiet); if (id === "s-air") look(); };
  document.addEventListener("visibilitychange", look);
  window.tropoAir = { state: () => A };
})();
