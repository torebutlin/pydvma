// figureSave.ts — what Save Figure writes, shared by the top bar's Save Figure
// and the Export stage card (both run App's `saveFigure`), and the per-chart
// saves of the damping panel and the overlap view (`saveFigureFiles`,
// `saveCsvFile`).
//
// The choices (PNG / PDF, background, width) live in a store rather than in the
// Export card: the card unmounts whenever another stage is active, and the
// top bar's button must save with what the card last showed. The naming rules
// are pure functions so they carry the unit tests.
import { get, writable } from 'svelte/store';
import { figureBytes, type BackgroundMode } from './figure';
import { missingGlyphs } from './figureFont';
import { printFigureSvg, type PrintFigure, type PrintFigureInput } from './printFigure';

/** A figure file format. */
export type FigureFormat = 'png' | 'pdf';

/** The Export stage's figure choices: which formats to write, on what background. */
export interface FigureOptions {
  png: boolean;
  pdf: boolean;
  bg: BackgroundMode;
  /** Printed width of the figure in millimetres (labels print at 10 pt at this width). */
  widthMm: number;
}

/** Default printed figure width in millimetres. */
export const DEFAULT_FIGURE_WIDTH_MM = 160;
/** Quick-pick printed widths (mm) offered beside the width field. */
export const FIGURE_WIDTH_PRESETS = [90, 140, 160, 190] as const;
/** The printed widths (mm) a figure may take: [min, max]. */
export const FIGURE_WIDTH_RANGE = [40, 300] as const;

/** The figure choices for this session (not persisted): PNG on white, 160 mm, to start. */
export const figureOptions = writable<FigureOptions>({
  png: true, pdf: false, bg: 'white', widthMm: DEFAULT_FIGURE_WIDTH_MM,
});

/** A typed width as a number of mm within `FIGURE_WIDTH_RANGE`; anything non-numeric gives the 160 mm default. */
export function clampFigureWidth(v: unknown): number {
  if (v === '' || v === null || v === undefined) return DEFAULT_FIGURE_WIDTH_MM;
  const n = Number(v);
  if (!Number.isFinite(n)) return DEFAULT_FIGURE_WIDTH_MM;
  return Math.min(FIGURE_WIDTH_RANGE[1], Math.max(FIGURE_WIDTH_RANGE[0], n));
}

/**
 * Sentences for the toast after a save: `grown` when the layout was made
 * taller, naming why from `grownFor` (its labels at 10 pt, a legend below the
 * axes, or both; null when it did not grow), `glyphs` when a PDF is being written and
 * its embedded font lacks some characters in the figure (null otherwise).
 */
export function figureNotes(
  fig: Pick<PrintFigure, 'grownFor' | 'texts'>, formats: readonly FigureFormat[],
): { grown: string | null; glyphs: string | null } {
  const { labels, legend } = fig.grownFor;
  const base = 'laid out taller than its usual shape';
  const grown = labels && legend ? `${base} so the labels fit at 10 pt and the legend fits below the axes`
    : labels ? `${base} so the labels fit at 10 pt`
    : legend ? `${base} to fit the legend below the axes` : null;
  let glyphs: string | null = null;
  if (formats.includes('pdf')) {
    const missing = missingGlyphs(fig.texts.map((t) => t.text));
    if (missing.length) {
      glyphs = `The PDF can't draw ${missing.join(' ')}: those characters print as boxes there. The PNG shows them.`;
    }
  }
  return { grown, glyphs };
}

/**
 * The error toast for a figure save that threw. When some files were already
 * written (a PNG, then its PDF failed), it names them first so the message does
 * not read as though nothing was saved: `Saved a.png; PDF failed: <reason>`.
 * With nothing written: `<what> failed: <reason>`. `failing` is the format
 * being written when it threw (null before any file was started).
 */
export function figureSaveError(
  what: string, saved: readonly string[], failing: FigureFormat | null, e: unknown,
): string {
  const reason = e instanceof Error ? e.message : String(e);
  if (!saved.length) return `${what} failed: ${reason}`;
  return `Saved ${saved.join(' and ')}; ${failing ? failing.toUpperCase() : what} failed: ${reason}`;
}

/** The extensions a figure name may carry; the served Save dialog keeps either as typed. */
export const FIGURE_EXTENSIONS = ['.png', '.pdf'];

/** The time stamp in saved file names: `YYYY-MM-DD_HHMM`, local time. */
export function figureStamp(now: Date): string {
  const p = (n: number) => String(n).padStart(2, '0');
  return `${now.getFullYear()}-${p(now.getMonth() + 1)}-${p(now.getDate())}_${p(now.getHours())}${p(now.getMinutes())}`;
}

/** Default figure name: pydvma_figure_YYYY-MM-DD_HHMM (no extension). */
export function defaultFigureName(now: Date): string {
  return `pydvma_figure_${figureStamp(now)}`;
}

/** The ticked formats, PNG first (empty when neither is ticked). */
export function figureFormats(o: FigureOptions): FigureFormat[] {
  const out: FigureFormat[] = [];
  if (o.png) out.push('png');
  if (o.pdf) out.push('pdf');
  return out;
}

