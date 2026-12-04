# Reflex

> An agent should not need to think every time it acts.

**Skill compilation and verified replay for computer-use agents on Windows.**
Claude explores a desktop task once. Reflex compiles that run into a *skill*: UI-element targets,
parameters, and a check before and after every step. From then on the skill replays locally with
**zero model calls**, in the background, without touching your mouse or keyboard. When the UI no
longer matches, only the broken step goes back to Claude, and the repair is compiled back into the skill.

![Demo: the T3 skill runs Calculator and Notepad in the background while the user keeps typing in another window](docs/demo.gif)

*The T3 skill computes (123 + 456) × 7 in Calculator, reads the result off the screen and saves it with
Notepad, all in the background, while a "user" keeps typing in another window. All 143 keystrokes
arrived. Other windows are blanked out in this recording.*

## Results

10 Windows tasks in 7 apps, measured on one machine (Windows 11, i7-11800H). Cold = Claude Sonnet doing
computer use from scratch (screenshots + mouse/keyboard). Warm = replaying the compiled skill.

![Cold start vs warm replay per task](benchmarks/speed.png)

| Task | Cold start | Warm replay | Speed-up | Model calls | Cost per run |
|---|---|---|---|---|---|
| T1 Notepad: type text, save as | 16.8 s | 3.42 s | 4.9× | 4.0 → 0 | $0.034 → $0 |
| T2 Explorer: rename 3 files, move them | 47.6 s | 7.95 s | 6.0× | 8.0 → 0 | $0.066 → $0 |
| T3 Calculator → Notepad | 56.4 s | 5.00 s | 11.3× | 9.3 → 0 | $0.066 → $0 |
| T4 Notepad: find & replace, save | 16.2 s | 2.10 s | 7.7× | 4.7 → 0 | $0.037 → $0 |
| T5 Explorer: new folder, move a file | 21.1 s | 4.60 s | 4.6× | 5.3 → 0 | $0.041 → $0 |
| T6 Explorer: Properties → read-only | 30.1 s | 4.50 s | 6.7× | 7.3 → 0 | $0.051 → $0 |
| T7 Paint: resize 50 %, save as PNG | 64.7 s | 10.18 s | 6.4× | 11.7 → 0 | $0.073 → $0 |
| T8 Edge: print a page to PDF | 49.2 s | 7.17 s | 6.9× | 7.3 → 0 | $0.053 → $0 |
| T9 Word: save a document as PDF | 89.2 s | 10.95 s | 8.1× | 12.3 → 0 | $0.087 → $0 |
| T10 Excel: add a row, save | 42.7 s | 6.36 s | 6.7× | 7.0 → 0 | $0.054 → $0 |
| **All ten** | 434.1 s | 62.2 s | **7.0×** | | |

Warm replays passed 50/50 in one regression run of all ten skills. T1–T6 run fully in the background;
T7–T10 keep 1–4 foreground keyboard steps (shortcuts with no background route yet). T7–T10 were made
with the SDK's `learn()` on apps Reflex had not seen before, with no manual edits. Cold numbers are
means of 3 runs and warm numbers means of 5. Full report and the CSV behind every number:
[`benchmarks/REPORT.md`](benchmarks/REPORT.md).

**Robustness** (warm replay under perturbation):

| Perturbation | Tasks | Result |
|---|---|---|
| An unrelated app pops up a top-most dialog | T1–T3 | 9/9 |
| Windows moved twice mid-run / shrunk to 560×520 | T1–T3 | 9/9 / 9/9 |
| Boundary params: Chinese text, spaces, 1,500-char lines, 0, 900,000,000 | T1–T4 | 15/15 |
| User keeps typing in another window | T1–T6 | 14/18 runs lost no keystroke. T2 lost 1 key once; T6 lost 1–15 (its Properties dialog takes focus) |
| UI mismatch: a field renamed / a "replace?" dialog appears | T1 | repaired with 1 model call ($0.02); the repaired skill then passes with 0 calls |

## How it works

```mermaid
flowchart LR
    A["Claude computer use<br/>(explores once, recorded)"] -->|"actions + UIA element<br/>under every click"| B["Compile"]
    B -->|"params · pre/post checks ·<br/>background routes · screen reads"| C["Auto clean-up<br/>(replay-verified)"]
    C --> D[("Skill JSON<br/>versioned")]
    D --> E["Verified replay<br/>0 model calls"]
    E -->|"a check fails"| F["Fallback:<br/>Claude repairs one step"]
    F -->|"candidate version,<br/>promoted after a clean replay"| D
```

