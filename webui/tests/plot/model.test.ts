import { describe, expect, test } from 'vitest';
import {
  buildPlotModel, decodeArray, differentiateUnit, iwFactor, migrateFreqMode,
  type MarshalledArray, type SetArrays, type VisibleLine,
} from '../../src/lib/plot/model';
import { dataExtent } from '../../src/lib/plot/build';
import { bandLevels, P_REF, weightingDb } from '../../src/lib/analysis/acoustics';

/** A marshalled real array with the given shape and flat row-major data. */
const real = (shape: number[], data: number[]): MarshalledArray =>
  ({ shape, data: Float64Array.from(data), complex: false });
/** A marshalled complex array; `data` is interleaved [re,im,re,im,…]. */
const cplx = (shape: number[], interleaved: number[]): MarshalledArray =>
  ({ shape, data: Float64Array.from(interleaved), complex: true });

const vis = (setId: number, ch: number, state: 'on' | 'fade', color = '#2563eb'): VisibleLine =>
  ({ setId, ch, state, color });

test('decodeArray de-interleaves complex into re/im', () => {
  const d = decodeArray(cplx([2], [1, 2, 3, 4]));
  expect(Array.from(d.re)).toEqual([1, 3]);
  expect(Array.from(d.im!)).toEqual([2, 4]);
  expect(d.shape).toEqual([2]);
});

test('decodeArray passes real arrays through as re, no im', () => {
  const d = decodeArray(real([3], [5, 6, 7]));
  expect(Array.from(d.re)).toEqual([5, 6, 7]);
  expect(d.im).toBeUndefined();
});

test('time view: one line per visible (set,ch) from the channel column', () => {
  // 2 samples, 2 channels, row-major (Ns, Nc): [[10,20],[11,21]]
  const sets: SetArrays[] = [{
    setId: 0,
    time: { axis: Float64Array.from([0, 1]), data: decodeArray(real([2, 2], [10, 20, 11, 21])) },
  }];
  const m = buildPlotModel({ view: 'time', sets, visible: [vis(0, 1, 'on')] });
  expect(m.lines).toHaveLength(1);
  expect(Array.from(m.lines[0].y)).toEqual([20, 21]);   // channel 1 column
  expect(m.lines[0].xMonotonic).toBe(true);
});

test('frequency FFT: y = 20·log10|H| for a known complex array', () => {
  // freq_data (Nf=1, Nc=1): value 3+4i → |H|=5 → 20·log10(5)
  const sets: SetArrays[] = [{
    setId: 0,
    freq: { axis: Float64Array.from([100]), data: decodeArray(cplx([1, 1], [3, 4])) },
  }];
  const m = buildPlotModel({ view: 'frequency', freqMode: 'fft', sets, visible: [vis(0, 0, 'on')] });
  expect(m.lines[0].y[0]).toBeCloseTo(20 * Math.log10(5), 9);
  expect(m.yLabel).toBe('Magnitude (dB)');
});

test('frequency PSD: y = 10·log10(psd) with (Nc, Nf) layout', () => {
  // psd (Nc=2, Nf=2) row-major: ch0=[10,100], ch1=[1,1000]
  const sets: SetArrays[] = [{
    setId: 0,
    psd: { axis: Float64Array.from([0, 1]), data: decodeArray(real([2, 2], [10, 100, 1, 1000])) },
  }];
  const m = buildPlotModel({ view: 'frequency', freqMode: 'power', sets, visible: [vis(0, 1, 'on')] });
  expect(Array.from(m.lines[0].y)).toEqual([10 * Math.log10(1), 10 * Math.log10(1000)]);
  expect(m.yLabel).toBe('Power spectrum (dB)');
});

// ── CSD pair (round-5 item 7) ──────────────────────────────────────────────
// Cxy (Nc=2, Nc=2, Nf=1) row-major, coherence: [[1, 0.5],[0.5, 1]].
// psd (Nc=2, Nf=1) auto-power: Pxx = [4, 9].
// |Pxy[0,1]| = sqrt(Cxy[0,1]·Pxx[0]·Pxx[1]) = sqrt(0.5·4·9) = sqrt(18).
const csdSet = (): SetArrays[] => [{
  setId: 0,
  psd: { axis: Float64Array.from([0]), data: decodeArray(real([2, 1], [4, 9])) },
  csd: { axis: Float64Array.from([0]), data: decodeArray(real([2, 2, 1], [1, 0.5, 0.5, 1])), i: 0, j: 1 },
}];

test('csd: one line per set = |Pxy[i,j]| reconstructed from coherence + auto-power', () => {
  const m = buildPlotModel({
    view: 'frequency', freqMode: 'csd', yScale: 'lin', sets: csdSet(),
    visible: [vis(0, 0, 'on'), vis(0, 1, 'on')],   // both channels visible…
  });
  expect(m.lines).toHaveLength(1);                 // …but ONE pair line
  expect(m.lines[0].y[0]).toBeCloseTo(Math.sqrt(18), 9);
  expect(m.yLabel).toBe('CSD |S_xy|');
});

test('csd: the pair line is carried on the Y channel (X channel draws nothing)', () => {
  const m = buildPlotModel({
    view: 'frequency', freqMode: 'csd', yScale: 'lin', sets: csdSet(),
    visible: [vis(0, 0, 'on')],                    // only the X channel visible
  });
  expect(m.lines).toHaveLength(0);                 // no Y channel visible ⇒ no pair line
});

// ── CSD calibration ────────────────────────────────────────────────────────
// |S_xy| carries unit_i·unit_j, so it scales by cal[i]·cal[j]: the coherence
// under the root is dimensionless and each auto-power brings one cal². The
// bare COHERENCE is a normalised ratio and must stay cal-INVARIANT — that is
// the distinction these three tests pin.

test('csd: |S_xy| scales by cal[i]·cal[j]', () => {
  const sets = csdSet();
  sets[0].calFactors = [10, 0.5];                  // cal[0]=10, cal[1]=0.5 ⇒ ×5
  const m = buildPlotModel({
    view: 'frequency', freqMode: 'csd', yScale: 'lin', sets,
    visible: [vis(0, 1, 'on')],
  });
  expect(m.lines[0].y[0]).toBeCloseTo(Math.sqrt(18) * 5, 9);
});

test('csd: the pair unit is unit_i·unit_j, squared when both match', () => {
  const mixed = csdSet();
  mixed[0].units = ['N', 'm/s²'];
  expect(buildPlotModel({
    view: 'frequency', freqMode: 'csd', yScale: 'lin', sets: mixed, visible: [vis(0, 1, 'on')],
  }).yLabel).toBe('CSD |S_xy| (N·(m/s²))');

  const same = csdSet();
  same[0].units = ['Pa', 'Pa'];
  expect(buildPlotModel({
    view: 'frequency', freqMode: 'csd', yScale: 'lin', sets: same, visible: [vis(0, 1, 'on')],
  }).yLabel).toBe('CSD |S_xy| (Pa²)');

  // One channel uncalibrated ('V' is the no-unit default) ⇒ plain fallback.
  const partial = csdSet();
  partial[0].units = ['N', 'V'];
  expect(buildPlotModel({
    view: 'frequency', freqMode: 'csd', yScale: 'lin', sets: partial, visible: [vis(0, 1, 'on')],
  }).yLabel).toBe('CSD |S_xy|');
});

test('csd: bare COHERENCE (no auto-power slice) is cal-invariant', () => {
  // Without the sibling `psd` slice the branch plots sqrt(Cxy) — a normalised
  // ratio, dimensionless, so NO cal factor may touch it however the channels
  // are calibrated.
  const bare = (cal?: number[]): SetArrays[] => [{
    setId: 0,
    csd: { axis: Float64Array.from([0]), data: decodeArray(real([2, 2, 1], [1, 0.5, 0.5, 1])), i: 0, j: 1 },
    ...(cal ? { calFactors: cal } : {}),
  }];
  const plain = buildPlotModel({
    view: 'frequency', freqMode: 'csd', yScale: 'lin', sets: bare(), visible: [vis(0, 1, 'on')],
  });
  const calibrated = buildPlotModel({
    view: 'frequency', freqMode: 'csd', yScale: 'lin', sets: bare([10, 0.5]), visible: [vis(0, 1, 'on')],
  });
  expect(plain.lines[0].y[0]).toBeCloseTo(Math.sqrt(0.5), 9);
  expect(Array.from(calibrated.lines[0].y)).toEqual(Array.from(plain.lines[0].y));
});

test('csd: absent calFactors leave |S_xy| untouched (identity default)', () => {
  const m = buildPlotModel({
    view: 'frequency', freqMode: 'csd', yScale: 'lin', sets: csdSet(), visible: [vis(0, 1, 'on')],
  });
  expect(m.lines[0].y[0]).toBeCloseTo(Math.sqrt(18), 9);
});

