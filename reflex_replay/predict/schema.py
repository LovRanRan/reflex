"""JSON schema of one plan segment, for structured outputs (output_config.format).

With it the API guarantees a reply that parses and has the segment's shape, so no call is lost to stray text:
in the 2026-12-06 smoke run Sonnet 5.5 often wrote '<invoke ...>' markup before the JSON, and sometimes
instead of it. The reply format itself is unchanged (planner.SYSTEM / plan.py); validate() still checks what
a schema cannot say (step count, which actions need a value, variables, pairs of exactly two).

On by default (Planner(structured=True), decided after full run v1, 2026-12-06): without it 41-56% of Sonnet 5.5
replies carried such markup and 1 in 10 of R's held no JSON at all, a call lost each time. The first property is
an optional "note" (one sentence on what the model sees and why these steps): in smoke run 2 the arm without
expectations looped on L1 once replies could hold nothing but JSON, with no room for a sentence of reasoning first.
Since full run v2 the note also goes into the history the next calls see (executor.py): when it was only
logged, models wrote what they had read into it instead of a read step, forgot it and looped (BENCH_WEB §7.2).

Built from the driver's ACTIONS / PREDICATES / TARGET_KEYS. Argument shapes of the predicates are listed
here by name; a predicate not listed takes a string.
"""

from __future__ import annotations

from typing import Any

STR: dict[str, Any] = {"type": "string"}
NULLABLE_STR: dict[str, Any] = {"anyOf": [STR, {"type": "null"}]}
TARGET_REF: dict[str, Any] = {"$ref": "#/$defs/target"}

TARGET_ARG = {"exists", "gone"}                      # target or "@target"
PAIR = {"value_equals", "value_contains", "count"}   # [target or "@target", text or n]
TEXT_PAIR = {"file_contains", "file_last_line"}      # [path, text]
OBJECT_ARG = {"window_gone": ("title", "app")}       # {title, app}


def _obj(props: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


def _key_schema(key: str) -> dict[str, Any]:
    if key == "within":  # browser: {"role", "label"} or {"role", "text"}
        return _obj({"role": STR, "label": NULLABLE_STR, "text": STR}, ["role"])
    return STR


def _pred_arg(kind: str) -> dict[str, Any]:
    if kind in TARGET_ARG:
        return {"anyOf": [{"type": "string", "enum": ["@target"]}, TARGET_REF]}
    if kind in PAIR:
        return {"type": "array", "items": {"anyOf": [TARGET_REF, STR, {"type": "integer"}]}}
    if kind in TEXT_PAIR:
        return {"type": "array", "items": STR}
    if kind in OBJECT_ARG:
        return _obj({k: STR for k in OBJECT_ARG[kind]}, list(OBJECT_ARG[kind]))
    return STR


def segment_schema(driver: Any, expectations: bool = True) -> dict[str, Any]:
    keys = list(driver.TARGET_KEYS)
    target = _obj({"role": STR, "label": NULLABLE_STR, **{k: _key_schema(k) for k in keys}}, ["role", "label"])
    step: dict[str, Any] = {"action": {"type": "string", "enum": list(driver.ACTIONS)}, "target": TARGET_REF,
                            "value": STR, "var": STR}
    if expectations:
        step["expect"] = {"type": "array",
                          "items": {"anyOf": [_obj({k: _pred_arg(k)}, [k]) for k in driver.PREDICATES]}}
    step["side_effect"] = {"type": "string", "enum": ["none", "irreversible"]}
    if expectations:
        step["timeout_s"] = {"type": "number"}
    step.update({k: STR for k in keys if _key_schema(k) is STR})  # step-level keys (desktop: window_app)
    # "expect" required with expectations (read writes []): left optional, the model dropped it on a radio click
    # and repeated the same reply after the correction (smoke 2026-12-06), though the prompt says every step has one
    top: dict[str, Any] = {"note": STR,  # first: the reply's reasoning room, generated before the steps
                           "steps": {"type": "array",
                                     "items": _obj(step, ["action", "expect"] if expectations else ["action"])},
                           "done": {"type": "boolean"}}
    if expectations:
        top["then"] = STR
    top["answer"] = STR
    return {**_obj(top, ["steps", "done"]), "$defs": {"target": target}}


def output_config(driver: Any, expectations: bool = True) -> dict[str, Any]:
    return {"format": {"type": "json_schema", "schema": segment_schema(driver, expectations)}}
