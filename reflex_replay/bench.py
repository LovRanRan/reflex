"""Baseline benchmark tasks: each has a prompt, a deterministic setup, and an automatic checker.

All file effects stay inside the sandbox (default: <repo>/sandbox, override with REFLEX_SANDBOX).
Checkers look only at end state on disk, never at the agent's own claim of success.
"""

from __future__ import annotations

import hashlib
import os
import stat
import time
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


# ---------------- T4: Notepad find & replace (D48) ----------------
# words changed from draft -> final after the first recordings: Notepad REMEMBERS the last find /
# replace text, so later runs just clicked 'Replace all' and the skill lost its params (§13.2)
T4_TEXT = "Quarterly report (pending)\nThis pending report covers Q3.\nAll pending numbers are preliminary.\n"
T4_OLD, T4_NEW = "pending", "approved"
_t4 = {"old": T4_OLD, "new": T4_NEW}


def t4_use(old: str | None = None, new: str | None = None) -> None:
    _t4["old"], _t4["new"] = old or T4_OLD, new or T4_NEW


def t4_text() -> str:
    return T4_TEXT.replace(T4_OLD, _t4["old"])


def t4_path() -> Path:
    return sandbox() / "t4" / "report.txt"


def t4_setup() -> None:
    _reset_dir(t4_path().parent)
    t4_path().write_text(t4_text(), encoding="utf-8")
    os.utime(t4_path(), (time.time() - 60, time.time() - 60))  # an unsaved replay must not pass


def t4_prompt() -> str:
    return (f"Open the file {t4_path()} in Notepad, replace every occurrence of '{_t4['old']}' with "
            f"'{_t4['new']}' using Notepad's Replace feature (Replace all), then save the file under the same "
            "name. Do not use a terminal.")


def t4_check() -> tuple[bool, str]:
    f = t4_path()
    if not f.exists():
        return False, "report.txt missing"
    got, want = _norm(f.read_text(encoding="utf-8-sig", errors="replace")), _norm(t4_text().replace(_t4["old"], _t4["new"]))
    if f.stat().st_mtime < time.time() - 50:
        return False, "not saved"
    return (got == want), ("ok" if got == want else f"content: {got[:80]!r}")


# ---------------- T5: Explorer new folder + move (D48) ----------------
T5_FOLDER, T5_FILE, T5_OTHERS = "Archive 2026", "report.pdf", ("notes.txt", "photo.jpg")


def t5_dir() -> Path:
    return sandbox() / "t5"


def t5_setup() -> None:
    _reset_dir(t5_dir())
    (t5_dir() / T5_FILE).write_bytes(_fake_pdf(5))
    for n in T5_OTHERS:
        (t5_dir() / n).write_bytes(f"other {n}\n".encode())


def t5_prompt() -> str:
    return (f"Using File Explorer (not a terminal), open {t5_dir()}, create a new folder named "
            f"'{T5_FOLDER}' there, and move {T5_FILE} into it. Leave the other files where they are.")


def t5_check() -> tuple[bool, str]:
    d = t5_dir()
    names = sorted(p.name for p in d.iterdir()) if d.exists() else []
    want = sorted([T5_FOLDER, *T5_OTHERS])
    if names != want:
        return False, f"folder has {names}"
    moved = d / T5_FOLDER / T5_FILE
    if not moved.exists() or _md5(moved.read_bytes()) != _md5(_fake_pdf(5)):
        return False, f"{T5_FILE} not (intact) in {T5_FOLDER}"
    return True, "ok"


# ---------------- T6: Explorer Properties -> read-only (D48) ----------------
T6_FILE = "contract.txt"


def t6_path() -> Path:
    return sandbox() / "t6" / T6_FILE


def t6_setup() -> None:
    f = t6_path()
    if f.exists():
        os.chmod(f, stat.S_IWRITE | stat.S_IREAD)  # a read-only file cannot be deleted on Windows
    _reset_dir(f.parent)
    f.write_text("Contract draft - keep unchanged\n", encoding="utf-8")


def t6_prompt() -> str:
    return (f"Using File Explorer's Properties dialog (not a terminal), make {t6_path()} read-only, "
            "then close the dialog with OK.")


