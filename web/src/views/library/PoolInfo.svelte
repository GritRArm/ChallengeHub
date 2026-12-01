<!--
  PoolInfo.svelte
  Shows: Above the grid of a challenge or pool folder: how many pictures are usable in each pool, the pool warnings (too few images, a class
         missing, split near-duplicates ...) and a link to download the pool as a YOLO zip. The final pool shows a lock once the challenge ended.
  API data: GET /api/gt/pools/<challenge id> (splits, warnings, final_locked).
-->
<script lang="ts">
  import Icon from '../../lib/components/Icon.svelte';
  import { link } from '../../lib/router.svelte';
  import { tt } from '../../lib/teacherTexts.svelte';
  import { tapi } from '../../lib/api/teacher';
  import type { Folder } from './types';

  let { folder, reload = 0 }: { folder: Folder; reload?: number } = $props();
  let sum = $state<any>(null);
  let open = $state(false);
  $effect(() => {
    void reload;
    const id = folder.challenge_id;
    sum = null;
    if (id) tapi.get(`/api/gt/pools/${id}`).then((r) => (sum = r)).catch(() => {});
  });
  const slug = $derived(folder.slug ?? '');
</script>

{#if sum}
  <div class="pi">
    <span class="us">{#each ['sample', 'live', 'final'] as s (s)}<span class="chip" class:accent={folder.split === s}>{#if s === 'final' && sum.final_locked}<Icon name="lock" size={11} />{/if}{tt(`pool.${s}`)} · {tt('lib.usable', { n: sum.splits[s].usable })}</span>{/each}</span>
    {#if sum.warnings.length}
      <button class="chip wait wb" aria-expanded={open} onclick={() => (open = !open)}><Icon name="triangle-exclamation-point" size={12} />{tt('lib.n_warnings', { n: sum.warnings.length })}</button>
    {:else}<span class="chip ok"><Icon name="check" size={12} />{tt('pools.no_warnings')}</span>{/if}
    <a class="btn sm ex" href="/c/{slug}/data/export" use:link><Icon name="download" size={14} />{tt('lib.export')}</a>
  </div>
  {#if open}
    <ul class="t-list wl">
      {#each sum.warnings as w, i (i)}
        <li><Icon name={w.severity === 'error' ? 'circle-x' : 'triangle-exclamation-point'} size={15} /><span class="grow">{tt(`pools.w.${w.code}`, { have: w.have ?? '', need: w.need ?? '', classes: (w.classes ?? []).join(', '), n: (w.pairs ?? w.images ?? w.clusters ?? []).length })}</span>
          {#if w.severity === 'error'}<span class="chip fault">{tt('pools.blocks')}</span>{/if}</li>
      {/each}
    </ul>
  {/if}
{/if}

<style>
  .pi { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin: -4px 0 12px; } .us { display: inline-flex; gap: 6px; flex-wrap: wrap; } .ex { margin-left: auto; text-decoration: none; }
  .wb { cursor: pointer; font: inherit; font-size: 0.74rem; font-weight: 600; } .wl { margin: 0 0 12px; }
</style>
