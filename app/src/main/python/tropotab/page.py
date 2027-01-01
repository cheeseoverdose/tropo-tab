# page.py - the Pi's pages as the tablet shows them: the same files, with the words that speak of a Raspberry Pi and a phone
# changed to a tablet's, and the tablet's own cards and sizes added (web/tab.css, web/tab.js). What another station has stays
# as it is: "its Pi answered" means the Pi at your home station, and a memo is for "any Tropo Pi".

import os
import re

from . import paths

# (what it says on the Pi, what it says here), by file: each must be there (tests/test_words.py), so that an update of Tropo
# Pi that says it another way is noticed. They go before the general rule (words()).
# What the 3D map's Layers has on top: each thing that lies on the map, in the place where it lies
LAYERS = """      <label class="rng" for="stretch"><span>Height and depth stretch <output id="stretchv">2×</output></span>
        <input type="range" id="stretch" min="1" max="5" step="0.5" value="2"></label>
      <h2>Land</h2>
      <label class="sw" for="s-photo">Aerial photos<input type="checkbox" id="s-photo" checked></label>
      <label class="sw" for="s-lidar"><span>LiDAR<small>The ground by laser, every bank and kerb</small></span><input type="checkbox" id="s-lidar" checked></label>
      <label class="sw" for="s-houses">Buildings<input type="checkbox" id="s-houses" checked></label>
      <label class="sw" for="s-trees">Trees<input type="checkbox" id="s-trees" checked></label>
      <label class="sw" for="s-real">Real colours<input type="checkbox" id="s-real" checked></label>
      <div id="rise" hidden></div>
      <p id="groundsay" hidden></p>
      <h2>Sea floor</h2>
      <label class="sw" for="s-bed">Colours<input type="checkbox" id="s-bed" checked></label>
      <label class="sw" for="s-shade">Shading<input type="checkbox" id="s-shade" checked></label>
      <label class="sw" for="s-lines">Depth lines<input type="checkbox" id="s-lines" checked></label>
      <label class="sw" for="s-spots">Spot depths<input type="checkbox" id="s-spots" checked></label>
      <label class="sw" for="s-water">Water surface<input type="checkbox" id="s-water"></label>
      <h2>On the map</h2>
      <label class="sw" for="s-names">Names<input type="checkbox" id="s-names" checked></label>
      <label class="sw" for="s-places">My points<input type="checkbox" id="s-places" checked></label>
      <label class="sw" for="s-reserve">No-fishing area<input type="checkbox" id="s-reserve" checked></label>
"""
SAYS = {
    "panel.html": [
        ("<title>Tropo Pi</title>", "<title>Tropo Tab</title>"),
        ('<div class="brand"><b>Tropo Pi</b>', '<div class="brand"><b>Tropo Tab</b>'),
        ('content="Tropo Pi"', 'content="Tropo Tab"'),
        ('Record in Voice Memos, then on the recording: <b>⋯</b> &gt; <b>Save to Files</b>, and pick it here. Or pick '
         '<b>Take Video</b> here: the Pi keeps only the sound.',
         'Record it here, or add a recording the tablet has. A video will do: only its sound is kept.'),
        ("or keep it in Files. The Pi", "and is saved in the tablet's Downloads. The Pi"),
        ("after a power cut the Pi turns DMR data on again by itself. Otherwise it is off each time the Pi starts.",
         "when Tropo Tab starts it turns DMR data on again by itself. Otherwise it is off each time."),
        ("after a power cut the Pi turns the link on again by itself. Otherwise it is off each time the Pi starts.",
         "when Tropo Tab starts it turns the link on again by itself. Otherwise it is off each time."),
        ("While the Pi has the internet (Ethernet at home) it", "While the tablet has the internet it"),
        ("the same file as the phone's maps", "the same file as the maps here"),
        ("With a programming cable for each radio (four in the Pi, more through a USB hub), the Pi",
         "With a programming cable for each radio, on a USB hub that has its own power, the tablet"),
        ("Do this on a computer that has the T-Deck's card in it, on the same network as the Pi.",
         "Do this on a computer that has the T-Deck's card in it, with this page open in its browser (on the tablet: More &gt; "
         "The tablet &gt; Other devices). Or put the card in the tablet's own slot, and press Load on the tablet."),
        ("They are several gigabytes, so it takes a while: leave this page open and the computer awake.",
         "Only their overview comes here (zooms up to 13): all of them would fill the tablet. Leave this page open meanwhile."),
        ("The aerial photos you made for the T-Deck, on the GPS and APRS maps here too.",
         "The aerial photos you made for the T-Deck, as an overview: closer in than about 1 : 20 000 the topo map shows."),
        ('"Now: for an iPad, by touch." : "Now: for a phone."', '"Now: side by side, by touch." : "Now: one thing at a time."'),
        ("<small>phone, iPad</small>", "<small>a finger</small>"),
        ("Upload failed: is the phone still on the Pi's Wi-Fi?", "That didn't upload: try again"),
        ("It didn't go to the Pi: is the phone still on its Wi-Fi?", "It didn't go through: try again"),
        ('"It didn\'t go to the Pi"', '"It didn\'t go through"'),
        ("No answer from the Pi…", "No answer…"),
        ("Plug in the USB sound card, or the programming cable with Tools > SSTV open on the radio.",
         "Plug the APRS-K1 cable into the headset jack, or the programming cable in with Tools > SSTV open on the radio."),
        ("On: the radio's speaker, on the APRS-K1 cable (volume about halfway)",
         "On: the radio's speaker, by the APRS-K1 cable in the headset jack (volume about halfway)"),
        ("Connect the Pi to the internet (Ethernet at home) and tap", "Connect the tablet to the internet and tap"),
        ("none: plug in a USB sound card", "nothing in it"),
        # Where you are can come from the tablet itself, or a phone, as well as from the radio (web/tab-gps.js)
        ("Add where the radio is", "Add where you are"),
        ("While the radio on the cable has a fix, the passes are for where it is.", "While there is a position, the passes are for where you are."),
        ("Follow the radio's GPS", "Follow the GPS"),
        # What a Pi does by a USB sound card, a tablet does by its headset jack (or by a USB sound card on a hub)
        ("With a second radio on the sound card", "With a second radio on the headset jack"),
        # The maps drawn by the graphics chip (or, where a browser can't, as the Pi has them)
        ('<script src="/map.js"></script>', '<script src="/map.js"></script>\n<script src="/map-fast.js"></script>'),
        ("(VOX, in More &gt; Sound card)", "(VOX, in More &gt; Headset jack)"),
        ('<span class="grow">Sound card</span>', '<span class="grow">Headset jack</span>'),
        ("<span>Sound card</span><small>APRS-K1 cable</small>", "<span>Headset jack</span><small>APRS-K1 cable</small>"),
        ('data-title="Sound card"', 'data-title="Headset jack"'),
        ('<span class="grow">3D sea floor</span><span class="val">Coromandel to White Island</span>', '<span class="grow">3D map</span><span class="val">Sea floor and land</span>'),
        ("Sending through the sound card", "Sending through the headset jack"),
        ("Through the sound card: the radio keys itself", "Through the headset jack: the radio keys itself"),
        ("Now: the sound card and the APRS-K1 cable.", "Now: the headset jack and the APRS-K1 cable."),
        ('"No sound card"', '"Nothing in the headset jack"'),
        ("The sound card plays it into the radio", "The headset jack plays it into the radio"),
        ("turn on VOX in More > Sound card", "turn on VOX in More > Headset jack"),
        ("Email by radio takes two Pis, each with its ", "Email by radio takes two stations, each a Pi or a tablet with its "),
        # The radio on the cable can be one of several here (web/tab-unit.js): with none on it, any that can do it is meant
        ("Checking in needs the DM-32UV on the programming cable.", "Checking in needs the radio on the cable."),
        ("Yours wait here until the DM-32UV is on the programming cable, then go.", "Yours wait here until the radio is on the cable, then go."),
        ("Packet needs the DM-32UV on the programming cable: the radio is the modem.", "Packet needs the radio on the cable: it is the modem."),
        ("The link needs the DM-32UV on the programming cable: the radio is the modem.", "The link needs the radio on the cable: it is the modem."),
    ],
    "map.js": [
        # The way to the 3D map, which has the land in it here as well
        ('.textContent = "3D sea floor";', '.textContent = "3D map";'),
        # The contour lines from further out than on the Pi, closer together there, and stronger than its brown on near black
        ("const contourEvery = r => r <= 8 ? 20 : r <= 16 ? 50 : r <= 32 ? 100 : r <= 64 ? 200 : 0;",
         "const contourEvery = r => r <= 8 ? 20 : r <= 16 ? 40 : r <= 64 ? 100 : r <= 128 ? 200 : r <= 256 ? 500 : 0;\n"
         "const contourLook = (r, c) => r > 8 ? [\"#8a5d2a\", r <= 16 ? 1 : 0.9, \"#cf8f45\", 1.4] : [c.contour, r <= 4 ? 1.1 : 1, c.index, r <= 4 ? 1.6 : 1.4];"),
        ("    ctx.strokeStyle = this.c.contour; ctx.lineWidth = (r <= 4 ? 1.1 : 0.9) * r; ctx.stroke(lines);\n"
         "    ctx.strokeStyle = this.c.index; ctx.lineWidth = (r <= 4 ? 1.6 : 1.3) * r; ctx.stroke(index);",
         "    const look = contourLook(r, this.c);\n"
         "    ctx.strokeStyle = look[0]; ctx.lineWidth = look[1] * r; ctx.stroke(lines);\n"
         "    ctx.strokeStyle = look[2]; ctx.lineWidth = look[3] * r; ctx.stroke(index);"),
        # What the topo map has here and the Pi's hasn't (detail.py): what its colours are, as web/map-worker.js draws them, and whose it is
        ('const CREDIT = "Sourced from LINZ, DOC. CC BY 4.0 ⓘ";', 'const CREDIT = "LINZ, Manaaki Whenua, NIWA, DOC ⓘ";'),
        ('  "<p><b>Map data</b></p>" +\n', '  "<div class=\'tm-detail\'><p><b>What the colours are</b></p><p class=\'tm-key\'>" + [["Bush", "#143323", "#3f7a4f"], ["Mānuka, kānuka", "#22371f", "#5f8049"], ["Pine and other planted trees", "#2a2f15", "#7a7a3c"], ["Felled pine", "#2a251a", "#65573a"], '
         '["Scrub", "#202c23", "#3d5042"], ["Mangroves", "#1c4a40", "#1c4a40"], ["Water", "#10304a", "#2d6e9c"], ["River or stream", "", "#3d8fd1"], ["DOC track", "", "#efe6cf"], ["DOC track, closed", "", "#f4a7a0"], '
         '["Hut", "#ffb454", "#ffb454"]]\n'
         '    .map(([n, a, b]) => "<span><i style=\'" + (a ? "background:" + a + ";border-color:" + b : "height:0;border-width:0 0 3px;border-color:" + b) + "\'></i>" + n + "</span>").join("") + "</p></div>" +\n'
         '  "<div class=\'tm-sea-detail\'><p><b>How deep the sea is</b>, in metres</p><p class=\'tm-key tm-deep\'>" + [["dries", "#4c4a36"], ["0–2", "#2f7389"], ["2–5", "#28657f"], '
         '["5–10", "#225873"], ["10–20", "#1b4b66"], ["20–30", "#163f58"], ["30–50", "#12344b"], ["50–100", "#0f2a3f"], ["100–200", "#0c2234"], ["deeper", "#0a1b2a"]]\n'
         '    .map(([n, a]) => "<span><i style=\'background:" + a + ";border-color:" + a + "\'></i>" + n + "</span>").join("") + "</p>" +\n'
         '  "<p class=\'tm-key\'><span><i style=\'height:0;border-width:2px 0 0;color:#8ccbe6\'></i>surveyed</span><span><i style=\'height:0;border-width:2px 0 0;border-style:dashed;color:#8ccbe6\'></i>an estimate</span>" +\n'
         '  "<span class=\'tm-rock\'>+ rock, reef or pinnacle</span><span class=\'tm-shut\'>Marine reserve or protection area</span></p>" +\n'
         '  "<p>The estimates are made from older soundings, and miss rocks and pinnacles that nobody has sounded. Where the sea is as plain a blue as a lake, its depth isn\'t on this map. " +\n'
         '  "A reserve or a protection area has only its name here, not where its limits run; Fishing, on the bar, says which are closed.</p></div>" +\n'
         '  "<p><b>Map data</b></p>" +\n'),
        ('"<p>Crown Copyright: Department of Conservation', '"<div class=\'tm-detail\'><p>On this tablet the coast, every river, stream, canal and drain, the lakes and the roads are LINZ\'s too " +\n'
         '  "(NZ Coastline, NZ River Name Lines and Polygons, NZ Lake Polygons, NZ Roads), under the same licence.</p>" +\n'
         '  "<p>The tracks are all of DOC\'s, by its own full lines (July 2026), and open or closed as it had them on 23 December 2026. That changes after storms and slips: check <b>doc.govt.nz</b> before you go. " +\n'
         '  "Long dashes are walks, short ones tramping tracks, dots routes.</p>" +\n'
         '  "<p>Bush, forestry and scrub: the New Zealand Land Cover Database 6.0, Manaaki Whenua – Landcare Research, CC BY 4.0. It shows what grew there in the summer of 2023/24, in patches of a hectare or more.</p></div>" +\n'
         '  "<p class=\'tm-sea-detail\'>How deep the sea is: LINZ\'s surveys by ship (1999 to 2025) and by laser from the air (2013, 2025 and 2026), CC BY 4.0. The estimates between them are NIWA\'s " +\n'
         '  "Bay of Plenty and Hauraki Gulf grids: content provided by NIWA, for your own use and not for sale, under its Open Data Licence BY-NN-NC-SA 1.0. Round Slipper Island and the Aldermen: satellite photos (contains modified Copernicus Sentinel data 2017 to 2026). Further out: GMRT, CC BY 4.0. " +\n'
         '  "Depths count from about the lowest tide. <b>Not to be used for navigation.</b></p>" +\n'
         '  "<p>Crown Copyright: Department of Conservation'),
        ("    const nice = [5, 10, 20,", "    const nice = [1, 2, 5, 10, 20,"),
        # The names of rivers, roads and lakes, after the towns', the peaks' and the huts' (web/map-worker.js, along())
        ("    place();\n    // The spot heights where theirs fit:", "    place();\n    if (this.more) this.more(free, placed, width);\n    // The spot heights where theirs fit:"),
        # How close it goes: on the photos two steps closer than the rest, which makes the closest there are larger, and four where there are some of 6 cm to a dot (closer.py).
        # And two fingers that want it closer than that no longer push it aside
        ("  moved() {\n    const v = this.view;\n    v.r = Math.min(Math.max(v.r, RES0), RES0 * Math.pow(2, ZMAX));",
         "  least() { return this.pack === AERIAL ? RES0 / (AERIAL.info && AERIAL.info.zmax > 19 ? 16 : 4) : RES0; }\n  moved() {\n    const v = this.view;\n    v.r = Math.min(Math.max(v.r, this.least()), RES0 * Math.pow(2, ZMAX));"),
        ("    v.r = Math.min(Math.max(v.r * k, RES0), RES0 * Math.pow(2, ZMAX));", "    v.r = Math.min(Math.max(v.r * k, this.least()), RES0 * Math.pow(2, ZMAX));"),
        ("          v.r *= k;\n", "          v.r = Math.min(Math.max(v.r * k, this.least()), RES0 * Math.pow(2, ZMAX));\n"),
        ("    this.drawLayers();\n    this.flush();\n  }\n  // A layer picked", "    this.view.r = Math.max(this.view.r, this.least());\n    this.drawLayers();\n    this.flush();\n  }\n  // A layer picked"),
        # What the quicker way of drawing it goes by as well (web/map-fast.js, web/map-worker.js)
        ("TropoMap.lib = { grid,", "TropoMap.lib = { BM, RES0, TILE, ZMAX, SEA_DETAIL, lineClass, contourEvery, contourLook, grid,"),
    ],
    "sea3d/index.html": [
        # (it is land and sea here: the ground by laser is in it as well, ground.py)
        ("3D sea floor - Tropo Pi", "3D map - Tropo Tab"),
        ("<h1>3D sea floor<small", "<h1>3D map<small"),
        ('aria-label="3D map of the sea floor. Arrow keys', 'aria-label="3D map of the sea floor and the land. Arrow keys'),
        ('Stretching the depth only changes the picture', 'Stretching only changes the picture'),
        # Layers is what lies on the map, one group after another; and where to go to is under a button of its own, Places
        ('''      <div id="go" hidden><h2>Go to</h2><div id="golist" class="places"></div>
        <h2 id="wreckhead" hidden>Wrecks</h2><div id="wrecklist" class="places"></div></div>
      <label class="rng" for="stretch"><span>Depth stretch <output id="stretchv">2×</output></span>
        <input type="range" id="stretch" min="1" max="5" step="0.5" value="2"></label>
      <label class="sw" for="s-bed">Seabed colours<input type="checkbox" id="s-bed" checked></label>
      <label class="sw" for="s-shade">Seabed shading<input type="checkbox" id="s-shade" checked></label>
      <label class="sw" for="s-lines">Depth lines<input type="checkbox" id="s-lines" checked></label>
      <label class="sw" for="s-spots">Spot depths<input type="checkbox" id="s-spots" checked></label>
      <label class="sw" for="s-names">Names<input type="checkbox" id="s-names" checked></label>
      <label class="sw" for="s-places">My points<input type="checkbox" id="s-places" checked></label>
      <label class="sw" for="s-reserve">No-fishing area<input type="checkbox" id="s-reserve" checked></label>
      <label class="sw" for="s-real">Island in real colours<input type="checkbox" id="s-real" checked></label>
      <label class="sw" for="s-water">Water surface<input type="checkbox" id="s-water"></label>
''', LAYERS),
        ('    <button id="mineon" class="glass" aria-expanded="false" aria-controls="mine">', '''    <button id="goon" class="glass" aria-expanded="false" aria-controls="go"><svg viewBox="0 0 24 24">
      <path d="M12 3v18M12 4.500h6.500l2.200 2.700-2.200 2.700H12M12 10.800H5.500l-2.200 2.700 2.200 2.700H12M9 21h6"/></svg>Places</button>
    <button id="mineon" class="glass" aria-expanded="false" aria-controls="mine">'''),
        ('    <div id="mine" class="glass sheet" hidden>\n', '''    <div id="go" class="glass sheet" hidden>
      <div id="golist" class="places"></div>
      <h2 id="wreckhead" hidden>Wrecks</h2><div id="wrecklist" class="places"></div>
    </div>
    <div id="mine" class="glass sheet" hidden>\n'''),
        ("Depths and land: LINZ (CC BY 4.0).", "Depths, land and aerial photos: LINZ (CC BY 4.0)."),
        ("<h2>Where the depths come from</h2>", "<h2>Where the depths and heights come from</h2>"),
        ('content="Tropo Pi"', 'content="Tropo Tab"'),
        ("</style>", "#side:has(.sheet:not([hidden])) ~ #hint { display:none; }          /* not over an open menu */\n</style>\n<link rel=\"stylesheet\" href=\"/sea3d.css\">"),
        # The tracks have a button of their own (web/sea3d-tracks.js)
        ('      </svg>My points <span id="minen" hidden></span></button>\n', '      </svg>My points <span id="minen" hidden></span></button>\n'
         '    <button id="trkon" class="glass" aria-expanded="false" aria-controls="trks"><svg viewBox="0 0 24 24">\n'
         '      <path d="M6.500 18.500h9a3.700 3.700 0 000-7.400h-7a3.300 3.300 0 010-6.600h7.500"/><circle cx="4.700" cy="18.500" r="1.800"/><circle cx="18" cy="4.500" r="1.800"/></svg>Tracks</button>\n'),
        ('      <div id="minelist"></div>\n    </div>\n', '      <div id="minelist"></div>\n    </div>\n    <div id="trks" class="glass sheet" hidden></div>\n'),
        # Drawn in this tablet's own way (web/sea3d-light.js)
        ('<script src="/3d/app.js"></script>', '<script src="/sound.js"></script>\n<script src="/sea3d-reader.js"></script>\n<script src="/sea3d-ground.js"></script>\n<script src="/sea3d-light.js"></script>\n'
         '<script src="/sea3d-tracks.js"></script>\n<script src="/3d/app.js"></script>'),
    ],
    "sea3d/reader.js": [
        ("  return { bytes, heights };", "  return { bytes, heights, even, leans, parts };"),
    ],
    "sea3d/track.js": [
        # (a radio is connected by its cable or by Bluetooth)
        ("the Pi now, and from the radio the next time it's on the cable.", "the Pi now, and from the radio the next time it is connected."),
        ("when it's next on the cable\"", "when it is next connected\""),
        ("(More > Firmware on the Pi's panel)", "(More > LilyGO firmware, or DM-32UV firmware)"),
    ],
    "sea3d/radio.js": [
        # (whether it goes anywhere: position.py)
        ("this.fix = { lat: f.lat, lon: f.lon,", "this.fix = { stays: !!f.stays, lat: f.lat, lon: f.lon,"),
    ],
    "sea3d/app.js": [
        # The tracks' own sheet, open or shut like the other two; and no line behind you while you go nowhere: a GPS that sits still draws a scribble
        ('for (const e of [$("panel"), $("mine")])', 'for (const e of [$("panel"), $("go"), $("mine"), $("trks")])'),
        ('["open", "mineon", "panel", "mine", "card"]', '["open", "goon", "mineon", "trkon", "panel", "go", "mine", "trks", "card"]'),
        ('if (!$("panel").hidden || !$("mine").hidden) {', 'if ([$("panel"), $("go"), $("mine"), $("trks")].some(e => !e.hidden)) {'),
        ("  const panel = on => {\n", "\n".join([
            "  const trails = on => {",
            '    $("trks").hidden = !on;',
            '    $("trkon").setAttribute("aria-expanded", String(on));',
            "    if (on && wake) { wake.ask(null); wake.load(); }",
            "    labels.when = 0;",
            "    dirty();",
            "  };",
            "  const spots = on => {",
            '    $("go").hidden = !on;',
            '    $("goon").setAttribute("aria-expanded", String(on));',
            "    labels.when = 0;",
            "    dirty();",
            "  };",
            "  const panel = on => {",
            "    trails(false);\n    spots(false);\n"])),
        ("    if (on && wake) wake.load(); // (today's may have grown)\n", ""),
        ('    $("in").addEventListener("click", () => ctl.zoom(0.55));', "\n".join([
            '    $("trkon").addEventListener("click", () => {',
            '      const on = $("trks").hidden;',
            "      Places.panel(false);\n      panel(false);\n      trails(on);",
            "    });",
            '    $("goon").addEventListener("click", () => {',
            '      const on = $("go").hidden;',
            "      Places.panel(false);\n      panel(false);\n      spots(on);",
            "    });",
            '    $("in").addEventListener("click", () => ctl.zoom(0.55));'])),
        ('if (fresh && radio.live && wake && mode !== "trip" && onMap(f)) wake.at(f.x, f.y, false);', 'if (fresh && radio.live && !f.stays && wake && mode !== "trip" && onMap(f)) wake.at(f.x, f.y, false);'),
        ("The Pi isn't answering. Are you still on its Wi-Fi?", "Tropo Tab isn't answering"),
        ('["The Pi isn\'t answering", "Are you still on its Wi-Fi?"]', '["Tropo Tab isn\'t answering", "Is it still running?"]'),
        # (it can be on a memory card of the tablet's own, and that out of its slot: shelf.py)
        ('    $("get").disabled = f.running || j.read_only || !j.size;', '    $("none").querySelector("h2").textContent = j.away ? "The 3D map is on the memory card" : "The 3D map isn\'t on the tablet yet";\n'
         '    if (j.away) {\n      $("get").hidden = bar.hidden = true;\n      left.className = "bad";\n      left.textContent = "That card isn\'t in the tablet. Put it back in its slot, and the map is there again.";\n      return;\n    }\n'
         '    $("get").disabled = f.running || j.read_only || !j.size;'),
        ("The Pi gets it by itself while it has the internet: plug it into your router by ` +\n      \"Ethernet. After that it "
         "works anywhere.", "The tablet gets it by itself while it is on your home Wi-Fi. ` +\n      \"After that it works anywhere."),
        ("This version of the Pi doesn't come with one. Update the Pi in More, Raspberry Pi.",
         "This version of Tropo Tab doesn't come with one: update it."),
        ("The phone took the picture away to save memory.", "The tablet took the picture away to save memory."),
        ("Try it in Safari or Chrome, up to date.", "Update Chrome and Android System WebView in the Play Store."),
        ("Are you still on the Pi's Wi-Fi? Reload", "Reload"),
        # (the tablet's own GPS, or a phone's, stands in for the radio's: position.py)
        ('"no cable": "the radio isn\'t on the cable"', '"no cable": "there is no new position, and no radio on the cable"'),
        ("The radio's position is rough just now", "The position is rough just now"),
        ('"Use the radio"', '"Where I am"'),
        ('["The radio isn\'t on the cable", "Plug its programming cable into the Pi, and this map follows it."]',
         '["No position yet", "Plug a radio in, or give the tablet a clear view of the sky if it has a GPS of its own, and this map follows you."]'),
        # It opens where you are, when the tablet knows that (from as far off as there is something to be seen there), and goes with you until it is dragged away. When it
        # doesn't know, at Whitianga or the place that was gone to last; and it goes to you once it does, if nobody has touched it by then
        ("  (async () => {\n    let its;\n", "  let opened = false;\n  (async () => {\n    const mine = api(\"/api/gps/now\", { wait: 2500 }).catch(() => null);\n    let its;\n"),
        ("    ready = true;\n    dirty();\n    await dress();", "\n".join([
            "    const j = await mine, f = j && j.fix && j.live ? Geo.toXY(j.fix.lat, j.fix.lon) : null, p = f && { x: f[0] - SCENE.cx, y: f[1] - SCENE.cy };",
            "    if (p && onMap(p)) {",
            "      const near = [0, 1, 2].some(l => view.land.under(l, ...f));",
            "      Object.assign(view.cam, p, { z: 0, dist: near ? 1500 : PLAIN_OFF, yaw: 0, tilt: near ? 1 : PLAIN_TILT });",
            "      opened = true;",
            "    }",
            "    ready = true;\n    dirty();\n    await dress();"])),
        # (it asks where you are once its first picture is whole: that may be of a few squares only, near by)
        ("      if (view.land.got < 6 || view.missing) { setTimeout(greet, 150); return; }", "      if (view.land.got < 1 || view.missing) { setTimeout(greet, 150); return; }"),
        ("      if (performance.now() - touched > 8000 && (asked || !shows && !away(at(me.x, me.y)))) centre();", "\n".join([
            "      if (opened && touched < 0 && !shows) {",
            "        follow = { turn: false, soft: 0 };",
            "        marks();\n        sail();",
            "      } else if (performance.now() - touched > 8000 && (asked || !shows && (touched < 0 || !away(at(me.x, me.y))))) centre();"])),
        # It opens at Whitianga (until another place has been gone to: that is kept, as on the Pi)
        ("    sites = about.places || [];", '    sites = [["Whitianga", "Mercury Bay", 387600, 5926200, 15000, 0.35, 0.86],\n      '
         '...(about.places || []).filter(p => p[0] !== "Whitianga")];'),
        # The ground by laser, and what lies on it (web/sea3d-ground.js). A place can say how high the ground is that is looked at; and at home, on land, the map doesn't go to you by itself
        ("water: false, real: true }, kept.show);", "water: false, real: true, photo: true, lidar: true, houses: true, trees: true }, (kept.show || {}).above === false ? { houses: false, trees: false } : {}, kept.show);\n  delete show.above;"),
        ('for (const k of ["lines", "reserve", "water", "real"]) view.show[k] = show[k];', 'for (const k of ["lines", "reserve", "water", "real", "photo", "lidar", "houses", "trees"]) view.show[k] = show[k];'),
        ('"places", "reserve", "water", "real"]) {', '"places", "reserve", "water", "real", "photo", "lidar", "houses", "trees"]) {'),
        # (the places are always there to be opened: their button is hidden where there are none)
        ('    $("go").hidden = sites.length < 2;\n', '    $("goon").hidden = sites.length < 2;\n'),
        ("z: -60, dist, yaw: p[5], tilt: p[6] };", "z: p[9] === undefined ? -60 : p[9], dist, yaw: p[5], tilt: p[6] };"),
        ("const away = r => !r || unknown(r.kind)", "const away = r => !r || !!r.ground || unknown(r.kind)"),
        ('else if (r.h > HIGH_WATER) parts.push(big(height, "above the sea"));', 'else if (r.h > HIGH_WATER) {\n      const on = r.ground ? view.land.stands(x + SCENE.cx, y + SCENE.cy) : null, rough = r.ground === "rough";\n      '
         'parts.push(big(rough ? "about " + Math.round(r.h) + " m" : height, r.ground === "water" ? "the water here, above the sea" : on ? "the ground here, above the sea" : "above the sea"));\n      '
         'if (on) parts.push(el("p", (on.tree === null ? "What stands on it" : on.tree ? "The tree" : "The building") + " is " + m1(on.m) + " m tall."));\n      '
         'if (rough) parts.push(el("p", "Switch LiDAR on, in Layers, for the height as the laser measured it."));\n    }'),
        ('    labels = new Labels($("ink"), view);', '    labels = new Labels($("ink"), view);\n    Ground.start({ view, about, its, show, el, api, dirty });'),
        ("        return j.map;", "        return { ...j.map, ground: j.ground };"),
        ('$("place").textContent = its.title || "";', '$("place").textContent = [its.title, ...(its.v.includes("-") && its.ground ? its.ground.names : [])].filter(Boolean).join(" and ");'),
        ('say("Loading the sea floor…", 60000);', 'say("Loading the map…", 60000);'),
    ],
    "pi_link.js": [
        ('name: "Tropo Pi"', 'name: "Tropo Tab"'),
    ],
}
# The tablet's own words and order, page by page, on top of those: a unified diff of the Pi's file as it is after them (tools/page_diff.py)
DIFFS = {"panel.html": "panel.diff"}
SEVERAL = re.compile(r"\b(the|The|this|This) Pi\b(?!-)")
HEAD = '<link rel="stylesheet" href="/tab.css">\n<script src="/tab-head.js"></script>\n<script src="/sound.js"></script>\n'
TAIL = '<script src="/tab.js"></script>\n<script src="/tides.js"></script>\n<script src="/sunmoon.js"></script>\n<script src="/bites.js"></script>\n<script src="/tab-weather.js"></script>\n<script src="/tab-rain.js"></script>\n<script src="/tab-field.js"></script>\n<script src="/tab-wind.js"></script>\n<script src="/tab-sea.js"></script>\n<script src="/tab-today.js"></script>\n<script src="/tab-fish.js"></script>\n<script src="/tab-front.js"></script>\n<script src="/tab-kestrel.js"></script>\n<script src="/starfix.js"></script>\n<script src="/tab-star.js"></script>\n<script src="/tab-screen.js"></script>\n<script src="/tab-gps.js"></script>\n<script src="/tab-tracks.js"></script>\n<script src="/tab-unit.js"></script>\n<script src="/tab-boards.js"></script>\n<script src="/tab-air.js"></script>\n<script src="/tab-shelf.js"></script>\n<script src="/tab-closer.js"></script>\n<script src="/tab-own.js"></script>\n<script src="/tab-sound.js"></script>\n'


