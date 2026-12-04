"""Compiler: record.jsonl (one recorded cold-start run) -> skill JSON (docs/DESIGN_SKILL_REPLAY.md).

Rules implemented (decision ids from the design doc):
  - drop non-UI actions: screenshot / wait / zoom / mouse_move / cursor_position       (Q1)
  - collapse app-launch actions (Win+R, Start-menu search, Win+E) into one `launch`      (D6)
  - target = recorded element, climbed out of Text/Image (and Edit inside a ListItem)    (D2)
  - typing -> `set_value` on the box the text went into; trailing "\n" -> extra Enter   (D15)
  - a click / Ctrl+A right before a set_value on the same box is dropped (set_value overwrites)
  - params replaced in values AND target labels, longest first; equal values = error    (D12, D14)
  - pre = exists(target); post(i) = pre(i+1); set_value adds value_equals               (D4, D15)
  - timeouts 3 s / 5 s (next step in another window) / 10 s (launch)                    (D5)
  - manual clean-up is explicit and reproducible: --drop <seq,...>                       (D10)
  - last step inside a dialog also waits for the dialog to close (window_gone)           (D28)
  - a typed number seen on screen -> `read` step + {$var} (spec found by --probe-reads)  (D37)
  - foreground keyboard steps -> background routes (reflex_replay/background.py)             (D39-D41)
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from . import background as bg_mod
from . import reads as reads_mod

SKIP = {"screenshot", "wait", "zoom", "mouse_move", "cursor_position"}
CLICKS = {"left_click": 1, "double_click": 2, "triple_click": 3, "right_click": 1, "middle_click": 1}
LAUNCHER_APPS = {"searchhost.exe", "startmenuexperiencehost.exe", "shellexperiencehost.exe"}
LAUNCHER_TITLES = {"运行", "run", "program manager", "搜索", "search", "开始", "start"}
CLIMB_FROM = {"Text", "Image"}
CLIMB_TO = {"ListItem", "Button", "SplitButton", "MenuItem", "TreeItem", "TabItem", "Hyperlink",
            "CheckBox", "RadioButton", "DataItem"}
PATH_KEEP = 4
ADDRESS_LABELS = {"地址栏", "address", "address bar"}
EDIT_KEYS = {"ctrl+a", "return", "enter", "escape", "backspace"}  # absorbed inside a launch block


class CompileError(Exception):
    pass


# ---------------- helpers ----------------
def _win(r: dict[str, Any]) -> dict[str, Any]:
    return ((r.get("before") or {}).get("window") or (r.get("after") or {}).get("window") or {})


def _is_launcher(r: dict[str, Any]) -> bool:
    """Keys are judged by the key itself: the recorded foreground window is unreliable during
    window transitions (seen: 'Program Manager' / '运行' while Explorer was opening)."""
    w = _win(r)
    app, title = (w.get("app") or "").lower(), (w.get("title") or "").strip().lower()
    if r["name"] == "key":
        return r["args"].get("text", "").lower() in {"super+r", "win+r", "super", "win"}
    if r["name"] in CLICKS and not (r.get("before") or {}).get("element"):
        return True  # taskbar / desktop click with no element
    return app in LAUNCHER_APPS or title in LAUNCHER_TITLES


def _exe_from(text: str) -> str:
    word = text.strip().split()[0] if text.strip() else ""
    return word if "." in word else f"{word}.exe"


def _args_from(text: str) -> list[str]:
    """'notepad D:\\x\\report.txt' typed into Run -> ['D:\\x\\report.txt'] (⑤ T4: the file must
    still be opened on replay); surrounding quotes are dropped."""
    parts = text.strip().split(None, 1)
    return [parts[1].strip().strip('"')] if len(parts) > 1 and parts[1].strip() else []


def _target_from_click(before: dict[str, Any]) -> dict[str, Any]:
    el, path = before["element"], before.get("path") or []
    i = len(path) - 1
    if path and (path[i]["role"] in CLIMB_FROM or path[i]["role"] == "Edit"):
        for j in range(i - 1, max(-1, i - 3), -1):
            if path[j]["role"] in CLIMB_TO and (path[i]["role"] != "Edit" or path[j]["role"] == "ListItem"):
                i = j
                break
    node = path[i] if path else {"role": el["role"], "label": el["label"]}
    return _target(node["role"], node["label"], path[: i + 1], before["window"])


def _target(role: str, label: str | None, path: list[dict[str, Any]], win: dict[str, Any]) -> dict[str, Any]:
    return {"role": role, "label": label,
            "path": [{"role": p["role"], "label": p["label"]} for p in path[-PATH_KEEP:]],
            "window_app": win.get("app"), "window_title": win.get("title")}


def _prev_window(recs: list[dict[str, Any]], i: int) -> dict[str, Any] | None:
    """The window in front just before recs[i]: the previous action's window."""
    for r in reversed(recs[:i]):
        w = (r.get("after") or {}).get("window") or (r.get("before") or {}).get("window")
        if w and w.get("app"):
            return w
    return None


