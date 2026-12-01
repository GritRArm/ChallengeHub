<!--
  Pools.svelte
  Shows: The three pools of this challenge (sample, live, final) side by side with counts and warnings, images per pool, add accepted images, remove.
  API data: GET /api/gt/pools/<cid> (splits, per_class, warnings, final_locked), GET /api/gt/images?challenge_id=&split=, POST /api/gt/pools/<cid>/assign|remove.
-->
<script lang="ts">
  import { untrack } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import SectionTabs from '../../lib/components/teacher/SectionTabs.svelte';
  import ImageGrid from '../../lib/components/teacher/ImageGrid.svelte';
  import AssignBar from '../../lib/components/teacher/AssignBar.svelte';
  import Skeleton from '../../lib/components/Skeleton.svelte';
  import { link } from '../../lib/router.svelte';
  import { tt } from '../../lib/teacherTexts.svelte';
  import { tapi, challenge, errText, type Chal } from '../../lib/api/teacher';

  let { slug }: { slug: string } = $props();
  const SPLITS = ['sample', 'live', 'final'] as const;
  let ch = $state<Chal | null>(null);
  let sum = $state<any>(null);
  let err = $state('');
  let showing = $state<Record<string, any[] | null>>({ sample: null, live: null, final: null });
  let addable = $state<any[]>([]);
  let selIn = $state<number[]>([]);
  let selAdd = $state<number[]>([]);
  let revealFinal = $state(false);

  async function load() {
    err = '';
    try {
      ch = await challenge(slug);
      sum = await tapi.get(`/api/gt/pools/${ch.id}`);
      for (const s of SPLITS) if (s !== 'final' || revealFinal) void loadSplit(s);
      const r = await tapi.get('/api/gt/images?status=accepted&limit=200');
      const inPool = new Set<number>();
      for (const im of r.images) if ((im.pools ?? []).some((p: any) => p.challenge_id === ch!.id)) inPool.add(im.id);
      addable = r.images.filter((im: any) => !inPool.has(im.id));
      selIn = []; selAdd = [];
    } catch (e) { err = errText(e); }
  }
  async function loadSplit(s: string) {
    const r = await tapi.get(`/api/gt/images?challenge_id=${ch!.id}&split=${s}&limit=60`);
    showing[s] = r.images;
  }
  $effect(() => { untrack(() => { void load(); }); });
  const warnTone = (w: any) => (w.severity === 'error' ? 'fault' : 'wait');
  const classes = $derived(ch?.classes ?? []);
</script>

<div class="page">
  <SectionTabs area="data" {slug} active="pools" />
  {#if err}<p class="t-err" role="alert">{err}</p>{/if}

  {#if !sum}
    <div class="t-tiles">{#each Array(3) as _, i (i)}<Skeleton w="100%" h="110px" r="12px" />{/each}</div>
  {:else}
    {#if sum.final_locked}<p class="t-info"><Icon name="lock" size={14} /> {tt('pools.locked')}</p>{/if}

    {#if sum.warnings.length}
      <ul class="t-list" aria-label={tt('pools.warnings')}>
        {#each sum.warnings as w, i (i)}
          <li class="wl {warnTone(w)}"><Icon name={w.severity === 'error' ? 'circle-x' : 'triangle-exclamation-point'} size={15} />
            <span class="grow">{tt(`pools.w.${w.code}`, { have: w.have ?? '', need: w.need ?? '', classes: (w.classes ?? []).join(', '), n: (w.pairs ?? w.images ?? w.clusters ?? []).length })}</span>
            {#if w.severity === 'error'}<span class="chip fault">{tt('pools.blocks')}</span>{/if}</li>
        {/each}
      </ul>
    {:else}
      <p class="t-note"><Icon name="check" size={14} /> {tt('pools.no_warnings')}</p>
    {/if}

    <div class="cols">
      {#each SPLITS as s (s)}
        {@const st = sum.splits[s]}
        <section class="t-card glass col-{s}">
          <header><span class="t-ico"><Icon name={s === 'final' ? 'lock' : s === 'live' ? 'activity' : 'eye'} size={16} /></span><h2>{tt(`pool.${s}`)}</h2>
            <span class="num big">{st.usable}</span><span class="faint">{tt('pools.usable')}</span></header>
          <p class="t-note">{tt(`pools.about.${s}`)}</p>
          <div class="kv">
            <span>{tt('pools.positives')}<b class="num">{st.positives}</b></span><span>{tt('pools.negatives')}<b class="num">{st.negatives}</b></span>
            <span>{tt('pools.clusters')}<b class="num">{st.clusters}</b></span>
            {#if st.not_usable}<span class="wn">{tt('pools.not_usable')}<b class="num">{st.not_usable}</b></span>{/if}
            {#if st.conflicts}<span class="wn">{tt('pools.conflicts')}<b class="num">{st.conflicts}</b></span>{/if}
            {#if st.used}<span>{tt('pools.used')}<b class="num">{st.used}</b></span>{/if}
          </div>
          {#if classes.length}
            <div class="t-chips">{#each classes as c (c.key)}<span class="chip" class:wait={!sum.per_class[c.key]?.[s] && st.usable}>{c.name ?? c.key} · {sum.per_class[c.key]?.[s] ?? 0}</span>{/each}</div>
          {/if}
          {#if s === 'final' && !revealFinal}
            <button class="btn sm" onclick={() => { revealFinal = true; void loadSplit('final'); }}><Icon name="eye" size={14} />{tt('pools.show_final')}</button>
            <small class="faint">{tt('pools.final_logged')}</small>
          {:else if showing[s]}
            {#if showing[s]!.length}<ImageGrid items={showing[s]!} bind:selected={selIn} href={(id) => `/c/${slug}/data/label/${id}`} small />
            {:else}<p class="t-note">{tt('pools.empty_pool')}</p>{/if}
          {:else}<Skeleton w="100%" h="80px" r="10px" />{/if}
        </section>
      {/each}
    </div>

    {#if selIn.length && ch}<AssignBar cid={ch.id} ids={selIn} removable onDone={load} />{/if}

    <section class="t-card glass">
      <header><span class="t-ico"><Icon name="plus" size={16} /></span><h2>{tt('pools.add')}</h2><span class="faint num">{addable.length}</span></header>
      {#if addable.length}
        <p class="t-note">{tt('pools.add_hint')}</p>
        <ImageGrid items={addable} bind:selected={selAdd} href={(id) => `/c/${slug}/data/label/${id}`} small />
        {#if selAdd.length && ch}<AssignBar cid={ch.id} ids={selAdd} onDone={load} />{/if}
      {:else}
        <p class="t-note">{tt('pools.add_empty')}</p>
        <div class="t-bar"><a class="btn t-link" href="/c/{slug}/data?status=review" use:link>{tt('pools.go_review')}</a></div>
      {/if}
    </section>
  {/if}
</div>

<style>
  .cols { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; align-items: start; }
  .big { font: 650 1.6rem var(--font-numbers); margin-left: auto; }
  .kv { display: flex; flex-wrap: wrap; gap: 6px 14px; color: var(--t3); font-size: 0.84rem; } .kv b { color: var(--t1); margin-left: 5px; } .kv .wn { color: var(--wait); }
  .wl { border-color: color-mix(in srgb, var(--c) 35%, transparent); color: var(--t1); } .wl.wait { --c: var(--wait); } .wl.fault { --c: var(--fault); } .wl > :global(svg) { color: var(--c); }
  @media (max-width: 1000px) { .cols { grid-template-columns: minmax(0, 1fr); } }
</style>
