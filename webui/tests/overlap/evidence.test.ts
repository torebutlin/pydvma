import { describe, it, expect } from 'vitest';
import {
  evidenceShown, correlationCaption, curveCaption, curveKey, peaksCaption, stepBand, finiteExtent, padExtent,
} from '../../src/lib/overlap/evidence';
import type { OverlapEvidence, Regime } from '../../src/lib/overlap/types';
import { makeLine, makeResult } from './helpers';

function ev(over: Partial<OverlapEvidence> = {}): OverlapEvidence {
  return {
    lagsHz: new Float64Array(0), rho: new Float64Array(0), rhoFit: new Float64Array(0),
    wHz: 3.14, hwBins: 12.4,
    curve: { mGrid: new Float64Array(0), med: new Float64Array(0), lo: new Float64Array(0),
      hi: new Float64Array(0), others: {} },
    stat: 0.82, m: 0.9, mLo: 0.6, mHi: 1.4, lowerBound: false,
    f: new Float64Array(0), magDb: new Float64Array(0), peaks: [1, 4, 9], fitFn: new Float64Array(0),
    regime: 'statistical', reason: '', ...over,
  };
}

describe('evidenceShown', () => {
  it('is false only for empty and noise', () => {
    const want: Record<Regime, boolean> = {
      statistical: true, undecided: true, separate: true, 'under-resolved': true, empty: false, noise: false,
    };
    for (const [r, v] of Object.entries(want)) expect(evidenceShown(ev({ regime: r as Regime }))).toBe(v);
  });
});

describe('captions', () => {
  it('correlation, normal and under-resolved', () => {
    expect(correlationCaption(ev(), 0.0098)).toBe('half-width 3.1 Hz = 12 bins, so η 0.0098 (table-corrected)');
    expect(correlationCaption(ev({ regime: 'under-resolved' }), 0.0098))
      .toBe('half-width 3.1 Hz = 12 bins, so η 0.0098 (raw)');
  });
  it('curve, normal and lower bound', () => {
    expect(curveCaption(ev())).toBe('r 0.82, so m 0.90 (0.60–1.4)');
    expect(curveCaption(ev({ lowerBound: true, m: 2.5 })))
      .toBe('r 0.82, so m at least 2.5 (lower bound: r is on the flat part)');
  });
  it('curve with an open upper end', () => {
    expect(curveCaption(ev({ mHi: Infinity }))).toBe('r 0.82, so m 0.90 (0.60 or more)');
  });
  it('peaks, with and without an expected count, and pooled', () => {
    expect(peaksCaption(ev(), 3.4)).toBe('3 peaks counted, 3 expected at this m');
    expect(peaksCaption(ev(), NaN)).toBe('3 peaks counted');
    const p = peaksCaption(ev({ peaks: [] }), 3.4, true);
    expect(p).toContain('per line');
    expect(p).not.toContain('0 peaks');
  });
  it('peaks: one peak is singular', () => {
    expect(peaksCaption(ev({ peaks: [4] }), 1)).toBe('1 peak counted, 1 expected at this m');
  });
  it('pooled peaks: the + clause only when the first line has fitted modes', () => {
    expect(peaksCaption(ev({ fitFn: Float64Array.of(910.5, 954.2) }), 3.4, true))
      .toBe('peaks are counted per line, not on the pooled |Y|; + marks the first line’s fitted modes');
    expect(peaksCaption(ev(), 3.4, true)).toBe('peaks are counted per line, not on the pooled |Y|');
    expect(peaksCaption(ev({ fitFn: Float64Array.of(NaN) }), 3.4, true))
      .toBe('peaks are counted per line, not on the pooled |Y|');
  });
});

describe('captions with NaN', () => {
  it('curve: no m from the variance', () => {
    expect(curveCaption(ev({ m: NaN, mLo: NaN, mHi: NaN }))).toBe('r 0.82: the variance gives no m');
    expect(curveCaption(ev({ m: NaN, mLo: NaN, mHi: NaN, regime: 'under-resolved' })))
      .toBe('r 0.82: the variance gives no m (under-resolved)');
  });
  it('curve: a missing interval is left out', () => {
    expect(curveCaption(ev({ mLo: NaN, mHi: NaN }))).toBe('r 0.82, so m 0.90');
  });
  it('correlation: never prints NaN', () => {
    expect(correlationCaption(ev({ wHz: NaN }), 0.01)).toBe('no half-width found for this band');
    expect(correlationCaption(ev({ hwBins: NaN }), 0.0098)).toBe('half-width 3.1 Hz, so η 0.0098 (table-corrected)');
    expect(correlationCaption(ev(), NaN)).toBe('half-width 3.1 Hz = 12 bins');
  });
});

describe('curveKey', () => {
  it('has one row per spacing, the used one first, each other with its own dash', () => {
    const k = curveKey(['random', 'even']);
    expect(k.map((r) => r.name)).toEqual(['wl', 'random', 'even']);
    expect(k.map((r) => r.used)).toEqual([true, false, false]);
    expect(new Set(k.slice(1).map((r) => r.dash)).size).toBe(2);
  });
  it('names the used spacing whichever two are the others', () => {
    expect(curveKey(['wl', 'even'])[0].name).toBe('random');
  });
});

describe('stepBand', () => {
  const r = makeResult([makeLine(4)]);
  it('moves and clamps at both ends', () => {
    expect(stepBand(r, 1, 1)).toBe(2);
    expect(stepBand(r, 1, -1)).toBe(0);
    expect(stepBand(r, 0, -1)).toBe(0);
    expect(stepBand(r, 3, 1)).toBe(3);
  });
});

describe('extents', () => {
  it('finiteExtent skips non-finite values', () => {
    expect(finiteExtent(Float64Array.of(NaN, 2, -1), [Infinity, 5])).toEqual([-1, 5]);
    expect(finiteExtent(Float64Array.of(NaN))).toBeNull();
  });
  it('padExtent widens, and gives a flat span a width', () => {
    expect(padExtent([0, 10], 0.1)).toEqual([-1, 11]);
    expect(padExtent([2, 2])).toEqual([1, 3]);
  });
});
