/**
 * The overlap tool's print figures (`?overlap=1`): one chart, the charts
 * stacked over one frequency axis, and the three band-evidence panels, as
 * inputs for the shared print renderer (`printFigure.ts`).
 *
 * Pure (no DOM, no stores): node tests pin the mapping. A chart figure draws
 * the screen's own series (`chartSeries`, `bandSpans`, `chartXDomain`,
 * `chartYDomain`, `pointOpacity`; see `lib/overlap/charts.ts`) over the
 * result's whole band range, so the file shows what the chart shows unzoomed:
 *
 * - the bands shaded by the focus line's regime (`REGIME_FILL` as
 *   `PrintPane.spans`; 'statistical' bands are not shaded), so no η or m is
 *   printed without its regime;
 * - ● ○ × + markers (`PlotLine.marker`) at the screen's opacities (a route the
 *   band's regime does not use faded, a line behind the pooled line fainter);
 * - each interval as a whisker, a two-point line 0.75 px wide, an open end
 *   running to the pane's y range edge;
 * - the mobility curves and direct-field segments, and the m chart's dashed
 *   m = 1 line;
 * - a legend of the line labels at the best corner (pooled mode: the pooled
 *   line first, in ink, the lines after it faded).
 *
 * The pooled line's ink is `POOLED_INK` (#1d2027) here, as figures are
 * theme-invariant (the screen paints it in the theme's text colour).
 *
 * An evidence figure draws one panel of `OverlapEvidence.svelte` on the same
 * axes (`evidenceDomains`), with the panel's caption as a legend row.
 */
import type { PlotLine, PlotModel } from '../plot/build';
import {
  bandSpans, chartLogY, chartSeries, chartXDomain, chartYDomain, pointOpacity, POOLED_INK,
  type ChartId, type ChartPoint, type EtaMode,
} from '../overlap/charts';
import {
  correlationCaption, curveCaption, curveKey, evidenceDomains, evidenceShown, nearestY, peaksCaption,
  type EvidencePanel,
} from '../overlap/evidence';
import { REGIME_FILL } from '../overlap/format';
import type { OverlapInputs } from '../overlap/payload';
import type { OverlapEvidence, OverlapResult } from '../overlap/types';
import { clampFigureWidth } from './figureSave';
import type { LegendStyle, PrintFigureInput, PrintLegend, PrintLegendEntry, PrintPane, PrintSpan } from './printFigure';

/** The charts a stack figure draws, top to bottom ('mass' only when some line has a mass). */
export const STACK_CHARTS: readonly ChartId[] = ['mobility', 'eta', 'm', 'spacing', 'mass'];

/** Width of an interval whisker, on-screen px (prints at 0.5 pt). */
export const WHISKER_PX = 0.75;

/** The evidence panels' line colour (the screen's indigo). */
const EVIDENCE_INK = '#4f46e5';
/** Text-coloured marks: points, ticks and read-off lines (the screen's text colour, in print ink). */
const INK = '#1d2027';
/** Reference and secondary lines (the screen's muted colour). */
const MUTED = '#66708a';
/** A line the inputs give no colour for (as `charts.ts` draws it). */
const NO_COLOR = '#66708a';
/** The 16–84 % band of the calibration curve, drawn as a pair of lines: width (px) and opacity. */
const BAND_PX = 0.75;
const BAND_OPACITY = 0.6;

/**
 * The file-name stamp of a saved chart or table: `YYYY-MM-DD_HHMM` in local
 * time (the damping panel's).
 */
export function figureStamp(now: Date): string {
  const p = (n: number) => String(n).padStart(2, '0');
  return `${now.getFullYear()}-${p(now.getMonth() + 1)}-${p(now.getDate())}_${p(now.getHours())}${p(now.getMinutes())}`;
}

const line = (x: ArrayLike<number>, y: ArrayLike<number>, color: string, width: number,
  o: Partial<PlotLine> = {}): PlotLine => ({ x, y, color, opacity: 1, width, dashed: false, yAxis: 'left', ...o });

/**
 * A point's whisker ends as [bottom, top] in data units, or null when it has
 * no interval: as the screen draws it, an open end runs to the y range's edge
 * (`yd`), a missing (or, on a log axis, non-positive) end stops at the point.
 */
