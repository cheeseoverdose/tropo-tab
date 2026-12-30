// map.c - the flat map's squares, drawn by the tablet's own processor: what tropo-pi/pi/map.js has the browser's canvas draw
// (TropoMap.render(), contourTile(), contours(), decodeTile()), and what tropo-pi/pi/map_packs.py makes of a sea-floor tile
// (bare(), png()), in a fraction of their time. Those say what is drawn and why, and stay: a browser that can't run this uses
// them, and tests/test_map_fast.py holds the two against each other.
//
// tools/map/build.sh makes web/map-wasm.js of it; web/map-worker.js is who calls it. A square is begun, its water filled, its
// lines drawn, each kind in its colour over the ones before, and then it is taken from out(). Nothing here asks the browser for
// anything: the files and the lines are written to the memory after heap().
#include <stdint.h>
#include <wasm_simd128.h>

#define API(name) __attribute__((export_name(#name)))
#define SIDE 512                        // a square's most dots across
#define ACROSS (SIDE + 16)              // a row of a mask, with room to run over its end
#define NONE 0x7fffffff

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;

static u32 out[SIDE * SIDE] __attribute__((aligned(16)));
// How much of each dot is covered by what is being drawn: one mask, and one for every fifth contour line
static u8 mask[2][SIDE * ACROSS] __attribute__((aligned(16)));
static struct { int x0, y0, x1, y1; } drawn[2];
static float area[SIDE + 2][ACROSS] __attribute__((aligned(16)));
static int px;                          // the square's side now
static float X0, Y1, K;                 // its north-west corner on the map's grid, and dots a metre

extern u8 __heap_base;
API(heap) u8 *heap(void) { return &__heap_base; }
API(out) u32 *out_(void) { return out; }

static inline float fmin_(float a, float b) { return a < b ? a : b; }
static inline float fmax_(float a, float b) { return a > b ? a : b; }
static inline int imin(int a, int b) { return a < b ? a : b; }
static inline int imax(int a, int b) { return a > b ? a : b; }
static inline float abs_(float x) { return __builtin_fabsf(x); }
static inline float sqrt_(float x) { return __builtin_sqrtf(x); }
static inline int down(float x) { return (int)__builtin_floorf(x); }
static inline int up(float x) { return (int)__builtin_ceilf(x); }

static void fresh(int m) {
  drawn[m].x0 = drawn[m].y0 = NONE;
  drawn[m].x1 = drawn[m].y1 = -1;
}

static inline void touch(int m, int x0, int y0, int x1, int y1) {
  if (x0 < drawn[m].x0) drawn[m].x0 = x0;
  if (y0 < drawn[m].y0) drawn[m].y0 = y0;
  if (x1 > drawn[m].x1) drawn[m].x1 = x1;
  if (y1 > drawn[m].y1) drawn[m].y1 = y1;
}

API(begin) void begin(int side, float x0, float y1, float k, u32 colour) {
  px = imin(imax(side, 1), SIDE); X0 = x0; Y1 = y1; K = k;
  for (int i = 0; i < px * px; i++) out[i] = colour;
  fresh(0); fresh(1);
}

// --- A colour through a mask, which is empty again after it ---
static inline v128_t over(v128_t o, v128_t c, v128_t a) {
  const v128_t full = wasm_i16x8_splat(255), half = wasm_i16x8_splat(128);
  v128_t a0 = wasm_u16x8_extend_low_u8x16(a), a1 = wasm_u16x8_extend_high_u8x16(a);
  v128_t x = wasm_i16x8_add(wasm_i16x8_add(wasm_i16x8_mul(wasm_u16x8_extend_low_u8x16(o), wasm_i16x8_sub(full, a0)), wasm_i16x8_mul(c, a0)), half);
  v128_t y = wasm_i16x8_add(wasm_i16x8_add(wasm_i16x8_mul(wasm_u16x8_extend_high_u8x16(o), wasm_i16x8_sub(full, a1)), wasm_i16x8_mul(c, a1)), half);
  x = wasm_u16x8_shr(wasm_i16x8_add(x, wasm_u16x8_shr(x, 8)), 8);
  y = wasm_u16x8_shr(wasm_i16x8_add(y, wasm_u16x8_shr(y, 8)), 8);
  return wasm_u8x16_narrow_i16x8(x, y);
}

API(ink) void ink(int m, u32 colour) {
  const v128_t whole = wasm_i32x4_splat((int)colour), c = wasm_u16x8_extend_low_u8x16(whole), zero = wasm_i32x4_splat(0), full = wasm_i8x16_splat(-1);
  const int x0 = imax(drawn[m].x0, 0) & ~15, x1 = imin(drawn[m].x1, px - 1), y1 = imin(drawn[m].y1, px - 1);
  for (int y = imax(drawn[m].y0, 0); y <= y1; y++) {
    u8 *a = mask[m] + y * ACROSS;
    u32 *o = out + y * px;
    for (int x = x0; x <= x1; x += 16) {
      const v128_t v = wasm_v128_load(a + x);
      if (!wasm_v128_any_true(v)) continue;
      wasm_v128_store(a + x, zero);
      if (x + 16 <= px && wasm_i8x16_all_true(wasm_i8x16_eq(v, full))) {           // (all of it: nothing of what was there is left)
        for (int i = 0; i < 16; i += 4) wasm_v128_store(o + x + i, whole);
        continue;
      }
      if (x + 16 <= px) {
        const v128_t lo = wasm_i8x16_shuffle(v, v, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3), b = wasm_i8x16_shuffle(v, v, 4, 4, 4, 4, 5, 5, 5, 5, 6, 6, 6, 6, 7, 7, 7, 7);
        const v128_t d = wasm_i8x16_shuffle(v, v, 8, 8, 8, 8, 9, 9, 9, 9, 10, 10, 10, 10, 11, 11, 11, 11), hi = wasm_i8x16_shuffle(v, v, 12, 12, 12, 12, 13, 13, 13, 13, 14, 14, 14, 14, 15, 15, 15, 15);
        wasm_v128_store(o + x, over(wasm_v128_load(o + x), c, lo));
        wasm_v128_store(o + x + 4, over(wasm_v128_load(o + x + 4), c, b));
        wasm_v128_store(o + x + 8, over(wasm_v128_load(o + x + 8), c, d));
        wasm_v128_store(o + x + 12, over(wasm_v128_load(o + x + 12), c, hi));
        continue;
      }
      u8 w[16] __attribute__((aligned(16)));
      wasm_v128_store(w, v);
      for (int i = x; i < px; i++) {
        const u32 q = w[i - x], p = 255 - q, was = o[i];
        u32 to = 0;
        for (int s = 0; s < 32; s += 8) {
          u32 t = (was >> s & 255) * p + (colour >> s & 255) * q + 128;
          to |= (t + (t >> 8) >> 8 & 255) << s;
        }
        o[i] = to;
      }
    }
    wasm_v128_store(a + px, zero);      // (what ran over the end of the row)
  }
  fresh(m);
}

// A mask emptied without any of it being seen
API(wipe) void wipe(int m) {
  for (int y = imax(drawn[m].y0, 0); y <= imin(drawn[m].y1, px - 1); y++) __builtin_memset(mask[m] + y * ACROSS, 0, ACROSS);
  fresh(m);
}

