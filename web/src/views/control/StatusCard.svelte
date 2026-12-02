<!--
  StatusCard.svelte
  Shows: the status card at the top of the control panel: a countdown ring (or a state icon), one plain sentence
         ("Running · next eval #53 in 6 min"), when it ends, evals done, sandbox and disk, and the lifecycle buttons that make
         sense in the current state (Open, Run eval now, Pause, Resume, Skip next, Stop now…, Finalize…, Re-open…).
  API data: challenge + health from GET /api/challenges/{slug} and /api/admin/health; next_eval_at, evals_total and
         current_eval from the board snapshot; open-check problems (they disable Open).
-->
<script lang="ts">
  import Icon from '../../lib/components/Icon.svelte';
  import Countdown from '../../lib/components/Countdown.svelte';
  import Ring from '../../lib/components/Ring.svelte';
  import { clock } from '../../lib/clock.svelte';
  import type { ActionDef } from '../../lib/controlSchema';
  import { fmtWhen, statusActions } from '../../lib/controlView';
  import type { Board, ChallengeFull, ControlState } from '../../lib/api/types';
  import { t } from '../../lib/i18n.svelte';

  let { ch, board, health, skew = 0, blocked = 0, skipNext = false, onaction }:
    { ch: ChallengeFull; board: Board | null; health: ControlState['health']; skew?: number; blocked?: number; skipNext?: boolean; onaction: (a: ActionDef) => void } = $props();

  const bc = $derived(board?.challenge);
  const running = $derived(ch.state === 'open' && !!bc?.next_eval_at);
  const left = $derived(bc?.next_eval_at ? Math.max(0, (Date.parse(bc.next_eval_at) - (clock.now + skew)) / 1000) : 0);
  const inText = $derived(left < 60 ? t('control.in_sec', { n: Math.ceil(left) }) : left < 3600 ? t('control.in_min', { n: Math.ceil(left / 60) })
    : t('control.in_hour', { n: Math.floor(left / 3600), m: Math.floor((left % 3600) / 60) }));
  const nextNo = $derived((bc?.evals_total ?? 0) + 1);
  const line = $derived.by(() => {
    const s = ch.state;
    if (s === 'open') {
      if (bc?.current_eval && bc.current_eval.state === 'running') return t('control.st.running_eval', { n: bc.current_eval.number, done: bc.current_eval.done, total: bc.current_eval.total });
      if (bc?.next_eval_at) return t('control.st.running', { n: nextNo, when: inText });
      return t('control.st.running_wait');
    }
    return t(`control.st.${s}`);
  });
  const ICON: Record<string, string> = { draft: 'square-pen', scheduled: 'calendar', paused: 'pause', ending: 'hourglass', final_running: 'hourglass', final_review: 'trophy', finalized: 'badge-check', archived: 'folder-open', open: 'play' };
  const actions = $derived(statusActions(ch.state));
  const sandboxOk = $derived(!!health && health.sandbox_ok && health.engine_ok);
  const facts = $derived.by(() => {
    const f: string[] = [];
    f.push(ch.end_at ? t('control.st.ends', { when: fmtWhen(ch.end_at) }) : t('control.st.no_end'));
    if (bc && ch.state !== 'draft') f.push(t('control.st.evals_done', { n: bc.evals_total }));
    if (health) {
      f.push(sandboxOk ? t('control.st.sandbox_ok') : t('control.st.sandbox_warn'));
      if (health.gogs.state !== 'ok') f.push(t('control.st.gogs_warn', { state: t(`gogs_state.${health.gogs.state}`) }));
      f.push(t('control.st.disk', { gb: health.disk.free_gb }));
    }
    return f;
  });
  const primary = (a: ActionDef) => ['open', 'run_now', 'resume', 'finalize'].includes(a.id) && (ch.state !== 'final_review' || a.id === 'finalize');
</script>

<section class="glass card" class:live={running} aria-label={t('control.state')}>
  {#if running && bc?.next_eval_at}
    <Countdown nextAt={bc.next_eval_at} intervalMin={bc.interval_min} {skew} size={74} running={bc.current_eval?.state === 'running'} label={false} />
  {:else}
    <Ring value={ch.state === 'finalized' || ch.state === 'archived' ? 1 : 0} size={74} stroke={5} tone={ch.state === 'paused' || ch.state === 'ending' ? 'wait' : 'accent'}><Icon name={ICON[ch.state] ?? 'activity'} size={24} /></Ring>
  {/if}
  <div class="txt">
    <div class="big" aria-live="polite">{line}{#if skipNext}<span class="chip accent">{t('control.st.skip')}</span>{/if}</div>
    <div class="facts">{facts.join(' · ')}</div>
  </div>
  <div class="acts">
    {#each actions as a (a.id)}
      <span data-tip={a.id === 'open' && blocked ? t('control.why.blocked') : undefined}>
        <button class="btn" class:primary={primary(a)} class:danger={a.danger} disabled={a.id === 'open' && blocked > 0} onclick={() => onaction(a)}>{t(`control.btn.${a.id}`)}</button>
      </span>
    {/each}
    {#if !actions.length}<span class="faint small">{t('control.no_actions')}</span>{/if}
  </div>
</section>

<style>
  .card { display: flex; align-items: center; gap: 20px 24px; flex-wrap: wrap; padding: 16px 20px; }
  .card.live { border-color: var(--accent-2); }
  .txt { flex: 1; min-width: 220px; } .big { font-size: 1.12rem; font-weight: 700; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .facts { color: var(--t2); font-size: 0.9rem; margin-top: 4px; }
  .acts { display: flex; gap: 8px; flex-wrap: wrap; } .small { font-size: 0.86rem; }
  :global(.card .cd) { font-weight: 700; }
</style>
