"""The whole game as data: places, ways between them, what bars each way, and where everything lies.

A place stands for one or more rooms. `check.py` proves on this data that the game can always be finished,
`worldmap.py` draws it. A need is written like "flash & (grapple | hijump)"; "" means nothing is needed.
"""

AREAS = {  # name, colour on the map
    "opening": ("Surface and Rain Cavern", "#4f8f3a"),
    "ruins": ("Pillar Ruins", "#8a8468"),
    "ice": ("Ice Caves", "#3f78b5"),
    "lava": ("Lava Caves", "#c4511f"),
    "machine": ("Flooded Machinery", "#5b62c4"),
    "core": ("The Core", "#9b3f7a"),
}

# in the order in which the main road meets them
POWERS = {
    "missile": "Missiles", "grip": "Ledge Grip", "bomb": "Bombs", "charge": "Charge Beam", "spider": "Spider Ball", "grapple": "Grapple Beam",
    "echo": "Echo Recall", "super": "Super Missiles", "flash": "Flash Shift", "frost": "Frost Bomb", "varia": "Varia Suit",
    "ricochet": "Ricochet Beam", "gravity": "Gravity Suit", "icebeam": "Ice Beam", "hijump": "Hi-Jump Boots", "screw": "Screw Attack",
}
OPTIONAL = {"charge", "hijump", "screw"}
# changes of the whole world, made by beating a guardian
CHANGES = {"cold": "Cold regulator set right: the ice walls melt", "heat": "Heat regulator set right: the lava sinks",
           "water": "Water regulator set right: the lake and the machines drain"}

# place: area, title, rooms, what it is. BUILT ones are in the game
PLACES = {
    "ship": ("opening", "Landing site", 1, "the ship, save and refill"),
    "cliffs": ("opening", "Moss cliffs", 3, "ledges, the first walkers, and the mouth of the cavern"),
    "chasm": ("opening", "The chasm", 1, "the Flash Shift shines on the far side"),
    "farbank": ("opening", "Far bank", 5, "a shrine in the wind, ledges over the void"),
    "lake": ("opening", "Lake shore", 1, "a temple roof under the water"),
    "lakebed": ("opening", "Lakebed temple", 7, "dry only at the end"),
    "shaft": ("opening", "Rain shaft", 2, "wet ledges, first save station; Missiles in the gallery below"),
    "hub": ("opening", "Heart of the cavern", 2, "crossroads; the Ledge Grip in its alcove"),
    "listener": ("opening", "Den of the Listener", 1, "mini boss"),
    "lowrain": ("opening", "Undergrowth", 2, "behind loose rock"),
    "undertow": ("opening", "The cistern", 1, "great boss; an ice chute behind it"),
    "falls": ("opening", "Behind the falls", 5, "opens when the ice melts"),
    "echoes": ("opening", "Bell cave", 6, "switches round corners"),

    "icecave": ("ice", "Ice cave", 3, "sliding, icicles, the flyer's old den; a door with a bolt of light"),
    "lavacave": ("lava", "Lava cave", 1, "islands and the Spider Ball; a door with a flame"),
    "hall": ("ruins", "Pillar hall", 2, "Grapple Beam; a door with a wheel"),

    "court": ("ruins", "Sunken court", 9, "crossroads of the ruins, walls to roll on, handholds over the dark"),
    "sentinel": ("ruins", "The Sentinel", 1, "mini boss: a statue that moves only while she looks away"),
    "inner": ("ruins", "Inner temple", 11, "closing gates; long branches made to be come back from"),
    "mirror": ("ruins", "Hall of the Mirror", 1, "great boss: it repeats what she did a moment before"),
    "lift": ("ruins", "Lamp shaft", 5, "up from lamp to lamp to the surface"),
    "crypt": ("ruins", "Crypts", 8, "plates, gates and echoes; under water until the end"),
    "seal": ("ruins", "The seal", 2, "three lights, one for each regulator"),

    "icelake": ("ice", "Frozen lake", 10, "long slides and gaps, crossroads of the ice"),
    "warren": ("ice", "Snow warren", 8, "loose snow, narrow ways, ledges to hang from"),
    "matron": ("ice", "The Matron", 1, "mini boss: the mother of the one-eyed flyers"),
    "glacier": ("ice", "Heart of the glacier", 10, "falling ice, blizzard, steep chutes"),
    "drake": ("ice", "Rink of the Drake", 1, "great boss: a dragon that slides as she does"),
    "crystal": ("ice", "Crystal vault", 9, "beams bounce between the crystals"),

    "furnace": ("lava", "Furnace", 11, "burns without the Varia Suit, crossroads of the lava"),
    "bellows": ("lava", "The bellows", 8, "hot wind that carries and pushes"),
    "forge": ("lava", "The Smith", 1, "mini boss: hammers the floor away under her"),
    "slag": ("lava", "Slag works", 11, "rising lava, plates across the room"),
    "titan": ("lava", "Slag Titan", 1, "great boss, climbed with the Spider Ball"),
    "lavafloor": ("lava", "Under the lava", 10, "walkable once the lava has sunk"),

    "intake": ("machine", "Intake", 9, "running water to freeze"),
    "pumps": ("machine", "Pump halls", 11, "pistons and springs, crossroads of the machines"),
    "warden": ("machine", "The Warden", 1, "mini boss: a crane on rails that shuts the pumps"),
    "sluice": ("machine", "Lower sluice", 9, "entered from under the lava; Gravity Suit"),
    "turbines": ("machine", "Turbine shafts", 11, "currents, magnets, the way to the drain"),
    "leviathan": ("machine", "Leviathan's basin", 1, "great boss"),

    "descent": ("core", "Descent", 7, "machine and flesh grown together"),
    "nest": ("core", "The nest", 9, "Metroids"),
    "omega": ("core", "The brood guard", 1, "mini boss: a full-grown Metroid"),
    "hatchery": ("core", "Hatchery", 7, "everything learned, in one road"),
    "queen": ("core", "The Queen", 1, "last boss"),
    "escape": ("core", "Escape", 7, "up through the changed world"),
}
BUILT = {"ship", "cliffs", "chasm", "lake", "shaft", "hub", "listener", "lowrain", "undertow", "icecave", "lavacave", "hall"}
UTILITY = {"opening": 3, "ruins": 7, "ice": 7, "lava": 7, "machine": 7, "core": 4}   # save, map and refill rooms

