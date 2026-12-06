import { describe, expect, it } from 'vitest';
import {
  figureStamp, overlapChartFigure, overlapEvidenceFigure, overlapStackFigure, STACK_CHARTS, WHISKER_PX,
} from '../../src/lib/export/overlapFigure';
import { printFigureSvg, type PrintFigureInput } from '../../src/lib/export/printFigure';
import { FIGURE_FONT_METRICS } from '../../src/lib/export/fonts/figureFontMetrics';
import { POOLED_INK } from '../../src/lib/overlap/charts';
import { curveKey, peaksCaption } from '../../src/lib/overlap/evidence';
import { REGIME_FILL } from '../../src/lib/overlap/format';
import type { OverlapEvidence, OverlapLine, Regime } from '../../src/lib/overlap/types';
import { makeInputs, makeLine, makeResult } from '../overlap/helpers';

const N = 4;
const F = (a: number[]) => Float64Array.from(a);

/** A line with values in every band of every chart (no mass unless `over` gives one). */
function full(label: string, over: Partial<OverlapLine> = {}): OverlapLine {
  const v = (x: number) => F(Array(N).fill(x));
  const curveF = F(Array.from({ length: 200 }, (_, i) => 850 + i * 25));
  return makeLine(N, {
    label,
    eta: v(0.01), etaLo: v(0.008), etaHi: v(0.012), etaDecay: v(0.011), etaFit: v(0.009),
    m: v(2), mLo: v(1.5), mHi: v(3), mVar: v(2.1), mReim: v(1.8), nPeaks: v(0.05), nFit: v(0.06),
    n: v(0.1), nLo: v(0.08), nHi: v(0.12), nVar: v(0.1), nReim: v(0.11),
    yDirDb: v(-40), curveF, curveDb: F(Array.from(curveF, (f) => -40 + 5 * Math.sin(f / 300))),
    ...over,
  });
}

describe('overlapStackFigure', () => {
  it('stacks mobility, eta, m and spacing, and the mass when some line has one', () => {
    const r = makeResult([full('a'), full('b')]);
    const f = overlapStackFigure(r, makeInputs(r.lines), 'eta', 0, 160);
    expect(f.kind).toBe('stack');
    expect(f.panes).toHaveLength(4);
    expect(f.panes.map((p) => p.model.yLabel)).toEqual(['|Y| (dB)', 'η', 'm', 'spacing 1/n (Hz)']);
    const withMass = makeResult([full('a', { M: F([0.5, NaN, NaN, NaN]), MLo: F([0.4, NaN, NaN, NaN]),
      MHi: F([0.6, NaN, NaN, NaN]) }), full('b')]);
    const g = overlapStackFigure(withMass, makeInputs(withMass.lines), 'eta', 0, 160);
    expect(g.panes).toHaveLength(5);
    expect(g.panes[4].model.yLabel).toBe('M (kg)');
    expect(STACK_CHARTS).toEqual(['mobility', 'eta', 'm', 'spacing', 'mass']);
    // Both print, every pane on the result's band range on a log x axis.
    for (const fig of [f, g]) {
      const out = printFigureSvg(fig);
      expect(out.frames).toHaveLength(fig.panes.length);
      for (const p of fig.panes) {
        expect(p.model.xScale).toBe('log');
        expect(p.model.xRange).toEqual([r.fLo[0], r.fHi[N - 1]]);
      }
    }
  });
  it('the line legend holds the labels in their colours; the pooled line comes first in ink', () => {
    const lines = [full('a'), full('b')];
    const each = makeResult(lines);
    const f = overlapStackFigure(each, makeInputs(lines, ['#111111', '#222222']), 'eta', 0, 160);
    expect(f.legend!.placement).toEqual({ kind: 'best' });
    expect(f.legend!.entries.map((e) => [e.label, e.color, e.style, e.faded]))
      .toEqual([['a', '#111111', 'line', false], ['b', '#222222', 'line', false]]);
    const pooled = makeResult(lines, full('pooled'));
    const g = overlapStackFigure(pooled, makeInputs(lines, ['#111111', '#222222']), 'eta', 'pooled', 160);
    expect(g.legend!.entries.map((e) => [e.label, e.color, e.faded]))
      .toEqual([['pooled', POOLED_INK, false], ['a', '#111111', true], ['b', '#222222', true]]);
    expect(() => printFigureSvg(g)).not.toThrow();
  });
  it('clamps the width as Save Figure does', () => {
    const r = makeResult([full('a')]);
    expect(overlapStackFigure(r, makeInputs(r.lines), 'eta', 0, 10).widthMm).toBe(40);
  });
});

