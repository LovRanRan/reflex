"""Background rewrite (DESIGN §11, D39-D41): compile foreground keyboard steps into background ones.

D21 sent every key and window-level text to the foreground (window to the front + real keyboard /
paste). The ③b probe (§11.1) found background routes; this pass rewrites steps to them at compile time:

  - mapped shortcuts -> clicks on UI elements (menu items, command-bar buttons)       (table, D39)
  - a single key without modifiers -> window-level background key (PostMessage);
    it does not activate the window; a key that lands wrong is caught by the post check  (D39)
    - unless it directly follows a foreground keyboard step (same focus chain)            (D58)
  - window-level typing into Explorer's rename box -> set_value on that box            (D39)
  - window-level typing into Calculator -> `keypad`: one button click per character    (D40)
  - anything else stays foreground (D21)

The table is hand-written for the apps of the resume version, in this machine's UI language (as D14).
User-version upgrade path (D39 option B): unmapped shortcuts mapped once by Claude at compile time.
"""

from __future__ import annotations

import copy
from typing import Any

# (role, label, parent (role, label) or None) - a parent disambiguates a button listed twice (§11.1)
Element = tuple[str, str, "tuple[str, str] | None"]

SHORTCUTS: dict[str, dict[str, list[Element]]] = {
    "notepad.exe": {
        "ctrl+s": [("MenuItem", "File", None), ("MenuItem", "Save", None)],
        "ctrl+h": [("MenuItem", "Edit", None), ("MenuItem", "Replace", None)],          # ⑤ T4
    },
    "explorer.exe": {
        "f2": [("Button", "重命名", None)],
        "ctrl+a": [("Button", "更多选项", None), ("Button", "全部选择", ("AppBar", "FileExplorerCommandBar"))],
        "ctrl+x": [("Button", "剪切", None)],
        "ctrl+c": [("Button", "复制", None)],
        "ctrl+v": [("Button", "粘贴", None)],
        "ctrl+shift+n": [("Button", "新建", None), ("MenuItem", "文件夹", None)],          # ⑤ T5
        "alt+return": [("Button", "更多选项", None), ("Button", "属性", ("AppBar", "FileExplorerCommandBar"))],  # T6
        "alt+enter": [("Button", "更多选项", None), ("Button", "属性", ("AppBar", "FileExplorerCommandBar"))],
    },
}

# a shortcut that opens a name box: wait for it, and the typing that follows goes into it (like F2, D19)
OPENS_BOX: dict[tuple[str, str], tuple[str, str]] = {("explorer.exe", "ctrl+shift+n"): ("Edit", "新建文件夹")}

# Selecting a file: a background click on the ListItem itself is a UIA *Invoke* = OPEN the file
# (T2 compile verify opened scan_001.pdf in Chrome; probe S0). A click on its name cell falls back to a
# PostMessage click that only selects (probe S2, window stays behind). Details view only.
CELL_SELECT: dict[str, tuple[str, str]] = {"explorer.exe": ("Edit", "名称")}

CALC_KEYS = {**{d: n for d, n in zip("0123456789", ["Zero", "One", "Two", "Three", "Four", "Five", "Six",
                                                     "Seven", "Eight", "Nine"])},
             "+": "Plus", "-": "Minus", "*": "Multiply by", "/": "Divide by", "=": "Equals",
             ".": "Decimal separator"}
KEYPADS: dict[tuple[str, str], dict[str, str]] = {("applicationframehost.exe", "Calculator"): CALC_KEYS}


def _target(role: str, label: str, parent: tuple[str, str] | None, app: str | None,
            title: str | None) -> dict[str, Any]:
    path = ([{"role": parent[0], "label": parent[1]}] if parent else []) + [{"role": role, "label": label}]
    return {"role": role, "label": label, "path": path, "window_app": app, "window_title": title}


def _app(s: dict[str, Any]) -> str:
    return ((s.get("target") or {}).get("window_app") or s.get("window_app") or "").lower()


def _last_title(out: list[dict[str, Any]], app: str) -> str | None:
    for s in reversed(out):
        t = s.get("target") or {}
        if _app(s) == app and t.get("window_title"):
            return t["window_title"]
        if s["action"] == "launch":
            return None
    return None


