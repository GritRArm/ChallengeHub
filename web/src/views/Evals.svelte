<!--
  Evals.svelte
  Shows: My evals: summary tiles, the final eval (locked until Finalize, then a link to its detail), score chart (raw, after,
  window mean, commit lines) and a filterable table that opens the eval detail.
  API data: api.myEvals(slug) and api.commits(slug).
-->
<script lang="ts">
  import Icon from '../lib/components/Icon.svelte';
  import CopyBtn from '../lib/components/CopyBtn.svelte';
  import Num from '../lib/components/Num.svelte';
  import Skeleton from '../lib/components/Skeleton.svelte';
  import { api } from '../lib/api';
  import { real } from '../lib/api/client';
  import type { MyEvals } from '../lib/api/types';
  import { t } from '../lib/i18n.svelte';
  import { link, navigate } from '../lib/router.svelte';
  import { dayTime, f1, f2 } from '../lib/format';
  import { ui } from '../lib/session.svelte';

  let { slug }: { slug: string } = $props();
  let data = $state<MyEvals | null>(null);
  let commits = $state<number[]>([]);
  let Chart = $state<typeof import('../lib/components/LineChart.svelte').default | null>(null);
  let filter = $state<'all' | 'counted' | 'failed' | 'top'>('all');
  let q = $state('');
  let loadErr = $state('');
  let notes = $state<{ id: number; author: string; body: string; created_at: string }[]>([]);

  $effect(() => {
    api.myEvals(slug).then((d) => (data = d)).catch((e) => {
      loadErr = (e as Error).message;               // show the reason and an empty table, never an endless skeleton
      data = { entrant: { id: 0, name: '', repo: '' }, rows: [], final: null, window: { official: null, provisional: null, counted: 0, min: 0, rank: null, of: 0 } };
    });
    import('../lib/components/LineChart.svelte').then((m) => (Chart = m.default));
  });
  // mentor notes exist only for an entrant: no entry (staff, not joined) → no request
  $effect(() => { if (!api.mock && data?.entrant.id) real.comments(slug).then((r) => (notes = r.comments)).catch(() => {}); });
  $effect(() => { if (data?.entrant.id) api.commits(slug).then((c) => (commits = c[data!.entrant.id] ?? [])).catch(() => {}); });

  const rows = $derived((data?.rows ?? []).filter((r) => {
    if (filter === 'counted' && r.outcome !== 'ok') return false;
    if (filter === 'failed' && r.outcome !== 'own_fail') return false;
    if (filter === 'top' && !r.top) return false;
    return !q || String(r.number).includes(q.replace('#', '')) || r.sha7.includes(q);
  }));
  const asc = $derived([...(data?.rows ?? [])].reverse());
  const xs = $derived(asc.map((r) => r.number));
  const lines = $derived.by(() => {
    const win: (number | null)[] = [];
    asc.forEach((_, i) => {
      const w = asc.slice(Math.max(0, i - 29), i + 1).filter((r) => r.outcome === 'ok' || r.outcome === 'own_fail');
      win.push(w.length ? w.reduce((s, r) => s + (r.after ?? 0), 0) / w.length : null);
    });
    return [
      { id: 'raw', label: t('evals.raw'), color: 'var(--t3)', width: 1.3, dash: [3, 3], data: asc.map((r) => (r.outcome === 'ok' ? r.raw : null)) },
      { id: 'after', label: t('evals.after'), color: 'var(--accent-3)', width: 2.4, data: asc.map((r) => (r.outcome === 'ok' || r.outcome === 'own_fail' ? r.after : null)) },
      { id: 'win', label: t('evals.window_mean'), color: 'var(--top)', width: 1.8, data: win },
    ];
  });
  const tone = (o: string) => ({ ok: 'ok', own_fail: 'fault', grey: 'grey', running: 'accent', queued: 'wait' } as Record<string, string>)[o] ?? 'grey';
  const latCls = (l: string) => ({ pass: 'pass', '1': 'l1', '2': 'l2', '3': 'l3', bad_output: 'bad', not_measured: 'nm' } as Record<string, string>)[l];
</script>

