// tab-unit.js - which radio the page is for: the switch at the top of the Summary, a button for each unit with the radio
// that is inside it. Auto goes by what is on the cable; with nothing on it, only what works without a radio, or with any of
// them, is shown. Each unit has its own pages and settings, and All has everything. What the pages say of the link and of the
// radio follows it too (the page's own KIND). It comes after the page's script and tab.js, and is kept on the tablet.
"use strict";
(() => {
  const make = html => { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstChild; };
  // lily: one of LilyGO's, that runs the link by itself (its band is the link's name). soon: its firmware doesn't answer
  // on USB yet, so its pages are here and it isn't. how: what is said of it while it isn't on the cable
  const soon = n => "The " + n + "'s firmware doesn't answer over USB yet: until it does, its settings are changed on the radio itself.";
  const UNITS = [
    { id: "auto", name: "Auto" },
    { id: "dm32", name: "DM-32UV", radio: "2 m + 70 cm, FM and DMR", lily: false },
    { id: "tbeam", name: "T-Beam Supreme", radio: "SX1262, 865 MHz", lily: true, board: "T-BEAM-SUPREME", link: "865 MHz link" },
    { id: "tdeck", name: "T-Deck", radio: "SX1262, 865 MHz", lily: true, board: "T-DECK", link: "865 MHz link", soon: soon("T-Deck") },
    { id: "p4", name: "T-Display P4", radio: "SX1262, 433 MHz", lily: true, board: "T-DISPLAY-P4", link: "70 cm link",
      how: " Its cable goes into the USB-C socket farther from its headphone socket." },
    { id: "all", name: "All", radio: "every page and setting" },
  ];
  const of = id => UNITS.find(u => u.id === id);
  // Whose each page is: d a DM-32UV's, l a LilyGO radio's, t it is of use with no radio at all
  const PAGES = { "s-tbfw": "lt", "s-air": "lt", "s-rep": "dt", "s-plan": "dlt", "s-sat": "dt", "s-aprs": "dl", "s-pkt": "dl", "s-dmr": "d", "s-tlk": "dl", "s-fw": "d",
    "s-ce": "d", "s-cp": "d", "s-lily": "l", "s-call": "dt", "s-snd": "dt", "s-mailset": "dl", "s-send": "dt" };
  // ... and parts of the pages that all of them have
  const PARTS = [['#m-seg [data-m="voice"]', "d"], ["#cam-sstv", "dt"], ["#cam-dmr", "d"], [() => $("rx-on").closest(".card"), "dt"],
    [() => $("rx-grid").closest(".card"), "dt"], ["#tab-bylink", "l"]];
  // With no radio on the cable: what doesn't need one, and what a DM-32UV and a LilyGO radio both do
  const shows = (whose, kind) => kind === "all" || (kind === "dm32" ? whose.includes("d") : kind === "lily" ? whose.includes("l") :
    whose.includes("t") || whose === "dl");

  let unit = "auto", mine = 0, here = null, hereT = 0, shown = null, paired = false;       // paired: with a T-Beam by Bluetooth, and it is wanted
  try { unit = of(localStorage.getItem("tab.unit")) ? localStorage.getItem("tab.unit") : "auto"; } catch (e) { /* no storage */ }

  // Pictures, with a radio that sends them only as files: how they go, in place of SSTV's list
  $("s-pics").append(make(`<div class="card" id="tab-bylink"><h2>By radio</h2><p class="note" style="margin-top:0">Photos go as files over the
    <span data-name="link">link</span>, and the ones that come are in its messages. Take one with the camera, or send one that is on the tablet.</p>
    <div class="btns"><button id="tab-bylink-b">Open the <span data-name="link">link</span></button></div></div>`));
  $("tab-bylink-b").onclick = () => go("s-tlk");

  const card = make(`<div class="card" id="tab-unit"><h2>Radio</h2><div class="tab-units" role="radiogroup" aria-label="Which radio the pages are for"></div>
    <p class="note" id="tab-unit-note"></p></div>`);
  $("s-sum").querySelector(".col").prepend(card);
  const box = card.querySelector(".tab-units");
  for (const u of UNITS) {
    const b = make(`<button type="button" role="radio" data-u="${u.id}"><b></b><small></small></button>`);
    b.firstChild.textContent = u.name; b.lastChild.textContent = u.radio || "";
    b.onclick = () => pick(u.id);
    box.append(b);
  }
  async function pick(id) {
    unit = id; mine = Date.now();
    try { localStorage.setItem("tab.unit", id); } catch (e) { /* no storage */ }
    if (S) drawKind(S);
    try { await api("/api/tab/set", { body: { unit: id } }); } catch (e) { toast(e.message); }
  }

  // The unit on the cable now, or null. One that has just gone counts for 20 s more: a plug that is moved, a radio that starts
  function onCable(j) {
    const g = j.bridge.gps || {}, r = ["connected", "copying", "up to date"].includes(g.state) || (j.radio && j.radio.cable) ? g.radio : null;
    if (r) { here = UNITS.find(u => u.board === r.board) || (r.lily ? { id: "other", name: LILY[r.board] || r.board, lily: true } : of("dm32")); hereT = Date.now(); }
    else if (here && Date.now() - hereT > 20000) here = null;
    return here;
  }

  const drawn = window.drawKind;
  window.drawKind = j => {
    const on = onCable(j), u = unit === "auto" ? on : unit === "all" ? null : of(unit);
    // (nothing on the cable, and none picked: any of them may be next, so the link has no band and the radio no name)
    KIND.pick = u && unit !== "auto" ? u : on ? null : { lily: false, name: unit === "all" ? "LilyGO radio" : "The radio", radio: "", link: "Radio link" };
    drawn(j);
    const kind = unit === "all" ? "all" : !u ? "none" : u.lily ? "lily" : "dm32";
    if (shown !== kind) { shown = kind; show(kind); }
    for (const b of box.children) {
      const id = b.dataset.u, there = !!on && on.id === id;
      b.classList.toggle("on", id === unit); b.setAttribute("aria-checked", id === unit); b.classList.toggle("there", there);
    }
    txt(box.firstChild.lastChild, on ? on.name + " now" : "by what is plugged in");
    const air = /^ble:/.test(j.bridge.cable || ""), where = air ? "connected by Bluetooth" : "on the cable";          // (a T-Beam without its cable: tab-air.js)
    const other = on && u && on.id !== u.id ? " The " + on.name + " is the one " + (air ? "that is " + where : where) + ", and what you send goes through it." : "";
    txt($("tab-unit-note"), unit === "auto" ? on ? "The " + on.name + " is " + where + ": these are its pages." : "Nothing is on the cable" + (paired ? ", and the T-Beam isn't connected by Bluetooth" : "") + ": only what works without a radio, or with any of them." :
      unit === "all" ? "Everything, whichever radio it is for." : u.soon ? u.soon + other : other ? "Showing the " + u.name + "'s pages." + other :
      on ? where[0].toUpperCase() + where.slice(1) + "." : "Not on the cable" + (paired && u.id === "tbeam" ? ", and not connected by Bluetooth" : "") + ". What needs it waits, or is grey." + (u.how || ""));
  };

  const pageOf = e => PAGES[e.dataset.go || e.dataset.s];
  function show(kind) {
    // All: the rows of either kind, whichever is on the cable
    for (const e of document.querySelectorAll("#s-more .w-lily, #nav-more .w-lily, #s-sum .rows > .w-lily, #s-sum .rows > .w-dm32")) e.classList.toggle("w-both", kind === "all");
    const off = (e, whose) => e.classList.toggle("tab-off", !!whose && !shows(whose, kind));
    for (const e of document.querySelectorAll("#s-more [data-go], #nav-more [data-s], #s-pics [data-go]")) off(e, pageOf(e));
    for (const [what, whose] of PARTS) off(typeof what === "string" ? document.querySelector(what) : what(), whose);
    // A heading with nothing left under it goes too: More's, and the sidebar's on a wide screen
    const left = e => e.matches("a, button") ? !e.classList.contains("tab-off") && !e.classList.contains("tab-gone") && (kind === "lily" || kind === "all" || !e.classList.contains("w-lily")) :
      [...e.querySelectorAll("[data-go]")].some(left);
    for (const h of document.querySelectorAll("#s-more h3, #nav-more h4")) {
      let any = false, n = h.nextElementSibling;
      for (; n && !n.matches("h3, h4"); n = n.nextElementSibling) { const l = left(n); any = any || l; if (n.matches(".card")) n.classList.toggle("tab-off", !l); }
      h.classList.toggle("tab-off", !any);
    }
    if (msgSeg === "voice" && !shows("d", kind)) mSeg("aprs");
    if (S && PAGES[cur] && !shows(PAGES[cur], kind)) go("s-sum");       // it was open, and isn't this radio's
  }

  // From the tablet's own settings (tab.js): what was picked in another window. Not over a pick that is on its way there
  window.tropoUnit = { tab(set) { paired = !!set.air && !!set.air_on; if (Date.now() - mine > 5000 && of(set.unit) && set.unit !== unit) { unit = set.unit; if (S) drawKind(S); } } };
  show("none");
  if (S) drawKind(S);
  addEventListener("load", () => show(shown || "none"));       // (the scripts after this one have rows of their own, which may come later than what the first look at the cable showed)
})();
