// tab-boards.js - More > T-Beam and T-Deck firmware: Tropo put on a LilyGO radio that is on the tablet's cable, its first or a newer one (boards.py does it).
// Which radio it is comes from the radio itself while Tropo runs on it; else it is picked, and the chip has to agree. It comes after the page's script,
// tab.js and tab-unit.js.
"use strict";
(() => {
  const make = html => { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstChild; };
  const LILYGO = "T-Beam and T-Deck firmware";
  const row = make(`<a href="#" data-go="s-tbfw"><svg class="ic" viewBox="0 0 24 24"><rect x="7" y="9" width="10" height="12" rx="2"/><path d="M12 9V4M12 12v5M9.500 14.500L12 17l2.500-2.500"/></svg><span class="grow">${LILYGO}</span><span class="val" id="mo-tbfw"></span><svg class="chev" viewBox="0 0 24 24"><path d="M9 6l6 6-6 6"/></svg></a>`);
  const fw = document.querySelector('#s-more a[data-go="s-fw"]'), side = document.querySelector('#nav-more [data-s="s-fw"]'); fw.after(row);
  if (side) { const b = side.cloneNode(true); b.dataset.s = "s-tbfw"; b.removeAttribute("id"); b.className = ""; for (const n of [...b.childNodes]) if (n.nodeType === 3) n.remove(); for (const e of b.querySelectorAll("span")) e.remove(); b.append(LILYGO); b.onclick = () => go("s-tbfw"); side.after(b); }
  const sec = make(`<section id="s-tbfw" data-tab="s-more" data-title="${LILYGO}">
    <div class="card"><h2>Tropo on a T-Beam or a T-Deck</h2>
      <div class="big" id="bd-state" style="font-size:20px">–</div><p class="note" id="bd-how"></p>
      <div class="tab-units" id="bd-which" role="radiogroup" aria-label="Which radio it is" style="margin-top:12px"></div>
      <div class="btns"><button class="primary" id="bd-go">Install</button><button id="bd-look">Check for a newer one</button></div>
      <p class="note" id="bd-new"></p></div>
    <div class="card" id="bd-job" hidden><h2 id="bd-title"></h2><div id="bd-step" style="font-weight:600"></div><div class="bar" id="bd-bar" style="margin-top:8px; max-width:none"><i></i></div>
      <p class="note" id="bd-end" hidden></p><div class="btns" id="bd-any" hidden><button class="danger">It is one: install it anyway</button></div><details style="margin-top:12px"><summary>What it did</summary><p class="note" id="bd-log" style="white-space:pre-line"></p></details></div>
    <div class="card"><h2>Good to know</h2>
      <p class="note" style="margin-top:0">Put the aerial on before the radio starts: sending without one can damage it.</p>
      <p class="note">With Tropo on it already, its callsign, settings, tracks and messages stay. Other firmware, such as Meshtastic, is wiped with all that it kept.</p>
      <p class="note">It takes a minute or two. If the cable comes out in the middle of it, nothing is broken: plug it in and install again.</p>
      <p class="note">If the radio doesn't react: hold its BOOT button down (on a T-Deck: the trackball), press RST, let go of BOOT, and install. After that press RST once more if its screen stays dark.</p></div></section>`);
  $("s-fw").after(sec);
  // The way there from the radio's own page, which says what runs on it
  const own = make(`<div class="card" id="bd-own"><h2>Its firmware</h2><p class="note" style="margin-top:0"></p><div class="btns"><button>Newest firmware</button></div></div>`);
  $("s-lily").append(own); own.querySelector("button").onclick = () => go("s-tbfw");
  const drawn = window.drawKind; window.drawKind = j => { drawn(j); const r = ((j.bridge || {}).gps || {}).radio, mine = !!r && r.lily && /^T-(BEAM|DECK)/.test(r.board); hid(own, !mine); if (mine) txt(own.children[1], "Tropo " + (r.firmware || "")); };
  let B = null, pick = null, t = null, asked = false, was = null;
  const which = $("bd-which"), day = s => { const d = new Date(s); return isNaN(d) ? "" : d.toLocaleDateString("en-NZ", { day: "numeric", month: "long", hour: "numeric", minute: "2-digit" }); };
  const nameOf = id => ((B && B.boards.find(b => b.id === id)) || {}).name || "radio";
  try { pick = localStorage.getItem("tab.board"); } catch (e) { /* no storage */ }

  async function ask(body) { const j = await api("/api/tab/boards", body ? { body } : undefined); B = j; draw(); }
  function draw() {
    const j = B.job, run = !!(j && j.running), r = B.radio, there = r ? r.board : null, on = there || pick || "T-BEAM-SUPREME";
    if (which.childElementCount !== B.boards.length) which.replaceChildren(...B.boards.map(b => { const e = make("<button type='button' role='radio'><b></b><small></small></button>"); e.dataset.b = b.id; e.firstChild.textContent = b.name;
      e.onclick = () => { pick = b.id; try { localStorage.setItem("tab.board", pick); } catch (x) { /* no storage */ } draw(); }; return e; }));
    for (const e of which.children) { const b = B.boards.find(x => x.id === e.dataset.b), me = e.dataset.b === on; e.classList.toggle("on", me); e.setAttribute("aria-checked", me); e.classList.toggle("there", e.dataset.b === there); e.disabled = run || (!!there && !me);
      txt(e.lastChild, b.bytes ? (b.bytes / 1e6).toFixed(1) + " MB" + (b.here ? ", on the tablet" : "") : ""); }
    txt($("bd-state"), run ? j.title : r ? "The " + nameOf(there) + " is on the cable" : !B.cable.in ? "No radio on the cable" : !B.cable.allowed ? "A radio is on the cable" : "A LilyGO board is on the cable");
    txt($("bd-how"), run ? "Leave the cable in." : r ? r.newest ? "It has the newest Tropo (" + r.firmware + ")." : r.newest === false ? "It runs Tropo " + r.firmware + ". There is a newer one." : "It runs Tropo " + r.firmware + "." :
      !B.cable.in ? "Plug it into the tablet with a USB-C cable that carries data, and pick which one it is." : !B.cable.allowed ? "Android asks whether Tropo Tab may use it: tap OK." : "Tropo doesn't answer from it: it has other firmware on it, or none. Pick which one it is, and put Tropo on it.");
    const go_ = $("bd-go"); txt(go_, r && r.newest ? "Install it again" : r ? "Install the newest" : "Put Tropo on the " + nameOf(on)); go_.disabled = run || !B.cable.in || (!B.new && !B.online); go_.className = r && r.newest ? "" : "primary"; $("bd-look").disabled = run || B.looking;
    txt($("bd-new"), (B.new ? "Newest: " + day(B.new.date) + (B.new.subject ? ", \u201c" + B.new.subject + "\u201d." : ".") : B.looking ? "Looking for the newest one\u2026" : B.online ? "" : "The tablet has none yet: connect it to the internet once.") + (B.error ? " " + B.error + "." : ""));
    txt($("mo-tbfw"), run ? "Installing\u2026" : r && r.newest === false ? "Newer one" : "");
    const show = !!j && (run || Date.now() / 1000 - j.finished < 3600); hid($("bd-job"), !show); if (!show) return;
    txt($("bd-title"), run ? "Installing" : j.error ? "It didn't go in" : "Done"); txt($("bd-step"), run ? j.step + (j.progress === null ? "" : ", " + Math.round(100 * j.progress) + " %") : j.error ? "" : j.result.runs ? "It runs Tropo " + j.result.version + " now." : "Tropo " + j.result.version + " is on it.");
    hid($("bd-step"), !run && !!j.error); hid($("bd-bar"), !run || j.progress === null); $("bd-bar").firstChild.style.width = 100 * (j.progress || 0) + "%";
    const end = run ? "" : j.error ? j.error : j.result.runs ? "" : j.result.answers ? "It hasn't answered yet. If its screen stays dark, press RST on it." : "If its screen stays dark, press RST on it.";
    txt($("bd-end"), end); hid($("bd-end"), !end); $("bd-end").classList.toggle("warn", !!j.error); hid($("bd-any"), run || j.code !== "other"); txt($("bd-log"), j.log.join("\n"));
    if (was && was !== j.id + run && !run) toast(j.error ? "It didn't go in" : "Tropo is on it"); was = j.id + run;
  }
  const install = async more => { try { await ask(Object.assign({ install: B.radio ? B.radio.board : pick || "T-BEAM-SUPREME" }, more)); scrollToEl($("bd-job")); } catch (e) { toast(e.message); } look(); };
  $("bd-go").onclick = () => install(); $("bd-any").firstChild.onclick = () => install({ anyway: true });
  $("bd-look").onclick = async () => { try { await ask({ look: true }); } catch (e) { toast(e.message); } look(); };
  async function look() {
    clearTimeout(t); if (cur !== "s-tbfw" || document.hidden) return;
    try { const first = !asked; asked = true; await ask(first ? { look: true } : null); } catch (e) { txt($("bd-how"), e.message); }
    clearTimeout(t); t = setTimeout(look, B && B.job && B.job.running ? 500 : 2000);
  }
  const went = window.go; window.go = (id, quiet) => { went(id, quiet); if (id === "s-tbfw") look(); };
  document.addEventListener("visibilitychange", look);
})();
