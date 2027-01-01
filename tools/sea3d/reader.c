// reader.c - reading a square of the 3D sea floor, for the tablet's own processor: what tropo-pi/pi/sea3d/reader.js and
// web/sea3d-reader.js work out of one, in a fraction of their time. Those two say what is worked out and why, and stay: a
// browser that can't run this uses them, and tests/test_sea3d.js holds the two against each other.
//
// tools/sea3d/build.sh makes web/sea3d-wasm.js of it. Nothing here asks for memory or for anything of the browser's: the
// page writes a square's bytes to raw(), calls read(), and copies what it needs from where the others say.
#include <stdint.h>

#define CELLS 512
#define EDGE 6
#define S (CELLS + 1 + 2 * EDGE)
#define N (S * S)
#define NONE 65535
#define QUARTER (CELLS / 2)
#define HOLE 0xf7d0                     // -32000 as half a float
#define API(name) __attribute__((export_name(#name)))
#define BARE 251
#define BLANK 252
#define LANE 254
// a mesh of n pieces to a side: its corners, and those of its skirt
#define MESH(n) (((n) + 1) * ((n) + 1) + 4 * ((n) + 1))
#define PER (MESH(128) + MESH(64) + MESH(32) + MESH(16))
#define ACROSS (S + 4)                  // a row with two cells of nothing at either end

static uint8_t packed[3 * S * (S + 1)], bytes[3 * S * S], nothing[S], packed_up[S * (S + 1)], stood[N], packed_is[S * (S + 1)], what[N], trees[(N + 7) / 8];
static uint16_t ground[N], height[N], even[N], tall[N], mesh[2 * 4 * PER], low[4], high[4];
static uint8_t kind[N], lean[4 * N], holes[4];
static float off[16], base;
static uint32_t rows[2][S + 4][ACROSS];
static float mean[S + 4][ACROSS], many[S + 4][ACROSS];

API(raw) uint8_t *raw(void) { return packed; }
API(rawup) uint8_t *rawup(void) { return packed_up; }
API(rawis) uint8_t *rawis(void) { return packed_is; }
API(up) uint8_t *up_(void) { return stood; }
API(trees) uint8_t *trees_(void) { return trees; }
API(h) uint16_t *h_(void) { return ground; }
API(k) uint8_t *k_(void) { return kind; }
API(even) uint16_t *even_(void) { return even; }
API(lean) uint8_t *lean_(void) { return lean; }
API(tall) uint16_t *tall_(void) { return tall; }
API(mesh) uint16_t *mesh_(void) { return mesh; }
API(low) uint16_t *low_(void) { return low; }
API(high) uint16_t *high_(void) { return high; }
API(off) float *off_(void) { return off; }
API(holes) uint8_t *holes_(void) { return holes; }
API(base) float base_(void) { return base; }
API(size) int size_(void) { return sizeof packed; }

static inline float fabs_(float x) { return __builtin_fabsf(x); }
static inline float max_(float a, float b) { return a > b ? a : b; }
static inline float min_(float a, float b) { return a < b ? a : b; }
// How wide a cell is, in metres: 1, 2, 4... and half a metre for the level before the first
static inline float wide(int level) { return level < 0 ? 0.5f : (float)(1 << level); }

// --- The file: a grey picture's rows, each as its difference from what is beside it (PNG's filters) ---
static void unpack(const uint8_t *packed, uint8_t *bytes, int rows) {
  for (int y = 0; y < rows; y++) {
    const uint8_t *in = packed + y * (S + 1), how = *in++;
    uint8_t *restrict o = bytes + y * S;
    const uint8_t *restrict up = y ? o - S : nothing;
    if (how == 0) {
      for (int x = 0; x < S; x++) o[x] = in[x];
    } else if (how == 1) {
      for (int x = 0, l = 0; x < S; x++) o[x] = l = (in[x] + l) & 255;
    } else if (how == 2) {
      for (int x = 0; x < S; x++) o[x] = in[x] + up[x];
    } else if (how == 3) {
      for (int x = 0, l = 0; x < S; x++) o[x] = l = (in[x] + ((l + up[x]) >> 1)) & 255;
    } else {
      for (int x = 0, l = 0, c = 0; x < S; x++) {
        const int t = up[x], d = t > c ? t - c : c - t, e = l > c ? l - c : c - l, q = l + t - 2 * c, g = q < 0 ? -q : q;
        o[x] = l = (in[x] + (d <= e && d <= g ? l : e <= g ? t : c)) & 255;
        c = t;
      }
    }
  }
}

