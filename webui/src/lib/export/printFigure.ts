/**
 * The print renderer: lays a plot out again for print, at a stated printed
 * width, from the same `PlotModel` the screen draws and through the same
 * `buildPlot`, so the figure shows the screen's data and ranges with print
 * type, print line weights, ticks laid out for the printed size and margins
 * sized from the actual text.
 *
 * Pure (no DOM), so node tests can check the layout. The result is a
 * self-contained SVG string whose root `width`/`height` are in points and
 * whose viewBox is in quarter points (`UNITS_PER_PT` = 4 units per pt), plus
 * the box of every text it drew, so the layout claims are testable. A legend,
 * when given, is laid out by `legendOverlay.ts` in the first pane's frame or
 * below the axes. Units, type sizes, marker sizes and the SVG number writers
 * come from the shared leaf `printSvg.ts`.
 *
 * The chrome follows `figure.ts`'s self-contained-SVG contract: the background
 * is `data-role="plot-bg"`, the legend card `data-role="legend-bg"`, every
 * gridline, frame and text is `data-role="axis"`, and each carries its `PRINT_CHROME` hex inline, so
 * `prepareSvg`'s transparent and dark modes restyle it. Data lines carry no
 * data-role and keep their colours.
 */
import { buildPlot, type BuiltPlot, type BuiltTick, type PlotLine, type PlotModel } from '../plot/build';
import { PRINT_CHROME } from '../plot/chrome';
import { scaleLinear, scaleLog } from '../plot/scales';
import { FONT_ASCENT, FONT_DESCENT, measureText } from './figureFont';
import { layoutPrintLegend } from './legendOverlay';
import {
  CIRCLE_R_PT, CIRCLE_STROKE_PT, CROSS_STROKE_PT, DASH_PT, DASH_PT_PER_PX, DOT_R_PT, EDGE_PT, FONT_FAMILY_ATTR,
  MARK_HALF_PT, PRINT_TYPE, UNITS_PER_PT, dashUnits, escAttr, escText, geo, opa, sty, u,
} from './printSvg';

// The print type sizes and units per pt live in the shared leaf `printSvg.ts`
// (the legend needs them too); they are part of this module's contract.
export { PRINT_TYPE, UNITS_PER_PT };

/**
 * What a figure shows, which picks its aspect: `'bode'` is magnitude over
 * phase, `'nyquist'` a square Real/Imag plot, `'stack'` 2 to 6 panes stacked
 * over one x axis (the overlap tool's charts), and `'default'` everything else
 * (time, spectra, TF views, the sonogram).
 */
export type FigureKind = 'default' | 'bode' | 'nyquist' | 'stack';

/**
 * Width : height of the whole figure for the one- and two-pane kinds: default
 * 16:9, Bode 4:3, Nyquist 1:1 (a `'stack'` takes `STACK_ASPECT`). A figure is
 * laid out taller than this only when a rotated axis label would not fit its
 * plot (`PrintFigure.grown`).
 */
export const FIGURE_ASPECTS: Readonly<Record<Exclude<FigureKind, 'stack'>, number>> = Object.freeze({
  default: 16 / 9,
  bode: 4 / 3,
  nyquist: 1,
});

/** Width : height of a `'stack'` figure: 4:5, taller than wide. */
export const STACK_ASPECT = 4 / 5;

/** The fewest and the most panes a `'stack'` figure takes. */
export const STACK_PANES = [2, 6] as const;

/**
 * A shaded x interval of a pane: `x0`–`x1` in x data units (through the
 * pane's x mapping, log aware), filled over the frame's full height in
 * `color` at `opacity`; `hatch` fills it at half that opacity and strokes
 * diagonal lines over it at twice that opacity (at most 1).
 */
export interface PrintSpan { x0: number; x1: number; color: string; opacity: number; hatch: boolean }

/**
 * One axes of a figure: the `PlotModel` the screen renders for it, an
 * optional raster (a PNG data URL, e.g. the sonogram's heat image) drawn to
 * fill its data rect in place of the gridlines, and optional shaded x
 * intervals (`spans`, e.g. the overlap tool's band regimes) drawn under the
 * gridlines.
 */
export interface PrintPane { model: PlotModel; image?: string; spans?: PrintSpan[] }

/**
 * A legend row's swatch: a line, a dashed line, a × marker, a ○ marker, a
 * line with a × on it, a ● marker, or a + marker.
 */
export type LegendStyle = 'line' | 'dash' | 'x' | 'o' | 'xline' | 'dot' | '+';

/** One legend row: its label, colour and swatch; `faded` rows print lighter. */
export interface PrintLegendEntry {
  label: string; color: string; style: LegendStyle; faded: boolean;
  /** The line's on-screen width, px, when not the normal 1.5 (a weight picked
   *  in the tray's ⋯ pop-up); its line swatch scales in proportion. */
  width?: number;
  /** A `'dash'` swatch's pattern in on-screen px (`'6 3'`), as `PlotLine.dash`;
   *  absent, the default dash. */
  dash?: string;
}

/**
 * Where the legend goes: `'position'` takes the on-screen legend's fractions
 * across the axes frame, and `'best'` picks the corner covering the fewest
 * plotted points.
 */
