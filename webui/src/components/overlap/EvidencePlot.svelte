<script lang="ts">
  /**
   * A small axes frame for the band evidence panels (`?overlap=1`): the
   * frame, ticks and grid come from `buildPlot` (an empty-lines model with
   * both domains set, as `OverlapChart` does) and are drawn with the
   * `CHROME` hexes and the same scoped theme CSS. What goes inside is the
   * caller's `children` snippet, which gets the pixel scales and the frame
   * size and is clipped to the frame.
   */
  import type { Snippet } from 'svelte';
  import { buildPlot, type PlotModel } from '../../lib/plot/build';
  import { CHROME } from '../../lib/plot/chrome';
  import { logScale } from '../../lib/overlap/charts';

  export interface EvidenceFrame { sx: (v: number) => number; sy: (v: number) => number; pw: number; ph: number }

  let {
    xDomain, yDomain, xLog = false, xLabel, yLabel, label, children,
  }: {
    xDomain: [number, number];
    yDomain: [number, number];
    xLog?: boolean;
    xLabel: string;
    yLabel: string;
    /** The accessible name of the plot. */
    label: string;
    children: Snippet<[EvidenceFrame]>;
  } = $props();

  const uid = $props.id();
  const clipId = `ev-clip-${uid}`;
  let width = $state(0);
  let height = $state(0);

  const ML = 46, MR = 10, MT = 6, MB = 30;
  const pw = $derived(Math.max(40, width - ML - MR));
  const ph = $derived(Math.max(30, height - MT - MB));

  const model = $derived<PlotModel>({
    lines: [], xLabel, yLabel, xScale: xLog ? 'log' : 'lin', xRange: xDomain, yRange: yDomain,
  });
  const built = $derived(width > 0 && height > 0 ? buildPlot(model, pw, ph) : null);
  const sx = $derived.by(() => {
    if (!built) return (v: number) => v;
    if (xLog) return logScale(built.xDomain, pw);
    const [a, b] = built.xDomain;
    return (v: number) => ((v - a) / (b - a)) * pw;
  });
  const sy = $derived.by(() => {
    if (!built) return (v: number) => v;
    const [a, b] = built.yDomain;
    return (v: number) => ph - ((v - a) / (b - a)) * ph;
  });
</script>

<div class="ev-plot" bind:clientWidth={width} bind:clientHeight={height}>
  {#if built}
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-label={label}>
      <rect data-role="plot-bg" class="plot-bg" x="0" y="0" {width} {height} fill={CHROME.bg} />
      <defs><clipPath id={clipId}><rect x="0" y="0" width={pw} height={ph} /></clipPath></defs>
      {#each built.xMinor as px, i (i)}
        <line class="grid minor" x1={ML + px} y1={MT} x2={ML + px} y2={MT + ph} stroke={CHROME.grid} />
      {/each}
      {#each built.yMinor as px, i (i)}
        <line class="grid minor" x1={ML} y1={MT + px} x2={ML + pw} y2={MT + px} stroke={CHROME.grid} />
      {/each}
      {#each built.xTicks as t, i (i)}
        <line class="grid" x1={ML + t.px} y1={MT} x2={ML + t.px} y2={MT + ph} stroke={CHROME.gridMajor} />
        <text class="tick" x={ML + t.px} y={MT + ph + 13} text-anchor="middle" fill={CHROME.axis}>{t.text}</text>
      {/each}
      {#each built.yTicks as t, i (i)}
        <line class="grid" x1={ML} y1={MT + t.px} x2={ML + pw} y2={MT + t.px} stroke={CHROME.gridMajor} />
        <text class="tick" x={ML - 6} y={MT + t.px + 3.5} text-anchor="end" fill={CHROME.axis}>{t.text}</text>
      {/each}
      <rect class="frame" x={ML} y={MT} width={pw} height={ph} fill="none" stroke={CHROME.frame} />
      <text class="axlab" x={ML + pw / 2} y={height - 4} text-anchor="middle" fill={CHROME.axis}>{built.xLabel}</text>
      <text class="axlab" transform="translate(11 {MT + ph / 2}) rotate(-90)" text-anchor="middle"
        fill={CHROME.axis}>{built.yLabel}</text>
      <g transform="translate({ML} {MT})" clip-path="url(#{clipId})">
        {@render children({ sx, sy, pw, ph })}
      </g>
    </svg>
  {/if}
</div>

<style>
  .ev-plot { position: relative; width: 100%; height: 100%; min-height: 0; }
  svg { display: block; width: 100%; height: 100%; }
  .plot-bg { fill: var(--surface, #ffffff); }
  .frame { fill: none; stroke: var(--border, #e3e6eb); }
  .grid { stroke: var(--grid-major); }
  .grid.minor { stroke: var(--grid); }
  .tick { fill: var(--muted, #66708a); font: 10px var(--font-mono, ui-monospace, Menlo, monospace); }
  .axlab { fill: var(--muted, #66708a); font: 11px var(--font-body, system-ui, sans-serif); }
</style>
