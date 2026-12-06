# Browser benchmark — web_full_20261206

144 runs · tasks L1, L2, L3, L4, L5, P1, P2, P3 · parameter set [0] · means over all runs (failures included)

## By arm

| arm | success | time s | waiting for model s | model calls | cost $ | actions | steps / segment | escalations |
|---|---|---|---|---|---|---|---|---|
| B0 screenshots, 1 turn at a time | 24/24 (100%) | 20.0 | 12.5 | 7.5 | 0.062 | 20.7 | – | – |
| B1 text tree, 1 step per call | 23/24 (96%) | 52.5 | 39.2 | 13.4 | 0.068 | 10.0 | 0.8 | 1.2 |
| M multi-step, no expectations | 22/24 (92%) | 42.9 | 30.8 | 8.9 | 0.056 | 8.9 | 1.2 | 1.1 |
| R Reflex (multi-step + expectations) | 21/24 (88%) | 33.5 | 23.5 | 6.1 | 0.049 | 7.7 | 1.4 | 0.8 |
| R-Haiku | 18/24 (75%) | 53.5 | 41.5 | 11.6 | 0.006 | 11.9 | 1.1 | 1.1 |
| B2 browser-use | 24/24 (100%) | 19.7 | 0.0 | 4.8 | 0.015 | 0.0 | – | – |

## Pass line (R vs B1)

| metric | value | line | |
|---|---|---|---|
| calls R/B1 | 0.45 | ≤ 0.50 | ✅ |
| time R/B1 | 0.64 | ≤ 0.60 | ❌ |
| success R − B1 | -8 pp | ≥ −5 pp | ❌ |

## Where the gain comes from

| step | calls | time | success |
|---|---|---|---|
| B1 → M (multi-step plans) | 0.66× | 0.82× | -4 pp |
| M → R (expected states) | 0.69× | 0.78× | -4 pp |

## Success by task

| task | B0 | B1 | M | R | RH | B2 |
|---|---|---|---|---|---|---|
| L1 | 3/3 | 3/3 | 3/3 | 2/3 | 3/3 | 3/3 |
| L2 | 3/3 | 3/3 | 3/3 | 3/3 | 0/3 | 3/3 |
| L3 | 3/3 | 2/3 | 1/3 | 2/3 | 3/3 | 3/3 |
| L4 | 3/3 | 3/3 | 3/3 | 2/3 | 0/3 | 3/3 |
| L5 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| P1 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| P2 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| P3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |

## Time s / model calls by task

| task | B0 | B1 | M | R | RH | B2 |
|---|---|---|---|---|---|---|
| L1 | 32.6 / 11.7 | 71.9 / 16.3 | 50.7 / 10.0 | 97.1 / 15.0 | 54.4 / 12.7 | 32.9 / 8.7 |
| L2 | 20.7 / 7.0 | 65.8 / 22.7 | 52.9 / 14.3 | 13.4 / 5.7 | 103.1 / 30.0 | 23.1 / 7.3 |
| L3 | 15.6 / 7.0 | 97.8 / 21.7 | 102.7 / 22.3 | 67.1 / 10.7 | 78.2 / 17.7 | 21.8 / 6.3 |
| L4 | 29.5 / 9.7 | 106.9 / 16.7 | 71.1 / 8.7 | 50.0 / 6.7 | 116.6 / 15.3 | 22.4 / 6.0 |
| L5 | 16.0 / 8.7 | 29.4 / 10.0 | 21.5 / 4.3 | 8.3 / 3.0 | 10.7 / 3.3 | 13.6 / 3.0 |
| P1 | 18.2 / 5.0 | 15.3 / 5.0 | 20.1 / 5.3 | 15.0 / 3.0 | 26.4 / 6.0 | 18.8 / 2.3 |
| P2 | 18.9 / 6.7 | 5.3 / 2.0 | 6.2 / 2.0 | 7.1 / 2.0 | 5.5 / 2.0 | 12.6 / 2.7 |
| P3 | 8.2 / 4.0 | 27.5 / 12.7 | 18.2 / 4.0 | 10.1 / 2.7 | 33.4 / 5.7 | 12.1 / 2.0 |

## Failed runs

| arm | task | run | status | detail |
|---|---|---|---|---|
| RH | L2 | 0 | max_calls | 0 orders placed (want 1) |
| R | L3 | 0 | planner_error | no JSON object in reply: 'The inbox is still loading, so I can\'t see the rows yet. I\'ll  |
| RH | L4 | 0 | done | shipped [1031, 1003, 1007, 1036] (want [1031, 1003]) |
| R | L1 | 1 | max_calls | 0 orders placed (want 1) |
| RH | L2 | 1 | max_calls | 0 orders placed (want 1) |
| B1 | L3 | 1 | max_calls | 0 messages sent (want 1) |
| M | L3 | 1 | max_calls | 0 messages sent (want 1) |
| RH | L4 | 1 | done | shipped [1031, 1003, 1007] (want [1031, 1003]) |
| R | L4 | 1 | done | shipped [1031, 1003, 1007] (want [1031, 1003]) |
| RH | L2 | 2 | max_calls | 0 orders placed (want 1) |
| M | L3 | 2 | planner_error | no steps and not done |
| RH | L4 | 2 | done | shipped [1031, 1003, 1007, 1036, 1039, 1012, 1015, 1019, 1024] (want [1031, 1003]) |
