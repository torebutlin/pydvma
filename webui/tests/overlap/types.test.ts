import { describe, it, expect } from 'vitest';
import { decodeOverlapResult, decodeEvidence, scalar } from '../../src/lib/overlap/types';

const arr = (data: number[], f64 = true) => ({
  shape: [data.length], data: f64 ? Float64Array.from(data) : data, complex: false,
});

function rawLine(withCurve: boolean) {
  const o: Record<string, unknown> = {
    label: 'a', kind: 'point', kind_fraction: 0.95, kind_undecided: false,
    polarity_flipped: true, measurement_type: 'acc', suggested_type: null,
    regime: ['statistical', 'noise'], reason: ['r1', 'r2'],
    m_route: ['variance', ''], n_route: ['peaks', ''],
    m_lower_bound: arr([1, 0]), eta_decay_trusted: arr([0, 1], false),
    mass_reason: '', alpha_fit: null, alpha_fit_lo: 0.5, alpha_fit_hi: 'inf', alpha_fit_modes: 3,
  };
  for (const k of ['n_bins', 'hw_bins', 'eta', 'eta_lo', 'eta_hi', 'eta_decay', 'm', 'm_lo',
    'm_var', 'm_var_lo', 'm_var_hi', 'm_reim', 'm_reim_lo', 'm_reim_hi', 'n', 'n_lo', 'n_hi',
    'n_var', 'n_reim', 'n_peaks', 'peak_count', 'n_fit', 'eta_fit', 'fit_count', 'M', 'M_lo',
    'M_hi', 'snr_db', 'y_dir_db']) o[k] = arr([1, NaN]);
  o.m_hi = arr([Infinity, NaN]);
  if (withCurve) { o.curve_f = arr([10, 20, 30]); o.curve_db = arr([-1, -2, -3]); }
  return o;
}

describe('scalar', () => {
  it('decodes the wire forms', () => {
    expect(scalar('inf')).toBe(Infinity);
    expect(scalar('-inf')).toBe(-Infinity);
    expect(scalar(null)).toBeNaN();
    expect(scalar(undefined)).toBeNaN();
    expect(scalar(2.5)).toBe(2.5);
  });
});

describe('decodeOverlapResult', () => {
  const raw = {
    fc: arr([1000, 1259]), f_lo: arr([891, 1122]), f_hi: arr([1122, 1413]),
    bands: 'third-octave', settings: { spacing: 'wl', estimator_version: 4 },
    lines: [rawLine(true)], pooled: rawLine(false), pooled_refused: '',
    time_record: [true],
  };

  it('decodes fields to their types', () => {
    const r = decodeOverlapResult(raw);
    expect(r.fc).toBeInstanceOf(Float64Array);
    expect(Array.from(r.fHi)).toEqual([1122, 1413]);
    expect(r.bands).toBe('third-octave');
    expect(r.settings.spacing).toBe('wl');
    expect(r.timeRecord).toEqual([true]);
    const l = r.lines[0];
    expect(l.label).toBe('a');
    expect(l.kind).toBe('point');
    expect(l.kindFraction).toBe(0.95);
    expect(l.polarityFlipped).toBe(true);
    expect(l.suggestedType).toBeNull();
    expect(l.regime).toEqual(['statistical', 'noise']);
    expect(l.mLowerBound).toEqual([true, false]);
    expect(l.etaDecayTrusted).toEqual([false, true]);
    expect(l.mHi[0]).toBe(Infinity);
    expect(l.mHi[1]).toBeNaN();
    expect(l.eta).toBeInstanceOf(Float64Array);
    expect(l.alphaFit).toBeNaN();
    expect(l.alphaFitHi).toBe(Infinity);
    expect(l.alphaFitModes).toBe(3);
    expect(Array.from(l.curveF)).toEqual([10, 20, 30]);
    expect(Array.from(l.curveDb)).toEqual([-1, -2, -3]);
  });

  it('gives the pooled line an empty curve and reads a Map', () => {
    const r = decodeOverlapResult(raw);
    expect(r.pooled!.curveF.length).toBe(0);
    const asMap = (o: unknown): unknown => o instanceof Map ? o
      : (o && typeof o === 'object' && !(o instanceof Float64Array) && !Array.isArray(o))
        ? new Map(Object.entries(o as object).map(([k, v]) => [k, asMap(v)]))
        : Array.isArray(o) ? o.map(asMap) : o;
    const r2 = decodeOverlapResult(asMap(raw));
    expect(r2.lines[0].mHi[0]).toBe(Infinity);
    expect(r2.settings.spacing).toBe('wl');
  });

  it('null pooled stays null', () => {
    expect(decodeOverlapResult({ ...raw, pooled: null }).pooled).toBeNull();
  });
});

describe('decodeEvidence', () => {
  it('decodes arrays, scalars and the other-spacing curves', () => {
    const e = decodeEvidence({
      lags_hz: arr([0, 1]), rho: arr([1, 0.5]), rho_fit: arr([1, 0.4]), w_hz: 3.2, hw_bins: null,
      curve: { m_grid: arr([0.1, 1]), med: arr([1, 2]), lo: arr([0, 1]), hi: arr([2, 3]),
        others: { random: arr([1, 1]), even: arr([2, 2]) } },
      stat: 0.7, m: 'inf', m_lo: 0.5, m_hi: 'inf', lower_bound: true,
      f: arr([10, 11]), mag_db: arr([-3, -4]), peaks: arr([0, 1]), fit_fn: arr([10.5]),
      regime: 'statistical', reason: 'ok',
    });
    expect(e.wHz).toBe(3.2);
    expect(e.hwBins).toBeNaN();
    expect(e.m).toBe(Infinity);
    expect(e.lowerBound).toBe(true);
    expect(e.peaks).toEqual([0, 1]);
    expect(Array.from(e.curve.others.random)).toEqual([1, 1]);
    expect(e.regime).toBe('statistical');
  });
});
