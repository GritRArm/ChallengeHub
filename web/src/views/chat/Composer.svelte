<!--
  Composer.svelte
  Shows: the message box at the bottom of the chat page: photo tray (add by button, paste or drag and drop; up to 4, 10 MB each),
         emoji button (full picker), @mention suggestions (arrow keys, Tab or Enter), reply bar, slow-mode and lock notes.
         Enter sends, Shift+Enter makes a new line. A draft is kept per channel while you switch channels.
  API data: POST /api/channels/{id}/attachments (one raw image per request) through chatX.uploadPhoto, then api.send with the photo ids.
-->
<script lang="ts">
  import { untrack } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import Avatar from '../../lib/components/Avatar.svelte';
  import { isMock } from '../../lib/api';
  import { chatX } from '../../lib/api/client';
  import type { ChatPhoto } from '../../lib/api/types';
  import { t } from '../../lib/i18n.svelte';
  import { ui } from '../../lib/session.svelte';
  import { sizeText } from './text';
  import type { ChatState } from './state.svelte';

  let { chat }: { chat: ChatState } = $props();
  const MAX_PHOTOS = 4, MAX_BYTES = 10 * 1024 * 1024;
  type Pending = { key: number; name: string; size: number; preview: string; state: 'up' | 'ok' | 'err'; photo?: ChatPhoto; err?: string };

  let text = $state('');
  let tray = $state<Pending[]>([]);
  let pickerOpen = $state(false);
  let caret = $state(0);
  let sel = $state(0);
  let note = $state('');
  let sending = $state(false);
  let input = $state<HTMLTextAreaElement>();
  let emojiBtn = $state<HTMLButtonElement>();
  let fileInput = $state<HTMLInputElement>();
  let EmojiPicker = $state<typeof import('./EmojiPicker.svelte').default | null>(null);
  let seq = 0;
  let last = '';

  const ch = $derived(chat.ch);
  const blocked = $derived(chat.blocked);
  const readOnly = $derived(!!blocked);
  const busy = $derived(tray.some((p) => p.state === 'up'));
  const ready = $derived(tray.filter((p) => p.state === 'ok').map((p) => p.photo!));
  const canSend = $derived(!readOnly && !busy && !sending && (!!text.trim() || ready.length > 0));
  const blockedTip = $derived(blocked === 'readonly' ? t('chat.readonly') : blocked === 'locked' ? t('chat.locked_tip') : blocked === 'muted' ? t('errors.muted') : blocked === 'frozen' ? t('errors.channel_frozen') : undefined);
  const ph = $derived(readOnly ? t(blocked === 'locked' ? 'chat.locked_ph' : blocked === 'muted' ? 'chat.muted_ph' : blocked === 'frozen' ? 'chat.frozen_ph' : 'chat.readonly_ph') : t('chat.placeholder', { name: ch?.name ?? '' }));

  // ---- a draft per channel
  $effect(() => {
    const id = chat.active;
    untrack(() => {
      if (last && last !== id) chat.drafts[last] = text;
      if (last !== id) { text = chat.drafts[id] ?? ''; clearTray(); pickerOpen = false; sel = 0; queueMicrotask(grow); }
      last = id;
    });
  });
  $effect(() => { chat.drafts[chat.active] = text; });
  // a reply or an edit moves the cursor to the box
  $effect(() => { if (chat.replyTo) untrack(() => input?.focus()); });

  // ---- mentions
  const mq = $derived(/(?:^|\s)@([\p{L}\p{N}_.-]*)$/u.exec(text.slice(0, caret))?.[1]);
  const pool = $derived([
    ...(chat.isTeacher ? [{ id: -1, name: 'everyone', sub: t('chat.mention_everyone'), avatar: null as string | null }] : []),
    ...chat.members.filter((p) => p.id !== chat.me?.id).map((p) => ({ id: p.id, name: p.nickname, sub: '', avatar: p.avatar })),
  ]);
  const suggestions = $derived(mq === undefined || readOnly ? [] : pool.filter((p) => p.name.toLowerCase().startsWith(mq.toLowerCase())).slice(0, 6));
  $effect(() => { void suggestions.length; if (sel >= suggestions.length) sel = 0; });
  function pickMention(name: string) {
    const before = text.slice(0, caret).replace(/@([\p{L}\p{N}_.-]*)$/u, `@${name} `);
    const after = text.slice(caret);
    text = before + after;
    caret = before.length;
    queueMicrotask(() => { input?.focus(); input?.setSelectionRange(caret, caret); });
  }

  // ---- typing
  function track() { caret = input?.selectionStart ?? text.length; }
  function grow() { if (!input) return; input.style.height = 'auto'; input.style.height = Math.min(140, input.scrollHeight) + 'px'; }
  function onKey(e: KeyboardEvent) {
    if (suggestions.length) {
      if (e.key === 'ArrowDown') { e.preventDefault(); sel = (sel + 1) % suggestions.length; return; }
      if (e.key === 'ArrowUp') { e.preventDefault(); sel = (sel - 1 + suggestions.length) % suggestions.length; return; }
      if (e.key === 'Tab' || (e.key === 'Enter' && !e.shiftKey)) { e.preventDefault(); pickMention(suggestions[sel].name); return; }
      if (e.key === 'Escape') { e.preventDefault(); text = text.slice(0, caret).replace(/@[\p{L}\p{N}_.-]*$/u, '') + text.slice(caret); return; }
    }
    if (e.key === 'Escape' && chat.replyTo) { chat.replyTo = null; return; }
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); void send(); }
  }
  function insert(s: string) {
    const a = input?.selectionStart ?? text.length, b = input?.selectionEnd ?? a;
    text = text.slice(0, a) + s + text.slice(b);
    caret = a + s.length;
    queueMicrotask(() => { input?.setSelectionRange(caret, caret); grow(); });
  }
  async function openPicker() {
    pickerOpen = !pickerOpen;
    if (pickerOpen && !EmojiPicker) EmojiPicker = (await import('./EmojiPicker.svelte')).default;
  }
  function closePicker() { pickerOpen = false; input?.focus(); }

  // ---- photos
  function clearTray() { for (const p of tray) URL.revokeObjectURL(p.preview); tray = []; note = ''; }
  function removePhoto(key: number) {
    const p = tray.find((x) => x.key === key);
    if (p) URL.revokeObjectURL(p.preview);
    tray = tray.filter((x) => x.key !== key);
    note = '';
  }
  export function addFiles(files: File[]) {
    if (readOnly) return;
    note = '';
    for (const f of files) {
      if (!(f.type.startsWith('image/') || /\.(jpe?g|png|webp|gif|heic|heif|avif)$/i.test(f.name))) { note = t('chat.photo_type', { name: f.name || 'file' }); continue; }
      if (tray.length >= MAX_PHOTOS) { note = t('chat.photo_max', { n: MAX_PHOTOS }); break; }
      if (f.size > MAX_BYTES) { note = t('chat.photo_big', { name: f.name || 'photo', mb: MAX_BYTES >> 20 }); continue; }
      const item: Pending = { key: ++seq, name: f.name || 'photo', size: f.size, preview: URL.createObjectURL(f), state: 'up' };
      tray = [...tray, item];
      void upload(item.key, f);
    }
  }
  async function upload(key: number, f: File) {
    const set = (p: Partial<Pending>) => { tray = tray.map((x) => (x.key === key ? { ...x, ...p } : x)); };
    try {
      const photo: ChatPhoto = isMock ? { id: key, w: 640, h: 480, bytes: f.size, url: tray.find((x) => x.key === key)?.preview ?? '', thumb: tray.find((x) => x.key === key)?.preview ?? '' } : await chatX.uploadPhoto(chat.active, f);
      set({ state: 'ok', photo });
    } catch (e) {
      const msg = (e as Error).message;
      set({ state: 'err', err: msg });
      note = t('chat.photo_failed', { name: f.name || 'photo', why: msg });
      setTimeout(() => removePhoto(key), 4000);
    }
  }
  function onPaste(e: ClipboardEvent) {
    const files = [...(e.clipboardData?.files ?? [])].filter((f) => f.type.startsWith('image/'));
    if (files.length) { e.preventDefault(); addFiles(files); }
  }
  function onPick(e: Event) {
    const el = e.currentTarget as HTMLInputElement;
    addFiles([...(el.files ?? [])]);
    el.value = '';
  }

  async function send() {
    if (!canSend) return;
    sending = true;
    const ok = await chat.send(text, ready);
    sending = false;
    if (ok) { text = ''; chat.drafts[chat.active] = ''; for (const p of tray) URL.revokeObjectURL(p.preview); tray = []; note = ''; queueMicrotask(grow); input?.focus(); }
  }
  export function focus() { input?.focus(); }
  /** Put "@name " at the cursor (a click on a name in the people list). */
  export function mention(name: string) {
    if (readOnly) return;
    const pre = text && !/\s$/.test(text.slice(0, input?.selectionStart ?? text.length)) ? ' ' : '';
    insert(`${pre}@${name} `);
    input?.focus();
  }
