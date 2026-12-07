# Browser benchmark — web_410_formal

90 runs · tasks L1, L2, L3, L4, L5, L6, L7, P1, P2, P3 · parameter set [2] · effort low · means over all runs (failures included)

## By arm

| arm | success | time s | waiting for model s | model calls | cost $ | actions | steps / segment | escalations |
|---|---|---|---|---|---|---|---|---|
| R Reflex (multi-step + expectations) | 30/30 (100%) | 18.1 | 11.2 | 5.2 | 0.049 | 7.0 | 1.3 | 0.8 |
| S skill from R, R takes over | 30/30 (100%) | 17.3 | 9.4 | 4.0 | 0.040 | 7.2 | – | – |
| SA skill that asks (4.⑩), R takes over | 30/30 (100%) | 6.7 | 3.5 | 1.3 | 0.015 | 7.2 | – | – |

## Success by task

| task | R | S | SA |
|---|---|---|---|
| L1 | 3/3 | 3/3 | 3/3 |
| L2 | 3/3 | 3/3 | 3/3 |
| L3 | 3/3 | 3/3 | 3/3 |
| L4 | 3/3 | 3/3 | 3/3 |
| L5 | 3/3 | 3/3 | 3/3 |
| L6 | 3/3 | 3/3 | 3/3 |
| L7 | 3/3 | 3/3 | 3/3 |
| P1 | 3/3 | 3/3 | 3/3 |
| P2 | 3/3 | 3/3 | 3/3 |
| P3 | 3/3 | 3/3 | 3/3 |

## Time s / model calls by task

| task | R | S | SA |
|---|---|---|---|
| L1 | 21.7 / 7.0 | 22.8 / 4.7 | 6.0 / 1.0 |
| L2 | 13.2 / 5.3 | 16.3 / 3.7 | 4.5 / 1.0 |
| L3 | 16.4 / 5.3 | 18.9 / 5.0 | 8.6 / 2.3 |
| L4 | 30.8 / 6.3 | 33.9 / 7.0 | 10.9 / 1.7 |
| L5 | 15.6 / 4.7 | 11.2 / 2.0 | 6.2 / 1.0 |
| L6 | 33.0 / 8.7 | 34.4 / 9.0 | 7.3 / 1.3 |
| L7 | 17.3 / 4.7 | 13.2 / 3.0 | 4.4 / 1.0 |
| P1 | 15.6 / 4.7 | 14.4 / 4.0 | 11.7 / 2.0 |
| P2 | 5.7 / 2.0 | 3.9 / 1.0 | 3.5 / 1.0 |
| P3 | 12.2 / 3.0 | 4.1 / 1.0 | 3.7 / 1.0 |

## Skill vs cold start (R)

| arm | tasks | success | calls | time | cost |
|---|---|---|---|---|---|
| S | all (L1, L2, L3, L4, L5, L6, L7, P1, P2, P3) | 30/30 vs 30/30 | 4.0 vs 5.2 (0.78×) | 17.3 vs 18.1 s (0.96×) | 0.81× |
| S | replayed (P2, P3) | 6/6 vs 6/6 | 1.0 vs 2.5 (0.40×) | 4.0 vs 8.9 s (0.45×) | 0.39× |
| S | takeover (L1, L2, L5, L7) | 12/12 vs 12/12 | 3.3 vs 5.4 (0.62×) | 15.9 vs 16.9 s (0.94×) | 0.63× |
| S | planned (L3, L4, L6, P1) | 12/12 vs 12/12 | 6.2 vs 6.2 (1.00×) | 25.4 vs 23.9 s (1.06×) | 1.02× |
| SA | all (L1, L2, L3, L4, L5, L6, L7, P1, P2, P3) | 30/30 vs 30/30 | 1.3 vs 5.2 (0.26×) | 6.7 vs 18.1 s (0.37×) | 0.30× |
| SA | replayed (P2, P3) | 6/6 vs 6/6 | 1.0 vs 2.5 (0.40×) | 3.6 vs 8.9 s (0.40×) | 0.38× |
| SA | asked (L1, L2, L3, L4, L5, L6, L7, P1) | 24/24 vs 24/24 | 1.4 vs 5.8 (0.24×) | 7.5 vs 20.4 s (0.36×) | 0.29× |

Rows after "all": the tasks where every run of the arm ended in that mode (replayed = no planner, or one call for the answer / end check; planned = skill not used).

## Skill replay

| arm | task | runs | replayed / steps | modes | planner called because | waited before that s | silent failures |
|---|---|---|---|---|---|---|---|
| S | L1 | 3 | 2.0 / 12 | takeover 3 | step 3: act failed | – | 0 |
| S | L2 | 3 | 1.0 / 10 | takeover 3 | step 2: pre failed | 5.1 | 0 |
| S | L3 | 3 | 0.0 / 6 | planned 3 | parameter ['sender', 'recipient'] is fixed in this | – | 0 |
| S | L4 | 3 | 0.0 / 6 | planned 3 | parameter ['n'] is fixed in this skill: its steps  | – | 0 |
| S | L5 | 3 | 7.0 / 8 | takeover 3 | step 8: post failed | 5.1 | 0 |
| S | L6 | 3 | 0.0 / 5 | planned 3 | parameter ['customer'] is fixed in this skill: its | – | 0 |
| S | L7 | 3 | 0.0 / 5 | takeover 3 | step 1: pre failed | 5.1 | 0 |
| S | P1 | 3 | 0.0 / 4 | planned 3 | parameter ['example'] is fixed in this skill: its  | – | 0 |
| S | P2 | 3 | 1.0 / 1 | replayed 3 | answer | – | 0 |
| S | P3 | 3 | 8.0 / 8 | replayed 3 | answer | – | 0 |
| SA | L1 | 3 | 2.0 / 12 | asked 3 | step 3: choice | – | 0 |
| SA | L2 | 3 | 1.0 / 10 | asked 3 | step 2: choice | – | 0 |
| SA | L3 | 3 | 0.0 / 6 | asked 3 | step 1: choice | – | 0 |
| SA | L4 | 3 | 2.0 / 6 | asked 3 | step 3: choice | 2.1 | 0 |
| SA | L5 | 3 | 7.0 / 8 | asked 3 | step 8: post failed | 2.1 | 0 |
| SA | L6 | 3 | 1.0 / 5 | asked 3 | step 2: choice | – | 0 |
| SA | L7 | 3 | 0.0 / 5 | asked 3 | step 1: choice | – | 0 |
| SA | P1 | 3 | 1.0 / 4 | asked 3 | step 2: choice | – | 0 |
| SA | P2 | 3 | 1.0 / 1 | replayed 3 | – | – | 0 |
| SA | P3 | 3 | 8.0 / 8 | replayed 3 | – | – | 0 |
