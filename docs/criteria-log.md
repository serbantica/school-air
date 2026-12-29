# Criteria change log

Every change to a criterion or a threshold, with the level at which it was made (charter §6). A threshold is never lowered silently.

| Date | Criterion | Before → after | Level (implementation / criteria / intent) | Reason |
|---|---|---|---|---|
| 2026-12-21 | Alert levels | one level ("poor": no outdoor time) → two ("poor": no sport; "very poor": no outdoor time) | criteria | On 2026 data "poor" came in about one weekday morning in four at the worst stations; the index itself advises reducing activity there, not staying in |
| 2026-12-21 | C1, C2, C3 | first recorded | criteria | Agreed with the owner before the first run |
| 2026-12-22 | C4, C5, C6 | first recorded | criteria | Agreed with the owner before the first run |
| 2026-12-22 | C1, C2 | 7 stations → 10 stations | implementation | Three more stations measure NO2; the thresholds did not change |
| 2026-12-22 | C5 | "older than 3 hours" applies to each fetch and to measured readings; a forecast run may be up to 48 hours old | implementation | The European air forecast is computed once a day, so no run could ever be 3 hours old on a school morning. 48 hours catches one missed run by the next morning. Confirmed by the owner on 2026-12-22 |
| 2026-12-29 | C5 | unchanged for decisions; official station readings, which no decision uses, are shown for up to 6 hours, with their age once past 3 | implementation | GitHub runs the hourly job only about four times a day, so a 3-hour limit hid the readings most of the time. If a decision ever uses them, the 3-hour limit applies. Asked for by the owner |