- **Record.** Each cold run logs every action plus the UI Automation element it hit (role, name, parent path).
- **Compile.**
  - *Targets:* coordinates become element targets, found by name + role, then by parent path. A target must match exactly one element, otherwise the step stops. The compiler never falls back to blind clicks.
  - *Params:* values the caller declared (file name, text, operands) become `{params}`.
  - *Screen reads:* a number that was read off the screen (Calculator's display) becomes a `read` step into `{$var}`.
  - *Checks:* each step gets a post-check, which is the next step's pre-check (*wait until the next target exists*), plus file checks.
  - *Background routes:* foreground shortcuts are rewritten. Ctrl+S becomes a click on `File › Save`, Ctrl+X/V become command-bar clicks, single keys go to the window by message, and calculator typing becomes button clicks.
- **Clean up automatically.** Units of the recorded run are dropped one at a time, and a drop is kept only if the task still passes on replay. The result must then pass 3 replays in a row. Steps that carry a param are never dropped.
- **Replay.** Each step runs pre-check → action → post-check, with adaptive timeouts. If a skill window steals the focus, the replayer hands it back. Optional steps run only when their dialog actually appears.
- **Fall back.** A failed check hands just that step to Claude, together with the element list and a screenshot. Claude rebinds a renamed target or inserts the missing steps. The repair is saved as a *candidate* version and promoted only after a clean replay. A popup from an unrelated app is closed but never written into the skill.

Two of the six steps in `skills/notepad_save.v2.json` (abridged). Ctrl+S became a click on
`File › Save`, and Enter in the Save-as dialog is sent to that window in the background:

```json
{"action": "click",
 "target": {"role": "MenuItem", "label": "Save", "window_app": "Notepad.exe"},
 "pre":  [{"exists": "@target"}],
 "post": [{"exists": {"role": "Edit", "label": "File name:", "window_title": "Save as"}}],
 "timeout_ms": 5000}

{"action": "key", "value": "Return", "bg": true, "window_title": "Save as",
 "post": [{"file_updated": "{path}"}, {"window_gone": {"title": "Save as", "app": "Notepad.exe"}}],
 "side_effect": "irreversible"}
```

Built on [Cua Driver](https://github.com/trycua/cua) for UI Automation access and background input.
The model is used only to explore (cold runs) and to repair steps (fallback).

## Try it (Windows 11)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1   # checks, .venv, deps incl. cua-driver (-Install: also Python/Git via winget)
$env:ANTHROPIC_API_KEY = "<your key>"
.\.venv\Scripts\Activate.ps1
pip install -e .                               # the SDK: import reflex_replay (not on PyPI yet)
python scripts\hello_driver.py                 # sanity check: Calculator 6 × 7 via UI Automation
```

Your own task, from Python (keep hands off while it learns: cold runs use the real mouse and keyboard):

```python
import reflex_replay as rr

rr.learn("save_note", "Open Notepad, type exactly: {text}\nThen save the file as {path}",
         params={"text": "hello", "path": r"C:\work\note.txt"},
         workdir=r"C:\work")          # restored before every clean-up trial
rr.run("save_note", params={"text": "bye", "path": r"C:\work\bye.txt"}, confirm="auto")  # 0 model calls
rr.list_skills()                      # skills live in ~/.reflex/skills
```

`learn()` runs Claude 3 times while recording, compiles the cleanest run, asks Claude once for an
end-state check (or takes yours: `check=[{"file_updated": "{path}"}]`), removes junk steps by replaying,
and saves a skill verified 3/3. A path param also covers its folder and file name, so "go to the folder,
double-click the file" stays parametric. Tip: use param values that differ from the app's defaults
(e.g. not the PDF name Word suggests), otherwise the run never types them and `learn()` refuses.

### Use it from Claude (MCP)

`reflex-mcp` exposes four tools over stdio: `list_skills`, `run_skill` (0 model calls; refuses skills with
irreversible steps until the user confirms, then `allow_irreversible=true`; repairs one mismatched step
for at most $0.10), `learn_skill` (a background job that drives the real mouse and keyboard for minutes)
and `get_job`.

```powershell
pip install -e ".[mcp]"
claude mcp add reflex -- D:\Reflex\.venv\Scripts\reflex-mcp.exe          # Claude Code
```

Claude desktop app: add this to `claude_desktop_config.json` while the app is closed, then start it
(Settings → Desktop app → Extensions → Local MCP servers → *Edit config* opens the right file; the
Microsoft Store build keeps it under `%LOCALAPPDATA%\Claude-Data\claude_*\`):

```json
{ "mcpServers": { "reflex": { "command": "D:\\Reflex\\.venv\\Scripts\\reflex-mcp.exe",
                              "args": ["--skills-dir", "D:\\Reflex\\skills"] } } }
```

Then ask in a chat: *"Use Reflex to print D:\work\page.html to D:\work\out.pdf"*. Claude picks
`edge_print_pdf` from `list_skills` (each skill lists its task and example params) and replays it.

The benchmark:

```powershell
# close Notepad / Paint / Word / Excel first
python scripts\learn_bench.py --task T7        # T7-T10: make the skill with the SDK
python scripts\bench.py --model claude-sonnet-5-5 --tasks T4 --trials 3 --record --yes  # T1-T6: explore + record
python scripts\build_skill.py --task T4        # cleanest run -> auto clean-up -> compile -> verify 3/3
python scripts\replay.py --tasks T1,T7 --trials 5   # replay: 0 model calls
python scripts\replay.py --tasks T4 --trials 3 --perturb typing   # keep typing elsewhere meanwhile
python scripts\replay.py --scenario rename --trials 3    # T1 with a renamed field -> 1-step repair
python scripts\report.py                       # benchmarks/REPORT.md + speed.png
```

Tasks, their setup and their checks live in `reflex_replay/bench.py`. Everything happens inside `sandbox/`.

## Repository

| Path | What |
|---|---|
| `reflex_replay/recorder.py` · `compiler.py` · `background.py` · `reads.py` | record → compile (incl. background routes, screen reads) |
| `reflex_replay/cleaner.py` | automatic trace clean-up (replay-driven) |
| `reflex_replay/replay.py` · `timeouts.py` · `fallback.py` · `skills.py` | verified replay, adaptive timeouts, 1-step fallback, versions / candidates |
| `reflex_replay/sdk.py` · `checks.py` · `env.py` · `home.py` | public API (`learn` / `run` / `list_skills`), end-state checks, resets between trials |
| `reflex_replay/mcp_server.py` | MCP server `reflex-mcp` (list / run / learn / job status) |
| `reflex_replay/bench.py` · `perturb.py` | the 10 tasks, perturbations |
| `skills/` | compiled skills (JSON, versioned) |
| `benchmarks/` | CSVs, `manifest.json`, `REPORT.md`, chart |
| `docs/DESIGN_SKILL_REPLAY.md` | design + every decision (D1–D89) and experiment, in Chinese |
| `progress.md` | progress log with all experiments, including failed ones (Chinese) |

## Limitations

- **Windows only, and tested on one machine.** UI languages other than this machine's were not tested (zh-CN Explorer / Edge, en-US Notepad / Calculator / Paint / Word / Excel).
- **The shortcut → UI-element table is hand-written** for Notepad, Explorer and Calculator. Elsewhere an unmapped shortcut uses the foreground keyboard (T7–T10: 1–4 steps each). Planned: Claude maps unknown shortcuts once at compile time.
- **App state a skill relies on is not reset by Reflex**: e.g. T9 assumes Word's "Open file after publishing" stays off (Word remembers it). `learn()` resets files in `workdir=` and closes the windows it opened; anything else is your `setup=`.
- **A skill replays what was done, it does not decide.** If the right keystrokes depend on the current state (e.g. whether a file already ends with a line break before a line is appended), the replay does what the recorded run did. A precise end-state check (`file_last_line`) catches the difference, and the 1-step repair can then fix it.
- **Some system dialogs take focus** (T6's Properties). The focus guard hands focus back, but a few keystrokes can be lost.
- **Not supported yet:** modifier clicks (Ctrl+click multi-select), loops over a variable number of items, automatic marking of irreversible steps, check-box state in non-Win32 dialogs.
- **Not on PyPI yet** (`pip install -e ".[mcp]"` from this repo works). The MCP server was tried with the Claude desktop app on Windows only.

## Roadmap

- Publish `reflex-replay` to PyPI.
- Automatic side-effect levels and safety checks (needed before strangers compile skills for their own apps).
- Compile-time mapping of unknown shortcuts by Claude (verified by replay before use).
- UIA-native multi-select and AutomationId targets, to remove the remaining focus grabs.
- Skill store + matching, `for_each` steps.

## License

[Apache-2.0](LICENSE).
