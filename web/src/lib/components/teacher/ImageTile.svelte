<!--
  ImageTile.svelte
  Shows: One picture of the library grid: lazy thumbnail, a big round check (30 px, shown on hover and always while selecting), the
         name, the label status badge and the pools it is in. In the "Validator photos" folder the footer has Accept / Reject.
  API data: one row of GET /api/library/images (thumb_url -> GET /api/gt/blob/<digest>).
-->
<script lang="ts">
  import Icon from '../Icon.svelte';
  import { tt } from '../../teacherTexts.svelte';
  import type { LibImage } from '../../../views/library/types';

  let { it, selected, selecting, validator = false, onclick, oncheck, onaccept, onreject }: {
    it: LibImage; selected: boolean; selecting: boolean; validator?: boolean;
    onclick: (e: MouseEvent, id: number) => void; oncheck: (e: MouseEvent, id: number) => void;
    onaccept?: (it: LibImage) => void; onreject?: (it: LibImage) => void;
  } = $props();
  const tone = (s: string) => (s === 'reviewed' ? 'ok' : s === 'needs_review' ? 'wait' : 'grey');
  const pool = $derived(it.pools[0]);
</script>

<li class="tile" class:sel={selected} class:selecting data-id={it.id}>
  <button class="main" type="button" aria-pressed={selecting ? selected : undefined} aria-label={tt(selecting ? 'lib.tile_toggle' : 'lib.tile_open', { name: it.name })} onclick={(e) => onclick(e, it.id)}>
    <span class="ph"><img src={it.thumb_url} alt="" loading="lazy" decoding="async" width="320" height="240" draggable="false" /></span>
    <span class="meta">
      <span class="nm" title={it.name}>{it.name}</span>
      {#if !validator}<span class="chip {tone(it.status)}">{tt(`lib.st.${it.status}`)}</span>{/if}
    </span>
  </button>
  <button class="chk" type="button" data-nodrag aria-pressed={selected} aria-label={tt('lib.check', { name: it.name })} tabindex="-1" onclick={(e) => { e.stopPropagation(); oncheck(e, it.id); }}>
    {#if selected}<Icon name="check" size={18} />{/if}
  </button>
  {#if pool}<span class="pl" title={it.pools.map((p) => `${p.slug} · ${tt(`pool.${p.split}`)}`).join('\n')}>{#if pool.split === 'final'}<Icon name="lock" size={11} />{/if}{tt(`pool.${pool.split}`)}{it.pools.length > 1 ? ` +${it.pools.length - 1}` : ''}</span>{/if}
  {#if it.n_boxes}<span class="bx num" title={tt('images.boxes')}><Icon name="square-dashed" size={11} />{it.n_boxes}</span>{/if}
  {#if validator}
    <div class="vf" data-nodrag>
      <span class="who ellipsis" title={it.note}>{it.contributor ?? '–'}</span>
      {#if !it.consent}<span class="chip fault">{tt('inbox.no_consent')}</span>{/if}
      <button class="btn sm primary" onclick={() => onaccept?.(it)}><Icon name="check" size={13} />{tt('inbox.accept')}</button>
      <button class="btn sm" onclick={() => onreject?.(it)}>{tt('inbox.reject')}</button>
    </div>
  {/if}
</li>

<style>
  .tile { position: relative; list-style: none; border-radius: var(--radius-md); background: var(--s2); border: 2px solid transparent; overflow: hidden; transition: border-color var(--d1), box-shadow var(--d1); user-select: none; -webkit-user-select: none; }
  .tile:hover { border-color: var(--border-strong); }
  .tile.sel { border-color: var(--accent-3); box-shadow: 0 0 0 3px var(--accent-1); }
  .main { all: unset; box-sizing: border-box; display: block; width: 100%; cursor: pointer; }
  .main:focus-visible { outline: 2px solid var(--accent-3); outline-offset: -2px; border-radius: var(--radius-md); }
  .ph { display: block; line-height: 0; background: var(--s3); } .ph img { width: 100%; height: auto; aspect-ratio: 4 / 3; object-fit: cover; display: block; -webkit-user-drag: none; }
  .meta { display: flex; align-items: center; gap: 6px; padding: 8px 10px; font-size: 0.78rem; min-width: 0; }
  .nm { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--t2); }
  .chk { all: unset; box-sizing: border-box; position: absolute; left: 8px; top: 8px; width: 30px; height: 30px; border-radius: 50%; display: grid; place-items: center; cursor: pointer; z-index: 2;
    background: color-mix(in srgb, var(--s0) 55%, transparent); border: 2px solid rgba(255, 255, 255, 0.88); color: transparent; box-shadow: 0 2px 6px rgba(0, 0, 0, 0.35); opacity: 0.62; transition: opacity var(--d1), transform var(--d1), background var(--d1); }
  .tile:hover .chk, .tile.selecting .chk, .chk:focus-visible, .main:focus-visible ~ .chk { opacity: 1; }
  .chk:hover { transform: scale(1.08); }
  .chk[aria-pressed='true'] { background: var(--accent-3); border-color: var(--accent-3); color: var(--accent-ink); }
  .chk:focus-visible { outline: 2px solid var(--accent-3); outline-offset: 2px; }
  @media (hover: none) { .chk { opacity: 1; } }
  .pl { position: absolute; right: 8px; top: 8px; display: inline-flex; align-items: center; gap: 3px; font-size: 0.68rem; font-weight: 650; padding: 1px 7px; border-radius: 9px; background: color-mix(in srgb, var(--s0) 78%, transparent); color: var(--t1); pointer-events: none; }
  .bx { position: absolute; right: 8px; bottom: 44px; display: inline-flex; align-items: center; gap: 3px; font-size: 0.68rem; padding: 1px 6px; border-radius: 9px; background: color-mix(in srgb, var(--s0) 78%, transparent); color: var(--t1); pointer-events: none; }
  .vf { display: flex; align-items: center; gap: 6px; padding: 0 10px 10px; flex-wrap: wrap; } .vf .who { flex: 1 1 100%; font-size: 0.8rem; color: var(--t2); }
</style>
