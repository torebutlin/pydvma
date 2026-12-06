import { expect, test } from 'vitest';
import { createOverlapStore } from '../../src/lib/stores/overlap';
import { DEFAULT_OVERLAP_SETTINGS, type OverlapInputs } from '../../src/lib/overlap/payload';
import type { OverlapResult } from '../../src/lib/overlap/types';

const inputs: OverlapInputs = { lines: [], leftOut: [], fallbackType: 'acc', fitMatrix: null };
function result(nBands: number, nLines: number, pooled: boolean, fc?: number[]): OverlapResult {
  const line = { label: 'x' } as never;
  return {
    fc: fc ? Float64Array.from(fc) : new Float64Array(nBands),
    fLo: new Float64Array(nBands), fHi: new Float64Array(nBands),
    bands: 'third-octave', settings: {}, lines: Array.from({ length: nLines }, () => line),
    pooled: pooled ? line : null, pooledRefused: '', timeRecord: [],
  };
}

test('starts with the defaults', () => {
  const s = createOverlapStore().get();
  expect(s.settings).toEqual(DEFAULT_OVERLAP_SETTINGS);
  expect(s.result).toBeNull();
  expect(s.focus).toBe(0);
  expect(s.etaMode).toBe('eta');
});

test('setSettings merges a partial', () => {
  const st = createOverlapStore();
  st.setSettings({ alpha: 5 });
  st.setSettings({ mode: 'pooled' });
  expect(st.get().settings).toEqual({ ...DEFAULT_OVERLAP_SETTINGS, alpha: 5, mode: 'pooled' });
});

test('setResult keeps a selection that still exists and clears the error', () => {
  const st = createOverlapStore();
  st.setError('boom');
  st.setResult(result(5, 2, false), inputs, DEFAULT_OVERLAP_SETTINGS);
  st.select({ band: 3, line: 1 });
  st.setResult(result(5, 2, false), inputs, DEFAULT_OVERLAP_SETTINGS);
  expect(st.get().selected).toEqual({ band: 3, line: 1 });
  expect(st.get().error).toBe('');
});

test('setResult clears a selection on a band or line that no longer exists', () => {
  const st = createOverlapStore();
  st.setResult(result(5, 2, false), inputs, DEFAULT_OVERLAP_SETTINGS);
  st.select({ band: 4, line: 1 });
  st.setResult(result(4, 2, false), inputs, DEFAULT_OVERLAP_SETTINGS);
  expect(st.get().selected).toBeNull();
  st.select({ band: 1, line: 1 });
  st.setResult(result(4, 1, false), inputs, DEFAULT_OVERLAP_SETTINGS);
  expect(st.get().selected).toBeNull();
});

test("'pooled' selection and focus are kept only while the result has a pooled line", () => {
  const st = createOverlapStore();
  st.setResult(result(3, 2, true), inputs, DEFAULT_OVERLAP_SETTINGS);
  st.select({ band: 1, line: 'pooled' });
  st.setFocus('pooled');
  st.setResult(result(3, 2, true), inputs, DEFAULT_OVERLAP_SETTINGS);
  expect(st.get().selected).toEqual({ band: 1, line: 'pooled' });
  expect(st.get().focus).toBe('pooled');
  st.setResult(result(3, 2, false), inputs, DEFAULT_OVERLAP_SETTINGS);
  expect(st.get().selected).toBeNull();
  expect(st.get().focus).toBe(0);
});

test('a focus on a line that vanished falls back to line 0', () => {
  const st = createOverlapStore();
  st.setFocus(3);
  st.setResult(result(3, 2, false), inputs, DEFAULT_OVERLAP_SETTINGS);
  expect(st.get().focus).toBe(0);
});

test('the result keeps its own copy of the settings it came from', () => {
  const st = createOverlapStore();
  const s = { ...DEFAULT_OVERLAP_SETTINGS };
  st.setResult(result(3, 1, false), inputs, s);
  s.alpha = 9;
  expect(st.get().resultSettings!.alpha).toBe(3);
});

test('setError clears info and setInfo clears error', () => {
  const st = createOverlapStore();
  st.setInfo('i'); st.setError('e');
  expect(st.get().info).toBe('');
  expect(st.get().error).toBe('e');
  st.setInfo('i2');
  expect(st.get().error).toBe('');
  expect(st.get().info).toBe('i2');
});

