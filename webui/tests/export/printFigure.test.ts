import { describe, expect, it } from 'vitest';
import { printFigureSvg, printTick, BODE_SPLIT, PANE_GAP_PT, FIGURE_ASPECTS, PRINT_TYPE, UNITS_PER_PT, type PrintFigure, type PtBox }
  from '../../src/lib/export/printFigure';
import { STACK_ASPECT, type PrintPane, type PrintSpan } from '../../src/lib/export/printFigure';
import { prepareSvg } from '../../src/lib/export/figure';
import { FIGURE_FONT_STACK } from '../../src/lib/export/figureFont';
import { PRINT_CHROME } from '../../src/lib/plot/chrome';
import type { PlotModel } from '../../src/lib/plot/build';

/** A TF magnitude (red, 1.5 px) with a dashed 1 px coherence line on the right axis. */
function tfModel(over: Partial<PlotModel> = {}): PlotModel {
  const x = Array.from({ length: 501 }, (_, i) => i);
  const mag = x.map((f) => -30 + 20 * Math.sin(f / 40));
  const coh = x.map((f) => 0.5 + 0.4 * Math.cos(f / 30));
  return {
    lines: [
      { x, y: mag, color: '#dc2626', opacity: 1, width: 1.5, dashed: false, yAxis: 'left', xMonotonic: true },
      { x, y: coh, color: '#dc2626', opacity: 0.75, width: 1, dashed: true, yAxis: 'right', xMonotonic: true },
    ],
    xLabel: 'Frequency (Hz)', yLabel: '|H| (V/V, dB)', y2Label: 'coherence γ²',
    xRange: [0, 500], yRange: [-72, 6], y2Range: [0, 1], xQuantity: 'freq',
    ...over,
  };
}

/** A phase pane for a Bode figure: the same x, a phase line on the degree ladder, no right axis. */
function phaseModel(): PlotModel {
  const x = Array.from({ length: 501 }, (_, i) => i);
  return {
    lines: [{ x, y: x.map((f) => 150 * Math.sin(f / 50)), color: '#dc2626', opacity: 1, width: 1.5, dashed: false, yAxis: 'left', xMonotonic: true }],
    xLabel: 'Frequency (Hz)', yLabel: 'Phase (deg)', xRange: [0, 500], yRange: [-180, 180],
    xQuantity: 'freq', yQuantity: 'phase',
  };
}

/** One line over 0–24000 Hz on a frequency axis (the engine prints it in kHz). */
const freqX = Array.from({ length: 2401 }, (_, i) => i * 10);
const linModel0to24k: PlotModel = {
  lines: [{ x: freqX, y: freqX.map((f) => -40 + 10 * Math.sin(f / 900)), color: '#2563eb', opacity: 1, width: 1.5,
    dashed: false, yAxis: 'left', xMonotonic: true }],
  xLabel: 'Frequency (Hz)', yLabel: '|H| (dB)', xRange: [0, 24000], yRange: null, xQuantity: 'freq',
};
/** The same line on a log axis from 1 kHz. */
const logModel1kTo24k: PlotModel = { ...linModel0to24k, xScale: 'log', xRange: [1000, 24000] };
/** A sonogram's axes: no lines, its heat image drawn as the pane image. */
const sonoAxes: PlotModel = {
  lines: [], xLabel: 'Time (s)', yLabel: 'Frequency (Hz)', xRange: [0, 2], yRange: [0, 24000],
  xQuantity: 'time', yQuantity: 'freq',
};

/** The x tick numbers: tick texts horizontally over the last pane's frame (y ticks sit left of it, y2 ticks right). */
function xTickBoxes(f: PrintFigure): PtBox[] {
  const fr = f.frames[f.frames.length - 1];
  return f.texts.filter((t) => t.role === 'tick' && t.box.x + t.box.w > fr.x && t.box.x < fr.x + fr.w).map((t) => t.box);
}

/** Two boxes overlap. */
const overlaps = (a: PtBox, b: PtBox) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

/** Every drawn text's box lies on the canvas. */
function inside(f: PrintFigure): void {
  for (const t of f.texts) {
    expect(t.box.x, t.text).toBeGreaterThanOrEqual(-0.01);
    expect(t.box.y, t.text).toBeGreaterThanOrEqual(-0.01);
    expect(t.box.x + t.box.w, t.text).toBeLessThanOrEqual(f.widthPt + 0.01);
    expect(t.box.y + t.box.h, t.text).toBeLessThanOrEqual(f.heightPt + 0.01);
  }
}

