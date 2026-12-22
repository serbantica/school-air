"""Fits model/forecaster.json on 2023-2025. 2026 is never read here.

A plain logistic regression per mode: "model_only" (forecasts only, what runs live
today) and "with_readings" (plus the station's NO2 readings before 7:00). The alert
cut-offs come from leaving one year out at a time. C1 and C2 weigh the same for the
owner, so the "no sport" cut-off balances the distance to both thresholds.
"""
import json
import os
import sys

import numpy as np
from sklearn.linear_model import LogisticRegression

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from air import core  # noqa: E402

C = core.SETTINGS["criteria"]


def rates(y, alert):
    hit = (y & alert).sum()
    return hit / max(1, y.sum()), (alert & ~y).sum() / max(1, alert.sum())


def fit(X, y):
    mean, scale = X.mean(0), X.std(0)
    scale[scale == 0] = 1
    return mean, scale, LogisticRegression(C=0.3, max_iter=5000).fit((X - mean) / scale, y)


def main():
    rows = [r for r in core.load_mornings() if r["day"] < "2026"]
    out = {"trained_on": "weekday mornings 2023-2025", "method": "logistic regression, standardised inputs"}
    for mode in ("model_only", "with_readings"):
        pairs = [(r, f) for r in rows if (f := core.features(r, mode))]
        names = list(pairs[0][1])
        X = np.array([[f[n] for n in names] for _, f in pairs])
        lv = np.array([core.truth(r) for r, _ in pairs])
        year = np.array([r["day"][:4] for r, _ in pairs])
        y, vp = lv != "fine", lv == "indoors"
        cv = np.zeros(len(y))
        for held in ("2023", "2024", "2025"):
            mean, scale, m = fit(X[year != held], y[year != held])
            cv[year == held] = m.predict_proba((X[year == held] - mean) / scale)[:, 1]
        grid = np.round(np.arange(0.05, 0.95, 0.01), 2)

        def shortfall(k):
            pod, far = rates(y, cv >= k)
            return max((1 - pod) / (1 - C["C1_min_caught"]), far / C["C2_max_false"])
        cut = min(grid, key=shortfall)

        def f1(k):
            pod, far = rates(vp, cv >= k)
            return 2 * pod * (1 - far) / max(1e-9, pod + 1 - far)
        cut2 = max((k for k in grid if k > cut), key=f1)
        mean, scale, m = fit(X, y)
        pod, far = rates(y, cv >= cut)
        out[mode] = {"mornings": len(y), "no_sport_at": float(cut), "indoors_at": float(cut2),
                     "cross_validation": {"caught": round(float(pod), 3), "false_alerts": round(float(far), 3)},
                     "intercept": round(float(m.intercept_[0]), 5),
                     "weights": {n: [round(float(a), 5), round(float(b), 5), round(float(c), 5)]
                                 for n, a, b, c in zip(names, m.coef_[0], mean, scale)}}
        print(mode, cut, cut2, out[mode]["cross_validation"])
    with open(os.path.join(core.ROOT, "model", "forecaster.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()
