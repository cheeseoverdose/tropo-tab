// tab-kestrel.js - Weather > Kestrel: what the Kestrel DROP by itself has to say of the weather to come. The judgment is the tablet's (foretell.py), out of the
// readings it keeps: how the pressure goes, how warm and how damp the air is. No forecast is in it. Here it is said, with what it goes by, and those readings are drawn.
"use strict";
(() => {
  const T = window.tabWeather, { make, clockAt, hourAt, keyOf, now } = T, H = 3600;
  const card = make(`<div class="card" id="kf"><h2>The weather to come, by the Kestrel</h2><div class="kf-head"><svg viewBox="-26 -26 52 52" aria-hidden="true"><circle r="24"/><g></g></svg><div><b id="kf-head"></b><p id="kf-more"></p></div></div>
    <div class="kf-three" hidden><div><small>Rain, next 12 hours</small><b></b></div><div><small>Wind</small><b></b></div><div><small>How sure</small><b></b><small></small></div></div>
    <p class="note warn" id="kf-also" hidden></p><ul id="kf-why"></ul>
    <p class="note">From the DROP's own readings alone, no forecast. Leave it in one place near the tablet, outside and in the shade: the longer it listens, the better it gets.</p></div>`),
    day = make(`<div class="card" id="kf-day" hidden><h2>The last 24 hours</h2><div class="kf-draw"></div></div>`), page = $("wx-kes");
  // The judgment first, then what the DROP reads now (the page's own card), then the day
  const reads = page.querySelector(".card"); reads.before(card); reads.after(day);
  const three = card.querySelector(".kf-three"), draw_ = day.lastChild, sign = card.querySelector(".kf-head g");
  // Which way it goes, as a barometer's hand has it: down is worse
  const TURN = { storm: 90, wind: 70, rain: 55, maybe: 40, dry: 35, worse: 25, damp: 0, same: 0, front: -30, turn: -35, slowly: -20, better: -45, fine: -10, fast: -75 }, TONE = { storm: "bad", wind: "bad", rain: "warn", maybe: "warn", dry: "warn", worse: "warn", damp: "even", same: "even", front: "warn", fast: "warn" };
  const SURE = ["", "Not very", "Fairly", "Quite"];
  let J = null, t = null, spot = null;

  const wide = () => Math.max(280, innerWidth >= 1000 ? (draw_.clientWidth - 26) / 2 : draw_.clientWidth || 520);          // (sideways the two of them stand beside each other)
  // One line, or two that share a measure, through the hours that there are readings of; a gap is a gap
  function curve(name, unit, lines, least) {
    const W = wide(), Hi = 132, L = 40, R = 52, T_ = 24, B = 22, to = now(), from = to - 24 * H, x = t => L + (t - from) / (to - from) * (W - L - R), all = lines.flatMap(l => l.at.map(q => q[1]));
    if (all.length < 2) return "";
    let up = Math.max(...all), low = Math.min(...all); const mid = (up + low) / 2, half = Math.max(least / 2, (up - low) / 2 * 1.12), y = v => T_ + (mid + half - v) / (2 * half) * (Hi - T_ - B), step = [1, 2, 5, 10].find(s => 2 * half / s <= 4) || 20;
    let s = `<svg viewBox="0 0 ${W} ${Hi}" role="img" aria-label="${name} of the last 24 hours"><text class="x" x="0" y="11">${name}, ${unit}</text>`;
    let at = 122; if (lines.length > 1) for (const l of lines) { s += `<circle class="n ${l.cls}" cx="${at}" cy="7" r="4.500"/><text class="o" x="${at + 9}" y="11">${l.name}</text>`; at += 24 + 7 * l.name.length; }
    for (let v = Math.ceil((mid - half) / step) * step; v <= mid + half; v += step) s += `<line class="g" x1="${L}" x2="${W - R}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}"/><text class="x" x="${L - 7}" y="${(y(v) + 4).toFixed(1)}" text-anchor="end">${v}</text>`;
    for (let k = Math.ceil(from / H) * H; k < to; k += H) { const h = hourAt(k).replace(/\s/, "\u00a0"); if (/^(6|12)\W/.test(h)) s += `<line class="g" x1="${x(k).toFixed(1)}" x2="${x(k).toFixed(1)}" y1="${T_}" y2="${Hi - B}"/><text class="x" x="${x(k).toFixed(1)}" y="${Hi - 6}" text-anchor="middle">${/^12\W+a/.test(h) ? "midnight" : /^12/.test(h) ? "noon" : h}</text>`; }
    const last = lines.map(l => y(l.at[l.at.length - 1][1])), apart = last.length > 1 && last[1] - last[0] < 15 ? (15 - (last[1] - last[0])) / 2 : 0;      // (what is measured now stands beside the ends, one under the other)
    for (const [i, l] of lines.entries()) {
      let d = "", was = null; for (const [k, v] of l.at) { d += (was === null || k - was > 2400 ? "M" : "L") + x(k).toFixed(1) + " " + y(v).toFixed(1); was = k; }
      const [k, v] = spot === null ? l.at[l.at.length - 1] : l.at.reduce((a, b) => Math.abs(b[0] - spot) < Math.abs(a[0] - spot) ? b : a);
      s += `<path class="l ${l.cls}" d="${d}"/><circle class="n ${l.cls}" cx="${x(k).toFixed(1)}" cy="${y(v).toFixed(1)}" r="4.500"/><text class="h" x="${(x(to) + 9).toFixed(1)}" y="${(last[i] + (i ? apart : -apart) + 4.5).toFixed(1)}">${v.toFixed(1)}</text>`;
    }
    return s + "</svg>";
  }
  function drawn() {
    const r = J.rows, some = r.length > 6; hid(day, !some); if (!some) return;
    const of = k => r.filter(q => q[k] !== null).map(q => [q[0], q[k]]);
    draw_.innerHTML = curve("Pressure", "hPa", [{ at: of(1), cls: "" }], 6) + curve("Temperature", "°C", [{ at: of(2), cls: "warm", name: "Air" }, { at: of(3), cls: "dew", name: "Dew point" }], 8) +
      `<p class="note">${spot === null ? "Touch it to read a time off." : "At " + clockAt(spot)}</p>`;
    draw_.onpointerdown = draw_.onpointermove = e => { if (e.type === "pointermove" && !e.buttons && e.pointerType !== "mouse") return; const v = e.target.closest("svg"), q = v ? now() - 24 * H + ((e.clientX - v.getBoundingClientRect().left) - 40) / (wide() - 92) * 24 * H : 0; if (q > now() - 24 * H && q < now()) { spot = q; drawn(); } };
    draw_.onpointerup = draw_.onpointerleave = draw_.onpointercancel = () => { if (spot !== null) { spot = null; drawn(); } };
  }
  function paint() {
    const j = J.judge, way = j.way, cells = three.querySelectorAll("b"); txt($("kf-head"), j.head); txt($("kf-more"), j.more); hid(three, !way);
    card.querySelector(".kf-head").className = "kf-head kf-" + (way ? TONE[way] || "good" : "none"); sign.innerHTML = way ? `<path d="M-13 0H9M3 -7L11 0L3 7" transform="rotate(${TURN[way]})"/>` : `<path d="M-9 0h.01M0 0h.01M9 0h.01"/>`;
    if (way) { const h = Math.floor(j.hours); txt(cells[0], j.rain.charAt(0).toUpperCase() + j.rain.slice(1)); txt(cells[1], j.wind.charAt(0).toUpperCase() + j.wind.slice(1)); txt(cells[2], SURE[j.sure]); txt(three.lastChild.lastChild, h >= 48 ? "2 days of readings" : h < 2 ? "an hour of readings" : h + " hours of readings"); }
    const why = $("kf-why"), key = (j.why || []).join("|"); if (why.dataset.k !== key) { why.dataset.k = key; why.replaceChildren(...(j.why || []).map(w => { const e = make("<li></li>"); e.textContent = w; return e; })); }
    txt($("kf-also"), (j.also || []).map(a => a + ".").join(" ")); hid($("kf-also"), !(j.also || []).length); drawn();
  }
  async function look() {
    clearTimeout(t); if (T.live() !== "kes") return;
    try { J = await T.api("/api/tab/weather/kestrel"); if (T.live() === "kes") paint(); } catch (e) { if (!J) txt($("kf-head"), e.message); }
    clearTimeout(t); t = setTimeout(look, J && J.judge.way ? 20000 : 5000);
  }
  addEventListener("resize", () => { if (T.live() === "kes" && J) drawn(); });
  T.put("kes", { start: look, stop() { clearTimeout(t); spot = null; } });
  window.tropoKestrel = { state: () => J, look };
})();