test('csd: default pair (i,j absent) falls back to 0,1; dB by default', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    psd: { axis: Float64Array.from([0]), data: decodeArray(real([2, 1], [4, 9])) },
    csd: { axis: Float64Array.from([0]), data: decodeArray(real([2, 2, 1], [1, 0.5, 0.5, 1])) },
  }];
  const m = buildPlotModel({ view: 'frequency', freqMode: 'csd', sets, visible: [vis(0, 1, 'on')] });
  expect(m.lines).toHaveLength(1);
  expect(m.lines[0].y[0]).toBeCloseTo(20 * Math.log10(Math.sqrt(18)), 9);   // dB default
  expect(m.yLabel).toBe('CSD |S_xy| (dB)');
});

// A 2-channel TF slice: input ch0 dropped, ONE output column (ch_1).
// The visible OUTPUT channel is ch 1; the model remaps it to column 0.
test('tf mag: 20·log10|H| in dB', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    tf: { axis: Float64Array.from([50]), data: decodeArray(cplx([1, 1], [0, 1])), chIn: 0, nChannels: 2 },  // |H|=1 → 0 dB
  }];
  const m = buildPlotModel({ view: 'tf', tfPlotType: 'mag', sets, visible: [vis(0, 1, 'on')] });
  expect(m.lines[0].y[0]).toBeCloseTo(0, 9);
});

test('tf phase: atan2(im,re) in degrees', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    tf: { axis: Float64Array.from([50]), data: decodeArray(cplx([1, 1], [0, 1])), chIn: 0, nChannels: 2 },  // atan2(1,0)=90°
  }];
  const m = buildPlotModel({ view: 'tf', tfPlotType: 'phase', sets, visible: [vis(0, 1, 'on')] });
  expect(m.lines[0].y[0]).toBeCloseTo(90, 9);
});

test('tf orphan (chIn null): all columns draw as distinct lines (identity)', () => {
  // Round-5 item 3: an orphan TF (no measured input) has chIn=null and
  // nChannels === Nout. Every source channel maps to its OWN column (identity),
  // so 3 columns → 3 lines, colour matching each visible channel. tf_data
  // (Nf=1, Nout=3): columns carry magnitudes 1, 2, 3.
  const sets: SetArrays[] = [{
    setId: 0,
    tf: {
      axis: Float64Array.from([50]),
      data: decodeArray(cplx([1, 3], [1, 0, 2, 0, 3, 0])),   // (Nf, Nout=3), re=[1,2,3]
      chIn: null, nChannels: 3,
    },
  }];
  const m = buildPlotModel({
    view: 'tf', tfPlotType: 'mag', yScale: 'lin', sets,
    visible: [vis(0, 0, 'on', '#a'), vis(0, 1, 'on', '#b'), vis(0, 2, 'on', '#c')],
  });
  // Three lines, one per column, NONE dropped (no input channel).
  expect(m.lines).toHaveLength(3);
  expect(m.lines.map((l) => l.y[0])).toEqual([1, 2, 3]);     // |H| per column
  expect(m.lines.map((l) => l.color)).toEqual(['#a', '#b', '#c']);
});

test('tf nyquist: squareAspect, x=re/y=im, no dB', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    tf: { axis: Float64Array.from([10, 20, 30]), data: decodeArray(cplx([3, 1], [1, 2, 3, 4, 5, 6])), chIn: 0, nChannels: 2 },
  }];
  const m = buildPlotModel({
    view: 'tf', tfPlotType: 'nyquist', sets, visible: [vis(0, 1, 'on')], freqRange: null,
  });
  expect(m.squareAspect).toBe(true);
  expect(Array.from(m.lines[0].x)).toEqual([1, 3, 5]);   // re
  expect(Array.from(m.lines[0].y)).toEqual([2, 4, 6]);   // im
  expect(m.lines[0].xMonotonic).toBe(false);
});

// ── Axis units in labels (round-4 item 6) ──────────────────────────────────

test('unit labels: time y-axis shows the shared engineering unit', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    time: { axis: Float64Array.from([0, 1]), data: decodeArray(real([2, 2], [1, 2, 3, 4])) },
    units: ['m/s²', 'm/s²'],
  }];
  const m = buildPlotModel({ view: 'time', sets, visible: [vis(0, 0, 'on'), vis(0, 1, 'on')] });
  expect(m.yLabel).toBe('Amplitude (m/s²)');
});

test('unit labels: mixed units across visible channels fall back to plain Amplitude', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    time: { axis: Float64Array.from([0, 1]), data: decodeArray(real([2, 2], [1, 2, 3, 4])) },
    units: ['m/s²', 'N'],
  }];
  const m = buildPlotModel({ view: 'time', sets, visible: [vis(0, 0, 'on'), vis(0, 1, 'on')] });
  expect(m.yLabel).toBe('Amplitude');
});

test("unit labels: absent or default 'V' units keep the plain fallback", () => {
  const absent: SetArrays[] = [{
    setId: 0,
    time: { axis: Float64Array.from([0, 1]), data: decodeArray(real([2, 1], [1, 2])) },
  }];
  expect(buildPlotModel({ view: 'time', sets: absent, visible: [vis(0, 0, 'on')] }).yLabel)
    .toBe('Amplitude');

  const volts: SetArrays[] = [{
    setId: 0,
    time: { axis: Float64Array.from([0, 1]), data: decodeArray(real([2, 1], [1, 2])) },
    units: ['V'],
  }];
  expect(buildPlotModel({ view: 'time', sets: volts, visible: [vis(0, 0, 'on')] }).yLabel)
    .toBe('Amplitude');
});

test('unit labels: frequency magnitude carries the unit before (dB) / in linear', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    freq: { axis: Float64Array.from([100]), data: decodeArray(cplx([1, 1], [3, 4])) },
    units: ['Pa'],
  }];
  expect(buildPlotModel({ view: 'frequency', freqMode: 'fft', sets, visible: [vis(0, 0, 'on')] }).yLabel)
    .toBe('Magnitude (dB re 20 µPa)');
  expect(buildPlotModel({ view: 'frequency', freqMode: 'fft', yScale: 'lin', sets, visible: [vis(0, 0, 'on')] }).yLabel)
    .toBe('Magnitude (Pa)');
});

// UNITS HONESTY: the quantity behind this view is scipy's
// `scaling='spectrum'` (mean-square amplitude per bin, unit²) — NOT a
// spectral density, so it must NOT be labelled unit²/Hz. Its level scales
// with Δf, which a density's does not. The Live scope's PSD is a separate,
// genuine density and keeps its unit²/Hz.
test('unit labels: the power spectrum reads as unit², never unit²/Hz', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    psd: { axis: Float64Array.from([0, 1]), data: decodeArray(real([1, 2], [10, 100])) },
    units: ['m/s²'],
  }];
  expect(buildPlotModel({ view: 'frequency', freqMode: 'power', sets, visible: [vis(0, 0, 'on')] }).yLabel)
    .toBe('Power spectrum ((m/s²)², dB)');
  expect(buildPlotModel({ view: 'frequency', freqMode: 'power', yScale: 'lin', sets, visible: [vis(0, 0, 'on')] }).yLabel)
    .toBe('Power spectrum ((m/s²)²)');
  for (const yScale of ['lin', 'log'] as const) {
    const label = buildPlotModel({
      view: 'frequency', freqMode: 'power', yScale, sets, visible: [vis(0, 0, 'on')],
    }).yLabel;
    expect(label).not.toContain('/Hz');
  }
});

// The density mode is the SAME slice per Hz: `density = spectrum / enbw`.
// Its label must say unit²/Hz, and — the whole reason it exists — its level
// must not move when the resolution does.
test('density mode divides the power spectrum by the window ENBW', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    psd: {
      axis: Float64Array.from([0, 1]),
      data: decodeArray(real([1, 2], [10, 100])),
      enbw: 2.5,
    },
    units: ['m/s²'],
  }];
  const lin = buildPlotModel({
    view: 'frequency', freqMode: 'density', yScale: 'lin', sets, visible: [vis(0, 0, 'on')],
  });
  expect(Array.from(lin.lines[0].y)).toEqual([10 / 2.5, 100 / 2.5]);
  expect(lin.yLabel).toBe('PSD ((m/s²)²/Hz)');

  const db = buildPlotModel({ view: 'frequency', freqMode: 'density', sets, visible: [vis(0, 0, 'on')] });
  expect(db.lines[0].y[1]).toBeCloseTo(10 * Math.log10(100 / 2.5), 9);
  expect(db.yLabel).toBe('PSD ((m/s²)²/Hz, dB)');
});

test('density is resolution-invariant where the power spectrum is not', () => {
  // The same white floor at two resolutions: the SPECTRUM level halves with
  // Δf (each bin collects half the band), the DENSITY does not move.
  const coarse: SetArrays[] = [{
    setId: 0,
    psd: { axis: Float64Array.from([0, 1]), data: decodeArray(real([1, 2], [4, 4])), enbw: 2 },
  }];
  const fine: SetArrays[] = [{
    setId: 0,
    psd: { axis: Float64Array.from([0, 1]), data: decodeArray(real([1, 2], [2, 2])), enbw: 1 },
  }];
  const y = (sets: SetArrays[], freqMode: 'power' | 'density') => buildPlotModel({
    view: 'frequency', freqMode, yScale: 'lin', sets, visible: [vis(0, 0, 'on')],
  }).lines[0].y[0];
  expect(y(coarse, 'power')).toBe(4);
  expect(y(fine, 'power')).toBe(2);              // spectrum moved with Δf
  expect(y(coarse, 'density')).toBe(2);
  expect(y(fine, 'density')).toBe(2);            // density did not
});

