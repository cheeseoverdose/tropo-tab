// tab-gps.js - where the position comes from: the radio on the cable, or, while it says nothing, the tablet's own satellite receiver
// or a phone on the same Wi-Fi (tropotab/position.py). Its card on the GPS page, the lines about it on the Summary and on More >
// The tablet, and how a phone is set up. The position itself comes to the page as the radio's does.
"use strict";
(() => {
  const APP = window.TropoTab || null;
  const make = html => { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstChild; };
  let J = null, t = null, busy = false;

  const card = make(`<div class="card" id="gp-card"><details class="fold" id="gp"><summary><span class="h">Your position</span><span class="v" id="gp-v">–</span></summary>
    <div class="kv" id="gp-at" hidden style="margin-bottom:8px"><div>Position</div><div id="gp-ll"></div><div>Height</div><div id="gp-alt"></div><div>Speed</div><div id="gp-kmh"></div></div>
    <div id="gp-rows"></div>
    <details class="fold" id="gp-ph" style="border-top:1px solid var(--line); padding-top:12px"><summary><span class="h">Use a phone's GPS</span></summary>
      <div class="check first"><span>A phone's GPS<small>Or anything else on this Wi-Fi that sends NMEA 0183, a chartplotter say</small></span><input type="checkbox" id="gp-pon"></div>
      <div id="gp-how" hidden><p class="note">Put both on the same Wi-Fi. Away from home that is the phone's own hotspot, with the tablet on it (More &gt; Wi-Fi).</p>
        <h3 class="sub">An iPhone</h3><ol class="steps"><li>Get <b>GPS2IP</b> from the App Store.</li><li>Switch it on, and leave it on Socket, port 11123, as it comes. In its settings let it run in the background.</li>
          <li>On the phone's hotspot Tropo finds it by itself. On another Wi-Fi, type the address it shows here:</li></ol>
        <h3 class="sub">An Android phone</h3><ol class="steps"><li>Get <b>Share GPS</b> from the Play Store, or <b>gpsdRelay</b> from F-Droid.</li>
          <li>Have it send NMEA by UDP to <b id="gp-to"></b>, port <b id="gp-port"></b>.</li></ol>
        <label class="field" style="margin-top:12px"><span>The phone's address, where it has to be asked for its position</span><input type="text" id="gp-phat" placeholder="found by itself on its hotspot" autocomplete="off" autocapitalize="off" spellcheck="false" maxlength="60"></label>
        <p class="note">While this is on, whoever is on the Wi-Fi could send a position here. Leave it off when you don't use it.</p></div></details>
    <label class="field" style="margin:14px 0 0"><span>When more than one of them knows where you are, go by</span><select id="gp-first"><option value="radio">The radio</option><option value="tablet">This tablet</option><option value="phone">The phone</option></select></label>
    <div class="check" style="margin-top:12px"><span>Keep a track of it<small>Where you go by the tablet's GPS or the phone's, with your days here. It keeps the tablet awake. A radio keeps a track of its own: leave this off while you carry one that does, or both are in the same day</small></span><input type="checkbox" id="gp-track"></div>
    </details></div>`);
  $("g-linkcard").before(card);
  $("tab-jack").after(...make("<template><div>GPS</div><div id='tab-gps'>–</div></template>").content.childNodes);

  const metres = a => a === null || a === undefined ? "" : ", to within " + Math.max(1, Math.round(a)) + " m", sats = n => n ? ", " + n + " satellites" : "";
  // What the tablet's own receiver hears, in words. [what, tone, a button and what it does]
  function own(g) {
    if (!g || g.has === undefined) return ["–"];
    if (!g.has) return ["This tablet has no GPS of its own"];
    if (!g.may) return ["Android hasn't been told that Tropo may use it", "warn", "Allow", () => APP.allow("location")];
    if (!g.on) return ["Location is off on the tablet", "warn", "Settings", () => APP.settings("location")];
    if (g.live) return ["Using " + g.used + " of the " + g.seen + " satellites it hears" + metres(g.acc), "good"];
    if (!g.running) return ["Resting: it isn't needed now"];
    if (g.seen) return ["Hears " + g.seen + " satellite" + (g.seen > 1 ? "s" : "") + ", no position yet. The first time that can take some minutes, outside"];
    return g.ran_s < 240 ? ["Listening for satellites: it needs a clear view of the sky"] : ["Has heard no satellite in " + Math.round(g.ran_s / 60) + " minutes. If that is so outside too, there is no receiver in this tablet", "warn"];
  }
  const RADIO = { "no cable": "No radio on the cable", looking: "Asking the radio…", "no answer": "The radio isn't answering", off: "The bridge to the radio is stopped" };
  function phone(p) {
    if (!p.on) return ["Off"];
    if (p.live) return ["From " + p.who + sats(p.sats), "good"];
    if (p.why) return [p.why, "warn"];
    return [p.heard ? "It is heard from " + p.who + ", but has no position itself yet" : "Listening. Nothing heard yet"];
  }
  function row(name, [what, tone, button, does], on) {
    const r = make("<div class='tab-row'><span></span></div>"), s = r.firstChild;
    s.textContent = name; const m = s.appendChild(document.createElement("small")); m.textContent = what; if (tone) m.className = tone;
    if (on) { const v = r.appendChild(document.createElement("span")); v.className = "good"; v.textContent = "In use"; }
    if (button && APP) { const b = r.appendChild(document.createElement("button")); b.textContent = button; b.onclick = does; }
    return r;
  }
  function draw() {
    const r = J.radio, g = J.tablet, p = J.phone, rows = [["The radio", r.live ? ["On the cable" + sats(r.sats), "good"] : [RADIO[r.state] || "On the cable, no position from it yet"], J.uses === "radio"],
      ["This tablet", own(g), J.uses === "tablet"], ["A phone", phone(p), J.uses === "phone"]];
    txt($("gp-v"), J.uses === "tablet" ? "This tablet" + metres(g.acc) : J.uses === "phone" ? "A phone" : J.uses === "radio" ? "The radio" : "None yet");
    const k = JSON.stringify(rows.map(([, a, b]) => [a.slice(0, 3), b])), el = $("gp-rows");
    if (el.dataset.k !== k) { el.dataset.k = k; el.replaceChildren(...rows.map(x => row(...x))); }
    if (document.activeElement !== $("gp-first")) $("gp-first").value = J.first;
    $("gp-track").checked = J.track; $("gp-pon").checked = p.on; hid($("gp-how"), !p.on);
    txt($("gp-to"), (J.addresses || []).join(" or ") || "the tablet's address (it isn't on a Wi-Fi now)"); txt($("gp-port"), p.port);
    if (document.activeElement !== $("gp-phat")) $("gp-phat").value = p.at;
  }
  const set = async body => { try { J = await api("/api/tab/position", { body }); draw(); } catch (e) { toast(e.message); look(); } };
  $("gp-first").onchange = e => set({ first: e.target.value });
  $("gp-track").onchange = e => set({ track: e.target.checked });
  $("gp-pon").onchange = e => set({ phone: e.target.checked });
  $("gp-phat").onchange = e => set({ phone_at: e.target.value.trim() });
  $("gp-ph").addEventListener("toggle", e => e.stopPropagation());
  async function look() {
    clearTimeout(t);
    if (cur !== "s-gps" || document.hidden) return;
    if (!busy) { busy = true; try { J = await api("/api/tab/position"); draw(); } catch (e) { /* the status line says so */ } busy = false; }
    clearTimeout(t); t = setTimeout(look, $("gp").open ? 1500 : 4000);
  }

  // The radio's lines are the radio's alone: a position that isn't its own shows in this card instead
  const drawn = window.drawGpsLink;
  window.drawGpsLink = L => {
    drawn(L);
    const f = L && L.from && L.info && L.info.fix; hid($("gp-at"), !f);
    if (!f) return;
    for (const id of ["g-pos", "g-alt", "g-time"]) txt($(id), "–");
    txt($("gp-ll"), f.lat.toFixed(5) + ", " + f.lon.toFixed(5)); txt($("gp-alt"), f.alt === null || f.alt === undefined ? "–" : f.alt + " m");
    txt($("gp-kmh"), f.speed_kmh === null || f.speed_kmh === undefined ? "–" : f.speed_kmh < 1.5 ? "Not moving" : Math.round(f.speed_kmh) + " km/h (" + (f.speed_kmh / 1.852).toFixed(1) + " knots)");
  };
  const summed = window.drawSum;
  window.drawSum = j => { summed(j); const from = ((j.bridge || {}).gps || {}).from; if (from) txt($("u-gps"), from === "tablet" ? "Fix, by this tablet" : "Fix, from a phone"); };

  const went = window.go;
  window.go = (id, quiet) => { went(id, quiet); look(); };
  document.addEventListener("visibilitychange", look);
  // From tab.js: what the tablet says of itself
  window.tropoGps = { tab(j) { const [what, tone] = own(j.gps); txt($("tab-gps"), what); cls($("tab-gps"), tone || ""); } };
  look();
})();