// What stands on the ground, buildings and trees (tools/ground/make.py): how many metres each number of stood[] stands for
static float stands(int c) { return c <= 120 ? c * 0.05f : c <= 200 ? 6 + (c - 120) * 0.125f : 16 + (c - 200); }
// What of it is shown: 1 the trees, 2 the buildings, 3 both. what[] says which is which (tools/ground/make.py): 0 a tree, 1 a building, and from 2 on how high the roof is
// that a tree hangs over. stood[] is left with what shows, and trees[] with a bit for each cell of which that is a tree
static void shown(int show) {
  for (int i = 0; i < (N + 7) / 8; i++) trees[i] = 0;
  for (int i = 0; i < N; i++) {
    const int w = what[i], tree = w != 1 && (show & 1);
    stood[i] = tree ? stood[i] : !(show & 2) || w == 0 ? 0 : w == 1 ? stood[i] : w;
    if (tree && stood[i]) trees[i >> 3] |= 1 << (i & 7);
  }
}
// height[], which all of the rest goes by, is the ground with that on it, so many times as high as it is (0: without it). The ground stays in ground[]
static void stand(float step, float times) {
  float more[256];
  for (int c = 0; c < 256; c++) more[c] = stands(c) * times / step;
  for (int i = 0; i < N; i++) {
    const int g = ground[i];
    const float h = (float)g + (times > 0 ? more[stood[i]] : 0) + 0.5f;
    height[i] = g == NONE ? NONE : h > NONE - 1 ? NONE - 1 : (int)h;
  }
}

// -> whether every cell has a height; and in *lane whether any is the shipping lane's
static int heights(int *lane) {
  const uint8_t *hi = bytes, *lo = bytes + N, *what = bytes + 2 * N;
  int whole = 1;
  for (int y = 0, i = 0; y < S; y++) {
    int run = 0;
    for (int x = 0; x < S; x++, i++) {
      const int z = hi[i] << 8 | lo[i];
      run += (z >> 1) ^ -(z & 1);
      ground[i] = (y ? ground[i - S] : 0) + run;
    }
  }
  int none = 0, lanes = 0;
  for (int i = 0; i < N; i++) {
    kind[i] = what[i];
    none |= ground[i] == NONE;
    lanes |= what[i] == LANE;
  }
  whole = !none;
  *lane = lanes;
  return whole;
}

// --- The heights the lines are drawn through: evened out over about six cells each way, none moved by more than it may ---

