# Browser benchmark — web_new2_formal

45 runs · tasks M1, M2, M3, M4, M5, M6, M7, M8 · parameter set [1] · effort low · means over all runs (failures included)

## By arm

| arm | success | time s | waiting for model s | model calls | cost $ | actions | steps / segment | escalations |
|---|---|---|---|---|---|---|---|---|
| R Reflex (multi-step + expectations) | 21/24 (88%) | 53.3 | 29.3 | 7.8 | 0.111 | 4.4 | 0.6 | 4.7 |
| SA skill that asks (4.⑩), R takes over | 21/21 (100%) | 18.9 | 13.1 | 4.3 | 0.065 | 4.8 | – | – |

## Success by task

| task | R | SA |
|---|---|---|
| M1 | 0/3 | – |
| M2 | 3/3 | 3/3 |
| M3 | 3/3 | 3/3 |
| M4 | 3/3 | 3/3 |
| M5 | 3/3 | 3/3 |
| M6 | 3/3 | 3/3 |
| M7 | 3/3 | 3/3 |
| M8 | 3/3 | 3/3 |

## Time s / model calls by task

| task | R | SA |
|---|---|---|
| M1 | 282.4 / 29.7 | – |
| M2 | 47.2 / 11.0 | 51.1 / 14.0 |
| M3 | 7.0 / 2.0 | 8.6 / 2.0 |
| M4 | 16.2 / 3.0 | 19.1 / 3.3 |
| M5 | 15.4 / 3.0 | 12.5 / 2.0 |
| M6 | 27.9 / 6.3 | 8.9 / 2.0 |
| M7 | 21.3 / 5.0 | 20.5 / 4.0 |
| M8 | 9.1 / 2.7 | 11.2 / 3.0 |

## Skill vs cold start (R)

| arm | tasks | success | calls | time | cost |
|---|---|---|---|---|---|
| SA | all (M2, M3, M4, M5, M6, M7, M8) | 21/21 vs 21/21 | 4.3 vs 4.7 (0.92×) | 18.9 vs 20.6 s (0.92×) | 1.03× |
| SA | asked (M3, M5, M6, M7, M8) | 15/15 vs 15/15 | 2.6 vs 3.8 (0.68×) | 12.4 vs 16.1 s (0.77×) | 0.83× |
| SA | takeover (M2) | 3/3 vs 3/3 | 14.0 vs 11.0 (1.27×) | 51.1 vs 47.2 s (1.08×) | 1.48× |

Rows after "all": the tasks where every run of the arm ended in that mode (replayed = no planner, or one call for the answer / end check; planned = skill not used).

## Skill replay

| arm | task | runs | replayed / steps | modes | planner called because | waited before that s | silent failures |
|---|---|---|---|---|---|---|---|
| SA | M2 | 3 | 0.0 / 4 | takeover 3 | step 1: choice | – | 0 |
| SA | M3 | 3 | 0.0 / 1 | asked 3 | parameter ['extreme']: the steps do not follow it | – | 0 |
| SA | M4 | 3 | 0.0 / 3 | asked 1, takeover 2 | parameter ['extreme']: the steps do not follow it | 5.4 | 0 |
| SA | M5 | 3 | 3.0 / 4 | asked 3 | step 4: choice | – | 0 |
| SA | M6 | 3 | 0.0 / 4 | asked 3 | parameter ['end', 'start']: the steps do not follo | – | 0 |
| SA | M7 | 3 | 1.0 / 4 | asked 3 | step 2: pre failed | 7.2 | 0 |
| SA | M8 | 3 | 0.0 / 1 | asked 3 | parameter ['kind']: the steps do not follow it | – | 0 |

## Failed runs

| arm | task | run | status | detail |
|---|---|---|---|---|
| R | M1 | 0 | max_calls | answer '' lacks [['$86', '$ 86', '86.00', '86 dollars', '86 USD', 'USD 86', 'US$86', '86$' |
| R | M1 | 1 | timeout | answer '' lacks [['$86', '$ 86', '86.00', '86 dollars', '86 USD', 'USD 86', 'US$86', '86$' |
| R | M1 | 2 | max_calls | answer '' lacks [['$86', '$ 86', '86.00', '86 dollars', '86 USD', 'USD 86', 'US$86', '86$' |
