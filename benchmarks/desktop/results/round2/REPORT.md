# Desktop benchmark — desktop_full2_20261206

27 runs · means over all runs (failures included) · Sonnet 5.5 in every arm, effort low

| arm | success | time s | waiting for model s | model calls | cost $ | actions | steps / segment | escalations |
|---|---|---|---|---|---|---|---|---|
| B0 screenshots | 9/9 | 23.8 | 10.1 | 4.4 | 0.039 | 21.0 | – | – |
| B1 text tree, 1 step per call | 9/9 | 28.9 | 15.9 | 9.0 | 0.073 | 7.8 | 0.9 | 0.2 |
| R Reflex (multi-step + expectations) | 9/9 | 17.2 | 8.1 | 3.2 | 0.041 | 7.8 | 2.4 | 0.0 |

| task | B0 | B1 | R |
|---|---|---|---|
| D1 | 3/3 · 21.2 s · 4.7 calls | 3/3 · 21.4 s · 7.3 calls | 3/3 · 14.5 s · 3.0 calls |
| D2 | 3/3 · 29.5 s · 4.0 calls | 3/3 · 26.5 s · 7.0 calls | 3/3 · 17.5 s · 3.0 calls |
| D3 | 3/3 · 20.6 s · 4.7 calls | 3/3 · 38.8 s · 12.7 calls | 3/3 · 19.5 s · 3.7 calls |

Pass line (§7 G5): R succeeds in at least 8 of 9 runs and is faster than B0 on average.

- success: R 9/9 ✅
- time: R 17.2 s, B0 23.8 s ✅