def _typed_box(after: dict[str, Any]) -> dict[str, Any] | None:
    into = after.get("typed_into") or []
    for role in ("Edit", "Document"):
        for e in into:
            if e["role"] == role:
                return e
    return into[0] if into else None


def _same(a: dict[str, Any] | None, b: dict[str, Any] | None) -> bool:
    return bool(a and b and a["role"] == b["role"] and a["label"] == b["label"]
                and a.get("window_app") == b.get("window_app"))


def _rewrite_explorer_nav(steps: list[dict[str, Any]], notes: list[str]) -> list[dict[str, Any]]:
    """[ctrl+l] [ctrl+a] (set_value on address bar | type_text in explorer) Return -> launch.
    Background Return is silently ignored when the address bar has no keyboard focus (T2 replay)."""
    def is_addr_write(s):
        # D17 only for Explorer and a FOLDER: with Edge's address bar it once became
        # 'launch explorer.exe page.html', which opened the page in the default browser (Chrome)
        if re.search(r"\.[A-Za-z0-9]{1,5}$", s.get("value") or ""):
            return False  # a file, not a folder
        if s["action"] == "set_value":
            return (s["target"]["label"] or "").lower() in ADDRESS_LABELS \
                and (s["target"].get("window_app") or "").lower() == "explorer.exe"
        return s["action"] == "type_text" and (s.get("window_app") or "").lower() == "explorer.exe" \
            and re.match(r"^[A-Za-z]:\\", s["value"] or "")

    out: list[dict[str, Any]] = []
    k = 0
    while k < len(steps):
        j = k
        while j < len(steps) and steps[j]["action"] == "key" and steps[j]["value"].lower() in {"ctrl+l", "ctrl+a"} \
                and (steps[j].get("window_app") or "").lower() == "explorer.exe":
            j += 1
        if j + 1 < len(steps) and is_addr_write(steps[j]) and steps[j + 1]["action"] == "key" \
                and steps[j + 1]["value"].lower() in {"return", "enter"}:
            path = steps[j]["value"]
            seqs = [q for st in steps[k:j + 2] for q in st["src_seq"]]
            if out and out[-1]["action"] == "launch" and out[-1]["value"] == "explorer.exe" and not out[-1].get("args"):
                out[-1]["args"] = [path]; out[-1]["src_seq"] += seqs   # Win+E then navigate -> one launch
            else:
                out.append({"action": "launch", "value": "explorer.exe", "args": [path], "src_seq": seqs})
            notes.append(f"seq {seqs}: explorer address-bar navigation -> launch explorer.exe <path> (D17)")
            k = j + 2
            continue
        out.append(steps[k]); k += 1
    return out