def rewrite(steps: list[dict[str, Any]], notes: list[str]) -> list[dict[str, Any]]:
    """Runs after param substitution (labels / values already hold {param}), before pre / post."""
    out: list[dict[str, Any]] = []
    rename_box: dict[str, Any] | None = None  # the Edit an F2 / 重命名 just opened (D19 expect)
    for k, s in enumerate(steps):
        nxt = steps[k + 1] if k + 1 < len(steps) else None
        a, app = s["action"], _app(s)
        t = s.get("target") or {}
        if a == "click" and t.get("role") == "ListItem" and app in CELL_SELECT \
                and s.get("button", "left") == "left" and s.get("count", 1) == 1:
            role, label = CELL_SELECT[app]
            cell = {"role": role, "label": label,
                    "path": [{"role": "ListItem", "label": t["label"]}, {"role": role, "label": label}],
                    "window_app": t.get("window_app"), "window_title": t.get("window_title")}
            out.append({**s, "target": cell})
            notes.append(f"seq {s['src_seq']}: click {t['label']} -> its {label} cell (select, not open) (D39)")
            continue
        if a == "key":
            key = s["value"].lower()
            if key == "ctrl+a" and rename_box and nxt and nxt["action"] in ("type_text", "set_value"):
                notes.append(f"seq {s['src_seq']}: ctrl+a in the rename box dropped (set_value overwrites)")
                continue
            els = SHORTCUTS.get(app, {}).get(key)
            if els:
                new = [{"action": "click", "count": 1, "button": "left",
                        "target": _target(r, l, p, s.get("window_app"), s.get("window_title")),
                        "src_seq": list(s["src_seq"])} for r, l, p in els]
                if s.get("expect"):  # F2 waited for the rename box; the button opens the same box
                    new[-1]["expect"] = s["expect"]
                box = OPENS_BOX.get((app, key))
                if box:  # T5: Ctrl+Shift+N opens a name box called '新建文件夹'
                    new[-1]["expect"] = _target(box[0], box[1], None, s.get("window_app"), s.get("window_title"))
                    rename_box = new[-1]["expect"]
                out += new
                notes.append(f"seq {s['src_seq']}: {s['value']} -> click " + " > ".join(l for _, l, _ in els) + " (D39)")
            elif "+" not in key and out and _app(out[-1]) == app and (out[-1]["action"] == "type_text" or (
                    out[-1]["action"] == "key" and not out[-1].get("bg"))):
                # D58: right after foreground typing / a foreground key, the key continues the same
                # focus chain (Return in a Save As box): a window-level key goes to the wrong window
                out.append(s)
                notes.append(f"seq {s['src_seq']}: {s['value']} follows a foreground keyboard step -> foreground (D58)")
            elif "+" not in key:
                out.append({**s, "bg": True})
                notes.append(f"seq {s['src_seq']}: {s['value']} -> window-level background key (D39)")
            else:
                out.append(s)
                notes.append(f"seq {s['src_seq']}: {s['value']} has no background route -> foreground (D21)")
            if s.get("expect") and s["expect"].get("role") == "Edit":
                rename_box = s["expect"]
            continue
        if a == "set_value" and rename_box is not None and out and out[-1].get("expect") is rename_box:
            # T5: the recorder saw the typing land in a generic name cell (Edit '名称'): it went into the box
            out.append({"action": "set_value", "target": copy.deepcopy(rename_box), "value": s["value"],
                        "rename_box": True, "src_seq": list(s["src_seq"])})
            notes.append(f"seq {s['src_seq']}: typing into the new name box -> set_value on it (D39)")
            rename_box = None
            continue
        if a == "type_text":
            title = _last_title(out, app)
            pad = KEYPADS.get((app, title or ""))
            if pad:
                out.append({"action": "keypad", "value": s["value"], "keys": pad, "window_app": s.get("window_app"),
                            "window_title": title, "src_seq": list(s["src_seq"])})
                notes.append(f"seq {s['src_seq']}: typing into {title} -> keypad button clicks (D40)")
                continue
            if rename_box is not None and out and out[-1].get("expect") is rename_box:
                # the box's name follows its text (D19), so the post is checked by the NEW name (compiler)
                out.append({"action": "set_value", "target": copy.deepcopy(rename_box), "value": s["value"],
                            "rename_box": True, "src_seq": list(s["src_seq"])})
                notes.append(f"seq {s['src_seq']}: typing into the rename box -> set_value (D39)")
                rename_box = None
                continue
            out.append(s)
            notes.append(f"seq {s['src_seq']}: window-level typing has no background route -> foreground (D21)")
            continue
        out.append(s)
    # a rename committed with Return must show the file under its new name (not just "next step exists")
    for k in range(1, len(out)):
        prev, s = out[k - 1], out[k]
        if s["action"] == "key" and s.get("bg") and s["value"].lower() in ("return", "enter") \
                and prev.get("rename_box"):
            s["expect"] = {"role": "ListItem", "label": prev["value"], "path": [],
                           "window_app": prev["target"]["window_app"], "window_title": prev["target"]["window_title"]}
    return out
