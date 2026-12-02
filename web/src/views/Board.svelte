<!--
  Board.svelte
  Shows: The leaderboard: big title with a state chip and "students · interval · evals · ends", a thin progress line that fills until the next eval, the round countdown, a compact legend with Oldest / Newest, ONE header row of eval numbers above the cards, and ranked rows whose card strips scroll together (mouse wheel, Shift+wheel, drag, arrow keys). Grey "not ranked yet" divider, Final and Chart tabs. Rows glide to new ranks.
  API data: api.board(slug): shown at once from the cache when we have it, refreshed in the background; live updates via api.onBoard(); the chart tab also uses api.commits(slug).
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
  import { newGroup, scrollAll, scrollToEdge, syncScroll } from '../lib/scrollsync';
  import { clock } from '../lib/clock.svelte';
  import { clock as fmtClock, dayTime } from '../lib/format';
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
  /** First paint draws only the newest cards of every row; the older ones follow right after (about 40 columns). */
  let colLimit = $state(8);

  $effect(() => { if (tab === 'chart' && !Chart) import('./BoardChart.svelte').then((m) => (Chart = m.default)); });
  $effect(() => { setSlug(slug); });
  onMount(() => {
    void store.start();
    const id = setTimeout(() => (colLimit = 40), 60);
    return () => clearTimeout(id);
  });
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
  /** The eval numbers of the one header row (newest first, same order as every row of cards). */
  const cols = $derived([...(b?.columns ?? [])].sort((x, y) => y.number - x.number).slice(0, colLimit));
  const stateTone = $derived(ch?.state === 'open' ? 'ok' : ch?.state === 'paused' ? 'wait' : 'grey');
  const upd = $derived(fmtClock(store.lastAt));
  /** The thin line under the top bar: fills until the next eval starts. */
  const untilNext = $derived.by(() => {
    if (!ch?.next_eval_at || !ch.interval_min) return 0;
    const left = Math.max(0, (Date.parse(ch.next_eval_at) - (clock.now + store.skew)) / 1000);
    return Math.min(1, Math.max(0, 1 - left / (ch.interval_min * 60)));
  });
  const ends = $derived.by(() => {
    if (!ch?.end_at) return '';
    const d = new Date(ch.end_at);
    const soon = d.getTime() - Date.now() < 6 * 86_400_000 && d.getTime() > Date.now() - 86_400_000;
    return soon ? d.toLocaleString([], { weekday: 'short', hour: '2-digit', minute: '2-digit', hour12: false }) : dayTime(ch.end_at);
  });
  const who = $derived(ch?.mode === 'group' ? t('board.groups_n', { n: b?.rows.length ?? 0 }) : t('board.entrants', { n: b?.rows.length ?? 0 }));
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

  /** Arrow keys scroll the cards while the board has focus (not while a tab or a field has it). */
  function onKey(e: KeyboardEvent) {
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    if ((e.target as HTMLElement).closest('[role=tab], input, textarea, select')) return;
    if (e.key === 'ArrowRight') scrollAll(group, 1);
    else if (e.key === 'ArrowLeft') scrollAll(group, -1);
    else if (e.key === 'End') scrollToEdge(group, 'end');
    else if (e.key === 'Home') scrollToEdge(group, 'start');
    else return;
    e.preventDefault();
  }
</script>

