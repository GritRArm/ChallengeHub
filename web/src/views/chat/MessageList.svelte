<!--
  MessageList.svelte
  Shows: the scrolling message area of the open channel: "show earlier messages", day dividers, grouped messages, system lines, the
         Pinned view (click a pin to jump to it), the "back to the latest" and "new messages" buttons, loading and empty states.
         It tells the chat state when the reader is at the bottom (so messages are marked read only when seen).
  API data: none of its own (ChatState holds the messages).
-->
<script lang="ts">
  import { onMount } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import Avatar from '../../lib/components/Avatar.svelte';
  import { t } from '../../lib/i18n.svelte';
  import { dayTime } from '../../lib/format';
  import MessageItem from './MessageItem.svelte';
  import { rows } from './text';
  import type { ChatState } from './state.svelte';
  import type { Message } from '../../lib/api/types';

  let { chat, onreply }: { chat: ChatState; onreply: (m: Message) => void } = $props();
  let el = $state<HTMLDivElement>();
  const list = $derived(rows(chat.messages));

  onMount(() => {
    chat.scroller = {
      toBottom: (smooth = false) => el?.scrollTo({ top: el.scrollHeight, behavior: smooth ? 'smooth' : 'auto' }),
      to: (id) => el?.querySelector(`[data-mid="${id}"]`)?.scrollIntoView({ block: 'center' }),
      nearBottom: () => !!el && el.scrollHeight - el.scrollTop - el.clientHeight < 160,
    };
    return () => { chat.scroller = null; };
  });
  let lastTop = 0;
  function onScroll() {
    if (!el) return;
    const near = el.scrollHeight - el.scrollTop - el.clientHeight < 40;
    if (near !== chat.atBottom && chat.view === 'chat') chat.setAtBottom(near);
    const up = el.scrollTop < lastTop;                                     // only the reader scrolling up loads older messages
    lastTop = el.scrollTop;
    if (up && el.scrollTop < 80 && chat.view === 'chat' && chat.more && !chat.loadingOlder && !chat.loading) void older();
  }
  /** Keep the reader's place when older messages are put above. */
  async function older() {
    if (!el) return;
    const h = el.scrollHeight, top = el.scrollTop;
    await chat.older();
    requestAnimationFrame(() => { if (el) el.scrollTop = top + (el.scrollHeight - h); });
  }
  function latest() { void chat.open(chat.active); }
  function toBottom() { chat.scroller?.toBottom(true); chat.setAtBottom(true); }
  // the tab becomes visible again: whatever is on screen at the bottom counts as read
  function onVis() { if (!document.hidden) chat.markRead(); }
</script>