// Every cell the sum of the five in a row (or a column) round it, three times over each way. In whole numbers, which hold it:
// 65534 times five to the sixth
static void sums(uint32_t a[S + 4][ACROSS], uint32_t b[S + 4][ACROSS]) {
  for (int y = 2; y < S + 2; y++) {
    uint32_t one[ACROSS], two[ACROSS];
    one[0] = one[1] = one[S + 2] = one[S + 3] = two[0] = two[1] = two[S + 2] = two[S + 3] = 0;
    const uint32_t *restrict s = a[y];
    for (int x = 2; x < S + 2; x++) one[x] = s[x - 2] + s[x - 1] + s[x] + s[x + 1] + s[x + 2];
    for (int x = 2; x < S + 2; x++) two[x] = one[x - 2] + one[x - 1] + one[x] + one[x + 1] + one[x + 2];
    uint32_t *restrict o = b[y];
    for (int x = 2; x < S + 2; x++) o[x] = two[x - 2] + two[x - 1] + two[x] + two[x + 1] + two[x + 2];
  }
  uint32_t (*from)[ACROSS] = b, (*to)[ACROSS] = a;
  for (int r = 0; r < 3; r++) {
    for (int y = 2; y < S + 2; y++) {
      const uint32_t *restrict p = from[y - 2], *restrict q = from[y - 1], *restrict s = from[y], *restrict t = from[y + 1], *restrict u = from[y + 2];
      uint32_t *restrict o = to[y];
      for (int x = 2; x < S + 2; x++) o[x] = p[x] + q[x] + s[x] + t[x] + u[x];
    }
    uint32_t (*w)[ACROSS] = from;
    from = to;
    to = w;
  }
  // (three times: they are in a)
}
// The same with fractions, for as far again as the shipping lane wants: means of five, so that they stay as big as they were
static void means(float a[S + 4][ACROSS], int times) {
  static float b[S + 4][ACROSS];
  for (int r = 0; r < times; r++) {
    for (int y = 2; y < S + 2; y++) {
      const float *restrict s = a[y];
      float *restrict o = b[y];
      for (int x = 2; x < S + 2; x++) o[x] = (s[x - 2] + s[x - 1] + s[x] + s[x + 1] + s[x + 2]) * 0.2f;
    }
    for (int y = 2; y < S + 2; y++) {
      const float *restrict p = b[y - 2], *restrict q = b[y - 1], *restrict s = b[y], *restrict t = b[y + 1], *restrict u = b[y + 2];
      float *restrict o = a[y];
      for (int x = 2; x < S + 2; x++) o[x] = (p[x] + q[x] + s[x] + t[x] + u[x]) * 0.2f;
    }
  }
}

static void evened(int level, float step, float zero, int whole, int lane) {
  static const float LIM[12] = {0, 0, 0.2f, 0.35f, 0.6f, 1, 2, 4, 8, 16, 32, 64};
  static uint32_t of[2][S + 4][ACROSS];         // (how many there are to each sum, where some have none)
  const float lim = level >= 0 && level < 12 ? LIM[level] : 0;
  uint32_t (*a)[ACROSS] = rows[0], (*w)[ACROSS] = of[0];
  for (int y = 0; y < S; y++) {
    const uint16_t *restrict s = height + y * S;
    uint32_t *restrict o = a[y + 2];
    for (int x = 0; x < S; x++) o[x + 2] = s[x] == NONE ? 0 : s[x];
  }
  sums(a, rows[1]);
  // A square with every cell there has as many to each sum but along its edges, where they are the same in every row
  uint32_t edge[S];
  if (whole) {
    uint32_t p[S + 4], q[S + 4];
    for (int x = 0; x < S + 4; x++) p[x] = x >= 2 && x < S + 2;
    q[0] = q[1] = q[S + 2] = q[S + 3] = 0;
    for (int r = 0; r < 3; r++) {
      for (int x = 2; x < S + 2; x++) q[x] = p[x - 2] + p[x - 1] + p[x] + p[x + 1] + p[x + 2];
      for (int x = 2; x < S + 2; x++) p[x] = q[x];
    }
    for (int x = 0; x < S; x++) edge[x] = p[x + 2];
  } else {
    for (int y = 0; y < S; y++) {
      const uint16_t *restrict s = height + y * S;
      uint32_t *restrict o = w[y + 2];
      for (int x = 0; x < S; x++) o[x + 2] = s[x] != NONE;
    }
    sums(w, of[1]);
  }
  if (lane) {
    for (int y = 0; y < S; y++) {
      for (int x = 0; x < S; x++) {
        mean[y + 2][x + 2] = a[y + 2][x + 2];
        many[y + 2][x + 2] = whole ? edge[y] * edge[x] : w[y + 2][x + 2];
      }
    }
    means(mean, 7);
    means(many, 7);
  }
  // How far each kind of cell may be moved: so much, and so much more for each metre of depth
  float at[256], more[256];
  for (int i = 0; i < 256; i++) at[i] = more[i] = 0;
  at[6] = at[10] = at[11] = 0.5f;
  more[6] = more[10] = more[11] = 0.01f;
  at[LANE] = 0.2f;
  more[LANE] = 0.008f;
  const float one = 1 / step;
  for (int y = 0; y < S; y++) {
    const uint16_t *restrict s = height + y * S;
    const uint8_t *restrict k = kind + y * S;
    const uint32_t *restrict p = a[y + 2] + 2, *restrict n = w[y + 2] + 2;
    uint16_t *restrict o = even + y * S;
    float m[S], rough[S];
    if (whole) for (int x = 0; x < S; x++) m[x] = (float)p[x] / (float)(edge[y] * edge[x]);
    else for (int x = 0; x < S; x++) m[x] = (float)p[x] / max_(1, (float)n[x]);
    if (lane) {
      for (int x = 0; x < S; x++) {
        if (k[x] != LANE || s[x] == NONE) continue;
        const float t = min_(1, max_(0, (zero - s[x] * step - 100) / 200));
        m[x] = m[x] * (1 - t) + mean[y + 2][x + 2] / many[y + 2][x + 2] * t;
      }
    }
    for (int x = 0; x < S; x++) rough[x] = at[k[x]] + max_(0, zero - s[x] * step) * more[k[x]];
    for (int x = 0; x < S; x++) {
      const float d = s[x], deep = zero - d * step;
      const float most = max_(rough[x], lim > 0 ? lim : min_(0.2f, 0.1f + max_(0, deep - 30) * 0.0015f)) * one;
      const float by = m[x] - d, v = d + (by > most ? most : by < -most ? -most : by) + 0.5f;
      // (what has no lines on it stays as it is: the plain map, a rough shape, and where there is nothing)
      const int same = (s[x] == NONE) | (k[x] == BLANK) | (k[x] == BARE) | ((level > 6) & (k[x] == 9));
      o[x] = same ? s[x] : (int)v;
    }
  }
}

