// Movement network: what it sees, its forward pass, and playing with it. Included by search.cpp.
//
// The network decides every QUANT frames. It sees the tiles around Samus, never the room number, and
// everything is mirrored so that she always faces right. The order to carry out ("reach that door")
// arrives as the distance map of the search, computed from the same tiles.
namespace {
const int QUANT = 4, VW = 25, VH = 21, VC = 21, VN = 128, NA = 217;
const int CROP = 9, H1 = 32, H2 = 64, HF = 256;
enum { T_SOLID = 1, T_SLOPE = 2, T_HFLIP = 4, T_VFLIP = 8, T_HALF = 16, T_SHOOT = 32, T_BOMB = 64, T_SPIKE = 128, T_DOOR = 256,
       T_CRUMBLE = 512, T_LIQUID = 1024, T_ENEMY = 2048, T_FROZEN = 4096, T_SHOT = 8192, T_GOAL = 16384, T_OUT = 32768,
       T_GRAPPLE = 1 << 16, T_SUPER = 1 << 17, T_POWER = 1 << 18, T_LOCK = 1 << 19 };  // wants the grapple beam, a super missile, a power bomb; the coloured door to open

struct View {
  uint32_t bits[VH * VW];
  int8_t dist[VH * VW];  // how much closer to the goal than Samus, in steps of 1/8 tile
  float vec[VN];
  bool mirror;
};
int g_last[3];  // the last three actions, as seen by the network (not mirrored: button words)

std::unordered_map<uint64_t, DistMap> view_cache;
const DistMap &view_map() {
  uint64_t th = hash_tiles();
  Caps cap = {u16(0x9a4), P.weapon_mask & 4 ? u16(0x9ca) > 0 : 0, P.weapon_mask & 8 ? u16(0x9ce) > 0 : 0};
  uint64_t key = th ^ (uint64_t)(cap.items | cap.supers << 16 | cap.pbs << 17) * 0x9E3779B97F4A7C15ull;
  auto it = view_cache.find(key);
  if (it != view_cache.end()) return it->second;
  if (view_cache.size() > 500) view_cache.clear();
  DistMap &m = view_cache[key];
  m.w = u16(0x7a5);
  m.h = u16(0x7a7);
  static uint32_t keep[4096];
  memcpy(keep, g_effort, sizeof keep);  // what this search has learned is not part of the picture
  memset(g_effort, 0, sizeof g_effort);
  flood(m, W + 0x10002, W + 0x16402, cap, targets.data(), targets.size(), false, true);
  memcpy(g_effort, keep, sizeof keep);
  return m;
}

uint32_t tile_bits(int i, int w, int n) {
  int type = 0, bts = 0;
  const uint8_t *ty = W + 0x10002, *bt = W + 0x16402;
  for (int hop = 0; hop < 8; hop++) {
    type = ty[2 * i + 1] >> 4;
    bts = bt[i];
    if (type == 5 && bts) i += (int8_t)bts;
    else if (type == 0xd && bts) i += (int8_t)bts * w;
    else break;
    if (i < 0 || i >= n) return T_SOLID;
  }
  switch (type) {
    case 1: return T_SLOPE | (bts & 0x40 ? T_HFLIP : 0) | (bts & 0x80 ? T_VFLIP : 0) | ((bts & 31) < 5 ? T_HALF : 0);
    case 2: return T_SPIKE;
    case 9: return T_DOOR;
    case 0xa: return T_SPIKE | T_SOLID | (bts == 3 ? T_GRAPPLE : 0);
    case 0xb: return T_CRUMBLE | T_SOLID;
    case 0xc:
      if (bts == 8 || bts == 9 || bts == 0x4c || bts == 0x4d) return T_POWER | T_SOLID;
      if (bts == 0xa || bts == 0xb || (bts >= 0x48 && bts < 0x4c)) return T_SUPER | T_SOLID;
      return bts < 8 || (bts >= 0x40 && bts < 0x48) ? T_SHOOT | T_SOLID : T_SOLID;
    case 0xf: return T_BOMB | T_SOLID;
    case 0xe: return T_GRAPPLE | T_SOLID;
    case 8: return T_SOLID;
  }
  return 0;
}

inline int flip(int btn) { return (btn & ~(LT | RT)) | (btn & LT ? RT : 0) | (btn & RT ? LT : 0); }

int samus_distance(const DistMap &m) {
  int tx = std::clamp(s16(0xaf6) >> 4, 0, m.w - 1), ty = std::clamp(s16(0xafa) >> 4, 0, m.h - 1), r = (u16(0xb00) - 1) >> 4, best = 60000;
  for (int dy = -r; dy <= r; dy++)
    if (ty + dy >= 0 && ty + dy < m.h) best = std::min<int>(best, m.d[(ty + dy) * m.w + tx]);
  return best;
}

void look(View &v) {
  const DistMap &m = view_map();
  int w = m.w, h = m.h, n = w * h, x = s16(0xaf6), y = s16(0xafa), cx = x >> 4, cy = y >> 4, here = samus_distance(m), wet = liquid_row();
  v.mirror = u8(0xa1e) == 4;
  int type = u16(0x196e), fy = type == 6 ? s16(0x195e) : type == 2 || type == 4 ? s16(0x1962) : -1;
  int liquid = fy < 0 ? 1 << 20 : fy / 16;
  static uint32_t raw[VH][VW];
  for (int j = 0; j < VH; j++)
    for (int i = 0; i < VW; i++) {
      int tx = cx + i - VW / 2, ty = cy + j - VH / 2, at = j * VW + (v.mirror ? VW - 1 - i : i);
      if (tx < 0 || tx >= w || ty < 0 || ty >= h) { raw[j][i] = T_OUT; v.dist[at] = -127; continue; }
      int t = ty * w + tx, d = m.d[t];
      uint32_t b = tile_bits(t, w, n);
      if (v.mirror && (b & T_SLOPE)) b ^= T_HFLIP;
      if (ty > liquid) b |= T_LIQUID;
      if (d <= 2) b |= T_GOAL;
      raw[j][i] = b;
      v.dist[at] = d >= 59000 ? -127 : std::clamp((here - d) * 4, -127, 127);
    }
  auto box = [&](int ex, int ey, int rx, int ry, uint32_t bit) {
    int x0 = ((ex - rx) >> 4) - cx + VW / 2, x1 = ((ex + rx) >> 4) - cx + VW / 2, y0 = ((ey - ry) >> 4) - cy + VH / 2, y1 = ((ey + ry) >> 4) - cy + VH / 2;
    for (int j = std::max(0, y0); j <= std::min(VH - 1, y1); j++)
      for (int i = std::max(0, x0); i <= std::min(VW - 1, x1); i++) raw[j][i] |= bit;
  };
  for (int k = 0; k < 32; k++) {
    int e = 0xf78 + 64 * k;
    if (!u16(e) || (u16(e + 0xe) & 0x400)) continue;
    box(s16(e + 2), s16(e + 6), u16(e + 0xa), u16(e + 0xc), frozen(k) || (u16(e + 0xe) & 0x8000) ? T_FROZEN : T_ENEMY);
  }
  for (int k = 0; k < 18; k++) {
    int id = u16(0x1997 + 2 * k);
    if (id && id != 0xf337 && id != 0xf381) box(s16(0x1a4b + 2 * k), s16(0x1a93 + 2 * k), 4, 4, T_SHOT);
  }
  int lock = P.lock_arg >= 0 ? lock_plm() : -1, lock_id = lock < 0 ? 0 : u16(0x1c37 + 2 * lock), lx = 0, ly = 0;
  if (lock >= 0) {
    int at = u16(0x1c87 + 2 * lock) / 2;
    lx = at % w, ly = at / w;
    bool wall = eye_door(lock_id) || (lock_id - 0xc85a) / 6 % 4 < 2;  // in a side wall: four tiles down, else four across
    for (int q = 0; q < 4; q++) {
      int i = lx + (wall ? 0 : q) - cx + VW / 2, j = ly + (wall ? q : 0) - cy + VH / 2;
      if (i >= 0 && i < VW && j >= 0 && j < VH) raw[j][i] |= T_LOCK;
    }
  }
  for (int j = 0; j < VH; j++)
    for (int i = 0; i < VW; i++) v.bits[j * VW + (v.mirror ? VW - 1 - i : i)] = raw[j][i];

  float *f = v.vec;
  memset(f, 0, sizeof v.vec);
  int k = 0, sx = x & 15, mt = u8(0xa1f);
  if (v.mirror) sx = 15 - sx;
  f[k++] = sx / 16.0f;
  f[k++] = (y & 15) / 16.0f;
  f[k++] = u16(0xb42) / 4.0f + u16(0xb44) / 262144.0f;
  f[k++] = u16(0xb46) / 4.0f;
  float vy = u16(0xb2e) + u16(0xb2c) / 65536.0f;
  f[k++] = (u16(0xb36) == 1 ? vy : -vy) / 5;
  f[k++] = u16(0xb36) == 1;
  f[k++] = u16(0xb36) == 2;
  f[k++] = u16(0xb00) / 20.0f;
  f[k++] = std::min(here, 200) / 100.0f;
  f[k++] = here < 8;
  f[k++] = std::min(1.0f, u16(0xcd0) / 60.0f);
  f[k++] = (u8(0xb3f) & 7) / 4.0f;
  f[k++] = u16(0xa68) > 0;
  f[k++] = u16(0x18a8) > 0;
  f[k++] = u16(0x18aa) > 0;
  f[k++] = u16(0xcd2) > 0;
  f[k++] = std::min(1.0f, u16(0x9c2) / 300.0f);
  f[k++] = wet < h && cy > wet;  // slowed down
  f[k++] = std::min(16, (int)u8(0xa96)) / 8.0f;
  for (int bit : {0x1, 0x2, 0x4, 0x8, 0x20, 0x100, 0x200, 0x1000, 0x2000}) f[k++] = (u16(0x9a2) & bit) > 0;
  for (int bit : {0x1, 0x2, 0x4, 0x8, 0x1000}) f[k++] = (u16(0x9a6) & bit) > 0;
  // Where the distance map leads: position after 3, 6 and 12 steps downhill.
  int px = std::clamp(cx, 0, w - 1), py = std::clamp(cy, 0, h - 1), r = (u16(0xb00) - 1) >> 4, y0 = py;
  for (int dy = -r; dy <= r; dy++)
    if (y0 + dy >= 0 && y0 + dy < h && m.d[(y0 + dy) * w + px] < m.d[py * w + px]) py = y0 + dy;
  for (int s = 1; s <= 12; s++) {
    int i = py * w + px, d = m.d[i], bx = px, by = py;
    if (px > 0 && m.d[i - 1] < d) d = m.d[i - 1], bx = px - 1, by = py;
    if (px < w - 1 && m.d[i + 1] < d) d = m.d[i + 1], bx = px + 1, by = py;
    if (py > 0 && m.d[i - w] < d) d = m.d[i - w], bx = px, by = py - 1;
    if (py < h - 1 && m.d[i + w] < d) d = m.d[i + w], bx = px, by = py + 1;
    px = bx, py = by;
    if (s == 3 || s == 6 || s == 12) f[k++] = (v.mirror ? cx - px : px - cx) / 6.0f, f[k++] = (py - cy) / 6.0f;
  }
  for (int a : g_last) {
    int b = v.mirror ? flip(a) : a;
    for (int bit : {LT, RT, UP, DN, A, B, X, L, R}) f[k++] = (b & bit) > 0;
  }
  if (mt < 28) f[k + mt] = 1;
  k += 28;
  // Weapons: what is selected, what may be used, the rope, the coloured door.
  int sel = u16(0x9d2), side = v.mirror ? -1 : 1, mis = P.weapon_mask & 2 ? u16(0x9c6) : 0, sup = P.weapon_mask & 4 ? u16(0x9ca) : 0;
  if (sel < 5) f[k + sel] = 1;
  k += 5;
  f[k++] = std::min(mis, 20) / 20.0f, f[k++] = mis > 0;
  f[k++] = std::min(sup, 5) / 5.0f, f[k++] = sup > 0;
  f[k++] = (P.weapon_mask & 8) && u16(0x9ce);
  f[k++] = (P.weapon_mask & 16) && (u16(0x9a2) & 0x4000);
  bool rope = hanging();
  f[k++] = rope;
  f[k++] = rope ? u16(0xcfe) / 64.0f : 0;
  f[k++] = rope ? side * std::clamp((s16(0xd08) - x) / 64.0f, -2.0f, 2.0f) : 0;
  f[k++] = rope ? std::clamp((s16(0xd0c) - y) / 64.0f, -2.0f, 2.0f) : 0;
  for (int a : g_last) f[k++] = (a & SEL) > 0;
  if (lock >= 0) {
    f[k] = lock_hits_left() / 5.0f;
    f[k + 1] = side * std::clamp((lx - cx) / 8.0f, -2.0f, 2.0f), f[k + 2] = std::clamp((ly - cy) / 8.0f, -2.0f, 2.0f);
    f[k + (eye_door(lock_id) || lock_id >= 0xc88a ? 3 : lock_id >= 0xc872 ? 4 : 5)] = 1;  // missiles, super missile, power bomb
  }
}

// Actions: left/right x up/down x A x B x X x shoulder button, and one for the next weapon.
int act_buttons(int a, bool mirror) {
  if (a == NA - 1) return SEL;
  const int lr[3] = {0, LT, RT}, ud[3] = {0, UP, DN}, sh[3] = {0, L, R};
  int b = lr[a % 3] | ud[a / 3 % 3] | (a / 9 % 2 ? A : 0) | (a / 18 % 2 ? B : 0) | (a / 36 % 2 ? X : 0) | sh[a / 72];
  return mirror ? flip(b) : b;
}
int button_act(int b, bool mirror) {
  if (b & SEL) return NA - 1;
  if (mirror) b = flip(b);
  return (b & LT ? 1 : b & RT ? 2 : 0) + 3 * (b & UP ? 1 : b & DN ? 2 : 0) + 9 * !!(b & A) + 18 * !!(b & B) + 36 * !!(b & X) + 72 * (b & L ? 1 : b & R ? 2 : 0);
}

// ---- forward pass ---------------------------------------------------------------------------
// conv 3x3 stride 2 (VC -> H1), conv 3x3 stride 2 (H1 -> H2), joined with the raw middle CROP x CROP
// tiles and the vector; two hidden layers; action logits and one value. Rectified linear throughout.
const int C1H = (VH - 1) / 2, C1W = (VW - 1) / 2, C2H = (C1H - 1) / 2, C2W = (C1W - 1) / 2;
const int FLAT = C2H * C2W * H2 + CROP * CROP * VC + VN;
struct Net {
  std::vector<float> mem;
  const float *c1, *b1, *c2, *b2, *f1, *g1, *f2, *g2, *o, *go;
  static size_t size() {
    return 9 * VC * H1 + H1 + 9 * H1 * H2 + H2 + (size_t)FLAT * HF + HF + HF * HF + HF + HF * (NA + 1) + NA + 1;
  }
  void set(const float *w) {
    mem.assign(w, w + size());
    const float *p = mem.data();
    auto take = [&](size_t n) { const float *q = p; p += n; return q; };
    c1 = take(9 * VC * H1), b1 = take(H1), c2 = take(9 * H1 * H2), b2 = take(H2), f1 = take((size_t)FLAT * HF), g1 = take(HF);
    f2 = take(HF * HF), g2 = take(HF), o = take(HF * (NA + 1)), go = take(NA + 1);
  }
} net;

inline void axpy(float *__restrict y, const float *__restrict x, float a, int n) {
  for (int i = 0; i < n; i++) y[i] += a * x[i];
}
// Adds one input value to every output it reaches: weights are laid out [ky][kx][in][out].
inline void scatter(float *out, int oh, int ow, int oc, const float *w, int ic, int y, int x, int c, float v) {
  for (int oy = std::max(0, (y - 1) / 2); oy * 2 <= y && oy < oh; oy++)
    if (y - oy * 2 < 3)
      for (int ox = std::max(0, (x - 1) / 2); ox * 2 <= x && ox < ow; ox++)
        if (x - ox * 2 < 3) axpy(out + (oy * ow + ox) * oc, w + (((y - oy * 2) * 3 + x - ox * 2) * ic + c) * oc, v, oc);
}
void forward(const View &v, float *logits, float &value) {
  static float a1[C1H * C1W * H1], a2[C2H * C2W * H2], h1[HF], h2[HF], out[NA + 1];
  for (int i = 0; i < C1H * C1W; i++) memcpy(a1 + i * H1, net.b1, sizeof(float) * H1);
  for (int i = 0; i < C2H * C2W; i++) memcpy(a2 + i * H2, net.b2, sizeof(float) * H2);
  memcpy(h1, net.g1, sizeof h1);
  memcpy(h2, net.g2, sizeof h2);
  memcpy(out, net.go, sizeof out);
  const float *crop = net.f1 + (size_t)C2H * C2W * H2 * HF, *vec = crop + (size_t)CROP * CROP * VC * HF;
  for (int y = 0; y < VH; y++)
    for (int x = 0; x < VW; x++) {
      int i = y * VW + x, cy = y - (VH - CROP) / 2, cx = x - (VW - CROP) / 2;
      bool mid = cy >= 0 && cy < CROP && cx >= 0 && cx < CROP;
      auto put = [&](int c, float a) {
        scatter(a1, C1H, C1W, H1, net.c1, VC, y, x, c, a);
        if (mid) axpy(h1, crop + (size_t)((cy * CROP + cx) * VC + c) * HF, a, HF);
      };
      for (uint32_t b = v.bits[i]; b; b &= b - 1) put(__builtin_ctz(b), 1);
      if (v.dist[i]) put(VC - 1, v.dist[i] / 32.0f);
    }
  for (int y = 0; y < C1H; y++)
    for (int x = 0; x < C1W; x++)
      for (int c = 0; c < H1; c++)
        if (float a = a1[(y * C1W + x) * H1 + c]; a > 0) scatter(a2, C2H, C2W, H2, net.c2, H1, y, x, c, a);
  for (int i = 0; i < C2H * C2W * H2; i++) if (a2[i] > 0) axpy(h1, net.f1 + (size_t)i * HF, a2[i], HF);
  for (int i = 0; i < VN; i++) if (v.vec[i] != 0) axpy(h1, vec + (size_t)i * HF, v.vec[i], HF);
  for (int i = 0; i < HF; i++) if (h1[i] > 0) axpy(h2, net.f2 + i * HF, h1[i], HF);
  for (int i = 0; i < HF; i++) if (h2[i] > 0) axpy(out, net.o + i * (NA + 1), h2[i], NA + 1);
  memcpy(logits, out, sizeof(float) * NA);
  value = out[NA];
}

int sample(const float *lg, float temp, float *logp = nullptr) {
  float mx = *std::max_element(lg, lg + NA), p[NA], sum = 0;
  int a = std::max_element(lg, lg + NA) - lg;
  for (int i = 0; i < NA; i++) sum += p[i] = expf((lg[i] - mx) / std::max(temp, 1e-3f));
  if (temp > 0) {
    float t = rng.unit() * sum;
    for (a = 0; a < NA - 1 && (t -= p[a]) >= 0; a++) {}
  }
  if (logp) *logp = logf(std::max(p[a] / sum, 1e-12f));
  return a;
}

void push_last(int b) { g_last[2] = g_last[1], g_last[1] = g_last[0], g_last[0] = b; }

// One step of the network inside a search: a few decisions in a row.
void net_plan(Plan &done, int decisions, float temp, Status &r) {
  View v;
  float lg[NA], val;
  while (decisions-- > 0 && r == RUNNING && done.n < MAXSEG) {
    look(v);
    forward(v, lg, val);
    int b = act_buttons(sample(lg, temp), v.mirror), k = 0;
    for (; k < QUANT && r == RUNNING; k++) sm_step(b, 1, 0), r = status();
    if (done.n && done.s[done.n - 1].btn == b) done.s[done.n - 1].n += k;
    else done.add(b, k);
    push_last(b);
  }
}
}  // namespace

