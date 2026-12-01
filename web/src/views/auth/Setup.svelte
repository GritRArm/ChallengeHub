<!--
  Setup.svelte
  Shows: first start of a new hub: create the first teacher account with the one-time setup code.
  API data: POST /api/setup {code, username, password, name, nickname}. Errors come back as errors.<code>.
-->
<script lang="ts">
  import AuthLayout from './AuthLayout.svelte';
  import FormField from '../../lib/components/FormField.svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import { real } from '../../lib/api/client';
  import { t } from '../../lib/i18n.svelte';
  import { gate, refreshState } from '../../lib/session.svelte';

  let f = $state({ code: '', username: '', password: '', name: '', nickname: '' });
  let err = $state('');
  let busy = $state(false);
  async function submit(e: Event) {
    e.preventDefault();
    err = ''; busy = true;
    try { await real.setup(f); await refreshState(); gate(); } catch (x) { err = (x as Error).message; } finally { busy = false; }
  }
</script>

<AuthLayout title={t('setup.title')} sub={t('setup.sub')}>
  <form onsubmit={submit} class="form">
    <FormField id="su-code" label={t('setup.code')} hint={t('setup.code_hint')}><input id="su-code" class="input mono" bind:value={f.code} autocomplete="off" required placeholder="XXXXXX-XXXXXX-XXXXXX" /></FormField>
    <div class="two">
      <FormField id="su-name" label={t('auth.name')}><input id="su-name" class="input" bind:value={f.name} required autocomplete="name" /></FormField>
      <FormField id="su-nick" label={t('auth.nickname')} hint={t('auth.nickname_hint')}><input id="su-nick" class="input" bind:value={f.nickname} required /></FormField>
    </div>
    <FormField id="su-user" label={t('auth.username')}><input id="su-user" class="input" bind:value={f.username} required autocomplete="username" autocapitalize="none" /></FormField>
    <FormField id="su-pw" label={t('auth.password')} hint={t('auth.password_hint')}><input id="su-pw" class="input" type="password" bind:value={f.password} required autocomplete="new-password" /></FormField>
    {#if err}<p class="banner" role="alert"><Icon name="circle-x" size={16} />{err}</p>{/if}
    <button class="btn primary" disabled={busy}>{t('setup.create')}</button>
  </form>
</AuthLayout>

<style>
  .form { display: flex; flex-direction: column; gap: 14px; } .two { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  .banner { display: flex; gap: 8px; align-items: flex-start; padding: 10px 12px; border-radius: var(--radius-md); background: var(--fault-bg); color: var(--fault); font-size: 0.9rem; border: 1px solid color-mix(in srgb, var(--fault) 40%, transparent); }
  @media (max-width: 520px) { .two { grid-template-columns: 1fr; } }
</style>
