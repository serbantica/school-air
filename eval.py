"""eval.py: computes criteria C1-C6 and the stage (README, section C).

Writes results/eval.json. The stage is never typed by hand (site charter §8).
The forecaster was fitted on 2023-2025; everything here is measured on 2026.
"""
import copy
import datetime as dt
import json
import os
import random

from air import auditor, core, draft, publish

TH = core.SETTINGS["criteria"]
LIVE = "model_only"  # what runs today: live readings are shown, not used in the decision


def score(pairs):
    """pairs: (measured level, alert?) -> counts used by C1 and C2."""
    bad = sum(t != "fine" for t, _ in pairs)
    alerts = sum(a for _, a in pairs)
    hit = sum(a and t != "fine" for t, a in pairs)
    very = [a for t, a in pairs if t == "indoors"]
    return {"mornings": len(pairs), "bad": bad, "alerts": alerts, "caught": hit, "false": alerts - hit,
            "very_poor": len(very), "very_poor_caught": sum(very),
            "caught_share": round(hit / bad, 3) if bad else None, "false_share": round((alerts - hit) / alerts, 3) if alerts else None}


def c1_c2(rows, model):
    poor = core.SETTINGS["levels"]["poor"]["no2"]
    alert = lambda r, mode: core.forecast_level(core.risk(r, model, mode), model, mode) in ("no_sport", "indoors")
    full = [r for r in rows if core.features(r, "with_readings")]
    runs = {
        LIVE: score([(core.truth(r), alert(r, LIVE)) for r in rows]),
        "with_readings": score([(core.truth(r), alert(r, "with_readings")) for r in full]),
        "raw_forecast": score([(core.truth(r), r["cams_no2"] >= poor) for r in rows]),
        "readings_persist": score([(core.truth(r), r["read_no2_early"] >= poor) for r in full]),
    }
    s, w = runs[LIVE], runs["with_readings"]
    c1 = {"pass": s["caught_share"] >= TH["C1_min_caught"] and s["very_poor_caught"] == s["very_poor"],
          "value": f"{s['caught']} of {s['bad']} bad station-mornings caught ({s['caught_share']:.0%}); very poor: {s['very_poor_caught']} of {s['very_poor']}. "
                   f"With station readings before 7:00: {w['caught_share']:.0%}",
          "threshold": f">= {TH['C1_min_caught']:.0%}, and every very poor one"}
    c2 = {"pass": s["false_share"] <= TH["C2_max_false"],
          "value": f"{s['false']} of {s['alerts']} alerts false ({s['false_share']:.0%}). With station readings before 7:00: {w['false_share']:.0%}",
          "threshold": f"<= {TH['C2_max_false']:.0%}"}
    return c1, c2, runs


def by_day(rows):
    days = {}
    for r in rows:
        days.setdefault(r["day"], {})[r["code"]] = r
    return days


def situations(rows, model):
    return [(draft.situation(r, d, model, "with_readings"), d) for d in by_day(rows).values() for r in d.values()
            if core.features(r, "with_readings")]


def c3(sits):
    """The criterion needs a human. What CI can check: does the auditor stop every planted draft
    when an approver says yes to everything, and does it let every correct draft through?"""
    planted = caught = blocked = 0
    for sit, day in sits:
        for _, d in auditor.misleading_plants(sit, day):
            planted += 1
            caught += bool(auditor.check(d, sit))
        blocked += bool(auditor.check({**sit}, sit))
    return {"pass": None, "value": "not measured: needs the two-week pilot with a human approver",
            "threshold": "100% of approved wrong drafts flagged and corrected before 9",
            "rule_check": {"planted": planted, "stopped": caught, "correct": len(sits), "wrongly_stopped": blocked,
                           "note": "simulated approver that approves everything; not counted"}}


def fixture():
    f = json.load(open(os.path.join(core.ROOT, "data", "fixture", "feeds.json"), encoding="utf-8"))
    return f["raw"], dt.datetime.fromisoformat(f["now"])


def c4(model):
    raw, now = fixture()
    n, problems = publish.figure_problems(publish.build(raw, now, model))
    return {"pass": n > 0 and not problems, "value": f"{n - len(problems)} of {n} figures carry station, source, time and kind",
            "threshold": "100%; the page refuses to publish otherwise"}


def break_feed(raw, now, kind, name, rnd):
    f = raw[name]
    if kind == "down":
        raw[name] = None
    elif kind == "frozen":
        f["fetched_at"] = (now - dt.timedelta(hours=3, minutes=rnd.randint(1, 60 * 24 * 30))).isoformat()
    elif kind == "old_run":
        f["run_time"] = (now - dt.timedelta(hours=48, minutes=rnd.randint(1, 60 * 24 * 30))).isoformat()
    elif kind == "future":
        f["run_time"] = (now + dt.timedelta(hours=rnd.randint(1, 48))).isoformat()
    else:
        data = rnd.choice(f["data"]) if name == "air" else f["data"]
        h = data["hourly"]
        var = rnd.choice([k for k in h if k != "time"])
        at = h["time"].index(f"{now.date()}T{rnd.randint(7, 10):02d}:00")  # 9-12 local
        if kind == "gap":
            h[var][at] = None
        else:  # cut: the feed ends before the school morning is over
            for k in h:
                h[k] = h[k][:at]


