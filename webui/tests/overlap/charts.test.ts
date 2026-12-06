import { describe, it, expect } from 'vitest';
import {
  bandAt, bandSpans, chartSeries, chartXDomain, chartYDomain, logScale, pointOpacity, POOLED_INK,
  type ChartPoint,
} from '../../src/lib/overlap/charts';
import { makeInputs, makeLine, makeResult } from './helpers';

const one = (v: number) => Float64Array.of(v);
const headline = (pts: ChartPoint[]) => pts.filter((p) => p.marker === 'dot' && !p.faded);

describe('bandAt', () => {
  const r = makeResult([makeLine(2)]);
  r.fLo = Float64Array.of(100, 200);
  r.fHi = Float64Array.of(200, 400);
  it('takes fLo in and leaves fHi out', () => {
    expect(bandAt(r, 100)).toBe(0);
    expect(bandAt(r, 199.99)).toBe(0);
    expect(bandAt(r, 200)).toBe(1);
    expect(bandAt(r, 399.99)).toBe(1);
    expect(bandAt(r, 400)).toBeNull();
    expect(bandAt(r, 99.9)).toBeNull();
    expect(bandAt(r, NaN)).toBeNull();
  });
});

describe('bandSpans', () => {
  const a = makeLine(2, { label: 'a', regime: ['statistical', 'separate'] });
  const b = makeLine(2, { label: 'b', regime: ['noise', 'empty'] });
  const p = makeLine(2, { label: 'pooled', regime: ['undecided', 'under-resolved'] });
  const r = makeResult([a, b], p);
  it("takes the focus line's regimes", () => {
    expect(bandSpans(r, 1)).toEqual([
      { x0: r.fLo[0], x1: r.fHi[0], regime: 'noise', band: 0 },
      { x0: r.fLo[1], x1: r.fHi[1], regime: 'empty', band: 1 },
    ]);
    expect(bandSpans(r, 0).map((s) => s.regime)).toEqual(['statistical', 'separate']);
  });
  it("takes the pooled line's for 'pooled'", () => {
    expect(bandSpans(r, 'pooled').map((s) => s.regime)).toEqual(['undecided', 'under-resolved']);
  });
  it('falls back to line 0 when the focus line does not exist', () => {
    const unpooled = makeResult([a, b]);
    expect(bandSpans(unpooled, 'pooled').map((s) => s.regime)).toEqual(['statistical', 'separate']);
    expect(bandSpans(unpooled, 5).map((s) => s.regime)).toEqual(['statistical', 'separate']);
  });
});

