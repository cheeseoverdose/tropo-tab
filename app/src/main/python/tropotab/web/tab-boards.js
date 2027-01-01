// tab-boards.js - More > LilyGO firmware: Tropo put on a T-Beam, a T-Deck, a T-Display P4 or a T3-S3 that is on the tablet's cable, its first or a newer one, and the
// firmware of all of them kept on the tablet for where there is no internet (boards.py does both). A T-Beam Supreme or a T-Deck that is connected by Bluetooth is updated
// that way.
// Which radio it is comes from the radio itself while Tropo runs on it, or from its plug where only one has that; else it is chosen, and the chip has to agree. It comes
// after the page's script, tab.js and tab-unit.js.
"use strict";
(() => {
  const make = html => { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstChild; };
  const LILYGO = "LilyGO firmware", P4 = "T-DISPLAY-P4", T3 = "T3-S3", KEEPS = "your callsign, settings, tracks and messages";
  const row = make(`<a href="#" data-go="s-tbfw"><svg class="ic" viewBox="0 0 24 24"><rect x="7" y="9" width="10" height="12" rx="2"/><path d="M12 9V4M12 12v5M9.500 14.500L12 17l2.500-2.500"/></svg><span class="grow">${LILYGO}<small>T-Beam, T-Deck, P4, T3-S3</small></span><span class="val" id="mo-tbfw"></span><svg class="chev" viewBox="0 0 24 24"><path d="M9 6l6 6-6 6"/></svg></a>`);
  const fw = document.querySelector('#s-more a[data-go="s-fw"]'), side = document.querySelector('#nav-more [data-s="s-fw"]'); fw.after(row);
  if (side) { const b = side.cloneNode(true); b.dataset.s = "s-tbfw"; b.removeAttribute("id"); b.className = ""; for (const n of [...b.childNodes]) if (n.nodeType === 3) n.remove(); for (const e of b.querySelectorAll("span")) e.remove(); b.append(LILYGO); b.onclick = () => go("s-tbfw"); side.after(b); }
  const sec = make(`<section id="s-tbfw" data-tab="s-more" data-title="${LILYGO}">
    <div class="card"><h2>Install or update</h2>
      <div class="big" id="bd-state" style="font-size:20px">–</div><p class="note" id="bd-how"></p>
      <div class="tab-units" id="bd-which" role="radiogroup" aria-label="Which radio it is" style="margin-top:12px"></div>
      <div class="btns"><button class="primary" id="bd-go">Install</button></div>
      <div id="bd-help" role="alert" hidden><b></b><ol></ol><p class="note"></p></div>
      <p class="note" id="bd-new"></p></div>
    <div class="card" id="bd-kept"><h2>Kept on the tablet</h2><p class="note" id="bk-how" style="margin-top:0"></p><div class="bar" id="bk-bar" style="margin:10px 0 2px; max-width:none" hidden><i></i></div>
      <div id="bk-all" style="margin-top:10px"></div>
      <div class="btns"><button id="bk-get">Download</button></div>
      <div class="check" style="margin-top:12px"><span>Keep the newest here<small>It downloads new firmware by itself on Wi-Fi</small></span><input type="checkbox" id="bk-keep"></div></div>
    <div class="card" id="bd-job" hidden><h2 id="bd-title"></h2><div id="bd-step" style="font-weight:600"></div><div class="bar" id="bd-bar" style="margin-top:8px; max-width:none"><i></i></div>
      <p class="note" id="bd-end" hidden></p><div class="btns" id="bd-any" hidden><button class="danger">Install anyway</button></div><details class="fold" style="margin-top:12px"><summary><span class="h">Details</span></summary><p class="note" id="bd-log" style="white-space:pre-line"></p></details></div>
    <div class="card"><h2>Good to know</h2>
      <p class="note" style="margin-top:0" data-for="s3">Fit the aerial before you turn the radio on. Sending without one can damage it.</p>
      <p class="note" style="margin-top:0" data-for="t3">Fit the aerial before you plug it in: it runs from the cable, and it sends by itself once it has its firmware. Sending without one can damage it.</p>
      <p class="note" data-for="t3">It makes the T3-S3 a relay: two radios that can\u2019t hear each other reach each other through it. It needs no memory card.</p>
      <p class="note" data-for="t3">It is for the T3-S3 with the SX1262 radio for 868 and 915 MHz.</p>
      <p class="note" style="margin-top:0" data-for="p4">Use the USB-C socket farther from the headphone socket.</p>
      <p class="note" data-for="p4">The P4 charges from the tablet. If it keeps dropping off the cable, charge it first, or switch its battery off.</p>
      <p class="note" data-for="p4">It is for the P4 with the TFT screen and the SX1262 radio.</p>
      <p class="note">Updating keeps <span id="bd-keeps">${KEEPS}</span>. Other firmware, such as <span id="bd-eg">Meshtastic</span>, is erased with everything on it.</p>
      <p class="note">It takes a few minutes. If the cable comes out, plug it back in and install again.</p>
      <p class="note" data-for="s3">A T-Beam Supreme or T-Deck that is connected by Bluetooth updates without its cable. It keeps its old firmware until the new one has arrived and started.</p>
      <p class="note" data-for="s3">If the screen stays dark afterwards: press RST, or unplug the radio and switch it off and on.</p>
      <p class="note" data-for="t3">If the screen stays dark afterwards: press RST, or unplug it and plug it back in.</p>
      <p class="note" data-for="p4">If its screen stays dark afterwards: unplug it, switch its battery off, press Reset, wait a few seconds and switch it on.</p></div></section>`);
  $("s-fw").after(sec);
  // The way there from the radio's own page, which says what runs on it
  const own = make(`<div class="card" id="bd-own"><h2>Firmware</h2><p class="note" style="margin-top:0"></p><div class="btns"><button>Update firmware</button></div></div>`);
  $("s-lily").append(own); own.querySelector("button").onclick = () => go("s-tbfw");
  const drawn = window.drawKind; window.drawKind = j => { drawn(j); const r = ((j.bridge || {}).gps || {}).radio, mine = !!r && r.lily && /^T(-(BEAM|DECK|DISPLAY)|3-S3)/.test(r.board); hid(own, !mine); if (mine) txt(own.children[1], "Tropo " + (r.firmware || "")); };
  // help: why it can't be installed now, said once the button is pressed: "cable" (no radio is seen on it), "net" (no firmware is here, and no internet), or what came back
  let B = null, pick = null, here = false, t = null, asked = false, was = null, help = null, helped = null;
  const which = $("bd-which"), day = s => { const d = new Date(s); return isNaN(d) ? "" : d.toLocaleDateString("en-NZ", { day: "numeric", month: "long", hour: "numeric", minute: "2-digit" }); };
  const nameOf = id => ((B && B.boards.find(b => b.id === id)) || {}).name || "radio";
  try { pick = localStorage.getItem("tab.board"); } catch (e) { /* no storage */ }
  // The one that is meant: what the radio says; else what is chosen, unless what is on the cable can only be another
  const wired = () => B.radio && !B.radio.air ? B.radio : null, cabled = () => B.boards.some(b => b.cable.in);
  // ("here": it was chosen since the page was opened. Until then it is the one that is connected by Bluetooth, while nothing is on the cable)
  const meant = () => { if (wired() || B.radio && !cabled() && !here) return B.radio.board;
    const by = b => b && b.cable.in, me = B.boards.find(b => b.id === pick) || B.boards[0]; return (by(me) ? me : B.boards.find(by) || me).id; };
  const byAir = () => !!B.radio && B.radio.air && !cabled() && meant() === B.radio.board;

  // What to try when a radio is plugged in and isn't seen, in the order in which it is quickest to try
  const tries = id => [...(id === T3 ? [] : ["Switch " + (id === P4 ? "it" : "the radio") + " on. Its screen should be lit."]), ...(id === P4 ? ["Use the USB-C socket farther from the headphone socket."] : []), "Try another USB cable. Some only charge and carry no data.",
    "Put the USB-C adapter on the tablet\u2019s end of the cable.", "Still not seen? " + (id === "T-DECK" ? "Unplug the cable and switch the T-Deck off. Hold the trackball pressed in, switch it on, plug the cable in and let go." : "Leave the cable in and " +
    (id === P4 ? "use the lower pair of buttons on the side with the Ethernet socket: hold BOOT, press Reset, then let go of BOOT." : "hold BOOT, press RST, then let go of BOOT.")) + " Its screen stays dark. That is normal."];
  function why(on, b) {
    if (help === "cable" && (b.cable.in || byAir() && B.radio.takes) || help === "net" && (b.have || B.online)) help = null;
    const o = B.others.map(x => (x.product || "something without a name") + " (" + [x.vid, x.pid].map(n => n.toString(16).toUpperCase().padStart(4, "0")).join(":") + ")").join(", ");
    const says = help && JSON.stringify([help, on, o]); hid($("bd-help"), !help); if (!help || says === helped) return; helped = says;
    const [head, list, note] = help === "cable" ? ["The tablet doesn\u2019t see the " + nameOf(on), tries(on), "On the tablet\u2019s USB port now: " + (o ? o + ", which isn\u2019t one of these radios." : "nothing.") + " This page changes by itself once the radio is seen."] :
      help === "net" ? ["The firmware isn\u2019t on the tablet yet", [], "Connect the tablet to Wi-Fi once. It downloads the firmware and keeps it."] : ["It didn\u2019t start", [], help];
    const h = $("bd-help"); txt(h.children[0], head); h.children[1].replaceChildren(...list.map(s => { const e = document.createElement("li"); e.textContent = s; return e; })); hid(h.children[1], !list.length); txt(h.children[2], note);
  }

  // --- What is kept, for a place without internet ---
  const date = s => { const d = new Date(s); return isNaN(d) ? "" : d.toLocaleDateString("en-NZ", { day: "numeric", month: "long" }); };
  const MB = n => (n / 1e6).toFixed(1), ver = h => h ? (/(\d+\.\d+)\s*$/.exec(h.name || "") || ["", h.name || ""])[1] : ""; let meantIt = false;
  function kept(run) {
    const g = B.get, all = $("bk-all"), left = B.boards.filter(x => x.bytes && !x.here), size = left.reduce((n, x) => n + x.bytes, 0), some = B.boards.some(x => x.have), full = B.boards.every(x => x.here);
    if (all.childElementCount !== B.boards.length) all.replaceChildren(...B.boards.map(() => make(`<div class="check"><span><b style="font-weight:600"></b><small></small></span><span class="val"></span></div>`)));
    B.boards.forEach((x, i) => { const e = all.children[i], h = x.have; txt(e.querySelector("b"), x.name); txt(e.querySelector("small"), h ? "Tropo " + ver(h) + ", " + date(h.date) : "Not here yet");
      txt(e.lastChild, x.here ? "Newest" : g.running && g.what === x.name ? "Downloading\u2026" : h && x.bytes && x.new ? ver(x.new) + " is out" : x.bytes ? MB(x.bytes) + " MB" : ""); });
    txt($("bk-how"), (g.running ? g.size ? "Downloading, " + MB(g.done) + " of " + MB(g.size) + " MB." : "Checking for new firmware\u2026" : full ? "All of it is here. You can install it without internet." :
      !some ? B.online ? "Download it once and you can install it without internet." : "Nothing is here yet. Connect to Wi-Fi once to download it." : left.length ? "New firmware is out. What is here installs without internet all the same." :
      "You can install what is here without internet.") + (g.error && !g.running ? " " + g.error + "." : ""));
    hid($("bk-bar"), !g.running || !g.size); $("bk-bar").firstChild.style.width = (g.size ? 100 * Math.min(1, g.done / g.size) : 0) + "%";
    const b = $("bk-get"), want = !g.running && (left.length > 0 || !some); txt(b, g.running ? "Stop" : want ? "Download" + (size ? " (" + MB(size) + " MB)" : "") : "Check for new firmware"); b.className = want && B.online ? "primary" : ""; b.disabled = run || !g.running && !B.online;
    if (document.activeElement !== $("bk-keep")) $("bk-keep").checked = B.keep;
    if (meantIt && !g.running) { meantIt = false; toast(g.error ? "Not all of it was downloaded" : full ? "All the firmware is on the tablet" : "Stopped"); }
  }
  const choose = id => { pick = id; here = true; try { localStorage.setItem("tab.board", pick); } catch (x) { /* no storage */ } };
  async function ask(body) { const j = await api("/api/tab/boards", body ? { body } : undefined); B = j; draw(); }
  function draw() {
    const j = B.job, run = !!(j && j.running), r = wired(), by = !r && B.radio, air = byAir(), over = run && /Bluetooth/.test(j.title), there = r ? r.board : null, on = meant(), b = B.boards.find(x => x.id === on), c = b.cable, p4 = on === P4;
    if (which.childElementCount !== B.boards.length) which.replaceChildren(...B.boards.map(b => { const e = make("<button type='button' role='radio'><b></b><small></small></button>"); e.dataset.b = b.id; e.firstChild.textContent = b.name;
      e.onclick = () => { if (e.dataset.no) return toast(e.dataset.no); choose(b.id); draw(); }; return e; }));
    const other = B.boards.some(x => x.cable.in);
    for (const e of which.children) { const x = B.boards.find(x => x.id === e.dataset.b), me = x.id === on; e.classList.toggle("on", me); e.setAttribute("aria-checked", me); e.classList.toggle("there", x.id === there); e.disabled = run;
      // (one that it can't be, by what is on the cable, says so when it is pressed)
      const no = me ? "" : there ? "The " + nameOf(there) + " is on the cable. Unplug it first." : other && !x.cable.in ? "What is on the cable isn\u2019t a " + x.name + "." : ""; if ((e.dataset.no || "") !== no) e.dataset.no = no; e.classList.toggle("no", !!no); e.setAttribute("aria-disabled", !!no);
      txt(e.lastChild, x.have ? "On the tablet" : x.bytes ? MB(x.bytes) + " MB" : ""); }
    txt($("bd-state"), run ? j.title : r ? nameOf(there) + " connected" : air ? nameOf(on) + " connected by Bluetooth" : !c.in ? by ? "No radio on the cable" : "No radio connected" : !c.allowed || p4 ? "Radio plugged in" : "Radio without Tropo");
    txt($("bd-how"), over ? "Keep the radio near the tablet, and switched on." : run ? "Leave the cable in." : r ? r.newest ? "Up to date (Tropo " + r.firmware + ")." : r.newest === false ? "It has Tropo " + r.firmware + ". An update is available." : "It has Tropo " + r.firmware + "." :
      air ? (by.newest ? "Up to date (Tropo " + by.firmware + ")." : by.newest === false ? "It has Tropo " + by.firmware + ". An update is available." : "It has Tropo " + by.firmware + ".") +
        (by.takes ? " No cable needed." : " It needs one more install by its cable. After that it updates by Bluetooth.") :
      !c.in ? "Plug it in with a USB-C cable that carries data" + (p4 ? ", by the socket farther from its headphone socket." : ", then choose which radio it is.") : !c.allowed ? "Android asks whether Tropo may use it. Tap OK. If you don\u2019t see the question, tap Install and it asks again." :
      p4 ? "It doesn't answer as Tropo. It has other firmware, or it is still starting." : "It has other firmware, or none. Choose which radio it is, then install.");
    const go_ = $("bd-go"), has = r || air && by.takes && by; txt(go_, has && has.newest ? "Install again" : has ? air ? "Update by Bluetooth" : "Update" : "Install on the " + nameOf(on)); go_.disabled = run; go_.className = has ? has.newest ? "" : "primary" : c.in ? "primary" : ""; if (run) help = null; why(on, b); kept(run);
    txt($("bd-new"), (!B.online && b.have && !b.here ? "You are offline, so it installs the one on the tablet: Tropo " + ver(b.have) + " of " + date(b.have.date) + "." : b.new ? "Newest: " + day(b.new.date) + (b.new.subject ? ", \u201c" + b.new.subject + "\u201d." : ".") : B.looking ? "Checking\u2026" : B.online ? "" : "Connect to the internet once to download it.") + (b.error ? " " + b.error + "." : ""));
    for (const e of sec.querySelectorAll("[data-for]")) hid(e, e.dataset.for !== (p4 ? "p4" : on === T3 ? "t3" : "s3"));
    txt($("bd-keeps"), on === T3 ? "its settings" : KEEPS); txt($("bd-eg"), p4 ? "LilyGO's own" : "Meshtastic"); txt($("mo-tbfw"), run ? "Installing\u2026" : B.radio && B.radio.newest === false ? "Update available" : "");
    const show = !!j && (run || Date.now() / 1000 - j.finished < 3600); hid($("bd-job"), !show); if (!show) return;
    txt($("bd-title"), run ? "Installing" : j.error ? "It didn't install" : "Done"); txt($("bd-step"), run ? j.step + (j.progress === null ? "" : ", " + Math.round(100 * j.progress) + " %") : j.error ? "" : j.result.runs ? "Now running Tropo " + j.result.version + "." : "Tropo " + j.result.version + " is installed.");
    hid($("bd-step"), !run && !!j.error); hid($("bd-bar"), !run || j.progress === null); $("bd-bar").firstChild.style.width = 100 * (j.progress || 0) + "%";
    const key = !run && !j.error && j.result.p4 ? "Reset" : "RST", end = run ? "" : j.error ? j.error : (j.result.older ? "This is the one that was kept on the tablet. A newer one is out. " : "") + (j.result.runs ? "" : (j.result.answers ? "It hasn't started yet. " : "") + "If its screen stays dark, " + (on === "T-DECK" ? "unplug it and switch it off and on." : "press " + key + "."));
    txt($("bd-end"), end); hid($("bd-end"), !end); $("bd-end").classList.toggle("warn", !!j.error); hid($("bd-any"), run || j.code !== "other"); txt($("bd-log"), j.log.join("\n"));
    if (was && was !== j.id + run && !run) toast(j.error ? "It didn't install" : "Installed"); was = j.id + run;
  }
  // (chosen with it: it stays the one that is meant while it is away to start again)
  const install = async more => { choose(meant()); try { await ask(Object.assign({ install: pick }, more)); scrollToEl($("bd-job")); } catch (e) { help = e.message; if (B) draw(); scrollToEl($("bd-help")); } look(); };
  // (it always does something: what it can't do now it says, and what to do about that)
  $("bd-go").onclick = () => { if (!B) return look(); const b = B.boards.find(x => x.id === meant()); help = !b.cable.in && !(byAir() && B.radio.takes) ? "cable" : !b.have && !B.online ? "net" : null; if (help) { helped = null; draw(); return scrollToEl($("bd-help")); }
    if (b.cable.in && !b.cable.allowed && window.TropoTab) window.TropoTab.askCable();          // (Android's question once more: it may have gone by unseen, or got a No)
    install(); }; $("bd-any").firstChild.onclick = () => install({ anyway: true });
  $("bk-get").onclick = async () => { const stop = B && B.get.running; try { await ask(stop ? { stop: true } : { fetch: true }); meantIt = true; } catch (e) { toast(e.message); } look(); };
  $("bk-keep").onchange = async e => { const on = e.target.checked; e.target.blur(); try { await ask({ keep: on }); } catch (x) { toast(x.message); } look(); };
  async function look() {
    clearTimeout(t); if (cur !== "s-tbfw" || document.hidden) return;
    try { const first = !asked; asked = true; await ask(first ? { look: true } : null); } catch (e) { txt($("bd-how"), e.message); }
    clearTimeout(t); t = setTimeout(look, B && (B.job && B.job.running || B.get.running) ? 500 : 2000);
  }
  const went = window.go; window.go = (id, quiet) => { went(id, quiet); help = null; here = false; if (id === "s-tbfw") look(); };
  document.addEventListener("visibilitychange", look);
})();