export type LegendPlacement = { kind: 'position'; x: number; y: number } | { kind: 'best' };

/** A figure's legend: its rows and where to put them. */
export interface PrintLegend { entries: readonly PrintLegendEntry[]; placement: LegendPlacement }

/**
 * What to print: the panes top to bottom, the figure kind (its aspect), the
 * printed width in millimetres, and an optional legend.
 */
export interface PrintFigureInput { panes: PrintPane[]; kind: FigureKind; widthMm: number; legend?: PrintLegend | null }

/** A box in points, origin at the figure's top-left corner, y down. */
export interface PtBox { x: number; y: number; w: number; h: number }

/**
 * A string the figure drew, with its role and its box in points. The box is
 * the advance width by the font's ascent plus descent, turned for rotated
 * text. Every string is listed, so the PDF writer can check the font has
 * every glyph.
 */
export interface PrintText { text: string; role: 'tick' | 'label' | 'legend'; box: PtBox }

/**
 * A laid-out figure: the SVG, its size in points, whether it was laid out
 * taller than its kind's aspect to fit a label or a legend below the axes
 * (`grown`, with the reasons in `grownFor`: `labels` when a pane's rotated
 * labels needed more height, `legend` when a legend below the axes added
 * height), every text drawn, the axes frame of each pane in points, and the
 * legend's box in points (`below` when it sits under the axes), or null with
 * no legend.
 */
export interface PrintFigure {
  svg: string; widthPt: number; heightPt: number; grown: boolean;
  grownFor: { labels: boolean; legend: boolean };
  texts: PrintText[]; frames: PtBox[]; legendBox: (PtBox & { below: boolean }) | null;
}

/**
 * How a Bode figure's data height is shared: magnitude 60 %, phase 40 %
 * (fractions of the data height left after the gap between the panes).
 */
export const BODE_SPLIT = [0.6, 0.4] as const;
/** Gap between stacked panes, pt: the top pane's frame to the next pane's frame. */
export const PANE_GAP_PT = 9;

/** Gap between the frame and its tick numbers, pt (0.4 × the tick size). */
const TICK_PAD_PT = 0.4 * PRINT_TYPE.tickPt;
/** Gap between tick numbers and their axis label, pt (0.35 × the label size). */
const LABEL_PAD_PT = 0.35 * PRINT_TYPE.labelPt;
/** An unrotated text's baseline sits this many em below the top of its line. */
const BASELINE_EM = 0.8;
/** A y tick number's baseline sits this many em below its tick, centring it. */
const Y_TICK_BASELINE_EM = 0.33;
/** Data line width per on-screen px, pt. */
const LINE_PT_PER_PX = 2 / 3;
/** Frame, labelled gridline and minor (unlabelled) gridline stroke widths, pt. */
const FRAME_PT = 0.6;
const GRID_PT = 0.4;
const GRID_MINOR_PT = 0.3;
/** Points per millimetre. */
const PT_PER_MM = 72 / 25.4;
/** The layout has settled when no margin, nor the data height, moves this much in a pass, pt. */
const SETTLE_PT = 0.1;
/** Most layout passes (margins → frames → ticks → margins) before the layout is taken as it stands. */
const MAX_SETTLE_PASSES = 6;
/** Least clearance a y or y2 tick number keeps from an x tick number, pt (see `layoutPane`). */
const CORNER_GAP_PT = 1;

/**
 * A tick number as printed: the tick engine's text (`BuiltTick.text`) with
 * every hyphen-minus turned into a true minus (U+2212), the exponent's
 * included.
 */
export function printTick(text: string): string {
  return text.replace(/-/g, '−');
}

type Anchor = 'start' | 'middle' | 'end';
type Role = 'tick' | 'label';

/** A drawn text: its SVG element and its record. */
interface Drawn { svg: string; text: PrintText }

/** Unrotated text anchored at (x, baseline y), all pt. */
function flatText(text: string, role: Role, sizePt: number, anchor: Anchor, x: number, y: number): Drawn {
  const w = measureText(text, sizePt);
  const left = anchor === 'end' ? x - w : anchor === 'middle' ? x - w / 2 : x;
  return {
    svg: `<text data-role="axis" class="${role}" font-family="${FONT_FAMILY_ATTR}" font-size="${sty(sizePt)}" `
      + `fill="${PRINT_CHROME.ink}" text-anchor="${anchor}" x="${u(x)}" y="${u(y)}">${escText(text)}</text>`,
    text: { text, role, box: { x: left, y: y - FONT_ASCENT * sizePt, w, h: (FONT_ASCENT + FONT_DESCENT) * sizePt } },
  };
}

/**
 * Text turned a quarter, centred on (x, y) along its length, its baseline at
 * x, all pt. `-90` reads bottom to top with the glyphs left of the baseline;
 * `90` reads top to bottom with the glyphs right of it.
 */
