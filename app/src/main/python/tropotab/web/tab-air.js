// tab-air.js - More > T-Beam by Bluetooth: a T-Beam Supreme with no cable in (air.py). It is paired once: with the T-Beam on the cable by one press, else with
// the six digits that are on its screen. Then it comes and goes by itself, and a cable that is plugged in goes before it. It comes after the page's script,
// tab.js and tab-unit.js.
"use strict";
(() => {
  const make = html => { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstChild; };
  const NAME = "T-Beam by Bluetooth", ICON = `<svg class="ic" viewBox="0 0 24 24"><path d="M7 7.500l10 9L12 21V3l5 4.500-10 9"/></svg>`;
  const row = make(`<a href="#" data-go="s-air">${ICON}<span class="grow">${NAME}</span><span class="val" id="mo-air"></span><svg class="chev" viewBox="0 0 24 24"><path d="M9 6l6 6-6 6"/></svg></a>`);
  const by = document.querySelector('#s-more a[data-go="s-tbfw"]'), side = document.querySelector('#nav-more [data-s="s-tbfw"]'); by.before(row);
  if (side) { const b = side.cloneNode(true); b.dataset.s = "s-air"; b.classList.remove("on"); b.lastChild.data = NAME; b.onclick = () => go("s-air"); side.before(b); }
  $("s-tbfw").before(make(`<section id="s-air" data-tab="s-more" data-title="${NAME}">
    <div class="card"><h2>${NAME}</h2><div class="big" id="ar-state" style="font-size:20px">–</div><p class="note" id="ar-how"></p>
      <div class="btns" id="ar-do" hidden><button id="ar-on"></button><button id="ar-forget">Forget it</button></div></div>
    <div class="card" id="ar-pair"><h2 id="ar-ph"></h2>
      <div id="ar-cable"><p class="note" style="margin-top:0"></p><div class="btns"><button class="primary" id="ar-go">Pair it by the cable</button><button id="ar-fw" hidden>Its firmware</button></div></div>
      <div id="ar-air"><p class="note" style="margin-top:0" id="ar-steps">On the T-Beam: Menu &gt; Bluetooth. It shows six digits, for two minutes. Then look for it here.</p>
        <div class="btns"><button class="primary" id="ar-look">Look for it</button></div><div class="list" id="ar-list" style="margin-top:10px"></div>
        <div id="ar-ask" hidden><p id="ar-which" style="margin:14px 0 8px; font-weight:600"></p><div class="ar-code"><input type="text" id="ar-code" inputmode="numeric" autocomplete="off" maxlength="7" placeholder="000 000" aria-label="The code on the T-Beam's screen"><button class="primary" id="ar-put">Pair</button></div></div></div>
      <p class="note" id="ar-step" hidden style="font-weight:600"></p><p class="note warn" id="ar-err" hidden></p></div>
    <div class="card"><h2>Good to know</h2>
      <p class="note" style="margin-top:0">By Bluetooth the tablet does everything that it does over the cable, up to some ten metres away. Only new firmware and charging need the cable.</p>
      <p class="note">Messages that come while the tablet is away wait on the T-Beam, up to 40 of them, and come over once it is back.</p>
      <p class="note">With its screen off the tablet stays awake for it, as it does for a cable. That takes more of its battery.</p></div></section>`));
  // The way there from the Summary, where the radio is picked
  const link = make(`<div class="btns" id="ar-link"><button>${NAME}</button></div>`); $("tab-unit").append(link); link.firstChild.onclick = () => go("s-air");
  let A = null, pick = null, t = null;
  const api_ = body => api("/api/tab/air", body ? { body } : undefined), act = async body => { try { A = await api_(body); draw(); } catch (e) { toast(e.message); } look(); };

  function draw() {
    const a = A, name = a.name || "T-Beam", c = a.cable, busy = !!a.doing, d = $("ar-do");
    txt($("ar-state"), a.there ? "Connected to the " + name : !a.address ? c ? "The T-Beam is on the cable" : "No T-Beam is paired yet" : !a.on ? "Off" : c ? "On its cable" : a.open ? "Connected: asking it\u2026" : "Looking for the " + name);
    txt($("ar-how"), a.trouble ? a.trouble + "." : a.there ? "It is as if it were on the cable." : !a.address ? "Paired once, it connects by itself whenever it is near and its cable is out." : !a.on ? "The " + name + " is paired, and left alone." :
      c ? (c.same || !c.bt ? "Bluetooth takes over when the cable comes out." : "This is another one than the " + name + ", which is the one that is paired.") : a.open ? "" : "It connects by itself once it is on, near, and its Bluetooth is on." + (/paired/.test(a.why || "") ? " " + a.why.replace(/^.*?: (?=The)/, "") + ": pair it again." : ""));
    hid(d, !a.address); txt($("ar-on"), a.on ? "Turn it off" : "Turn it on"); $("ar-on").className = a.on ? "" : "primary"; $("ar-on").disabled = $("ar-forget").disabled = busy;
    // To pair: down the cable where it is on it, else by its code
    hid($("ar-pair"), a.there && !busy && !a.error); txt($("ar-ph"), a.address ? "Pair another, or this one again" : "Pair it"); hid($("ar-cable"), !c); hid($("ar-air"), !!c);
    if (c) { txt($("ar-cable").firstChild, c.crashed ? "The T-Beam crashed twice with its Bluetooth on, and leaves it off for now. Pairing it turns it on again." :
      c.bt ? "It is on the cable now, so there is nothing to type: the tablet asks it for its code. It takes some seconds." : "Its firmware is from before Bluetooth. Put the newest on it first."); hid($("ar-go"), !c.bt); hid($("ar-fw"), c.bt); $("ar-go").disabled = busy; }
    $("ar-look").disabled = busy; $("ar-look").className = a.heard.length || a.address ? "" : "primary"; $("ar-go").className = a.address ? "" : "primary"; txt($("ar-look"), a.doing === "looking" ? "Looking\u2026" : a.looked ? "Look again" : "Look for it");
    if (pick && !a.heard.some(h => h.address === pick)) pick = null;
    if (!pick && a.heard.length === 1) pick = a.heard[0].address;
    const key = JSON.stringify([a.heard.map(h => [h.address, h.name]), pick]), list = $("ar-list");
    if (list.dataset.k !== key) { list.dataset.k = key; list.replaceChildren(...a.heard.map(h => { const b = make("<button type='button'><b></b><small></small></button>"); b.firstChild.textContent = h.name; b.lastChild.textContent = h.address; b.classList.toggle("on", h.address === pick); b.onclick = () => { pick = h.address; draw(); $("ar-code").focus(); }; return b; })); }
    const on = a.heard.find(h => h.address === pick); hid($("ar-ask"), !on || a.doing === "looking"); if (on) txt($("ar-which"), "The six digits on the " + on.name + "'s screen");
    $("ar-put").disabled = $("ar-code").disabled = busy;
    txt($("ar-step"), a.step ? a.step + "\u2026" : ""); hid($("ar-step"), !a.step); txt($("ar-err"), a.error ? a.error + "." : ""); hid($("ar-err"), !a.error || busy);
    mark();
  }
  // What the rows and the Summary's button say, from what every page is told
  let set = {}; const told = tropoUnit.tab; tropoUnit.tab = s => { set = s; told(s); mark(); };
  const air = j => /^ble:/.test(((j || S || {}).bridge || {}).cable || ""), up = j => ["connected", "copying", "up to date"].includes((((j || S || {}).bridge || {}).gps || {}).state);
  function mark() {
    const there = air() && up();
    txt($("mo-air"), there ? "Connected" : set.air && !set.air_on ? "Off" : set.air ? "Paired" : "");
    hid(link, row.classList.contains("tab-off"));         // (another radio's pages are shown)
  }
  // Where the page speaks of the cable, and there is none in
  const says = (id, ...words) => { const e = $(id); let s = e.textContent; for (const [was, now] of words) s = s.replace(was, now); txt(e, s); };
  const sum = window.drawSum, gl = window.drawGpsLink;
  window.drawSum = j => { sum(j); if (air(j)) { says("u-radio", [/ on the cable$/, " by Bluetooth"], [/^On the cable$/, "By Bluetooth"], [/^Cable in/, "By Bluetooth"]); says("w-cable", [/^ble:.*/, "The T-Beam's, by Bluetooth"]); } };
  window.drawGpsLink = L => { gl(L); if (/^ble:/.test(L.port || "") && L.state !== "no cable") says("g-state", [/^Cable in/, "By Bluetooth"]); };
  $("ar-go").onclick = () => act({ op: "cable" }); $("ar-fw").onclick = () => go("s-tbfw"); $("ar-look").onclick = () => { pick = null; act({ op: "look" }); };
  $("ar-put").onclick = () => { const c = $("ar-code").value.replace(/\D/g, ""); if (c.length !== 6) { toast("The code has six digits"); return; } $("ar-code").blur(); $("ar-code").value = ""; act({ op: "pair", address: pick, code: c }); };
  $("ar-code").onkeydown = e => { if (e.key === "Enter") $("ar-put").click(); };
  $("ar-on").onclick = () => act({ op: "set", on: !A.on }); $("ar-forget").onclick = async () => { if (await ask("Forget the " + (A.name || "T-Beam") + "? It has to be paired again to connect.", "Forget it", true)) act({ op: "forget" }); };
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
