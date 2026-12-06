import { describe, expect, it, test } from 'vitest';
import { get } from 'svelte/store';
import {
  clampFigureWidth, defaultFigureName, figureFormats, figureNotes, figureOptions, figureSaveError, figureStem,
  figureTargets, figureStamp, saveCsvFile, saveFigureFiles, type FigureFormat, type FigureOptions,
} from '../../src/lib/export/figureSave';
import type { PrintFigure, PrintFigureInput } from '../../src/lib/export/printFigure';

test('the default figure name is stamped from the clock, without an extension', () => {
  expect(defaultFigureName(new Date(2026, 9, 26, 9, 5))).toBe('pydvma_figure_2026-10-26_0905');
});

test('the shared figure options start as PNG on white', () => {
  expect(get(figureOptions)).toEqual({ png: true, pdf: false, bg: 'white', widthMm: 160 });
});

test('figureFormats lists the ticked formats, PNG first', () => {
  expect(figureFormats({ png: true, pdf: false, bg: 'white', widthMm: 160 })).toEqual(['png']);
  expect(figureFormats({ png: false, pdf: true, bg: 'white', widthMm: 160 })).toEqual(['pdf']);
  expect(figureFormats({ png: true, pdf: true, bg: 'dark', widthMm: 160 })).toEqual(['png', 'pdf']);
  expect(figureFormats({ png: false, pdf: false, bg: 'white', widthMm: 160 })).toEqual([]);
});

test('figureStem drops a trailing .png / .pdf in any case, and nothing else', () => {
  expect(figureStem('/lab/beam.png')).toBe('/lab/beam');
  expect(figureStem('beam.PDF')).toBe('beam');
  expect(figureStem('beam.v2')).toBe('beam.v2');
  expect(figureStem('beam')).toBe('beam');
});

test('one format: the name\'s own .png / .pdf decides, else the ticked format is added', () => {
  expect(figureTargets('/lab/beam.png', ['png'])).toEqual([{ name: '/lab/beam.png', format: 'png' }]);
  // Typing beam.pdf in the Save dialog saves a PDF, not beam.pdf.png.
  expect(figureTargets('/lab/beam.pdf', ['png'])).toEqual([{ name: '/lab/beam.pdf', format: 'pdf' }]);
  expect(figureTargets('/lab/beam.PNG', ['pdf'])).toEqual([{ name: '/lab/beam.PNG', format: 'png' }]);
  expect(figureTargets('beam', ['pdf'])).toEqual([{ name: 'beam.pdf', format: 'pdf' }]);
});

test('both formats: one name, two files side by side', () => {
  expect(figureTargets('/lab/beam.png', ['png', 'pdf'])).toEqual([
    { name: '/lab/beam.png', format: 'png' },
    { name: '/lab/beam.pdf', format: 'pdf' },
  ]);
  expect(figureTargets('C:\\lab\\beam.pdf', ['png', 'pdf'])).toEqual([
    { name: 'C:\\lab\\beam.png', format: 'png' },
    { name: 'C:\\lab\\beam.pdf', format: 'pdf' },
  ]);
  expect(figureTargets('beam', ['png', 'pdf'])).toEqual([
    { name: 'beam.png', format: 'png' },
    { name: 'beam.pdf', format: 'pdf' },
  ]);
});

test('clampFigureWidth keeps the width in 40-300 mm and falls back to 160', () => {
  expect(clampFigureWidth(90)).toBe(90); expect(clampFigureWidth('120')).toBe(120);
  expect(clampFigureWidth(20)).toBe(40); expect(clampFigureWidth(500)).toBe(300);
  expect(clampFigureWidth(NaN)).toBe(160); expect(clampFigureWidth('')).toBe(160); expect(clampFigureWidth(undefined)).toBe(160);
});