function turnedText(text: string, sizePt: number, angle: -90 | 90, x: number, y: number): Drawn {
  const len = measureText(text, sizePt);
  const left = angle === -90 ? x - FONT_ASCENT * sizePt : x - FONT_DESCENT * sizePt;
  return {
    svg: `<text data-role="axis" class="label" font-family="${FONT_FAMILY_ATTR}" font-size="${sty(sizePt)}" `
      + `fill="${PRINT_CHROME.ink}" text-anchor="middle" transform="translate(${u(x)} ${u(y)}) rotate(${angle})">`
      + `${escText(text)}</text>`,
    text: { text, role: 'label', box: { x: left, y: y - len / 2, w: (FONT_ASCENT + FONT_DESCENT) * sizePt, h: len } },
  };
}

/** What a pane's margins must hold: its tick numbers and its rotated labels. */
interface PaneText {
  /** x tick numbers with their position across the data rect (0 left, 1 right). */
  xTicks: Array<{ text: string; frac: number }>;
  /** Widest y and y2 tick number, pt (0 when none). */
  yTickW: number;
  y2TickW: number;
  /** The pane has a right axis (y2 ticks). */
  hasY2: boolean;
  /** The rotated labels it draws ('' when it draws none). */
  yLabel: string;
  y2Label: string;
}

/** `buildPlot`'s tick-layout options for print: the tick font, in units. */
const PRINT_BUILD = {
  fontSize: PRINT_TYPE.tickPt * UNITS_PER_PT,
  measure: (t: string) => measureText(t, PRINT_TYPE.tickPt) * UNITS_PER_PT,
};

/** A pane built in its frame, and what its margins must hold. */
interface PaneBuild { built: BuiltPlot; text: PaneText }

/**
 * Build a pane at its frame's size (pt; already square for a `squareAspect`
 * pane) with the print tick font, and measure what its margins must hold:
 * the printed tick numbers, each x tick's position as a fraction of the
 * frame's width, and the resolved axis labels (`Frequency (kHz)` over kHz
 * numbers).
 */
function measurePane(pane: PrintPane, frame: PtBox): PaneBuild {
  const wU = frame.w * UNITS_PER_PT;
  const built = buildPlot(pane.model, wU, frame.h * UNITS_PER_PT, PRINT_BUILD);
  const widest = (ticks: readonly BuiltTick[]) =>
    Math.max(0, ...ticks.map((t) => measureText(printTick(t.text), PRINT_TYPE.tickPt)));
  const hasY2 = built.y2Ticks.length > 0;
  return {
    built,
    text: {
      xTicks: built.xTicks.map((t) => ({ text: printTick(t.text), frac: t.px / wU })),
      yTickW: widest(built.yTicks),
      y2TickW: widest(built.y2Ticks),
      hasY2,
      yLabel: built.yLabel,
      y2Label: hasY2 ? pane.model.y2Label ?? '' : '',
    },
  };
}

/**
 * A pane's margin needs before anything is built: its labels and whether it
 * has a right axis, but no tick numbers, so its margins are a lower bound.
 */
function bareText(pane: PrintPane): PaneText {
  const hasY2 = pane.model.y2Range !== undefined;
  return {
    xTicks: [], yTickW: 0, y2TickW: 0, hasY2,
    yLabel: pane.model.yLabel, y2Label: hasY2 ? pane.model.y2Label ?? '' : '',
  };
}

/** Space round the data rect, pt. */
interface Margins { left: number; right: number; top: number; bottom: number }

const SIDES = ['left', 'right', 'top', 'bottom'] as const;

/**
 * The margins every pane shares, from the measured text: the widest tick
 * numbers over all panes plus the rotated label line on each side (or a
 * small pad on the right without a right axis), a little over half a tick
 * line on top, the tick line and x label line below. Then each side is raised
 * until the first and last x tick numbers, centred on their ticks, stay 1 pt
 * inside the canvas (for a tick on the frame's edge: half its width + 1).
 */
function figureMargins(panes: readonly PaneText[], widthPt: number): Margins {
  const tick = PRINT_TYPE.tickPt, label = PRINT_TYPE.labelPt;
  const yw = Math.max(0, ...panes.map((p) => p.yTickW));
  let left = EDGE_PT + label + LABEL_PAD_PT + yw + TICK_PAD_PT;
  const right2 = panes.filter((p) => p.hasY2);
  let right = right2.length > 0
    ? EDGE_PT + (right2.some((p) => p.y2Label) ? label + LABEL_PAD_PT : 0)
      + Math.max(...right2.map((p) => p.y2TickW)) + TICK_PAD_PT
    : 0.5 * tick + 2;
  // A tick at fraction f of the data rect sits at left + f·(W − left − right).
  // Solving "its half-width + 1 pt fits before the canvas edge" for one margin
  // couples it to the other, so settle the two together.
  for (let pass = 0; pass < 3; pass++) {
    for (const p of panes) {
      const first = p.xTicks[0], last = p.xTicks[p.xTicks.length - 1];
      if (last && last.frac > 0) {
        const half = measureText(last.text, tick) / 2 + 1;
        right = Math.max(right, (half - (1 - last.frac) * (widthPt - left)) / last.frac);
      }
      if (first && first.frac < 1) {
        const half = measureText(first.text, tick) / 2 + 1;
        left = Math.max(left, (half - first.frac * (widthPt - right)) / (1 - first.frac));
      }
    }
  }
  return {
    left, right,
    top: 0.6 * tick,
    bottom: TICK_PAD_PT + tick + LABEL_PAD_PT + label + EDGE_PT,
  };
}

