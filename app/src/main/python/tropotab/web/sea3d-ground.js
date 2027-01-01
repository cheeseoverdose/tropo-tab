// sea3d-ground.js - the ground by laser in the 3D map (ground.py puts it there: a height every metre, where LINZ has it), and what lies on it: the aerial
// photos that are on the tablet, the same ones as on the flat map, or a colour by its height. web/sea3d-light.js paints a square of the map once and shows
// that from then on; this has the photo ready for it, of just that square, on just its cells.
//
// The photos are in tiles, as web maps are (Web Mercator), and the map's squares lie on UTM 60 south, turned a degree or two against them. The tiles under a
// square go side by side into one picture on the graphics chip, and from that onto the square through a net of 16 x 16 pieces, whose corners are worked out
// exactly: none of a photo is as much as a twentieth of a cell out.
//
// The finest squares have a cell, and so a dot of their picture, every metre or half metre. Where the tablet has closer photos than that (on a memory card of its own: 6 cm
// to a dot, in Hamilton) a part of such a square gets a picture of its own when it is close enough for it to show: a quarter of it, a quarter of that and once more, each
// of as many dots as the whole square's.
"use strict";
const LASER = 253, WATERS = 255; // what a cell of it is: ground, or water
class Air {
  static NET = 16;
  static SIDE = 1024; // of the picture that the tiles go into: four of them each way
  constructor() {
    this.info = null; // what photos the tablet has: {v, zmin, zmax}, or null
    this.blocks = new Map();
    this.known = false; // that has been asked
  }
  async read() {
    try {
      const j = await (await fetch("/api/maps", { cache: "no-store" })).json(), a = j.aerial && j.aerial.v ? j.aerial : null;
      if (!a || !this.info || a.v !== this.info.v) {
        const have = a ? await (await fetch("/maps/aerial/" + a.v + "/have.json")).json() : {};
        this.blocks = new Map(Object.entries(have).map(([k, b]) => [k, Uint8Array.from(atob(b), c => c.charCodeAt(0))]));
        this.info = a;
      }
    } catch (e) { console.warn(e); }
    this.known = true;
  }
  has(z, x, y) {
    const b = this.blocks.get(z + "/" + (x >> 6) + "_" + (y >> 6)), i = (y & 63) * 64 + (x & 63);
    return !!b && (b[i >> 3] >> (i & 7) & 1) === 1;
  }
  // A place of the map's (metres on UTM 60 south) on the photos' own grid, in dots of a zoom
  static dot(x, y, z) {
    const [lat, lon] = Geo.toLL(x, y), n = 256 * 2 ** z, s = Math.asinh(Math.tan(lat * Math.PI / 180));
    return [(lon + 180) / 360 * n, (1 - s / Math.PI) / 2 * n];
  }
  // Which tiles a square needs: {z, x, y: the first of them, nx, ny}. Those of the zoom whose dots come nearest to its cells, or the closest in that the
  // tablet has of all of it; null: there is none
  plan(t, areas) {
    if (!this.info) return null;
    const more = 8 * t.cell, box = [1e9, 1e9, -1e9, -1e9];
    for (const a of areas) { // (of a big square only what is the laser's)
      const b = [Math.max(t.x, a.box[0]) - more, Math.max(t.y, a.box[1]) - more, Math.min(t.x + t.side, a.box[2]) + more, Math.min(t.y + t.side, a.box[3]) + more];
      if (b[2] - b[0] <= 2 * more || b[3] - b[1] <= 2 * more) continue;
      for (const i of [0, 1]) { box[i] = Math.min(box[i], b[i]); box[i + 2] = Math.max(box[i + 2], b[i + 2]); }
    }
    if (box[0] > box[2]) return null;
    const at = [];
    for (const u of [0, 0.5, 1]) for (const v of [0, 0.5, 1]) at.push(Air.dot(box[0] + u * (box[2] - box[0]), box[1] + v * (box[3] - box[1]), 0));
    const lat = Geo.toLL(box[0], box[1])[0], best = Math.round(Math.log2(40075016.686 / 256 * Math.cos(lat * Math.PI / 180) / t.cell));
    for (let z = Math.min(best, this.info.zmax); z >= this.info.zmin; z--) {
      const n = 2 ** z / 256, [x0, x1] = [Math.min, Math.max].map((f, i) => Math.floor(f(...at.map(q => q[0])) * n + (i ? 2 : -2) / 256));
      const [y0, y1] = [Math.min, Math.max].map((f, i) => Math.floor(f(...at.map(q => q[1])) * n + (i ? 2 : -2) / 256));
      if (x1 - x0 > 3 || y1 - y0 > 3) continue;
      let all = true;
      for (let y = y0; y <= y1 && all; y++) for (let x = x0; x <= x1 && all; x++) all = this.has(z, x, y);
      if (all) return { z, x: x0, y: y0, nx: x1 - x0 + 1, ny: y1 - y0 + 1, best: z >= best };
    }
    return null;
  }
  // A part of a square, by its column and its row from the north, 2^n of them each way, as if it were a square of its own, its cells as much narrower; and whether there are
  // photos that are fine enough for it, and not only what the square itself is painted with
  static part(t, n, a, b) { const k = 1 << n, side = t.side / k; return { x: t.x + a * side, y: t.y + t.side - (b + 1) * side, side, cell: t.cell / k }; }
  closer(f, areas) {
    const p = this.plan(f, areas);
    return !!p && p.best;
  }
  // ... and their pictures: {z, x, y, nx, ny, pics}
  async get(t, areas) {
    const p = this.plan(t, areas);
    if (!p) return null;
    const keys = [];
    for (let y = 0; y < p.ny; y++) for (let x = 0; x < p.nx; x++) keys.push(p.z + "/" + (p.x + x) + "/" + (p.y + y));
    const r = await fetch("/tab/tiles/aerial?t=" + keys.join(","));
    if (!r.ok) throw new Error("photos: HTTP " + r.status);
    const buf = await r.arrayBuffer(), v = new DataView(buf), parts = [];
    for (let i = 0; i + 4 <= buf.byteLength;) {
      const n = v.getUint32(i, true) & 0xffffff;
      parts.push(new Uint8Array(buf, i + 4, n));
      i += 4 + n;
    }
    const kind = b => b[0] === 0xff ? "image/jpeg" : b[0] === 0x52 ? "image/webp" : "image/png";
    p.pics = await Promise.all(parts.map(b => b.length ? createImageBitmap(new Blob([b], { type: kind(b) })).catch(() => null) : null));
    return p;
  }
  static done(p) { if (p) for (const q of p.pics) if (q) q.close(); }

