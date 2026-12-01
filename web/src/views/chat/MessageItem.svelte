<!--
  MessageItem.svelte
  Shows: one chat line: avatar, name and role, time, "edited" mark, the reply quote, the text (bold, code, links, @mentions),
         photos, reaction pills with "+" (full emoji picker), and the hover toolbar: react, reply, edit (author, 15 min), pin,
         edit history, mute author and delete (teacher), delete (author). Removed messages and automatic messages are plain lines.
  API data: none of its own: it calls the ChatState methods (react, saveEdit, pinMsg, openHist, openMute, delAsk, jump).
-->
<script lang="ts">
  import { tick } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import Avatar from '../../lib/components/Avatar.svelte';
  import { hasText, t } from '../../lib/i18n.svelte';
  import { clock } from '../../lib/format';
  import type { Message } from '../../lib/api/types';
  import Photos from './Photos.svelte';
  import { emojiOnly, emojiShow, segs, sysText } from './text';
  import type { ChatState } from './state.svelte';

  let { chat, m, grouped = false, onreply }: { chat: ChatState; m: Message; grouped?: boolean; onreply: (m: Message) => void } = $props();

  const meName = $derived(chat.me?.nickname ?? '');
  const mine = $derived(!!chat.me && m.author.id === chat.me.id);
  const big = $derived(emojiOnly(m.text) && !m.photos?.length);
  let picking = $state(false);
  let EmojiPicker = $state<typeof import('./EmojiPicker.svelte').default | null>(null);
  let pickBtn = $state<HTMLButtonElement>();
  let plusBtn = $state<HTMLButtonElement>();
  let anchor = $state<HTMLElement | null>(null);
  let tap = $state(false);                                // touch: tap a message to show its tools
  let draft = $state('');
  let editEl = $state<HTMLTextAreaElement>();
  const editing = $derived(chat.editing === m.id);

  async function pick(from: HTMLElement | undefined) {
    anchor = from ?? null;
    picking = !picking;
    if (picking && !EmojiPicker) EmojiPicker = (await import('./EmojiPicker.svelte')).default;
  }
  function react(e: string) { picking = false; void chat.react(m, e); }
  $effect(() => {
    if (editing) { draft = m.text; void tick().then(() => { editEl?.focus(); editEl?.setSelectionRange(draft.length, draft.length); growEdit(); }); }
  });
  function growEdit() { if (editEl) { editEl.style.height = 'auto'; editEl.style.height = Math.min(220, editEl.scrollHeight) + 'px'; } }
  function editKey(e: KeyboardEvent) {
    if (e.key === 'Escape') { e.preventDefault(); chat.editing = null; }
    else if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); void chat.saveEdit(m, draft); }
  }
  function rowClick(e: MouseEvent) {
    if (!matchMedia('(hover: none)').matches) return;
    if ((e.target as HTMLElement).closest('button, a, textarea')) return;
    tap = !tap;
  }
  const replyText = $derived(m.reply_to ? (m.reply_to.deleted ? t('chat.reply_gone') : m.reply_to.text || t('chat.reply_photo')) : '');
</script>

