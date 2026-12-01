<!--
  SignupForm.svelte
  Shows: the shared form for creating an account (mode "new") or fixing a rejected one (mode "edit").
  API data: GET /api/state (classes); POST /api/signup or /api/signup/edit; POST /api/me/avatar.
-->
<script lang="ts">
  import FormField from '../../lib/components/FormField.svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import Avatar from '../../lib/components/Avatar.svelte';
  import { real } from '../../lib/api/client';
  import { t } from '../../lib/i18n.svelte';
  import { gate, refreshState, session } from '../../lib/session.svelte';

  let { mode }: { mode: 'new' | 'edit' } = $props();
  const me = session.me;
  const classes = session.app?.classes ?? [];
  // svelte-ignore state_referenced_locally
  let f = $state({
    name: mode === 'edit' ? me?.name ?? '' : '', nickname: mode === 'edit' ? me?.nickname ?? '' : '', username: '', password: '', password2: '',
    classId: mode === 'edit' ? String(me?.class_id ?? '') : '', role: (mode === 'edit' ? me?.requested_role ?? 'student' : 'student') as string,
    gogs: mode === 'edit' ? me?.gogs_url_given ?? '' : '',
  });
  let file = $state<File | null>(null);
  let preview = $state('');
  let err = $state('');
  let busy = $state(false);

  function pick(e: Event) {
    const x = (e.target as HTMLInputElement).files?.[0] ?? null;
    file = x;
    preview = x ? URL.createObjectURL(x) : '';
  }
  async function submit(e: Event) {
    e.preventDefault();
    err = '';
    if (mode === 'new' && f.password !== f.password2) { err = t('signup.passwords_differ'); return; }
    busy = true;
    const cls = classes.find((c) => String(c.id) === f.classId);
    const body: Record<string, unknown> = { name: f.name, nickname: f.nickname, role: f.role, gogs_url: f.gogs };
    if (cls) { body.class_id = cls.id; body.cohort = cls.cohort; }
    try {
      if (mode === 'new') {
        await real.signup({ ...body, username: f.username, password: f.password });
        if (file) { try { await real.uploadAvatar(file); } catch { /* the account exists; the avatar can be added later */ } }
      } else {
        await real.editSignup(body);
      }
      await refreshState();
      gate();
    } catch (x) { err = (x as Error).message; } finally { busy = false; }
  }
</script>

<form onsubmit={submit} class="form">
  <div class="two">
    <FormField id="sg-name" label={t('auth.name')}><input id="sg-name" class="input" bind:value={f.name} required autocomplete="name" /></FormField>
    <FormField id="sg-nick" label={t('auth.nickname')} hint={t('auth.nickname_hint')}><input id="sg-nick" class="input" bind:value={f.nickname} required /></FormField>
  </div>
  <div class="two">
    <FormField id="sg-class" label={t('signup.class')} hint={classes.length ? '' : t('signup.no_classes')}>
      <select id="sg-class" class="input" bind:value={f.classId}>
        <option value="">{t('signup.class_none')}</option>
        {#each classes as c (c.id)}<option value={String(c.id)}>{c.cohort} · {c.name}</option>{/each}
      </select>
    </FormField>
    <FormField id="sg-role" label={t('signup.role')} hint={t('signup.role_hint')}>
      <div class="seg" role="radiogroup" aria-label={t('signup.role')}>
        {#each ['student', 'validator'] as r (r)}<button type="button" role="radio" aria-checked={f.role === r} onclick={() => (f.role = r)}>{t(`role.${r}`)}</button>{/each}
      </div>
    </FormField>
  </div>
  <FormField id="sg-gogs" label={t('signup.gogs')} hint={t('signup.gogs_hint')}><input id="sg-gogs" class="input mono" bind:value={f.gogs} required placeholder="http://192.168.0.10:3000/yourname" autocapitalize="none" /></FormField>
  {#if mode === 'new'}
    <div class="two">
      <FormField id="sg-user" label={t('auth.username')} hint={t('signup.username_hint')}><input id="sg-user" class="input" bind:value={f.username} required autocomplete="username" autocapitalize="none" /></FormField>
      <FormField id="sg-pw" label={t('auth.password')} hint={t('auth.password_hint')}><input id="sg-pw" class="input" type="password" bind:value={f.password} required autocomplete="new-password" /></FormField>
    </div>
    <div class="two">
      <FormField id="sg-pw2" label={t('signup.password2')}><input id="sg-pw2" class="input" type="password" bind:value={f.password2} required autocomplete="new-password" /></FormField>
      <FormField id="sg-av" label={t('signup.avatar')} hint={t('signup.avatar_hint')}>
        <div class="av">
          <Avatar name={f.nickname || '?'} size={44} src={preview || null} />
          <input id="sg-av" class="file" type="file" accept="image/png,image/jpeg,image/webp,image/gif" onchange={pick} />
        </div>
      </FormField>
    </div>
  {/if}
  {#if err}<p class="banner" role="alert"><Icon name="circle-x" size={16} />{err}</p>{/if}
  <button class="btn primary" disabled={busy}>{mode === 'new' ? t('signup.button') : t('pending.resubmit')}</button>
</form>

<style>
  .form { display: flex; flex-direction: column; gap: 14px; } .two { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  .av { display: flex; align-items: center; gap: 12px; } .file { font-size: 0.82rem; color: var(--t2); min-width: 0; max-width: 100%; }
  .banner { display: flex; gap: 8px; align-items: flex-start; padding: 10px 12px; border-radius: var(--radius-md); background: var(--fault-bg); color: var(--fault); font-size: 0.9rem; border: 1px solid color-mix(in srgb, var(--fault) 40%, transparent); }
  @media (max-width: 560px) { .two { grid-template-columns: 1fr; } }
</style>
