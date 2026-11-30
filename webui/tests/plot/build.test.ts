import { expect, test } from 'vitest';
import { buildPlot, SCREEN_TICK_FONT_PX } from '../../src/lib/plot/build';
import { axisTicks, GRID_LEVELS, monoMeasure, type GridLevel } from '../../src/lib/plot/ticks';

const line = (yAxis: 'left' | 'right' = 'left') => ({
  x: Float64Array.from({ length: 1000 }, (_, i) => i / 500),
  y: Float64Array.from({ length: 1000 }, (_, i) => Math.sin(i / 50)),
  color: '#2563eb', opacity: 1, width: 1.6, dashed: false, yAxis,
});

/** Extract the x px coordinate of every point in an SVG path `d` string. */
const pathXs = (d: string): number[] =>
  [...d.matchAll(/[ML](-?[\d.]+),/g)].map(m => Number(m[1]));

test('builds paths and ticks', () => {
  const b = buildPlot({ lines: [line()], xLabel: 't', yLabel: 'V', xRange: null, yRange: null }, 800, 400);
  expect(b.paths[0].d.startsWith('M')).toBe(true);
  expect(b.xTicks.length).toBeGreaterThan(3);
});

test('square aspect equalises domains (Nyquist)', () => {
  const b = buildPlot({
    lines: [line()], xLabel: 'Re', yLabel: 'Im',
    squareAspect: true, xRange: [-2, 2], yRange: [-1, 1],
  }, 400, 400);
  expect(b.xDomain[1] - b.xDomain[0]).toBeCloseTo(b.yDomain[1] - b.yDomain[0], 9);
});

test('right-axis lines scale against y2Range', () => {
  const b = buildPlot({
    lines: [line('right')], xLabel: '', yLabel: '', y2Range: [0, 1],
    xRange: null, yRange: [-5, 5],
  }, 800, 400);
  expect(b.y2Ticks.length).toBeGreaterThan(0);
});

test('zoomed xRange decimates only the visible window (path stays on-screen)', () => {
  const n = 100_000;
  const x = Float64Array.from({ length: n }, (_, i) => i / 1000);          // 0 .. ~100
  const y = Float64Array.from({ length: n }, (_, i) => Math.sin(i / 30));
  y[0] = 500; y[n - 1] = -500;                                             // far off-screen extremes
  const width = 800;
  const b = buildPlot({
    lines: [{ x, y, color: '#000', opacity: 1, width: 1, dashed: false, yAxis: 'left' }],
    xLabel: '', yLabel: '', xRange: [40, 41], yRange: [-2, 2],
  }, width, 400);
  const xs = pathXs(b.paths[0].d);
  expect(xs.length).toBeGreaterThan(100);            // real content, not a stub
  for (const X of xs) {                              // one-sample margin allowed each side
    expect(X).toBeGreaterThanOrEqual(-5);
    expect(X).toBeLessThanOrEqual(width + 5);
  }
});

test('non-monotonic x with a zoom window falls back to the full range', () => {
  // Parametric-ish curve (x doubles back) but NOT flagged squareAspect:
  // the monotonic check must reject window-slicing, keeping all points.
  const m = 200;
  const x = Float64Array.from({ length: m }, (_, i) => Math.cos(i / 10));
  const y = Float64Array.from({ length: m }, (_, i) => Math.sin(i / 10));
  const b = buildPlot({
    lines: [{ x, y, color: '#000', opacity: 1, width: 1, dashed: false, yAxis: 'left' }],
    xLabel: '', yLabel: '', xRange: [-0.5, 0.5], yRange: [-1, 1],
  }, 400, 400);
  expect(pathXs(b.paths[0].d).length).toBe(m);
});

test('zoom window entirely outside the data emits an empty path', () => {
  const mk = (xRange: [number, number]) => buildPlot({
    lines: [{
      x: Float64Array.from({ length: 100 }, (_, i) => i),        // 0 .. 99
      y: new Float64Array(100), color: '#000', opacity: 1, width: 1, dashed: false,
      yAxis: 'left' as const,
    }],
    xLabel: '', yLabel: '', xRange, yRange: [-1, 1],
  }, 400, 200);
  expect(mk([200, 300]).paths[0].d).toBe('');       // right of all data
  expect(mk([-50, -10]).paths[0].d).toBe('');       // left of all data
});