def words(text):
    """The general rule: "the Pi" is the tablet, "this Pi" this tablet"""
    return SEVERAL.sub(r"\1 tablet", text)


def said(name, text):
    """One of the Pi's files, by its name, in the tablet's words"""
    for was, now in SAYS.get(name, ()):
        text = text.replace(was, now)
    return words(text)


def patched(text, diff):
    """A unified diff put on a text: (the text, what of it didn't fit and was left out: the first line of each such piece)"""
    lines, out, at, left, hunks = text.split("\n"), [], 0, [], []
    for row in diff.split("\n"):
        m = re.match(r"@@ -(\d+)(?:,(\d+))? ", row)
        if m:           # (one that only adds is said to be after a line)
            hunks.append((int(m.group(1)) - (m.group(2) != "0"), [], []))
        elif hunks and row[:1] in (" ", "-", "+"):
            if row[0] != "+":
                hunks[-1][1].append(row[1:])
            if row[0] != "-":
                hunks[-1][2].append(row[1:])
    moved = 0
    for start, was, now in hunks:
        # Where it says, or as near as it is found: lines may have come or gone above it
        near = sorted((k for k in range(at, len(lines) - len(was) + 1) if was and lines[k] == was[0] and lines[k:k + len(was)] == was),
                      key=lambda k: abs(k - start - moved)) if lines[start + moved:start + moved + len(was)] != was or start + moved < at else [start + moved]
        if not near:
            left.append((was or now)[0].strip()[:80])
            continue
        out += lines[at:near[0]] + now
        at, moved = near[0] + len(was), near[0] - start
    return "\n".join(out + lines[at:]), left


