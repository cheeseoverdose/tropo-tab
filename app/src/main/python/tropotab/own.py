# own.py - the tablet's own pages, where Tropo has it to itself (Owner.java; Tropo OS): its Wi-Fi, screen, sound, clock and
# power, for web/tab-own.js. Only the app's own window gets them: who has the panel open on another device has the radio, not
# the tablet.

from flask import abort, request

from . import droid

# The time zones its Clock page offers, New Zealand's own first. Any other is a matter for Android's settings
ZONES = [("Pacific/Auckland", "New Zealand"), ("Pacific/Chatham", "Chatham Islands"), ("Australia/Sydney", "Sydney, Melbourne, Hobart"),
         ("Australia/Brisbane", "Brisbane"), ("Australia/Adelaide", "Adelaide"), ("Australia/Darwin", "Darwin"),
         ("Australia/Perth", "Perth"), ("Pacific/Fiji", "Fiji"), ("Pacific/Tongatapu", "Tonga"), ("Pacific/Apia", "Samoa"),
         ("Pacific/Noumea", "New Caledonia"), ("Pacific/Efate", "Vanuatu"), ("Pacific/Rarotonga", "Cook Islands"),
         ("Pacific/Honolulu", "Hawaii"), ("Etc/UTC", "UTC")]
POWER = ("restart", "off", "again")


def view(look=False):
    v = droid.controls()
    zones = [list(z) for z in ZONES]
    if v.get("zone") not in dict(ZONES):
        zones.append([v.get("zone"), v.get("zone_name") or v.get("zone")])
    return {"wifi": droid.wifi(look), "zones": zones, "controls": v}


def told(j):
    """What the page asks for, done: one thing at a time"""
    if "set" in j:
        for k, v in dict(j["set"]).items():
            droid.control(str(k), "true" if v is True else "false" if v is False else str(v))
    elif "wifi" in j:
        droid.wifi_power(bool(j["wifi"]))
    elif "join" in j:
        name, password = str(j["join"]["name"]), j["join"].get("password")
        droid.wifi_join(name, None if password is None else str(password))
    elif "forget" in j:
        droid.wifi_forget(str(j["forget"]))
    elif j.get("power") in POWER:
        droid.power(j["power"])
    elif j.get("give_back") is True:
        droid.give_back()
    else:
        raise ValueError("Not something the tablet does")


def routes(app, ok, door):
    def mine():
        if door.known() != "app":
            abort(403)

    @app.route("/api/tab/own")
    def api_tab_own():
        mine()
        return ok(**view(request.args.get("look") == "1"))

    @app.route("/api/tab/own", methods=["POST"])
    def api_tab_own_do():
        mine()
        j = request.get_json(force=True) or {}
        try:
            told(j)
        except (OSError, KeyError, TypeError) as e:
            raise ValueError(str(e))
        if j.get("power") or j.get("give_back"):        # (there may soon be nobody to look)
            return ok()
        return ok(**view())
