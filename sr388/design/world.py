"""The whole game as data: places, ways between them, what bars each way, and where everything lies.

A place stands for one or more rooms. `check.py` proves on this data that the game can always be finished,
`worldmap.py` draws it. A need is written like "flash & (grapple | hijump)"; "" means nothing is needed.
"""

AREAS = {  # name, colour on the map
    "surface": ("Green-Sky Surface", "#4f8f3a"),
    "rain": ("Rain Cavern", "#2f7f8c"),
    "ice": ("Ice Caves", "#3f78b5"),
    "lava": ("Lava Caves", "#c4511f"),
    "ruins": ("Pillar Ruins", "#8a8468"),
    "machine": ("Flooded Machinery", "#5b62c4"),
    "core": ("The Core", "#9b3f7a"),
}

# in the order in which the main road meets them
POWERS = {
    "missile": "Missiles", "bomb": "Bombs", "charge": "Charge Beam", "spider": "Spider Ball", "grapple": "Grapple Beam",
    "flash": "Flash Shift", "frost": "Frost Bomb", "varia": "Varia Suit", "echo": "Echo Recall", "super": "Super Missiles",
    "ricochet": "Ricochet Beam", "gravity": "Gravity Suit", "icebeam": "Ice Beam", "hijump": "Hi-Jump Boots", "screw": "Screw Attack",
}
OPTIONAL = {"charge", "hijump", "screw"}
# changes of the whole world, made by beating a guardian
CHANGES = {"cold": "Cold regulator set right: the ice walls melt", "heat": "Heat regulator set right: the lava sinks",
           "water": "Water regulator set right: the lake and the machines drain"}

# place: area, title, rooms, what it is
PLACES = {
    "ship": ("surface", "Landing site", 1, "the ship, save and refill"),
    "cliffs": ("surface", "Moss cliffs", 3, "ledges to hang from, the first walkers"),
    "chasm": ("surface", "The chasm", 1, "the Flash Shift shines on the far side"),
    "farbank": ("surface", "Far bank", 2, "a shrine in the wind"),
    "lake": ("surface", "Lake shore", 1, "a temple roof under the water"),
    "lakebed": ("surface", "Lakebed temple", 3, "dry only at the end"),
    "shaft": ("rain", "Rain shaft", 2, "wet ledges, first save station"),
    "gallery": ("rain", "Dripping gallery", 4, "Missiles; a frozen waterfall bars a side cave"),
    "listener": ("rain", "Den of the Listener", 1, "boss"),
    "lowrain": ("rain", "Undergrowth", 3, "behind loose rock, ends in an ice chute"),
    "falls": ("rain", "Behind the falls", 2, "opens when the ice melts"),
    "echoes": ("rain", "Bell cave", 3, "switches round corners"),
    "icecave": ("ice", "Ice cave", 4, "sliding, icicles; the first of our rooms"),
    "den": ("ice", "The flyer's den", 1, "miniboss, built"),
    "icelake": ("ice", "Frozen lake", 5, "long slides, gaps, a grown Metroid"),
    "drake": ("ice", "Rink of the Drake", 1, "boss"),
    "crystal": ("ice", "Crystal vault", 3, "beams bounce between the crystals"),
    "lavacave": ("lava", "Lava cave", 4, "islands and the Spider Ball; the second of our rooms"),
    "furnace": ("lava", "Furnace", 5, "burns without the Varia Suit, a grown Metroid"),
    "titan": ("lava", "Slag Titan", 1, "boss"),
    "lavafloor": ("lava", "Under the lava", 4, "walkable once the lava has sunk"),
    "hall": ("ruins", "Pillar hall", 5, "Grapple Beam, crossroads of the game; the third of our rooms"),
    "lift": ("ruins", "Lamp shaft", 2, "up from lamp to lamp to the surface"),
    "inner": ("ruins", "Inner temple", 5, "closing gates and statues"),
    "mirror": ("ruins", "Hall of the Mirror", 1, "boss"),
    "seal": ("ruins", "The seal", 1, "three lights, one for each regulator"),
    "intake": ("machine", "Intake", 4, "Super Missiles, running water to freeze"),
    "pumps": ("machine", "Pump halls", 5, "pistons and springs, a grown Metroid"),
    "sluice": ("machine", "Lower sluice", 3, "Gravity Suit, entered from under the lava"),
    "leviathan": ("machine", "Leviathan's basin", 1, "boss"),
    "descent": ("core", "Descent", 3, "machine and flesh grown together"),
    "nest": ("core", "The nest", 5, "Metroids"),
    "queen": ("core", "The Queen", 1, "last boss"),
    "escape": ("core", "Escape", 4, "up through the changed world"),
}
UTILITY = {"surface": 0, "rain": 2, "ice": 2, "lava": 2, "ruins": 3, "machine": 3, "core": 2}   # save, map and refill rooms