/**
 * The data height a pane's rotated labels need: the longer label plus a tick
 * line of clearance (0 with no label).
 */
function labelNeed(p: PaneText): number {
  const len = Math.max(measureText(p.yLabel, PRINT_TYPE.labelPt), measureText(p.y2Label, PRINT_TYPE.labelPt));
  return len > 0 ? len + 2 * PRINT_TYPE.tickPt : 0;
}

/** The frame inside a pane's slot: the slot, or its centred square for `squareAspect`. */
function frameIn(slot: PtBox, square: boolean | undefined): PtBox {
  if (!square) return slot;
  const side = Math.min(slot.w, slot.h);
  return { x: slot.x + (slot.w - side) / 2, y: slot.y + (slot.h - side) / 2, w: side, h: side };
}

/**
 * One pane drawn: its SVG, every text in it, its plotted points in pt (the
 * drawn data paths' vertices and the marker centres that fall in the frame),
 * and `underPt`, the lowest edge of its frame or of any of its texts, pt.
 */
interface PaneOut { svg: string; texts: PrintText[]; points: Array<[number, number]>; underPt: number }

/** Whether two boxes come within `gap` of each other (pt). */
function near(a: PtBox, b: PtBox, gap: number): boolean {
  return a.x < b.x + b.w + gap && b.x < a.x + a.w + gap && a.y < b.y + b.h + gap && b.y < a.y + a.h + gap;
}

/**
 * Draw one pane in its frame (pt) from `built`, the `buildPlot` of that same
 * frame (the one its margins were measured from; never rebuilt here): its
 * spans, image or gridlines (minor first, then labelled), the clipped data lines and
 * markers, the frame, the tick numbers and the axis labels. `k` numbers its
 * clip path; `widthPt` is the canvas width, which the y2 label hangs from and
 * the x label is kept inside. With `xLabels` false (every stacked pane but
 * the last) the x tick numbers and the x label are left out; the gridlines
 * stay. A y or y2 tick number that would come within `CORNER_GAP_PT` of a
 * printed x tick number (the bottom y or y2 tick meeting the first or last x
 * tick at a corner) is left out too, its gridline kept: y numbers stand twice
 * as close as x numbers (`TICK_EM`: 3 em against 6 em), so that axis loses
 * the least.
 */
