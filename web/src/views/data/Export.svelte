<!--
  Export.svelte
  Shows: Download a pool as a YOLO zip (split + label version), with the number of images that will be in it; shows disk use.
  API data: GET /api/gt/pools/<cid> (counts), GET /api/gt/export?challenge_id=&split=&version= (zip stream), GET /api/gt/storage.
-->
<script lang="ts">
  import { untrack } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import { link } from '../../lib/router.svelte';
  import { tt, bytes } from '../../lib/teacherTexts.svelte';
  import { tapi, challenge, errText } from '../../lib/api/teacher';

  let { slug }: { slug: string } = $props();
  let cid = $state(0);
  let split = $state('live');
  let version = $state('reviewed');
  let custom = $state('');
  let sum = $state<any>(null);
  let store = $state<any>(null);
  let err = $state('');
  $effect(() => { untrack(() => {
    void challenge(slug).then(async (c) => { cid = c.id; sum = await tapi.get(`/api/gt/pools/${c.id}`); }).catch((e) => (err = errText(e)));
    void tapi.get('/api/gt/storage').then((s) => (store = s)).catch(() => {});
  }); });
  const v = $derived(version === 'number' ? custom.trim() : version);
  const count = $derived(sum?.splits?.[split]?.usable ?? 0);
  const url = $derived(`/api/gt/export?challenge_id=${cid}&split=${split}&version=${encodeURIComponent(v)}`);
  const ok = $derived(cid > 0 && count > 0 && (version !== 'number' || /^\d+$/.test(custom.trim())));
</script>

<div class="page">
  <div class="head"><a class="btn ghost sm" href="/images?f=c:{slug}" use:link><Icon name="chevron-left" size={15} />{tt('export.back')}</a><h1>{tt('export.title')}</h1></div>
  <section class="t-card glass">
    <header><span class="t-ico"><Icon name="download" size={16} /></span><h2>{tt('export.title')}</h2></header>
    <p class="t-note">{tt('export.hint')}</p>
    {#if err}<p class="t-err" role="alert">{err}</p>{/if}
    <div class="t-row2">
      <div class="t-fld"><label for="ex-s">{tt('export.pool')}</label>
        <select id="ex-s" class="input" bind:value={split}>{#each ['sample', 'live', 'final'] as s (s)}<option value={s}>{tt(`pool.${s}`)}{sum ? ` · ${sum.splits[s].usable}` : ''}</option>{/each}</select></div>
      <div class="t-fld"><label for="ex-v">{tt('export.version')}</label>
        <select id="ex-v" class="input" bind:value={version}>
          <option value="reviewed">{tt('export.v.reviewed')}</option><option value="head">{tt('export.v.head')}</option><option value="number">{tt('export.v.number')}</option>
        </select></div>
      {#if version === 'number'}<div class="t-fld"><label for="ex-n">{tt('export.number')}</label><input id="ex-n" class="input num" inputmode="numeric" bind:value={custom} /></div>{/if}
    </div>
    {#if split === 'final'}<p class="t-warn"><Icon name="lock" size={14} /> {tt('export.final_logged')}</p>{/if}
    <div class="t-bar">
      {#if ok}<a class="btn primary t-link" href={url} download><Icon name="download" size={15} />{tt('export.download', { n: count })}</a>
      {:else}<button class="btn primary" disabled><Icon name="download" size={15} />{tt('export.download', { n: count })}</button>
        {#if cid && !count}<span class="faint">{tt('export.empty')}</span>{/if}{/if}
    </div>
  </section>
  {#if store}
    <section class="t-card glass">
      <header><span class="t-ico"><Icon name="hard-drive" size={16} /></span><h2>{tt('export.storage')}</h2>{#if store.warning}<span class="chip wait">{tt('export.disk_warn')}</span>{/if}</header>
      <div class="t-tiles">
        <div class="t-tile"><b>{store.images}</b><span>{tt('export.images')}</span></div>
        <div class="t-tile"><b class="sm">{bytes(store.image_bytes)}</b><span>{tt('export.image_bytes')}</span></div>
        <div class="t-tile" class:wait={store.warning}><b class="sm">{bytes(store.disk_free)}</b><span>{tt('export.disk_free')}</span></div>
        <div class="t-tile"><b>{store.disk_pct}%</b><span>{tt('export.disk_used')}</span></div>
      </div>
    </section>
  {/if}
</div>
