"""Logins for browser skills (DESIGN_PREDICTIVE §11, Z1-Z4).

log_in(url) opens an ordinary Chrome window (Edge if there is no Chrome) that nothing controls. The user logs in and
closes it. The window uses a profile of Reflex's own, one per website:

  ~/.reflex/logins/<site>/profile     the browser's files; the browser itself encrypts the cookies
  ~/.reflex/logins/<site>/login.json  which browser: the other one could not read them

A skill learned with login=True runs in that profile. What the site forgets when the browser closes (no "stay signed
in") is not kept.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from . import home

WAIT_S = 600.0  # for the user to log in
FLUSH_S = 35.0  # the browser writes new cookies to disk at least every 30 s
# Whoever logs in with "Continue with Google" also signs in Chrome itself: in the first real test it fetched 20 of the
# user's extensions into this profile, and one kept Chrome running after its window was closed. Hence the last three.
ARGS = ["--no-first-run", "--no-default-browser-check", "--disable-background-mode", "--disable-extensions",
        "--disable-sync", "--allow-browser-signin=false"]


def site_of(url: str) -> str:
    """https://www.github.com/login -> github.com"""
    u = urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError(f"url: a full address like https://example.com, not {url!r}")
    return u.hostname.removeprefix("www.")


def belongs(host: str | None, site: str) -> bool:
    """host is the site or a subdomain of it."""
    return bool(host) and (host == site or host.endswith("." + site))


def _root() -> Path:
    return home.home() / "logins"


def _folder(site: str) -> Path:
    return _root() / site.replace(":", "_")  # an IPv6 address


def saved() -> list[str]:
    """The sites with a login."""
    return sorted(json.loads(p.read_text(encoding="utf-8"))["site"] for p in _root().glob("*/login.json"))


def find(url: str) -> dict[str, Any] | None:
    """The login for this page: {"site", "browser", "profile"}. One for github.com also serves gist.github.com."""
    host = site_of(url)
    best = max((s for s in saved() if belongs(host, s)), key=len, default=None)
    if best is None:
        return None
    d = _folder(best)
    return {**json.loads((d / "login.json").read_text(encoding="utf-8")), "profile": d / "profile"}


def in_use(profile: Path) -> bool:
    """A browser has this profile open: it keeps a file called lockfile there (Windows)."""
    return (profile / "lockfile").exists()


def has_window(pid: int) -> bool:
    """The process shows a window (minimized counts)."""
    import ctypes
    from ctypes import wintypes

    u32, found = ctypes.windll.user32, []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd: int, _: int) -> bool:
        owner = wintypes.DWORD()
        u32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(owner))
        if owner.value == pid and u32.IsWindowVisible(wintypes.HWND(hwnd)):
            found.append(hwnd)
        return True

    u32.EnumWindows(cb, 0)
    return bool(found)


def installed(only: str | None = None) -> tuple[str, str] | None:
    """(Playwright's name for it, path) of the Chrome or Edge on this PC."""
    for name, part in (("chrome", r"Google\Chrome\Application\chrome.exe"),
                       ("msedge", r"Microsoft\Edge\Application\msedge.exe")):
        for base in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            p = Path(os.environ.get(base) or "-") / part
            if only in (None, name) and p.exists():
                return name, str(p)
    return None


def log_in(url: str, *, timeout_s: float = WAIT_S, log: Callable[[str], None] = print) -> str:
    """Open a browser window for the user to log in to this website, and wait until they close it. -> the site.
    Reflex does not see what is typed there. Tick "stay signed in" if the site offers it."""
    site = site_of(url)
    d = _folder(site)
    profile, note = d / "profile", d / "login.json"
    old = json.loads(note.read_text(encoding="utf-8"))["browser"] if note.exists() else None
    found = installed(old) or installed()
    if not found:
        raise RuntimeError("logging in needs Chrome or Edge on this PC")
    if in_use(profile):
        raise RuntimeError(f"the browser for {site} is already open: close its window (or wait for the run to end) first")
    if old and found[0] != old:  # that browser is gone, and this one cannot read its cookies
        shutil.rmtree(d)
    profile.mkdir(parents=True, exist_ok=True)
    log(f"Log in to {site} in the window that opens (tick \"stay signed in\"), then close the window.")
    end = time.monotonic() + timeout_s
    seen, gone = False, 0.0  # the window; since when it is gone
    p = subprocess.Popen([found[1], f"--user-data-dir={profile}", *ARGS, url], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    while p.poll() is None or in_use(profile):
        if p.poll() is None and has_window(p.pid):
            seen, gone = True, 0.0
        elif seen and not gone:
            gone = time.monotonic()
        elif seen and time.monotonic() - gone >= FLUSH_S:  # closed, but the browser stays: everything is on disk now
            p.kill()
            p.wait()
            seen = False
            continue
        if time.monotonic() >= end:
            raise RuntimeError(f"the login window for {site} is still open after {timeout_s / 60:.0f} minutes. Close it "
                               "and log in again: what you did there is kept")
        time.sleep(0.3)
    note.write_text(json.dumps({"site": site, "browser": found[0], "saved": time.strftime("%Y-%m-%d %H:%M")}),
                    encoding="utf-8")
    return site


def log_out(url: str) -> bool:
    """Delete the saved login for this website from this PC. False = there was none. The website itself is not told:
    to end the session there too, use its own list of devices."""
    d = _folder(site_of(url))
    if not d.exists():
        return False
    if in_use(d / "profile"):
        raise RuntimeError(f"the browser for {site_of(url)} is open: close it first")
    shutil.rmtree(d)
    return True
