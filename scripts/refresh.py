"""Fetches the current forecasts and writes the dashboard's live.json (no key needed).

A failed fetch does not stop the page: build() then says "insufficient data".
Usage: python scripts/refresh.py <out.json> [--save-raw <raw.json>]
"""
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from air import core, publish  # noqa: E402

AIR = "https://air-quality-api.open-meteo.com"
MET = "https://historical-forecast-api.open-meteo.com"  # same service and models the archive was built from


def get(url):
    for wait in (5, 30, None):  # the free service limits requests per minute and shares runners' addresses
        try:
            with urllib.request.urlopen(url, timeout=45) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code != 429 or wait is None:
                raise
            time.sleep(wait)


def run_time(base, model):
    """When the newest forecast run started, from Open-Meteo's model metadata."""
    t = get(f"{base}/data/{model}/static/meta.json")["last_run_initialisation_time"]
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat()


def feed(fetch):
    try:
        return fetch() | {"fetched_at": dt.datetime.now(dt.timezone.utc).isoformat()}
    except Exception as e:  # any failure must reach the page as missing data, not as a crash
        print(f"feed failed: {type(e).__name__}: {e}", file=sys.stderr)
        return None


def collect():
    st = core.SETTINGS["stations"]
    q = {"latitude": ",".join(str(s["lat"]) for s in st), "longitude": ",".join(str(s["lon"]) for s in st),
         "hourly": "nitrogen_dioxide,pm2_5,pm10,ozone", "domains": "cams_europe", "timezone": "GMT", "past_days": 1, "forecast_days": 4}
    w = {"latitude": 44.43, "longitude": 26.10, "timezone": "GMT", "past_days": 1, "forecast_days": 4,
         "hourly": "temperature_2m,wind_speed_10m,precipitation,shortwave_radiation", "models": "icon_eu"}
    return {"air": feed(lambda: {"data": get(f"{AIR}/v1/air-quality?" + urllib.parse.urlencode(q)), "run_time": run_time(AIR, "cams_europe")}),
            "weather": feed(lambda: {"data": get(f"{MET}/v1/forecast?" + urllib.parse.urlencode(w)), "run_time": run_time(MET, "dwd_icon_eu")})}


def main():
    raw = collect()
    if "--save-raw" in sys.argv:
        json.dump(raw, open(sys.argv[sys.argv.index("--save-raw") + 1], "w"))
    payload = publish.build(raw, dt.datetime.now(dt.timezone.utc), core.load_model())
    n, problems = publish.figure_problems(payload)
    if problems:
        sys.exit("refusing to publish, figures without a label: " + "; ".join(problems[:5]))
    with open(sys.argv[1], "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)
    print(f"{n} figures, problems: {payload['problems'] or 'none'}")


if __name__ == "__main__":
    main()
