"""Setup/checker tests for the baseline tasks (no desktop needed)."""

from __future__ import annotations

import shutil

import pytest

from reflex_replay import bench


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


# ---------------- ⑤ T4-T6 (D48) ----------------
def test_t4_replace_and_save():
    bench.t4_setup()
    assert not bench.t4_check()[0]  # untouched (and too old to count as saved)
    bench.t4_path().write_text(bench.T4_TEXT.replace(bench.T4_OLD, bench.T4_NEW), encoding="utf-8")
    assert bench.t4_check() == (True, "ok")
    bench.t4_path().write_text(bench.T4_TEXT.replace(bench.T4_OLD, bench.T4_NEW, 1), encoding="utf-8")
    assert not bench.t4_check()[0]  # only one occurrence replaced


def test_t5_new_folder_and_move():
    bench.t5_setup()
    assert not bench.t5_check()[0]
    d = bench.t5_dir()
    (d / bench.T5_FOLDER).mkdir()
    shutil.move(d / bench.T5_FILE, d / bench.T5_FOLDER / bench.T5_FILE)
    assert bench.t5_check() == (True, "ok")
    (d / "新建文件夹").mkdir()  # a leftover folder fails
    assert not bench.t5_check()[0]


def test_t6_readonly():
    import os
    import stat
    bench.t6_setup()
    assert bench.t6_check() == (False, "still writable")
    os.chmod(bench.t6_path(), stat.S_IREAD)
    assert bench.t6_check() == (True, "ok")
    bench.t6_setup()  # setup can reset a read-only file
    assert not bench.t6_check()[0]


def test_new_presets_use_their_params():
    for tid in ("T4", "T5", "T6"):
        p = bench.skill_preset(tid)
        assert p["params"] and p["final_post"] and p["id"]
        assert len(set(p["params"].values())) == len(p["params"])  # D12: distinct values