test('figureNotes says why a figure grew, and names glyphs the PDF lacks only when writing a PDF', () => {
  const t = (text: string) => ({ text, role: 'legend' as const, box: { x: 0, y: 0, w: 1, h: 1 } });
  const none = { labels: false, legend: false };
  expect(figureNotes({ grownFor: { labels: true, legend: false }, texts: [] }, ['png']).grown)
    .toBe('laid out taller than its usual shape so the labels fit at 10 pt');
  expect(figureNotes({ grownFor: { labels: false, legend: true }, texts: [] }, ['png']).grown)
    .toBe('laid out taller than its usual shape to fit the legend below the axes');
  expect(figureNotes({ grownFor: { labels: true, legend: true }, texts: [] }, ['png']).grown)
    .toBe('laid out taller than its usual shape so the labels fit at 10 pt and the legend fits below the axes');
  expect(figureNotes({ grownFor: none, texts: [t('漢 set')] }, ['png']).glyphs).toBeNull();
  expect(figureNotes({ grownFor: none, texts: [t('漢 set')] }, ['png', 'pdf']).glyphs)
    .toBe("The PDF can't draw 漢: those characters print as boxes there. The PNG shows them.");
  expect(figureNotes({ grownFor: none, texts: [t('ok')] }, ['pdf'])).toEqual({ grown: null, glyphs: null });
});

test('a save that fails part-way names the files already written', () => {
  const e = new Error('font fetch failed: 503');
  expect(figureSaveError('Figure export', ['/lab/a.png'], 'pdf', e))
    .toBe('Saved /lab/a.png; PDF failed: font fetch failed: 503');
  expect(figureSaveError('Chart save', [], 'png', e)).toBe('Chart save failed: font fetch failed: 503');
  expect(figureSaveError('Figure export', [], null, 'boom')).toBe('Figure export failed: boom');
});

test('figureStamp is YYYY-MM-DD_HHMM in local time', () => {
  expect(figureStamp(new Date(2026, 11, 6, 9, 5))).toBe('2026-12-06_0905');
});

