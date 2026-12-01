<!--
  AssignBar.svelte
  Shows: "Put N images into <pool>" with the guard answers: which images cannot go in and why, near-duplicate choices, validator-final override.
  API data: POST /api/gt/pools/<cid>/assign and /remove (409 pool_guard carries failures[{image_id, code, mates?}]).
-->
<script lang="ts">
  import Icon from '../Icon.svelte';
  import Confirm from './Confirm.svelte';
  import { tt } from '../../teacherTexts.svelte';
  import { tapi, TErr, errText } from '../../api/teacher';
  import { toast } from '../../toast.svelte';

  let { cid, ids, onDone, removable = false }: { cid: number; ids: number[]; onDone: () => void; removable?: boolean } = $props();
  let split = $state('live');
  let withCluster = $state(false);
  let busy = $state(false);
  let err = $state('');
  let failures = $state<{ image_id: number; code: string; mates?: { image_id: number; split: string }[] }[]>([]);
  let overrideAsk = $state(false);

  async function assign(extra: Record<string, unknown> = {}) {
    busy = true; err = ''; failures = [];
    try {
      const r = await tapi.post(`/api/gt/pools/${cid}/assign`, { image_ids: ids, split, with_cluster: withCluster, ...extra });
      toast(tt('pools.assigned', { n: r.assigned.length, pool: tt(`pool.${split}`) }));
      onDone();
    } catch (e) {
      if (e instanceof TErr && e.code === 'pool_guard') failures = (e.params.failures as typeof failures) ?? [];
      else err = errText(e);
    } finally { busy = false; }
  }
  async function remove() {
    busy = true; err = '';
    try { const r = await tapi.post(`/api/gt/pools/${cid}/remove`, { image_ids: ids }); toast(tt('pools.removed', { n: r.removed?.length ?? ids.length })); onDone(); }
    catch (e) { err = errText(e); } finally { busy = false; }
  }
  const has = (c: string) => failures.some((f) => f.code === c);
</script>

<div class="bar glass glass-strong t-sticky">
  <b class="num">{tt('pools.picked', { n: ids.length })}</b>
  <select class="input" bind:value={split} aria-label={tt('pools.to')}>
    {#each ['sample', 'live', 'final'] as s (s)}<option value={s}>{tt(`pool.${s}`)}</option>{/each}
  </select>
  <label class="chk"><input type="checkbox" bind:checked={withCluster} />{tt('pools.with_cluster')}</label>
  <button class="btn primary" disabled={busy || !ids.length} onclick={() => assign()}><Icon name="layers" size={15} />{tt('pools.assign')}</button>
  {#if removable}<button class="btn" disabled={busy || !ids.length} onclick={remove}><Icon name="minus" size={15} />{tt('pools.remove')}</button>{/if}
</div>

{#if err}<p class="t-err" role="alert">{err}</p>{/if}
{#if failures.length}
  <section class="t-warn gd" role="alert">
    <b>{tt('errors.pool_guard')}</b>
    <ul class="t-list">
      {#each failures as f (f.image_id + f.code)}
        <li><span class="num">#{f.image_id}</span><span class="grow">{tt(`pools.fail.${f.code}`)}
          {#if f.mates?.length}<span class="faint"> · {f.mates.map((m) => `#${m.image_id} (${tt(`pool.${m.split}`)})`).join(', ')}</span>{/if}</span></li>
      {/each}
    </ul>
    <div class="t-bar">
      {#if has('cluster_other_split')}
        <button class="btn sm" onclick={() => { withCluster = true; void assign(); }}>{tt('pools.move_cluster')}</button>
        <button class="btn sm" onclick={() => assign({ ack_near_dup: true })}>{tt('pools.ack_near')}</button>
      {/if}
      {#if has('validator_final')}<button class="btn sm" onclick={() => (overrideAsk = true)}>{tt('pools.override')}</button>{/if}
    </div>
  </section>
{/if}

{#if overrideAsk}
  <Confirm title={tt('pools.override')} text={tt('pools.override_text')} reason action={tt('pools.assign')}
    run={(v) => assign({ override_reason: v.reason })} onclose={() => (overrideAsk = false)} />
{/if}

<style>
  .bar { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; padding: 10px 14px; box-shadow: var(--shadow-2); }
  .bar .input { width: auto; } .chk { display: inline-flex; align-items: center; gap: 6px; color: var(--t2); font-size: 0.9rem; cursor: pointer; } .chk input { accent-color: var(--accent-3); }
  .gd { display: flex; flex-direction: column; gap: 8px; } .gd :global(.t-list > li) { background: transparent; }
</style>
