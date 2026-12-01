<!--
  Boxes.svelte
  Shows: Draws the boxes of one gallery image as an SVG over the picture. Line styles and corner icons differ per kind so it works without colour.
  API data: One images[] item (gt, tp, fp, fn boxes) from api.evalDetail().
-->
<script lang="ts">
  import type { GalleryImage } from '../lib/api/types';
  let { img, layers, cls = '', labels = false }: { img: GalleryImage; layers: { gt: boolean; tp: boolean; fp: boolean; fn: boolean }; cls?: string; labels?: boolean } = $props();
  const ok = (c: string) => !cls || c === cls;
  const fs = $derived(labels ? 19 : 0);
  const items = $derived([
    ...(layers.gt ? img.gt.filter((b) => ok(b.cls)).map((b) => ({ k: 'gt', ...b, conf: 0 })) : []),
    ...(layers.fn ? img.fn.filter((b) => ok(b.cls)).map((b) => ({ k: 'fn', ...b, conf: 0 })) : []),
    ...(layers.tp ? img.tp.filter((b) => ok(b.cls)).map((b) => ({ k: 'tp', ...b })) : []),
    ...(layers.fp ? img.fp.filter((b) => ok(b.cls)).map((b) => ({ k: 'fp', ...b })) : []),
  ]);
</script>

<svg class="ov" viewBox="0 0 {img.w} {img.h}" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
  {#each items as b, i (b.k + i)}
    {@const [x1, y1, x2, y2] = b.box}
    <g class={b.k}>
      <rect class="under" x={x1} y={y1} width={x2 - x1} height={y2 - y1} />
      <rect class="line" x={x1} y={y1} width={x2 - x1} height={y2 - y1} />
      {#if b.k !== 'gt'}
        <g transform="translate({Math.max(0, x1)} {Math.max(0, y1 - (labels ? 24 : 0))})">
          {#if labels}
            <rect class="tag" width={b.k === 'fn' ? 62 : 36 + (b.cls.length + 3) * 10.6} height="24" rx="4" />
            <g class="gl" transform="translate(12 12)">
              {#if b.k === 'tp'}<path d="M-5 0l3.5 3.5L5-3.5" />{:else if b.k === 'fp'}<path d="M-4-4l8 8M4-4l-8 8" />{:else}<path d="M0-5v6M0 5v.5" />{/if}
            </g>
            <text x="24" y="17" font-size={fs}>{b.k === 'fn' ? 'miss' : b.cls + ' ' + (b.conf ?? 0).toFixed(2).replace(/^0/, '')}</text>
          {:else}
            <circle class="tag" cx="12" cy="12" r="12" />
            <g class="gl" transform="translate(12 12) scale(1.1)">
              {#if b.k === 'tp'}<path d="M-5 0l3.5 3.5L5-3.5" />{:else if b.k === 'fp'}<path d="M-4-4l8 8M4-4l-8 8" />{:else}<path d="M0-5v6M0 5v.5" />{/if}
            </g>
          {/if}
        </g>
      {/if}
    </g>
  {/each}
</svg>

<style>
  .ov { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; }
  rect.under, rect.line { fill: none; vector-effect: non-scaling-stroke; }
  rect.under { stroke: rgba(0, 0, 0, 0.55); stroke-width: 4.5px; }
  rect.line { stroke-width: 2.25px; }
  .gt rect.line { stroke: #fff; stroke-dasharray: 7 5; }
  .tp rect.line { stroke: var(--ok); }
  .fp rect.line { stroke: var(--fault); stroke-dasharray: 2 3; stroke-width: 3px; }
  .fn rect.line { stroke: var(--wait); stroke-dasharray: 11 4 2 4; stroke-width: 2.5px; }
  .tp .tag { fill: var(--ok); } .fp .tag { fill: var(--fault); } .fn .tag { fill: var(--wait); }
  .gl path { fill: none; stroke: #0b0b0b; stroke-width: 2.4; stroke-linecap: round; stroke-linejoin: round; vector-effect: non-scaling-stroke; }
  text { fill: #0b0b0b; font-weight: 650; font-family: var(--font-ui); }
</style>