// --- What the light needs: how a cell leans, how it stands up from what is round it, and its bush ---
// (where buildings and trees are drawn, how high they are goes in the bush's place: half a metre of the picture to a step, twice that number, and one more for a tree)
static void leans(int level, float step, float times) {
  uint8_t more[256];
  for (int c = 0; c < 256; c++) more[c] = 2 * (int)min_(127, stands(c) * times * 2 + 0.5f);
  const float u = step / wide(level), g = u / 0.9f / 6;
  static int32_t line[3][S + 2];
  for (int y = 0; y < S; y++) {
    const uint16_t *restrict c = height + y * S, *up = y ? c - S : c, *under = y < S - 1 ? c + S : c;
    const uint16_t *from[3] = {up, c, under};
    // the three rows, with their ends once more at either side, and each cell without a height told by NONE still
    for (int r = 0; r < 3; r++) {
      const uint16_t *restrict f = from[r];
      int32_t *restrict t = line[r];
      for (int x = 0; x < S; x++) t[x + 1] = f[x];
      t[0] = t[1];
      t[S + 1] = t[S];
    }
    const int32_t *restrict a = line[0], *restrict b = line[1], *restrict e = line[2];
    const uint8_t *restrict k = kind + y * S, *restrict t = stood + y * S;
    uint8_t *restrict o = lean + 4 * y * S;
    uint32_t *restrict w = (uint32_t *)o;
    for (int x = 0; x < S; x++) {
      const int m = b[x + 1];
#define AT(l, i) ((l)[i] == NONE ? m : (l)[i])
      const int nw = AT(a, x), nn = AT(a, x + 1), ne = AT(a, x + 2), ww = AT(b, x), ee = AT(b, x + 2);
      const int sw = AT(e, x), ss = AT(e, x + 1), se = AT(e, x + 2);
#undef AT
      const float ew = (0.275f * (float)(ee - ww) + 0.0375f * (float)(ne - nw + 4 * (ee - ww) + se - sw)) * u;
      const float ns = (0.275f * (float)(nn - ss) + 0.0375f * (float)(nw - sw + 4 * (nn - ss) + ne - se)) * u;
      const float rise = (float)(4 * (4 * m - ww - ee - nn - ss) + 2 * (nn + ss + ee + ww) - 2 * (nw + ne + sw + se)) * g;
      const uint32_t p = (int)(128 + 127 * (ew / (1 + fabs_(ew)))), q = (int)(128 + 127 * (ns / (1 + fabs_(ns))));
      const uint32_t s = (int)(128 + 127 * (rise > 1 ? 1 : rise < -1 ? -1 : rise));
      const int i = y * S + x, tree = trees[i >> 3] >> (i & 7) & 1;
      const uint32_t bush = k[x] >= 16 && k[x] < BARE ? k[x] - 16 : times > 0 && more[t[x]] ? more[t[x]] | tree : 0;
      w[x] = (m == NONE ? 0x808080 : p | q << 8 | s << 16) | bush << 24;
    }
  }
}

