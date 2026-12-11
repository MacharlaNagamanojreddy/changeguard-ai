# Risk scoring

```
R = 0.15C + 0.20D + 0.20T + 0.15H + 0.15K + 0.15S
```

C complexity, D dependency impact, T testing gap, H historical failure signal,
K criticality, S change size. Each is 0 to 100. The weights are starting
hypotheses, not calibrated coefficients.

## Corrected worked example

C=65, D=85, T=90, H=55, K=80, S=60 gives **74 (High)**. The original plan shows
76 for these inputs, which is an arithmetic error. Use this as a unit test.

## Categories

| Score | Category |
|---|---|
| below 30 | Low |
| 30 to below 50 | Moderate |
| 50 to below 75 | High |
| 75 and above | Critical |

Categories are assigned from the unrounded score, so no value falls in a gap.

## Missing evidence

A component with no data has no value. It is not 0.

- `evidence_coverage`: sum of the weights of components that have data.
- `lower_bound`: score with every missing component at 0.
- `upper_bound`: score with every missing component at 100.
- If the two bounds fall in different categories, the report says the category
  cannot be determined and lists what is missing.

Example: without history data (H) the case above has coverage 0.85 and a range
of 65.75 to 80.75, which spans High and Critical.

The score shown is the weighted mean of the components that have data. It is labelled
**provisional** when the bounds span categories. If no component has data there is no score.

## How components are measured

| Component | Measure |
|---|---|
| C | cyclomatic complexity of the most complex changed function: (n - 1) / 19 |
| D | non-test files that import the changed code, nearer ones weighted more |
| T | share of changed executable lines not covered; 100 if a related test failed |
| H | 20 per earlier fix commit in the most-fixed changed file (last 30 commits), 30 per incident |
| K | file type, from authentication/payments (90) to documentation (0); critical paths score 100 |
| S | the larger of changed lines / 6 and files x 4 |

All are capped at 0 to 100. Fix commits are recognised from the subject line, excluding typo,
documentation and release housekeeping.

## Known weakness

The demo change that loosens token verification scores only Moderate, and a small repository can
rarely raise D. The weights need calibration against recorded outcomes.