  // --- On the graphics chip ------------------------------------------------------------------------------------------
  // Where each corner of the net lies in the picture of the tiles, for a square: x, y on the square (0 to 1), x, y in the picture
  static net(t, p) {
    const n = Air.NET, out = new Float32Array(4 * (n + 1) * (n + 1));
    for (let j = 0, i = 0; j <= n; j++) {
      for (let k = 0; k <= n; k++) {
        const u = k / n * SIDE - 0.5 - EDGE, v = j / n * SIDE - 0.5 - EDGE; // (in cells from its own corner)
        const [x, y] = Air.dot(t.x + u * t.cell, t.y + t.side - v * t.cell, p.z);
        out.set([k / n, j / n, (x - 256 * p.x) / Air.SIDE, (y - 256 * p.y) / Air.SIDE], i);
        i += 4;
      }
    }
    return out;
  }
  static V = `#version 300 es
precision highp float;
layout(location=0) in vec4 a; out vec2 vU;
void main() { vU = a.zw; gl_Position = vec4(a.xy * 2.0 - 1.0, 0.0, 1.0); }`;
  // (where a dot of the photo is several cells wide, along a curve through the sixteen dots round it, that keeps its edges: Catmull and Rom's, in nine looks)
  static F = `#version 300 es
precision highp float;
in vec2 vU; uniform sampler2D uT; out vec4 o;
void main() {
  const float N = ${1024}.0;
  if (max(length(dFdx(vU)), length(dFdy(vU))) * N > 0.8) { o = vec4(texture(uT, vU).rgb, 1.0); return; }
  vec2 p = vU * N, c = floor(p - 0.5) + 0.5, f = p - c;
  vec2 w0 = f * (-0.5 + f * (1.0 - 0.5 * f)), w1 = 1.0 + f * f * (-2.5 + 1.5 * f), w2 = f * (0.5 + f * (2.0 - 1.5 * f)), w3 = f * f * (-0.5 + 0.5 * f);
  vec2 w = w1 + w2, m = (c + w2 / w) / N, l = (c - 1.0) / N, r = (c + 2.0) / N;
  vec3 s = texture(uT, vec2(l.x, l.y)).rgb * w0.x * w0.y + texture(uT, vec2(m.x, l.y)).rgb * w.x * w0.y + texture(uT, vec2(r.x, l.y)).rgb * w3.x * w0.y +
    texture(uT, vec2(l.x, m.y)).rgb * w0.x * w.y + texture(uT, vec2(m.x, m.y)).rgb * w.x * w.y + texture(uT, vec2(r.x, m.y)).rgb * w3.x * w.y +
    texture(uT, vec2(l.x, r.y)).rgb * w0.x * w3.y + texture(uT, vec2(m.x, r.y)).rgb * w.x * w3.y + texture(uT, vec2(r.x, r.y)).rgb * w3.x * w3.y;
  o = vec4(clamp(s, 0.0, 1.0), 1.0);
}`;
  // What it needs there, for a view (view.js): once
  static stand(view) {
    const gl = view.gl, n = Air.NET, q = [], tiles = gl.createTexture(), vao = gl.createVertexArray(), corners = gl.createBuffer();
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, tiles);
    gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA8, Air.SIDE, Air.SIDE);
    for (const p of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, p, gl.LINEAR);
    for (const p of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, p, gl.CLAMP_TO_EDGE);
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) { const a = y * (n + 1) + x; q.push(a, a + n + 1, a + 1, a + 1, a + n + 1, a + n + 2); }
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, corners);
    gl.bufferData(gl.ARRAY_BUFFER, 16 * (n + 1) * (n + 1), gl.DYNAMIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 4, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(q), gl.STATIC_DRAW);
    gl.bindVertexArray(null);
    return { g: view.program(Air.V, Air.F), tiles, vao, corners, count: q.length };
  }
  // So many of a square's tiles into the picture, from the one numbered `from`
  static put(gl, S, p, from, n) {
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, S.tiles);
    for (let i = from; i < Math.min(from + n, p.pics.length); i++) {
      if (p.pics[i]) gl.texSubImage2D(gl.TEXTURE_2D, 0, 256 * (i % p.nx), 256 * Math.floor(i / p.nx), gl.RGBA, gl.UNSIGNED_BYTE, p.pics[i]);
    }
  }
  // ... and from that onto the square: into the texture that is bound to the framebuffer
  static lay(gl, S, t, p) {
    gl.useProgram(S.g.p);
    gl.uniform1i(S.g.u.uT, 0);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, S.tiles);
    gl.bindVertexArray(S.vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, S.corners);
    gl.bufferSubData(gl.ARRAY_BUFFER, 0, Air.net(t, p));
    gl.viewport(0, 0, SIDE, SIDE);
    gl.disable(gl.DEPTH_TEST);
    gl.disable(gl.BLEND);
    gl.drawElements(gl.TRIANGLES, S.count, gl.UNSIGNED_SHORT, 0);
    gl.bindVertexArray(null);
  }

  // The ground's colours in the program that a square is painted by (shaders.js, ground()): the photo, or a colour by its height, or with the land not in its
  // real colours the plain grey of its shape; and the light on it, which brings out what a photo hasn't: every kerb, bank and drain
  static RISES = 9;
  static WORDS = `uniform sampler2D uAir; uniform float uAirOn, uLaser; uniform vec4 uRise[${Air.RISES}]; uniform vec3 uPool;
vec3 rise(float h) {
  vec3 c = uRise[0].rgb;
  for (int k = 1; k < ${Air.RISES}; k++) c = mix(c, uRise[k].rgb, clamp((h - uRise[k - 1].a) / max(uRise[k].a - uRise[k - 1].a, 0.01), 0.0, 1.0));
  return c;
}
`;
  static BRANCH = `  } else if (kind == ${LASER}u || kind == ${WATERS}u) {
    float sun = min(lit, 1.75), code = floor(texelFetch(uL, ivec2(vT + 0.5), 0).a * 255.0 + 0.5), on_ = floor(code * 0.5) * 0.5; // (how high what stands there is over the ground, in the picture)
    if (uAirOn > 0.5) c = texelFetch(uAir, ivec2(gl_FragCoord.xy), 0).rgb * 1.06 * clamp(0.32 + 0.68 * sun + 0.30 * crest, 0.2, 1.6);
    else {
      bool pool = kind == ${WATERS}u && on_ < 0.3, tree = mod(code, 2.0) > 0.5;
      float roof = smoothstep(0.2, 0.9, on_);                   // (a building is paler than the ground, and not so bright in the sun that it is all white; a tree is green)
      vec3 land = uLaser > 0.5 ? rise(h - on_) : vec3(0.36, 0.42, 0.25);
      c = pool ? uPool : uReal > 0.5 ? mix(land, tree ? vec3(0.27, 0.44, 0.22) : vec3(0.82, 0.83, 0.79), (tree ? 0.85 : 0.6) * roof) : vec3(0.60, 0.60, 0.58);
      if (!pool) c *= clamp(0.34 + 0.66 * sun + 0.22 * crest, 0.12, 1.5 - 0.3 * roof);
    }
    c *= uRealGain;
`;
  static hues(gl, u, area) {
    const v = new Float32Array(4 * Air.RISES), rows = area && area.colours || [[0, "#808080"]];
    for (let i = 0; i < Air.RISES; i++) {
      const [h, c] = rows[Math.min(i, rows.length - 1)], n = parseInt(c.slice(1), 16);
      v.set([(n >> 16) / 255, (n >> 8 & 255) / 255, (n & 255) / 255, h + Tide.MEAN], 4 * i);
    }
    gl.uniform4fv(u.uRise, v);
    gl.uniform3f(u.uPool, 0.13, 0.33, 0.52);
  }
}

