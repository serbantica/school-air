"""The daily flow without the LLM: collector checks, forecaster, verifier.

Everything here is deterministic and uses the standard library only.
Settings live in spec/settings.json; no threshold is repeated in code.
"""
import csv
import datetime as dt
import json
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETTINGS = json.load(open(os.path.join(ROOT, "spec", "settings.json"), encoding="utf-8"))
STATIONS = {s["code"]: s for s in SETTINGS["stations"]}
POLLUTANTS = ("no2", "pm10", "pm2_5")
ORDER = ("fine", "no_sport", "indoors")


def load_model():
    return json.load(open(os.path.join(ROOT, "model", "forecaster.json"), encoding="utf-8"))


def load_mornings():
    """The archive: one dict per station and weekday morning, numbers as floats, gaps as None."""
    with open(os.path.join(ROOT, "data", "archive", "mornings.csv"), encoding="utf-8") as f:
        return [{k: (v if k in ("code", "day") else float(v) if v else None) for k, v in r.items()}
                for r in csv.DictReader(f)]


def measured_level(values):
    """Level of a morning from its highest hourly concentrations (missing pollutants are skipped)."""
    lv = SETTINGS["levels"]
    if any(values.get(p) is not None and values[p] >= lv["very_poor"][p] for p in POLLUTANTS):
        return "indoors"
    if any(values.get(p) is not None and values[p] >= lv["poor"][p] for p in POLLUTANTS):
        return "no_sport"
    return "fine"


def truth(row):
    return measured_level({p: row[f"true_{p}"] for p in POLLUTANTS})


def features(row, mode):
    """Model inputs for one station and morning. Returns None if an input is missing."""
    need = ["cams_no2", "cams_no2_early", "cams_pm2_5", "cams_o3", "wind", "temp", "rain", "sun"]
    if mode == "with_readings":
        need += ["read_no2_early", "read_no2_night"]
    if any(row.get(k) is None for k in need):
        return None
    day = dt.date.fromisoformat(row["day"])
    angle = 2 * math.pi * day.timetuple().tm_yday / 365
    log = lambda k: math.log1p(max(0.0, row[k]))
    f = {"log_cams_no2": log("cams_no2"), "log_cams_no2_early": log("cams_no2_early"), "log_cams_pm2_5": log("cams_pm2_5"),
         "cams_o3": row["cams_o3"], "log_wind": log("wind"), "temp": row["temp"], "log_sun": log("sun"),
         "wind_if_rain": log("wind") if row["rain"] > 0 else 0.0,
         "season_cos": math.cos(angle), "season_sin": math.sin(angle), "friday": float(day.weekday() == 4)}
    for code in STATIONS:
        f["is_" + code] = float(row["code"] == code)
    if mode == "with_readings":
        f["log_read_early"], f["log_read_night"] = log("read_no2_early"), log("read_no2_night")
    return f


def risk(row, model, mode):
    """Estimated chance that the morning reaches "poor" at this station, or None."""
    f = features(row, mode)
    if f is None:
        return None
    m = model[mode]
    z = m["intercept"] + sum(w * (f[k] - mean) / scale for k, (w, mean, scale) in m["weights"].items())
    return 1 / (1 + math.exp(-z))


def forecast_level(p, model, mode):
    if p is None:
        return "insufficient"
    m = model[mode]
    return "indoors" if p >= m["indoors_at"] else "no_sport" if p >= m["no_sport_at"] else "fine"


# --- Collector: freshness (criterion C5) -------------------------------------------------------

def freshness_problems(feeds, now):
    """Why the feeds cannot support a decision. An empty list means they can.

    Each feed: {name, fetched_at, kind: "measured"|"model", data_time, values: [...]}, times as aware
    datetimes. data_time is the time of the newest reading, or of the forecast run.
    """
    lim = SETTINGS["freshness_hours"]
    out = []
    for name, f in feeds.items():
        if not f or not f.get("values") or any(v is None for v in f["values"]):
            out.append(f"{name}: missing values")
            continue
        for label, t, hours in (("fetched", f.get("fetched_at"), lim["fetch"]),
                                ("data", f.get("data_time"), lim["measured"] if f["kind"] == "measured" else lim["forecast_run"])):
            if t is None:
                out.append(f"{name}: no {label} time")
            elif t > now + dt.timedelta(minutes=10):
                out.append(f"{name}: {label} time is in the future")
            elif now - t > dt.timedelta(hours=hours):
                out.append(f"{name}: {label} time older than {hours} h")
    return out


# --- Verifier: neighbouring stations ------------------------------------------------------------

def distance_km(a, b):
    kx = 111.32 * math.cos(math.radians((a["lat"] + b["lat"]) / 2))
    return math.hypot((a["lon"] - b["lon"]) * kx, (a["lat"] - b["lat"]) * 111.32)


def neighbours(code, n=3):
    return sorted((c for c in STATIONS if c != code), key=lambda c: distance_km(STATIONS[code], STATIONS[c]))[:n]


def suspect(value, neighbour_values):
    """Marks a reading far from every neighbour. It is a mark for the human, never a deletion:
    pollution next to a school can be local and real."""
    v = [x for x in neighbour_values if x is not None]
    return value is not None and len(v) >= 2 and (value > 3 * max(v) + 20 or value < min(v) / 3 - 5)