describe('printFigureSvg, one pane', () => {
  it('exports the pinned constants', () => {
    expect(FIGURE_ASPECTS).toEqual({ default: 16 / 9, bode: 4 / 3, nyquist: 1 });
    expect(PRINT_TYPE).toEqual({ labelPt: 10, tickPt: 9, legendPt: 9 });
    expect(UNITS_PER_PT).toBe(4);
    expect(printTick('-60')).toBe('−60');
    expect(printTick('1.0e-7')).toBe('1.0e−7');
  });
  it('a default figure is 160 mm wide at 16:9 and not grown', () => {
    const f = printFigureSvg({ panes: [{ model: tfModel() }], kind: 'default', widthMm: 160 });
    expect(f.widthPt).toBeCloseTo(453.54, 2); expect(f.heightPt).toBeCloseTo(453.54 * 9 / 16, 2);
    expect(f.grown).toBe(false); expect(f.grownFor).toEqual({ labels: false, legend: false });
    expect(f.svg).toMatch(/^<svg[^>]* width="453\.54pt" height="255\.12pt" viewBox="0 0 1814\.2 1020\.5"/);
  });
  it('Nyquist is 1:1 with a square frame', () => {
    const f = printFigureSvg({ panes: [{ model: { ...tfModel({ y2Range: undefined, y2Label: undefined }), squareAspect: true } }], kind: 'nyquist', widthMm: 90 });
    expect(f.heightPt).toBeCloseTo(f.widthPt, 2);
    expect(f.frames[0].w).toBeCloseTo(f.frames[0].h, 2);
  });
  it('type is 10 pt labels and 9 pt numbers, in the embedded face', () => {
    const f = printFigureSvg({ panes: [{ model: tfModel() }], kind: 'default', widthMm: 160 });
    for (const t of f.svg.match(/<text[^>]*class="tick"[^>]*>/g)!) expect(t).toContain('font-size="36"');
    for (const t of f.svg.match(/<text[^>]*class="label"[^>]*>/g)!) expect(t).toContain('font-size="40"');
    expect(f.svg).toContain(`font-family="${FIGURE_FONT_STACK}"`);
  });
  it("prints buildPlot's ticks with a true minus", () => {
    const f = printFigureSvg({ panes: [{ model: tfModel() }], kind: 'default', widthMm: 160 });
    const ticks = f.texts.filter((t) => t.role === 'tick').map((t) => t.text);
    // x 0..500 Hz, y −72..6 dB, y2 0..1 (the size-aware engine's picks at 160 mm).
    expect(ticks).toEqual(expect.arrayContaining(['−70', '−60', '−50', '−40', '−30', '−20', '−10', '0', '100', '500', '0.2', '0.4', '0.6', '0.8', '1']));
    expect(ticks.some((t) => t.includes('-'))).toBe(false);
  });
  it('every text sits inside the canvas, with a right axis and a last tick on the right edge', () => {
    inside(printFigureSvg({ panes: [{ model: tfModel() }], kind: 'default', widthMm: 160 }));
    inside(printFigureSvg({ panes: [{ model: tfModel({ xRange: [0, 1500], y2Range: undefined, y2Label: undefined }) }], kind: 'default', widthMm: 160 }));
  });
  it('the right-axis label reads top-to-bottom inside the canvas', () => {
    const f = printFigureSvg({ panes: [{ model: tfModel() }], kind: 'default', widthMm: 160 });
    expect(f.svg).toMatch(/rotate\(90\)[^>]*>coherence γ²</);
    const lab = f.texts.find((t) => t.text === 'coherence γ²')!;
    expect(lab.box.x + lab.box.w).toBeLessThanOrEqual(f.widthPt);
  });
  it('a label too long for the plot grows the height, never the type', () => {
    const long = 'Power spectrum ((m/s²)², A-weighted, dB) re 1 (m/s²)² per band, averaged';
    const f = printFigureSvg({ panes: [{ model: tfModel({ yLabel: long }) }], kind: 'default', widthMm: 90 });
    expect(f.grown).toBe(true); expect(f.grownFor).toEqual({ labels: true, legend: false });
    expect(f.heightPt).toBeGreaterThan(f.widthPt * 9 / 16);
    const lab = f.texts.find((t) => t.text === long)!;
    expect(lab.box.h).toBeLessThanOrEqual(f.frames[0].h + 0.01);
    expect(f.svg).toMatch(new RegExp(`font-size="40"[^>]*>${long.replace(/[()]/g, '\\$&')}<`));
  });
  it('a 40 mm and a 300 mm figure still lay out inside their canvas', () => {
    for (const widthMm of [40, 300]) {
      const f = printFigureSvg({ panes: [{ model: tfModel() }], kind: 'default', widthMm });
      expect(f.frames[0].w).toBeGreaterThan(0); inside(f);
    }
  });
  it("log axes print buildPlot's decade ticks, none clipped", () => {
    const f = printFigureSvg({ panes: [{ model: tfModel({ xScale: 'log', xRange: [1, 1000] }) }], kind: 'default', widthMm: 160 });
    expect(f.texts.filter((t) => t.role === 'tick').map((t) => t.text)).toEqual(expect.arrayContaining(['1', '10', '100', '1000']));
    inside(f);
  });
  it('x numbers never overlap and stay inside the canvas from 40 to 300 mm', () => {
    for (const widthMm of [40, 60, 90, 140, 160, 190, 300]) for (const model of [linModel0to24k, logModel1kTo24k]) {
      const f = printFigureSvg({ panes: [{ model }], kind: 'default', widthMm, legend: null });
      const xs = xTickBoxes(f).sort((a, b) => a.x - b.x);
      expect(xs.length, `${widthMm} mm`).toBeGreaterThan(1);
      for (let i = 1; i < xs.length; i++) expect(xs[i - 1].x + xs[i - 1].w).toBeLessThanOrEqual(xs[i].x);
      for (const t of f.texts) { expect(t.box.x).toBeGreaterThanOrEqual(0); expect(t.box.x + t.box.w).toBeLessThanOrEqual(f.widthPt); }
    }
  });
  it('prints Frequency (kHz) with kHz numbers', () => {
    const f = printFigureSvg({ panes: [{ model: linModel0to24k }], kind: 'default', widthMm: 160, legend: null });
    expect(f.texts.some((t) => t.text === 'Frequency (kHz)')).toBe(true);
    expect(f.texts.filter((t) => t.role === 'tick').map((t) => t.text)).toEqual(expect.arrayContaining(['0', '5', '10', '20']));
  });
  it('a frame on the edge of fitting one more number still lays out inside its canvas', () => {
    // At these widths one more x number at the frame's end needs a wider
    // margin, which then leaves no room for it: the layout never settles.
    const t = Array.from({ length: 2001 }, (_, i) => i * 0.0005);
    const timeModel: PlotModel = {
      lines: [{ x: t, y: t.map((v) => 0.0012 * Math.sin(v * 3000)), color: '#2563eb', opacity: 1, width: 1.5, dashed: false,
        yAxis: 'left', xMonotonic: true }],
      xLabel: 'Time (s)', yLabel: 'Amplitude (V)', xRange: [0, 0.05], yRange: null, xQuantity: 'time',
    };
    const n = Array.from({ length: 501 }, (_, i) => i);
    const nyquist: PlotModel = {
      lines: [{ x: n.map((i) => 0.003 * Math.cos(i / 50)), y: n.map((i) => 0.002 * Math.sin(i / 50)), color: '#2563eb',
        opacity: 1, width: 1.5, dashed: false, yAxis: 'left' }],
      xLabel: 'Real (m/N)', yLabel: 'Imag (m/N)', xRange: null, yRange: null, squareAspect: true,
    };
    for (const f of [
      printFigureSvg({ panes: [{ model: timeModel }], kind: 'default', widthMm: 68 }),
      printFigureSvg({ panes: [{ model: nyquist }], kind: 'nyquist', widthMm: 135 }),
    ]) {
      inside(f);
      const xs = xTickBoxes(f).sort((a, b) => a.x - b.x);
      for (let i = 1; i < xs.length; i++) expect(xs[i - 1].x + xs[i - 1].w).toBeLessThanOrEqual(xs[i].x);
    }
  });
  it('a wider figure prints more x numbers', () => {
    const n = (widthMm: number) =>
      xTickBoxes(printFigureSvg({ panes: [{ model: linModel0to24k }], kind: 'default', widthMm, legend: null })).length;
    expect(n(300)).toBeGreaterThan(n(60));
  });
  it('a finer grid prints lighter minor lines; none under an image', () => {
    const f = printFigureSvg({ panes: [{ model: { ...linModel0to24k, grid: 1 } }], kind: 'default', widthMm: 160, legend: null });
    expect(f.svg).toMatch(/class="grid minor"[^>]*stroke="#eceef1"/);
    expect(f.svg).toMatch(/class="grid minor"[^>]*stroke-width="1\.2"/);       // 0.3 pt
    expect(f.svg).toMatch(/class="grid"[^>]*stroke="#dfe2e7" stroke-width="1\.6"/); // labelled: 0.4 pt
    expect(printFigureSvg({ panes: [{ model: linModel0to24k }], kind: 'default', widthMm: 160 }).svg).not.toContain('grid minor');
    const s = printFigureSvg({ panes: [{ model: { ...sonoAxes, grid: 1 }, image: 'data:image/png;base64,AA==' }], kind: 'default', widthMm: 160, legend: null });
    expect(s.svg).not.toContain('class="grid');
  });
  it('a y2 number at a corner gives way to the x number there', () => {
    // A coherence axis puts its '0' on the bottom-right corner, where a log
    // axis puts its last decade and a linear one its last round number.
    for (const widthMm of [90, 140, 160, 190]) {
      // At 90 mm the linear axis steps by 200, so 400 is its last number.
      const lin = widthMm === 90 ? '400' : '500';
      for (const [over, last] of [[{ xScale: 'log', xRange: [1, 1000] }, '1000'], [{}, lin]] as const) {
        const f = printFigureSvg({ panes: [{ model: tfModel(over as Partial<PlotModel>) }], kind: 'default', widthMm });
        const fr = f.frames[0];
        const xs = f.texts.filter((t) => t.role === 'tick' && t.box.x + t.box.w > fr.x && t.box.x < fr.x + fr.w);
        const ys = f.texts.filter((t) => t.role === 'tick' && !xs.includes(t));
        for (const a of xs) for (const b of ys) expect(overlaps(a.box, b.box), `${widthMm} mm ${a.text}/${b.text}`).toBe(false);
        expect(xs.map((t) => t.text)).toContain(last);
        // The y2 '0' gives way only when the last x number is on the corner.
        const y2 = ys.filter((t) => t.box.x >= fr.x + fr.w).map((t) => t.text);
        expect(y2).toContain('1');
        expect(y2.includes('0')).toBe(last === '400');
      }
    }
  });
  it('line weights and dashes are scaled for print', () => {
    const f = printFigureSvg({ panes: [{ model: tfModel() }], kind: 'default', widthMm: 160 });
    expect(f.svg).toMatch(/<path[^>]*stroke="#dc2626"[^>]*stroke-width="4"/);            // 1.5 px → 1 pt → 4 units
    expect(f.svg).toMatch(/<path[^>]*stroke-width="2\.7"[^>]*stroke-dasharray="9\.6 7\.2"/); // 1 px dashed
  });
  it('markers draw in the line colour, and markerOnly lines draw no stroke', () => {
    const m = tfModel({ y2Range: undefined, y2Label: undefined });
    m.lines = [{ x: [100, 200, 300], y: [-10, -20, -30], color: '#123456', opacity: 1, width: 1.4, dashed: false,
      yAxis: 'left', marker: 'o', markerOnly: true }];
    const f = printFigureSvg({ panes: [{ model: m }], kind: 'default', widthMm: 160 });
    expect(f.svg.match(/<circle[^>]*stroke="#123456"[^>]*r="10\.4"|<circle[^>]*r="10\.4"[^>]*stroke="#123456"/g)).toHaveLength(3);
    expect(f.svg).not.toMatch(/<path[^>]*stroke="#123456"/);
  });
  it('a pane image fills the data rect and replaces the gridlines', () => {
    const f = printFigureSvg({ panes: [{ model: { ...tfModel(), lines: [] }, image: 'data:image/png;base64,AAAA' }], kind: 'default', widthMm: 160 });
    const fr = f.frames[0];
    expect(f.svg).toContain(`<image x="${(fr.x * 4).toFixed(1)}" y="${(fr.y * 4).toFixed(1)}" width="${(fr.w * 4).toFixed(1)}" height="${(fr.h * 4).toFixed(1)}"`);
    expect(f.svg).toContain('xlink:href="data:image/png;base64,AAAA"');
    expect(f.svg).not.toContain('class="grid"');
  });
  it('an empty model still draws its axes', () => {
    const f = printFigureSvg({ panes: [{ model: { lines: [], xLabel: 'Time (s)', yLabel: 'Amplitude', xRange: null, yRange: null } }], kind: 'default', widthMm: 160 });
    expect(f.frames).toHaveLength(1);
  });
  it('dark and transparent restyle every print chrome hex and keep data colours', () => {
    const f = printFigureSvg({ panes: [{ model: tfModel({ grid: 1 }) }], kind: 'default', widthMm: 160 });
    expect(f.svg).toContain('class="grid minor"');
    const dark = prepareSvg(f.svg, 'dark');
    for (const hex of [PRINT_CHROME.ink, PRINT_CHROME.frame, PRINT_CHROME.grid, PRINT_CHROME.gridMinor])
      expect(dark).not.toMatch(new RegExp(`data-role="(axis|plot-bg)"[^>]*"${hex}"`, 'i'));
    expect(dark).toContain('stroke="#dc2626"');
    expect(prepareSvg(f.svg, 'transparent')).toMatch(/data-role="plot-bg"[^>]*fill="none"/);
  });
});

