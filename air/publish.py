"""Turns raw feeds into the payload the dashboard shows.

Fail-closed: if the feeds are missing, stale or implausibly dated, every station's
decision is "insufficient" (criterion C5). Every figure carries its station, source,
time and kind (criterion C4); figure_problems() is also the gate refresh.py uses.
"""
import datetime as dt
from zoneinfo import ZoneInfo

from air import core

TZ = ZoneInfo(core.SETTINGS["timezone"])
SOURCE_CAMS = "CAMS Europe via Open-Meteo"
UNITS = "µg/m³"


def next_school_morning(now):
    """Today until 13:00 local time, then the next weekday."""
    t = now.astimezone(TZ)
    day = t.date() if t.hour <= max(core.SETTINGS["window_hours"]) else t.date() + dt.timedelta(days=1)
    while day.weekday() >= 5:
        day += dt.timedelta(days=1)
    return day


def figure(station, pollutant, value, time, source, kind):
    return {"station": station, "pollutant": pollutant, "value": value, "unit": UNITS, "time": time, "source": source, "kind": kind}


def figure_problems(payload):
    out, n = [], 0
    for s in payload["stations"]:
        for f in s["figures"]:
            n += 1
            for k in ("station", "source", "time", "unit"):
                if not f.get(k):
                    out.append(f"{s['id']} {f.get('pollutant')}: no {k}")
            if f.get("kind") not in ("measured", "model"):
                out.append(f"{s['id']} {f.get('pollutant')}: kind is {f.get('kind')!r}")
            if not isinstance(f.get("value"), (int, float)):
                out.append(f"{s['id']} {f.get('pollutant')}: no value")
    return n, out


def _series(raw, name):
    """Hourly values keyed by local (date, hour)."""
    h = raw["hourly"]
    keys = [dt.datetime.fromisoformat(t).replace(tzinfo=dt.timezone.utc).astimezone(TZ) for t in h["time"]]
    return {(k.date(), k.hour): v for k, v in zip(keys, h[name])}


def build(raw, now, model):
    """raw: {"air": {fetched_at, run_time, data: [per station]}, "weather": {...}}; times ISO, UTC."""
    s = core.SETTINGS
    day, win, early = next_school_morning(now), s["window_hours"], s["early_hours"]
    here = now.astimezone(TZ)
    parse = lambda t: dt.datetime.fromisoformat(t) if t else None
    feeds, rows, current = {"air quality forecast": None, "weather forecast": None}, {}, {}
    try:
        w = raw["weather"]
        met = {k: _series(w["data"], k) for k in ("temperature_2m", "wind_speed_10m", "precipitation", "shortwave_radiation")}
        mv = {k: [m.get((day, h)) for h in win] for k, m in met.items()}
        feeds["weather forecast"] = {"kind": "model", "fetched_at": parse(w["fetched_at"]), "data_time": parse(w["run_time"]),
                                     "values": [v for x in mv.values() for v in x]}
    except (KeyError, TypeError, ValueError):
        mv = None
    try:
        a = raw["air"]
        values = []
        for st, data in zip(s["stations"], a["data"], strict=True):
            q = {k: _series(data, k) for k in ("nitrogen_dioxide", "pm2_5", "pm10", "ozone")}
            get = lambda k, hours: [q[k].get((day, h)) for h in hours]
            block = {k: get(k, win) for k in q} | {"early": get("nitrogen_dioxide", early)}
            values += [v for x in block.values() for v in x]
            current[st["code"]] = {p: q[k].get((here.date(), here.hour)) for p, k in (("no2", "nitrogen_dioxide"), ("pm2_5", "pm2_5"), ("pm10", "pm10"))}
            rows[st["code"]] = block
        feeds["air quality forecast"] = {"kind": "model", "fetched_at": parse(a["fetched_at"]), "data_time": parse(a["run_time"]), "values": values}
    except (KeyError, TypeError, ValueError):
        rows = {}
    problems = core.freshness_problems(feeds, now)
    mean = lambda x: sum(x) / len(x)
    hour = here.replace(minute=0, second=0, microsecond=0).isoformat()
    stations = []
    for st in s["stations"]:
        level, p, figs = "insufficient", None, []
        if not problems:
            b = rows[st["code"]]
            row = {"code": st["code"], "day": day.isoformat(), "cams_no2": max(b["nitrogen_dioxide"]), "cams_no2_early": mean(b["early"]),
                   "cams_pm2_5": max(b["pm2_5"]), "cams_o3": mean(b["ozone"]), "wind": mean(mv["wind_speed_10m"]),
                   "temp": mean(mv["temperature_2m"]), "rain": sum(mv["precipitation"]), "sun": mean(mv["shortwave_radiation"])}
            p = core.risk(row, model, "model_only")
            level = core.forecast_level(p, model, "model_only")
            figs = [figure(st["id"], k, v, hour, SOURCE_CAMS, "model") for k, v in current[st["code"]].items() if v is not None]
        stations.append({"id": st["id"], "area": st["area"], "lat": st["lat"], "lon": st["lon"], "level": level,
                         "decision": s["decisions"][level], "risk": None if p is None else round(p, 2), "figures": figs})
    return {"generated_at": now.isoformat(), "school_morning": day.isoformat(), "window": [min(win), max(win) + 1],
            "stale_after_hours": s["freshness_hours"]["fetch"], "mode": "model_only", "approval": "unapproved",
            "problems": problems, "stations": stations}
