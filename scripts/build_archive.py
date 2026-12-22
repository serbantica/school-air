"""Builds data/archive/mornings.csv: one row per station and weekday morning.

Inputs (public, no key): hourly station readings from the EEA download service
(verified for 2023-2025, unverified for 2026), CAMS Europe air-quality forecasts
and weather forecasts from Open-Meteo. Needs requirements-train.txt.

EEA files do not state a time zone. They are read as UTC+1: correlating NO2 with
CAMS (UTC) peaks at that shift, and the rush hour then falls at 8-9 local time in
winter and summer alike.

Usage: python scripts/build_archive.py <work-dir>   (downloads are kept there)
"""
import glob
import json
import os
import sys
import urllib.parse
import urllib.request

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = json.load(open(os.path.join(ROOT, "spec", "settings.json"), encoding="utf-8"))
EEA = "https://eeadmz1-downloads-api-appservice.azurewebsites.net/ParquetFile/urls"
POL = {8: "no2", 5: "pm10", 6001: "pm2_5"}
YEARS = range(2023, 2027)
LAST = "2026-11-22"  # the EEA feed for Romania stops on 2026-11-23


def download(url, path, data=None):
    if not os.path.exists(path):
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"} if data else {})
        with urllib.request.urlopen(req, timeout=120) as r, open(path + ".part", "wb") as f:
            f.write(r.read())
        os.replace(path + ".part", path)
    return path


def fetch(work):
    codes = [s["code"] for s in S["stations"]]
    for dataset, a, b in ((2, 2020, 2026), (1, 2026, 2027)):
        d = os.path.join(work, f"eea{dataset}")
        os.makedirs(d, exist_ok=True)
        body = {"countries": ["RO"], "cities": [], "pollutants": ["NO2", "PM2.5", "PM10"], "dataset": dataset,
                "dateTimeStart": f"{a}-01-01T00:00:00Z", "dateTimeEnd": f"{b}-01-01T00:00:00Z",
                "aggregationType": "hour", "source": "API"}
        urls = download(EEA, os.path.join(work, f"urls{dataset}.csv"), json.dumps(body).encode())
        for u in open(urls, encoding="utf-8-sig").read().split():
            if any(c in u for c in codes):
                download(u, os.path.join(d, u.rsplit("/", 1)[1]))
    lat = ",".join(str(s["lat"]) for s in S["stations"])
    lon = ",".join(str(s["lon"]) for s in S["stations"])
    for y in YEARS:
        end = LAST if y == 2026 else f"{y}-12-31"
        q = {"latitude": lat, "longitude": lon, "hourly": "nitrogen_dioxide,pm2_5,pm10,ozone", "timezone": "GMT",
             "domains": "cams_europe", "start_date": f"{y}-01-01", "end_date": end}
        download("https://air-quality-api.open-meteo.com/v1/air-quality?" + urllib.parse.urlencode(q), os.path.join(work, f"cams{y}.json"))
        q = {"latitude": 44.43, "longitude": 26.10, "timezone": "GMT", "models": "icon_eu", "start_date": f"{y}-01-01", "end_date": end,
             "hourly": "temperature_2m,wind_speed_10m,precipitation,shortwave_radiation"}
        download("https://historical-forecast-api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(q), os.path.join(work, f"met{y}.json"))


def local(df, col):
    t = df[col].dt.tz_localize("UTC").dt.tz_convert(S["timezone"])
    df["day"] = t.dt.tz_localize(None).dt.normalize()
    df["h"] = t.dt.hour
    return df


def build(work):
    frames = []
    for dataset, a, b in ((2, "2023-01-01", "2026-01-01"), (1, "2026-01-01", "2027-01-01")):
        for f in glob.glob(os.path.join(work, f"eea{dataset}", "*.parquet")):
            d = pd.read_parquet(f)
            d = d[(d.Validity >= 1) & (d.AggType == "hour")]
            r = pd.DataFrame({"code": d.Samplingpoint.str[7:14], "pol": d.Pollutant.astype(int).map(POL),
                              "utc": d.Start - pd.Timedelta(hours=1), "v": d.Value.astype(float)})
            r = local(r, "utc")
            frames.append(r[(r.day >= a) & (r.day < b) & (r.day <= LAST)])
    o = pd.concat(frames).drop_duplicates(["code", "pol", "utc"])
    o = o[o.day.dt.weekday < 5]
    win, early = S["window_hours"], S["early_hours"]
    key = ["code", "day"]
    w = o[o.h.isin(win)]
    t = w.pivot_table(index=key, columns="pol", values="v", aggfunc="max").add_prefix("true_")
    t["n"] = w[w.pol == "no2"].groupby(key).v.size()
    t = t[t.n >= 3].drop(columns="n")
    n = o[o.pol == "no2"]
    t["read_no2_early"] = n[n.h.isin(early)].groupby(key).v.mean()
    t["read_no2_night"] = n[n.h.isin([3, 4])].groupby(key).v.mean()
    c = []
    for y in YEARS:
        for s, j in zip(S["stations"], json.load(open(os.path.join(work, f"cams{y}.json")))):
            x = pd.DataFrame(j["hourly"])
            x["code"] = s["code"]
            c.append(x)
    c = pd.concat(c)
    c["time"] = pd.to_datetime(c.time)
    c = local(c, "time")
    g = c[c.h.isin(win)].groupby(key)
    t["cams_no2"], t["cams_pm2_5"] = g.nitrogen_dioxide.max(), g.pm2_5.max()
    t["cams_pm10"], t["cams_o3"] = g.pm10.max(), g.ozone.mean()
    t["cams_no2_early"] = c[c.h.isin(early)].groupby(key).nitrogen_dioxide.mean()
    m = pd.concat([pd.DataFrame(json.load(open(os.path.join(work, f"met{y}.json")))["hourly"]) for y in YEARS])
    m["time"] = pd.to_datetime(m.time)
    m = local(m, "time")
    met = m[m.h.isin(win)].groupby("day").agg(wind=("wind_speed_10m", "mean"), temp=("temperature_2m", "mean"),
                                             rain=("precipitation", "sum"), sun=("shortwave_radiation", "mean"))
    t = t.reset_index().merge(met.reset_index(), on="day").sort_values(["day", "code"])
    t["day"] = t.day.dt.strftime("%Y-%m-%d")
    out = os.path.join(ROOT, "data", "archive", "mornings.csv")
    t.round(1).to_csv(out, index=False)
    print(len(t), "station-mornings ->", out)


if __name__ == "__main__":
    os.makedirs(sys.argv[1], exist_ok=True)
    fetch(sys.argv[1])
    build(sys.argv[1])
