# Browser benchmark — web_new_formal

45 runs · tasks N1, N2, N3, N4, N5, N6, N7, N8 · parameter set [1] · effort low · means over all runs (failures included)

## By arm

| arm | success | time s | waiting for model s | model calls | cost $ | actions | steps / segment | escalations |
|---|---|---|---|---|---|---|---|---|
| R Reflex (multi-step + expectations) | 13/24 (54%) | 83.1 | 43.9 | 12.7 | 0.185 | 7.2 | 0.6 | 6.8 |
| SA skill that asks (4.⑩), R takes over | 15/21 (71%) | 53.8 | 32.2 | 8.8 | 0.143 | 9.2 | – | – |

## Success by task

| task | R | SA |
|---|---|---|
| N1 | 0/3 | 0/3 |
| N2 | 2/3 | 3/3 |
| N3 | 2/3 | 3/3 |
| N4 | 3/3 | 3/3 |
| N5 | 0/3 | 0/3 |
| N6 | 0/3 | – |
| N7 | 3/3 | 3/3 |
| N8 | 3/3 | 3/3 |

## Time s / model calls by task

| task | R | SA |
|---|---|---|
| N1 | 12.3 / 3.0 | 9.4 / 2.0 |
| N2 | 114.5 / 10.3 | 54.9 / 5.0 |
| N3 | 57.0 / 17.3 | 52.4 / 13.0 |
| N4 | 7.2 / 2.0 | 9.4 / 2.0 |
| N5 | 192.8 / 30.0 | 210.5 / 30.3 |
| N6 | 239.3 / 30.0 | – |
| N7 | 28.9 / 6.0 | 29.3 / 6.0 |
| N8 | 12.4 / 3.0 | 10.6 / 3.0 |

## Skill vs cold start (R)

| arm | tasks | success | calls | time | cost |
|---|---|---|---|---|---|
| SA | all (N1, N2, N3, N4, N5, N7, N8) | 15/21 vs 13/21 | 8.8 vs 10.2 (0.86×) | 53.8 vs 60.7 s (0.89×) | 0.94× |
| SA | asked (N1, N4) | 3/6 vs 3/6 | 2.0 vs 2.5 (0.80×) | 9.4 vs 9.7 s (0.96×) | 0.78× |
| SA | takeover (N5) | 0/3 vs 0/3 | 30.3 vs 30.0 (1.01×) | 210.5 vs 192.8 s (1.09×) | 1.05× |
| SA | planned (N8) | 3/3 vs 3/3 | 3.0 vs 3.0 (1.00×) | 10.6 vs 12.4 s (0.85×) | 0.99× |

Rows after "all": the tasks where every run of the arm ended in that mode (replayed = no planner, or one call for the answer / end check; planned = skill not used).

## Skill replay

| arm | task | runs | replayed / steps | modes | planner called because | waited before that s | silent failures |
|---|---|---|---|---|---|---|---|
| SA | N1 | 3 | 3.0 / 4 | asked 3 | step 4: choice | – | 0 |
| SA | N2 | 3 | 1.0 / 8 | asked 2, takeover 1 | step 2: choice | 4.0 | 0 |
| SA | N3 | 3 | 2.0 / 20 | asked 1, takeover 2 | step 3: choice | 2.1 | 0 |
| SA | N4 | 3 | 1.0 / 2 | asked 3 | step 2: post failed | 2.1 | 0 |
| SA | N5 | 3 | 0.0 / 12 | takeover 3 | step 1: act failed | – | 0 |
| SA | N7 | 3 | 0.0 / 2 | asked 1, takeover 2 | step 1: choice | 5.4 | 0 |
| SA | N8 | 3 | 0.0 / 2 | planned 3 | parameter ['detail'] is fixed in this skill: its s | – | 0 |

## Failed runs

| arm | task | run | status | detail |
|---|---|---|---|---|
| SA | N1 | 0 | done | answer 'The most expensive MightyCraft Hardware product in the Other category is the Drawe |
| R | N1 | 0 | done | answer 'The most expensive MightyCraft Hardware product in the Other category is the Drawe |
| R | N2 | 0 | timeout | answer '' lacks [['1050', '1,050']] |
| SA | N5 | 0 | max_calls | answer '' lacks ['152.9'] |
| R | N5 | 0 | max_calls | answer '' lacks ['152.9'] |
| R | N6 | 0 | max_calls | answer '' lacks ['Panda Shirt', ['4800', '4,800']] |
| R | N1 | 1 | done | answer 'The most expensive MightyCraft Hardware product in the Other category is the Drawe |
| SA | N1 | 1 | done | answer 'Drawer Tool Cabinet ($89.55) — weight in specifications: 25000g' lacks ['Wooden Wo |
| R | N5 | 1 | max_calls | answer '' lacks ['152.9'] |
| SA | N5 | 1 | max_calls | answer '' lacks ['152.9'] |
| R | N6 | 1 | max_calls | answer '' lacks ['Panda Shirt', ['4800', '4,800']] |
| SA | N1 | 2 | done | answer 'The most expensive MightyCraft Hardware product in Other is the Drawer Tool Cabine |
| R | N1 | 2 | done | answer 'Drawer Tool Cabinet ($89.55) - weight in specifications: 25000g' lacks ['Wooden Wo |
| R | N3 | 2 | done | answer "Kids' Light-Up Sneakers ($29.99) is the highest-priced apparel product below $40.  |
| SA | N5 | 2 | max_calls | answer '' lacks ['152.9'] |
| R | N5 | 2 | max_calls | answer '' lacks ['152.9'] |
| R | N6 | 2 | max_calls | answer '' lacks ['Panda Shirt', ['4800', '4,800']] |
