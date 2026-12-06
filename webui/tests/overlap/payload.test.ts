import { expect, test } from 'vitest';
import {
  DEFAULT_OVERLAP_SETTINGS, alphaFor, alphaMin, fitColumnFor, isUniformAxis, oneFrameTf, overlapPayload,
  type OverlapLineInput,
} from '../../src/lib/overlap/payload';

const f64 = (a: number[]) => Float64Array.from(a);

function line(over: Partial<OverlapLineInput> = {}): OverlapLineInput {
  return {
    setId: 1, ch: 1, label: 'set · ch_1/ch_0', color: '#123456',
    freq: f64([0, 1, 2]), tf: f64([1, 0, 2, 0, 3, 0]),
    coherence: null, unit: null, time: null, fitColumn: null,
    ...over,
  };
}

test('DEFAULT_OVERLAP_SETTINGS are the documented defaults', () => {
  expect(DEFAULT_OVERLAP_SETTINGS).toEqual({
    mode: 'each', kind: 'auto', measuredAs: 'auto', bands: 'third-octave',
    spacing: 'wl', alpha: 3, fMin: null, fMax: null, bandDecay: false,
  });
});

test('isUniformAxis: uniform, BLA-like gaps, one bin', () => {
  expect(isUniformAxis([0, 0.5, 1, 1.5, 2])).toBe(true);
  expect(isUniformAxis(f64([10, 20, 30]))).toBe(true);
  // A BLA estimate keeps only its excited bins: the gaps differ.
  expect(isUniformAxis([100, 110, 130, 140])).toBe(false);
  expect(isUniformAxis([5])).toBe(false);
  expect(isUniformAxis([])).toBe(false);
  expect(isUniformAxis([2, 1, 0])).toBe(false);          // step must be > 0
  expect(isUniformAxis([0, 1, NaN, 3])).toBe(false);
});

test('oneFrameTf: none, within 1, within 10, across 1', () => {
  expect(oneFrameTf({ averaging: 'none', nFrames: 10 })).toBe(true);
  expect(oneFrameTf({ averaging: 'within', nFrames: 1 })).toBe(true);
  expect(oneFrameTf({ averaging: 'within', nFrames: 10 })).toBe(false);
  expect(oneFrameTf({ averaging: 'across', nFrames: 1 })).toBe(false);
});

test('fitColumnFor follows the column order of fitColumnLabels', () => {
  const targets = [
    { setId: 10, chIn: 0, nCols: 2, chans: [2] },
    { setId: 20, chIn: 0, nCols: 2, chans: null },
  ];
  expect(fitColumnFor(targets, 10, 2)).toBe(0);
  expect(fitColumnFor(targets, 20, 1)).toBe(1);
  expect(fitColumnFor(targets, 20, 2)).toBe(2);
  expect(fitColumnFor(targets, 10, 1)).toBeNull();       // not a fitted channel of set A
  expect(fitColumnFor(targets, 30, 1)).toBeNull();       // a set the model does not span
  expect(fitColumnFor([], 10, 2)).toBeNull();
});

test('fitColumnFor maps an orphan target column by column', () => {
  expect(fitColumnFor([{ setId: 5, chIn: null, nCols: 3, chans: null }], 5, 0)).toBe(0);
  expect(fitColumnFor([{ setId: 5, chIn: null, nCols: 3, chans: null }], 5, 2)).toBe(2);
});

test('overlapPayload omits every unset optional key and keeps typed arrays', () => {
  const p = overlapPayload([line()], DEFAULT_OVERLAP_SETTINGS, 'acc', null);
  expect(p).toEqual({
    lines: [{ label: 'set · ch_1/ch_0', freq_axis: f64([0, 1, 2]), tf: f64([1, 0, 2, 0, 3, 0]) }],
    measurement_type: 'auto', fallback_type: 'acc', frf_kind: 'auto',
    bands: 'third-octave', spacing: 'wl', alpha: 3, band_decay: false, pooled: false,
  });
  const ln = (p.lines as Record<string, unknown>[])[0];
  for (const k of ['coherence', 'unit', 'time', 'fit_column']) expect(k in ln).toBe(false);
  for (const k of ['fit', 'f_min', 'f_max']) expect(k in p).toBe(false);
  expect(ln.freq_axis).toBeInstanceOf(Float64Array);
  expect(ln.tf).toBeInstanceOf(Float64Array);
});