function layoutPane(pane: PrintPane, built: BuiltPlot, k: number, frame: PtBox, widthPt: number, xLabels = true): PaneOut {
  const { model } = pane;
  const { x: ox, y: oy, w: fw, h: fh } = frame;
  const wU = fw * UNITS_PER_PT, hU = fh * UNITS_PER_PT;
  const tick = PRINT_TYPE.tickPt, label = PRINT_TYPE.labelPt;
  const parts: string[] = [];
  const texts: PrintText[] = [];
  const put = (d: Drawn) => { parts.push(d.svg); texts.push(d.text); };
  const ax = (px: number) => geo(ox * UNITS_PER_PT + px);
  const ay = (px: number) => geo(oy * UNITS_PER_PT + px);

  if (pane.spans?.length) parts.push(spansSvg(pane.spans, model, built, frame));
  if (pane.image) {
    const href = escAttr(pane.image);
    parts.push(`<image x="${u(ox)}" y="${u(oy)}" width="${u(fw)}" height="${u(fh)}" preserveAspectRatio="none" `
      + `image-rendering="pixelated" href="${href}" xlink:href="${href}"/>`);
  } else {
    const minor = `stroke="${PRINT_CHROME.gridMinor}" stroke-width="${sty(GRID_MINOR_PT)}"`;
    for (const px of built.xMinor) {
      parts.push(`<line data-role="axis" class="grid minor" x1="${ax(px)}" y1="${u(oy)}" x2="${ax(px)}" y2="${u(oy + fh)}" ${minor}/>`);
    }
    for (const px of built.yMinor) {
      parts.push(`<line data-role="axis" class="grid minor" x1="${u(ox)}" y1="${ay(px)}" x2="${u(ox + fw)}" y2="${ay(px)}" ${minor}/>`);
    }
    const grid = `stroke="${PRINT_CHROME.grid}" stroke-width="${sty(GRID_PT)}"`;
    for (const t of built.xTicks) {
      parts.push(`<line data-role="axis" class="grid" x1="${ax(t.px)}" y1="${u(oy)}" x2="${ax(t.px)}" y2="${u(oy + fh)}" ${grid}/>`);
    }
    for (const t of built.yTicks) {
      parts.push(`<line data-role="axis" class="grid" x1="${u(ox)}" y1="${ay(t.px)}" x2="${u(ox + fw)}" y2="${ay(t.px)}" ${grid}/>`);
    }
  }

  const clip = `pf-clip-${k}`;
  parts.push(`<defs><clipPath id="${clip}"><rect x="0" y="0" width="${geo(wU)}" height="${geo(hU)}"/></clipPath></defs>`);
  parts.push(`<g transform="translate(${u(ox)} ${u(oy)})" clip-path="url(#${clip})">`);
  // Plotted points (units in the data rect) for the legend's 'best' corner.
  const plotted: Array<[number, number]> = [];
  built.paths.forEach((p, i) => {
    const line = model.lines[i];
    if (p.d && !line.markerOnly) {
      const dash = p.dashed
        ? ` stroke-dasharray="${line.dash ? dashUnits(line.dash) : `${sty(DASH_PT[0])} ${sty(DASH_PT[1])}`}"` : '';
      parts.push(`<path d="${p.d}" fill="none" stroke="${escAttr(p.color)}" `
        + `stroke-width="${sty(p.width * LINE_PT_PER_PX)}" opacity="${opa(p.opacity)}"${dash} stroke-linejoin="round"/>`);
      for (const m of p.d.matchAll(PATH_VERTEX)) plotted.push([Number(m[1]), Number(m[2])]);
    }
    if (line.marker) {
      const pts = markerPoints(line, model, built, wU, hU);
      parts.push(markersSvg(line, pts));
      for (const pt of pts) plotted.push(pt);   // a loop: a spread of many markers could overflow the argument limit
    }
  });
  parts.push('</g>');

  parts.push(`<rect data-role="axis" class="frame" x="${u(ox)}" y="${u(oy)}" width="${u(fw)}" height="${u(fh)}" `
    + `fill="none" stroke="${PRINT_CHROME.frame}" stroke-width="${sty(FRAME_PT)}"/>`);

  const xTickY = oy + fh + TICK_PAD_PT + BASELINE_EM * tick;
  const xNums = (xLabels ? built.xTicks : []).map((t) =>
    flatText(printTick(t.text), 'tick', tick, 'middle', ox + t.px / UNITS_PER_PT, xTickY));
  const yNum = (t: BuiltTick, anchor: Anchor, x: number) =>
    flatText(printTick(t.text), 'tick', tick, anchor, x, oy + t.px / UNITS_PER_PT + Y_TICK_BASELINE_EM * tick);
  const clear = (d: Drawn) => xNums.every((x) => !near(d.text.box, x.text.box, CORNER_GAP_PT));
  for (const d of xNums) put(d);
  for (const t of built.yTicks) { const d = yNum(t, 'end', ox - TICK_PAD_PT); if (clear(d)) put(d); }
  for (const t of built.y2Ticks) { const d = yNum(t, 'start', ox + fw + TICK_PAD_PT); if (clear(d)) put(d); }

  if (built.xLabel && xLabels) {
    // Centred on the frame, but kept inside the canvas when it fits it.
    const w = measureText(built.xLabel, label);
    let cx = ox + fw / 2;
    if (w <= widthPt - 2 * EDGE_PT) cx = Math.min(Math.max(cx, EDGE_PT + w / 2), widthPt - EDGE_PT - w / 2);
    put(flatText(built.xLabel, 'label', label, 'middle', cx,
      oy + fh + TICK_PAD_PT + tick + LABEL_PAD_PT + BASELINE_EM * label));
  }
  if (built.yLabel) put(turnedText(built.yLabel, label, -90, EDGE_PT + BASELINE_EM * label, oy + fh / 2));
  if (model.y2Label && built.y2Ticks.length > 0) {
    put(turnedText(model.y2Label, label, 90, widthPt - EDGE_PT - BASELINE_EM * label, oy + fh / 2));
  }
  const points: Array<[number, number]> = [];
  for (const [X, Y] of plotted) {
    if (X >= 0 && X <= wU && Y >= 0 && Y <= hU) points.push([ox + X / UNITS_PER_PT, oy + Y / UNITS_PER_PT]);
  }
  const underPt = Math.max(oy + fh, ...texts.map((t) => t.box.y + t.box.h));
  return { svg: parts.join(''), texts, points, underPt };
}

/**
 * How a figure's data height is shared among its `n` panes, top to bottom:
 * `'bode'` takes two panes (`BODE_SPLIT`), `'stack'` 2 to 6 (`STACK_PANES`)
 * in equal shares, every other kind one. Throws on any other count.
 */
function paneShares(kind: FigureKind, n: number): readonly number[] {
  if (kind === 'stack') {
    if (n < STACK_PANES[0] || n > STACK_PANES[1]) {
      throw new Error(`printFigureSvg: kind 'stack' takes ${STACK_PANES[0]} to ${STACK_PANES[1]} panes, got ${n}`);
    }
    return Array.from({ length: n }, () => 1 / n);
  }
  const want = kind === 'bode' ? 2 : 1;
  if (n !== want) {
    throw new Error(`printFigureSvg: kind '${kind}' takes ${want === 1 ? 'one pane' : 'two panes'}, got ${n}`);
  }
  return want === 2 ? BODE_SPLIT : [1];
}

/** One `M`/`L` vertex of a built path: its x and y in units. */
const PATH_VERTEX = /[ML](-?[\d.]+(?:e[+-]?\d+)?),(-?[\d.]+(?:e[+-]?\d+)?)/g;

