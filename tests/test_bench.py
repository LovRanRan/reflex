"""Setup/checker tests for the baseline tasks (no desktop needed)."""

from __future__ import annotations

import shutil

import pytest

from reflex import bench


@pytest.fixture(autouse=True)
def _sandbox(tmp_path, monkeypatch):
    monkeypatch.setenv("REFLEX_SANDBOX", str(tmp_path / "sandbox"))


def test_t1_pass_and_fail():
    bench.t1_setup()
    assert bench.t1_check() == (False, "note.txt not found")
    # write bytes: write_text on Windows would turn "\r\n" into "\r\r\n" (= blank lines)
    (bench.sandbox() / "note.txt").write_bytes(
        (bench.T1_TEXT.replace("\n", "\r\n") + "\r\n").encode("utf-8-sig"))
    assert bench.t1_check()[0]  # CRLF + BOM + trailing newline tolerated
    (bench.sandbox() / "note.txt").write_text("wrong", encoding="utf-8")
    assert not bench.t1_check()[0]


def test_t2_correct_moves_pass():
    bench.t2_setup()
    inbox, archive = bench.sandbox() / "inbox", bench.sandbox() / "archive"
    assert len(list(inbox.iterdir())) == 3
    assert not bench.t2_check()[0]
    for old, new in bench.T2_MAP.items():
        shutil.move(inbox / old, archive / new)
    assert bench.t2_check() == (True, "ok")


def test_t2_swapped_files_fail():
    bench.t2_setup()
    inbox, archive = bench.sandbox() / "inbox", bench.sandbox() / "archive"
    olds, news = list(bench.T2_MAP), list(bench.T2_MAP.values())
    shutil.move(inbox / olds[0], archive / news[1])  # swapped
    shutil.move(inbox / olds[1], archive / news[0])
    shutil.move(inbox / olds[2], archive / news[2])
    ok, why = bench.t2_check()
    assert not ok and "swapped" in why


def test_t3_accepts_thousands_separator():
    bench.t3_setup()
    (bench.sandbox() / "result.txt").write_text("4,053\n", encoding="utf-8")
    assert bench.t3_check()[0]
    (bench.sandbox() / "result.txt").write_text("4052", encoding="utf-8")
    assert not bench.t3_check()[0]


def test_prompts_use_sandbox_paths():
    for t in bench.TASKS.values():
        assert str(bench.sandbox()) in t.prompt()