// --- Lines: each piece with round ends, so that pieces join; how much of a dot is covered goes by how far its middle is from the
// line's. Where two pieces meet, the more of the two counts, so a line is one line ---
static void piece(int m, float ax, float ay, float bx, float by, float hw) {
  const float r = hw + 0.5f, x0 = fmin_(ax, bx) - r, x1 = fmax_(ax, bx) + r, y0 = fmin_(ay, by) - r, y1 = fmax_(ay, by) + r;
  if (!(x1 >= 0 && y1 >= 0 && x0 <= px - 1 && y0 <= px - 1)) return;
  const int j0 = imax(up(y0), 0), j1 = imin(down(y1), px - 1), l0 = imax(up(x0), 0), l1 = imin(down(x1), px - 1);
  if (j0 > j1 || l0 > l1) return;
  const float dx = bx - ax, dy = by - ay, l2 = dx * dx + dy * dy, inv = l2 > 1e-9f ? 1 / l2 : 0;
  const int steep = abs_(dy) > 1e-3f;
  const float lean = steep ? dx / dy : 0, half = steep ? r * sqrt_(l2) / abs_(dy) : 0;
  const v128_t vdx = wasm_f32x4_splat(dx), vdy = wasm_f32x4_splat(dy), zero = wasm_f32x4_splat(0), one = wasm_f32x4_splat(1);
  const v128_t vr = wasm_f32x4_splat(r * 255 + 0.5f), all = wasm_f32x4_splat(255), top = wasm_f32x4_splat(fmin_(1, 2 * hw) * 255 + 0.5f);
  const v128_t along = wasm_f32x4_make(0, 1, 2, 3), four = wasm_f32x4_splat(4), tx = wasm_f32x4_splat(dx * inv);
  touch(m, l0, j0, l1, j1);
  for (int j = j0; j <= j1; j++) {
    int i0 = l0, i1 = l1;
    const float uy = j - ay;
    if (steep) {
      const float at = ax + uy * lean;
      i0 = imax(i0, up(at - half)); i1 = imin(i1, down(at + half));
    }
    if (i0 > i1) continue;
    u8 *o = mask[m] + j * ACROSS;
    v128_t ux = wasm_f32x4_add(wasm_f32x4_splat(i0 - ax), along);
    const v128_t ty = wasm_f32x4_splat(uy * dy * inv), vuy = wasm_f32x4_splat(uy);
    for (int i = i0; i <= i1; i += 4, ux = wasm_f32x4_add(ux, four)) {
      const v128_t t = wasm_f32x4_pmin(one, wasm_f32x4_pmax(zero, wasm_f32x4_add(wasm_f32x4_mul(ux, tx), ty)));
      const v128_t ex = wasm_f32x4_sub(ux, wasm_f32x4_mul(t, vdx)), ey = wasm_f32x4_sub(vuy, wasm_f32x4_mul(t, vdy));
      const v128_t d = wasm_f32x4_sqrt(wasm_f32x4_add(wasm_f32x4_mul(ex, ex), wasm_f32x4_mul(ey, ey)));
      const v128_t c = wasm_f32x4_pmin(top, wasm_f32x4_pmax(zero, wasm_f32x4_sub(vr, wasm_f32x4_mul(d, all))));
      v128_t w = wasm_i32x4_trunc_sat_f32x4(c);
      w = wasm_i16x8_narrow_i32x4(w, w);
      w = wasm_u8x16_narrow_i16x8(w, w);
      wasm_v128_store32_lane(o + i, wasm_u8x16_max(w, wasm_v128_load32_zero(o + i)), 0);
    }
  }
}

// A piece of a dash: cut off square where the dash begins (from) or ends (to)
static void dash(int m, float ax, float ay, float bx, float by, float hw, int from, int to) {
  const float r = hw + 0.5f, x0 = fmin_(ax, bx) - r, x1 = fmax_(ax, bx) + r, y0 = fmin_(ay, by) - r, y1 = fmax_(ay, by) + r;
  if (!(x1 >= 0 && y1 >= 0 && x0 <= px - 1 && y0 <= px - 1)) return;
  const int j0 = imax(up(y0), 0), j1 = imin(down(y1), px - 1), i0 = imax(up(x0), 0), i1 = imin(down(x1), px - 1);
  const float dx = bx - ax, dy = by - ay, len = sqrt_(dx * dx + dy * dy);
  if (j0 > j1 || i0 > i1 || len < 1e-4f) return;
  const float cx = dx / len, cy = dy / len, top = fmin_(1, 2 * hw);
  touch(m, i0, j0, i1, j1);
  for (int j = j0; j <= j1; j++) for (int i = i0; i <= i1; i++) {
    const float ux = i - ax, uy = j - ay, a = ux * cx + uy * cy, s = abs_(ux * cy - uy * cx);
    if (s >= r) continue;
    float d = s, k = 1;
    if (a < 0 && !from) d = sqrt_(ux * ux + uy * uy);
    if (a > len && !to) d = sqrt_((i - bx) * (i - bx) + (j - by) * (j - by));
    if (from) k *= fmax_(0, fmin_(1, a + 0.5f));
    if (to) k *= fmax_(0, fmin_(1, len - a + 0.5f));
    const int c = (int)(fmax_(0, fmin_(top, r - d)) * k * 255 + 0.5f);
    u8 *o = mask[m] + j * ACROSS + i;
    if (c > *o) *o = c;
  }
}

// The basemap's lines, as web/map-worker.js writes them down: their box, their kind and class, where their points are (counted in
// floats from the first line's) and where each stretch of one begins
struct line { float box[4]; int kind, cls, at, n, starts, stretches; };

static inline float X(float x) { return (x - X0) * K - 0.5f; }
static inline float Y(float y) { return (Y1 - y) * K - 0.5f; }

static inline int near(const float *b, float pad) {
  const float s = px / K;
  return b[2] >= X0 - pad && b[0] <= X0 + s + pad && b[3] >= Y1 - s - pad && b[1] <= Y1 + pad;
}

// How far a dashed line has got: what is left of the dash, or of the gap, that it is in, which of the two that is, and whether the dash begins here
struct dashes { float left; int draws, from; };

// The next piece of one: dashes of so many dots (on), so many between them (off)
static void dashed(struct dashes *s, float x, float y, float u, float v, float hw, float on, float off) {
  const float len = sqrt_((u - x) * (u - x) + (v - y) * (v - y));
  if (len <= 0) return;
  // (far off the square there is nothing to draw: only where in its pattern it comes out)
  if ((x < -40 && u < -40) || (y < -40 && v < -40) || (x > px + 40 && u > px + 40) || (y > px + 40 && v > px + 40)) {
    float go = len - s->left;
    if (go < 0) s->left -= len;
    else {
      s->draws = !s->draws;
      const float round = on + off;
      go -= down(go / round) * round;
      for (;;) {
        const float is = s->draws ? on : off;
        if (go < is) { s->left = is - go; break; }
        go -= is;
        s->draws = !s->draws;
      }
      s->from = 0;
    }
    return;
  }
  float done = 0;
  while (done < len) {
    const float step = fmin_(s->left, len - done), e = done + step;
    const int ends = s->left <= len - done;
    if (s->draws) dash(0, x + (u - x) * done / len, y + (v - y) * done / len, x + (u - x) * e / len, y + (v - y) * e / len, hw, s->from, ends);
    s->from = 0;
    s->left -= step;
    done = e;
    if (ends) { s->draws = !s->draws; s->left = s->draws ? on : off; s->from = s->draws; }
  }
}

