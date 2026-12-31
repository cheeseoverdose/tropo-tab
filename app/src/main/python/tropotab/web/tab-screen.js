// tab-screen.js - at the top of every page, in the app's own window: a picture of the screen, or a film of it, next to each other. While a film is being taken the button is its
// clock, and a tap ends it. What was taken stays in Tropo (screen.py), to be looked at, saved to Downloads or deleted. Making them is Recorder.java's; Android asks each time
// whether the screen may be recorded, and a film goes on whatever is on the screen: the web browser and the 3D map too.
"use strict";
(() => {
  const APP = window.TropoTab; if (!APP || typeof APP.record !== "function") return;
  const make = html => { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstChild; };
  const CAMERA = '<rect x="3" y="5" width="18" height="12.500" rx="2"/><path d="M8.500 21h7"/><circle cx="12" cy="11.200" r="2.600"/>', FILM = '<circle cx="12" cy="12" r="8.500"/><circle class="fill" cx="12" cy="12" r="4"/>', PICTURE = '<path d="M4 8V5.500A1.500 1.500 0 0 1 5.500 4H8M16 4h2.500A1.500 1.500 0 0 1 20 5.500V8M20 16v2.500a1.500 1.500 0 0 1-1.500 1.500H16M8 20H5.500A1.500 1.500 0 0 1 4 18.500V16"/><circle cx="12" cy="12" r="3.200"/>';
  const icon = d => `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">${d}</svg>`, wait = ms => new Promise(r => setTimeout(r, ms));
  const b = make(`<button id="cap-b" aria-label="Screenshot or screen recording">${icon(CAMERA)}<span hidden></span></button>`), sheet = make(`<div id="cap" hidden role="dialog" aria-modal="true" aria-label="Screenshot or screen recording"><div class="cap-box">
    <div class="cap-two"><button id="cap-shot">${icon(PICTURE)}Screenshot</button><button id="cap-film">${icon(FILM)}Record the screen</button></div>
    <div class="check"><span>Record your voice too<small>With the tablet's microphone</small></span><input type="checkbox" id="cap-voice"></div>
    <div class="cap-list rows" id="cap-list"></div><button id="cap-x">Close</button></div></div>`), viewer = make(`<div id="cap-view" hidden role="dialog" aria-modal="true" aria-label="Screenshot or recording"><div class="cv-in"></div>
    <div class="cv-bar"><span class="note"></span><a class="btn primary" download>Save to Downloads</a><button class="danger">Delete</button><button id="cv-x">Close</button></div></div>`);
  document.querySelector("header").append(b); document.body.append(sheet, viewer);
  const time = $("cap-b").lastChild, state = () => { try { return JSON.parse(APP.recording()); } catch (e) { return {}; } }, clock = s => Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0"), mb = n => n < 1e6 ? Math.max(1, Math.round(n / 1e3)) + " KB" : n < 1e7 ? (n / 1e6).toFixed(1) + " MB" : Math.round(n / 1e6) + " MB";
  const words = f => (f.kind === "mp4" ? "Recording" : "Screenshot") + ", " + new Date(f.at * 1000).toLocaleString("en-NZ", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
  try { $("cap-voice").checked = localStorage.getItem("cap.voice") === "1"; } catch (e) { /* off, then */ }
  $("cap-voice").onchange = e => { try { localStorage.setItem("cap.voice", e.target.checked ? "1" : "0"); } catch (x) { /* for this time */ } };

  // --- The button, and the clock that it is while a film is taken ---
  let on = false, t = null;
  function tick() {
    clearTimeout(t); const s = state(), was = on; on = !!s.on; cls(b, on ? "on" : ""); hid(time, !on); b.setAttribute("aria-label", on ? "Stop recording the screen" : "Screenshot or screen recording");
    if (on) { txt(time, clock(s.seconds) + "  Stop"); t = setTimeout(tick, 500); }
    else if (was) { if (s.last) view(s.last); else if (s.error) toast(s.error); }
    return s;
  }
  b.onclick = () => { if (on) { APP.recordEnd(); tick(); } else open(); };
  window.tropoTab.filming = () => on;            // (the screen stays on for it: web/tab.js)
  window.tropoTab.records = () => { const s = tick(); if (!s.on && s.error) toast(s.error); };             // (Android's question was answered: with no, nothing is said)

  // --- The two of them, and what was taken before ---
  async function list() {
    let l = []; try { l = (await api("/api/tab/screen")).files; } catch (e) { toast(e.message); }
    $("cap-list").replaceChildren(...l.map(f => { const a = make(`<a href="#">${icon(f.kind === "mp4" ? FILM : PICTURE)}<span class="grow"></span><span class="val"></span><svg class="chev" viewBox="0 0 24 24"><path d="M9 6l6 6-6 6"/></svg></a>`); txt(a.querySelector(".grow"), words(f)); txt(a.querySelector(".val"), mb(f.bytes)); a.onclick = e => { e.preventDefault(); close(); view(f.name); }; return a; }));
    hid($("cap-list"), !l.length); return l;
  }
  const open = () => { hid($("cap-list"), true); hid(sheet, false); list(); }, close = () => hid(sheet, true);
  $("cap-x").onclick = close; sheet.onclick = e => { if (e.target === sheet) close(); };
  $("cap-shot").onclick = async () => { close(); await wait(350); APP.screenshot(); };                      // (without this over it)
  window.tropoTab.pictured = (name, error) => { if (name) view(name); else toast(error || "There is no screenshot"); };
  $("cap-film").onclick = () => { close(); const voice = $("cap-voice").checked; if (voice && !window.tropoTab.may("microphone")) window.tropoTab.allow("microphone", () => APP.record(true)); else APP.record(voice); };

  // --- One of them ---
  const box = viewer.querySelector(".cv-in"), [says, save, away, shut] = viewer.querySelector(".cv-bar").children; let seen = null;
  async function view(name) {
    const at = "/screen/" + encodeURIComponent(name), film = name.endsWith(".mp4"); seen = name; txt(says, ""); save.href = at; save.setAttribute("download", name);
    box.replaceChildren(film ? make(`<video controls playsinline preload="metadata"></video>`) : make(`<img alt="Screenshot">`)); box.firstChild.src = at; hid(viewer, false);
    try { const f = (await api("/api/tab/screen")).files.find(f => f.name === name); if (f && seen === name) txt(says, words(f) + ", " + mb(f.bytes)); } catch (e) { /* the picture says enough */ }
  }
  const end = () => { hid(viewer, true); box.replaceChildren(); seen = null; };
  shut.onclick = end; away.onclick = async () => { if (!await ask("Delete it?", "Delete", true)) return; try { await api("/api/tab/screen", { body: { delete: seen } }); end(); } catch (e) { toast(e.message); } };
  tick(); window.tropoScreen = { tick, view };
})();