describe('m series', () => {
  it('a lower-bound band gives openUp', () => {
    const l = makeLine(1, {
      m: one(1.2), mLo: one(0.8), mHi: one(Infinity), mLowerBound: [true],
      eta: one(0.01), etaLo: one(0.008), etaHi: one(0.012),
    });
    const r = makeResult([l]);
    const s = chartSeries('m', r, makeInputs([l], ['#dc2626']), 'eta');
    const [h] = headline(s.points);
    expect(h).toMatchObject({ x: 1000, y: 1.2, lo: 0.8, openUp: true, openDown: false,
      color: '#dc2626', band: 0, line: 0 });
    expect(s.refLines).toEqual([1]);
    expect(s.yLabel).toBe('m');
  });
  it('a lower bound flag alone also opens the top', () => {
    const l = makeLine(1, { m: one(1.2), mLo: one(0.8), mHi: one(3), mLowerBound: [true] });
    const s = chartSeries('m', makeResult([l]), makeInputs([l]), 'eta');
    expect(headline(s.points)[0].openUp).toBe(true);
  });
  it('a rule-6 noise band with a finite m_var gives one faded dot and no headline dot', () => {
    const l = makeLine(1, {
      regime: ['noise'], mRoute: [''], nRoute: [''],
      mVar: one(3.5), mVarLo: one(2), mVarHi: one(6), nVar: one(0.2),
    });
    const s = chartSeries('m', makeResult([l]), makeInputs([l]), 'eta');
    expect(s.points).toHaveLength(1);
    expect(s.points[0]).toMatchObject({ marker: 'dot', faded: true, y: 3.5 });
    expect(headline(s.points)).toHaveLength(0);
  });
  it("a 'separate' band gives a solid ×", () => {
    const l = makeLine(1, {
      regime: ['separate'], mRoute: ['peaks'], nRoute: ['peaks'],
      eta: one(0.02), etaLo: one(0.015), etaHi: one(0.025),
      nPeaks: one(0.01), peakCount: one(2), m: one(0.2), mLo: one(0.1), mHi: one(0.3),
    });
    const s = chartSeries('m', makeResult([l]), makeInputs([l]), 'eta');
    const xs = s.points.filter((p) => p.marker === 'x');
    expect(xs).toHaveLength(1);
    expect(xs[0].faded).toBe(false);
    expect(xs[0].y).toBeCloseTo(0.01 * 0.02 * 1000, 12);
  });
  it('fades the × and draws m_var faded where the route is not theirs', () => {
    const l = makeLine(1, {
      regime: ['separate'], mRoute: ['fit'], nRoute: ['fit'],
      eta: one(0.02), nPeaks: one(0.01), nFit: one(0.02), m: one(0.4), mVar: one(0.3),
      mReim: one(0.35),
    });
    const s = chartSeries('m', makeResult([l]), makeInputs([l]), 'eta');
    const by = (m: string, faded: boolean) => s.points.filter((p) => p.marker === m && p.faded === faded);
    expect(by('x', true)).toHaveLength(1);
    expect(by('dot', true).map((p) => p.y)).toEqual([0.3]);
    expect(by('dot', false).map((p) => p.y)).toEqual([0.4]);
    expect(by('o', false).map((p) => p.y)).toEqual([0.35]);
    expect(by('+', false)[0].y).toBeCloseTo(0.02 * 0.02 * 1000, 12);
  });
  it('does not repeat m_var when the variance route set m', () => {
    const l = makeLine(1, { m: one(1), mVar: one(1), mRoute: ['variance'] });
    const s = chartSeries('m', makeResult([l]), makeInputs([l]), 'eta');
    expect(s.points.filter((p) => p.marker === 'dot')).toHaveLength(1);
  });
});

describe('spacing series', () => {
  it('plots 1/n with the interval ends swapped', () => {
    const l = makeLine(1, { n: one(0.1), nLo: one(0.05), nHi: one(0.2) });
    const s = chartSeries('spacing', makeResult([l]), makeInputs([l]), 'eta');
    expect(headline(s.points)[0]).toMatchObject({ y: 10, lo: 5, hi: 20, openUp: false, openDown: false });
    expect(s.yLabel).toBe('spacing 1/n (Hz)');
  });
  it('opens the bottom when n_hi is infinite', () => {
    const l = makeLine(1, { n: one(0.1), nLo: one(0.05), nHi: one(Infinity) });
    const s = chartSeries('spacing', makeResult([l]), makeInputs([l]), 'eta');
    expect(headline(s.points)[0]).toMatchObject({ y: 10, hi: 20, openDown: true, openUp: false });
  });
  it('uses the same markers as m', () => {
    const l = makeLine(1, {
      n: one(0.1), nRoute: ['peaks'], nPeaks: one(0.1), nVar: one(0.08), nReim: one(0.125), nFit: one(0.2),
    });
    const s = chartSeries('spacing', makeResult([l]), makeInputs([l]), 'eta');
    const got = s.points.map((p) => [p.marker, p.faded, p.y]);
    expect(got).toContainEqual(['dot', false, 10]);
    expect(got).toContainEqual(['dot', true, 12.5]);
    expect(got).toContainEqual(['o', false, 8]);
    expect(got).toContainEqual(['x', false, 10]);
    expect(got).toContainEqual(['+', false, 5]);
  });
});