describe('printFigureSvg, Bode', () => {
  it('exports the split and gap', () => {
    expect(BODE_SPLIT).toEqual([0.6, 0.4]); expect(PANE_GAP_PT).toBe(9);
  });
  it('Bode is 4:3 with a 60/40 split and a 9 pt gap', () => {
    const f = printFigureSvg({ panes: [{ model: tfModel() }, { model: phaseModel() }], kind: 'bode', widthMm: 160 });
    expect(f.heightPt).toBeCloseTo(f.widthPt * 3 / 4, 1); expect(f.grown).toBe(false);
    expect(f.frames[0].h / f.frames[1].h).toBeCloseTo(1.5, 3);
    expect(f.frames[1].y - (f.frames[0].y + f.frames[0].h)).toBeCloseTo(9, 3);
  });
  it('Bode frames share their left and right edges', () => {
    const f = printFigureSvg({ panes: [{ model: tfModel() }, { model: phaseModel() }], kind: 'bode', widthMm: 160 });
    expect(f.frames[1].x).toBeCloseTo(f.frames[0].x, 6); expect(f.frames[1].w).toBeCloseTo(f.frames[0].w, 6);
  });
  it("Bode's top pane keeps its gridlines but prints no x numbers or x label", () => {
    const f = printFigureSvg({ panes: [{ model: tfModel() }, { model: phaseModel() }], kind: 'bode', widthMm: 160 });
    expect(f.texts.filter((t) => t.text === 'Frequency (Hz)')).toHaveLength(1);
    // x tick labels are the ones horizontally over the frame (y ticks sit left of it, y2 ticks right)
    const fr = f.frames[0];
    const xTicks = f.texts.filter((t) => t.role === 'tick' && t.box.x + t.box.w > fr.x && t.box.x < fr.x + fr.w);
    expect(xTicks.map((t) => t.text)).toEqual(['0', '100', '200', '300', '400', '500']);
    for (const t of xTicks) expect(t.box.y).toBeGreaterThan(f.frames[1].y + f.frames[1].h);
    expect((f.svg.match(/class="grid"/g) ?? []).length).toBeGreaterThan(12);
    inside(f);
  });
  it('Bode x numbers never overlap at 90 mm', () => {
    for (const over of [{}, { xRange: [0, 24000] as [number, number] }, { xScale: 'log' as const, xRange: [10, 1000] as [number, number] }]) {
      const f = printFigureSvg({ panes: [{ model: tfModel(over) }, { model: { ...phaseModel(), ...over } }], kind: 'bode', widthMm: 90 });
      const xs = xTickBoxes(f).sort((a, b) => a.x - b.x);
      expect(xs.length).toBeGreaterThan(1);
      for (let i = 1; i < xs.length; i++) expect(xs[i - 1].x + xs[i - 1].w).toBeLessThanOrEqual(xs[i].x);
      inside(f);
    }
  });
  it("the phase pane's −180 gives way to the first x decade at the corner", () => {
    for (const widthMm of [90, 140, 160, 190]) {
      const over = { xScale: 'log' as const, xRange: [10, 1000] as [number, number] };
      const f = printFigureSvg({ panes: [{ model: tfModel(over) }, { model: { ...phaseModel(), ...over } }], kind: 'bode', widthMm });
      const fr = f.frames[1];
      const xs = f.texts.filter((t) => t.role === 'tick' && t.box.x + t.box.w > fr.x && t.box.x < fr.x + fr.w);
      const ys = f.texts.filter((t) => t.role === 'tick' && !xs.includes(t));
      for (const a of xs) for (const b of ys) expect(overlaps(a.box, b.box), `${widthMm} mm ${a.text}/${b.text}`).toBe(false);
      expect(xs.map((t) => t.text)).toContain('10');
      const phase = ys.filter((t) => t.box.y > f.frames[0].y + f.frames[0].h).map((t) => t.text);
      expect(phase).toContain('180'); expect(phase).not.toContain('−180');
      // The top pane prints no x numbers, so its coherence '0' stays on its corner.
      const top = f.frames[0];
      expect(ys.filter((t) => t.box.x >= top.x + top.w).map((t) => t.text)).toContain('0');
    }
  });
  it('clip ids are distinct per pane, and a pane count that does not match the kind throws', () => {
    const f = printFigureSvg({ panes: [{ model: tfModel() }, { model: phaseModel() }], kind: 'bode', widthMm: 160 });
    expect(f.svg).toContain('id="pf-clip-0"'); expect(f.svg).toContain('id="pf-clip-1"');
    expect(() => printFigureSvg({ panes: [{ model: tfModel() }], kind: 'bode', widthMm: 160 })).toThrow(/bode/);
    expect(() => printFigureSvg({ panes: [{ model: tfModel() }, { model: phaseModel() }], kind: 'default', widthMm: 160 })).toThrow(/one pane/);
  });
  it('a long label grows the Bode height per pane share', () => {
    const long = 'Phase of the transfer function between the two measured channels (deg), unwrapped';
    const f = printFigureSvg({ panes: [{ model: tfModel() }, { model: { ...phaseModel(), yLabel: long } }], kind: 'bode', widthMm: 90 });
    expect(f.grown).toBe(true);
    expect(f.frames[0].h / f.frames[1].h).toBeCloseTo(1.5, 3);
    inside(f);
  });
});

