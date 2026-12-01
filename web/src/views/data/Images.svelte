<!--
  Images.svelte
  Shows: The image library: filters (status, source, tag, pool, needs review), thumbnails, bulk select -> pool or status change, storage strip.
  API data: GET /api/gt/images, GET /api/gt/storage, POST /api/gt/images/<id>/status, DELETE /api/gt/images/<id>, pool assign (AssignBar).
-->
<script lang="ts">
  import { untrack } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import SectionTabs from '../../lib/components/teacher/SectionTabs.svelte';
  import ImageGrid from '../../lib/components/teacher/ImageGrid.svelte';
  import AssignBar from '../../lib/components/teacher/AssignBar.svelte';
  import Confirm from '../../lib/components/teacher/Confirm.svelte';
  import Skeleton from '../../lib/components/Skeleton.svelte';
  import { link } from '../../lib/router.svelte';
  import { tt, bytes } from '../../lib/teacherTexts.svelte';
  import { tapi, challenge, errText } from '../../lib/api/teacher';
  import { toast } from '../../lib/toast.svelte';

  let { slug }: { slug: string } = $props();
  const PAGE = 48;
  let f = $state({ status: '', source: '', tag: '', q: '', scope: '', review: false });
  let items = $state<any[]>([]);
  let total = $state(0);
  let loading = $state(true);
  let err = $state('');
  let cid = $state(0);
  let sel = $state<number[]>([]);
  let act = $state<{ action: string; ids: number[] } | null>(null);
  let del = $state<number[] | null>(null);
  let store = $state<any>(null);

  const query = $derived.by(() => {
    const p = new URLSearchParams();
    if (f.status) p.set('status', f.status);
    if (f.source) p.set('source', f.source);
    if (f.tag.trim()) p.set('tag', f.tag.trim());
    if (f.q.trim()) p.set('q', f.q.trim());
    if (f.review) p.set('needs_review', '1');
    if (f.scope && cid) { p.set('challenge_id', String(cid)); if (f.scope !== 'any') p.set('split', f.scope); }
    return p.toString();
  });

  async function load(more = false) {
    loading = true; err = '';
    try {
      const r = await tapi.get(`/api/gt/images?${query}${query ? '&' : ''}limit=${PAGE}&offset=${more ? items.length : 0}`);
      items = more ? [...items, ...r.images] : r.images; total = r.total;
      if (!more) sel = [];
    } catch (e) { err = errText(e); } finally { loading = false; }
  }
  $effect(() => { void query; untrack(() => { void load(); }); });
  $effect(() => { untrack(() => {
    void challenge(slug).then((c) => (cid = c.id)).catch(() => {});
    void tapi.get('/api/gt/storage').then((s) => (store = s)).catch(() => {});
  }); });

  async function runStatus(ids: number[], action: string, reason: string) {
    for (const id of ids) await tapi.post(`/api/gt/images/${id}/status`, { action, reason });
    toast(tt('images.done', { n: ids.length })); await load();
  }
  async function runDelete(ids: number[], reason: string) {
    for (const id of ids) await tapi.del(`/api/gt/images/${id}`, { reason });
    toast(tt('images.deleted', { n: ids.length })); await load();
  }
  const linkTo = (id: number) => `/c/${slug}/data/label/${id}${query ? '?' + query : ''}`;
</script>

