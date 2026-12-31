// tab-tracks.js - the Tracks card on the GPS page: each radio whose track has been copied here, or is being copied now, by its cable or by Bluetooth, with
// its days, and a tap to see one on the map above (tropotab/tracks.py). They come over by themselves; the button is for who doesn't want to wait.
"use strict";
(() => {
  const make = html => { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstChild; };
  const el = (tag, c, text) => { const e = document.createElement(tag); if (c) e.className = c; if (text !== undefined) e.textContent = text; return e; };
  const NAMES = { "T-BEAM-SUPREME": "T-Beam Supreme", "T-DECK": "T-Deck", "T-DISPLAY-P4": "T-Display P4" }, FEW = 5;
  const name = r => r.own ? "This tablet" : NAMES[r.board] || (r.lily ? r.board || "LilyGO radio" : "DM-32UV");
  const card = make(`<div class="card" id="tr-card"><div class="row" id="tr-top"><h2>Tracks from your radios</h2><button type="button" id="tr-now" hidden>Get them now</button></div>
    <div id="tr-list"></div>
    <div id="tr-how"><p class="note" style="margin-top:0">A track recorded on a T-Beam, T-Deck, T-Display P4 or DM-32UV comes over by itself when the radio is connected. Then its days show here, and on the map.</p>
      <div class="btns"><button type="button" id="tr-air">Connect by Bluetooth</button></div><p class="note">Bluetooth is for the T-Beam and the T-Deck. Any of them can be plugged into the tablet's USB socket.</p></div></div>`);
  $("g-allcard").before(card);
  $("tr-air").onclick = () => go("s-air");
  let J = null, t = null, busy = false, asked = 0, key = "";
  let open, whole = null;               // the radio whose days are listed (undefined: nobody has picked one yet), and the one that all of them are listed of

  const when = s => { const d = new Date(s * 1000), n = Date.now() - d; return n < 90e3 ? "just now" : n < 36e5 ? Math.round(n / 6e4) + " min ago" :
    d.toDateString() === new Date().toDateString() ? "today " + hhmm(s) : d.toLocaleDateString([], { day: "numeric", month: "short", ...(n > 300 * 864e5 ? { year: "numeric" } : {}) }) + ", " + hhmm(s); };
  // What a radio is doing, or did last. [words, tone]
  function doing(r) {
    if (r.own) return ["Recorded here"];
    if (!r.here) return ["Not connected. Copied " + (r.at ? when(r.at) : "before")];
    const by = r.by === "Bluetooth" ? "Bluetooth" : "Cable", p = r.progress;
    if (r.error) return [r.error, "warn"];
    if (r.state === "copying" && p) return [by + ". Copying " + p.done.toLocaleString() + (p.todo ? " of " + p.todo.toLocaleString() : "") + " points", "good"];
    if (!r.at) return [by + ". Connected"];
    return [by + (r.points === 0 ? ". It has no track on it" : ". Copied " + when(r.at)) + (r.recording ? ", recording" : ", not recording"), r.recording || r.points ? "good" : ""];
  }
  function row(r) {
    const box = el("div", "tr-one" + (r.here ? " here" : "")), top = el("button", "tr-r"), a = el("span"), [says, tone] = doing(r), n = r.days.length, is = open === r.id;
    a.append(el("b", "", name(r)), el("small", tone || "", says));
    top.type = "button"; top.disabled = !n; top.setAttribute("aria-expanded", String(is && n > 0));
    top.append(a, el("span", "tr-n", n ? nDays(n) : "None yet"), el("i"));
    top.onclick = () => { open = is ? null : r.id; draw(); };
    box.append(top);
    if (r.here && r.state === "copying" && r.progress && r.progress.todo) { const b = el("div", "bar"), i = el("i"); i.style.width = Math.min(100, 100 * r.progress.done / r.progress.todo) + "%"; b.append(i); box.append(b); }
    if (!is || !n) return box;
    const sub = el("div", "g-sub"), show = r.days.slice(0, whole === r.id ? n : FEW);
    for (const day of show) {
      const d = gpsDays.find(x => x.day === day), b = el("button", "g-d" + (day === gpsDay ? " on" : ""));
      b.type = "button";
      b.append(el("b", "", dayName(day)), el("small", "", d ? km(d.dist_m || 0) + " · up " + Math.round(d.up_m || 0) + " m" : ""), el("span", "go", "›"));
      b.onclick = () => showDay(day).catch(e => toast(e.message));
      sub.append(b);
    }
    if (n > show.length) { const b = el("button", "tr-more", "All " + nDays(n)); b.type = "button"; b.onclick = () => { whole = r.id; draw(); }; sub.append(b); }
    box.append(sub);
    return box;
  }
  function draw() {
    if (!J) return;
    const rs = J.radios, on = rs.find(r => r.here), wait = Date.now() - asked < 15000 && on && !(on.at * 1000 > asked);
    if (open === undefined && rs.some(r => r.days.length)) open = rs.find(r => r.days.length).id;           // (the one that is connected, or was last)
    const k = JSON.stringify([rs.map(r => [r.id, name(r), doing(r), r.days, r.progress]), open, whole, gpsDay, gpsKey]);
    if (k !== key) { key = k; $("tr-list").replaceChildren(...rs.map(row)); }
    hid($("tr-how"), rs.some(r => !r.own));
    hid($("tr-now"), !on); $("tr-now").disabled = !!wait || !!on && on.state === "copying";
    txt($("tr-now"), on && on.state === "copying" ? "Copying…" : wait ? "Asking it…" : "Get them now");
  }
  $("tr-now").onclick = async () => {
    asked = Date.now(); draw();
    try { J = { ...J, ...await api("/api/tab/tracks", { body: { now: true } }) }; } catch (e) { asked = 0; toast(e.message); }
    look();
  };
  async function look() {
    clearTimeout(t);
    if (cur !== "s-gps" || document.hidden) return;
    if (!busy) {
      busy = true;
      try {
        const was = J && J.radios.find(r => r.here), j = await api("/api/tab/tracks"), on = j.radios.find(r => r.here);
        J = j;
        if (on && (!was || was.at !== on.at) && JSON.stringify((was || {}).days) !== JSON.stringify(on.days) || on && was && was.state === "copying" && on.state !== "copying") await loadGps(true);         // (the map and the list of days with it)
        draw();
      } catch (e) { /* the status line says so */ }
      busy = false;
    }
    clearTimeout(t); t = setTimeout(look, J && J.radios.some(r => r.here && (r.state === "copying" || !r.at)) || Date.now() - asked < 15000 ? 1000 : 3000);
  }
  // (another day is shown, or some are gone)
  const days = window.drawDays;
  window.drawDays = () => { days(); draw(); };
  addEventListener("tropounit", () => look());
  const went = window.go;
  window.go = (id, quiet) => { went(id, quiet); look(); };
  document.addEventListener("visibilitychange", look);
  look();
})();