/**
 * A line's marker centres, in units relative to the data rect: its raw points
 * mapped through the built domains (log where the axis is log, never on a
 * square Nyquist model), skipping points outside them.
 */
function markerPoints(line: PlotLine, model: PlotModel, built: BuiltPlot, wU: number, hU: number): Array<[number, number]> {
  const right = line.yAxis === 'right';
  const xd = built.xDomain;
  const yd: readonly [number, number] = right ? model.y2Range ?? [0, 1] : built.yDomain;
  const logX = model.xScale === 'log' && !model.squareAspect;
  const logY = !right && model.yLogAxis === true && !model.squareAspect;
  const sx = (logX ? scaleLog : scaleLinear)(xd[0], xd[1], 0, wU);
  const sy = (logY ? scaleLog : scaleLinear)(yd[0], yd[1], hU, 0);
  const [xlo, xhi] = [Math.min(xd[0], xd[1]), Math.max(xd[0], xd[1])];
  const [ylo, yhi] = [Math.min(yd[0], yd[1]), Math.max(yd[0], yd[1])];
  const pts: Array<[number, number]> = [];
  const n = Math.min(line.x.length, line.y.length);
  for (let i = 0; i < n; i++) {
    const xv = line.x[i], yv = line.y[i];
    if (!(xv >= xlo && xv <= xhi && yv >= ylo && yv <= yhi)) continue;
    const X = sx(xv), Y = sy(yv);
    if (Number.isFinite(X) && Number.isFinite(Y)) pts.push([X, Y]);
  }
  return pts;
}

/**
 * A line's markers at `pts` (units relative to the data rect): a ○ or a ●
 * per point, or one path of ×s or +s, in the line's colour and opacity; ''
 * with no points.
 */
function markersSvg(line: PlotLine, pts: ReadonlyArray<readonly [number, number]>): string {
  if (pts.length === 0) return '';
  const stroke = escAttr(line.color), op = opa(line.opacity);
  if (line.marker === 'o') {
    return pts.map(([X, Y]) => `<circle cx="${geo(X)}" cy="${geo(Y)}" r="${sty(CIRCLE_R_PT)}" fill="none" `
      + `stroke="${stroke}" stroke-width="${sty(CIRCLE_STROKE_PT)}" opacity="${op}"/>`).join('');
  }
  if (line.marker === 'dot') {
    return pts.map(([X, Y]) => `<circle cx="${geo(X)}" cy="${geo(Y)}" r="${sty(DOT_R_PT)}" fill="${stroke}" `
      + `stroke="none" opacity="${op}"/>`).join('');
  }
  const h = MARK_HALF_PT * UNITS_PER_PT;
  const d = line.marker === '+'
    ? pts.map(([X, Y]) => `M${geo(X - h)},${geo(Y)}L${geo(X + h)},${geo(Y)}M${geo(X)},${geo(Y - h)}L${geo(X)},${geo(Y + h)}`).join('')
    : pts.map(([X, Y]) => `M${geo(X - h)},${geo(Y - h)}L${geo(X + h)},${geo(Y + h)}`
      + `M${geo(X - h)},${geo(Y + h)}L${geo(X + h)},${geo(Y - h)}`).join('');
  return `<path d="${d}" fill="none" stroke="${stroke}" stroke-width="${sty(CROSS_STROKE_PT)}" opacity="${op}"/>`;
}

/** Pitch (perpendicular) and stroke of a hatched span's diagonal lines, pt: the screen's 6 px and 2 px pattern at `DASH_PT_PER_PX`. */
const HATCH_PITCH_PT = 6 * DASH_PT_PER_PX;
const HATCH_STROKE_PT = 2 * DASH_PT_PER_PX;

/**
 * A pane's shaded x intervals (`PrintPane.spans`), in absolute units: each a
 * `data-role="span"` rect over the frame's full height, its x ends mapped
 * through the pane's built x domain (log where the axis is log, never on a
 * square Nyquist model; an end at or below 0 on a log axis is the frame's
 * left edge) and clipped to the frame; a span with nothing inside the frame is
 * left out. A hatched span is filled at half its opacity, then crossed by
 * `/` lines `HATCH_PITCH_PT` apart (anchored to the canvas, so neighbouring
 * spans continue one pattern) stroked at twice its opacity, at most 1.
 */
function spansSvg(spans: readonly PrintSpan[], model: PlotModel, built: BuiltPlot, frame: PtBox): string {
  const wU = frame.w * UNITS_PER_PT, hU = frame.h * UNITS_PER_PT;
  const xd = built.xDomain;
  const logX = model.xScale === 'log' && !model.squareAspect;
  const sx = (logX ? scaleLog : scaleLinear)(xd[0], xd[1], 0, wU);
  const at = (v: number): number => {
    const p = logX && v <= 0 ? -Infinity : sx(v);
    return Number.isNaN(p) ? NaN : Math.min(wU, Math.max(0, p));
  };
  const X0 = frame.x * UNITS_PER_PT, Y0 = frame.y * UNITS_PER_PT;
  const parts: string[] = [];
  for (const s of spans) {
    const a0 = at(s.x0), b0 = at(s.x1);
    if (!Number.isFinite(a0) || !Number.isFinite(b0)) continue;
    const a = Math.min(a0, b0), w = Math.abs(b0 - a0);
    if (!(w > 0)) continue;
    const fill = escAttr(s.color);
    parts.push(`<rect data-role="span" x="${geo(X0 + a)}" y="${geo(Y0)}" width="${geo(w)}" height="${geo(hU)}" `
      + `fill="${fill}" fill-opacity="${opa(s.hatch ? s.opacity / 2 : s.opacity)}"/>`);
    if (s.hatch) parts.push(hatchSvg(X0 + a, Y0, w, hU, fill, Math.min(1, 2 * s.opacity)));
  }
  return parts.join('');
}