def t6_check() -> tuple[bool, str]:
    f = t6_path()
    if not f.exists():
        return False, "contract.txt missing"
    ro = not (f.stat().st_mode & stat.S_IWRITE)
    return ro, ("ok" if ro else "still writable")


# ---------------- D43 boundary params (spaces, Chinese, long text, symbols) ----------------
BOUNDARY_T1 = ("边界测试 Reflex ✓ 第一行\n" + " ".join(["长行0123456789"] * 120) + "\n第三行：tab\t结束 (end)",
               "边界 测试/笔记 1.txt")
BOUNDARY_T4 = ("待定", "已批准")  # also proves the skill types the words (Notepad remembers the last ones)
BOUNDARY_T2 = {"扫描 001.pdf": "发票 01 (已付).pdf", "scan 002.pdf": "invoice 02 - final.pdf",
               "扫描_003.pdf": "发票_03.pdf"}


def use_boundary(on: bool = True) -> None:
    t1_use(*BOUNDARY_T1) if on else t1_use()
    t2_use(BOUNDARY_T2 if on else None)
    t4_use(*BOUNDARY_T4) if on else t4_use()


# ---------------- T7-T10: new apps, skills made with the SDK's learn() (D65) ----------------
import zipfile  # noqa: E402

GUI_ONLY = " Use the graphical interface only; do not use a terminal or scripts."
APP_TASKS = {  # template with {param} (learn() needs it), params, end-state check
    "T7": {"id": "paint_resize", "dir": "t7",
           "task": "Open the image {src} in Paint, resize it to 50% (by percentage, keep the aspect ratio), "
                   "then save it as a PNG file at {dst}.",
           "params": lambda d: {"src": str(d / "photo.png"), "dst": str(d / "photo_small.png")},
           "check": [{"file_updated": "{dst}"}, {"image_size": ["{dst}", "200", "150"]}]},
    "T8": {"id": "edge_print_pdf", "dir": "t8",
           "task": "Open the local web page {page} in Microsoft Edge and print it to a PDF file saved at {pdf} "
                   "(printer: Save as PDF).",
           "params": lambda d: {"page": str(d / "page.html"), "pdf": str(d / "page.pdf")},
           "check": [{"file_updated": "{pdf}"}]},
    "T9": {"id": "word_to_pdf", "dir": "t9",
           "task": "In Microsoft Word, open the document {doc} (File > Open > Browse, type the full path), "
                   "then save it as a PDF file at {pdf} (type the full path as the file name).",
           "params": lambda d: {"doc": str(d / "report.docx"), "pdf": str(d / "exported.pdf")},
           "check": [{"file_updated": "{pdf}"}]},
    "T10": {"id": "excel_add_row", "dir": "t10",
            "task": "Open {book} in Microsoft Excel. In the first empty row under the table, type {date} in "
                    "column A, {customer} in column B and {amount} in column C. Then save the workbook "
                    "(keep the .xlsx format).",
            "params": lambda d: {"book": str(d / "sales.xlsx"), "date": "2026-12-03", "customer": "Contoso",
                                 "amount": "1234.5"},
            "check": [{"file_updated": "{book}"}, {"file_contains": ["{book}", "{customer}"]},
                      {"file_contains": ["{book}", "{amount}"]}]},
}
_app_t0: dict[str, float] = {}


def _app_dir(tid: str) -> Path:
    return sandbox() / APP_TASKS[tid]["dir"]


def app_params(tid: str) -> dict[str, str]:
    from pathlib import PureWindowsPath

    return {k: (str(PureWindowsPath(v)) if "\\" in v or "/" in v else v)
            for k, v in APP_TASKS[tid]["params"](_app_dir(tid)).items()}


def _zip(path: Path, parts: dict[str, str]) -> None:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, xml in parts.items():
            z.writestr(name, xml)


_CT = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'


def _docx(path: Path, paras: list[str]) -> None:
    body = "".join(f"<w:p><w:r><w:t>{t}</w:t></w:r></w:p>" for t in paras)
    _zip(path, {
        "[Content_Types].xml": _CT + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
        "_rels/.rels": _CT + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/document.xml": _CT + '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body}</w:body></w:document>",
    })