</script>

<div class="composer">
  {#if chat.sendErr}<p class="senderr" role="alert">{chat.sendErr}</p>{/if}
  {#if note}<p class="senderr" role="alert">{note}</p>{/if}
  {#if chat.replyTo}
    <div class="replying"><Icon name="reply" size={13} /><span class="ellipsis">{t('chat.replying', { name: chat.replyTo.author.name })}</span><button class="icon-btn sm" onclick={() => (chat.replyTo = null)} aria-label={t('common.cancel')}><Icon name="x" size={14} /></button></div>
  {/if}
  {#if suggestions.length}
    <div class="sugg glass glass-strong" role="listbox" aria-label={t('chat.mention')}>
      {#each suggestions as s, i (s.id)}<button type="button" role="option" id="sg-{s.id}" aria-selected={i === sel} class:on={i === sel} onmousedown={(e) => { e.preventDefault(); pickMention(s.name); }}><Avatar name={s.name} size={20} src={s.avatar} />@{s.name}{#if s.sub}<span class="faint">{s.sub}</span>{/if}</button>{/each}
    </div>
  {/if}
  {#if ch?.slow_mode_s}<p class="faint slownote"><Icon name="timer" size={12} />{t('chat.slow_note', { n: ch.slow_mode_s })}</p>{/if}
  {#if tray.length}
    <ul class="tray" aria-label={t('chat.photo_add')} data-testid="photo-tray">
      {#each tray as p (p.key)}
        <li class="th" class:up={p.state === 'up'} class:err={p.state === 'err'}>
          <img src={p.preview} alt={t('chat.photo_alt_mine')} />
          {#if p.state === 'up'}<span class="spin" role="status" aria-label={t('chat.photo_uploading')}></span>{/if}
          <button type="button" class="rm" onclick={() => removePhoto(p.key)} aria-label={`${t('chat.photo_remove')}: ${p.name}`}><Icon name="x" size={13} /></button>
          <span class="sz">{sizeText(p.size)}</span>
        </li>
      {/each}
    </ul>
  {/if}
  <div class="box" class:ro={readOnly} data-tip={blockedTip}>
    <input bind:this={fileInput} type="file" accept="image/*" multiple hidden onchange={onPick} data-testid="photo-input" />
    <button type="button" class="tool" onclick={() => fileInput?.click()} disabled={readOnly || tray.length >= MAX_PHOTOS} aria-label={t('chat.photo_add')} data-tip={t('chat.photo_add_tip')}><Icon name="image-plus" size={19} /></button>
    <textarea bind:this={input} bind:value={text} rows="1" placeholder={ph} disabled={readOnly} onkeydown={onKey} oninput={() => { track(); grow(); }} onkeyup={track} onclick={track} onpaste={onPaste}
      aria-label={t('chat.message')} aria-autocomplete="list" aria-activedescendant={suggestions.length ? `sg-${suggestions[sel]?.id}` : undefined} maxlength="4000"></textarea>
    <button type="button" class="tool accent" bind:this={emojiBtn} onclick={openPicker} disabled={readOnly} aria-label={t('chat.emoji')} aria-expanded={pickerOpen} aria-haspopup="dialog" data-tip={t('chat.emoji')}><Icon name="smile" size={19} /></button>
    <button type="button" class="send" onclick={send} disabled={!canSend} aria-label={t('chat.send')}><Icon name="send" size={17} /></button>
  </div>
  <p class="hint faint">{ui.phone ? t('chat.hint_short') : t('chat.hint')}</p>
  {#if pickerOpen && EmojiPicker}<EmojiPicker anchor={emojiBtn} onpick={(e) => insert(e)} onclose={closePicker} />{/if}
</div>

<style>
  .composer { position: relative; padding: 4px 20px 12px; flex: none; }
  .box { display: flex; align-items: flex-end; gap: 6px; padding: 8px 8px 8px 8px; border-radius: 14px; background: var(--s1); border: var(--border-w) solid var(--border-strong); transition: border-color var(--d1), box-shadow var(--d1); }
  .box:focus-within { border-color: var(--accent-3); box-shadow: 0 0 0 3px var(--accent-1); }
  .box.ro { opacity: 0.6; }
  textarea { flex: 1; min-width: 0; resize: none; border: 0; background: transparent; outline: none; padding: 8px 0; line-height: 1.4; max-height: 140px; min-height: 24px; font-size: 0.97rem; font-family: var(--font-ui), 'Noto Color Emoji', 'Apple Color Emoji', 'Segoe UI Emoji', sans-serif; }
  textarea::placeholder { color: var(--t3); }
  .tool { all: unset; box-sizing: border-box; cursor: pointer; width: 36px; height: 36px; display: inline-grid; place-items: center; border-radius: 8px; color: var(--t2); flex: none; }
  .tool:hover:not(:disabled) { background: var(--accent-1); color: var(--t1); } .tool.accent { color: var(--accent-3); }
  .tool:disabled { opacity: 0.4; cursor: not-allowed; } .tool:focus-visible, .send:focus-visible { outline: 2px solid var(--accent-3); }
  .send { all: unset; box-sizing: border-box; cursor: pointer; width: 40px; height: 40px; display: grid; place-items: center; border-radius: 10px; background: var(--accent-3); color: var(--accent-ink); flex: none; }
  .send:disabled { opacity: 0.35; cursor: not-allowed; } .send:focus-visible { outline-offset: 2px; outline-color: var(--accent-5); }
  .hint { margin: 6px 0 0; font-size: 0.78rem; }
  .replying { display: flex; align-items: center; gap: 6px; padding: 2px 6px 6px; color: var(--t2); font-size: 0.84rem; }
  .icon-btn.sm { width: 28px; height: 28px; }
  .senderr { color: var(--fault); font-size: 0.84rem; margin: 0; padding: 0 6px 6px; }
  .slownote { display: flex; align-items: center; gap: 5px; font-size: 0.78rem; padding: 0 6px 6px; margin: 0; }
  .sugg { position: absolute; bottom: calc(100% - 8px); left: 20px; right: 20px; z-index: 6; padding: 4px; display: flex; flex-direction: column; border-radius: var(--radius-md); box-shadow: var(--shadow-2); max-width: 420px; }
  .sugg button { all: unset; box-sizing: border-box; cursor: pointer; display: flex; align-items: center; gap: 8px; padding: 7px 8px; border-radius: var(--radius-sm); font-size: 0.92rem; }
  .sugg button:hover, .sugg button.on { background: var(--accent-1); } .sugg .faint { margin-left: auto; font-size: 0.78rem; }
  .tray { list-style: none; margin: 0 0 8px; padding: 0; display: flex; gap: 8px; flex-wrap: wrap; }
  .th { position: relative; width: 76px; height: 76px; border-radius: 10px; overflow: hidden; border: 1px solid var(--border-strong); background: var(--s2); }
  .th img { width: 100%; height: 100%; object-fit: cover; display: block; } .th.up img { opacity: 0.5; } .th.err { border-color: var(--fault); }
  .th .rm { position: absolute; top: 3px; right: 3px; width: 22px; height: 22px; display: grid; place-items: center; border-radius: 50%; border: 0; background: rgba(6, 10, 19, 0.75); color: #fff; padding: 0; }
  .th .rm:focus-visible { outline: 2px solid var(--accent-3); }
  .th .sz { position: absolute; left: 4px; bottom: 3px; font-size: 0.68rem; padding: 0 5px; border-radius: 4px; background: rgba(6, 10, 19, 0.7); color: #E8EEF9; }
  .spin { position: absolute; inset: 0; margin: auto; width: 22px; height: 22px; border-radius: 50%; border: 2.5px solid var(--accent-2); border-top-color: var(--accent-3); animation: sp 0.8s linear infinite; }
  @keyframes sp { to { transform: rotate(360deg); } }
  @media (max-width: 720px) { .composer { padding: 4px 10px 8px; } .sugg { left: 10px; right: 10px; } .hint { display: none; } }
</style>