// Those of some kinds (a bit each) up to a class: width, and dashes (on, off; on = 0: none), in dots
API(strokes) int strokes(const struct line *l, int n, const float *xy, const int *starts, u32 kinds, int most, float width, float on, float off, float pad) {
  const float hw = width / 2;
  int any = 0;
  for (; n-- > 0; l++) {
    if (!(kinds >> l->kind & 1) || l->cls > most || !near(l->box, pad)) continue;
    any = 1;
    for (int s = 0; s < l->stretches; s++) {
      const int a = starts[l->starts + s], b = s + 1 < l->stretches ? starts[l->starts + s + 1] : l->n;
      const float *p = xy + l->at + 2 * a;
      struct dashes is = {on, 1, 1};
      float x = X(p[0]), y = Y(p[1]);
      for (int i = a + 1; i < b; i++) {
        p += 2;
        const float u = X(p[0]), v = Y(p[1]);
        if (on > 0) dashed(&is, x, y, u, v, hw, on, off); else piece(0, x, y, u, v, hw);
        x = u; y = v;
      }
    }
  }
  return any;
}

// --- Water: what lies inside an odd number of rings. Each ring's edges say, dot by dot along a row, how much of it is right of
// them; added up along the row that is how much of each dot is inside ---
static void edge(float x0, float y0, float x1, float y1) {
  if (y0 == y1) return;
  float dir = 1;
  if (y0 > y1) { float t = x0; x0 = x1; x1 = t; t = y0; y0 = y1; y1 = t; dir = -1; }
  if (y1 <= 0 || y0 >= px) return;
  const float dxdy = (x1 - x0) / (y1 - y0);
  if (y0 < 0) { x0 -= y0 * dxdy; y0 = 0; }
  if (y1 > px) y1 = px;
  float x = x0;
  const int j1 = imin(up(y1), px);
  for (int j = down(y0); j < j1; j++) {
    float *a = area[j];
    const float dy = fmin_(j + 1, y1) - fmax_(j, y0), next = x + dxdy * dy, d = dy * dir;
    float l = fmin_(x, next), r = fmax_(x, next);
    x = next;
    if (r <= 0) { a[0] += d; continue; }
    if (l >= px) continue;
    if (l < 0 || r > px) {              // over an end of the row: the part beyond it counts as at that end
      const float w = r - l, before = fmax_(0, -l) / w, after = fmax_(0, r - px) / w;
      a[0] += d * before;
      const float in = d * (1 - before - after);
      l = fmax_(l, 0); r = fmin_(r, px);
      if (in == 0) continue;
      const int i = down(l), e = up(r);
      if (e <= i + 1) { const float f = 0.5f * (l + r) - i; a[i] += in - in * f; a[i + 1] += in * f; continue; }
      const float s = 1 / (r - l);
      float was = 0;
      for (int q = i; q < e; q++) {     // (how much of the row's dot q is right of it, so far)
        const float p0 = fmax_(l, q), p1 = fmin_(r, q + 1), part = (p1 - p0) * s, f = 0.5f * (p0 + p1) - q;
        a[q] += in * (part * (1 - f) + was);
        was = part * f;
      }
      a[e] += in * was;
      continue;
    }
    const int i = down(l), e = up(r);
    if (e <= i + 1) { const float f = 0.5f * (l + r) - i; a[i] += d - d * f; a[i + 1] += d * f; continue; }
    const float s = 1 / (r - l), f0 = l - i, a0 = 0.5f * s * (1 - f0) * (1 - f0), f1 = r - e + 1, am = 0.5f * s * f1 * f1;
    a[i] += d * a0;
    if (e == i + 2) a[i + 1] += d * (1 - a0 - am);
    else {
      const float a1 = s * (1.5f - f0);
      a[i + 1] += d * (a1 - a0);
      for (int q = i + 2; q < e - 1; q++) a[q] += d * s;
      a[e - 1] += d * (1 - a1 - (e - i - 3) * s - am);
    }
    a[e] += d * am;
  }
}

// A ring's rows into a mask: the parts inside it added to it, or (odd) turned over
static void inside(u8 *to, int j0, int j1, int odd) {
  for (int j = j0; j <= j1; j++) {
    float *a = area[j];
    u8 *o = to + j * ACROSS;
    v128_t so = wasm_f32x4_splat(0);
    const v128_t zero = wasm_f32x4_splat(0), full = wasm_f32x4_splat(255), half = wasm_f32x4_splat(0.5f);
    for (int x = 0; x < px; x += 4) {
      v128_t v = wasm_v128_load(a + x);
      if (wasm_v128_any_true(v)) {
        wasm_v128_store(a + x, zero);
        v = wasm_f32x4_add(v, wasm_i32x4_shuffle(zero, v, 0, 4, 5, 6));
        v = wasm_f32x4_add(v, wasm_i32x4_shuffle(zero, v, 0, 1, 4, 5));
        v = wasm_f32x4_add(v, so);
        so = wasm_i32x4_shuffle(v, v, 3, 3, 3, 3);
      } else v = so;
      v = wasm_f32x4_pmin(full, wasm_f32x4_mul(wasm_f32x4_abs(v), full));       // 0 to 255
      v128_t w = wasm_i32x4_trunc_sat_f32x4(wasm_f32x4_add(v, half));
      w = wasm_i16x8_narrow_i32x4(w, w);
      w = wasm_u8x16_narrow_i16x8(w, w);
      const u32 c = (u32)wasm_i32x4_extract_lane(w, 0);
      if (!c) continue;
      if (c == 0xffffffffu && odd) {
        u32 q;
        __builtin_memcpy(&q, o + x, 4);
        q = ~q;
        __builtin_memcpy(o + x, &q, 4);
        continue;
      }
      for (int i = 0; i < 4; i++) {
        const int p = c >> 8 * i & 255, q = o[x + i], both = (p * q + 127) / 255;
        o[x + i] = odd ? p + q - 2 * both : p + q - both;
      }
    }
    for (int x = px & ~3; x < px + 4; x += 4) wasm_v128_store(a + x, zero);
    wasm_v128_store(o + px, wasm_i32x4_splat(0));
  }
}

// The rings' boxes, class, whether one is the edge of what the map has, and where their points are
struct ring { float box[4]; int cls, outline, at, n; };

