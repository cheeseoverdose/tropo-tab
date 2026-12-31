// tab-shelf.js - GPS > Memory card: a microSD card of the tablet's own, which stays in its slot and has the biggest maps on it (shelf.py): the aerial photos, the 3D
// map and the sea floor. One tap moves them there; from then on they are used straight from it. It comes after the page's script and tab.js, which says how it is.
"use strict";
(() => {
  const APP = window.TropoTab || null;
  const make = html => { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstChild; };
  const mbs = n => n >= 1e9 ? (n / 1e9).toFixed(n < 1e10 ? 1 : 0) + " GB" : Math.max(1, Math.round(n / 1e6)) + " MB";
  $("g-aerialcard").after(make(`<div class="card" id="g-shelfcard">
    <details class="fold" id="g-shelf"><summary><span class="h">Memory card</span><span class="v" id="sh-st">\u2013</span></summary>
      <p class="note" id="sh-what" style="margin:0"></p>
      <div class="kv" id="sh-maps" style="margin-top:8px"></div>
      <p class="note warn" id="sh-err" hidden></p>
      <div class="btns"><button class="primary" id="sh-use"></button><button id="sh-stop">Stop using it</button></div></details>
    <div class="bar" id="sh-bar" hidden style="margin-top:10px; max-width:none"><i></i></div><p class="note" id="sh-now" hidden></p></div>`));
  let had = null;
  function draw(c) {
    const s = c.set, k = c.card, j = c.job, here = !!s && c.here, away = !!s && !c.here, on = n => c.maps.filter(m => m.kind === n)[0];
    const all = c.maps.reduce((n, m) => n + (m.where === "tablet" ? m.bytes : 0), 0), pc = c.maps.filter(m => m.where === "computer");
    txt($("sh-st"), j.running ? "Moving the maps" : away ? "Not in the tablet" : here ? "In use" : k ? mbs(k.free || 0) + " free" : "None in the slot");
    $("sh-st").classList.toggle("warn", away || !!j.error);
    txt($("sh-what"), away ? "The big maps are on a memory card that isn't in the slot. Put it back in, and they are there again." :
      here ? "The big maps are used straight from this card. Leave it in the tablet." :
      k ? (pc.length ? "The " + pc.map(m => m.name.toLowerCase()).join(" and the ") + " on this card " + (pc.length > 1 || pc[0].kind === "aerial" ? "are" : "is") + " used straight from it already. " : "") +
        "The biggest maps can go on this card, so that they don't fill the tablet." + (all > 5e6 ? " They take " + mbs(all) + " of it now." : "") + " The card then stays in the slot." +
        (k.deck ? " This one looks like the T-Deck's card, so another one is better." : "") :
      "A microSD card that stays in the tablet can hold the biggest maps: the aerial photos, the 3D map and the sea floor. Put one in the slot, under the flap on the tablet's side.");
    // What is on it
    const rows = [["3D map", [on("3d"), on("ground")]], ["Sea floor map", [on("sea")]], ["Aerial photos", [on("aerial")]]].map(([name, m]) =>
      [name, m.filter(q => q.where === "card" || q.where === "computer").reduce((n, q) => n + q.bytes, 0), m[0].where]).filter(r => r[1] > 0);
    if (k && (here || rows.length)) rows.push(["Free on the card", k.free || 0]);
    const key = JSON.stringify(rows), box = $("sh-maps");
    if (box.dataset.k !== key) { box.dataset.k = key; box.replaceChildren(...rows.flatMap(([name, n]) => { const a = document.createElement("div"), b = document.createElement("div"); a.textContent = name; b.textContent = mbs(n); return [a, b]; })); }
    hid(box, !rows.length || away);
    txt($("sh-err"), j.error ? j.error + "." : ""); hid($("sh-err"), !j.error || j.running);
    hid($("sh-use"), !APP || j.running || !k || away || here && !j.error); txt($("sh-use"), j.error ? "Try again" : "Keep the big maps on it");
    hid($("sh-stop"), !APP || !s || j.running && !here); $("sh-stop").className = "danger";
    hid($("sh-bar"), !j.running); $("sh-bar").firstChild.style.width = j.total ? 100 * j.done / j.total + "%" : "0";
    txt($("sh-now"), !j.running ? "" : (j.doing || "Looking at the card") + (j.total ? ": " + Math.floor(100 * j.done / j.total) + "% of all of them. Leave the card in." : "\u2026")); hid($("sh-now"), !j.running);
    // (the maps on the page go by what is in the slot now)
    const now = JSON.stringify(["sea", "aerial"].map(n => [on(n).where === "away", on(n).bytes]));
    if (had !== null && had !== now && !j.running) TropoMap.packs().then(() => packCards()).catch(() => {});
    if (!j.running || had === null) had = now;
    last = c; mark();
  }
  // The two maps' own cards say where they are too
  let last = null;
  const mark = () => {
    for (const n of last ? ["sea", "aerial"] : []) {
      const w = last.maps.find(m => m.kind === n).where, e = $("g-" + n + "-st");
      if (w !== "tablet" && w !== "away" && e.textContent === "On the tablet") txt(e, "On the memory card");
      if (w === "away" && !/Loading/.test(e.textContent)) txt(e, "On the memory card, which is out");
    }
  };
  const cards = window.packCards;
  window.packCards = async (...a) => { const r = await cards(...a); mark(); return r; };
  const act = async op => { try { draw((await api("/api/tab/card", { body: { op } })).card); } catch (e) { toast(e.message); } if (window.tropoShelf.look) window.tropoShelf.look(); };
  let asked = false;
  $("sh-use").onclick = () => {
    if (asked || window.tropoTab.may("files")) return act("use");
    asked = true;                       // (what a computer has put on the card is only to be seen with Android's leave: asked for once, as the rest does without it)
    window.tropoTab.allow("files", () => act("use"));
  };
  $("sh-stop").onclick = async () => {
    if (await ask("Stop using this card? The maps on it stay there, but the tablet goes without them. It gets the 3D map again by itself on Wi-Fi. The sea floor and the photos have to be loaded again.", "Stop using it", true)) act("stop");
  };
  window.tropoShelf = { draw };
})();