describe('eta series', () => {
  const l = makeLine(1, {
    eta: one(0.01), etaLo: one(0.008), etaHi: one(0.0125),
    etaDecay: one(0.02), etaDecayTrusted: [false], etaFit: one(0.011),
  });
  const r = makeResult([l]);
  it('plots η with its interval, decay faded when not trusted, fits as +', () => {
    const s = chartSeries('eta', r, makeInputs([l]), 'eta');
    expect(s.yLabel).toBe('η');
    expect(headline(s.points)[0]).toMatchObject({ y: 0.01, lo: 0.008, hi: 0.0125 });
    expect(s.points.find((p) => p.marker === 'o')).toMatchObject({ y: 0.02, faded: true });
    expect(s.points.find((p) => p.marker === '+')).toMatchObject({ y: 0.011, faded: false });
  });
  it("'Q' plots 1/η with the ends swapped", () => {
    const s = chartSeries('eta', r, makeInputs([l]), 'Q');
    expect(s.yLabel).toBe('Q');
    const h = headline(s.points)[0];
    expect(h.y).toBeCloseTo(100, 9);
    expect(h.lo).toBeCloseTo(80, 9);
    expect(h.hi).toBeCloseTo(125, 9);
    expect(s.points.find((p) => p.marker === 'o')!.y).toBeCloseTo(50, 9);
  });
  it("'T60' plots 2.2/(fc·η) s with the ends swapped", () => {
    const s = chartSeries('eta', r, makeInputs([l]), 'T60');
    expect(s.yLabel).toBe('T60 (s)');
    const h = headline(s.points)[0];
    expect(h.y).toBeCloseTo(2.2 / (1000 * 0.01), 12);
    expect(h.lo).toBeCloseTo(2.2 / (1000 * 0.0125), 12);
    expect(h.hi).toBeCloseTo(2.2 / (1000 * 0.008), 12);
  });
});

describe('mass series', () => {
  it('with no finite M gives a note with each line\'s reason', () => {
    const a = makeLine(2, { label: 'a', massReason: 'not a point FRF' });
    const b = makeLine(2, { label: 'b', kind: 'point', massReason: 'set the TF unit in Calibrate to get a mass' });
    const c = makeLine(2, { label: 'c', kindUndecided: true, kindFraction: 0.8, massReason: "frf_kind='point'" });
    const r = makeResult([a, b, c]);
    const s = chartSeries('mass', r, makeInputs([a, b, c]), 'eta');
    expect(s.points).toEqual([]);
    expect(s.note.split('\n')).toEqual([
      'a: not a point FRF',
      'b: set the TF unit in Calibrate to get a mass',
      'c: kind undecided (Re Y > 0 on 0.80 of bins; a point FRF needs 0.9): read as transfer.'
        + ' Choose Kind: point if it is a drive-point FRF',
    ]);
    expect(s.yLabel).toBe('M (kg)');
  });
  it('draws M with its interval for each line that has one', () => {
    const a = makeLine(2, { label: 'a', massReason: 'not a point FRF' });
    const b = makeLine(2, { label: 'b', M: Float64Array.of(2, NaN), MLo: Float64Array.of(1.5, NaN),
      MHi: Float64Array.of(2.8, NaN) });
    const s = chartSeries('mass', makeResult([a, b]), makeInputs([a, b], ['#111111', '#222222']), 'eta');
    expect(s.note).toBe('');
    expect(s.points).toEqual([expect.objectContaining({
      x: 1000, y: 2, lo: 1.5, hi: 2.8, marker: 'dot', color: '#222222', faded: false, line: 1, band: 0,
    })]);
  });
});