API(rings) int rings(const struct ring *g, int n, const float *xy, int most, int outline, float pad) {
  int any = 0;
  for (; n-- > 0; g++) {
    if (g->cls > most || (outline && !g->outline) || !near(g->box, pad)) continue;
    any = 1;
    // (where it is, in dots from the square's corner; nothing of a ring that is all to one side is in it)
    const float y0 = (Y1 - g->box[3]) * K, y1 = (Y1 - g->box[1]) * K, x0 = (g->box[0] - X0) * K, x1 = (g->box[2] - X0) * K;
    if (y1 <= 0 || y0 >= px || x0 >= px || x1 <= 0) continue;
    const float *p = xy + g->at;
    float x = (p[2 * g->n - 2] - X0) * K, y = (Y1 - p[2 * g->n - 1]) * K;
    for (int i = 0; i < g->n; i++, p += 2) {
      const float u = (p[0] - X0) * K, v = (Y1 - p[1]) * K;
      if (x < px || u < px) edge(x, y, u, v);
      x = u; y = v;
    }
    const int j0 = imax(down(y0), 0), j1 = imin(up(y1), px) - 1;
    touch(0, 0, j0, px - 1, j1);
    inside(mask[0], j0, j1, !outline);
  }
  return any;
}

// --- The detail (tools/topo/detail.py): lines and areas as they are in a cell of its file, which is unpacked by then. n bytes at p are a
// group of them; (x, y) is the cell's south-west corner on the map's grid, unit how many metres a step is ---
static inline u32 count_(const u8 **p, const u8 *end) {
  u32 v = 0;
  for (int s = 0; *p < end && s < 32; s += 7) { const u8 b = *(*p)++; v |= (u32)(b & 127) << s; if (b < 128) return v; }
  *p = end;
  return 0;
}
static inline int leg_(const u8 **p, const u8 *end) { const u32 v = count_(p, end); return (int)(v >> 1) ^ -(int)(v & 1); }

// Where each of the lines (named) or areas of a group is, for who wants only those near a place: six numbers each, at to: where it begins and ends in the
// group, and its box in steps: west, south, east, north. How many of them there are
API(boxes) int boxes(const u8 *p, int n, int named, int *to) {
  const u8 *const start = p, *const end = p + n;
  int got = 0;
  for (; p < end; got++, to += 6) {
    to[0] = (int)(p - start);
    if (named) count_(&p, end);
    int left = (int)count_(&p, end), x = leg_(&p, end), y = leg_(&p, end), x0 = x, x1 = x, y0 = y, y1 = y;
    while (--left > 0 && p < end) {
      x += leg_(&p, end); y += leg_(&p, end);
      x0 = imin(x0, x); x1 = imax(x1, x); y0 = imin(y0, y); y1 = imax(y1, y);
    }
    to[1] = (int)(p - start); to[2] = x0; to[3] = y0; to[4] = x1; to[5] = y1;
  }
  return got;
}

// Lines, into mask 0: their width, and dashes (as in strokes()), in dots
API(trace) void trace(const u8 *p, int n, float x, float y, float unit, float width, float on, float off) {
  const u8 *end = p + n;
  const float hw = width / 2, k = unit * K, ox = (x - X0) * K - 0.5f, oy = (Y1 - y) * K - 0.5f;
  while (p < end) {
    count_(&p, end);                    // (its name: the names' business)
    int left = (int)count_(&p, end), gx = leg_(&p, end), gy = leg_(&p, end);
    struct dashes is = {on, 1, 1};
    float u = ox + gx * k, v = oy - gy * k;
    while (--left > 0 && p < end) {
      gx += leg_(&p, end); gy += leg_(&p, end);
      const float a = ox + gx * k, b = oy - gy * k;
      if (on > 0) dashed(&is, u, v, a, b, hw, on, off); else piece(0, u, v, a, b, hw);
      u = a; v = b;
    }
  }
}

// Areas: their rings' edges. Those of several cells add up to one, until spread() makes a mask of them; or they are taken away (sign -1). With a
// dot more on every side than the square has, so that where one ends is seen at the square's own edge too
API(ground) void ground(const u8 *p, int n, float x, float y, float unit, int sign) {
  const u8 *end = p + n;
  const float k = unit * K, ox = (x - X0) * K + 1, oy = (Y1 - y) * K + 1;
  px += 2;
  while (p < end) {
    int left = (int)count_(&p, end), gx = leg_(&p, end), gy = leg_(&p, end);
    const float u0 = ox + gx * k, v0 = oy - gy * k;
    float u = u0, v = v0;
    while (--left > 0 && p < end) {
      gx += leg_(&p, end); gy += leg_(&p, end);
      const float a = ox + gx * k, b = oy - gy * k;
      if (u < px || a < px) { if (sign > 0) edge(u, v, a, b); else edge(a, b, u, v); }
      u = a; v = b;
    }
    if (u < px || u0 < px) { if (sign > 0) edge(u, v, u0, v0); else edge(u0, v0, u, v); }
  }
  px -= 2;
}

// How much of each dot of a row is inside them, or (rest) isn't: 16 dots at once
static inline v128_t summed(v128_t v, v128_t *so) {             // four dots' own parts, and what is left of them
  const v128_t zero = wasm_f32x4_splat(0);
  v = wasm_f32x4_add(v, wasm_i32x4_shuffle(zero, v, 0, 4, 5, 6));
  v = wasm_f32x4_add(v, wasm_i32x4_shuffle(zero, v, 0, 1, 4, 5));
  v = wasm_f32x4_add(v, *so);
  *so = wasm_i32x4_shuffle(v, v, 3, 3, 3, 3);
  return v;
}
static inline v128_t bytes_(v128_t v, int rest) {               // 0 to 255
  const v128_t zero = wasm_f32x4_splat(0), full = wasm_f32x4_splat(255);
  v = wasm_f32x4_pmin(full, wasm_f32x4_mul(rest ? wasm_f32x4_pmax(zero, v) : wasm_f32x4_abs(v), full));
  return wasm_i32x4_trunc_sat_f32x4(wasm_f32x4_add(rest ? wasm_f32x4_sub(full, v) : v, wasm_f32x4_splat(0.5f)));
}