test('zoom window between two adjacent samples keeps the bridging segment', () => {
  // xRange (0.4, 0.6) contains NO sample (ub < lb) but must NOT be
  // treated as off-screen: the ±1-sample margins bridge across it.
  const b = buildPlot({
    lines: [{
      x: Float64Array.from([0, 1, 2, 3]), y: Float64Array.from([0, 1, 0, 1]),
      color: '#000', opacity: 1, width: 1, dashed: false, yAxis: 'left',
    }],
    xLabel: '', yLabel: '', xRange: [0.4, 0.6], yRange: [-1, 2],
  }, 400, 200);
  expect(pathXs(b.paths[0].d).length).toBe(2);      // exactly the two bridging samples
});

test('xMonotonic flag bypasses the scan in both directions', () => {
  const x = Float64Array.from({ length: 100 }, (_, i) => i);
  const y = new Float64Array(100);
  const mk = (xMonotonic: boolean) => buildPlot({
    lines: [{ x, y, color: '#000', opacity: 1, width: 1, dashed: false, yAxis: 'left', xMonotonic }],
    xLabel: '', yLabel: '', xRange: [200, 300], yRange: [-1, 1],
  }, 400, 200);
  // true → window-sliced (off-screen → empty), no scan needed
  expect(mk(true).paths[0].d).toBe('');
  // false → parametric fallback: full range rendered despite monotonic x
  expect(pathXs(mk(false).paths[0].d).length).toBe(100);
});

test('xScale "log": ticks are decades and mapping is log10', () => {
  // A line spanning 1 .. 1000 Hz; explicit log-x domain.
  const n = 2000;
  const x = Float64Array.from({ length: n }, (_, i) => 1 + i * (1000 / (n - 1)));
  const y = Float64Array.from({ length: n }, () => 1);
  const width = 300;
  const b = buildPlot({
    lines: [{ x, y, color: '#000', opacity: 1, width: 1, dashed: false, yAxis: 'left', xMonotonic: true }],
    xLabel: 'Frequency (Hz)', yLabel: '|H|', xScale: 'log', xRange: [1, 1000], yRange: [0, 2], grid: -1,
  }, width, 300);
  // Decade ticks, and each decade is width/3 px apart (log 1→1000 over 300px).
  expect(b.xTicks.map(t => t.v)).toEqual([1, 10, 100, 1000]);
  expect(b.xTicks[0].px).toBeCloseTo(0, 6);
  expect(b.xTicks[1].px).toBeCloseTo(100, 6);
  expect(b.xTicks[2].px).toBeCloseTo(200, 6);
  expect(b.xTicks[3].px).toBeCloseTo(300, 6);
});

test('xScale "log": a DC (x=0) sample is dropped, not thrown, and domain clamps positive', () => {
  // Autoscale (xRange null) with a leading f=0 bin. The log domain must
  // clamp its lower bound to the first positive frequency, and the f=0
  // sample must not emit a point (log10(0) = -Inf → non-finite → skipped).
  const x = Float64Array.from([0, 1, 10, 100]);
  const y = Float64Array.from([5, 1, 1, 1]);
  const b = buildPlot({
    lines: [{ x, y, color: '#000', opacity: 1, width: 1, dashed: false, yAxis: 'left', xMonotonic: true }],
    xLabel: 'Frequency (Hz)', yLabel: '|H|', xScale: 'log', xRange: null, yRange: [0, 6], grid: -1,
  }, 300, 300);
  // Domain lower bound clamped to the first positive datum (1), not 0.
  expect(b.xDomain[0]).toBeCloseTo(1, 9);
  expect(b.xDomain[1]).toBeCloseTo(100, 9);
  // Ticks are decades within [1,100].
  expect(b.xTicks.map(t => t.v)).toEqual([1, 10, 100]);
  // The path has 3 finite points (f=0 dropped), all within the pixel box.
  const xs = pathXs(b.paths[0].d);
  expect(xs.length).toBe(3);
  for (const X of xs) { expect(X).toBeGreaterThanOrEqual(-0.5); expect(X).toBeLessThanOrEqual(300.5); }
});

