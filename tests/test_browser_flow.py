"""dashboard/flow.js recomputes the draft in the reader's browser. It must never disagree with
air/publish.py, on good feeds or on the seeded outages of criterion C5."""
import copy
import datetime as dt
import json
import os
import random
import subprocess

import eval as ev
from air import core, publish

MODEL = core.load_model()
RUN_JS = """
require(process.argv[1]);
const x = JSON.parse(require("fs").readFileSync(0, "utf8"));
console.log(JSON.stringify(x.cases.map((c) => SchoolAir.build(c.raw, Date.parse(c.now), x.model, x.settings))));
"""


def shifted(raw, now, delta):
    """The same feeds, moved in time, to reach other weekdays, seasons and clock changes."""
    raw = copy.deepcopy(raw)
    move = lambda t: (dt.datetime.fromisoformat(t) + delta).isoformat()
    for f in raw.values():
        f["fetched_at"], f["run_time"] = move(f["fetched_at"]), move(f["run_time"])
        for d in f["data"] if isinstance(f["data"], list) else [f["data"]]:
            d["hourly"]["time"] = [move(t)[:16] for t in d["hourly"]["time"]]
    return raw, now + delta


def cases():
    raw, now = ev.fixture()
    out = [(raw, now), ({"air": None, "weather": None}, now)]
    for minutes in (179, 178, 177, 181, 300, 480):  # around the 3-hour limit, and after the window closes
        out.append((raw, now + dt.timedelta(minutes=minutes)))
    for days in (*range(1, 8), 45, 131, 132, 133, 200, 341, 342, 343):
        out.append(shifted(raw, now, dt.timedelta(days=days)))
    kinds, rnd = ["down", "frozen", "old_run", "future", "gap", "cut"], random.Random(core.SETTINGS["criteria"]["seed"])
    for kind in kinds:
        for name in ("air", "weather"):
            broken = copy.deepcopy(raw)
            ev.break_feed(broken, now, kind, name, rnd)
            out.append((broken, now))
    dirty = copy.deepcopy(raw)  # a polluted, windless morning, so that every level is compared
    for i, d in enumerate(dirty["air"]["data"]):
        for k in ("nitrogen_dioxide", "pm2_5"):
            d["hourly"][k] = [None if v is None else v * (1 + i) for v in d["hourly"][k]]
    out.append((dirty, now))
    return out


def test_browser_and_python_give_the_same_page(monkeypatch):
    monkeypatch.setattr(publish, "round", lambda v, _: v, raising=False)  # compare the full risk, not two decimals
    cs = cases()
    js = subprocess.run(["node", "-e", RUN_JS, os.path.join(core.ROOT, "dashboard", "flow.js")], check=True, capture_output=True, text=True,
                        input=json.dumps({"model": MODEL, "settings": core.SETTINGS, "cases": [{"raw": r, "now": n.isoformat()} for r, n in cs]}))
    seen = set()
    for (raw, now), b in zip(cs, json.loads(js.stdout), strict=True):
        a = publish.build(raw, now, MODEL)
        for k in ("school_morning", "window", "stale_after_hours", "mode", "approval", "problems"):
            assert a[k] == b[k], (now, k)
        assert publish.figure_problems(b)[1] == []
        for x, y in zip(a["stations"], b["stations"], strict=True):
            seen.add(x["level"])
            assert (x["id"], x["level"], x["decision"]) == (y["id"], y["level"], y["decision"]), now
            assert (x["risk"] is None) == (y["risk"] is None)
            assert x["risk"] is None or abs(x["risk"] - y["risk"]) < 1e-9
            at = lambda f: {**f, "time": dt.datetime.fromisoformat(f["time"])}
            assert [at(f) for f in x["figures"]] == [at(f) for f in y["figures"]]
    assert seen == {"fine", "no_sport", "indoors", "insufficient"}
