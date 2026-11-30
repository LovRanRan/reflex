"""USD per million tokens (Claude API, checked 2026-11-29). Update if prices change."""

from __future__ import annotations

PRICES: dict[str, dict[str, float]] = {
    # model: input, output, cache_write (5-min), cache_read
    "claude-opus-5-5": {"in": 4.00, "out": 20.00, "cw": 5.00, "cr": 0.20},
    "claude-sonnet-5-5": {"in": 2.00, "out": 10.00, "cw": 2.50, "cr": 0.10},
    "claude-haiku-5-5": {"in": 0.10, "out": 0.50, "cw": 0.125, "cr": 0.01},  # prompts <= 100k tokens
}


def cost_usd(model: str, usage: dict[str, int]) -> float:
    p = PRICES.get(model)
    if p is None:
        return float("nan")
    return (
        usage.get("input_tokens", 0) * p["in"]
        + usage.get("output_tokens", 0) * p["out"]
        + usage.get("cache_creation_input_tokens", 0) * p["cw"]
        + usage.get("cache_read_input_tokens", 0) * p["cr"]
    ) / 1_000_000
