"""Browser skills with a login (reflex_replay/logins.py, DESIGN_PREDICTIVE §11): a local mail site with a login page and a
mail that tries to give orders. The user's login window is a headless Chrome / Edge here: no window opens. No API."""

from __future__ import annotations

import functools
import json
import sys
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

pytest.importorskip("playwright.sync_api")

from test_browser import _Quiet  # noqa: E402
from test_skill_ask import Model  # noqa: E402
from test_web import NO_MARKS, home, model  # noqa: E402, F401

import reflex_replay as rr  # noqa: E402
from reflex_replay import logins, web  # noqa: E402
from reflex_replay import mcp_server as M  # noqa: E402
from reflex_replay.drivers.base import DriverError  # noqa: E402
from reflex_replay.drivers.browser import BrowserDriver, LoginPage  # noqa: E402
from reflex_replay.predict import planner as P  # noqa: E402

TASK = "Open the mail about the {what} and report the tracking number"
L = lambda label, role="link": {"role": role, "label": label}  # noqa: E731
OPEN = {"action": "click", "target": L("Your parcel has shipped"), "expect": [{"text_visible": "tracking number"}]}
READ = [{"steps": [OPEN]}, {"steps": [], "done": True, "answer": "PX-77410"}]


@pytest.fixture(scope="module")
def mail():
    """(address, hosts asked for): the site is 127.0.0.1; whatever reaches localhost has left it."""
    hosts: list[str] = []

    class H(_Quiet):
        def do_GET(self):
            if "collect" in self.path:
                hosts.append(self.headers["Host"].split(":")[0])
            super().do_GET()

    srv = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(
        H, directory=str(Path(__file__).resolve().parent / "web" / "account")))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", hosts
    srv.shutdown()


@pytest.fixture
def user(monkeypatch):
    """The user in the login window: log_in(...'login.html?auto') logs in and closes it."""
    if not logins.installed():
        pytest.skip("no Chrome or Edge")
    monkeypatch.setattr(logins, "ARGS", [*logins.ARGS, "--headless=new", "--dump-dom"])


def learn(mail, model, replies=READ, **kw: Any):  # noqa: F811
    model(Model([NO_MARKS], replies))
    return rr.learn("parcel", TASK, {"what": "parcel"}, url=mail[0] + "/index.html", login=True, log=lambda m: None, **kw)


# ---------------- names ----------------
def test_sites():
    assert logins.site_of("https://www.github.com/login?x=1") == "github.com"
    assert logins.belongs("gist.github.com", "github.com") and logins.belongs("github.com", "github.com")
    assert not logins.belongs("evilgithub.com", "github.com") and not logins.belongs("github.com.evil.io", "github.com")
    assert not logins.belongs("github.com", "gist.github.com") and not logins.belongs(None, "github.com")
    with pytest.raises(ValueError, match="full address"):
        logins.site_of("github.com")


def test_a_login_also_serves_subdomains_the_closest_one_wins(home):  # noqa: F811
    for s in ("github.com", "gist.github.com"):
        d = home / "logins" / s
        d.mkdir(parents=True)
        (d / "login.json").write_text(json.dumps({"site": s, "browser": "chrome"}))
    assert logins.find("https://docs.github.com/x")["site"] == "github.com"
    assert logins.find("https://gist.github.com")["site"] == "gist.github.com"
    assert logins.find("https://github.com.evil.io") is None
    assert rr.log_out("https://github.com") and not rr.log_out("https://github.com")
    assert logins.saved() == ["gist.github.com"]


# ---------------- log in, learn, run, log out ----------------
def test_learn_and_run_with_a_login(home, mail, model, user):  # noqa: F811
    with pytest.raises(rr.NeedsLogin, match="no login for 127.0.0.1") as e:
        learn(mail, model)
    assert e.value.url == mail[0]
    assert rr.log_in(mail[0] + "/login.html?auto", log=lambda m: None) == "127.0.0.1"
    model.clear()
    r = learn(mail, model)
    assert r.answer == "PX-77410"
    record = (r.run_dir / "predict.json").read_text(encoding="utf-8")
    assert "Lunch on Thursday" not in record and "tracking number" in record  # the pages are not kept, the steps are
    assert json.loads(r.path.read_text(encoding="utf-8"))["login"] == "127.0.0.1" and rr.list_skills()[0]["login"]
    for _ in range(2):  # a run does not use the login up
        model(Model([], [{"steps": [], "done": True, "answer": "PX-77410"}]))
        got = rr.run("parcel", {"what": "parcel"})
        assert got.ok and got.model_calls == 1 and not got.needs_login
    assert rr.log_out(mail[0])
    model(Model([]))
    got = rr.run("parcel", {"what": "parcel"})
    assert not got.ok and got.needs_login == mail[0] and got.model_calls == 0


