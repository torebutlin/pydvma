# Overlap app round, 2026-12-06

This round adds the web app's hidden Overlap stage (modal overlap, reached
with `?overlap=1`), built to plan `dev/plans/2026-12-06-overlap-app-plan.md`
from the spec `dev/plans/2026-12-04-overlap-tool-design.md`. From one measured
FRF, band by band, the stage estimates the modal overlap m, the loss factor η,
the modal density n (shown as the spacing 1/n) and the mass M. It stays hidden:
neither docs page is in the nav and there is no CHANGELOG entry until Tore has
reviewed it (Task 12 of the plan, TODO.md "Overlap app follow-ups"). The docs
are `docs/web-logger/overlap.md` and `docs/api/overlap.md`. This file holds
what landed, the pyodide timings, the findings, every ruling taken during the
round, what was checked by eye, the gate, and the final review with its fix
wave.

## Timings

Measured with `webui/e2e/overlap.spec.ts` (the env-gated `timing` test),
running the real in-browser pyodide engine. Machine: Apple M4 Pro, 48 GiB,
macOS 27.2.1. Browser: the Playwright Chromium (chromium-1228, headless,
`@playwright/test` 1.61.1). Wall time is from the click on Calc (or on the
changed control) until the new result is on screen.

Budgets (spec), for third-octave bands: under 5 s under pyodide for the
262 144-bin x 3-line set and under 1 s for one line of about 4500 bins;
evidence for one band under 200 ms NATIVE. The spec sets no pyodide budget
for evidence, so the pyodide evidence figure below is a measurement, not a
comparison.

| Case | Bins x lines | First Calc (includes engine boot) | Recompute, default request (third octaves, point path, incl. 300 ms debounce) | Recompute, octave bands (point path, incl. 300 ms debounce) | Repeat Calc, identical request (engine cache hit) | Evidence open (pyodide) | Budget |
|---|---|---|---|---|---|---|---|
| committed fixture `overlap_point.dvma` | 4500 x 1 | 4865 ms | 808 ms | 812 ms | 25 ms | 35 ms | 1 s |
| generated `overlap_big.dvma` | 262 144 x 3 | 5862 ms | 1810 ms | 1308 ms | 88 ms | 78 ms | 5 s |