// --- What it is drawn with: each quarter's lowest and highest, its holes, four meshes, and how far they stray ---

// A mesh's corner: the mean of the nine cells round it, half a piece apart (none: *there = 0)
static inline float corner(int i, int half, int *there) {
  const int up = half * S;
  float a = 0, w = 0;
#define ADD(j, g) { const int d = even[j]; if (d != NONE) { a += (float)((g) * d); w += (g); } }
  ADD(i, 4) ADD(i - half, 2) ADD(i + half, 2) ADD(i - up, 2) ADD(i + up, 2)
  ADD(i - up - half, 1) ADD(i - up + half, 1) ADD(i + up - half, 1) ADD(i + up + half, 1)
#undef ADD
  *there = w > 0;
  return w > 0 ? a / w : 0;
}

static void parts(void) {
  static float m[4][(CELLS / 8 + 1) * (CELLS / 8 + 1)];
  for (int q = 0; q < 4; q++) {
    int lo = NONE, hi = 0, gone = 0;
    for (int r = 0; r < 4; r++) off[4 * q + r] = 0;
    for (int p = 0; p < 4; p++) {
      const int side = CELLS / 4, x0 = EDGE + (q & 1) * QUARTER + (p & 1) * side, y0 = EDGE + (q >> 1) * QUARTER + (p >> 1) * side;
      int least = NONE, most = -1;
      for (int y = y0; y <= y0 + side; y++) {
        const uint16_t *restrict s = height + y * S + x0, *restrict v = even + y * S + x0;
        for (int x = 0; x <= side; x++) {
          const int d = s[x];
          least = d < least ? d : least;
          most = d != NONE && d > most ? d : most;
          gone |= v[x] == NONE;
        }
      }
      if (most < 0) continue;           // (nothing there at all)
      lo = least < lo ? least : lo;
      hi = most > hi ? most : hi;
      for (int r = 0; r < 4; r++) {
        const int jump = 2 << r, n = side / jump, half = jump / 2 < EDGE ? jump / 2 : EDGE;
        for (int y = 0; y <= n; y++) {
          for (int x = 0; x <= n; x++) {
            int there;
            const float c = corner((y0 + y * jump) * S + x0 + x * jump, half, &there);
            m[r][y * (n + 1) + x] = there ? c : (float)least;
          }
        }
        float sum = 0;
        int num = 0;
        const float part = 1.0f / jump;
        for (int y = 0; y < side; y += 3) {
          const uint16_t *restrict v = even + (y0 + y) * S + x0;
          const int j = y >> (r + 1);
          const float b = (float)(y & (jump - 1)) * part;
          const float *restrict t = m[r] + j * (n + 1), *restrict u = t + n + 1;
          for (int x = 0; x < side; x += 3) {
            if (v[x] == NONE) continue;
            const int i = x >> (r + 1);
            const float a = (float)(x & (jump - 1)) * part;
            const float g = (t[i] * (1 - a) + t[i + 1] * a) * (1 - b) + (u[i] * (1 - a) + u[i + 1] * a) * b - (float)v[x];
            sum += g * g;
            num++;
          }
        }
        const float o = num ? 2.5f * __builtin_sqrtf(sum / (float)num) : 0;
        if (o > off[4 * q + r]) off[4 * q + r] = o;
      }
    }
    low[q] = lo;
    high[q] = hi;
    holes[q] = gone;
  }
}

static inline uint32_t slope(int d, float steep) {
  const float a = min_(1, fabs_((float)d) * steep);
  const int q = (int)(127 * __builtin_sqrtf(a) + 0.5f);
  return (d < 0 ? -q : q) & 255;
}

