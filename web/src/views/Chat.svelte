<!--
  Chat.svelte
  Shows: the full-page chat (Discord style). Channels on the left (grouped), messages in the middle (pinned banner, day dividers,
         replies, reactions, photos, hover toolbar), people on the right (by role, muted marker for the teacher). The composer
         is at the bottom: photos by button, paste or drag and drop, a full emoji picker, @mentions, Enter to send.
         On a phone the channel list and the people list are drawers. Open a channel with /chat?c=<channel id>.
         Ctrl+K or Ctrl+F opens message search in the right-hand panel (a full-screen sheet on a phone).
  API data: GET /api/channels, /channels/{id}/messages, POST messages (with photo ids), /channels/{id}/attachments, /members, /pins,
         reactions, read marks; the poll (lib/poll.svelte) brings new messages and unread counts. Details: views/chat/state.svelte.ts.
-->
<script lang="ts">
  import { onMount } from 'svelte';
  import Icon from '../lib/components/Icon.svelte';
  import { t } from '../lib/i18n.svelte';
  import { router } from '../lib/router.svelte';
  import { subscribe } from '../lib/poll.svelte';
  import { ChatState } from './chat/state.svelte';
  import ChannelList from './chat/ChannelList.svelte';
  import ChatHeader from './chat/ChatHeader.svelte';
  import PinnedBanner from './chat/PinnedBanner.svelte';
  import MessageList from './chat/MessageList.svelte';
  import Composer from './chat/Composer.svelte';
  import People from './chat/People.svelte';
  import SearchPanel from './chat/SearchPanel.svelte';
  import ModDialogs from './chat/ModDialogs.svelte';

  const chat = new ChatState();
  let composer = $state<Composer>();
  let chOpen = $state(false);
  let ppOpen = $state(false);
  let drag = $state(0);

  onMount(() => { void chat.init(router.route.query.get('c') ?? undefined); });
  $effect(() => subscribe(chat.onPoll));
  // a notification link /chat?c=<id> while the page is open
  $effect(() => { const c = router.route.query.get('c'); if (c && c !== chat.active && chat.channels.some((x) => x.id === c)) void chat.open(c); });

  function onreply(m: typeof chat.messages[number]) { chat.replyTo = m; composer?.focus(); }
  const hasFiles = (e: DragEvent) => [...(e.dataTransfer?.types ?? [])].includes('Files');
  function dragEnter(e: DragEvent) { if (hasFiles(e) && !chat.blocked) { e.preventDefault(); drag++; } }
  function dragOver(e: DragEvent) { if (hasFiles(e)) e.preventDefault(); }
  function dragLeave(e: DragEvent) { if (hasFiles(e)) drag = Math.max(0, drag - 1); }
  function drop(e: DragEvent) {
    if (!hasFiles(e)) return;
    e.preventDefault(); drag = 0;
    if (!chat.blocked) composer?.addFiles([...(e.dataTransfer?.files ?? [])]);
  }
  function openSearch() { chat.openSearch(); chOpen = false; }
  function closeSearch() { chat.closeSearch(); ppOpen = false; composer?.focus(); }
  function key(e: KeyboardEvent) {
    if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && (e.key === 'k' || e.key === 'f')) { e.preventDefault(); openSearch(); return; }   // Ctrl+K / Ctrl+F
    if (e.key === 'Escape') { if (chat.search.open) closeSearch(); else if (chOpen || ppOpen) chOpen = ppOpen = false; }
  }
</script>

