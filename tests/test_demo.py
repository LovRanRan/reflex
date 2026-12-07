"""reflex-demo (reflex_replay/demo): the part without an API key, headless."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

pytest.importorskip("playwright.sync_api")

from test_web import home  # noqa: E402, F401

from reflex_replay import logins, web  # noqa: E402
from reflex_replay.demo import demo, shop  # noqa: E402


def test_demo_replays_its_skill_without_a_key(home, monkeypatch, capsys):  # noqa: F811
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    assert demo(show=False)
    out = capsys.readouterr().out
    assert "recorded earlier" in out and "no model calls, browser" in out
    assert not (home / "skills").exists()  # it uses a folder of its own


def test_the_pcs_browser_stands_in_for_playwrights(home, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(tmp_path / "empty"))
    with shop() as url:
        if logins.installed():
            b = web.open_browser(url)
            assert "Demo Shop" in b.snapshot()
            b.close()
        monkeypatch.setattr(logins, "installed", lambda only=None: None)
        with pytest.raises(RuntimeError, match="no browser found: install Chrome"):
            web.open_browser(url)
