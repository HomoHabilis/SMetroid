# Music tools

Write music for Super Metroid as text, turn it into data for the game's own sound engine, and hear it on the emulator.

- `nspc.py`: compiles a score to a song set, inserts song sets in a ROM (grown to 4 MB), writes IPS patches.
  The score format is described at the top of the file.
- `synth.py`: synthesised instruments (single-cycle tones, section sounds, noise, drums). No sampled material.
- `brr.py`: encoder for the SNES sample format.
- `render.py`: records what a ROM plays from power-on (needs `engine/build.sh` to have been run).
- `python -m music game.sfc out.sfc 4=song.nspc`: insert from the command line.

A song set may use 19,178 bytes of samples and 5,080 bytes of song data. Instruments and samples below $18 belong
to the game's sound effects and are left alone. Every track number of a replaced set plays the same song.

    from music.nspc import insert, song_set
    from music.synth import cycle
    song = dict(tempo=41, volume=200, echo=(0, 0, 0, 0, 0, 0), instruments={"lead": cycle([0, -6, -12])},
                phrases={"a": ["@lead v200 p10 C4/48 E4/48 G4/96"] + [""] * 7}, order=["a"], loop=0)
    open("out.sfc", "wb").write(insert(open("game.sfc", "rb").read(), {1: song_set(song)}))  # title screen

Set 1 is the title screen, 4 the landing site, 5 green Brinstar, 6 red Brinstar, 12-14 bosses.

No music or ROM data is kept here: ROMs, and music written by others, stay out of this public repository.