describe('overlapChartFigure', () => {
  it('is null for a chart that only has a note (the mass chart with no mass)', () => {
    const r = makeResult([full('a')]);
    expect(overlapChartFigure('mass', r, makeInputs(r.lines), 'eta', 0, 160)).toBeNull();
    for (const id of ['mobility', 'eta', 'm', 'spacing'] as const) {
      const f = overlapChartFigure(id, r, makeInputs(r.lines), 'eta', 0, 160);
      expect(f).not.toBeNull();
      expect(f!.kind).toBe('default');
      expect(f!.legend!.entries[0].style).toBe(id === 'mobility' ? 'line' : 'dot');
      expect(() => printFigureSvg(f!)).not.toThrow();
    }
  });
  it("the m chart's open end runs to the top of the pane's y range", () => {
    const L = full('a', { mLowerBound: [true, false, false, false], mHi: F([NaN, Infinity, 3, 3]) });
    const r = makeResult([L]);
    const f = overlapChartFigure('m', r, makeInputs(r.lines), 'eta', 0, 160)!;
    const m = f.panes[0].model;
    const whiskers = m.lines.filter((l) => l.width === WHISKER_PX);
    expect(whiskers.length).toBe(N);
    const top = m.yRange![1];
    const open = whiskers.filter((w) => Math.max(w.y[0], w.y[1]) === top);
    expect(open.map((w) => w.x[0])).toEqual([r.fc[0], r.fc[1]]);   // lower bound, infinite mHi
    for (const w of whiskers.filter((x) => !open.includes(x))) expect(Math.max(w.y[0], w.y[1])).toBe(3);
    // The dashed m = 1 line spans the x range.
    const ref = m.lines.find((l) => l.dashed && l.y[0] === 1 && l.y[1] === 1);
    expect(ref?.x).toEqual(m.xRange);
    expect(ref?.dash).toBe('5 3');
  });
  it('draws the points as marker-only lines at the screen opacities, the headline ● last', () => {
    const r = makeResult([full('a', { mRoute: Array(N).fill('reim') })]);
    const m = overlapChartFigure('m', r, makeInputs(r.lines), 'eta', 0, 160)!.panes[0].model;
    const marks = m.lines.filter((l) => l.markerOnly);
    expect(new Set(marks.map((l) => l.marker))).toEqual(new Set(['dot', 'o', 'x', '+']));
    expect(marks[marks.length - 1]).toMatchObject({ marker: 'dot', opacity: 1 });
    // mVar is a faded ● and the × of a route that is not 'peaks' is faded.
    expect(marks.filter((l) => l.opacity < 1).map((l) => l.marker).sort()).toEqual(['dot', 'x']);
  });
  it('shades the bands by the focus line regime, leaving statistical bands out', () => {
    const regs: Regime[] = ['statistical', 'separate', 'under-resolved', 'noise'];
    const r = makeResult([full('a', { regime: regs }), full('b')]);
    const f = overlapChartFigure('eta', r, makeInputs(r.lines), 'eta', 0, 160)!;
    const spans = f.panes[0].spans!;
    expect(spans).toHaveLength(3);
    for (const [i, k] of [1, 2, 3].entries()) {
      const fill = REGIME_FILL[regs[k]]!;
      expect(spans[i]).toEqual({ x0: r.fLo[k], x1: r.fHi[k], color: fill.color, opacity: fill.opacity, hatch: fill.hatch });
    }
    // Focus on line b (all statistical): no spans.
    expect(overlapChartFigure('eta', r, makeInputs(r.lines), 'eta', 1, 160)!.panes[0].spans).toEqual([]);
    const svg = printFigureSvg(f).svg;
    expect(svg.match(/data-role="span"/g)).toHaveLength(3);
    expect(svg).toContain('class="hatch"');
  });
  it('the mobility chart draws the curves and the direct-field segments', () => {
    const r = makeResult([full('a')]);
    const m = overlapChartFigure('mobility', r, makeInputs(r.lines), 'eta', 0, 160)!.panes[0].model;
    expect(m.yLogAxis).toBe(false);
    expect(m.lines.filter((l) => l.width === 1 && l.dbY)).toHaveLength(1);
    expect(m.lines.filter((l) => l.width === 2)).toHaveLength(N);
  });
});