static void meshes(int level, float step) {
  const float steep = step / (16 * wide(level)) / 4;
  for (int q = 0; q < 4; q++) {
    const int x0 = EDGE + (q & 1) * QUARTER, y0 = EDGE + (q >> 1) * QUARTER;
    uint16_t *o = mesh + 2 * q * PER;
    for (int r = 0; r < 4; r++) {
      const int jump = 2 << r, n = QUARTER / jump, half = jump / 2 < EDGE ? jump / 2 : EDGE;
      uint16_t *const from = o;
      for (int y = 0; y <= n; y++) {
        const int cy = y0 + y * jump;
        const uint16_t *restrict row = even + cy * S, *restrict above = even + (cy > 8 ? cy - 8 : 0) * S;
        const uint16_t *restrict under = even + (cy + 8 < S ? cy + 8 : S - 1) * S;
        for (int x = 0; x <= n; x++) {
          const int cx = x0 + x * jump, c = row[cx];
          int there = 1, h = c;
          if (r || c == NONE) {         // (the finest has the cells as they are)
            const float a = corner(cy * S + cx, half, &there);
            h = (int)(a + 0.5f);
          }
          *o++ = there ? h : low[q];
          const int e = row[cx + 8 < S ? cx + 8 : S - 1], w = row[cx > 8 ? cx - 8 : 0], u = above[cx], d = under[cx];
          *o++ = slope(e == NONE || w == NONE ? 0 : e - w, steep) | slope(u == NONE || d == NONE ? 0 : u - d, steep) << 8;
        }
      }
      // the skirt: the corners along each side once more, in the order that view.js has them
      for (int side = 0; side < 4; side++) {
        for (int i = 0; i <= n; i++) {
          const int at = side == 0 ? i : side == 1 ? n * (n + 1) + i : side == 2 ? i * (n + 1) : i * (n + 1) + n;
          *o++ = from[2 * at];
          *o++ = from[2 * at + 1];
        }
      }
    }
  }
}

// The heights in metres from the square's middle one, as halves of a float: what the chip keeps them as
static void talls(float step, float zero) {
  int lo = NONE, hi = -1;
  for (int q = 0; q < 4; q++) {
    if (low[q] > high[q]) continue;
    lo = low[q] < lo ? low[q] : lo;
    hi = high[q] > hi ? high[q] : hi;
  }
  base = hi >= 0 ? __builtin_floorf((float)(lo + hi) / 2 * step - zero + 0.5f) : 0;
  const float less = zero + base;
  for (int i = 0; i < N; i++) {
    union { float f; uint32_t u; } a = {(float)even[i] * step - less};
    const uint32_t u = a.u & 0x7fffffff, s = a.u >> 16 & 0x8000;
    const uint32_t t = u < 0x38800000 ? 0 : (u - 0x38000000 + 0x1000) >> 13;
    tall[i] = even[i] == NONE ? HOLE : s | t;
  }
}

// --- What the page calls ---
static int whole, lane;
// A square's file as it was written to raw(); with up, what stands on it from rawup(), of which show says what shows; with is, which of that is a tree, from rawis()
// (without: nobody knows, and it all counts as buildings). The page may put other heights in h() after this, and before the next
API(open) void open_(int up, int is, int show) {
  unpack(packed, bytes, 3 * S);
  whole = heights(&lane);
  if (!up) return;
  unpack(packed_up, stood, S);
  if (is) unpack(packed_is, what, S);
  else for (int i = 0; i < N; i++) what[i] = 1;
  shown(is ? show : 2);
}
// (times: how many times as high as they are the buildings and trees are to be; 0: there are none)
API(work) void work(int level, float step, float zero, float times) {
  stand(step, times);
  evened(level, step, zero, whole, lane);
  leans(level, step, times);
  parts();
  meshes(level, step);
  talls(step, zero);
}
// What a painting needs once more, from a square's heights and kinds as they were given (h, k; and up and trees)
API(again) void again(int level, float step, float zero, float times) {
  int none = 0, lanes = 0;
  for (int i = 0; i < N; i++) {
    none |= ground[i] == NONE;
    lanes |= kind[i] == LANE;
  }
  stand(step, times);
  evened(level, step, zero, !none, lanes);
  leans(level, step, times);
}
