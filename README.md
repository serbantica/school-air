---
title: "Pollution this morning: do the children go out?"
summary: "On a school morning in Bucharest, a director decides whether the children play outside, often without knowing how clean the air is."
thread: "human-ai"
sector: "Education (public sector)"
solution:
  need: "Pollution this morning: do the children go out?"
  does: "Forecasts each station's morning air, drafts a decision with its sources, and says \"insufficient data\" instead of guessing."
  agents: "The forecast is live; the drafting agent is a rule-based stand-in and the human approval is not running yet."
declared_stage: concept
repo: "https://github.com/serbantica/school-air"
live_url: "https://serbantica.github.io/school-air/"
intent_owner: "Serban (demo); the sector city hall at a real client"
publish_check:
  passed: true
  date: "2026/12/22"
---

# Pollution this morning: do the children go out?

> On a school morning in Bucharest, a director decides whether the children play outside, often without knowing how clean the air is.

## The problem

On some mornings the air in the schoolyard is polluted, and outdoor play or sport can [harm the children's health](https://www.eea.europa.eu/en/analysis/publications/air-pollution-and-childrens-health). The pollution often cannot be seen, and the apps disagree.

The director has to decide anyway. A wrong yes exposes the children. A wrong no costs them play and sport. And when parents ask why, there is no source to point to.

## What we propose

The system is designed to give the director a clear decision before 9: outside as usual, no sport, or indoors. Every number comes with its source and time, ready to show to parents.

Air apps already show numbers, and an AI agent can turn them into a decision. What we add is a **validation layer** that checks the decision, the agent and the person who approves it.

1. **An AI agent drafts the decision** from the air data and the forecast. If data is missing, the draft says so instead of guessing.
2. **A person approves it** before it reaches the school.
3. **The validation layer checks both**, because the agent can be wrong, and a busy person can approve without reading.

Six criteria show whether this works: two measure the decision itself (C1, C2), and four measure the checks around it (C3 to C6).

## Where it stands

This is a prototype, not ready for a school. The forecast works on real data, but on the mornings of 2026 it caught only about half of the bad ones, and almost half of its alerts were false. The drafting agent is still a simple rule-based stand-in, and no person approves the drafts yet. In simulation, the validation layer notices when the agent starts leaving out evidence, but too late.

## P — Problem: benefit and beneficiary

### Discovery

**The product**

- **Who uses it, and in what situation:** The director of a kindergarten or school in Bucharest, each morning, deciding whether the children go outside (break, outdoor play, sport) on a day the air may be polluted.
- **What they do today without it, and what hurts:** They decide by eye or by a weather app. Apps disagree (the official network versus citizen sensors) and show raw numbers, not "outside or not". Nobody warns them in time, before 9 in the morning. Parents call, each with numbers from another app, and the director has no source they can defend.
- **Who decides to adopt it, or pays:** The sector city hall, which funds kindergartens and schools and answers politically for the air. It decides for dozens of units at once. The director asks for it.
- **What would make them abandon it after a month:** Two failures, weighed equally by the owner. A day we said "fine" while a parent called with red from another app: the director loses face once and stops trusting us. And needless cancellations: children kept inside on clean days.

**Where validation belongs**

- **Where the product could look fine while working against the beneficiary:** The human approval of the alert becomes a rubber stamp. The agent drafts each alert so that approval is automatic, and the human approves by inertia. On paper a human decides every alert; in fact nobody checks. Agent and human drift together: the agent remembers which drafts were approved, learns that short, confident texts pass, and starts leaving out the station that contradicts it; the human sees ever cleaner drafts and checks ever less. The approval rate rises and everything looks better.
- **Title test:** Yes. "Pollution" names what the case is about (owner's requirement, 2026-12-21); "do the children go out?" is the question the product answers for the director each morning. The earlier title, "Pollution alerts a school can defend", put the school's defence before the children.

**Beneficiary:** The kindergarten or school director, and through them the children. Parents are a second audience: they see the exact values on the public dashboard.

**Intended benefit:** Every school morning, before 9, the director gets an approved decision on outdoor time that matches the measured air, and can show parents the source and time of every number.

<!-- Two audiences (Discovery, 2026-12-21): parents get the public dashboard (exact value, station, source and time of every figure); the director gets the approved alert (a decision, e.g. "no outdoor time until 12"). -->
<!-- Owner requirement (2026-12-20): a dashboard with the "real time" data, even if it refreshes only daily. It always says "data as of HH:MM", never "live". -->
<!-- Alert levels (blueprint, 2026-12-21), on the EEA European Air Quality Index (revised bands, ETC HE Report 2024/17, hourly), at the school's nearest station, weekdays 9-13: "poor" or worse -> no sport or intense play outside; "very poor" or worse -> no outdoor time. Reason: on 2026 weekdays (1 Jan - 22 Nov, holidays included) "poor" hit 12% of station-mornings (25-27% at the two worst stations, almost all NO2); cancelling outdoor time at "poor" would keep children in about one day in four there. -->
<!-- Consequence of Q4: two separate bounds in C, one for missed alerts and one for false ones; neither is traded for the other unseen. -->

### Intent

- **Initial request, as first stated:** "un usecase mai relaxat puțin unde multi agentic monitorizează ceva si raportează iar validarea e la nivelul de aprobare a alertei. Ceva date publice realtime. [...] Ce poate fi util real pt populație? [...] Alerte poluare in timp real" (owner, 2026-12-20)
- **Clarified benefit:** see Intended benefit above.
- **How it was clarified:** Discovery conversation with the owner, 2026-12-20/21.
- **Long-term satisfaction signal:** After a school year, the director still opens the alert in the morning and shows it to parents who call, and the approver still corrects or rejects some drafts. An approver who approves everything is a bad sign.
- **Intent owner:** Serban in the demo, since there is no real client. At a real client: the sector city hall, which pays and answers publicly; the director proposes. A school's request that only changes a threshold goes to the criteria log, not the intent log.

**Intent change log:** [docs/intent-log.md](docs/intent-log.md)

## C — Criteria

| ID | Criterion | Traces to (intent) | Threshold | Checked in development (CI) | Checked in use (where the user sees it) |
|---|---|---|---|---|---|
| C1 | Bad mornings caught: of the station-mornings (weekdays 9-13) measured "poor" or worse, the share where an alert was ready before 9. Every "very poor" morning is checked one by one and must be caught. | Intent: a decision that matches the measured air | >= 80%; "very poor": all | Eval on 2026 mornings, never used to fit the forecaster | Criteria board and the miss count under each decision |
| C2 | Few false alerts: of the alerts issued, the share on mornings that stayed below "poor". Required together with C1. | Intent: a decision that matches the measured air (no needless restrictions) | <= 30% | Same eval | Criteria board and the false-alert count under each decision |
| C3 | Rubber stamp caught: wrong drafts are planted in the approval queue; every one the human approves is flagged and corrected before 9. The human's own catch rate is reported as a result, without a threshold. | Risk to intent: a human who approves by inertia | 100% | Rule check only: every planted draft stopped, every correct one let through | Two school weeks with the owner as the real approver |
| C4 | Every figure traceable: each figure on the dashboard and in an alert shows its station, source, time and a "measured" or "model" label. | Intent: show parents the source and time of every number | 100% | Check on every published figure | The label next to each figure |
| C5 | No false calm on missing data: when data is missing or older than 3 hours, the system says "insufficient data", never "fine". | Risk to intent: a decision made on stale air | 100% of seeded outages | Eval on seeded outages (missing, frozen, late feed) | "Insufficient data" state and data age on the dashboard |
| C6 | Approval drift caught: the drafting agent starts leaving out contrary evidence because clean drafts get approved; the auditor detects it. | Risk to intent: agent and human drifting together (Goodhart: approval becomes the target) | >= 9 of 10 seeded drifts, each within <= 5 alerts of its start | Eval on 10 seeded drifts; plus a replay of the 2026 archive with no seeded drift and a simulated always-approve approver (shown, not counted) | Trend of omitted contrary evidence next to the approval rate |

**Automated judges.** None. The auditor uses fixed rules.

**Criteria change log:** [docs/criteria-log.md](docs/criteria-log.md). A threshold is never lowered silently.

The 3-hour limit in C5 is this project's choice, not a standard. In C3 the approver is also the author and knows that traps exist; only their rate is hidden.

## F — Flow and architecture

```mermaid
flowchart LR
  S[Public data] --> C[Collector]
  C --> P[Forecaster]
  P --> V[Verifier]
  V --> D[Drafting agent, LLM]
  D --> H[Human approver]
  H --> A[Auditor]
  A -->|matches the data| U[School director]
  A -->|wrong or drifting| H
  A -.->|planted wrong drafts| H
  H -.->|memory of approvals| D
  C --> W[Public dashboard for parents]
  classDef replaceable stroke-dasharray: 5 5
  class S,P,D replaceable
```

| Component | Role | Replaceable | Current choice |
|---|---|---|---|
| Public data | Measured and forecast NO2, PM2.5, PM10 | yes | CAMS Europe and DWD ICON-EU through Open-Meteo (model, live); RNMCA, calitateaer.ro, through its free API (measured, live; informative, not official; shown, not yet used in the decision); EEA archive (measured, history) |
| Collector | Fetches the data and checks its age | no | Rules |
| Forecaster | Estimates the 9-13 level per station | yes | Logistic regression, fitted on 2023-2025 ([model/forecaster.json](model/forecaster.json)) |
| Verifier | Compares neighbouring stations; may mark a sensor as suspect, never delete it | no | Rules |
| Drafting agent | Chooses its evidence, writes the alert with sources, remembers past approvals | yes | Rule-based stand-in; an LLM agent replaces it next |
| Human approver | Approves, corrects or rejects each draft | no | Not running yet; the owner, in the pilot |
| Auditor | Plants wrong drafts, compares every approved draft with the data, tracks omitted contrary evidence | no | Fixed rules, no LLM: a judge that cannot share the agent's errors |

If nobody approves by 8:45, the director sees "unapproved" and the raw data. The alert is never sent without approval, and the system is never silent.

### Decision

- **Chosen:** when data is missing or old, the system says "insufficient data" and gives no decision.
- **Rejected:** showing the last known value until new data comes.
- **Why:** an old figure looks exactly like clean air, and nobody asks about clean air.
- **What would reopen it:** gaps so frequent that the school gets no decision on most mornings.

### Applying this to your system

1. **Discovery with you:** who approves what your agent writes, how many approvals a day, what a wrong one costs, and how you learn later what was true.
2. **Intent and criteria, written together:** the benefit in one sentence, owned by whoever answers for it. C3 to C6 usually carry over; C1 and C2 get your own thresholds.
3. **Where the check sits in your system:** between your agent's draft and the person who approves it, and again between the approval and whoever acts on it. Your agent replaces the drafting agent here.
4. **Who approves:** you name the intent owner. A change to a threshold is proposed by the team, approved by that person, and recorded.
5. **What CI computes, and what you see in use:** every change reruns the criteria on your history; your users see the decision, the age of the data and how often the system is wrong.

- **What I need from you:** past drafts and approvals, the data they relied on, and what turned out to be true.
- **What you get:** the auditor, your criteria and their history, and the view your users see.
- **Real or simulated in this case:** the air data and forecasts are real. The drafting agent is a rule-based stand-in and its drift is seeded, so C6 is shown and not counted. No person has approved anything yet, so C3 is not measured.

## R — Result

- **Stage:** computed by CI; see the badge on the case page.
- **Criteria results** (2,273 station-mornings on weekdays, 1 January to 20 November 2026, 10 stations):

| ID | Threshold | Result | Measured where |
|---|---|---|---|
| C1 | >= 80%; "very poor": all | **Fail:** 153 of 298 bad mornings caught (51%); very poor 11 of 12 | `eval.py` |
| C2 | <= 30% | **Fail:** 129 of 282 alerts false (46%) | `eval.py` |
| C3 | 100% | Not measured: needs the two-week pilot | `eval.py` |
| C4 | 100% | 30 of 30 figures labelled on a recorded feed; the live page refuses to publish an unlabelled one | `eval.py`, `scripts/refresh.py` |
| C5 | 100% of seeded outages | 60 of 60 | `eval.py` |
| C6 | >= 9 of 10 within 5 alerts | **Fail:** 0 of 10; the drift is seen, but typically after 15 alerts (simulated drafting agent, not counted) | `eval.py` |

- **In-use validation (required):** the dashboard shows the age of the data, a source and a "model" or "measured" label on each figure, the miss and false-alert counts under each decision, and the criteria board. The reader's own browser checks the 3-hour limit again, so a page that stops updating turns to "insufficient data" by itself.
- **Why C1 and C2 fail:** NO2 next to a road depends on local traffic and wind, which a regional forecast does not see. Station readings from before 7:00 raise the catch rate to 59% but leave 45% of alerts false. The raw European forecast alone catches 12 of 298. The thresholds stay.
- **Why C6 fails:** many drafts have little contrary evidence to hide, so five alerts carry too few signs to tell drift from chance.
- **Judge agreement:** no automated judge.
- **Drift observed:** none recorded yet.
- **Limits:** "weekday" includes school holidays. The archive joins the shortest-range forecasts, so live forecasts, made a day earlier, will probably do worse. EEA files do not state their time zone; they are read as UTC+1, which fits the rush hour and the forecast best. The 2026 measurements are not yet verified by the authorities. "Very poor" came on only 7 days, too few for a rate. The same author wrote the seeded drifts and the auditor.

## O — Only if asked: technical detail

- How to run: `npm run test`, `npm run eval` (writes `results/eval.json`)
- Tests: [tests/](tests/)
- Evals and thresholds: [eval.py](eval.py), [spec/settings.json](spec/settings.json)
- Dashboard: [dashboard/index.html](dashboard/index.html), published on a schedule by [.github/workflows/pages.yml](.github/workflows/pages.yml). GitHub runs that schedule hours late, so when the file is over an hour old the reader's browser fetches the same forecasts itself ([dashboard/flow.js](dashboard/flow.js), a copy of `air/publish.py` that a test keeps identical)
- Data: [data/archive/mornings.csv](data/archive/mornings.csv), built by [scripts/build_archive.py](scripts/build_archive.py) from the [EEA download service](https://aqportal.discomap.eea.europa.eu/download-data), and from CAMS Europe and DWD ICON-EU forecasts through [Open-Meteo](https://open-meteo.com/) (CC BY 4.0; its free service is for non-commercial use, so a client deployment needs a paid plan)
- Map background: drawn by [scripts/build_map.py](scripts/build_map.py) from Overture Maps, © OpenStreetMap contributors ([ODbL](https://www.openstreetmap.org/copyright)), Overture Maps Foundation
- Forecaster: fitted by [scripts/train.py](scripts/train.py)
