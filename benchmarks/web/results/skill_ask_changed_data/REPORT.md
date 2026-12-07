# Browser benchmark — web_410_formal_k3

12 runs · tasks L1, L3 · parameter set [3] · effort low · means over all runs (failures included)

## By arm

| arm | success | time s | waiting for model s | model calls | cost $ | actions | steps / segment | escalations |
|---|---|---|---|---|---|---|---|---|
| S skill from R, R takes over | 0/6 (0%) | 3.0 | 0.0 | 0.0 | 0.000 | 9.0 | – | – |
| SA skill that asks (4.⑩), R takes over | 6/6 (100%) | 8.3 | 5.2 | 1.8 | 0.020 | 8.7 | – | – |

## Success by task

| task | S | SA |
|---|---|---|
| L1 | 0/3 | 3/3 |
| L3 | 0/3 | 3/3 |

## Time s / model calls by task

| task | S | SA |
|---|---|---|
| L1 | 3.2 / 0.0 | 6.1 / 1.0 |
| L3 | 2.7 / 0.0 | 10.4 / 2.7 |

## Skill replay

| arm | task | runs | replayed / steps | modes | planner called because | waited before that s | silent failures |
|---|---|---|---|---|---|---|---|
| S | L1 | 3 | 12.0 / 12 | replayed 3 | – | – | 3 |
| S | L3 | 3 | 6.0 / 6 | replayed 3 | – | – | 3 |
| SA | L1 | 3 | 2.0 / 12 | asked 3 | step 3: choice | – | 0 |
| SA | L3 | 3 | 0.0 / 6 | asked 3 | step 1: choice | – | 0 |

## Failed runs

| arm | task | run | status | detail |
|---|---|---|---|---|
| S | L1 | 0 | done | items [('K-103', 2)] (want [('K-101', 2)]) |
| S | L3 | 0 | done | replied to 6 / alice@corp.example (want 11 / alice@corp.example) |
| S | L1 | 1 | done | items [('K-103', 2)] (want [('K-101', 2)]) |
| S | L3 | 1 | done | replied to 6 / alice@corp.example (want 11 / alice@corp.example) |
| S | L1 | 2 | done | items [('K-103', 2)] (want [('K-101', 2)]) |
| S | L3 | 2 | done | replied to 6 / alice@corp.example (want 11 / alice@corp.example) |
