<!--
  EvalDetail.svelte
  Shows: One eval: score tiles, per-class AP, latency stats, logs (copyable) and the image gallery. Lazy-loaded.
  Live evals: /c/<slug>/evals/<n>; the final eval: /c/<slug>/evals/final/<n>. `?entrant=<id>` opens someone else's
  result (teacher, validator, or classmates when the challenge allows it). A missing or forbidden eval shows a message.
  API data: api.evalDetail(slug, number, kind, entrant).
-->
<script lang="ts">
  import Icon from '../lib/components/Icon.svelte';
  import CopyBtn from '../lib/components/CopyBtn.svelte';
  import Num from '../lib/components/Num.svelte';
  import Skeleton from '../lib/components/Skeleton.svelte';
  import Gallery from './Gallery.svelte';
  import { api } from '../lib/api';
  import type { EvalDetail } from '../lib/api/types';
  import { t } from '../lib/i18n.svelte';
  import { link, navigate } from '../lib/router.svelte';
  import { dayTime, f1, f2 } from '../lib/format';
  import { session } from '../lib/session.svelte';
  import { real } from '../lib/api/client';
  import { toast } from '../lib/toast.svelte';

  let { slug, n, kind = 'live', entrant }: { slug: string; n: number; kind?: 'live' | 'final'; entrant?: number } = $props();
  let d = $state<EvalDetail | null>(null);
  let failed = $state(false);
  let logsOpen = $state(false);
  $effect(() => { d = null; failed = false; api.evalDetail(slug, n, kind, entrant).then((x) => (d = x)).catch(() => (failed = true)); });
  const q = $derived(entrant ? `?entrant=${entrant}` : '');
  const back = $derived(entrant ? `/c/${slug}/board` : `/c/${slug}/evals`);
  // W-14 / A-04: the teacher can delete a live eval (reason + typed short name); it leaves windows, tie-break, streaks
  const teacher = $derived(session.me?.role === 'teacher');
  let delOpen = $state(false);
  let delReason = $state('');
  let delTyped = $state('');
  let delErr = $state('');
  async function delEval() {
    delErr = '';
    try {
      await real.deleteEval(slug, kind, n, delReason.trim(), delTyped.trim());
      toast(t('control.done.delete_eval'));
      navigate(`/c/${slug}/board`);
    } catch (e) { delErr = (e as Error).message; }
  }
  const tone = $derived(d ? ({ ok: 'ok', own_fail: 'fault', grey: 'grey', running: 'accent', queued: 'wait', empty: 'grey' } as Record<string, string>)[d.outcome] : 'grey');
  const latPct = $derived(d ? Math.min(100, (d.latency.p95 / d.latency.limit) * 100) : 0);
  const latCls = $derived(d ? ({ pass: 'pass', '1': 'l1', '2': 'l2', '3': 'l3', bad_output: 'bad', not_measured: 'nm' } as Record<string, string>)[d.latency.verdict] : 'nm');
</script>

