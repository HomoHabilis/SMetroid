// Parallel savestate search. Workers are forked from the emulator process, so raw snapshots
// (which contain pointers) can be shared between them through one shared-memory arena.
//
// Each node is a savestate plus the inputs that led to it. Nodes are grouped into cells (coarse
// position, pose, speed, and what has changed in the room); each cell keeps its cheapest node.
// Workers repeatedly take the most promising cell, play one random macro action from it, and
// file the result. "Promising" = short tile distance to the goal, few previous tries.
#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <pthread.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>
#include <unordered_map>
#include <vector>

extern "C" {
uint8_t *sm_wram();
uint8_t *sm_rom();
void sm_step(uint16_t, int, int);
size_t sm_snap_size();
void sm_save(uint8_t *);
void sm_load(const uint8_t *);
}

namespace {
enum { B = 0x8000, Y = 0x4000, SEL = 0x2000, START = 0x1000, UP = 0x800, DN = 0x400, LT = 0x200, RT = 0x100,
       A = 0x80, X = 0x40, L = 0x20, R = 0x10 };

enum Goal { G_DOOR = 1, G_ITEM = 2, G_BOSS = 3, G_EVENT = 4, G_REGION = 5, G_STATE = 6, G_REFILL = 7, G_KILLS = 8, G_RISE = 9, G_BREAK = 10 };
enum Act { AC_RUN, AC_JUMP, AC_SHOOT, AC_AIM, AC_WALLJUMP, AC_MORPH, AC_UNMORPH, AC_BOMB, AC_WEAPON, AC_IDLE,
           AC_ELEVATOR, AC_GRAPPLE, AC_LONGRUN, AC_REJUMP, AC_SPARK, AC_FIGHT, AC_N };
const int MAXSEG = 40;
const int SWITCH = 0xffff, SNIPE = 0xfffe, SWING = 0xfffd, BLAST = 0xfffc, FLY = 0xfffb, HUNT = 0xfffa, CLIMB = 0xfff9, LEAP = 0xfff8, CHARGE = 0xfff7, STARE = 0xfff6, CRACK = 0xfff5, ROLL = 0xfff4, ROCKET = 0xfff3, STEP = 0xfff2;  // plans that are worked out while playing
}  // namespace

extern "C" struct Params {
  int32_t goal, goal_arg;       // door pointer, item index, area<<8|mask, event index
  int32_t rect[4];              // G_REGION: x0,y0,x1,y1 in pixels
  int32_t workers;
  float max_seconds;
  int32_t max_nodes;
  int32_t solutions;            // stop after this many
  float extra_seconds;          // keep improving this long after the first solution
  float hurt_seconds;           // ... or this long while the best one costs over 8% health
  uint64_t seed;
  float w_hurt;                 // tiles of distance per % of remaining health lost
  float w_dist, w_visit, w_damage, w_ammo, w_frame, w_noise, w_boss, w_region, w_kill;
  int32_t cell_px, fight;       // fight: cells follow enemy health instead of position
  int32_t weapon_mask;          // HUD items worth selecting, bit per 09D2 value
  float act[AC_N];              // macro weights
  int32_t enemy_slot;           // whose health counts in a fight
  int32_t kill;                 // the way out opens once enough enemies are dead
  int32_t lock_arg;             // PLM argument of the coloured door in the way, or -1
  int32_t stage;                // in a fight: enemy health that counts as a win, 0 for the kill
  int32_t weak[3];              // in a fight: where hits count, relative to the enemy (x, y), and the
                                // routine of the part to hit (1: does not matter, 0: nothing known yet)
  int32_t via, n_via;           // a door on the way whose room beyond is searched too (0: none), and how
                                // many of the targets lead to it; the rest are in the room beyond
  int32_t push;                 // the boss cannot be hurt, only driven back from this x position (negative: to the left, 0: normal)
  int32_t resume;               // start with what the last search learned about hard places
  int32_t elev[3];              // elevator platform x, y in pixels and button to ride it (0: none)
  int32_t rush;                 // go through the door at full speed or not at all
};

extern "C" struct Result {
  int32_t found, nodes, cells, frames_out, n_inputs;
  int64_t frames_run;
  float seconds, best_h, start_h;
  int32_t best_x, best_y, hp;
};

