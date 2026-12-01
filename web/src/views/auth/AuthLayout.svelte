<!--
  AuthLayout.svelte
  Shows: the centered card used by setup, sign-in, sign-up, waiting-for-approval and change-password pages
         (no header, because nobody is signed in yet or the account is limited).
  API data: site name from GET /api/state.
-->
<script lang="ts">
  import type { Snippet } from 'svelte';
  import { t } from '../../lib/i18n.svelte';
  import { session } from '../../lib/session.svelte';
  let { title, sub = '', wide = false, children, below }: { title: string; sub?: string; wide?: boolean; children: Snippet; below?: Snippet } = $props();
</script>

<div class="auth">
  <div class="stack" class:wide>
    <div class="brand">
      <svg width="34" height="34" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="9" fill="var(--accent-3)" /><path d="M9 22V13m7 9V8m7 14v-6" stroke="var(--accent-ink)" stroke-width="3" stroke-linecap="round" fill="none" /></svg>
      <span class="brand-name">{session.app?.site_name || t('app.name')}</span>
    </div>
    <section class="card glass rise">
      <h1>{title}</h1>
      {#if sub}<p class="sub">{sub}</p>{/if}
      {@render children()}
    </section>
    {#if below}<div class="below">{@render below()}</div>{/if}
  </div>
</div>

<style>
  .auth { min-height: 100dvh; display: grid; place-items: center; padding: 24px var(--gutter); }
  .stack { width: min(440px, 100%); display: flex; flex-direction: column; gap: 18px; } .stack.wide { width: min(640px, 100%); }
  .brand { display: flex; align-items: center; gap: 10px; justify-content: center; font-family: var(--font-heading); font-weight: 700; font-size: 1.15rem; letter-spacing: -0.01em; }
  .card { padding: 26px 26px 24px; display: flex; flex-direction: column; gap: 16px; }
  h1 { font-size: 1.35rem; } .sub { color: var(--t2); font-size: 0.94rem; margin-top: -8px; line-height: 1.45; }
  .below { text-align: center; color: var(--t2); font-size: 0.9rem; display: flex; justify-content: center; gap: 8px; flex-wrap: wrap; }
  @media (max-width: 720px) { .card { padding: 22px 18px 20px; } }
</style>