test('density skips a slice with no ENBW rather than mislabelling it', () => {
  // No honest per-Hz value exists without the window bandwidth, so the line
  // is dropped — never drawn as a spectrum under a unit²/Hz axis.
  const sets: SetArrays[] = [{
    setId: 0,
    psd: { axis: Float64Array.from([0, 1]), data: decodeArray(real([1, 2], [10, 100])) },
  }];
  expect(buildPlotModel({
    view: 'frequency', freqMode: 'density', sets, visible: [vis(0, 0, 'on')],
  }).lines).toHaveLength(0);
  // The power spectrum needs no ENBW and still draws.
  expect(buildPlotModel({
    view: 'frequency', freqMode: 'power', sets, visible: [vis(0, 0, 'on')],
  }).lines).toHaveLength(1);
});

test('density applies the calibration squared, like the power spectrum', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    psd: { axis: Float64Array.from([0]), data: decodeArray(real([1, 1], [8])), enbw: 4 },
    calFactors: [3],
  }];
  const y = buildPlotModel({
    view: 'frequency', freqMode: 'density', yScale: 'lin', sets, visible: [vis(0, 0, 'on')],
  }).lines[0].y[0];
  expect(y).toBeCloseTo(8 * 9 / 4, 12);
});

test('migrateFreqMode maps the legacy psd spelling onto power', () => {
  // A file saved before the split meant the power SPECTRUM by 'psd'. Reusing
  // the id for the new density would silently change what that file shows.
  expect(migrateFreqMode('psd')).toBe('power');
  expect(migrateFreqMode('power')).toBe('power');
  expect(migrateFreqMode('density')).toBe('density');
  expect(migrateFreqMode('fft')).toBe('fft');
  expect(migrateFreqMode('csd')).toBe('csd');
  expect(migrateFreqMode(undefined)).toBe('fft');
  expect(migrateFreqMode('nonsense')).toBe('fft');
});

// 'V' is the uncalibrated PLACEHOLDER, so it normally reads as "no unit" and
// the axis stays a plain 'Amplitude'. On a set whose samples really ARE volts
// (`unitsAreVolts`, from the capture settings) it is an engineering unit like
// any other and the axis says so.
test('unit labels: V labels the axis only when the samples really are volts', () => {
  const base = {
    setId: 0,
    time: { axis: Float64Array.from([0, 1]), data: decodeArray(real([2, 1], [1, 2])) },
    units: ['V'],
  };
  const plain = buildPlotModel({
    view: 'time', sets: [base as SetArrays], visible: [vis(0, 0, 'on')],
  });
  expect(plain.yLabel).toBe('Amplitude');

  const volts = buildPlotModel({
    view: 'time',
    sets: [{ ...base, unitsAreVolts: true } as SetArrays],
    visible: [vis(0, 0, 'on')],
  });
  expect(volts.yLabel).toBe('Amplitude (V)');
});

test('unit labels: an empty unit is never meaningful, volts flag or not', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    time: { axis: Float64Array.from([0, 1]), data: decodeArray(real([2, 1], [1, 2])) },
    units: [''],
    unitsAreVolts: true,
  }];
  expect(buildPlotModel({ view: 'time', sets, visible: [vis(0, 0, 'on')] }).yLabel)
    .toBe('Amplitude');
});

test('unit labels: a volts capture reads its power spectrum as V\u00b2', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    psd: { axis: Float64Array.from([0, 1]), data: decodeArray(real([1, 2], [10, 100])), enbw: 2 },
    units: ['V'],
    unitsAreVolts: true,
  }];
  expect(buildPlotModel({
    view: 'frequency', freqMode: 'power', yScale: 'lin', sets, visible: [vis(0, 0, 'on')],
  }).yLabel).toBe('Power spectrum (V\u00b2)');
  expect(buildPlotModel({
    view: 'frequency', freqMode: 'density', yScale: 'lin', sets, visible: [vis(0, 0, 'on')],
  }).yLabel).toBe('PSD (V\u00b2/Hz)');
});

test('unit labels: TF magnitude reads as the out/in ratio unit', () => {
  // ch0 (input) = N, ch1 (output) = m/s² → ratio (m/s²)/N.
  const sets: SetArrays[] = [{
    setId: 0,
    tf: { axis: Float64Array.from([50]), data: decodeArray(cplx([1, 1], [0, 1])), chIn: 0, nChannels: 2 },
    units: ['N', 'm/s²'],
  }];
  expect(buildPlotModel({ view: 'tf', tfPlotType: 'mag', sets, visible: [vis(0, 1, 'on')] }).yLabel)
    .toBe('|H| ((m/s²)/N, dB)');
  expect(buildPlotModel({ view: 'tf', tfPlotType: 'mag', yScale: 'lin', sets, visible: [vis(0, 1, 'on')] }).yLabel)
    .toBe('|H| ((m/s²)/N)');
  // Phase stays degrees regardless of units.
  expect(buildPlotModel({ view: 'tf', tfPlotType: 'phase', sets, visible: [vis(0, 1, 'on')] }).yLabel)
    .toBe('Phase (deg)');
});

test('unit labels: TF ratio is dropped when the input unit is unknown', () => {
  // Output has a unit but the input channel is default 'V' → not determinable.
  const sets: SetArrays[] = [{
    setId: 0,
    tf: { axis: Float64Array.from([50]), data: decodeArray(cplx([1, 1], [0, 1])), chIn: 0, nChannels: 2 },
    units: ['V', 'm/s²'],
  }];
  expect(buildPlotModel({ view: 'tf', tfPlotType: 'mag', sets, visible: [vis(0, 1, 'on')] }).yLabel)
    .toBe('|H| (dB)');
});

test('tf nyquist: windows to the shared freq range', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    tf: { axis: Float64Array.from([10, 20, 30]), data: decodeArray(cplx([3, 1], [1, 2, 3, 4, 5, 6])), chIn: 0, nChannels: 2 },
  }];
  const m = buildPlotModel({
    view: 'tf', tfPlotType: 'nyquist', sets, visible: [vis(0, 1, 'on')], freqRange: [15, 25],
  });
  expect(Array.from(m.lines[0].x)).toEqual([3]);   // only f=20 in [15,25]
  expect(Array.from(m.lines[0].y)).toEqual([4]);
});

test('tf nyquist: the committed range is a freq band and must NOT reach the Real/Imag axes', () => {
  // Regression for the App-composition bug: viewstate feeds tf.range.x as BOTH
  // `freqRange` (the locus window) AND `range` (the axis domain). For Nyquist
  // the axes are Real/Imag, so the frequency band must be dropped from xRange/
  // yRange (else squareAspect collapses the locus). Here range.x === freqRange.
  const sets: SetArrays[] = [{
    setId: 0,
    tf: { axis: Float64Array.from([10, 20, 30]), data: decodeArray(cplx([3, 1], [1, 2, 3, 4, 5, 6])), chIn: 0, nChannels: 2 },
  }];
  const m = buildPlotModel({
    view: 'tf', tfPlotType: 'nyquist', sets, visible: [vis(0, 1, 'on')],
    freqRange: [15, 25], range: { x: [15, 25], y: null },
  });
  // Real/Imag axes auto-fit the WINDOWED locus (round-5 item 4), NOT the freq
  // band [15,25]. The single windowed point is Re=3/Im=4; a degenerate extent
  // is first widened ±1 by dataExtent (→ Real [2,4], Imag [3,5]) then padded a
  // further 5% → Real [1.9,4.1], Imag [2.9,5.1]. Neither carries the freq band.
  expect(m.xRange![0]).toBeCloseTo(1.9, 6);
  expect(m.xRange![1]).toBeCloseTo(4.1, 6);
  expect(m.yRange![0]).toBeCloseTo(2.9, 6);
  expect(m.yRange![1]).toBeCloseTo(5.1, 6);
  expect(m.xRange).not.toEqual([15, 25]);
  expect(m.squareAspect).toBe(true);
  expect(Array.from(m.lines[0].x)).toEqual([3]);   // locus still windowed to f=20
  expect(Array.from(m.lines[0].y)).toEqual([4]);
});

test('tf nyquist: an explicit nyquistRange pins the Real/Imag axes (freq window stays separate)', () => {
  // The toolbar's x/y controls drive `nyquistRange` on Nyquist (item 4); when
  // set it is honoured verbatim as the display window, independent of the
  // frequency window (range.x / freqRange) which only windows the locus.
  const sets: SetArrays[] = [{
    setId: 0,
    tf: { axis: Float64Array.from([10, 20, 30]), data: decodeArray(cplx([3, 1], [1, 2, 3, 4, 5, 6])), chIn: 0, nChannels: 2 },
  }];
  const m = buildPlotModel({
    view: 'tf', tfPlotType: 'nyquist', sets, visible: [vis(0, 1, 'on')],
    range: { x: [5, 35], y: null }, nyquistRange: { x: [-2, 6], y: [-1, 9] },
  });
  expect(m.xRange).toEqual([-2, 6]);   // Real axis = the pinned nyquistRange.x
  expect(m.yRange).toEqual([-1, 9]);   // Imag axis = the pinned nyquistRange.y
  expect(m.squareAspect).toBe(true);   // still equalised to 1:1 by buildPlot
});