<div class="page">
  <div class="page-head">
    <div class="col" style="gap:2px"><h1>{t('evals.title')}</h1>{#if data}<span class="sub">{data.entrant.repo}</span>{/if}</div>
  </div>

  {#if loadErr}<p class="banner fault" role="alert"><Icon name="circle-x" size={16} />{loadErr}</p>{/if}

  <div class="kpis">
    {#if data}
      <div class="kpi glass"><span class="k-label">{t('evals.rank')}</span><span class="k-num">{data.window.rank ? '#' + data.window.rank : '–'}<small> / {data.window.of}</small></span><span class="k-sub">{t('evals.ranked')}</span></div>
      <div class="kpi glass"><span class="k-label">{t('board.score')}</span><span class="k-num"><Num value={data.window.official} /></span><span class="k-sub">{t('evals.provisional')} <Num value={data.window.provisional} /></span></div>
      <div class="kpi glass"><span class="k-label">{t('evals.counted')}</span><span class="k-num">{data.window.counted}<small> / {data.window.min}</small></span><span class="k-sub">{t('evals.window_k')}</span></div>
      <div class="kpi glass"><span class="k-label">{t('evals.last')}</span><span class="k-num"><Num value={data.rows[0]?.after} /></span><span class="k-sub">{#if data.rows[0]}#{data.rows[0].number} · {dayTime(data.rows[0].at)}{:else}–{/if}</span></div>
    {:else}
      {#each Array(4) as _, i (i)}<div class="kpi glass"><Skeleton w="50%" h="0.8rem" /><Skeleton w="60%" h="1.7rem" /><Skeleton w="40%" h="0.8rem" /></div>{/each}
    {/if}
  </div>

  {#if data && data.left != null && data.window.official == null && data.window.counted < data.window.min && data.entrant.id}
    {@const need = data.window.min - data.window.counted}
    <p class="banner {data.left >= need ? 'info' : 'warn'}" role="status"><Icon name={data.left >= need ? 'info' : 'triangle-exclamation-point'} size={16} />
      {data.left >= need ? t('evals.left_ok', { left: data.left, need }) : t('evals.left_short', { left: data.left, need })}</p>
  {/if}

  {#if data?.final}
    {@const f = data.final}
    {#if f.hidden}
      <div class="final glass" role="status"><span class="fi"><Icon name="lock" size={18} /></span>
        <span class="ft"><b>{t('evals.final_title')}</b><span class="faint">{t('evals.final_hidden')}</span></span>
        {#if f.reason}<span class="spacer"></span><span class="chip fault">{f.reason}</span>{/if}</div>
    {:else}
      <a class="final glass go" href="/c/{slug}/evals/final/{f.number}" use:link><span class="fi"><Icon name="flag" size={18} /></span>
        <span class="ft"><b>{t('evals.final_title')}</b><span class="faint">{t('evals.final_open')}</span></span>
        <span class="spacer"></span><span class="num fs">{f2(f.raw)} → <b><Num value={f.after} /></b></span><Icon name="chevron-right" size={16} /></a>
    {/if}
  {/if}

  {#if notes.length}
    <section class="glass notes"><h2><Icon name="message-square" size={16} />{t('evals.notes')}</h2>
      {#each notes as n (n.id)}<div class="note"><b>{n.author}</b><span class="faint">{dayTime(n.created_at)}</span><p>{n.body}</p></div>{/each}</section>
  {/if}

  <section class="glass chart">
    <div class="ch-h"><h2>{t('evals.chart')}</h2>
      <span class="lg"><i class="l" style:--c="var(--accent-3)"></i>{t('evals.after')}</span><span class="lg"><i class="l dash" style:--c="var(--t3)"></i>{t('evals.raw')}</span><span class="lg"><i class="l" style:--c="var(--top)"></i>{t('evals.window_mean')}</span><span class="lg"><i class="l dot" style:--c="var(--t3)"></i>{t('chart.commit')}</span>
    </div>
    {#if Chart && data}<Chart x={xs} {lines} {commits} height={ui.phone ? 240 : 300} />{:else}<Skeleton w="100%" h={ui.phone ? '240px' : '300px'} r="12px" />{/if}
  </section>

  <section class="glass tbl">
    <div class="tools">
      <div class="seg" role="group" aria-label={t('common.filter')}>
        {#each ['all', 'counted', 'failed', 'top'] as f (f)}<button aria-pressed={filter === f} onclick={() => (filter = f as typeof filter)}>{t(`evals.f_${f}`)}</button>{/each}
      </div>
      <span class="spacer"></span>
      <label class="search"><Icon name="search" size={15} /><input type="search" bind:value={q} placeholder={t('evals.search')} aria-label={t('evals.search')} /></label>
    </div>
    <div class="head" role="row"><span>#</span><span>{t('evals.col_time')}</span><span>{t('evals.col_commit')}</span><span class="r">{t('evals.col_score')}</span><span class="r">{t('evals.col_map')}</span><span class="r">{t('evals.col_fp')}</span><span class="r">{t('eval.p95')}</span><span>{t('evals.col_status')}</span></div>
    {#if !data}
      {#each Array(6) as _, i (i)}<div class="tr"><Skeleton w="100%" h="1.1rem" /></div>{/each}
    {:else}
      {#each rows as r (r.number)}
        <a class="tr" href="/c/{slug}/evals/{r.number}" use:link onclick={(e) => { if (!(e.target as HTMLElement).closest('.copy')) return; e.preventDefault(); e.stopImmediatePropagation(); }}>
          <span class="num n">#{r.number}{#if r.top}<span class="tp" data-tip={t('board.legend.top')}><Icon name="trophy" size={13} /></span>{/if}</span>
          <span class="faint tm">{dayTime(r.at)}</span>
          <span class="cm"><code>{r.sha7}</code><CopyBtn text={r.sha7} label={t('board.copy_commit')} /></span>
          <span class="num r sc">{#if r.outcome === 'ok' || r.outcome === 'own_fail'}<span class="faint">{f2(r.raw)} →</span> <b>{f2(r.after)}</b>{:else}–{/if}</span>
          <span class="num r m1">{f1(r.map)}</span><span class="num r m1">{f1(r.fp)}</span>
          <span class="num r m1">{r.p95_ms ?? '–'}{#if r.p95_ms}<small>{t('unit.ms')}</small>{/if} <span class="ldot {latCls(r.latency)}"></span></span>
          <span class="st"><span class="chip {tone(r.outcome)}">{t(`outcome.${r.outcome}`)}</span>{#if r.reason}<span class="info" data-tip={r.reason}><Icon name="info" size={14} /></span>{/if}</span>
        </a>
      {:else}
        <div class="empty"><h3>{t('evals.empty_title')}</h3><p>{t('evals.empty_body')}</p></div>
      {/each}
    {/if}
  </section>
</div>

<style>
  .banner { display: flex; gap: 8px; align-items: center; padding: 10px 12px; border-radius: var(--radius-md); }
  .banner.info { background: var(--s2); border: 1px solid var(--border); }
  .banner.warn { background: var(--wait-bg); color: var(--wait); border: 1px solid color-mix(in srgb, var(--wait) 40%, transparent); }
  .banner.fault { background: var(--fault-bg); color: var(--fault); border: 1px solid color-mix(in srgb, var(--fault) 40%, transparent); }
  .final { display: flex; align-items: center; gap: 12px; padding: 14px 16px; border-radius: var(--radius-md); flex-wrap: wrap; color: inherit; text-decoration: none; }
  .final.go:hover { border-color: var(--accent-3); } .final .fi { color: var(--top); display: inline-flex; }
  .final .ft { display: flex; flex-direction: column; gap: 2px; min-width: 0; } .final .fs { font-size: 1.05rem; }
  .notes { padding: 14px 18px; display: flex; flex-direction: column; gap: 10px; } .notes h2 { display: flex; gap: 8px; align-items: center; } .note { display: grid; grid-template-columns: auto 1fr; gap: 2px 10px; padding: 10px 12px; border-radius: var(--radius-md); background: var(--s1); border: 1px solid var(--border); border-left: 3px solid var(--accent-3); } .note p { grid-column: 1 / -1; line-height: 1.45; overflow-wrap: anywhere; }
  .k-num small { font-size: 0.95rem; color: var(--t3); font-weight: 500; }
  .chart { padding: 14px 16px 10px; } .ch-h { display: flex; align-items: center; gap: 16px; margin-bottom: 8px; flex-wrap: wrap; } .ch-h h2 { margin-right: auto; }
  .lg { display: inline-flex; align-items: center; gap: 7px; font-size: 0.8rem; color: var(--t2); } .l { width: 20px; border-top: 2.5px solid var(--c); display: inline-block; } .l.dash { border-top-style: dashed; } .l.dot { border-top-style: dotted; }
  .tbl { overflow: clip; padding: 0; } .tools { display: flex; gap: 10px; padding: 12px 14px; align-items: center; flex-wrap: wrap; }
  .search { display: flex; align-items: center; gap: 8px; padding: 0 10px; height: 34px; border-radius: var(--radius-md); background: var(--s1); border: var(--border-w) solid var(--border-strong); color: var(--t3); min-width: 0; }
  .search:focus-within { border-color: var(--accent-3); } .search input { border: 0; background: transparent; outline: none; width: 180px; color: var(--t1); min-width: 0; }
  .head, .tr { display: grid; grid-template-columns: 70px 130px 130px minmax(150px, 1.2fr) 70px 70px 110px 130px; gap: 12px; padding: 0 16px; align-items: center; }
  .head span:nth-child(n + 5):nth-child(-n + 7) { text-transform: none; }
  .head { height: 34px; font-size: 0.7rem; font-weight: 650; letter-spacing: 0.08em; text-transform: uppercase; color: var(--t3); border-top: 1px solid var(--border); background: var(--s1); }
  .tr { min-height: calc(46px * var(--pad-k) + 6px); border-top: 1px solid var(--border); color: var(--t1); font-size: 0.92rem; transition: background var(--d1); } .tr:hover { background: var(--accent-1); text-decoration: none; }
  .r { text-align: right; } .n { font-weight: 650; display: inline-flex; gap: 6px; align-items: center; } .tp { color: var(--top); display: inline-flex; }
  .cm { display: inline-flex; align-items: center; gap: 2px; color: var(--t2); } .sc b { font-size: 1.02rem; } small { color: var(--t3); margin-left: 1px; }
  .st { display: inline-flex; align-items: center; gap: 6px; } .info { color: var(--t3); display: inline-flex; cursor: help; }
  @media (max-width: 860px) {
    .head { display: none; }
    .tr { grid-template-columns: 56px 1fr auto; grid-template-areas: 'n sc st' 'n tm cm'; row-gap: 2px; padding: 10px var(--gutter); }
    .n { grid-area: n; } .sc { grid-area: sc; text-align: left; } .st { grid-area: st; } .tm { grid-area: tm; font-size: 0.8rem; } .cm { grid-area: cm; } .m1 { display: none; }
    .tbl { margin-inline: calc(var(--gutter) * -1); border-radius: 0; border-inline-width: 0; } .tools { padding-inline: var(--gutter); }
  }
</style>