# The Pi's page has its colours and its sizes written out. Here they go by their use (web/tab.css has what each is), and its smallest words are a size up: a tablet is held farther off than a phone
COLOURS = {"#222a31": "tile", "#20282f": "tile", "#1a2128": "tile", "#26303a": "face", "#2f4a31": "sel", "#22302a": "lit", "#1c2a1e": "lit", "#1f2b23": "lit", "#0d1115": "well", "#0a0d10": "well", "#0e1317": "well",
           "#11161b": "well", "#161d22": "well", "#0b0f12": "well", "#0c1013": "bar", "#0b1a0c": "ink", "#333c45": "off", "#3a2222": "alarm", "#ffb4b0": "alarm-ink", "#5d6b75": "dim"}
SIZES = {"10": "12.5", "11": "12.5", "12": "13.5", "13": "14.5", "14": "15", "15": "15.5"}


def look(text):
    head, style, rest = text.partition("<style>")
    css, end, body = rest.partition("</style>")
    for was, now in COLOURS.items():
        css = css.replace(was, "var(--%s)" % now)
    return re.sub(r"font-size:(1[0-5])px", lambda m: "font-size:%spx" % SIZES[m[1]], head.replace('content="#101418"', 'content="#0b1014"') + style + css.replace("font:12px/1.4", "font:13.5px/1.4") + end + body)