# from, to, need, need for the way back (None: no way back; locks open from behind, so that nobody is shut in), what the player sees
WAYS = [
    ("ship", "cliffs", "", "", ""),
    ("ship", "chasm", "", "", ""),
    ("chasm", "farbank", "flash", "flash", "a chasm far too wide for a jump"),
    ("cliffs", "lake", "", "", ""),
    ("lake", "lakebed", "water", "water", "a temple roof deep under water that pushes Samus back up"),
    ("cliffs", "shaft", "", "", ""),
    ("shaft", "hub", "", "", ""),
    ("hub", "listener", "missile", "", "a red hatch"),
    ("hub", "lowrain", "bomb", "", "loose rock with water running through it"),
    ("hub", "falls", "cold", "", "a frozen waterfall with a light behind it"),
    ("shaft", "echoes", "ricochet", "", "a switch round a corner, behind a grate"),
    ("lowrain", "undertow", "", "undertow", ""),
    ("undertow", "icecave", "undertow", "spider", "a steep chute of ice: down is easy, up is not"),

    ("icecave", "lavacave", "", "", ""),
    ("lavacave", "hall", "spider", "spider", "a tunnel mouth high on a smooth wall"),
    ("hall", "court", "spider", "", "a sealed door with a wheel on it"),
    ("icecave", "icelake", "flash", "", "a sealed door with a bolt of light on it"),
    ("lavacave", "furnace", "varia", "", "a sealed door with a flame on it"),

    ("court", "sentinel", "grip", "", "rings on chains over a pit"),
    ("sentinel", "inner", "sentinel", "", ""),
    ("inner", "mirror", "grip & grapple", "", "a lamp behind a row of handholds"),
    ("mirror", "crypt", "echo", "", "a gate held open by a plate at the far end of the room"),
    ("court", "lift", "super & grapple", "grapple", "a green hatch, and lamps hanging in an empty shaft"),
    ("lift", "farbank", "", "", ""),
    ("crypt", "seal", "", "", ""),
    ("court", "seal", "echo", "", "a floor that sinks as soon as she steps off it"),

    ("icelake", "warren", "", "", ""),
    ("warren", "matron", "flash & grip", "", "a gate that shuts in a second"),
    ("matron", "glacier", "matron", "", ""),
    ("glacier", "drake", "flash & grapple", "", "a lamp in the storm"),
    ("drake", "falls", "cold", "cold", "an ice wall with water moving behind it"),
    ("icelake", "crystal", "ricochet", "", "a crystal that throws the beam back"),

    ("furnace", "bellows", "", "", ""),
    ("bellows", "forge", "frost & grip", "", "a jet of steam that never stops"),
    ("forge", "slag", "forge", "", ""),
    ("slag", "titan", "echo & spider", "", "a gate held open by a plate across the room"),
    ("furnace", "lavafloor", "heat", "heat", "steps leading down into the lava"),
    ("court", "lavafloor", "heat", "heat", "cellar stairs that end in lava"),

    ("court", "intake", "frost", "", "a roaring waterfall with ledges behind it"),
    ("intake", "pumps", "super & ricochet", "", "a green hatch, its switch behind two bends of pipe"),
    ("pumps", "warden", "flash & echo", "", "a crane that carries whoever stands still"),
    ("lavafloor", "sluice", "super", "", "a green hatch, seen from below"),
    ("sluice", "pumps", "gravity", "gravity", "a flooded shaft with a strong current"),
    ("warden", "turbines", "warden & gravity", "", "a drowned gallery behind the crane"),
    ("turbines", "leviathan", "frost & ricochet", "", "a current too strong even for the suit"),
    ("leviathan", "lakebed", "water", "water", "a great drain pipe, full to the top"),

    ("seal", "descent", "cold & heat & water", "", "a door with three dead lights"),
    ("descent", "nest", "icebeam", "", "a Metroid behind glass, awake"),
    ("nest", "omega", "super & icebeam", "", ""),
    ("omega", "hatchery", "omega", "", ""),
    ("hatchery", "queen", "flash & echo & grip", None, "a gate and a plate, far apart: the last lesson before the Queen"),
    ("queen", "escape", "queen", None, ""),
    ("escape", "ship", "flash & grapple", None, ""),
]

