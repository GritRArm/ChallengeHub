<!--
  BoardFinal.svelte
  Shows: The final ranking after the challenge ends (F-01…F-21): rank, entrant, the final-eval score, the window
  score and — when the teacher chose the blend formula — the blended total. Not-ranked entrants (no model, server
  problem) are listed below with the reason. Gold ring = 1st place. Students see this only after Finalize.
  API data: board.final from GET /api/challenges/<slug>/board (rows: entrant_id, final, score, state, category, rank).
  A row opens that entrant's final eval page for its members and for staff (the server checks access again).
  Final review (teacher): a run that failed on the server (grey) blocks Finalize (F-08) — "Re-run server faults" runs
  them again on the same frozen eval, "Exclude" leaves that entrant out with a reason (POST .../final/rerun, .../final/exclude).
-->
<script lang="ts">
  import Avatar from '../lib/components/Avatar.svelte';
  import Icon from '../lib/components/Icon.svelte';
  import { t } from '../lib/i18n.svelte';
  import { link } from '../lib/router.svelte';
  import { real } from '../lib/api/client';
  import { toast } from '../lib/toast.svelte';
  import type { BoardFinal, BoardRow } from '../lib/api/types';

  let { final, rows, me, slug = '', staff = false, review = false, teacher = false, onchange }:
    { final: BoardFinal; rows: BoardRow[]; me?: number; slug?: string; staff?: boolean; review?: boolean; teacher?: boolean; onchange?: () => void } = $props();
  const SERVER = ['server', 'server_restart', 'scoring_error'];
  const faults = $derived((final.rows ?? []).filter((f) => f.state === 'grey' && SERVER.includes(f.category ?? '') && !f.excluded));
  let excl = $state<number | null>(null);
  let exclReason = $state('');
  let busy = $state(false);
  async function rerun() {
    busy = true;
    try { await real.finalRerun(slug); toast(t('board.final.rerun_done', { n: faults.length })); onchange?.(); }
    catch (e) { toast((e as Error).message); } finally { busy = false; }
  }
  async function exclude(id: number) {
    busy = true;
    try { await real.finalExclude(slug, id, exclReason.trim()); toast(t('board.final.excluded_done')); excl = null; exclReason = ''; onchange?.(); }
    catch (e) { toast((e as Error).message); } finally { busy = false; }
  }
  const openHref = (id: number, mine: boolean) =>
    slug && final.eval_number && (mine || staff) ? `/c/${slug}/evals/final/${final.eval_number}${mine ? '' : `?entrant=${id}`}` : '';
  const byId = $derived(new Map(rows.map((r) => [r.entrant.id, r])));
  const blend = $derived(final.formula === 'blend');
  const fmt = (v: number | null | undefined) => (v === null || v === undefined ? '–' : v.toFixed(2));
  function why(state: string, category: string | null): string {
    if (state === 'no_model') return t('board.final.no_model');
    if (state === 'grey') return t('board.final.not_counted');
    if (state === 'queued' || state === 'running') return t('board.final.running');
    if (state === 'own_fail') return category ? t(`category.${category}`) : t('outcome.own_fail');
    return '';
  }
</script>

