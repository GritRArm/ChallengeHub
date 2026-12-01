<!--
  Board.svelte
  Shows: The leaderboard (SN44 style): header with updated time, eval counter, countdown ring, state chip and refresh; ranked rows with synced card strips; grey "not ranked yet" divider; Chart tab. Rows glide to new ranks.
  API data: api.board(slug) once, then live updates via api.onBoard(); the chart tab also uses api.commits(slug).
-->
<script lang="ts">
  import { onMount, onDestroy } from 'svelte';
  import { flip } from 'svelte/animate';
  import Icon from '../lib/components/Icon.svelte';
  import Countdown from '../lib/components/Countdown.svelte';
  import Skeleton from '../lib/components/Skeleton.svelte';
  import BoardRow from './BoardRow.svelte';
  import { BoardStore } from '../lib/boardstore.svelte';
  import { t } from '../lib/i18n.svelte';
  import { router, setQuery } from '../lib/router.svelte';
  import { newGroup, scrollAll } from '../lib/scrollsync';
  import { clock } from '../lib/clock.svelte';
  import { clock as fmtClock } from '../lib/format';
  import { dur } from '../lib/prefs.svelte';
  import { spring } from '../lib/motion';
  import type { BoardRow as Row } from '../lib/api/types';
  import { session, setSlug } from '../lib/session.svelte';
  import BoardLegend from './BoardLegend.svelte';
  import BoardFinal from './BoardFinal.svelte';

  let { slug }: { slug: string } = $props();
  // svelte-ignore state_referenced_locally
  const store = new BoardStore(slug);
  const group = newGroup();
  let Chart = $state<typeof import('./BoardChart.svelte').default | null>(null);
  let spinning = $state(false);
  let legendOpen = $state(false);

  $effect(() => { if (tab === 'chart' && !Chart) import('./BoardChart.svelte').then((m) => (Chart = m.default)); });
  $effect(() => { setSlug(slug); });
  onMount(() => { void store.start(); });
  onDestroy(() => store.stop());

  const b = $derived(store.board);
  const ch = $derived(b?.challenge);
  const finalShown = $derived(!!b?.final && !b.final.hidden && !!b.final.rows?.length);
  const tab = $derived.by(() => {
    const v = router.route.query.get('view');
    if (v === 'chart') return 'chart';
    if (v === 'final' && finalShown) return 'final';
    if (v === 'board') return 'board';
    return finalShown && (ch?.state === 'finalized' || ch?.state === 'archived') ? 'final' : 'board';
  });
  const items = $derived.by(() => {
    if (!b) return [] as { k: string; row?: Row; tie?: boolean }[];
    const out: { k: string; row?: Row; tie?: boolean }[] = [];
    b.rows.forEach((row, i) => {
      if (b.unranked_from != null && i === b.unranked_from - 1) out.push({ k: 'divider' });
      const prev = b.rows[i - 1], next = b.rows[i + 1];
      const same = (a?: Row) => a?.official != null && row.official != null && a.official === row.official;
      out.push({ k: `e${row.entrant.id}`, row, tie: same(prev) || same(next) });
    });
    return out;
  });
  const progress = $derived(ch?.current_eval ? ch.current_eval.done / Math.max(1, ch.current_eval.total) : 0);
  const stateTone = $derived(ch?.state === 'open' ? 'ok' : ch?.state === 'paused' ? 'wait' : 'grey');
  const upd = $derived(fmtClock(store.lastAt));
  // O-53: screen readers hear the board change after each eval (the visual list updates silently)
  const liveText = $derived.by(() => {
    if (!b || !ch) return '';
    const mine = b.rows.find((r) => r.mine);
    const lead = b.rows.find((r) => r.rank === 1);
    return mine ? t('board.live_mine', { n: ch.evals_total, rank: mine.rank ?? '–' })
      : t('board.live', { n: ch.evals_total, name: lead?.entrant.name ?? '–' });
  });
  void clock;
  async function refresh() { spinning = true; await store.refresh(); setTimeout(() => (spinning = false), 500); }
  const nRanked = $derived(b?.rows.filter((r) => r.rank != null).length ?? 0);
</script>

