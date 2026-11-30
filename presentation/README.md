# The weekly status update

The presentation is one HTML file. No server, no internet needed after the fonts have loaded once.
Open it in a browser, present from it, print it to PDF. It is committed, so a `git pull` is all anyone needs.

| File | What it is |
| :--- | :--- |
| `week5.html`, `week5.pdf` | **The current deck (Week 5): parking only, 6 pages.** Cover, the approach (top view of the lot and the two paths; the camera as compass and ruler), the park model (mask, model, outputs, why both, results on unseen drives), the state machine with `PARKING` and `LEAVE_PARKING` and their phases, every phase in the robot's own frames (run `park_cycle24`), and `decision.py` with arrows from each note to its line. Built by `python3 presentation/build_week5.py` (look and arrow script from `week4.html`, frames from `usb/images/presentation/week5/`), printed by `python3 presentation/print_week5.py` |
| `week4.html`, `week4.pdf` | **The Week 4 deck (23 Nov), compact: 11 pages.** Cover, the cockpit, the cockpit's five files and the path from Start to the page (no code), the swerve on a straight (`ARC5`, `ARC6`), the swerve in curves (`PASS3` always on the inside, `ARC3` finds the road again, `RECOV3` the wiggle and the failed first fix), each as problem, cause, fix with its code, then four code slides with arrows from each note to its line: the loop (`drive.py`), the models (`perception.py`), the decisions (`decision.py`), the states acting. Sized in px for the PDF (1280 by 720 per page); print with `python3 presentation/print_week4.py`. The cockpit screenshot is embedded; the original is on the stick, `usb/images/presentation/` |
| `week3.html` | **The Week 3 deck (17 Nov).** One roadmap, two buttons: **Week 1** opens the walkthrough exactly as presented in week 2 (21 slides), **Week 3 update** opens this week's page (9 slides: status, since the last demonstration, git, the two changes, `situation.py`, the recovery acceptance in `find_lane.py`, localization results, failures, next plan). Slides carry `data-group="w1"` or `"w3"`; the script shows one group. PDF of the Week 3 page: `week3.pdf` (10 pages: roadmap and the 9 slides), made on the robot with `python3 presentation/print_week3.py`, which works around Chromium 87 (no `cqw` units) |
| `week2.html`, `week2.pdf` | The 10 November deck (Week 2), kept for the record |
| `week1.html`, `week1.pdf` | The 2 November deck (Week 1), presented last time and kept for the record |
| `index_v3.html`, `index_v2.html`, `index.html` | Legacy filenames, kept for reference |

**[`BRIEF.md`](BRIEF.md) is the answer to "what have you done"**: the argument in six parts, with the
numbers, the failures and their causes. Read it the evening before.

**[`SPEAKING_week3.md`](SPEAKING_week3.md) is what to say on the Week 3 page.** **[`SPEAKING.md`](SPEAKING.md) is what to say**, slide by slide, with the four-step story of the program at
the top. The slides carry the evidence; that file carries the words. Read it before presenting, not during.

Rhythm and course rules: [`WEEKLY.md`](../guide/WEEKLY.md). Look: [`design/THEME.md`](../design/THEME.md), locked.

## The structure the professor asked for

His guideline, point by point, and where each one lives in `week2.html`:

| Point | Slides |
| :--- | :--- |
| i. Total architecture of the code | 4 module map, 5 one camera frame, 21 UML class diagram |
| ii. Show the source code | 6 to 14 as excerpts, plus the full files in the appendix |
| iii. Detailed explanation of it | the notes beside each listing, each anchored to a line number |
| iv. Results from the executed code | 15 models, 16 task 1, 17 the stop, 18 the swerve, 19 failures |
| v. Next plan from results and bugs | 20 |

Slides 1, 2 and 3 come before that: where the project stands, what happened since the last demonstration, and git repository changes over the last week.
The roadmap shows the same five points before anyone enters the slides, so he can see the order up front.

## Presenting it