namespace {
struct Seg { uint16_t btn; uint16_t n; };
struct Node {
  int32_t parent;
  int32_t frames;
  float cost, h;
  uint64_t blob;
  uint32_t blob_len;
  uint32_t visits;
  int32_t epoch;   // of the distance map behind h
  int32_t region;  // coarse position, for spreading effort over the room
  Seg seg[MAXSEG];
};
struct Cell { uint64_t key; int32_t node; };
struct HeapItem { float p; int32_t node; };

const int PAGE = 512;
struct Shared {
  pthread_mutex_t mu;
  std::atomic<uint64_t> arena_top;
  std::atomic<int64_t> frames;
  std::atomic<int> stop;
  uint32_t region_visits[4096];
  int n_nodes, n_cells, n_heap, n_sol, best_sol;
  float best_cost, best_h, partial_h, best_loss, best_refill;
  int best_partial;
  int best_x, best_y;
  double t_first;
};

Shared *S;
Node *nodes;
Cell *cells;
HeapItem *heap;
uint8_t *arena;
uint8_t *root;
uint64_t arena_cap = 0;
int max_nodes = 0;
uint32_t cell_cap = 0;
size_t snap;
std::vector<int32_t> targets;
Params P;

double now() {
  timespec t;
  clock_gettime(CLOCK_MONOTONIC, &t);
  return t.tv_sec + t.tv_nsec * 1e-9;
}
template <class T> T *shalloc(size_t n) {
  void *p = mmap(nullptr, n * sizeof(T), PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
  return p == MAP_FAILED ? nullptr : (T *)p;
}

struct Rng {
  uint64_t s;
  uint32_t next() {
    s ^= s << 13; s ^= s >> 7; s ^= s << 17;
    return (uint32_t)(s >> 32);
  }
  int below(int n) { return next() % n; }
  int range(int a, int b) { return a + below(b - a + 1); }
  float unit() { return next() / 4294967296.0f; }
  bool chance(float p) { return unit() < p; }
} rng;

uint8_t *W;
inline int u8(int a) { return W[a & 0x1ffff]; }
inline int u16(int a) { return W[a & 0x1ffff] | W[(a & 0x1ffff) + 1] << 8; }
inline int s16(int a) { return (int16_t)u16(a); }

// ---- distance map -------------------------------------------------------------------------
std::vector<int32_t> g_shut;  // tiles that something other than the map closes, such as a shutter

struct DistMap { int w, h; std::vector<uint16_t> d; std::vector<uint8_t> tight, crumble, gate; };
std::unordered_map<uint64_t, DistMap> dist_cache;

uint64_t hash_tiles() {
  int n = u16(0x7a5) * u16(0x7a7);
  uint64_t h = 1469598103934665603ull;
  const uint8_t *t = W + 0x10002;
  for (int i = 0; i < n; i++) {
    uint64_t ty = t[2 * i + 1] >> 4;
    h = (h ^ ty) * 1099511628211ull;
  }
  return h;
}

// Learned part of the distance map: effort already spent around a tile makes routes through it
// more expensive, so a search stuck at a dead end or a too-high ledge turns to other routes.
int g_epoch = 0;
uint32_t g_effort[4096], last_visits[4096];
int g_root_room;
inline bool beyond() { return P.via && u16(0x79b) != g_root_room; }  // past the door on the way
inline int region_of(int px, int py) { return ((py >> 5 & 511) * 131 + (px >> 5) + (beyond() ? 1777 : 0)) & 4095; }

struct Caps { int items, supers, pbs; };

// What the kinds of special air (block type 2) do to Samus, found out by trying: see set_air.
enum Air { AIR_ODD, AIR_UP, AIR_DOWN, AIR_LEFT, AIR_RIGHT, AIR_HEALS, AIR_HURTS, AIR_KILLS, AIR_HARMLESS };
uint8_t g_air[256];
bool g_sand;  // whether quicksand pulls Samus down
inline int air(const uint8_t *ty, const uint8_t *bt, int i) {
  int type = ty[2 * i + 1] >> 4;
  return type == 2 ? g_air[bt[i]] : type == 3 && g_sand && bt[i] >> 2 == 0x20 ? AIR_DOWN : 0;
}
// It does so in the water area (the live room's), unless she wears the Gravity Suit.
inline void feel_sand() { g_sand = W[0x79f] == 4 && !(W[0x9a2] & 0x20); }
// Whether special air keeps Samus from going from tile a to b; way: 0 left, 1 right, 2 up, 3 down.
inline bool blown_back(const uint8_t *ty, const uint8_t *bt, int a, int b, int way) {
  static const int against[4] = {AIR_RIGHT, AIR_LEFT, AIR_DOWN, AIR_UP};
  int hit = air(ty, bt, a) == against[way] ? a : air(ty, bt, b) == against[way] ? b : -1;
  if (hit < 0 || way > 1) return hit >= 0;
  int wide = 1;  // a push from the side: she runs or jumps through a narrow strip of it
  for (int d : {-1, 1})
    for (int i = hit + d; i >= 0 && wide < 4 && air(ty, bt, i) == against[way]; i += d) wide++;
  return wide >= 4;
}

// A block of type 0xb with one of these numbers looks solid, but the game lets Samus walk and fall through it.
inline bool sham(int type, int bts) { return type == 0xb && bts >= 9 && bts <= 0xd; }

// ty: 2 bytes per tile (block type in the top 4 bits of the second byte), bt: 1 byte per tile.
int tile_cost(const uint8_t *ty, const uint8_t *bt, int i, int w, int n, const Caps &cap) {
  int type = 0, bts = 0;
  for (int hop = 0; hop < 8; hop++) {
    type = ty[2 * i + 1] >> 4;
    bts = bt[i];
    if (type == 5 && bts) i += (int8_t)bts;
    else if (type == 0xd && bts) i += (int8_t)bts * w;
    else break;
    if (i < 0 || i >= n) return 200;
  }
  bool morph = cap.items & 4, bombs = cap.items & 0x1000, speed = cap.items & 0x2000;
  switch (type) {
    case 0: case 1: case 3: case 4: case 6: case 7: case 9: return 1;
    case 2: {
      static const uint8_t cost[] = {6, 2, 2, 2, 2, 1, 12, 50, 1};
      return cost[g_air[bts]];
    }
    case 5: case 0xd: return 1;
    case 0xb:
      if (sham(type, bts)) return 1;
      if (bts == 0x45) return 2;  // an item: gone at a touch
      return bts >= 0xe && bts <= 0xf ? (speed ? 20 : 200) : bts < 8 ? 3 : 200;
    case 0xc:
      if (bts < 8) return 3;
      if (bts < 0xa) return cap.pbs ? 8 : 200;
      if (bts < 0xc) return cap.supers ? 5 : 200;
      return bts >= 0x40 && bts < 0x46 ? 4 : bts >= 0x46 && bts < 0x4e ? 200 : 60;
    case 0xa: return bts != 0xf ? 200 : cap.items & 0x20000 ? 55 : 120;  // gives way to an enemy that crashes into it
    case 0xe: return (bts == 1 || bts == 2) && cap.items & 0x4000 ? 10 : 200;  // the grapple beam breaks it
    case 0xf: return bts < 8 ? (morph && (bombs || cap.pbs) ? 8 : 150) : 200;
    default: return 200;
  }
}

// Walls of blocks for the Speed Booster open only from a side with enough floor to gather speed. Bars those with
// no such side and notes the way through the others like gate_side() does.
void run_ups(const uint8_t *ty, const uint8_t *bt, int w, int n, uint8_t *c, uint8_t *gate) {
  const int NEEDED = 13;
  auto fast = [&](int i) { return ty[2 * i + 1] >> 4 == 0xb && (bt[i] & 15) >= 0xe; };
  auto firm = [&](int i) { int t = ty[2 * i + 1] >> 4; return c[i] >= 60 || t == 0xb || t == 0xc || t == 0xf; };  // blocks bear her until they break
  auto floor_length = [&](int i, int way) {  // tiles to run from here, over steps of one tile and through other such walls
    int k = 0;
    for (; k < NEEDED; k++, i += way) {
      if (c[i] >= 60 && !fast(i)) i -= w;
      if (i < 2 * w || (c[i] >= 60 && !fast(i))) break;
      if (i + 2 * w < n && !firm(i + w)) i += w;
      if (i + w >= n || (!firm(i + w) && ty[2 * i + 1] >> 4 != 1)) break;
      if (ty[2 * i + 1] >> 4 == 9 || i % w == 0 || i % w == w - 1) return NEEDED;  // she may come running through the door
    }
    return k;
  };
  std::vector<std::pair<int, int>> walls;
  for (int i = w; i + w < n; i++) {
    if (!fast(i) || fast(i + w) || c[i + w] < 60 || i % w == 0 || fast(i - 1)) continue;  // starts at the foot of the wall
    int end = i;
    while (end % w < w - 1 && fast(end + 1)) end++;
    if (end % w == w - 1 || c[i - 1] >= 60 || c[end + 1] >= 60) continue;
    bool right = floor_length(i - 1, -1) >= NEEDED, left = floor_length(end + 1, 1) >= NEEDED;
    if (left && right) continue;
    for (int k = i; k <= end; k++)
      for (int j = k; j >= 0 && fast(j); j -= w) walls.push_back({j, left ? 1 : right ? 2 : 3});
  }
  for (auto [i, side] : walls) side == 3 ? void(c[i] = 200) : void(gate[i] = side);
}

// A shutter gate opens when its trigger, on one side of its top, is shot. Returns 0 if this tile
// is no gate, 1 or 2 if Samus can pass going left or right, 3 if she cannot open it.
int gate_side(const uint8_t *ty, const uint8_t *bt, int i, int w, int n, const Caps &cap) {
  if (ty[2 * i + 1] >> 4 != 0xc || bt[i] != 0x10) return 0;
  for (int down = 0; down < 2; down++)  // the other kind comes up from the floor
    for (int t = down ? i + w : i - w, k = 0; t > w && t + 1 < n && k < 5; t += down ? w : -w, k++)
      for (int dx = -1; dx <= 1; dx += 2) {
        int b = bt[t + dx];
        if (ty[2 * (t + dx) + 1] >> 4 != 0xc || b < 0x46 || b > 0x4d) continue;
        bool opens = b < 0x48 || (b < 0x4c && cap.supers) || (b >= 0x4c && cap.pbs);
        return !opens ? 3 : dx > 0 ? 1 : 2;
      }
  return 3;
}

// First tile row under water, lava or acid that slows Samus down.
int liquid_row() {
  if (u16(0x9a2) & 0x20) return 1 << 20;  // Gravity Suit
  int type = u16(0x196e), y = type == 6 ? s16(0x195e) : type == 2 || type == 4 ? s16(0x1962) : -1;
  return y < 0 ? 1 << 20 : y / 16;
}

// Marks the tiles in mid-air that no jump from a floor, wall jump or swing gets up to. Rising there is a
// way only on paper. c: cost of each tile, 60 and up for solid ones.
void out_of_reach(const DistMap &m, const std::vector<uint8_t> &c, const uint8_t *ty, const uint8_t *bt, int items, std::vector<uint8_t> &out, bool walls = true, bool dry = false) {
  if (items & 0x200) return;  // Space Jump
  const int UP_COST = 3, w = m.w, n = m.w * m.h, wet = dry ? m.h : liquid_row();
  int floor_jump = items & 0x100 ? 11 : 6, wall_jump = !walls ? 0 : items & 0x100 ? 9 : 5, grapple = items & 0x4000 ? 9 : 0;
  std::vector<int8_t> left(n, -1);  // how much further up from here, in thirds of a tile
  std::vector<std::vector<int>> q(3 * 12 + 1);
  auto put = [&](int i, int v) {
    if (v > left[i] && c[i] < 60) left[i] = v, q[v].push_back(i);
  };
  auto solid = [&](int i) { return c[i] >= 60 || ty[2 * i + 1] >> 4 == 0xc || ty[2 * i + 1] >> 4 == 0xf; };
  for (int y = 0; y < m.h; y++)
    for (int x = 0; x < w; x++) {
      int i = y * w + x;
      if (c[i] >= 60) {
        if (grapple && ty[2 * i + 1] >> 4 == 0xe && y <= wet)
          for (int k = 1; k <= grapple && i + k * w < n; k++)
            for (int dx = -k / 2 - 1; dx <= k / 2 + 1; dx++)
              if (x + dx >= 0 && x + dx < w) put(i + k * w + dx, UP_COST * k);
        continue;
      }
      if (air(ty, bt, i) == AIR_UP) put(i, 36);
      else if (y == m.h - 1 || solid(i + w) || (ty[2 * i + 1] >> 4 == 1 && !(bt[i] & 0x80))) put(i, UP_COST * (y > wet ? 4 : floor_jump));
      else if (wall_jump && y <= wet && ((x > 0 && solid(i - 1)) || (x < w - 1 && solid(i + 1)))) put(i, UP_COST * wall_jump);
    }
  for (int v = 3 * 12; v >= 0; v--)
    for (size_t k = 0; k < q[v].size(); k++) {
      int i = q[v][k], x = i % w;
      if (left[i] != v) continue;
      if (v >= UP_COST && i >= w) put(i - w, v - UP_COST);
      if (v >= 1 && x > 0) put(i - 1, v - 1);
      if (v >= 1 && x < w - 1) put(i + 1, v - 1);
    }
  for (int i = 0; i < n; i++) out[i] = c[i] < 60 && left[i] < 0;
}

void flood(DistMap &m, const uint8_t *ty, const uint8_t *bt, const Caps &cap, const int32_t *tgt, int n_tgt, bool strict = false, bool learned = false, bool forward = false) {
  int n = m.w * m.h;
  bool morph = cap.items & 4;
  std::vector<uint8_t> c(n), c2;
  for (int i = 0; i < n; i++) c[i] = tile_cost(ty, bt, i, m.w, n, cap);
  m.gate.assign(n, 0);
  for (int i = 0; i < n; i++)
    if ((m.gate[i] = gate_side(ty, bt, i, m.w, n, cap))) c[i] = m.gate[i] == 3 ? 200 : 10;
  run_ups(ty, bt, m.w, n, c.data(), &m.gate[0]);
  c2 = c;
  m.tight.assign(n, 0);
  m.crumble.assign(n, 0);
  for (int i = 0; i < n; i++) {
    int k = i;  // larger blocks refer to their top left corner
    for (int hop = 0; hop < 8 && k >= 0 && k < n && bt[k]; hop++) {
      int type = ty[2 * k + 1] >> 4;
      if (type == 5) k += (int8_t)bt[k];
      else if (type == 0xd) k += (int8_t)bt[k] * m.w;
      else break;
    }
    m.crumble[i] = k >= 0 && k < n && ty[2 * k + 1] >> 4 == 0xb && bt[k] < 8;
  }
  if (learned)
    for (int i : g_shut)
      if (i >= 0 && i < n) c[i] = c2[i] = 200;
  for (int x = 0; x < m.w; x++)
    for (int y = 0; y < m.h; y++) {
      int i = y * m.w + x;
      if (c[i] >= 60) continue;
      int run = 1;
      for (int k = 1; k < 3 && y - k >= 0 && c[i - k * m.w] < 60; k++) run++;
      for (int k = 1; k < 3 && y + k < m.h && c[i + k * m.w] < 60; k++) run++;
      m.tight[i] = run < 2;
      if (run < 2) c2[i] = std::min(200, c[i] + (morph ? 2 : 90));
      else if (run < 3) c2[i] = c[i] + 1;
      bool lw = x == 0 || c[i - 1] >= 60, rw = x == m.w - 1 || c[i + 1] >= 60;
      if (lw && rw && run >= 2) c2[i] = std::min(59, c2[i] + 12);  // one-tile shaft: hard to thread
    }
  if (learned)
    for (int i = std::min<int64_t>(n, (int64_t)(liquid_row() + 1) * m.w); i < n; i++) c2[i] = std::min(230, c2[i] + 3);
  if (learned)
    for (int i = 0; i < n; i++)
      c2[i] = std::min<int>(230, c2[i] + std::min<uint32_t>(150, g_effort[region_of(i % m.w * 16, i / m.w * 16)] / 8));
  if (learned)  // blocks to bomb in a ceiling take a trick, so having done it is worth a lot
    for (int i = 0; i + m.w < n; i++)
      if (int t = ty[2 * i + 1] >> 4; c[i] == 8 && t != 0xc && c[i + m.w] == 1 && ty[2 * (i + m.w) + 1] >> 4 == 0) c2[i] = std::min(230, c2[i] + 40);
  std::vector<uint8_t> deep(n), hard(n);
  if (learned) out_of_reach(m, c, ty, bt, cap.items, deep);
  if (forward) {  // plans prefer a longer way over one that takes wall jumps, and those over one nobody can jump
    out_of_reach(m, c, ty, bt, cap.items, hard, false, true);
    out_of_reach(m, c, ty, bt, cap.items, deep, true, true);
    // Frozen enemies are steps: with the Ice Beam (0x10000 in items) tall rooms are less bad.
    // One or two wall jumps are fair play. A whole shaft of them is not what a room is made for.
    for (int i = n - 1; i >= 0; i--)
      if (hard[i]) hard[i] = std::min(200, i + m.w < n ? hard[i + m.w] + 1 : 1);
  }
  m.d.assign(n, 60000);
  std::vector<std::vector<int>> q(1024);
  int left = 0;
  for (int j = 0; j < n_tgt; j++) {
    int t = tgt[j];
    if (t >= 0 && t < n) { m.d[t] = 0; q[0].push_back(t); left++; }
  }
  for (int d = 0; left > 0 && d < 59000; d++) {
    auto &b = q[d & 1023];
    for (size_t j = 0; j < b.size(); j++) {
      int i = b[j];
      left--;
      if (m.d[i] != d || (forward && d > 0 && ty[2 * i + 1] >> 4 == 9)) continue;  // a door leads out of the room, not to what lies behind it here
      int x = i % m.w, y = i / m.w;
      const int nb[4] = {x > 0 ? i - 1 : -1, x < m.w - 1 ? i + 1 : -1, y > 0 ? i - m.w : -1, y < m.h - 1 ? i + m.w : -1};
      int nd = d == 0 ? 1 : d + c2[i];  // cost of crossing tile i on the way to the goal
      // Who comes in by a door goes into the room, not along what lies behind its walls.
      const int inward = !forward || d || ty[2 * i + 1] >> 4 != 9 ? -1 : x % 16 == 15 ? 0 : x % 16 == 0 ? 1 : y % 16 == 15 ? 2 : y % 16 == 0 ? 3 : -1;
      for (int j2 = 0; j2 < 4; j2++) {
        int k = nb[j2];
        if (inward >= 0 && j2 != inward) continue;
        // Crumbling blocks only give way under Samus's feet: enter them from above.
        if (k >= 0 && (forward ? m.crumble[k] && j2 != 3 : m.crumble[i] && j2 != 2)) continue;
        if (k >= 0 && (forward ? blown_back(ty, bt, i, k, j2) : blown_back(ty, bt, k, i, j2 ^ 1))) continue;
        // Gates let Samus through in one direction only.
        int going = j2 > 1 ? 0 : (j2 == 0) == forward ? 1 : 2, gt = k >= 0 ? m.gate[forward ? k : i] : 0;
        if (going && (gt == 1 || gt == 2) && gt != going) continue;
        if (!going && k >= 0 && !m.gate[i] != !m.gate[k]) continue;  // nor from below, out of a pit under it
        int to = nd + (k >= 0 && j2 == 3 && !forward && deep[i] ? 20 : 0) + (k >= 0 && j2 == 2 && forward ? (!hard[k] ? 0 : hard[k] <= 3 ? 15 : hard[k] <= 8 ? 40 : cap.items & 0x10000 ? 100 : 500) + 150 * deep[k] : 0);
        to = std::min(to, d + 1023);  // as far as the queue goes
        if (k >= 0 && !(strict && c2[k] >= 60) && to < m.d[k]) { m.d[k] = to; q[to & 1023].push_back(k); left++; }
      }
    }
    b.clear();
  }
}

const DistMap &dist_map(uint64_t th) {
  Caps cap = {u16(0x9a4), P.weapon_mask & 4 ? u16(0x9ca) : 0, P.weapon_mask & 8 ? u16(0x9ce) : 0};
  uint64_t key = th ^ (uint64_t)(cap.items * 4 + (cap.supers > 0) * 2 + (cap.pbs > 0)) * 0x9E3779B97F4A7C15ull;
  auto it = dist_cache.find(key);
  if (it != dist_cache.end()) return it->second;
  if (dist_cache.size() > 3000) dist_cache.clear();
  DistMap &m = dist_cache[key];
  m.w = u16(0x7a5);
  m.h = u16(0x7a7);
  int from = beyond() ? P.n_via : 0, to = P.via && !beyond() ? P.n_via : targets.size();
  flood(m, W + 0x10002, W + 0x16402, cap, targets.data() + from, to - from, false, true);
  return m;
}

// Whether there is a wall right next to a position, to jump off.
bool wall_near(int x, int y) {
  int w = u16(0x7a5), row = std::clamp(y >> 4, 0, u16(0x7a7) - 1) * w;
  for (int dx = -14; dx <= 14; dx += 28) {
    int t = (x + dx) >> 4;
    if (t < 0 || t >= w) continue;
    int ty = W[0x10002 + 2 * (row + t) + 1] >> 4;
    if (ty == 8 || (ty >= 0xb && !sham(ty, W[0x16402 + row + t]))) return true;
  }
  return false;
}

float heuristic(uint64_t th) {
  if (targets.empty()) return 0;
  const DistMap &m = dist_map(th);
  int x = s16(0xaf6), y = s16(0xafa);
  int tx = std::clamp(x >> 4, 0, m.w - 1), ty = std::clamp(y >> 4, 0, m.h - 1);
  int best = 60000;
  int r = (u16(0xb00) - 1) >> 4;
  for (int dy = -r; dy <= r; dy++) {
    int yy = ty + dy;
    if (yy >= 0 && yy < m.h) best = std::min<int>(best, m.d[yy * m.w + tx]);
  }
  if (best >= 59000) return best;
  // Credit for height that Samus can still gain: follow the way ahead as far as a jump, a wall jump
  // or her upward speed can carry her. An apex below a ledge is worth less than a running start.
  int mt = u8(0xa1f);
  bool rising = u16(0xb36) == 1, air = u16(0xb36) != 0;
  float jump = u16(0x9a2) & 0x100 ? 10 : 5, gain = 0;
  if (mt == 4 || mt == 8 || mt == 0x11 || mt == 7 || mt == 9 || mt == 0x12 || mt == 0x13) gain = rising ? 2 : 0;
  else if (!air || ((mt == 3 || mt == 0x14) && wall_near(x, y))) gain = jump;
  if (air && !rising && (mt == 3 || mt == 0x14) && u16(0x9a2) & 0x200) gain = jump;  // Space Jump: up again from here
  bool wet = ty > liquid_row();
  if (wet) gain = std::min(gain, 3.0f);
  if (rising && !wet) {
    float v = u16(0xb2e) + u16(0xb2c) / 65536.0f;
    gain = std::max(gain, std::min(jump * 1.5f, v * v / 0.27f / 16));
  }
  int cx = tx, cy = ty, ups = 0;
  for (int dy = -r; dy <= r; dy++) {
    int yy = ty + dy;
    if (yy >= 0 && yy < m.h && m.d[yy * m.w + tx] < m.d[cy * m.w + cx]) cy = yy;
  }
  for (int k = 0; k < 18; k++) {
    int i = cy * m.w + cx, d = m.d[i], bx = cx, by = cy;
    if (cx > 0 && m.d[i - 1] < d) d = m.d[i - 1], bx = cx - 1, by = cy;
    if (cx < m.w - 1 && m.d[i + 1] < d) d = m.d[i + 1], bx = cx + 1, by = cy;
    if (cy > 0 && m.d[i - m.w] < d) d = m.d[i - m.w], bx = cx, by = cy - 1;
    if (cy < m.h - 1 && m.d[i + m.w] < d) d = m.d[i + m.w], bx = cx, by = cy + 1;
    if ((bx == cx && by == cy) || (by < cy && (gain -= 1) < 0) || m.tight[by * m.w + bx]) break;
    ups += by < cy;
    cx = bx, cy = by;
  }
  return best - 0.75f * ups;
}

// Type of the block a tile belongs to: the other parts of large blocks and door caps refer to one corner.
int block_type(int i, int w, int n) {
  for (int hop = 0; hop < 8; hop++) {
    int t = W[0x10002 + 2 * i + 1] >> 4, b = (int8_t)W[0x16402 + i];
    int k = t == 5 ? i + b : t == 0xd ? i + b * w : i;
    if (k == i || k < 0 || k >= n) return t;
    i = k;
  }
  return 5;
}

// Which way the distance map points from here, used to favour fitting macros.
struct Hint { int dx = 0, dy = 0; bool tight = false, shot = false; int sx = 0, sy = 0, hard = 0; } hint;  // sx, sy: tiles to a block to shoot
void update_hint(uint64_t th) {
  hint = Hint();
  if (targets.empty()) return;
  const DistMap &m = dist_map(th);
  int x = std::clamp(s16(0xaf6) >> 4, 0, m.w - 1), y = std::clamp(s16(0xafa) >> 4, 0, m.h - 1), x0 = x, y0 = y;
  int r = (u16(0xb00) - 1) >> 4;
  for (int dy = -r, yb = y; dy <= r; dy++) {
    int yy = yb + dy;
    if (yy >= 0 && yy < m.h && m.d[yy * m.w + x] < m.d[y * m.w + x]) y = yy;
  }
  int x4 = x, y4 = y;
  for (int k = 0; k < 11; k++) {
    int i = y * m.w + x, bx = x, by = y;
    if (k < 4) hint.tight |= m.tight[i];
    if (!hint.shot && k && block_type(i, m.w, m.w * m.h) == 0xc)
      hint.shot = true, hint.sx = x - x0, hint.sy = y - y0;
    if (k && !hint.hard && W[0x10002 + 2 * i + 1] >> 4 == 0xc && (W[0x16402 + i] == 0xa || W[0x16402 + i] == 0xb)) hint.hard = i;
    if (x > 0 && m.d[i - 1] < m.d[by * m.w + bx]) bx = x - 1, by = y;
    if (x < m.w - 1 && m.d[i + 1] < m.d[by * m.w + bx]) bx = x + 1, by = y;
    if (y > 0 && m.d[i - m.w] < m.d[by * m.w + bx]) bx = x, by = y - 1;
    if (y < m.h - 1 && m.d[i + m.w] < m.d[by * m.w + bx]) bx = x, by = y + 1;
    x = bx, y = by;
    if (k == 3) x4 = x, y4 = y;
  }
  x = x4, y = y4;
  hint.dx = x - x0;
  hint.dy = y - y0;
}

// ---- goal / failure tests ------------------------------------------------------------------
// How far health, missiles, supers and power bombs are below the wanted amounts (rect[0..3]).
float refill_left() {
  const int at[4] = {0x9c2, 0x9c6, 0x9ca, 0x9ce};
  float left = 0;
  for (int i = 0; i < 4; i++)
    if (P.rect[i]) left += std::max(0, P.rect[i] - u16(at[i])) / (float)P.rect[i];
  return left;
}

int rom8(int bank, int a) { static const uint8_t *rom = sm_rom(); return rom[(bank & 0x7f) << 15 | (a & 0x7fff)]; }
int rom16(int bank, int a) { return rom8(bank, a) | rom8(bank, a + 1) << 8; }

// The health at which a shinespark ends.
int spark_end() {
  static const int at = [] {
    const int code[] = {0xad, 0xc2, 0x09, 0xc9, -1, -1, 0x30, 0x07, 0xad, 0xd0, 0x0d, 0xd0};
    for (int a = 0x8000, k; a < 0xfff0; a++) {
      for (k = 0; k < 12 && (code[k] < 0 || rom8(0x90, a + k) == code[k]); k++) {}
      if (k == 12) return rom16(0x90, a + 4);
    }
    return 30;
  }();
  return at;
}

// Whether the boss's weak part, known by the routine a shot at it runs, is exposed right now.
bool weak_exposed() {
  int e = 0xf78 + 64 * P.enemy_slot, bank = u8(e + 0x2e), parts = u16(e + 0x16);
  if (P.weak[2] < 0x8000 || !(u16(e + 0x10) & 4) || parts < 0x8000) return true;
  for (int i = 0, n = std::min(rom16(bank, parts), 32); i < n; i++) {
    int boxes = rom16(bank, parts + 8 + 8 * i);
    for (int k = 0, m = std::min(rom16(bank, boxes), 16); k < m; k++)
      if (rom16(bank, boxes + 12 + 12 * k) == P.weak[2]) return true;
  }
  return false;
}

// Whether Samus's beam, bombs or missiles hurt enemy number i, from its species' weakness table.
bool vulnerable(int i) {
  if (u16(0xf78 + 64 * i + 0xe) & 0x400) return false;  // nothing touches it, as elevators
  int id = u16(0xf78 + 64 * i);
  if (!id) return false;
  int table = rom16(0xa0, id + 0x3c);
  if (!table) table = 0xec1c;
  auto hurts = [&](int weapon) { int v = rom8(0xb4, table + weapon) & 0x7f; return v && v != 0x7f; };
  int beams = u16(0x9a6), items = u16(0x9a2);
  return hurts(std::min(beams & 15, 11)) || ((beams & 0x1000) && hurts(19)) || (u16(0x9c6) && hurts(12)) ||
         ((items & 0x1000) && hurts(14));
}

// Chance that enemy number i drops something still wanted (rect[0..3]).
float drop_chance(int i) {
  int table = rom16(0xa0, u16(0xf78 + 64 * i) + 0x3a);
  if (table < 0x8000) return 0;
  const int at[6] = {0, 0, 1, -1, 2, 3}, have[4] = {0x9c2, 0x9c6, 0x9ca, 0x9ce};
  float p = 0;
  for (int k = 0; k < 6; k++) {
    int w = at[k];
    if (w >= 0 && P.rect[w] > u16(have[w])) p += rom8(0xb4, table + k) / 255.0f * (k ? 1 : 0.3f);
  }
  return p;
}

// What is left of the boss: its health, or 2000 less the pixels it was driven back. A Bang (Japanese and American, then
// European number of its kind) loses no health: it swells with every hit and bursts at the ninth.
int enemy_hp() {
  int e = 0xf78 + 0x40 * P.enemy_slot;
  if (u16(e) == 0xdb3f || u16(e) == 0xdb5f) return u16(e + 0x14) ? 100 * std::max(1, 10 - u16(0x8000 + 0x40 * P.enemy_slot)) : 0;
  return P.push ? std::clamp(2000 - (P.push > 0 ? s16(e + 2) - P.push : -s16(e + 2) - P.push), 0, 9999) : u16(e + 0x14);
}

int g_root_stock[4];  // health, missiles, supers and power bombs at the start of the search
bool gained() {
  const int at[4] = {0x9c2, 0x9c6, 0x9ca, 0x9ce};
  if (P.rect[0] && u16(0x9c2) < 0.98f * g_root_stock[0] - 5) return false;  // no good at the price of health
  for (int i = 0; i < 4; i++)
    if (P.rect[i] > g_root_stock[i] && u16(at[i]) > g_root_stock[i] + (i ? 0 : 4)) return true;
  return false;
}

enum Status { RUNNING, WON, LOST };
bool g_passing;  // in the transition through P.via
Status status() {
  int gs = u16(0x998);
  if (P.goal == G_STATE && gs == P.goal_arg) return WON;
  if (P.goal == G_ITEM && (u8(0xd870 + (P.goal_arg >> 3)) >> (P.goal_arg & 7) & 1)) {
    // A new suit puts Samus in the middle of the screen: in a wall for good if the camera did not come along.
    int x = s16(0xaf6) - s16(0x911), y = s16(0xafa) - s16(0x915);
    return P.stage == 1 && (x < 0 || x >= 256 || y < 0 || y >= 224) ? LOST : WON;
  }
  if (P.goal == G_BOSS && (u8(0xd828 + (P.goal_arg >> 8)) & (P.goal_arg & 0xff))) return WON;
  if (P.goal == G_EVENT && (u8(0xd820 + (P.goal_arg >> 3)) >> (P.goal_arg & 7) & 1)) return WON;
  if (P.goal == G_BREAK && gs == 8 && W[0x10002 + 2 * P.goal_arg + 1] >> 4 != P.stage) return WON;  // that block has changed
  if (P.elev[2] && gs == 8 && u16(0xe18) == 1) return WON;  // riding
  g_passing = P.via && u16(0x78d) == P.via && (gs != 8 || u16(0x797)) && gs <= 0xb;
  if (g_passing) return RUNNING;
  if (gs >= 9 && gs <= 0xb) return P.goal == G_DOOR && u16(0x78d) == P.goal_arg && (!P.rush || (W[0xb3f] & 7) >= 4) ? WON : LOST;
  if (gs != 8) return LOST;
  if (P.fight && P.goal != G_RISE && enemy_hp() <= P.stage && u16(0x9c2) && u16(0x9c2) < 0x8000) return WON;
  if (u16(0x9c2) == 0 || u16(0x9c2) > 0x7fff) return LOST;
  if (P.goal == G_RISE && u16(0xf8c + 64 * P.enemy_slot) >= P.goal_arg) return WON;  // the boss is back in another form
  if (P.goal == G_KILLS && u16(0xe50) >= P.goal_arg) return WON;
  if (P.goal == G_REFILL && (refill_left() <= 0 || (P.goal_arg && gained()))) return WON;
  if (P.goal == G_REGION) {
    if (P.goal_arg == 4 && !(u16(0x9d2) == 4 && u8(0xa1f) == 0x16)) return RUNNING;
    int x = s16(P.goal_arg == 4 ? 0xd08 : 0xaf6), y = s16(P.goal_arg == 4 ? 0xd0c : 0xafa);
    if (x >= P.rect[0] && x < P.rect[2] && y >= P.rect[1] && y < P.rect[3] &&
        (P.goal_arg == 0 || P.goal_arg == 4 || (P.goal_arg == 3 && (u8(0xa1f) == 4 || u8(0xa1f) == 0x11) && !u16(0xb2e)) || (P.goal_arg == 1 && u8(0xa1f) == 0 && !u16(0xb42) && !u16(0xb2e)) ||
         (P.goal_arg == 2 && (u16(0xa1c) == 0x89 || u16(0xa1c) == 0x8a)))) return WON;  // 1: standing still, 2: pushing a wall, 3: rolled up on the floor, 4: grappled to it
  }
  return RUNNING;
}

int enemies_total() {
  int t = 0;
  for (int i = 0; i < 32; i++) if (u16(0xf78 + 64 * i)) t += std::min(400, u16(0xf8c + 64 * i));
  return t;
}
int g_root_enemies;
int damage_dealt() { return beyond() ? 0 : std::clamp(g_root_enemies - enemies_total(), 0, 600); }


bool eye_door(int id) { return id == 0xdb4e || id == 0xdb5c || id == 0xdb48 || id == 0xdb56; }  // European, US ROM

// Coloured door still closed: hits it still needs (red doors take five missiles, eyes three).
int lock_plm() {
  for (int i = 0; i < 40; i++) {
    int id = u16(0x1c37 + 2 * i);
    if (((id >= 0xc85a && id < 0xc8a2) || eye_door(id)) && u16(0x1dc7 + 2 * i) == P.lock_arg) return i;
  }
  return -1;
}
int lock_hits_left() {
  int i = lock_plm();
  if (i < 0) return 0;
  if (eye_door(u16(0x1c37 + 2 * i))) return std::max(1, 3 - u8(0xdf0c + 2 * i));
  return u16(0x1c37 + 2 * i) < 0xc88a ? 1 : std::max(1, 5 - u8(0xdf0c + 2 * i));
}

// Tile distances to each enemy that is worth killing, as it stood when the search began.
DistMap foe_map[32];
void map_foes() {
  for (DistMap &m : foe_map) m.d.clear();
  if (P.goal != G_REFILL && !P.kill) return;
  Caps cap = {u16(0x9a4), u16(0x9ca), u16(0x9ce)};
  int w = u16(0x7a5), h = u16(0x7a7);
  for (int i = 0; i < 32; i++) {
    int e = 0xf78 + 64 * i;
    if (!u16(e) || !u16(e + 0x14) || !vulnerable(i)) continue;
    std::vector<int32_t> at;
    int x = s16(e + 2) >> 4, y = s16(e + 6) >> 4;
    for (int dy = -1; dy <= 1; dy++)
      for (int dx = -1; dx <= 1; dx++)
        if (x + dx >= 0 && x + dx < w && y + dy >= 0 && y + dy < h) at.push_back((y + dy) * w + x + dx);
    foe_map[i].w = w;
    foe_map[i].h = h;
    flood(foe_map[i], W + 0x10002, W + 0x16402, cap, at.data(), at.size());
  }
}
// From Samus to enemy i, in tiles.
float foe_distance(int i) {
  int e = 0xf78 + 64 * i;
  float d = (abs(s16(e + 2) - s16(0xaf6)) + abs(s16(e + 6) - s16(0xafa))) / 16.0f;
  const DistMap &m = foe_map[i];
  if (m.d.empty() || d < 6) return d;
  int x = std::clamp(s16(0xaf6) >> 4, 0, m.w - 1), y = std::clamp(s16(0xafa) >> 4, 0, m.h - 1);
  return std::max(d, (float)std::min<int>(m.d[y * m.w + x], 1000));
}

bool frozen(int i) { return u16(0xf9e + 64 * i) > 0; }

// Standing on a frozen enemy: a chance that goes by.
bool on_ice() {
  if (!(u16(0x9a6) & 2) || u16(0xb36) || u16(0xb2e)) return false;
  int feet = s16(0xafa) + u16(0xb00);
  for (int e = 0xf78; e < 0xf78 + 64 * 32; e += 64)
    if (u16(e) && u16(e + 0x26) && abs(s16(e + 2) - s16(0xaf6)) < u16(e + 0xa) + 10 && abs(s16(e + 6) - u16(e + 0xc) - feet) < 6) return true;
  return false;
}

// An enemy that Samus could freeze and jump on: up to about a jump higher, not far to the side; or -1.
int icy_foe() {
  if (!(u16(0x9a6) & 2)) return -1;
  int found = -1, n = 0;
  for (int i = 0; i < 32; i++) {
    int e = 0xf78 + 64 * i, hp = u16(e + 0x14), dx = s16(e + 2) - s16(0xaf6), dy = s16(e + 6) - s16(0xafa);
    if (!u16(e) || !hp || hp > 400 || u16(e + 0xe) & 0x500 || abs(dx) > 130 || dy > 20 || dy < -190) continue;
    if (rng.below(++n) == 0) found = i;
  }
  return found;
}

// For doors that stay shut until enemies are dead: enemies left, then distance to the closest.
float kill_cost() {
  int left = u16(0xe52) - u16(0xe50);
  if (left <= 0 && P.goal != G_REFILL) return 0;
  left = P.goal == G_REFILL ? 0 : left;
  float best = 400, most = 0;
  if (P.goal != G_REFILL)
    for (int i = 0; i < 32; i++) if (u16(0xf78 + 64 * i) && vulnerable(i)) most = std::max(most, (float)u16(0xf8c + 64 * i));
  for (int i = 0; i < 32; i++) {
    int e = 0xf78 + 64 * i;
    if (!u16(e) || !u16(e + 0x14) || !vulnerable(i)) continue;
    if (u16(e + 0x14) <= 0.05f * most) continue;  // small fry that keeps coming back
    float d = foe_distance(i);
    if (P.goal != G_REFILL) d += 0.05f * u16(e + 0x14) - (frozen(i) ? 8 : 0);
    if (P.goal == G_REFILL) d += 5 / std::max(0.05f, drop_chance(i));
    best = std::min(best, d);
  }
  return 60 * left + best;
}

bool can_open_lock(int hits) {
  int id = u16(0x1c37 + 2 * lock_plm()), mis = u16(0x9c6), supers = u16(0x9ca), pbs = u16(0x9ce);
  if (id < 0xc872) return pbs;     // yellow
  if (id < 0xc88a) return supers;  // green
  return mis >= hits || supers || (pbs && !eye_door(id));
}

// Tiles to the closest thing dropped by an enemy, or -1.
float drop_distance() {
  float best = -1;
  for (int i = 0; i < 18; i++) {
    int id = u16(0x1997 + 2 * i);
    if (id != 0xf337 && id != 0xf381) continue;  // US, European ROM
    float d = std::max(abs(s16(0x1a4b + 2 * i) - s16(0xaf6)), abs(s16(0x1a93 + 2 * i) - s16(0xafa))) / 16.0f;
    if (best < 0 || d < best) best = d;
  }
  return best;
}

// The closest enemy that has to be frozen before missiles hurt it (Metroids), or -1.
int cold_prey() {
  int beam = std::min(u16(0x9a6) & 15, 11), best = 200, prey = -1;
  if (!(beam & 2) || !(u16(0x9c6) || u16(0x9ca))) return -1;
  for (int i = 0; i < 32; i++) {
    int e = 0xf78 + 64 * i, table = u16(e) ? rom16(0xa0, u16(e) + 0x3c) : 0;
    if (!table || !u16(e + 0x14) || rom8(0xb4, table + beam) != 0xff || !(rom8(0xb4, table + 12) & 0x7f)) continue;
    int d = std::max(abs(s16(e + 2) - s16(0xaf6)), abs(s16(e + 6) - s16(0xafa)));
    if (d < best) best = d, prey = i;
  }
  return prey;
}

// Hits taken by things in the room that are shot open in several goes, such as Mother Brain's glass.
int g_root_cracks;
int cracks() {
  int n = 0;
  for (int i = 0; i < 40; i++) if (u16(0x1c37 + 2 * i)) n += std::min<int>(u16(0xdf0c + 2 * i), 30);
  return n;
}

uint64_t cell_key(uint64_t th, int frames) {
  int x = s16(0xaf6), y = s16(0xafa), mt = u8(0xa1f);
  int pose = mt == 4 || mt == 8 || mt == 0x11 ? 1 : mt == 3 || mt == 0x14 ? 2 : mt == 0x16 ? 3 : mt == 0x1a ? 5 : mt == 2 || mt == 6 ? 4 : 0;
  int vy = u16(0xb2e) ? (u16(0xb36) == 1 ? 1 : 2) : 0;
  int vx = u16(0xb42) + u16(0xb46);
  int vb = vx >= 6 ? 3 : vx >= 4 ? 2 : vx >= 2 ? 1 : 0;
  uint64_t k = P.fight ? (x / 32) | (uint64_t)(y / 32) << 12 : (x / P.cell_px) | (uint64_t)(y / P.cell_px) << 12;
  k = k << 3 | pose;
  k = k << 2 | vy;
  k = k << 2 | vb;
  k = k << 1 | (u8(0xa1e) == 8);
  if (on_ice()) k ^= 0x8CB92BA72F3D8DD7ull;
  k = k << 3 | (u16(0x9d2) & 7);
  k = k << 2 | (u16(0xa68) > 0 ? 3 : (u8(0xb3f) & 7) >> 1);  // spark stored, or stages of a speed boost
  if (int i = P.lock_arg >= 0 ? lock_plm() : -1; i >= 0 && eye_door(u16(0x1c37 + 2 * i)))  // what the eye is doing
    k ^= (uint64_t)(u16(0x1d27 + 2 * i) + 1) * 0xBF58476D1CE4E5B9ull;
  if (P.lock_arg >= 0) k ^= (uint64_t)(lock_hits_left() * 1000 + u16(0x9c6) + 1) * 0x94D049BB133111EBull;
  k ^= th * 0x9E3779B97F4A7C15ull;
  k ^= (uint64_t)(u16(0xe50) + 1) * 0xD6E8FEB86659FD93ull;  // enemies killed (opens grey doors)
  if (!P.fight) k ^= (uint64_t)(damage_dealt() / 30) * 0xC2B2AE3D27D4EB4Full;
  if (P.goal == G_REFILL) k ^= (uint64_t)((int)(refill_left() * 40 + 1) * 2 + (drop_distance() >= 0)) * 0x94D049BB133111EBull;
  if (int prey = cold_prey(); prey >= 0) k ^= (uint64_t)(u16(0xf8c + 64 * prey) / 50 * 2 + frozen(prey) + 1) * 0xFF51AFD7ED558CCDull;
  if (P.fight && u16(0xcd0)) k ^= u16(0xcd0) >= 60 ? 0x9FB21C651E98DF25ull : 0xD1342543DE82EF95ull;
  if (P.fight && P.weak[2] && weak_exposed()) k ^= 0x8CB92BA72F3D8DD7ull;
  if (P.fight) k ^= (uint64_t)(cracks() + 1) * 0xC4CEB9FE1A85EC53ull;
  if (P.fight) k ^= (uint64_t)(enemy_hp() / 20 + 7) * 0xA0761D6478BD642Full + (uint64_t)(frames / 60) * 0xE7037ED1A0B428DBull;
  else k ^= (uint64_t)(u16(0xcd2) > 0) * 0xE7037ED1A0B428DBull;  // bomb out
  for (int i = 0; i < 20; i++) k = (k ^ u8(0xd870 + i)) * 0x100000001b3ull;
  k ^= k >> 29;
  return k ? k : 1;
}

float g_root_cost_hp, g_root_ammo;
float ammo() { return u16(0x9c6) + 3 * u16(0x9ca) + 5 * u16(0x9ce); }
// Ammunition spent on anything but the door in the way.
float ammo_wasted() {
  return std::max(0.0f, g_root_ammo - ammo() - (P.lock_arg >= 0 ? 5 - lock_hits_left() : 0));
}

// ---- macro actions -------------------------------------------------------------------------
std::vector<int32_t> g_way;  // the way to follow with LEAP, as ledge_path gives it

struct Plan {
  Seg s[MAXSEG];
  int n = 0;
  void add(int btn, int len) {
    if (len > 0 && n && s[n - 1].btn == btn && btn < ROCKET) s[n - 1].n += len;
    else if (len > 0 && n < MAXSEG) s[n++] = {(uint16_t)btn, (uint16_t)len};
  }
};

// Facing direction while running with some speed, else 0.
int running() { return u16(0xb42) + u16(0xb46) >= 3 ? (u8(0xa1e) == 8 ? RT : LT) : 0; }

int pick_dir(float none = 0.15f) {
  if (int r = running()) if (rng.chance(0.7f)) return r;  // momentum is worth keeping
  if (rng.chance(none)) return 0;
  if (hint.dx && rng.chance(0.4f)) return hint.dx < 0 ? LT : RT;
  return rng.chance(0.5f) ? LT : RT;
}

// From Samus to the boss's weak spot, in pixels.
void weak_offset(int &dx, int &dy) {
  int e = 0xf78 + 64 * P.enemy_slot;
  dx = s16(e + 2) + P.weak[0] - s16(0xaf6);
  dy = s16(e + 6) + P.weak[1] - s16(0xafa);
}

// Closest living enemy within 12 tiles: offset in pixels.
bool near_enemy(int &dx, int &dy) {
  if (P.lock_arg >= 0) {  // the door itself is the thing to shoot
    int i = lock_plm();
    if (i >= 0) {
      int b = u16(0x1c87 + 2 * i) / 2, w = std::max(1, u16(0x7a5));
      dx = b % w * 16 + 8 - s16(0xaf6);
      dy = b / w * 16 + (eye_door(u16(0x1c37 + 2 * i)) ? 16 : 32) - s16(0xafa);
      if (std::max(abs(dx), abs(dy)) < 200) return true;
    }
  }
  if (P.fight && (P.weak[2] || P.push) && rng.chance(0.8f)) {
    weak_offset(dx, dy);
    if (!P.weak[2]) dy += rng.range(-60, 60);
    return std::max(abs(dx), abs(dy)) < 220;
  }
  int best = 200;
  for (int i = 0; i < 32; i++) {
    int e = 0xf78 + 64 * i, hp = u16(e + 0x14);
    if (!u16(e) || !hp || hp == 0x7fff || !vulnerable(i)) continue;
    int x = s16(e + 2) - s16(0xaf6), y = s16(e + 6) - s16(0xafa), d = std::max(abs(x), abs(y));
    if (d < best) best = d, dx = x, dy = y;
  }
  // The weak spot of a large boss can be far from its centre.
  if (P.fight && best < 200 && rng.chance(0.5f)) dy += rng.range(-100, 60);
  return best < 200;
}

// Hanging from the grapple beam.
bool hanging() { return u16(0x9d2) == 4 && u8(0xa1f) == 0x16; }

// Carried off by a boss (Draygon does it).
bool held() { return u8(0xa1f) == 0x1a; }

// Block types the grapple beam catches on: grapple blocks and the sparking spikes left by broken turrets.
bool catches(int b) { return W[0x10002 + 2 * b + 1] >> 4 == 0xe || (W[0x10002 + 2 * b + 1] >> 4 == 0xa && W[0x16402 + b] == 3); }

// While held: the buttons to aim the grapple beam at something it catches on, or 0.
int live_wire() {
  int w = u16(0x7a5), h = u16(0x7a7), x = s16(0xaf6), y = s16(0xafa);
  const int dirs[5][3] = {{-1, 0, LT}, {1, 0, RT}, {0, -1, UP}, {-1, -1, LT | R}, {1, -1, RT | R}};
  for (auto &d : dirs) {
    float step = d[0] && d[1] ? 5.6f : 8;
    for (int k = 2; k < 18; k++) {
      int tx = (int)(x + d[0] * step * k) >> 4, ty = (int)(y + d[1] * step * k) >> 4;
      if (tx < 0 || tx >= w || ty < 0 || ty >= h) break;
      int b = ty * w + tx, t = W[0x10002 + 2 * b + 1] >> 4;
      if (catches(b)) return d[2];
      if (t == 8 || t > 0xa) break;
    }
  }
  return 0;
}

// The creature at this point that the grapple beam catches on and that carries Samus along, or -1.
int hook_at(int x, int y, int reach = 4) {
  for (int i = 0; i < 32; i++) {
    int e = 0xf78 + 64 * i;
    if (!u16(e) || !u16(e + 0x14)) continue;
    int latch = rom16(0xa0, u16(e) + 0x1a);
    if ((latch == 0x8005 || latch == 0x8014) && abs(s16(e + 2) - x) <= u16(e + 0xa) + reach && abs(s16(e + 6) - y) <= u16(e + 0xc) + reach) return i;
  }
  return -1;
}

// Whether the grapple beam fired up (dir 0) or diagonally up (-1 left, 1 right) would catch on something.
bool can_grapple(int dir) {
  int w = u16(0x7a5), h = u16(0x7a7), x = s16(0xaf6), y = s16(0xafa) - 8;
  for (int k = 8; k < 150; k += 8) {
    int tx = (x + k * dir * 3 / 4) >> 4, ty = (y - (dir ? k * 3 / 4 : k)) >> 4;
    if (tx < 0 || tx >= w || ty < 0 || ty >= h) return false;
    int t = W[0x10002 + 2 * (ty * w + tx) + 1] >> 4;
    if (t == 0xe || hook_at(x + k * dir * 3 / 4, y - (dir ? k * 3 / 4 : k)) >= 0) return true;
    if (t == 8 || t > 0xa) return false;
  }
  return false;
}

// The side with a wall within a tile of Samus, or 0.
int wall_side() {
  int w = u16(0x7a5), h = u16(0x7a7), x = s16(0xaf6), y = std::clamp(s16(0xafa) >> 4, 0, h - 1);
  auto solid = [&](int px) {
    int t = px >> 4;
    if (t < 0 || t >= w) return false;
    int ty = W[0x10002 + 2 * (y * w + t) + 1] >> 4;
    return ty == 8 || (ty >= 0xb && !sham(ty, W[0x16402 + y * w + t]));
  };
  bool l = solid(x - 14), r = solid(x + 14);
  return l && r ? (rng.chance(0.5f) ? LT : RT) : l ? LT : r ? RT : 0;
}

void make_macro(Plan &p) {
  int mt = u8(0xa1f), eq = u16(0x9a2);
  bool balled = mt == 4 || mt == 8 || mt == 0x11 || mt == 7 || mt == 9 || mt == 0x12 || mt == 0x13;
  float w[AC_N], sum = 0;
  for (int i = 0; i < AC_N; i++) w[i] = P.act[i];
  if (!(eq & 4)) w[AC_MORPH] = w[AC_UNMORPH] = w[AC_BOMB] = 0;
  if (balled) { w[AC_AIM] = w[AC_MORPH] = w[AC_WALLJUMP] = w[AC_GRAPPLE] = w[AC_SPARK] = 0; w[AC_SHOOT] *= 0.3f; w[AC_BOMB] *= 3; w[AC_FIGHT] *= 0.2f; }
  else w[AC_UNMORPH] = w[AC_BOMB] = 0;
  if (!(eq & 0x4000)) w[AC_GRAPPLE] = 0;
  if (!(eq & 0x2000)) w[AC_SPARK] = 0;
  else if (abs(hint.dx) >= 3) w[AC_LONGRUN] *= 5;
  if (!P.weapon_mask || (P.weapon_mask == 1 && !u16(0x9d2))) w[AC_WEAPON] = 0;
  int ex = 0, ey = 0;
  bool foe = near_enemy(ex, ey);
  if (foe && P.lock_arg >= 0 && lock_hits_left() && u16(0x9d2) == 0) w[AC_WEAPON] *= 4;
  if (!foe && !P.fight) w[AC_FIGHT] *= 0.2f;
  else if (foe && abs(ex) < 110 && abs(ey) < 40) w[AC_FIGHT] *= 3;
  if (hint.tight) {
    if (balled) { w[AC_UNMORPH] *= 0.2f; w[AC_RUN] *= 2; }
    else w[AC_MORPH] *= 6;
  } else if (balled && !hint.tight) w[AC_UNMORPH] *= 3;
  if (hint.dy < 0) { w[AC_JUMP] *= 1.5f; w[AC_WALLJUMP] *= 2.5f; }
  else w[AC_WALLJUMP] *= 0.5f;
  if ((mt == 3 || mt == 0x14) && hint.dy < 0) {  // shooting would end the spin that wall jumps need
    w[AC_SHOOT] *= 0.2f; w[AC_AIM] *= 0.2f; w[AC_FIGHT] *= 0.2f; w[AC_IDLE] *= 0.3f;
    if (wall_side()) w[AC_WALLJUMP] *= 4;
  }
  if (u16(0x9d2) == 4 && !balled) {
    if (hanging()) for (int i = 0; i < AC_N; i++) w[i] *= i == AC_GRAPPLE ? 20 : 0.05f;
    else w[AC_GRAPPLE] *= 8;
  } else w[AC_GRAPPLE] = 0;
  if (!g_way.empty() && !balled && mt != 0xa && rng.chance(0.4f)) { p.add(LEAP, 1); return; }
  for (float v : w) sum += v;
  float t = rng.unit() * sum;
  int a = 0;
  while (a < AC_N - 1 && (t -= w[a]) >= 0) a++;
  if (P.elev[2] && abs(s16(0xaf6) - P.elev[0]) < 14 && abs(s16(0xafa) - P.elev[1]) < 48 && rng.chance(0.4f)) {
    p.add(0, rng.range(1, 6));
    p.add(P.elev[2], rng.range(4, 14));
    return;
  }
  if (int stage = u8(0xb3f) & 7; stage && running() && rng.chance(0.15f * stage)) {  // keep a building speed boost alive
    int r = running() | B;
    p.add(r, rng.range(4, 60));
    if (rng.chance(0.4f)) { p.add(r | A, rng.range(2, 40)); p.add(r, rng.range(1, 30)); }
    return;
  }
  if (hint.shot && !balled && rng.chance(0.25f)) {  // shoot the way free without losing speed
    int side = hint.sx < 0 ? LT : hint.sx > 0 ? RT : 0, ay = abs(hint.sy), ax = abs(hint.sx);
    int aim = ay * 2 < ax || !ay ? 0 : ax * 2 < ay ? (hint.sy < 0 ? UP : DN) : hint.sy < 0 ? R : L;
    int go = (u16(0xb36) == 1 || rng.chance(0.3f) ? A : 0) | (rng.chance(0.6f) ? side : 0);
    if (side && !aim) go |= side;
    p.add(aim | go, rng.range(1, 4));
    p.add(aim | go | X, 3);
    p.add(aim | go, rng.range(2, 30));
    return;
  }
  if (P.via && !beyond() && !balled && rng.chance(0.3f)) {  // take a run-up to the door and jump beyond it
    int go = hint.dx ? (hint.dx < 0 ? LT : RT) : rng.chance(0.5f) ? LT : RT;
    if (rng.chance(running() ? 0.1f : 0.8f)) p.add((go ^ (LT | RT)) | B, rng.range(20, 200));
    p.add(go | B, rng.range(20, 160));
    for (int k = rng.range(0, 2); k > 0; k--) {
      p.add(go | B | A, rng.range(4, 60));
      p.add(go | B, rng.range(5, 100));
    }
    return;
  }
  int d = pick_dir(), dash = rng.chance(running() ? 0.95f : 0.6f) ? B : 0;
  int aim = 0;
  switch (a) {
    case AC_RUN: p.add(pick_dir(0) | dash, rng.range(3, 20)); break;
    case AC_JUMP: p.add(d | dash | A, rng.range(4, 34)); break;
    case AC_SHOOT: p.add(d | dash | X | (rng.chance(0.3f) ? A : 0), rng.range(2, 4)); p.add(d | dash, rng.range(2, 12)); break;
    case AC_AIM: {
      const int aims[5] = {UP, R, L, DN, UP};
      aim = aims[rng.below(5)];
      int j = rng.chance(0.4f) ? A : 0;
      int dd = rng.chance(0.4f) ? d : 0;
      if (rng.chance(0.3f)) p.add(d, 2);
      p.add(aim | dd | j, rng.range(1, 6));
      p.add(aim | dd | j | X, 3);
      p.add(aim | dd | j, rng.range(1, 10));
      break;
    }
    case AC_WALLJUMP: {
      if (hint.dy < 0 && rng.chance(0.35f)) { p.add(CLIMB, 1); break; }
      // Spin into a wall, press away from it, jump again, and steer back for the next one.
      int wall = wall_side(), to = wall ? wall : rng.chance(0.5f) ? LT : RT;
      bool spinning = mt == 3 || mt == 0x14;
      if (!spinning && !u16(0xb36) && mt != 1) p.add(to | dash, rng.range(4, 20));  // only a jump out of a run spins
      if (!spinning) p.add(to | dash | A, rng.range(6, 30));
      else if (!wall || rng.chance(0.2f)) p.add(to | A, rng.range(2, 16));
      for (int k = rng.chance(0.4f) ? 2 : 1; k > 0; k--) {
        p.add(to ^ (LT | RT), rng.range(2, 4));
        p.add((to ^ (LT | RT)) | A, rng.chance(0.6f) ? rng.range(1, 8) : rng.range(8, 40));
        p.add((rng.chance(0.85f) ? to : to ^ (LT | RT)) | A, rng.range(6, 32));
      }
      break;
    }
    case AC_MORPH: {
      int hold = rng.chance(0.5f) ? A : 0;  // keep rising while morphing in the air
      if (!hold || rng.chance(0.3f)) p.add(hold, 1);
      p.add(DN | hold, rng.range(1, 6));
      p.add(hold, rng.range(1, 2));
      p.add(DN | hold, rng.range(1, 6));
      p.add(d | (rng.chance(0.5f) ? hold : 0), rng.range(0, 24));
      break;
    }
    case AC_UNMORPH: p.add(0, 1); p.add(UP, rng.range(2, 8)); if (rng.chance(0.6f)) { p.add(0, 2); p.add(UP, 3); } break;
    case AC_BOMB: p.add(X, 2); p.add(rng.chance(0.6f) ? 0 : d, rng.range(2, 50)); if (rng.chance(0.4f)) p.add(d, rng.range(4, 20)); break;
    case AC_WEAPON: p.add(SWITCH, 1); break;  // expanded while playing
    case AC_IDLE: p.add(0, rng.range(2, 24)); break;
    case AC_ELEVATOR: p.add(0, 1); p.add(rng.chance(0.5f) ? DN : UP, rng.range(6, 30)); break;
    case AC_GRAPPLE: {
      if (hanging()) {  // swing, climb the rope or let go
        int k = rng.range(1, 3);
        while (k--) p.add(X | (rng.chance(0.75f) ? d : 0) | (rng.chance(0.2f) ? UP : rng.chance(0.15f) ? DN : 0), rng.range(4, 30));
        if (rng.chance(0.4f)) p.add(d | (rng.chance(0.5f) ? A : 0), rng.range(2, 16));
        break;
      }
      const int aims[3] = {UP, R, R};
      aim = aims[rng.below(3)];
      if (rng.chance(0.5f)) p.add(d | A, rng.range(4, 25));
      p.add(d | aim, rng.range(1, 6));
      p.add(d | aim | X, rng.range(4, 12));
      p.add(d | X, rng.range(4, 50));
      if (rng.chance(0.3f)) p.add(d, rng.range(2, 16));
      break;
    }
    case AC_LONGRUN: {
      if (eq & 0x2000 && rng.chance(0.4f)) { p.add(CHARGE, 1); break; }
      int r = pick_dir(0) | B;
      p.add(r, rng.range(20, eq & 0x2000 ? 140 : 90));
      if (rng.chance(0.4f)) { p.add(r | A, rng.range(3, 30)); p.add(r, rng.range(1, 30)); }
      break;
    }
    case AC_REJUMP: { int k = rng.range(1, 3); while (k--) { p.add(d, rng.range(1, 4)); p.add(d | A, rng.range(3, 24)); } break; }
    case AC_SPARK: p.add(DN, rng.range(3, 8)); p.add(0, rng.range(1, 8)); p.add(A, 3); p.add(A | (rng.chance(0.5f) ? UP : d), rng.range(10, 60)); break;
    case AC_FIGHT: {
      const int aims[4] = {0, UP, R, L};
      aim = aims[rng.below(4)];
      int j = rng.chance(0.4f) ? A : 0, k = rng.range(1, 4);
      if (foe && rng.chance(0.7f)) {
        d = ex < 0 ? LT : RT;
        aim = abs(ey) < 20 ? 0 : ey < -2 * abs(ex) ? UP : ey < 0 ? R : L;
        if (rng.chance(0.6f)) j = 0;
      }
      if (d && rng.chance(0.5f)) p.add(d, 2);
      while (k--) { p.add((rng.chance(0.3f) ? d : 0) | aim | j | X, rng.range(1, 3)); p.add((rng.chance(0.4f) ? d : 0) | aim | j, rng.range(2, 9)); }
      break;
    }
  }
}

bool balled_up() {
  int mt = u8(0xa1f);
  return mt == 4 || mt == 7 || mt == 8 || mt == 9 || mt == 0x11 || mt == 0x12 || mt == 0x13;
}

// Charge beam: hold the shot through movement macros, release it at a target when full.
// Whether a power bomb laid here would break something.
bool blast_helps() {
  int w = u16(0x7a5), h = u16(0x7a7), x = s16(0xaf6) >> 4, y = s16(0xafa) >> 4;
  if (int i = P.lock_arg >= 0 ? lock_plm() : -1; i >= 0 && u16(0x1c37 + 2 * i) < 0xc872) {  // a door that wants one
    int at = u16(0x1c87 + 2 * i) / 2;
    if (abs(at % w - x) <= 8 && abs(at / w - y) <= 7) return true;
  }
  for (int ty = std::max(0, y - 6); ty <= std::min(h - 1, y + 6); ty++)
    for (int tx = std::max(0, x - 8); tx <= std::min(w - 1, x + 8); tx++) {
      int t = W[0x10002 + 2 * (ty * w + tx) + 1] >> 4, b = W[0x16402 + ty * w + tx];
      if ((t == 0xf && b < 8) || (t == 0xc && (b == 8 || b == 9))) return true;
    }
  return false;
}

// A solid enemy close by that only a charged shot kills: it may well block the way.
bool plugged(int &dx, int &dy) {
  for (int i = 0; i < 32; i++) {
    int e = 0xf78 + 64 * i;
    if (!u16(e) || !(u16(e + 0xe) & 0x8000) || !u16(e + 0x14) || !vulnerable(i)) continue;
    int table = rom16(0xa0, u16(e) + 0x3c);
    if (rom8(0xb4, (table ? table : 0xec1c) + std::min(u16(0x9a6) & 15, 11)) & 0x7f) continue;
    dx = s16(e + 2) - s16(0xaf6), dy = s16(e + 6) - s16(0xafa);
    if (std::max(abs(dx), abs(dy)) < 100) return true;
  }
  return false;
}

// The eye in the door that bars the way, if a missile from where Samus stands can hit it once it opens:
// offset from her and the direction to aim in; jump: only from a jump. Such an eye stays shut if she is too close.
bool eye_in_sight(int &dx, int &aim, bool &jump) {
  int i = P.lock_arg >= 0 && !u16(0xb36) && !balled_up() ? lock_plm() : -1;
  if (i < 0 || !eye_door(u16(0x1c37 + 2 * i)) || !u16(0x9c6)) return false;
  int b = u16(0x1c87 + 2 * i) / 2, w = std::max(1, u16(0x7a5));
  dx = b % w * 16 + 8 - s16(0xaf6);
  int dy = b / w * 16 + 16 - s16(0xafa), side = abs(dx);
  if (side < 24 || side > 104 || abs(dy) > 70) return false;
  aim = abs(dy) < 14 ? 0 : dy < 0 ? R : L;
  jump = aim && abs(side - 8 - abs(dy)) > 26;
  return !jump || dy < 0;
}
bool eye_open() {
  int i = lock_plm();
  return i >= 0 && W[0x10002 + u16(0x1c87 + 2 * i) + 1] >> 4 == 0xc;
}

// A row of crumbling blocks under a ceiling so low that only the ball fits: its direction (-1, 1) from Samus, 0 if there
// is none near with an open way in; mouth: where the ceiling comes down, row: the floor there.
int crumbling(int &mouth, int &row) {
  const uint8_t *ty = W + 0x10002, *bt = W + 0x16402;
  int w = u16(0x7a5), h = u16(0x7a7), x = s16(0xaf6) >> 4, y = s16(0xafa) >> 4;
  auto type = [&](int c, int r) { return ty[2 * (r * w + c) + 1] >> 4; };
  auto shut = [&](int t) { return t == 8 || t == 1 || t == 0xb || t == 0xc || t == 0xf; };
  int side = rng.chance(0.5f) ? 1 : -1;
  for (int k = 0; k < 2; k++, side = -side)
    for (int r = std::max(2, y - 4); r < std::min(h, y + 7); r++) {
      mouth = -1, row = r;
      for (int c = x + side, run = 0, far = 0, high = 0; far < 60 && c > 0 && c < w; far++, c += side) {
        bool low = !shut(type(c, r - 1)) && shut(type(c, r - 2)) && shut(type(c, r));
        if (low) high = 0;
        else if (shut(type(c, r - 1)) || ++high > 2) mouth = -1;  // gaps in the ceiling do not matter
        if (low && mouth < 0) mouth = c;
        run = low && type(c, r) == 0xb && bt[r * w + c] < 8 ? run + 1 : 0;
        if (run >= 4) return side;
      }
    }
  return 0;
}

// Where a shinespark straight up from the floor Samus is on brings her closest to the goal: the middle of that shaft, in
// pixels, and how far she can be off it; -1 if none helps.
int shaft(uint64_t th, int &play) {
  if (targets.empty()) return -1;
  const DistMap &m = dist_map(th);
  int x = std::clamp(s16(0xaf6) >> 4, 0, m.w - 1), y = std::clamp(s16(0xafa) >> 4, 0, m.h - 1), lo = std::max(1, x - 50), hi = std::min(m.w - 2, x + 50);
  std::vector<int> ends(m.w, INT32_MAX);
  int best = m.d[y * m.w + x] - 3, col = -1;
  auto type = [&](int c, int r) { return block_type(r * m.w + c, m.w, m.w * m.h); };
  auto air = [](int t) { return t == 0 || t == 2 || (t >= 4 && t <= 7); };
  for (int c = lo; c <= hi; c++) {
    int foot = y;
    while (foot > std::max(1, y - 3) && !air(type(c, foot))) foot--;
    while (foot < std::min(m.h - 2, y + 5) && !(air(type(c, foot)) && !air(type(c, foot + 1)))) foot++;
    if (foot >= std::min(m.h - 2, y + 5)) continue;
    int top = foot, least = INT32_MAX;
    for (int r = foot; r >= 0; r--) {
      int t = type(c, r), i = r * m.w + c, b = W[0x16402 + i];
      if (!air(t) && t != 9 && !(t == 0xb && b >= 0xe && b <= 0xf) && !(t == 0xf && b < 8)) break;
      top = r, least = std::min<int>(least, m.d[i]);
    }
    if (foot - top < 6) continue;
    ends[c] = least;
    if (least < best) best = least, col = c;
  }
  if (col < 0) return -1;
  int a = col, b = col;
  while (a > lo && ends[a - 1] <= best + 3) a--;
  while (b < hi && ends[b + 1] <= best + 3) b++;
  if (b == a) return -1;  // too narrow
  play = (b - a + 1) * 8 - 8;
  return (a + b + 1) * 8;
}

void make_plan(Plan &p) {
  int cc = u16(0xcd0), ex, ey, mt = u8(0xa1f);
  bool can = (u16(0x9a6) & 0x1000) && u16(0x9d2) == 0 && mt != 4 && mt != 8 && mt != 0x11;
  bool foe = can && near_enemy(ex, ey), leap_up;
  if (P.lock_arg >= 0 && rng.chance(0.3f) && eye_in_sight(ex, ey, leap_up)) { p.add(STARE, 1); return; }
  if (P.fight && (P.weapon_mask & 16) && held() && rng.chance(0.7f)) { p.add(SWING, 1); return; }
  if ((P.weapon_mask & 16) && !balled_up() && (hanging() || can_grapple(-1) || can_grapple(0) || can_grapple(1)) && rng.chance(hanging() ? 0.7f : 0.4f)) {
    p.add(SWING, 1);
    return;
  }
  if (!P.fight && (u16(0x9a2) & 4) && !balled_up() && !u16(0xb36) && rng.chance(0.4f) && crumbling(ex, ey)) { p.add(ROLL, 1); return; }
  if ((u16(0x9a2) & 0x2000) && !P.fight && !balled_up() && !u16(0xb36) && u16(0x9c2) > spark_end() + 50 && rng.chance(0.08f)) { p.add(ROCKET, 1); return; }
  if (hint.hard && !P.fight && u16(0x9ca) && !u16(0xb36) && rng.chance(0.15f)) { p.add(CRACK, 1); return; }
  if (P.fight && P.weak[2] && foe && !balled_up() && rng.chance(0.15f)) { p.add(SNIPE, 1); return; }
  if ((P.weapon_mask & 8) && !P.fight && u16(0x9ce) && (u16(0x9a2) & 4) && !u16(0x592) && rng.chance(P.lock_arg >= 0 ? 0.12f : 0.06f) && (P.goal == G_KILLS ? foe : blast_helps())) {
    p.add(BLAST, 1);
    return;
  }
  if ((u16(0x9a2) & 0x200) && !balled_up() && !hanging() && (mt == 3 || !u16(0xb36)) && rng.chance(P.fight ? 0.05f : mt == 3 ? 0.4f : 0.12f)) {
    p.add(FLY, 1);
    return;
  }
  if (can && !P.fight && !u16(0xb36) && rng.chance(0.15f) && plugged(ex, ey)) {
    int d = ex < 0 ? LT : RT, side = abs(ex), aim = ey < -24 ? (side < 24 ? UP : R) : 0;
    p.add(d | X, 3);
    if (aim == UP && side > 4) p.add(d | X, side / 2);  // right under it
    p.add(X, std::max(1, 64 - cc));
    if (ey > 4 && ey < 30) { p.add(DN | X, 4); p.add(X, 8); }  // kneeling
    p.add(aim | X, 3);
    p.add(aim, rng.range(6, 20));
    return;
  }
  if (can && !hanging() && rng.chance(0.35f) && cold_prey() >= 0) { p.add(HUNT, 1); return; }
  bool open = !P.fight || !P.weak[2] || weak_exposed();
  if (can && foe && cc >= 60 && rng.chance(!open ? 0.1f : P.fight && P.weak[2] ? 0.8f : 0.5f)) {
    int d = ex < 0 ? LT : RT, aim = abs(ey) < 24 ? 0 : ey < -2 * abs(ex) ? UP : ey < 0 ? R : L;
    if (rng.chance(0.2f)) { const int aims[4] = {0, UP, R, L}; aim = aims[rng.below(4)]; }
    int keep = rng.chance(0.5f) ? A : 0;
    p.add(d | aim | X | keep, rng.range(1, 3));
    p.add(aim | X | keep, rng.range(1, 6));
    p.add(aim | keep, 3);
    return;
  }
  if (can && !P.fight && !hanging() && !u16(0xb36) && rng.chance(on_ice() ? 0.7f : 0.4f) && icy_foe() >= 0) { p.add(STEP, 1); return; }
  make_macro(p);
  if (!can || !p.n || p.s[0].btn == SWITCH || !(foe || cc) || !rng.chance(cc ? 0.9f : P.fight ? 0.4f : 0.1f)) return;
  for (int i = 0; i < p.n; i++) if (p.s[i].btn & X) return;
  for (int i = 0; i < p.n; i++) p.s[i].btn |= X;
}

// Tiles between Samus and the locked door in the way (0: none).
float lock_distance() {
  int i = P.lock_arg >= 0 ? lock_plm() : -1;
  if (i < 0) return 0;
  int b = u16(0x1c87 + 2 * i) / 2, w = std::max(1, u16(0x7a5));
  return std::max(abs(b % w - (s16(0xaf6) >> 4)), abs(b / w - (s16(0xafa) >> 4)));
}

int want_weapon() {
  if (lock_distance() > 14) return 0;  // save the ammunition for the door
  int opts[6], n = 0;
  for (int i = 0; i < 6; i++) if (P.weapon_mask >> i & 1) {
    if (i == 1 && !u16(0x9c6)) continue;
    if (i == 2 && !u16(0x9ca)) continue;
    if (i == 3 && !u16(0x9ce)) continue;
    if (i == 4 && !(u16(0x9a2) & 0x4000)) continue;
    opts[n++] = i;
  }
  return n ? opts[rng.below(n)] : -1;
}

// ---- shared structures ---------------------------------------------------------------------
void lock() { pthread_mutex_lock(&S->mu); }
void unlock() { pthread_mutex_unlock(&S->mu); }
bool hless(const HeapItem &a, const HeapItem &b) { return a.p > b.p; }
void hpush(HeapItem it) {
  if (S->n_heap >= max_nodes * 2) return;
  heap[S->n_heap++] = it;
  std::push_heap(heap, heap + S->n_heap, hless);
}
float prio(const Node &n) {
  return P.w_dist * n.h + P.w_visit * (0.2f + 1.3f * rng.unit()) * n.visits + P.w_region * S->region_visits[n.region] + P.w_frame * (P.fight ? n.frames : n.cost) + P.w_noise * rng.unit();
}

uint64_t store(const uint8_t *st, uint32_t &len) {
  static std::vector<uint8_t> buf;
  size_t np = (snap + PAGE - 1) / PAGE, bm = (np + 7) / 8;
  buf.resize(bm + snap + PAGE);
  memset(buf.data(), 0, bm);
  size_t o = bm;
  for (size_t i = 0; i < np; i++) {
    size_t n = std::min<size_t>(PAGE, snap - i * PAGE);
    if (memcmp(st + i * PAGE, root + i * PAGE, n)) {
      buf[i >> 3] |= 1 << (i & 7);
      memcpy(&buf[o], st + i * PAGE, n);
      o += n;
    }
  }
  uint64_t at = S->arena_top.fetch_add(o);
  if (at + o > arena_cap) return ~0ull;
  memcpy(arena + at, buf.data(), o);
  len = o;
  return at;
}
void fetch(const Node &nd, uint8_t *st) {
  size_t np = (snap + PAGE - 1) / PAGE, bm = (np + 7) / 8;
  const uint8_t *b = arena + nd.blob, *q = b + bm;
  for (size_t i = 0; i < np; i++) {
    size_t n = std::min<size_t>(PAGE, snap - i * PAGE);
    if (b[i >> 3] >> (i & 7) & 1) { memcpy(st + i * PAGE, q, n); q += n; }
    else memcpy(st + i * PAGE, root + i * PAGE, n);
  }
}

float node_cost(int frames) {
  return frames + P.w_damage * (g_root_cost_hp - u16(0x9c2)) + P.w_ammo * (g_root_ammo - ammo());
}

// Estimated work left, in tiles.
float estimate(uint64_t th) {
  float h = heuristic(th), aim = 0;
  if (P.act[AC_LONGRUN] > 1 && running()) h -= 2.5f * (u8(0xb3f) & 7);  // asked to build up a speed boost
  if (P.via) h += beyond() ? -2.0f * std::min(8, u16(0xb42) + u16(0xb46)) : 60;  // speed is what the run-up was for
  if (P.kill) { float k = kill_cost(); if (k > 0) h = 0.1f * h + 100 + k; }
  h = std::max(1.0f, h - P.w_kill * damage_dealt());
  if (P.lock_arg >= 0) {
    int hits = lock_hits_left();
    h += 12 * hits;
    h += 2 * ammo_wasted();
    if (hits && !can_open_lock(hits)) h += 100;  // wasted the ammunition
  }
  h += P.w_hurt * 100 * std::max(0.0f, g_root_cost_hp - u16(0x9c2)) / g_root_cost_hp;
  if (P.goal != G_REFILL) h += 0.02f * P.w_ammo * ammo_wasted();
  if (P.goal == G_REFILL) {
    float d = drop_distance();
    h += 60 * refill_left() + (d >= 0 ? d : 15 + 0.5f * kill_cost());
  }
  if (P.fight && P.weak[2]) {  // stand where a straight or diagonal shot hits, with a charged beam
    int dx, dy;
    weak_offset(dx, dy);
    dx = abs(dx);
    int off = std::min({abs(dy), abs(dx - abs(dy)), dx});
    aim = std::min(6.0f, off / 12.0f) + std::max(0, std::max(dx, abs(dy)) - 160) / 16.0f;
    if ((u16(0x9a6) & 0x1000) && u16(0xcd0) < 60) aim += 2;
  }
  if (P.fight) {
    float f = std::max(0.0f, (g_root_cost_hp - u16(0x9c2)) / g_root_cost_hp);
    h = P.w_boss * enemy_hp() + 60 * f + 25 * f * f * f - 0.02f * P.w_ammo * std::min(ammo(), 100.0f) + aim - 6 * std::clamp(cracks() - g_root_cracks, 0, 30);  // drops refill missiles
  }
  if (P.fight && P.push && u16(0xf9c + 64 * P.enemy_slot)) h -= 4;  // hit, about to stagger back
  return h;
}

// Returns the new node's id, or -1 if it was not worth keeping.
int file_node(int parent, const Plan &played, int frames, bool won, std::vector<uint8_t> &st) {
  uint64_t th = hash_tiles(), key = won ? 0 : cell_key(th, frames);
  float cost = node_cost(frames);
  float h = won ? 0 : estimate(th);
  Cell *c = nullptr;
  if (!won) {
    lock();
    uint32_t i = key & (cell_cap - 1);
    while (cells[i].key && cells[i].key != key) i = (i + 1) & (cell_cap - 1);
    bool take = !cells[i].key || nodes[cells[i].node].cost > cost + 2;
    unlock();
    if (!take) return -1;
  }
  Node nd{};
  nd.parent = parent;
  nd.frames = frames;
  nd.cost = cost;
  nd.h = h - (!P.fight && on_ice() ? 15 : 0);
  nd.region = region_of(s16(0xaf6), s16(0xafa));
  nd.epoch = g_epoch;
  for (int i = 0; i < MAXSEG; i++) nd.seg[i] = i < played.n ? played.s[i] : Seg{0, 0};
  sm_save(st.data());
  nd.blob = store(st.data(), nd.blob_len);
  if (nd.blob == ~0ull) { S->stop = 1; return -1; }
  lock();
  if (S->n_nodes >= max_nodes) { S->stop = 1; unlock(); return -1; }
  int id = S->n_nodes;
  if (won) {
    S->n_nodes++;
    nodes[id] = nd;
    if (S->best_sol < 0 || cost < S->best_cost) {
      S->best_sol = id;
      S->best_cost = cost;
      S->best_loss = (g_root_cost_hp - u16(0x9c2)) / g_root_cost_hp + (P.w_ammo > 20 ? 0.02f * ammo_wasted() : 0);
    }
    if (S->n_sol++ == 0) S->t_first = now();
    if (S->n_sol >= P.solutions && S->best_loss < 0.08f) S->stop = 1;
  } else {
    uint32_t i = key & (cell_cap - 1);
    while (cells[i].key && cells[i].key != key) i = (i + 1) & (cell_cap - 1);
    c = &cells[i];
    if (c->key && nodes[c->node].cost <= cost + 2) { unlock(); return -1; }
    if (c->key) {
      nd.visits = nodes[c->node].visits / 2;
      nodes[c->node].visits = 1u << 30;  // superseded: skipped when popped
    } else {
      c->key = key;
      S->n_cells++;
    }
    S->n_nodes++;
    nodes[id] = nd;
    c->node = id;
    hpush({prio(nd), id});
    if (P.goal == G_REFILL && refill_left() < S->best_refill - 0.02f) { S->best_refill = refill_left(); S->best_partial = id; }
    if (h < S->best_h) S->best_h = h, S->best_x = s16(0xaf6), S->best_y = s16(0xafa);
    // Worth keeping if all else fails: on firm ground and still able to open the door.
    if (P.goal != G_REFILL && P.goal != G_BOSS && h < S->partial_h && !u16(0xb36) && !(P.lock_arg >= 0 && ammo_wasted() >= 3))
      S->partial_h = h, S->best_partial = id;
  }
  unlock();
  return id;
}

// Face the boss, wait with a charged beam or a missile ready until its weak part is exposed, and shoot at it.
Status snipe(Plan &done) {
  Status r = RUNNING;
  auto play = [&](int btn, int most, auto until) {
    int k = 0;
    while (k < most && r == RUNNING && !until()) sm_step(btn, 1, 0), k++, r = status();
    done.add(btn, k);
  };
  auto never = [] { return false; };
  int dx, dy, hp = u16(0x9c2), hold = (u16(0x9a6) & 0x1000) && !u16(0x9d2) ? X : 0;
  weak_offset(dx, dy);
  if ((dx < 0) != (u8(0xa1e) == 4)) play((dx < 0 ? LT : RT) | hold, 3, never);
  play(hold, 240, [&] { return (int)u16(0x9c2) < hp || ((!hold || u16(0xcd0) >= 60) && weak_exposed()); });
  if (r != RUNNING || (int)u16(0x9c2) < hp) return r;
  weak_offset(dx, dy);
  int aim = abs(dy) < 24 ? 0 : dy < 0 ? R : L;
  if (rng.chance(0.3f)) aim = rng.chance(0.5f) ? R : L;
  play(aim | hold, 2, never);
  if (hold) play(aim, 3, never);
  else play(aim | X, 3, never), play(aim, 5, never);
  play(hold, rng.range(5, 25), never);
  return r;
}

// Wait with a missile ready for the eye of a door to open, and hit it each time it does.
Status stare(Plan &done) {
  Status r = RUNNING;
  auto play = [&](int btn, int most, auto until) {
    int k = 0;
    while (k < most && r == RUNNING && !until()) sm_step(btn, 1, 0), k++, r = status();
    done.add(btn, k);
  };
  auto never = [] { return false; };
  int dx, aim;
  bool jump;
  while (u16(0x9d2) != 1 && done.n + 4 < MAXSEG && r == RUNNING) play(SEL, 2, never), play(0, 2, never);
  for (int k = 0; k < 6 && done.n + 10 < MAXSEG && r == RUNNING && lock_plm() >= 0; k++) {
    if (!eye_in_sight(dx, aim, jump)) break;
    int d = dx < 0 ? LT : RT;
    if ((dx < 0) != (u8(0xa1e) == 4)) play(d, 3, never);
    play(jump ? 0 : aim, 260, [] { return eye_open(); });
    if (!eye_open()) break;
    if (jump) {
      int i = lock_plm(), top = u16(0x1c87 + 2 * i) / 2 / std::max(1, u16(0x7a5)) * 16;
      play(A, 40, [&] { return s16(0xafa) - 6 < top + rng.range(20, 30); });
      play(A | X, 2, never);
      play(0, 60, [] { return !u16(0xb36) && !u16(0xb2e); });
    } else {
      play(aim | X, 3, never);
    }
    play(jump ? 0 : aim, 50, [] { return !eye_open(); });
  }
  return r;
}

// Roll over crumbling blocks before they give way: a ball formed while running keeps the speed.
struct Hop { int start = 0, hold = 0, land = -1; };  // take-off and jump, and how far from the low ceiling she came down on the row

Status roll_once(Plan &done, bool &hard, bool &over, Hop &hop) {
  Status r = RUNNING;
  auto play = [&](int btn, int most, auto until) {
    int k = 0;
    while (k < most && r == RUNNING && !until()) sm_step(btn, 1, 0), k++, r = status();
    done.add(btn, k);
  };
  auto never = [] { return false; };
  int mouth, row, side = crumbling(mouth, row), go = (side < 0 ? LT : RT) | B, last = -1, same = 0;
  if (!side) return r;
  auto left = [&] { return (mouth * 16 + 8 - s16(0xaf6)) * side; };  // pixels to the low ceiling
  auto stuck = [&] { same = s16(0xaf6) == last ? same + 1 : 0; last = s16(0xaf6); return same > 6; };
  if (rng.chance(left() < 100 ? 0.8f : 0.3f)) play(go ^ (LT | RT), rng.range(10, 110), stuck), same = 0;
  int margin = rng.range(2, 14), w = u16(0x7a5), start = rng.range(12, 90);
  auto edge = [&] {  // the floor ends
    int x = (s16(0xaf6) + side * margin) >> 4, y = s16(0xafa) + u16(0xb00) + 2;
    return !u16(0xb36) && !(block_type((y >> 4) * w + x, w, w * u16(0x7a7)) || block_type(((y >> 4) + 1) * w + x, w, w * u16(0x7a7)));
  };
  bool up = row * 16 < s16(0xafa) + u16(0xb00) - 8;  // the row is above her floor: a jump onto its first blocks
  int high = (s16(0xafa) + u16(0xb00)) / 16 - row, hold = rng.range(8, 18);
  if (up && high > 5) return r;
  if (up && hop.land >= 0 && rng.chance(0.8f)) start = hop.start + rng.range(-8, 8), hold = std::max(4, hop.hold + rng.range(-1, 1));
  else if (up) start = rng.range(60, 200);
  hard = up;
  auto ready = [&] { return left() < start && !u16(0xb36) && u16(0xb42) * 4 + (u16(0xb44) >> 14) + u16(0xb46) * 4 >= 10; };
  for (int k = 0; k < 3 && r == RUNNING && !ready() && same <= 6; k++) {
    play(go, 160, [&] { return ready() || edge() || stuck(); });
    if (edge() && !ready()) play(go | A, rng.range(6, 30), never);
  }
  if (!ready()) return r;
  if (up) {
    play(go | A, hold, never);
    play(go, 60, [&] { return !u16(0xb36); });
    if (abs(s16(0xafa) + u16(0xb00) - row * 16) > 12) return r;  // not on the ledge
    if (left() > hop.land) hop = {start, hold, left()};
    play(go, rng.range(0, 4), never);
  }
  play(DN | B, 1, never), play(B, 1, never), play(DN | B, 1, never);
  same = 0;
  int stop = rng.chance(0.5f) ? -rng.range(48, 260) : -100000;  // the way on may be down through the blocks half-way
  play(go, 260, [&] { return left() < stop || left() < -32 && s16(0xafa) > row * 16 + 8 || stuck(); });
  if (left() < stop) play(go ^ (LT | RT) ^ B, 40, [&] { return s16(0xafa) > row * 16 + 8 || u16(0xb42) + u16(0xb46) < 1; }), play(0, 40, [&] { return s16(0xafa) > row * 16 + 24; });
  over = left() < -64;
  return r;
}

// Up onto a high row the take-off has to fit to a few pixels: several goes from the same place.
Status roll(Plan &done) {
  static std::vector<uint8_t> from;
  from.resize(snap);
  sm_save(from.data());
  bool hard = false, over = false;
  Hop hop;  // the best one so far: the more room on the row, the faster the ball
  Status r = roll_once(done, hard, over, hop);
  for (int k = 0; k < 24 && hard && !over && r != WON; k++) {
    sm_load(from.data());
    done.n = 0;
    r = roll_once(done, hard, over, hop);
  }
  return r;
}

// Shoot the block that only super missiles break, and go back to the beam.
Status crack(Plan &done) {
  Status r = RUNNING;
  auto play = [&](int btn, int most, auto until) {
    int k = 0;
    while (k < most && r == RUNNING && !until()) sm_step(btn, 1, 0), k++, r = status();
    done.add(btn, k);
  };
  auto never = [] { return false; };
  int block = hint.hard, w = std::max(1, u16(0x7a5));
  auto broken = [&] { return W[0x10002 + 2 * block + 1] >> 4 != 0xc; };
  for (int k = 0; k < 2 && balled_up() && r == RUNNING; k++) play(UP, 12, [] { return !balled_up(); }), play(0, 6, never);
  while (u16(0x9d2) != 2 && done.n + 12 < MAXSEG && r == RUNNING) play(SEL, 2, never), play(0, 2, never);
  int dx = (block % w) * 16 + 8 - s16(0xaf6), dy = (block / w) * 16 + 8 - s16(0xafa), d = dx < 0 ? LT : RT;
  bool over = abs(dx) < 12;
  if (!over && (dx < 0) != (u8(0xa1e) == 4)) play(d, 3, never);
  int aim = over ? (dy < 0 ? UP : DN) : dy < -abs(dx) / 2 ? R : dy > abs(dx) / 2 + 16 ? L : 0;
  if (!aim && dy > 2 && rng.chance(0.8f)) play(DN, 3, never), play(0, 8, never);  // on one knee
  if (over && dy > 0) play(A, rng.range(6, 16), never);
  else if (!aim && dy < -14) play(A, 40, [&] { return s16(0xafa) - 6 < (block / w) * 16 + rng.range(6, 12); });
  play(aim, 3, never);
  play(aim | X, 3, never);
  play(aim, 40, broken);
  while (u16(0x9d2) && done.n + 3 < MAXSEG && r == RUNNING) play(SEL, 2, never), play(0, 2, never);
  return r;
}

// Catch something overhead with the grapple beam and swing from it.
Status swing(Plan &done) {
  Status r = RUNNING;
  auto play = [&](int btn, int most, auto until) {
    int k = 0;
    while (k < most && r == RUNNING && !until()) sm_step(btn, 1, 0), k++, r = status();
    done.add(btn, k);
  };
  auto never = [] { return false; };
  int way = hint.dx ? hint.dx : rng.chance(0.5f) ? -1 : 1;
  if (rng.chance(0.15f)) way = -way;
  way = way < 0 ? -1 : 1;
  int dir = can_grapple(way) ? way : can_grapple(0) ? 0 : -way, d = way < 0 ? LT : RT;
  if (u16(0x9d2) != 4) {
    int at = u16(0x9d2);  // straight to the grapple beam: it follows the power bombs in the HUD
    while (at != 4 && done.n + 5 < MAXSEG && r == RUNNING) {
      play(SEL, 2, never), play(0, 2, never);
      if (u16(0x9d2) == at || (at = u16(0x9d2)) == 0) break;
    }
    if (at != 4) return r;
  }
  if (held()) {  // earth the boss through Samus once something live comes within reach
    int hp = enemy_hp(), wire = 0;
    play(0, 1500, [&] { return !held() || (wire = live_wire()); });
    if (!wire || r != RUNNING) return r;
    play(wire, 1, never);
    play(wire | X, 24, [&] { return enemy_hp() < hp; });
    int k = 0;  // hold on for as long as it hurts, also past the goal of this stage
    for (int last = 0; enemy_hp() < hp && enemy_hp() > 0 && held() && last < 30 && k < 300 && r != LOST; k++) {
      int before = enemy_hp();
      sm_step(X, 1, 0);
      last = enemy_hp() < before ? 0 : last + 1;
      if (Status now = status(); r != WON || now == LOST) r = now;
    }
    done.add(X, k);
    return r;
  }
  int aim = dir ? R | (dir < 0 ? LT : RT) : UP;
  if (!hanging()) play(aim, 2, never), play(aim | X, 24, hanging);
  if (!hanging() || r != RUNNING) return r;
  if (int i = hook_at(s16(0xd08), s16(0xd0a), 12); i >= 0 && rng.chance(0.7f)) {  // ride the creature to the top of its round
    int y = 0xf78 + 64 * i + 6, top = s16(y), up = rng.chance(0.7f) ? UP : 0;
    play(up | X, 500, [&] { top = std::min(top, (int)s16(y)); return !hanging() || (s16(y) > top + 1 && u16(0xcfe) <= 16); });
    if (rng.chance(0.4f)) play(up | X, 500, [&] { bool turned = s16(y) > top + 1; top = s16(y); return !hanging() || !turned; }),
      play(up | X, 500, [&] { top = std::min(top, (int)s16(y)); return !hanging() || s16(y) > top + 1; });
    if (rng.chance(0.5f)) play(d | X, rng.range(4, 40), never);
    int off = rng.below(4);
    if (off) play((off == 1 ? X : 0) | (off == 3 ? 0 : d) | A, rng.range(2, 20), never);
    return r;
  }
  if (rng.chance(0.2f)) {
    play(d | X, rng.range(10, 110), never);
    return r;
  }
  if (rng.chance(0.8f)) {  // the rope pulls in by itself; a long one swings further
    play(X, 60, [] { return !hanging() || u16(0xcfe) <= 8; });
    play(DN | X, rng.range(10, 45), [] { return !hanging(); });
  }
  int lead = rng.range(0, 90), was = s16(0xaf6), push = d;  // let go on the way there, that far past the block
  for (int k = 0; k < 260 && r == RUNNING && hanging(); k++) {
    int x = s16(0xaf6);
    if (x != was) push = x > was ? RT : LT;  // along with the swing, to make it grow
    if ((x - was) * way > 0 && (x - s16(0xd08)) * way >= lead) break;
    was = x;
    play(push | X, 1, never);
    if (done.n + 3 >= MAXSEG) break;
  }
  return r;
}

// Freeze an enemy with the Ice Beam, at a moment that suits, and jump on it.
Status icy_step(Plan &done) {
  Status r = RUNNING;
  auto play = [&](int btn, int most, auto until) {
    int k = 0;
    while (k < most && r == RUNNING && !until()) sm_step(btn, 1, 0), k++, r = status();
    if (done.n && done.s[done.n - 1].btn == btn) done.s[done.n - 1].n += k;
    else if (k) done.add(btn, k);
  };
  auto never = [] { return false; };
  int i = icy_foe(), e = 0xf78 + 64 * i, dx = 0, dy = 0;
  if (i < 0) return r;
  auto look = [&] { dx = s16(e + 2) - s16(0xaf6), dy = s16(e + 6) - s16(0xafa) + 8; };
  auto feet = [] { return s16(0xafa) + u16(0xb00); };
  for (int shot = 0; shot < 3 && !frozen(i) && r == RUNNING; shot++) {
    auto aligned = [&] { look(); return abs(dy) < 14 || abs(dx) < 10 || abs(abs(dx) - abs(dy)) < 12; };
    auto it = dist_cache.find(hash_tiles());
    if (rng.chance(0.5f) && it != dist_cache.end()) {  // look ahead for the place on its round where it helps most
      const DistMap &m = it->second;
      auto worth = [&] {
        int x = std::clamp(s16(e + 2) >> 4, 0, m.w - 1), y = std::clamp((s16(e + 6) - 24) >> 4, 0, m.h - 1);
        return (int)m.d[y * m.w + x];
      };
      static std::vector<uint8_t> now_;
      now_.resize(snap);
      sm_save(now_.data());
      int best = 1 << 20;
      for (int k = 0; k < 200; k++) {
        if (aligned()) best = std::min(best, worth());
        sm_step(0, 1, 0);
      }
      sm_load(now_.data());
      if (best < 1 << 20) play(0, 200, [&] { return aligned() && worth() <= best; });
    } else {
      int spot = rng.chance(0.5f) ? s16(e + 2) : -1;  // or any place
      play(0, rng.range(1, 60), never);
      play(0, 200, [&] { return aligned() && (spot < 0 || abs(s16(e + 2) - spot) < 12 || dy < -60); });
    }
    look();
    int side = dx < 0 ? LT : RT, aim = abs(dy) < 14 ? 0 : abs(dx) < 10 ? UP : R;
    if ((dx < 0) != (u8(0xa1e) == 4) && aim != UP) play(side, 2, never);
    play(aim, 2, never);
    play(aim | X, 2, never);
    play(aim, 30, [&] { return frozen(i) || !u16(e); });
  }
  if (!frozen(i) || !u16(e) || r != RUNNING) return r;
  look();
  if (int near = rng.range(0, 60); abs(dx) > near + 8) play(dx < 0 ? LT : RT, 60, [&] { look(); return abs(dx) <= near + 8 || u16(0xb36); });
  play(0, 3, never);
  int top = s16(e + 6) - u16(e + 0xc), rise = rng.range(0, 8);
  for (int k = 0; k < 110 && r == RUNNING && done.n + 2 < MAXSEG; k++) {  // no somersault: the Screw Attack would break it
    look();
    bool above = feet() < top + 2;
    int to = abs(dx) < 5 ? 0 : dx < 0 ? LT : RT;
    if (k < 4 || (!above && abs(dx) < 24 + rise)) to = !above && k >= 4 && abs(dx) < 16 + rise ? (dx < 0 ? RT : LT) : 0;  // up beside it, then over it
    play(to | (above && abs(dx) < 12 ? 0 : A), 1, never);
    if (k > 10 && !u16(0xb36) && !u16(0xb2e)) break;
  }
  return r;
}

// One step of killing a Metroid: freeze it with the beam, or shoot a missile at it once it is frozen.
Status hunt(Plan &done) {
  Status r = RUNNING;
  auto play = [&](int btn, int most, auto until) {
    int k = 0;
    while (k < most && r == RUNNING && !until()) sm_step(btn, 1, 0), k++, r = status();
    done.add(btn, k);
  };
  auto never = [] { return false; };
  int i = cold_prey(), e = 0xf78 + 64 * i, dx = 0, dy = 0;
  if (i < 0) return r;
  bool ice = frozen(i);
  int want = !ice ? 0 : u16(0x9ca) && (P.weapon_mask & 4) ? 2 : 1;
  for (int at = u16(0x9d2); at != want && done.n + 9 < MAXSEG && r == RUNNING;) {
    play(SEL, 2, never), play(0, 2, never);
    if (u16(0x9d2) == at) break;
    at = u16(0x9d2);
  }
  if (u16(0x9d2) != want) return r;
  auto lined_up = [&] {
    dx = s16(e + 2) - s16(0xaf6), dy = s16(e + 6) - s16(0xafa) + 8;
    return abs(dy) < 14 || abs(dx) < 12 || abs(abs(dx) - abs(dy)) < 16;
  };
  lined_up();
  if (ice && !lined_up()) play(dx < 0 ? LT : RT, 60, lined_up);
  else play(0, 90, lined_up);
  if (!lined_up() || r != RUNNING) return r;
  int side = dx < 0 ? LT : RT, aim = abs(dy) < 14 ? 0 : abs(dx) < 12 ? (dy < 0 ? UP : DN) : dy < 0 ? R : L;
  if (aim == DN) return r;
  if ((dx < 0) != (u8(0xa1e) == 4)) play(side, 2, never);
  int hp = u16(e + 0x14);
  play(aim, 2, never);
  play(aim | X, 2, never);
  play(aim, 30, [&] { return ice ? (int)u16(e + 0x14) < hp : frozen(i); });
  return r;
}

// Jump on and on in mid-air with the Space Jump, which works again each time Samus falls fast enough.
Status fly(Plan &done) {
  Status r = RUNNING;
  auto play = [&](int btn, int most, auto until) {
    int k = 0;
    while (k < most && r == RUNNING && !until()) sm_step(btn, 1, 0), k++, r = status();
    done.add(btn, k);
  };
  auto never = [] { return false; };
  int d = pick_dir(0), hold = u16(0xcd0) && !u16(0x9d2) ? X : 0, hops = rng.range(1, 5), hp = u16(0x9c2);
  int speed = rng.chance(0.6f) ? 0x290 : rng.range(0x290, 0x4a0);  // falling further before the next jump keeps lower
  if (!u16(0xb36)) play(d | hold, 3, never), play(d | A | hold, 4, never);
  while (hops-- && r == RUNNING && (int)u16(0x9c2) >= hp) {
    play(d | A | hold, 80, [&] { return u8(0xa1f) != 3 || (u16(0xb36) == 2 && u16(0xb2d) >= speed); });
    if (u8(0xa1f) != 3 || r != RUNNING) break;
    if (rng.chance(0.2f)) d = d == LT ? RT : LT;
    play(d | hold, 1, never);
    play(d | A | hold, rng.range(2, 12), never);
  }
  return r;
}

// Build up the speed boost over a short distance: it grows whenever the running animation starts again with the
// run button held, so Samus holds it at just those moments and stays slow until then.
Status charge(Plan &done) {
  Status r = RUNNING;
  int d = pick_dir(0), hold = u16(0xcd0) && !u16(0x9d2) ? X : 0, x = s16(0xaf6), still = 0;
  auto step = [&](int btn) { sm_step(btn, 1, 0), r = status(), done.add(btn, 1); };
  for (int k = 0; k < 160 && r == RUNNING && !u16(0xb36) && (u8(0xb3f) & 7) < 4 && still < 24; k++) {
    step(d | hold | (u16(0xa96) == 9 && u16(0xa94) <= 2 ? B : 0));
    still = s16(0xaf6) == x ? still + 1 : 0, x = s16(0xaf6);
  }
  for (int k = (u8(0xb3f) & 7) < 4 ? 0 : rng.range(1, 60); k > 0 && r == RUNNING; k--) step(d | hold | B);
  return r;
}

// Store the speed boost under a shaft and shoot straight up through it.
Status rocket(Plan &done) {
  Status r = RUNNING;
  int play = 0, col = shaft(hash_tiles(), play);
  if (col < 0) return r;
  int x = col, last = -1, still = 0, way = s16(0xaf6) < x ? 1 : -1, dy = 0;
  auto step = [&](int btn) {
    sm_step(btn, 1, 0), r = status(), done.add(btn, 1);
    still = s16(0xaf6) == last && s16(0xafa) == dy ? still + 1 : 0, last = s16(0xaf6), dy = s16(0xafa);
    return r == RUNNING && done.n + 8 < MAXSEG;
  };
  auto away = [&] { return (x - s16(0xaf6)) * way; };
  int go = way > 0 ? RT : LT, room = rng.range(260, 480);
  for (int k = 0; k < 160 && away() < room && still < 8; k++) if (!step((go ^ (LT | RT)) | B)) return r;
  still = 0;
  int brake = rng.range(0, 70);
  for (int k = 0; k < 300 && away() > brake && still < 12; k++) {
    if (u16(0xb36)) { if (!step(go | B)) return r; continue; }
    if (!step(go | ((u8(0xb3f) & 7) >= 4 || (u16(0xa96) == 9 && u16(0xa94) <= 2) ? B : 0))) return r;
  }
  if ((u8(0xb3f) & 7) < 4) return r;
  for (int k = 0; k < 6; k++) if (!step(DN)) return r;
  for (int k = rng.range(2, 8); k > 0; k--) if (!step(0)) return r;
  int off = rng.range(0, play), fire = A;
  if (rng.chance(0.5f)) {  // or from a jump, past something at the foot of the shaft
    int side = s16(0xaf6) < x ? -1 : 1, from = x + side * (play + rng.range(16, 110)), in = side < 0 ? RT : LT;
    for (int k = 0; k < 60 && abs(from - s16(0xaf6)) > 3; k++) if (!step(s16(0xaf6) < from ? RT : LT)) return r;
    for (int k = rng.range(8, 16); k > 0; k--) if (!step(in)) return r;
    for (int k = 0; k < 90 && (k < 8 || u16(0xb36)) && abs(x - s16(0xaf6)) > off + 2; k++) if (!step(in | A)) return r;
    if (!u16(0xb36)) return r;
    fire = 0;
  }
  for (int k = 0; k < 90 && fire && abs(x - s16(0xaf6)) > off + 2; k++) if (!step(s16(0xaf6) < x ? RT : LT)) return r;
  for (int k = fire ? 6 : 2; k > 0; k--) if (!step(0)) return r;
  still = 0;
  for (int k = 0; k < 300 && still < 40; k++) if (!step(k < 4 && fire ? A : A | UP)) return r;
  return r;
}

// Wall jump up one wall, over and over: away from it, jump, and back to it, each time as the rise ends.
Status climb(Plan &done) {
  Status r = RUNNING;
  auto play = [&](int btn, int most, auto until) {
    int k = 0;
    while (k < most && r == RUNNING && !until()) sm_step(btn, 1, 0), k++, r = status();
    done.add(btn, k);
  };
  auto never = [] { return false; };
  auto spinning = [] { return u8(0xa1f) == 3 || u8(0xa1f) == 0x14; };
  int to = wall_side(), hops = rng.range(1, 5), hp = u16(0x9c2);
  if (!to) to = pick_dir(0);
  int from = to ^ (LT | RT);
  // How fast she still rises when she kicks off again: the slower, the higher, but the wall can end.
  int speed = rng.chance(0.6f) ? 0x40 : rng.range(0, 0x200);
  auto ripe = [&] { return !spinning() || (wall_near(s16(0xaf6), s16(0xafa)) && (u16(0xb36) != 1 || (int)u16(0xb2d) <= speed)); };
  if (!u16(0xb36)) {  // only a jump out of a run spins
    if (rng.chance(0.6f)) play(from, rng.range(1, 40), never);
    play(to, 30, [] { return u8(0xa1f) == 1; });
    play(to, rng.range(1, 10), never);
    play(to | A, 6, never);
  }
  while (hops-- && r == RUNNING && (int)u16(0x9c2) >= hp && done.n + 4 < MAXSEG) {
    play(to | A, 90, ripe);
    if (!spinning() || r != RUNNING) break;
    play(from, rng.range(2, 4), never);
    play(from | A, rng.chance(0.7f) ? rng.range(1, 7) : rng.range(7, 24), never);  // far out, to get around a ledge
  }
  if (r == RUNNING && rng.chance(0.5f)) play((rng.chance(0.7f) ? to : from) | A, rng.range(4, 40), never);
  return r;
}

// One leap along the way given with set_way: a run-up, a spinning jump, and in the air she steers for the next bit
// of the way, kicking off walls where she would otherwise sink below it. Only the timing is left to chance.
Status leap(Plan &done) {
  Status r = RUNNING;
  auto play = [&](int btn, int n) {
    int k = 0;
    while (k < n && r == RUNNING) sm_step(btn, 1, 0), k++, r = status();
    if (done.n && done.s[done.n - 1].btn == btn) done.s[done.n - 1].n += k;
    else done.add(btn, k);
  };
  const int w = u16(0x7a5), n = g_way.size(), hp = u16(0x9c2);
  auto wx = [&](int i) { return (g_way[i] & 0xffff) % w * 16 + 8; };
  auto wy = [&](int i) { return (g_way[i] & 0xffff) / w * 16 + 8; };
  auto feet = [] { return s16(0xafa) + u16(0xb00) - 8; };
  auto near = [&](int from, int to) {
    int best = from, least = INT32_MAX;
    for (int i = from; i < std::min(n, to); i++) {
      int d = abs(wx(i) - s16(0xaf6)) + abs(wy(i) - feet());
      if (d < least) least = d, best = i;
    }
    return best;
  };
  auto spinning = [] { return u8(0xa1f) == 3 || u8(0xa1f) == 0x14; };
  auto towards = [&](int x, int slack) { int d = x - s16(0xaf6); return d > slack ? RT : d < -slack ? LT : 0; };
  int at = near(0, n), dash = rng.chance(0.6f) ? B : 0;
  if (!u16(0xb36)) {
    // The side to jump to: where the way goes once it has left the floor.
    int off = at;
    while (off < n - 1 && g_way[off] & 0x10000) off++;
    int side = 0;
    for (int i = off; i < n && !side; i++) side = towards(wx(i), 12);
    if (!side || rng.chance(0.15f)) side = rng.chance(0.5f) ? LT : RT;
    if (rng.chance(0.5f)) play(side ^ (LT | RT) | dash, rng.range(1, 50));
    for (int k = 0; k < 20 && r == RUNNING && u8(0xa1f) != 1; k++) play(side | dash, 1);
    if (rng.chance(0.4f)) for (int k = 0; k < 90 && r == RUNNING && !u16(0xb36) && towards(wx(off), 0) == side; k++) play(side | dash, 1);
    else play(side | dash, rng.range(1, 40));
    play(side | dash | A, 5);
  }
  const int ahead = rng.range(1, 6), slack = rng.range(2, 10);
  auto rate = [] { return rng.chance(0.4f) ? 0x40 : rng.range(0, 0x500); };  // how fast she may still rise when she kicks off
  int speed = rate();
  const int most = rng.chance(0.3f) ? rng.range(20, 120) : 400;
  int dir = 0, reach = at;
  for (int t = 0; t < most && r == RUNNING && done.n + 4 < MAXSEG && (int)u16(0x9c2) >= hp; t++) {
    if (!u16(0xb36)) break;  // landed
    at = near(at, at + 12);
    reach = std::max(reach, at);
    int aim = std::min(n - 1, at + ahead);
    int wall = 0;
    for (int i = at; i <= aim && !wall; i++)
      if (g_way[i] & 0x20000) {  // here she needs the wall
        int k = (g_way[i] & 0xffff), l = k % w ? W[0x10002 + 2 * (k - 1) + 1] >> 4 : 8;
        wall = l == 8 || l >= 0xb ? LT : RT;
      }
    if (spinning() && (u16(0xb36) != 1 || (int)u16(0xb2d) <= speed) && wall_near(s16(0xaf6), s16(0xafa)) && (wall || feet() > wy(aim) + 4)) {
      int off = wall_side() ^ (LT | RT);
      play(off, rng.range(2, 4));
      play(off | A, rng.chance(0.5f) ? rng.range(1, 8) : rng.range(8, 45));
      dir = 0, speed = rate();
      continue;
    }
    int want = wall ? wall : towards(wx(aim), slack);
    if (t % 4 == 0 || !dir) dir = want;
    bool rise = feet() > wy(aim) - 24 || spinning();
    play(dir | (rise ? A : 0) | dash, 1);
  }
  return r;
}

// Lay a power bomb, in mid-air too, and see what it opens.
Status blast(Plan &done) {
  Status r = RUNNING;
  auto play = [&](int btn, int most, auto until) {
    int k = 0;
    while (k < most && r == RUNNING && !until()) sm_step(btn, 1, 0), k++, r = status();
    done.add(btn, k);
  };
  auto never = [] { return false; };
  for (int at = u16(0x9d2); at != 3 && done.n + 7 < MAXSEG && r == RUNNING;) {
    play(SEL, 2, never), play(0, 2, never);
    if (u16(0x9d2) == at || (at = u16(0x9d2)) == 0) break;
  }
  if (u16(0x9d2) != 3) return r;
  for (int k = 0; k < 3 && !balled_up() && done.n + 5 < MAXSEG; k++) play(DN, 2, never), play(0, 2, balled_up);
  if (!balled_up()) return r;
  int left = u16(0x9ce);
  play(X, 6, [&] { return (int)u16(0x9ce) < left; });
  if ((int)u16(0x9ce) == left) return r;
  int way = rng.chance(0.5f) ? 0 : rng.chance(0.5f) ? LT : RT;
  play(way, 60, never);
  play(0, 300, [] { return !u16(0x592); });
  return r;
}

void worker(int idx, double t0) {
  rng.s = P.seed * 0x9E3779B97F4A7C15ull + idx * 7919 + 12345;
  for (int i = 0; i < 8; i++) rng.next();
  std::vector<uint8_t> st(snap);
  while (!S->stop.load(std::memory_order_relaxed)) {
    double t = now() - t0;
    if (t > P.max_seconds) break;
    if (P.fight && t > 7 && S->n_nodes < 9) break;  // nothing Samus does from here on goes anywhere
    if ((int)(t / 1.5) != g_epoch) {
      g_epoch = t / 1.5;
      memcpy(g_effort, S->region_visits, sizeof g_effort);
      dist_cache.clear();
    }
    lock();
    if (S->n_sol && now() - S->t_first > (S->best_loss < 0.08f ? P.extra_seconds : P.hurt_seconds)) { S->stop = 1; unlock(); break; }
    int id = -1;
    while (S->n_heap > 0) {
      std::pop_heap(heap, heap + S->n_heap, hless);
      HeapItem it = heap[--S->n_heap];
      id = it.node;
      if (nodes[id].visits < (1u << 30)) {
        float p = prio(nodes[id]);
        if (p <= it.p + 4 || !S->n_heap || p <= heap[0].p) break;
        hpush({p, id});  // its region has been tried a lot since it was queued
      }
      id = -1;
    }
    if (id < 0) { unlock(); usleep(500); continue; }
    nodes[id].visits++;
    S->region_visits[nodes[id].region]++;
    hpush({prio(nodes[id]), id});
    Node nd = nodes[id];
    unlock();
    if (S->n_sol && nd.cost >= S->best_cost) { nodes[id].visits = 1u << 30; continue; }

    fetch(nd, st.data());
    sm_load(st.data());
    if (nd.epoch != g_epoch) {
      float h = estimate(hash_tiles());
      lock();
      nodes[id].h = h;
      nodes[id].epoch = g_epoch;
      bool later = h > nd.h + 4 && S->n_heap > 1;
      if (later && nodes[id].visits < (1u << 30)) hpush({prio(nodes[id]), id});
      unlock();
      if (later) continue;
    }
    int parent = id, frames = nd.frames, ran = 0;
    // A short chain of macros per load: cheap, and carries momentum through.
    update_hint(hash_tiles());
    int chain = rng.chance(0.3f) ? 3 : 1;
    while (chain-- > 0) {
      Plan p, done;
      make_plan(p);
      Status r = RUNNING;
      if (p.n && p.s[0].btn == SWITCH) {
        int want = want_weapon();
        p.n = 0;
        if (want < 0) break;
        for (int k = 0; k < 6 && u16(0x9d2) != want; k++) {
          if (done.n + 2 > MAXSEG) break;
          sm_step(SEL, 2, 0); sm_step(0, 2, 0); frames += 4; ran += 4;
          done.add(SEL, 2); done.add(0, 2);
          if ((r = status()) != RUNNING) break;
        }
      }
      if (p.n && p.s[0].btn >= STEP && p.s[0].btn != SWITCH) {
        r = p.s[0].btn == SNIPE ? snipe(done) : p.s[0].btn == SWING ? swing(done) : p.s[0].btn == BLAST ? blast(done) : p.s[0].btn == HUNT ? hunt(done) : p.s[0].btn == CLIMB ? climb(done) : p.s[0].btn == LEAP ? leap(done) : p.s[0].btn == CHARGE ? charge(done) : p.s[0].btn == STARE ? stare(done) : p.s[0].btn == CRACK ? crack(done) : p.s[0].btn == ROLL ? roll(done) : p.s[0].btn == ROCKET ? rocket(done) : p.s[0].btn == STEP ? icy_step(done) : fly(done);
        p.n = 0;
        for (int i = 0; i < done.n; i++) frames += done.s[i].n, ran += done.s[i].n;
      }
      for (int i = 0; i < p.n && r == RUNNING; i++) {
        int k = 0;
        for (; k < p.s[i].n && r == RUNNING; k++) {
          sm_step(p.s[i].btn, 1, 0);
          r = status();
          if (g_passing) p.s[i].n++;  // hold on until the next room is there
        }
        done.add(p.s[i].btn, k);
        frames += k;
        ran += k;
      }
      if (r == LOST || !done.n) break;
      parent = file_node(parent, done, frames, r == WON, st);
      if (r == WON || parent < 0) break;
    }
    S->frames += ran;
  }
}
}  // namespace

extern "C" {
// arena_mb: shared memory for savestates. Call once, before the first search.
int search_init(int64_t arena_mb, int nodes_max) {
  snap = sm_snap_size();
  arena_cap = (uint64_t)arena_mb << 20;
  max_nodes = nodes_max;
  cell_cap = 1;
  while (cell_cap < (uint32_t)nodes_max * 2) cell_cap <<= 1;
  S = shalloc<Shared>(1);
  nodes = shalloc<Node>(max_nodes);
  cells = shalloc<Cell>(cell_cap);
  heap = shalloc<HeapItem>((size_t)max_nodes * 2);
  arena = shalloc<uint8_t>(arena_cap);
  root = shalloc<uint8_t>(snap);
  return S && nodes && cells && heap && arena && root ? 0 : 1;
}

// Tile distances for a map that is not loaded in the emulator (used by the route planner).
void flood_static(int w, int h, const uint8_t *ty, const uint8_t *bt, int items, int supers, int pbs,
                  const int32_t *tgt, int n_tgt, int strict, uint16_t *out) {
  DistMap m{w, h, {}};
  g_sand = items & 0x40000;
  flood(m, ty, bt, Caps{items, supers, pbs}, tgt, n_tgt, strict, false, true);
  memcpy(out, m.d.data(), 2 * (size_t)w * h);
}

// The way from tile src to any of the targets that needs the easiest jumps, as a person would take it: from floor
// to floor if there are floors, with few wall jumps in a row if not. The live room. Writes the tiles from start to
// goal, with 0x10000 added where Samus stands and 0x20000 where she kicks off a wall; returns how many, 0 if none.
int ledge_path(int src, const int32_t *tgt, int n_tgt, int items, int supers, int pbs, int32_t *out, int cap) {
  W = sm_wram();
  feel_sand();
  const int w = u16(0x7a5), h = u16(0x7a7), n = w * h, K = 4, wet = liquid_row();
  const uint8_t *ty = W + 0x10002, *bt = W + 0x16402;
  const int floor_jump = items & 0x100 ? 10 : 5, wall_jump = items & 0x100 ? 7 : 4, B = 3 * floor_jump + 1;
  if (src < 0 || src >= n) return 0;
  Caps caps{items, supers, pbs};
  std::vector<uint8_t> c(n), gate(n), goal(n);
  for (int i = 0; i < n; i++) c[i] = tile_cost(ty, bt, i, w, n, caps);
  for (int i = 0; i < n; i++)
    if ((gate[i] = gate_side(ty, bt, i, w, n, caps))) c[i] = gate[i] == 3 ? 200 : 10;
  run_ups(ty, bt, w, n, c.data(), gate.data());
  for (int j = 0; j < n_tgt; j++) if (tgt[j] >= 0 && tgt[j] < n) goal[tgt[j]] = 1;
  auto open = [&](int i) { return c[i] < 60; };
  auto type = [&](int i) { return ty[2 * i + 1] >> 4; };
  auto floor = [&](int i) { return i + w >= n || !open(i + w) || type(i + w) == 0xc || type(i + w) == 0xf || (type(i + w) == 0xb && !sham(0xb, bt[i + w])) || (type(i) == 1 && !(bt[i] & 0x80)); };
  auto low = [&](int i) { return i < w || !open(i - w); };  // no room to stand
  // A state is a tile, how much further up she can still get (in thirds of a tile), and wall jumps so far.
  auto id = [&](int i, int up, int k) { return (i * B + up) * K + k; };
  std::vector<int32_t> dist((size_t)n * B * K, INT32_MAX), from((size_t)n * B * K, -1);
  std::vector<std::vector<int>> q(1024);
  int left = 0, end = -1;
  auto put = [&](int s, int d, int prev) {
    if (d < dist[s]) dist[s] = d, from[s] = prev, q[d & 1023].push_back(s), left++;
  };
  auto arrive = [&](int i, int up, int k, int d, int prev) {
    if (!open(i)) return;
    d += c[i] + (low(i) ? (items & 4 ? 4 : 200) : 0);
    if (floor(i) || air(ty, bt, i) == AIR_UP) put(id(i, low(i) ? 3 : 3 * (i / w > wet ? std::min(floor_jump, 4) : floor_jump), 0), d, prev);  // under a low roof she can only roll
    else if (!low(i)) put(id(i, up, k), d, prev);
    else if (items & 4) put(id(i, 0, k), d + 20, prev);
  };
  arrive(src, 0, 0, 0, -1);
  if (!left) put(id(src, 0, 0), 0, -1);
  for (int d = 0; left > 0 && end < 0; d++) {
    auto &b = q[d & 1023];
    for (size_t j = 0; j < b.size() && end < 0; j++) {
      int s = b[j], k = s % K, up = s / K % B, i = s / K / B, x = i % w, y = i / w;
      left--;
      if (dist[s] != d) continue;
      if (goal[i]) { end = s; break; }
      bool ground = floor(i);
      auto against = [&](int t, int way) { return t >= 0 && t < n && blown_back(ty, bt, i, t, way); };
      if (y > 0 && up >= 3 && !against(i - w, 2)) arrive(i - w, up - 3, k, d, s);
      if (y < h - 1 && !ground && !against(i + w, 3)) arrive(i + w, 0, k, d, s);
      if (y < h - 1 && ground && open(i + w)) arrive(i + w, 0, k, d + 4, s);  // blocks that break
      for (int dx = -1; dx <= 1; dx += 2) {
        if (x + dx < 0 || x + dx >= w) continue;
        int t = i + dx, going = dx < 0 ? 1 : 2;
        if (gate[t] && gate[t] != going) continue;
        if (against(t, dx > 0)) continue;
        if (!open(t)) {
          if (!ground && !low(i) && y <= wet && wall_jump && k < K - 1 && 3 * wall_jump > up)
            put(id(i, 3 * wall_jump, k + 1), d + (k == 0 ? 25 : k == 1 ? 50 : 150), s);
        } else if (ground || up) arrive(t, ground ? up : up - 1, k, d, s);
        else if (y < h - 1 && open(i + w)) arrive(t + w, 0, k, d + 1, s);  // drifting while she falls
      }
      if (k == K - 1 && !ground) continue;
    }
    b.clear();
  }
  std::vector<int32_t> way;
  for (int s = end; s >= 0; s = from[s]) {
    int i = s / K / B, p = from[s], flags = (floor(i) ? 0x10000 : 0) | (p >= 0 && p / K / B == i ? 0x20000 : 0);
    way.push_back(i | flags);
  }
  std::reverse(way.begin(), way.end());
  int m = std::min<int>(way.size(), cap);
  std::copy(way.begin(), way.begin() + m, out);
  return m;
}

// The way that the next searches may follow, as from ledge_path; n = 0 for none.
void set_way(const int32_t *way, int n) { g_way.assign(way, way + n); }

// What each kind of special air does (see Air), by its second byte.
void set_air(const uint8_t *kinds) { std::copy(kinds, kinds + 256, g_air); dist_cache.clear(); }

// Tiles that the next searches take for walls; n = 0 for none.
void set_shut(const int32_t *tiles, int n) { g_shut.assign(tiles, tiles + n); dist_cache.clear(); }

// Search from the emulator's current state. On success out[] receives one button word per frame.
int search_run(const Params *params, const int32_t *tgt, int n_tgt, uint16_t *out, int out_cap, Result *res) {
  P = *params;
  W = sm_wram();
  feel_sand();
  g_root_room = u16(0x79b);
  targets.assign(tgt, tgt + n_tgt);
  dist_cache.clear();
  g_epoch = 0;
  memset(g_effort, 0, sizeof g_effort);
  madvise(arena, arena_cap, MADV_REMOVE);
  madvise(cells, sizeof(Cell) * (size_t)cell_cap, MADV_REMOVE);
  memset((void *)S, 0, sizeof *S);
  pthread_mutexattr_t ma;
  pthread_mutexattr_init(&ma);
  pthread_mutexattr_setpshared(&ma, PTHREAD_PROCESS_SHARED);
  pthread_mutex_init(&S->mu, &ma);
  if (P.resume) {
    for (size_t i = 0; i < sizeof last_visits / sizeof *last_visits; i++) S->region_visits[i] = last_visits[i] / 2;
    memcpy(g_effort, S->region_visits, sizeof g_effort);
  }
  S->best_sol = -1;
  S->best_h = S->partial_h = 1e9;
  S->best_refill = P.goal == G_REFILL ? refill_left() : 0;
  sm_save(root);
  g_root_cost_hp = u16(0x9c2);
  for (int i = 0; i < 4; i++) g_root_stock[i] = u16(i ? 0x9c2 + 4 * i : 0x9c2);
  g_root_cracks = cracks();
  g_root_ammo = ammo();
  g_root_enemies = enemies_total();
  map_foes();
  std::vector<uint8_t> st(snap);
  rng.s = P.seed + 99;
  file_node(-1, Plan(), 0, false, st);
  float start_h = S->best_h;
  double t0 = now();
  std::vector<pid_t> kids;
  for (int i = 0; i < P.workers; i++) {
    pid_t pid = fork();
    if (pid == 0) { worker(i, t0); _exit(0); }
    kids.push_back(pid);
  }
  for (pid_t k : kids) waitpid(k, nullptr, 0);
  memcpy(last_visits, S->region_visits, sizeof last_visits);
  sm_load(root);

  memset(res, 0, sizeof *res);
  res->seconds = now() - t0;
  res->nodes = S->n_nodes;
  res->cells = S->n_cells;
  res->frames_run = S->frames;
  res->best_h = S->best_sol < 0 && S->partial_h < 1e9 ? S->partial_h : S->best_h;
  res->start_h = start_h;
  res->best_x = S->best_x;
  res->best_y = S->best_y;
  if (S->best_sol < 0 && !S->best_partial) return 0;
  std::vector<uint16_t> seq;
  for (int id = S->best_sol >= 0 ? S->best_sol : S->best_partial; id > 0; id = nodes[id].parent) {
    std::vector<uint16_t> part;
    for (const Seg &s : nodes[id].seg) part.insert(part.end(), s.n, s.btn);
    seq.insert(seq.begin(), part.begin(), part.end());
  }
  res->found = S->best_sol >= 0;
  res->n_inputs = std::min<int>(seq.size(), out_cap);
  res->frames_out = seq.size();
  memcpy(out, seq.data(), res->n_inputs * 2);
  return 1;
}
}

// Effort per 32-pixel square of the last search, for debugging (see region_of()).
extern "C" uint32_t search_effort(int px, int py) { return S->region_visits[region_of(px, py)]; }