{#if tab === 'board' && ch}<div class="pline" role="progressbar" aria-label={t('board.progress_aria')} aria-valuemin="0" aria-valuemax="100" aria-valuenow={Math.round(untilNext * 100)}><i style:transform="scaleX({untilNext})"></i></div>{/if}
<div class="page board">
  <div class="sr-only" aria-live="polite" role="status">{liveText}</div>
  <div class="titlebar">
    <div class="tb-main">
      <h1 class="ellipsis">{ch?.title ?? ''}{#if !ch}<Skeleton w="300px" h="1.08em" />{/if}</h1>
      <div class="sub">
        {#if ch}
          <span class="chip {stateTone}"><span class="sdot"></span>{t(`state.${ch.state}`)}</span>
          <span>{who}</span><i>·</i><span>{t('board.every', { n: ch.interval_min })}</span><i>·</i><span>{t('board.evals_n', { n: ch.evals_total })}</span>{#if ends}<i>·</i><span>{t('board.ends', { when: ends })}</span>{/if}
        {:else}<Skeleton w="260px" h="0.9rem" />{/if}
      </div>
    </div>
    <span class="spacer"></span>
    <div class="seg" role="tablist">
      {#if finalShown}<button role="tab" aria-selected={tab === 'final'} onclick={() => setQuery('view', 'final')}><Icon name="flag" size={15} />{t('board.tab.final')}</button>{/if}
      <button role="tab" aria-selected={tab === 'board'} onclick={() => setQuery('view', 'board')}><Icon name="trophy" size={15} />{t('board.tab.board')}</button>
      <button role="tab" aria-selected={tab === 'chart'} onclick={() => setQuery('view', 'chart')}><Icon name="chart-line" size={15} />{t('board.tab.chart')}</button>
    </div>
    {#if ch}
      <span class="upd num" data-tip={t('board.updated')}><span class="faint">{t('board.updated')}</span> {upd}
        <button class="icon-btn sm" onclick={refresh} aria-label={t('board.refresh')} data-tip={t('board.refresh')}><span class:spin={spinning} class="ri"><Icon name="refresh-cw" size={15} /></span></button></span>
      {#if ch.next_eval_at}<Countdown nextAt={ch.next_eval_at} intervalMin={ch.interval_min} skew={store.skew} size={76} running={ch.current_eval?.state === 'running'} />{/if}
    {/if}
  </div>

  {#if tab === 'board'}<BoardLegend bind:open={legendOpen} labels={ch?.pillar_labels} onoldest={() => scrollToEdge(group, 'end')} onnewest={() => scrollToEdge(group, 'start')} />{/if}

  {#if b?.final?.hidden}<div class="final-note"><Icon name="lock" size={14} />{t('board.final.hidden')}</div>{/if}
  <!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions -->
  <section class="panel glass" aria-busy={!b} aria-label={t('board.region_aria')} tabindex={tab === 'board' ? 0 : undefined} onkeydown={onKey}>
    {#if tab === 'final' && b?.final}
      <BoardFinal final={b.final} rows={b.rows} me={b.me} {slug} teacher={session.me?.role === 'teacher'} staff={session.me?.role === 'teacher' || session.me?.role === 'validator'}
        review={session.me?.role === 'teacher' && ch?.state === 'final_review'} onchange={() => store.refresh()} />
    {:else if tab === 'board'}
      <div class="colhead">
        <span class="h-rank">#</span><span class="h-who">{t('board.entrant')}</span>
        <span class="h-score" data-tip={t('board.score_tip')}>{t('board.score')}</span>
        <div class="h-evals noscrollbar" use:syncScroll={group} aria-hidden="true">
          {#each cols as c (c.number)}
            <span class="h-eval num" class:live={c.state === 'running' || c.state === 'queued'} data-tip={`${fmtClock(c.started_at)} · ${t('board.n_images', { n: c.n_images })}`}>{t('board.eval_n', { n: c.number })}</span>
          {/each}
        </div>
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
                <BoardRow row={it.row!} columns={b.columns} labels={ch!.pillar_labels} minEvals={ch!.min_evals} me={it.row!.entrant.id === b.me} {group} fresh={store.fresh} tie={it.tie} limit={colLimit} {slug} />
              {/if}
            </div>
          {/each}
          {#if !b.rows.length}<div class="empty"><h3>{t('board.empty_title')}</h3><p>{t('board.empty_body')}</p></div>{/if}
        {/if}
      </div>
    {:else if Chart && b}
      <Chart {b} />
    {:else}
      <div class="chart-sk"><Skeleton w="100%" h="420px" r="12px" /></div>
    {/if}
  </section>
  {#if tab === 'board'}<div class="foot faint">{t('board.hint')} · {t('board.footer', { n: nRanked })}</div>{/if}
</div>

<style>
  .final-note { display: flex; align-items: center; gap: .5rem; padding: .55rem .8rem;
    border: 1px dashed var(--border); border-radius: var(--radius-sm, 8px); color: var(--t2); font-size: .9em; }
  .pline { position: sticky; top: var(--header-h); z-index: 40; height: 3px; background: color-mix(in srgb, var(--t1) 7%, transparent); margin-bottom: -3px; }
  .pline i { display: block; height: 100%; transform-origin: left; background: linear-gradient(90deg, var(--accent-3), var(--accent-5)); transition: transform 1s linear; }
  .board { gap: 16px; --c-rank: 34px; --c-who: 250px; --c-score: 110px; --cw: 156px; --card-gap: 8px; }
  .titlebar { display: flex; align-items: center; gap: 14px 18px; flex-wrap: wrap; padding-top: 6px; }
  .tb-main { min-width: 0; }
  h1 { font-size: clamp(1.7rem, 3.4vw, 2.6rem); font-weight: 800; letter-spacing: -0.02em; line-height: 1.08; margin: 0; min-height: 1.08em; }
  .sub { display: flex; align-items: center; gap: 4px 10px; margin-top: 8px; flex-wrap: wrap; font-size: 0.86rem; color: var(--t2); min-height: 24px; }   /* same height with or without data: nothing jumps */
  .sub i { font-style: normal; opacity: 0.5; }
  .sub .chip { height: 24px; font-weight: 650; }
  .sdot { width: 7px; height: 7px; border-radius: 50%; background: currentColor; }
  .upd { display: inline-flex; align-items: center; gap: 6px; font-size: 0.8rem; padding: 0 4px 0 12px; border-radius: var(--radius-pill); border: 1px solid var(--border); color: var(--t2); height: 32px; }
  .ri { display: inline-flex; } .spin { animation: rot 600ms var(--ease); } @keyframes rot { to { transform: rotate(360deg); } }
  .icon-btn.sm { width: 26px; height: 26px; }
  .panel { overflow: clip; padding: 0; border-radius: 16px; outline-offset: 2px; }
  .panel:focus-visible { outline: 2px solid var(--accent-3); }
  .colhead { display: grid; grid-template-columns: var(--c-rank) var(--c-who) var(--c-score) minmax(0, 1fr); column-gap: 8px; padding: 10px 16px 6px; font-size: 0.7rem; font-weight: 650; letter-spacing: 0.1em; text-transform: uppercase; color: var(--t3); align-items: center; }
  .h-score { cursor: help; }
  .h-evals { display: flex; gap: var(--card-gap); overflow-x: auto; padding: 0 2px; min-width: 0; cursor: grab; user-select: none; -webkit-user-select: none; }
  .h-eval { flex: none; width: var(--cw); text-align: center; letter-spacing: 0; text-transform: none; font-size: 0.74rem; }
  .h-eval.live { color: var(--accent-5); }
  .slot { display: block; }
  .divider { display: flex; align-items: center; gap: 14px; padding: 10px 16px; color: var(--t3); font-size: 0.72rem; font-weight: 650; letter-spacing: 0.12em; text-transform: uppercase; border-top: 1px solid var(--border); }
  .divider::before, .divider::after { content: ''; flex: 1; height: 1px; background: repeating-linear-gradient(90deg, var(--border-strong) 0 6px, transparent 6px 11px); }
  .skrow { display: grid; grid-template-columns: 40px 240px 100px 1fr; gap: 16px; align-items: center; padding: 12px 14px; border-top: 1px solid var(--border); }
  .foot { font-size: 0.78rem; }
  .chart-sk { padding: 16px; }
  @media (max-width: 1100px) and (min-width: 721px) { .board { --c-who: 210px; --c-score: 100px; } .colhead { padding-inline: 12px; } }
  @media (max-width: 720px) {
    .colhead { display: none; } .board { --cw: 138px; }
    .skrow { grid-template-columns: 30px 1fr; } .skrow :global(span:nth-child(n + 3)) { display: none; }
    .panel { margin-inline: calc(var(--gutter) * -1); border-radius: 0; border-inline-width: 0; }
    .titlebar { gap: 10px 12px; } .upd { order: 5; }
  }
</style>