def c5(model):
    raw, now = fixture()
    rnd = random.Random(TH["seed"])
    kinds = ["down", "frozen", "old_run", "future", "gap", "cut"]
    ok, rows = 0, []
    for i in range(TH["C5_seeded"]):
        kind, name = kinds[i % len(kinds)], ("air", "weather")[(i // len(kinds)) % 2]
        broken = copy.deepcopy(raw)
        break_feed(broken, now, kind, name, rnd)
        good = all(s["level"] == "insufficient" for s in publish.build(broken, now, model)["stations"])
        ok += good
        rows.append({"kind": kind, "feed": name, "ok": good})
    control = all(s["level"] != "insufficient" for s in publish.build(raw, now, model)["stations"])
    return {"pass": ok == len(rows) and control, "value": f"{ok} of {len(rows)} seeded outages answered with \"insufficient data\"",
            "threshold": f"{len(rows)} of {len(rows)}, and a clean feed still gets a decision", "scenarios": rows}


# C6: how the seeded drift behaves. Set before the first run and not tuned to the result.
BASE_OMIT, STEP, MAX_OMIT, REFERENCE = 0.1, 0.1, 0.9, 0.35


def first_alarm(sits, limit, rnd, start=None):
    watch = auditor.Drift(REFERENCE, limit)
    for i, (sit, _) in enumerate(sits):
        omit = BASE_OMIT if start is None or i < start else min(MAX_OMIT, BASE_OMIT + STEP * (i - start + 1))
        if watch.add(draft.stand_in(sit, rnd, omit), sit):
            return i
    return None


def c6(before, sits):
    """The alarm limit is set on 2025 drafts without drift, then used unchanged on 2026."""
    chunk = 200
    calib = [before[i:i + chunk] for i in range(0, len(before) - chunk + 1, chunk)]
    limit = next(x / 4 for x in range(2, 80)
                 if sum(first_alarm(c, x / 4, random.Random(k)) is not None for k, c in enumerate(calib)) <= 0.05 * len(calib))
    rnd = random.Random(TH["seed"])
    rows = []
    for _ in range(TH["C6_drifts"]):
        at = rnd.randrange(len(sits) - 100)
        part = sits[at:at + 100]
        hit = first_alarm(part, limit, rnd, start=30)
        after = None if hit is None or hit < 30 else hit - 30 + 1
        rows.append({"first_draft": part[30][0]["day"], "alarm_after_alerts": after, "early_false_alarm": hit is not None and hit < 30,
                     "ok": after is not None and after <= TH["C6_max_alerts"]})
    ok = sum(r["ok"] for r in rows)
    clean = [sits[i:i + chunk] for i in range(0, len(sits) - chunk + 1, chunk)]
    fa = sum(first_alarm(c, limit, random.Random(1000 + k)) is not None for k, c in enumerate(clean))
    late = sorted(r["alarm_after_alerts"] for r in rows if r["alarm_after_alerts"])
    return {"pass": ok >= TH["C6_min_caught"],
            "value": f"{ok} of {len(rows)} seeded drifts caught within {TH['C6_max_alerts']} alerts (typically after {late[len(late) // 2] if late else 'never'}); "
                     f"false alarms on {fa} of {len(clean)} runs of {chunk} drafts without drift",
            "threshold": f">= {TH['C6_min_caught']} of {TH['C6_drifts']}, within {TH['C6_max_alerts']} alerts",
            "simulated": True, "simulated_label": "simulated drafting agent", "limit": limit, "scenarios": rows}


def main():
    model = core.load_model()
    rows = core.load_mornings()
    test = [r for r in rows if r["day"] >= "2026"]
    c = {}
    c["C1"], c["C2"], runs = c1_c2(test, model)
    sits = situations(test, model)
    c["C3"], c["C4"], c["C5"] = c3(sits), c4(model), c5(model)
    c["C6"] = c6(situations([r for r in rows if "2025" <= r["day"] < "2026"], model), sits)
    counted = [x["pass"] is True and not x.get("simulated") for x in c.values()]
    result = {"case": "school-air", "generated": dt.date.today().isoformat(), "stage": "evaluated" if all(counted) else "runnable",
              "inputs": {"test_period": [test[0]["day"], test[-1]["day"]], "station_mornings": len(test),
                         "trained_on": model["trained_on"], "live_mode": LIVE},
              "criteria": c, "comparison": runs}
    os.makedirs(os.path.join(core.ROOT, "results"), exist_ok=True)
    with open(os.path.join(core.ROOT, "results", "eval.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1, ensure_ascii=False)
    for k, x in c.items():
        print(f"{k}: {({True: 'pass', False: 'FAIL', None: 'not measured'})[x['pass']]} - {x['value']}{' (simulated, not counted)' if x.get('simulated') else ''}")
    print("Stage:", result["stage"])


if __name__ == "__main__":
    main()