test('tf nyquist: a per-axis null nyquistRange auto-fits just that axis', () => {
  // Auto X / Auto Y on Nyquist reset the corresponding axis to null; the other
  // pinned axis is preserved. Here x is pinned, y auto-fits the locus.
  const sets: SetArrays[] = [{
    setId: 0,
    tf: { axis: Float64Array.from([10, 20]), data: decodeArray(cplx([2, 1], [1, 2, 3, 4])), chIn: 0, nChannels: 2 },
  }];
  const m = buildPlotModel({
    view: 'tf', tfPlotType: 'nyquist', sets, visible: [vis(0, 1, 'on')],
    nyquistRange: { x: [0, 10], y: null },
  });
  expect(m.xRange).toEqual([0, 10]);          // pinned
  // Imag data is [2,4]; padded 5% → [1.9, 4.1].
  expect(m.yRange![0]).toBeCloseTo(1.9, 6);
  expect(m.yRange![1]).toBeCloseTo(4.1, 6);
});

test('tf coherence: dashed right-axis lines, y2Range [0,1], same colour', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    tf: {
      axis: Float64Array.from([10, 20]),
      data: decodeArray(cplx([2, 1], [1, 0, 1, 0])),
      coherence: decodeArray(real([2, 1], [0.9, 0.8])),
      chIn: 0, nChannels: 2,
    },
  }];
  const m = buildPlotModel({
    view: 'tf', tfPlotType: 'mag', coherence: true, sets, visible: [vis(0, 1, 'on', '#dc2626')],
  });
  expect(m.y2Range).toEqual([0, 1]);
  expect(m.y2Label).toBe('coherence γ²');
  const coh = m.lines.find(l => l.yAxis === 'right')!;
  expect(coh.dashed).toBe(true);
  expect(coh.color).toBe('#dc2626');
  expect(Array.from(coh.y)).toEqual([0.9, 0.8]);
});

test('tf coherence: coherenceAuto fits the right axis to the visible coherence (clamped to [0,1])', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    tf: {
      axis: Float64Array.from([10, 20, 30]),
      data: decodeArray(cplx([3, 1], [1, 0, 1, 0, 1, 0])),
      coherence: decodeArray(real([3, 1], [0.8, 0.9, 1.0])),
      chIn: 0, nChannels: 2,
    },
  }];
  // Default (fixed) → [0,1].
  const fixed = buildPlotModel({ view: 'tf', tfPlotType: 'mag', coherence: true, sets, visible: [vis(0, 1, 'on')] });
  expect(fixed.y2Range).toEqual([0, 1]);
  // Auto → padded fit of [0.8, 1.0]; upper clamps at 1, lower pads down.
  const auto = buildPlotModel({ view: 'tf', tfPlotType: 'mag', coherence: true, coherenceAuto: true, sets, visible: [vis(0, 1, 'on')] });
  expect(auto.y2Range![0]).toBeGreaterThan(0);
  expect(auto.y2Range![0]).toBeLessThan(0.8);   // padded below the min
  expect(auto.y2Range![1]).toBe(1);             // clamped at 1
});

test('tf coherence NOT shown for nyquist/real/imag', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    tf: {
      axis: Float64Array.from([10]),
      data: decodeArray(cplx([1, 1], [1, 0])),
      coherence: decodeArray(real([1, 1], [0.9])),
      chIn: 0, nChannels: 2,
    },
  }];
  for (const pt of ['real', 'imag', 'nyquist'] as const) {
    const m = buildPlotModel({ view: 'tf', tfPlotType: pt, coherence: true, sets, visible: [vis(0, 1, 'on')] });
    expect(m.lines.some(l => l.yAxis === 'right')).toBe(false);
    expect(m.y2Range).toBeUndefined();
  }
});

// ── σ_NL/σ_n overlay (Task 9, Schoukens BLA) ────────────────────────────────
// The overlay draws two extra LEFT-axis dashed lines per visible channel,
// mag-only, from `SetArrays.tf.sigmaNl`/`sigmaN` when `blaSigma` is on.
// σ lines are PREPENDED (review fix, item 7) so the measured line paints
// over them — tests use `find`/`filter`, never positional indices, so they
// don't depend on that ordering either way.

test('tf σ overlay: two dashed LEFT-axis lines per visible channel (blaSigma on, mag)', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    tf: {
      axis: Float64Array.from([10, 20]),
      data: decodeArray(cplx([2, 1], [3, 4, 0, 5])),        // |H| = [5, 5]
      sigmaNl: decodeArray(real([2, 1], [1, 2])),
      sigmaN: decodeArray(real([2, 1], [0.1, 0.2])),
      chIn: 0, nChannels: 2,
    },
  }];
  const m = buildPlotModel({
    view: 'tf', tfPlotType: 'mag', blaSigma: true, sets, visible: [vis(0, 1, 'on', '#dc2626')],
  });
  expect(m.lines).toHaveLength(3);              // 1 measured + σ_NL + σ_n
  const main = m.lines.find((l) => !l.dashed)!;
  const sigNl = m.lines.find((l) => l.dashed && l.color === '#dc2626')!;
  const sigN = m.lines.find((l) => l.dashed && l.color === '#6b7280')!;
  expect(main).toBeDefined();
  expect(sigNl).toBeDefined(); expect(sigNl.yAxis).toBe('left');
  expect(sigN).toBeDefined(); expect(sigN.yAxis).toBe('left');
});

test('tf σ overlay: dB mapping matches the main line\'s transform of the SAME numbers', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    tf: {
      axis: Float64Array.from([10]),
      data: decodeArray(cplx([1, 1], [3, 4])),     // |H| = 5 → 20·log10(5)
      sigmaNl: decodeArray(real([1, 1], [5])),      // same magnitude as |H|
      sigmaN: decodeArray(real([1, 1], [5])),
      chIn: 0, nChannels: 2,
    },
  }];
  const m = buildPlotModel({
    view: 'tf', tfPlotType: 'mag', blaSigma: true, sets, visible: [vis(0, 1, 'on')],
  });
  const expected = 20 * Math.log10(5);
  const main = m.lines.find((l) => !l.dashed)!;
  const sigNl = m.lines.find((l) => l.dashed && l.color === '#2563eb')!;
  const sigN = m.lines.find((l) => l.dashed && l.color === '#6b7280')!;
  expect(main.y[0]).toBeCloseTo(expected, 9);
  expect(sigNl.y[0]).toBeCloseTo(expected, 9);   // σ_NL, same numbers → same dB
  expect(sigN.y[0]).toBeCloseTo(expected, 9);    // σ_n
});

test('tf σ overlay: dB parity survives cal factors + a non-zero iw power (pins calRatio/applyIwColumn on the σ path)', () => {
  // Regression pin (review item 3): with no calFactors/iwPower the previous
  // "matches the main line" test stays green even if calRatio/applyIwColumn
  // were deleted from the σ path entirely (both sides trivially read the raw
  // magnitude). Exercise both so a skipped transform actually breaks this.
  const sets: SetArrays[] = [{
    setId: 0,
    tf: {
      axis: Float64Array.from([10]),
      data: decodeArray(cplx([1, 1], [3, 4])),      // |H| = 5 pre-cal/iw
      sigmaNl: decodeArray(real([1, 1], [5])),        // same magnitude as |H| pre-cal/iw
      sigmaN: decodeArray(real([1, 1], [5])),
      chIn: 0, nChannels: 2,
    },
    calFactors: [2, 6],   // ch_0 (in) = 2, ch_1 (out) = 6 → ratio = 3
    iwPower: 1,
  }];
  const m = buildPlotModel({
    view: 'tf', tfPlotType: 'mag', blaSigma: true, sets, visible: [vis(0, 1, 'on')],
  });
  const main = m.lines.find((l) => !l.dashed)!;
  const sigNl = m.lines.find((l) => l.dashed && l.color === '#2563eb')!;
  const sigN = m.lines.find((l) => l.dashed && l.color === '#6b7280')!;
  expect(sigNl.y[0]).toBeCloseTo(main.y[0], 9);
  expect(sigN.y[0]).toBeCloseTo(main.y[0], 9);
  // And prove the transforms actually ran: the no-cal/no-iw baseline would
  // be 20·log10(5) — this must have moved off it.
  expect(main.y[0]).not.toBeCloseTo(20 * Math.log10(5), 3);
});

