<!--
  Inbox.svelte
  Shows: Images that validators contributed: accept, reject (with a reason), quarantine (privacy), several at once; a possible duplicate shows side by side with the image it matches.
  API data: GET /api/gt/inbox?state=, POST /api/gt/inbox/decide {ids, action, reason}, GET /api/gt/images/<id> (duplicate partner).
-->
<script lang="ts">
  import { untrack } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import SectionTabs from '../../lib/components/teacher/SectionTabs.svelte';
  import Confirm from '../../lib/components/teacher/Confirm.svelte';
  import Modal from '../../lib/components/Modal.svelte';
  import Skeleton from '../../lib/components/Skeleton.svelte';
  import { link } from '../../lib/router.svelte';
  import { tt } from '../../lib/teacherTexts.svelte';
  import { tapi, blobUrl, errText } from '../../lib/api/teacher';
  import { dayTime } from '../../lib/format';
  import { toast } from '../../lib/toast.svelte';

  let { slug }: { slug: string } = $props();
  let tab = $state('pending');
  let items = $state<any[] | null>(null);
  let total = $state(0);
  let err = $state('');
  let sel = $state<number[]>([]);
  let ask = $state<{ action: string; ids: number[] } | null>(null);
  let pair = $state<{ item: any; other: any } | null>(null);

  async function load() {
    err = ''; items = null; sel = [];
    try { const r = await tapi.get(`/api/gt/inbox?state=${tab}&limit=100`); items = r.items; total = r.total; } catch (e) { err = errText(e); items = []; }
  }
  $effect(() => { void tab; untrack(() => { void load(); }); });

  async function decide(ids: number[], action: string, reason = '') {
    const r = await tapi.post('/api/gt/inbox/decide', { ids, action, reason });
    toast(tt('inbox.done', { n: r.done.length }) + (r.skipped.length ? ' ' + tt('inbox.skipped', { n: r.skipped.length }) : ''));
    await load();
  }
  const quick = async (id: number) => { try { await decide([id], 'accept'); } catch (e) { err = errText(e); } };
  const near = (it: any) => (it.warnings ?? []).find((w: any) => w.code === 'near_duplicate')?.of?.[0] as number | undefined;
  async function compare(it: any) {
    const of = near(it); if (!of) return;
    try { const r = await tapi.get(`/api/gt/images/${of}`); pair = { item: it, other: r.image }; } catch (e) { err = errText(e); }
  }
  const allSel = $derived(!!items?.length && sel.length === items.length);
</script>

