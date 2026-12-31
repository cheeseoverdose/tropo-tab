// tab-boards.js - More > LilyGO firmware: Tropo put on a T-Beam, a T-Deck or a T-Display P4 that is on the tablet's cable, its first or a newer one (boards.py does it).
// Which radio it is comes from the radio itself while Tropo runs on it, or from its plug where only one has that; else it is chosen, and the chip has to agree. It comes
// after the page's script, tab.js and tab-unit.js.
"use strict";
(() => {
  const make = html => { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstChild; };
  const LILYGO = "LilyGO firmware", P4 = "T-DISPLAY-P4";
  const row = make(`<a href="#" data-go="s-tbfw"><svg class="ic" viewBox="0 0 24 24"><rect x="7" y="9" width="10" height="12" rx="2"/><path d="M12 9V4M12 12v5M9.500 14.500L12 17l2.500-2.500"/></svg><span class="grow">${LILYGO}<small>T-Beam, T-Deck and P4</small></span><span class="val" id="mo-tbfw"></span><svg class="chev" viewBox="0 0 24 24"><path d="M9 6l6 6-6 6"/></svg></a>`);
  const fw = document.querySelector('#s-more a[data-go="s-fw"]'), side = document.querySelector('#nav-more [data-s="s-fw"]'); fw.after(row);
  if (side) { const b = side.cloneNode(true); b.dataset.s = "s-tbfw"; b.removeAttribute("id"); b.className = ""; for (const n of [...b.childNodes]) if (n.nodeType === 3) n.remove(); for (const e of b.querySelectorAll("span")) e.remove(); b.append(LILYGO); b.onclick = () => go("s-tbfw"); side.after(b); }
  const sec = make(`<section id="s-tbfw" data-tab="s-more" data-title="${LILYGO}">
    <div class="card"><h2>Install or update</h2>
      <div class="big" id="bd-state" style="font-size:20px">–</div><p class="note" id="bd-how"></p>
      <div class="tab-units" id="bd-which" role="radiogroup" aria-label="Which radio it is" style="margin-top:12px"></div>
      <div class="btns"><button class="primary" id="bd-go">Install</button><button id="bd-look">Check for updates</button></div>
      <div id="bd-help" role="alert" hidden><b></b><ol></ol><p class="note"></p></div>
      <p class="note" id="bd-new"></p></div>
    <div class="card" id="bd-job" hidden><h2 id="bd-title"></h2><div id="bd-step" style="font-weight:600"></div><div class="bar" id="bd-bar" style="margin-top:8px; max-width:none"><i></i></div>
      <p class="note" id="bd-end" hidden></p><div class="btns" id="bd-any" hidden><button class="danger">Install anyway</button></div><details class="fold" style="margin-top:12px"><summary><span class="h">Details</span></summary><p class="note" id="bd-log" style="white-space:pre-line"></p></details></div>
    <div class="card"><h2>Good to know</h2>
      <p class="note" style="margin-top:0" data-for="s3">Fit the aerial before you turn the radio on. Sending without one can damage it.</p>
      <p class="note" style="margin-top:0" data-for="p4">Use the USB-C socket farther from the headphone socket.</p>
      <p class="note" data-for="p4">The P4 charges from the tablet. If it keeps dropping off the cable, charge it first, or switch its battery off.</p>
      <p class="note" data-for="p4">It is for the P4 with the TFT screen and the SX1262 radio.</p>
      <p class="note">Updating keeps your callsign, settings, tracks and messages. Other firmware, such as <span id="bd-eg">Meshtastic</span>, is erased with everything on it.</p>
      <p class="note">It takes a few minutes. If the cable comes out, plug it back in and install again.</p>
      <p class="note" data-for="s3">If the radio isn't found: hold BOOT (on a T-Deck, press the trackball), press RST, let go of BOOT, and install. Press RST again afterwards if the screen stays dark.</p>
      <p class="note" data-for="p4">If the P4 isn't found: on the side with the Ethernet socket, use the lower pair of buttons. Hold BOOT, press Reset, let go of BOOT, and install.</p>
      <p class="note" data-for="p4">If its screen stays dark afterwards: unplug it, switch its battery off, press Reset, wait a few seconds and switch it on.</p></div></section>`);
  $("s-fw").after(sec);
  // The way there from the radio's own page, which says what runs on it
  const own = make(`<div class="card" id="bd-own"><h2>Firmware</h2><p class="note" style="margin-top:0"></p><div class="btns"><button>Update firmware</button></div></div>`);
  $("s-lily").append(own); own.querySelector("button").onclick = () => go("s-tbfw");
  const drawn = window.drawKind; window.drawKind = j => { drawn(j); const r = ((j.bridge || {}).gps || {}).radio, mine = !!r && r.lily && /^T-(BEAM|DECK|DISPLAY)/.test(r.board); hid(own, !mine); if (mine) txt(own.children[1], "Tropo " + (r.firmware || "")); };
  // help: why it can't be installed now, said once the button is pressed: "cable" (no radio is seen on it), "net" (no firmware is here, and no internet), or what came back
  let B = null, pick = null, t = null, asked = false, was = null, help = null, helped = null;
  const which = $("bd-which"), day = s => { const d = new Date(s); return isNaN(d) ? "" : d.toLocaleDateString("en-NZ", { day: "numeric", month: "long", hour: "numeric", minute: "2-digit" }); };
  const nameOf = id => ((B && B.boards.find(b => b.id === id)) || {}).name || "radio";
  try { pick = localStorage.getItem("tab.board"); } catch (e) { /* no storage */ }
  // The one that is meant: what the radio says; else what is chosen, unless what is on the cable can only be another
  const wired = () => B.radio && !B.radio.air ? B.radio : null;
  const meant = () => { if (wired()) return B.radio.board;
    const by = b => b && b.cable.in, me = B.boards.find(b => b.id === pick) || B.boards[0]; return (by(me) ? me : B.boards.find(by) || me).id; };

  // What to try when a radio is plugged in and isn't seen, in the order in which it is quickest to try
  const tries = id => ["Switch " + (id === P4 ? "it" : "the radio") + " on. Its screen should be lit.", ...(id === P4 ? ["Use the USB-C socket farther from the headphone socket."] : []), "Try another USB cable. Some only charge and carry no data.",
    "Put the USB-C adapter on the tablet\u2019s end of the cable.", "Still not seen? Leave the cable in and " + (id === "T-DECK" ? "hold the trackball pressed in, press the reset button on its side, then let go of the trackball." :
    id === P4 ? "use the lower pair of buttons on the side with the Ethernet socket: hold BOOT, press Reset, then let go of BOOT." : "hold BOOT, press RST, then let go of BOOT.") + " Its screen goes dark. That is normal."];
  function why(on, b) {
    if (help === "cable" && b.cable.in || help === "net" && (b.bytes || B.online)) help = null;
    const o = B.others.map(x => (x.product || "something without a name") + " (" + [x.vid, x.pid].map(n => n.toString(16).toUpperCase().padStart(4, "0")).join(":") + ")").join(", ");
    const says = help && JSON.stringify([help, on, o]); hid($("bd-help"), !help); if (!help || says === helped) return; helped = says;
    const [head, list, note] = help === "cable" ? ["The tablet doesn\u2019t see the " + nameOf(on), tries(on), "On the tablet\u2019s USB port now: " + (o ? o + ", which isn\u2019t one of these radios." : "nothing.") + " This page changes by itself once the radio is seen."] :
      help === "net" ? ["The firmware isn\u2019t on the tablet yet", [], "Connect the tablet to Wi-Fi once. It downloads the firmware and keeps it."] : ["It didn\u2019t start", [], help];
    const h = $("bd-help"); txt(h.children[0], head); h.children[1].replaceChildren(...list.map(s => { const e = document.createElement("li"); e.textContent = s; return e; })); hid(h.children[1], !list.length); txt(h.children[2], note);
  }

  async function ask(body) { const j = await api("/api/tab/boards", body ? { body } : undefined); B = j; draw(); }
  function draw() {
    const j = B.job, run = !!(j && j.running), r = wired(), by = !r && B.radio, there = r ? r.board : null, on = meant(), b = B.boards.find(x => x.id === on), c = b.cable, p4 = on === P4;
    if (which.childElementCount !== B.boards.length) which.replaceChildren(...B.boards.map(b => { const e = make("<button type='button' role='radio'><b></b><small></small></button>"); e.dataset.b = b.id; e.firstChild.textContent = b.name;
      e.onclick = () => { if (e.dataset.no) return toast(e.dataset.no); pick = b.id; try { localStorage.setItem("tab.board", pick); } catch (x) { /* no storage */ } draw(); }; return e; }));
    const other = B.boards.some(x => x.cable.in);
    for (const e of which.children) { const x = B.boards.find(x => x.id === e.dataset.b), me = x.id === on; e.classList.toggle("on", me); e.setAttribute("aria-checked", me); e.classList.toggle("there", x.id === there); e.disabled = run;
      // (one that it can't be, by what is on the cable, says so when it is pressed)
      const no = me ? "" : there ? "The " + nameOf(there) + " is on the cable. Unplug it first." : other && !x.cable.in ? "What is on the cable isn\u2019t a " + x.name + "." : ""; if ((e.dataset.no || "") !== no) e.dataset.no = no; e.classList.toggle("no", !!no); e.setAttribute("aria-disabled", !!no);
      txt(e.lastChild, x.bytes ? (x.bytes / 1e6).toFixed(1) + " MB" + (x.here ? ", ready" : "") : ""); }
    txt($("bd-state"), run ? j.title : r ? nameOf(there) + " connected" : !c.in ? by ? "No radio on the cable" : "No radio connected" : !c.allowed || p4 ? "Radio plugged in" : "Radio without Tropo");
    txt($("bd-how"), run ? "Leave the cable in." : r ? r.newest ? "Up to date (Tropo " + r.firmware + ")." : r.newest === false ? "It has Tropo " + r.firmware + ". An update is available." : "It has Tropo " + r.firmware + "." :
      !c.in && by && on === by.board ? "The " + nameOf(on) + " is connected by Bluetooth, with Tropo " + by.firmware + (by.newest ? ", the newest." : by.newest === false ? ". An update is available." : ".") + " New firmware goes by the cable." :
      !c.in ? "Plug it in with a USB-C cable that carries data" + (p4 ? ", by the socket farther from its headphone socket." : ", then choose which radio it is.") : !c.allowed ? "Android asks whether Tropo may use it. Tap OK. If you don\u2019t see the question, tap Install and it asks again." :
      p4 ? "It doesn't answer as Tropo. It has other firmware, or it is still starting." : "It has other firmware, or none. Choose which radio it is, then install.");
    const go_ = $("bd-go"); txt(go_, r && r.newest ? "Install again" : r ? "Update" : "Install on the " + nameOf(on)); go_.disabled = run; go_.className = r && r.newest || !c.in ? "" : "primary"; if (run) help = null; why(on, b); $("bd-look").disabled = run || B.looking;
    txt($("bd-new"), (b.new ? "Newest: " + day(b.new.date) + (b.new.subject ? ", \u201c" + b.new.subject + "\u201d." : ".") : B.looking ? "Checking\u2026" : B.online ? "" : "Connect to the internet once to download it.") + (b.error ? " " + b.error + "." : ""));
    for (const e of sec.querySelectorAll("[data-for]")) hid(e, (e.dataset.for === "p4") !== p4);
    txt($("bd-eg"), p4 ? "LilyGO's own" : "Meshtastic"); txt($("mo-tbfw"), run ? "Installing\u2026" : B.radio && B.radio.newest === false ? "Update available" : "");
    const show = !!j && (run || Date.now() / 1000 - j.finished < 3600); hid($("bd-job"), !show); if (!show) return;
    txt($("bd-title"), run ? "Installing" : j.error ? "It didn't install" : "Done"); txt($("bd-step"), run ? j.step + (j.progress === null ? "" : ", " + Math.round(100 * j.progress) + " %") : j.error ? "" : j.result.runs ? "Now running Tropo " + j.result.version + "." : "Tropo " + j.result.version + " is installed.");
    hid($("bd-step"), !run && !!j.error); hid($("bd-bar"), !run || j.progress === null); $("bd-bar").firstChild.style.width = 100 * (j.progress || 0) + "%";
    const key = !run && !j.error && j.result.p4 ? "Reset" : "RST", end = run ? "" : j.error ? j.error : j.result.runs ? "" : (j.result.answers ? "It hasn't started yet. " : "") + "If its screen stays dark, press " + key + ".";
    txt($("bd-end"), end); hid($("bd-end"), !end); $("bd-end").classList.toggle("warn", !!j.error); hid($("bd-any"), run || j.code !== "other"); txt($("bd-log"), j.log.join("\n"));
    if (was && was !== j.id + run && !run) toast(j.error ? "It didn't install" : "Installed"); was = j.id + run;
  }
  const install = async more => { try { await ask(Object.assign({ install: meant() }, more)); scrollToEl($("bd-job")); } catch (e) { help = e.message; if (B) draw(); scrollToEl($("bd-help")); } look(); };
  // (it always does something: what it can't do now it says, and what to do about that)
  $("bd-go").onclick = () => { if (!B) return look(); const b = B.boards.find(x => x.id === meant()); help = !b.cable.in ? "cable" : !b.bytes && !B.online ? "net" : null; if (help) { helped = null; draw(); return scrollToEl($("bd-help")); }
    if (!b.cable.allowed && window.TropoTab) window.TropoTab.askCable();          // (Android's question once more: it may have gone by unseen, or got a No)
    install(); }; $("bd-any").firstChild.onclick = () => install({ anyway: true });
  $("bd-look").onclick = async () => { try { await ask({ look: true }); } catch (e) { toast(e.message); } look(); };
  async function look() {
    clearTimeout(t); if (cur !== "s-tbfw" || document.hidden) return;
    try { const first = !asked; asked = true; await ask(first ? { look: true } : null); } catch (e) { txt($("bd-how"), e.message); }
    clearTimeout(t); t = setTimeout(look, B && B.job && B.job.running ? 500 : 2000);
  }
  const went = window.go; window.go = (id, quiet) => { went(id, quiet); help = null; if (id === "s-tbfw") look(); };
  document.addEventListener("visibilitychange", look);
})();