/** `name` (a file name or a full path) without a trailing .png / .pdf, in any case. */
export function figureStem(name: string): string {
  return name.replace(/\.(png|pdf)$/i, '');
}

/**
 * The files one Save Figure writes for the chosen `name` (a file name or a
 * full path). With both formats ticked: `<stem>.png` and `<stem>.pdf` side by
 * side, whatever extension the name carries, so one Save dialog covers both.
 * With one: the name's own .png / .pdf decides the format (typing `beam.pdf`
 * saves a PDF even when PNG is ticked), and a name with neither gets the
 * ticked format's extension.
 */
export function figureTargets(
  name: string, formats: readonly FigureFormat[],
): { name: string; format: FigureFormat }[] {
  const stem = figureStem(name);
  if (formats.length > 1) return formats.map((format) => ({ name: `${stem}.${format}`, format }));
  const typed = /\.(png|pdf)$/i.exec(name);
  if (typed) return [{ name, format: typed[1].toLowerCase() as FigureFormat }];
  return formats.map((format) => ({ name: `${name}.${format}`, format }));
}

/**
 * Where a chart's save goes: writes `bytes` as `name` and resolves to where it
 * went, null when the user cancelled, or nothing (the file is then named by
 * `name`). The app's is the working folder or a download (`App.saveDampingFile`).
 */
export type SaveFileFn = (name: string, bytes: Uint8Array) => Promise<string | null | void>;

/** A toast. */
export type NotifyFn = (message: string, level: 'success' | 'error' | 'info') => void;

/** One chart's figure save (`saveFigureFiles`). */
export interface FigureFilesSave {
  /** File name stem: the files are `<stem>_<figureStamp>.<format>`. */
  stem: string;
  /** What the save is called in an error toast ('Chart save' gives 'Chart save failed: …'). */
  what: string;
  /** The figure at a printed width in mm (already clamped), or null when the chart has nothing to save. */
  build: (widthMm: number) => PrintFigureInput | null | undefined;
  onsavefile: SaveFileFn;
  notify: NotifyFn;
  /** The figure choices (default: the session's `figureOptions`). */
  options?: FigureOptions;
  /** The clock for the stamp (default: now). */
  now?: Date;
  /** The file writer (default: `figureBytes`). */
  render?: (fig: PrintFigure, format: FigureFormat, bg: BackgroundMode) => Promise<Uint8Array>;
}

/**
 * Save one chart as a figure with the Export stage's choices, as the damping
 * panel and the overlap view do: one file per ticked format, named
 * `<stem>_<stamp>.<format>`, built at the clamped printed width before the
 * first await (a change on screen while a file is written cannot change it).
 *
 * Toasts: no format ticked or nothing to save → an info toast and no file; a
 * cancelled save stops the rest silently; else 'Saved <where> and <where>',
 * with the grown-layout note (`figureNotes`) and, for a PDF, the
 * missing-glyph note. A failure names what was already written
 * (`figureSaveError`).
 */
export async function saveFigureFiles(t: FigureFilesSave): Promise<void> {
  const opts = t.options ?? get(figureOptions);
  const formats = figureFormats(opts);
  if (formats.length === 0) {
    t.notify('Pick at least one figure format (PNG or PDF) in the Export stage.', 'info');
    return;
  }
  const render = t.render ?? figureBytes;
  const saved: string[] = [];
  const written: FigureFormat[] = [];
  let failing: FigureFormat | null = null;
  try {
    const input = t.build(clampFigureWidth(opts.widthMm));
    if (!input) { t.notify('Nothing to save in this chart yet.', 'info'); return; }
    const fig = printFigureSvg(input);
    const stamp = figureStamp(t.now ?? new Date());
    for (const format of formats) {
      failing = format;
      const name = `${t.stem}_${stamp}.${format}`;
      const where = await t.onsavefile(name, await render(fig, format, opts.bg));
      if (where === null) break;   // the user cancelled the save: skip the rest
      saved.push(where ?? name);
      written.push(format);
    }
    if (saved.length) {
      const notes = figureNotes(fig, written);
      t.notify(`Saved ${saved.join(' and ')}${notes.grown ? `, ${notes.grown}` : ''}`, 'success');
      if (notes.glyphs) t.notify(notes.glyphs, 'info');
    }
  } catch (e) {
    // A PDF failing after its PNG was written still says the PNG was saved.
    t.notify(figureSaveError(t.what, saved, failing, e), 'error');
  }
}

/**
 * Save a table as `<stem>_<figureStamp>.csv` (`csv()` is called inside the
 * save, so a failure to build it is reported too): 'Saved <where>' on
 * success, nothing on a cancel, 'CSV save failed: <reason>' on an error.
 */
export async function saveCsvFile(t: {
  stem: string; csv: () => string; onsavefile: SaveFileFn; notify: NotifyFn; now?: Date;
}): Promise<void> {
  try {
    const name = `${t.stem}_${figureStamp(t.now ?? new Date())}.csv`;
    const where = await t.onsavefile(name, new TextEncoder().encode(t.csv()));
    if (where !== null) t.notify(`Saved ${where ?? name}`, 'success');
  } catch (e) {
    t.notify(`CSV save failed: ${e instanceof Error ? e.message : e}`, 'error');
  }
}