test('tf σ overlay: linear yScale carries through the σ lines too (no dB, no extra √)', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    tf: {
      axis: Float64Array.from([10]),
      data: decodeArray(cplx([1, 1], [3, 4])),     // |H| = 5
      sigmaNl: decodeArray(real([1, 1], [2])),
      sigmaN: decodeArray(real([1, 1], [0.5])),
      chIn: 0, nChannels: 2,
    },
  }];
  const m = buildPlotModel({
    view: 'tf', tfPlotType: 'mag', yScale: 'lin', blaSigma: true, sets, visible: [vis(0, 1, 'on')],
  });
  const main = m.lines.find((l) => !l.dashed)!;
  const sigNl = m.lines.find((l) => l.dashed && l.color === '#2563eb')!;
  const sigN = m.lines.find((l) => l.dashed && l.color === '#6b7280')!;
  expect(main.y[0]).toBeCloseTo(5, 9);    // main |H|, linear
  expect(sigNl.y[0]).toBeCloseTo(2, 9);   // σ_NL passes through UNCHANGED (linear, no √)
  expect(sigN.y[0]).toBeCloseTo(0.5, 9);  // σ_n likewise
});

test('tf σ overlay: blaSigma off (or absent) ⇒ no σ lines even when arrays are present', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    tf: {
      axis: Float64Array.from([10]),
      data: decodeArray(cplx([1, 1], [1, 0])),
      sigmaNl: decodeArray(real([1, 1], [0.1])),
      sigmaN: decodeArray(real([1, 1], [0.01])),
      chIn: 0, nChannels: 2,
    },
  }];
  const absent = buildPlotModel({ view: 'tf', tfPlotType: 'mag', sets, visible: [vis(0, 1, 'on')] });
  expect(absent.lines).toHaveLength(1);
  const off = buildPlotModel({ view: 'tf', tfPlotType: 'mag', blaSigma: false, sets, visible: [vis(0, 1, 'on')] });
  expect(off.lines).toHaveLength(1);
});

test('tf σ overlay NOT shown for phase/real/imag/nyquist (mag-only, bode\'s mag pane included elsewhere)', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    tf: {
      axis: Float64Array.from([10]),
      data: decodeArray(cplx([1, 1], [1, 0])),
      sigmaNl: decodeArray(real([1, 1], [0.1])),
      sigmaN: decodeArray(real([1, 1], [0.01])),
      chIn: 0, nChannels: 2,
    },
  }];
  for (const pt of ['phase', 'real', 'imag', 'nyquist'] as const) {
    const m = buildPlotModel({ view: 'tf', tfPlotType: pt, blaSigma: true, sets, visible: [vis(0, 1, 'on')] });
    expect(m.lines.filter(l => l.dashed && l.yAxis === 'left')).toHaveLength(0);
  }
});

test('tf σ overlay: Bode plotType shows σ lines too (its mag pane already computes as type==="mag")', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    tf: {
      axis: Float64Array.from([10]),
      data: decodeArray(cplx([1, 1], [1, 0])),
      sigmaNl: decodeArray(real([1, 1], [0.1])),
      sigmaN: decodeArray(real([1, 1], [0.01])),
      chIn: 0, nChannels: 2,
    },
  }];
  const m = buildPlotModel({ view: 'tf', tfPlotType: 'bode', blaSigma: true, sets, visible: [vis(0, 1, 'on')] });
  expect(m.lines.filter(l => l.dashed && l.yAxis === 'left')).toHaveLength(2);
});

test('tf σ overlay: the input channel contributes none even if marked "visible"; a FADED channel fades its σ lines too', () => {
  // 3-channel set, chIn=0 → 2 output columns (ch_1→col0, ch_2→col1); the
  // SAME out/in remap as the measured line and the coherence overlay (R4).
  const sets: SetArrays[] = [{
    setId: 0,
    tf: {
      axis: Float64Array.from([50]),
      data: decodeArray(cplx([1, 2], [1, 0, 0, 2])),
      sigmaNl: decodeArray(real([1, 2], [0.1, 0.2])),
      sigmaN: decodeArray(real([1, 2], [0.01, 0.02])),
      chIn: 0, nChannels: 3,
    },
  }];
  // Only ch_1 visible (ch_2 not in the visible list at all).
  const onlyCh1 = buildPlotModel({
    view: 'tf', tfPlotType: 'mag', blaSigma: true, sets, visible: [vis(0, 1, 'on')],
  });
  expect(onlyCh1.lines).toHaveLength(3);          // 1 measured (ch_1) + σ_NL + σ_n
  // ch_0 (the INPUT) also marked visible → still contributes nothing (no
  // column) — this exercises the tfColumn/input-exclusion path, not mere
  // list membership.
  const withInput = buildPlotModel({
    view: 'tf', tfPlotType: 'mag', blaSigma: true, sets,
    visible: [vis(0, 0, 'on'), vis(0, 1, 'on')],
  });
  expect(withInput.lines).toHaveLength(3);        // unchanged: ch_0 draws nothing

  // A FADED channel (review item 6): its σ lines fade by the SAME
  // OPACITY[v.state] factor as the measured line, not the bare 0.7/0.55 base
  // opacity — coherence has this flaw (its right-axis lines are pinned at
  // 0.7 regardless of state) and is left as-is, out of this fix's scope.
  const faded = buildPlotModel({
    view: 'tf', tfPlotType: 'mag', blaSigma: true, sets, visible: [vis(0, 1, 'fade', '#111111')],
  });
  const mainF = faded.lines.find((l) => !l.dashed)!;
  const sigNlF = faded.lines.find((l) => l.dashed && l.color === '#111111')!;
  const sigNF = faded.lines.find((l) => l.dashed && l.color === '#6b7280')!;
  expect(mainF.opacity).toBeCloseTo(0.35, 9);            // OPACITY.fade
  expect(sigNlF.opacity).toBeCloseTo(0.7 * 0.35, 9);
  expect(sigNF.opacity).toBeCloseTo(0.55 * 0.35, 9);
});

// ── σ zero-floor honesty (review fix, item 1) ───────────────────────────────
// `calc_bla` floors σ²_NL at 0 by construction, so near-linear data yields
// EXACT-ZERO σ bins. `magDb`'s shared −300 dB floor for non-positive
// magnitudes would misrepresent that as a data point AND corrupt the
// left-axis autofit (σ lines ride the same left axis as |G|).

test('tf σ overlay: floored (exact-zero) dB bins are gapped as NaN, leaving the left autofit extent unaffected', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    tf: {
      axis: Float64Array.from([10, 20, 30]),
      // Main |H| = 5 at every bin → dB ≈ 13.98, nowhere near -300.
      data: decodeArray(cplx([3, 1], [3, 4, 3, 4, 3, 4])),
      // σ_NL: one legit bin (magnitude 5, same as |H|) + two EXACT-ZERO
      // (floored) bins. σ_n: every bin floored (all-zero → no line at all).
      sigmaNl: decodeArray(real([3, 1], [5, 0, 0])),
      sigmaN: decodeArray(real([3, 1], [0, 0, 0])),
      chIn: 0, nChannels: 2,
    },
  }];
  const m = buildPlotModel({
    view: 'tf', tfPlotType: 'mag', blaSigma: true, sets, visible: [vis(0, 1, 'on')],
  });
  const sigNl = m.lines.find((l) => l.dashed && l.color === '#2563eb');
  expect(sigNl).toBeDefined();                                // has ONE legit bin
  expect(sigNl!.y[0]).toBeCloseTo(20 * Math.log10(5), 9);      // the legit bin, untouched
  expect(Number.isNaN(sigNl!.y[1])).toBe(true);                // floored → gap, NOT -300
  expect(Number.isNaN(sigNl!.y[2])).toBe(true);
  // σ_n is floored EVERYWHERE → no line at all (the second half of item 1).
  expect(m.lines.some((l) => l.dashed && l.color === '#6b7280')).toBe(false);
  // The left autofit extent (what buildPlot's dataExtent would hand to
  // scaleLinear) stays near the real data, nowhere close to the old -300 dB
  // floor that a fully-visible pane would have collapsed toward.
  const [lo] = dataExtent(m.lines, 'y', 'left');
  expect(lo).toBeGreaterThan(-50);
});

test('tf σ overlay: an all-zero σ array emits no line at all, in dB or linear mode', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    tf: {
      axis: Float64Array.from([10, 20]),
      data: decodeArray(cplx([2, 1], [3, 4, 3, 4])),
      sigmaNl: decodeArray(real([2, 1], [0, 0])),
      sigmaN: decodeArray(real([2, 1], [0, 0])),
      chIn: 0, nChannels: 2,
    },
  }];
  for (const yScale of ['log', 'lin'] as const) {
    const m = buildPlotModel({
      view: 'tf', tfPlotType: 'mag', yScale, blaSigma: true, sets, visible: [vis(0, 1, 'on')],
    });
    expect(m.lines).toHaveLength(1);   // main line only; both σ lines suppressed
  }
});

// ── coherence axis gating on VISIBLE coherence data (review fix, item 4) ───
// A BLA set's tf.coherence is always absent by design (the σ pair rides
// instead), so without this gate an all-BLA plot drew an empty "coherence
// γ²" right axis every time the (unconditional) `coherence` toggle was on.

