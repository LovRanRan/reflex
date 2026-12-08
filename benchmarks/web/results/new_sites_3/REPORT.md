# Browser benchmark — web_new3_formal

45 runs · tasks H1, H2, H3, H4, H5, H6, H7, H8 · parameter set [1] · effort low · means over all runs (failures included)

## By arm

| arm | success | time s | waiting for model s | model calls | cost $ | actions | steps / segment | escalations |
|---|---|---|---|---|---|---|---|---|
| R Reflex (multi-step + expectations) | 19/24 (79%) | 68.0 | 39.7 | 11.5 | 0.170 | 13.1 | 1.1 | 6.6 |
| SA skill that asks (4.⑩), R takes over | 21/21 (100%) | 23.3 | 15.2 | 3.7 | 0.060 | 15.3 | – | – |

## Success by task

| task | R | SA |
|---|---|---|
| H1 | 3/3 | 3/3 |
| H2 | 3/3 | 3/3 |
| H3 | 0/3 | – |
| H4 | 3/3 | 3/3 |
| H5 | 3/3 | 3/3 |
| H6 | 3/3 | 3/3 |
| H7 | 3/3 | 3/3 |
| H8 | 1/3 | 3/3 |

## Time s / model calls by task

| task | R | SA |
|---|---|---|
| H1 | 14.0 / 4.0 | 7.9 / 2.0 |
| H2 | 18.1 / 3.0 | 13.6 / 3.0 |
| H3 | 66.8 / 12.3 | – |
| H4 | 21.5 / 4.0 | 12.4 / 1.0 |
| H5 | 80.6 / 13.3 | 10.9 / 2.0 |
| H6 | 13.3 / 3.0 | 10.6 / 2.0 |
| H7 | 93.6 / 23.7 | 87.3 / 11.7 |
| H8 | 236.2 / 28.7 | 20.1 / 4.0 |

## Skill vs cold start (R)

| arm | tasks | success | calls | time | cost |
|---|---|---|---|---|---|
| SA | all (H1, H2, H4, H5, H6, H7, H8) | 21/21 vs 19/21 | 3.7 vs 11.4 (0.32×) | 23.3 vs 68.2 s (0.34×) | 0.35× |
| SA | replayed (H4) | 3/3 vs 3/3 | 1.0 vs 4.0 (0.25×) | 12.4 vs 21.5 s (0.58×) | 0.17× |
| SA | asked (H1, H2, H5, H6, H8) | 15/15 vs 13/15 | 2.6 vs 10.4 (0.25×) | 12.6 vs 72.4 s (0.17×) | 0.25× |

Rows after "all": the tasks where every run of the arm ended in that mode (replayed = no planner, or one call for the answer / end check; planned = skill not used).

## Skill replay

| arm | task | runs | replayed / steps | modes | planner called because | waited before that s | silent failures |
|---|---|---|---|---|---|---|---|
| SA | H1 | 3 | 1.0 / 11 | asked 3 | step 2: choice | – | 0 |
| SA | H2 | 3 | 0.0 / 8 | asked 3 | parameter ['entry_date', 'exit_date']: the steps d | – | 0 |
| SA | H4 | 3 | 10.0 / 10 | replayed 3 | – | – | 0 |
| SA | H5 | 3 | 3.0 / 10 | asked 3 | step 4: choice | – | 0 |
| SA | H6 | 3 | 0.0 / 10 | asked 3 | parameter ['month']: the steps do not follow it | – | 0 |
| SA | H7 | 3 | 0.0 / 25 | asked 1, takeover 2 | parameter ['distance', 'frequency', 'height', 'ini | 4.2 | 0 |
| SA | H8 | 3 | 0.0 / 15 | asked 3 | parameter ['elevation', 'temperature', 'value']: t | 2.1 | 0 |

## Failed runs

| arm | task | run | status | detail |
|---|---|---|---|---|
| R | H3 | 0 | needs_confirmation | answer '' lacks ['Callum Ferreira', ['+44 555 010 8826', '+445550108826', '+44-555-010-882 |
| R | H8 | 0 | max_calls | answer '' lacks [['11187.9', '11,187.9', '11188', '11,188'], ['0.07925', '0.0793', '.07925 |
| R | H3 | 1 | needs_confirmation | answer '' lacks ['Callum Ferreira', ['+44 555 010 8826', '+445550108826', '+44-555-010-882 |
| R | H8 | 1 | max_calls | answer '' lacks [['11187.9', '11,187.9', '11188', '11,188'], ['0.07925', '0.0793', '.07925 |
| R | H3 | 2 | needs_confirmation | answer '' lacks ['Callum Ferreira', ['+44 555 010 8826', '+445550108826', '+44-555-010-882 |