// What is inside them, or (rest) what isn't, into mask 0; and, when it is asked for, where that begins and ends into mask 1: a line of two dots
// or so, which so has neither the cells' sides in it nor what two areas have in common. 0: there is nothing of it here; else what there is
API(spread) int spread(int rest, int rim) {
  static u8 wide[(SIDE + 2) * ACROSS + 32] __attribute__((aligned(16)));
  const v128_t zero = wasm_i32x4_splat(0);
  v128_t any = zero;
  for (int j = 0; j < px + 2; j++) {
    float *a = area[j];
    u8 *o = wide + j * ACROSS;
    v128_t so = zero, flat = zero;
    int fresh_ = 1;
    for (int x = 0; x < px + 2; x += 16) {
      v128_t p = wasm_v128_load(a + x), q = wasm_v128_load(a + x + 4), r = wasm_v128_load(a + x + 8), s = wasm_v128_load(a + x + 12);
      if (!wasm_v128_any_true(wasm_v128_or(wasm_v128_or(p, q), wasm_v128_or(r, s)))) {        // (no edge here: all as the dot before)
        if (fresh_) { flat = wasm_i8x16_splat((char)wasm_i32x4_extract_lane(bytes_(so, rest), 0)); fresh_ = 0; }
        wasm_v128_store(o + x, flat);
        any = wasm_v128_or(any, flat);
        continue;
      }
      wasm_v128_store(a + x, zero); wasm_v128_store(a + x + 4, zero); wasm_v128_store(a + x + 8, zero); wasm_v128_store(a + x + 12, zero);
      p = bytes_(summed(p, &so), rest); q = bytes_(summed(q, &so), rest); r = bytes_(summed(r, &so), rest); s = bytes_(summed(s, &so), rest);
      const v128_t w = wasm_u8x16_narrow_i16x8(wasm_i16x8_narrow_i32x4(p, q), wasm_i16x8_narrow_i32x4(r, s));
      wasm_v128_store(o + x, w);
      any = wasm_v128_or(any, w);
      fresh_ = 1;
    }
    if (!(px + 2 & 15)) wasm_v128_store(a + px + 2, zero);      // (an edge at the very end says so in the dot after it)
  }
  if (!wasm_v128_any_true(any)) return 0;
  for (int m = 0; m <= !!rim; m++) touch(m, 0, 0, px - 1, px - 1);
  for (int j = 0; j < px; j++) {
    const u8 *a = wide + (j + 1) * ACROSS + 1;
    u8 *o = mask[0] + j * ACROSS, *l = mask[1] + j * ACROSS;
    for (int x = 0; x < px; x += 16) {
      wasm_v128_store(o + x, wasm_v128_load(a + x));
      if (!rim) continue;
      const v128_t e = wasm_v128_load(a + x + 1), w = wasm_v128_load(a + x - 1), u = wasm_v128_load(a + x - ACROSS), d = wasm_v128_load(a + x + ACROSS);
      const v128_t h = wasm_v128_or(wasm_u8x16_sub_sat(e, w), wasm_u8x16_sub_sat(w, e)), v = wasm_v128_or(wasm_u8x16_sub_sat(u, d), wasm_u8x16_sub_sat(d, u));
      wasm_v128_store(l + x, wasm_u8x16_max(h, v));
    }
    wasm_v128_store(o + px, zero);
    if (rim) wasm_v128_store(l + px, zero);
  }
  return 1;
}

// Whether there is anything in mask 0
API(any) int any_(void) {
  for (int y = imax(drawn[0].y0, 0); y <= imin(drawn[0].y1, px - 1); y++) {
    const u8 *a = mask[0] + y * ACROSS;
    v128_t some = wasm_i32x4_splat(0);
    for (int x = 0; x < px; x += 16) some = wasm_v128_or(some, wasm_v128_load(a + x));
    if (wasm_v128_any_true(some)) return 1;
  }
  return 0;
}

// What is in the two masks now, kept: later masks are let through only where the first of them was (through()), and the second comes back (back())
static u8 kept[2][SIDE * ACROSS] __attribute__((aligned(16)));
API(keep) void keep(void) { __builtin_memcpy(kept, mask, sizeof kept); }
API(through) void through(void) {
  for (int m = 0; m < 2; m++) for (int y = imax(drawn[m].y0, 0); y <= imin(drawn[m].y1, px - 1); y++) {
    u8 *a = mask[m] + y * ACROSS;
    const u8 *k = kept[0] + y * ACROSS;
    for (int x = 0; x < px; x += 16) {
      const v128_t v = wasm_v128_load(a + x), w = wasm_v128_load(k + x), one = wasm_i16x8_splat(255);
      const v128_t l = wasm_i16x8_add(wasm_i16x8_mul(wasm_u16x8_extend_low_u8x16(v), wasm_u16x8_extend_low_u8x16(w)), one);
      const v128_t h = wasm_i16x8_add(wasm_i16x8_mul(wasm_u16x8_extend_high_u8x16(v), wasm_u16x8_extend_high_u8x16(w)), one);
      wasm_v128_store(a + x, wasm_u8x16_narrow_i16x8(wasm_u16x8_shr(l, 8), wasm_u16x8_shr(h, 8)));
    }
    wasm_v128_store(a + px, wasm_i32x4_splat(0));
  }
}
API(back) void back(void) { __builtin_memcpy(mask[1], kept[1], sizeof kept[1]); touch(1, 0, 0, px - 1, px - 1); }

// --- The heights (the radio's height map, its docs/spec/navigate.md 9): blocks of 2.4 km, each a tile of 160 m squares and up to
// nine of 32 m squares, each tile's heights in a code of its own. As map.js's Topo and decodeTile() read them ---
#define T_BASE 15
#define T_SUB 3
#define T_FINE 25
#define T_RATIO 5
#define T_MAX 4095
#define EDGE 8
#define AFTER_RUN 16
#define MODELS 17

static const u8 RUN_BITS[32] = {0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 9, 10, 11, 12, 13, 14, 15};
static const int UNIT[8] = {1, 1, 1, 1, 3, 5, 7, 9};
static const u8 START[2][MODELS] = {{0, 4, 8, 16, 12, 10, 10, 10, 4, 8, 12, 24, 16, 12, 12, 12, 8}, {0, 2, 3, 5, 3, 2, 2, 2, 5, 5, 5, 10, 6, 5, 4, 4, 1}};

static struct { const u8 *b; u32 length, data; int step, west, north, sx, sy, across, bx, by; float blockM, baseM, fineM; } T;
static struct { int is; u16 h[(T_BASE + 1) * (T_BASE + 1)]; } coarse[2048];
static struct { int is; u16 h[(T_FINE + 1) * (T_FINE + 1)]; } fine_[16 * 16 * 9];

struct bits { const u8 *p, *end; u32 cur; int left, bad; };

static inline int bit(struct bits *b) {
  if (!b->left) {
    if (b->p >= b->end) { b->bad = 1; return 0; }
    b->cur = *b->p++;
    b->left = 8;
  }
  return b->cur >> --b->left & 1;
}

static inline int take(struct bits *b, int n) {
  int v = 0;
  while (n-- > 0) v = v << 1 | bit(b);
  return v;
}

static inline int rice(struct bits *b, int k) {
  int q = 0;
  while (q < 20 && bit(b)) q++;
  return q == 20 ? take(b, 13) : (q << k) + take(b, k);
}

static inline int rough(int r) { return r == 0 ? 0 : r < 3 ? 1 : r < 6 ? 2 : r < 11 ? 3 : r < 22 ? 4 : r < 34 ? 5 : r < 45 ? 6 : 7; }
static inline int hold(int v) { return v < 0 ? 0 : v > T_MAX ? T_MAX : v; }
static inline int iabs(int v) { return v < 0 ? -v : v; }

