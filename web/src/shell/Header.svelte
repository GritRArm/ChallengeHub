<!--
  Header.svelte
  Shows: top bar: logo, challenge switcher, role tabs (teacher: Home, Board, Chat, Images, [Groups], Control; student: Home, Board,
         Evals, My model, Chat, [Group]; validator: Home, Board, Chat, Data), an unread badge on the Chat tab, TV button,
         notifications bell with unread count, account menu. (The chat is a full page: there is no side panel any more.)
  API data: challenges and the signed-in user from lib/session; GET /api/notifications when the bell opens;
         the unread counts come from the shared poll (lib/poll.svelte).
-->
<script lang="ts">
  import Icon from '../lib/components/Icon.svelte';
  import Avatar from '../lib/components/Avatar.svelte';
  import Popover from './Popover.svelte';
  import { api, isMock } from '../lib/api';
  import { t } from '../lib/i18n.svelte';
  import { link, router, navigate } from '../lib/router.svelte';
  import { session, ui, setSlug, slugNow, signOut } from '../lib/session.svelte';
  import { pollBus, chatUnreadTotal } from '../lib/poll.svelte';
  import { notifIcon, notifLink, notifText } from '../lib/notif';
  import { optimistic } from '../lib/optimistic';
  import { navTabs } from './tabs';
  import { adminPath } from '../lib/paths';
  import { ago } from '../lib/format';

  const slug = $derived(slugNow());
  const role = $derived(session.me?.role ?? 'student');
  const current = $derived(session.challenges.find((c) => c.slug === slug) ?? session.challenges[0]);
  /** The main tabs per role (also used by the phone bottom bar: see navTabs in BottomBar). */
  const tabs = $derived(navTabs(role, slug, current?.mode === 'group'));
  const chatBadge = $derived(isMock ? ui.chatUnread : chatUnreadTotal());
  $effect(() => { if (isMock) void api.channels().then((l) => (ui.chatUnread = l.reduce((n, c) => n + c.unread, 0))).catch(() => {}); });
  const unread = $derived(pollBus.running ? pollBus.notifUnread : session.notifs.filter((n) => !n.read).length);
  let items = $state<typeof session.notifs>([]);
  async function openBell() {
    items = await api.notifications().catch(() => []);
    session.notifs = items;
    if (items.some((n) => !n.read)) {                 // instant: the badge clears now and comes back if the server refuses
      const before = pollBus.notifUnread;
      void optimistic({ apply: () => (pollBus.notifUnread = 0), undo: () => (pollBus.notifUnread = before), run: () => api.markNotifsRead() });
    }
  }
  function pick(s: string, close: () => void) {
    setSlug(s); close();
    const r = router.route;
    navigate(r.slug ? r.path.replace(`/c/${r.slug}`, `/c/${s}`).replace(/\/evals\/\d+$/, '/evals') : `/c/${s}/board`);
  }
  const stateTone = (s: string) => (s === 'open' ? 'ok' : s === 'paused' ? 'wait' : 'grey');
</script>