def _xlsx(path: Path, rows: list[list[str]]) -> None:
    def cell(r: int, c: int, v: str) -> str:
        ref = f"{chr(65 + c)}{r}"
        try:
            float(v)
            return f'<c r="{ref}"><v>{v}</v></c>'
        except ValueError:
            return f'<c r="{ref}" t="inlineStr"><is><t>{v}</t></is></c>'
    data = "".join(f'<row r="{i + 1}">' + "".join(cell(i + 1, j, v) for j, v in enumerate(row)) + "</row>"
                   for i, row in enumerate(rows))
    _zip(path, {
        "[Content_Types].xml": _CT + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>',
        "_rels/.rels": _CT + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": _CT + '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
        '<sheet name="Sales" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": _CT + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
        "xl/worksheets/sheet1.xml": _CT + '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f"<sheetData>{data}</sheetData></worksheet>",
    })


def _app_setup(tid: str) -> None:
    d = _app_dir(tid)
    if d.exists():
        for f in d.rglob("*"):
            if f.is_file():
                os.chmod(f, stat.S_IWRITE | stat.S_IREAD)
    _reset_dir(d)
    if tid == "T7":
        from PIL import Image, ImageDraw

        im = Image.new("RGB", (400, 300), (40, 90, 160))
        ImageDraw.Draw(im).rectangle([60, 60, 340, 240], fill=(240, 200, 60))
        im.save(d / "photo.png")
    elif tid == "T8":
        (d / "page.html").write_text("<!doctype html><html><head><meta charset='utf-8'><title>Reflex T8</title>"
                                     "</head><body><h1>Reflex benchmark T8</h1><p>Print me to PDF.</p></body></html>",
                                     encoding="utf-8")
    elif tid == "T9":
        _docx(d / "report.docx", ["Reflex benchmark T9", "Quarterly report draft.", "Save me as PDF."])
    elif tid == "T10":
        _xlsx(d / "sales.xlsx", [["Date", "Customer", "Amount"], ["2026-11-01", "Fabrikam", "250"],
                                 ["2026-11-15", "Northwind", "980"]])
    _app_t0[tid] = time.time()


def _app_prompt(tid: str) -> str:
    from .replay import substitute

    return substitute(APP_TASKS[tid]["task"], app_params(tid)) + GUI_ONLY


def _app_check(tid: str) -> tuple[bool, str]:
    p = {k: Path(v) for k, v in APP_TASKS[tid]["params"](_app_dir(tid)).items() if "\\" in v or "/" in v}
    t0 = _app_t0.get(tid, 0) - 1.0
    out = {"T7": p.get("dst"), "T8": p.get("pdf"), "T9": p.get("pdf"), "T10": p.get("book")}[tid]
    if not out.exists():
        return False, f"{out.name} missing"
    if out.stat().st_mtime < t0:
        return False, f"{out.name} not written in this run"
    if tid == "T7":
        from PIL import Image

        try:
            with Image.open(out) as im:
                fmt, size = im.format, im.size
        except Exception:
            return False, f"{out.name} is not a readable image"
        ok = fmt == "PNG" and size == (200, 150)
        return ok, "ok" if ok else f"{fmt} {size}"
    if tid in ("T8", "T9"):
        head = out.read_bytes()[:5]
        return (head == b"%PDF-", "ok" if head == b"%PDF-" else "not a PDF")
    from .replay import _read_text

    txt = _read_text(str(out))
    ok = "Contoso" in txt and "1234.5" in txt
    return ok, "ok" if ok else "row not found in sales.xlsx"


def _app_task(tid: str) -> Task:
    return Task(tid, lambda: _app_prompt(tid), lambda: _app_setup(tid), lambda: _app_check(tid))


TASKS: dict[str, Task] = {
    "T1": Task("T1", t1_prompt, t1_setup, t1_check),
    "T2": Task("T2", t2_prompt, t2_setup, t2_check),
    "T3": Task("T3", t3_prompt, t3_setup, t3_check),
    "T4": Task("T4", t4_prompt, t4_setup, t4_check),
    "T5": Task("T5", t5_prompt, t5_setup, t5_check),
    "T6": Task("T6", t6_prompt, t6_setup, t6_check),
}
TASKS.update({tid: _app_task(tid) for tid in APP_TASKS})