test('tf coherence axis is gated on VISIBLE coherence data: a BLA-only plot draws no γ² axis; an ordinary TF is unchanged', () => {
  const blaSet: SetArrays[] = [{
    setId: 0,
    tf: {
      axis: Float64Array.from([10]),
      data: decodeArray(cplx([1, 1], [1, 0])),
      sigmaNl: decodeArray(real([1, 1], [0.1])),
      sigmaN: decodeArray(real([1, 1], [0.01])),
      chIn: null, nChannels: 1,          // orphan geometry, like a BLA set
    },
  }];
  const blaM = buildPlotModel({
    view: 'tf', tfPlotType: 'mag', coherence: true, sets: blaSet, visible: [vis(0, 0, 'on')],
  });
  expect(blaM.lines.some((l) => l.yAxis === 'right')).toBe(false);
  expect(blaM.y2Range).toBeUndefined();
  expect(blaM.y2Label).toBeUndefined();

  const ordinarySet: SetArrays[] = [{
    setId: 0,
    tf: {
      axis: Float64Array.from([10]),
      data: decodeArray(cplx([1, 1], [1, 0])),
      coherence: decodeArray(real([1, 1], [0.9])),
      chIn: 0, nChannels: 2,
    },
  }];
  const ordM = buildPlotModel({
    view: 'tf', tfPlotType: 'mag', coherence: true, sets: ordinarySet, visible: [vis(0, 1, 'on')],
  });
  expect(ordM.y2Range).toEqual([0, 1]);
  expect(ordM.y2Label).toBe('coherence γ²');
});

test('faded line renders at opacity 0.35; on at 1.0', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    time: { axis: Float64Array.from([0, 1]), data: decodeArray(real([2, 2], [1, 2, 3, 4])) },
  }];
  const m = buildPlotModel({ view: 'time', sets, visible: [vis(0, 0, 'on'), vis(0, 1, 'fade')] });
  expect(m.lines[0].opacity).toBe(1.0);
  expect(m.lines[1].opacity).toBe(0.35);
});

test('empty dataset → empty model, no throw', () => {
  for (const view of ['time', 'frequency', 'tf', 'sono'] as const) {
    const m = buildPlotModel({ view, sets: [], visible: [] });
    expect(m.lines).toHaveLength(0);
  }
});

test('channel index beyond a set is skipped, not thrown', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    time: { axis: Float64Array.from([0, 1]), data: decodeArray(real([2, 1], [1, 2])) },  // 1 channel
  }];
  const m = buildPlotModel({ view: 'time', sets, visible: [vis(0, 5, 'on')] });
  expect(m.lines).toHaveLength(0);
});

// ---- y-scale toggle: dB (log magnitude) ↔ linear magnitude (R3) ----

test('frequency FFT yScale="lin": y = |H| (linear), label drops the dB', () => {
  // 3+4i → |H| = 5 (linear), not 20·log10(5).
  const sets: SetArrays[] = [{
    setId: 0,
    freq: { axis: Float64Array.from([100]), data: decodeArray(cplx([1, 1], [3, 4])) },
  }];
  const m = buildPlotModel({ view: 'frequency', freqMode: 'fft', yScale: 'lin', sets, visible: [vis(0, 0, 'on')] });
  expect(m.lines[0].y[0]).toBeCloseTo(5, 9);
  expect(m.yLabel).toBe('Magnitude');
});

test('frequency FFT yScale="log" (default) is unchanged: dB + (dB) label', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    freq: { axis: Float64Array.from([100]), data: decodeArray(cplx([1, 1], [3, 4])) },
  }];
  const m = buildPlotModel({ view: 'frequency', freqMode: 'fft', yScale: 'log', sets, visible: [vis(0, 0, 'on')] });
  expect(m.lines[0].y[0]).toBeCloseTo(20 * Math.log10(5), 9);
  expect(m.yLabel).toBe('Magnitude (dB)');
});

test('frequency power spectrum yScale="lin": linear psd, no 10·log10, label drops dB', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    psd: { axis: Float64Array.from([0, 1]), data: decodeArray(real([2, 2], [10, 100, 1, 1000])) },
  }];
  const m = buildPlotModel({ view: 'frequency', freqMode: 'power', yScale: 'lin', sets, visible: [vis(0, 1, 'on')] });
  expect(Array.from(m.lines[0].y)).toEqual([1, 1000]);       // raw psd, ch1
  expect(m.yLabel).toBe('Power spectrum');
});

test('tf mag yScale="lin": y = |H| (linear), label is |H|', () => {
  // 10+0i → |H| = 10 (linear), not 20 dB.
  const sets: SetArrays[] = [{
    setId: 0,
    tf: { axis: Float64Array.from([50]), data: decodeArray(cplx([1, 1], [10, 0])), chIn: 0, nChannels: 2 },
  }];
  const m = buildPlotModel({ view: 'tf', tfPlotType: 'mag', yScale: 'lin', sets, visible: [vis(0, 1, 'on')] });
  expect(m.lines[0].y[0]).toBeCloseTo(10, 9);
  expect(m.yLabel).toBe('|H|');
});

test('tf bode yScale="lin": magnitude pane is linear |H| with |H| label', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    tf: { axis: Float64Array.from([50]), data: decodeArray(cplx([1, 1], [10, 0])), chIn: 0, nChannels: 2 },
  }];
  const m = buildPlotModel({ view: 'tf', tfPlotType: 'bode', yScale: 'lin', sets, visible: [vis(0, 1, 'on')] });
  expect(m.lines[0].y[0]).toBeCloseTo(10, 9);
  expect(m.yLabel).toBe('|H|');
});

test('yScale="lin" is IGNORED on phase/real/imag (leave as-is)', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    tf: { axis: Float64Array.from([50]), data: decodeArray(cplx([1, 1], [0, 1])), chIn: 0, nChannels: 2 },
  }];
  // phase stays degrees regardless of yScale.
  const ph = buildPlotModel({ view: 'tf', tfPlotType: 'phase', yScale: 'lin', sets, visible: [vis(0, 1, 'on')] });
  expect(ph.lines[0].y[0]).toBeCloseTo(90, 9);
  expect(ph.yLabel).toBe('Phase (deg)');
  // real stays Re(H).
  const re = buildPlotModel({ view: 'tf', tfPlotType: 'real', yScale: 'lin', sets, visible: [vis(0, 1, 'on')] });
  expect(re.lines[0].y[0]).toBeCloseTo(0, 9);
  expect(re.yLabel).toBe('Re(H)');
});

test('xScale threads onto the model for frequency; time x stays linear', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    freq: { axis: Float64Array.from([1, 10, 100]), data: decodeArray(cplx([3, 1], [1, 0, 1, 0, 1, 0])) },
    time: { axis: Float64Array.from([0, 1]), data: decodeArray(real([2, 1], [1, 2])) },
  }];
  const f = buildPlotModel({ view: 'frequency', freqMode: 'fft', xScale: 'log', sets, visible: [vis(0, 0, 'on')] });
  expect(f.xScale).toBe('log');
  // Time view never goes log even if xScale='log' is passed (nonsensical).
  const t = buildPlotModel({ view: 'time', xScale: 'log', sets, visible: [vis(0, 0, 'on')] });
  expect(t.xScale).not.toBe('log');
});

test('bode plot type degrades to the magnitude pane (card stacks two)', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    tf: { axis: Float64Array.from([50]), data: decodeArray(cplx([1, 1], [10, 0])), chIn: 0, nChannels: 2 },  // |H|=10 → 20 dB
  }];
  const m = buildPlotModel({ view: 'tf', tfPlotType: 'bode', sets, visible: [vis(0, 1, 'on')] });
  expect(m.lines[0].y[0]).toBeCloseTo(20, 9);
  expect(m.yLabel).toBe('|H| (dB)');
});

// ---- R4: TF out/in multi-channel remap (E1 bug fix) ----
//
// `calculate_tf(time_data, ch_in)` DROPS the input channel, so tf_data is
// (Nf, N−1) OUTPUT columns in ascending channel order. A 3-channel set
// with chIn=0 has tf_data columns [ch_1, ch_2]. The model must map a
// visible source channel to its output column, draw NO line for the input
// channel, and never mislabel or drop an output (the shipped E1 bug).

/**
 * 3-channel TF slice, chIn=0 → 2 output columns.
 *   col 0 = ch_1's TF (re=1,im=0)   col 1 = ch_2's TF (re=0,im=2)
 * Nf=1 so each column is one complex sample.
 */
function tf3ch(chIn = 0): SetArrays[] {
  return [{
    setId: 0,
    tf: {
      axis: Float64Array.from([50]),
      // tf_data (Nf=1, Nout=2): [col0_re, col0_im, col1_re, col1_im]
      data: decodeArray(cplx([1, 2], [1, 0, 0, 2])),
      coherence: decodeArray(real([1, 2], [0.9, 0.7])),  // (Nf=1, Nout=2)
      chIn, nChannels: 3,
    },
  }];
}

test('R4 tf 3-channel chIn=0: input channel (ch_0) draws NO line', () => {
  const m = buildPlotModel({ view: 'tf', tfPlotType: 'real', sets: tf3ch(0), visible: [vis(0, 0, 'on')] });
  expect(m.lines).toHaveLength(0);   // ch_0 IS the input → dropped
});

