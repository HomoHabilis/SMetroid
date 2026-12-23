// Thin C API over the snes9x core: headless stepping, raw in-memory snapshots, frame capture.
//
// Fast snapshots are raw copies of the core's globals, pointers included. They are only valid
// inside one process or between processes forked after sm_init(). Use sm_freeze() for files.
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include "snes9x.h"
#include "memmap.h"
#include "apu/apu.h"
#include "controls.h"
#include "cpuexec.h"
#include "display.h"
#include "dma.h"
#include "gfx.h"
#include "ppu.h"
#include "snapshot.h"
#include "snes/snes.hpp"
#include "libretro.h"

extern void MovieSetJoypad(int, uint16);
extern void S9xAPUTiming(int32 *ref, uint32 *rem, bool set);

namespace {
bool g_render = false;
uint32_t g_frame_rgb[512 * 512];
unsigned g_w = 0, g_h = 0;

void cb_log(enum retro_log_level lvl, const char *fmt, ...) {
  if (lvl < RETRO_LOG_ERROR) return;
  va_list ap;
  va_start(ap, fmt);
  vfprintf(stderr, fmt, ap);
  va_end(ap);
}
bool cb_env(unsigned cmd, void *data) {
  if (cmd == RETRO_ENVIRONMENT_GET_LOG_INTERFACE) {
    ((retro_log_callback *)data)->log = cb_log;
    return true;
  }
  return cmd == RETRO_ENVIRONMENT_SET_PIXEL_FORMAT;
}
void cb_video(const void *data, unsigned w, unsigned h, size_t pitch) {
  if (!data || !g_render || w > 512 || h > 512) return;
  g_w = w;
  g_h = h;
  for (unsigned y = 0; y < h; y++) {
    const uint16_t *row = (const uint16_t *)((const char *)data + y * pitch);
    for (unsigned x = 0; x < w; x++) {
      unsigned p = row[x], r = p >> 11, g = (p >> 5) & 63, b = p & 31;
      g_frame_rgb[y * w + x] = (r << 3 | r >> 2) | (g << 2 | g >> 4) << 8 | (b << 3 | b >> 2) << 16 | 0xff000000u;
    }
  }
}
void cb_poll() {}
int16_t cb_input(unsigned, unsigned, unsigned, unsigned) { return 0; }
void cb_audio(int16_t, int16_t) {}
std::vector<int16_t> g_audio;  // stereo samples waiting for sm_audio(), at most about two seconds
size_t cb_audio_batch(const int16_t *p, size_t n) {
  if (g_audio.size() < 1 << 17) g_audio.insert(g_audio.end(), p, p + 2 * n);
  return n;
}

struct Region {
  void *p;
  size_t n;
};
struct Small {  // things that are not plain exported objects
  int32 apu_ref;
  uint32 apu_rem;
  SControlSnapshot ctl;
};
std::vector<Region> g_regions;
Small g_small;
size_t g_snap_size = 0;

void add(void *p, size_t n) { g_regions.push_back({p, n}); }
}  // namespace

