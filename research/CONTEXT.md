# Context-1 winner forecasts

Context-1 is the default full-history winner forecast from December 2026. CL-1 continues to run independently. Both probabilities and the consensus decision are frozen together before a bout. The separate limited-history and finish models are unchanged. Public scouting notes are restricted to an event and pair. They never enter the feature vector.

## Historical evaluation

The study used 3,350 decisive UFC fights from 2005 through 2022 for fitting. Both fighters needed a known age, two prior qualifying bouts and at least ten measured minutes. All histories update after a full date. Features use side differences. The standardized logistic regression has no intercept. This guarantees that swapping the fighters complements the probability.

The 635 bouts in 2023 and 2024 determined which groups improved both Brier score and log loss over the regularized baseline. The selected groups were mean pre-fight opponent Elo over up to five appearances and recent results relative to expectation, significant strike differential relative to opponents’ prior records over up to three appearances, and separate age slopes in heavyweight and light heavyweight. The model retains an age effect. Extra shrinkage, knockdowns and stoppages, grappling exposure, inactivity and a division-change flag failed the two-score development rule. These remain research questions. We do not estimate motivation, injuries or current condition from personal anecdotes.

The later comparison covers January 11, 2025 through December 5, 2026. These historical outcomes were available during design, including prior age and striking investigations, so this is retrospective. UFC 335 is excluded. Performance on newly issued cards is the independent test.

| Replay on the later window | Correct | Brier |
| --- | --- | --- |
| CL-1, all eligible | 405 / 625 | .2216 |
| Context-1, all eligible | 422 / 625 | .2172 |
| Context-1, closing prices available | 391 / 571 | .2153 |
| Closing favorite on the same bouts | 401 / 571 | .2028 |
| Consensus 70%+ | 67 / 78 | .1287 |
| Equally many highest closing favorites | 68 / 78 | .1165 |

All-bout rows count the higher probability side. The site's separate 51% issuance rule gave 408/601 for Context-1 and 391/597 for CL-1. The models picked different sides in 63 fights and Context-1 was correct on 40. Where both produced a pick, Context-1 went 397/576 and CL-1 went 382/576.

Consensus requires at least 70% from Context-1 and the normalized two-sided market price on the same fighter, plus a CL-1 lean in that direction. It selected 78 of 571 priced fights. The equally sized comparison ranks favorites across the entire evaluation window and can select different fights. The market alone at 70% went 167/199. Consensus won 49/55 in development. These filters are exploratory. They neither establish profitability nor promise future accuracy. Historical closing prices may be unavailable at the time of a live snapshot. Live consensus uses the price observed at issue and stays off when either quote is missing.

## Reproduction

Use the existing workflow dependencies and the four UFCStats input CSVs from Greco1899/scrape_ufc_stats revision 32a944381ee622963a979cc40fa6a9c12d401f4e plus the checksum-verified tidy input. Run the following from the root with a directory prepared by the histories function. The command outputs candidate metrics and coefficients without replacing the shipped model or writing forecasts.

```sh
OPENBLAS_NUM_THREADS=1 python research/model.py /path/to/inputs --context-study
```

Review context-report.json and context-v1.json before versioning a new forecast. Keep the original snapshots. Use the latest pre-start file per pairing for official scoring and exclude cancellations, draws and no contests. Keep tests for missing lines, side reversals and publication timing.
