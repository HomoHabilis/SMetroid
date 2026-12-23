// The core for a web page: engine/shim.cpp plus sound and chapter states. Built by player/build.sh.
#include "../engine/shim.cpp"
#include "tile.h"

namespace {
int16_t g_pcm[65536];
size_t g_pcm_n = 0;  // samples, both channels counted
bool g_sound = true;

size_t cb_pcm(const int16_t *data, size_t frames) {
  if (g_sound && g_pcm_n + frames * 2 <= sizeof g_pcm / sizeof g_pcm[0]) {
    memcpy(g_pcm + g_pcm_n, data, frames * 4);
    g_pcm_n += frames * 2;
  }
  return frames;
}
}  // namespace

extern "C" {
__attribute__((export_name("web_alloc"))) void *web_alloc(size_t n) { return malloc(n); }

__attribute__((export_name("web_init"))) int web_init(const uint8_t *rom, size_t n) {
  int r = sm_init_data(rom, n);
  if (!r) retro_set_audio_sample_batch(cb_pcm);
  return r;
}

// Play n frames of a list of buttons. Only the last one is drawn, and sound is kept if asked for.
__attribute__((export_name("web_play"))) void web_play(const uint16_t *buttons, int n, int sound) {
  g_pcm_n = 0;
  g_sound = sound != 0;
  for (int i = 0; i < n; i++) sm_step(buttons[i], 1, i == n - 1);
}

__attribute__((export_name("web_picture"))) const uint32_t *web_picture() { return g_frame_rgb; }
__attribute__((export_name("web_width"))) int web_width() { return g_w; }
__attribute__((export_name("web_height"))) int web_height() { return g_h; }
__attribute__((export_name("web_pcm"))) const int16_t *web_pcm() { return g_pcm; }
__attribute__((export_name("web_pcm_size"))) int web_pcm_size() { return g_pcm_n; }
__attribute__((export_name("web_ram"))) uint8_t *web_ram() { return sm_wram(); }
__attribute__((export_name("web_state_size"))) size_t web_state_size() { return sm_snap_size(); }
__attribute__((export_name("web_save"))) void web_save(uint8_t *out) { sm_save(out); }

// States hold pointers, so they only fit the module that made them, with a ROM of the same size.
__attribute__((export_name("web_load"))) void web_load(const uint8_t *in) {
  sm_load(in);
  sm_refresh_video();  // goes through the portable format, which rounds some timing off
  sm_load(in);
}
}
