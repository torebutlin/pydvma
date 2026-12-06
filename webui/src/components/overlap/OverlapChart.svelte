<script lang="ts">
  /**
   * One chart of the overlap stage (`?overlap=1`): a `ChartSeries`
   * (`lib/overlap/charts.ts`) drawn in an SVG on a log frequency axis shared
   * with the other four charts.
   *
   * Frame, ticks and grid come from `buildPlot` (an empty-lines model with the
   * domains set; the mobility curves ride in as its lines so they are
   * windowed and decimated) and are drawn as `PlotSurface` draws them: inline
   * `CHROME` hexes, scoped CSS from the theme on screen. Under them the bands
   * are shaded by the focus line's regime (`REGIME_FILL`, the hatched ones
   * through an SVG pattern); over the data the selected band is outlined.
   * Markers are 3.5 px half-size, whiskers 1 px, an open end runs to the
   * frame edge with a caret; a faded marker is drawn at opacity 0.3, a line's
   * own point behind the pooled line at 0.25 (`pointOpacity`). The pooled
   * line's ink follows the theme's text colour on screen.
   *
   * Pointer, on the topmost layer (one transparent rect per band, test id
   * `overlap-band` with `data-band` and `data-regime`): a click selects the
   * band at the pointer and the line of the nearest marker in it (`onselect`;
   * the line is null when the band has no marker); a drag across x zooms
   * every chart (`onzoom` with the range in Hz); a double-click resets the
   * zoom (`onzoom(null)`). Nothing here enters the undo history.
   *
   * With a `note` (nothing to draw) the note's lines replace the axes.
   */
  import { buildPlot, type PlotLine, type PlotModel } from '../../lib/plot/build';
  import { CHROME } from '../../lib/plot/chrome';
  import { REGIME_FILL } from '../../lib/overlap/format';
  import {
    bandAt, chartLogY, chartYDomain, logScale, pointOpacity, POOLED_INK,
    type ChartId, type ChartPoint, type ChartSeries,
  } from '../../lib/overlap/charts';
  import type { OverlapResult, Regime } from '../../lib/overlap/types';

  let {
    id,
    series,
    result,
    spans,
    xDomain,
    selectedBand,
    showXLabel = false,
    onselect,
    onzoom,
  }: {
    id: ChartId;
    series: ChartSeries;
    /** The result the series came from (its band edges, for the pointer). */
    result: OverlapResult;
    /** The band spans (`bandSpans`), shaded by regime. */
    spans: { x0: number; x1: number; regime: Regime; band: number }[];
    /** The shared frequency window (`chartXDomain`). */
    xDomain: [number, number];
    /** The selected band, outlined; null for none. */
    selectedBand: number | null;
    /** Draw the x axis label (the bottom chart of the stack). */
    showXLabel?: boolean;
    /** A click: the band at the pointer and the nearest marker's line (null: none in the band). */
    onselect: (band: number, line: number | 'pooled' | null) => void;
    /** A drag across x (the range in Hz), or a double-click (null). */
    onzoom: (range: [number, number] | null) => void;
  } = $props();

  const uid = $props.id();
  const clipId = `ov-clip-${uid}`;
  const hatchId = (regime: Regime) => `ov-hatch-${uid}-${regime}`;
  const hatched = Object.entries(REGIME_FILL)
    .filter((e): e is [Regime, { color: string; opacity: number; hatch: boolean }] => !!e[1]?.hatch);

  let width = $state(0);
  let height = $state(0);
  let svgEl: SVGSVGElement | undefined = $state();

  const ML = 58, MR = 14, MT = 8;
  const MB = $derived(showXLabel ? 34 : 20);
  const pw = $derived(Math.max(40, width - ML - MR));
  const ph = $derived(Math.max(30, height - MT - MB));

  const logY = $derived(chartLogY(id));
  const yDomain = $derived(chartYDomain(series, logY, xDomain));

  const model = $derived<PlotModel>({
    lines: series.curves.map((c): PlotLine => ({
      x: c.x, y: c.y, color: c.color, opacity: c.opacity, width: 1, dashed: false,
      yAxis: 'left', xMonotonic: true, dbY: true,
    })),
    xLabel: 'Frequency (Hz)', yLabel: series.yLabel,
    xScale: 'log', yLogAxis: logY, xRange: xDomain, yRange: yDomain, xQuantity: 'freq',
  });
  const built = $derived(width > 0 && height > 0 && !series.note ? buildPlot(model, pw, ph) : null);

  const sx = $derived(built ? logScale(built.xDomain, pw) : (v: number) => v);
  const sy = $derived.by(() => {
    if (!built) return (v: number) => v;
    const [y0, y1] = built.yDomain;
    if (logY) {
      const f = logScale([y0, y1], ph);
      return (v: number) => ph - f(v);
    }
    return (v: number) => ph - ((v - y0) / (y1 - y0)) * ph;
  });

  const clampX = (px: number) => Math.min(pw, Math.max(0, px));
  /** A span's frame-clipped pixel extent, or null when it lies outside the window. */
  function spanPx(x0: number, x1: number): { a: number; w: number } | null {
    const a = clampX(sx(x0)), b = clampX(sx(x1));
    return Number.isFinite(a) && Number.isFinite(b) && b - a > 0 ? { a, w: b - a } : null;
  }
  const spanBoxes = $derived(built ? spans.map((s) => ({ ...s, px: spanPx(s.x0, s.x1) }))
    .filter((s): s is typeof s & { px: { a: number; w: number } } => s.px !== null) : []);
  const selBox = $derived(built && selectedBand !== null && selectedBand < result.fc.length
    ? spanPx(result.fLo[selectedBand], result.fHi[selectedBand]) : null);

  /** On screen the pooled line's ink follows the theme's text colour. */
  const paint = (c: string) => (c === POOLED_INK ? 'var(--text)' : c);

  /** A whisker's pixel ends (top, bottom), or null when the point has no interval. */
  function whisker(p: ChartPoint): [number, number] | null {
    const y = sy(p.y);
    const top = p.openUp ? 0 : Number.isFinite(p.hi) ? sy(p.hi) : y;
    const bottom = p.openDown ? ph : Number.isFinite(p.lo) && p.lo > (logY ? 0 : -Infinity) ? sy(p.lo) : y;
    return Number.isFinite(top) && Number.isFinite(bottom) && Math.abs(bottom - top) > 0.5 ? [top, bottom] : null;
  }

  const MARK = 3.5;
  const CROSS = `M${-MARK},${-MARK}L${MARK},${MARK}M${-MARK},${MARK}L${MARK},${-MARK}`;
  const PLUS = `M${-MARK},0H${MARK}M0,${-MARK}V${MARK}`;

  // ---- pointer: click selects, drag across x zooms, double-click resets ----
  const DRAG_PX = 4;
  let drag = $state<{ id: number; x0: number; y0: number; x1: number; moved: boolean } | null>(null);

  function framePoint(e: MouseEvent): { x: number; y: number } {
    const r = svgEl!.getBoundingClientRect();
    const kx = r.width > 0 ? width / r.width : 1, ky = r.height > 0 ? height / r.height : 1;
    return { x: (e.clientX - r.left) * kx - ML, y: (e.clientY - r.top) * ky - MT };
  }
  /** The frequency at frame pixel `px`. */
  function freqAt(px: number): number {
    if (!built) return NaN;
    const [a, b] = built.xDomain;
    return 10 ** (Math.log10(a) + (px / pw) * (Math.log10(b) - Math.log10(a)));
  }

  function onDown(e: PointerEvent) {
    if (e.button !== 0 || !svgEl) return;
    const p = framePoint(e);
    (e.currentTarget as Element).setPointerCapture?.(e.pointerId);
    drag = { id: e.pointerId, x0: clampX(p.x), y0: p.y, x1: clampX(p.x), moved: false };
  }
  function onMove(e: PointerEvent) {
    if (!drag || e.pointerId !== drag.id) return;
    const x = clampX(framePoint(e).x);
    drag = { ...drag, x1: x, moved: drag.moved || Math.abs(x - drag.x0) >= DRAG_PX };
  }
  function onUp(e: PointerEvent) {
    if (!drag || e.pointerId !== drag.id) return;
    const d = drag;
    drag = null;
    if (d.moved) {
      const lo = freqAt(Math.min(d.x0, d.x1)), hi = freqAt(Math.max(d.x0, d.x1));
      if (hi > lo) onzoom([lo, hi]);
      return;
    }
    const band = bandAt(result, freqAt(d.x0));
    if (band === null) return;
    let best: ChartPoint | null = null, bestD = Infinity;
    for (const p of series.points) {
      if (p.band !== band) continue;
      const dd = Math.hypot(sx(p.x) - d.x0, sy(p.y) - d.y0);
      if (dd < bestD) { bestD = dd; best = p; }
    }
    onselect(band, best ? best.line : null);
  }
  function onCancel() { drag = null; }