<svelte:document onvisibilitychange={onVis} />
<div class="wrap">
  {#if chat.detached && chat.view === 'chat'}<button class="pill latest" onclick={latest}><Icon name="arrow-down" size={14} />{t('chat.latest')}</button>
  {:else if chat.newBelow && chat.view === 'chat'}<button class="pill latest" onclick={toBottom}><Icon name="arrow-down" size={14} />{t('chat.new_below')}</button>{/if}
  <div class="list" bind:this={el} onscroll={onScroll} role="log" aria-live="polite" aria-relevant="additions" aria-label={chat.ch?.name ?? t('chat.title')}>
    {#if chat.view === 'pins'}
      {#if !chat.pins.length}
        <div class="empty"><div class="ico"><Icon name="pin" size={22} /></div><h3>{t('chat.pins_empty')}</h3></div>
      {:else}
        <ul class="pinlist" aria-label={t('chat.pinned_view')}>
          {#each chat.pins as m (m.id)}
            <li class="pin glass">
              <Avatar name={m.author.name} size={32} src={m.author.avatar} />
              <button class="pj" onclick={() => chat.jump(m.id)} aria-label={t('chat.jump')}>
                <span class="pmeta"><b>{m.author.name}</b><span class="faint">{dayTime(m.at)}</span></span>
                <span class="pt">{m.text || (m.photos?.length ? t('chat.pinned_photo') : '')}</span>
                <span class="faint jt"><Icon name="arrow-right" size={12} />{t('chat.jump')}</span>
              </button>
              {#if chat.isTeacher && !chat.ch?.frozen}<button class="icon-btn sm" onclick={() => chat.pinMsg(m, false)} aria-label={t('chat.unpin')} data-tip={t('chat.unpin')}><Icon name="x" size={14} /></button>{/if}
            </li>
          {/each}
        </ul>
      {/if}
    {:else if chat.loading}
      {#each [0, 1, 2, 3] as i (i)}<div class="sk"><span class="sk-av"></span><span class="sk-l" style:width="{60 + i * 8}%"></span></div>{/each}
    {:else if !chat.messages.length}
      <div class="empty"><div class="ico"><Icon name="message-square" size={22} /></div><h3>{t('chat.empty_title')}</h3><p>{t('chat.empty_body')}</p></div>
    {:else}
      {#if chat.more}<button class="older" onclick={older} disabled={chat.loadingOlder}>{chat.loadingOlder ? t('chat.loading') : t('chat.older')}</button>{/if}
      {#each list as r (r.key)}
        {#if r.kind === 'day'}
          <div class="day" role="separator"><span>{r.label}</span></div>
        {:else}
          <MessageItem {chat} m={r.m} grouped={r.grouped} {onreply} />
        {/if}
      {/each}
    {/if}
  </div>
</div>

<style>
  .wrap { position: relative; flex: 1; min-height: 0; display: flex; flex-direction: column; }
  .list { flex: 1; min-height: 0; overflow-y: auto; padding: 18px 12px 8px 20px; overscroll-behavior: contain; display: flex; flex-direction: column; gap: 2px; }
  .list > :global(*) { flex: none; }
  .day { display: flex; align-items: center; gap: 10px; margin: 14px 0 10px; color: var(--t3); font-size: 0.78rem; }
  .day::before, .day::after { content: ''; flex: 1; height: 1px; background: var(--border); }
  .pill { all: unset; cursor: pointer; position: absolute; z-index: 4; left: 50%; transform: translateX(-50%); bottom: 12px; display: inline-flex; align-items: center; gap: 6px; padding: 6px 14px; border-radius: var(--radius-pill); background: var(--accent-3); color: var(--accent-ink); font-size: 0.84rem; font-weight: 600; box-shadow: var(--shadow-2); }
  .pill:focus-visible { outline: 2px solid var(--accent-5); outline-offset: 2px; }
  .older { all: unset; cursor: pointer; align-self: center; padding: 5px 14px; margin-bottom: 6px; border-radius: var(--radius-pill); border: 1px solid var(--border-strong); color: var(--t2); font-size: 0.84rem; }
  .older:hover { color: var(--t1); background: var(--accent-1); } .older:focus-visible { outline: 2px solid var(--accent-3); }
  .pinlist { list-style: none; margin: 0; padding: 4px 8px; display: flex; flex-direction: column; gap: 8px; }
  .pin { display: flex; align-items: flex-start; gap: 10px; padding: 10px 12px; border-radius: var(--radius-md); }
  .pj { all: unset; cursor: pointer; flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 3px; } .pj:focus-visible { outline: 2px solid var(--accent-3); }
  .pmeta { display: flex; gap: 8px; align-items: baseline; } .pt { overflow-wrap: anywhere; white-space: pre-wrap; font-size: 0.94rem; } .jt { display: inline-flex; align-items: center; gap: 4px; font-size: 0.78rem; }
  .icon-btn.sm { width: 28px; height: 28px; }
  .sk { display: flex; align-items: center; gap: 10px; padding: 8px 10px; } .sk-av { width: 38px; height: 38px; border-radius: 50%; background: var(--s2); } .sk-l { height: 30px; border-radius: 8px; background: var(--s2); }
  @media (max-width: 720px) { .list { padding: 14px 4px 6px 8px; } }
</style>