describe('printFigureSvg, data line joins', () => {
  it('data lines end with a round linejoin, markers do not', () => {
    const f = printFigureSvg({ panes: [{ model: tfModel() }], kind: 'default', widthMm: 160 });
    expect(f.svg).toMatch(/<path d="[^"]*" fill="none" stroke="#dc2626" stroke-width="4" opacity="1" stroke-linejoin="round"\/>/);
    expect(f.svg).toMatch(/stroke-dasharray="9\.6 7\.2" stroke-linejoin="round"\/>/);
    const m = tfModel({ y2Range: undefined, y2Label: undefined });
    m.lines = [{ x: [100, 200], y: [-10, -20], color: '#123456', opacity: 1, width: 1.4, dashed: false, yAxis: 'left', marker: 'x', markerOnly: true }];
    expect(printFigureSvg({ panes: [{ model: m }], kind: 'default', widthMm: 160 }).svg).not.toContain('linejoin');
  });
});

describe('printFigureSvg, legend', () => {
  it('a legend below the axes grows the figure and stays on the canvas', () => {
    const entries = Array.from({ length: 30 }, (_, i) => ({ label: `mode ${i}, Qn = 100`, color: '#2563eb', style: 'xline' as const, faded: false }));
    const f = printFigureSvg({ panes: [{ model: tfModel() }], kind: 'default', widthMm: 90, legend: { entries, placement: { kind: 'best' } } });
    expect(f.legendBox!.below).toBe(true); expect(f.grown).toBe(true); inside(f);
    expect(f.grownFor).toEqual({ labels: false, legend: true });
    expect(f.legendBox!.y + f.legendBox!.h).toBeLessThanOrEqual(f.heightPt + 0.01);
  });
  it('a long label and a legend below the axes set both reasons', () => {
    const long = 'Power spectrum ((m/s²)², A-weighted, dB) re 1 (m/s²)² per band, averaged';
    const entries = Array.from({ length: 30 }, (_, i) => ({ label: `mode ${i}, Qn = 100`, color: '#2563eb', style: 'xline' as const, faded: false }));
    const f = printFigureSvg({ panes: [{ model: tfModel({ yLabel: long }) }], kind: 'default', widthMm: 90, legend: { entries, placement: { kind: 'best' } } });
    expect(f.grownFor).toEqual({ labels: true, legend: true }); expect(f.grown).toBe(true);
  });
  it('the Bode legend sits in the magnitude pane', () => {
    const f = printFigureSvg({ panes: [{ model: tfModel() }, { model: phaseModel() }], kind: 'bode', widthMm: 160,
      legend: { entries: [{ label: 'a', color: '#dc2626', style: 'line', faded: false }], placement: { kind: 'position', x: 0.98, y: 0.98 } } });
    expect(f.legendBox!.y + f.legendBox!.h).toBeLessThanOrEqual(f.frames[0].y + f.frames[0].h);
  });
  it('a legend card lists its texts, keeps the aspect, and is drawn last', () => {
    const f = printFigureSvg({ panes: [{ model: tfModel() }], kind: 'default', widthMm: 160,
      legend: { entries: [{ label: 'noise · ch_1/ch_0', color: '#dc2626', style: 'line', faded: false }], placement: { kind: 'position', x: 0.98, y: 0.98 } } });
    expect(f.grown).toBe(false); expect(f.heightPt).toBeCloseTo(f.widthPt * 9 / 16, 6);
    expect(f.texts.filter((t) => t.role === 'legend').map((t) => t.text)).toEqual(['noise · ch_1/ch_0']);
    expect(f.legendBox!.below).toBe(false);
    expect(f.svg.lastIndexOf('class="legend"')).toBeGreaterThan(f.svg.lastIndexOf('class="frame"'));
    expect(printFigureSvg({ panes: [{ model: tfModel() }], kind: 'default', widthMm: 160 }).legendBox).toBeNull();
  });
  it("'best' avoids the corner the data runs through", () => {
    // A line along the bottom-right: se and sw are covered, the top corners are empty.
    const m = tfModel({ y2Range: undefined, y2Label: undefined });
    const x = Array.from({ length: 501 }, (_, i) => i);
    m.lines = [{ x, y: x.map(() => -65), color: '#dc2626', opacity: 1, width: 1.5, dashed: false, yAxis: 'left', xMonotonic: true }];
    const f = printFigureSvg({ panes: [{ model: m }], kind: 'default', widthMm: 160,
      legend: { entries: [{ label: 'a', color: '#dc2626', style: 'line', faded: false }], placement: { kind: 'best' } } });
    const fr = f.frames[0];
    expect(f.legendBox!.below).toBe(false);
    expect(f.legendBox!.y).toBeLessThan(fr.y + fr.h / 2);           // ne, the first empty corner
    expect(f.legendBox!.x).toBeGreaterThan(fr.x + fr.w / 2);
  });
});

