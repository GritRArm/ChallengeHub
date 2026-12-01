<!--
  AssignBar.svelte
  Shows: "Send to [challenge] [pool] [Send]" for the selected pictures, and the guard answers when the server refuses: which pictures
         cannot go in and why, near-duplicate choices (move the whole cluster / accept), validator-final override. Can also be driven from
         outside (`sendTo(slug, split)`, used when pictures are dropped on a pool in the folder list).
  API data: POST /api/library/send {image_ids, slug, split, with_cluster, override_reason, ack_near_dup} (409 pool_guard carries failures[{image_id, code, mates?}]).
-->
<script lang="ts">
  import Icon from '../Icon.svelte';
  import Confirm from './Confirm.svelte';
  import Modal from '../Modal.svelte';
  import { tt } from '../../teacherTexts.svelte';
  import { tapi, TErr, errText } from '../../api/teacher';
  import { toast } from '../../toast.svelte';

  type Failure = { image_id: number; code: string; mates?: { image_id: number; split: string }[] };
  let { ids, challenges, slug = $bindable(''), split = $bindable('live'), onDone }: {
    ids: number[]; challenges: { slug: string; title: string; state?: string }[]; slug?: string; split?: string; onDone: (r: { assigned: number[]; slug: string; split: string }) => void;
  } = $props();
  let busy = $state(false);
  let err = $state('');
  let failures = $state<Failure[]>([]);
  let last = { slug: '', split: '', withCluster: false };
  let overrideAsk = $state(false);

  $effect(() => { if (!slug || !challenges.some((c) => c.slug === slug)) slug = challenges.find((c) => c.state !== 'draft')?.slug ?? challenges[0]?.slug ?? ''; });

  /** Send the selected pictures to a pool. Resolves true when the server accepted all of them. */
  export async function sendTo(s: string, sp: string, extra: Record<string, unknown> = {}): Promise<boolean> {
    if (!ids.length || !s) return false;
    busy = true; err = ''; failures = [];
    last = { slug: s, split: sp, withCluster: !!extra.with_cluster };
    try {
      const r = await tapi.post('/api/library/send', { image_ids: ids, slug: s, split: sp, ...extra });
      const title = challenges.find((c) => c.slug === s)?.title ?? s;
      toast(tt('lib.sent', { n: r.assigned.length, pool: tt(`pool.${sp}`), challenge: title }) + (r.unchanged?.length ? ' ' + tt('lib.sent_already', { n: r.unchanged.length }) : ''));
      onDone({ assigned: r.assigned, slug: s, split: sp });
      return true;
    } catch (e) {
      if (e instanceof TErr && e.code === 'pool_guard') failures = (e.params.failures as Failure[]) ?? [];
      else err = errText(e);
      return false;
    } finally { busy = false; }
  }
  const has = (c: string) => failures.some((f) => f.code === c);
  const again = (extra: Record<string, unknown>) => sendTo(last.slug, last.split, extra);
</script>

<span class="grp" role="group" aria-label={tt('lib.send_to')}>
  <span class="lbl">{tt('lib.send_to')}</span>
  <select class="input" bind:value={slug} aria-label={tt('lib.challenge')}>
    {#each challenges as c (c.slug)}<option value={c.slug}>{c.title}{c.state === 'draft' ? ` · ${tt('lib.draft')}` : ''}</option>{/each}
  </select>
  <select class="input" bind:value={split} aria-label={tt('lib.pool')}>
    {#each ['sample', 'live', 'final'] as s (s)}<option value={s}>{tt(`lib.pool_opt.${s}`)}</option>{/each}
  </select>
  <button class="btn primary" disabled={busy || !ids.length || !slug} onclick={() => sendTo(slug, split)}><Icon name="send" size={15} />{tt('lib.send')}</button>
</span>
{#if err}<p class="t-err e" role="alert">{err}</p>{/if}

{#if failures.length}
  <Modal title={tt('errors.pool_guard')} onclose={() => (failures = [])}>
    <ul class="t-list">
      {#each failures as f (f.image_id + f.code)}
        <li><span class="num">#{f.image_id}</span><span class="grow">{tt(`pools.fail.${f.code}`)}
          {#if f.mates?.length}<span class="faint"> · {f.mates.map((m) => `#${m.image_id} (${tt(`pool.${m.split}`)})`).join(', ')}</span>{/if}</span></li>
      {/each}
    </ul>
    <p class="t-note">{tt('lib.guard_none_sent')}</p>
    {#snippet footer()}
      {#if has('cluster_other_split')}
        <button class="btn sm" onclick={() => again({ with_cluster: true })}>{tt('pools.move_cluster')}</button>
        <button class="btn sm" onclick={() => again({ ack_near_dup: true })}>{tt('pools.ack_near')}</button>
      {/if}
      {#if has('validator_final')}<button class="btn sm" onclick={() => (overrideAsk = true)}>{tt('pools.override')}</button>{/if}
      <button class="btn" onclick={() => (failures = [])}>{tt('common.close')}</button>
    {/snippet}
  </Modal>
{/if}
{#if overrideAsk}
  <Confirm title={tt('pools.override')} text={tt('pools.override_text')} reason action={tt('lib.send')}
    run={async (v) => { if (await again({ override_reason: v.reason })) overrideAsk = false; }} onclose={() => (overrideAsk = false)} />
{/if}

<style>
  .grp { display: inline-flex; align-items: center; gap: 8px; flex-wrap: wrap; } .lbl { color: var(--t2); font-size: 0.9rem; }
  .grp .input { width: auto; min-width: 0; max-width: 15rem; }
  .e { flex: 1 1 100%; }
</style>
