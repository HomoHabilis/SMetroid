// Replay a run from power-on and write what the player page needs besides the ROM:
//   node player/record.js ROM INPUTS OUT      (INPUTS: the buttons as little-endian 16-bit numbers)
// OUT/NNNNNN.raw is the state on entering each room, OUT/log.json what happened when.
"use strict";
const fs = require("fs"), path = require("path"), { Core } = require("./core.js");

(async () => {
  const [rom, inputs, out] = process.argv.slice(2);
  const core = await Core.open(fs.readFileSync(path.join(__dirname, "build/core.wasm")), fs.readFileSync(rom));
  const raw = fs.readFileSync(inputs), buttons = new Uint16Array(raw.buffer.slice(raw.byteOffset, raw.byteOffset + raw.length));
  const log = [], step = 10;
  let room = -1, had = "";
  for (let i = 0; i < buttons.length; i += step) {
    if (core.u16(0x998) === 8) {
      const now = [0x9a4, 0x9a8, 0x9c4, 0x9c8, 0x9cc, 0x9d0, 0xd828, 0xd82a, 0xd82c, 0xd82e].map(a => core.u16(a));
      const entered = core.u16(0x79b) !== room;
      if (entered || now.join() !== had) {
        room = core.u16(0x79b), had = now.join();
        log.push({ frame: i, room, entered, hp: core.u16(0x9c2), now });
        if (entered) fs.writeFileSync(path.join(out, String(i).padStart(6, "0") + ".raw"), core.save());
      }
    }
    core.play(buttons.subarray(i, i + step), false);
    if (i % 20000 === 0) console.log(i);
  }
  fs.writeFileSync(path.join(out, "end.ram"), core.bytes(core.x.web_ram(), 0x20000));
  fs.writeFileSync(path.join(out, "log.json"), JSON.stringify(log));
  console.log("done", log.length);
})();