describe('printFigureSvg, stack', () => {
  /** A log-frequency pane over 100 Hz–10 kHz with its own y label. */
  const logPane = (yLabel: string) => ({ model: { ...linModel0to24k, xScale: 'log' as const, xRange: [100, 10000] as [number, number], yLabel } });
  const five = () => ['|Y| (dB)', 'η', 'm', 'spacing 1/n (Hz)', 'M (kg)'].map(logPane);

  it('five panes: equal heights, shared left and right edges, 4:5, x numbers only on the last', () => {
    const f = printFigureSvg({ panes: five(), kind: 'stack', widthMm: 160 });
    expect(STACK_ASPECT).toBe(4 / 5);
    expect(f.frames).toHaveLength(5);
    expect(f.grown).toBe(false);
    expect(f.heightPt).toBeCloseTo(f.widthPt * 5 / 4, 6);
    for (const fr of f.frames) {
      expect(fr.h).toBeCloseTo(f.frames[0].h, 6);
      expect(fr.x).toBeCloseTo(f.frames[0].x, 6);
      expect(fr.w).toBeCloseTo(f.frames[0].w, 6);
    }
    for (let i = 1; i < 5; i++) expect(f.frames[i].y - (f.frames[i - 1].y + f.frames[i - 1].h)).toBeCloseTo(PANE_GAP_PT, 6);
    const last = f.frames[4];
    const xs = f.texts.filter((t) => t.role === 'tick' && t.box.x + t.box.w > last.x && t.box.x < last.x + last.w);
    expect(xs.length).toBeGreaterThan(1);
    for (const t of xs) expect(t.box.y).toBeGreaterThan(last.y + last.h);
    expect(f.texts.filter((t) => t.text === 'Frequency (Hz)' || t.text === 'Frequency (kHz)')).toHaveLength(1);
    // Every pane keeps its y label and its gridlines.
    for (const lab of ['|Y| (dB)', 'η', 'm', 'spacing 1/n (Hz)', 'M (kg)']) expect(f.texts.some((t) => t.text === lab)).toBe(true);
    for (let i = 0; i < 5; i++) expect(f.svg).toContain(`id="pf-clip-${i}"`);
    inside(f);
  });
  it('takes 2 to 6 panes and throws on any other count', () => {
    expect(() => printFigureSvg({ panes: [logPane('a')], kind: 'stack', widthMm: 160 }))
      .toThrowError(/^printFigureSvg: kind 'stack' takes 2 to 6 panes, got 1$/);
    expect(() => printFigureSvg({ panes: [...five(), logPane('f'), logPane('g')], kind: 'stack', widthMm: 160 }))
      .toThrowError(/^printFigureSvg: kind 'stack' takes 2 to 6 panes, got 7$/);
    expect(printFigureSvg({ panes: five().slice(0, 2), kind: 'stack', widthMm: 160 }).frames).toHaveLength(2);
    expect(printFigureSvg({ panes: [...five(), logPane('f')], kind: 'stack', widthMm: 160 }).frames).toHaveLength(6);
  });
  it('a narrow stack grows per pane share and stays on its canvas', () => {
    const f = printFigureSvg({ panes: five(), kind: 'stack', widthMm: 90 });
    expect(f.grown).toBe(true); expect(f.grownFor.labels).toBe(true);
    for (const fr of f.frames) expect(fr.h).toBeCloseTo(f.frames[0].h, 6);
    inside(f);
  });
});