BROWSERS = {"msedge.exe", "chrome.exe", "firefox.exe", "brave.exe"}


def _rewrite_browser_nav(steps: list[dict[str, Any]], notes: list[str]) -> list[dict[str, Any]]:
    """D77: in a browser, [ctrl+l / click address bar] (type_text | set_value) Return -> launch <browser> <url>.
    The browser is named explicitly, so the page never goes to the default browser; no foreground keys."""
    def app_of(s):
        """the browser, only for its MAIN window - its Save as dialog belongs to the same process"""
        app = ((s.get("target") or {}).get("window_app") or s.get("window_app") or "").lower()
        title = re.sub("[\u200b\u200c\u200d\u2060\ufeff]", "", _title(s) or "")
        return app if re.search(r"Microsoft ?Edge|Google Chrome|Mozilla Firefox|Brave", title) else ""

    out: list[dict[str, Any]] = []
    k = 0
    while k < len(steps):
        j, br = k, None
        while j < len(steps) and app_of(steps[j]) in BROWSERS and (
                (steps[j]["action"] == "key" and steps[j]["value"].lower() in {"ctrl+l", "ctrl+a", "alt+d", "f6"})
                or (steps[j]["action"] == "click" and (steps[j]["target"].get("role") == "Edit"))):
            br = app_of(steps[j]); j += 1
        w = steps[j] if j < len(steps) else None
        if w and w["action"] in ("type_text", "set_value") and app_of(w) in BROWSERS and (br is None or app_of(w) == br) \
                and (j > k or w["action"] == "set_value") and j + 1 < len(steps) \
                and steps[j + 1]["action"] == "key" and steps[j + 1]["value"].lower() in {"return", "enter"} \
                and re.match(r"^([A-Za-z]:\\|https?://|file:|www\.|\{)", w["value"] or ""):
            exe = br or app_of(w)
            seqs = [q for st in steps[k:j + 2] for q in st["src_seq"]]
            if out and out[-1]["action"] == "launch" and out[-1]["value"].lower() == exe and not out[-1].get("args"):
                out[-1]["args"] = [w["value"]]; out[-1]["src_seq"] += seqs
            else:
                out.append({"action": "launch", "value": exe, "args": [w["value"]], "src_seq": seqs})
            notes.append(f"seq {seqs}: browser address bar -> launch {exe} <url> (D77)")
            k = j + 2
            continue
        out.append(steps[k]); k += 1
    return out


# ---------------- params (D12 / D14) ----------------
def _check_params(params: dict[str, str]) -> list[tuple[str, str]]:
    vals = list(params.values())
    dup = {v for v in vals if vals.count(v) > 1}
    if dup:
        raise CompileError(f"params share a value {sorted(dup)} - ambiguous, record with distinct values")
    order = list(params.items())
    # D79: a path param also stands for its folder and its file name (navigate to the folder, then
    # double-click the file - T10). Added only when unambiguous: no clash with another value.
    taken = set(vals)
    for k, v in params.items():
        if not re.search(r"[\\/]", v or ""):
            continue
        d, n = re.split(r"[\\/](?=[^\\/]*$)", v.rstrip("\\/"))[0], re.split(r"[\\/]", v.rstrip("\\/"))[-1]
        for sub, val in (("dir", d), ("name", n)):
            if val and len(val) > 2 and val not in taken:
                order.append((f"{k}:{sub}", val)); taken.add(val)
    return sorted(order, key=lambda kv: -len(kv[1]))  # longest first


def _sub(s: str | None, order: list[tuple[str, str]], used: set[str]) -> str | None:
    if not s:
        return s
    out, i = [], 0
    while i < len(s):  # single left-to-right pass so a replaced span is never re-replaced
        for name, val in order:
            if val and s.startswith(val, i):
                out.append("{" + name + "}"); used.add(name.split(":")[0]); i += len(val)
                break
        else:
            out.append("{" if s[i] == "{" else "}" if s[i] == "}" else s[i]); i += 1
    return "".join(out)


