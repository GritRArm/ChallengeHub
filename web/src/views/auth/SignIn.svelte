<!--
  SignIn.svelte
  Shows: sign-in form with "remember me" and a link to sign up.
  API data: POST /api/login {username, password, remember}; GET /api/state (signup_open).
-->
<script lang="ts">
  import AuthLayout from './AuthLayout.svelte';
  import FormField from '../../lib/components/FormField.svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import { real } from '../../lib/api/client';
  import { t } from '../../lib/i18n.svelte';
  import { link } from '../../lib/router.svelte';
  import { gate, refreshState, session } from '../../lib/session.svelte';

  let username = $state('');
  let password = $state('');
  let remember = $state(false);
  let err = $state('');
  let busy = $state(false);
  async function submit(e: Event) {
    e.preventDefault();
    err = ''; busy = true;
    try { await real.login(username, password, remember); await refreshState(); gate(); } catch (x) { err = (x as Error).message; } finally { busy = false; }
  }
</script>

<AuthLayout title={t('signin.title')} sub={t('signin.sub')}>
  <form onsubmit={submit} class="form">
    <FormField id="si-user" label={t('auth.username')}><input id="si-user" class="input" bind:value={username} required autocomplete="username" autocapitalize="none" /></FormField>
    <FormField id="si-pw" label={t('auth.password')}><input id="si-pw" class="input" type="password" bind:value={password} required autocomplete="current-password" /></FormField>
    <label class="rem"><input class="switch" type="checkbox" bind:checked={remember} />{t('signin.remember')}</label>
    {#if err}<p class="banner" role="alert"><Icon name="circle-x" size={16} />{err}</p>{/if}
    <button class="btn primary" disabled={busy}>{t('signin.button')}</button>
  </form>
  {#snippet below()}
    {#if session.app?.signup_open}<span>{t('signin.no_account')}</span><a href="/signup" use:link>{t('signin.signup_link')}</a>{:else}<span>{t('signin.signup_closed')}</span>{/if}
  {/snippet}
</AuthLayout>

<style>
  .form { display: flex; flex-direction: column; gap: 14px; } .rem { display: flex; align-items: center; gap: 10px; color: var(--t2); font-size: 0.9rem; cursor: pointer; }
  .banner { display: flex; gap: 8px; align-items: flex-start; padding: 10px 12px; border-radius: var(--radius-md); background: var(--fault-bg); color: var(--fault); font-size: 0.9rem; border: 1px solid color-mix(in srgb, var(--fault) 40%, transparent); }
</style>