test('xScale "log": an automatic axis opens three decades below its top (lab feedback, 2026-10)', () => {
  // A long record's first positive bin is a fraction of a hertz; opening the
  // axis there spent most of it on decades nobody looks at. 0..1500 Hz at a
  // 0.05 Hz spacing (a 20 s record at 3 kHz) now opens at 1.5 Hz.
  const n = 30001;
  const x = Float64Array.from({ length: n }, (_, i) => i * 0.05);
  const y = Float64Array.from({ length: n }, () => 1);
  const mk = (xRange: [number, number] | null) => buildPlot({
    lines: [{ x, y, color: '#000', opacity: 1, width: 1, dashed: false, yAxis: 'left', xMonotonic: true }],
    xLabel: 'Frequency (Hz)', yLabel: '|H|', xScale: 'log', xRange, yRange: [0, 2],
  }, 300, 300);
  expect(mk(null).xDomain[0]).toBeCloseTo(1.5, 9);
  expect(mk(null).xDomain[1]).toBeCloseTo(1500, 9);
  // A committed window starting at 0 Hz (e.g. set on a linear axis) gets the
  // same floor, relative to ITS top…
  expect(mk([0, 500]).xDomain).toEqual([0.5, 500]);
  // …while a committed positive lower bound stands, even below the floor:
  // typing a lower limit is how to see further down.
  expect(mk([0.2, 1500]).xDomain).toEqual([0.2, 1500]);
});

test('yLogAxis true: y ticks are decades and the y mapping is log10 (sono log-freq axis)', () => {
  // Empty-lines axis model (as the sonogram uses): the caller supplies an
  // already-positive yRange, so log-y ticks/mapping come straight from it.
  const height = 300;
  const b = buildPlot({
    lines: [], xLabel: 'Time (s)', yLabel: 'Frequency (Hz)',
    yLogAxis: true, xRange: [0, 1], yRange: [1, 1000], grid: -1,
  }, 300, height);
  // Decade ticks over [1,1000]; each decade is height/3 px (SVG y grows down,
  // so the top value 1000 is at px 0 and the bottom value 1 is at px=height).
  expect(b.yTicks.map(t => t.v)).toEqual([1, 10, 100, 1000]);
  expect(b.yTicks[0].px).toBeCloseTo(300, 6);   // v=1   → bottom
  expect(b.yTicks[1].px).toBeCloseTo(200, 6);   // v=10
  expect(b.yTicks[2].px).toBeCloseTo(100, 6);   // v=100
  expect(b.yTicks[3].px).toBeCloseTo(0, 6);     // v=1000 → top
});

test('yLogAxis true: a DC (y=0) lower bound clamps to the first positive value', () => {
  // yRange reaching down to the DC bin (f=0) must clamp positive for log-y,
  // mirroring the log-x DC guard. With no lines the fallback is the yRange
  // itself, so pass a positive lower bound — but a stray 0 must still clamp.
  const b = buildPlot({
    lines: [{ x: Float64Array.from([0, 1]), y: Float64Array.from([0, 500]),
              color: '#000', opacity: 1, width: 1, dashed: false, yAxis: 'left' }],
    xLabel: 'Time (s)', yLabel: 'Frequency (Hz)',
    yLogAxis: true, xRange: [0, 1], yRange: [0, 1000],
  }, 300, 300);
  // Lower bound clamped to the first positive y datum (500), not 0.
  expect(b.yDomain[0]).toBeCloseTo(500, 9);
  expect(b.yDomain[1]).toBeCloseTo(1000, 9);
});

test('yLogAxis absent/false keeps the linear y path exactly as before', () => {
  const lin = buildPlot({
    lines: [], xLabel: 'Time (s)', yLabel: 'Frequency (Hz)', xRange: [0, 1], yRange: [0, 100],
  }, 300, 300);
  // Linear "nice" ticks, not decades (0 present, 100 present, evenly spaced).
  expect(lin.yTicks.map(t => t.v)).toContain(0);
  expect(lin.yTicks.map(t => t.v)).toContain(100);
});

test('xScale absent/"lin" keeps the linear path exactly as before', () => {
  const b = buildPlot({
    lines: [line()], xLabel: 't', yLabel: 'V', xRange: [0, 2], yRange: null,
  }, 800, 400);
  const bLin = buildPlot({
    lines: [line()], xLabel: 't', yLabel: 'V', xScale: 'lin', xRange: [0, 2], yRange: null,
  }, 800, 400);
  expect(b.xTicks.map(t => t.v)).toEqual(bLin.xTicks.map(t => t.v));
  expect(b.paths[0].d).toBe(bLin.paths[0].d);
});