/** Evidence of one band, every panel with something to draw. */
function ev(over: Partial<OverlapEvidence> = {}): OverlapEvidence {
  const lags = F(Array.from({ length: 30 }, (_, i) => i * 0.5));
  const grid = F(Array.from({ length: 40 }, (_, i) => 0.05 * 1.15 ** i));
  const fq = F(Array.from({ length: 300 }, (_, i) => 900 + i));
  return {
    lagsHz: lags, rho: F(Array.from(lags, (x) => 1 / (1 + (x / 3) ** 2) + 0.02)), rhoFit: F(Array.from(lags, (x) => 1 / (1 + (x / 3) ** 2))),
    wHz: 3, hwBins: 12,
    curve: {
      mGrid: grid, med: F(Array.from(grid, (m) => 1 / (1 + m))), lo: F(Array.from(grid, (m) => 0.8 / (1 + m))),
      hi: F(Array.from(grid, (m) => 1.2 / (1 + m))),
      others: { random: F(Array.from(grid, (m) => 1.1 / (1 + m))), even: F(Array.from(grid, (m) => 0.9 / (1 + m))) },
    },
    stat: 0.5, m: 1, mLo: 0.7, mHi: 1.5, lowerBound: false,
    f: fq, magDb: F(Array.from(fq, (f) => -40 + 10 * Math.sin(f / 7))), peaks: [10, 54, 98], fitFn: F([910.5, 954.2]),
    regime: 'statistical', reason: '', ...over,
  };
}

describe('overlapEvidenceFigure', () => {
  it('is null for a band without panels (empty, noise)', () => {
    for (const regime of ['empty', 'noise'] as Regime[]) {
      for (const p of ['correlation', 'curve', 'peaks'] as const) {
        expect(overlapEvidenceFigure(p, ev({ regime }), 0.01, 3, 160)).toBeNull();
      }
    }
  });
  it('the curve figure: the 16–84 % band as a line pair, the median, and the r and m read-off lines', () => {
    const e = ev();
    const f = overlapEvidenceFigure('curve', e, 0.01, 3, 160)!;
    const m = f.panes[0].model;
    expect(m.xScale).toBe('log');
    const c = e.curve;
    const band = m.lines.filter((l) => l.y === c.lo || l.y === c.hi);
    expect(band).toHaveLength(2);
    for (const l of band) { expect(l.width).toBe(0.75); expect(l.x).toBe(c.mGrid); }
    expect(m.lines.some((l) => l.y === c.med && l.width === 1.5)).toBe(true);
    const rLine = m.lines.find((l) => l.y.length === 2 && l.y[0] === e.stat && l.y[1] === e.stat);
    expect(rLine?.dashed).toBe(true);
    expect(rLine?.x).toEqual(m.xRange);
    const mLine = m.lines.find((l) => l.x.length === 2 && l.x[0] === e.m && l.x[1] === e.m);
    expect(mLine?.y).toEqual(m.yRange);
    // The other spacings carry their key's dash, and the legend matches them.
    const key = curveKey(Object.keys(c.others));
    for (const k of key.filter((row) => !row.used)) {
      expect(m.lines.find((l) => l.y === c.others[k.name])?.dash).toBe(k.dash);
      expect(f.legend!.entries).toContainEqual(expect.objectContaining({ label: k.name, style: 'dash', dash: k.dash }));
    }
    expect(f.legend!.entries[0].label).toBe('wl (used)');
    expect(f.legend!.entries.map((x) => x.label)).toContain('16–84 %');
    // The m interval is shaded.
    expect(f.panes[0].spans).toEqual([{ x0: 0.7, x1: 1.5, color: '#4f46e5', opacity: 0.1, hatch: false }]);
    expect(() => printFigureSvg(f)).not.toThrow();
  });
  it('the correlation figure: fit, measured dots, half-width line, caption row', () => {
    const f = overlapEvidenceFigure('correlation', ev(), 0.0098, 3, 160)!;
    const m = f.panes[0].model;
    expect(m.lines.some((l) => l.marker === 'dot' && l.markerOnly)).toBe(true);
    expect(m.lines.find((l) => l.x.length === 2 && l.x[0] === 3)?.y).toEqual(m.yRange);
    expect(f.legend!.entries[2].label).toBe('half-width 3.0 Hz = 12 bins, so η 0.0098 (table-corrected)');
    expect(() => printFigureSvg(f)).not.toThrow();
  });
  it('the peaks figure: ○ peaks, + fitted modes, the caption per mode', () => {
    const e = ev();
    const f = overlapEvidenceFigure('peaks', e, 0.01, 3.4, 160)!;
    const m = f.panes[0].model;
    expect(m.lines.find((l) => l.marker === 'o')?.x).toEqual([e.f[10], e.f[54], e.f[98]]);
    expect(m.lines.find((l) => l.marker === '+')?.x).toEqual([910.5, 954.2]);
    expect(f.legend!.entries[1].label).toBe(peaksCaption(e, 3.4));
    const pooled = overlapEvidenceFigure('peaks', e, 0.01, 3.4, 160, true)!;
    expect(pooled.legend!.entries[1].label).toBe(peaksCaption(e, 3.4, true));
    for (const x of [f, pooled]) {
      const svg = printFigureSvg(x).svg;
      expect(svg).toMatch(/<circle [^>]*fill="none"/);   // ○
      expect(svg).toContain('fitted modes');
    }
  });
  it('a band with nothing read still prints every panel', () => {
    const e = ev({ wHz: NaN, hwBins: NaN, m: NaN, mLo: NaN, mHi: NaN, stat: NaN, peaks: [], fitFn: F([]),
      lagsHz: F([]), rho: F([]), rhoFit: F([]) });
    for (const p of ['correlation', 'curve', 'peaks'] as const) {
      const f = overlapEvidenceFigure(p, e, NaN, NaN, 160) as PrintFigureInput;
      expect(() => printFigureSvg(f)).not.toThrow();
    }
  });
});

