# Axis ticks, grid lines and a grid − / + control — design (2026-11-30)

Project-sized. Lab feedback: a student reading a PSD on a log frequency
axis from 1 kHz to about 24 kHz asked for lines at 2000, 4000, 6000 …
"rather than just the powers of ten". Their saved figure labels only 1000
and 10000, with one vertical grid line at 10000. Tore's ask: better major
and minor tick defaults in every view, the log frequency axis above all,
and a reversible finer / coarser grid control.

## What is wrong today

1. **Log axes mark powers of ten only** (`decadeTicks`, `lib/plot/scales.ts`):
   no lines between, and a window inside one decade gets no ticks at all.
2. **Linear axes ignore the plot's size.** `niceTicks(min, max, 6)` rounds
   span/6 UP the 1-2-5 ladder, so an axis gets 3–7 ticks whether it is 150
   or 1000 px long. The student's y axis (−160 to −30 dB) got −150, −100,
   −50; the Bode phase pane at ±180° gets −100, 0, 100.
3. **Save Figure reuses the screen's ticks.** `printFigure.measurePane`
   builds at 1 × 1 ("ticks do not depend on the drawing size"), so a narrow
   figure collides (TODO.md: x numbers collide below ~60 mm).
4. **`fmtTick` picks decimals from the span**, which is right for linear
   axes and wrong for log minors (0.2 on a 0.1–1000 axis prints "0").
5. Large frequencies print as 10000, 20000.

## Goals

- A log axis spanning a decade or more: grid lines at 2–9 × 10ⁿ, labels on
  1, 2, 5 × 10ⁿ where there is room, never colliding.
- Linear axes: 1-2-5 steps whose count follows the axis length; phase in
  degree steps (30, 45, 90 …).
- Frequency in kHz, time in ms, by the rules below.
- A per-view grid − / + control, reversible, surviving zoom, reflected in
  Save Figure.
- Screen and Save Figure make the same decisions, each at its own size.

## Non-goals

- The Live scope (`FftCanvas`), the frequency navigator strip and the mini
  monitor (`OscCanvas`) are unchanged: they label only their ends.
- No separate x and y controls; no saving the grid level in the `.dvma`.
- No unit prefixes on dB, coherence, phase, Real/Imag or linear magnitude
  axes (a prefix on `(m/s²)/N` gets messy; dB never needs one).
- No tick marks (neither screen nor print draws them today).
- No change to domains, autoscale, zoom, pan or `logFreqFloor`.

## Anti-goals

- Labels that overlap each other, at any plot size or printed width.
- A printed figure whose drawn ticks differ from the ones its margins were
  measured for (a label poking out of the canvas).
- Grid lines over the sonogram heat.
- A slower pan: `buildPlot` runs every frame (`tests/plot/perf.test.ts`).

## Approaches

- **A. One tick engine that knows its space (chosen).** A new
  `lib/plot/ticks.ts` takes an axis's domain, lin/log, its length, a label
  measurer, the grid level and what the axis holds; it returns labelled
  ticks with their text, unlabelled grid lines and the axis label's unit.
  `buildPlot` calls it, so the screen and Save Figure share one set of
  decisions, and print lays its ticks out at its real size (closing the
  TODO above). Tore talked about outcomes, so this was Claude's call,
  stated to him.
- **B. Size-independent ticks, the − / + sets a fixed count.** Smallest;
  print untouched. Fails "no collisions" on narrow plots and small
  figures, and tall plots stay sparse.
- **C. A generous list, thinned when drawn.** Keeps `buildPlot` as it is,
  but the thinning is written twice (PlotSurface and print) and linear
  spacing still does not follow the size.

## Tore's decisions

- Better defaults everywhere, log frequency first, **plus a grid − / +
  control**.
- **One − / + pair acting on both axes of the view**, in the **toolbar
  strip** next to the lin/log toggles (not the hover panel).
- **Four steps: coarser, auto (default), finer, finest.** − and + step
  between them; each button greys out at its end.
- **Frequency switches to kHz, with the label "Frequency (kHz)", once a
  label would reach five digits** (10 000 Hz or more). Tore preferred this
  to `1k, 2k` or `1×10³`. The threshold keeps the 3C6 lab's 0–3 kHz plots
  in Hz (250, 500 …), where students read natural frequencies.
- **Time switches to ms when the whole window lies within 0.1 s of zero**
  (first written as "when seconds would need three or more decimals"; see
  Units for the change).
- **Session only**, like lin/log and the legend position; not written to
  the `.dvma`.
