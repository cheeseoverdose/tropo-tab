// tab-unit.js - which radio the page is for: the card at the top of the Summary, a button for each unit with the radio that is
// inside it. Auto goes by what is attached, by its cable or by Bluetooth. With nothing attached all that is a radio's is hidden,
// its settings, its tools and its part of the other pages, but for what gets one attached (a radio by Bluetooth, LilyGO's
// firmware) and what is new and not read yet; the card is a row that opens then. Each unit has its own pages and settings. One
// that is picked shows without being there, until a radio has been unplugged or Tropo starts anew; All shows everything, always,
// and is kept on the tablet. What the pages say of the link and of the radio follows it too (the page's own KIND). It comes
// after the page's script and tab.js.
"use strict";
(() => {
  const make = html => { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstChild; };
  // lily: one of LilyGO's, that runs the link by itself (its band is the link's name). radio: what is inside it, until one is there that says so
  // itself (a T-Deck comes with either of two). how: what is said of it while it isn't on the cable
  const UNITS = [
    { id: "auto", name: "Auto" },
    { id: "dm32", name: "DM-32UV", radio: "2 m + 70 cm, FM and DMR", lily: false },
    { id: "tbeam", name: "T-Beam Supreme", radio: "SX1262, 865 MHz", lily: true, board: "T-BEAM-SUPREME", link: "865 MHz link" },
    { id: "tdeck", name: "T-Deck", radio: "SX1262, 865 or 433 MHz", lily: true, board: "T-DECK", link: "865 MHz link" },
    { id: "p4", name: "T-Display P4", radio: "SX1262, 433 MHz", lily: true, board: "T-DISPLAY-P4", link: "70 cm link",
      how: " Use the USB-C socket farther from its headphone socket." },
    { id: "t3s3", name: "T3-S3 relay", radio: "SX1262, 865 MHz", lily: true, board: "T3-S3", link: "865 MHz link" },
    { id: "all", name: "All", radio: "show everything" },
  ];
  const of = id => UNITS.find(u => u.id === id);
  // Whose each page is: d a DM-32UV's, l a LilyGO radio's; t: it is there with no radio at all
  const PAGES = { "s-tbfw": "lt", "s-air": "lt", "s-rep": "d", "s-plan": "dl", "s-sat": "d", "s-aprs": "dl", "s-pkt": "dl", "s-dmr": "d", "s-tlk": "dl", "s-fw": "d",
    "s-ce": "d", "s-cp": "d", "s-lily": "l", "s-call": "d", "s-snd": "d", "s-mailset": "dl", "s-send": "d" };
  // ... and parts of the pages that all of them have: of the Summary, Pictures, the camera, GPS, the Kestrel and the tablet. (Those of Messages: SEGS, below)
  const up = (id, what) => $(id).closest(what), two = id => [$(id).previousElementSibling, $(id)];
  const PARTS = [["#cam-sstv, #cam-dmr", "d"], ["#cam-tlk, #cam-mail, #cam-sheetp, #u-mail, #g-linkcard", "dl"], ["#tab-bylink", "l"], [() => [up("rx-on", ".card")], "d"], [() => [up("rx-grid", ".card")], "dt"],
    [() => [up("u-radio", "a"), up("u-pkton", "label"), up("cam-z", "p"), up("cam-ask", ".card"), ...two("w-cable"), ...two("tab-jack")], "dl"], ["#tab-nopics", "t"]];
  const shows = (whose, kind) => kind === "all" ? whose !== "t" : whose.includes(kind === "dm32" ? "d" : kind === "lily" ? "l" : "t");
  // One that has just gone counts for so much longer: a plug that is moved, a radio that starts, one at the edge of its range by Bluetooth
  const GRACE = { cable: 20000, air: 60000 };

  let unit = "auto", told = null, mine = 0, here = null, hereT = 0, byAir = false, shown = null;       // told: what the tablet's settings have, auto or all
  try { if (localStorage.getItem("tab.radios") === "all") unit = "all"; } catch (e) { /* no storage */ }

  // Pictures, with a radio that sends them only as files: how they go, in place of SSTV's list
  $("s-pics").append(make(`<div class="card" id="tab-bylink"><h2>By radio</h2><p class="note" style="margin-top:0">This radio sends photos as files. The ones you get are with its messages.</p>
    <div class="btns"><button id="tab-bylink-b">Open messages</button></div></div>`));
  $("tab-bylink-b").onclick = () => go("s-tlk");

  $("rx-grid").closest(".card").after(make(`<p class="note center" id="tab-nopics">Pictures by radio show here while a radio is attached.</p>`));

  const card = make(`<div class="card" id="tab-unit"><h2>Radio</h2><details class="fold" id="tab-unit-f"><summary><span class="h">Radio</span><span class="v" id="tab-unit-v">–</span></summary>
    <div class="tab-units" role="radiogroup" aria-label="Which radio the pages are for"></div><p class="note" id="tab-unit-note"></p></details></div>`), fold = card.lastChild;
  $("s-sum").querySelector(".col").prepend(card);
  { const how = $("tab-plug").cloneNode(true); how.id = "tab-unit-how"; fold.append(how); how.addEventListener("toggle", e => e.stopPropagation()); }     // (how to plug one in, as the tablet's own page has it)
  const asking = make(`<div id="tab-unit-ask" hidden><p class="note warn"></p><div class="btns"><button type="button" class="primary">Choose it</button></div></div>`);
  $("tab-unit-note").after(asking); asking.querySelector("button").onclick = () => { if (unit !== "auto" && unit !== "all") pick("auto"); go("s-lily"); };
  const box = card.querySelector(".tab-units");
  for (const u of UNITS) {
    const b = make(`<button type="button" role="radio" data-u="${u.id}"><b></b><small></small></button>`);
    b.firstChild.textContent = u.name; b.lastChild.textContent = u.radio || "";
    b.onclick = () => pick(u.id);
    box.append(b);
  }
  async function pick(id) {
    unit = id; mine = Date.now(); const keep = id === "all" ? "all" : "auto";
    try { localStorage.setItem("tab.radios", keep); } catch (e) { /* no storage */ }
    if (S) drawKind(S);
    if (keep !== told) { told = keep; try { await api("/api/tab/set", { body: { radios: keep } }); } catch (e) { toast(e.message); } }
  }

  // The unit that is attached now, or null
  function onCable(j) {
    const g = j.bridge.gps || {}, r = ["connected", "copying", "up to date"].includes(g.state) || (j.radio && j.radio.cable) ? g.radio : null;
    if (r) { here = UNITS.find(u => u.board === r.board) || (r.lily ? { id: "other", name: LILY[r.board] || r.board, lily: true } : of("dm32")); hereT = Date.now(); byAir = /^ble:/.test(j.bridge.cable || ""); }
    else if (here && Date.now() - hereT > (byAir ? GRACE.air : GRACE.cable)) { here = null; if (unit !== "all") unit = "auto"; }        // (and what was picked goes with it)
    return here;
  }

  const drawn = window.drawKind;
  window.drawKind = j => {
    const on = onCable(j), u = unit === "auto" ? on : unit === "all" ? null : of(unit);
    // (nothing on the cable, and none picked: any of them may be next, so the link has no band and the radio no name)
    KIND.pick = u && unit !== "auto" ? u : on ? null : { lily: false, name: unit === "all" ? "LilyGO radio" : "The radio", radio: "", link: "Radio link" };
    drawn(j);
    const kind = unit === "all" ? "all" : !u ? "none" : u.lily ? "lily" : "dm32";
    if (shown !== kind) { const was = shown; shown = kind; show(kind, was); } else segs();
    const inside = on && ((j.bridge.gps || {}).radio || {}).radio;
    for (const b of box.children) {
      const id = b.dataset.u, there = !!on && on.id === id;
      b.classList.toggle("on", id === unit); b.setAttribute("aria-checked", id === unit); b.classList.toggle("there", there);
      if (id !== "auto") txt(b.lastChild, there && inside || of(id).radio);
    }
    txt(box.firstChild.lastChild, on ? on.name : "whichever is attached");
    const air = /^ble:/.test(j.bridge.cable || ""), how = air ? " is connected by Bluetooth." : " is connected.";          // (without its cable: tab-air.js)
    const other = on && u && on.id !== u.id ? " The " + on.name + how + " What you send goes through it." : "", silent = ((j.bridge || {}).gps || {}).state === "no answer";
    txt($("tab-unit-note"), unit === "auto" ? on ? "The " + on.name + how : silent ? "A cable is plugged in, but no radio answers on it. Is it switched on? If it doesn't run Tropo yet, or only an old one, pick it here, then install the newest under More." :
      "No radio is attached. Its pages and settings show when you plug one in, or when your T-Beam or T-Deck connects by Bluetooth. Pick one to see them without it." :
      unit === "all" ? "Every radio's pages and settings are shown, attached or not." : other ? "Showing the " + u.name + "'s pages." + other :
      on ? "Connected" + (air ? " by Bluetooth." : ".") : "It isn't attached. Its pages show until you pick Auto." + (u.how || ""));
    // It wants to be told something before anything else, as a T-Deck which radio is inside it: the top of its own page asks that
    const b = j.bridge.board, asks = on && b && b.on && ((b.settings || {}).own || []).some(g => g.first); hid(asking, !asks);
    if (asks) txt(asking.firstChild, "This " + on.name + " hasn't been told which radio is inside it.");
    const v = $("u-radio"); txt($("tab-unit-v"), silent ? "Not answering" : v.textContent === "Connecting…" ? v.textContent : "Not attached"); cls($("tab-unit-v"), "v" + (silent ? " warn" : ""));
  };

  const pageOf = e => PAGES[e.dataset.go || e.dataset.s];
  function show(kind, was) {
    document.body.classList.toggle("no-radio", kind === "none"); fold.open = kind !== "none";
    // All: the rows of either kind, whichever is attached
    for (const e of document.querySelectorAll("#s-more .w-lily, #nav-more .w-lily, #s-sum .rows > .w-lily, #s-sum .rows > .w-dm32")) e.classList.toggle("w-both", kind === "all");
    const off = (e, whose) => e.classList.toggle("tab-off", !!whose && !shows(whose, kind));
    for (const e of document.querySelectorAll("#s-more [data-go], #nav-more [data-s], #s-pics [data-go]")) off(e, pageOf(e));
    for (const [what, whose] of PARTS) for (const e of typeof what === "string" ? document.querySelectorAll(what) : what()) off(e, whose);
    document.querySelector('#s-pics [data-go="s-cam"]').classList.toggle("primary", kind === "none");
    txt($("g-none"), "No tracks yet. " + (kind === "none" ? "The tablet can record one by itself: turn on Record a track, under Your position." : "The tablet copies them from the radio whenever it is connected."));
    // A heading with nothing left under it goes too: More's, and the sidebar's on a wide screen
    const left = e => e.matches("a, button") ? !e.classList.contains("tab-off") && !e.classList.contains("tab-gone") && (kind === "lily" || kind === "all" || !e.classList.contains("w-lily")) :
      [...e.querySelectorAll("[data-go]")].some(left);
    for (const h of document.querySelectorAll("#s-more h3, #nav-more h4")) {
      let any = false, n = h.nextElementSibling;
      for (; n && !n.matches("h3, h4"); n = n.nextElementSibling) { const l = left(n); any = any || l; if (n.matches(".card")) n.classList.toggle("tab-off", !l); }
      h.classList.toggle("tab-off", !any);
    }
    segs();
    if (was === "none" && from) { if (cur !== "s-msg") mSeg(from); from = null; }          // (Messages opens again where it did before the radio went)
    if (kind === "none" && cur !== "s-msg") quiet();
    leave(); dispatchEvent(new Event("tropounit"));
  }
  // The page that is open and isn't this radio's: back to the Summary, but not from under somebody who is typing
  let leaving = null;
  function leave() {
    clearTimeout(leaving); if (!S || !PAGES[cur] || shows(PAGES[cur], shown)) return;
    const a = document.activeElement; if (a && a.matches("input:not([type=checkbox]), textarea") && $(cur).contains(a)) leaving = setTimeout(leave, 3000); else go("s-sum");
  }

  // --- Messages: with no radio Tropo Chat is all there is, but for what is new or open of the rest. What came by radio is kept, and shows if one asks for it ---
  const SEGS = { aprs: "dl", mail: "dl", voice: "d" }, seg = m => document.querySelector(`#m-seg [data-m="${m}"]`), fresh = m => !seg(m).querySelector(".badge").hidden;
  let from = null, peek = false;                    // from: which of them was the one that opens
  const kept = make(`<p class="note center" id="tab-kept" hidden>Your messages by radio are kept, and show here while a radio is attached. <a href="#" style="color:var(--accent)">Show them now</a></p>`); $("m-chat").append(kept);
  function segs() {
    const none = shown === "none" && !peek; let n = 1;
    for (const m in SEGS) { const on = none ? fresh(m) || cur === "s-msg" && msgSeg === m : shows(SEGS[m], shown === "none" ? "all" : shown || "none"); seg(m).classList.toggle("tab-off", !on); n += on; }
    $("m-seg").classList.toggle("tab-off", n < 2); if (!none) hid(kept, true);
    if (msgSeg !== "chat" && !none && shown && seg(msgSeg).classList.contains("tab-off")) mSeg("aprs");
  }
  function quiet() { peek = false; if (msgSeg !== "chat" && !fresh(msgSeg)) { from = msgSeg; mSeg("chat"); } }
  let first = null;
  async function look() {
    hid(kept, true); first = null;
    try {
      const [p, m, v] = await Promise.all([api("/api/packet/aprs"), api("/api/mail"), api("/api/memos")]);
      first = p.conversations.length ? "aprs" : ["inbox", "outbox", "sent"].some(k => (m[k] || []).length) ? "mail" : v.memos.length || v.recordings.length ? "voice" : null; hid(kept, !first || shown !== "none" || peek);
    } catch (e) { /* the line stays away */ }
  }
  kept.lastChild.onclick = e => { e.preventDefault(); peek = true; hid(kept, true); mSeg(first); };
  const sets = window.mSeg; window.mSeg = m => { sets(m); segs(); };
  const went = window.go; window.go = (id, quiet_) => {
    const there = cur === "s-msg"; if (shown === "none" && (id === "s-msg") !== there) quiet(); went(id, quiet_); if (shown === "none" && (cur === "s-msg") !== there) { segs(); if (!there) look(); } };

  // From the tablet's own settings (tab.js): All switched on or off in another window. Not over a pick that is on its way there
  window.tropoUnit = { GRACE, none: () => shown === "none", pick, tab(set) {
    if (Date.now() - mine < 5000 || set.radios === told) return; told = set.radios; const was = unit; if (told === "all") unit = "all"; else if (unit === "all") unit = "auto"; if (unit !== was && S) drawKind(S); } };
  show("none");
  if (S) drawKind(S);
  addEventListener("load", () => show(shown || "none"));       // (the scripts after this one have rows of their own, which may come later than what the first look at the cable showed)
})();