<div class="page">
  <SectionTabs area="data" {slug} active="inbox" />
  <div class="t-bar">
    <div class="seg" role="tablist" aria-label={tt('inbox.state')}>
      {#each ['pending', 'accepted', 'rejected', 'quarantine'] as s (s)}<button role="tab" aria-selected={tab === s} onclick={() => (tab = s)}>{tt(`inbox.s.${s}`)}</button>{/each}
    </div>
    <span class="faint num">{total}</span>
    <span class="spacer"></span>
    {#if tab === 'pending' && items?.length}
      <label class="chk"><input type="checkbox" checked={allSel} onchange={() => (sel = allSel ? [] : items!.map((x) => x.id))} />{tt('inbox.all')}</label>
      <button class="btn sm primary" disabled={!sel.length} onclick={() => decide(sel, 'accept').catch((e) => (err = errText(e)))}><Icon name="check" size={14} />{tt('inbox.accept')}</button>
      <button class="btn sm" disabled={!sel.length} onclick={() => (ask = { action: 'reject', ids: sel })}><Icon name="ban" size={14} />{tt('inbox.reject')}</button>
      <button class="btn sm" disabled={!sel.length} onclick={() => (ask = { action: 'quarantine', ids: sel })}><Icon name="shield" size={14} />{tt('inbox.quarantine')}</button>
    {/if}
  </div>
  {#if err}<p class="t-err" role="alert">{err}</p>{/if}

  {#if !items}
    <div class="grid">{#each Array(3) as _, i (i)}<Skeleton w="100%" h="190px" r="12px" />{/each}</div>
  {:else if !items.length}
    <div class="empty glass"><span class="ico"><Icon name="inbox" size={22} /></span><h3>{tt(`inbox.empty.${tab}`)}</h3><p>{tt(`inbox.empty_hint.${tab}`)}</p></div>
  {:else}
    <ul class="grid">
      {#each items as it (it.id)}
        <li class="card glass" class:sel={sel.includes(it.id)}>
          <div class="im">
            <a href="/c/{slug}/data/label/{it.image_id}" use:link aria-label={tt('inbox.open')}><img src={blobUrl(it.thumb_m)} alt="" loading="lazy" /></a>
            {#if tab === 'pending'}<label class="pick"><input type="checkbox" checked={sel.includes(it.id)} onchange={() => (sel = sel.includes(it.id) ? sel.filter((x) => x !== it.id) : [...sel, it.id])} aria-label={tt('inbox.select', { id: it.id })} /></label>{/if}
          </div>
          <div class="who"><b>{it.contributor ?? '–'}</b><span class="faint">{dayTime(it.created_at)}</span></div>
          <div class="t-chips">
            {#if it.has_labels}<span class="chip accent">{tt('inbox.has_labels')}</span>{/if}
            {#if it.label_errors?.length}<span class="chip wait">{tt('inbox.label_errors', { n: it.label_errors.length })}</span>{/if}
            {#if !it.consent}<span class="chip fault">{tt('inbox.no_consent')}</span>{/if}
            {#if near(it)}<button class="chip wait lk" onclick={() => compare(it)}><Icon name="arrow-left-right" size={12} />{tt('inbox.compare')}</button>{/if}
          </div>
          {#if it.note}<p class="t-note ellipsis" title={it.note}>“{it.note}”</p>{/if}
          {#if tab === 'pending'}
            <div class="t-bar">
              <button class="btn sm primary" onclick={() => quick(it.id)}><Icon name="check" size={14} />{tt('inbox.accept')}</button>
              <button class="btn sm" onclick={() => (ask = { action: 'reject', ids: [it.id] })}>{tt('inbox.reject')}</button>
              <button class="icon-btn" onclick={() => (ask = { action: 'quarantine', ids: [it.id] })} aria-label={tt('inbox.quarantine')} data-tip={tt('inbox.quarantine_hint')}><Icon name="shield" size={16} /></button>
            </div>
          {/if}
        </li>
      {/each}
    </ul>
  {/if}
</div>

{#if ask}
  <Confirm title={tt(`inbox.${ask.action}`)} text={tt(`inbox.${ask.action}_text`, { n: ask.ids.length })} reason danger={ask.action === 'reject'}
    run={async (v) => { await decide(ask!.ids, ask!.action, v.reason); }} onclose={() => (ask = null)} />
{/if}
{#if pair}
  <Modal title={tt('inbox.compare')} onclose={() => (pair = null)} wide>
    <div class="vs">
      <figure><img src={blobUrl(pair.item.thumb_m)} alt={tt('inbox.new_image')} /><figcaption>{tt('inbox.new_image')}</figcaption></figure>
      <figure><img src={blobUrl(pair.other.thumb_m)} alt={tt('inbox.existing', { id: pair.other.id })} /><figcaption>{tt('inbox.existing', { id: pair.other.id })} · {tt(`status.${pair.other.status}`)}{#if pair.other.pools?.length} · {tt('inbox.in_pools')}{/if}</figcaption></figure>
    </div>
    {#snippet footer()}<button class="btn" onclick={() => (pair = null)}>{tt('common.close')}</button>{/snippet}
  </Modal>
{/if}

<style>
  .grid { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 12px; }
  .card { padding: 8px; display: flex; flex-direction: column; gap: 8px; border-radius: var(--radius-md); } .card.sel { box-shadow: 0 0 0 1.5px var(--accent-3); }
  .im { position: relative; line-height: 0; } .im img { width: 100%; aspect-ratio: 4 / 3; object-fit: cover; border-radius: var(--radius-sm); background: var(--s2); }
  .pick { position: absolute; left: 8px; top: 8px; width: 24px; height: 24px; display: grid; place-items: center; border-radius: 6px; background: color-mix(in srgb, var(--s0) 70%, transparent); }
  .pick input { accent-color: var(--accent-3); width: 16px; height: 16px; margin: 0; }
  .who { display: flex; justify-content: space-between; gap: 8px; align-items: baseline; font-size: 0.92rem; } .who span { font-size: 0.8rem; }
  .chk { display: inline-flex; align-items: center; gap: 6px; color: var(--t2); font-size: 0.9rem; } .chk input { accent-color: var(--accent-3); }
  .lk { cursor: pointer; font: inherit; font-size: 0.74rem; font-weight: 600; }
  .vs { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; } .vs figure { margin: 0; display: flex; flex-direction: column; gap: 6px; } .vs img { width: 100%; border-radius: var(--radius-sm); background: var(--s2); } .vs figcaption { color: var(--t2); font-size: 0.86rem; }
  @media (max-width: 560px) { .vs { grid-template-columns: 1fr; } }
</style>