function whiskerEnds(p: ChartPoint, yd: [number, number], logY: boolean): [number, number] | null {
  const top = p.openUp ? yd[1] : Number.isFinite(p.hi) ? p.hi : p.y;
  const bottom = p.openDown ? yd[0]
    : Number.isFinite(p.lo) && p.lo > (logY ? 0 : -Infinity) ? p.lo : p.y;
  return Number.isFinite(top) && Number.isFinite(bottom) && top !== bottom ? [bottom, top] : null;
}

/**
 * The points as marker-only lines, one per marker, colour and opacity: faded
 * ones first, then the other routes, then the headline ● on top (as the
 * screen draws each band's headline last).
 */
function markerLines(points: readonly ChartPoint[], r: OverlapResult): PlotLine[] {
  const groups = new Map<string, { marker: ChartPoint['marker']; color: string; opacity: number; rank: number;
    x: number[]; y: number[] }>();
  for (const p of points) {
    const opacity = pointOpacity(p, r);
    const key = `${p.marker}|${p.color}|${opacity}`;
    let g = groups.get(key);
    if (!g) {
      g = { marker: p.marker, color: p.color, opacity, rank: p.faded ? 0 : p.marker === 'dot' ? 2 : 1, x: [], y: [] };
      groups.set(key, g);
    }
    g.x.push(p.x); g.y.push(p.y);
  }
  return [...groups.values()].sort((a, b) => a.rank - b.rank)
    .map((g) => line(g.x, g.y, g.color, 1, { opacity: g.opacity, marker: g.marker, markerOnly: true }));
}

/** The bands as spans shaded by the focus line's regime ('statistical' bands draw none). */
function regimeSpans(r: OverlapResult, focus: number | 'pooled'): PrintSpan[] {
  const out: PrintSpan[] = [];
  for (const s of bandSpans(r, focus)) {
    const f = REGIME_FILL[s.regime];
    if (f) out.push({ x0: s.x0, x1: s.x1, color: f.color, opacity: f.opacity, hatch: f.hatch });
  }
  return out;
}

/**
 * Chart `id` as a print pane: its series over the result's band range, the
 * bands shaded by `focus`'s regimes; null when the chart has only a note.
 */
function chartPane(id: ChartId, r: OverlapResult, inputs: OverlapInputs, etaMode: EtaMode,
  focus: number | 'pooled'): PrintPane | null {
  const s = chartSeries(id, r, inputs, etaMode);
  if (s.note) return null;
  const logY = chartLogY(id);
  const xd = chartXDomain(r, null);
  const yd = chartYDomain(s, logY, xd);
  const lines: PlotLine[] = [];
  for (const v of s.refLines) lines.push(line([xd[0], xd[1]], [v, v], MUTED, 1, { dashed: true, dash: '5 3' }));
  for (const c of s.curves) {
    lines.push(line(c.x, c.y, c.color, 1, { opacity: c.opacity, xMonotonic: true, dbY: true }));
  }
  for (const g of s.segments) lines.push(line([g.x0, g.x1], [g.y, g.y], g.color, 2));
  for (const p of s.points) {
    const w = whiskerEnds(p, yd, logY);
    if (w) lines.push(line([p.x, p.x], w, p.color, WHISKER_PX, { opacity: pointOpacity(p, r) }));
  }
  lines.push(...markerLines(s.points, r));
  const model: PlotModel = {
    lines, xLabel: 'Frequency (Hz)', yLabel: s.yLabel, xScale: 'log', yLogAxis: logY,
    xRange: xd, yRange: yd, xQuantity: 'freq',
  };
  return { model, spans: regimeSpans(r, focus) };
}

/**
 * The legend of the line labels with their colours (`style` swatches), at the
 * best corner; with a pooled line, it comes first in ink and the lines after
 * it faded. Null for a result without lines.
 */
function lineLegend(r: OverlapResult, inputs: OverlapInputs, style: LegendStyle): PrintLegend | null {
  const entries: PrintLegendEntry[] = [];
  if (r.pooled) entries.push({ label: r.pooled.label || 'pooled', color: POOLED_INK, style, faded: false });
  r.lines.forEach((L, i) => entries.push({
    label: L.label, color: inputs.lines[i]?.color ?? NO_COLOR, style, faded: r.pooled !== null,
  }));
  return entries.length > 0 ? { entries, placement: { kind: 'best' } } : null;
}