| Key | What it does |
| :--- | :--- |
| click a week card, or `enter` | open that week's slides |
| `right`, `down`, `space`, `page down` | next slide |
| `left`, `up`, `page up` | previous slide |
| `home`, `end` | first, last |
| `escape` | back to the roadmap |
| `d` | the same content as a document, for reading and for the report |
| `t` | dark palette, for a hall that cannot be dimmed |

**PDF:** `week2.pdf` is committed next to the deck. Regenerate it after any change:

```bash
"/c/Program Files/Google/Chrome/Application/chrome.exe" --headless=new --disable-gpu --no-pdf-header-footer --virtual-time-budget=20000 --print-to-pdf=presentation/week2.pdf presentation/week2.html
```

22 pages at 297 by 167 mm: the roadmap, then the 21 slides. Headless Chrome starts with an empty
localStorage, so it prints the roadmap view, which is what the page rules are written for. The appendix is
not in it; for that, print from document mode by hand. Print also forces the light palette even if the dark
toggle is on.
The light palette is forced in print even if the dark toggle is on. Code panels print in the document, not
on the slides.

## What is on which slide

| # | Slide | Carries |
| :--- | :--- | :--- |
| 1 | Status board | one row per task, colored by what actually ran |
| 2 | Since the last demonstration | four days, oldest first, failures included |
| 3 | Git repository changes | 26 commits: distance calibration, closed-loop circumvention, tri-modal recovery |
| 4 | Module map | the three layers, their line counts, who may touch the motors |
| 5 | One camera frame | the five stages and the timing |
| 6 | `drive.py` | the loop, the four exits, the guards |
| 7 | `perception.py` | the three models, the masks, and `split_curve_probs` |
| 8 | The state machine | the seven states and the four swerve phases, drawn |
| 9 | `decision.py` transitions | `enter()` and how a phase advances or halts |
| 10 | `decision.py` update | priority as the order of the branches |
| 11 | `control.py` update | the eight pieces of the steering, each from a failure |
| 12 | `control.py` commands | `target_speed`, `avoid`, `stop`, `recover` |
| 13 | `config.py` and `safety.py` | no magic numbers, four guards |
| 14 | The learning pipeline | record, label, train, convert, judge, and the network |
| 15 | The three models | accuracy and the weakness under each |
| 16 | Task 1 | six runs against a 60 s cap |
| 17 | The stop at a cup | distance from the band size, the trigger code, what the runs measured |
| 18 | The swerve | the intended path, and which starts worked |
| 19 | Failures | symptom, cause, fix, one row each |
| 20 | Next plan | steps with their pass conditions |
| 21 | UML class diagram | 5-tier object-oriented architecture: HAL actuators, supervisors, perception records, state machine, and control |

Then, in document mode only, the appendix: the complete source of the seven driving modules.

## The weekly update, in order

Most weeks only the first five steps change anything.

1. **Roadmap** (`<div class="cards">`): when a week is demonstrated, move its card from `card locked` to
   `card open`, give it an id, and wire it in the script next to `card-w1`. Set the state line and its dot
   color: green `var(--ok)`, amber `var(--amber)`, grey `var(--rule)`.
2. **Status board** (slide 1, `.board`): one `.brow` per task. The class on the row sets the color:
   `s-built`, `s-written` or `s-open`. Set the meter width to how far the task is and keep the right hand
   label to three words.
3. **Last week** (slide 2, `.week`): four `.wday` blocks, oldest first. Class `good`, `bad` or `now` colors
   the top rule. One date line, one headline, one sentence. If a week had five events, cut the weakest.