The default-request column was measured in the final review's fix wave, on
the same machine and browser, after the timing test gained that step
(switching back from octaves to third octaves on the warm engine: a full
recompute, since the engine's cache holds the octave result). The other
columns are Task 8's run. The fix wave's runs repeated Task 8's figures to
within 25 ms, and the fixture's default request read 808 ms in both of its
runs.

For reference, the recompute after Kind is set to transfer (third octaves,
the transfer path, which computes no mass), at the end of Task 8's run:
828 ms and 1347 ms for the two files (831 ms and 1370 ms in the fix wave).

Notes:

- The fixture has 4500 bins, not 4501 (`arange(0, 4500, 1.0)`, as specified);
  the "4501-bin" budget is about the size class.
- The first Calc pays the engine boot (about 4 s here), so the later figures
  are the ones to compare with the budgets. The figure to compare is the
  default-request recompute: 808 ms for the fixture and 1810 ms for the big
  file, both inside their budgets (about 0.5 s and 1.5 s without the 300 ms
  debounce).
- A second click on Calc with nothing changed is a cache hit: the engine keeps
  the last result and answers an identical request in tens of milliseconds, so
  that column measures the cache, not the estimate. The recompute columns
  are the honest compute time; they include the live-recompute debounce of
  300 ms.
- The evidence open is also a cache hit here (it follows a Calc of the same
  request); a restarted engine would recompute first. One run each, not
  averaged.
- The big file was generated with
  `python dev/overlap/make_app_fixtures.py --big <dir outside the repo>`
  (11.7 MB). The test asserts the charts and a band appear, not that all
  three lines are visible.

## Findings

**Mass interval understates its error at low mode count (core).** `LineResult.M_lo`/`M_hi` are `n_lo/(4 Re⟨Y⟩)` and `n_hi/(4 Re⟨Y⟩)` (`pydvma/overlap.py`, the mass block), so they carry only the density's interval, not the scatter of `Re⟨Y⟩` itself when a band holds a few modes (for Gaussian mode shapes the band mean of φ² over N modes scatters by about √((α−1)/N)). On the synthetic point FRF of the committed fixture (n 0.02 /Hz, η 0.02, M 2.0 kg, seed 7), the 501 Hz third-octave band ('separate', about 3 modes) shows M 13.7 kg (5.81–21.7), inside the ×4 gate and so displayed, against a true 2.0 kg; the 794 Hz band shows 0.675 kg (0.285–1.06). With three point lines pooled (seeds 7, 8, 9), the 1 kHz band shows 0.85 kg (0.58–1.1). The app reproduces the core's numbers exactly. A fix belongs in the core (widen the interval by the few-mode scatter, which would also hide most of these bands under the ×4 gate) and is outside this round's scope; it is Tore's call.

## What landed

Commits are from the plan's base `0196956`; each task was reviewed by a fresh
reviewer before the next began.

1. **Core additions** (`0196956..29f570d`): per-line fit columns for the
   modal fit, `looks_like_impulse` (is a force record an impulse test) and
   `line_mobility` (the axis and mobility a line's estimate used).
2. **Engine ops** (`29f570d..623c175`): `calc_overlap` and
   `calc_overlap_evidence`, which return the line and evidence fields as
   arrays; the engine wheel was rebuilt.
3. **Decoding, wording and CSV** (`623c175..e32b67e`): the result and
   evidence types and decoders, the display wording (regime names, fills,
   number formats, readouts, notes) and the band CSV.
4. **Line inputs and engine actions** (`e32b67e..9fbba0a`): the TF lines
   as the tool takes them (calibration, time record, fit columns), and the
   `calcOverlap` and `overlapEvidence` actions.
5. **Store and controller** (`9fbba0a..c9dc668`): the overlap store and the
   controller (live recompute with a 300 ms debounce, the pooled send rule,
   stale-result handling).
6. **The hidden stage and its card** (`c9dc668..1c440be`): the Overlap tab
   behind `?overlap=1` and `OverlapCard`; one fix round for the α label,
   α revalidation on a spacing change, the stage tooltip and the no-lines
   note.
7. **Charts, band shading and readout** (`1c440be..3f468d5`): the five
   stacked charts on one log axis, band shading by regime, the markers,
   pointer selection and zoom, the pooled line and the readout.
8. **The `@engine` spec, fixture and timings** (`3f468d5..bf7ab21`): the
   synthetic fixture `overlap_point.dvma`, the env-gated timing test and the
   Timings table above.
9. **The evidence view** (`bf7ab21..bdaa5c5`): correlation, calibration
   curve and peaks panels with captions, stepping across bands; one fix
   round for stale evidence on reopening, the caption with an undefined m,
   colliding curve labels and the interval shading at m_lo = 0.
10. **Figures and the band CSV** (`bdaa5c5..854c76a`): chart and evidence
    figures through the print renderer, the stacked Save Figure, the band
    table CSV; one fix round extracted the shared chart save flow
    (`figureSave.ts`) used by the damping panel and the overlap view, and put
    the evidence captions into characters the figure font has.
11. **Docs, TODO and this round doc** (`854c76a..fb6c109`): the two docs pages
    (`docs/web-logger/overlap.md`, `docs/api/overlap.md`, out of the nav),
    argument types added to the `pydvma.overlap` and `synthetic_frf`
    docstrings so that `mkdocs build --strict` is clean (docstring-only,
    `a1222a8`), the TODO entries and the gate.

## Decisions

Rulings made during the round, in prose, by task.

**Pre-flight (before Task 1).** The card takes a third prop, the actions,
to count the lines and disable Calc (the card is the only place the line
count shows). The controller sends `pooled: true` exactly when the mode is
pooled and the inputs have two or more lines; kind and axis refusals are
left to the engine, which retries unpooled and returns `pooled_refused`, and
the pooled button judges refusals from the result's lines. The fixture keeps
`arange(0, 4500, 1)`, which gives 4500 bins against the spec's "4501-bin"
budget line (the budget is about size class). The timing test still asserts
that the charts appeared. The plan's marker choice, + for fitted modes and
× for the peak count, stands over the spec's η-chart wording.

**Task 4.** The time record is sent as the response times the line's TF
display factor with the force raw, because the engine builds the TF with
factor 1 and the noise floor must compare at the displayed ratio. Labels are
the TF legend's (`set · ch_out/ch_in`) and the unit is null unless both
halves are meaningful; the x(iω) display power is not applied, since the
spec's "TF as displayed" means calibrated, not display-transformed. The
controller calls `overlapInputs()` and `calcOverlap()` back to back, so the
fit columns and the fit matrix come from the same modal state. The inputs
carry a `fitMatrix` snapshot and the evidence request sends it, so the
evidence is computed against the model of the result on screen.

**Task 5.** A calc with no lines bumps the sequence and clears busy, so an
older in-flight result cannot land after every line is hidden. Starting a
calc clears the error and info messages, and each message setter clears the
other, so the card shows only the latest. Changing the band or the line
clears the evidence and its error.

**Task 6.** α not being revalidated after a spacing change was raised from
minor to important (random → 0.5 → wl would send α 0.5 and the core raises).
The no-lines message is visible text, not only a Calc tooltip.

**Task 8.** The core mass-interval finding is carried in this document's
Findings section, because it concerns the core and belongs in the round
record, not TODO alone. `make_app_fixtures.py --big` validates its directory
before writing and writes only the big file (a `--big` run otherwise rewrote
the committed fixture and dirtied the tree).

**Task 9.** The captions use η and the expected count of the line that is
read. The pooled peaks caption says that no peaks are counted on the pooled
|Y| (an optional argument of `peaksCaption`). The pooled-readout fix
moves `selected.line` to 'pooled' when the pooled focus rule fires with a
selection, so the readout and the evidence match the shading. The controller's
finding that the faint "others" curves in the calibration panel collided
(random and even labelled at the same place) was fixed as important, with
the reviewer's note that they share a colour and the median's spacing is
unnamed. The interval shading guard that missed m_lo = 0 on the log axis was
fixed as important, because the controller saw it in the browser.

**Task 10.** The stacked figure's aspect is its own constant `STACK_ASPECT`
(4/5), not a new key of `FIGURE_ASPECTS`, because a test pins that object's
three keys and the brief forbade changing existing expectations. The copied
save flow was fixed by extraction (`figureStamp`, `saveFigureFiles` and
`saveCsvFile` in `figureSave.ts`), not left as a TODO. The PDF glyph gap
(the font subset has no →, ≥, ≤ or ∞) was fixed by wording: the captions keep
one wording for screen and print, in characters the figure font has ('→'
became ', so', '≥' became 'at least', an infinite upper end reads '(0.60 or
more)'), with a vitest that every character of every overlap figure's text
has an advance in the font's metrics.

**Task 11.** This round doc is `dev/2026-12-06-overlap-app-round.md`, with its
Timings and Findings kept verbatim. The TODO gets an "Overlap app follow-ups"
subsection of what this round will not fix, and the core finding joins
"Overlap core follow-ups". The docs name no course code, dataset, file,
student or project; validation limits are described by kind. Argument types
were added to the core docstrings, unchanged otherwise, to clear the
griffe-strict warnings, and the engine wheel was rebuilt.

## Checked by eye

Checks the controller made in the browser (the dev server on port 5174) and
in PDFs, since vitest cannot see composited pixels.

- **Task 6:** without the flag the page has no Overlap tab. With
  `?fixture=3ch&overlap=1` Overlap shows after Fit; the card renders and wraps
  at 640 px; ⋯ more opens the f range and band decay; Calc runs end to end in
  pyodide and fills the per-line kind titles. It found the α label turning
  into a capital Alpha and the disabled tab's tooltip naming Fit; after the
  fix the tooltip names Overlap, the label shows α, the no-lines note is
  visible with Calc disabled, and random 0.5 → wl resets α to 3.
- **Task 7:** with synthetic point FRFs loaded through an injected file, the
  five charts, the band shading and hatching, click-to-readout, the η, Q and
  T60 modes, drag-zoom across all charts, double-click reset, pooled mode,
  and light and dark all work; the layout heights render and the stack
  scrolls; tick labels are clear of the y label; the overlap stage shows no
  legend or navigator chrome. It also showed the core finding recorded under
  Findings.
- **Task 9:** with synthetic 3-line and 1-line sets, pooled evidence opens
  with three panels and the pooled peaks caption; the readout stays visible
  at 1024 x 768; stepping back to an empty band replaces the panels with the
  reason; a single line's peaks caption reads "2 peaks counted, 2 expected at
  this m"; dark and light are fine. It found the colliding "others" labels;
  after the fix the key shows wl (used), random and even stacked with
  distinct dashes.
- **Task 10:** Save Figure on a pooled 3-line set wrote `overlapstack.png` at
  3780 x 4935 with five panes (|Y|, η, m, spacing, M), band spans and
  hatching, markers and whiskers, the dashed m = 1 line, the pooled legend
  first and x numbers on the last pane only. The PDF check found the missing
  glyphs; after the fix the stack PDF embeds Pydvma Figure Serif with five
  panes, spans, markers and legend as in the PNG, and the correlation, curve
  and peaks evidence PDFs (1 kHz, pooled) print every caption glyph ('so η',
  en dashes, %). The dev server had to be restarted first, because its
  optimised jspdf dependency was stale.

## Gate

Run on the Mac at the end of Task 11 (port 4173 free beforehand), from the
repository root for pytest and from `webui/` for the rest, after rebuilding
the engine wheel (`npm run vendor:wheels`, since the docstrings changed).

| Command | Result |
|---|---|
| `python -m pytest -q -m "not hardware"` | 1879 passed, 0 failed, 9 skipped, 3 xfailed (250 s) |
| `npm run check` | 224 files, 0 errors, 0 warnings |
| `npx vitest run` | 1764 passed, 0 failed, 1 skipped (109 files passed, 1 skipped) |
| `npx playwright test` | 128 passed, 0 failed, 33 skipped (the skips are the `BRIDGE_E2E`-gated bridge specs and the env-gated timing test; 1.2 min) |
| `python -m mkdocs build --strict` | clean: no WARNING; one INFO listing `api/overlap.md` and `web-logger/overlap.md` as not in the nav, as intended |

The 33 skipped Playwright specs include the bridge specs, which need
`BRIDGE_E2E=1` and were not run here; the overlap `@engine` spec ran.

## Final review

A fresh review of the whole round (`0196956..fb6c109`, 16 commits) judged it
ready for Tore's review with fixes: no Critical issue and two Important ones.

1. **Stale evidence could land after the selection or the result had moved
   on.** `loadEvidence` guarded only on its sequence number, while `select()`
   and `setResult` change the store without telling the controller. Evidence
   for one band, still loading when the view was closed and another band
   clicked, opened under the other band's title with no reload; so could an
   older load after a recompute that landed with the view closed.
2. **A changed modal fit did not mark the result stale.** The controller
   heard the legend and the derived TF results but not the modal store, which
   gives each line's fit column, the fit matrix (the + markers and the α
   hint) and the type 'auto' falls back to. After a change on the Fit stage
   the Overlap stage reopened on the old result.

### The fix wave

Seven commits on top of `fb6c109`, the first `02236c9`. Where the review
asked for a test, the test was seen failing first.

- **Important 1:** a landing evidence load (or its error) is dropped, with
  busy cleared, unless the store still has the same result, inputs and
  selected band and line (`controller.ts`; a controller test for each path).
- **Important 2:** the wiring moved from App into
  `connectOverlapController`, which also subscribes to the modal store; App
  still calls it only inside the `?overlap=1` gate (a test per source and
  for the skipped first call).
- A kept selection is cleared when the bands change (another count or other
  centre frequencies), so the readout cannot jump to another frequency
  between octaves and third octaves. The rule that a first pooled result
  takes the focus, and a kept selection's line, moved from `OverlapView`
  into the store's `setResult`, so it also holds for a result that lands
  while the stage is closed (store tests).
- The card counts its lines with `overlapLineSummary`, which copies no
  array, instead of building the inputs on every legend change; the inputs
  and the count are built from the same per-set picks.
- Wording: an exact zero reads `0`, one peak is "1 peak", the pooled peaks
  caption names the + marks only when the first line has fitted modes, the
  stale `stages.ts` comment is corrected, and 'auto' (measured as) is
  described in the core's order on the card's tooltip and the docs page.
- Docs: the web-logger page states the few-mode mass limit instead of
  pointing at these notes, names the **band table CSV** button, and says
  that the controls recompute only after a first Calc (and that changes made
  elsewhere recompute on return to the stage); the API page's example prints
  a band that has a mass, with its real output.
- This document: the budgets are stated for third octaves and compared with
  a measured default request (the timing test gained that step), and this
  section replaces the stale list of deferred minors.

Unchanged: when a first pooled result lands with the evidence view open,
two evidence loads are still made (the first is dropped), as before.

### Triage of the deferred minors

The reviewer folded Task 5's minors into T9-e and Task 8's into T9-c.

Fixed in the fix wave: T7-a (the pooled focus rule), T7-g and its repeat in
Task 9 (`0`), T7-h (`stages.ts`), T9-a ("1 peaks"), T9-c (the budget wording
here), T10-f (the pooled + clause), T11-a and T11-b (the docs page).

Moved to TODO.md, "Overlap app follow-ups": T4-a, T6-d, T7-c, T7-e, T9-e,
T9-g, T9-i, T10-a, and the review's own minor 7 (saved figures carry no
marker key, a presentation call). Already there from Task 11 and kept: the
shared axes component, every store update rebuilding all five charts, the
evidence panels' accent colour, the print path bridging NaN runs, and
figures ignoring the chart zoom.