test('R4 tf 3-channel chIn=0: ch_1 → column 0, ch_2 → column 1', () => {
  // ch_1 maps to column 0 (re=1); ch_2 maps to column 1 (im=2).
  const m1 = buildPlotModel({ view: 'tf', tfPlotType: 'real', sets: tf3ch(0), visible: [vis(0, 1, 'on')] });
  expect(m1.lines).toHaveLength(1);
  expect(m1.lines[0].y[0]).toBeCloseTo(1, 9);   // Re(col0) = 1
  const m2 = buildPlotModel({ view: 'tf', tfPlotType: 'imag', sets: tf3ch(0), visible: [vis(0, 2, 'on')] });
  expect(m2.lines).toHaveLength(1);
  expect(m2.lines[0].y[0]).toBeCloseTo(2, 9);   // Im(col1) = 2
});

test('R4 tf 3-channel chIn=0: all three channels visible → 2 lines, input absent', () => {
  const m = buildPlotModel({
    view: 'tf', tfPlotType: 'real', sets: tf3ch(0),
    visible: [vis(0, 0, 'on'), vis(0, 1, 'on'), vis(0, 2, 'on')],
  });
  expect(m.lines).toHaveLength(2);              // ch_0 dropped; ch_1, ch_2 remain
  expect(m.lines[0].y[0]).toBeCloseTo(1, 9);    // ch_1 → col0
  expect(m.lines[1].y[0]).toBeCloseTo(0, 9);    // ch_2 → col1 (Re=0)
});

test('R4 tf 3-channel chIn=1: outputs [ch_0, ch_2] remap around the gap', () => {
  // chIn=1 → tf_data columns are [ch_0, ch_2]. ch_0 → col0, ch_2 → col1,
  // ch_1 (the input) → no line.
  const sets = tf3ch(1);
  const m0 = buildPlotModel({ view: 'tf', tfPlotType: 'real', sets, visible: [vis(0, 0, 'on')] });
  expect(m0.lines).toHaveLength(1);
  expect(m0.lines[0].y[0]).toBeCloseTo(1, 9);   // ch_0 → col0 (re=1)
  const m1 = buildPlotModel({ view: 'tf', tfPlotType: 'real', sets, visible: [vis(0, 1, 'on')] });
  expect(m1.lines).toHaveLength(0);             // ch_1 IS the input → no line
  const m2 = buildPlotModel({ view: 'tf', tfPlotType: 'imag', sets, visible: [vis(0, 2, 'on')] });
  expect(m2.lines).toHaveLength(1);
  expect(m2.lines[0].y[0]).toBeCloseTo(2, 9);   // ch_2 → col1 (im=2)
});

test('R4 coherence overlay uses the SAME out/in remap (input dropped)', () => {
  // coherence is (Nf, Nout) too: col0=0.9 (ch_1), col1=0.7 (ch_2).
  const sets = tf3ch(0);
  const m = buildPlotModel({
    view: 'tf', tfPlotType: 'mag', coherence: true, sets,
    visible: [vis(0, 0, 'on'), vis(0, 1, 'on'), vis(0, 2, 'on')],
  });
  const coh = m.lines.filter(l => l.yAxis === 'right');
  expect(coh).toHaveLength(2);                  // input has no coherence line
  expect(coh[0].y[0]).toBeCloseTo(0.9, 9);      // ch_1 → col0
  expect(coh[1].y[0]).toBeCloseTo(0.7, 9);      // ch_2 → col1
});

// ── x(iω) display transform (round-6 Qt-parity Scaling tool) ────────────────

test('iwFactor: (iω)^p is an exact 90° rotation × ω^p; DC → 0 for p≠0', () => {
  expect(iwFactor(5, 0)).toEqual([1, 0]);       // identity
  const w = 2 * Math.PI * 2;                     // f=2 → ω=4π
  const [r1, i1] = iwFactor(2, 1);               // (iω)^1 = iω = (0, ω)
  expect(r1).toBeCloseTo(0, 9);
  expect(i1).toBeCloseTo(w, 9);
  const [r2, i2] = iwFactor(2, 2);               // (iω)^2 = -ω²
  expect(r2).toBeCloseTo(-w * w, 6);
  expect(i2).toBeCloseTo(0, 9);
  const [rm, im] = iwFactor(2, -1);              // (iω)^-1 = -i/ω = (0, -1/ω)
  expect(rm).toBeCloseTo(0, 9);
  expect(im).toBeCloseTo(-1 / w, 9);
  expect(iwFactor(0, 1)).toEqual([0, 0]);        // DC differentiate → 0
  expect(iwFactor(0, -1)).toEqual([0, 0]);       // DC integrate → 0
});

test('differentiateUnit: shifts a unit along the /sⁿ derivative ladder', () => {
  expect(differentiateUnit('m', 0)).toBe('m');
  expect(differentiateUnit('m', 1)).toBe('m/s');
  expect(differentiateUnit('m', 2)).toBe('m/s²');
  expect(differentiateUnit('m/s²', -1)).toBe('m/s');
  expect(differentiateUnit('m/s²', -2)).toBe('m');
  expect(differentiateUnit('m', -1)).toBe('m·s');
  expect(differentiateUnit('N', 1)).toBe('N/s');
});

test('frequency FFT honours the x(iω) display power (linear magnitude)', () => {
  const w = 2 * Math.PI * 2;                     // f=2 → ω
  const sets: SetArrays[] = [{
    setId: 0, iwPower: 1,
    freq: { axis: Float64Array.from([2]), data: decodeArray(cplx([1, 1], [1, 0])) }, // H=1
  }];
  const m = buildPlotModel({
    view: 'frequency', freqMode: 'fft', sets, visible: [vis(0, 0, 'on')], yScale: 'lin',
  });
  expect(m.lines[0].y[0]).toBeCloseTo(w, 6);     // |iω·1| = ω
});

test('frequency FFT DC bin collapses to 0 under x(iω) power', () => {
  const sets: SetArrays[] = [{
    setId: 0, iwPower: 1,
    freq: { axis: Float64Array.from([0, 2]), data: decodeArray(cplx([2, 1], [1, 0, 1, 0])) },
  }];
  const m = buildPlotModel({
    view: 'frequency', freqMode: 'fft', sets, visible: [vis(0, 0, 'on')], yScale: 'lin',
  });
  expect(m.lines[0].y[0]).toBeCloseTo(0, 12);    // DC → 0
});

test('x(iω) power moves the FFT unit label up the ladder (m → m/s²)', () => {
  const mk = (p: number): SetArrays[] => [{
    setId: 0, iwPower: p, units: ['m'],
    freq: { axis: Float64Array.from([2]), data: decodeArray(cplx([1, 1], [1, 0])) },
  }];
  const label = (p: number) => buildPlotModel({
    view: 'frequency', freqMode: 'fft', sets: mk(p), visible: [vis(0, 0, 'on')], yScale: 'lin',
  }).yLabel;
  expect(label(0)).toBe('Magnitude (m)');
  expect(label(1)).toBe('Magnitude (m/s)');
  expect(label(2)).toBe('Magnitude (m/s²)');
});

test('PSD ignores the x(iω) display power (value and label unchanged)', () => {
  const sets: SetArrays[] = [{
    setId: 0, iwPower: 2, units: ['m'],
    psd: { axis: Float64Array.from([0, 1]), data: decodeArray(real([1, 2], [10, 100])) },
  }];
  const m = buildPlotModel({
    view: 'frequency', freqMode: 'power', sets, visible: [vis(0, 0, 'on')], yScale: 'lin',
  });
  expect(Array.from(m.lines[0].y)).toEqual([10, 100]);   // no iω scaling
  expect(m.yLabel).toBe('Power spectrum (m²)');          // unit not differentiated
});

test('TF magnitude honours x(iω) power and the ratio unit follows the numerator', () => {
  // 2-channel measured TF, chIn=0 → 1 output column. H = 1+0i at f=2.
  const sets: SetArrays[] = [{
    setId: 0, iwPower: 1, units: ['N', 'm/s²'],   // in=N (ch0), out=m/s² (ch1)
    tf: {
      axis: Float64Array.from([2]),
      data: decodeArray(cplx([1, 1], [1, 0])),
      chIn: 0, nChannels: 2,
    },
  }];
  const w = 2 * Math.PI * 2;
  const m = buildPlotModel({
    view: 'tf', tfPlotType: 'mag', sets, visible: [vis(0, 1, 'on')], yScale: 'lin',
  });
  expect(m.lines[0].y[0]).toBeCloseTo(w, 6);              // |iω·H|
  // numerator m/s² differentiated once → m/s³; ratio (m/s³)/N.
  expect(m.yLabel).toBe('|H| ((m/s³)/N)');
});

