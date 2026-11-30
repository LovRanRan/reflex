"""Cua Driver hello world: open Calculator, compute 6 x 7 by clicking UIA elements, verify 42.

Run:  .\\.venv\\Scripts\\python.exe scripts\\hello_driver.py

This is also Reflex's smallest "verified replay": every click targets a semantic element
(not a pixel) and the result is checked with a fresh snapshot.
"""

from __future__ import annotations

import asyncio
import subprocess
import time

from cua_driver import (
    ActionTarget,
    ClickButton,
    ClickInput,
    ClickPosition,
    CuaDriver,
    GetWindowStateInput,
    InputDeliveryMode,
    ListAppsInput,
    ListWindowsInput,
)

# Windows 11 Calculator UIA names (printed below if they don't match your build)
BUTTONS = ["Six", "Multiply by", "Seven", "Equals"]
EXPECTED = "42"


TITLE_KEYS = ("calculator", "计算器")


async def find_calculator(driver: CuaDriver):
    """Find Calculator by app name OR window title (UWP apps often run under another process name)."""
    for attempt in range(1, 6):
        t0 = time.perf_counter()
        apps = await driver.list_apps(ListAppsInput())
        running = [a for a in apps.apps if a.running]
        print(f"[{attempt}] list_apps: {len(running)} running apps ({time.perf_counter() - t0:.1f}s)")

        # 1) name match first, 2) otherwise scan window titles of every running app
        by_name = [a for a in running if any(k in (a.name or "").lower() for k in TITLE_KEYS)]
        for app in by_name + [a for a in running if a not in by_name]:
            windows = await driver.list_windows(ListWindowsInput(pid=app.pid, on_screen_only=True))
            for w in windows.windows:
                if any(k in (w.title or "").lower() for k in TITLE_KEYS):
                    return app, w
        await asyncio.sleep(1)

    print("Calculator not found. Running apps and their windows:")
    for a in running:
        windows = await driver.list_windows(ListWindowsInput(pid=a.pid, on_screen_only=True))
        print(f"  {a.name!r} pid={a.pid} windows={[w.title for w in windows.windows]}")
    raise RuntimeError("Calculator window not found (see list above)")


async def main() -> None:
    subprocess.Popen(["calc.exe"])
    driver = CuaDriver.create()
    try:
        app, window = await find_calculator(driver)
        print(f"Found: {app.name} (pid={app.pid}) window='{window.title}'")

        capture = GetWindowStateInput(
            pid=app.pid, window_id=window.window_id, session=None, query=None,
            include_accessibility_tree=True, include_screenshot=False,
            screenshot_out_file=None, max_elements=None, max_depth=None,
            max_dimension=None, max_image_dimension=None,
        )

        async def snapshot():
            t0 = time.perf_counter()
            state = await driver.get_window_state(capture)
            ms = (time.perf_counter() - t0) * 1000
            if state.degraded or state.truncated:
                raise RuntimeError("Snapshot is degraded or truncated")
            return state, ms

        state, ms = await snapshot()
        elements = state.elements or []
        print(f"Snapshot: {len(elements)} elements in {ms:.0f} ms")

        t_start = time.perf_counter()
        for name in BUTTONS:
            hits = [e for e in elements if e.label == name]
            if not hits:
                labels = sorted({e.label for e in elements if e.label})
                raise RuntimeError(f"Button '{name}' not found. Available labels:\n{labels}")
            await driver.click(ClickInput(
                target=ActionTarget.WINDOW(pid=app.pid, window_id=window.window_id),
                position=ClickPosition.ELEMENT(element_token=hits[0].element_token),
                delivery_mode=InputDeliveryMode.BACKGROUND,
                session=None, button=ClickButton.LEFT, count=1,
            ))
            state, _ = await snapshot()  # tokens belong to one snapshot -> refresh
            elements = state.elements or []

        display = [e for e in elements if EXPECTED in f"{e.label or ''} {e.value or ''}"]
        elapsed = time.perf_counter() - t_start
        if display:
            print(f"VERIFIED: display shows {EXPECTED} ({elapsed:.2f}s for 4 clicks + checks, 0 model calls)")
        else:
            print("Clicks sent but result not verified. Display-like elements:")
            for e in elements:
                if "display" in (e.label or "").lower():
                    print("  ", e.label, e.value)
    finally:
        await driver.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