<div class="page board">
  <div class="sr-only" aria-live="polite" role="status">{liveText}</div>
  <div class="page-head">
    <div class="col" style="gap:2px;min-width:0">
      <h1 class="ellipsis">{ch?.title ?? ''}{#if !ch}<Skeleton w="240px" h="1.5rem" />{/if}</h1>
      {#if ch}<span class="sub">{t(`mode.${ch.mode}`)} · {t('board.entrants', { n: b!.rows.length })} · {t('board.every', { n: ch.interval_min })}</span>{:else}<Skeleton w="200px" h="0.9rem" />{/if}
    </div>
    <span class="spacer"></span>
    <div class="seg" role="tablist">
      {#if finalShown}<button role="tab" aria-selected={tab === 'final'} onclick={() => setQuery('view', 'final')}><Icon name="flag" size={15} />{t('board.tab.final')}</button>{/if}
      <button role="tab" aria-selected={tab === 'board'} onclick={() => setQuery('view', 'board')}><Icon name="trophy" size={15} />{t('board.tab.board')}</button>
      <button role="tab" aria-selected={tab === 'chart'} onclick={() => setQuery('view', 'chart')}><Icon name="chart-line" size={15} />{t('board.tab.chart')}</button>
    </div>
  </div>

  <section class="panel glass" aria-busy={!b}>
    <div class="top">
      <div class="meta">
        <span class="mi num"><span class="faint">{t('board.updated')}</span> {upd}</span>
        {#if ch}
          <span class="mi evc" data-tip={t('board.eval_progress', { n: ch.current_eval?.number ?? 0, done: ch.current_eval?.done ?? 0, total: ch.current_eval?.total ?? 0 })}>
            <span class="num">{t('board.eval')} #{ch.evals_total}</span>
            <span class="bar" aria-hidden="true"><i style:transform="scaleX({progress})"></i></span>
          </span>
        {/if}
      </div>
      <span class="spacer"></span>
      {#if ch}
        {#if ch.next_eval_at}<Countdown nextAt={ch.next_eval_at} intervalMin={ch.interval_min} skew={store.skew} running={ch.current_eval?.state === 'running'} />{/if}
        <span class="chip {stateTone}"><span class="sdot"></span>{t(`state.${ch.state}`)}</span>
      {/if}
      <button class="icon-btn" onclick={refresh} aria-label={t('board.refresh')} data-tip={t('board.refresh')}><span class:spin={spinning} class="ri"><Icon name="refresh-cw" size={17} /></span></button>
    </div>

    <BoardLegend bind:open={legendOpen} />

    {#if b?.final?.hidden}<div class="final-note"><Icon name="lock" size={14} />{t('board.final.hidden')}</div>{/if}
    {#if tab === 'final' && b?.final}
      <BoardFinal final={b.final} rows={b.rows} me={b.me} {slug} staff={session.me?.role === 'teacher' || session.me?.role === 'validator'}
        review={session.me?.role === 'teacher' && ch?.state === 'final_review'} onchange={() => store.refresh()} />
    {:else if tab === 'board'}
      <div class="colhead">
        <span class="h-rank">#</span><span class="h-who">{t('board.entrant')}</span>
        <span class="h-score" data-tip={t('board.score_tip')}>{t('board.score')}</span>
        <span class="h-evals">
          <span>{t('board.evals_newest')}</span>
          <span class="nav">
            <button class="icon-btn sm" onclick={() => scrollAll(group, -1)} aria-label={t('board.scroll_newer')}><Icon name="chevron-left" size={16} /></button>
            <button class="icon-btn sm" onclick={() => scrollAll(group, 1)} aria-label={t('board.scroll_older')}><Icon name="chevron-right" size={16} /></button>
          </span>
        </span>
      </div>
      <div class="rows">
        {#if !b}
          {#each Array(8) as _, i (i)}<div class="skrow"><Skeleton w="30px" h="20px" /><Skeleton w="220px" h="38px" r="10px" /><Skeleton w="90px" h="20px" /><Skeleton w="100%" h="64px" r="10px" /></div>{/each}
        {:else}
          {#each items as it (it.k)}
            <div class="slot" animate:flip={{ duration: dur(560), easing: spring }}>
              {#if it.k === 'divider'}
                <div class="divider"><span>{t('board.not_ranked', { n: ch!.min_evals })}</span></div>
              {:else}
                <BoardRow row={it.row!} columns={b.columns} labels={ch!.pillar_labels} minEvals={ch!.min_evals} me={it.row!.entrant.id === b.me} {group} fresh={store.fresh} tie={it.tie} {slug} />
              {/if}
            </div>
          {/each}
          {#if !b.rows.length}<div class="empty"><h3>{t('board.empty_title')}</h3><p>{t('board.empty_body')}</p></div>{/if}
        {/if}
      </div>
      <div class="foot faint">{t('board.footer', { n: nRanked })}</div>
    {:else if Chart && b}
      <Chart {b} />
    {:else}
      <div class="chart-sk"><Skeleton w="100%" h="420px" r="12px" /></div>
    {/if}
  </section>
</div>

<style>
  .final-note { display: flex; align-items: center; gap: .5rem; margin: .25rem 1rem .75rem; padding: .55rem .8rem;
    border: 1px dashed var(--border); border-radius: var(--r-s, 8px); color: var(--t2); font-size: .9em; }
  .board { gap: 14px; }
  .panel { overflow: clip; padding: 0; }
  .top { display: flex; align-items: center; gap: 14px; padding: 12px 16px; flex-wrap: wrap; }
  .meta { display: flex; align-items: center; gap: 16px; flex-wrap: wrap; }
  .mi { font-size: 0.9rem; display: inline-flex; align-items: center; gap: 8px; }
  .evc { padding: 5px 10px; border-radius: var(--radius-pill); background: var(--s1); border: 1px solid var(--border); }
  .bar { width: 44px; height: 5px; border-radius: 3px; background: var(--s3); overflow: hidden; position: relative; }
  .bar i { position: absolute; inset: 0; background: var(--accent-3); transform-origin: left; transition: transform var(--d3) var(--ease); border-radius: 3px; }
  .sdot { width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
  .ri { display: inline-flex; } .spin { animation: rot 600ms var(--ease); } @keyframes rot { to { transform: rotate(360deg); } }
  .colhead { display: grid; grid-template-columns: 36px minmax(230px, 272px) 118px minmax(0, 1fr); column-gap: 12px; padding: 8px 14px 8px 8px; font-size: 0.7rem; font-weight: 650; letter-spacing: 0.08em; text-transform: uppercase; color: var(--t3); border-top: 1px solid var(--border); align-items: center; background: var(--s1); }
  .h-rank { text-align: center; } .h-score { text-align: right; cursor: help; } .h-evals { display: flex; align-items: center; justify-content: space-between; min-width: 0; }
  .nav { display: inline-flex; } .icon-btn.sm { width: 28px; height: 28px; }
  .slot { display: block; }
  .divider { display: flex; align-items: center; gap: 14px; padding: 14px 16px 10px; color: var(--grey); font-size: 0.78rem; font-weight: 650; letter-spacing: 0.06em; text-transform: uppercase; border-top: 1px solid var(--border); background: linear-gradient(180deg, var(--grey-bg), transparent); }
  .divider::before, .divider::after { content: ''; flex: 1; height: 1px; background: repeating-linear-gradient(90deg, var(--grey) 0 6px, transparent 6px 11px); opacity: 0.6; }
  .skrow { display: grid; grid-template-columns: 40px 240px 100px 1fr; gap: 16px; align-items: center; padding: 12px 14px; border-top: 1px solid var(--border); }
  .foot { padding: 10px 16px 12px; font-size: 0.78rem; border-top: 1px solid var(--border); }
  .chart-sk { padding: 16px; }
  @media (max-width: 1100px) and (min-width: 721px) { .colhead { grid-template-columns: 34px minmax(210px, 250px) 112px minmax(0, 1fr); column-gap: 10px; } }
  @media (max-width: 720px) {
    .colhead { display: none; } .top { padding: 12px var(--gutter); gap: 10px; }
    .skrow { grid-template-columns: 30px 1fr; } .skrow :global(span:nth-child(n + 3)) { display: none; }
    .panel { margin-inline: calc(var(--gutter) * -1); border-radius: 0; border-inline-width: 0; }
  }
</style>
