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
    <details class="fold" id="gp-ph" style="border-top:1px solid var(--line); padding-top:12px"><summary><span class="h">A phone's GPS</span></summary>
      <div class="check first"><span>Use a phone's GPS<small>Or a chartplotter, or anything else that sends NMEA over Wi-Fi</small></span><input type="checkbox" id="gp-pon"></div>
      <div id="gp-how" hidden><p class="note">Put both on the same Wi-Fi. Away from home, use the phone's hotspot (join it in More &gt; Wi-Fi).</p>
        <h3 class="sub">An iPhone</h3><ol class="steps"><li>Get <b>GPS2IP</b> from the App Store.</li><li>Switch it on. Leave it on Socket, port 11123, and let it run in the background.</li>
          <li>On the phone's hotspot Tropo finds it by itself. On other Wi-Fi, type the address it shows into the box below.</li></ol>
        <h3 class="sub">An Android phone</h3><ol class="steps"><li>Get <b>Share GPS</b> from the Play Store, or <b>gpsdRelay</b> from F-Droid.</li>
          <li>Set it to send NMEA by UDP to <b id="gp-to"></b>, port <b id="gp-port"></b>.</li></ol>
        <label class="field" style="margin-top:12px"><span>The phone's address (only if it isn't found)</span><input type="text" id="gp-phat" placeholder="192.168.1.23" autocomplete="off" autocapitalize="off" spellcheck="false" maxlength="60"></label>
        <p class="note">Anyone on the same Wi-Fi could send a false position while this is on. Turn it off when you don't need it.</p></div></details>
    <label class="field" style="margin:14px 0 0"><span>If more than one has a position, use</span><select id="gp-first"><option value="radio">The radio</option><option value="tablet">This tablet</option><option value="phone">The phone</option></select></label>
    <div class="check" style="margin-top:12px"><span>Record a track<small>From the tablet's or phone's GPS. It keeps the tablet awake. Leave it off while your radio records its own</small></span><input type="checkbox" id="gp-track"></div>
    </details></div>`);
  $("g-linkcard").before(card);
  $("tab-jack").after(...make("<template><div>GPS</div><div id='tab-gps'>–</div></template>").content.childNodes);

  const metres = a => a === null || a === undefined ? "" : ", within " + Math.max(1, Math.round(a)) + " m", sats = n => n ? ", " + n + " satellites" : "";
  // What the tablet's own receiver hears, in words. [what, tone, a button and what it does]
  function own(g) {
    if (!g || g.has === undefined) return ["–"];
    if (!g.has) return ["No GPS in this tablet"];
    if (!g.may) return ["Needs your permission", "warn", "Allow", () => APP.allow("location")];
    if (!g.on) return ["Location is switched off", "warn", "Settings", () => APP.settings("location")];
    if (g.live) return [g.used + " satellites" + metres(g.acc), "good"];
    if (!g.running) return ["Not needed now"];
    if (g.seen) return ["Finding you, " + g.seen + " satellite" + (g.seen > 1 ? "s" : "") + " so far. The first time takes a few minutes outside"];
    return g.ran_s < 240 ? ["Looking for satellites. It needs a clear view of the sky"] : ["No satellites in " + Math.round(g.ran_s / 60) + " minutes. If it is the same outside, this tablet has no GPS", "warn"];
  }
  const RADIO = { "no cable": "Not connected", looking: "Connecting…", "no answer": "Not answering", off: "The connection is stopped" };
  function phone(p) {
    if (!p.on) return ["Off"];
    if (p.live) return ["From " + p.who + sats(p.sats), "good"];
    if (p.why) return [p.why, "warn"];
    return [p.heard ? "Heard from " + p.who + ", but it has no position yet" : "Waiting for the phone"];
  }
  function row(name, [what, tone, button, does], on) {
    const r = make("<div class='tab-row'><span></span></div>"), s = r.firstChild;
    s.textContent = name; const m = s.appendChild(document.createElement("small")); m.textContent = what; if (tone) m.className = tone;
    if (on) { const v = r.appendChild(document.createElement("span")); v.className = "good"; v.textContent = "In use"; }
    if (button && APP) { const b = r.appendChild(document.createElement("button")); b.textContent = button; b.onclick = does; }
    return r;
  }
  function draw() {
    const r = J.radio, g = J.tablet, p = J.phone, none = tropoUnit.none(), rows = [["The radio", r.live ? ["Connected" + sats(r.sats), "good"] : [RADIO[r.state] || (((drawGpsLink.L || {}).radio || {}).gps === false ? "Connected, no GPS in it" : "Connected, no position yet")], J.uses === "radio"],
      ["This tablet", own(g), J.uses === "tablet"], ["A phone", phone(p), J.uses === "phone"]].slice(none ? 1 : 0);         // (with none attached nothing is said of a radio)
    hid($("gp-first").closest("label"), none && J.first === "radio" && !p.on);           // (then there is nothing to choose between)
    txt($("gp-v"), J.uses === "tablet" ? "This tablet" + metres(g.acc) : J.uses === "phone" ? "A phone" : J.uses === "radio" ? "The radio" : "None yet");
    const k = JSON.stringify(rows.map(([, a, b]) => [a.slice(0, 3), b])), el = $("gp-rows");
    if (el.dataset.k !== k) { el.dataset.k = k; el.replaceChildren(...rows.map(x => row(...x))); }
    if (document.activeElement !== $("gp-first")) $("gp-first").value = J.first;
    $("gp-track").checked = J.track; $("gp-pon").checked = p.on; hid($("gp-how"), !p.on);
    txt($("gp-to"), (J.addresses || []).join(" or ") || "the tablet's address (it isn't on Wi-Fi now)"); txt($("gp-port"), p.port);
    if (document.activeElement !== $("gp-phat")) $("gp-phat").value = p.at;
  }
  const set = async body => { try { J = await api("/api/tab/position", { body }); draw(); } catch (e) { toast(e.message); look(); } };
  addEventListener("tropounit", () => { if (J) draw(); });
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
  window.drawSum = j => { summed(j); const from = ((j.bridge || {}).gps || {}).from; if (from) txt($("u-gps"), from === "tablet" ? "Position from this tablet" : "Position from a phone"); };

  // The GPS status page's button, where the tablet's own can't be used yet (position.py)
  window.gnAct = what => { if (APP) what === "allow" ? APP.allow("location") : APP.settings("location"); };
  const went = window.go;
  window.go = (id, quiet) => { went(id, quiet); look(); };
  document.addEventListener("visibilitychange", look);
  // From tab.js: what the tablet says of itself
  window.tropoGps = { tab(j) { const [what, tone] = own(j.gps); txt($("tab-gps"), what); cls($("tab-gps"), tone || ""); } };
  look();
})();