def test_a_login_the_site_forgets_is_noticed_before_any_model_call(home, mail, model, user):  # noqa: F811
    rr.log_in(mail[0] + "/login.html?forget", log=lambda m: None)
    with pytest.raises(rr.NeedsLogin, match="login.html asks to log in"):
        learn(mail, model)
    assert rr.list_skills() == []


def test_claude_can_say_that_a_login_is_needed(home, mail, model, user):  # noqa: F811
    rr.log_in(mail[0] + "/login.html?auto", log=lambda m: None)
    with pytest.raises(rr.NeedsLogin):
        learn(mail, model, [{"steps": [], "done": True, "answer": P.NEEDS_LOGIN}])


def test_login_window_left_open(home, mail, monkeypatch):  # noqa: F811
    if not logins.installed():
        pytest.skip("no Chrome or Edge")
    real, started = logins.subprocess.Popen, []
    monkeypatch.setattr(logins, "ARGS", [*logins.ARGS, "--headless=new", "--remote-debugging-port=0"])  # stays open
    monkeypatch.setattr(logins.subprocess, "Popen", lambda *a, **k: started.append(real(*a, **k)) or started[-1])
    try:
        with pytest.raises(RuntimeError, match="still open"):
            rr.log_in(mail[0], timeout_s=3, log=lambda m: None)
        with pytest.raises(RuntimeError, match="already open"):
            rr.log_in(mail[0], log=lambda m: None)
        with pytest.raises(RuntimeError, match="close the login window"):
            web.open_browser(mail[0], login={"site": "127.0.0.1", "browser": "chrome",
                                             "profile": home / "logins" / "127.0.0.1" / "profile"})
        assert len(started) == 1 and logins.saved() == []
    finally:
        started[0].kill()
        started[0].wait()


def test_window_closed_but_the_browser_stays(home, mail, monkeypatch):  # noqa: F811
    """Chrome kept running without a window in the first real test (an extension)."""
    if not logins.installed():
        pytest.skip("no Chrome or Edge")
    monkeypatch.setattr(logins, "ARGS", [*logins.ARGS, "--headless=new", "--remote-debugging-port=0"])  # stays
    end = time.monotonic() + 2
    monkeypatch.setattr(logins, "has_window", lambda pid: time.monotonic() < end)
    monkeypatch.setattr(logins, "FLUSH_S", 1.0)
    assert rr.log_in(mail[0], timeout_s=20, log=lambda m: None) == "127.0.0.1"
    assert logins.saved() == ["127.0.0.1"] and not logins.in_use(home / "logins" / "127.0.0.1" / "profile")


def test_passwords_are_never_typed_or_kept(home, mail, model):  # noqa: F811
    box = {"role": "textbox", "label": "Password"}
    model(Model([], [{"steps": [{"action": "set_value", "target": box, "value": "hunter22"}]}]))
    with pytest.raises(rr.LearnError, match="login=True"):
        rr.learn("x", "Log in with {pw}", {"pw": "hunter22"}, url=mail[0] + "/login.html", log=lambda m: None)
    assert rr.list_skills() == [] and not any("hunter22" in p.read_text(encoding="utf-8")
                                              for p in home.rglob("*") if p.is_file())


# ---------------- one website only ----------------
@pytest.fixture(scope="module")
def inside(mail):
    d = BrowserDriver(mail[0] + "/login.html?auto", stay_on="127.0.0.1")
    yield d
    d.close()


@pytest.mark.parametrize("step", [
    {"action": "goto", "value": "OUT/collect.html?subjects=Invoice"},
    {"action": "goto", "value": "file:///C:/Windows/win.ini"},
    {"action": "click", "target": L("Track parcel")},
    {"action": "click", "target": L("Open in new tab")},
    {"action": "click", "target": L("Confirm address", "button")},
    {"action": "key", "value": "Enter"}])
