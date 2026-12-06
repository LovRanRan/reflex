# Desktop benchmark — desktop_full_20261206

27 runs · means over all runs (failures included) · Sonnet 5.5 in every arm, effort low

| arm | success | time s | waiting for model s | model calls | cost $ | actions | steps / segment | escalations |
|---|---|---|---|---|---|---|---|---|
| B0 screenshots | 9/9 | 22.6 | 10.1 | 4.3 | 0.039 | 18.7 | – | – |
| B1 text tree, 1 step per call | 9/9 | 28.0 | 15.7 | 8.8 | 0.070 | 7.7 | 0.9 | 0.1 |
| R Reflex (multi-step + expectations) | 9/9 | 23.9 | 12.8 | 4.8 | 0.063 | 8.6 | 1.8 | 1.2 |

| task | B0 | B1 | R |
|---|---|---|---|
| D1 | 3/3 · 19.3 s · 4.3 calls | 3/3 · 20.7 s · 7.0 calls | 3/3 · 18.1 s · 3.7 calls |
| D2 | 3/3 · 22.7 s · 3.0 calls | 3/3 · 26.4 s · 7.0 calls | 3/3 · 18.8 s · 3.7 calls |
| D3 | 3/3 · 25.6 s · 5.7 calls | 3/3 · 37.0 s · 12.3 calls | 3/3 · 34.8 s · 7.0 calls |

Pass line (§7 G5): R succeeds in at least 8 of 9 runs and is faster than B0 on average.

- success: R 9/9 ✅
- time: R 23.9 s, B0 22.6 s ❌