// What the page has of it, in Layers: how the fetch of it goes while it isn't here; the switches for the photos, the laser's ground, the buildings and the trees, where there
// are those; and what the colours are that show without the photos
const Ground = {
  start({ view, about, its, show, el, api, dirty }) {
    const $ = id => document.getElementById(id), T = view.land, areas = T.areas = about.ground || [], row = $("s-photo").parentNode, rise = $("rise"), says = $("groundsay");
    const air = T.air || (T.air = new Air());
    row.hidden = $("s-lidar").parentNode.hidden = !areas.length;
    // Buildings and trees, where the survey has them. They are as high as they are: while the ground is being stretched they go with it, and are put right when
    // the finger is off the slider. One switch is for both where nobody knows which is which
    const slide = $("stretch"), apart = T.apart = areas.some(a => a.apart), tops = areas.some(a => a.above), houses = $("s-houses").parentNode;
    houses.hidden = !tops;
    $("s-trees").parentNode.hidden = !apart;
    if (tops && !apart) houses.firstChild.data = "Buildings and trees";
    for (const [on, now] of [["pointerdown", true], ["pointerup", false], ["pointercancel", false], ["change", false]]) {
      slide.addEventListener(on, () => { view.steady = now ? view.stretch : 0; dirty(); });
    }
    const look = () => {
      const none = air.known && !air.info, own = none || !show.photo;
      $("s-photo").disabled = none;
      row.title = none ? "There are no aerial photos on the tablet yet: load them under GPS, Aerial photos" : "";
      rise.hidden = !areas.length || !own || !show.real || show.lidar === false;
      if (rise.hidden || rise.firstChild) return;
      const c = areas[0].colours, lo = c[0][0], hi = c[c.length - 1][0], bar = el("i"), nums = el("div");
      bar.style.background = "linear-gradient(90deg, " + c.map(([h, k]) => k + " " + Math.round(100 * (h - lo) / (hi - lo)) + "%").join(", ") + ")";
      nums.append(...[0, 0.25, 0.5, 0.75, 1].map(k => el("span", String(Math.round(lo + k * (hi - lo))))));
      rise.append(el("p", "How high the ground is in " + areas.map(a => a.name).join(", ") + ", in metres"), bar, nums);
    };
    const read = () => (areas.length ? air.read() : Promise.resolve()).then(() => { look(); dirty(); });
    for (const k of ["s-photo", "s-real", "s-lidar"]) $(k).addEventListener("change", () => setTimeout(look)); // (once the page itself has taken it)
    document.addEventListener("visibilitychange", () => { if (!document.hidden) read(); }); // (photos may have been loaded meanwhile)
    read();
    // It comes by itself, on Wi-Fi: how far it is, while the list is open
    let g = its.ground;
    const tell = () => {
      const f = g && g.fetch, mb = n => Math.round(n / 1e6);
      says.hidden = !g || !g.newer && (g.here || "") === (its.v.split("-")[1] || "");
      if (says.hidden) return;
      says.textContent = !g.newer ? "More ground has come. " : f.running ? "More ground is on its way: " + mb(f.done) + " of " + mb(f.total) + " MB" :
        "More ground (" + mb(g.size) + " MB) comes by itself while the tablet is on Wi-Fi." + (f.error ? " Last time: " + f.error + "." : "");
      if (g.newer && f.running) return;
      const b = el("button", g.newer ? "Get it now" : "Show it", "go");
      b.addEventListener("click", async () => {
        if (!g.newer) { location.reload(); return; }
        b.disabled = true;
        try {
          await api("/api/maps/3d/fetch", { method: "POST" });
          g = (await api("/api/maps/3d")).ground;
        } catch (e) { console.warn(e); }
        tell();
      });
      says.append(b);
    };
    tell();
    setInterval(async () => {
      if (says.hidden || $("panel").hidden || document.hidden || !g.newer) return;
      try { g = (await api("/api/maps/3d")).ground; } catch (e) { return; }
      tell();
    }, 3000);
  }
};
