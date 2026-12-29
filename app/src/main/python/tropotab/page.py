# page.py - the Pi's pages as the tablet shows them: the same files, with the words that speak of a Raspberry Pi and a phone
# changed to a tablet's, and the tablet's own cards and sizes added (web/tab.css, web/tab.js). What another station has stays
# as it is: "its Pi answered" means the Pi at your home station, and a memo is for "any Tropo Pi".

import os
import re

from . import paths

# (what it says on the Pi, what it says here), by file: each must be there (tests/test_words.py), so that an update of Tropo
# Pi that says it another way is noticed. They go before the general rule (words()).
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
        ("The land from the air", "An overview from the air"),
        # The contour lines from further out than on the Pi, closer together there, and stronger than its brown on near black
        ("const contourEvery = r => r <= 8 ? 20 : r <= 16 ? 50 : r <= 32 ? 100 : r <= 64 ? 200 : 0;",
         "const contourEvery = r => r <= 8 ? 20 : r <= 16 ? 40 : r <= 64 ? 100 : r <= 128 ? 200 : r <= 256 ? 500 : 0;\n"
         "const contourLook = (r, c) => r > 8 ? [\"#8a5d2a\", r <= 16 ? 1 : 0.9, \"#cf8f45\", 1.4] : [c.contour, r <= 4 ? 1.1 : 1, c.index, r <= 4 ? 1.6 : 1.4];"),
        ("    ctx.strokeStyle = this.c.contour; ctx.lineWidth = (r <= 4 ? 1.1 : 0.9) * r; ctx.stroke(lines);\n"
         "    ctx.strokeStyle = this.c.index; ctx.lineWidth = (r <= 4 ? 1.6 : 1.3) * r; ctx.stroke(index);",
         "    const look = contourLook(r, this.c);\n"
         "    ctx.strokeStyle = look[0]; ctx.lineWidth = look[1] * r; ctx.stroke(lines);\n"
         "    ctx.strokeStyle = look[2]; ctx.lineWidth = look[3] * r; ctx.stroke(index);"),
        # What the quicker way of drawing it goes by as well (web/map-fast.js, web/map-worker.js)
        ("TropoMap.lib = { grid,", "TropoMap.lib = { BM, RES0, TILE, ZMAX, SEA_DETAIL, lineClass, contourEvery, contourLook, grid,"),
    ],
    "sea3d/index.html": [
        ("3D sea floor - Tropo Pi", "3D sea floor - Tropo Tab"),
        ('content="Tropo Pi"', 'content="Tropo Tab"'),
        # Drawn in this tablet's own way (web/sea3d-light.js)
        ('<script src="/3d/app.js"></script>', '<script src="/sea3d-reader.js"></script>\n<script src="/sea3d-light.js"></script>\n'
         '<script src="/3d/app.js"></script>'),
    ],
    "sea3d/reader.js": [
        ("  return { bytes, heights };", "  return { bytes, heights, even, leans };"),
    ],
    "sea3d/app.js": [
        ("The Pi isn't answering. Are you still on its Wi-Fi?", "Tropo Tab isn't answering"),
        ('["The Pi isn\'t answering", "Are you still on its Wi-Fi?"]', '["Tropo Tab isn\'t answering", "Is it still running?"]'),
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
        # It opens at Whitianga (until another place has been gone to: that is kept, as on the Pi)
        ("    sites = about.places || [];", '    sites = [["Whitianga", "Mercury Bay", 387600, 5926200, 15000, 0.35, 0.86],\n      '
         '...(about.places || []).filter(p => p[0] !== "Whitianga")];'),
    ],
    "pi_link.js": [
        ('name: "Tropo Pi"', 'name: "Tropo Tab"'),
    ],
}
SEVERAL = re.compile(r"\b(the|The|this|This) Pi\b(?!-)")
HEAD = '<link rel="stylesheet" href="/tab.css">\n<script src="/tab-head.js"></script>\n'
TAIL = '<script src="/tab.js"></script>\n<script src="/tides.js"></script>\n<script src="/sunmoon.js"></script>\n<script src="/tab-weather.js"></script>\n<script src="/tab-rain.js"></script>\n<script src="/tab-field.js"></script>\n<script src="/tab-wind.js"></script>\n<script src="/tab-sea.js"></script>\n<script src="/tab-today.js"></script>\n<script src="/tab-kestrel.js"></script>\n<script src="/tab-gps.js"></script>\n<script src="/tab-unit.js"></script>\n<script src="/tab-boards.js"></script>\n<script src="/tab-air.js"></script>\n<script src="/tab-own.js"></script>\n'


def words(text):
    """The general rule: "the Pi" is the tablet, "this Pi" this tablet"""
    return SEVERAL.sub(r"\1 tablet", text)


def said(name, text):
    """One of the Pi's files, by its name, in the tablet's words"""
    for was, now in SAYS.get(name, ()):
        text = text.replace(was, now)
    return words(text)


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
            if name == "panel.html":
                text = text.replace("</head>", HEAD + "</head>", 1).replace("</body>", TAIL + "</body>", 1)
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
