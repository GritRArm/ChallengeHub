<!--
  MockBar.svelte
  Shows: Preview-only controls in the corner (switch role, individual/group mode, finish the running eval). Shown only in mock mode.
  API data: The mock layer's test hook window.__chub_mock; never used in production.
-->
<script lang="ts">
  /** Preview-only controls (mock mode): switch role and entry mode, finish the running eval. Never shipped to production. */
  import { session } from '../lib/session.svelte';
  import { t } from '../lib/i18n.svelte';
  let open = $state(false);
  const m = () => (window as unknown as { __chub_mock: { finishEval(): void; setMode(m: string): void } }).__chub_mock;
  function role(r: string) { const u = new URL(location.href); u.searchParams.set('role', r); location.href = u.toString(); }
  function mode(v: string) { const u = new URL(location.href); u.searchParams.set('mode', v); location.href = u.toString(); }
</script>

<div class="mb" class:open>
  <button class="tg" onclick={() => (open = !open)} aria-expanded={open}>{t('mock.preview')}</button>
  {#if open}
    <div class="pn glass glass-strong">
      <div class="seg">{#each ['teacher', 'validator', 'student'] as r (r)}<button aria-pressed={session.me?.role === r} onclick={() => role(r)}>{t(`role.${r}`)}</button>{/each}</div>
      <div class="seg">{#each ['individual', 'group'] as v (v)}<button aria-pressed={new URLSearchParams(location.search).get('mode') === v || (v === 'individual' && !new URLSearchParams(location.search).get('mode'))} onclick={() => mode(v)}>{t(`mode.${v}`)}</button>{/each}</div>
      <button class="btn sm primary" id="mock-finish" onclick={() => m().finishEval()}>{t('mock.finish_eval')}</button>
    </div>
  {/if}
</div>

<style>
  .mb { position: fixed; left: 12px; bottom: 12px; z-index: 120; display: flex; flex-direction: column; gap: 6px; align-items: flex-start; }
  .tg { all: unset; cursor: pointer; padding: 4px 10px; border-radius: var(--radius-pill); background: var(--s3); color: var(--t2); border: 1px solid var(--border-strong); font-size: 0.68rem; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; opacity: 0.8; }
  .tg:hover { opacity: 1; } .tg:focus-visible { outline: 2px solid var(--accent-3); }
  .pn { padding: 10px; display: flex; flex-direction: column; gap: 8px; border-radius: var(--radius-md); }
  @media (max-width: 720px) { .mb { display: none; } }
</style>