static int decode(const u8 *at, const u8 *end, u16 *s, int side, int fine) {
  struct bits b = {at, end, 0, 0, 0};
  int sum[MODELS], count[MODELS], run = 0;
  const int last = side - 1;
  for (int i = 0; i < MODELS; i++) { sum[i] = START[fine][i]; count[i] = 4; }
#define K_OF(c) ({ int k_ = 0; while ((count[c] << k_) < sum[c] && k_ < 12) k_++; k_; })
#define LEARN(c, size) do { const int z_ = (size); sum[c] += z_ > 2047 ? 2047 : z_; if (++count[c] >= 32) { sum[c] >>= 1; count[c] >>= 1; } } while (0)
  for (int y = 0; y < side; y++) {
    u16 *r = s + y * side;
    const u16 *u = r - side, *u2 = u - side;
    int x = 0;
    if (y == 0) r[x++] = hold(take(&b, 12));
    while (x < side) {
      int guess, model, unit, flat = 0;
      if (x == 0 || y == 0 || x == last || y == last) {
        int p1, p2, corner;
        if (x == 0 || (x == last && y != 0 && y != last)) {
          p1 = u[x]; p2 = y >= 2 ? u2[x] : p1; corner = y == last;
        } else {
          p1 = r[x - 1]; p2 = x >= 2 ? r[x - 2] : p1; corner = x == last;
        }
        const int c = rough(3 * iabs(p1 - p2));
        guess = hold(p1 + 7 * (p1 - p2) / 8);
        model = EDGE + c; unit = corner ? 1 : UNIT[c];
      } else {
        const int w = r[x - 1], n = u[x], nw = u[x - 1], ne = u[x + 1], ww = x >= 2 ? r[x - 2] : w, nn = y >= 2 ? u2[x] : n;
        const int c = rough(iabs(w - nw) + iabs(n - nw) + iabs(ne - n)), g = 14 * w + 9 * n - 4 * nw + 4 * ne - 3 * ww - 4 * nn + 8;
        guess = g < 0 ? 0 : hold(g >> 4);
        model = c; unit = UNIT[c]; flat = w;
      }
      if (model) {
        const int v = rice(&b, K_OF(model)), cnt = v & 1 ? -(v + 1) / 2 : v / 2;
        r[x++] = hold(guess + cnt * unit);
        LEARN(model, iabs(cnt));
        if (b.bad) return 0;
        continue;
      }
      const int room = side - 1 - x;    // flat ground inside the tile: a run at that height
      int len = 0, cut = 0;
      while (len < room) {
        const int block = 1 << RUN_BITS[run];
        if (bit(&b)) {
          if (len + block > room) len = room;
          else { len += block; if (run < 31) run++; }
          continue;
        }
        len += take(&b, RUN_BITS[run]);
        if (run > 0) run--;
        cut = 1;
        break;
      }
      if (len > room || (cut && len == room)) return 0;
      while (len-- > 0) r[x++] = flat;
      if (cut) {
        const int low = bit(&b), size = rice(&b, K_OF(AFTER_RUN));
        r[x++] = hold(low ? flat - size - 1 : flat + size + 1);
        LEARN(AFTER_RUN, size);
      }
      if (b.bad) return 0;
    }
  }
  return !b.bad;
}

static inline u32 g16(const u8 *p) { return p[0] | p[1] << 8; }
static inline u32 g24(const u8 *p) { return p[0] | p[1] << 8 | p[2] << 16; }
static inline u32 g32(const u8 *p) { return p[0] | p[1] << 8 | p[2] << 16 | (u32)p[3] << 24; }

// The file, all of it in memory. 1 when it is one this can read
API(topo) int topo(const u8 *b, u32 len) {
  T.b = 0;
  for (unsigned i = 0; i < sizeof coarse / sizeof *coarse; i++) coarse[i].is = -1;
  for (unsigned i = 0; i < sizeof fine_ / sizeof *fine_; i++) fine_[i].is = -1;
  if (len < 64 || g32(b) != 0x50544E54 || b[4] != 1 || b[18] != T_BASE || b[19] != T_SUB || b[22] != T_FINE || !b[5]) return 0;
  T.step = b[5]; T.west = (int)g32(b + 8); T.north = (int)g32(b + 12);
  T.sx = b[16]; T.sy = b[17]; T.across = b[20]; T.length = g32(b + 24); T.data = g32(b + 36);
  const int cell = g16(b + 6);
  if (T.length > len || cell % T_RATIO || T.data > T.length || !T.sx || !T.sy) return 0;
  T.bx = T.across * T.sx; T.by = b[21] * T.sy;
  T.baseM = cell; T.fineM = (float)cell / T_RATIO; T.blockM = cell * T_BASE;
  if (64 + 4 * (u32)T.across * b[21] > len) return 0;
  T.b = b;
  return 1;
}

struct block { int bx, by, mask; const u8 *codes; int len[10]; };

static int block(int bx, int by, struct block *o) {
  const u8 *b = T.b;
  const int sheet = by / T.sy * T.across + bx / T.sx, k = by % T.sy * T.sx + bx % T.sx, blocks = T.sx * T.sy;
  const u32 table = g32(b + 64 + sheet * 4);
  if (!table || table > T.data || T.data - table < (u32)(blocks + 1) * 3) return 0;
  const u32 at = g24(b + table + k * 3), end = g24(b + table + k * 3 + 3);
  if (at < T.data || end > T.length || end <= at || end - at < 4) return 0;
  const int m = g16(b + at);
  int n = 0, sum;
  for (int i = 0; i < 9; i++) n += m >> i & 1;
  if (m >> 9 || end - at < 4 + 2u * n) return 0;
  o->bx = bx; o->by = by; o->mask = m;
  sum = o->len[0] = g16(b + at + 2);
  for (int i = 0, j = 0; i < 9; i++) {
    o->len[i + 1] = m >> i & 1 ? (int)g16(b + at + 4 + 2 * j++) : 0;
    sum += o->len[i + 1];
  }
  o->codes = b + at + 4 + 2 * n;
  return sum <= (int)(end - at) - 4 - 2 * n;
}

// A tile's heights, row by row from the north: -1 the block's 160 m ones, 0 to 8 the fine ones. 0: it has none
static const u16 *tile(const struct block *b, int t) {
  if (!b->len[t + 1]) return 0;
  const int id = (b->by * T.bx + b->bx) * 10 + t + 1;
  int *is;
  u16 *h;
  if (t < 0) { const int i = (b->by & 31) << 6 | (b->bx & 63); is = &coarse[i].is; h = coarse[i].h; }
  else { const int i = ((b->by & 15) << 4 | (b->bx & 15)) * 9 + t; is = &fine_[i].is; h = fine_[i].h; }
  if (*is == id) return h;
  *is = -1;
  const u8 *at = b->codes;
  for (int i = 0; i < t + 1; i++) at += b->len[i];
  if (!decode(at, at + b->len[t + 1], h, t < 0 ? T_BASE + 1 : T_FINE + 1, t >= 0)) return 0;
  *is = id;
  return h;
}

// (for the tests: a tile's heights, or 0)
API(heights) const u16 *heights(int bx, int by, int t) {
  struct block b;
  return T.b && block(bx, by, &b) ? tile(&b, t) : 0;
}

// --- The contour lines through a tile's squares. A height h stands for h + half a step, so no corner is ever on a line; a saddle is
// told by the middle of its four corners. level[h]: how many lines are below that height ---
static u16 level[T_MAX + 1];
static int every_ = 0, step_ = 0;

