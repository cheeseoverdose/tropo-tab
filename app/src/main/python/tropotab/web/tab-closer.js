// tab-closer.js - GPS > Hamilton close up: the town's aerial photos down to 6 cm to a dot, and its ground, buildings and trees by laser every half metre (closer.py). It is some
// 6 GB, so it comes when it is asked for, onto the memory card, and goes on by itself whatever comes in between. It comes after the page's script and tab.js, which says how it is.
"use strict";
(() => {
  const make = html => { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstChild; };
  const mbs = n => n >= 1e9 ? (n / 1e9).toFixed(1) + " GB" : Math.max(1, Math.round(n / 1e6)) + " MB";
  $("g-aerialcard").after(make(`<div class="card" id="g-closercard" hidden>
    <details class="fold" id="g-closer"><summary><span class="h" id="cl-name"></span><span class="v" id="cl-st">\u2013</span></summary>
      <p class="note" id="cl-what" style="margin:0"></p>
      <p class="note warn" id="cl-need" hidden></p>
      <div class="btns"><button class="primary" id="cl-get"></button><button id="cl-stop">Stop</button><button class="danger" id="cl-off">Remove</button></div>
      <p class="note" id="cl-whose"></p></details>
    <div class="bar" id="cl-bar" hidden style="margin-top:10px; max-width:none"><i></i></div><p class="note" id="cl-now" hidden></p></div>`));
  let had = null, last = null, slot = null;
  function draw(v, card) {
    last = v; slot = card;
    hid($("g-closercard"), !v);
    if (!v) return;
    const f = v.fetch, got = f.running ? f.done : v.here, whole = got >= v.bytes, on = f.running, left = v.bytes - v.here, mine = !!(card && card.set), fits = left <= v.free;
    const row = card && card.maps.find(m => m.kind === "closer"), where = row && row.where === "card" ? "On the memory card" : "On the tablet";
    txt($("cl-name"), v.name + " close up");
    txt($("cl-st"), v.away ? "On the memory card, which is out" : on ? (f.waits ? "Waiting" : Math.floor(100 * got / v.bytes) + "%") : whole ? where : got ? mbs(got) + " of " + mbs(v.bytes) : mbs(v.bytes));
    $("cl-st").classList.toggle("warn", !!v.away || !on && !!f.error);
    txt($("cl-what"), "Aerial photos of " + v.name + " down to 6 cm to a dot, close enough to see the lines on the road, and its ground, buildings and trees by laser every half metre. " +
      (whole ? "Zoom right in on Aerial, or go to " + v.name + " in the 3D map." : "For this map and the 3D map."));
    const need = v.away ? "Put the memory card back in its slot." : on || whole ? "" : f.error ? f.error + "." :
      !fits ? "It takes " + mbs(left) + (got ? " more" : "") + ", and there is " + mbs(v.free) + " to spare. " + (mine ? "It needs a larger memory card." : card && card.card ? "Press Keep the big maps on it first, under Memory card." :
        "Put a memory card in the slot, and press Keep the big maps on it, under Memory card.") : "";
    txt($("cl-need"), need); hid($("cl-need"), !need);
    hid($("cl-get"), on || whole || !!v.away); $("cl-get").disabled = !fits; txt($("cl-get"), got ? "Carry on (" + mbs(left) + " more)" : "Get it (" + mbs(v.bytes) + ")");
    hid($("cl-stop"), !on); hid($("cl-off"), on || !got || !!v.away);
    txt($("cl-whose"), v.credits.join(" "));
    hid($("cl-bar"), !on); $("cl-bar").firstChild.style.width = 100 * got / v.bytes + "%";
    txt($("cl-now"), !on ? "" : f.error ? f.error + ". It tries again by itself." : f.waits ? f.waits + ". It carries on by itself." :
      (f.doing ? f.doing[0].toUpperCase() + f.doing.slice(1) + ": " : "") + mbs(got) + " of " + mbs(v.bytes) + ". Each part shows on the maps as it comes."); hid($("cl-now"), !on);
    // (the map takes up what is new of it: a zoom at a time, and all of it at the end)
    const now = JSON.stringify([on ? f.doing : "", whole, v.away, on ? 0 : got]);
    if (had !== null && had !== now) TropoMap.packs().then(() => packCards()).catch(() => {});
    had = now;
  }
  const act = async op => { try { draw((await api("/api/tab/closer", { body: { op } })).closer, slot); } catch (e) { toast(e.message); } if (window.tropoCloser.look) window.tropoCloser.look(); };
  $("cl-get").onclick = () => act("get");
  $("cl-stop").onclick = () => act("stop");
  $("cl-off").onclick = async () => { if (await ask("Remove " + last.name + " close up? The maps then show the photos they had before. You can get it again.", "Remove", true)) act("remove"); };
  window.tropoCloser = { draw };
})();