<svelte:window onkeydown={key} />
<div class="chat" role="region" aria-label={t('chat.title')}>
  <aside class="side l" class:open={chOpen} aria-label={t('chat.channels')}>
    <div class="drawer-head"><b>{t('chat.channels')}</b><button class="icon-btn" onclick={() => (chOpen = false)} aria-label={t('chat.channels_close')}><Icon name="x" size={18} /></button></div>
    <ChannelList {chat} onpick={() => (chOpen = false)} />
  </aside>

  <section class="main" ondragenter={dragEnter} ondragover={dragOver} ondragleave={dragLeave} ondrop={drop} aria-label={chat.ch?.name ?? t('chat.title')}>
    <ChatHeader {chat} onchannels={() => { chOpen = true; ppOpen = false; }} onpeople={() => { ppOpen = true; chOpen = false; }} onsearch={() => (chat.search.open ? closeSearch() : openSearch())} />
    {#if chat.modErr}<p class="senderr" role="alert">{chat.modErr}</p>{/if}
    <PinnedBanner {chat} />
    <MessageList {chat} {onreply} />
    <Composer bind:this={composer} {chat} />
    {#if drag > 0}<div class="drop" aria-hidden="true"><Icon name="image-plus" size={30} /><span>{t('chat.drop')}</span></div>{/if}
  </section>

  <aside class="side r" class:open={ppOpen || chat.search.open} class:searching={chat.search.open} aria-label={chat.search.open ? t('chat.search_panel') : t('chat.people_aria')}>
    {#if chat.search.open}
      <SearchPanel {chat} onclose={closeSearch} />
    {:else}
      <div class="drawer-head"><b>{t('chat.people')}</b><button class="icon-btn" onclick={() => (ppOpen = false)} aria-label={t('common.close')}><Icon name="x" size={18} /></button></div>
      <People {chat} onmention={(n) => { ppOpen = false; composer?.mention(n); }} />
    {/if}
  </aside>
  {#if chOpen || (ppOpen && !chat.search.open)}<div class="scrim" role="presentation" onclick={() => { chOpen = ppOpen = false; }}></div>{/if}
</div>
<ModDialogs {chat} />

<style>
  .chat { display: flex; overflow: hidden; height: calc(100dvh - var(--header-h)); min-height: 360px; background: var(--s0); font-family: var(--font-ui), 'Noto Color Emoji', 'Apple Color Emoji', 'Segoe UI Emoji', sans-serif; position: relative; }
  .side { flex: none; overflow-y: auto; background: var(--s1); padding: 8px 10px; box-sizing: border-box; overscroll-behavior: contain; }
  .side.l { width: 250px; border-right: var(--border-w) solid var(--border); }
  .side.r { width: 250px; border-left: var(--border-w) solid var(--border); padding: 8px 12px; }
  .main { position: relative; flex: 1; min-width: 0; display: flex; flex-direction: column; background: var(--s0); }
  .senderr { color: var(--fault); font-size: 0.84rem; margin: 6px 20px 0; flex: none; }
  .drop { position: absolute; inset: 8px; z-index: 30; display: grid; place-content: center; justify-items: center; gap: 8px; border: 2px dashed var(--accent-3); border-radius: 16px; background: color-mix(in srgb, var(--s0) 82%, transparent); color: var(--t1); font-weight: 600; pointer-events: none; }
  .drawer-head { display: none; align-items: center; justify-content: space-between; padding: 0 0 6px 6px; }
  .scrim { display: none; }
  @media (max-width: 1099px) {
    .side.r { position: absolute; z-index: 40; right: 0; top: 0; bottom: 0; width: min(300px, 86vw); transform: translateX(100%); visibility: hidden; transition: transform var(--d3) var(--ease), visibility 0s var(--d3); box-shadow: var(--shadow-2); }
    .side.r.open { transform: none; visibility: visible; transition: transform var(--d3) var(--ease); }
    .side.r .drawer-head { display: flex; }
    .scrim { display: block; position: absolute; inset: 0; z-index: 35; background: rgba(0, 0, 0, 0.45); }
  }
  @media (max-width: 720px) {
    .side.r.searching { width: 100%; max-width: none; z-index: 45; }
    .chat { height: calc(100dvh - var(--header-h) - 60px - env(safe-area-inset-bottom)); }
    .side.l { position: absolute; z-index: 40; left: 0; top: 0; bottom: 0; width: min(300px, 86vw); transform: translateX(-100%); visibility: hidden; transition: transform var(--d3) var(--ease), visibility 0s var(--d3); box-shadow: var(--shadow-2); }
    .side.l.open { transform: none; visibility: visible; transition: transform var(--d3) var(--ease); }
    .side.l .drawer-head { display: flex; }
    .senderr { margin: 6px 8px 0; }
  }
</style>
