# The second time should be free

*What we built to make computer-use agents faster, what worked, and the bug that flattered us.*

Watch an AI agent use a computer and you notice the pauses. It looks at the screen, thinks, clicks, and looks again. Our
screenshot agent needed 89 seconds to save a Word document as a PDF. It needs about as long tomorrow, because nothing it
did today is kept.

People work differently. They do a few familiar steps in one go, and once they know a task they stop thinking about it.
Reflex tries to give agents both habits. One of them paid off.

## Habit one: do not think the second time

The first time, Claude does the task. Reflex compiles that run into a *skill*: a list of steps, each aimed at a UI
element ("the button called Save") instead of a screen position, with a check of what should be true afterwards. The
next time, the skill runs locally and no model is called.

On ten Windows tasks in seven apps, the screenshot agent needs 434 seconds in total and the skills need 62. That is
7.0 times faster, and 50 of 50 replays passed. On eight browser tasks with the same inputs, the average fell from
14.9 to 3.5 seconds, 24 of 24.

Three details did most of the work:

- **Delete steps by experiment.** Recorded runs are full of detours. The compiler removes a step, replays the task and
  keeps the cut only if the result is still right. One recording went from 46 steps to 20.
- **Wait for the next thing, not for a time.** The check after a step is usually "the next target exists", so a replay
  goes as fast as the app allows.
- **Stop when unsure.** A target has to match exactly one element. If a button was renamed, the skill does not guess. It
  asks Claude, and on the desktop the repair is saved. One repair cost about two cents.

### Where it stops working

A skill repeats. It does not decide.

We gave the browser skills new inputs: another product category, another customer, another number of orders to ship.
Only two of the eight could then replay to the end. Those two took 4.1 seconds instead of 11.5. The others have to pick
something from the page, such as the cheapest item in stock, and that is a decision. Claude took over or planned the task
from the start, all 24 runs ended correctly, and the six tasks saved almost no time.

There was a worse case. We kept the inputs and put a cheaper keyboard back in stock. The skill bought the old one, every
check passed, and it reported success.

### One question instead of none

So we let browser skills ask. When a skill is made, Claude looks at the steps once and marks what had been picked from the
page: this product, that order number, a code from an email. That costs half a cent. A replay with new inputs runs
locally up to the first mark. There Claude gets the page and the numbered old steps, and answers with changes: "Travel
Mouse instead of Compact Keyboard, then steps 6 to 12 as before". It can skip steps or repeat them.

If the inputs are the same and every page so far is identical to the first run, nothing can have changed the choice, and
the skill does not ask.

This time we wrote the test first: new inputs for all eight tasks, two new tasks, and the pass marks. Only then did we
write the code.

| 10 browser tasks, new inputs, 3 runs each | Seconds | Model calls | Correct |
|---|---|---|---|
| First time (Reflex planning) | 18.1 | 5.2 | 30/30 |
| Skill that only repeats, Claude takes over | 17.3 | 4.0 | 30/30 |
| Skill that asks | 6.7 | 1.3 | 30/30 |

The target was 60 % of the first-time run, and it came out at 37 %. With the same inputs and changed pages, the skills that
only repeat were wrong in all six runs without noticing, and the skills that ask were right in all six.

Some caution is due. We wrote the test ourselves, on the same sites we developed with, and one of the ten tasks had no
unseen inputs left. If Claude misses a mark, the skill will still repeat an old choice. Desktop skills cannot ask
about a choice yet.

### Then we left home

So we asked a Claude that had not read our code to write one task for each of eight public websites Reflex had never
seen. We fixed the pass marks, ran it once, and changed nothing afterwards.

| 7 tasks on new websites, new inputs, 3 runs each | Seconds | Model calls | Correct |
|---|---|---|---|
| First time (Reflex planning) | 60.7 | 10.2 | 13/21 |
| Skill that asks | 53.8 | 8.8 | 15/21 |

That is 89 % of the time, not 37 %. The eighth task could not be learned in three tries.

The skills were not the main problem. Reflex could not operate parts of these pages. One shop puts an icon in front of
"Add to cart". The icon is a character in the button's name. Claude left it out, and Reflex wanted an exact match.
Another hides its checkboxes behind styled labels. A third puts the description and the price in one long text, and we
cut texts at 160 characters, so Claude never saw a price and opened the products one by one.

Three times a skill reported a wrong answer as a success. The shop's filter hides everything above 100 dollars unless
you move a slider, and the right answer cost 172.52. First-time runs fell for it as well, three out of three.

Our own test sites have tidy lists and plainly named buttons, because we built them. We had measured how well Reflex
works on pages that suit it.

We have since fixed the icons, the checkboxes, the cut texts and rows of identical buttons. Two tasks that had never
passed with these inputs now take 20 and 57 seconds. That proves little, because we fixed them while looking at those
very pages.

So we did it again: eight other websites, again chosen and written by a Claude that had not read our code, the same pass
marks, one run.

| 7 tasks on eight other websites, new inputs, 3 runs each | Seconds | Model calls | Correct |
|---|---|---|---|
| First time (Reflex planning) | 20.6 | 4.7 | 21/21 |
| Skill that asks | 18.9 | 4.3 | 21/21 |

Every answer was right this time. Two of them should not count for much: a text was cut off again, and in two first-time
runs Claude wrote that it was giving the number from memory. The eighth task failed every time: you order
a coffee by clicking a drawing of a cup, and the cup has no name Reflex could show to Claude.

