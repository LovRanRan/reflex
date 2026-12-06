# Browser benchmark — web_full2_20261206

144 runs · tasks L1, L2, L3, L4, L5, P1, P2, P3 · parameter set [0] · means over all runs (failures included)

## By arm

| arm | success | time s | waiting for model s | model calls | cost $ | actions | steps / segment | escalations |
|---|---|---|---|---|---|---|---|---|
| B0 screenshots, 1 turn at a time | 24/24 (100%) | 20.7 | 13.0 | 7.5 | 0.061 | 21.0 | – | – |
| B1 text tree, 1 step per call | 22/24 (92%) | 30.1 | 26.6 | 10.5 | 0.064 | 9.6 | 0.9 | 0.0 |
| M multi-step, no expectations | 22/24 (92%) | 22.6 | 18.1 | 7.2 | 0.046 | 9.3 | 1.3 | 0.1 |
| R Reflex (multi-step + expectations) | 23/24 (96%) | 32.5 | 21.7 | 7.0 | 0.070 | 8.8 | 1.3 | 0.7 |
| R-Haiku | 17/24 (71%) | 45.3 | 37.0 | 9.7 | 0.006 | 10.9 | 1.1 | 0.4 |
| B2 browser-use | 24/24 (100%) | 19.8 | 0.0 | 5.2 | 0.015 | 0.0 | – | – |

## Pass line (R vs B1)

| metric | value | line | |
|---|---|---|---|
| calls R/B1 | 0.66 | ≤ 0.50 | ❌ |
| time R/B1 | 1.08 | ≤ 0.60 | ❌ |
| success R − B1 | +4 pp | ≥ −5 pp | ✅ |

## Where the gain comes from

| step | calls | time | success |
|---|---|---|---|
| B1 → M (multi-step plans) | 0.69× | 0.75× | +0 pp |
| M → R (expected states) | 0.97× | 1.44× | +4 pp |

## Success by task

| task | B0 | B1 | M | R | RH | B2 |
|---|---|---|---|---|---|---|
| L1 | 3/3 | 2/3 | 1/3 | 3/3 | 3/3 | 3/3 |
| L2 | 3/3 | 3/3 | 3/3 | 3/3 | 0/3 | 3/3 |
| L3 | 3/3 | 3/3 | 3/3 | 2/3 | 1/3 | 3/3 |
| L4 | 3/3 | 2/3 | 3/3 | 3/3 | 1/3 | 3/3 |
| L5 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| P1 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| P2 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| P3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |

## Time s / model calls by task

| task | B0 | B1 | M | R | RH | B2 |
|---|---|---|---|---|---|---|
| L1 | 31.4 / 11.0 | 53.1 / 17.3 | 78.5 / 23.3 | 36.5 / 7.3 | 32.9 / 7.7 | 31.3 / 9.0 |
| L2 | 21.9 / 7.3 | 19.5 / 10.0 | 13.9 / 6.0 | 33.9 / 11.3 | 126.4 / 30.0 | 21.8 / 7.0 |
| L3 | 17.9 / 7.0 | 56.2 / 20.7 | 22.7 / 9.3 | 129.0 / 22.0 | 105.1 / 22.3 | 24.0 / 8.0 |
| L4 | 35.8 / 10.7 | 55.0 / 10.3 | 26.5 / 5.3 | 20.0 / 4.0 | 33.0 / 3.7 | 25.2 / 8.7 |
| L5 | 16.8 / 9.0 | 15.7 / 9.0 | 7.0 / 3.0 | 8.6 / 3.0 | 11.0 / 4.0 | 15.2 / 3.0 |
| P1 | 17.5 / 5.0 | 14.7 / 5.0 | 14.8 / 5.0 | 14.0 / 3.7 | 11.7 / 2.7 | 17.4 / 2.0 |
| P2 | 15.9 / 6.0 | 5.5 / 2.0 | 5.7 / 2.0 | 6.3 / 2.0 | 5.6 / 2.0 | 11.8 / 2.0 |
| P3 | 8.7 / 4.0 | 20.8 / 10.0 | 11.8 / 4.0 | 11.8 / 2.7 | 36.7 / 5.3 | 11.8 / 2.0 |

## Failed runs

| arm | task | run | status | detail |
|---|---|---|---|---|
| RH | L2 | 0 | max_calls | 0 orders placed (want 1) |
| R | L3 | 0 | max_calls | 0 messages sent (want 1) |
| RH | L4 | 0 | done | shipped [1031, 1003, 1007] (want [1031, 1003]) |
| B1 | L4 | 0 | done | shipped [1031, 1003, 1007] (want [1031, 1003]) |
| M | L1 | 1 | max_calls | 0 orders placed (want 1) |
| RH | L2 | 1 | max_calls | 0 orders placed (want 1) |
| RH | L3 | 1 | max_calls | 0 messages sent (want 1) |
| M | L1 | 2 | max_calls | 0 orders placed (want 1) |
| B1 | L1 | 2 | max_calls | 0 orders placed (want 1) |
| RH | L2 | 2 | max_calls | 0 orders placed (want 1) |
| RH | L3 | 2 | max_calls | 0 messages sent (want 1) |
| RH | L4 | 2 | done | shipped [1031, 1003, 1007] (want [1031, 1003]) |
