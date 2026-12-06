# Browser benchmark — web_skill_k1_20261206

96 runs · tasks L1, L2, L3, L4, L5, P1, P2, P3 · parameter set [1] · means over all runs (failures included)

## By arm

| arm | success | time s | waiting for model s | model calls | cost $ | actions | steps / segment | escalations |
|---|---|---|---|---|---|---|---|---|
| B1 text tree, 1 step per call | 24/24 (100%) | 17.6 | 13.7 | 7.5 | 0.042 | 6.5 | 0.9 | 0.1 |
| R Reflex (multi-step + expectations) | 24/24 (100%) | 19.1 | 11.7 | 4.4 | 0.043 | 6.8 | 1.6 | 0.5 |
| S skill from R, R takes over | 24/24 (100%) | 16.8 | 10.0 | 3.6 | 0.036 | 7.1 | – | – |
| SM skill from M (no expectations), R takes over | 21/24 (88%) | 15.4 | 9.0 | 3.3 | 0.033 | 7.0 | – | – |

## Pass line (R vs B1)

| metric | value | line | |
|---|---|---|---|
| calls R/B1 | 0.58 | ≤ 0.50 | ❌ |
| time R/B1 | 1.09 | ≤ 0.60 | ❌ |
| success R − B1 | +0 pp | ≥ −5 pp | ✅ |

## Success by task

| task | B1 | R | S | SM |
|---|---|---|---|---|
| L1 | 3/3 | 3/3 | 3/3 | 3/3 |
| L2 | 3/3 | 3/3 | 3/3 | 3/3 |
| L3 | 3/3 | 3/3 | 3/3 | 3/3 |
| L4 | 3/3 | 3/3 | 3/3 | 3/3 |
| L5 | 3/3 | 3/3 | 3/3 | 0/3 |
| P1 | 3/3 | 3/3 | 3/3 | 3/3 |
| P2 | 3/3 | 3/3 | 3/3 | 3/3 |
| P3 | 3/3 | 3/3 | 3/3 | 3/3 |

## Time s / model calls by task

| task | B1 | R | S | SM |
|---|---|---|---|---|
| L1 | 17.8 / 8.0 | 28.6 / 6.0 | 23.9 / 4.3 | 22.8 / 4.0 |
| L2 | 18.8 / 9.7 | 15.8 / 5.7 | 24.8 / 5.0 | 26.5 / 5.0 |
| L3 | 14.6 / 7.3 | 23.4 / 6.0 | 19.4 / 6.0 | 23.1 / 6.0 |
| L4 | 31.8 / 9.3 | 26.4 / 4.7 | 24.9 / 4.7 | 26.6 / 4.7 |
| L5 | 19.6 / 10.0 | 22.2 / 4.0 | 16.7 / 2.0 | 1.2 / 0.0 |
| P1 | 14.7 / 5.0 | 13.1 / 3.7 | 16.7 / 5.0 | 15.0 / 4.7 |
| P2 | 6.0 / 2.0 | 6.4 / 2.0 | 4.2 / 1.0 | 4.4 / 1.0 |
| P3 | 17.1 / 9.0 | 16.6 / 3.0 | 4.0 / 1.0 | 3.8 / 1.0 |

## Skill vs cold start (R)

| arm | tasks | success | calls | time | cost |
|---|---|---|---|---|---|
| S | all (L1, L2, L3, L4, L5, P1, P2, P3) | 24/24 vs 24/24 | 3.6 vs 4.4 (0.83×) | 16.8 vs 19.1 s (0.88×) | 0.83× |
| S | replayed (P2, P3) | 6/6 vs 6/6 | 1.0 vs 2.5 (0.40×) | 4.1 vs 11.5 s (0.36×) | 0.40× |
| S | takeover (L1, L2, L5) | 9/9 vs 9/9 | 3.8 vs 5.2 (0.72×) | 21.8 vs 22.2 s (0.98×) | 0.72× |
| S | planned (L3, L4, P1) | 9/9 vs 9/9 | 5.2 vs 4.8 (1.09×) | 20.3 vs 21.0 s (0.97×) | 1.09× |
| SM | all (L1, L2, L3, L4, L5, P1, P2, P3) | 21/24 vs 24/24 | 3.3 vs 4.4 (0.75×) | 15.4 vs 19.1 s (0.81×) | 0.75× |
| SM | replayed (L5, P2, P3) | 6/9 vs 9/9 | 0.7 vs 3.0 (0.22×) | 3.1 vs 15.1 s (0.21×) | 0.24× |
| SM | takeover (L1, L2) | 6/6 vs 6/6 | 4.5 vs 5.8 (0.77×) | 24.6 vs 22.2 s (1.11×) | 0.80× |
| SM | planned (L3, L4, P1) | 9/9 vs 9/9 | 5.1 vs 4.8 (1.07×) | 21.6 vs 21.0 s (1.03×) | 1.05× |

Rows after "all": the tasks where every run of the arm ended in that mode (replayed = no planner, or one call for the answer / end check; planned = skill not used).

## Skill replay

| arm | task | runs | replayed / steps | modes | planner called because | waited before that s | silent failures |
|---|---|---|---|---|---|---|---|
| S | L1 | 3 | 3.0 / 12 | takeover 3 | step 4: post failed | 10.1 | 0 |
| S | L2 | 3 | 1.0 / 10 | takeover 3 | step 2: pre failed | 10.1 | 0 |
| S | L3 | 3 | 0.0 / 6 | planned 3 | parameter ['sender', 'recipient'] is fixed in this | – | 0 |
| S | L4 | 3 | 0.0 / 6 | planned 3 | parameter ['n'] is fixed in this skill: its steps  | – | 0 |
| S | L5 | 3 | 7.0 / 8 | takeover 3 | step 8: post failed | 10.1 | 0 |
| S | P1 | 3 | 0.0 / 4 | planned 3 | parameter ['example'] is fixed in this skill: its  | – | 0 |
| S | P2 | 3 | 1.0 / 1 | replayed 3 | answer | – | 0 |
| S | P3 | 3 | 8.0 / 8 | replayed 3 | answer | – | 0 |
| SM | L1 | 3 | 4.0 / 12 | takeover 3 | step 5: pre failed | 10.1 | 0 |
| SM | L2 | 3 | 2.0 / 10 | takeover 3 | step 3: pre failed | 10.1 | 0 |
| SM | L3 | 3 | 0.0 / 6 | planned 3 | parameter ['sender', 'recipient'] is fixed in this | – | 0 |
| SM | L4 | 3 | 0.0 / 6 | planned 3 | parameter ['n'] is fixed in this skill: its steps  | – | 0 |
| SM | L5 | 3 | 8.0 / 8 | replayed 3 | – | – | 3 |
| SM | P1 | 3 | 0.0 / 4 | planned 3 | parameter ['example'] is fixed in this skill: its  | – | 0 |
| SM | P2 | 3 | 1.0 / 1 | replayed 3 | answer | – | 0 |
| SM | P3 | 3 | 9.0 / 9 | replayed 3 | answer | – | 0 |

## Failed runs

| arm | task | run | status | detail |
|---|---|---|---|---|
| SM | L5 | 0 | done | 0 bookings (want 1) |
| SM | L5 | 1 | done | 0 bookings (want 1) |
| SM | L5 | 2 | done | 0 bookings (want 1) |