<div class="page">
  <div class="page-head">
    <a class="btn sm ghost" href={back} use:link><Icon name="chevron-left" size={16} />{entrant ? t('nav.board') : t('evals.title')}</a>
    <div class="spacer"></div>
    {#if teacher && kind === 'live' && d}<button class="btn sm ghost danger" onclick={() => (delOpen = !delOpen)}><Icon name="trash" size={15} />{t('control.action.delete_eval')}</button>{/if}
    {#if kind === 'live'}
      <button class="icon-btn" disabled={n <= 1} onclick={() => navigate(`/c/${slug}/evals/${n - 1}${q}`)} aria-label={t('common.prev')}><Icon name="chevron-left" /></button>
      <button class="icon-btn" disabled={!!d?.last && n >= d.last} onclick={() => navigate(`/c/${slug}/evals/${n + 1}${q}`)} aria-label={t('common.next')}><Icon name="chevron-right" /></button>
    {/if}
  </div>

  {#if delOpen}
    <div class="glass delbox" role="alertdialog" aria-modal="false" tabindex="-1" aria-label={t('control.action.delete_eval')}>
      <p>{t('eval.delete_text', { n, slug })}</p>
      <input class="input" bind:value={delReason} placeholder={t('control.reason')} aria-label={t('control.reason')} />
      <input class="input mono" bind:value={delTyped} placeholder={slug} aria-label={t('eval.delete_type', { slug })} />
      {#if delErr}<p class="t-fault">{delErr}</p>{/if}
      <div class="row" style="gap:8px;justify-content:flex-end"><button class="btn ghost" onclick={() => (delOpen = false)}>{t('common.cancel')}</button>
        <button class="btn danger" disabled={delReason.trim().length < 3 || delTyped.trim() !== slug} onclick={delEval}><Icon name="trash" size={15} />{t('control.action.delete_eval')}</button></div>
    </div>
  {/if}

  {#if failed}
    <div class="empty glass"><div class="ico"><Icon name="circle-question-mark" size={22} /></div>
      <h3>{t('eval.none_title', { n })}</h3><p>{t('eval.none_body')}</p>
      <a class="btn" href={back} use:link>{entrant ? t('nav.board') : t('evals.title')}</a></div>
  {:else if !d}
    <div class="kpis">{#each Array(5) as _, i (i)}<div class="kpi glass"><Skeleton w="60%" h="0.8rem" /><Skeleton w="50%" h="1.7rem" /></div>{/each}</div>
    <Skeleton w="100%" h="260px" r="16px" />
  {:else}
    <div class="titlerow">
      <h1>{d.kind === 'final' ? t('eval.final_title') : t('eval.title', { n: d.number })}</h1>
      {#if d.entrant}<span class="chip">{d.entrant.name}</span>{/if}
      <span class="chip {tone}">{t(`outcome.${d.outcome}`)}</span>
      <span class="faint">{dayTime(d.at)}</span>
      <span class="faint sha"><code>{d.sha7}</code><CopyBtn text={d.sha7} label={t('board.copy_commit')} /></span>
    </div>
    {#if d.reason}
      <div class="notice {tone}" role="status"><Icon name={d.outcome === 'own_fail' ? 'circle-x' : 'info'} size={18} /><span>{d.reason}</span></div>
    {/if}

    {#if d.hidden}
      <div class="empty glass"><div class="ico"><Icon name="lock" size={22} /></div><h3>{t('eval.hidden_title')}</h3><p>{t('eval.hidden_body')}</p></div>
    {:else}
    <div class="kpis">
      <div class="kpi glass"><span class="k-label">{t('eval.score')}</span><span class="k-num"><Num value={d.after} /></span><span class="k-sub">{t('eval.raw')} {f2(d.raw)}</span></div>
      <div class="kpi glass"><span class="k-label">{t('eval.rank_in_eval')}</span><span class="k-num">{d.rank_in_eval ? '#' + d.rank_in_eval : '–'}</span><span class="k-sub">{t('eval.images', { n: d.n_images })}</span></div>
      {#each Object.entries(d.pillars) as [k, v] (k)}
        <div class="kpi glass"><span class="k-label">{k}</span><span class="k-num"><Num value={v} decimals={1} /></span><span class="k-sub">{t('eval.pillar')}</span></div>
      {/each}
      <div class="kpi glass"><span class="k-label">{t('eval.latency_p95')}</span><span class="k-num">{d.latency.p95}<small> {t('unit.ms')}</small></span><span class="k-sub">{t('eval.limit')} {d.latency.limit} {t('unit.ms')}</span></div>
    </div>

    <div class="two">
      <section class="card pad">
        <h2>{t('eval.per_class')}</h2>
        <div class="cls">
          {#each d.classes as c (c.name)}
            <div class="cl">
              <span class="nm">{c.name}</span>
              <span class="track"><i style:width="{c.ap}%"></i></span>
              <b class="num">{f1(c.ap)}</b>
              <span class="faint num cnt" data-tip={t('eval.counts_tip')}>{c.tp}/{c.fp}/{c.fn}</span>
            </div>
          {/each}
        </div>
        <p class="faint small">{t('eval.counts_legend')}</p>
      </section>

      <section class="card pad">
        <h2>{t('eval.latency')}</h2>
        <div class="lat">
          <div class="lrow"><span class="ldot {latCls}"></span><b>{t(`latency.${d.latency.verdict}`)}</b>{#if d.latency.streak}<span class="faint">{t('eval.streak', { n: d.latency.streak })}</span>{/if}</div>
          <div class="meter" aria-label={t('eval.meter_aria')}><i style:width="{latPct}%" class:hot={latPct > 85}></i><u style:left="100%"></u></div>
          <div class="stats num">
            <div><span>{t('eval.p50')}</span><b>{d.latency.p50}</b></div><div><span>{t('eval.p95')}</span><b>{d.latency.p95}</b></div><div><span>{t('eval.max')}</span><b>{d.latency.max}</b></div><div><span>{t('eval.limit')}</span><b>{d.latency.limit}</b></div>
          </div>
          <span class="faint small">{t('eval.latency_note', { n: d.latency.measured })}</span>
        </div>
      </section>
    </div>

    {#if d.logs.length}
    <section class="card pad logs">
      <button class="lh" onclick={() => (logsOpen = !logsOpen)} aria-expanded={logsOpen}><Icon name="terminal" size={16} /><h2>{t('eval.logs')}</h2><span class="faint">{t('eval.log_lines', { n: d.logs.length })}</span><span class="spacer"></span><Icon name={logsOpen ? 'chevron-down' : 'chevron-right'} size={16} /></button>
      {#if logsOpen}
        <div class="lbox"><pre class="mono">{d.logs.join('\n')}</pre><span class="cp"><CopyBtn text={d.logs.join('\n')} label={t('eval.copy_logs')} /></span></div>
      {/if}
    </section>
    {/if}

    {#if d.images_shown}
      <Gallery images={d.images} classes={d.classes.map((c) => c.name)} />
    {:else}
      <p class="faint note"><Icon name="lock" size={14} /> {d.kind === 'final' ? t('eval.final_images_hidden') : t('eval.images_hidden')}</p>
    {/if}
    {/if}
  {/if}
</div>

<style>
  .delbox { display: flex; flex-direction: column; gap: 10px; padding: 14px 16px; border-radius: var(--radius-md); border: 1px solid var(--fault); margin-bottom: 12px; }
  .delbox p { margin: 0; } .t-fault { color: var(--fault); }
  .note { display: flex; align-items: center; gap: 8px; margin: 4px 2px; }
  .titlerow { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; } .sha { display: inline-flex; align-items: center; gap: 2px; }
  .notice { display: flex; align-items: center; gap: 10px; padding: 11px 14px; border-radius: var(--radius-md); border: 1px solid var(--c); background: var(--bg); font-size: 0.92rem; }
  .notice.fault { --c: var(--fault); --bg: var(--fault-bg); color: var(--fault); } .notice.grey { --c: var(--grey); --bg: var(--grey-bg); color: var(--grey); } .notice.wait { --c: var(--wait); --bg: var(--wait-bg); color: var(--wait); }
  .kpi .k-label { text-transform: none; letter-spacing: 0.02em; font-size: 0.82rem; }
  .k-num small { font-size: 0.9rem; color: var(--t3); font-weight: 500; }
  .two { display: grid; grid-template-columns: 1.4fr 1fr; gap: 12px; } .card h2 { margin-bottom: 12px; }
  .cls { display: flex; flex-direction: column; gap: 12px; }
  .cl { display: grid; grid-template-columns: 76px 1fr 46px 70px; gap: 10px; align-items: center; }
  .nm { text-transform: capitalize; font-weight: 560; } .cnt { font-size: 0.8rem; text-align: right; cursor: help; }
  .track { height: 8px; border-radius: 4px; background: var(--s3); overflow: hidden; display: block; } .track i { display: block; height: 100%; background: var(--accent-3); border-radius: 4px; transition: width var(--d3) var(--ease); }
  .small { font-size: 0.78rem; margin-top: 12px; }
  .lat { display: flex; flex-direction: column; gap: 12px; } .lrow { display: flex; align-items: center; gap: 10px; }
  .meter { height: 10px; border-radius: 5px; background: var(--s3); position: relative; overflow: visible; } .meter i { display: block; height: 100%; border-radius: 5px; background: var(--ok); } .meter i.hot { background: var(--wait); }
  .meter u { position: absolute; top: -4px; width: 2px; height: 18px; background: var(--t2); text-decoration: none; transform: translateX(-2px); }
  .stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; } .stats div { display: flex; flex-direction: column; } .stats span { font-size: 0.78rem; color: var(--t3); } .stats b { font-size: 1.15rem; }
  .logs { padding: 0; } .lh { all: unset; box-sizing: border-box; cursor: pointer; display: flex; align-items: center; gap: 10px; width: 100%; padding: 14px 16px; } .lh:focus-visible { outline: 2px solid var(--accent-3); }
  .lh h2 { margin: 0; } .lbox { position: relative; border-top: 1px solid var(--border); } .lbox pre { margin: 0; padding: 14px 16px; overflow-x: auto; max-height: 280px; font-size: 0.8rem; line-height: 1.55; color: var(--t2); } .cp { position: absolute; top: 8px; right: 8px; }
  @media (max-width: 860px) { .two { grid-template-columns: 1fr; } .cl { grid-template-columns: 64px 1fr 40px; } .cnt { display: none; } }
</style>
