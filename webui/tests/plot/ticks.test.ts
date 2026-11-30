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
  const pos = s.log
    ? (v: number) => ((Math.log10(v) - Math.log10(lo)) / (Math.log10(hi) - Math.log10(lo))) * s.length
    : (v: number) => ((v - lo) / (hi - lo)) * s.length;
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
  test('ms only when the whole window is within 0.1 s of zero, at any length or level', () => {
    const t = axisTicks(spec({ domain: [0, 0.05], length: 1000, quantity: 'time' }));
    expect(t.unit).toBe('ms');
    expect(t.major.map((m) => m.text)).toEqual(['0','5','10','15','20','25','30','35','40','45','50']);
    const s = axisTicks(spec({ domain: [0, 2], length: 1000, quantity: 'time' }));
    expect(s.unit).toBeUndefined();
    expect(s.major.map((m) => m.text)).toEqual(['0','0.2','0.4','0.6','0.8','1','1.2','1.4','1.6','1.8','2']);
    const unit = (domain: [number, number], over: Partial<AxisSpec> = {}) =>
      axisTicks(spec({ domain, length: 600, quantity: 'time', ...over })).unit;
    expect(unit([0, 0.002])).toBe('ms');
    expect(unit([0, 0.099])).toBe('ms');
    expect(unit([-0.05, 0.05])).toBe('ms');
    expect(unit([0.05, 0.099])).toBe('ms');
    // The boundary: a window reaching 0.1 s from zero stays in s.
    expect(unit([0, 0.1])).toBeUndefined();
    expect(unit([-0.1, 0.05])).toBeUndefined();
    // A short window far from zero stays in s: 25, 25.01 …, not 25000 … ms.
    expect(unit([0.2, 0.3])).toBeUndefined();
    expect(unit([0.5, 0.55])).toBeUndefined();
    const far = axisTicks(spec({ domain: [25, 25.08], length: 600, quantity: 'time' }));
    expect(far.unit).toBeUndefined();
    expect(far.major[0].text).toBe('25');
    expect(['25.01', '25.02']).toContain(far.major[1].text);
    expect(unit([1234.5, 1234.58])).toBeUndefined();
    // The unit is a property of the window, so a figure and the screen agree.
    for (const length of [120, 300, 1500]) for (const level of GRID_LEVELS) for (const orient of ['x', 'y'] as const) {
      expect(unit([0, 0.08], { length, level, orient })).toBe('ms');
      expect(unit([-0.05, 0.05], { length, level, orient })).toBe('ms');
      expect(unit([0, 0.5], { length, level, orient })).toBeUndefined();
      expect(unit([25, 25.08], { length, level, orient })).toBeUndefined();
    }
  });
  test('a given step is used instead of choosing one, and the chosen step is returned', () => {
    const auto = axisTicks(spec({ domain: [0, 1], length: 400 }));
    expect(auto.step).toBe(0.2);
    const t = axisTicks(spec({ domain: [0, 1], length: 400, step: 0.25 }));
    expect(t.step).toBe(0.25);
    expect(t.major.map((m) => m.v)).toEqual([0, 0.25, 0.5, 0.75, 1]);
    // In data units, whatever the printed unit.
    const k = axisTicks(spec({ domain: [0, 24000], length: 1000, quantity: 'freq', step: 5000 }));
    expect(k.unit).toBe('kHz');
    expect(k.major.map((m) => m.text)).toEqual(['0','5','10','15','20']);
    expect(k.step).toBe(5000);
    const ms = axisTicks(spec({ domain: [0, 0.05], length: 1000, quantity: 'time', step: 0.01 }));
    expect(ms.major.map((m) => m.text)).toEqual(['0','10','20','30','40','50']);
    expect(ms.step).toBeCloseTo(0.01, 12);
    // Ignored by a log axis of a decade or more, which has no single step.
    expect(axisTicks(spec({ domain: [1000, 24000], log: true, step: 7 })).step).toBeUndefined();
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

describe('axisTicks log', () => {
  const f = (over: Partial<AxisSpec>) => spec({ log: true, length: 1000, quantity: 'freq', ...over });
  test('auto: 1–24 kHz on 1000 px labels 1, 2, 5, 10, 20 kHz, grid at 3–9', () => {
    const t = axisTicks(f({ domain: [1000, 24000] }));
    expect(t.unit).toBe('kHz');
    expect(t.major.map((m) => m.text)).toEqual(['1','2','5','10','20']);
    expect(t.minor).toEqual([3000, 4000, 6000, 7000, 8000, 9000]);
  });
  test('coarser: decades only, no lines between', () => {
    const t = axisTicks(f({ domain: [1000, 24000], level: -1 }));
    expect(t.major.map((m) => m.text)).toEqual(['1','10']);
    expect(t.minor).toEqual([]);
  });
  test('finer: every 1–9 that fits', () => {
    const wide = axisTicks(f({ domain: [1000, 24000], level: 1 }));
    expect(wide.major.map((m) => m.text)).toEqual(['1','2','3','4','5','6','7','8','9','10','20']);
    const s = f({ domain: [1000, 24000], length: 300, level: 1 });
    const narrow = axisTicks(s);
    expect(narrow.major.map((m) => m.text)).toEqual(expect.arrayContaining(['1','2','5','10','20']));
    expect(narrow.major.map((m) => m.text)).not.toContain('9');
    expect(overlaps(narrow, s)).toBe(false);
  });
  test('finest adds lines at 1.5–4.5', () => {
    const t = axisTicks(f({ domain: [1000, 24000], level: 2 }));
    expect(t.minor).toEqual(expect.arrayContaining([1500, 2500, 3500, 4500, 15000]));
  });
  test('three decades in kHz keep their own decimals', () => {
    expect(axisTicks(f({ domain: [24, 24000] })).major.map((m) => m.text))
      .toEqual(['0.05','0.1','0.2','0.5','1','2','5','10','20']);
  });
  test('a window under one decade uses linear steps, coarser too', () => {
    expect(axisTicks(f({ domain: [1000, 3000] })).major.map((m) => m.v))
      .toEqual([1000, 1200, 1400, 1600, 1800, 2000, 2200, 2400, 2600, 2800, 3000]);
    expect(axisTicks(f({ domain: [2000, 15000] })).major.map((m) => m.text))
      .toEqual(['2','4','6','8','10','12','14']);
    expect(axisTicks(f({ domain: [1000, 3000], level: -1 })).major.length).toBeGreaterThanOrEqual(2);
  });
  test('five decades on a short y', () => {
    const s = f({ domain: [0.24, 24000], length: 150, orient: 'y' });
    const t = axisTicks(s);
    expect(overlaps(t, s)).toBe(false);
    expect(t.minor.length).toBeGreaterThan(0);
    expect(t.minor.every((v) => [2, 5].includes(Math.round(v / 10 ** Math.floor(Math.log10(v)))))).toBe(true);
  });
  test('a vanishingly narrow window returns promptly, log or linear', () => {
    const cases: AxisSpec[] = [
      f({ domain: [1000, 1000 * (1 + 7e-13)] }),
      spec({ log: false, domain: [1000, 1000 + 2.3e-13], quantity: 'freq' }),
    ];
    for (const c of cases) {
      const t0 = performance.now();
      const t = axisTicks(c);
      expect(performance.now() - t0).toBeLessThan(1000);
      expect(t.major.length).toBeGreaterThanOrEqual(1);
      expect(overlaps(t, c)).toBe(false);
    }
  });
  test('a sub-decade window is cheap to tick', () => {
    const c = f({ domain: [1000, 9999], length: 1500 });
    const t0 = performance.now();
    for (let i = 0; i < 200; i++) axisTicks(c);
    expect(performance.now() - t0).toBeLessThan(200);
  });
  test('labels never overlap over random log axes', () => {
    let seed = 987654321;
    const rnd = () => ((seed = (seed * 1664525 + 1013904223) % 4294967296) / 4294967296);
    const quantities = [undefined, 'freq', 'time'] as const;
    for (let i = 0; i < 500; i++) {
      const lo = 10 ** (-2 + rnd() * 6);
      const ratio = 10 ** (Math.log10(1.5) + rnd() * (6 - Math.log10(1.5)));
      const s = spec({
        domain: [lo, lo * ratio], log: true, length: 40 + rnd() * 1460,
        orient: rnd() < 0.5 ? 'x' : 'y',
        level: GRID_LEVELS[Math.floor(rnd() * 4)],
        quantity: quantities[Math.floor(rnd() * 3)],
      });
      const t = axisTicks(s);
      const id = JSON.stringify(s.domain) + ' ' + s.length + ' ' + s.level;
      expect(t.major.length, id).toBeGreaterThanOrEqual(1);
      for (let j = 1; j < t.major.length; j++) expect(t.major[j].v, id).toBeGreaterThan(t.major[j - 1].v);
      for (let j = 1; j < t.minor.length; j++) expect(t.minor[j], id).toBeGreaterThan(t.minor[j - 1]);
      const majors = new Set(t.major.map((m) => m.v));
      for (const v of t.minor) expect(majors.has(v), id).toBe(false);
      expect(overlaps(t, s), id).toBe(false);
    }
  });
});

describe('axisTicks extreme values', () => {
  test('tick text below 1e-100 never throws', () => {
    const cases: AxisSpec[] = [
      spec({ domain: [0, 1e-103], quantity: 'time' }),
      spec({ domain: [0, 1e-120], quantity: 'time', orient: 'y' }),
      spec({ domain: [1e-101, 3e-101], quantity: 'time', level: 2 }),
      spec({ domain: [1e-110, 1e-100], log: true, quantity: 'freq' }),
      spec({ domain: [1e-105, 1], log: true, level: 2 }),
      spec({ domain: [1e-200, 1e-150], log: true, orient: 'y', level: -1 }),
      spec({ domain: [2e-105, 5e-105], log: true }),
    ];
    for (const c of cases) {
      const id = JSON.stringify(c.domain) + ' ' + c.quantity + ' ' + c.log;
      let t: AxisTicks | undefined;
      expect(() => { t = axisTicks(c); }, id).not.toThrow();
      expect(t!.major.length, id).toBeGreaterThanOrEqual(1);
      expect(t!.major.every((m) => m.text.length > 0 && !m.text.includes('NaN')), id).toBe(true);
    }
    // A decade label far below 1e-100 still names its decade.
    const d = axisTicks(spec({ domain: [1e-110, 1e-100], log: true, length: 2000 }));
    expect(d.major.map((m) => m.text)).toContain('1e-105');
  });
});

describe('axisTicks thinned decades', () => {
  test('every decade in the domain is a label or a grid line, at every level', () => {
    const cases: AxisSpec[] = [
      spec({ domain: [1e-5, 1e3], log: true, length: 300 }),
      spec({ domain: [1, 1000], log: true, length: 84 }),
      spec({ domain: [1e-3, 1e6], log: true, length: 100, orient: 'y' }),
    ];
    for (const c of cases) for (const level of GRID_LEVELS) {
      const s = { ...c, level };
      const t = axisTicks(s);
      const id = JSON.stringify(s.domain) + ' ' + s.length + ' ' + level;
      const lines = [...t.major.map((m) => m.v), ...t.minor];
      for (let e = Math.ceil(Math.log10(s.domain[0])); e <= Math.floor(Math.log10(s.domain[1])); e++) {
        const dec = Number(`1e${e}`);
        expect(lines.some((v) => Math.abs(v - dec) <= dec * 1e-9), id + ' 1e' + e).toBe(true);
      }
      // The labels really were thinned (else this test proves nothing).
      if (level === 0) expect(t.major.filter((m) => /^(1|10*|0\.0*1)$/.test(m.text)).length, id)
        .toBeLessThan(Math.floor(Math.log10(s.domain[1])) - Math.ceil(Math.log10(s.domain[0])) + 1);
      for (let j = 1; j < t.minor.length; j++) expect(t.minor[j], id).toBeGreaterThan(t.minor[j - 1]);
      expect(t.minor.some((v) => t.major.some((m) => m.v === v)), id).toBe(false);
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
