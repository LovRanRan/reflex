"""Desktop generalisation tasks D1-D3 (DESIGN_PREDICTIVE §7 G1, Roadmap 4.⑦). FROZEN 2026-12-06: change nothing
here after the first real run.

None of them was ever recorded, learned or used to fix the replayer. One parameter set. Judged by the files on
disk, never by what the arm says. Everything happens in <sandbox>/d1..d3.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from reflex_replay.bench import _norm, _reset_dir, _xlsx, sandbox

GUI_ONLY = " Use the graphical interface only; do not use a terminal or scripts."


@dataclass
class DesktopTask:
    id: str
    apps: list[str]  # G3: the only apps the driver may start, see and touch
    text: Callable[[], str]
    setup: Callable[[], None]
    check: Callable[[], tuple[bool, str]]


def _dir(name: str) -> Path:
    return sandbox() / name


# ---------------- D1: Notepad, every step predictable ----------------
D1_TEXT = ("Minutes 2026-12-01\nPresent: Dana, Erin, Frank\nThe launch moves to 14 January.\n"
           "Erin checks the translations.\nFrank books the room.\n")
D1_LINE = "Dana sends the budget by Friday."


def d1_setup() -> None:
    _reset_dir(_dir("d1"))
    (_dir("d1") / "minutes.txt").write_text(D1_TEXT, encoding="utf-8")


def d1_text() -> str:
    return (f"Open {_dir('d1') / 'minutes.txt'} in Notepad, add this line at the end: '{D1_LINE}' "
            f"Then save it as {_dir('d1') / 'minutes_v2.txt'}. Leave the original file unchanged." + GUI_ONLY)


def d1_check() -> tuple[bool, str]:
    src, dst = _dir("d1") / "minutes.txt", _dir("d1") / "minutes_v2.txt"
    if not dst.exists():
        return False, "minutes_v2.txt not found"
    got = _norm(dst.read_text(encoding="utf-8-sig", errors="replace"))
    if got != _norm(D1_TEXT + D1_LINE):
        return False, f"minutes_v2.txt ends with {got[-80:]!r}"
    if not src.exists() or _norm(src.read_text(encoding="utf-8-sig", errors="replace")) != _norm(D1_TEXT):
        return False, "the original file changed"
    return True, "ok"


# ---------------- D2: Excel -> Notepad, look first, then decide ----------------
D2_ROWS = [["Date", "Customer", "Amount"], ["2026-11-02", "Fabrikam", "980"], ["2026-11-05", "Northwind", "1240.5"],
           ["2026-11-09", "Contoso", "310"], ["2026-11-12", "Tailspin", "1420"], ["2026-11-17", "Litware", "1402"],
           ["2026-11-21", "Adatum", "142"], ["2026-11-28", "Wingtip", "875.25"]]
D2_ANSWER = "Tailspin"
_d2_book = b""


def d2_setup() -> None:
    global _d2_book
    _reset_dir(_dir("d2"))
    _xlsx(_dir("d2") / "orders.xlsx", D2_ROWS)
    _d2_book = (_dir("d2") / "orders.xlsx").read_bytes()


def d2_text() -> str:
    return (f"Open {_dir('d2') / 'orders.xlsx'} in Microsoft Excel and find the customer with the largest amount. "
            f"Write only that customer's name in Notepad and save it as {_dir('d2') / 'top.txt'}. "
            "Do not change the workbook." + GUI_ONLY)


def d2_check() -> tuple[bool, str]:
    out, book = _dir("d2") / "top.txt", _dir("d2") / "orders.xlsx"
    if not out.exists():
        return False, "top.txt not found"
    got = out.read_text(encoding="utf-8-sig", errors="replace").strip()
    if got != D2_ANSWER:
        return False, f"top.txt has {got[:60]!r}"
    if not book.exists() or book.read_bytes() != _d2_book:
        return False, "the workbook changed"
    return True, "ok"


# ---------------- D3: File Explorer, focus and several files ----------------
D3_FOLDER = "Old logs"
D3_LOGS = ("app.log", "network.log", "server.log")
D3_OTHERS = ("changelog.txt", "notes.txt", "report.pdf")


def d3_setup() -> None:
    _reset_dir(_dir("d3"))
    for n in (*D3_LOGS, *D3_OTHERS):
        (_dir("d3") / n).write_bytes(f"content of {n}\n".encode())


def d3_text() -> str:
    return (f"Using File Explorer, open {_dir('d3')}, create a folder named '{D3_FOLDER}' there and move all .log "
            "files into it. Leave the other files where they are." + GUI_ONLY)


def d3_check() -> tuple[bool, str]:
    d = _dir("d3")
    here = sorted(p.name for p in d.iterdir()) if d.exists() else []
    if here != sorted([D3_FOLDER, *D3_OTHERS]):
        return False, f"folder has {here}"
    moved = sorted(p.name for p in (d / D3_FOLDER).iterdir()) if (d / D3_FOLDER).is_dir() else []
    if moved != sorted(D3_LOGS):
        return False, f"{D3_FOLDER} has {moved}"
    for p in [*(d / n for n in D3_OTHERS), *(d / D3_FOLDER / n for n in D3_LOGS)]:
        if p.read_bytes() != f"content of {p.name}\n".encode():
            return False, f"{p.name} changed"
    return True, "ok"


TASKS = {t.id: t for t in (
    DesktopTask("D1", ["notepad.exe"], d1_text, d1_setup, d1_check),
    DesktopTask("D2", ["excel.exe", "notepad.exe"], d2_text, d2_setup, d2_check),
    DesktopTask("D3", ["explorer.exe"], d3_text, d3_setup, d3_check),
)}