class Pages:
    """The Pi's files, read once and changed once"""

    def __init__(self, folder):
        self.folder, self.have = folder, {}

    def get(self, name):
        """(the file's text, its mark for the browser)"""
        path = os.path.join(self.folder, *name.split("/"))
        st = os.stat(path)
        mark = (st.st_size, st.st_mtime_ns)
        if self.have.get(name, (None,))[0] != mark:
            with open(path, encoding="utf-8") as f:
                text = said(name, f.read())
            if name in DIFFS:
                text = patched(text, own(DIFFS[name]))[0]
            if name == "panel.html":
                text = look(text).replace("</head>", HEAD + "</head>", 1).replace("</body>", TAIL + "</body>", 1)
            self.have[name] = (mark, text)
        return self.have[name][1]


def own(name):
    """One of the tablet's own files for the page (web/)"""
    with open(os.path.join(paths.WEB, name), encoding="utf-8") as f:
        return f.read()


# --- What the Pi's programs say in their answers -------------------------------------------------------------------------------------

TOLD = {"error", "why", "note", "step", "log", "cable_error", "power_error", "hint", "said"}     # the programs' own words...
SERVER = [
    ("On the iPhone: Settings > Camera > Formats > Most Compatible", "A JPEG or a PNG will do"),
    ("plug it into the Pi", "plug it into the tablet, and allow Tropo Tab to use it"),
    ("The sound card is sending already", "It is sending already"),
    ("That isn't a photo the Pi can read. ", "Tropo can't read that photo. "),
    ("A JPEG or a PNG will do", "Use a JPEG or a PNG"),
    ("Only the device it was written on can take a message down", "Only the device that sent a message can delete it"),
    ("That message isn't there any more", "That message has been deleted"),
    # How the radio is connected, in the words that the pages have for it
    ("No programming cable found: plug it into the tablet, and allow Tropo Tab to use it", "No radio cable found. Plug it into the tablet, and allow Tropo Tab to use it"),
    ("No programming cable found", "No radio cable found"),
    ("The radio doesn't answer on the programming cable: is it switched on, running Tropo, with the cable in?", "The radio isn't answering. Check that it is plugged in, switched on and running Tropo"),
    ("The radio doesn't answer on the programming cable: switch it on, with the cable in. If it won't start, or runs Baofeng's firmware, install through update mode instead",
     "The radio isn't answering. Plug it in and switch it on. If it won't start, or has Baofeng's firmware, use update mode instead"),
    ("The firmware on the radio can't take an update without keys (it has no stub entry): install through update mode instead", "The firmware on the radio can't be updated this way. Use update mode instead"),
    ("The radio isn't answering on the programming cable", "The radio isn't answering"),
    ("The radio stopped answering on the cable", "The radio stopped answering"),
    ("The radio isn't on the cable: plug it in and switch it on", "The radio isn't connected. Plug it in and switch it on"),
    ("The radio isn't on the cable", "The radio isn't connected"),
    ("The radio on the cable isn't the one", "The radio that is connected isn't the one"),
    ("The Codeplug Editor has the programming cable: close it first", "RadioFoundry's editor is using the cable. Close it first"),
    ("The Codeplug Editor has the programming cable", "RadioFoundry's editor is using the cable"),
    # Firmware, the map and the codeplug
    ("install the newest build (More > Firmware)", "update it in More > DM-32UV firmware"),
    ("update Tropo (More > Firmware)", "update it in More > DM-32UV firmware"),
    ("The Pi has no Tropo build yet: connect it to the internet and tap Check now", "There is no firmware on the tablet yet. Connect to the internet, then tap Check for updates in More > DM-32UV firmware"),
    ("update mode needs your stock firmware file on the Pi first (the codec comes from it)", "update mode needs Baofeng's firmware file first"),
    ("Update mode needs your stock firmware file on the Pi first (the codec comes from it)", "Update mode needs Baofeng's firmware file first"),
    ("The radio holds the contour map: Navigation settings > Contour lines draws them.", "The map is on the radio. Turn it on there in Navigation settings > Contour lines."),
    ("The radio holds part of the map: Load the map goes on from there.", "Part of the map is on the radio. Load again and it carries on."),
    ("The radio holds another contour map: Load the map puts this one in its place.", "The radio has another contour map. Load this one to replace it."),
    ("blocks: Load the map goes on from there.", "blocks. Load again and it carries on."),
    ("The Pi has no map file: update the Pi (More > The Pi)", "There is no map file here. Update Tropo Tab"),
    ("Not loaded: the radio's DMR ID database needs the room", "Not loaded. The radio's DMR ID database takes up the room"),
    ("The radio had no contour map: nothing to remove.", "The radio has no contour map."),
    ("The radios changed since the Pi looked: Find the radios again", "The radios have changed. Tap Find radios again"),
    ("Another radio is on this cable now: Find the radios again", "Another radio is on this cable now. Tap Find radios again"),
    ("No codeplug to edit yet: plug the radio in with the programming cable, and the Pi backs it up by itself (or Back up now)", "No codeplug to edit yet. Connect the radio, and it is copied here by itself"),
    ("Your edits are being written to the radio: wait till it's done", "Your changes are being written. Wait until it is done"),
    ("The codeplug on the radio changed since your edits began (on the radio itself, or in another editor). Write anyway to put yours on it, or discard your edits and start again from the radio's",
     "The radio's codeplug has changed since you started. Write yours over it, or discard your changes and start from the radio's"),
    ("The radio's own settings (its weather sources, sound tones and the like) changed since your edits began: they stay as the radio has them", "The radio's own settings have changed since you started. They stay as they are"),
    ("Writing your codeplug edits", "Writing your changes"), ("Writing your edits", "Writing your changes"), ("Wrote your edits", "Wrote your changes"), ("No edits to write", "Nothing to write"),
    # Mail
    ("Put in the mailbox's address and app password first", "Enter the Gmail address and the app password first"),
    ("Gmail didn't take the app password", "Gmail didn't accept the app password"), ("Gmail took the app password for reading but not for sending", "Gmail accepted the app password for reading but not for sending"),
]


def told(v, ours=False, names=TOLD):
    """An answer's JSON with those words changed: only under names the programs use for their own words, never what somebody
    wrote (a message, a mail, a place's name)"""
    if isinstance(v, dict):
        return {k: told(x, k in names, names) for k, x in v.items()}
    if isinstance(v, list):
        return [told(x, ours, names) for x in v]
    if ours and isinstance(v, str):
        for was, now in SERVER:
            v = v.replace(was, now)
        return words(v)
    return v