test('overlapPayload maps every setting and carries the optional line keys', () => {
  const force = f64([0, 1, 0, 0]);
  const response = f64([0, 0.5, 0.2, 0.1]);
  const p = overlapPayload(
    [line({ coherence: f64([1, 0.9, 0.8]), unit: '(m/s²)/N', time: { fs: 4, force, response }, fitColumn: 0 })],
    { mode: 'pooled', kind: 'point', measuredAs: 'vel', bands: 'octave', spacing: 'even',
      alpha: 2.5, fMin: 10, fMax: 1000, bandDecay: true },
    'dsp', { shape: [1, 6], data: f64([80, 0.02, 1, 0, 0, 0]), complex: false });
  expect(p.pooled).toBe(true);
  expect(p.frf_kind).toBe('point');
  expect(p.measurement_type).toBe('vel');
  expect(p.fallback_type).toBe('dsp');
  expect(p.bands).toBe('octave');
  expect(p.spacing).toBe('even');
  expect(p.alpha).toBe(2.5);
  expect(p.band_decay).toBe(true);
  expect(p.f_min).toBe(10);
  expect(p.f_max).toBe(1000);
  const ln = (p.lines as Record<string, unknown>[])[0];
  expect(ln.coherence).toBeInstanceOf(Float64Array);
  expect(ln.unit).toBe('(m/s²)/N');
  expect(ln.fit_column).toBe(0);
  const t = ln.time as Record<string, unknown>;
  expect(t.fs).toBe(4);
  expect(t.force).toBeInstanceOf(Float64Array);
  expect(t.response).toBeInstanceOf(Float64Array);
  const M = (p.fit as { M: { shape: number[]; data: unknown } }).M;
  expect(M.shape).toEqual([1, 6]);
  expect(M.data).toBeInstanceOf(Float64Array);
});

test('overlapPayload sends a band range only when both ends are set', () => {
  const one = overlapPayload([line()], { ...DEFAULT_OVERLAP_SETTINGS, fMin: 10 }, 'acc', null);
  expect('f_min' in one || 'f_max' in one).toBe(false);
  const inf = overlapPayload([line()], { ...DEFAULT_OVERLAP_SETTINGS, fMin: 10, fMax: Infinity }, 'acc', null);
  expect('f_min' in inf || 'f_max' in inf).toBe(false);
});

test('overlapPayload sends the fit only when a line has a column of it', () => {
  const M = { shape: [1, 6], data: [80, 0.02, 1, 0, 0, 0], complex: false };
  const none = overlapPayload([line()], DEFAULT_OVERLAP_SETTINGS, 'acc', M);
  expect('fit' in none).toBe(false);
  const some = overlapPayload([line({ fitColumn: 0 })], DEFAULT_OVERLAP_SETTINGS, 'acc', M);
  // A number-array matrix still crosses as a typed array.
  expect((some.fit as { M: { data: unknown } }).M.data).toBeInstanceOf(Float64Array);
});

test('alphaFor keeps a valid alpha and resets an invalid one to 3', () => {
  expect(alphaMin('random')).toBe(0.01);
  expect(alphaMin('wl')).toBe(1.01);
  expect(alphaFor('random', 0.5)).toBe(0.5);
  expect(alphaFor('wl', 0.5)).toBe(3);
  expect(alphaFor('even', 1)).toBe(3);
  expect(alphaFor('even', 1.5)).toBe(1.5);
  expect(alphaFor('wl', NaN)).toBe(3);
});
