/**
 * The units, sizes and SVG writers that the print renderer (`printFigure.ts`)
 * and the print legend (`legendOverlay.ts`) share.
 *
 * A leaf: it imports only the figure font, never either of those modules, so
 * neither depends on the other at run time. `printFigure.ts` re-exports
 * `PRINT_TYPE` and `UNITS_PER_PT`, which belong to its public contract.
 *
 * Numbers are written in SVG units (`UNITS_PER_PT` = 4 per pt): geometry with
 * one decimal (`geo`, `u`), style numbers with at most one decimal and no
 * trailing `.0` (`sty`).
 */
import { FIGURE_FONT_STACK } from './figureFont';

/**
 * Print type sizes in points: 10 pt axis labels, 9 pt tick numbers and 9 pt
 * legend text. They never shrink: a narrow figure is laid out again instead.
 */
export const PRINT_TYPE = { labelPt: 10, tickPt: 9, legendPt: 9 } as const;

/**
 * SVG user units per point. The viewBox is in quarter points, so `buildPlot`,
 * called with the data rect in units, keeps 4 decimation columns per pt
 * (288 per inch: about 2.1 px each at 600 dpi, where a pt is 8.33 px). Every
 * size in the SVG is given in units.
 */
export const UNITS_PER_PT = 4;

/** Gap from the canvas edge to the outermost text or legend, pt. */
export const EDGE_PT = 3;
/** Dash and gap of a dashed data line or legend swatch, pt (the screen's `4 3` px × 0.6). */
export const DASH_PT = [2.4, 1.8] as const;
/** Points per on-screen px of a dash pattern (`DASH_PT` is the screen's `4 3` px at this scale). */
export const DASH_PT_PER_PX = 0.6;
/** Marker half-size, pt: a × or a + spans twice this each way. */
export const MARK_HALF_PT = 2.2;
/** Stroke width of a × or + marker, pt. */
export const CROSS_STROKE_PT = 0.7;
/** Radius of a ○ marker, pt. */
export const CIRCLE_R_PT = 2.6;
/** Stroke width of a ○ marker, pt. */
export const CIRCLE_STROKE_PT = 0.9;
/** Radius of a ● (filled) marker, pt. */
export const DOT_R_PT = 2.2;

/** A geometry value (position, size, path coordinate) already in units: one decimal. */
export function geo(units: number): string {
  const s = units.toFixed(1);
  return s === '-0.0' ? '0.0' : s;
}
/** A position or size given in pt, written in units (one decimal). */
export function u(pt: number): string { return geo(pt * UNITS_PER_PT); }
/**
 * A style number given in pt (stroke width, radius, font size, dash), written
 * in units with at most one decimal and no trailing `.0`.
 */
export function sty(pt: number): string { return String(+(pt * UNITS_PER_PT).toFixed(1)); }
/** An opacity, to three decimals. */
export function opa(v: number): string { return String(+v.toFixed(3)); }

/**
 * A `stroke-dasharray` value for print: an on-screen px dash pattern (`'6 3'`,
 * spaces or commas between the numbers) scaled by `DASH_PT_PER_PX` to pt and
 * written as style numbers in units (`'6 3'` → `'14.4 7.2'`). Numbers that do
 * not parse are dropped.
 */
export function dashUnits(dashPx: string): string {
  return dashPx.trim().split(/[\s,]+/).map(Number).filter((v) => Number.isFinite(v) && v >= 0)
    .map((v) => sty(v * DASH_PT_PER_PX)).join(' ');
}

/** Escape SVG text content (`&`, `<`, `>`). */
export function escText(s: string): string { return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'); }
/** Escape a double-quoted SVG attribute value. */
export function escAttr(s: string): string { return escText(s).replace(/"/g, '&quot;'); }

/** `FIGURE_FONT_STACK`, escaped for a `font-family="…"` attribute. */
export const FONT_FAMILY_ATTR = escAttr(FIGURE_FONT_STACK);
