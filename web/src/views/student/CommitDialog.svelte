<!--
  CommitDialog.svelte
  Shows: "Use this model": confirm the branch head (sha, message), send the commit request, then follow it live
         (requested, fetching files, checking, test start-up) until it is active or rejected with a plain reason.
  API data: POST /api/challenges/{slug}/commits {sha, idem}; GET /api/commits/{id} polled every 1.5 s.
-->
<script lang="ts">
  import Icon from '../../lib/components/Icon.svelte';
  import Modal from '../../lib/components/Modal.svelte';
  import CopyBtn from '../../lib/components/CopyBtn.svelte';
  import { real } from '../../lib/api/client';
  import { t, hasText } from '../../lib/i18n.svelte';
  import { reasonText, FINISHED } from '../../lib/commitText';
  import { uid } from '../../lib/uid';

  let { slug, branch, used, limit, onclose, ondone }: { slug: string; branch: { name: string; sha: string; message: string }; used: number; limit: number; onclose: () => void; ondone: () => void } = $props();
  const idem = uid();
  let phase = $state<'confirm' | 'working' | 'done'>('confirm');
  let st = $state('requested');
  let reason = $state('');
  let err = $state('');
  let timer: number | undefined;
  const STEPS = ['requested', 'fetching', 'checking', 'load_test', 'active'];

  async function go() {
    err = '';
    try {
      const r = await real.requestCommit(slug, branch.sha, idem);
      phase = 'working';
      track(r.commit.id, r.commit.st, r.commit.reason_code, r.commit.reason_detail);
    } catch (e) { err = (e as Error).message; }
  }
  let far = 0;                  // the furthest step seen while following the commit
  let failAt = $state(0);       // where a refusal happened, for the red cross (by its reason; the poll can miss steps)
  function stageOf(rc: string): number {
    if (!rc) return far;
    if (hasText(`errors.load_${rc}`) || /import_error|^init_|^load_|^oom|too_slow|timeout|crash|bad_output|protocol/.test(rc)) return STEPS.indexOf('load_test');
    if (hasText(`errors.fetch_${rc}`) || /^fetch|^gogs|owner|^repo_|sha_unreachable|^no_access/.test(rc)) return STEPS.indexOf('fetching');
    return STEPS.indexOf('checking');
  }
  function track(id: number, s: string, rc = '', rd = '') {
    st = s;
    if (STEPS.includes(s)) far = Math.max(far, STEPS.indexOf(s));
    if (FINISHED.includes(s)) { phase = 'done'; reason = reasonText(rc, rd); if (s !== 'active') failAt = stageOf(rc); ondone(); return; }
    timer = window.setTimeout(async () => {
      try { const c = (await real.commit(id)).commit; track(id, c.state, c.reason_code, c.reason_detail); } catch (e) { err = (e as Error).message; phase = 'done'; st = 'fetch_failed'; }
    }, 1500);
  }
  $effect(() => () => clearTimeout(timer));
  const ok = $derived(st === 'active');
  const idx = $derived(phase === 'done' && !ok ? failAt : Math.max(0, STEPS.indexOf(st)));
</script>

<Modal title={t('commit.dialog_title')} onclose={phase === 'working' ? () => {} : onclose}>
  <div class="box">
    <div class="r"><span class="faint">{t('commit.branch')}</span><b>{branch.name}</b></div>
    <div class="r"><span class="faint">{t('commit.sha')}</span><code>{branch.sha}</code><CopyBtn text={branch.sha} label={t('board.copy_commit')} /></div>
    <div class="r"><span class="faint">{t('commit.message')}</span><span class="msg">{branch.message || t('commit.no_message')}</span></div>
  </div>
  {#if phase === 'confirm'}
    <p class="muted small">{t('commit.daily', { used, limit })}</p>
    <p class="muted small">{t('commit.what_happens')}</p>
    {#if err}<p class="banner" role="alert"><Icon name="circle-x" size={16} />{err}</p>{/if}
  {:else}
    <ol class="steps" aria-live="polite">
      {#each STEPS as s, i (s)}
        <li class:done={phase === 'done' ? (ok || i < idx) : i < idx} class:cur={phase === 'working' && i === idx} class:bad={phase === 'done' && !ok && i === idx}>
          <span class="dot">{#if (phase === 'done' && (ok || i < idx))}<Icon name="check" size={13} />{:else if phase === 'done' && !ok && i === idx}<Icon name="x" size={13} />{/if}</span>{t(`commit.step.${s}`)}
        </li>
      {/each}
    </ol>
    {#if phase === 'done'}
      <div class="res {ok ? 'ok' : 'bad'}" role="status"><Icon name={ok ? 'circle-check' : 'circle-x'} size={18} /><div><b>{ok ? t('commit.active') : t('commit.rejected')}</b>{#if !ok}<p>{reason || err}</p>{/if}</div></div>
    {/if}
  {/if}
  {#snippet footer()}
    {#if phase === 'confirm'}
      <button class="btn ghost" onclick={onclose}>{t('common.cancel')}</button>
      <button class="btn primary" onclick={go}><Icon name="git-commit-horizontal" size={16} />{t('commit.confirm')}</button>
    {:else if phase === 'done'}<button class="btn primary" onclick={onclose}>{t('common.close')}</button>
    {:else}<span class="muted small">{t('commit.working')}</span>{/if}
  {/snippet}
</Modal>

<style>
  .box { display: flex; flex-direction: column; gap: 8px; padding: 12px; border-radius: var(--radius-md); background: var(--s1); border: 1px solid var(--border); margin-bottom: 12px; }
  .r { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; } .r .faint { width: 64px; font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.05em; } code { font-size: 0.85rem; overflow-wrap: anywhere; } .msg { color: var(--t1); min-width: 0; overflow-wrap: anywhere; }
  .small { font-size: 0.86rem; margin-bottom: 6px; }
  .steps { list-style: none; margin: 4px 0 12px; padding: 0; display: flex; flex-direction: column; gap: 8px; }
  .steps li { display: flex; align-items: center; gap: 10px; color: var(--t3); font-size: 0.92rem; } .steps li.done { color: var(--t1); } .steps li.cur { color: var(--accent-5); font-weight: 600; } .steps li.bad { color: var(--fault); font-weight: 600; }
  .dot { width: 22px; height: 22px; border-radius: 50%; border: 1.5px solid var(--border-strong); display: grid; place-items: center; flex: none; }
  .done .dot { background: var(--ok); border-color: var(--ok); color: #0b0b0b; } .cur .dot { border-color: var(--accent-3); animation: pulse 1.2s ease-in-out infinite; } .bad .dot { background: var(--fault); border-color: var(--fault); color: #0b0b0b; }
  @keyframes pulse { 50% { box-shadow: 0 0 0 5px var(--accent-1); } }
  .res { display: flex; gap: 10px; padding: 12px; border-radius: var(--radius-md); align-items: flex-start; } .res p { margin-top: 3px; font-size: 0.9rem; color: var(--t1); }
  .res.ok { background: var(--ok-bg); color: var(--ok); border: 1px solid color-mix(in srgb, var(--ok) 40%, transparent); } .res.bad { background: var(--fault-bg); color: var(--fault); border: 1px solid color-mix(in srgb, var(--fault) 40%, transparent); }
  .banner { display: flex; gap: 8px; padding: 10px 12px; border-radius: var(--radius-md); background: var(--fault-bg); color: var(--fault); font-size: 0.9rem; }
</style>
