# Axis ticks, grid lines and a grid − / + control — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Plots choose their ticks and grid lines from the space they have
(log axes: grid at 2–9 × 10ⁿ, labels on 1-2-5; linear: count follows
length; phase in degree steps; kHz and ms), with a per-view grid − / +
control, on screen and in Save Figure alike.

**Architecture:** One pure tick engine (`webui/src/lib/plot/ticks.ts`)
decides labelled ticks, unlabelled grid lines and the unit for one axis,
given its domain, scale, length, font size, a label measurer and the grid
level. `buildPlot` calls it per axis and returns text, minor lines and
resolved axis labels; PlotSurface and the print renderer draw what it
returns, each at its own size. The level lives on the view slice and rides
on the `PlotModel`.

**Tech Stack:** Svelte 5 + TypeScript, vitest, Playwright (all from
`webui/`).

**Spec:** `dev/plans/2026-11-30-axis-ticks-design.md`

## Global Constraints

- Run every npm/npx command from `webui/`. Gates: `npm run check` (0/0),
  `npx vitest run`, Playwright `npx playwright test <spec>`.
- Commit to `master` after each task; never push; never `git stash`,
  `reset` or switch branches (another session may share the checkout).
  End commit messages with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Domains, autoscale, zoom, pan and `logFreqFloor` must not change: only
  ticks, grid lines and the axis label text.
- Grid levels: `-1` coarser, `0` auto (default), `1` finer, `2` finest.
- kHz when a `'freq'` axis's upper end is ≥ 10 000 Hz (decided from the
  domain, before the ticks); ms when a `'time'` axis's chosen step is
  < 0.01 s (then re-chosen in ms).
- A log window with top ÷ bottom < 10 uses the linear rule at every level.
- Screen margins stay fixed (PlotSurface `ML = 58, MT = 16, MB = 42`).
- The sonogram overlay draws no grid lines (major or minor), on screen or
  in print.
- Toolbar typed limits stay in Hz and s.
- Live scope (`FftCanvas`), `FreqNavigator`, `OscCanvas` untouched.
- `buildPlot` stays inside `tests/plot/perf.test.ts`'s 250 ms budget.
- Every new exported function gets a docstring.

## Review Focus

1. A very short axis (Bode phase pane ~80 px, damping mini chart ~120 px
   wide): labels still never overlap and at least one label shows. Test in
   Task 1 (`short axes keep one label and never overlap`).
2. Zero-crossing linear domains (dB, ±180°, symmetric Real/Imag): `0`
   never prints as `-0`; print turns every hyphen into U+2212. Tests in
   Task 1 (`zero never prints as -0`) and Task 5 (existing true-minus test).
3. Unwrapped phase over thousands of degrees lands on 360/720/1800
   multiples. Test in Task 1 (`unwrapped phase steps in multiples of 360`).
4. The unit boundaries: exactly 10 000 Hz top, a 0–2 ms zoom. Tests in
   Task 1 (`kHz from a 10000 Hz top`, `ms below a 0.01 s step`).
5. A sonogram log-y over five decades on a short axis: minor lines thin to
   2 and 5, labels stay apart. Test in Task 2 (`five decades on a short y`).

---

### Task 1: Tick engine — linear axes, phase, units, number text

**Files:**
- Create: `webui/src/lib/plot/ticks.ts`
- Test: `webui/tests/plot/ticks.test.ts`

**Interfaces:**
- Produces (Tasks 2–7 rely on these exact names):
```ts
export type GridLevel = -1 | 0 | 1 | 2;
export const GRID_LEVELS: readonly GridLevel[];           // [-1, 0, 1, 2]
export type AxisQuantity = 'freq' | 'time' | 'phase';
export type TickUnit = 'kHz' | 'ms';
export interface AxisSpec {
  domain: readonly [number, number];   // lo < hi; log needs lo > 0
  log: boolean;
  length: number;                      // axis length, drawing units
  orient: 'x' | 'y';
  fontSize: number;                    // tick font size (1 em), drawing units
  measure: (text: string) => number;   // label width, drawing units
  level: GridLevel;
  quantity?: AxisQuantity;
}
export interface AxisTicks {
  major: Array<{ v: number; text: string }>;  // ascending, data units
  minor: number[];                            // ascending, data units, never a major's v
  unit?: TickUnit;
}
export const TICK_EM: { targetX: 6; targetY: 3; gapX: 1; gapY: 0.5; minorMin: 0.4 };
export const LEVEL_SPACING: Record<GridLevel, number>;   // { -1: 2, 0: 1, 1: 1, 2: 0.5 }
export function axisTicks(spec: AxisSpec): AxisTicks;
export function axisLabel(label: string, unit: TickUnit | undefined): string;
export function monoMeasure(fontSize: number): (text: string) => number; // 0.6 em per char
```