# ---------------- main ----------------
def compile_record(record_path: Path, skill_id: str, params: dict[str, str], drop: set[int] = frozenset(),
                   irreversible: set[int] = frozenset(), final_post: list[dict] | None = None,
                   reads: list[dict[str, Any]] | None = None, background: bool = True,
                   ) -> tuple[dict[str, Any], list[str]]:
    recs = [json.loads(l) for l in record_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    recs = [r for r in recs if r["name"] not in SKIP and r["seq"] not in drop
            and str(r.get("status", "ok")).startswith("ok")]
    notes: list[str] = []

    # 1) raw steps (+ launch collapsing)
    steps: list[dict[str, Any]] = []
    i = 0
    while i < len(recs):
        r = recs[i]
        is_win_e = r["name"] == "key" and r["args"].get("text", "").lower() in {"win+e", "super+e"}
        if is_win_e or _is_launcher(r):
            block, exe, run_args = [], None, []
            if is_win_e:
                block, exe, i = [r], "explorer.exe", i + 1
            else:
                while i < len(recs) and (_is_launcher(recs[i]) or (
                        block and recs[i]["name"] == "key"
                        and recs[i]["args"].get("text", "").lower() in EDIT_KEYS)):
                    if recs[i]["name"] == "type":
                        exe = _exe_from(recs[i]["args"].get("text", ""))
                        run_args = _args_from(recs[i]["args"].get("text", ""))
                    block.append(recs[i]); i += 1
            typed_in_run = any(b["name"] == "type" and (_win(b).get("title") or "").strip().lower() in {"运行", "run"}
                               for b in block)
            nxt_app = next((_win(x).get("app") for x in recs[i:] if _win(x).get("app")
                            and (_win(x).get("app") or "").lower() not in LAUNCHER_APPS
                            and (_win(x).get("title") or "").strip().lower() not in LAUNCHER_TITLES), None)
            prev_app = next((_app(st) for st in reversed(steps) if _app(st)), None)
            if not exe and steps and steps[-1]["action"] == "launch":
                exe = steps[-1]["value"]  # trailing launcher noise (e.g. Enter in Run) -> same launch
            elif exe and not typed_in_run and nxt_app and nxt_app.lower().endswith(".exe"):
                # D66: a name typed into Start search is a display name ('Paint'), not a program:
                # launch the process whose window came up next (mspaint.exe)
                notes.append(f"seq {[b['seq'] for b in block]}: searched {exe!r} -> launch {nxt_app}")
                exe, run_args = nxt_app, []
            if not exe and all(b["name"] in CLICKS for b in block) and prev_app and nxt_app \
                    and nxt_app.lower() == prev_app.lower():
                # D66: a 'desktop' click mid-task that changes nothing: a popup list the recorder could
                # not see (Save as type dropdown -> recorded as the desktop icon under it). Dropped;
                # if it mattered, the clean-up verification catches it.
                notes.append(f"seq {[b['seq'] for b in block]}: click on desktop/shell mid-task in {prev_app} "
                             "-> dropped (popup the recorder could not see)")
                continue
            if not exe and nxt_app and nxt_app.lower().endswith(".exe"):
                notes.append(f"seq {[b['seq'] for b in block]}: started from Start menu -> launch {nxt_app} (D66)")
                exe = nxt_app
            if not exe:
                raise CompileError(f"launch block seq {[b['seq'] for b in block]} has no typed program name")
            if steps and steps[-1]["action"] == "launch" and steps[-1]["value"] == exe:
                steps[-1]["src_seq"] += [b["seq"] for b in block]  # retried launch -> one step
                if run_args:
                    steps[-1]["args"] = run_args
            else:
                steps.append({"action": "launch", "value": exe, "src_seq": [b["seq"] for b in block],
                              **({"args": run_args} if run_args else {})})
            continue

        n = r["name"]
        if n in CLICKS:
            b = r.get("before") or {}
            if not b.get("element"):
                raise CompileError(f"seq {r['seq']}: click with no element captured - drop it or re-record")
            tgt = _target_from_click(b)
            raw_path = b.get("path") or []
            if tgt["role"] == "ComboBox":
                combo_tgt = tgt
            elif len(raw_path) >= 2 and raw_path[-2].get("role") == "ComboBox":  # its drop-down button (Word)
                lbl = raw_path[-2].get("label")
                combo_tgt = _target("ComboBox", lbl, [{"role": "ComboBox", "label": lbl}], _win(r))
            else:
                combo_tgt = None
            later = [x for x in recs if x["seq"] > r["seq"]][:2]  # D69: value read before each of the next 2
            seen = [x for x in later if combo_tgt and (x.get("combo_before") or {}).get("label") == combo_tgt["label"]]
            nxt_r = seen[-1] if seen else None
            if n == "left_click" and combo_tgt and nxt_r and nxt_r["combo_before"].get("value"):
                # D69: click a combo box, pick from its (unrecorded) list -> select that option directly
                steps.append({"action": "set_value", "target": combo_tgt, "value": nxt_r["combo_before"]["value"],
                              "combo": True, "src_seq": [r["seq"]]})
                notes.append(f"seq {r['seq']}: combo box {combo_tgt['label']!r} -> select {nxt_r['combo_before']['value']!r} (D69)")
            else:
                st = {"action": "click", "count": CLICKS[n], "button": "right" if n == "right_click" else "left",
                      "target": tgt, "src_seq": [r["seq"]]}
                if tgt["role"] == "CheckBox" and (r.get("after") or {}).get("checked") in (0, 1):
                    st["want_checked"] = r["after"]["checked"]  # D78: set the box to this, not "toggle"
                steps.append(st)
        elif n == "type":
            text = r["args"].get("text", "")
            enter = text.endswith("\n")
            box = _typed_box(r.get("after") or {})
            win = (r.get("after") or {}).get("window") or {}
            nv = lambda v: (v or "").replace("\r\n", "\n").replace("\r", "\n").strip()  # noqa: E731
            if box and box.get("value") is not None and nv(box["value"]) != nv(text):
                # D88: the box holds MORE than what was typed (text added to a document, after Ctrl+End):
                # set_value would replace everything (the MCP test wiped todo.txt) -> paste at the caret
                notes.append(f"seq {r['seq']}: typed into a box that already had text -> type_text at the caret (D88)")
                box = None
            start = _prev_window(recs, i)
            if start and (enter or not box):
                # D60: typing happens in the window in front BEFORE it; `after` can be another window
                # when the text ends with Enter (Save as closes -> the editor was recorded)
                win = start
            if box and (box["label"] or "").strip() == text.strip():
                # label == typed text: a dynamic label (e.g. Explorer rename box) cannot be found again
                notes.append(f"seq {r['seq']}: box label changes with its value -> window-level type_text")
                box = None
            if box:
                tgt = _target(box["role"], box["label"], [{"role": box["role"], "label": box["label"]}], win)
                steps.append({"action": "set_value", "target": tgt, "value": text.rstrip("\n"),
                              "src_seq": [r["seq"]]})
            else:
                if not any(f"seq {r['seq']}:" in n for n in notes):
                    notes.append(f"seq {r['seq']}: no box found for typed text -> window-level type_text")
                steps.append({"action": "type_text", "value": text.rstrip("\n"),
                              "window_app": win.get("app"), "window_title": win.get("title"),
                              "src_seq": [r["seq"]]})
            if enter:
                steps.append({"action": "key", "value": "Return", "window_app": win.get("app"),
                              "window_title": win.get("title"), "src_seq": [r["seq"]]})
        elif n == "key":
            w = (r.get("before") or {}).get("window") or {}
            steps.append({"action": "key", "value": r["args"]["text"], "window_app": w.get("app"),
                          "window_title": w.get("title"), "src_seq": [r["seq"]]})
        else:
            notes.append(f"seq {r['seq']}: unsupported action {n!r} kept as-is")
            steps.append({"action": n, "args": r["args"], "src_seq": [r["seq"]]})
        i += 1

    # 1b) D17: Explorer address-bar navigation -> `launch explorer.exe <path>` (one background step)
    steps = _rewrite_explorer_nav(steps, notes)
    steps = _rewrite_browser_nav(steps, notes)  # D77

    # 2) drop click / Ctrl+A right before set_value on the same box
    kept: list[dict[str, Any]] = []
    for k, s in enumerate(steps):
        nxt = steps[k + 1] if k + 1 < len(steps) else None
        if nxt and nxt["action"] == "set_value":
            if s["action"] == "click" and s["button"] == "left" and (
                    _same(s["target"], nxt["target"]) or s["target"]["path"][-1:] == nxt["target"]["path"][-1:]):
                notes.append(f"seq {s['src_seq']}: click before set_value dropped"); continue
            if s["action"] == "key" and s["value"].lower() == "ctrl+a":
                notes.append(f"seq {s['src_seq']}: ctrl+a before set_value dropped"); continue
        kept.append(s)
    steps = kept

    # 2b) D19: F2 after clicking a ListItem opens a rename box asynchronously -> the next steps
    #     must wait for it (T2 replays 3-5 raced: Ctrl+A hit the file list before the box existed)
    for k in range(1, len(steps)):
        s, prev = steps[k], steps[k - 1]
        if s["action"] == "key" and s["value"].lower() == "f2" and prev["action"] == "click" \
                and prev["target"]["role"] == "ListItem":
            # the rename box is an Edit whose name = its current text = the old file name
            # (the always-present name cell is Edit '名称', so it cannot satisfy this check)
            s["expect"] = _target("Edit", prev["target"]["label"],
                                  [{"role": "Edit", "label": prev["target"]["label"]}],
                                  {"app": prev["target"]["window_app"], "title": prev["target"]["window_title"]})

    # 3) params
    order, used = _check_params(params), set()
    for s in steps:
        if "value" in s and s["action"] in {"set_value", "type_text"}:
            s["value"] = _sub(s["value"], order, used)
        if s.get("args"):
            s["args"] = [_sub(x, order, used) for x in s["args"]]
        for t in (s.get("target"), s.get("expect")):
            if not t:
                continue
            t["label"] = _sub(t["label"], order, used)
            for p in t["path"]:
                p["label"] = _sub(p["label"], order, used)
    unused = [k for k in params if k not in used]
    for k in unused:
        notes.append(f"WARNING param {k!r} never appears in values or labels -> removed")
    out_params = {k: "str" for k in params if k not in unused}

    # 3a) D39-D41: foreground keyboard steps -> background routes (menu / command-bar clicks,
    #     window-level single keys, set_value into the rename box, calculator keypad)
    if background:
        steps = bg_mod.rewrite(steps, notes)

    # 3b) D37: typed numbers that came off the screen -> read step + {$var}
    if reads:
        steps = reads_mod.insert(steps, reads, notes)

    # 4) pre / post / timeouts / side effects
    seen_titles: set[str] = set()
    for k, s in enumerate(steps):
        if _title(s):
            seen_titles.add(_title(s))
        s["pre"] = [{"exists": "@target"}] if s.get("target") else []
        nxt = steps[k + 1] if k + 1 < len(steps) else None
        post: list[dict[str, Any]] = []
        if s["action"] == "set_value" and s.get("rename_box"):
            # D19: the rename box is named after its text -> after the write it is found by the new name
            post.append({"exists": {**s["target"], "label": s["value"],
                                    "path": [{"role": s["target"]["role"], "label": s["value"]}]}})
        elif s["action"] == "set_value":
            post.append({"value_equals": ["@target", s["value"]]})
        if s["action"] == "launch" and s.get("args") and s["value"] == "explorer.exe":
            post.append({"folder_open": s["args"][0]})  # D17: wait for the folder window itself
        if s.get("expect"):
            post.append({"exists": s.pop("expect")})
        if nxt and nxt.get("target"):
            post.append({"exists": nxt["target"]})
        elif nxt and nxt["action"] in ("key", "type_text") and nxt.get("window_title") \
                and s["action"] != "launch" \
                and nxt["window_title"] not in seen_titles \
                and nxt["window_title"].strip().lower() not in LAUNCHER_TITLES \
                and (nxt.get("window_app") or "").lower() not in LAUNCHER_APPS:
            # D62: the next keyboard step works in a window that first appears now (Save as after
            # Ctrl+Shift+S) and has no target to wait for -> wait for the window, else its keys race
            # ahead and land in the editor. Only NEW titles: an editor title can carry param text. Not after
            # a launch: D61 waits for the new window, and a browser's title is the page's (T8).
            post.append({"window_title_contains": nxt["window_title"]})
        if nxt and nxt["action"] == "read" and k + 2 < len(steps) and steps[k + 2].get("target"):
            # a read changes nothing on screen -> chain through it as well (else the launch
            # before it would no longer wait for its own window, T3)
            post.append({"exists": steps[k + 2]["target"]})
        if not nxt and final_post:
            post.extend(final_post)
        s["post"] = [c for i, c in enumerate(post) if c not in post[:i]]  # same check twice = 2 snapshots
        if s["action"] == "set_value" and nxt and nxt["action"] == "click" and s.get("target") \
                and nxt.get("target") and nxt["target"].get("role") == "Button" \
                and nxt["target"].get("window_title") == s["target"].get("window_title"):
            # D70: a value written by UIA and a button clicked right after (dialog OK): the app may
            # still be processing the value (Paint linked Vertical to Horizontal after OK fired -> the
            # resize was lost 1 in 2) -> wait for the window's fields to settle first
            s["settle"] = True
        if ((s["action"] in ("click", "set_value") and s.get("target")) or s["action"] == "launch") and nxt \
                and nxt["action"] in ("key", "type_text") and not nxt.get("target"):
            # D72: the next step is keyboard input with no target to wait for -> let this window settle
            # first (Paint applied the resize after its dialog closed; Ctrl+Shift+S saved the old image)
            s["settle"] = True
        if s["action"] == "launch":
            s["timeout_ms"] = 10000
        elif nxt and nxt.get("target") and s.get("target") and \
                nxt["target"]["window_title"] != s["target"]["window_title"]:
            s["timeout_ms"] = 5000
        elif s["action"] == "key" and "+" in s["value"] and any("exists" in c for c in s["post"]):
            s["timeout_ms"] = 6000  # a shortcut opening a dialog / print preview (Edge: >3 s right after start)
        else:
            s["timeout_ms"] = 3000
        if set(s["src_seq"]) & set(irreversible) and s["action"] not in {"set_value", "type_text", "read", "keypad"}:
            s["side_effect"] = "irreversible"
        else:
            s["side_effect"] = "reversible" if s["action"] in {"set_value", "type_text", "keypad"} else "none"

    add_dialog_gone(steps, _navigated_titles(recs))

    first_app = next((s["target"]["window_app"] for s in steps if s.get("target")), None)
    skill = {
        "skill_id": skill_id, "version": 1,
        "app_fingerprint": {"process": first_app},
        "params": out_params, "confirm": "ask",
        "compiled_from": str(record_path).replace("\\", "/"),
        "dropped_seq": sorted(drop),
        **({"reads": reads} if reads else {}),
        "steps": steps,
        "stats": {"runs": 0, "success": 0, "last_verified": None},
    }
    if not steps or steps[-1]["post"] == []:
        notes.append("WARNING last step has no post check - pass final_post (e.g. file_exists)")
    return skill, notes


def _title(s: dict[str, Any]) -> str | None:
    t = s.get("target") or {}
    return t.get("window_title") or s.get("window_title")


def _app(s: dict[str, Any]) -> str | None:
    t = s.get("target") or {}
    return t.get("window_app") or s.get("window_app")


def _navigated_titles(recs: list[dict[str, Any]]) -> set[str]:
    """Titles that only ever belonged to an app's FIRST window: the same window after navigating
    (T5: double-click into 'Archive 2026' renames the Explorer window) - not a dialog (D28)."""
    first: dict[str, Any] = {}
    wins: dict[str, set[Any]] = {}
    for r in recs:
        for side in ("before", "after"):
            w = (r.get(side) or {}).get("window") or {}
            app, title, wid = (w.get("app") or "").lower(), w.get("title"), w.get("window_id")
            if not (app and title and wid is not None):
                continue
            first.setdefault(app, wid)
            wins.setdefault(title, set()).add((app, wid))
    return {t for t, ws in wins.items() if all(first.get(app) == wid for app, wid in ws)}


def add_dialog_gone(steps: list[dict[str, Any]], same_window: set[str] | None = None) -> list[str]:
    """D28: the last step done inside a dialog must also see the dialog close.
    A dialog = a window title of an app that is not the first title seen for that app.
    Without it T1's final Enter passed on file_exists alone while a 'replace?' dialog sat open.
    Steps without a title inherit the previous step's title (same app). Idempotent.
    The first title seen right after a launch is a main window too (T2's second Explorer window is
    not a dialog: a window_gone on it would fail every replay)."""
    first: dict[str, str] = {}
    mains: dict[str, set[str]] = {}
    titles: list[str | None] = []
    prev_t, prev_app = None, None
    after_launch = False
    for s in steps:
        t, app = _title(s), _app(s)
        if t is None and s["action"] != "launch" and app and app == prev_app:
            t = prev_t
        titles.append(t)
        if t and app and app not in first:
            first[app] = t
        if t and app and after_launch:
            mains.setdefault(app, set()).add(t)
        if s["action"] == "launch":
            after_launch = True
        elif t:
            after_launch = False
        prev_t, prev_app = (t, app) if s["action"] != "launch" else (None, None)
    added = []
    for k, s in enumerate(steps):
        t, app = titles[k], _app(s)
        if not t or not app or first.get(app) == t or t in mains.get(app, ()) or t in (same_window or ()):
            continue
        nxt_t = titles[k + 1] if k + 1 < len(steps) else None
        if nxt_t == t:
            continue
        chk = {"window_gone": {"title": t, "app": app}}
        if chk not in s.setdefault("post", []):
            s["post"].append(chk)
            added.append(f"step {k}: + window_gone {t!r}")
    return added


def describe(skill: dict[str, Any]) -> str:
    """One line per step, for manual review."""
    rows = []
    for k, s in enumerate(skill["steps"]):
        t = s.get("target")
        what = f"{t['role']} {t['label']!r} @ {t['window_title']!r}" if t else (s.get("window_app") or "")
        val = s.get("value", "") + (" " + " ".join(s["args"]) if s.get("args") else "")
        if s["action"] == "read":
            val = "-> {" + reads_mod.VAR_PREFIX + s["var"] + "}"
        val = (val[:40] + "…") if isinstance(val, str) and len(val) > 40 else val
        act = s["action"] + ("·bg" if s.get("bg") else "")
        rows.append(f"{k:>2}  seq{str(s['src_seq']):<14} {act:<10} {what}"
                    f"{'  = ' + repr(val) if val else ''}  [{s['side_effect']}, {s['timeout_ms']}ms]")
    return "\n".join(rows)
