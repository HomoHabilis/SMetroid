// Runs player/build/core.wasm, in a browser or in Node.
"use strict";

class Core {
  static async open(wasm, rom) {
    const c = new Core();
    // The core wants a few system calls. It only ever writes messages; there are no files.
    const fail = () => 52, ok = () => 0;
    const calls = {
      fd_write(fd, vec, n, out) {
        const m = new DataView(c.memory.buffer);
        let size = 0;
        for (let i = 0; i < n; i++) size += m.getUint32(vec + 8 * i + 4, true);
        m.setUint32(out, size, true);
        return 0;
      },
      clock_time_get(id, precision, out) { new DataView(c.memory.buffer).setBigUint64(out, 0n, true); return 0; },
      environ_sizes_get(a, b) { const m = new DataView(c.memory.buffer); m.setUint32(a, 0, true); m.setUint32(b, 0, true); return 0; },
      environ_get: ok, args_get: ok, args_sizes_get(a, b) { return calls.environ_sizes_get(a, b); },
      random_get(p, n) { new Uint8Array(c.memory.buffer, p, n).fill(7); return 0; },
      fd_prestat_get: () => 8, proc_exit(code) { throw new Error("core stopped with " + code); },
    };
    const wasi = new Proxy(calls, { get: (t, k) => t[k] || fail });
    const module = await WebAssembly.compile(wasm);
    const imports = {};
    for (const i of WebAssembly.Module.imports(module)) (imports[i.module] ??= {})[i.name] = wasi[i.name];
    c.x = (await WebAssembly.instantiate(module, imports)).exports;
    c.memory = c.x.memory;
    c.x._initialize?.();
    const at = c.x.web_alloc(rom.length);
    c.bytes(at, rom.length).set(rom);
    const r = c.x.web_init(at, rom.length);
    if (r) throw new Error("the core refused the ROM: " + r);
    c.size = c.x.web_state_size();
    c.scratch = c.x.web_alloc(c.size);
    c.pad = c.x.web_alloc(4096);
    return c;
  }

  bytes(at, n) { return new Uint8Array(this.memory.buffer, at, n); }

  /** Play up to 2048 frames of buttons. Draws the last one; keeps the sound if asked to. */
  play(buttons, sound) {
    new Uint16Array(this.memory.buffer, this.pad, buttons.length).set(buttons);
    this.x.web_play(this.pad, buttons.length, sound ? 1 : 0);
  }

  save() { this.x.web_save(this.scratch); return this.bytes(this.scratch, this.size).slice(); }
  load(state) { this.bytes(this.scratch, this.size).set(state); this.x.web_load(this.scratch); }
  u16(a) { const r = this.bytes(this.x.web_ram() + a, 2); return r[0] | r[1] << 8; }

  /** The picture as {width, height, data}, valid until the next call. */
  get picture() {
    const w = this.x.web_width(), h = this.x.web_height();
    return { width: w, height: h, data: new Uint8ClampedArray(this.memory.buffer, this.x.web_picture(), w * h * 4) };
  }

  get sound() { return new Int16Array(this.memory.buffer, this.x.web_pcm(), this.x.web_pcm_size()); }
}

if (typeof module !== "undefined") module.exports = { Core };
