<!--
  Rerun.svelte
  Shows: Audit re-run: pick one stored result, run the same model again on the same images, and see whether the predictions agree. The score never changes.
  API data: GET /api/challenges/<slug>/board (rows with cards[eval].result_id), POST /api/results/<id>/rerun -> {job_id}, GET /api/jobs/<id> (state, result).
-->
<script lang="ts">
  import { onDestroy, untrack } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import Avatar from '../../lib/components/Avatar.svelte';
  import SectionTabs from '../../lib/components/teacher/SectionTabs.svelte';
  import Skeleton from '../../lib/components/Skeleton.svelte';
  import { link } from '../../lib/router.svelte';
  import { tt } from '../../lib/teacherTexts.svelte';
  import { tapi, TErr, errText } from '../../lib/api/teacher';
  import { f2 } from '../../lib/format';

  let { slug }: { slug: string } = $props();
  type Job = { id: number; state: string; result?: any; error?: string };
  let rows = $state<any[] | null>(null);
  let err = $state('');
  let jobs = $state<Record<number, Job>>({});
  const timers: number[] = [];
  onDestroy(() => timers.forEach(clearTimeout));

  $effect(() => { untrack(() => { void tapi.get(`/api/challenges/${slug}/board`).then((r) => (rows = r.rows.filter((x: any) => x.kind !== 'baseline'))).catch((e) => { err = errText(e); rows = []; }); }); });
  const cards = (r: any) => Object.entries(r.cards as Record<string, any>).filter(([, c]) => c.result_id).sort((a, b) => Number(b[0]) - Number(a[0])).slice(0, 8);

  async function run(rid: number) {
    err = '';
    try { const r = await tapi.post(`/api/results/${rid}/rerun`); jobs[rid] = { id: r.job_id, state: 'queued' }; poll(rid, 0); }
    catch (e) { err = errText(e); }
  }
  function poll(rid: number, n: number) {
    timers.push(window.setTimeout(async () => {
      const j = jobs[rid]; if (!j) return;
      try {
        const r = await tapi.get(`/api/jobs/${j.id}`);
        jobs[rid] = { id: j.id, state: r.state, result: r.result, error: r.error };
      } catch (e) {
        if (e instanceof TErr && e.code === 'not_found') { jobs[rid] = { ...j, state: 'unknown' }; return; }   // a job that is gone or not visible: show it as unknown
        jobs[rid] = { ...j, state: 'failed', error: errText(e) }; return;
      }
      if (['queued', 'running', 'leased'].includes(jobs[rid].state) && n < 150) poll(rid, n + 1);
    }, n === 0 ? 600 : 2000));
  }
  const busy = (rid: number) => ['queued', 'running', 'leased'].includes(jobs[rid]?.state);
  const oc = (c: any) => (c.outcome === 'ok' ? 'ok' : c.outcome === 'own_fail' ? 'fault' : 'grey');
</script>

<div class="page">
  <SectionTabs area="validate" {slug} active="rerun" />
  <p class="t-note">{tt('rerun.hint')}</p>
  {#if err}<p class="t-err" role="alert">{err}</p>{/if}
  {#if !rows}<Skeleton w="100%" h="120px" r="12px" />
  {:else if !rows.length}
    <div class="empty glass"><span class="ico"><Icon name="refresh-cw" size={22} /></span><h3>{tt('rerun.empty')}</h3><p>{tt('rerun.empty_hint')}</p></div>
  {:else}
    <ul class="t-list">
      {#each rows as r (r.entrant_id)}
        <li class="rw">
          <div class="t-bar"><Avatar name={r.entrant?.name ?? '?'} src={r.entrant?.avatar} size={28} /><b>{r.entrant?.name}</b></div>
          <div class="cs">
            {#each cards(r) as [n, c] (n)}
              {@const rid = c.result_id as number}
              <div class="cd chip-box">
                <span class="num">#{n}</span><span class="chip {oc(c)}">{c.after != null ? f2(c.after) : tt(`rerun.o.${c.outcome}`)}</span>
                {#if c.outcome === 'ok'}
                  {#if jobs[rid]?.state === 'done'}
                    <span class="chip" class:ok={jobs[rid].result?.consistent} class:wait={!jobs[rid].result?.consistent}>{tt(jobs[rid].result?.consistent ? 'rerun.same' : 'rerun.differs')}</span>
                    {#if jobs[rid].result?.mean_iou != null}<span class="faint num" data-tip={tt('rerun.iou_hint')}>IoU {f2(jobs[rid].result.mean_iou)}</span>{/if}
                  {:else if jobs[rid]?.state === 'failed'}<span class="chip wait" title={jobs[rid].error}>{tt('rerun.failed')}</span>
                  {:else if jobs[rid]?.state === 'unknown'}<span class="chip">{tt('rerun.queued_blind')}</span>
                  {:else if busy(rid)}<span class="chip accent"><Icon name="hourglass" size={12} />{tt(`rerun.j.${jobs[rid].state}`)}</span>
                  {:else}<button class="btn sm" onclick={() => run(rid)} aria-label={tt('rerun.run_n', { n })}><Icon name="refresh-cw" size={13} />{tt('rerun.run')}</button>{/if}
                {/if}
              </div>
            {/each}
            {#if !cards(r).length}<span class="faint">{tt('rerun.no_results')}</span>{/if}
          </div>
        </li>
      {/each}
    </ul>
  {/if}
</div>

<style>
  .rw { flex-direction: column; align-items: stretch; gap: 8px; } .cs { display: flex; flex-wrap: wrap; gap: 8px; }
  .cd { display: inline-flex; align-items: center; gap: 6px; padding: 4px 8px; border-radius: var(--radius-sm); background: var(--s2); border: 1px solid var(--border); }
</style>