/**
 * Chart `id` of result `r` as a one-pane (`'default'`) print figure, the
 * loss factor read as `etaMode`, the bands shaded by line `focus`'s regimes,
 * `widthMm` wide (clamped as Save Figure clamps it), with the line legend
 * (line swatches on the mobility chart, ● on the others). Returns null when
 * the chart has only a note (the mass chart with no mass).
 */
export function overlapChartFigure(id: ChartId, r: OverlapResult, inputs: OverlapInputs,
  etaMode: EtaMode, focus: number | 'pooled', widthMm: number): PrintFigureInput | null {
  const pane = chartPane(id, r, inputs, etaMode, focus);
  if (!pane) return null;
  return {
    panes: [pane], kind: 'default', widthMm: clampFigureWidth(widthMm),
    legend: lineLegend(r, inputs, id === 'mobility' ? 'line' : 'dot'),
  };
}

/**
 * The charts of result `r` stacked over one frequency axis (`'stack'`, 4:5):
 * mobility, η (read as `etaMode`), m, spacing, and the mass when any line has
 * one, each shaded by line `focus`'s regimes, `widthMm` wide (clamped), with
 * the line legend in the mobility pane. Returns the figure input.
 */
export function overlapStackFigure(r: OverlapResult, inputs: OverlapInputs, etaMode: EtaMode,
  focus: number | 'pooled', widthMm: number): PrintFigureInput {
  const panes = STACK_CHARTS.map((id) => chartPane(id, r, inputs, etaMode, focus))
    .filter((p): p is PrintPane => p !== null);
  return { panes, kind: 'stack', widthMm: clampFigureWidth(widthMm), legend: lineLegend(r, inputs, 'line') };
}

/** One evidence panel's pane and legend rows. */
interface EvidencePart { pane: PrintPane; entries: PrintLegendEntry[] }

/**
 * The correlation panel: the fitted Lorentzian (line), the measured
 * correlation (●) and the half-width (dashed), its legend row carrying the
 * panel's caption.
 */
function correlationPart(e: OverlapEvidence, eta: number): EvidencePart {
  const d = evidenceDomains(e);
  const hw = Number.isFinite(e.wHz);
  const lines: PlotLine[] = [
    line(e.lagsHz, e.rhoFit, EVIDENCE_INK, 1.5),
    line(e.lagsHz, e.rho, INK, 1, { marker: 'dot', markerOnly: true }),
  ];
  if (hw) lines.push(line([e.wHz, e.wHz], [d.corrY[0], d.corrY[1]], MUTED, 1, { dashed: true }));
  return {
    pane: { model: { lines, xLabel: 'lag (Hz)', yLabel: 'correlation', xRange: d.corrX, yRange: d.corrY } },
    entries: [
      { label: 'measured', color: INK, style: 'dot', faded: false },
      { label: 'fitted Lorentzian', color: EVIDENCE_INK, style: 'line', faded: false },
      { label: correlationCaption(e, eta), color: MUTED, style: 'dash', faded: !hw },
    ],
  };
}

/**
 * The calibration-curve panel on a log m axis: the other two spacings' medians
 * (muted, faint, each with its `curveKey` dash), the reading's m interval
 * shaded, the 16–84 % band of the used spacing as a pair of lines, its median,
 * and the read-off: r as a dashed horizontal line and m as a vertical one. The
 * legend is the `curveKey` rows, the band, and the caption on the read-off.
 */