But the skills were hardly faster: 92 % of the time, and the mark was 60 %. This time we cannot blame the pages. Only one
task was the kind a skill is good at, the same search form with other dates, and it went from 27.9 to 8.9 seconds. In the
others the work was to read a page and pick something. Claude has to do that every time, and two of them needed only two
calls to begin with in most runs.

A skill remembers how to get somewhere. It cannot remember what you will find there.

So the third test was only about getting somewhere: forms and calculators on eight more new websites, at least eight
actions each, the same steps with other values. That is home ground for a skill, so we tightened the time mark to 50 %.

| 7 forms and calculators, new inputs, 3 runs each | Seconds | Model calls | Correct |
|---|---|---|---|
| First time (Reflex planning) | 68.2 | 11.4 | 19/21 |
| Skill that asks | 23.3 | 3.7 | 21/21 |

It passed, at 34 %. Before you quote that number: two tasks make most of it, and without the biggest one it is 59 %. In both,
the input fields have no name in the page's structure. The first run spent up to 30 calls finding a way to point at them. The
skill already knew one. (Reflex now calls such a field by the text next to it, which cut the first run of these tasks to a
third. We fixed it on these very pages, so that is no test result.) The eighth task could not be finished, because it asked to submit a practice form and our own test
program does not allow that on other people's websites.

## Habit two: think less often the first time

This was the idea we were most excited about. Let Claude plan up to eight steps in one call and say what should appear
after each: "the cart opens", "the total changes". Those are *expectations*. Reflex runs the steps locally, checks the
expectations and only calls Claude again when something is off. Fewer calls should mean less waiting.

To see which part helps, we measured them separately on the eight browser tasks, three runs each, all 24 correct:

| | Seconds | Model calls |
|---|---|---|
| One step per call | 15.9 | 7.4 |
| Several steps per call | 12.7 | 5.0 |
| Several steps and expectations (Reflex) | 14.2 | 4.5 |

Planning several steps saves 20 % of the time. Expectations then give part of it back. Claude has to write them, which
makes every call longer, and sometimes it guesses wrong. A typical one was that the next address would contain "inbox".
It did not, although the click had worked. Reflex then waited five seconds for something that would never come.

In these first runs, expectations caught no real failure. Our target had been half the calls and 60 % of the time of one
step per call. We got 60 % of the calls and 89 % of the time.

### Expectations were useful somewhere else

They became the checks inside the skills. One test booking used a phone number in a format the form rejects. The skill
with checks saw that the confirm button was still there, stopped and asked Claude, who fixed the number. That worked three
times out of three. A skill made without checks finished in 1.2 seconds and reported success, and no table had been
booked. It did that three times out of three.

It is one task, so it proves little. But a fast tool that is wrong without knowing it is worse than a slow one, and we
kept the checks.

## The bug that flattered us

For a while we had a better headline. Our benchmark said Reflex took 14.2 seconds on a first run and the screenshot agent
19.3. That is 26 % faster, and it was going to be the first line of the README.

Then we recorded a demo. To get pictures, the recorder took a screenshot after every action. With it running, the
screenshot agent was suddenly more than four seconds faster than in the benchmark, not counting the time the pictures
took. An observer should not speed anything up.

So we read all 24 of its runs, step by step, and found that our own harness had been tripping it up:

- **It never waited for the page.** When the agent sent "open the cart, click the coupon box, type the code" as one batch,
  the typing landed before the cart had loaded. Reflex waited for the page after every action. The demo's screenshots had
  given the other agent the same pause by accident.
- **Its dropdowns were dead.** Our headless browser drew the open list in the screenshot, but clicks went through to the
  page behind it. The agent clicked the right option, saw nothing change, and worked out a way around it with the
  keyboard. It did that in all nine runs where it opened a dropdown.
- **One shortcut crashed.** Ctrl and minus raised an error, and the rest of the batch was dropped.

We fixed all three and ran both agents again, alternating. The screenshot agent took 15.1 seconds and Reflex 14.9. The
lead was gone.

Once we knew what to look for, we found another one. The time for browser-use, a popular open-source agent, included
starting Python and importing its libraries in every run, and the other agents started warm. Without that it took 18.3
seconds instead of 20.7, and 14.1 by its own clock.

The lead on the desktop is open to the same doubt. Reflex took 17.2 seconds on three new tasks and the screenshot agent
23.8, but 11 of those seconds were waits the agent had written itself, because the harness does not wait for it. We have
not tested what happens if it does. We had also tuned Reflex on those same three tasks.

Nobody rigged anything. We had simply spent our time watching Reflex fail, and every failure led to a fix. The baseline
passed all its tasks, so nobody looked at how. **A baseline that succeeds slowly gets no bug reports.**

## What we would tell someone starting now

1. **Read the baseline's logs as closely as your own.** Success rates hide this kind of bug. The sign was an agent
   calmly repeating a step.
2. **Measure each idea alone.** "Several steps with expectations" looked good as a package. Taken apart, one half helped
   and the other half cost time.
3. **Keep a fast path honest.** Speed came from removing the model. Trust came from checking every step after it was
   gone.
4. **Give every agent the same thinking setting.** At its default, Claude thought before most of our desktop plans and a
   call took 5.9 seconds. At low effort it took 2.6, and the plans were just as valid, if a bit shorter.

## What is missing

These are small numbers: 41 tasks with replays, three to five runs each, one Windows machine, and seven of the 31
browser tasks run on sites we built. The latest fixes
have not been tested on new websites. Desktop runs that plan several steps cannot be compiled into skills yet. And nobody
outside the project has used Reflex for real work.

The code, the raw results and the log of every experiment are in [this repository](../README.md).
