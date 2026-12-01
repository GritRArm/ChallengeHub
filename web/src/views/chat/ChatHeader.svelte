<!--
  ChatHeader.svelte
  Shows: the top of the message column: channel name and "challenge · N people", Locked / Slow mode / Archived marks, the Pinned
         messages button with its count, a search button, and (teacher) the teacher tools menu: lock, slow mode, muted people. On narrow screens it
         also has the buttons that open the channel list and the people list.
  API data: none of its own (ChatState.ch from GET /api/channels; people count from the members list).
-->
<script lang="ts">
  import Icon from '../../lib/components/Icon.svelte';
  import Popover from '../../shell/Popover.svelte';
  import { t } from '../../lib/i18n.svelte';
  import { session } from '../../lib/session.svelte';
  import type { ChatState } from './state.svelte';

  let { chat, onchannels, onpeople, onsearch }: { chat: ChatState; onchannels: () => void; onpeople: () => void; onsearch: () => void } = $props();
  const SLOW = [0, 10, 30, 60];
  const ch = $derived(chat.ch);
  const title = $derived(ch ? session.challenges.find((c) => c.slug === ch.challenge)?.title ?? '' : '');
  const sub = $derived(ch ? (title ? t('chat.sub', { title, n: chat.members.length }) : t('chat.sub_plain', { n: chat.members.length })) : '');
  const label = $derived(ch ? (ch.kind === 'group' ? `group · ${ch.name.replace(/^group-/, '')}` : ch.name) : '…');
</script>

<div class="head">
  <button class="icon-btn only-narrow" onclick={onchannels} aria-label={t('chat.channels_open')}><Icon name="menu" size={19} /></button>
  <Icon name={ch?.kind === 'announcements' ? 'megaphone' : ch?.kind === 'group' ? 'users' : 'hash'} size={19} />
  <h2 class="ellipsis">{label}</h2>
  <span class="faint sub ellipsis">{sub}</span>
  {#if ch?.locked || ch?.slow_mode_s || ch?.frozen}
    <span class="states">
      {#if ch.locked}<span class="chip wait" data-testid="chat-locked"><Icon name="lock" size={11} />{t('chat.locked')}</span>{/if}
      {#if ch.slow_mode_s}<span class="chip wait" data-testid="chat-slow"><Icon name="timer" size={11} />{t('chat.slow', { n: ch.slow_mode_s })}</span>{/if}
      {#if ch.frozen}<span class="chip grey">{t('chat.archived')}</span>{/if}
    </span>
  {/if}
  <span class="spacer"></span>
  {#if ch && (ch.pinned_count || chat.view === 'pins')}
    <button class="icon-btn pinbtn" class:on={chat.view === 'pins'} onclick={() => chat.togglePins()} aria-pressed={chat.view === 'pins'} aria-label={t('chat.pinned_view')} data-tip={t('chat.pinned_view')} data-testid="chat-pins"><Icon name="pin" size={18} />{#if ch.pinned_count}<b class="num">{ch.pinned_count}</b>{/if}</button>
  {/if}
  <button class="icon-btn" class:on={chat.search.open} onclick={onsearch} aria-label={t('chat.search')} aria-pressed={chat.search.open} data-tip={t('chat.search_tip')} data-testid="chat-search"><Icon name="search" size={18} /></button>
  {#if chat.isTeacher && ch}
    <Popover align="end" label={t('chat.mod.tools')}>
      {#snippet trigger()}<span class="icon-btn" data-testid="chat-mod" data-tip={t('chat.mod.tools')}><Icon name="shield" size={18} /></span>{/snippet}
      {#snippet children(close)}
        <button class="mi" onclick={() => { close(); void chat.setLock(!ch.locked); }}><Icon name="lock" size={14} />{ch.locked ? t('chat.mod.unlock') : t('chat.mod.lock')}</button>
        <div class="mh">{t('chat.mod.slow')}</div>
        <div class="slow" role="group" aria-label={t('chat.mod.slow')}>
          {#each SLOW as n (n)}<button class="sl" class:on={(ch.slow_mode_s ?? 0) === n} aria-pressed={(ch.slow_mode_s ?? 0) === n} onclick={() => { close(); void chat.setSlow(n); }}>{n ? t('chat.mod.slow_n', { n }) : t('chat.mod.slow_0')}</button>{/each}
        </div>
        <button class="mi" onclick={() => { close(); void chat.openMutes(); }}><Icon name="ban" size={14} />{t('chat.mod.mutes')}</button>
      {/snippet}
    </Popover>
  {/if}
  <button class="icon-btn only-narrow2" onclick={onpeople} aria-label={t('chat.people_open')} data-tip={t('chat.people_open')}><Icon name="users" size={18} /></button>
</div>

<style>
  .head { display: flex; align-items: center; gap: 10px; padding: 10px 16px 10px 20px; border-bottom: 1px solid var(--border); min-height: 56px; box-sizing: border-box; flex: none; color: var(--t2); }
  h2 { font-size: 1.05rem; color: var(--t1); margin: 0; flex: 0 1 auto; }
  .sub { font-size: 0.84rem; min-width: 0; flex: 0 1 auto; }
  .states { display: flex; gap: 6px; } .states .chip { gap: 4px; }
  .icon-btn.on { background: var(--accent-1); color: var(--accent-5); }
  .pinbtn { width: auto; min-width: 36px; padding: 0 8px; gap: 4px; display: inline-flex; align-items: center; } .pinbtn b { font-size: 0.8rem; } .pinbtn.on { background: var(--accent-1); color: var(--accent-5); }
  .mi { all: unset; display: flex; align-items: center; gap: 8px; width: 100%; box-sizing: border-box; padding: 8px 12px; border-radius: var(--radius-sm); cursor: pointer; font-size: 0.92rem; color: var(--t1); } .mi:hover, .mi:focus-visible { background: var(--accent-1); }
  .mh { padding: 8px 12px 4px; color: var(--t3); font-size: 0.74rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; }
  .slow { display: flex; gap: 4px; flex-wrap: wrap; padding: 0 8px 8px; }
  .sl { all: unset; cursor: pointer; padding: 4px 10px; border-radius: var(--radius-pill); border: 1px solid var(--border-strong); font-size: 0.84rem; color: var(--t2); } .sl:hover { color: var(--t1); background: var(--s2); } .sl.on { background: var(--accent-1); border-color: var(--accent-3); color: var(--t1); } .sl:focus-visible { outline: 2px solid var(--accent-3); }
  .only-narrow { display: none; } .only-narrow2 { display: none; }
  @media (max-width: 1099px) { .only-narrow2 { display: inline-grid; } }
  @media (max-width: 720px) { .only-narrow { display: inline-grid; } .sub { display: none; } .head { padding: 6px 8px; gap: 6px; } }
</style>