Dropped:

- T4-b, evidence re-sends the payload: plan-mandated for the engine cache's
  key, and measured at 35 to 78 ms.
- T4-c, no header busy chip: the card shows "computing…".
- T6-a, App parses the stage flags again instead of reusing
  `stages.pageFlags`: the same pure parse of the same query string.
- T6-b, `$derived` wrappers around stable store props in the card:
  indirection only.
- T6-c, generic kind and type titles before the first Calc: before a result
  there is no per-line kind or type to name.
- T7-d, the chart key's ellipsis never triggers and the hit layer's role
  sits inside `role=img`: cosmetic (the header row wraps), and the role
  nesting is `PlotSurface`'s.
- T7-f, a double-click's first click also selects a band: harmless, and the
  double-click still resets the zoom.
- T9-d, `EvidencePlot` copies the axes markup: already the shared-axes TODO.
- T9-f, `correlationCaption` could print "NaN bins": fixed before the review.
- T9-h, tests not seen failing first: a note on how earlier work was done,
  with nothing left to change.
- T9-j, an infinite `mHi` reached `fmtNum`: fixed before the review.
- T9-k, an `mHi` at or below 0 is unguarded in the shading: unreachable in
  practice.
- T10-b, `INK` and `NO_COLOR` restate `POOLED_INK`, `PRINT_CHROME.ink` and
  `lineColor`'s fallback: the same values, no behaviour.
