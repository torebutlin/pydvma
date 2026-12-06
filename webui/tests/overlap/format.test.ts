import { describe, it, expect } from 'vitest';
import {
  REGIME_NAMES, REGIME_FILL, fmtNum, fmtHz, readoutLine, massReasonText, kindNote, pooledRefusal,
} from '../../src/lib/overlap/format';
import { makeLine, makeResult } from './helpers';

const full = () => makeLine(1, {
  eta: Float64Array.of(0.0098), etaLo: Float64Array.of(0.0081), etaHi: Float64Array.of(0.012),
  m: Float64Array.of(0.9), mLo: Float64Array.of(0.6), mHi: Float64Array.of(1.4),
  n: Float64Array.of(1 / 11), peakCount: Float64Array.of(14),
});

describe('names and fills', () => {
  it('names all six regimes', () => {
    expect(REGIME_NAMES).toEqual({
      statistical: 'statistical', undecided: 'undecided', separate: 'separate peaks',
      'under-resolved': 'under-resolved', empty: 'empty', noise: 'noise',
    });
  });
  it('fills', () => {
    expect(REGIME_FILL.statistical).toBeNull();
    expect(REGIME_FILL['under-resolved']).toEqual({ color: '#8a94a6', opacity: 0.25, hatch: true });
    expect(REGIME_FILL.noise).toEqual({ color: '#e0a030', opacity: 0.22, hatch: false });
  });
});

describe('numbers', () => {
  it('fmtNum', () => {
    expect(fmtNum(0.0098)).toBe('0.0098');
    expect(fmtNum(0.9)).toBe('0.90');
    expect(fmtNum(1 / 0.09)).toBe('11');
    expect(fmtNum(NaN)).toBe('');
    expect(fmtNum(Infinity)).toBe('∞');
    expect(fmtNum(1234)).toBe('1200');
  });
  it('fmtNum prints an exact zero as 0, not 0.0', () => {
    expect(fmtNum(0)).toBe('0');
    expect(fmtNum(-0)).toBe('0');
    expect(fmtNum(0.04)).toBe('0.040');
  });
  it('fmtHz', () => {
    expect(fmtHz(1000)).toBe('1 kHz');
    expect(fmtHz(1259)).toBe('1.26 kHz');
    expect(fmtHz(501.2)).toBe('501 Hz');
  });
});

describe('readoutLine', () => {
  it('matches the documented example', () => {
    const l = full();
    expect(readoutLine(l, makeResult([l]), 0)).toBe(
      '1 kHz band · 891–1122 Hz · statistical · η 0.0098 (0.0081–0.012) · m 0.90 (0.60–1.4)'
      + ' · spacing 11 Hz · 14 peaks / 21 expected');
  });
  it('uses m ≥ for a lower bound', () => {
    const l = full(); l.m = Float64Array.of(30); l.mLowerBound = [true];
    expect(readoutLine(l, makeResult([l]), 0)).toContain(' · m ≥ 30 · ');
  });
  it('drops NaN parts and the expected half on peaks/fit routes', () => {
    const l = makeLine(1);
    expect(readoutLine(l, makeResult([l]), 0)).toBe('1 kHz band · 891–1122 Hz · statistical');
    const p = full(); p.nRoute = ['peaks'];
    const s = readoutLine(p, makeResult([p]), 0);
    expect(s).toContain('14 peaks');
    expect(s).not.toContain('expected');
  });
  it('says peak for one peak and peaks otherwise', () => {
    const one = full(); one.peakCount = Float64Array.of(1); one.nRoute = ['peaks'];
    expect(readoutLine(one, makeResult([one]), 0)).toContain(' · 1 peak');
    expect(readoutLine(one, makeResult([one]), 0)).not.toContain('1 peaks');
    const none = full(); none.peakCount = Float64Array.of(0); none.nRoute = ['peaks'];
    expect(readoutLine(none, makeResult([none]), 0)).toContain(' · 0 peaks');
  });
  it('reads an exact zero lower end as 0', () => {
    const l = full(); l.m = Float64Array.of(0.49); l.mLo = Float64Array.of(0); l.mHi = Float64Array.of(0.97);
    expect(readoutLine(l, makeResult([l]), 0)).toContain(' · m 0.49 (0–0.97) · ');
  });
  it('adds the mass', () => {
    const l = makeLine(1, { M: Float64Array.of(2.5), MLo: Float64Array.of(2.1), MHi: Float64Array.of(3) });
    expect(readoutLine(l, makeResult([l]), 0)).toContain('M 2.5 kg (2.1–3.0)');
  });
});

describe('massReasonText', () => {
  it('kind undecided line', () => {
    const l = makeLine(1, { kindUndecided: true, kindFraction: 0.8512 });
    expect(massReasonText(l, [l])).toBe(
      'kind undecided (Re Y > 0 on 0.85 of bins; a point FRF needs 0.9): read as transfer.'
      + ' Choose Kind: point if it is a drive-point FRF');
  });
  it('pooled form', () => {
    const a = makeLine(1, { kindUndecided: true }); const b = makeLine(1); const c = makeLine(1);
    const p = makeLine(1, { label: 'pooled', kindUndecided: true });
    expect(massReasonText(p, [a, b, c])).toBe(
      'kind undecided in 1 of 3 lines: read as transfer. Choose Kind: point if they are drive-point FRFs');
  });
  it('passes the reason through', () => {
    const l = makeLine(1, { massReason: 'set the TF unit in Calibrate to get a mass' });
    expect(massReasonText(l, [l])).toBe('set the TF unit in Calibrate to get a mass');
  });
});

describe('kindNote', () => {
  it('is empty without flagged lines', () => { expect(kindNote([makeLine(1)])).toBe(''); });
  it('writes one sentence per flagged line', () => {
    const a = makeLine(1, { label: 'x', kindUndecided: true, kindFraction: 0.7 });
    expect(kindNote([a, makeLine(1)])).toBe(
      'x: Re Y > 0 on 0.70 of bins, between transfer and point (point needs 0.9).'
      + ' Read as transfer; choose point if it is a drive-point FRF.');
  });
});

describe('pooledRefusal', () => {
  it('one line', () => { expect(pooledRefusal([makeLine(1)], '')).toBe('pooled needs two or more lines'); });
  it('mixed kinds', () => {
    const a = makeLine(1, { label: 'a', kind: 'point' });
    const b = makeLine(1, { label: 'b', kind: 'transfer' });
    const c = makeLine(1, { label: 'c', kind: 'point' });
    expect(pooledRefusal([a, b, c], '')).toBe(
      "pooled needs lines of one kind: 'a', 'c' are point, 'b' are transfer");
  });
  it('refused text and ok', () => {
    const a = makeLine(1); const b = makeLine(1);
    expect(pooledRefusal([a, b], 'pooled needs one frequency axis: x differs')).toBe(
      'pooled needs one frequency axis: x differs');
    expect(pooledRefusal([a, b], '')).toBe('');
  });
});