/**
 * `/` hatch lines over the rect at (`x`, `y`) of size `w` × `h` (units): the
 * lines x + y = C for every multiple C of the pitch × √2 that crosses it, each
 * cut to the rect, as one path; '' when none crosses it.
 */
function hatchSvg(x: number, y: number, w: number, h: number, stroke: string, opacity: number): string {
  const step = HATCH_PITCH_PT * UNITS_PER_PT * Math.SQRT2;
  let d = '';
  for (let C = Math.ceil((x + y) / step) * step; C <= x + w + y + h; C += step) {
    const xa = Math.max(x, C - (y + h)), xb = Math.min(x + w, C - y);
    if (xb > xa) d += `M${geo(xa)},${geo(C - xa)}L${geo(xb)},${geo(C - xb)}`;
  }
  return d ? `<path class="hatch" d="${d}" fill="none" stroke="${stroke}" stroke-width="${sty(HATCH_STROKE_PT)}" `
    + `stroke-opacity="${opa(opacity)}"/>` : '';
}

/**
 * Lay a figure out for print and return its SVG and layout.
 *
 * The figure is `widthMm` wide (pt = mm / 25.4 × 72) and `FIGURE_ASPECTS[kind]`
 * shaped (`STACK_ASPECT`, 4:5, for a `'stack'`). Margins come from the measured text: on the left the y label line,
 * the widest y tick number and their gaps (0.35 × 10 pt, 0.4 × 9 pt) from a
 * 3 pt canvas edge; on the right the same for a right axis, else 6.5 pt; at
 * least enough that the end x tick numbers stay 1 pt inside the canvas; 5.4 pt
 * on top; the x tick and x label lines below. When a rotated y or y2 label
 * plus 18 pt is longer than the data height, the height grows to fit and
 * `grown` and `grownFor.labels` are true; the type never shrinks.
 *
 * Ticks are laid out at the printed size: `buildPlot` runs at each frame's
 * size in units with the 9 pt figure font and its `measureText`, so the tick
 * engine (`lib/plot/ticks.ts`) picks as many numbers as fit that frame (a
 * wider figure prints more), never overlapping, by the screen's rules and at
 * the model's grid level. The margins depend on the tick numbers and the tick
 * numbers on the frame, so the layout settles: from the margins with no tick
 * numbers, each pass lays the frames out from the margins (growing the height
 * for the labels as above), builds every pane in its frame and measures the
 * margins its numbers need, until no margin and not the data height moves by
 * 0.1 pt, at most 6 passes. The panes are drawn from the builds of that last
 * pass, so the numbers drawn are the ones the margins were measured from. A
 * frame on the edge of fitting one more number can flip between two layouts
 * (the extra end number needs a wider margin, which then leaves no room for
 * it); one that has not settled in 6 passes is drawn from the last pass whose
 * numbers fit inside its own margins.
 *
 * Tick numbers print the engine's text with a true minus (`printTick`), the x
 * and y labels the engine's resolved labels (`Frequency (kHz)` over kHz
 * numbers); the y2 label is the model's. A y or y2 number that would come
 * within 1 pt of a printed x number is left out, its gridline kept: that is
 * the bottom y or y2 tick meeting the first or last x tick at a corner (a
 * phase pane's −180 over a log axis's first decade, coherence's 0 beside the
 * last x number), and the y axis gives way because its numbers stand twice
 * as close.
 *
 * A `squareAspect` (Nyquist) pane draws in a centred square. Data lines print
 * at 2/3 pt per on-screen px, dashed 2.4/1.8 pt; frame 0.6 pt `#3f4652`;
 * labelled gridlines 0.4 pt `#dfe2e7`, and the unlabelled ones a finer grid
 * level adds 0.3 pt `#eceef1` (`PRINT_CHROME.gridMinor`), drawn first; no
 * gridlines under an image; text `#1d2027` in `FIGURE_FONT_STACK`; no tick
 * marks. A line's own dash (`PlotLine.dash`, on-screen px) prints at 0.6 pt
 * per px, as the default does. Markers (`PlotLine.marker`) are 2.2 pt
 * half-size: × and + stroked 0.7 pt, ○ radius 2.6 pt stroked 0.9 pt, ● a
 * filled circle of radius 2.2 pt. A pane's `spans` are drawn first, under its
 * gridlines (see `PrintSpan`): `data-role="span"` rects over the frame's full
 * height, clipped to it, a hatched one crossed by 1.2 pt lines 3.6 pt apart.
 *
 * Lays out one pane (`'default'`, `'nyquist'`), or for `'bode'` two stacked
 * panes (magnitude, then phase), or for `'stack'` 2 to 6, and throws on any
 * other count (`printFigureSvg: kind 'stack' takes 2 to 6 panes, got <n>`).
 * Stacked panes share one set of margins, so their frames share left and
 * right edges; the data height (after `PANE_GAP_PT` of gap between each two)
 * splits by `BODE_SPLIT` for Bode and equally for a stack; the grow rule is
 * per pane (label need ÷ share); only the last pane prints x numbers and the
 * x label, the others keep their gridlines. Data lines are stroked with round
 * joins.
 *
 * A `legend` is laid out by `layoutPrintLegend` (`legendOverlay.ts`) in the
 * first pane's frame (Bode: the magnitude pane), at its placement, `'best'`
 * counting that pane's drawn path vertices and marker centres inside the
 * frame. One that cannot sit in the frame goes below the last pane's x label
 * and grows the height by what it needs (`grown` and `grownFor.legend` true). Its labels join
 * `texts` with `role: 'legend'`, its box is `legendBox`, and it is drawn last,
 * over the panes.
 */
