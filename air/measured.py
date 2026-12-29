"""Official station readings: the ministry's RNMCA API, reduced to what the page shows.

parse() is pure and tested. Only the newest valid hourly value per station and pollutant is kept.
The API stamps an hourly average with the END of its hour, in UTC, and serves names in Romanian.
"""
import datetime as dt

from air import core, publish

SOURCE = "RNMCA, calitateaer.ro"
NAMES = {"NO2": "no2", "PM 2.5": "pm2_5", "PM 10": "pm10"}  # their parameter name -> ours
HOURLY = "Valori orare"  # "Media mobila orara" is a moving average, not a reading
STATES = {"Bruta": "raw", "Validata": "validated", "Certificata": "certified"}


def parse(locations):
    """locations: the API's locationsData. Returns stations in the shape of live.json, for our stations only."""
    ours = {s["id"]: {} for s in core.SETTINGS["stations"]}
    for loc in locations:
        newest = ours.get(loc.get("locationCode"))
        if newest is None:
            continue
        for at in loc.get("locationDataForTimestamps") or []:
            t = dt.datetime.fromisoformat(at["dateTime"].replace("Z", "+00:00"))
            for m in at.get("measurementValuesData") or []:
                p = NAMES.get(m.get("parameter"))
                if (p is None or m.get("measurementValueName") != HOURLY or m.get("measurementUnit") != publish.UNITS
                        or not m.get("valid") or m.get("usedValue") is None):
                    continue
                if p not in newest or t > newest[p][0]:
                    newest[p] = (t, m["usedValue"], m.get("qaqcState"))
    return [{"id": sid, "figures": [publish.figure(sid, p, round(newest[p][1], 1), newest[p][0].isoformat(), SOURCE, "measured")
                                    | {"state": STATES.get(newest[p][2], newest[p][2])}
                                    for p in NAMES.values() if p in newest]}
            for sid, newest in ours.items()]