Rules this task implements (log axes come in Task 2; until then `log: true`
may throw or fall through to the linear rule):
- **Position** of v: `(v − lo) / (hi − lo) × length` (linear) or the log10
  equivalent (log); y labels are compared by the same positions.
- **Fits**: two labels a, b fit when `|pa − pb| ≥ (wa + wb)/2 + gapX·em`
  (x) or `|pa − pb| ≥ em + gapY·em` (y).
- **Linear rule**: candidate steps ascending from the ladder; the first
  step whose every adjacent pair of ticks is at least
  `target·em·LEVEL_SPACING[level]` apart (target = `targetX` or `targetY`)
  AND fits is chosen. Ladder: `{1, 2, 5} × 10ⁿ`; for `'phase'` with span
  ≥ 10: `1, 2, 5, 10, 15, 30, 45, 90, 180, 360, 720, 1800, 3600`, then
  `{1, 2, 5} × 10ⁿ` above. Fallback when no step passes: the largest
  ladder step with ≥ 2 ticks in the domain, thinned greedily left to right
  so kept labels fit (at least one label always survives).
- **Minor lines** at levels 1 and 2: the chosen step divided by its
  divisor (mantissa 1 → 5, 2 → 4, 5 → 5; phase 15/30/45 → 3, 90/180 → 2,
  360/720 → 4, 1800/3600 → 5); if those lines are closer than
  `minorMin·em`, try divisor 2; else none. Levels −1 and 0 have none.
- **Units**: `'freq'` with `hi ≥ 10000` → `unit 'kHz'`, text from
  `v / 1000`, labels measured in kHz text. `'time'`: choose in s; if the
  step < 0.01, set `unit 'ms'` and choose again with values × 1000.
