<!--
  BottomBar.svelte
  Shows: Phone-only bottom bar: the same tabs as the top bar for the role (Group and Groups move to More), with an unread badge on
         Chat, and a More sheet (kit, group, challenges, appearance, account, sign out).
  API data: Role and challenge list from lib/session; unread count from the shared poll (lib/poll.svelte); no API calls of its own.
-->
<script lang="ts">
  import Icon from '../lib/components/Icon.svelte';
  import Avatar from '../lib/components/Avatar.svelte';
  import { isMock } from '../lib/api';
  import { t } from '../lib/i18n.svelte';
  import { link, router, navigate } from '../lib/router.svelte';
  import { chatUnreadTotal } from '../lib/poll.svelte';
  import { session, ui, slugNow, signOut } from '../lib/session.svelte';
  import { navTabs } from './tabs';
  import { chPath } from '../lib/paths';

  const slug = $derived(slugNow());
  const role = $derived(session.me?.role ?? 'student');
  const name = $derived(router.route.name);
  const mode = $derived(session.challenges.find((c) => c.slug === slug)?.mode);
  const all = $derived(navTabs(role, slug, mode === 'group'));
  const items = $derived(all.filter((x) => x.id !== 'group' && x.id !== 'groups').map((x) => ({ ...x, on: x.on.includes(name) })));
  const chatBadge = $derived(isMock ? ui.chatUnread : chatUnreadTotal());
  const more = $derived([
    ...(role === 'student' ? [{ id: 'kit', href: chPath(slug, '/kit'), icon: 'download' }] : []),
    ...all.filter((x) => x.id === 'group' || x.id === 'groups').map((x) => ({ id: x.id, href: x.href, icon: x.icon })),
    { id: 'challenges', href: '/challenges', icon: 'list-checks' },
    { id: 'appearance', href: '/settings/appearance', icon: 'palette' },
    { id: 'account', href: '/settings/gogs', icon: 'user' },
  ]);
  function go(href: string) { ui.moreOpen = false; navigate(href); }
</script>

<nav class="bar glass" aria-label={t('nav.main_aria')} style:--cols={items.length + 1}>
  {#each items as it (it.id)}
    <a href={it.href} use:link class:on={it.on} aria-current={it.on ? 'page' : undefined}>
      <span class="ib"><Icon name={it.icon} size={21} />{#if it.id === 'chat' && chatBadge}<b class="badge-dot" data-testid="chat-badge-phone" aria-label={t('nav.chat_unread', { n: chatBadge })}>{chatBadge > 99 ? '99+' : chatBadge}</b>{/if}</span><span>{t(`nav.${it.id}`)}</span>
    </a>
  {/each}
  <button class:on={ui.moreOpen} onclick={() => (ui.moreOpen = !ui.moreOpen)} aria-expanded={ui.moreOpen}><Icon name="ellipsis" size={21} /><span>{t('nav.more')}</span></button>
</nav>

{#if ui.moreOpen}
  <div class="scrim" onclick={() => (ui.moreOpen = false)} role="presentation">
    <div class="sheet glass glass-strong" role="dialog" aria-label={t('nav.more')} onclick={(e) => e.stopPropagation()} onkeydown={() => {}} tabindex="-1">
      <div class="who"><Avatar name={session.me?.nickname ?? '?'} size={40} src={session.me?.avatar} /><div class="col" style="gap:0"><b>{session.me?.name}</b><span class="faint">{t(`role.${role}`)}</span></div></div>
      <div class="grid">
        {#each more as m (m.id)}<button onclick={() => go(m.href)}><Icon name={m.icon} size={20} /><span>{t(`nav.${m.id}`)}</span></button>{/each}
        <button onclick={() => { ui.moreOpen = false; void signOut(); }}><Icon name="log-out" size={20} /><span>{t('nav.sign_out')}</span></button>
      </div>
    </div>
  </div>
{/if}

<style>
  .bar { position: fixed; z-index: 60; left: 0; right: 0; bottom: 0; height: calc(60px + env(safe-area-inset-bottom)); padding: 0 6px env(safe-area-inset-bottom); display: grid; grid-template-columns: repeat(var(--cols, 5), minmax(0, 1fr)); border-radius: 0; border-width: var(--border-w) 0 0 0; box-shadow: none; }
  .bar a, .bar button { all: unset; box-sizing: border-box; cursor: pointer; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 3px; color: var(--t3); font-size: 0.68rem; font-weight: 600; letter-spacing: 0.01em; position: relative; -webkit-tap-highlight-color: transparent; min-width: 0; }
  .bar a > span:last-child, .bar button > span { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .bar a:hover { text-decoration: none; }
  .bar .on { color: var(--accent-5); }
  .bar .on::before { content: ''; position: absolute; top: 0; width: 28px; height: 2px; border-radius: 2px; background: var(--accent-3); }
  .bar a:focus-visible, .bar button:focus-visible { outline: 2px solid var(--accent-3); outline-offset: -4px; }
  .ib { position: relative; display: inline-flex; } .ib .badge-dot { top: -5px; right: -10px; box-shadow: 0 0 0 2px var(--s1); }
  .scrim { position: fixed; inset: 0; z-index: 70; background: rgba(0, 0, 0, 0.45); display: flex; align-items: flex-end; animation: fade var(--d2); }
  .sheet { width: 100%; padding: 16px var(--gutter) calc(76px + env(safe-area-inset-bottom)); border-radius: var(--radius-lg) var(--radius-lg) 0 0; animation: up var(--d3) var(--ease); }
  .who { display: flex; gap: 12px; align-items: center; margin-bottom: 14px; }
  .grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; }
  .grid button { all: unset; box-sizing: border-box; cursor: pointer; display: flex; flex-direction: column; align-items: center; gap: 6px; padding: 14px 6px; border-radius: var(--radius-md); background: var(--s2); border: 1px solid var(--border); font-size: 0.84rem; font-weight: 560; }
  .grid button:focus-visible { outline: 2px solid var(--accent-3); }
  @keyframes fade { from { opacity: 0; } } @keyframes up { from { transform: translateY(30px); opacity: 0; } }
</style>