describe('pooled rendering', () => {
  const a = makeLine(1, { label: 'a', eta: one(0.01), curveF: Float64Array.of(1, 2), curveDb: Float64Array.of(0, 1),
    yDirDb: one(-20) });
  const b = makeLine(1, { label: 'b', eta: one(0.02), curveF: Float64Array.of(1, 2), curveDb: Float64Array.of(3, 4),
    yDirDb: one(-22) });
  const p = makeLine(1, { label: 'pooled', eta: one(0.015), etaLo: one(0.012), etaHi: one(0.018),
    etaFit: one(0.014), yDirDb: one(-21) });
  const inputs = makeInputs([a, b], ['#aa0000', '#00aa00']);
  it('draws the pooled line in ink and the lines faded behind it', () => {
    const s = chartSeries('eta', makeResult([a, b], p), inputs, 'eta');
    const lines = s.points.filter((q) => q.line !== 'pooled');
    const pooled = s.points.filter((q) => q.line === 'pooled');
    expect(lines.map((q) => [q.color, q.faded, q.y])).toEqual([['#aa0000', true, 0.01], ['#00aa00', true, 0.02]]);
    expect(pooled.every((q) => q.color === POOLED_INK)).toBe(true);
    expect(pooled.map((q) => q.marker).sort()).toEqual(['+', 'dot']);
    expect(s.points.indexOf(pooled[0])).toBeGreaterThan(s.points.indexOf(lines[1]));
  });
  it('draws the lines behind at 0.25, a faded route at 0.3, the rest at 1', () => {
    const l = makeLine(1, { label: 'a', eta: one(0.01), etaDecay: one(0.02), etaDecayTrusted: [false] });
    const each = makeResult([l, b]);
    const decay = chartSeries('eta', each, inputs, 'eta').points.find((q) => q.marker === 'o')!;
    expect(pointOpacity(decay, each)).toBe(0.3);
    const pooledR = makeResult([a, b], p);
    const s = chartSeries('eta', pooledR, inputs, 'eta');
    expect(s.points.filter((q) => q.line !== 'pooled').map((q) => pointOpacity(q, pooledR))).toEqual([0.25, 0.25]);
    expect(s.points.filter((q) => q.line === 'pooled').map((q) => pointOpacity(q, pooledR))).toEqual([1, 1]);
  });
  it('mobility: line curves faint, only the pooled direct field', () => {
    const s = chartSeries('mobility', makeResult([a, b], p), inputs, 'eta');
    expect(s.curves.map((c) => [c.color, c.opacity])).toEqual([['#aa0000', 0.25], ['#00aa00', 0.25]]);
    expect(s.segments).toEqual([{ x0: 890.9, x1: 1122.46, y: -21, color: POOLED_INK }]);
    expect(s.yLabel).toBe('|Y| (dB)');
  });
  it('mobility in each mode: curves at 0.7 and each line\'s direct field', () => {
    const s = chartSeries('mobility', makeResult([a, b]), inputs, 'eta');
    expect(s.curves.map((c) => [c.color, c.opacity])).toEqual([['#aa0000', 0.7], ['#00aa00', 0.7]]);
    expect(s.segments.map((g) => [g.color, g.y])).toEqual([['#aa0000', -20], ['#00aa00', -22]]);
    expect(s.points).toEqual([]);
  });
});

describe('scales and domains', () => {
  it('logScale maps the domain ends to 0 and length', () => {
    const f = logScale([10, 1000], 300);
    expect(f(10)).toBeCloseTo(0, 12);
    expect(f(1000)).toBeCloseTo(300, 12);
    expect(f(100)).toBeCloseTo(150, 12);
  });
  it('chartXDomain is the band range, or the zoom', () => {
    const r = makeResult([makeLine(3)]);
    expect(chartXDomain(r, null)).toEqual([890.9, 1122.46 * 3]);
    expect(chartXDomain(r, [1000, 2000])).toEqual([1000, 2000]);
  });
  it('chartYDomain covers the visible points, ignores open ends, and pads on a log axis', () => {
    const l = makeLine(2, { m: Float64Array.of(0.1, 100), mLo: Float64Array.of(0.05, 50),
      mHi: Float64Array.of(Infinity, 200), mLowerBound: [true, false] });
    const r = makeResult([l]);
    const s = chartSeries('m', r, makeInputs([l]), 'eta');
    const [lo, hi] = chartYDomain(s, true, [800, 1200]);   // band 0 only
    expect(lo).toBeLessThan(0.05);
    expect(hi).toBeGreaterThan(1);                            // the m = 1 line
    expect(hi).toBeLessThan(10);
    const [lo2, hi2] = chartYDomain(s, true, chartXDomain(r, null));
    expect(lo2).toBeLessThan(0.05);
    expect(hi2).toBeGreaterThan(200);
  });
});