function curvePart(e: OverlapEvidence): EvidencePart {
  const d = evidenceDomains(e);
  const c = e.curve;
  const key = curveKey(Object.keys(c.others));
  const lines: PlotLine[] = [];
  for (const k of key.filter((row) => !row.used)) {
    lines.push(line(c.mGrid, c.others[k.name], MUTED, 1.2, { dashed: true, dash: k.dash, opacity: 0.3 }));
  }
  lines.push(line(c.mGrid, c.lo, EVIDENCE_INK, BAND_PX, { opacity: BAND_OPACITY }));
  lines.push(line(c.mGrid, c.hi, EVIDENCE_INK, BAND_PX, { opacity: BAND_OPACITY }));
  lines.push(line(c.mGrid, c.med, EVIDENCE_INK, 1.5));
  const rLine = Number.isFinite(e.stat);
  if (rLine) lines.push(line([d.mDom[0], d.mDom[1]], [e.stat, e.stat], MUTED, 1, { dashed: true }));
  const mLine = Number.isFinite(e.m) && e.m > 0;
  if (mLine) lines.push(line([e.m, e.m], [d.rDom[0], d.rDom[1]], INK, 1.2));
  const spans: PrintSpan[] = Number.isFinite(e.m) && Number.isFinite(e.mLo)
    ? [{ x0: e.mLo > 0 ? e.mLo : d.mDom[0], x1: Number.isFinite(e.mHi) ? e.mHi : d.mDom[1],
      color: EVIDENCE_INK, opacity: 0.1, hatch: false }]
    : [];
  const entries: PrintLegendEntry[] = key.map((k) => k.used
    ? { label: `${k.name} (used)`, color: EVIDENCE_INK, style: 'line', faded: false }
    : { label: k.name, color: MUTED, style: 'dash', dash: k.dash, faded: true });
  entries.push({ label: '16–84 %', color: EVIDENCE_INK, style: 'line', faded: false, width: BAND_PX });
  entries.push(mLine ? { label: curveCaption(e), color: INK, style: 'line', faded: false }
    : { label: curveCaption(e), color: MUTED, style: 'dash', faded: !rLine });
  return {
    pane: {
      model: { lines, xLabel: 'modal overlap m', yLabel: 'statistic r', xScale: 'log', xRange: d.mDom, yRange: d.rDom },
      spans,
    },
    entries,
  };
}

/**
 * The peaks panel: |Y| in dB over the band, the counted peaks circled (○, as
 * the damping spectrum figure marks its picked peaks) and the fitted modes
 * marked +, the caption on the peaks' legend row.
 */
function peaksPart(e: OverlapEvidence, expected: number, pooled: boolean): EvidencePart {
  const d = evidenceDomains(e);
  const lines: PlotLine[] = [line(e.f, e.magDb, EVIDENCE_INK, 1.2)];
  const pk = e.peaks.filter((i) => Number.isFinite(e.f[i]) && Number.isFinite(e.magDb[i]));
  if (pk.length > 0) {
    lines.push(line(pk.map((i) => e.f[i]), pk.map((i) => e.magDb[i]), INK, 1, { marker: 'o', markerOnly: true }));
  }
  const fn = Array.from(e.fitFn).filter(Number.isFinite);
  if (fn.length > 0) {
    lines.push(line(fn, fn.map((v) => nearestY(e.f, e.magDb, v)), INK, 1, { marker: '+', markerOnly: true }));
  }
  const entries: PrintLegendEntry[] = [
    { label: '|Y|', color: EVIDENCE_INK, style: 'line', faded: false },
    { label: peaksCaption(e, expected, pooled), color: INK, style: 'o', faded: pk.length === 0 },
  ];
  if (fn.length > 0) entries.push({ label: 'fitted modes', color: INK, style: '+', faded: false });
  return {
    pane: { model: { lines, xLabel: 'frequency (Hz)', yLabel: '|Y| (dB)', xRange: d.fDom, yRange: d.dbDom } },
    entries,
  };
}

/**
 * Evidence panel `panel` of one band as a one-pane (`'default'`) print
 * figure, `widthMm` wide (clamped), on the screen's axes, with a legend at
 * the best corner whose rows carry the panel's caption: `eta` is the read
 * line's η for the band (the correlation caption), `expected` its n·B (the
 * peaks caption), and `pooled` says the read line is the pooled estimate (the
 * peaks caption then says peaks are counted per line). Returns null for a
 * band without panels ('empty' or 'noise').
 */
export function overlapEvidenceFigure(panel: EvidencePanel, e: OverlapEvidence, eta: number,
  expected: number, widthMm: number, pooled = false): PrintFigureInput | null {
  if (!evidenceShown(e)) return null;
  const part = panel === 'correlation' ? correlationPart(e, eta)
    : panel === 'curve' ? curvePart(e) : peaksPart(e, expected, pooled);
  return {
    panes: [part.pane], kind: 'default', widthMm: clampFigureWidth(widthMm),
    legend: { entries: part.entries, placement: { kind: 'best' } },
  };
}