<header class="hdr glass">
  <a class="brand" href="/" use:link aria-label={t('app.name')}>
    <svg width="26" height="26" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="9" fill="var(--accent-3)" /><path d="M9 22V13m7 9V8m7 14v-6" stroke="var(--accent-ink)" stroke-width="3" stroke-linecap="round" fill="none" /></svg>
    <span class="brand-name">{session.app?.site_name || t('app.name')}</span>
  </a>

  <Popover align="start" label={t('nav.switch_challenge')}>
    {#snippet trigger(open)}
      <span class="switcher" class:open>
        <span class="dot {stateTone(current?.state ?? '')}"></span>
        <span class="sw-name ellipsis">{current?.title ?? t('nav.no_challenge')}</span>
        <Icon name="chevron-down" size={15} />
      </span>
    {/snippet}
    {#snippet children(close)}
      <div class="menu-title">{t('nav.challenges')}</div>
      {#each session.challenges as c (c.slug)}
        <button class="mi" class:sel={c.slug === slug} onclick={() => pick(c.slug, close)}>
          <span class="dot {stateTone(c.state)}"></span><span class="ellipsis">{c.title}</span>
          <span class="chip {stateTone(c.state)}">{t(`state.${c.state}`)}</span>
        </button>
      {/each}
      {#if role === 'teacher'}<a class="mi" href="/challenges/new" use:link onclick={close}><Icon name="plus" size={15} /><span>{t('newch.title')}</span></a>{/if}
      <a class="mi all" href="/challenges" use:link onclick={close}><Icon name="list-checks" size={16} />{t('nav.all_challenges')}</a>
    {/snippet}
  </Popover>

  <nav class="tabs" aria-label={t('nav.main_aria')}>
    {#each tabs as tab (tab.id)}
      <a href={tab.href} use:link class="tab" class:on={tab.on.includes(router.route.name)} aria-current={tab.on.includes(router.route.name) ? 'page' : undefined}>
        <Icon name={tab.icon} size={16} />{t(`nav.${tab.id}`)}{#if tab.id === 'chat' && chatBadge}<b class="tbadge" aria-label={t('nav.chat_unread', { n: chatBadge })} data-testid="chat-badge">{chatBadge > 99 ? '99+' : chatBadge}</b>{/if}
      </a>
    {/each}
  </nav>

  <span class="spacer"></span>

  {#if role === 'teacher' && slug}
    <a class="btn sm ghost tvbtn" href={isMock ? `/tv/${slug}` : `/c/${slug}/control#g-status`} use:link data-tip={t('nav.show_on_screen')}><Icon name="monitor" size={16} /><span>{t('nav.tv')}</span></a>
  {/if}

  <Popover label={t('notif.title')} onopen={openBell}>
    {#snippet trigger()}
      <span class="icon-btn"><Icon name="bell" />{#if unread}<span class="badge-dot">{unread}</span>{/if}</span>
    {/snippet}
    {#snippet children(close)}
      <div class="menu-title">{t('notif.title')}</div>
      {#each items as n (n.id)}
        <a class="mi notif" class:unread={!n.read} href={notifLink(n)} use:link onclick={close}>
          <Icon name={notifIcon(n.kind)} size={16} />
          <span class="n-text">{notifText(n)}</span><span class="faint n-ago">{ago(n.at)}</span>
        </a>
      {:else}<div class="empty">{t('notif.empty')}</div>{/each}
    {/snippet}
  </Popover>

  <Popover label={t('nav.account')}>
    {#snippet trigger()}<span class="avbtn"><Avatar name={session.me?.nickname ?? '?'} size={32} src={session.me?.avatar} /></span>{/snippet}
    {#snippet children(close)}
      <div class="who">
        <Avatar name={session.me?.nickname ?? '?'} size={38} src={session.me?.avatar} />
        <div class="col" style="gap:0"><b>{session.me?.name}</b><span class="faint">{t(`role.${role}`)}</span></div>
      </div>
      <a class="mi" href="/settings/gogs" use:link onclick={close}><Icon name="user" size={16} />{t('nav.account')}</a>
      <a class="mi" href="/settings/appearance" use:link onclick={close}><Icon name="palette" size={16} />{t('nav.appearance')}</a>
      <a class="mi" href="/challenges" use:link onclick={close}><Icon name="list-checks" size={16} />{t('nav.all_challenges')}</a>
      {#if role === 'teacher'}<a class="mi" href={adminPath(slug)} use:link onclick={close}><Icon name="shield" size={16} />{t('nav.admin')}</a>{/if}
      <button class="mi" onclick={() => { close(); void signOut(); }}><Icon name="log-out" size={16} />{t('nav.sign_out')}</button>
    {/snippet}
  </Popover>
</header>

<style>
  .hdr { position: sticky; top: 0; z-index: 50; height: var(--header-h); display: flex; align-items: center; gap: 12px; padding: 0 16px; border-radius: 0; border-width: 0 0 var(--border-w) 0; box-shadow: none; }
  .brand { display: flex; align-items: center; gap: 9px; min-width: 0; color: var(--t1); font-family: var(--font-heading); font-weight: 700; letter-spacing: -0.01em; }
  .brand:hover { text-decoration: none; }
  .brand-name { font-size: 1.02rem; max-width: 180px; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .switcher { display: inline-flex; align-items: center; gap: 8px; height: 34px; padding: 0 10px 0 12px; border-radius: var(--radius-md); background: var(--s1); border: var(--border-w) solid var(--border-strong); max-width: 230px; color: var(--t1); font-weight: 560; font-size: 0.92rem; transition: background var(--d1); }
  .switcher:hover, .switcher.open { background: var(--s2); }
  .dot { width: 8px; height: 8px; border-radius: 50%; flex: none; background: var(--grey); }
  .dot.ok { background: var(--ok); box-shadow: 0 0 0 3px var(--ok-bg); } .dot.wait { background: var(--wait); }
  .tabs { display: flex; gap: 2px; margin-left: 6px; }
  .tab { display: inline-flex; align-items: center; gap: 7px; height: 34px; padding: 0 12px; border-radius: var(--radius-md); color: var(--t2); font-weight: 560; font-size: 0.92rem; position: relative; transition: color var(--d1), background var(--d1); white-space: nowrap; }
  .tab:hover { color: var(--t1); background: var(--accent-1); text-decoration: none; }
  .tab.on { color: var(--t1); background: var(--s2); box-shadow: 0 0 0 1px var(--border-strong); }
  .tab.on::after { content: ''; position: absolute; left: 12px; right: 12px; bottom: -11px; height: 2px; border-radius: 2px; background: var(--accent-3); }
  .tbadge { min-width: 18px; height: 18px; padding: 0 5px; border-radius: 9px; background: var(--accent-3); color: var(--accent-ink); font: 700 0.69rem/18px var(--font-numbers); text-align: center; box-sizing: border-box; }
  .menu-title { padding: 8px 10px 4px; font-size: 0.72rem; font-weight: 650; letter-spacing: 0.06em; text-transform: uppercase; color: var(--t3); }
  .mi { all: unset; box-sizing: border-box; cursor: pointer; display: flex; align-items: center; gap: 10px; width: 100%; padding: 9px 10px; border-radius: var(--radius-sm); color: var(--t1); font-size: 0.92rem; }
  .mi:hover, .mi:focus-visible { background: var(--accent-1); text-decoration: none; }
  .mi.sel { background: var(--s2); } .mi .chip { margin-left: auto; } .mi.all { border-top: 1px solid var(--border); margin-top: 4px; border-radius: 0 0 var(--radius-sm) var(--radius-sm); color: var(--t2); }
  .notif { align-items: flex-start; } .notif .n-text { flex: 1; line-height: 1.35; } .n-ago { font-size: 0.78rem; margin-top: 1px; }
  .notif.unread { box-shadow: inset 2px 0 0 var(--accent-3); }
  .who { display: flex; align-items: center; gap: 10px; padding: 8px 10px 10px; border-bottom: 1px solid var(--border); margin-bottom: 4px; }
  .avbtn { display: inline-flex; border-radius: 50%; }
  /* O-59: a teacher in a group challenge has 7 tabs, and unread badges widen them: the bar must never be wider than the screen */
  @media (max-width: 1240px) { .tab { padding: 0 9px; } .tvbtn span { display: none; } .brand-name { display: none; } }
  @media (max-width: 1000px) { .tab :global(svg) { display: none; } .switcher { max-width: 170px; } }
  @media (max-width: 860px) { .tabs { display: none; } }
  @media (max-width: 720px) { .hdr { padding: 0 12px 0 var(--gutter); gap: 8px; } .brand-name { display: none; } .switcher { max-width: 200px; } .tvbtn { display: none; } }
</style>