4. **What changed since last week** (every week, two of them, no exceptions): one change in the approach
   and one in the code. Each is written as **what it was, what it is now, and why it moved**: we changed the
   approach, we fixed a fault, or we improved something that already worked. A week with no change in the
   code is a week we cannot show, so if nothing comes to mind, read the week's commits and `DECISIONS.md`
   again: the change is there, it just was not written down.

   | | The approach one | The code one |
   | :--- | :--- | :--- |
   | What it was | how we solved it before | the function or constant as it stood |
   | What it is now | what we do instead | what it does now |
   | Why | the run, the number or the failure that forced it | the same, with the file and line |

   Week 2 had both: the cup's distance moved from the model's guess to the band's measured size (approach),
   and the swerve's marks moved from the lane tape to the cup itself (code, `decision.py update_avoidance`).
   Reuse the `.chain` boxes of the failure slide, or give it its own slide when the two are large.
5. **Failures** (slide 18, `.chains`): one `.chain` per failure, three boxes: `c-sym` what we saw, `c-why` the
   cause, `c-fix` the fix. Use `c-open` instead of `c-fix` while the cause is unknown, and say so out loud.
6. **Next** (slide 19, `.steps`): one `.step` per step with its pass condition. Add `block` to the step that
   blocks other tasks.
7. **Code slides** (5 to 13): run `build_appendix.py`, then `check.py week2.html --fix`. Moved lines
   are renumbered for you; the few whose code really changed are listed, and those are the only ones to
   read and rewrite by hand. This is a weekly job, not an occasional one: the code moves every week.
8. **Numbers**: only if a new run happened. Sources are listed below.

## Where every number comes from

| On the slide | In the repository |
| :--- | :--- |
| Task 1 runs, wobble, speeds | `results/week1/task1_results.md` |
| Model percentages, frame counts, errors | `notebooks/mini_av/models/*.json` |
| Every threshold (rows, seconds, gains) | `notebooks/mini_av/config.py` |
| What each state does | `notebooks/mini_av/decision.py`, `STATE_MACHINE.md` |
| Failures, causes, dates | `DECISIONS.md`, newest entries first |
| What is done and what is next | `PLAN.md` section 6, `HANDOVER.md` |
| Run logs | `usb/logs/` on the robot |

**The honesty rule that keeps this defensible:** green means it completed runs on the track to its pass
criterion, amber means it runs but has not reached that criterion, grey means it is blocked on something
physical. A slide never
claims more than the logs do, and anything measured in a test script says so.

## Code slides

A code slide starts with one plain sentence saying **what the file is responsible for** (`p class="role"`),
because a listing without that is a wall of lines. The four files have one job each, named the same way every
time: `drive.py` is the loop, `perception.py` the eyes, `decision.py` the brain, `control.py` the hands.

Below it, the real file on the left and notes on the right, and **every note is anchored to a line
number**. The gutter prints the file's own numbering, so the excerpt proves its position and a jump in the
numbers shows plainly where lines were left out. A note that cannot name a line is a note about nothing;
rewrite it until it can.

```html
<div class="codeslide">
  <div class="codesrc">
    <div class="cf">control.py · update() and wheels() · lines 61 to 131, shortened</div>
<pre><span class="ln on">70</span>self.d_lane_x = lane_x if last is None else last + config.D_SMOOTHING * (lane_x - last)
<span class="ln">71</span>change = 0.0 if last is None else (self.d_lane_x - last) / dt</pre>
  </div>
  <ol class="notes">
    <li><span class="nn">71</span><span><b>The claim in four words.</b> Then the evidence or the failure
      that forced it.</span></li>
  </ol>
</div>
```

**The number in a note is a line number, and it must be one of the lines the slide shows.** `check.py`
fails otherwise, and `--fix` moves the note numbers together with the code they point at. The same goes for
the caption: if it says "lines 102 to 197", those have to be the first and last line on the slide.

`class="ln on"` marks a line a note points at, `class="c"` is a comment the checker ignores, and a line may
be cut short with `...`, which then only has to match the start of the real line. `check.py` reads the file
named in the caption and fails if the line is not there **or is not at that number**, so an edit above the
excerpt is caught instead of quietly making the slide lie.

Rules that keep these defensible: lead the note with the decision, not the syntax; name the failure that
forced the line where there was one; keep lines under about 85 characters or they scroll sideways; about 22
lines is the most a slide holds. `pre class="wrapcode"` wraps long comment lines, for `config.py`.

