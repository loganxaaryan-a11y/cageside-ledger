# Card refresh and verified grading

This change prepares a local, reviewable update pipeline. It does not publish,
commit, push, activate a schedule, change the model, connect a paid feed, or
change Site/Vercel access settings.

## Run it

Use Python 3.12+ and Node.js. Install the existing model runtime:

```bash
python -m pip install -r research/requirements-refresh.txt
python -m unittest discover -s tests -p 'test_*.py'
node tests/audit.cjs
```

Check current pairings without building anything:

```bash
python research/card_sync.py --check
```

Build a complete candidate in a **new** directory:

```bash
python research/refresh.py --output .refresh-runs/run-001
```

Recheck all past/current results without issuing forecasts:

```bash
python research/refresh.py --results-only --output .refresh-runs/results-001
```

`--offline-inputs` verifies/decompresses the pinned input seeds for diagnostics.
It does not mean offline card discovery: the card and ESPN observations are
still fetched unless the Python API is explicitly given recorded test inputs.
Offline histories and configurations with `reviewOnly: true` never produce a
publishable report. `--config PATH` copies a reviewed configuration into the
candidate only; it does not modify the active configuration.

Exit status: **0** = validated candidate eligible for the separate publication
review; **2** = blocked or diagnostic candidate; **1** = failed stage. No exit
status grants permission or performs a deployment.

Each run contains:

| Path | Purpose |
| --- | --- |
| `refresh-report.json` | Stage progress, failure location, eligibility and explicit deployment/schedule flags |
| `card-report.json` | Exact additions, removals, replacements, order changes, rounds and metadata conflicts |
| `card-sources.json` | Parsed source observations, URLs, timestamps, hashes and the ESPN response |
| `inputs/manifest.json` | One upstream commit, verified file hashes, schema checks and history coverage |
| `feeds/`, `feed-observations.json` | Same dated ESPN observations used by both grading consumers |
| `logs/` | Model, journal, grading, build and syntax-check logs |
| `site/` | Isolated candidate research records, immutable journal, browser assets and Worker bundle |

The source checkout and original forecasts remain unchanged. A card conflict
holds new predictions but historical grading still runs. A missing or failed
source does not become an empty card. Interrupted runs retain stage progress;
the active deployment never reads a half-built candidate.

## Source roles

**UFC event page:** exact participants, visible card order, divisions, main/prelim
groups and first-bout time. Names are read once per corner; mobile/desktop
duplicates are removed. UFC fight IDs are provenance, not enough to identify a
forecast: an ID may survive an opponent replacement.

**UFC weigh-in/change notices:** explicit scheduled duration and confirmed
withdrawal/cancellation evidence. An absent pairing is not a cancellation.
The supported rounds parser requires the correct date, current main-event
pairing and explicit rounds wording. Unsupported or incomplete markup blocks
the update rather than assuming three rounds.

**ESPN scoreboard:** structured event/bout/athlete IDs, corroborating pairings,
and provisional completed results. Corner order is not card order. Source
conflicts are retained; an ESPN final does not independently settle a forecast.

**UFCStats data through the existing Greco mirror:** verified event/date/pair
settlement and the unchanged model's fighter histories. A live input fetch pins
all four files to one repository commit and verifies their Git blob hashes.
The TidyTuesday odds input remains frozen. An upstream delay is disclosed;
history coverage cannot regress behind the current projection. A mirrored
correction becomes available when the upstream mirror includes it, not
necessarily the instant a commission makes it.

**Polymarket:** optional future market comparison only. It is not a required
dependency and cannot determine cancellation or grading. Its old Adesanya–
Magomedov market remained `active=true` while `closed=true`; its equal-split
rules cover multiple outcomes, including draws, no contests and cancellations.
No new account, key or paid data subscription is needed for the implemented job.

## Reviewed configuration

`research/settlement-config.json` binds each local event to exact dates, known
UFCStats/ESPN IDs, a first-bout cutoff and official source URLs. It contains
source-specific aliases supported by primary evidence. Unicode and punctuation
normalization is allowed; surname matching, arbitrary token reordering and
fuzzy matching are not.