<div class="final">
  <div class="head">
    <span class="title"><Icon name="flag" size={16} />{t('board.final.title', { n: final.eval_number ?? 1 })}</span>
    <span class="formula faint">{blend ? t('board.final.formula_blend') : t('board.final.formula_final')}</span>
    {#if teacher && slug}<span class="spacer"></span><a class="btn sm" href="/api/challenges/{slug}/export.csv" download><Icon name="download" size={14} />{t('board.final.export')}</a>{/if}
  </div>
  {#if review && faults.length}
    <div class="faultbar" role="status"><Icon name="triangle-exclamation-point" size={16} /><span>{t('board.final.faults', { n: faults.length })}</span>
      <span class="spacer"></span><button class="btn sm primary" disabled={busy} onclick={rerun}><Icon name="refresh-cw" size={14} />{t('board.final.rerun')}</button></div>
  {/if}
  <div class="grid" class:blend role="table">
    <div class="tr th" role="row">
      <span role="columnheader">#</span><span role="columnheader">{t('board.entrant')}</span>
      <span role="columnheader" class="num">{t('board.final.col_final')}</span>
      <span role="columnheader" class="num">{t('board.final.col_window')}</span>
      {#if blend}<span role="columnheader" class="num">{t('board.final.col_total')}</span>{/if}
    </div>
    {#each final.rows ?? [] as f (f.entrant_id)}
      {@const r = byId.get(f.entrant_id)}
      {#if r}
        {@const href = f.final !== null || f.state === 'own_fail' ? openHref(f.entrant_id, f.entrant_id === me) : ''}
        <div class="tr" role="row" class:first={f.rank === 1} class:mine={f.entrant_id === me} class:unranked={f.rank === null}>
          <span class="rank" role="cell">{f.rank ?? '–'}</span>
          <span class="who" role="cell">
            <Avatar name={r.entrant.name} src={r.entrant.avatar} size={32} />
            <span class="names">{#if href}<a class="ellipsis open" {href} use:link data-tip={f.entrant_id === me ? t('board.final.open_mine') : undefined}><b>{r.entrant.name}</b></a>{:else}<b class="ellipsis">{r.entrant.name}</b>{/if}
              {#if f.excluded}<small class="why">{t('board.final.excluded', { reason: f.excluded })}</small>
              {:else if f.same_as}<small class="faint">{t('board.chip.same_as', { n: rows.find((x) => x.entrant.id === f.same_as)?.rank ?? '?' })}</small>
              {:else if f.rank === null}<small class="why">{why(f.state, f.category)}</small>
              {:else if r.entrant.members?.length}<small class="faint ellipsis">{r.entrant.members.map((m) => m.name).join(', ')}</small>{/if}
            </span>
          </span>
          {#if review && f.state === 'grey' && SERVER.includes(f.category ?? '') && !f.excluded}
            <span class="exrow" role="cell">
              {#if excl === f.entrant_id}
                <input class="input" bind:value={exclReason} placeholder={t('control.reason')} aria-label={t('control.reason')} />
                <button class="btn sm danger" disabled={busy || exclReason.trim().length < 3} onclick={() => exclude(f.entrant_id)}>{t('board.final.exclude')}</button>
                <button class="btn sm ghost" onclick={() => (excl = null)}>{t('common.cancel')}</button>
              {:else}<button class="btn sm ghost" onclick={() => { excl = f.entrant_id; exclReason = ''; }}>{t('board.final.exclude')}</button>{/if}
            </span>
          {/if}
          <span class="num" role="cell">{fmt(f.final)}</span>
          <span class="num faint" role="cell">{fmt(r.official)}</span>
          {#if blend}<span class="num total" role="cell">{fmt(f.score)}</span>{/if}
        </div>
      {/if}
    {/each}
  </div>
  <p class="foot faint">{blend ? t('board.final.foot_blend') : t('board.final.foot_final')}</p>
</div>

<style>
  .final { padding: .25rem 1rem 1rem; }
  .head { display: flex; align-items: baseline; justify-content: space-between; gap: 1rem; flex-wrap: wrap; margin: .25rem 0 .75rem; }
  .title { display: inline-flex; align-items: center; gap: .5rem; font-weight: 650; }
  .grid { display: flex; flex-direction: column; gap: .4rem; }
  .tr { display: grid; grid-template-columns: 3rem minmax(0, 1fr) 7rem 7rem; align-items: center; gap: .75rem;
    padding: .6rem .8rem; border: var(--border-w, 1px) solid var(--border); border-radius: var(--radius-md, 12px);
    background: var(--glass, var(--s1)); }
  .blend .tr { grid-template-columns: 3rem minmax(0, 1fr) 6rem 6rem 6rem; }
  .th { background: none; border-color: transparent; padding-block: 0; color: var(--t3); font-size: .78em;
    text-transform: uppercase; letter-spacing: .06em; }
  .rank { font-variant-numeric: var(--num-feat); font-weight: 650; font-size: 1.15em; text-align: center; }
  .who { display: flex; align-items: center; gap: .65rem; min-width: 0; }
  .names { display: flex; flex-direction: column; min-width: 0; }
  .names small { font-size: .8em; }
  .num { text-align: right; font-family: var(--font-numbers); font-variant-numeric: var(--num-feat); }
  .total { font-weight: 700; color: var(--t1); }
  .tr:not(.th) .num:not(.faint):not(.total) { font-weight: 650; }
  .first { border-color: var(--top); box-shadow: 0 0 0 1px var(--top), var(--glow-top, none); }
  .mine { border-left: 3px solid var(--accent); }
  .unranked { opacity: .78; }
  .why { color: var(--t2); }
  .open { color: inherit; text-decoration: none; } .open:hover b { text-decoration: underline; text-underline-offset: 3px; }
  .faultbar { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; padding: 10px 12px; margin-bottom: 10px; border-radius: var(--radius-md);
    background: var(--wait-bg); color: var(--wait); border: 1px solid color-mix(in srgb, var(--wait) 40%, transparent); }
  .exrow { grid-column: 1 / -1; display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
  .exrow .input { flex: 1 1 200px; min-height: 30px; }
  .foot { margin: .75rem .25rem 0; font-size: .85em; }
  .ellipsis { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  @media (max-width: 640px) {
    .tr, .blend .tr { grid-template-columns: 2rem minmax(0, 1fr) 4.5rem; }
    .tr > :nth-child(4), .blend .tr > :nth-child(5) { display: none; }
    .blend .tr > :nth-child(3) { display: none; }
    .blend .tr > :nth-child(5) { display: block; }
  }
</style>
