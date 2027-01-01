// sea3d-tracks.js - the tracks on the tablet's 3D map, under a button of their own beside Layers and My points: whether they show, the line behind you since
// the page was opened, with Clear, and the days that are kept, with Delete for one or for all. On the Pi that is a fold in Layers, a long way down (sea3d/track.js,
// whose class this is on top of: the lines, and where the days are, stay as they are there).
//
// The line behind you is only this page's: what has said where you are since, until the store has it too. Nothing is written down of it, so it has no day to delete.
"use strict";
Track.Layer = class extends Track.Layer {
  build() {
    const o = this.o, box = document.getElementById("trks"), el = this.el = (tag, text, cls) => {
      const e = document.createElement(tag);
      if (text !== undefined) e.textContent = text;
      if (cls) e.className = cls;
      return e;
    };
    const sw = el("label", undefined, "sw"), on = el("input"), name = el("span", "Show tracks on the map");
    sw.htmlFor = on.id = "s-track";
    on.type = "checkbox";
    on.checked = !!o.show.track;
    this.chip = el("i");
    name.prepend(this.chip);
    sw.append(name, on);
    on.addEventListener("change", () => {
      o.show.track = on.checked;
      o.keep();
      this.stale = true;
      o.dirty();
    });
    this.none = el("p", "No track is saved on this map. A radio's track comes over when it is connected. The tablet's own is saved while Record a track is on, on the GPS page.");
    this.box = el("div");
    this.box.id = "trk-days";
    this.all = el("button", "Delete all tracks", "bad");
    this.all.type = "button";
    this.all.id = "trk-all";
    this.all.addEventListener("click", () => this.ask(this.days.length === 1 ? this.days[0].day : "*"));
    this.note = el("p", "These are the same days as on the GPS page. What you delete here is gone from there too.");
    box.append(sw, this.box, this.none, this.all, this.note);
    this.list();
  }
  // The line behind you: how long, and since when
  behind() { return { m: Track.length(Track.pieces(this.tail)), t: this.tail.length ? this.tail[0][0] : 0 }; }
  list() {
    const o = this.o, el = this.el, days = this.days, c = this.old.colour, all = this.asking === "*" && days.length > 0, back = this.behind();
    this.chip.style.background = "rgb(" + c.slice(0, 3).map(v => Math.round(v * 255)).join(",") + ")";
    this.none.hidden = days.length > 0;
    this.note.hidden = !days.length;
    this.all.hidden = !days.length || this.asking !== null;
    this.all.disabled = this.busy;
    const button = (text, f, cls) => {
      const b = el("button", text, cls);
      b.type = "button";
      b.disabled = this.busy;
      b.addEventListener("click", f);
      return b;
    };
    const row = (name, says, b) => {
      const r = el("div"), words = el("span");
      words.append(el("b", name), el("small", says));
      r.append(words, b);
      return r;
    };
    const ask = (what, one, which) => {
      const r = el("div", undefined, "ask");
      r.append(el("p", "Delete " + what + "? " + (one ? "It goes" : "They go") + " from " + o.store.goes(one) + o.store.stays + " This can't be undone."),
        button("Delete", () => this.remove(which), "bad"), button("Keep " + (one ? "it" : "them"), () => this.ask(null)));
      return r;
    };
    const rows = [];
    if (all) rows.push(ask("all " + days.length + " days of tracks", false, days.map(d => d.day)));
    if (back.m >= 5) rows.push(row("The line behind you", Track.far(back.m) + " since " + Track.clock(back.t), button("Clear", () => { this.drop(); this.list(); })));
    for (const d of days) {
      const name = Track.name(d.day);
      if (this.asking === d.day) {
        rows.push(ask(name === "Today" || name === "Yesterday" ? name.toLowerCase() + "'s track" : "the track of " + name, true, [d.day]));
        continue;
      }
      const b = button("Delete", () => this.ask(d.day));
      b.setAttribute("aria-label", "Delete " + name);
      rows.push(row(name, Track.far(d.dist_m) + " · " + Track.clock(d.first_t) + " to " + Track.clock(d.last_t), b));
    }
    this.box.replaceChildren(...rows);
  }
  at(x, y, fresh, t) {
    super.at(x, y, fresh, t);
    const now = Date.now();
    if (!document.getElementById("trks").hidden && this.asking === null && !this.busy && now - (this.told || 0) > 4000) {
      this.told = now;
      this.list();
    }
  }
  // All of them: the line behind you with them
  async remove(days) {
    const all = days.length >= this.days.length;
    await super.remove(days);
    if (all && !this.days.some(d => days.includes(d.day))) this.drop();
    this.list();
  }
};
