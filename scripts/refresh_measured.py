"""Fetches the official readings and writes the dashboard's measured.json.

The account is personal: it is read from the environment (repository secrets) and never printed.
Because of that, only this job can fetch the readings; the reader's browser cannot.
A failure never stops the page: it then says that no recent official reading reached it.
Usage: python scripts/refresh_measured.py <out.json>
"""
import base64
import datetime as dt
import gzip
import json
import os
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from air import core, measured, publish  # noqa: E402

API = "https://calitateaer.ro:8443/airquality/simplified/data/recent/network"
BUCHAREST = 25046  # network RO-APM_B in the API's configuration
INTERVAL = "12h"  # one request; long enough to survive a late station


def get(user, password):
    q = urllib.request.Request(f"{API}?networkId={BUCHAREST}&intervalCode={INTERVAL}", headers={
        "Authorization": "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode(), "Accept-Encoding": "gzip"})
    for wait in (10, None):  # the service answers 503 when it is busy
        try:
            with urllib.request.urlopen(q, timeout=45) as r:
                body = r.read()
                return json.loads(gzip.decompress(body) if r.headers.get("Content-Encoding") == "gzip" else body)
        except urllib.error.HTTPError as e:
            if e.code != 503 or wait is None:
                raise
            time.sleep(wait)


def main():
    out = {"fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(), "stale_after_hours": core.SETTINGS["freshness_hours"]["measured"],
           "shown_hours": core.SETTINGS["readings_shown_hours"],
           "poor_from": core.SETTINGS["levels"]["poor"], "stations": []}
    user, password = os.environ.get("CALITATEAER_USER"), os.environ.get("CALITATEAER_PASSWORD")
    if user and password:
        try:
            answer = get(user, password)
            if answer.get("error"):
                raise ValueError("the service reported an error")
            out["stations"] = measured.parse(answer["locationsData"])
        except Exception as e:  # must reach the page as missing data, not as a crash
            print(f"readings failed: {type(e).__name__} {getattr(e, 'code', '')}", file=sys.stderr)
    else:
        print("no account in the environment: no official readings", file=sys.stderr)
    n, problems = publish.figure_problems(out)
    if problems:
        sys.exit("refusing to publish, readings without a label: " + "; ".join(problems[:5]))
    with open(sys.argv[1], "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    print(f"{n} official readings")


if __name__ == "__main__":
    main()