static void lines(const u16 *h, int side, float x0, float y0, float cell, float hw, float hi, int without) {
  const float r = fmax_(hw, hi) + 1, step = T.step, half = step / 2;
  // only the squares that are in sight
  const int i0 = imax(0, down((-r - x0) / cell)), i1 = imin(side - 2, down((px + r - x0) / cell));
  const int j0 = imax(0, down((-r - y0) / cell)), j1 = imin(side - 2, down((px + r - y0) / cell));
  for (int j = j0; j <= j1; j++) {
    const u16 *p = h + j * side, *q = p + side;
    int la = level[p[i0]], ld = level[q[i0]];
    for (int i = i0; i <= i1; i++) {
      const int lb = level[p[i + 1]], lc = level[q[i + 1]], a_ = la, d_ = ld;
      la = lb; ld = lc;
      if (a_ == lb && a_ == lc && a_ == d_) continue;
      if (without && without >> (3 * (j / T_RATIO) + i / T_RATIO) & 1) continue;
      const int lo = imin(imin(a_, lb), imin(lc, d_)), up_ = imax(imax(a_, lb), imax(lc, d_));
      const float a = p[i] * step + half, b = p[i + 1] * step + half, c = q[i + 1] * step + half, d = q[i] * step + half;
      const float xa = x0 + i * cell, xb = xa + cell, ya = y0 + j * cell, yb = ya + cell;
      for (int n = lo + 1; n <= up_; n++) {
        const float L = n * every_;
        const int cs = (a_ >= n) << 3 | (lb >= n) << 2 | (lc >= n) << 1 | (d_ >= n), m = n % 5 == 0;
        const float w = m ? hi : hw;
#define TOP xa + (L - a) / (b - a) * cell, ya
#define RIGHT xb, ya + (L - b) / (c - b) * cell
#define BOTTOM xa + (L - d) / (c - d) * cell, yb
#define LEFT xa, ya + (L - a) / (d - a) * cell
        switch (cs) {
          case 1: case 14: piece(m, LEFT, BOTTOM, w); break;
          case 2: case 13: piece(m, BOTTOM, RIGHT, w); break;
          case 3: case 12: piece(m, LEFT, RIGHT, w); break;
          case 4: case 11: piece(m, TOP, RIGHT, w); break;
          case 6: case 9: piece(m, TOP, BOTTOM, w); break;
          case 7: case 8: piece(m, TOP, LEFT, w); break;
          case 5: case 10:
            if ((cs == 5) == ((a + b + c + d) / 4 > L)) { piece(m, TOP, LEFT, w); piece(m, BOTTOM, RIGHT, w); }
            else { piece(m, TOP, RIGHT, w); piece(m, LEFT, BOTTOM, w); }
            break;
        }
      }
    }
  }
}

// Every so many metres into mask 0, those of every fifth into mask 1; fine: by the 32 m squares where there are any. The grid's
// corner (ox, oy) is where the map's own coordinates begin on it; widths in dots
API(contours) void contours(int every, int fine, float width, float index, double ox, double oy) {
  if (!T.b || every <= 0) return;
  if (every != every_ || T.step != step_) {
    every_ = every; step_ = T.step;
    for (int i = 0; i <= T_MAX; i++) level[i] = (2 * i + 1) * T.step / (2 * every);
  }
  const float s = px / K, west = (float)(T.west - ox), north = (float)(T.north - oy);
  const int bx0 = down((X0 - west) / T.blockM), bx1 = down((X0 + s - west) / T.blockM);
  const int by0 = down((north - Y1) / T.blockM), by1 = down((north - Y1 + s) / T.blockM);
  for (int by = imax(0, by0 - 1); by <= imin(T.by - 1, by1 + 1); by++) for (int bx = imax(0, bx0 - 1); bx <= imin(T.bx - 1, bx1 + 1); bx++) {
    struct block b;
    if (!block(bx, by, &b)) continue;
    const float x0 = X(west + bx * T.blockM), y0 = Y(north - by * T.blockM);
    const int m = fine ? b.mask : 0;
    const u16 *h = tile(&b, -1);
    if (h) lines(h, T_BASE + 1, x0, y0, T.baseM * K, width / 2, index / 2, m);
    for (int f = 0; f < 9 && m; f++) {
      if (!(m >> f & 1) || !(h = tile(&b, f))) continue;
      lines(h, T_FINE + 1, x0 + f % 3 * T_FINE * T.fineM * K, y0 + f / 3 * T_FINE * T.fineM * K, T.fineM * K, width / 2, index / 2, 0);
    }
  }
}

// --- A tile of the sea floor's: a list of colours and 256 x 256 numbers in it, packed with zlib. What packs to is undone here
// (RFC 1950 and 1951), the topo is taken off its land as map_packs.py's bare() does it, and it goes to out() as it is seen ---
#define TILE 256
static u8 dots[TILE * TILE + 64];
static struct { u16 count[16], symbol[288]; } codes[2];
static u8 lengths[320];
static struct { const u8 *p, *end; u32 hold; int have, bad; } in;

static inline u32 more(int n) {         // n bits, the lowest first
  while (in.have < n) {
    if (in.p >= in.end) { in.bad = 1; return 0; }
    in.hold |= (u32)*in.p++ << in.have;
    in.have += 8;
  }
  const u32 v = in.hold & ((1u << n) - 1);
  in.hold >>= n; in.have -= n;
  return v;
}

static int table(int t, const u8 *len, int n) {
  u16 *count = codes[t].count, at[16];
  for (int i = 0; i < 16; i++) count[i] = 0;
  for (int i = 0; i < n; i++) count[len[i]]++;
  int left = 1;
  for (int i = 1; i < 16; i++) { left = left * 2 - count[i]; if (left < 0) return 0; }
  at[1] = 0;
  for (int i = 1; i < 15; i++) at[i + 1] = at[i] + count[i];
  for (int i = 0; i < n; i++) if (len[i]) codes[t].symbol[at[len[i]]++] = i;
  count[0] = 0;
  return 1;
}

static int symbol(int t) {
  int code = 0, first = 0, at = 0;
  const u16 *count = codes[t].count;
  for (int l = 1; l < 16; l++) {
    code |= more(1);
    if (in.bad) return -1;
    const int n = count[l];
    if (code - n < first) return codes[t].symbol[at + code - first];
    at += n; first = (first + n) << 1; code <<= 1;
  }
  return -1;
}