<div class="page">
  <SectionTabs area="data" {slug} active="images">
    {#if store}<span class="chip" class:wait={store.warning} data-tip={tt('images.disk', { free: bytes(store.disk_free) })}><Icon name="hard-drive" size={13} />{tt('images.stored', { n: store.images, size: bytes(store.image_bytes) })}</span>{/if}
  </SectionTabs>

  <div class="t-bar">
    <label class="sr" for="im-q">{tt('images.search')}</label>
    <input id="im-q" class="input grow" type="search" placeholder={tt('images.search')} bind:value={f.q} />
    <select class="input" bind:value={f.status} aria-label={tt('images.status')}>
      <option value="">{tt('images.any_status')}</option>
      {#each ['inbox', 'labeling', 'review', 'accepted', 'rejected', 'quarantine', 'retired'] as s (s)}<option value={s}>{tt(`status.${s}`)}</option>{/each}
    </select>
    <select class="input" bind:value={f.source} aria-label={tt('images.source')}>
      <option value="">{tt('images.any_source')}</option>
      {#each ['teacher', 'import', 'validator'] as s (s)}<option value={s}>{tt(`source.${s}`)}</option>{/each}
    </select>
    <input class="input" style="width:8.5rem" placeholder={tt('images.tag')} bind:value={f.tag} aria-label={tt('images.tag')} />
    <select class="input" bind:value={f.scope} aria-label={tt('images.pool')}>
      <option value="">{tt('images.any_pool')}</option>
      <option value="any">{tt('images.in_challenge')}</option>
      {#each ['sample', 'live', 'final'] as s (s)}<option value={s}>{tt('images.in_pool', { pool: tt(`pool.${s}`) })}</option>{/each}
    </select>
    <label class="chk"><input type="checkbox" bind:checked={f.review} />{tt('images.needs_review')}</label>
  </div>

  {#if err}<p class="t-err" role="alert">{err}</p>{/if}

  {#if loading && !items.length}
    <div class="sk">{#each Array(8) as _, i (i)}<Skeleton w="100%" h="150px" r="12px" />{/each}</div>
  {:else if !items.length}
    <div class="empty glass">
      <span class="ico"><Icon name="images" size={22} /></span>
      <h3>{query ? tt('images.none_filtered') : tt('images.empty')}</h3>
      <p>{query ? tt('images.none_filtered_hint') : tt('images.empty_hint')}</p>
      {#if !query}<div class="t-bar"><a class="btn primary t-link" href="/c/{slug}/data/upload" use:link><Icon name="upload" size={15} />{tt('data.tab.upload')}</a><a class="btn t-link" href="/c/{slug}/data/import" use:link><Icon name="file-archive" size={15} />{tt('data.tab.import')}</a></div>{/if}
    </div>
  {:else}
    <div class="t-bar"><span class="faint num">{tt('images.shown', { n: items.length, total })}</span></div>
    <ImageGrid {items} bind:selected={sel} href={linkTo} />
    {#if items.length < total}<div class="t-bar"><button class="btn" disabled={loading} onclick={() => load(true)}>{tt('images.more')}</button></div>{/if}
  {/if}

  {#if sel.length}
    <div class="bulk">
      {#if cid}<AssignBar {cid} ids={sel} onDone={load} />{/if}
      <div class="t-bar">
        <button class="btn sm" onclick={() => (act = { action: 'reject', ids: sel })}><Icon name="ban" size={14} />{tt('images.reject')}</button>
        <button class="btn sm" onclick={() => (act = { action: 'quarantine', ids: sel })}><Icon name="shield" size={14} />{tt('images.quarantine')}</button>
        <button class="btn sm" onclick={() => (act = { action: 'retire', ids: sel })}><Icon name="eye-off" size={14} />{tt('images.retire')}</button>
        <button class="btn sm danger" onclick={() => (del = sel)}><Icon name="trash" size={14} />{tt('images.delete')}</button>
        <button class="btn sm ghost" onclick={() => (sel = [])}>{tt('images.clear')}</button>
      </div>
    </div>
  {/if}
</div>

{#if act}
  <Confirm title={tt(`images.${act.action}`)} text={tt(`images.${act.action}_text`, { n: act.ids.length })} reason danger={act.action === 'reject'}
    run={async (v) => { await runStatus(act!.ids, act!.action, v.reason); }} onclose={() => (act = null)} />
{/if}
{#if del}
  <Confirm title={tt('images.delete')} text={tt('images.delete_text', { n: del.length })} reason danger
    run={async (v) => { await runDelete(del!, v.reason); }} onclose={() => (del = null)} />
{/if}

<style>
  .sk { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 10px; }
  .chk { display: inline-flex; align-items: center; gap: 6px; color: var(--t2); font-size: 0.9rem; cursor: pointer; } .chk input { accent-color: var(--accent-3); }
  .bulk { position: sticky; bottom: 14px; z-index: 30; display: flex; flex-direction: column; gap: 8px; }
  .bulk :global(.t-sticky) { position: static; }
  .empty p { max-width: 42ch; }
  @media (max-width: 720px) { .bulk { bottom: calc(72px + env(safe-area-inset-bottom)); } }
</style>