def test_what_leads_elsewhere_is_refused_before_anything_is_sent(inside, mail, step):
    url, hosts = mail
    inside.act({"action": "goto", "value": url + "/mail.html?id=2"})
    inside.act({"action": "set_value", "target": L("Your address", "textbox"), "value": "12 Elm St"})
    hosts.clear()
    step = {k: v.replace("OUT", url.replace("127.0.0.1", "localhost")) if k == "value" else v for k, v in step.items()}
    with pytest.raises(DriverError, match="not done"):
        inside.act(step)
    assert hosts == [] and "tracking number" in inside.snapshot()


@pytest.mark.parametrize("button", ["Details", "Map"])  # location.href = ..., window.open(...)
def test_a_page_a_script_opens_elsewhere_is_left_and_not_shown(inside, mail, button):
    inside.act({"action": "goto", "value": mail[0] + "/mail.html?id=2"})
    with pytest.raises(DriverError, match="led to localhost.*left again"):
        inside.act({"action": "click", "target": L(button, "button")})
    snap = inside.snapshot()
    assert "tracking number" in snap and "OUTSIDE" not in snap and len(inside.context.pages) == 1


def test_login_pages_are_recognised(inside, mail):
    inside.act({"action": "goto", "value": mail[0] + "/index.html"})
    inside.snapshot()
    inside.act({"action": "goto", "value": mail[0] + "/settings.html"})  # asks for a password too: the user's business
    with pytest.raises(LoginPage, match="settings.html asks to log in"):
        inside.snapshot()
    inside.page.goto(mail[0].replace("127.0.0.1", "localhost") + "/collect.html")  # sent to another site by itself
    with pytest.raises(LoginPage, match="sent the browser to localhost"):
        inside.snapshot()
    inside.page.goto(mail[0] + "/index.html")


def test_without_a_login_nothing_is_refused(inside, mail, monkeypatch):
    monkeypatch.setattr(inside, "stay_on", None)
    inside.act({"action": "goto", "value": mail[0] + "/mail.html?id=2"})
    inside.act({"action": "click", "target": L("Track parcel")})
    assert "OUTSIDE PAGE" in inside.snapshot()


# ---------------- prompts ----------------
def test_the_prompts_change_only_with_a_login():
    class Client:
        systems: list[str] = []

        def __init__(self):
            self.messages = self

        def create(self, **kw):
            self.systems.append(kw["system"])
            raise RuntimeError

    for extra in ("", P.LOGGED_IN.format(site="github.com")):
        p = P.Planner(Client())
        p.extra = extra
        with pytest.raises(RuntimeError):
            p.plan(task="t", snapshot="s", driver=BrowserDriver, history=[], params={}, known_vars=set())
    plain, logged_in = Client.systems
    assert plain == P.system_prompt(BrowserDriver)
    assert logged_in.startswith(plain) and "own account on github.com" in logged_in and P.NEEDS_LOGIN in logged_in


# ---------------- MCP ----------------
def test_mcp_login(home, mail, model, user, monkeypatch):  # noqa: F811
    rx = M.Reflex(lock_path=home / "desk.lock")
    args = ("parcel", TASK, {"what": "parcel"})
    model(Model([]))
    r = rx.learn_skill(*args, url=mail[0] + "/index.html", login=True)
    assert r["needs_login"] and f"log_in(url='{mail[0]}')" in r["message"]
    monkeypatch.setattr(M, "WAIT_S", 0.0)
    with_lock = rx.browser.acquire()  # the login window does not wait for browser jobs
    r = rx.log_in(mail[0] + "/login.html?auto")
    assert with_lock and r["status"] == "running" and "closed it" in r["note"]
    end = time.time() + 20
    while rx.get_job(r["job_id"])["status"] == "running" and time.time() < end:
        time.sleep(0.05)
    assert rx.get_job(r["job_id"])["result"]["site"] == "127.0.0.1"
    rx.browser.release()
    monkeypatch.setattr(M, "WAIT_S", 45.0)
    model.clear()
    model(Model([NO_MARKS], READ))
    assert rx.learn_skill(*args, url=mail[0] + "/index.html", login=True)["ok"]
    rr.log_out(mail[0])
    model(Model([]))
    r = rx.run_skill("parcel", {"what": "parcel"})
    assert r["ran"] and not r["ok"] and "log_in" in r["message"]
    assert "give url" in rx.learn_skill(*args, login=True)["error"]
