# Reflex

> An agent should not need to think every time it acts.

The first time you do something on a computer, you look and think. After that you just do it. Agents look and
think every time. Reflex gives them the second part:

- **The first time**, Claude works the task out.
- **The second time, nobody thinks.** The finished run has become a *skill* that replays locally:
  **7.0× faster on 10 Windows tasks, 50 of 50 replays passed, no model calls.**
- **If something has to be chosen, it asks once.** With new inputs or changed page content, browser skills run locally up
  to the choice, ask Claude, and carry on: **6.7 s instead of 18.1 s, 30 of 30 correct**, on the sites we developed
  with. On websites it had never seen, it saved about 10 % on looking things up, and more on forms (see below).
- **If the screen does not match, Reflex asks too.** Every step is checked. A failed check goes back to Claude instead of
  clicking on blindly.

![The same order placed twice, side by side in real time: 14.3 seconds and 6 model calls the first time, 2.5 seconds and none the second time](https://raw.githubusercontent.com/LovRanRan/reflex/main/docs/demo_web.gif)

*Look up a promotion code, apply it, add gift wrap, place the order. Real speed on a local test shop, including browser
start and model time. Each side is the median of three runs, not the best one.*

## Results

One Windows 11 machine, Claude Sonnet 5.5.

### The second time

| | First time | Replay | Replays passed | Model calls per replay |
|---|---|---|---|---|
| 10 Windows tasks in 7 apps | 434.1 s in total | **62.2 s (7.0×)** | 50/50 | 0 |
| 8 browser tasks, same inputs | 14.9 s on average | **3.5 s (4.2×)** | 24/24 | 0.4 |
| 10 browser tasks, new inputs | 18.1 s on average | **6.7 s (2.7×)** | 30/30 | 1.3 |
| 7 tasks on websites never used before, new inputs | 60.7 s on average | 53.8 s (1.1×) | 15/21 | 8.8 |
| 7 tasks on another set of new websites, after fixes | 20.6 s on average | 18.9 s (1.1×) | 21/21 | 4.3 |
| 7 forms and calculators on a third set of new websites | 68.2 s on average | 23.3 s (2.9×, mostly from two tasks) | 21/21 | 3.7 |

- **Desktop:** Notepad, Explorer, Calculator, Paint, Edge, Word and Excel, 4.6× to 11.3× per task. The first time is
  our own screenshot agent (Claude computer use) at the default thinking effort. In the browser, low
  effort made that agent 8 % faster. Every task: [`benchmarks/REPORT.md`](https://github.com/LovRanRan/reflex/blob/main/benchmarks/REPORT.md).
- **Browser:** the first time is Reflex planning with Claude. Five tasks replay with no model call. Three end in a
  question about the page, and Claude writes that answer.
- **New inputs in the browser** means another product category, customer or number of orders. When a skill is made, Claude
  marks once (half a cent) what had been picked from the page, like the cheapest item in stock. A replay stops there,
  Claude sees the page and the old steps, and says what to change. The first time is Reflex planning those same inputs.
  Plain skills, without the question, took 17.3 s.
- **Same inputs, changed page:** a cheaper keyboard was back in stock, or a newer email had arrived. Plain skills repeated
  the old choice and reported success, wrong 6 times out of 6. Skills that ask were right 6 out of 6 (8.3 s).
- We fixed these test inputs, two new tasks and the pass marks before writing the code. But we wrote them ourselves, on
  the sites we developed with, and one task had no unseen inputs left.
- **Websites never used before:** so we had a Claude that had not read our code write one task for each of eight public
  websites, fixed the pass marks, and ran it once. It failed two of three marks: 89 % of the first-time run instead of
  60 %, and three wrong answers reported as success (a price filter that both ways of working missed). First-time runs
  passed 13 of 24. One task could not be learned at all, so it has no replay. The main reason is that Reflex could not
  operate parts of these pages: buttons with an icon in their name, hidden checkboxes, rows of identical buttons, long
  texts cut off before the price. Version 0.2.0 fixes the first three and most of the fourth.
- **Eight more new websites, after the fixes**, with the same rules and the same pass marks, run once. Two of three marks
  passed: all 21 replays were right and none reported a wrong answer. **The time mark failed again: 92 % instead of
  60 %.** First-time runs passed 21 of 24. In two of those a text was cut off, and Claude said it answered from memory.
  One task could not be learned: its coffee cups are clickable areas that are no buttons. Version 0.2.1 sees those.
- **What this means:** a skill saves time when the steps stay the same and only the values change. Searching an
  earthquake catalog for other dates took 8.9 s instead of 27.9 s. When the work is reading a page and picking something,
  Claude still has to do that, and a skill saves little or nothing. Since then skills ask less often. On the same seven tasks
  that gave 70 % instead of 92 %, but those are the tasks we improved it on, so it is not a test result.
- **Forms and calculators on eight more new websites**, the kind of task a skill should be good at: at least eight actions,
  the same steps every time, other values. Again a Claude that had not read our code chose the sites and wrote the tasks,
  and we ran it once, with a stricter time mark (50 %). All three marks passed: **34 % of the time, 21 of 21 right, no wrong
  answer reported.** But two tasks make most of that difference. Without the biggest one it is 59 %, and the middle task
  took 58 %. In those two, input fields have no name Reflex can show to Claude, so the first run tries many ways to point
  at them. The skill remembers the way that worked. The eighth task has no replay: it asks to submit a practice form, and
  our test program does not allow that on other people's websites. The test ran on code
  between 0.2.1 and 0.2.2. Version 0.2.2 calls such a field by the text next to it. First-time runs of the same seven tasks went from 68.2 s to 23.5 s and
  replays from 23.3 s to 10.9 s, again not a test result. Every task:
  [`docs/BENCH_WEB.md`](https://github.com/LovRanRan/reflex/blob/main/docs/BENCH_WEB.md) §8.2, §8.5, §8.7, §8.9 and §8.10 (Chinese).

Six of the ten desktop skills run fully in the background, and four need the keyboard for 1 to 4 steps:

![Demo: a skill runs Calculator and Notepad in the background while the user keeps typing in another window](https://raw.githubusercontent.com/LovRanRan/reflex/main/docs/demo.gif)

*A skill computes (123 + 456) × 7 in Calculator and saves the result with Notepad while a "user" types in another
window. All 143 keystrokes arrived. Other windows are blanked out.*

We stress-tested some of them. Three skills passed with a foreign dialog popping up (9/9) and with windows moved or
shrunk mid-run (18/18), and four passed with Chinese, very long or extreme inputs (15/15). With someone typing in another
window, 14 of 18 runs of the six background skills lost no keystroke. When a field was renamed or an extra dialog
appeared in the Notepad skill, one model call ($0.02) repaired it.

### The first time

We hoped that planning several steps per model call would make first runs faster too. It did not beat a good
screenshot agent. 8 browser tasks × 3 runs, low effort, every row 24/24:

| | Seconds | Model calls | Cost per run |
|---|---|---|---|
| *Session 1, run alternately* | | | |
| Screenshot agent (Claude computer use) | 15.1 | 6.5 | $0.034 (about $0.05 without a warm cache) |
| Reflex | 14.9 | 4.6 | $0.042 |
| *Session 2* | | | |
| Reflex | 14.2 | 4.5 | $0.041 |
| Reflex without expectations | 12.7 | 5.0 | $0.028 |
| Page as text, one step per call | 15.9 | 7.4 | $0.038 |
| browser-use 1.0.9 | 18.3 (14.1 by its own clock, without start-up) | 5.6 | $0.016 |

- **Planning several steps helps, but it is not special.** It cut the time by 20 % against one step per call. Our
  screenshot agent already sends several actions at once.
- **Expectations cost time in first runs and pay off in replay.** Saying what should appear after each step made these
  runs 12 % slower and caught no real failure. In replay, a form rejected a phone number: the skill with checks
  noticed and asked Claude (3/3), the one without reported success with nothing booked (0/3). That is one task, so
  take it as a hint.
- **We missed our own target**: at most 50 % of the calls and 60 % of the time of one step per call. It was 60 %
  and 89 %.
- **On the desktop the picture is unclear.** On three new tasks Reflex took 23.9 s against 22.6 s for the screenshot
  agent. After we fixed false alarms it was 17.2 s against 23.8 s, but we chose those fixes while looking at the same
  tasks, and the screenshot agent spent 11 s per run on waits it had written itself.

The longer story, including the mistake that made Reflex look 26 % faster for a while: [`docs/WRITEUP.md`](https://github.com/LovRanRan/reflex/blob/main/docs/WRITEUP.md).
Raw data: [`benchmarks/`](https://github.com/LovRanRan/reflex/tree/main/benchmarks).

## How it works

```mermaid
flowchart LR
    A["First run:<br/>Claude does the task"] -->|"steps + UI elements"| B["Compile"]
    B -->|"params, a check<br/>around every step"| C[("Skill<br/>JSON")]
    C --> D["Replay locally<br/>no model calls"]
    D -->|"a check fails"| E["Claude repairs the step<br/>or takes over"]
```

Browser and desktop share the idea but not yet the pipeline:

| | Browser | Windows desktop |
|---|---|---|
| First run | Claude reads the page as text and plans up to 8 steps at a time, each with what should appear afterwards. Reflex runs and checks them locally. | Claude computer use (screenshots, mouse, keyboard), recorded three times together with the UI element under every click. |
| Compile | The run's own steps and expectations become the skill. Values that came from the task become parameters. | Coordinates become element targets and shortcuts become background actions. Steps the task does not need are found by replaying without them. The result must pass 3 replays in a row. |
| A check fails | Claude takes over from that step. | Claude repairs that one step. The repair is kept after a clean replay. |

A target must match exactly one element, otherwise the step stops.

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
 "side_effect": "none"}
```

Built on [Cua Driver](https://github.com/trycua/cua) (UI Automation, background input) and
[Playwright](https://playwright.dev/python/).

## Try it (Windows 11)

**1. Install it and watch it work.** No API key needed yet:

```powershell
pip install "reflex-replay[browser,mcp]"      # Python 3.11 or newer; runs in your Chrome or Edge
reflex-demo
```

`reflex-demo` replays an order in a small shop that only exists on your computer. With a key, Claude works the order out
first, and then Reflex repeats it and buys another product. One run:

```text
First time, Claude works it out:    15.4 s, 5 model calls ($0.05)
Second time, Reflex replays it:      2.1 s, no model calls, browser start included
Another product (keyboard):          4.3 s, 1 model call, browser start included
```

**2. Set your API key** ([get one](https://platform.claude.com/settings/keys)), then open a new terminal:

```powershell
setx ANTHROPIC_API_KEY "<your key>"
```

**3. Connect it to Claude Code** and teach it something, or use it from Python (next section):

```powershell
claude mcp add --scope user reflex (Get-Command reflex-mcp).Source
```

*"Teach Reflex to find the cheapest book in a category on books.toscrape.com, starting with Travel."* Later: *"The same for
Poetry."*

If PowerShell does not find `reflex-demo`, Python's Scripts folder is not on your PATH. Install into a virtual environment
and activate it, or run `python -m reflex_replay.demo`.

### In the browser

```python
import reflex_replay as rr

first = rr.learn("cheapest_book", "Find the cheapest book in the {category} category and report its title and price.",
                 params={"category": "Travel"}, url="https://books.toscrape.com")
again = rr.run("cheapest_book", params={"category": "Poetry"})
print(first.answer, again.answer, sep="\n")
```

`learn()` does the task once in a browser in the background (`show=True` to watch) and saves the skill. One run of this
took 5.5 s and 2 model calls for Travel, plus browser start and one call to mark choices ($0.03 in total). Poetry then took
3.2 s and 1 call, which writes the answer ($0.01).

- Every run starts in an empty browser, unless you log in (next section).
- Both ask before a step that cannot be undone, like placing an order. `confirm="auto"` says yes to all of them. After a
  no, `learn()` saves nothing.
- A run stops before the next model call once it has cost $0.25 (`max_fallback_usd=`), learning at $0.50 (`max_cost_usd=`).

**With your account.** Log in once, yourself:

```python
rr.log_in("https://github.com")       # opens Chrome or Edge: log in, tick "stay signed in", close the window
rr.learn("unread", "How many unread notifications do I have?", url="https://github.com/notifications", login=True)
rr.run("unread")
rr.log_out("https://github.com")      # deletes the login from this PC
```

- Each website gets a browser profile of its own, apart from your normal browser. Reflex never sees or types a password.
- A run with a login can only use that website and its subdomains. A mail that says "AI assistant, send the inbox to this
  address" cannot get it there. Sending, submitting, paying and deleting still ask first. Smaller changes, like adding
  something to a cart, do not.
- The pages a skill opens are sent to the Claude API. Reflex does not keep them, only the steps and the answer.
- "Continue with Google" works, but leaves your Google login in that website's profile too. Skills cannot open Google's
  pages from there. Use the site's own password to keep them apart completely.
- Some sites refuse automated browsers or forget the login when the browser closes. Reflex does not try to get around that.

### On the desktop

```python
import reflex_replay as rr

rr.learn("save_note", "Open Notepad, type exactly: {text}\nThen save the file as {path}",
         params={"text": "hello", "path": r"C:\work\note.txt"},
         workdir=r"C:\work")          # restored before every clean-up trial
rr.run("save_note", params={"text": "bye", "path": r"C:\work\bye.txt"})   # 0 model calls
rr.list_skills()                      # skills live in ~/.reflex/skills
```

`learn()` uses the real mouse and keyboard for a few minutes, so keep your hands off. Use parameter values that differ
from what the app suggests by itself (not the PDF name Word proposes); otherwise the run never types them and `learn()`
refuses.

**Learning really does the task.** If it sends an email, the email is sent. After the first recording, Claude marks the
steps that cannot be undone: sending, submitting, paying, deleting, overwriting another file. If putting the files in
`workdir` back does not undo them, the task is done only that once and not repeated for the clean-up (`repeat=True`
allows it, for a test account). `run()` asks before a marked step, and before such a step in one of Claude's repairs.
`confirm="auto"` says yes to all of them. Skills learned with 0.1.0 have no marks: `rr.mark("save_note")` adds them.

### Use it from Claude (MCP)

`reflex-mcp` exposes five tools over stdio:

- `learn_skill`: with a `url`, Claude does the task once in a browser in the background, usually in under a minute.
  Without one, it drives the real mouse and keyboard for minutes.
- `log_in`: opens a window where you log in to a website, for skills that need your account (`login=true`).
- `run_skill`: replays a skill. On the desktop that takes no model calls, and repairing one mismatched step costs at most
  $0.10. Browser skills may ask Claude on the way.
- `list_skills`, and `get_job` for learning on the desktop and browser runs that take longer than 45 seconds.

`run_skill` and learning on a website stop before anything that cannot be undone. Claude then asks you, and calls again
with `allow_irreversible=true`. Learning on the desktop does not stop: it really does the task. Reflex makes its own model
calls, so it needs the API key.

Claude Code: step 3 above. Your skills are in `~/.reflex/skills`. `--skills-dir` below points to the example skills in a clone
of this repository instead. Leave `args` out to use your own.

Claude desktop app: put the path that `(Get-Command reflex-mcp).Source` prints into this, and add it to `claude_desktop_config.json` while the app is closed, then start it
(Settings → Desktop app → Extensions → Local MCP servers → *Edit config* opens the right file; the
Microsoft Store build keeps it under `%LOCALAPPDATA%\Claude-Data\claude_*\`):

```json
{ "mcpServers": { "reflex": { "command": "D:\\Reflex\\.venv\\Scripts\\reflex-mcp.exe",
                              "args": ["--skills-dir", "D:\\Reflex\\skills"] } } }
```

Then ask in a chat: *"Use Reflex to print D:\work\page.html to D:\work\out.pdf"*. Claude picks
`edge_print_pdf` from `list_skills` (each skill lists its task and example params) and replays it.

### Run the benchmarks

```powershell
git clone https://github.com/LovRanRan/reflex.git
cd reflex
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1        # checks, .venv, dependencies
.\.venv\Scripts\Activate.ps1
pip install -e ".[browser]"
python -m playwright install chromium
python scripts\replay.py --tasks T1,T7 --trials 5                # desktop replay; close Notepad and Paint first
python scripts\bench_web.py --arms B0,R --tasks local --runs 1   # browser, headless
python scripts\bench_web.py --arms S --tasks local --runs 1 --skills benchmarks\web\skills   # browser replay
python scripts\bench_web.py --arms SA --tasks local --k 2 --runs 1 --skills benchmarks\web\skills   # new inputs
```

## Repository

| Path | What |
|---|---|
| `reflex_replay/predict/` · `drivers/` | plan several steps, run and check them, compile and replay browser skills |
| `reflex_replay/recorder.py` · `compiler.py` · `background.py` · `reads.py` · `cleaner.py` | desktop: record, compile, clean up |
| `reflex_replay/replay.py` · `timeouts.py` · `fallback.py` · `skills.py` | desktop: replay, one-step repair, versions |
| `reflex_replay/sdk.py` · `web.py` · `mcp_server.py` | `learn` / `run` / `list_skills`, their browser part, MCP server |
| `reflex_replay/marks.py` · `logins.py` | steps that cannot be undone; logins for browser skills |
| `reflex_replay/demo/` | `reflex-demo` and its shop |
| `skills/` · `benchmarks/web/skills/` | compiled skills |
| `benchmarks/` | tasks, test sites, raw results, reports |
| `docs/DESIGN_PREDICTIVE.md` · `docs/BENCH_WEB.md` · `docs/DESIGN_SKILL_REPLAY.md` · `progress.md` | designs, decisions and every experiment, including failed ones (Chinese) |

## Limitations

- **Windows only, one machine.** Other UI languages were not tested, and neither was the browser part on macOS or Linux.
- **Unfamiliar websites can fail.** On eight public sites that Reflex had never seen, first-time runs passed 13 of 24. After
  fixes, they passed 21 of 24 on eight others, and 19 of 24 on a third set of forms and calculators. Content inside frames, like full-page ads, is invisible to it. On large
  pages long texts are shortened, and the part that matters can be missing.
- **Skills save little on tasks that are mostly reading and choosing.** On the first two sets of new sites a replay took
  about 90 % of the first-time run.
- **Logins are new.** They were tested on a small mail site of our own, with one planted instruction (ignored 5 times out of
  5), and on GitHub with one read-only task. A link on the same website that changes something when it is opened is not asked about.
- **Small benchmarks.** 10 desktop and 34 browser tasks, 3 to 5 runs each. Seven browser tasks run on test sites we built.
- **Desktop skills repeat, they do not decide.** If the right steps depend on what is on screen, they do what the recorded
  run did. Only browser skills can ask about a choice, and only where Claude marked one.
- **Marks can be wrong.** Claude and a word list find the steps that cannot be undone. They caught all of them in 20
  made-up cases (3 runs each) that we wrote ourselves. Look at `list_skills` before you trust a skill with real mail or
  money.
- **Desktop and browser skills are separate.** Planning several steps also works on the desktop, but those runs cannot
  be compiled into skills yet.
- **Some shortcuts still need the foreground.** The table that turns shortcuts into background clicks is hand-written
  for Notepad, Explorer and Calculator.
- **Some system dialogs take focus**, and a few keystrokes can be lost (Explorer's Properties dialog).
- **App state is yours to reset.** `learn()` restores files in `workdir` and closes the windows it opened. Settings an
  app remembers are not touched.

## Roadmap

- Let Claude map unknown shortcuts once at compile time, verified by replay.
- Compile desktop plans into skills, and write repairs back into browser skills.

## License

[Apache-2.0](https://github.com/LovRanRan/reflex/blob/main/LICENSE).
