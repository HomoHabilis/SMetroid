// Pack what record.js wrote into the files the page loads:  node player/pack.js ROM INPUTS RECORDED OUT
// The states contain graphics and code of the game, so they are encrypted with a key made from the ROM:
// without the viewer's own ROM they are noise.
"use strict";
const fs = require("fs"), path = require("path"), zlib = require("zlib"), { webcrypto } = require("crypto");

const AREAS = ["Crateria", "Brinstar", "Norfair", "Wrecked Ship", "Maridia", "Tourian", "Ceres station"];
const ITEMS = { 1: "Varia Suit", 2: "Spring Ball", 4: "Morphing Ball", 8: "Screw Attack", 0x20: "Gravity Suit", 0x100: "Hi-Jump Boots",
  0x200: "Space Jump", 0x1000: "Bombs", 0x2000: "Speed Booster", 0x4000: "Grapple Beam", 0x8000: "X-Ray Scope" };
const BEAMS = { 1: "Wave Beam", 2: "Ice Beam", 4: "Spazer", 8: "Plasma Beam", 0x1000: "Charge Beam" };
const BOSSES = { 0: { 4: "Bomb Torizo" }, 1: { 1: "Kraid", 2: "Spore Spawn" }, 2: { 1: "Ridley", 2: "Crocomire", 4: "Golden Torizo" },
  3: { 1: "Phantoon" }, 4: { 1: "Draygon", 2: "Botwoon" }, 5: { 2: "Mother Brain" } };
const PER_FILE = 12, ENDING = 20000;  // frames without a button after the run, to see the ending

(async () => {
  const [romFile, inputs, from, out] = process.argv.slice(2);
  const rom = fs.readFileSync(romFile), log = JSON.parse(fs.readFileSync(path.join(from, "log.json")));
  const key = await webcrypto.subtle.importKey("raw", await webcrypto.subtle.digest("SHA-256", rom), "AES-CTR", false, ["encrypt"]);
  const area = room => rom[(0x8f - 0x80) * 0x8000 + (room - 0x8000) + 1];
  fs.mkdirSync(out, { recursive: true });
  const rooms = [];
  let was = null, file = [], fill = 0, prev = null;
  // The page's host serves text to the page, but not every kind of binary file: so base64.
  const write = (name, data) => fs.writeFileSync(path.join(out, name + ".txt"), data.toString("base64"));
  const flush = () => { if (file.length) write(`rooms${fill++}`, Buffer.concat(file)); file = []; };
  for (const e of log) {
    if (e.entered) {
      const state = fs.readFileSync(path.join(from, String(e.frame).padStart(6, "0") + ".raw"));
      if (rooms.length % PER_FILE === 0) { flush(); prev = null; }
      const data = Buffer.from(state);
      if (prev) for (let i = 0; i < data.length; i++) data[i] ^= prev[i];
      prev = state;
      const counter = new Uint8Array(16);
      new DataView(counter.buffer).setUint32(0, e.frame + 1);
      const packed = Buffer.from(await webcrypto.subtle.encrypt({ name: "AES-CTR", counter, length: 64 }, key, zlib.deflateSync(data, { level: 9 })));
      rooms.push({ at: e.frame, room: e.room.toString(16).toUpperCase(), area: AREAS[area(e.room)], hp: e.hp, from: file.reduce((n, b) => n + b.length, 0), size: packed.length, got: [] });
      file.push(packed);
    }
    const [items, beams, hp, mis, sup, pb, ...boss] = e.now, got = rooms[rooms.length - 1].got;
    if (was && e.frame > 9000) {
      const add = (what, kind) => got.push({ at: e.frame, what, kind });
      for (const [b, name] of Object.entries(ITEMS)) if (items & ~was[0] & b) add(name, "item");
      for (const [b, name] of Object.entries(BEAMS)) if (beams & ~was[1] & b) add(name, "item");
      if (hp > was[2]) add("Energy Tank", "tank");
      if (mis > was[3]) add("Missiles", "tank");
      if (sup > was[4]) add("Super Missiles", "tank");
      if (pb > was[5]) add("Power Bombs", "tank");
      boss.forEach((v, k) => { for (const [a, list] of Object.entries(BOSSES)) if (a >> 1 === k)
        for (const [b, name] of Object.entries(list)) if ((v & ~was[6 + k]) >> 8 * (a & 1) & b) add(name, "boss"); });
    }
    was = e.now;
  }
  flush();
  const buttons = Buffer.concat([fs.readFileSync(inputs), Buffer.alloc(2 * ENDING)]);
  write("buttons", zlib.deflateSync(buttons, { level: 9 }));
  write("core", zlib.deflateSync(fs.readFileSync(path.join(__dirname, "build/core.wasm")), { level: 9 }));
  for (const f of ["index.html", "core.js"]) fs.copyFileSync(path.join(__dirname, f), path.join(out, f));
  const sha1 = Buffer.from(await webcrypto.subtle.digest("SHA-1", rom)).toString("hex");
  fs.writeFileSync(path.join(out, "run.json"), JSON.stringify({ sha1, romSize: rom.length, frames: buttons.length / 2, fps: 50.007, perFile: PER_FILE, rooms }));
  console.log(rooms.length, "rooms,", fill, "files,", rooms.flatMap(r => r.got.map(g => `${g.at} ${g.what}`)).join(", "));
})();