describe('figureStamp', () => {
  it('is YYYY-MM-DD_HHMM in local time', () => {
    expect(figureStamp(new Date(2026, 11, 6, 9, 5))).toBe('2026-12-06_0905');
  });
});

describe('every character an overlap figure prints is in the figure font', () => {
  /** Every text of figure input `f`: axis labels and legend rows, then what the renderer prints (ticks included). */
  function texts(f: PrintFigureInput): string[] {
    const out: string[] = [];
    for (const p of f.panes) out.push(p.model.xLabel, p.model.yLabel, p.model.y2Label ?? '');
    for (const e of f.legend?.entries ?? []) out.push(e.label);
    out.push(...printFigureSvg(f).texts.map((t) => t.text));
    return out;
  }
  /** The characters of `all` with no advance in the font, as 'text: char U+code'. */
  function missing(all: string[]): string[] {
    const bad = new Set<string>();
    for (const t of all) {
      for (const ch of t) {
        if (FIGURE_FONT_METRICS.advances[String(ch.codePointAt(0))] === undefined) {
          bad.add(`${t}: ${ch} U+${ch.codePointAt(0)!.toString(16).toUpperCase()}`);
        }
      }
    }
    return [...bad];
  }

  it('charts, stacks and evidence panels, in every mode and caption variant', () => {
    const massed = (label: string) => full(label, {
      M: F([0.5, 0.6, NaN, NaN]), MLo: F([0.4, 0.5, NaN, NaN]), MHi: F([0.6, 0.7, NaN, NaN]),
      mLowerBound: [true, false, false, false], mHi: F([NaN, Infinity, 3, 3]),
      regime: ['statistical', 'separate', 'under-resolved', 'undecided'],
    });
    const lines = [massed('a'), massed('b')];
    const each = makeResult(lines);
    const pooled = makeResult(lines, massed('pooled'));
    const all: string[] = [];
    for (const r of [each, pooled]) {
      const inputs = makeInputs(r.lines);
      const focus = r.pooled ? 'pooled' as const : 0;
      for (const mode of ['eta', 'Q', 'T60'] as const) {
        for (const id of STACK_CHARTS) {
          const f = overlapChartFigure(id, r, inputs, mode, focus, 160);
          expect(f, id).not.toBeNull();
          all.push(...texts(f!));
        }
        all.push(...texts(overlapStackFigure(r, inputs, mode, focus, 160)));
      }
    }
    const variants: OverlapEvidence[] = [
      ev(), ev({ regime: 'under-resolved' }), ev({ hwBins: NaN }), ev({ lowerBound: true, m: 2.5 }),
      ev({ mHi: Infinity }), ev({ mLo: NaN, mHi: NaN }), ev({ m: NaN, mLo: NaN, mHi: NaN }),
      ev({ wHz: NaN, hwBins: NaN }), ev({ peaks: [] }),
    ];
    for (const e of variants) {
      for (const pooledLine of [false, true]) {
        for (const p of ['correlation', 'curve', 'peaks'] as const) {
          for (const [eta, expected] of [[0.0098, 3.4], [NaN, NaN]]) {
            const f = overlapEvidenceFigure(p, e, eta, expected, 160, pooledLine);
            expect(f).not.toBeNull();
            all.push(...texts(f!));
          }
        }
      }
    }
    // The captions with the most symbols are among the texts checked.
    expect(all).toContain(peaksCaption(ev(), 3.4, true));
    expect(all.some((t) => t.includes('lower bound'))).toBe(true);
    expect(missing(all)).toEqual([]);
  });
});