describe('acoustic display', () => {
  const axis = Float64Array.from([0, 50, 100, 150, 200, 250, 300, 350, 400, 450, 500, 550, 600, 650, 700, 750]);
  const D = 1e-4;     // Pa²/Hz after enbw
  const enbw = 1.5;
  const pa = (extra: Partial<SetArrays> = {}): SetArrays => ({
    setId: 0,
    psd: {
      axis,
      data: decodeArray(real([1, axis.length], Array.from(axis, () => D * enbw))),
      enbw,
    },
    units: ['Pa'],
    ...extra,
  });
  const idx100 = 2;

  test('density Z: dB re (20 µPa)²/Hz', () => {
    const m = buildPlotModel({ view: 'frequency', freqMode: 'density', sets: [pa()], visible: [vis(0, 0, 'on')] });
    expect(m.lines[0].y[idx100]).toBeCloseTo(10 * Math.log10(D / P_REF ** 2), 9);
    expect(m.yLabel).toBe('PSD (dB re (20 µPa)²/Hz)');
  });

  test('density A: 100 Hz is 19.145 dB lower; label says (A)', () => {
    const z = buildPlotModel({ view: 'frequency', freqMode: 'density', sets: [pa()], visible: [vis(0, 0, 'on')] });
    const a = buildPlotModel({
      view: 'frequency', freqMode: 'density', weighting: 'A', sets: [pa()], visible: [vis(0, 0, 'on')],
    });
    expect(z.lines[0].y[idx100] - a.lines[0].y[idx100]).toBeCloseTo(19.145, 2);
    expect(a.yLabel).toBe('PSD (dB(A) re (20 µPa)²/Hz)');
  });

  test('FFT and power labels', () => {
    const fftSet: SetArrays = {
      setId: 0, units: ['Pa'],
      freq: { axis: Float64Array.from([100]), data: decodeArray(cplx([1, 1], [3, 4])) },
    };
    const f = buildPlotModel({ view: 'frequency', freqMode: 'fft', weighting: 'C', sets: [fftSet], visible: [vis(0, 0, 'on')] });
    expect(f.yLabel).toBe('Magnitude (dB(C) re 20 µPa)');
    expect(f.lines[0].y[0]).toBeCloseTo(20 * Math.log10(5 / P_REF) + weightingDb(100, 'C'), 9);
    const p = buildPlotModel({ view: 'frequency', freqMode: 'power', sets: [pa()], visible: [vis(0, 0, 'on')] });
    expect(p.yLabel).toBe('Power spectrum (dB re 20 µPa)');
  });

  test('non-Pa weighted labels insert the weighting', () => {
    const v = pa({ units: ['V'], unitsAreVolts: true });
    const db = buildPlotModel({ view: 'frequency', freqMode: 'density', weighting: 'A', sets: [v], visible: [vis(0, 0, 'on')] });
    expect(db.yLabel).toBe('PSD (V²/Hz, dB, A-weighted)');
    const lin = buildPlotModel({ view: 'frequency', freqMode: 'density', weighting: 'A', yScale: 'lin', sets: [v], visible: [vis(0, 0, 'on')] });
    expect(lin.yLabel).toBe('PSD (V²/Hz, A-weighted)');
    const un = buildPlotModel({ view: 'frequency', freqMode: 'density', sets: [v], visible: [vis(0, 0, 'on')] });
    expect(un.yLabel).toBe('PSD (V²/Hz, dB)');
  });

  test('Pa in linear scale is not dB SPL', () => {
    const m = buildPlotModel({ view: 'frequency', freqMode: 'density', yScale: 'lin', sets: [pa()], visible: [vis(0, 0, 'on')] });
    expect(m.yLabel).toBe('PSD (Pa²/Hz)');
    expect(m.lines[0].y[idx100]).toBeCloseTo(D, 12);
  });

  test('mixed units keep plain dB', () => {
    const a = pa();
    const b = { ...pa(), setId: 1, units: ['V'], unitsAreVolts: true };
    const m = buildPlotModel({
      view: 'frequency', freqMode: 'density', sets: [a, b], visible: [vis(0, 0, 'on'), vis(1, 0, 'on')],
    });
    expect(m.yLabel).not.toContain('20 µPa');
    expect(m.lines[0].y[idx100]).toBeCloseTo(10 * Math.log10(D), 9);
  });

  test('weighting does not break autofit', () => {
    const m = buildPlotModel({
      view: 'frequency', freqMode: 'density', weighting: 'A', sets: [pa()], visible: [vis(0, 0, 'on')],
    });
    const [lo, hi] = dataExtent(m.lines, 'y', 'left');
    expect(Number.isFinite(lo) && Number.isFinite(hi)).toBe(true);
  });

  test('octave bands in power mode add a role:bands step line', () => {
    const m = buildPlotModel({
      view: 'frequency', freqMode: 'power', bands: 'octave', sets: [pa()], visible: [vis(0, 0, 'on')],
    });
    expect(m.lines).toHaveLength(2);
    const b = m.lines[1];
    expect(b.role).toBe('bands');
    expect(b.dbY).toBe(true);
    expect(b.width).toBe(2.5);
    const dens = Float64Array.from(axis, () => D);
    const rows = bandLevels(axis, dens, 'octave', 'Z');
    expect(b.x).toHaveLength(2 * rows.length);
    expect(b.y).toHaveLength(2 * rows.length);
    rows.forEach((r, k) => {
      expect(b.x[2 * k]).toBe(r.lower);
      expect(b.x[2 * k + 1]).toBe(r.upper);
      expect(b.y[2 * k]).toBeCloseTo(10 * Math.log10(r.power / P_REF ** 2), 9);
      expect(b.y[2 * k + 1]).toBe(b.y[2 * k]);
    });
  });

  test('density-mode bands are per Hz', () => {
    const m = buildPlotModel({
      view: 'frequency', freqMode: 'density', bands: 'octave', sets: [pa()], visible: [vis(0, 0, 'on')],
    });
    const rows = bandLevels(axis, Float64Array.from(axis, () => D), 'octave', 'Z');
    expect(m.lines[1].y[0]).toBeCloseTo(10 * Math.log10(rows[0].power / (rows[0].upper - rows[0].lower) / P_REF ** 2), 9);
  });

  test('overlays: false draws no band line', () => {
    const m = buildPlotModel({
      view: 'frequency', freqMode: 'power', bands: 'octave', overlays: false, sets: [pa()], visible: [vis(0, 0, 'on')],
    });
    expect(m.lines).toHaveLength(1);
  });
});

test('a visible line\'s width reaches the time, frequency and TF lines; coherence keeps 1', () => {
  // The tray's ⋯ pop-up picks a weight per line (2026-11-27); App passes it as
  // `width`. An absent width keeps the long-standing 1.5 px.
  const bold: VisibleLine = { ...vis(0, 1, 'on', '#dc2626'), width: 2.5 };
  const sets: SetArrays[] = [{
    setId: 0,
    time: { axis: Float64Array.from([0, 1]), data: decodeArray(real([2, 2], [10, 20, 11, 21])) },
    freq: { axis: Float64Array.from([1, 2]), data: decodeArray(cplx([2, 2], [1, 0, 2, 0, 3, 0, 4, 0])) },
    tf: {
      axis: Float64Array.from([10, 20]),
      data: decodeArray(cplx([2, 1], [1, 0, 1, 0])),
      coherence: decodeArray(real([2, 1], [0.9, 0.8])),
      chIn: 0, nChannels: 2,
    },
  }];
  const time = buildPlotModel({ view: 'time', sets, visible: [bold, vis(0, 0, 'on')] });
  expect(time.lines.map((l) => l.width)).toEqual([2.5, 1.5]);
  const freq = buildPlotModel({ view: 'frequency', freqMode: 'fft', sets, visible: [bold] });
  expect(freq.lines[0].width).toBe(2.5);
  for (const tfPlotType of ['mag', 'phase', 'nyquist'] as const) {
    const tf = buildPlotModel({ view: 'tf', tfPlotType, coherence: true, sets, visible: [bold] });
    expect(tf.lines.find((l) => l.yAxis === 'left')!.width).toBe(2.5);
  }
  const coh = buildPlotModel({ view: 'tf', tfPlotType: 'mag', coherence: true, sets, visible: [bold] })
    .lines.find((l) => l.yAxis === 'right')!;
  expect(coh.width).toBe(1);
});

test('axis quantities: time, frequency, tf phase, Nyquist', () => {
  const sets: SetArrays[] = [{
    setId: 0,
    time: { axis: Float64Array.from([0, 1]), data: decodeArray(real([2, 1], [1, 2])) },
    freq: { axis: Float64Array.from([0, 1]), data: decodeArray(cplx([2, 1], [1, 0, 2, 0])), nChannels: 1 },
    tf: { axis: Float64Array.from([50]), data: decodeArray(cplx([1, 1], [0, 1])), chIn: 0, nChannels: 2 },
  } as SetArrays];
  const vis0 = [vis(0, 0, 'on')];
  expect(buildPlotModel({ view: 'time', sets, visible: vis0 }).xQuantity).toBe('time');
  expect(buildPlotModel({ view: 'frequency', freqMode: 'fft', sets, visible: vis0 }).xQuantity).toBe('freq');
  const ph = buildPlotModel({ view: 'tf', tfPlotType: 'phase', sets, visible: [vis(0, 1, 'on')] });
  expect(ph.xQuantity).toBe('freq');
  expect(ph.yQuantity).toBe('phase');
  const ny = buildPlotModel({ view: 'tf', tfPlotType: 'nyquist', sets, visible: [vis(0, 1, 'on')], freqRange: null });
  expect(ny.xQuantity).toBeUndefined();
  expect(ny.yQuantity).toBeUndefined();
});