test('short Nyquist lines skip decimation entirely', () => {
  const m = 5000;                                    // < 8k threshold, > 2*columns
  const x = Float64Array.from({ length: m }, (_, i) => Math.cos(i / 100));
  const y = Float64Array.from({ length: m }, (_, i) => Math.sin(i / 100));
  const b = buildPlot({
    lines: [{ x, y, color: '#000', opacity: 1, width: 1, dashed: false, yAxis: 'left' }],
    xLabel: 'Re', yLabel: 'Im', squareAspect: true, xRange: null, yRange: null,
  }, 200, 200);                                      // 200 columns → decimation would drop points
  expect(pathXs(b.paths[0].d).length).toBe(m);
});

// ── Round-11 P5: an AUTO y fits the data inside the committed x window ──────
// Zooming into a quiet stretch used to leave a flat line pinned to the middle
// of the plot, because the y autoscale still measured a peak 200 samples
// off-screen.

/** A monotonic line with a tall spike at x = 0 and small values after it. */
const spikeLine = () => ({
  x: Float64Array.from({ length: 101 }, (_, i) => i),
  y: Float64Array.from({ length: 101 }, (_, i) => (i === 0 ? 1000 : i * 0.01)),
  color: '#000', opacity: 1, width: 1, dashed: false, yAxis: 'left' as const,
  xMonotonic: true,
});

test('auto y fits only the samples inside an explicit x window', () => {
  const model = { lines: [spikeLine()], xLabel: '', yLabel: '', yRange: null };
  // No window: the x=0 spike sets the top of the axis.
  expect(buildPlot({ ...model, xRange: null }, 800, 400).yDomain[1]).toBe(1000);
  // Windowed past the spike: the axis fits 0.5 … 0.8, not 1000.
  const zoomed = buildPlot({ ...model, xRange: [50, 80] }, 800, 400);
  expect(zoomed.yDomain[1]).toBeCloseTo(0.8, 9);
  expect(zoomed.yDomain[0]).toBeCloseTo(0.5, 9);
});

test('an EXPLICIT y range still wins over the windowed auto-fit', () => {
  const b = buildPlot({
    lines: [spikeLine()], xLabel: '', yLabel: '', xRange: [50, 80], yRange: [-5, 5],
  }, 800, 400);
  expect(b.yDomain).toEqual([-5, 5]);
});

test('an x window containing no samples falls back to the full y extent', () => {
  // The window sits entirely beyond the data — an empty y domain would
  // collapse the axis, so the whole line's extent stands in.
  const b = buildPlot({
    lines: [spikeLine()], xLabel: '', yLabel: '', xRange: [500, 600], yRange: null,
  }, 800, 400);
  expect(b.yDomain).toEqual([0.01, 1000]);
});

test('windowed auto y skips non-monotonic lines rather than binary-searching them', () => {
  // x doubles back (parametric), so index bounds are meaningless; the scan
  // tests each sample's x against the window instead.
  const x = Float64Array.from([0, 5, 10, 5, 0]);
  const y = Float64Array.from([100, 1, 2, 3, 200]);
  const b = buildPlot({
    lines: [{ x, y, color: '#000', opacity: 1, width: 1, dashed: false, yAxis: 'left' }],
    xLabel: '', yLabel: '', xRange: [4, 11], yRange: null,
  }, 800, 400);
  expect(b.yDomain).toEqual([1, 3]);            // both x=5 samples + x=10, not the x=0 ends
});

test('Nyquist (squareAspect) auto y is NOT windowed by the Real-axis range', () => {
  // On Nyquist "x" is Real(H), not an ordering, so windowing y by it would be
  // meaningless — the full locus extent must still drive the square.
  const x = Float64Array.from([0, 1, 0, -1]);
  const y = Float64Array.from([1, 0, -1, 0]);
  const b = buildPlot({
    lines: [{ x, y, color: '#000', opacity: 1, width: 1, dashed: false, yAxis: 'left' }],
    xLabel: 'Re', yLabel: 'Im', squareAspect: true, xRange: [0.5, 1], yRange: null,
  }, 400, 400);
  expect(b.yDomain[1] - b.yDomain[0]).toBeCloseTo(b.xDomain[1] - b.xDomain[0], 9);
  expect(b.yDomain[0]).toBeLessThanOrEqual(-1);   // the whole locus, not a window slice
});

