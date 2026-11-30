# Reflex

> An agent should not need to think every time it acts.

Skill compilation and verified replay for computer-use agents on Windows. The AI explores a task once; Reflex compiles it into a skill with per-step checks and replays it locally with zero model calls, handing back to the AI only when the UI doesn't match.

**Status:** validation phase (pre-alpha). See `progress.md` and `docs/REFLEX_V0.3.md`.

## Setup (Windows 11)

```powershell
cd D:\Reflex
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -Install
[Environment]::SetEnvironmentVariable("ANTHROPIC_API_KEY", "<your key>", "User")   # then reopen PowerShell
.\.venv\Scripts\python.exe scripts\hello_driver.py
```