- T10-e, `dashUnits` writes an empty dash array for an unparseable pattern:
  every caller passes an internal literal.
- T10-g, an `mHi` of minus infinity gives no interval in the curve caption:
  there is no interval to give.
- T11-c, a blank line at the Timings/Findings boundary, and the x(iω) choice
  not a Decisions item of its own: cosmetic, and the choice is stated in the
  Task 4 decisions.

### Not judged by the review

The reviewer declined to judge the estimator's numerics; the stacked
figure's aspect (`STACK_ASPECT`) and the marker presentation; visual
rendering; real Safari; the native `/engine` path in the running app; a docs
page pointing at a test fixture's path; the pyodide memory the engine's
one-entry cache holds; Clean Impulse against the noise gate's time record;
and course codes already in older files outside this round's range.

### Gate after the fix wave

Run on the Mac (port 4173 free before each Playwright run), from `webui/`
except mkdocs. No Python changed, so pytest was not rerun.

| Command | Result |
|---|---|
| `npm run check` | 224 files, 0 errors, 0 warnings |
| `npx vitest run` | 1782 passed, 0 failed, 1 skipped (109 files passed, 1 skipped) |
| `npx playwright test e2e/overlap.spec.ts` | 2 passed, 1 skipped (the env-gated timing test, run on its own for the Timings table) |
| `npx playwright test e2e/export.spec.ts` | 6 passed |
| `npx playwright test e2e/analysis.spec.ts --grep damping` | 2 passed |
| `python -m mkdocs build --strict` | clean: no WARNING; one INFO listing the two overlap pages as not in the nav |