</script>

<div class="ov-chart" data-testid="overlap-chart-{id}" class:noted={!!series.note}
  bind:clientWidth={width} bind:clientHeight={height}>
  {#if series.note}
    <div class="ov-note" data-testid="overlap-chart-note-{id}">
      {#each series.note.split('\n') as ln, i (i)}<p>{ln}</p>{/each}
    </div>
  {:else if built}
    <svg bind:this={svgEl} xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}"
      role="img" aria-label="{built.yLabel} by band">
      <rect data-role="plot-bg" class="plot-bg" x="0" y="0" {width} {height} fill={CHROME.bg} />
      <defs>
        <clipPath id={clipId}><rect x="0" y="0" width={pw} height={ph} /></clipPath>
        {#each hatched as [regime, f] (regime)}
          <pattern id={hatchId(regime)} patternUnits="userSpaceOnUse" width="6" height="6"
            patternTransform="rotate(45)">
            <rect width="6" height="6" fill={f.color} fill-opacity={f.opacity / 2} />
            <line x1="0" y1="0" x2="0" y2="6" stroke={f.color} stroke-width="2"
              stroke-opacity={Math.min(1, f.opacity * 2)} />
          </pattern>
        {/each}
      </defs>

      <g transform="translate({ML} {MT})">
        <!-- Regime shading, under the grid and the data. -->
        {#each spanBoxes as s (s.band)}
          {@const f = REGIME_FILL[s.regime]}
          {#if f}
            <rect data-role="span" x={s.px.a} y="0" width={s.px.w} height={ph}
              fill={f.hatch ? `url(#${hatchId(s.regime)})` : f.color}
              fill-opacity={f.hatch ? 1 : f.opacity} />
          {/if}
        {/each}
      </g>

      {#each built.xMinor as px, i (i)}
        <line data-role="axis" class="grid minor" x1={ML + px} y1={MT} x2={ML + px} y2={MT + ph} stroke={CHROME.grid} />
      {/each}
      {#each built.yMinor as px, i (i)}
        <line data-role="axis" class="grid minor" x1={ML} y1={MT + px} x2={ML + pw} y2={MT + px} stroke={CHROME.grid} />
      {/each}
      {#each built.xTicks as t, i (i)}
        <line data-role="axis" class="grid" x1={ML + t.px} y1={MT} x2={ML + t.px} y2={MT + ph} stroke={CHROME.gridMajor} />
        <text data-role="axis" class="tick" x={ML + t.px} y={MT + ph + 14} text-anchor="middle" fill={CHROME.axis}
          >{t.text}</text>
      {/each}
      {#each built.yTicks as t, i (i)}
        <line data-role="axis" class="grid" x1={ML} y1={MT + t.px} x2={ML + pw} y2={MT + t.px} stroke={CHROME.gridMajor} />
        <text data-role="axis" class="tick" x={ML - 7} y={MT + t.px + 3.5} text-anchor="end" fill={CHROME.axis}
          >{t.text}</text>
      {/each}
      <rect data-role="axis" class="frame" x={ML} y={MT} width={pw} height={ph} fill="none" stroke={CHROME.frame} />
      {#if showXLabel}
        <text data-role="axis" class="axlab" x={ML + pw / 2} y={height - 5} text-anchor="middle" fill={CHROME.axis}
          >{built.xLabel}</text>
      {/if}
      <text data-role="axis" class="axlab" transform="translate(14 {MT + ph / 2}) rotate(-90)"
        text-anchor="middle" fill={CHROME.axis}>{built.yLabel}</text>

      <g transform="translate({ML} {MT})">
        <g clip-path="url(#{clipId})">
          {#each series.refLines as v, i (i)}
            {#if Number.isFinite(sy(v))}
              <line class="ref" x1="0" x2={pw} y1={sy(v)} y2={sy(v)} stroke={CHROME.axis} stroke-width="1"
                stroke-dasharray="5 3" />
            {/if}
          {/each}
          {#each built.paths as p, i (i)}
            {#if p.d}
              <path data-testid="overlap-curve" d={p.d} fill="none" stroke={p.color} stroke-width={p.width}
                opacity={p.opacity} />
            {/if}
          {/each}
          {#each series.segments as g, i (i)}
            {@const a = sx(g.x0)}
            {@const b = sx(g.x1)}
            {@const y = sy(g.y)}
            {#if Number.isFinite(a) && Number.isFinite(b) && Number.isFinite(y)}
              <line data-testid="overlap-segment" x1={a} x2={b} y1={y} y2={y} stroke-width="2"
                style:stroke={paint(g.color)} />
            {/if}
          {/each}
          {#each series.points as p, i (i)}
            {@const x = sx(p.x)}
            {@const y = sy(p.y)}
            {@const w = whisker(p)}
            <g data-testid="overlap-point" data-marker={p.marker} data-line={p.line} data-band={p.band}
              opacity={pointOpacity(p, result)} style:stroke={paint(p.color)}>
              {#if w}
                <line x1={x} x2={x} y1={w[0]} y2={w[1]} stroke-width="1" />
                {#if p.openUp}
                  <path d="M{x - 3},4.5L{x},1L{x + 3},4.5" fill="none" stroke-width="1.2" />
                {/if}
                {#if p.openDown}
                  <path d="M{x - 3},{ph - 4.5}L{x},{ph - 1}L{x + 3},{ph - 4.5}" fill="none" stroke-width="1.2" />
                {/if}
              {/if}
              {#if p.marker === 'dot'}
                <circle cx={x} cy={y} r={MARK} stroke="none" style:fill={paint(p.color)} />
              {:else if p.marker === 'o'}
                <circle cx={x} cy={y} r={MARK} fill="none" stroke-width="1.3" />
              {:else}
                <path d={p.marker === 'x' ? CROSS : PLUS} transform="translate({x} {y})" fill="none"
                  stroke-width="1.3" />
              {/if}
            </g>
          {/each}
          {#if selBox}
            <rect class="sel" data-testid="overlap-band-selected" x={selBox.a + 0.75} y="0.75"
              width={Math.max(0, selBox.w - 1.5)} height={Math.max(0, ph - 1.5)} fill="none"
              stroke={CHROME.axis} stroke-width="1.5" />
          {/if}
          {#if drag?.moved}
            <rect class="rubber-band" x={Math.min(drag.x0, drag.x1)} y="0" width={Math.abs(drag.x1 - drag.x0)}
              height={ph} />
          {/if}
        </g>
        <!-- The pointer layer, last painted: one transparent rect per band (the
             e2e hook) over a frame-wide one. fill="transparent" is INLINE so the
             layer never paints black where the scoped CSS is absent. -->
        <g class="hit" role="application" tabindex="-1"
          aria-label="Bands: click to select one, drag across to zoom, double-click to reset the zoom"
          onpointerdown={onDown} onpointermove={onMove} onpointerup={onUp} onpointercancel={onCancel}
          onlostpointercapture={onCancel} ondblclick={() => onzoom(null)}>
          <rect x="0" y="0" width={pw} height={ph} fill="transparent" />
          {#each spanBoxes as s (s.band)}
            <rect data-testid="overlap-band" data-band={s.band} data-regime={s.regime}
              x={s.px.a} y="0" width={s.px.w} height={ph} fill="transparent" />
          {/each}
        </g>
      </g>
    </svg>
  {/if}
</div>

<style>
  .ov-chart {
    position: relative;
    width: 100%;
    height: 100%;
    min-height: 0;
    user-select: none;
    -webkit-user-select: none;
  }
  .ov-chart.noted { height: auto; }
  svg { display: block; width: 100%; height: 100%; }
  .ov-note {
    padding: 6px 10px 6px 58px;
    font: 12px var(--font-body, system-ui, sans-serif);
    color: var(--muted);
  }
  .ov-note p { margin: 2px 0; }
  .plot-bg { fill: var(--surface, #ffffff); }
  .frame { fill: none; stroke: var(--border, #e3e6eb); }
  .grid { stroke: var(--grid-major); }
  .grid.minor { stroke: var(--grid); }
  .tick {
    fill: var(--muted, #66708a);
    font: 10.5px var(--font-mono, ui-monospace, Menlo, monospace);
  }
  .axlab {
    fill: var(--muted, #66708a);
    font-size: 11.5px;
    font-family: var(--font-body, system-ui, sans-serif);
  }
  .ref { stroke: var(--muted, #66708a); }
  .sel { stroke: var(--muted, #66708a); pointer-events: none; }
  .rubber-band {
    fill: var(--indigo, #4f46e5);
    fill-opacity: 0.08;
    stroke: var(--indigo, #4f46e5);
    stroke-width: 1;
    stroke-dasharray: 4 3;
    pointer-events: none;
  }
  .hit { cursor: crosshair; touch-action: none; outline: none; }
  .hit rect { fill: transparent; }
</style>
