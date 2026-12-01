<!--
  LineChart.svelte
  Shows: Line chart (uPlot) with focus-on-hover, tooltip and dotted vertical commit lines. Colours come from the theme. Always loaded lazily.
  API data: Lines and x values given by its parent (Board chart or My evals).
-->
<script lang="ts">
  import uPlot from 'uplot';
  import 'uplot/dist/uPlot.min.css';
  import { prefs } from '../prefs.svelte';
  import { t } from '../i18n.svelte';

  export interface Line { label: string; color: string; width?: number; dash?: number[]; alpha?: number; data: (number | null)[]; show?: boolean; id?: string }
  let { x, lines, commits = [], height = 380, xLabel = '#', onfocus }: { x: number[]; lines: Line[]; commits?: number[]; height?: number; xLabel?: string; onfocus?: (id: string | null) => void } = $props();

  let host: HTMLDivElement;
  let width = $state(0);
  let u: uPlot | null = null;
  let tip = $state<{ left: number; top: number; label: string; value: string; ev: number; color: string } | null>(null);

  function css(v: string): string {
    const m = /^var\((--[\w-]+)\)$/.exec(v);
    return m ? getComputedStyle(document.documentElement).getPropertyValue(m[1]).trim() || '#888' : v;
  }
  const v = (name: string) => css(`var(${name})`);

  function build() {
    u?.destroy(); u = null;
    if (!host || width < 120) return;
    void prefs.theme; void prefs.accent;
    const grid = v('--border'), tick = v('--t3'), font = v('--font-ui');
    const commitColor = v('--t3');
    const opts: uPlot.Options = {
      width, height, padding: [12, 12, 0, 0],
      legend: { show: false },
      cursor: { focus: { prox: 28 }, drag: { x: false, y: false }, points: { size: 7 } },
      focus: { alpha: 0.28 },
      scales: { x: { time: false }, y: { range: (_u, _min, max) => [0, Math.max(10, Math.ceil((max ?? 10) / 10) * 10)] } },
      axes: [
        { stroke: tick, grid: { stroke: grid, width: 1 }, ticks: { stroke: grid }, font: `11px ${font}`, values: (_u, vals) => vals.map((x) => (Number.isInteger(x) ? '#' + x : '')), space: 56 },
        { stroke: tick, grid: { stroke: grid, width: 1 }, ticks: { stroke: grid }, font: `11px ${font}`, size: 44 },
      ],
      series: [{}, ...lines.map((l) => ({ label: l.label, stroke: css(l.color), width: l.width ?? 1.5, dash: l.dash, alpha: l.alpha ?? 1, spanGaps: false, points: { show: false } }))],
      hooks: {
        draw: [(p) => {
          if (!commits.length) return;
          const ctx = p.ctx; ctx.save(); ctx.strokeStyle = commitColor; ctx.lineWidth = 1; ctx.setLineDash([2, 4]); ctx.globalAlpha = 0.75;
          for (const c of commits) {
            const cx = Math.round(p.valToPos(c, 'x', true));
            if (cx < p.bbox.left || cx > p.bbox.left + p.bbox.width) continue;
            ctx.beginPath(); ctx.moveTo(cx, p.bbox.top); ctx.lineTo(cx, p.bbox.top + p.bbox.height); ctx.stroke();
          }
          ctx.restore();
        }],
        setCursor: [(p) => {
          const idx = p.cursor.idx;
          const fi = p.series.findIndex((s, i) => i > 0 && (s as unknown as { _focus?: boolean })._focus);
          if (idx == null || fi < 1 || p.cursor.left == null || p.cursor.left < 0) { tip = null; return; }
          const val = p.data[fi][idx];
          if (val == null) { tip = null; return; }
          tip = { left: p.cursor.left, top: p.cursor.top ?? 0, label: lines[fi - 1].label, value: val.toFixed(2), ev: p.data[0][idx] as number, color: css(lines[fi - 1].color) };
        }],
        setSeries: [(_p, i) => { onfocus?.(i == null ? null : (lines[i - 1]?.id ?? null)); if (i == null) tip = null; }],
      },
    };
    u = new uPlot(opts, [x, ...lines.map((l) => l.data)] as uPlot.AlignedData, host);
    lines.forEach((l, i) => { if (l.show === false) u!.setSeries(i + 1, { show: false }); });
  }

  $effect(() => {
    const ro = new ResizeObserver((e) => { width = Math.floor(e[0].contentRect.width); });
    ro.observe(host);
    return () => { ro.disconnect(); u?.destroy(); };
  });
  $effect(() => { void [x, lines, commits, width, height, prefs.theme, prefs.accent]; build(); });
</script>

<div class="lc" bind:this={host} style:height="{height}px" role="img" aria-label={t('chart.aria')}>
  {#if tip}
    <div class="tt" style:left="{Math.min(tip.left + 14, Math.max(0, width - 170))}px" style:top="{Math.max(0, tip.top - 56)}px">
      <i style:background={tip.color}></i><b>{tip.label}</b><span class="num">#{tip.ev} · {tip.value}</span>
    </div>
  {/if}
</div>

<style>
  .lc { position: relative; width: 100%; }
  .lc :global(.u-wrap), .lc :global(.uplot) { max-width: 100%; }
  .tt { position: absolute; z-index: 5; pointer-events: none; display: grid; grid-template-columns: auto 1fr; gap: 2px 8px; align-items: center; padding: 7px 10px; border-radius: var(--radius-sm); background: var(--s3); border: 1px solid var(--border-strong); box-shadow: var(--shadow-2); font-size: 0.8rem; min-width: 140px; }
  .tt i { width: 8px; height: 8px; border-radius: 2px; } .tt span { grid-column: 2; color: var(--t2); }
</style>