static int unpack(const u8 *p, int n) {
  static const u16 LB[29] = {3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258};
  static const u8 LE[29] = {0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0};
  static const u16 DB[30] = {1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577};
  static const u8 DE[30] = {0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13};
  static const u8 ORDER[19] = {16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15};
  if (n < 6 || (p[0] & 15) != 8 || (p[0] << 8 | p[1]) % 31 || p[1] & 32) return 0;
  in.p = p + 2; in.end = p + n; in.hold = 0; in.have = in.bad = 0;
  int at = 0, last;
  do {
    last = more(1);
    const int how = more(2);
    if (in.bad || how == 3) return 0;
    if (!how) {
      in.hold = 0; in.have = 0;
      if (in.end - in.p < 4) return 0;
      const int len = g16(in.p);
      if (len != (~g16(in.p + 2) & 0xffff) || in.end - in.p - 4 < len || at + len > TILE * TILE) return 0;
      in.p += 4;
      for (int i = 0; i < len; i++) dots[at++] = *in.p++;
      continue;
    }
    if (how == 1) {
      int i = 0;
      for (; i < 144; i++) lengths[i] = 8;
      for (; i < 256; i++) lengths[i] = 9;
      for (; i < 280; i++) lengths[i] = 7;
      for (; i < 288; i++) lengths[i] = 8;
      table(0, lengths, 288);
      for (i = 0; i < 30; i++) lengths[i] = 5;
      table(1, lengths, 30);
    } else {
      const int a = more(5) + 257, b = more(5) + 1, c = more(4) + 4;
      int i = 0;
      if (a > 286 || b > 30) return 0;
      for (; i < c; i++) lengths[ORDER[i]] = more(3);
      for (; i < 19; i++) lengths[ORDER[i]] = 0;
      if (in.bad || !table(0, lengths, 19)) return 0;
      for (i = 0; i < a + b;) {
        const int s = symbol(0);
        if (s < 0) return 0;
        if (s < 16) { lengths[i++] = s; continue; }
        if (s == 16 && !i) return 0;
        const int of = s == 16 ? lengths[i - 1] : 0;
        int times = s == 16 ? 3 + more(2) : s == 17 ? 3 + more(3) : 11 + more(7);
        if (in.bad || i + times > a + b) return 0;
        while (times--) lengths[i++] = of;
      }
      u8 far[30];
      for (i = 0; i < b; i++) far[i] = lengths[a + i];
      if (!lengths[256] || !table(0, lengths, a) || !table(1, far, b)) return 0;
    }
    for (;;) {
      int s = symbol(0);
      if (s < 0) return 0;
      if (s < 256) { if (at >= TILE * TILE) return 0; dots[at++] = s; continue; }
      if (s == 256) break;
      if ((s -= 257) >= 29) return 0;
      const int len = LB[s] + more(LE[s]);
      if ((s = symbol(1)) < 0 || s >= 30) return 0;
      const int back = DB[s] + more(DE[s]);
      if (in.bad || back > at || at + len > TILE * TILE) return 0;
      for (int i = 0; i < len; i++, at++) dots[at] = dots[at - back];
    }
  } while (!last);
  return at == TILE * TILE;
}

// The other colours the map can be shown in (colours.txt, map_packs.colours()): n of the tiles' own colours and what each becomes,
// the topo map's sea and what that becomes, what its paper and its ink become. web/map-worker.js writes them here
static struct { int n; u16 code[256]; u8 to[256][3], sea[3], becomes[3], paper[3], ink[3]; } other;
API(other) void *other_(void) { return &other; }

#define DRIES 0xE758                    // what dries at low water

static inline int packed(int r, int g, int b) { return r >> 3 << 11 | g >> 2 << 5 | b >> 3; }

// n: the tile's bytes at p. dark: in those other colours. 1 when it was a sound one: then it is in out(), 256 dots a side
API(sea) int sea(const u8 *p, int n, int dark) {
  static u16 stays[256], land200[256], land_[256], now[TILE * TILE];
  static u8 goes[256], black[256], dries[256];
  const int colours = n ? (p[0] ? p[0] : 256) : 0;
  if (!colours || n < 1 + 2 * colours || !unpack(p + 1 + 2 * colours, n - 1 - 2 * colours)) return 0;
  static const u8 LAND[2][3] = {{238, 236, 226}, {0, 0, 0}};
  const u8 *paper = dark ? other.paper : LAND[0], *dye = dark ? other.ink : LAND[1];
  int any = 0, bare = 0;
  for (int i = 0; i < 256; i++) {
    const int c = g16(p + 1 + 2 * (i < colours ? i : 0));
    const int r = c >> 11 << 3 | c >> 13, g = (c >> 5 & 63) << 2 | (c >> 9 & 3), b = (c & 31) << 3 | (c >> 2 & 7);
    const int bright = imax(r, imax(g, b));
    int own = -1;
    for (int k = 0; k < other.n; k++) if (other.code[k] == c) own = k;
    goes[i] = own < 0 && !(b >= r + 12 && b >= g - 30) && !(r - b >= 110 && 2 * (g - b) < r - b);
    int to = c;
    if (dark) {
      if (own >= 0) to = packed(other.to[own][0], other.to[own][1], other.to[own][2]);
      else if (iabs(r - other.sea[0]) <= 14 && iabs(g - other.sea[1]) <= 14 && iabs(b - other.sea[2]) <= 14)
        to = packed(other.becomes[0], other.becomes[1], other.becomes[2]);
      else {
        const int deep = 255 - ((77 * r + 150 * g + 29 * b) >> 8);
        int v[3];
        for (int k = 0; k < 3; k++) {   // (rounded down, below nothing too, as Python does it)
          const int d = (other.ink[k] - other.paper[k]) * deep;
          v[k] = other.paper[k] + (d >= 0 ? d / 255 : -((-d + 254) / 255));
        }
        to = packed(v[0], v[1], v[2]);
      }
    }
    // the land's colour, as dark as one this bright is under `top`; at 40 it is ink
    for (int w = 0; w < 2; w++) {
      const int top = w ? 200 : r - b >= 50 ? 165 : 140;
      const int f = bright >= top ? 32 : bright <= 40 ? 0 : (bright - 40) * 32 / (top - 40);
      int v[3];
      for (int k = 0; k < 3; k++) v[k] = dye[k] + (paper[k] - dye[k]) * f / 32;
      (w ? land200 : land_)[i] = packed(v[0], v[1], v[2]);
    }
    stays[i] = goes[i] ? land_[i] : to;
    black[i] = goes[i] && bright <= 80;
    dries[i] = own >= 0 && c == DRIES;
    if (dries[i] && i < colours) { if (!any) bare = to; any = 1; }
  }
  // by ink, its soft edge stays as grey as it is: where there is black beside it
  for (int y = 0; y < TILE; y++) {
    const u8 *d = dots + y * TILE, *a = y ? d - TILE : d, *u = y < TILE - 1 ? d + TILE : d;
    u16 *o = now + y * TILE;
    for (int x = 0; x < TILE; x++) {
      const int c = d[x];
      const int by = goes[c] && (black[c] || (x && black[d[x - 1]]) || (x < TILE - 1 && black[d[x + 1]]) || (a != d && black[a[x]]) || (u != d && black[u[x]]));
      o[x] = by ? land200[c] : stays[c];
    }
  }
  if (any) {                            // no land meets what dries: the coast is between, and what does is the soft edge of a line
    const int plain = packed(paper[0], paper[1], paper[2]);
    for (int y = 0; y < TILE; y++) for (int x = 0; x < TILE; x++) {
      const u8 *d = dots + y * TILE + x;
      if (goes[*d] && now[y * TILE + x] == plain &&
          ((x && dries[d[-1]]) || (x < TILE - 1 && dries[d[1]]) || (y && dries[d[-TILE]]) || (y < TILE - 1 && dries[d[TILE]]))) now[y * TILE + x] = bare;
    }
  }
  for (int i = 0; i < TILE * TILE; i++) {
    const u32 c = now[i];
    out[i] = 0xff000000u | ((c & 31) << 3 | (c >> 2 & 7)) << 16 | ((c >> 5 & 63) << 2 | (c >> 9 & 3)) << 8 | (c >> 11 << 3 | c >> 13);
  }
  return 1;
}
