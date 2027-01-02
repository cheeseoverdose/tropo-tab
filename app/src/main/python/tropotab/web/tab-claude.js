// tab-claude.js - More > Claude: Claude itself, in the tablet's web browser; and Claude let in to work this tablet for a while (claude.py has the door, and what may be done
// by it). In the app's own window: the switch, the code for the computer, what Claude may see, what it did, a line over every page for as long as it is in, and the
// questions, each of them in a box over whatever is open. In Claude's window, which is this same page in the computer's browser: what it is, what the tablet is being
// asked just now, and two things to do with the tablet's own screen: have it show a page, and look at it. In another device's window only whose business this is.
"use strict";
(() => {
  const APP = window.TropoTab || null, make = html => { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstChild; };
  const SPARK = '<path d="M10.500 4.500l1.900 5.100 5.100 1.900-5.100 1.900-1.900 5.100-1.900-5.100-5.100-1.900 5.100-1.900z"/><path d="M18 3.500l.8 2.200 2.200.8-2.200.8-.8 2.200-.8-2.200-2.200-.8 2.200-.8z"/>', CHEV = '<svg class="chev" viewBox="0 0 24 24"><path d="M9 6l6 6-6 6"/></svg>';
  const icon = `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">${SPARK}</svg>`, big = s => s.charAt(0).toUpperCase() + s.slice(1);
  const clock = t => new Date(t).toLocaleTimeString("en-NZ", { hour: "numeric", minute: "2-digit" }), until = left => clock(Date.now() + 1000 * left);
  let me = APP ? "app" : null, C = null, V = null, long = 60, t = null, shown = null;

  // --- Its page ------------------------------------------------------------------------------------------------------------------------------------------------

  document.querySelector('#s-more a[data-go="s-pi"]').before(make(`<a href="#" data-go="s-claude">${icon}<span class="grow">Claude<small>Ask it something, or let it work this tablet</small></span><span class="val" id="mo-claude"></span>${CHEV}</a>`));
  { const side = document.querySelector('#nav-more [data-s="s-pi"]'); if (side) { const b = side.cloneNode(true); b.dataset.s = "s-claude"; b.classList.remove("on"); b.lastChild.data = "Claude"; b.onclick = () => go("s-claude"); side.before(b); } }
  $("s-pi").before(make(`<section id="s-claude" data-tab="s-more" data-title="Claude">
    <div class="card" id="cw-app" hidden><h2>Ask Claude</h2><p class="note" style="margin-top:0">It opens in the tablet's web browser and needs internet. The first time, sign in there with your own account.</p>
      <button class="primary wide" id="cw-open" style="margin-top:12px">Open Claude</button></div>
    <div class="card" id="cw-card" hidden><h2>Let Claude work this tablet</h2>
      <div class="check first"><span>Let Claude in<small>It works Tropo from Chrome on your computer, and is out again when the time is up</small></span><input type="checkbox" id="cw-on"></div>
      <div class="seg three" id="cw-long"><button data-m="30">30 minutes</button><button data-m="60">1 hour</button><button data-m="180">3 hours</button></div>
      <div id="cw-in" hidden><p class="note" style="margin-bottom:2px">On your computer, open this in Chrome:</p><div class="tab-addr" id="cw-addr"></div>
        <p class="note" style="margin-bottom:0">and type this code:</p><div class="tab-code" id="cw-code"></div><p class="note" id="cw-here"></p>
        <div class="btns"><button id="cw-more"></button><button class="danger" id="cw-stop">Stop now</button></div></div>
      <details class="fold" id="cw-how" style="border-top:1px solid var(--line); padding-top:12px; margin-top:14px"><summary><span class="h">How to do it</span></summary>
        <ol class="steps"><li>Put the computer and this tablet on the same Wi-Fi.</li><li>The computer needs Chrome with the Claude extension. Sign in to that with the account you chat with.</li>
          <li>Turn on <b>Let Claude in</b>. Open the address in Chrome and type the code yourself.</li><li>In your chat with Claude, give it that address and say what you would like done. It doesn't need the code.</li></ol></details></div>
    <div class="card" id="cw-may" hidden><h2>What it may see and do</h2>
      <p class="note" style="margin-top:0">Claude sees Tropo's pages, and where you are on them. Turn on what else it may look at:</p>
      <div class="check first"><span>Messages, mail and voice memos</span><input type="checkbox" data-see="messages"></div>
      <div class="check"><span>Pictures</span><input type="checkbox" data-see="pictures"></div>
      <div class="check"><span>This tablet's screen<small>Whatever Tropo shows, your messages too. Never the web browser</small></span><input type="checkbox" data-see="screen"></div>
      <p class="note">Before it changes anything, the tablet asks you here. Sending on the radio, deleting, firmware, the camera and switching off are asked about <b>every time</b>. No answer in a minute means no.</p></div>
    <div class="card" id="cw-done" hidden><div class="hd"><h2>What Claude did</h2><button id="cw-clear">Clear</button></div><div id="cw-did"></div></div>
    <div class="card" id="cw-else" hidden><p class="note" style="margin:0">Claude is let in on the tablet itself, in More &gt; Claude there.</p></div></section>`));

  const set = async body => { try { V = (await api("/api/tab/claude", { body })); C = V.now; draw(); now(C); return true; } catch (e) { toast(e.message); look(); return false; } };
  $("cw-open").onclick = () => APP.claude();
  for (const b of $("cw-long").children) b.onclick = () => { long = Number(b.dataset.m); drawLong(); };
  const drawLong = () => { for (const b of $("cw-long").children) b.classList.toggle("on", Number(b.dataset.m) === long); };
  $("cw-on").onchange = async e => { const yes = e.target.checked; if (!await set({ on: yes ? long : 0 })) e.target.checked = !yes; };
  $("cw-stop").onclick = () => set({ on: 0 });
  $("cw-more").onclick = () => set({ on: long });
  for (const b of document.querySelectorAll("#cw-may [data-see]")) b.onchange = e => set({ sees: { [b.dataset.see]: e.target.checked } });
  $("cw-clear").onclick = async () => await ask("Clear the list of what Claude did?", "Clear") && set({ clear: true });

  const HOW = { all: "Allowed with the other changes", yes: "You allowed it", no: "You said no", none: "Nobody answered, so it wasn't done", never: "Not done: only the tablet itself can" };
  const LONG = { 30: "30 minutes more", 60: "An hour more", 180: "3 hours more" };
  function draw() {
    const mine = me === "app"; for (const id of ["cw-card", "cw-may", "cw-done"]) hid($(id), !mine); hid($("cw-app"), !APP || typeof APP.claude !== "function" || !APP.browser()); hid($("cw-else"), mine || me === null);
    if (!mine || !V) return;
    const on = !!V.now; $("cw-on").checked = on; hid($("cw-long"), on); hid($("cw-in"), !on); hid($("cw-how"), on && V.now.here); drawLong();
    if (on) {
      txt($("cw-addr"), V.addresses.join("  ") || "The tablet isn't on Wi-Fi"); txt($("cw-code"), V.code || ""); txt($("cw-more"), LONG[long]);
      txt($("cw-here"), (V.now.here ? "Claude's window is open. " : "Nobody has come in yet. ") + "It is out again at " + until(V.now.left) + "." + (V.changes ? " You have allowed its ordinary changes until then." : ""));
      cls($("cw-here"), "note" + (V.now.here ? " good" : ""));
    }
    for (const b of document.querySelectorAll("#cw-may [data-see]")) b.checked = V.sees[b.dataset.see] === true;
    hid($("cw-done"), !V.did.length); const key = JSON.stringify(V.did), list = $("cw-did"); if (list.dataset.k === key) return; list.dataset.k = key;
    list.replaceChildren(...V.did.map(d => { const r = make("<div class='tab-row cw-row'><span></span><span class='cw-t'></span></div>"), s = r.firstChild; s.textContent = big(d.words); const day = new Date(d.t * 1000);
      const page = /^Page: (s-[a-z]+)/.exec(d.what); for (const [what, tone] of [[page ? ($(page[1]) || { dataset: {} }).dataset.title || "" : d.what, ""], [HOW[d.how], d.how === "yes" || d.how === "all" ? "good" : d.how ? "warn" : ""]]) if (what) { const m = s.appendChild(document.createElement("small")); m.textContent = what; m.className = tone; }
      r.lastChild.textContent = (day.toDateString() === new Date().toDateString() ? "" : day.toLocaleDateString("en-NZ", { day: "numeric", month: "short" }) + ", ") + clock(day); return r; }));
  }
  async function look() {
    clearTimeout(t); try { V = await api("/api/tab/claude"); me = V.me; C = V.now; draw(); now(C); } catch (e) { /* the line at the top says so */ }
    if (cur === "s-claude" && !document.hidden) t = setTimeout(look, 2000); else if (me === null) t = setTimeout(look, 3000);
  }

  // --- On the tablet: the line over its pages, and what it is asked ----------------------------------------------------------------------------------------------

  const line = make(`<div class="portal" id="cw-line" hidden>${icon}<span></span><button class="danger">Stop</button></div>`); $("tab-low").before(line); line.lastChild.onclick = () => set({ on: 0 });
  const box = make(`<div id="cw-ask" hidden role="alertdialog" aria-modal="true" aria-labelledby="cw-q"><div class="ask-box"><div class="hd">${icon}<b>Claude asks</b><span id="cw-left"></span></div>
    <p id="cw-q"></p><img id="cw-pic" hidden alt="The picture that it is about"><div id="cw-what" hidden></div>
    <div class="btns"><button id="cw-no">Don't allow</button><button class="primary" id="cw-yes">Allow</button></div><button class="wide" id="cw-all" hidden>Allow all its ordinary changes until it is out</button>
    <p class="note" id="cw-rest"></p></div></div>`); document.body.append(box);
  let asked = null, ready = 0; const said = new Set();
  const buttons = [$("cw-no"), $("cw-yes"), $("cw-all")], answer = (yes, all) => () => { const id = asked; if (id === null || performance.now() < ready) return; said.add(id); asked = null; hid(box, true); set({ answer: id, yes, all }); };
  $("cw-no").onclick = answer(false); $("cw-yes").onclick = answer(true); $("cw-all").onclick = answer(true, true);
  function question(list) {
    const q = list.find(x => !said.has(x.id)); if (!q) { asked = null; hid(box, true); return; }          // (one that was just answered may still be in the list)
    if (asked !== q.id) {
      asked = q.id; txt($("cw-q"), "Claude wants to " + q.words + "."); hid($("cw-pic"), !q.picture); if (q.picture) $("cw-pic").src = q.picture; else $("cw-pic").removeAttribute("src");
      $("cw-what").replaceChildren(...q.what.flatMap(([k, v]) => { const a = document.createElement("div"), b = document.createElement("div"); a.textContent = k; b.textContent = v; return [a, b]; })); hid($("cw-what"), !q.what.length);
      hid($("cw-all"), !q.all); hid(box, false); box.querySelector(".ask-box").scrollTop = 0;
      // (it comes up by itself: a finger that was on its way to something else doesn't answer it)
      ready = performance.now() + 800; for (const b of buttons) b.disabled = true; setTimeout(() => { for (const b of buttons) b.disabled = false; }, 800);
      if (window.tropoSound) tropoSound.play("message", tropoSound.NEWS);
    }
    txt($("cw-left"), q.left + " s"); txt($("cw-rest"), (list.length > 1 ? list.length - 1 + " more after this. " : "") + "No answer means no.");
  }

  // --- In Claude's window ----------------------------------------------------------------------------------------------------------------------------------------

  let theirs = null;
  function window_() {
    document.title = "Claude's window - Tropo Tab"; document.documentElement.classList.add("cw-window");
    theirs = make(`<div class="portal" id="cw-win"><div><b>Claude's window.</b> <span id="cw-says"></span></div><div class="btns"><button id="cw-show">Show this page on the tablet</button><button id="cw-see">See the tablet's screen</button></div></div>`);
    $("tab-low").before(theirs); document.body.append(make(`<div id="cw-screen" hidden role="dialog" aria-modal="true" aria-label="The tablet's screen"><div class="cs-in"><img alt="The tablet's screen" hidden><p></p></div><button id="cs-x">Close</button></div>`));
    const over = $("cw-screen"), [img, why] = over.firstChild.children; let run = 0;
    async function film(n) {
      while (n === run && !over.hidden) {
        try { const r = await fetch("/tab/claude/screen.jpg", { cache: "no-store" }); if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || "The tablet didn't answer"); const was = img.src; img.src = URL.createObjectURL(await r.blob()); if (was) URL.revokeObjectURL(was); hid(img, false); hid(why, true); }
        catch (e) { hid(img, true); txt(why, e.message); hid(why, false); }
        await new Promise(r => setTimeout(r, 1200));
      }
    }
    // Shut out, this window hears nothing more of it, so it asks by itself
    setInterval(async () => { try { const r = await fetch("/api/tab/claude", { cache: "no-store", signal: AbortSignal.timeout(4000) }); now(r.ok ? (await r.json()).now : null); } catch (e) { now(null); } }, 3000);
    $("cw-see").onclick = () => { hid(over, false); film(++run); }; $("cs-x").onclick = () => { hid(over, true); run++; };
    $("cw-show").onclick = async () => {
      const at = cur === "s-gps" && gmap ? gmap.view : null, is = k => { try { return localStorage.getItem("tmap." + k) === "1"; } catch (e) { return false; } };
      try { await api("/api/tab/claude/show", { body: { page: cur, view: at && { x: at.x, y: at.y, r: at.r }, layer: at ? is("aerial") ? "aerial" : is("sea") ? is("dark") ? "dark" : "sea" : "topo" : null } }); toast("The tablet shows it"); } catch (e) { toast(e.message); }
    };
  }

  // --- From the page's own status, each second ---------------------------------------------------------------------------------------------------------------------

  function now(c) {
    C = c; txt($("mo-claude"), c ? "In until " + until(c.left) : "");
    if (me === "claude") {
      if (!theirs) window_();
      const q = c && c.asks[0]; txt($("cw-says"), !c ? "It is out now. To let it in again: More > Claude on the tablet, then load this page again and type the new code." : q ? "The tablet is asking: " + q.words + ". " + q.left + " s left." : "The tablet asks before anything is changed. It is out at " + until(c.left) + "."); theirs.classList.toggle("cw-wait", !!q);
      return;
    }
    if (me !== "app") return;
    hid(line, !c); if (c) txt(line.children[1], (c.here ? "Claude is working this tablet, until " : "Claude is let in, until ") + until(c.left) + ".");
    question(c ? c.asks : []);
    // A page that it has this tablet show: gone to once
    const s = c && c.show; if (shown === null) shown = s ? s.n : 0; else if (s && s.n !== shown) {
      shown = s.n; go(s.page); if (s.page === "s-gps" && s.view && gpsMap()) { const P = { sea: "SEA", dark: "SEA", aerial: "AERIAL" }[s.layer]; if (s.layer && (!P || TropoMap.lib[P].info)) gmap.pickLayer(s.layer); gmap.center(s.view.x, s.view.y, s.view.r); }
      toast("Claude opened this page");
    }
  }
  const drawn = window.drawPi; window.drawPi = p => { drawn(p); if (p.tab && p.tab.claude !== undefined) now(p.tab.claude); };
  const went = window.go; window.go = (id, quiet) => { went(id, quiet); if (id === "s-claude") look(); };
  document.addEventListener("visibilitychange", () => { if (cur === "s-claude" && !document.hidden) look(); });
  window.tropoClaude = { look, state: () => ({ me, C, V, asked }) };
  look();
})();
