// tab-sound.js - what comes of a tap and what comes by itself, heard: whether something worked, a message, a radio or the GPS that comes or goes, a picture taken, a
// warning that is up until it is closed; and More > Sounds, where they are turned off or down and can be listened to. What a tap itself sounds like is
// sound.js's; how a sound leaves the tablet, and what keeps it out of a radio, is the app's (Sfx.java). It comes last of all, for it listens to what the
// others say: the short lines at the bottom (toast), what is asked for and answered (api), what opens and closes, and the page's own status each second.
"use strict";
(() => {
  const P = window.tropoSound, { NEWS, WARNING, ASKED } = P, make = html => { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstChild; };

  // --- When nothing may be heard ---
  // While a sound is on its way into a radio (and while it is told to hold PTT), and while a memo is recorded; while a camera looks at the stars only what the star
  // fix says itself. (The app sees to the first by itself too)
  const sending = () => { const s = typeof S !== "undefined" && S && S.sender || {}; return ["preparing", "countdown", "sending"].includes(s.state) && s.via !== "radio"; };
  P.hushed = kind => sending() || !!$("tab-rec") && $("tab-rec").classList.contains("on") || kind !== ASKED && !!(window.tropoStar && window.tropoStar.busy);

  // --- One after the other ---
  // Not all at once, and the same one not twice for one thing that is told in two ways. What would have to wait for more than two seconds is no news any more. With the
  // screen off only what somebody wrote or sent is heard
  const MAIL = new Set(["message", "chat", "mail", "memo", "picture"]), LONG = { ready: 550, message: 600, chat: 650, mail: 650, memo: 700, picture: 450, connect: 500, disconnect: 450, fix: 700, nofix: 700, eased: 500 };
  const told = {}; let free = 0;
  function say(name) {
    if (document.hidden && !MAIL.has(name)) return;
    const t = performance.now(); if (t - (told[name] === undefined ? -1e9 : told[name]) < (MAIL.has(name) ? 4000 : 900)) return;
    const wait = Math.max(0, free - t); if (wait > 2000) return;
    told[name] = t; free = t + wait + (LONG[name] || 180); if (wait) setTimeout(() => P.play(name, NEWS), wait); else P.play(name, NEWS);
  }

  // --- What the short lines at the bottom say ---
  // Bad news, good news, something that is gone, sent or ready, or only that something goes on (tests/test_sound.py has every one of them that there is)
  let failed = "";
  const BAD = /\b(didn't|can't|cannot|couldn't|isn't|wasn't|aren't|won't|doesn't|failed|not allowed|nothing|none of|no such)\b|^(no|not|type|enter|there is no|a latitude|a wi-fi name|the code is|the radio tracks|the pi keeps|that point|this tablet has no|this tablet didn't)\b|\bfirst$/i;
  function sort(msg) {
    if (msg === failed) return "error";
    if (/^Something new/.test(msg)) return null;                                     // (the message has its own)
    if (/^Picture received/.test(msg)) return "picture";
    if (/^(Deleted|Removed|Taken off|It's gone)/.test(msg)) return "delete";
    if (/^(Nothing new|Updated, in part|The map on the \w+ has no dark)/.test(msg)) return "info";
    if (BAD.test(msg)) return "error";
    if (/^(Sending|On its way|It goes at|Checking in|Left in your mailbox)/.test(msg)) return "sent";
    if (/(loaded|installed|updated)$/i.test(msg)) return "ready";
    if (/…$|^(Reading|Stopping|Bridge:|The Wi-Fi is starting|Setting|Hold the)/.test(msg)) return "info";
    return "done";
  }
  const toast_ = window.toast; window.toast = msg => { toast_(msg); const s = sort(String(msg)); if (s) say(s); };

  // --- What was asked for, and what came of it ---
  // What is sent, taken, marked or deleted says so when it has worked, or that it hasn't
  const SENT = /^\/api\/(send|chat|packet\/(aprs|mail|line|aprs\/msg\/[^/]+\/again)|mail\/(draft\/send|checkin|home\/now)|memos\/rec\/[^/]+\/(packet|fm)|camera\/[^/]+\/send|aprs\/beacon|(dmr|tlink)\/(send|file|test|msg\/[^/]+\/again))$/;
  function deed(how, path, body) {
    const p = path.split("?")[0], b = body || {};
    return how === "DELETE" || p === "/api/gps/delete" || p === "/api/tab/screen" && b.delete || p === "/api/tab/star" && b.op === "delete" ? "delete" : how !== "POST" ? null : SENT.test(p) ? "sent" : p === "/api/camera/take" ? "shutter" : p === "/api/places" ? "pin" : /^\/api\/cpedit\/(channel|zone|contact|group|scan|setting)/.test(p) ? "done" : null;
  }
  // What an answer has that wasn't there before: a message in a conversation that is open, one of ours that has arrived
  const had = {};
  function fresh(where, list, mine, state, comes) {
    const was = had[where], now = had[where] = {}; for (const m of list) now[m.id] = state(m) || "";
    if (!was) return;
    for (const m of list) {
      const a = was[m.id], b = now[m.id]; if (a === b) continue;
      if (!mine(m)) { if (a === undefined) say(comes); } else if (/^(delivered|acked|received)$/.test(b)) say("ack"); else if (a !== undefined && /^(failed|rejected|unknown)$/.test(b)) say("error");
    }
  }
  let update = null, gale = 0;
  function came(path, j) {
    const p = path.split("?")[0];
    if (p === "/api/chat" && j.posts) fresh("chat", j.posts, m => m.mine, () => "", "chat");
    else if (/^\/api\/packet\/aprs\/[^/]+$/.test(p) && j.messages) fresh(p, j.messages, m => m.dir === "out", m => m.state, "message");
    else if (/^\/api\/(dmr|tlink)$/.test(p) && Array.isArray(j.messages)) fresh(p, j.messages, m => m.dir === "out", m => m.state, "message");
    else if (p === "/api/tab/weather/kestrel" && j.judge) {                          // (a gale that the Kestrel sees coming: once, and not again within three hours)
      if (/^(storm|wind)$/.test(j.judge.way || "") && Date.now() - gale > 10800000) { gale = Date.now(); if (!document.hidden) P.play("warn", WARNING); }
    } else if (p === "/api/tab/update" || p === "/api/tab") {
      const g = j.update && j.update.get || {}; if (update && update.running && !g.running) say(g.error ? "error" : "ready"); update = g;
    }
  }
  const api_ = window.api;
  window.api = async (path, opts = {}) => {
    const how = opts.method || (opts.body ? "POST" : "GET"), is = how === "GET" ? null : deed(how, path, opts.body);
    try {
      const j = await api_(path, opts); if (is) say(is); came(path, j);
      if (path === "/api/tab/update" && opts.body && opts.body.op === "look") say(j.update && j.update.newer ? "info" : "done");
      return j;
    } catch (e) { failed = e.message; if (is) say("error"); throw e; }
  };
  if (window.tabWeather) window.tabWeather.api = window.api;
  // (what goes up with a bar to show for it goes another way)
  const goes = XMLHttpRequest.prototype.open;
  XMLHttpRequest.prototype.open = function (how, url) {
    const is = deed(String(how).toUpperCase(), String(url));
    if (is) { this.addEventListener("load", () => say(this.status === 200 ? is : "error")); this.addEventListener("error", () => say("error")); }
    return goes.apply(this, arguments);
  };

  // --- What opens over the page, and closes ---
  const watch = (el, is, does) => { if (!el) return; let was = is(el); new MutationObserver(() => { const now = is(el); if (now !== was) { was = now; does(now); } }).observe(el, { attributes: true, attributeFilter: ["hidden", "class"] }); };
  const lid = open => { if (!document.hidden) P.play(open ? "open" : "close"); }, shown = el => !el.hidden;
  for (const id of ["ask", "place", "cap", "cap-view", "star-big"]) watch($(id), shown, lid);
  watch($("view"), el => el.classList.contains("on"), lid);
  watch($("tab-cable"), shown, open => open && say("info"));
  watch($("tab-rec"), el => el.classList.contains("on"), on => !on && setTimeout(() => say("recstop"), 60));           // (its beginning would be on the memo)
  watch($("cap-b"), el => el.classList.contains("on"), on => say(on ? "rec" : "recstop"));
  if (window.tropoTab.pictured) { const was = window.tropoTab.pictured; window.tropoTab.pictured = (name, error) => { if (name) say("shutter"); was(name, error); }; }

  // The tablet's own Back and Home: a script presses what they stand for, so they say it themselves
  for (const [k, name, high] of [["back", "back", 1], ["home", "nav", 0.75]]) { const was = window.tropoTab[k]; window.tropoTab[k] = (...a) => { const did = was(...a); if (did !== false) P.play(name, P.TOUCH, high); return did; }; }

  // --- From the page's own status, each second ---
  const LIVE = ["connected", "copying", "up to date"];
  // A thing that is there or isn't: told once it has been so for so many seconds. What it was as the page opened isn't told, but for what comes then
  const there = {};
  function stands(what, is, coming, going, comes, goes) {
    const t = performance.now(), a = there[what] || (there[what] = { was: is, since: t, now: is }); if (a.now !== is) { a.now = is; a.since = t; }
    if (a.now !== a.was && t - a.since >= 1000 * (is ? coming : going)) { a.was = is; say(is ? comes : goes); }
  }
  const after = (name, f) => { const was = window[name]; if (was) window[name] = (...a) => { was(...a); f(...a); }; };
  after("drawGpsLink", L => {
    stands("radio", LIVE.includes(L.state), 0, 4, "connect", "disconnect");
    const i = L.info || {}; stands("fix", !!i.fix && (i.flags || []).includes("fix") && (!!L.from || LIVE.includes(L.state)), 0, 45, "fix", "nofix");
  });
  after("drawWx", b => stands("kestrel", b.service === "active" && b.state === "connected", 0, 30, "connect", "disconnect"));
  let unread = null;
  after("drawPkBadge", u => {
    const n = { message: (u.aprs || 0) + (u.mailbox || 0) + (u.dmr || 0) + (u.tlink || 0), chat: u.chat || 0, mail: u.email || 0, memo: u.memos || 0 };
    if (unread) for (const k in n) if (n[k] > unread[k]) say(k); unread = n;
  });
  let sent = null, job = null;
  after("drawTx", s => { if (sent !== null && s.finished && s.finished !== sent) { if (s.state === "done") setTimeout(() => say("ready"), 700); else if (s.state === "error") say("error"); } sent = s.finished || 0; });
  after("drawRadioJob", r => { const j = r && r.job, id = j && j.finished ? j.id : 0; if (job !== null && id && id !== job && Date.now() / 1000 - j.finished < 20) say(j.error ? "error" : "ready"); if (id || job === null) job = id; });

  // --- The sun's storm: a freight lift's buzzer, four times, as its warning comes up, and again each minute until that is closed. A tablet that nobody looks at waits with it, and so does one
  // that is sending for a radio ---
  const storm = $("storm"), AGAIN = 60000; let rung = -AGAIN, bell = null;
  function ring() { clearTimeout(bell); if (storm.hidden) return; const heard = !document.hidden && P.play("storm", WARNING); if (heard) rung = performance.now(); bell = setTimeout(ring, heard ? AGAIN : 5000); }
  watch(storm, shown, open => { if (open) ring(); else { clearTimeout(bell); say("eased"); } });
  document.addEventListener("visibilitychange", () => { if (!document.hidden && storm && !storm.hidden && performance.now() - rung > 20000) ring(); });

  // --- More > Sounds ---
  if (!P.on) return;
  const LIST = [
    ["Taps", [["tap", "Button"], ["press", "Main button"], ["nav", "Page on the bar", "Each page has its own note"], ["back", "Back"], ["tab", "Tab"], ["on", "Switch turned on"], ["off", "Switch turned off"], ["tick", "Slider"],
      ["open", "Something opens"], ["close", "Something closes"], ["deny", "Button that can't be used now"], ["locate", "My position on a map"]]],
    ["What came of it", [["done", "It worked"], ["error", "It didn't work"], ["info", "It has started, or needs you"], ["ready", "A long job is finished"], ["sent", "Sent"], ["ack", "The other radio has it"], ["delete", "Deleted"],
      ["pin", "Point saved"], ["shutter", "Photo or screenshot taken"], ["rec", "Recording starts"], ["recstop", "Recording ends"]]],
    ["Messages", [["message", "Message by radio"], ["chat", "Tropo Chat"], ["mail", "Email"], ["memo", "Voice memo"], ["picture", "Picture"]]],
    ["Radio, Kestrel and GPS", [["connect", "Connected"], ["disconnect", "Disconnected"], ["fix", "GPS has found you"], ["nofix", "GPS has lost you"]]],
    ["Warnings", [["storm", "Solar storm", "Each minute until you close the warning"], ["warn", "Gale on the Kestrel, or unplug the radio's cable"], ["eased", "Solar storm warning closed"]]],
    ["Star fix", [["star1", "Turn it a quarter turn"], ["star2", "Turn it half-way round"], ["star3", "Put the book under it"], ["starlow", "Leave it where it is"], ["startaken", "Photo taken"], ["stardone", "Finished"]]],
    ["Tropo", [["start", "The tablet has started"]]]];
  const ICON = `<path d="M4 9.500v5h3.500L12 18.500v-13L7.500 9.500z"/><path d="M15.500 9a4.200 4.200 0 0 1 0 6M18 6.500a7.800 7.800 0 0 1 0 11"/>`, by = document.querySelector('#s-more a[data-go="s-wxset"]');
  by.before(make(`<a href="#" data-go="s-sounds"><svg class="ic" viewBox="0 0 24 24">${ICON}</svg><span class="grow">Sounds<small>Taps, messages and warnings</small></span><span class="val" id="mo-sounds"></span><svg class="chev" viewBox="0 0 24 24"><path d="M9 6l6 6-6 6"/></svg></a>`));
  { const side = document.querySelector('#nav-more [data-s="s-wxset"]'); if (side) { const b = side.cloneNode(true); b.dataset.s = "s-sounds"; b.classList.remove("on"); b.lastChild.data = "Sounds"; b.querySelector("svg").innerHTML = ICON; b.onclick = () => go("s-sounds"); side.before(b); } }
  $("s-wxset").before(make(`<section id="s-sounds" data-tab="s-more" data-title="Sounds">
    <div class="card"><div class="check first"><span>Taps<small>Buttons, tabs, switches and sliders</small></span><input type="checkbox" id="so-touch"></div>
      <div class="check"><span>Messages and results<small>New messages, whether something worked, and radios and GPS coming and going</small></span><input type="checkbox" id="so-news"></div>
      <div class="check"><span>Warnings<small>A solar storm that could disrupt GPS, and a gale on the Kestrel</small></span><input type="checkbox" id="so-warn"></div>
      <label class="field" style="margin:14px 0 0"><span>Volume of taps, messages and results</span><input type="range" id="so-level" min="0" max="100" step="5"></label>
      <p class="note" id="so-note"></p></div>
    <div class="card"><h2>Kept off the air</h2><p class="note" style="margin-top:0">While a radio's audio cable is in the headset jack, taps are silent. Everything else then comes from the tablet's own speaker, never through the cable.</p>
      <p class="note">Nothing sounds while audio is sent through that cable, or while you record a memo.</p></div>
    <div class="card"><h2>Listen</h2><div id="so-list"></div></div></section>`));
  $("so-list").append(...LIST.flatMap(([name, all], i) => [make(`<h3 class="sub"${i ? "" : " style='margin-top:0'"}>${name}</h3>`), (() => { const l = make("<div class='list so-two'></div>"); l.append(...all.map(([k, says, more]) => {
    const b = make("<button type='button' data-sound=''><span><b></b><small></small></span><svg class='ic' viewBox='0 0 24 24' aria-hidden='true'><path class='fill' d='M8 5.500v13l10.500-6.500z'/></svg></button>"); b.dataset.k = k; b.querySelector("b").textContent = says; if (more) b.querySelector("small").textContent = more; else b.querySelector("small").remove();
    b.onclick = () => P.play(k, ASKED); return b; })); return l; })()]));
  let held = 0, was = "", owner = false;
  const now = () => ({ snd_touch: $("so-touch").checked, snd_news: $("so-news").checked, snd_warn: $("so-warn").checked, snd_level: Number($("so-level").value) });
  function tell(s) { const k = [s.snd_touch, s.snd_news, s.snd_warn, s.snd_level]; if (was !== k.join()) { was = k.join(); window.TropoTab.sounds(...k); } txt($("mo-sounds"), !s.snd_touch && !s.snd_news ? s.snd_warn ? "Only warnings" : "Off" : ""); }
  async function keep(what, el) { held = performance.now(); tell(now()); try { await api("/api/tab/set", { body: what }); } catch (e) { held = 0; toast(e.message); if (el) el.checked = !el.checked; tell(now()); } }
  for (const [id, k, one] of [["so-touch", "snd_touch", null], ["so-news", "snd_news", "done"], ["so-warn", "snd_warn", null]]) $(id).onchange = e => { keep({ [k]: e.target.checked }, e.target); if (one && e.target.checked) setTimeout(() => P.play(one, NEWS), 250); };
  $("so-level").oninput = () => { held = performance.now(); tell(now()); };
  $("so-level").onchange = () => { keep({ snd_level: now().snd_level }); P.play("done", ASKED); };
  // (the tablet's own volumes, where Tropo has the tablet: how loud each is now)
  for (const [id, k, kind] of [["os-media", "done", ASKED], ["os-warnings", "warn", WARNING]]) if ($(id)) $(id).addEventListener("change", e => { if (e.isTrusted) setTimeout(() => P.play(k, kind), 600); });
  window.tropoSounds = {
    sort, LIST, say,
    tab(j) {
      const s = j.set; if (s.snd_level === undefined || performance.now() - held < 3000) return; owner = !!(j.own && j.own.has);
      $("so-touch").checked = s.snd_touch; $("so-news").checked = s.snd_news; $("so-warn").checked = s.snd_warn; $("so-level").value = s.snd_level; tell(s);
      txt($("so-note"), "The tablet's volume buttons change it too. Warnings have a volume of their own: " + (owner ? "it is in More > Screen and sound." : "it is the tablet's alarm volume."));
    },
  };
})();