test('right-axis (coherence) lines never leak into the windowed left-axis y fit', () => {
  const left = spikeLine();
  const right = {
    x: Float64Array.from({ length: 101 }, (_, i) => i),
    y: Float64Array.from({ length: 101 }, () => 50),
    color: '#000', opacity: 1, width: 1, dashed: false, yAxis: 'right' as const,
    xMonotonic: true,
  };
  const b = buildPlot({
    lines: [left, right], xLabel: '', yLabel: '', xRange: [50, 80], yRange: null, y2Range: [0, 1],
  }, 800, 400);
  expect(b.yDomain[1]).toBeCloseTo(0.8, 9);
});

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
test('y2 ticks carry text', () => {
  const b = buildPlot({ lines: [], xLabel: '', yLabel: '', xRange: [0, 1], yRange: [0, 1], y2Range: [0, 1] }, 800, 300);
  expect(b.y2Ticks.length).toBeGreaterThan(1);
  expect(b.y2Ticks.every((t) => t.text.length > 0)).toBe(true);
});

/** Px gaps between adjacent grid lines (labelled and not) of one axis, ascending order. */
const gridGaps = (ticks: Array<{ px: number }>, minor: number[]): number[] => {
  const all = [...ticks.map((t) => t.px), ...minor].sort((a, b) => a - b);
  return all.slice(1).map((p, i) => Math.abs(p - all[i]));
};

/** The ticks an axis of a built square plot would get on its own (no shared step). */
const ownTicks = (domain: [number, number], orient: 'x' | 'y', side: number, level: GridLevel) =>
  axisTicks({ domain, log: false, length: side, orient, fontSize: SCREEN_TICK_FONT_PX,
    measure: monoMeasure(SCREEN_TICK_FONT_PX), level });

const nyquist = (xRange: [number, number], yRange: [number, number], side: number, grid: GridLevel) =>
  buildPlot({ lines: [], xLabel: 'Real', yLabel: 'Imag', squareAspect: true, xRange, yRange, grid }, side, side);

test('Nyquist (squareAspect) grid lines share one step on both axes, and each axis keeps two numbers', () => {
  const ranges: Array<[[number, number], [number, number]]> = [
    [[0, 0.004], [-0.002, 0.003]],
    [[-1.3, 2.1], [-0.4, 0.9]],
    [[-5e-5, 1e-5], [-3e-5, 4e-5]],
    [[0, 70], [-40, 30]],
    [[-0.8, 0.1], [-0.6, 0.05]],
    [[2, 3], [-7.3, -6.1]],
  ];
  let compared = 0;
  for (const [xRange, yRange] of ranges) for (const side of [150, 220, 300, 420, 640, 900]) {
    for (const grid of GRID_LEVELS) {
      const b = nyquist(xRange, yRange, side, grid);
      const id = `${JSON.stringify(xRange)} ${JSON.stringify(yRange)} ${side} ${grid}`;
      // Each axis keeps at least two numbers wherever its own pick had them.
      if (ownTicks(b.xDomain, 'x', side, grid).major.length >= 2) expect(b.xTicks.length, id + ' x').toBeGreaterThanOrEqual(2);
      if (ownTicks(b.yDomain, 'y', side, grid).major.length >= 2) expect(b.yTicks.length, id + ' y').toBeGreaterThanOrEqual(2);
      // Every gap between grid lines (labelled or not) is one size, the same on both axes.
      const gx = gridGaps(b.xTicks, b.xMinor), gy = gridGaps(b.yTicks, b.yMinor);
      expect(gx.length, id).toBeGreaterThan(0);
      expect(gy.length, id).toBeGreaterThan(0);
      for (const g of [...gx, ...gy]) expect(g, id).toBeCloseTo(gx[0], 6);
      compared++;
    }
  }
  expect(compared).toBe(144);
});

test('Nyquist: the shared step never leaves an axis with one number (re-review cases)', () => {
  const cases: Array<[[number, number], [number, number], number, GridLevel]> = [
    [[0, 70], [-40, 30], 220, 0],
    [[-1.3, 2.1], [-0.4, 0.9], 300, -1],
    [[-1.3, 2.1], [-0.4, 0.9], 420, -1],
  ];
  for (const [xRange, yRange, side, grid] of cases) {
    const b = nyquist(xRange, yRange, side, grid);
    const id = `${JSON.stringify(xRange)} ${JSON.stringify(yRange)} ${side} ${grid}`;
    expect(b.xTicks.length, id).toBeGreaterThanOrEqual(2);
    expect(b.yTicks.length, id).toBeGreaterThanOrEqual(2);
    const gx = gridGaps(b.xTicks, b.xMinor), gy = gridGaps(b.yTicks, b.yMinor);
    for (const g of [...gx, ...gy]) expect(g, id).toBeCloseTo(gx[0], 6);
  }
});