extern "C" {
struct Record {  // where to write what happened; any pointer may be null
  uint32_t *bits;
  int8_t *dist;
  float *vec;
  int16_t *act;
  float *here, *value, *logp;
  int32_t *xy;
  uint16_t *buttons;
};

int policy_sizes(int32_t *out) {
  const int v[] = {QUANT, VH, VW, VC, VN, NA, CROP, H1, H2, HF, FLAT, (int)Net::size()};
  memcpy(out, v, sizeof v);
  return sizeof v / sizeof *v;
}
void policy_set(const float *w) { net.set(w); }
void policy_forward(const uint32_t *bits, const int8_t *dist, const float *vec, float *logits, float *value) {
  View v;
  memcpy(v.bits, bits, sizeof v.bits);
  memcpy(v.dist, dist, sizeof v.dist);
  memcpy(v.vec, vec, sizeof v.vec);
  forward(v, logits, *value);
}

// Takes on a goal, as search_run does, for the calls below.
void policy_goal(const Params *params, const int32_t *tgt, int n_tgt) {
  P = *params;
  W = sm_wram();
  g_root_room = u16(0x79b);
  targets.assign(tgt, tgt + n_tgt);
  dist_cache.clear();
  view_cache.clear();
  memset(g_effort, 0, sizeof g_effort);
  g_root_cost_hp = u16(0x9c2);
  g_root_ammo = ammo();
  g_root_enemies = enemies_total();
  memset(g_last, 0, sizeof g_last);
}

// Play from the present state. mode 0: network; 1: the search's hand-written macros without any search;
// 2: the given buttons (one word per decision). Returns the number of decisions; *won: 1 won, 0 time up, -1 lost.
int policy_play(int mode, int max_decisions, float temp, uint64_t seed, const uint16_t *given, Record *rec, int *won) {
  rng.s = seed * 0x9E3779B97F4A7C15ull + 12345;
  for (int i = 0; i < 8; i++) rng.next();
  View v;
  float lg[NA], val = 0;
  Status r = RUNNING;
  Plan plan;
  int seg = 0, left = 0, held_down = 0, n = 0;
  for (; n < max_decisions && r == RUNNING; n++) {
    look(v);
    int b;
    float lp = 0;
    if (mode == 0) {
      forward(v, lg, val);
      b = act_buttons(sample(lg, temp, &lp), v.mirror);
    } else if (mode == 1) {
      if (left <= 0) {
        if (seg >= plan.n) {
          plan = Plan();
          update_hint(hash_tiles());
          make_macro(plan);
          for (int i = 0; i < plan.n; i++) if (plan.s[i].btn >= HUNT) plan.n = 0;
          if (!plan.n) plan.add(0, QUANT);
          seg = 0;
        }
        left = std::max(1, (plan.s[seg].n + rng.below(QUANT)) / QUANT);
        held_down = plan.s[seg++].btn;
      }
      b = held_down;
      left--;
    } else b = given[n];
    if (rec) {
      if (rec->bits) memcpy(rec->bits + n * VH * VW, v.bits, sizeof v.bits);
      if (rec->dist) memcpy(rec->dist + n * VH * VW, v.dist, sizeof v.dist);
      if (rec->vec) memcpy(rec->vec + n * VN, v.vec, sizeof v.vec);
      if (rec->act) rec->act[n] = button_act(b, v.mirror);
      if (rec->here) rec->here[n] = samus_distance(view_map());
      if (rec->value) rec->value[n] = val;
      if (rec->logp) rec->logp[n] = lp;
      if (rec->xy) rec->xy[2 * n] = s16(0xaf6), rec->xy[2 * n + 1] = s16(0xafa);
      if (rec->buttons) rec->buttons[n] = b;
    }
    for (int k = 0; k < QUANT && r == RUNNING; k++) sm_step(b, 1, 0), r = status();
    push_last(b);
  }
  *won = r == WON ? 1 : r == LOST ? -1 : 0;
  return n;
}

// Ways the last search found to other places: one button word per decision for each of up to k nodes picked at
// random, at least min_dec decisions long. lens[i]: decisions, ends[2i]: position reached. Returns how many.
int search_branches(int k, int min_dec, int max_dec, uint64_t seed, uint16_t *out, int32_t *lens, int32_t *ends) {
  rng.s = seed * 0x9E3779B97F4A7C15ull + 777;
  for (int i = 0; i < 8; i++) rng.next();
  int got = 0;
  for (int t = 0; t < k * 200 && got < k && S->n_nodes > 1; t++) {
    int id = 1 + rng.below(S->n_nodes - 1);
    if (nodes[id].frames < min_dec * QUANT || nodes[id].frames > max_dec * QUANT || nodes[id].frames % QUANT) continue;
    std::vector<uint16_t> seq;
    std::vector<int> chain;
    for (int i = id; i > 0; i = nodes[i].parent) chain.push_back(i);
    for (size_t c = chain.size(); c-- > 0;)
      for (const Seg &s : nodes[chain[c]].seg) seq.insert(seq.end(), s.n / QUANT, s.btn);
    std::vector<uint8_t> st(snap);
    fetch(nodes[id], st.data());
    ends[2 * got] = (int16_t)(st[0xaf6] | st[0xaf7] << 8);
    ends[2 * got + 1] = (int16_t)(st[0xafa] | st[0xafb] << 8);
    lens[got] = std::min<int>(seq.size(), max_dec);
    memcpy(out + got * max_dec, seq.data(), 2 * lens[got]);
    got++;
  }
  return got;
}
}