# ---------------- Windows app hygiene between trials ----------------
APP_PROCESSES = ("notepad.exe", "CalculatorApp.exe", "mspaint.exe", "msedge.exe", "WINWORD.EXE", "EXCEL.EXE")
USER_APPS = ("notepad.exe", "mspaint.exe", "WINWORD.EXE", "EXCEL.EXE")  # may hold the user's own work


def busy_apps() -> list[str]:
    """Apps the trials would force-close that are open now (the user's own files could be lost)."""
    return [p for p in USER_APPS if running(p)]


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
    graceful_close(GRACEFUL)  # D75: Edge killed outright offers 'Restore pages' and reopens old tabs
    for proc in APP_PROCESSES:
        subprocess.run(["taskkill", "/F", "/IM", proc], capture_output=True)
    ps = (
        "(New-Object -ComObject Shell.Application).Windows() | "
        f"Where-Object {{ $_.LocationURL -like '*{sandbox().name}*' }} | "
        "ForEach-Object { $_.Quit() }"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True)
    _close_titles({f"{T6_FILE} 属性", f"{T6_FILE} Properties"})  # a T6 Properties dialog left open
    _empty_clipboard()


GRACEFUL = ("msedge.exe", "WINWORD.EXE", "EXCEL.EXE", "mspaint.exe")  # D75: a killed Word reopens its last document


def graceful_close(procs: tuple[str, ...], wait_s: float = 3.0) -> None:
    """WM_CLOSE to the visible windows of these processes, then wait until they are gone (max wait_s)."""
    import ctypes

    from .env import Desktop

    wins = [(h, exe) for h, _, exe in Desktop._windows() if exe.lower() in {p.lower() for p in procs}]
    for h, _ in wins:
        ctypes.windll.user32.PostMessageW(ctypes.c_void_p(h), 0x0010, 0, 0)
    t0 = time.time()
    while wins and time.time() - t0 < wait_s and any(running(p) for p in procs):
        if not [1 for _, _, exe in Desktop._windows() if exe.lower() in {p.lower() for p in procs}]:
            break
        time.sleep(0.2)


def _empty_clipboard() -> None:
    """⑤ T5: a file cut in the previous trial stayed on the clipboard; setup recreated it at the same
    path, so 'paste' alone passed and the cleaner dropped select + cut. Each trial starts empty."""
    import ctypes

    u32 = ctypes.windll.user32
    for _ in range(10):
        if u32.OpenClipboard(None):
            try:
                u32.EmptyClipboard()
            finally:
                u32.CloseClipboard()
            return
        time.sleep(0.05)


def _close_titles(titles: set[str]) -> None:
    import ctypes

    u32 = ctypes.windll.user32
    found: list[int] = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def cb(h, _):
        buf = ctypes.create_unicode_buffer(256)
        u32.GetWindowTextW(ctypes.c_void_p(h), buf, 256)
        if buf.value in titles:
            found.append(h)
        return True

    u32.EnumWindows(cb, 0)
    for h in found:
        u32.PostMessageW(ctypes.c_void_p(h), 0x0010, 0, 0)  # WM_CLOSE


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
        "T4": {"id": "notepad_replace", "params": {"path": str(PureWindowsPath(str(t4_path()))),
                                                   "old": _t4["old"], "new": _t4["new"]},
               "final_post": [{"file_updated": "{path}"}]},
        "T5": {"id": "explorer_new_folder_move",
               "params": {"dir": str(PureWindowsPath(str(t5_dir()))), "folder": T5_FOLDER, "file": T5_FILE},
               "final_post": [{"file_exists": "{dir}\\{folder}\\{file}"}]},
        "T6": {"id": "explorer_readonly",
               "params": {"dir": str(PureWindowsPath(str(t6_path().parent))), "file": T6_FILE},
               "final_post": [{"file_readonly": "{dir}\\{file}"}]},
        **{tid: {"id": t["id"], "params": app_params(tid), "final_post": t["check"], "task": t["task"]}
           for tid, t in APP_TASKS.items()},
        "T3": {"id": "calc_to_notepad",
               "params": {"path": str(sb / "result.txt"), **dict(zip("abc", t3_args()))},  # D36
               "final_post": [{"file_updated": "{path}"}]},
    }[tid]
