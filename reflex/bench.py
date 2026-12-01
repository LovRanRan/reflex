"""Baseline benchmark tasks: each has a prompt, a deterministic setup, and an automatic checker.

All file effects stay inside the sandbox (default: <repo>/sandbox, override with REFLEX_SANDBOX).
Checkers look only at end state on disk, never at the agent's own claim of success.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]


def sandbox() -> Path:
    return Path(os.environ.get("REFLEX_SANDBOX", ROOT / "sandbox"))


def _reset_dir(p: Path) -> None:
    if p.exists():
        shutil.rmtree(p)
    p.mkdir(parents=True)


def _fake_pdf(i: int) -> bytes:
    # Minimal valid-looking PDF; unique body so we can check files weren't swapped or corrupted.
    return f"%PDF-1.4\n% reflex test file {i}\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n".encode()


def _md5(b: bytes) -> str:
    return hashlib.md5(b).hexdigest()


def _norm(text: str) -> str:
    return "\n".join(line.rstrip() for line in text.replace("\r\n", "\n").strip().split("\n"))


@dataclass
class Task:
    id: str
    prompt: Callable[[], str]
    setup: Callable[[], None]
    check: Callable[[], tuple[bool, str]]


# ---------------- T1: Notepad save ----------------
T1_TEXT = "Reflex benchmark T1\nThe quick brown fox jumps over the lazy dog.\nLine three: 2026"
_t1 = {"text": T1_TEXT, "rel": "note.txt"}  # current params (defaults = recorded run); D43 boundary swaps them


def t1_use(text: str | None = None, rel: str | None = None) -> None:
    _t1["text"], _t1["rel"] = text or T1_TEXT, rel or "note.txt"


def t1_path() -> Path:
    return sandbox() / _t1["rel"]


def t1_setup() -> None:
    t1_path().parent.mkdir(parents=True, exist_ok=True)
    t1_path().unlink(missing_ok=True)


def t1_prompt() -> str:
    return (
        "Open Notepad, type exactly the following three lines (keep the line breaks), then save "
        f"the file as {t1_path()}. Do not use a terminal.\n\n{_t1['text']}"
    )


def t1_check() -> tuple[bool, str]:
    f = t1_path()
    if not f.exists():
        return False, f"{f.name} not found"
    got, want = _norm(f.read_text(encoding="utf-8-sig", errors="replace")), _norm(_t1["text"])
    return (got == want), ("ok" if got == want else f"content mismatch: {got[:80]!r}")


# ---------------- T2: Explorer rename + move ----------------
T2_MAP = {"scan_001.pdf": "invoice_01.pdf", "scan_002.pdf": "invoice_02.pdf", "scan_003.pdf": "invoice_03.pdf"}
_t2 = dict(T2_MAP)  # current old -> new names (D43 boundary swaps them)


def t2_use(mapping: dict[str, str] | None = None) -> None:
    _t2.clear()
    _t2.update(mapping or T2_MAP)


def t2_setup() -> None:
    inbox, archive = sandbox() / "inbox", sandbox() / "archive"
    _reset_dir(inbox)
    _reset_dir(archive)
    for i, name in enumerate(_t2, start=1):
        (inbox / name).write_bytes(_fake_pdf(i))


def t2_prompt() -> str:
    pairs = ", ".join(f"{a} -> {b}" for a, b in _t2.items())
    return (
        f"Using File Explorer (not a terminal), open {sandbox() / 'inbox'}. Rename the three PDFs "
        f"({pairs}) and move all three renamed files into {sandbox() / 'archive'}. "
        "Leave the inbox folder empty."
    )


def t2_check() -> tuple[bool, str]:
    inbox, archive = sandbox() / "inbox", sandbox() / "archive"
    left = sorted(p.name for p in inbox.iterdir()) if inbox.exists() else []
    got = sorted(p.name for p in archive.iterdir()) if archive.exists() else []
    if left:
        return False, f"inbox not empty: {left}"
    if got != sorted(_t2.values()):
        return False, f"archive has {got}"
    for i, new in enumerate(_t2.values(), start=1):
        if _md5((archive / new).read_bytes()) != _md5(_fake_pdf(i)):
            return False, f"{new} content changed or swapped"
    return True, "ok"


# ---------------- T3: Calculator -> Notepad ----------------
# (a + b) * c with params a, b, c (D36). The defaults are the recorded values (cold baseline + compile).
T3_DEFAULT = ("123", "456", "7")
_t3 = list(T3_DEFAULT)


def t3_use(a: int | str, b: int | str, c: int | str) -> None:
    """Pick the operands for the next T3 run (prompt, check and skill params follow)."""
    _t3[:] = [str(int(a)), str(int(b)), str(int(c))]


def t3_args() -> tuple[str, str, str]:
    return _t3[0], _t3[1], _t3[2]


def t3_expr() -> str:
    a, b, c = _t3
    return f"({a} + {b}) * {c}"


def t3_expected() -> str:
    a, b, c = map(int, _t3)
    return str((a + b) * c)


def t3_setup() -> None:
    sandbox().mkdir(parents=True, exist_ok=True)
    (sandbox() / "result.txt").unlink(missing_ok=True)


def t3_prompt() -> str:
    return (
        f"Open the Windows Calculator app and compute {t3_expr()} with it. Then open Notepad, put "
        f"only the numeric result in it, and save the file as {sandbox() / 'result.txt'}. "
        "Do not use a terminal."
    )


def t3_check() -> tuple[bool, str]:
    f = sandbox() / "result.txt"
    if not f.exists():
        return False, "result.txt not found"
    got = f.read_text(encoding="utf-8-sig", errors="replace").strip().replace(",", "")
    want = t3_expected()
    return (got == want), ("ok" if got == want else f"got {got[:40]!r}, want {want}")


# ---------------- D43 boundary params (spaces, Chinese, long text, symbols) ----------------
BOUNDARY_T1 = ("边界测试 Reflex ✓ 第一行\n" + " ".join(["长行0123456789"] * 120) + "\n第三行：tab\t结束 (end)",
               "边界 测试/笔记 1.txt")
BOUNDARY_T2 = {"扫描 001.pdf": "发票 01 (已付).pdf", "scan 002.pdf": "invoice 02 - final.pdf",
               "扫描_003.pdf": "发票_03.pdf"}


def use_boundary(on: bool = True) -> None:
    t1_use(*BOUNDARY_T1) if on else t1_use()
    t2_use(BOUNDARY_T2 if on else None)


TASKS: dict[str, Task] = {
    "T1": Task("T1", t1_prompt, t1_setup, t1_check),
    "T2": Task("T2", t2_prompt, t2_setup, t2_check),
    "T3": Task("T3", t3_prompt, t3_setup, t3_check),
}


# ---------------- Windows app hygiene between trials ----------------
APP_PROCESSES = ("notepad.exe", "CalculatorApp.exe")


def running(process: str) -> bool:
    if sys.platform != "win32":
        return False
    out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {process}"],
                         capture_output=True, text=True).stdout
    return process.lower() in out.lower()


def close_test_apps() -> None:
    """Close apps the agent opened. Only safe because bench.py refuses to start if the user
    already had Notepad open. Explorer is never killed: only windows showing the sandbox close."""
    if sys.platform != "win32":
        return
    for proc in APP_PROCESSES:
        subprocess.run(["taskkill", "/F", "/IM", proc], capture_output=True)
    ps = (
        "(New-Object -ComObject Shell.Application).Windows() | "
        f"Where-Object {{ $_.LocationURL -like '*{sandbox().name}*' }} | "
        "ForEach-Object { $_.Quit() }"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True)


# ---------------- Skill presets (shared by compile_skill.py and replay.py) ----------------
def skill_preset(tid: str) -> dict:
    """Skill id, params and final post-check for each benchmark task (Windows path strings)."""
    from pathlib import PureWindowsPath

    sb = PureWindowsPath(str(sandbox()))
    t2_old, t2_new = list(_t2), list(_t2.values())
    return {
        "T1": {"id": "notepad_save", "params": {"text": _t1["text"], "path": str(sb / _t1["rel"])},
               "final_post": [{"file_updated": "{path}"}]},  # D28: an old file must not pass
        "T2": {"id": "explorer_rename_move",
               "params": {"src_dir": str(sb / "inbox"), "dst_dir": str(sb / "archive"),
                          **{f"old{i + 1}": v for i, v in enumerate(t2_old)},
                          **{f"new{i + 1}": v for i, v in enumerate(t2_new)}},
               "final_post": [{"file_exists": "{dst_dir}\\{new3}"}]},
        "T3": {"id": "calc_to_notepad",
               "params": {"path": str(sb / "result.txt"), **dict(zip("abc", t3_args()))},  # D36
               "final_post": [{"file_updated": "{path}"}]},
    }[tid]