describe('saveFigureFiles and saveCsvFile (the damping and overlap saves)', () => {
  const NOW = new Date(2026, 11, 6, 9, 5);
  const opts = (o: Partial<FigureOptions> = {}): FigureOptions => ({ png: true, pdf: false, bg: 'white', widthMm: 160, ...o });
  const input = (widthMm: number, yLabel = 'y'): PrintFigureInput => ({
    panes: [{ model: { lines: [], xLabel: 'x', yLabel, xRange: [0, 1], yRange: [0, 1] } }], kind: 'default', widthMm,
  });
  /** A recording delivery and toast sink; `answer(name)` is what the save resolves to. */
  function harness(answer: (name: string) => string | null | void = (n) => `/dir/${n}`) {
    const files: { name: string; bytes: Uint8Array }[] = [];
    const toasts: [string, string][] = [];
    return {
      files, toasts,
      onsavefile: async (name: string, bytes: Uint8Array) => { files.push({ name, bytes }); return answer(name); },
      notify: (m: string, l: 'success' | 'error' | 'info') => { toasts.push([m, l]); },
    };
  }
  const render = async (_f: PrintFigure, format: FigureFormat, bg: string) => new TextEncoder().encode(`${format}:${bg}`);

  it('writes one stamped file per ticked format, built at the clamped width, and says where', async () => {
    const h = harness();
    const widths: number[] = [];
    await saveFigureFiles({ stem: 'damping-edc', what: 'Chart save', onsavefile: h.onsavefile, notify: h.notify,
      build: (w) => { widths.push(w); return input(w); }, options: opts({ pdf: true, widthMm: 10, bg: 'dark' }), now: NOW, render });
    expect(widths).toEqual([40]);
    expect(h.files.map((f) => [f.name, new TextDecoder().decode(f.bytes)])).toEqual([
      ['damping-edc_2026-12-06_0905.png', 'png:dark'], ['damping-edc_2026-12-06_0905.pdf', 'pdf:dark'],
    ]);
    expect(h.toasts).toEqual([
      ['Saved /dir/damping-edc_2026-12-06_0905.png and /dir/damping-edc_2026-12-06_0905.pdf', 'success'],
    ]);
  });
  it('asks for a format when none is ticked, and builds nothing', async () => {
    const h = harness();
    let built = false;
    await saveFigureFiles({ stem: 's', what: 'Chart save', onsavefile: h.onsavefile, notify: h.notify,
      build: (w) => { built = true; return input(w); }, options: opts({ png: false }), now: NOW, render });
    expect(built).toBe(false);
    expect(h.files).toEqual([]);
    expect(h.toasts).toEqual([['Pick at least one figure format (PNG or PDF) in the Export stage.', 'info']]);
  });
  it('says so when there is nothing to save', async () => {
    const h = harness();
    await saveFigureFiles({ stem: 's', what: 'Chart save', onsavefile: h.onsavefile, notify: h.notify,
      build: () => null, options: opts(), now: NOW, render });
    expect(h.files).toEqual([]);
    expect(h.toasts).toEqual([['Nothing to save in this chart yet.', 'info']]);
  });
  it('stops at a cancelled save and says nothing; a save with no answer is named as written', async () => {
    const cancelled = harness(() => null);
    await saveFigureFiles({ stem: 's', what: 'Chart save', onsavefile: cancelled.onsavefile, notify: cancelled.notify,
      build: input, options: opts({ pdf: true }), now: NOW, render });
    expect(cancelled.files.map((f) => f.name)).toEqual(['s_2026-12-06_0905.png']);
    expect(cancelled.toasts).toEqual([]);
    const silent = harness(() => undefined);
    await saveFigureFiles({ stem: 's', what: 'Chart save', onsavefile: silent.onsavefile, notify: silent.notify,
      build: input, options: opts(), now: NOW, render });
    expect(silent.toasts).toEqual([['Saved s_2026-12-06_0905.png', 'success']]);
  });
  it('a PDF failing after its PNG still names the PNG; a PDF missing glyphs says so', async () => {
    const h = harness();
    await saveFigureFiles({ stem: 's', what: 'Evidence save', onsavefile: h.onsavefile, notify: h.notify,
      build: input, options: opts({ pdf: true }), now: NOW,
      render: async (f, format, bg) => { if (format === 'pdf') throw new Error('boom'); return render(f, format, bg); } });
    expect(h.toasts).toEqual([['Saved /dir/s_2026-12-06_0905.png; PDF failed: boom', 'error']]);
    const g = harness();
    await saveFigureFiles({ stem: 's', what: 'Chart save', onsavefile: g.onsavefile, notify: g.notify,
      build: (w) => input(w, 'y → z'), options: opts({ png: false, pdf: true }), now: NOW, render });
    expect(g.toasts[0]).toEqual(['Saved /dir/s_2026-12-06_0905.pdf', 'success']);
    expect(g.toasts[1]).toEqual(["The PDF can't draw →: those characters print as boxes there. The PNG shows them.", 'info']);
    const e = harness();
    await saveFigureFiles({ stem: 's', what: 'Chart save', onsavefile: e.onsavefile, notify: e.notify,
      build: () => { throw new Error('bad'); }, options: opts(), now: NOW, render });
    expect(e.toasts).toEqual([['Chart save failed: bad', 'error']]);
  });
  it('saveCsvFile writes the stamped CSV and says where; a cancel says nothing; a failure says so', async () => {
    const h = harness();
    await saveCsvFile({ stem: 'damping-bands', csv: () => 'a,b\n1,2\n', onsavefile: h.onsavefile, notify: h.notify, now: NOW });
    expect(h.files.map((f) => [f.name, new TextDecoder().decode(f.bytes)]))
      .toEqual([['damping-bands_2026-12-06_0905.csv', 'a,b\n1,2\n']]);
    expect(h.toasts).toEqual([['Saved /dir/damping-bands_2026-12-06_0905.csv', 'success']]);
    const c = harness(() => null);
    await saveCsvFile({ stem: 'x', csv: () => '', onsavefile: c.onsavefile, notify: c.notify, now: NOW });
    expect(c.toasts).toEqual([]);
    const silent = harness(() => undefined);
    await saveCsvFile({ stem: 'x', csv: () => '', onsavefile: silent.onsavefile, notify: silent.notify, now: NOW });
    expect(silent.toasts).toEqual([['Saved x_2026-12-06_0905.csv', 'success']]);
    const f = harness();
    await saveCsvFile({ stem: 'x', csv: () => { throw new Error('boom'); }, onsavefile: f.onsavefile, notify: f.notify, now: NOW });
    expect(f.files).toEqual([]);
    expect(f.toasts).toEqual([['CSV save failed: boom', 'error']]);
  });
});