- **Text**: decimals = `max(0, −floor(log10(displayStep) + 1e-9))`, then
  `String(+x.toFixed(d))` (trailing zeros stripped). A value within
  `step·1e-9` of 0 is exactly 0. A plain axis whose span < 1e-6 uses
  `v === 0 ? '0' : v.toExponential(1)` (today's `fmtTick` rule).
- `axisLabel('Frequency (Hz)', 'kHz')` → `'Frequency (kHz)'`;
  `axisLabel('Time (s)', 'ms')` → `'Time (ms)'`; undefined unit or no
  matching `(Hz)`/`(s)` → the label unchanged.

- [ ] **Step 1: Write the failing tests** in `tests/plot/ticks.test.ts`
  with a helper `spec(over: Partial<AxisSpec>)` defaulting to
  `{ log: false, orient: 'x', fontSize: 10, measure: monoMeasure(10), level: 0 }`
  and a helper `overlaps(t: AxisTicks, s: AxisSpec): boolean` applying the
  fit rule above to adjacent majors.

```ts
test('0–24000 Hz on 1000 px reads 0, 2 … 24 kHz', () => {
  const t = axisTicks(spec({ domain: [0, 24000], length: 1000, quantity: 'freq' }));
  expect(t.unit).toBe('kHz');
  expect(t.major.map((m) => m.text)).toEqual(['0','2','4','6','8','10','12','14','16','18','20','22','24']);
});
test('0–24000 Hz on 400 px reads 0, 5, 10, 15, 20 kHz', () => {
  expect(axisTicks(spec({ domain: [0, 24000], length: 400, quantity: 'freq' })).major.map((m) => m.text))
    .toEqual(['0','5','10','15','20']);
});
test('kHz from a 10000 Hz top', () => {
  expect(axisTicks(spec({ domain: [0, 9800], length: 1000, quantity: 'freq' })).unit).toBeUndefined();
  const t = axisTicks(spec({ domain: [0, 10500], length: 500, quantity: 'freq' }));
  expect(t.unit).toBe('kHz');
  expect(t.major.map((m) => m.text)).toEqual(['0','2','4','6','8','10']);
  expect(axisTicks(spec({ domain: [0, 10000], length: 500, quantity: 'freq' })).unit).toBe('kHz');
});
test('−160 to −30 dB on 300 px y steps by 20', () => {
  const t = axisTicks(spec({ domain: [-160, -30], length: 300, orient: 'y' }));
  expect(t.major.map((m) => m.v)).toEqual([-160, -140, -120, -100, -80, -60, -40]);
});
test('±180° phase: 90° steps on 150 px, 45° on 300 px', () => {
  expect(axisTicks(spec({ domain: [-180, 180], length: 150, orient: 'y', quantity: 'phase' })).major.map((m) => m.v))
    .toEqual([-180, -90, 0, 90, 180]);
  expect(axisTicks(spec({ domain: [-180, 180], length: 300, orient: 'y', quantity: 'phase' })).major.map((m) => m.v))
    .toEqual([-180, -135, -90, -45, 0, 45, 90, 135, 180]);
});
test('unwrapped phase steps in multiples of 360', () => {
  const v = axisTicks(spec({ domain: [-3000, 0], length: 300, orient: 'y', quantity: 'phase' })).major.map((m) => m.v);
  expect(v.every((x) => x % 360 === 0)).toBe(true);
  expect(v.length).toBeGreaterThanOrEqual(5);
});
test('ms below a 0.01 s step', () => {
  const t = axisTicks(spec({ domain: [0, 0.05], length: 1000, quantity: 'time' }));
  expect(t.unit).toBe('ms');
  expect(t.major.map((m) => m.text)).toEqual(['0','5','10','15','20','25','30','35','40','45','50']);
  const s = axisTicks(spec({ domain: [0, 2], length: 1000, quantity: 'time' }));
  expect(s.unit).toBeUndefined();
  expect(s.major.map((m) => m.text)).toEqual(['0','0.2','0.4','0.6','0.8','1','1.2','1.4','1.6','1.8','2']);
  expect(axisTicks(spec({ domain: [0, 0.002], length: 600, quantity: 'time' })).unit).toBe('ms');
});
test('levels: coarser fewer labels, finer adds lines, finest more labels', () => {
  const at = (level: GridLevel) => axisTicks(spec({ domain: [0, 24000], length: 1000, quantity: 'freq', level }));
  expect(at(-1).major.map((m) => m.text)).toEqual(['0','5','10','15','20']);
  expect(at(0).minor).toEqual([]);
  expect(at(1).major).toEqual(at(0).major);
  expect(at(1).minor.length).toBeGreaterThan(0);
  expect(at(2).major.length).toBeGreaterThan(at(0).major.length);
  for (const l of GRID_LEVELS) expect(at(l).minor.some((v) => at(l).major.some((m) => m.v === v))).toBe(false);
});
test('zero never prints as -0', () => {
  const t = axisTicks(spec({ domain: [-0.25, 0.25], length: 400 }));
  expect(t.major.map((m) => m.text)).toContain('0');
  expect(t.major.some((m) => m.text === '-0')).toBe(false);
});
test('a tiny plain span prints exponents', () => {
  expect(axisTicks(spec({ domain: [0, 3e-9], length: 400 })).major.some((m) => m.text.includes('e-9'))).toBe(true);
});
test('short axes keep one label and never overlap', () => {
  for (const length of [30, 60, 80, 120]) for (const orient of ['x', 'y'] as const) {
    const s = spec({ domain: [0.000123, 0.000987], length, orient });
    const t = axisTicks(s);
    expect(t.major.length).toBeGreaterThanOrEqual(1);
    expect(overlaps(t, s)).toBe(false);
  }
});
test('labels never overlap over random linear axes', () => {
  // seeded LCG, 500 cases: domain lo in [-1e4, 1e4], span in [1e-3, 1e5],
  // length 40..1500, orient x|y, every level, quantity none|freq|time|phase
  // → expect(overlaps(t, s)).toBe(false) and majors strictly ascending.
});
test('axisLabel swaps the unit only where it applies', () => {
  expect(axisLabel('Frequency (Hz)', 'kHz')).toBe('Frequency (kHz)');
  expect(axisLabel('Time (s)', 'ms')).toBe('Time (ms)');
  expect(axisLabel('Frequency (Hz)', undefined)).toBe('Frequency (Hz)');
  expect(axisLabel('Real', 'kHz')).toBe('Real');
});
```

- [ ] **Step 2: Run to see them fail** — `npx vitest run tests/plot/ticks.test.ts`;
  expected: FAIL (module not found).
- [ ] **Step 3: Implement** `axisTicks` (linear path), `axisLabel`,
  `monoMeasure`, the constants, in `src/lib/plot/ticks.ts`, per the rules
  above. Module docstring explains the em-based spacing and why screen and
  print share it.
- [ ] **Step 4: Run** `npx vitest run tests/plot/ticks.test.ts` → PASS;
  `npm run check` → 0/0.
- [ ] **Step 5: Commit** `feat(webui): a size-aware tick engine for linear axes`.

### Task 2: Tick engine — log axes

**Files:**
- Modify: `webui/src/lib/plot/ticks.ts`
- Test: `webui/tests/plot/ticks.test.ts`

**Interfaces:**
- Consumes: Task 1's types, fit rule and linear rule.
- Produces: `axisTicks` handles `log: true`; no new exports.

Rules:
- top ÷ bottom < 10 → the linear rule on log positions (Task 1), every level.
- Otherwise: decades `10^e` in the domain (relative tolerance 1e-9 at
  both ends). Decades first: keep those with `e % k === 0` for the smallest
  k ≥ 1 whose kept decades fit. Level −1 stops there, with no minors.
- Levels ≥ 0 then add candidates greedily, each kept only if it fits every
  label already kept. Mantissa priority: level 0 `[5, 2]`; levels 1 and 2
  `[5, 2, 3, 4, 6, 7, 8, 9]`; within a mantissa, ascending v.
- Minor lines (levels ≥ 0): mantissas 2–9 in every decade that touches the
  domain, within it, minus labelled values, when `0.0458 × decadeLen ≥
  minorMin·em` (decadeLen = length ÷ decades spanned); else mantissas 2
  and 5 when `0.301 × decadeLen ≥ minorMin·em`; else none. Level 2 also
  adds 1.5, 2.5, 3.5, 4.5 × 10ⁿ when `0.0458 × decadeLen ≥ minorMin·em`.
- Text: decimals = `max(0, −floor(log10(displayValue) + 1e-9))`.
- Units as in Task 1 (kHz from the domain's top).

- [ ] **Step 1: Write the failing tests**

```ts
test('auto: 1–24 kHz on 1000 px labels 1, 2, 5, 10, 20 kHz, grid at 3–9', () => {
  const t = axisTicks(spec({ domain: [1000, 24000], log: true, length: 1000, quantity: 'freq' }));
  expect(t.unit).toBe('kHz');
  expect(t.major.map((m) => m.text)).toEqual(['1','2','5','10','20']);
  expect(t.minor).toEqual([3000, 4000, 6000, 7000, 8000, 9000]);
});
test('coarser: decades only, no lines between', () => {
  const t = axisTicks(spec({ domain: [1000, 24000], log: true, length: 1000, quantity: 'freq', level: -1 }));
  expect(t.major.map((m) => m.text)).toEqual(['1','10']);
  expect(t.minor).toEqual([]);
});
test('finer: every 1–9 that fits', () => {
  const wide = axisTicks(spec({ domain: [1000, 24000], log: true, length: 1000, quantity: 'freq', level: 1 }));
  expect(wide.major.map((m) => m.text)).toEqual(['1','2','3','4','5','6','7','8','9','10','20']);
  const s = spec({ domain: [1000, 24000], log: true, length: 300, quantity: 'freq', level: 1 });
  const narrow = axisTicks(s);
  expect(narrow.major.map((m) => m.text)).toEqual(expect.arrayContaining(['1','2','5','10','20']));
  expect(narrow.major.map((m) => m.text)).not.toContain('9');
  expect(overlaps(narrow, s)).toBe(false);
});
test('finest adds lines at 1.5–4.5', () => {
  const t = axisTicks(spec({ domain: [1000, 24000], log: true, length: 1000, quantity: 'freq', level: 2 }));
  expect(t.minor).toEqual(expect.arrayContaining([1500, 2500, 3500, 4500, 15000]));
});
test('three decades in kHz keep their own decimals', () => {
  expect(axisTicks(spec({ domain: [24, 24000], log: true, length: 1000, quantity: 'freq' })).major.map((m) => m.text))
    .toEqual(['0.05','0.1','0.2','0.5','1','2','5','10','20']);
});
test('a window under one decade uses linear steps, coarser too', () => {
  expect(axisTicks(spec({ domain: [1000, 3000], log: true, length: 1000, quantity: 'freq' })).major.map((m) => m.v))
    .toEqual([1000, 1200, 1400, 1600, 1800, 2000, 2200, 2400, 2600, 2800, 3000]);
  expect(axisTicks(spec({ domain: [2000, 15000], log: true, length: 1000, quantity: 'freq' })).major.map((m) => m.text))
    .toEqual(['2','4','6','8','10','12','14']);
  expect(axisTicks(spec({ domain: [1000, 3000], log: true, length: 1000, quantity: 'freq', level: -1 })).major.length)
    .toBeGreaterThanOrEqual(2);
});
test('five decades on a short y', () => {
  const s = spec({ domain: [0.24, 24000], log: true, length: 150, orient: 'y', quantity: 'freq' });
  const t = axisTicks(s);
  expect(overlaps(t, s)).toBe(false);
  expect(t.minor.length).toBeGreaterThan(0);
  expect(t.minor.every((v) => [2, 5].includes(Math.round(v / 10 ** Math.floor(Math.log10(v)))))).toBe(true);
});
test('labels never overlap over random log axes', () => {
  // seeded, 500 cases: lo in [1e-2, 1e4], ratio in [1.5, 1e6], length 40..1500,
  // orient x|y, every level → no overlaps, majors ascending, minors disjoint from majors.
});
```

- [ ] **Step 2: Run** `npx vitest run tests/plot/ticks.test.ts` → the new tests FAIL.
- [ ] **Step 3: Implement** the log path in `axisTicks`.
- [ ] **Step 4: Run** → PASS; `npm run check` → 0/0.
- [ ] **Step 5: Commit** `feat(webui): log axes label 1-2-5 and grid every 2–9 × 10ⁿ`.

### Task 3: buildPlot returns text, minor lines and resolved labels

**Files:**
- Modify: `webui/src/lib/plot/build.ts` (`PlotModel`, `BuiltPlot`, `buildPlot`)
- Modify: `webui/src/lib/plot/model.ts` (quantities on every returned model)
- Modify: `webui/src/App.svelte` (`sonoAxisModel` quantities only)
- Test: `webui/tests/plot/build.test.ts`, `webui/tests/plot/model.test.ts`

**Interfaces:**
- Consumes: `axisTicks`, `axisLabel`, `monoMeasure`, `GridLevel`, `AxisQuantity`.
- Produces:
```ts
// PlotModel gains:
xQuantity?: AxisQuantity; yQuantity?: AxisQuantity; grid?: GridLevel;   // grid absent = 0
export interface BuiltTick { v: number; px: number; text: string }
// BuiltPlot becomes:
xTicks: BuiltTick[]; yTicks: BuiltTick[]; y2Ticks: BuiltTick[];
xMinor: number[]; yMinor: number[];          // px along the axis, inside [0, width] / [0, height]
xLabel: string; yLabel: string;              // axisLabel(model.xLabel, unit) etc.
export interface BuildOptions { fontSize?: number; measure?: (text: string) => number }
export const SCREEN_TICK_FONT_PX = 10.5;     // PlotSurface's .tick font (mono)
export function buildPlot(model: PlotModel, width: number, height: number, opts?: BuildOptions): BuiltPlot;
```
- Defaults: `fontSize = SCREEN_TICK_FONT_PX`, `measure = monoMeasure(fontSize)`.
  y2 (coherence) ticks: `axisTicks` on `y2Range`, orient y, the model's
  level, majors only. Squared Nyquist and log flags as today; domains
  computed exactly as today.
- Quantities in `model.ts`: time view `xQuantity 'time'`; frequency view
  and every non-Nyquist tf model `xQuantity 'freq'`; tf `phase` type
  `yQuantity 'phase'`; the sono fall-through `xQuantity 'time', yQuantity
  'freq'`; Nyquist none. `App.svelte`'s `sonoAxisModel`: `xQuantity:
  'time', yQuantity: 'freq'`.

- [ ] **Step 1: Update and add tests.** In `build.test.ts` the two
  existing decade tests (`xScale "log": ticks are decades…` and the
  sono log-y one asserting `[1, 10, 100, 1000]`) pass `grid: -1` so they
  keep asserting decades. New:

```ts
test('buildPlot resolves Frequency (kHz) and kHz text', () => {
  const b = buildPlot({ lines: [], xLabel: 'Frequency (Hz)', yLabel: '', xQuantity: 'freq',
    xRange: [0, 24000], yRange: [0, 1] }, 1000, 300);
  expect(b.xLabel).toBe('Frequency (kHz)');
  expect(b.xTicks[1].text).toBe('2');
});
test('auto log x has minor lines in px between the labels', () => {
  const b = buildPlot({ lines: [], xLabel: 'Frequency (Hz)', yLabel: '', xQuantity: 'freq', xScale: 'log',
    xRange: [1000, 24000], yRange: [0, 1] }, 1000, 300);
  expect(b.xMinor.length).toBe(6);
  expect(b.xMinor.every((px) => px > 0 && px < 1000)).toBe(true);
});
test('a wider plot gets more x labels', () => {
  const m = { lines: [], xLabel: 'Time (s)', yLabel: '', xQuantity: 'time' as const, xRange: [0, 30] as [number, number], yRange: [0, 1] as [number, number] };
  expect(buildPlot(m, 1200, 300).xTicks.length).toBeGreaterThan(buildPlot(m, 300, 300).xTicks.length);
});
test('the grid level on the model reaches the ticks', () => {
  const m = { lines: [], xLabel: '', yLabel: '', xRange: [0, 100] as [number, number], yRange: [0, 1] as [number, number] };
  expect(buildPlot({ ...m, grid: 1 }, 800, 300).xMinor.length).toBeGreaterThan(0);
  expect(buildPlot(m, 800, 300).xMinor).toEqual([]);
});
test('y2 ticks carry text', () => { /* a model with y2Range [0, 1] → every y2Tick has a non-empty text */ });
```
  In `model.test.ts`: the time model has `xQuantity 'time'`; a frequency
  model `xQuantity 'freq'`; a tf phase model `yQuantity 'phase'`; a
  Nyquist model neither.
- [ ] **Step 2: Run** `npx vitest run tests/plot` → new tests FAIL.
- [ ] **Step 3: Implement** in `build.ts` and `model.ts`; set the App
  sonogram quantities. Update the `PlotModel`/`BuiltPlot` docstrings.
- [ ] **Step 4: Run** `npx vitest run tests/plot` (incl. `perf.test.ts`)
  → PASS; `npm run check` → 0/0 (PlotSurface and printFigure still compile:
  they read `v`/`px`).
- [ ] **Step 5: Commit** `feat(webui): buildPlot lays ticks out for its size`.

### Task 4: PlotSurface draws the engine's labels and minor lines

**Files:**
- Modify: `webui/src/components/PlotSurface.svelte`
- Modify: `webui/src/lib/plot/chrome.ts`, `webui/src/app.css`, `webui/src/lib/export/figure.ts` (`DARK_MAP`)
- Test: `webui/tests/export/figure.test.ts` (its DARK_MAP-keys test must stay green)

**Interfaces:**
- Consumes: `BuiltPlot.xTicks[].text`, `xMinor`, `yMinor`, `xLabel`, `yLabel`.
- Produces: SVG `line.grid` (labelled) and `line.grid.minor` (unlabelled)
  elements; Task 6's e2e counts `line.grid.minor`.

Decisions: labelled lines get a slightly stronger colour than today so the
unlabelled ones (today's colour) read as lighter: `CHROME.gridMajor =
'#e2e5ea'`, CSS `--grid-major` light `#e2e5ea`, dark `#323b4d`; `.grid {
stroke: var(--grid-major) }`, `.grid.minor { stroke: var(--grid) }`;
`DARK_MAP['#e2e5ea'] = '#323b4d'`. Tick text from `t.text`; axis labels from
`built.xLabel` / `built.yLabel` (y2 label unchanged). Overlay mode draws
neither kind of line. `fmtTick` import removed if unused.

- [ ] **Step 1: Implement** the markup, CSS, chrome and DARK_MAP changes.
- [ ] **Step 2: Run** `npx vitest run tests/export/figure.test.ts tests/plot` → PASS; `npm run check` → 0/0.
- [ ] **Step 3: Look at it.** Start the dev server (preview tool), load
  `/?fixture=1`, Time view: screenshot light and dark; labelled lines are
  visible, the plot reads as before. (Minor lines are checked in Task 6.)
- [ ] **Step 4: Run** `npx playwright test e2e/plot-gestures.spec.ts e2e/shell.spec.ts e2e/theme.spec.ts` → PASS.
- [ ] **Step 5: Commit** `feat(webui): the plot draws its grid in two weights`.

### Task 5: Save Figure lays ticks out at its printed size

**Files:**
- Modify: `webui/src/lib/export/printFigure.ts`, `webui/src/lib/plot/chrome.ts`
  (`PRINT_CHROME.gridMinor`), `webui/src/lib/export/figure.ts` (`DARK_MAP`)
- Test: `webui/tests/export/printFigure.test.ts`

**Interfaces:**
- Consumes: `buildPlot(model, wU, hU, { fontSize: PRINT_TYPE.tickPt * UNITS_PER_PT, measure: (t) => measureText(t, PRINT_TYPE.tickPt) * UNITS_PER_PT })`.
- Produces: unchanged `printFigureSvg` signature and `PrintFigure` shape.

Decisions:
- `measurePane(pane, frame)` builds at the frame's size; `printFigureSvg`
  iterates margins → frames (incl. the label-need height growth) → ticks →
  margins until every margin moves < 0.1 pt (at most 6 passes), and
  `layoutPane` draws the `BuiltPlot` of the last pass (passed in, not
  rebuilt).
- Tick text from `t.text` through the existing hyphen → U+2212 swap
  (`printTick` takes the text); axis labels from `built.xLabel/yLabel`.
- Minor lines `class="grid minor"`, `PRINT_CHROME.gridMinor = '#eceef1'`
  at 0.3 pt (labelled stay `#dfe2e7` 0.4 pt); `DARK_MAP['#eceef1'] =
  '#232b3a'`. None under an image.

- [ ] **Step 1: Update and add tests.** Existing expectations that pinned
  the old size-independent ticks (`prints buildPlot's ticks with a true
  minus` list; the log `'1','10','100','1000'` list; Bode's
  `['0','100',…,'500']`) are re-derived from the new engine and still
  assert a true minus and no clipping. New:

```ts
it('x numbers never overlap and stay inside the canvas from 40 to 300 mm', () => {
  for (const widthMm of [40, 60, 90, 140, 160, 190, 300]) for (const model of [linModel0to24k, logModel1kTo24k]) {
    const f = printFigureSvg({ panes: [{ model }], kind: 'default', widthMm, legend: null });
    const xs = xTickBoxes(f).sort((a, b) => a.x - b.x);
    for (let i = 1; i < xs.length; i++) expect(xs[i - 1].x + xs[i - 1].w).toBeLessThanOrEqual(xs[i].x);
    for (const t of f.texts) { expect(t.box.x).toBeGreaterThanOrEqual(0); expect(t.box.x + t.box.w).toBeLessThanOrEqual(f.widthPt); }
  }
});
it('prints Frequency (kHz) with kHz numbers', () => {
  const f = printFigureSvg({ panes: [{ model: linModel0to24k }], kind: 'default', widthMm: 160, legend: null });
  expect(f.texts.some((t) => t.text === 'Frequency (kHz)')).toBe(true);
  expect(f.texts.filter((t) => t.role === 'tick').map((t) => t.text)).toEqual(expect.arrayContaining(['0', '5', '10', '20']));
});
it('a finer grid prints lighter minor lines; none under an image', () => {
  const f = printFigureSvg({ panes: [{ model: { ...linModel0to24k, grid: 1 } }], kind: 'default', widthMm: 160, legend: null });
  expect(f.svg).toMatch(/class="grid minor"[^>]*stroke="#eceef1"/);
  const s = printFigureSvg({ panes: [{ model: { ...sonoAxes, grid: 1 }, image: 'data:image/png;base64,AA==' }], kind: 'default', widthMm: 160, legend: null });
  expect(s.svg).not.toContain('class="grid');
});
it('Bode x numbers never overlap at 90 mm', () => { /* bode kind, both panes, x tick boxes as above */ });
```
  (`linModel0to24k`: one line over 0–24000 Hz, `xQuantity 'freq'`;
  `logModel1kTo24k`: the same with `xScale 'log'`, `xRange [1000, 24000]`;
  `xTickBoxes`: tick texts horizontally over the frame, as the Bode test
  already filters them.)
- [ ] **Step 2: Run** `npx vitest run tests/export` → new tests FAIL.
- [ ] **Step 3: Implement.** Update the `printFigureSvg` docstring
  (ticks at printed size, the settle loop, minor lines).
- [ ] **Step 4: Run** `npx vitest run tests/export tests/plot` → PASS; `npm run check` → 0/0.
- [ ] **Step 5: Commit** `feat(webui): Save Figure lays its ticks out for its printed size`.

### Task 6: The grid − / + control

**Files:**
- Modify: `webui/src/lib/stores/viewstate.ts`, `webui/src/components/ZoomToolbar.svelte`, `webui/src/App.svelte`
- Test: `webui/tests/stores/viewstate.test.ts`, Create: `webui/e2e/grid.spec.ts`

**Interfaces:**
- Consumes: `GridLevel`, `GRID_LEVELS`; `PlotModel.grid`.
- Produces: `ViewSlice.grid: GridLevel` (fresh `0`); store method
  `setGrid(level: GridLevel)` on the ACTIVE view (like `setXScale`),
  clamped to −1..2, no history entry; `restore` defaults a missing or
  invalid `grid` to 0.

Decisions:
- Toolbar strip, after the lin/log (and sono) toggles, before the chevron,
  on every view: a `zdiv`, then a group `role="group" aria-label="Grid
  density"` holding a `grid` tag, `−` (`data-testid="grid-coarser"`,
  title/aria "Coarser grid", disabled at −1), the level word
  (`data-testid="grid-level"`: `coarse` / `auto` / `fine` / `finest`, a
  button titled "Back to the automatic grid" setting 0), `+`
  (`data-testid="grid-finer"`, "Finer grid", disabled at 2). On a narrow
  strip the word may hide; the buttons stay.
