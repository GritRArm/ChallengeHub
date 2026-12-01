<!--
  ChangePassword.svelte
  Shows: change-password form. A teacher-reset temporary password forces this page before anything else (must_change).
  API data: POST /api/me/password {old, new}.
-->
<script lang="ts">
  import AuthLayout from './AuthLayout.svelte';
  import FormField from '../../lib/components/FormField.svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import { real } from '../../lib/api/client';
  import { t } from '../../lib/i18n.svelte';
  import { link, navigate } from '../../lib/router.svelte';
  import { refreshState, session, signOut } from '../../lib/session.svelte';

  let old = $state('');
  let nw = $state('');
  let nw2 = $state('');
  let err = $state('');
  let done = $state(false);
  let busy = $state(false);
  const forced = $derived(!!session.me?.must_change);
  async function submit(e: Event) {
    e.preventDefault();
    err = '';
    if (nw !== nw2) { err = t('signup.passwords_differ'); return; }
    busy = true;
    const wasForced = forced;
    try { await real.changePassword(old, nw); await refreshState(); done = true; if (wasForced) navigate('/', { replace: true }); } catch (x) { err = (x as Error).message; } finally { busy = false; }
  }
</script>

<AuthLayout title={t('password.title')} sub={forced ? t('password.forced') : t('password.sub')}>
  {#if done}
    <p class="ok"><Icon name="circle-check" size={18} />{t('password.done')}</p>
    <a class="btn" href="/" use:link>{t('nav.home')}</a>
  {:else}
    <form onsubmit={submit} class="form">
      <FormField id="pw-old" label={t('password.old')}><input id="pw-old" class="input" type="password" bind:value={old} required autocomplete="current-password" /></FormField>
      <FormField id="pw-new" label={t('password.new')} hint={t('auth.password_hint')}><input id="pw-new" class="input" type="password" bind:value={nw} required autocomplete="new-password" /></FormField>
      <FormField id="pw-new2" label={t('signup.password2')}><input id="pw-new2" class="input" type="password" bind:value={nw2} required autocomplete="new-password" /></FormField>
      {#if err}<p class="banner" role="alert"><Icon name="circle-x" size={16} />{err}</p>{/if}
      <button class="btn primary" disabled={busy}>{t('password.button')}</button>
    </form>
  {/if}
  {#snippet below()}{#if forced}<button class="btn ghost sm" onclick={signOut}>{t('nav.sign_out')}</button>{/if}{/snippet}
</AuthLayout>

<style>
  .form { display: flex; flex-direction: column; gap: 14px; } .ok { display: flex; gap: 8px; align-items: center; color: var(--ok); }
  .banner { display: flex; gap: 8px; align-items: flex-start; padding: 10px 12px; border-radius: var(--radius-md); background: var(--fault-bg); color: var(--fault); font-size: 0.9rem; border: 1px solid color-mix(in srgb, var(--fault) 40%, transparent); }
</style>