For an unresolved duration conflict, `events[EVENT_ID].roundResolutions` accepts
an explicit record with `fighters`, `scheduled_rounds`, `verified: true`,
`evidence`, `observedAt`, and `reason`. This records the decision and both source
values in the report. **The checked-in configuration intentionally has no
Garry–Amosov override.** UFC says three rounds; ESPN says five. That decision
is still presented for review.

Separate `cancellations` and `replacements` require the exact local event ID,
date, both original fighters, `confirmed: true`, an official UFC source and
observation time. Replacements also identify `replacementFighters`. A new pair
gets new predictions and unpriced odds unless independently observed; it never
inherits the withdrawn opponent's probability, prices or prop quotes.

Unchanged pairs keep their quoted prices and original quote times. The app
shows the real saved forecast time separately from card-check time, history
coverage and price observation. No source timestamp can backdate issuance.

## Grading states

| State | Scoring behavior |
| --- | --- |
| Pending | Missing/unconfirmed identity, timing or result; no score |
| Provisional | ESPN reports completion; await UFCStats; no score |
| Verified | Exact verified decisive result and eligible pre-event forecast; score the original probabilities |
| Conflict | Disagreeing outcomes/methods/rounds or contradictory evidence; no score |
| Void | Explicitly confirmed UFC cancellation; no score |
| Replaced | Confirmed original pairing replaced; retained separately, no score or transfer |
| Nondecisive | Verified draw/no contest; recorded separately from cancellation, no winner/prop score |

The board and journal consume the same settlement engine and the same dated
observations. Results are rechecked even after full settlement and card rollover.
Corrections append immutable result CSVs and revision history. Identical polls
only update freshness, not result versions. A failed ESPN fetch cannot clear a
previously observed disagreement.

Distance uses the result's final round/time and the issued scheduled length.
The existing KO group still includes DQ and doctor stoppages. The original 51%
pick threshold, eligibility rules, weights, coefficients and reports are
unchanged. Hash checks reject changes to model files or existing journal evidence.

## Execution and hosting

The Python job runs **outside** the web request path. The prepared
`.github/workflows/refresh-review.yml` uses a GitHub-hosted runner, read-only
repository permission, a manual trigger and an artifact upload. There is no
cron, automatic commit, push, deployment, credential migration or public link.
Normal runner/account allowances still apply; no paid feed was added.

The output works with the repo's two existing hosting shapes:

- **ChatGPT Site:** `service/build.py` embeds current `dist/` assets into the
  existing Worker bundle and preserves the `.openai/hosting.json` project/R2
  binding. Publishing requires the established native Sites source/version/
  deployment flow, current owner-private access verification and a hosted
  readback. A GitHub artifact upload does not update the Site.
- **Vercel:** the existing configuration serves `dist/`. Its deployed Git source
  and protection settings are separate from the ChatGPT Site. This patch does
  not select Vercel as the destination or change protection.

After approval, a publisher must promote only a fresh validated candidate to
the selected existing private deployment and verify hosted `data.json`, journal
index/downloads and results. Recheck the card before a delayed publish; a
forecast build records a 15-minute source-evidence expiry and the first-bout
deadline. Never publish a candidate with `publishable: false`.

**Activation is deliberately incomplete:** no unattended publisher has been
authorized or verified, and no schedule was enabled. Source observation and
artifact generation are implemented; unattended private publication is a
separate deployment capability, not something provided by an API key for a
fight feed.

**Rollover also stays explicit:** the current event has verified source bindings.
After its first bout, use result-only refreshes and register the next event's
verified IDs, date, first-bout time and official pages before issuing its first
forecast. The implementation does not invent next-event URLs, alias decisions
or cancellation rulings. Routine changes within a bound event are automatic;
unverified new identities, conflicting formats and new event bindings need
review. This is the smallest conservative first step, not full unattended news
interpretation.

## Reproducible validation

The regression suite covers equal-count card swaps, reversed corners, alias ID
guards, missing/partial responses, official notice binding, exact event matching,
post-cutoff/backdated issuance, replacements, explicit cancellations, source
conflicts, corrected results, final-clock finish labels, immutable history,
idempotent polling and isolated failed runs. Tests use synthetic fixtures and
temporary directories, never the actual forecast journal.