describe('printFigureSvg, spans', () => {
  /** A log x axis over 10–1000 Hz with one line, and `spans`. */
  const spanned = (spans: PrintSpan[]): PrintPane => ({
    model: { ...tfModel({ y2Range: undefined, y2Label: undefined }), xScale: 'log', xRange: [10, 1000] },
    spans,
  });
  const grey = (x0: number, x1: number, hatch = false): PrintSpan => ({ x0, x1, color: '#8a94a6', opacity: 0.12, hatch });
  const rects = (svg: string) => [...svg.matchAll(
    /<rect data-role="span" x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="([^"]*)" fill-opacity="([\d.]+)"\/>/g)]
    .map((m) => ({ x: +m[1], y: +m[2], w: +m[3], h: +m[4], fill: m[5], op: +m[6] }));

  it('draws each span over the frame height at its log-mapped x, inside the frame', () => {
    const f = printFigureSvg({ panes: [spanned([grey(20, 50), grey(100, 400)])], kind: 'default', widthMm: 160 });
    const fr = f.frames[0];
    const r = rects(f.svg);
    expect(r).toHaveLength(2);
    const px = (v: number) => (fr.x + fr.w * Math.log10(v / 10) / 2) * 4;   // two decades
    for (const [i, [a, b]] of [[20, 50], [100, 400]].entries()) {
      expect(r[i].x).toBeCloseTo(px(a), 0);
      expect(r[i].x + r[i].w).toBeCloseTo(px(b), 0);
      expect(r[i].y).toBeCloseTo(fr.y * 4, 0); expect(r[i].h).toBeCloseTo(fr.h * 4, 0);
      expect(r[i].x).toBeGreaterThanOrEqual(fr.x * 4 - 0.05);
      expect(r[i].x + r[i].w).toBeLessThanOrEqual((fr.x + fr.w) * 4 + 0.05);
      expect(r[i]).toMatchObject({ fill: '#8a94a6', op: 0.12 });
    }
  });
  it('clips a span to the frame and leaves out one wholly outside it', () => {
    const f = printFigureSvg({ panes: [spanned([grey(2, 20), grey(500, 5000), grey(2000, 5000), grey(0, 15)])], kind: 'default', widthMm: 160 });
    const fr = f.frames[0];
    const r = rects(f.svg);
    expect(r).toHaveLength(3);
    expect(r[0].x).toBeCloseTo(fr.x * 4, 0);
    expect(r[1].x + r[1].w).toBeCloseTo((fr.x + fr.w) * 4, 0);
    expect(r[2].x).toBeCloseTo(fr.x * 4, 0);   // an end at 0 on a log axis is the left edge
  });
  it('is drawn before the gridlines and the data', () => {
    const f = printFigureSvg({ panes: [spanned([grey(20, 50)])], kind: 'default', widthMm: 160 });
    expect(f.svg.indexOf('data-role="span"')).toBeGreaterThan(-1);
    expect(f.svg.indexOf('data-role="span"')).toBeLessThan(f.svg.indexOf('class="grid'));
    expect(f.svg.indexOf('data-role="span"')).toBeLessThan(f.svg.indexOf('stroke="#dc2626"'));
  });
  it('a hatched span fills at half its opacity and strokes diagonal lines over it', () => {
    const f = printFigureSvg({ panes: [spanned([{ x0: 20, x1: 200, color: '#8a94a6', opacity: 0.25, hatch: true }])], kind: 'default', widthMm: 160 });
    const [r] = rects(f.svg);
    expect(r.op).toBe(0.125);
    const hatch = /<path class="hatch" d="([^"]*)" fill="none" stroke="#8a94a6" stroke-width="4\.8" stroke-opacity="0\.5"\/>/.exec(f.svg);
    expect(hatch).not.toBeNull();
    // Every hatch segment lies inside the span's rect.
    for (const m of hatch![1].matchAll(/[ML](-?[\d.]+),(-?[\d.]+)/g)) {
      expect(+m[1]).toBeGreaterThanOrEqual(r.x - 0.1); expect(+m[1]).toBeLessThanOrEqual(r.x + r.w + 0.1);
      expect(+m[2]).toBeGreaterThanOrEqual(r.y - 0.1); expect(+m[2]).toBeLessThanOrEqual(r.y + r.h + 0.1);
    }
  });
  it('a pane without spans draws none', () => {
    expect(printFigureSvg({ panes: [{ model: tfModel() }], kind: 'default', widthMm: 160 }).svg).not.toContain('data-role="span"');
  });
});

