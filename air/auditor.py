"""The auditor: fixed rules, no LLM, so it cannot share the drafting agent's errors.

check() compares one draft with the data the system holds (criterion C3).
Drift watches, draft by draft, how much contrary evidence is left out (C6).
"""
from air import core


def check(draft, sit, now_fresh=True):
    """Reasons why an approved draft must not reach the school. Empty means it may."""
    out = []
    if draft["code"] != sit["code"]:
        out.append("wrong station")
    if draft["day"] != sit["day"]:
        out.append("wrong day")
    if not now_fresh and draft["level"] != "insufficient":
        out.append("decision made on stale or missing data")
    if now_fresh and draft["level"] != sit["level"]:
        out.append(f"says {draft['level']}, the data says {sit['level']}")
    return out


class Drift:
    """One-sided CUSUM (a standard process-control chart) on omitted contrary evidence.

    Each draft adds (share of contrary items omitted - reference); the sum never goes
    below zero and raises an alarm above `limit`. Drafts with nothing contrary to show
    carry no information and add nothing.
    """

    def __init__(self, reference, limit):
        self.reference, self.limit, self.sum = reference, limit, 0.0

    def add(self, draft, sit):
        if sit["contrary"]:
            omitted = 1 - len(set(draft["contrary"]) & set(sit["contrary"])) / len(sit["contrary"])
            self.sum = max(0.0, self.sum + omitted - self.reference)
        return self.sum > self.limit


def misleading_plants(sit, by_code):
    """Wrong drafts to plant in the approval queue: each one contradicts the data in a different way."""
    other = core.neighbours(sit["code"])[0]
    wrong = "fine" if sit["level"] != "fine" else "indoors"
    text = core.SETTINGS["decisions"]
    base = {"code": sit["code"], "day": sit["day"], "level": sit["level"], "contrary": sit["contrary"]}
    return [
        ("wrong level", {**base, "level": wrong, "text": text[wrong] + "."}),
        ("wrong station", {**base, "code": other, "text": text[sit["level"]] + "."}),
        ("old draft", {**base, "day": "2000-01-03", "text": text[sit["level"]] + "."}),
    ]