- **The control** on every main plot: time, frequency, every TF type
  (both Bode panes, Nyquist) and the sonogram. **The damping charts** get
  the better defaults but no control. **Live scope and navigator**
  unchanged.
- **The toolbar's typed axis limits stay in Hz and s** and say so, so their
  unit never changes under the user while zooming.

## The design

### What each axis holds

`PlotModel` gains `xQuantity` / `yQuantity`: `'freq'` (Hz), `'time'` (s),
`'phase'` (degrees) or absent (plain). They are set where models are built
(`lib/plot/model.ts`, App's sonogram axes model, `dampingFigure.ts`). The
quantity picks the step ladder and the unit prefix; parsing "(Hz)" out of
the label text is not relied on.

### Log axes (the student's case, 1–24 kHz)

```
coarser  1 ................................. 10 .........      decades only, no lines between
auto     1 ...... 2 ........... 5 ......... 10 .... 20         grid at every 2–9 × 10ⁿ
finer    1   2   3   4   5   6  7  8  9   10   20              every 1–9 label that fits
finest   as finer, plus unlabelled lines at 1.5, 2.5, 3.5, 4.5 × 10ⁿ where they fit
                                                     Frequency (kHz)
```

- Labels at a level are thinned greedily by priority 1 > 5 > 2 > 3 > 4 > 6
  > 7 > 8 > 9, keeping each only if it clears the labels already kept. At
  coarser, decades that collide drop to every 2nd (then 3rd) decade.
- A decade whose label is thinned away keeps an unlabelled grid line, at
  every level including coarser (final review), so "no lines between" in
  the sketch means no lines between the decades themselves.
- Unlabelled lines are drawn only where neighbouring lines stay at least a
  minimum spacing apart (else only 2 and 5, else none), so a short sonogram
  axis over five decades does not turn grey.
- **A log window under one decade** (top ÷ bottom < 10) uses the linear
  rule below on the log axis at every level, coarser included (1, 1.5, 2,
  2.5, 3 kHz when zoomed to 1–3 kHz; 2, 4 … 14 kHz at 2–15 kHz), so zooming
  never leaves an axis bare. Its collision test runs on the real pixel
  positions, which are uneven on a log scale (Claude's call).
- Numbers keep their own significant digits (0.02, 0.05, 0.1, 0.2 kHz).

### Linear axes

- Steps 1, 2, 5 × 10ⁿ. The engine takes the smallest step whose labels are
  at least the level's target spacing apart and do not collide (x: measured
  width plus a gap; y: label height plus a gap). Spacing is in em of the
  tick font so the screen (11.5 px) and print (9 pt) scale alike; auto aims
  at about 6 em on x and 3 em on y (constants left to the builder).
- **coarser**: twice auto's spacing. **auto**: as above. **finer**: auto's
  labels plus unlabelled lines at the next sub-step (step 1 → fifths,
  2 → halves, 5 → fifths). **finest**: half auto's spacing, plus the
  unlabelled sub-steps.
- **Phase** (`'phase'`): ladder 1, 2, 5, 10, 15, 30, 45, 90, 180, 360, 720,
  1800, 3600 degrees, so ±180° reads −180, −90, 0, 90, 180 (or 45° steps on
  a taller pane); sub-steps divide evenly (90 → 45, 30 → 10).
- The right-hand coherence axis uses the same engine (labels only, no grid
  lines, as today) at the view's level.
- **Nyquist** (a square plot) ticks both axes at one shared step so its grid
  cells are square (final review): the coarser of the two axes' own picks
  when each axis then keeps at least two numbers, else the finer, at which
  the wider-pitched axis thins its labels and keeps the dropped ticks as
  grid lines.
- Number text takes its decimals from the step (0.5 steps → 0, 0.5, 1),
  trailing zeros stripped as today; plain axes keep today's exponent form
  for very small spans.

### Units

- `'freq'`: when the axis's upper end is 10 000 Hz or more, numbers are
  divided by 1000 and "(Hz)" in the axis label becomes "(kHz)". Decided
  from the domain BEFORE the ticks (so 0–9 800 Hz stays in Hz, 0–10 500 Hz
  reads 0, 2 … 10 kHz), per build, so zooming from 24 kHz to 0–3 kHz
  returns to Hz. Labels are measured in the unit they will be printed in
  (Claude's call: a tick-first rule would be circular).
- `'time'`: when the whole window lies within 0.1 s of zero
  (max(|bottom|, |top|) < 0.1 s), numbers are × 1000 and "(s)" becomes
  "(ms)", decided from the domain BEFORE the ticks, like kHz. Changed at
  the final review from the first rule (choose in s, switch to ms when the
  step came out under 0.01 s), because that made the unit depend on the
  plot's size and grid level, so the screen and a saved figure of the same
  window could disagree; the unit is now a property of the window. A span
  rule (window shorter than 0.1 s) was tried next and dropped: a short
  window far from zero (25 to 25.08 s) read 25000 … 25080 ms.
- `BuiltPlot` returns the resolved axis labels; PlotSurface and print draw
  those, not `model.xLabel` / `model.yLabel` directly.

### The grid − / + control

- `ViewSlice` gains `grid: -1 | 0 | 1 | 2` (0 = auto) and the store
  `setGrid(view, level)`. A display mode like `xScale`: not in undo
  history, untouched by zoom, pan, auto-fit, lin/log or plot-type changes.
  Session only.
- Toolbar strip, after the lin/log toggles: a `grid` tag, **−**, the level
  word (coarse · auto · fine · finest; clicking it returns to auto) and
  **+**. Titles "Coarser grid" / "Finer grid"; test ids `grid-coarser`,
  `grid-finer`, `grid-level`. The level word, its click-to-auto and its
  hiding on a narrow strip are Claude's calls.
- App puts the level on the models it builds (`PlotModel.grid`), so Bode's
  two panes, the sonogram axes and Save Figure (`viewFigure`) carry it with
  no extra plumbing.
- On the sonogram only the labels change: the axes overlay draws no grid
  lines over the heat, on screen or in print (unchanged).

### Screen (PlotSurface)

- `buildPlot(model, w, h, opts?)` gains a measurer and the font size;
  `BuiltPlot`'s tick lists become `{ v, px, text }` for labelled ticks plus
  `xMinor` / `yMinor` pixel lists, and it returns `xLabel` / `yLabel`.
  Domains are computed exactly as today.
- The screen's margins stay fixed (left 58 px etc.), as today: only print
  measures its margins. The y collision test is label height; a y label's
  width is not checked against the left margin, as today (Claude's call:
  measured screen margins would need print's settle loop in PlotSurface for
  no visible gain at the screen's sizes).
- PlotSurface measures with a cached canvas `measureText` in its tick font.
  vitest (no canvas) injects a deterministic measurer.
- Unlabelled lines draw lighter than labelled ones (a new `CHROME` minor
  grid colour and its scoped CSS, light and dark).

### Print (printFigure)

- Ticks are made at the frame's real size in pt with the figure font's
  `measureText` at 9 pt.
- Margins depend on the ticks and the ticks on the frame: settle by
  iterating (provisional frame → ticks → margins → frame → ticks), then
  draw exactly the ticks the final margins were measured from.
- Unlabelled lines print lighter than labelled ones (a new `PRINT_CHROME`
  entry plus its `DARK_MAP` entry, which `figure.test.ts` enforces).
- `printTick`'s true minus stays.

### Damping charts

`DampingPanel`'s three charts drop `niceTicks(…, 5/4)` for the engine at
auto, with their quantities (frequency, time); `dampingFigure.ts` models
gain quantities. No control.

## Tests and docs

- vitest, tick engine: the 1–24 kHz example at several widths and each
  level (auto labels 1, 2, 5, 10, 20 kHz; minors at 2–9; coarser decades
  only); a sub-decade window falls back to linear steps; a property test
  over random domains, widths and levels with a fixed-width measurer finds
  no overlapping labels; linear label count grows with length; −160 to
  −30 dB on a 300 px axis gets at least 5 labels; ±180° phase lands on
  multiples of 45 or 90; kHz at 10 000 Hz and back; ms for a window within 0.1 s of zero;
  number text (0.02, 0.05); finer never has fewer lines than auto.
- vitest, print: x numbers never overlap at 40, 60, 90, 160 mm; the drawn
  ticks are the measured ones; "Frequency (kHz)" in the figure.
- vitest, view state: `setGrid` is not in history and survives `setRange`.
- Playwright: Frequency → FFT, log x shows 2 and 5 among the labels and
  minor lines exist; + then − changes the lines and labels and returns them;
  `axis-scale.spec.ts`'s decade expectations updated.
- `docs/web-logger/working-with-plots.md`: a "Grid and tick labels"
  section; CHANGELOG `## Unreleased`; TODO.md's 60 mm item closed.

## Left to the builder

The em constants, the minimum spacing of unlabelled lines, the two minor
colours, the measurer cache, how the level word behaves on a narrow strip,
and whether `niceTicks` / `decadeTicks` stay exported (the miniplot and
others may still use `niceTicks`).