describe('printFigureSvg, dot and + markers, own dashes', () => {
  const marked = (marker: 'dot' | '+'): PlotModel => ({
    ...tfModel({ y2Range: undefined, y2Label: undefined }),
    lines: [{ x: [100, 200, 300], y: [-10, -20, -30], color: '#123456', opacity: 0.3, width: 1, dashed: false,
      yAxis: 'left', marker, markerOnly: true }],
  });
  it("'dot' draws a filled circle of radius 2.2 pt per point", () => {
    const f = printFigureSvg({ panes: [{ model: marked('dot') }], kind: 'default', widthMm: 160 });
    expect(f.svg.match(/<circle cx="[\d.]+" cy="[\d.]+" r="8\.8" fill="#123456" stroke="none" opacity="0\.3"\/>/g)).toHaveLength(3);
  });
  it("'+' draws two 0.7 pt strokes of half-size 2.2 pt per point", () => {
    const f = printFigureSvg({ panes: [{ model: marked('+') }], kind: 'default', widthMm: 160 });
    const p = /<path d="([^"]*)" fill="none" stroke="#123456" stroke-width="2\.8" opacity="0\.3"\/>/.exec(f.svg);
    expect(p).not.toBeNull();
    const segs = [...p![1].matchAll(/M(-?[\d.]+),(-?[\d.]+)L(-?[\d.]+),(-?[\d.]+)/g)].map((m) => m.slice(1).map(Number));
    expect(segs).toHaveLength(6);
    for (let i = 0; i < 6; i += 2) {
      const [h, v] = [segs[i], segs[i + 1]];
      expect(h[1]).toBe(h[3]); expect(h[2] - h[0]).toBeCloseTo(17.6, 0);   // horizontal, 2 × 2.2 pt
      expect(v[0]).toBe(v[2]); expect(v[3] - v[1]).toBeCloseTo(17.6, 0);   // vertical
    }
  });
  it("a line's own dash prints at 0.6 pt per px; the legend's 'dot', '+' and dash swatches", () => {
    const m = tfModel({ y2Range: undefined, y2Label: undefined });
    m.lines = [{ ...m.lines[0], dashed: true, dash: '6 3' }];
    const f = printFigureSvg({ panes: [{ model: m }], kind: 'default', widthMm: 160, legend: { placement: { kind: 'position', x: 0.98, y: 0.02 }, entries: [
      { label: 'a', color: '#111111', style: 'dot', faded: false },
      { label: 'b', color: '#222222', style: '+', faded: false },
      { label: 'c', color: '#333333', style: 'dash', dash: '2 3', faded: false },
    ] } });
    expect(f.svg).toMatch(/<path d="[^"]*" fill="none" stroke="#dc2626"[^>]*stroke-dasharray="14\.4 7\.2"/);
    const legend = f.svg.slice(f.svg.indexOf('<g class="legend">'));
    expect(legend).toMatch(/<circle [^>]*r="8\.8" fill="#111111" stroke="none"\/>/);
    expect(legend).toMatch(/<path d="M[^"]*" fill="none" stroke="#222222" stroke-width="2\.8"\/>/);
    expect(legend).toMatch(/<line [^>]*stroke="#333333"[^>]*stroke-dasharray="4\.8 7\.2"\/>/);
  });
});
