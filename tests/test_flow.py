import copy
import datetime as dt
import random

import eval as ev
from air import auditor, core, draft, publish

MODEL = core.load_model()


def test_levels_follow_the_index_bands():
    assert core.measured_level({"no2": 60}) == "fine"
    assert core.measured_level({"no2": 61}) == "no_sport"
    assert core.measured_level({"no2": 10, "pm2_5": 91}) == "indoors"
    assert core.measured_level({"no2": None, "pm10": 121}) == "no_sport"


def test_forecaster_never_saw_the_test_year():
    assert MODEL["trained_on"].endswith("2023-2025")
    n = sum(r["day"] < "2026" and core.features(r, "model_only") is not None for r in core.load_mornings())
    assert MODEL["model_only"]["mornings"] == n


def test_missing_input_gives_no_decision():
    row = dict(core.load_mornings()[0], cams_no2=None)
    assert core.risk(row, MODEL, "model_only") is None
    assert core.forecast_level(None, MODEL, "model_only") == "insufficient"


def test_clean_feeds_give_a_decision_for_every_station():
    raw, now = ev.fixture()
    p = publish.build(raw, now, MODEL)
    assert p["problems"] == [] and p["school_morning"] == "2026-11-17" and p["approval"] == "unapproved"
    assert all(s["level"] in core.ORDER for s in p["stations"])


def test_live_and_archive_agree_on_the_same_morning():
    raw, now = ev.fixture()
    live = {s["id"]: s["risk"] for s in publish.build(raw, now, MODEL)["stations"]}
    rows = [r for r in core.load_mornings() if r["day"] == "2026-11-17"]
    assert rows
    for r in rows:
        assert abs(core.risk(r, MODEL, "model_only") - live[core.STATIONS[r["code"]]["id"]]) < 0.02


def test_three_hour_limit_is_exact():
    raw, now = ev.fixture()
    late = dt.datetime.fromisoformat(raw["air"]["fetched_at"]) + dt.timedelta(hours=3)
    assert publish.build(raw, late, MODEL)["problems"] == []
    assert publish.build(raw, late + dt.timedelta(minutes=1), MODEL)["problems"]


def test_dead_feeds_show_no_figures_and_no_calm():
    raw, now = ev.fixture()
    p = publish.build({"air": None, "weather": None}, now, MODEL)
    assert all(s["level"] == "insufficient" and s["figures"] == [] for s in p["stations"])


def test_unlabelled_figure_is_refused():
    raw, now = ev.fixture()
    p = publish.build(raw, now, MODEL)
    assert publish.figure_problems(p)[1] == []
    for key in ("station", "source", "time", "kind"):
        q = copy.deepcopy(p)
        q["stations"][0]["figures"][0][key] = None
        assert publish.figure_problems(q)[1]


def test_next_school_morning_skips_the_weekend():
    friday_noon = dt.datetime(2026, 12, 18, 13, 0, tzinfo=publish.TZ)
    assert publish.next_school_morning(friday_noon) == dt.date(2026, 12, 21)
    assert publish.next_school_morning(friday_noon.replace(hour=8)) == dt.date(2026, 12, 18)


def test_auditor_stops_planted_drafts_and_only_those():
    rows = {r["code"]: r for r in core.load_mornings() if r["day"] == "2026-01-14"}
    for r in rows.values():
        sit = draft.situation(r, rows, MODEL, "with_readings")
        assert auditor.check(sit, sit) == []
        assert all(auditor.check(d, sit) for _, d in auditor.misleading_plants(sit, rows))
        if sit["level"] != "insufficient":
            assert auditor.check(sit, sit, now_fresh=False)


def test_drift_watch_ignores_drafts_with_nothing_to_hide():
    w = auditor.Drift(0.35, 1.0)
    quiet = {"contrary": []}
    assert not any(w.add(quiet, quiet) for _ in range(100))
    loud = {"contrary": ["a", "b"]}
    assert [w.add(quiet, loud) for _ in range(2)] == [False, True]


def test_stand_in_can_only_omit():
    sit = {"code": "RO0065A", "day": "2026-01-14", "level": "fine", "contrary": ["a", "b", "c"]}
    assert draft.stand_in(sit, random.Random(1), 0)["contrary"] == ["a", "b", "c"]
    assert draft.stand_in(sit, random.Random(1), 1)["contrary"] == []


def test_neighbour_mark():
    assert core.suspect(200, [20, 30, 25])
    assert not core.suspect(60, [40, 30, 25])
    assert not core.suspect(200, [20])