export function printFigureSvg(input: PrintFigureInput): PrintFigure {
  const shares = paneShares(input.kind, input.panes.length);
  const W = input.widthMm * PT_PER_MM;
  const H0 = W / (input.kind === 'stack' ? STACK_ASPECT : FIGURE_ASPECTS[input.kind]);
  const gaps = PANE_GAP_PT * (shares.length - 1);

  // The data height is what is left after the margins and the gaps, shared by
  // `shares`, or the most any pane's rotated labels need for its share.
  const dataHeight = (m: Margins, texts: readonly PaneText[]) => ({
    room: H0 - m.top - m.bottom - gaps,
    need: Math.max(...texts.map((p, i) => labelNeed(p) / shares[i])),
  });
  // One pass: frames from the margins, every pane built in its frame.
  const passAt = (m: Margins, texts: readonly PaneText[]) => {
    const { room, need } = dataHeight(m, texts);
    const dataH = Math.max(room, need);
    const frames: PtBox[] = [];
    let y = m.top;
    for (let i = 0; i < input.panes.length; i++) {
      const slot: PtBox = { x: m.left, y, w: Math.max(1, W - m.left - m.right), h: dataH * shares[i] };
      frames.push(frameIn(slot, input.panes[i].model.squareAspect));
      y += slot.h + PANE_GAP_PT;
    }
    return { m, dataH, grownLabels: need > room, frames, builds: input.panes.map((p, i) => measurePane(p, frames[i])) };
  };
  // Settle: from the margins with no tick numbers, until the margins the
  // numbers need (and the data height) stop moving. A frame on the edge of
  // fitting one more number can flip between two layouts; then the last pass
  // whose numbers fit inside its own margins is drawn.
  const bare = input.panes.map(bareText);
  let pass = passAt(figureMargins(bare, W), bare);
  let fitting: typeof pass | null = null;
  for (let n = 1; ; n++) {
    const texts = pass.builds.map((b) => b.text);
    const m = figureMargins(texts, W);
    const { room, need } = dataHeight(m, texts);
    const shift = [Math.max(room, need) - pass.dataH, ...SIDES.map((k) => m[k] - pass.m[k])];
    if (Math.max(...shift.map(Math.abs)) < SETTLE_PT) { fitting = pass; break; }
    if (Math.max(...shift) < SETTLE_PT) fitting = pass;
    if (n === MAX_SETTLE_PASSES) break;
    pass = passAt(m, texts);
  }
  pass = fitting ?? pass;
  const { m, frames } = pass;
  const grownFor = { labels: pass.grownLabels, legend: false };
  let H = pass.dataH + gaps + m.top + m.bottom;
  const outs = input.panes.map((pane, i) =>
    layoutPane(pane, pass.builds[i].built, i, frames[i], W, i === input.panes.length - 1));

  // The legend goes in the first pane's frame, or below the last pane's x
  // label, which grows the figure.
  const texts = outs.flatMap((o) => o.texts);
  const legend = input.legend
    ? layoutPrintLegend({
      legend: input.legend, frame: frames[0], canvas: { w: W, h: H },
      belowTopPt: outs[outs.length - 1].underPt, points: outs[0].points,
    })
    : null;
  if (legend) {
    if (legend.extraHeightPt > 0) { H += legend.extraHeightPt; grownFor.legend = true; }
    texts.push(...legend.texts);
  }

  const svg = `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" `
    + `width="${W.toFixed(2)}pt" height="${H.toFixed(2)}pt" viewBox="0 0 ${u(W)} ${u(H)}">`
    + `<rect data-role="plot-bg" x="0" y="0" width="${u(W)}" height="${u(H)}" fill="${PRINT_CHROME.bg}"/>`
    + outs.map((o) => o.svg).join('')
    + (legend?.svg ?? '')
    + '</svg>';
  return { svg, widthPt: W, heightPt: H, grown: grownFor.labels || grownFor.legend, grownFor, texts, frames, legendBox: legend?.box ?? null };
}