# from, to, need, need for the way back (None: no way back; locks open from behind, so that nobody is shut in), what the player sees
WAYS = [
    ("ship", "cliffs", "", "", ""),
    ("ship", "chasm", "", "", ""),
    ("chasm", "farbank", "flash", "flash", "a chasm far too wide for a jump"),
    ("cliffs", "lake", "", "", ""),
    ("lake", "lakebed", "water", "water", "a temple roof deep under water that pushes Samus back up"),
    ("cliffs", "shaft", "", "", ""),
    ("shaft", "gallery", "", "", ""),
    ("gallery", "listener", "missile", "", "a red hatch"),
    ("gallery", "lowrain", "bomb", "", "loose rock with water running through it"),
    ("gallery", "falls", "cold", "", "a frozen waterfall with a light behind it"),
    ("shaft", "echoes", "ricochet", "", "a switch round a corner, behind a grate"),
    ("lowrain", "icecave", "", "spider", "a steep chute of ice: down is easy, up is not"),
    ("icecave", "den", "", "", ""),
    ("icecave", "lavacave", "", "", ""),
    ("icecave", "icelake", "flash & grapple", "flash & grapple", "a lamp over a gap, then a gate that shuts in a second"),
    ("icelake", "drake", "", "frost | flash", ""),
    ("drake", "falls", "cold", "cold", "an ice wall with water moving behind it"),
    ("icelake", "crystal", "ricochet", "", "a crystal that throws the beam back"),
    ("lavacave", "hall", "spider", "spider", "a tunnel mouth high on a smooth wall"),
    ("lavacave", "furnace", "varia", "varia", "air that shimmers and burns"),
    ("furnace", "titan", "echo & spider", "", "a gate held open by a plate across the room"),
    ("furnace", "lavafloor", "heat", "heat", "steps leading down into the lava"),
    ("hall", "lift", "grapple", "grapple", "lamps hanging in an empty shaft"),
    ("lift", "farbank", "", "", ""),
    ("hall", "inner", "flash & spider", "", "a stone gate that falls shut as you come near"),
    ("inner", "mirror", "", "", ""),
    ("hall", "seal", "", "", ""),
    ("hall", "intake", "frost", "", "a roaring waterfall with ledges behind it"),
    ("hall", "lavafloor", "heat", "heat", "cellar stairs that end in lava"),
    ("intake", "pumps", "super", "", "a green hatch"),
    ("lavafloor", "sluice", "super", "", "a green hatch, seen from below"),
    ("sluice", "pumps", "gravity", "gravity", "a flooded shaft with a strong current"),
    ("pumps", "leviathan", "gravity & ricochet & frost", "", "a sluice switch behind two bends of pipe"),
    ("leviathan", "lakebed", "water", "water", "a great drain pipe, full to the top"),
    ("seal", "descent", "cold & heat & water", "", "a door with three dead lights"),
    ("descent", "nest", "icebeam", "", "a Metroid behind glass, awake"),
    ("nest", "queen", "super & icebeam & flash & echo", None, "a gate and a plate, far apart: the last lesson before the Queen"),
    ("queen", "escape", "queen", None, ""),
    ("escape", "ship", "flash & grapple", None, ""),
]

# what is found, where, need, seen beforehand from (place)
FINDS = [
    ("missile", "gallery", "", None),
    ("bomb", "listener", "listener", None),
    ("charge", "den", "flyer", None),
    ("spider", "lavacave", "", "lavacave"),
    ("grapple", "hall", "", "hall"),
    ("flash", "farbank", "", "chasm"),
    ("echo", "mirror", "mirror", None),
    ("frost", "drake", "drake", None),
    ("varia", "falls", "", "gallery"),
    ("super", "intake", "", None),
    ("ricochet", "titan", "titan", None),
    ("gravity", "sluice", "", None),
    ("icebeam", "lakebed", "", "lake"),
    ("hijump", "echoes", "ricochet", "shaft"),
    ("screw", "crystal", "ricochet & gravity", "icelake"),
]

# beaten where, need, what it changes besides itself
FIGHTS = [
    ("listener", "listener", "missile", None),
    ("flyer", "den", "missile", None),
    ("mirror", "mirror", "", None),
    ("drake", "drake", "missile", "cold"),
    ("titan", "titan", "spider & bomb & varia", "heat"),
    ("leviathan", "leviathan", "frost & gravity", "water"),
    ("queen", "queen", "super & icebeam & flash & echo", None),
]

# shortcuts by wall jump or great skill: allowed, never needed, and none may lead into a dead end
SKIPS = [
    ("hall", "lift", "hijump", "wall jumps up the lamp shaft"),
    ("icecave", "icelake", "flash", "wall jump and Flash Shift past the lamp"),
    ("icecave", "lowrain", "flash", "Flash Shift up the ice chute"),
    ("lavacave", "furnace", "screw", "a dash through the heat on spare energy"),
    ("gallery", "listener", "bomb", ""),
    ("hall", "inner", "flash", "wall jumps instead of the Spider Ball"),
    ("furnace", "titan", "echo", "wall jumps instead of the Spider Ball"),
]
START, END = "ship", "ship"       # and the Queen is dead