There are no hidden panels. Everything the slide claims is on the slide, because code behind a button reads
as code not shown, and nobody clicks it while presenting.

## The appendix: the full source

The slides show excerpts; the appendix shows the seven driving modules complete, with the same line numbers, so
anything cited can be looked up. It is in the document view only, which is also the PDF for the Thursday
upload, and it is **generated**:

```bash
python presentation/build_appendix.py
```

Run it after any change to `drive.py`, `perception.py`, `decision.py`, `control.py`, `find_lane.py`,
`config.py` or `safety.py`. `check.py` fails when a file has grown or changed since the appendix was built, so the deck
cannot ship a stale listing. To add a file, put it in `FILES` in `build_appendix.py`.

## Checks before you present

```bash
python presentation/check.py week2.html --fix
```

`--fix` first follows the code: any quoted line that has merely moved gets its new number, and only the
lines whose text actually changed are printed for you to fix on the slide. Without `--fix` it only reports.

Tag balance, em dashes, unfilled placeholders, every `cqw` class having its document twin, the bar widths
recomputed from their own values, every quoted line of code still sitting at the line number the slide
claims, the appendix being current, and the palette contrasts. It needs no browser and takes a second.

**Then the layout check, which needs a browser.** Open `week2.html`, press `F12`, paste this in the
console:

```js
const deck=document.getElementById('deck'), secs=[...deck.querySelectorAll('section')];
const BOX='.codeslide,.codesrc,.notes,.board,.week,.chains,.steps,.models,.pipe,.bars,figure,pre';
document.body.className='slides'; await document.fonts.ready; await new Promise(r=>setTimeout(r,400));
const bad=[];
for(let i=0;i<secs.length;i++){ deck.scrollTop=i*deck.clientHeight; await new Promise(r=>setTimeout(r,80));
  const inner=secs[i].querySelector('.inner'), ib=inner.getBoundingClientRect();
  if(inner.scrollHeight-inner.clientHeight>2) bad.push(`${i+1}: text runs off the slide`);
  inner.querySelectorAll(BOX).forEach(e=>{ const r=e.getBoundingClientRect(), n=e.className.baseVal!==undefined?e.tagName:e.className;
    if(r.bottom>ib.bottom+1) bad.push(`${i+1}: ${n} past the slide by ${Math.round(r.bottom-ib.bottom)}`);
    if(e.scrollHeight-e.clientHeight>2) bad.push(`${i+1}: ${n} spills over what follows by ${e.scrollHeight-e.clientHeight}`);
    if(e.scrollWidth-e.clientWidth>2) bad.push(`${i+1}: ${n} scrolls sideways by ${e.scrollWidth-e.clientWidth}`);});}
console.log(bad.length?bad:'every slide fits');
```

**Check each box, not only the slide.** A code column is a flex child with a fixed height: when its content
is too tall it paints straight over the source line below it, and the slide's own scroll height never
changes. That is why the first version of this check, which looked only at the slide, reported that two
slides fitted while they were overlapping by 55 and 76 px.

Fix an overflowing slide by cutting lines or a sentence, not by shrinking the type: at 1440 by 810 a code
slide holds about 20 lines next to six notes, and a figure slide about 22 cqw of figure.

## Adding a new week of slides

The script shows whichever `<section>` blocks are in `#deck`, so a second week means a second group of
sections plus a switch on which group is shown. Until that is needed, keep one week's slides in the file and
start a new file per week only if two weeks have to be presented side by side.

## House rules for the text

- No em dashes. No sentence that would not be said out loud.
- Every number says what it is a number of, inside the number: `60 s`, `row 88 of 224`, `8 stops`.
- Figures standing next to each other come from the same run. If one is borrowed, the slide says so.
- At most one eyebrow per three slides. They lose their meaning when every slide has one.
- A slide carrying a claim carries its source line.