extern "C" {

int sm_init_data(const uint8_t *data, size_t n);

// Returns 0 on success.
int sm_init(const char *rom_path) {
  FILE *f = fopen(rom_path, "rb");
  if (!f) return 1;
  fseek(f, 0, SEEK_END);
  long n = ftell(f);
  fseek(f, 0, SEEK_SET);
  static std::vector<uint8_t> rom;
  rom.resize(n);
  size_t got = fread(rom.data(), 1, n, f);
  fclose(f);
  if ((long)got != n) return 2;
  return sm_init_data(rom.data(), n);
}

// The ROM has to stay where it is.
int sm_init_data(const uint8_t *data, size_t n) {
  retro_set_environment(cb_env);
  retro_set_video_refresh(cb_video);
  retro_set_audio_sample(cb_audio);
  retro_set_audio_sample_batch(cb_audio_batch);
  retro_set_input_poll(cb_poll);
  retro_set_input_state(cb_input);
  retro_init();
  retro_game_info gi = {"game.sfc", data, n, nullptr};
  if (!retro_load_game(&gi)) return 3;

  // WRAM first: search code reads it straight out of a snapshot.
  g_regions.clear();
  add(Memory.RAM, 0x20000);
  add(Memory.VRAM, 0x10000);
  add(Memory.SRAM, 0x2000);
  add(Memory.FillRAM, 0x8000);
  add(SNES::smp.apuram, 0x10000);
  add(&CPU, sizeof CPU);
  add(&ICPU, sizeof ICPU);
  add(&Registers, sizeof Registers);
  add(&PPU, sizeof PPU);
  add(&Timings, sizeof Timings);
  add(DMA, sizeof(DMA[0]) * 8);
  add(&SNES::cpu, sizeof SNES::cpu);
  add(&SNES::dsp, sizeof SNES::dsp);
  add(&SNES::smp, sizeof SNES::smp);
  add(&OpenBus, sizeof OpenBus);
  add(&IPPU.Interlace, sizeof IPPU.Interlace);
  add(&g_small, sizeof g_small);
  g_snap_size = 0;
  for (auto &r : g_regions) g_snap_size += r.n;
  return 0;
}

int sm_is_pal() { return Settings.PAL; }
uint8_t *sm_wram() { return Memory.RAM; }
uint8_t *sm_rom() { return Memory.ROM; }
uint8_t *sm_sram() { return Memory.SRAM; }

// audio=0 skips DSP sample synthesis (the sound CPU itself still runs).
void sm_set_audio(int on) { SNES::sm_no_dsp = !on; }

// Move the samples made since the last call to `out` (needs sm_set_audio(1)); returns 16-bit values written.
size_t sm_audio(int16_t *out, size_t max) {
  size_t n = g_audio.size() < max ? g_audio.size() : max;
  memcpy(out, g_audio.data(), n * sizeof *out);
  g_audio.erase(g_audio.begin(), g_audio.begin() + n);
  return n;
}

// Run n frames holding `buttons` (SNES bit order: B Y Sel Start U D L R A X L R from bit 15).
void sm_step(uint16_t buttons, int n, int render) {
  g_render = render != 0;
  while (n-- > 0) {
    IPPU.RenderThisFrame = render != 0;
    MovieSetJoypad(0, buttons);
    S9xMainLoop();
  }
}

size_t sm_snap_size() { return g_snap_size; }

void sm_save(uint8_t *out) {
  S9xAPUTiming(&g_small.apu_ref, &g_small.apu_rem, false);
  S9xControlPreSaveState(&g_small.ctl);
  for (auto &r : g_regions) {
    memcpy(out, r.p, r.n);
    out += r.n;
  }
}

void sm_load(const uint8_t *in) {
  for (auto &r : g_regions) {
    memcpy(r.p, in, r.n);
    in += r.n;
  }
  S9xAPUTiming(&g_small.apu_ref, &g_small.apu_rem, true);
  S9xControlPostLoadState(&g_small.ctl);
}

// Portable savestate (snes9x format).
size_t sm_freeze_size() { return retro_serialize_size(); }
int sm_freeze(uint8_t *out, size_t n) { return retro_serialize(out, n) ? 0 : 1; }
int sm_unfreeze(const uint8_t *in, size_t n) { return retro_unserialize(in, n) ? 0 : 1; }

// Rebuild renderer caches after sm_load(); needed before rendering.
void sm_refresh_video() {
  std::vector<uint8_t> b(retro_serialize_size());
  retro_serialize(b.data(), b.size());
  retro_unserialize(b.data(), b.size());
}

const uint32_t *sm_frame(unsigned *w, unsigned *h) {
  *w = g_w;
  *h = g_h;
  return g_frame_rgb;
}
}