test('select clears the evidence and its error when the band or line changes, keeps them otherwise', () => {
  const st = createOverlapStore();
  st.select({ band: 1, line: 0 });
  st.setEvidence({ m: 1 } as never); st.setEvidenceError('x');
  st.select({ band: 1, line: 0 });
  expect(st.get().evidence).not.toBeNull();
  expect(st.get().evidenceError).toBe('x');
  st.select({ band: 2, line: 0 });
  expect(st.get().evidence).toBeNull();
  expect(st.get().evidenceError).toBe('');
  st.setEvidence({ m: 1 } as never);
  st.select({ band: 2, line: 1 });
  expect(st.get().evidence).toBeNull();
});

test('setResult drops the evidence when its view is closed, keeps it while open', () => {
  const st = createOverlapStore();
  st.setResult(result(5, 2, false), inputs, DEFAULT_OVERLAP_SETTINGS);
  st.select({ band: 2, line: 0 });
  st.setEvidence({ regime: 'statistical' } as never);
  st.openEvidence(true);
  st.setResult(result(5, 2, false), inputs, DEFAULT_OVERLAP_SETTINGS);
  expect(st.get().evidence).not.toBeNull();
  st.openEvidence(false);
  st.setResult(result(5, 2, false), inputs, DEFAULT_OVERLAP_SETTINGS);   // recompute while closed
  expect(st.get().selected).toEqual({ band: 2, line: 0 });
  expect(st.get().evidence).toBeNull();                                  // reopening reloads it
});

test('a kept selection is cleared when the bands change, and kept while they are the same', () => {
  const st = createOverlapStore();
  const octave = [500, 1000, 2000];
  st.setResult(result(3, 1, false, octave), inputs, DEFAULT_OVERLAP_SETTINGS);
  st.select({ band: 1, line: 0 });
  st.setResult(result(3, 1, false, [...octave]), inputs, DEFAULT_OVERLAP_SETTINGS);
  expect(st.get().selected).toEqual({ band: 1, line: 0 });
  // Third octaves over another range: the same count of bands, other centres.
  st.setResult(result(3, 1, false, [800, 1000, 1250]), inputs, DEFAULT_OVERLAP_SETTINGS);
  expect(st.get().selected).toBeNull();
  // A different count of bands, the first ones the same.
  st.select({ band: 1, line: 0 });
  st.setResult(result(4, 1, false, [800, 1000, 1250, 1600]), inputs, DEFAULT_OVERLAP_SETTINGS);
  expect(st.get().selected).toBeNull();
});

test('a cleared selection takes its evidence with it, even with the view open', () => {
  const st = createOverlapStore();
  st.setResult(result(3, 1, false, [500, 1000, 2000]), inputs, DEFAULT_OVERLAP_SETTINGS);
  st.select({ band: 1, line: 0 });
  st.openEvidence(true);
  st.setEvidence({ m: 1 } as never);
  st.setResult(result(3, 1, false, [800, 1000, 1250]), inputs, DEFAULT_OVERLAP_SETTINGS);
  expect(st.get().evidence).toBeNull();
});

test('a result that first brings a pooled line moves the focus to it, with a kept selection', () => {
  const st = createOverlapStore();
  st.setResult(result(3, 2, false), inputs, DEFAULT_OVERLAP_SETTINGS);
  st.select({ band: 1, line: 1 });
  st.setFocus(1);
  st.openEvidence(true);
  st.setEvidence({ m: 1 } as never);
  st.setResult(result(3, 2, true), inputs, DEFAULT_OVERLAP_SETTINGS);
  expect(st.get().focus).toBe('pooled');
  expect(st.get().selected).toEqual({ band: 1, line: 'pooled' });
  expect(st.get().evidence).toBeNull();          // line 1's evidence, not the pooled line's
});

test('a later pooled result keeps the focus and selection the user chose', () => {
  const st = createOverlapStore();
  st.setResult(result(3, 2, true), inputs, DEFAULT_OVERLAP_SETTINGS);
  expect(st.get().focus).toBe('pooled');         // the first result already brings one
  st.setFocus(0);
  st.select({ band: 2, line: 0 });
  st.setResult(result(3, 2, true), inputs, DEFAULT_OVERLAP_SETTINGS);
  expect(st.get().focus).toBe(0);
  expect(st.get().selected).toEqual({ band: 2, line: 0 });
});

test('the pooled focus rule fires again after a result without a pooled line', () => {
  const st = createOverlapStore();
  st.setResult(result(3, 2, true), inputs, DEFAULT_OVERLAP_SETTINGS);
  st.setResult(result(3, 2, false), inputs, DEFAULT_OVERLAP_SETTINGS);
  st.setFocus(1);
  st.setResult(result(3, 2, true), inputs, DEFAULT_OVERLAP_SETTINGS);
  expect(st.get().focus).toBe('pooled');
});
