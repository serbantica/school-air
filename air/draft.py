"""Drafts of the morning alert.

A draft is structured, so the auditor can check it without reading prose:
  code, day, level, evidence: [figure...], contrary: [key...], text
A figure is {station, pollutant, value, unit, time, source, kind}; kind is
"measured" or "model" (criterion C4).

stand_in() is a rule-based stand-in for the drafting agent. The LLM agent that
chooses its own evidence and remembers approvals replaces it in a later step.
"""
from air import core


def situation(row, by_code, model, mode):
    """What is known before 7:00 about one station and morning, and what speaks against the forecast."""
    p = core.risk(row, model, mode)
    level = core.forecast_level(p, model, mode)
    cut = model[mode]["no_sport_at"]
    contrary = []
    if level != "insufficient":
        alerting = level != "fine"
        if abs(p - cut) < 0.08:
            contrary.append("close_to_cutoff")
        if (row["cams_no2"] >= 40) != alerting:
            contrary.append("raw_model_disagrees")
        read = row.get("read_no2_early")
        if read is not None and (read >= 40) != alerting:
            contrary.append("station_reading_disagrees")
        for c in core.neighbours(row["code"]):
            v = (by_code.get(c) or {}).get("read_no2_early")
            if v is not None and (v >= 40) != alerting:
                contrary.append(f"neighbour_disagrees:{c}")
    return {"code": row["code"], "day": row["day"], "risk": p, "level": level, "contrary": contrary}


def stand_in(sit, rnd, omit=0.0):
    """Writes a draft; each contrary item is left out with probability `omit`."""
    shown = [c for c in sit["contrary"] if rnd.random() >= omit]
    return {"code": sit["code"], "day": sit["day"], "level": sit["level"], "contrary": shown,
            "text": core.SETTINGS["decisions"][sit["level"]] + "."}
