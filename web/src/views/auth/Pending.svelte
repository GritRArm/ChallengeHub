<!--
  Pending.svelte
  Shows: the page a limited (not yet approved) or rejected account sees: status, the data given at sign-up,
         the Gogs verification steps (they can be done while waiting), and for rejected accounts the teacher's
         reason with a form to edit and apply again.
  API data: GET /api/me (via /api/state), POST /api/signup/edit, POST /api/me/gogs/link|verify, POST /api/logout.
-->
<script lang="ts">
  import AuthLayout from './AuthLayout.svelte';
  import SignupForm from './SignupForm.svelte';
  import GogsLink from './GogsLink.svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import { t } from '../../lib/i18n.svelte';
  import { refreshState, session, signOut } from '../../lib/session.svelte';

  const me = $derived(session.me);
  const rejected = $derived(me?.status === 'rejected');
  let editing = $state(false);
</script>

<AuthLayout title={rejected ? t('pending.rejected_title') : t('pending.title')} sub={rejected ? '' : t('pending.sub')} wide>
  <div class="status" class:bad={rejected}>
    <span class="ic"><Icon name={rejected ? 'circle-x' : 'hourglass'} size={20} /></span>
    <div>
      <b>{rejected ? t('pending.rejected') : t('pending.waiting')}</b>
      {#if rejected && me?.reject_reason}<p class="reason">{t('pending.reason')}: <q>{me.reject_reason}</q></p>{/if}
      {#if !rejected}<p class="muted">{t('pending.waiting_hint')}</p>{/if}
    </div>
  </div>

  <dl class="facts">
    <div><dt>{t('auth.name')}</dt><dd>{me?.name}</dd></div>
    <div><dt>{t('auth.nickname')}</dt><dd>{me?.nickname}</dd></div>
    <div><dt>{t('signup.role')}</dt><dd>{t(`role.${me?.requested_role ?? 'student'}`)}</dd></div>
  </dl>

  {#if rejected}
    {#if editing}<SignupForm mode="edit" />{:else}<button class="btn primary" onclick={() => (editing = true)}><Icon name="square-pen" size={16} />{t('pending.edit')}</button>{/if}
  {:else}
    <h2>{t('pending.gogs_title')}</h2>
    <p class="muted small">{t('pending.gogs_hint')}</p>
    <GogsLink status={me?.gogs_state ?? 'unlinked'} owner={me?.gogs_user ?? ''} urlGiven={me?.gogs_url_given ?? ''} onverified={() => refreshState()} />
  {/if}

  {#snippet below()}<button class="btn ghost sm" onclick={signOut}><Icon name="log-out" size={15} />{t('nav.sign_out')}</button>{/snippet}
</AuthLayout>

<style>
  .status { display: flex; gap: 12px; align-items: flex-start; padding: 14px; border-radius: var(--radius-md); background: var(--wait-bg); border: 1px solid color-mix(in srgb, var(--wait) 40%, transparent); } .status .ic { color: var(--wait); }
  .status.bad { background: var(--fault-bg); border-color: color-mix(in srgb, var(--fault) 40%, transparent); } .status.bad .ic { color: var(--fault); }
  .status p { font-size: 0.9rem; margin-top: 3px; } .reason q { color: var(--t1); quotes: '"' '"'; }
  .facts { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin: 0; } .facts div { background: var(--s1); border: 1px solid var(--border); border-radius: var(--radius-md); padding: 9px 12px; min-width: 0; }
  dt { font-size: 0.72rem; font-weight: 600; letter-spacing: 0.05em; text-transform: uppercase; color: var(--t3); } dd { margin: 2px 0 0; font-weight: 560; overflow-wrap: anywhere; } .small { font-size: 0.86rem; margin-top: -8px; }
  @media (max-width: 560px) { .facts { grid-template-columns: 1fr; } }
</style>
