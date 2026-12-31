// sound.js - what things sound like under the finger, on whatever page is open in the app's windows: the panel, the 3D map, RadioFoundry's editor. Every button,
// link, tab, switch, slider, list and fold-out has its sound, by what it is and not one by one, so a new one has it too. The sounds themselves, how loud
// they are and what keeps them off the air is the app's (Sfx.java); what comes by itself, and what came of a tap, is tab-sound.js's. Only what a finger does
// sounds: a click that a script makes doesn't. In another browser it is all silent.
"use strict";
window.tropoSound = window.tropoSound || (() => {
  const APP = window.TropoTab && typeof window.TropoTab.sound === "function" ? window.TropoTab : null, TOUCH = 0, NEWS = 1, WARNING = 2, ASKED = 3;
  const me = { TOUCH, NEWS, WARNING, ASKED, on: !!APP, hushed: null, what, play };
  // (hushed: tab-sound.js says when nothing of that kind may be heard: while a radio sends, a memo is recorded, a camera looks at the stars)
  function play(name, kind = TOUCH, rate = 1, full = false) { if (!APP || me.hushed && me.hushed(kind)) return false; APP.sound(name, kind, rate, full); return true; }

  const CONTROL = "button, a[href], summary, select, input, textarea, label, [role=button], [role=radio], [role=tab], [data-sound]";
  // The pages on the bar, each a note of its own: the first the lowest
  const NOTES = [0.75, 0.84, 1, 1.12, 1.26, 1.5, 1.68, 1.89, 2];
  const bar = b => { const all = [...document.querySelectorAll("nav > button")].filter(x => x.offsetParent !== null || x.getClientRects().length), i = all.indexOf(b); return ["nav", i < 0 ? 1 : NOTES[Math.min(i, NOTES.length - 1)]]; };
  // [which sound, so many times as high] of what is under the finger; null where a tap does nothing, or has its sound from what it does
  function what(el) {
    let c = el && el.closest ? el.closest(CONTROL) : null;
    if (!c) for (let n = el, k = 0; n && n.nodeType === 1 && n !== document.body && k < 6; n = n.parentElement, k++) if (typeof n.onclick === "function") { c = n.matches("[role=dialog], [role=alertdialog], #ask, #place, #view, #tx") ? null : n; break; }
    if (!c) return null;
    if (c.dataset.sound !== undefined) return c.dataset.sound ? [c.dataset.sound, 1] : null;
    if (c.matches("label")) { const its = c.control; return !its || its === el ? ["tap", 1] : null; }              // (the browser clicks its box or field next: that sounds)
    if (c.matches("summary")) return [c.parentElement.open ? "close" : "open", 1];
    if (c.matches("input")) switch (c.type) {
      case "checkbox": return [c.checked ? "on" : "off", 1];
      case "radio": return ["tab", 1];
      case "range": return null;                       // (it ticks as it moves)
      case "file": case "button": case "submit": case "reset": case "color": return ["tap", 1];
      default: return ["tick", 1];
    }
    if (c.matches("textarea")) return ["tick", 1];
    if (c.matches("nav > button")) return bar(c);
    if (c.matches("nav button, a[data-go]")) return ["nav", 1.12];
    if (c.id === "back") return ["back", 1];
    if (c.matches(".tm-btns [data-a=me], #gps, #g-pl-here")) return ["locate", 1];
    if (c.matches(".tm-btns [data-a=full]")) return [c.closest(".tm-full") ? "close" : "open", 1];
    if (c.matches("[role=radio], [role=tab], [class*=seg] > button, .chips > button") || c.matches("button") && c.parentElement.querySelector(":scope > button.on")) return ["tab", 1];      // (one of several)
    if (c.matches("[aria-expanded]")) return [c.getAttribute("aria-expanded") === "true" ? "close" : "open", 1];
    if (c.matches("[aria-pressed]")) return [c.getAttribute("aria-pressed") === "true" ? "off" : "on", 1];
    const says = (c.getAttribute("aria-label") || c.title || c.textContent || "").trim();
    if (/^(zoom in|\+|closer)$/i.test(says)) return ["tap", 1.2]; if (/^(zoom out|\u2212|-|wider)$/i.test(says)) return ["tap", 0.84];
    if (/^(next|later|on|forward|›|→)\b/i.test(says)) return ["tap", 1.12]; if (/^(previous|earlier|before|‹|←)/i.test(says)) return ["tap", 0.9];
    return [c.matches(".primary, .danger, .go") ? "press" : "tap", 1];
  }
  const near = r => r * (0.98 + Math.random() * 0.04);                      // (no two taps are quite alike)

  if (APP) {
    addEventListener("click", e => { if (!e.isTrusted) return; const w = what(e.target); if (w) play(w[0], TOUCH, w[0] === "nav" ? w[1] : near(w[1])); }, true);
    // One that can't be pressed now says so. (It is told of no click, only of the finger)
    addEventListener("pointerup", e => { const b = e.isTrusted && e.target.closest && e.target.closest("button, input, select"); if (b && b.disabled) play("deny"); }, true);
    // A slider ticks its way along, higher the further it is
    const slid = new WeakMap();
    addEventListener("input", e => {
      const r = e.target; if (!e.isTrusted || !r.matches || !r.matches("input[type=range]")) return;
      const low = r.min === "" ? 0 : Number(r.min), top = r.max === "" ? 100 : Number(r.max), part = (r.value - low) / (top - low || 1), k = Math.round(part * Math.min(24, (top - low) / (Number(r.step) || 1))), was = slid.get(r), t = performance.now();
      if (was && (was.k === k || t - was.t < 45)) return; slid.set(r, { k, t }); play("tick", TOUCH, 0.85 + 0.4 * part);
    }, true);
    addEventListener("change", e => { if (e.isTrusted && e.target.matches && e.target.matches("select")) play("tab"); }, true);
    // A graph that is read with a finger on it ticks from hour to hour, or so
    let read = null;
    const graph = el => { for (let n = el, k = 0; n && n.nodeType === 1 && k < 6; n = n.parentElement, k++) if (typeof n.onpointermove === "function" && n.querySelector("svg")) return n; return null; };
    const over = e => { const r = read.g.getBoundingClientRect(), part = Math.max(0, Math.min(1, (e.clientX - r.left) / (r.width || 1))), k = Math.round(part * 24); if (k === read.k) return; read.k = k; play("tick", TOUCH, 0.85 + 0.4 * part); };
    addEventListener("pointerdown", e => { const g = e.isTrusted && graph(e.target); read = g ? { g, k: null } : null; if (read) over(e); }, true);
    addEventListener("pointermove", e => { if (read && e.isTrusted) over(e); }, true);
    for (const end of ["pointerup", "pointercancel"]) addEventListener(end, () => { read = null; }, true);
  }
  return me;
})();
