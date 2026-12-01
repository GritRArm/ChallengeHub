<!--
  Account.svelte
  Shows: my account: Gogs link status (link and verify any time), avatar, link to change password and sign out.
  API data: GET /api/state (me), POST /api/me/gogs/link|verify, POST|DELETE /api/me/avatar.
-->
<script lang="ts">
  import GogsLink from './auth/GogsLink.svelte';
  import Avatar from '../lib/components/Avatar.svelte';
  import Icon from '../lib/components/Icon.svelte';
  import { real } from '../lib/api/client';
  import { t } from '../lib/i18n.svelte';
  import { link } from '../lib/router.svelte';
  import { refreshState, session, signOut } from '../lib/session.svelte';
  import { toast } from '../lib/toast.svelte';

  const me = $derived(session.me);
  async function pick(e: Event) {
    const f = (e.target as HTMLInputElement).files?.[0];
    if (!f) return;
    try { await real.uploadAvatar(f); await refreshState(); toast(t('account.avatar_saved')); } catch (x) { toast((x as Error).message, { kind: 'fault' }); }
  }
  async function remove() { await real.deleteAvatar(); await refreshState(); }
</script>

<div class="page narrow">
  <div class="page-head"><div class="col" style="gap:2px"><h1>{t('account.title')}</h1><span class="sub">{me?.name} · {t(`role.${me?.role ?? 'student'}`)}</span></div></div>
  <section class="glass pad">
    <h2>{t('account.avatar')}</h2>
    <div class="av"><Avatar name={me?.nickname ?? '?'} size={64} src={me?.avatar} />
      <label class="btn sm" for="ac-av"><Icon name="image" size={15} />{t('account.avatar_pick')}</label><input id="ac-av" class="sr" type="file" accept="image/png,image/jpeg,image/webp,image/gif" onchange={pick} />
      {#if me?.avatar}<button class="btn sm ghost" onclick={remove}>{t('account.avatar_remove')}</button>{/if}</div>
  </section>
  <section class="glass pad">
    <h2>{t('account.gogs')}</h2><p class="muted small">{t('account.gogs_hint')}</p>
    <GogsLink status={me?.gogs_state ?? 'unlinked'} owner={me?.gogs_user ?? ''} urlGiven={me?.gogs_url_given ?? ''} onverified={refreshState} />
  </section>
  <section class="glass pad row-btns">
    <a class="btn" href="/settings/password" use:link><Icon name="lock" size={15} />{t('password.title')}</a>
    <a class="btn" href="/settings/appearance" use:link><Icon name="palette" size={15} />{t('nav.appearance')}</a>
    <button class="btn ghost" onclick={signOut}><Icon name="log-out" size={15} />{t('nav.sign_out')}</button>
  </section>
</div>

<style>
  .narrow { max-width: 760px; } .pad { padding: 18px; display: flex; flex-direction: column; gap: 12px; } .small { font-size: 0.88rem; margin-top: -6px; } .av { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; } .row-btns { flex-direction: row; flex-wrap: wrap; gap: 8px; }
</style>