{#if m.system}
  <div class="sys" data-mid={m.id}><Icon name={(m.system.kind ?? '').includes('final') ? 'trophy' : 'info'} size={14} /><span>{sysText(m, hasText)}</span><span class="faint">{clock(m.at)}</span></div>
{:else if m.deleted}
  <div class="sys faint" data-mid={m.id}>{t('chat.deleted')}</div>
{:else}
  <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
  <div class="msg" class:grp={grouped} class:mine class:ment={m.mentions_me} class:pinned={m.pinned} class:flash={chat.flash === m.id} class:tap class:picking data-mid={m.id} onclick={rowClick}>
    {#if !grouped}<Avatar name={m.author.name} size={38} src={m.author.avatar} />{:else}<span class="gut"><span class="at faint">{clock(m.at)}</span></span>{/if}
    <div class="mb">
      {#if m.reply_to}
        <button type="button" class="quote" onclick={() => chat.jump(m.reply_to!.id)} aria-label={t('chat.jump')}><Icon name="reply" size={12} />{t('chat.reply_to', { name: m.reply_to.author || '…' })}<span class="ellipsis">{replyText}</span></button>
      {/if}
      {#if !grouped}
        <div class="meta"><b>{m.author.name}</b>{#if m.author.role !== 'student'}<span class="role chip accent">{t(`role.${m.author.role}`)}</span>{/if}<span class="faint">{clock(m.at)}{#if m.edited}{#if chat.isTeacher}<button type="button" class="edmark" onclick={() => chat.openHist(m)} data-tip={t('chat.history')}> · {t('chat.edited')}</button>{:else}<span class="edmark"> · {t('chat.edited')}</span>{/if}{/if}</span>{#if m.pinned}<span class="pinmark" data-testid="pinned-mark"><Icon name="pin" size={11} />{t('chat.pinned')}</span>{/if}</div>
      {/if}
      {#if editing}
        <div class="edit">
          <textarea bind:this={editEl} bind:value={draft} rows="1" aria-label={t('chat.edit_label')} onkeydown={editKey} oninput={growEdit} maxlength="4000"></textarea>
          <div class="ebar"><span class="faint">{t('chat.edit_hint')}</span><span class="spacer"></span><button class="btn sm ghost" onclick={() => (chat.editing = null)}>{t('common.cancel')}</button><button class="btn sm primary" onclick={() => chat.saveEdit(m, draft)} disabled={!draft.trim()}>{t('chat.edit_save')}</button></div>
        </div>
      {:else if m.text}
        <p class="txt" class:big>{#each segs(m.text) as s}{#if s.k === 'b'}<b>{s.v}</b>{:else if s.k === 'c'}<code>{s.v}</code>{:else if s.k === 'm'}<span class="mention" class:me={s.v.slice(1).toLowerCase() === meName.toLowerCase() || s.v === '@everyone'}>{s.v}</span>{:else if s.k === 'l'}<a href={s.v} target="_blank" rel="noopener noreferrer">{s.v}</a>{:else}{s.v}{/if}{/each}{#if grouped && m.edited}<span class="edmark"> {t('chat.edited')}</span>{/if}{#if grouped && m.pinned}<span class="pinmark"><Icon name="pin" size={11} />{t('chat.pinned')}</span>{/if}</p>
      {/if}
      {#if m.photos?.length}<Photos photos={m.photos} who={m.author.name} />{/if}
      {#if Object.keys(m.reactions).length}
        <div class="rx">
          {#each Object.entries(m.reactions) as [r, v] (r)}
            <button type="button" class="rpill" class:me={v.me} onclick={() => chat.react(m, r)} aria-pressed={v.me} aria-label={t('chat.reaction_pill', { emoji: r, n: v.n, who: t(v.me ? 'chat.reaction_mine' : 'chat.reaction_other') })} disabled={!!chat.ch?.frozen}><span class="em">{emojiShow(r)}</span><span class="num">{v.n}</span></button>
          {/each}
          {#if !chat.ch?.frozen}<button type="button" class="rpill add" bind:this={plusBtn} onclick={() => pick(plusBtn)} aria-label={t('chat.add_reaction')} aria-expanded={picking} aria-haspopup="dialog">+<Icon name="smile" size={14} /></button>{/if}
        </div>
      {/if}
    </div>
    {#if !editing}
      <div class="tools" role="toolbar" aria-label={t('chat.msg_tools')}>
        {#if !chat.ch?.frozen}<button class="tool" bind:this={pickBtn} onclick={() => pick(pickBtn)} aria-label={t('chat.react')} data-tip={t('chat.react')} aria-expanded={picking} aria-haspopup="dialog"><Icon name="smile" size={17} /></button>{/if}
        {#if !chat.blocked}<button class="tool" onclick={() => onreply(m)} aria-label={t('chat.reply')} data-tip={t('chat.reply')}><Icon name="reply" size={17} /></button>{/if}
        {#if chat.canEdit(m)}<button class="tool" onclick={() => (chat.editing = m.id)} aria-label={t('chat.edit')} data-tip={t('chat.edit')} data-testid="msg-edit"><Icon name="pencil" size={16} /></button>{/if}
        {#if chat.isTeacher}
          {#if !chat.ch?.frozen}<button class="tool" onclick={() => chat.pinMsg(m, !m.pinned)} aria-label={m.pinned ? t('chat.unpin') : t('chat.pin')} data-tip={m.pinned ? t('chat.unpin') : t('chat.pin')} data-testid="msg-pin"><Icon name={m.pinned ? 'pin-off' : 'pin'} size={17} /></button>{/if}
          {#if m.edited}<button class="tool" onclick={() => chat.openHist(m)} aria-label={t('chat.history')} data-tip={t('chat.history')} data-testid="msg-history"><Icon name="clock" size={17} /></button>{/if}
          {#if m.author.role !== 'teacher'}<button class="tool" onclick={() => chat.openMute(m)} aria-label={t('chat.mod.mute')} data-tip={t('chat.mod.mute_title', { name: m.author.name })} data-testid="msg-mute"><Icon name="ban" size={17} /></button>{/if}
        {/if}
        {#if chat.canDelete(m)}<button class="tool danger" onclick={() => (chat.delAsk = { m, busy: false, err: '' })} aria-label={t('chat.delete')} data-tip={t('chat.delete')} data-testid="msg-delete"><Icon name="trash-2" size={17} /></button>{/if}
      </div>
    {/if}
    {#if picking && EmojiPicker}<EmojiPicker {anchor} onpick={react} onclose={() => (picking = false)} />{/if}
  </div>
{/if}

<style>
  .msg { position: relative; display: grid; grid-template-columns: 38px minmax(0, 1fr); gap: 12px; padding: 8px 10px; border-radius: 10px; font-family: var(--font-ui), 'Noto Color Emoji', 'Apple Color Emoji', 'Segoe UI Emoji', sans-serif; }
  .msg.grp { padding-top: 1px; padding-bottom: 1px; }
  .msg:hover, .msg.picking, .msg.tap { background: var(--accent-1); }
  .gut { width: 38px; display: grid; place-items: center; } .at { font-size: 0.68rem; opacity: 0; } .msg:hover .at { opacity: 1; }
  .meta { display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; } .meta b { font-size: 0.97rem; } .meta .faint { font-size: 0.78rem; }
  .role { height: 18px; font-size: 0.7rem; align-self: center; padding: 0 7px; }
  .txt { margin: 2px 0 0; line-height: 1.5; font-size: 0.96rem; color: var(--t1); overflow-wrap: anywhere; white-space: pre-wrap; }
  .txt.big { font-size: 2.1rem; line-height: 1.25; }
  .txt code { background: var(--s3); padding: 1px 5px; border-radius: 4px; font-size: 0.86em; font-family: var(--font-mono); }
  .txt a { text-decoration: underline; text-underline-offset: 2px; word-break: break-all; }
  .mention { color: var(--accent-5); background: var(--accent-1); padding: 1px 5px; border-radius: 5px; font-weight: 560; }
  .mention.me { background: var(--accent-2); color: var(--t1); }
  .quote { all: unset; box-sizing: border-box; cursor: pointer; display: flex; align-items: center; gap: 6px; max-width: 100%; margin: 0 0 3px; color: var(--t3); font-size: 0.8rem; }
  .quote:hover { color: var(--t1); } .quote:focus-visible { outline: 2px solid var(--accent-3); border-radius: 4px; } .quote .ellipsis { color: var(--t2); }
  .rx { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 7px; }
  .rpill { all: unset; box-sizing: border-box; cursor: pointer; display: inline-flex; align-items: center; gap: 5px; height: 26px; padding: 0 9px; border-radius: var(--radius-pill); background: var(--s2); border: 1px solid var(--border); color: var(--t2); font-size: 0.84rem; }
  .rpill .em { font-size: 1.02rem; line-height: 1; }
  .rpill:hover:not(:disabled) { border-color: var(--border-strong); color: var(--t1); }
  .rpill.me { background: var(--accent-1); border-color: var(--accent-2); color: var(--t1); }
  .rpill:disabled { cursor: default; } .rpill:focus-visible { outline: 2px solid var(--accent-3); }
  .tools { position: absolute; right: 12px; top: -16px; display: none; gap: 2px; padding: 3px; border-radius: 10px; background: var(--s2); border: 1px solid var(--border-strong); box-shadow: 0 6px 20px rgba(0, 0, 0, 0.35); z-index: 3; }
  .msg:hover .tools, .msg:focus-within .tools, .msg.tap .tools, .msg.picking .tools { display: flex; }
  .tool { all: unset; box-sizing: border-box; cursor: pointer; width: 32px; height: 32px; display: inline-grid; place-items: center; border-radius: 8px; color: var(--t2); }
  .tool:hover { background: var(--accent-1); color: var(--t1); } .tool.danger { color: var(--fault); } .tool:focus-visible { outline: 2px solid var(--accent-3); }
  .sys { display: flex; align-items: center; gap: 8px; padding: 6px 10px; color: var(--t2); font-size: 0.86rem; }
  .msg.ment { box-shadow: inset 3px 0 0 var(--accent-3); background: var(--accent-1); }
  .msg.pinned { box-shadow: inset 3px 0 0 var(--wait); }
  .msg.flash { animation: flash 2.2s ease-out; } @keyframes flash { from { background: var(--accent-2); } }
  .pinmark, .edmark { font-size: 0.74rem; color: var(--t3); } .pinmark { display: inline-flex; align-items: center; gap: 3px; color: var(--wait); margin-left: 6px; }
  button.edmark { all: unset; cursor: pointer; font-size: 0.78rem; color: var(--t3); text-decoration: underline dotted; } button.edmark:focus-visible { outline: 2px solid var(--accent-3); }
  .edit { margin-top: 4px; padding: 8px; border-radius: 10px; background: var(--s1); border: 1px solid var(--accent-3); }
  .edit textarea { width: 100%; box-sizing: border-box; resize: none; border: 0; background: transparent; outline: none; line-height: 1.45; font-size: 0.96rem; max-height: 220px; }
  .ebar { display: flex; align-items: center; gap: 8px; padding-top: 6px; font-size: 0.78rem; }
  @media (max-width: 720px) { .msg { gap: 10px; padding: 6px 6px; } .tools { right: 6px; } .txt.big { font-size: 1.8rem; } }
</style>