- The hover panel's typed limits say their unit, which never changes: the
  `x` group tag reads `x (s)` on the time view and the sonogram, `x (Hz)`
  on the frequency and tf views; the sonogram's `y` reads `y (Hz)`; the
  Nyquist `freq` group reads `freq (Hz)`; `real`/`imag` and other `y` tags
  are unchanged.
- App sets `grid: $currentSlice.grid` on `model`, `phaseModel` and
  `sonoAxisModel` (spread over `buildPlotModel`'s result), so Bode's panes
  and Save Figure (`viewFigureInput` prints the same models) follow.

- [ ] **Step 1: Write the failing tests**

```ts
// viewstate.test.ts
it('setGrid sets the active view only, clamps, and is not history', () => {
  const vs = createViewState();
  vs.activate('frequency');
  vs.setGrid(1);
  expect(get(vs.current).grid).toBe(1);
  expect(get(vs.current).history).toEqual([]);
  vs.setGrid(5 as GridLevel); expect(get(vs.current).grid).toBe(2);
  vs.activate('time'); expect(get(vs.current).grid).toBe(0);
});
it('a zoom keeps the grid level', () => {
  const vs = createViewState(); vs.setGrid(-1);
  vs.setRange('time', { x: [0, 1], y: null }); vs.autoFit('time');
  expect(get(vs.current).grid).toBe(-1);
});
it('restore defaults a missing grid to auto', () => { /* restore a snapshot without grid → 0 */ });
```
```ts
// e2e/grid.spec.ts (no engine: the fixture's Time view)
test('grid − / + changes the lines and labels and comes back', async ({ page }) => {
  await page.goto('/?fixture=1');
  await expect(page.getByTestId('tray-card-0')).toBeVisible();
  const svg = page.getByTestId('plot-svg').first();
  const labels = () => svg.locator('text.tick').allTextContents();
  const auto = await labels();
  await expect(page.getByTestId('grid-level')).toHaveText('auto');
  await expect(svg.locator('line.grid.minor')).toHaveCount(0);
  await page.getByTestId('grid-finer').click();
  await expect(page.getByTestId('grid-level')).toHaveText('fine');
  expect(await svg.locator('line.grid.minor').count()).toBeGreaterThan(0);
  await svg.dblclick();                                   // auto-fit keeps the level
  await expect(page.getByTestId('grid-level')).toHaveText('fine');
  await page.getByTestId('grid-coarser').click();
  await page.getByTestId('grid-coarser').click();
  await expect(page.getByTestId('grid-level')).toHaveText('coarse');
  await expect(page.getByTestId('grid-coarser')).toBeDisabled();
  expect((await labels()).length).toBeLessThanOrEqual(auto.length);
  await page.getByTestId('grid-level').click();
  await expect(page.getByTestId('grid-level')).toHaveText('auto');
  expect(await labels()).toEqual(auto);
  await page.getByTestId('zoom-expand').click();          // typed limits name their unit
  await expect(page.getByTestId('axis-popover')).toContainText('x (s)');
});
```
  (Use the capture rect for the double-click if `svg.dblclick()` misses it,
  as `plot-gestures.spec.ts` does.)
- [ ] **Step 2: Run** `npx vitest run tests/stores/viewstate.test.ts` and
  `npx playwright test e2e/grid.spec.ts` → FAIL.
- [ ] **Step 3: Implement** store, toolbar and App wiring.
- [ ] **Step 4: Run** both → PASS; `npm run check` → 0/0. Screenshot the
  toolbar (wide and narrow) and a finer grid on the Time view, light and
  dark: minor lines visible but lighter than labelled ones.
- [ ] **Step 5: Commit** `feat(webui): a grid − / + control per view`.

### Task 7: Damping charts use the engine

**Files:**
- Modify: `webui/src/components/DampingPanel.svelte` (the `frame` snippet), `webui/src/lib/export/dampingFigure.ts`
- Test: `webui/tests/export/dampingFigure.test.ts`

**Interfaces:**
- Consumes: `axisTicks`, `axisLabel`, `monoMeasure(10.5)`, `AxisQuantity`.

Decisions: the snippet gains `xq?: AxisQuantity` and calls `axisTicks` at
level 0 with the chart's inner width/height (`iw(w)`, `ih(h)`), fontSize
10.5, `monoMeasure(10.5)`; tick text from the engine; the x label through
`axisLabel`. Spectrum chart `'freq'`, decay and EDC `'time'`. The three
`dampingFigure.ts` models gain the same `xQuantity`. No grid control.

- [ ] **Step 1: Write the failing test**: in `dampingFigure.test.ts`, the
  spectrum figure's model has `xQuantity 'freq'` and the decay and EDC
  ones `'time'` (assert via the printed x label or the model the builder
  returns, whichever the file already inspects).
- [ ] **Step 2: Run** `npx vitest run tests/export/dampingFigure.test.ts` → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** → PASS; `npm run check` → 0/0; `npx playwright test
  e2e/analysis.spec.ts` (damping specs are `@engine`; run them if pyodide
  is vendored here).
- [ ] **Step 5: Commit** `feat(webui): the damping charts take their ticks from the engine`.

### Task 8: The log axis on screen, docs, CHANGELOG, full gate

**Files:**
- Modify: `webui/e2e/axis-scale.spec.ts`, `docs/web-logger/working-with-plots.md`, `CHANGELOG.md`, `TODO.md`, `CLAUDE.md` (Current focus)

- [ ] **Step 1: Update `axis-scale.spec.ts`** (@engine): after x → log the
  labels are no longer all powers of ten; assert at least one label whose
  leading digit is 2 or 5, `line.grid.minor` count > 0, and (if the
  fixture's top is ≥ 10 kHz) the x label reads `Frequency (kHz)`, else
  `Frequency (Hz)` — read the fixture's rate once and assert the right one.
  The lin round-trip assertions stay.
- [ ] **Step 2: Run** `npx playwright test e2e/axis-scale.spec.ts` → PASS.
- [ ] **Step 3: Docs.** `working-with-plots.md` gains "Grid and tick
  labels": what auto does on log and linear axes, kHz and ms, the − / +
  steps and the level word, that it lasts for the session and reaches
  Save Figure, and that the sonogram changes only its labels.
  `python -m mkdocs build --strict` (from the repo root) → clean.
- [ ] **Step 4: CHANGELOG `## Unreleased`** entry (the student's report,
  what changed on screen and in figures, the control); TODO.md: strike the
  60 mm collision item under "Publication figure follow-ups"; add any
  follow-ups found; CLAUDE.md "Current focus" paragraph for this round.
- [ ] **Step 5: Full gate**: `npm run check` 0/0; `npx vitest run`;
  `npx playwright test` (all, incl. @engine where pyodide is vendored);
  record the counts in CLAUDE.md.
- [ ] **Step 6: Commit** `docs: grid and tick labels`.
