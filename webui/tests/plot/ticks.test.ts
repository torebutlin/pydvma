import { describe, expect, test } from 'vitest';
import {
  axisLabel, axisTicks, GRID_LEVELS, monoMeasure,
  type AxisSpec, type AxisTicks, type GridLevel,
} from '../../src/lib/plot/ticks';

const spec = (over: Partial<AxisSpec>): AxisSpec => ({
  domain: [0, 1], log: false, length: 400, orient: 'x', fontSize: 10,
  measure: monoMeasure(10), level: 0, ...over,
});

/** True when any adjacent pair of major labels breaks the fit rule. */
function overlaps(t: AxisTicks, s: AxisSpec): boolean {
  const [lo, hi] = s.domain;
  const pos = (v: number) => ((v - lo) / (hi - lo)) * s.length;
  for (let i = 1; i < t.major.length; i++) {
    const a = t.major[i - 1], b = t.major[i];
    const d = Math.abs(pos(b.v) - pos(a.v));
    const need = s.orient === 'x'
      ? (s.measure(a.text) + s.measure(b.text)) / 2 + s.fontSize
      : s.fontSize * 1.5;
    if (d < need - 1e-9) return true;
  }
  return false;
}

describe('axisTicks linear', () => {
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
    let seed = 12345;
    const rnd = () => ((seed = (seed * 1664525 + 1013904223) % 4294967296) / 4294967296);
    const quantities = [undefined, 'freq', 'time', 'phase'] as const;
    for (let i = 0; i < 500; i++) {
      const lo = -1e4 + rnd() * 2e4;
      const span = 10 ** (-3 + rnd() * 8);
      const s = spec({
        domain: [lo, lo + span], length: 40 + rnd() * 1460,
        orient: rnd() < 0.5 ? 'x' : 'y',
        level: GRID_LEVELS[Math.floor(rnd() * 4)],
        quantity: quantities[Math.floor(rnd() * 4)],
      });
      const t = axisTicks(s);
      expect(t.major.length).toBeGreaterThanOrEqual(1);
      for (let j = 1; j < t.major.length; j++) expect(t.major[j].v).toBeGreaterThan(t.major[j - 1].v);
      // Overlap is judged in the printed unit: positions are unit-invariant, widths come from the text.
      expect(overlaps(t, s), JSON.stringify(s.domain) + ' ' + s.length).toBe(false);
    }
  });
});

describe('axisTicks non-finite domains', () => {
  test('a non-finite or overflowing domain gives a bare axis promptly', () => {
    for (const domain of [[0, Infinity], [-Infinity, 0], [NaN, 1], [-Number.MAX_VALUE, Number.MAX_VALUE]] as const) {
      for (const quantity of [undefined, 'phase'] as const) {
        const t = axisTicks(spec({ domain, quantity }));
        expect(t.major).toEqual([]);
        expect(t.minor).toEqual([]);
      }
    }
  });
});

describe('axisLabel', () => {
  test('swaps the unit only where it applies', () => {
    expect(axisLabel('Frequency (Hz)', 'kHz')).toBe('Frequency (kHz)');
    expect(axisLabel('Time (s)', 'ms')).toBe('Time (ms)');
    expect(axisLabel('Frequency (Hz)', undefined)).toBe('Frequency (Hz)');
    expect(axisLabel('Real', 'kHz')).toBe('Real');
  });
});