# what is found, where, need, seen beforehand from (place)
FINDS = [
    ("missile", "shaft", "", None),
    ("grip", "hub", "", "hub"),
    ("bomb", "listener", "listener", None),
    ("charge", "undertow", "undertow", None),       # behind the great boss
    ("spider", "lavacave", "", "lavacave"),
    ("grapple", "hall", "", "hall"),
    ("super", "sentinel", "sentinel", None),
    ("echo", "mirror", "mirror", None),
    ("flash", "farbank", "", "chasm"),
    ("frost", "matron", "matron", None),
    ("varia", "falls", "", "hub"),
    ("ricochet", "slag", "echo & grip", "slag"),    # at the end of a hard branch
    ("gravity", "sluice", "", None),
    ("icebeam", "lakebed", "", "lake"),
    ("hijump", "echoes", "ricochet", "shaft"),
    ("screw", "crystal", "ricochet & gravity", "icelake"),
]

# beaten where, need, what it changes besides itself. Each area has a mini boss midway and a great boss at its end
FIGHTS = [
    ("listener", "listener", "missile", None),
    ("undertow", "undertow", "", None),
    ("sentinel", "sentinel", "missile", None),
    ("mirror", "mirror", "", None),
    ("matron", "matron", "missile", None),
    ("drake", "drake", "missile", "cold"),
    ("forge", "forge", "missile", None),
    ("titan", "titan", "spider & bomb & varia", "heat"),
    ("warden", "warden", "missile", None),
    ("leviathan", "leviathan", "frost & gravity", "water"),
    ("omega", "omega", "super & icebeam", None),
    ("queen", "queen", "super & icebeam & flash & echo", None),
]
MINI = {"listener", "sentinel", "matron", "forge", "warden", "omega"}

# shortcuts by wall jump or great skill: allowed, never needed, and none may lead into a dead end
SKIPS = [
    ("hall", "lift", "hijump & spider", "wall jumps up the lamp shaft"),
    ("undertow", "lowrain", "undertow", "up the chain of rings"),
    ("icecave", "undertow", "flash", "Flash Shift up the ice chute"),
    ("lavacave", "furnace", "screw", "a dash through the heat on spare energy"),
    ("sentinel", "mirror", "sentinel & flash", "Flash Shift instead of the lamp"),
    ("slag", "titan", "echo", "wall jumps instead of the Spider Ball"),
]
START, END = "ship", "ship"       # and the Queen is dead
