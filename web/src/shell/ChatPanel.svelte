<!--
  ChatPanel.svelte
  Shows: Chat: channel tabs with unread counts, messages with @mentions, replies and 8 reactions, and the composer. Full-screen sheet on phones.
         Everyone sees the "Locked" and "Slow mode" state of a channel, the "edited" mark, pinned messages and a Pinned view (click to jump).
         Teacher only: a moderation menu in the channel header (lock, slow mode, muted people with Lift) and, on each message, pin / unpin,
         edit history and mute author (10 min, 1 h, 1 day, until lifted).
  API data: api.channels() (locked, slow_mode_s, can_post, muted, frozen, pinned_count), api.messages(channel), api.send(), api.react(), api.markRead(),
         api.people(); chatMod: POST /api/messages/{id}/pin, GET /api/channels/{id}/pins, GET /api/messages/{id}/history,
         POST /api/channels/{id}/lock, /slowmode, /mute (duration or lift), GET /api/channels/{id}/mutes.
-->
<script lang="ts">
  import { tick, untrack } from 'svelte';
  import Icon from '../lib/components/Icon.svelte';
  import Avatar from '../lib/components/Avatar.svelte';
  import { api } from '../lib/api';
  import type { Channel, ChatMute, Message, MsgHistory } from '../lib/api/types';
  import Popover from './Popover.svelte';
  import Modal from '../lib/components/Modal.svelte';
  import { toast } from '../lib/toast.svelte';
  import { hasText, t } from '../lib/i18n.svelte';
  import { session, ui } from '../lib/session.svelte';
  import { clock, dayTime } from '../lib/format';
  import { chatMod, toMessage } from '../lib/api/client';
  import { pollBus, subscribe, pollNow, type PollData } from '../lib/poll.svelte';

  let { sheet = false, onclose }: { sheet?: boolean; onclose?: () => void } = $props();
  /** server reaction kinds -> line icons */
  const REACTION_ICON: Record<string, string> = { thumbs_up: 'thumbs-up', heart: 'heart', laugh: 'smile', wow: 'zap', thanks: 'hand-heart', check: 'check', eyes: 'eye', fire: 'flame' };
  const REACTIONS = Object.keys(REACTION_ICON);

  let channels = $state<Channel[]>([]);
  let active = $state('');
  let messages = $state<Message[]>([]);
  let loading = $state(true);
  let text = $state('');
  let replyTo = $state<Message | null>(null);
  let pickerFor = $state<number | null>(null);
  let sendErr = $state('');
  let people = $state<{ id: number; name: string }[]>([]);
  let listEl: HTMLDivElement;
  let inputEl: HTMLTextAreaElement;

  // teacher moderation (H-09, H-10, H-12, H-25)
  let view = $state<'chat' | 'pins'>('chat');
  let pins = $state<Message[]>([]);
  let detached = $state(false);                       // a jumped-to page: new messages are not appended until "latest"
  let flash = $state<number | null>(null);
  let modErr = $state('');
  let hist = $state<null | { m: Message; items: MsgHistory[] | null; err: string }>(null);
  let muteAsk = $state<null | { m: Message; duration: string; global: boolean; reason: string; err: string; busy: boolean }>(null);
  let mutesOpen = $state<null | { items: ChatMute[] | null; names: Map<number, string>; err: string }>(null);
  const SLOW = [0, 10, 30, 60];
  const MUTE_FOR = ['10m', '1h', '1d', 'until_lifted'];

  const me = $derived(session.me?.nickname ?? '');
  const isTeacher = $derived(session.me?.role === 'teacher');
  const ch = $derived(channels.find((c) => c.id === active));
  /** Why the composer is off: archived, I am muted, the teacher locked it, or a read-only channel. */
  const blocked = $derived(!ch ? '' : ch.frozen ? 'frozen' : ch.muted ? 'muted' : !ch.can_post ? (ch.locked ? 'locked' : 'readonly') : '');
  const readOnly = $derived(!!blocked);
  const blockedTip = $derived(blocked === 'readonly' ? t('chat.readonly') : blocked === 'locked' ? t('chat.locked_tip') : blocked === 'muted' ? t('errors.muted') : blocked === 'frozen' ? t('errors.channel_frozen') : undefined);
  const mentionQuery = $derived(/(?:^|\s)@(\w*)$/.exec(text)?.[1]);
  const suggestions = $derived(mentionQuery === undefined ? [] : [{ id: 0, name: 'everyone' }, ...people].filter((p) => p.name.toLowerCase().startsWith(mentionQuery.toLowerCase())).slice(0, 5));

  $effect(() => { untrack(() => { void load(); }); });
  $effect(() => { ui.chatUnread = channels.reduce((n, c) => n + c.unread, 0); });
  // news from the shared poll: new messages for the open channel, fresh unread counts for the others
  $effect(() => subscribe(onPoll));
  function onPoll(d: PollData) {
    if (!d.changed) return;
    if (d.messages?.length) {
      let pinChanged = false;
      for (const m of d.messages) {
        if (String(m.channel_id) !== active) continue;
        const msg = toMessage(m, d.users ?? {}, active);
        const i = messages.findIndex((x) => x.id === msg.id);
        if (i >= 0) { pinChanged ||= messages[i].pinned !== msg.pinned; messages[i] = msg; } else if (!detached) messages = [...messages, msg];
      }
      if (pinChanged) { void refreshFlags(); if (view === 'pins') void loadPins(); }
      if (!detached) void tick().then(() => { if (listEl && listEl.scrollHeight - listEl.scrollTop - listEl.clientHeight < 160) listEl.scrollTo({ top: listEl.scrollHeight, behavior: 'smooth' }); });
    } else void refreshFlags();                      // lock / slow mode changed (or read state): refresh the channel flags
    if (d.unread) channels = channels.map((c) => ({ ...c, unread: c.id === active ? 0 : d.unread![c.id] ?? 0, mentions: d.mentions?.[c.id] ?? 0 }));
  }

  /** Lock, slow mode, mute, archive and pin count come with the channel list; the poll tells us when they may have changed. */
  async function refreshFlags() {
    try {
      const fresh = await api.channels();
      channels = channels.map((c) => {
        const f = fresh.find((x) => x.id === c.id);
        return f ? { ...c, locked: f.locked, slow_mode_s: f.slow_mode_s, can_post: f.can_post, muted: f.muted, frozen: f.frozen, pinned_count: f.pinned_count } : c;
      });
    } catch { /* the next poll retries */ }
  }
  const patchCh = (p: Partial<Channel>) => { channels = channels.map((c) => (c.id === active ? { ...c, ...p } : c)); };
  const errOf = (e: unknown) => (e as Error).message;

  async function load() {
    channels = await api.channels();
    const first = channels.find((c) => c.id === active) ?? channels.find((c) => c.kind === 'challenge') ?? channels.find((c) => c.kind === 'general') ?? channels[0];
    if (first) await open(first.id);
    else loading = false;
  }
  async function open(id: string) {
    active = id; loading = true; replyTo = null; pickerFor = null; view = 'chat'; detached = false; pins = []; modErr = '';
    messages = await api.messages(id);
    loading = false;
    void api.markRead(id, messages.length ? messages[messages.length - 1].id : undefined).catch(() => {});
    channels = channels.map((c) => (c.id === id ? { ...c, unread: 0 } : c));
    people = [...new Map(messages.map((m) => [m.author.id, { id: m.author.id, name: m.author.name }])).values()];
    await tick();
    listEl?.scrollTo({ top: listEl.scrollHeight });
  }
  async function send() {
    const v = text.trim();
    if (!v || readOnly) return;
    text = '';
    let m: Message;
    try { m = await api.send(active, v, replyTo?.id); } catch (e) {
      sendErr = errOf(e); text = v;
      if ((e as { code?: string }).code === 'muted') patchCh({ muted: true });
      return;
    }
    sendErr = '';
    replyTo = null;
    if (!messages.some((x) => x.id === m.id)) messages = [...messages, m];
    pollNow();
    await tick();
    listEl.scrollTo({ top: listEl.scrollHeight, behavior: 'smooth' });
  }
  async function react(m: Message, r: string) {
    pickerFor = null;
    await api.react(m.id, r);
    messages = await api.messages(active);
  }
  // ---- teacher tools
  async function loadPins() {
    try { pins = await chatMod.pins(active); } catch (e) { modErr = errOf(e); }
  }
  async function togglePins() {
    if (view === 'pins') { view = 'chat'; return; }
    view = 'pins'; await loadPins();
  }
  async function pinMsg(m: Message, on: boolean) {
    modErr = '';
    try {
      const r = await chatMod.pin(active, m.id, on);
      const i = messages.findIndex((x) => x.id === r.id);
      if (i >= 0) messages[i] = r;
      toast(t(on ? 'chat.pin_done' : 'chat.unpin_done'));
      await refreshFlags();
      if (view === 'pins') await loadPins();
    } catch (e) { modErr = errOf(e); }
  }
  /** Click on a pin: show that message in the chat; when it is not loaded, load the page around it. */
  async function jump(id: number) {
    view = 'chat'; modErr = '';
    await tick();
    if (!messages.some((x) => x.id === id)) {
      try { messages = await chatMod.around(active, id); detached = true; } catch (e) { modErr = errOf(e); return; }
      await tick();
    }
    listEl?.querySelector(`[data-mid="${id}"]`)?.scrollIntoView({ block: 'center' });
    flash = id;
    setTimeout(() => { if (flash === id) flash = null; }, 2200);
  }
  async function setLock(on: boolean) {
    modErr = '';
    try { patchCh({ locked: await chatMod.lock(active, on) }); toast(t(on ? 'chat.mod.locked_done' : 'chat.mod.unlocked_done')); } catch (e) { modErr = errOf(e); }
  }
  async function setSlow(n: number) {
    modErr = '';
    try { patchCh({ slow_mode_s: await chatMod.slowMode(active, n) }); toast(n ? t('chat.mod.slow_set', { n }) : t('chat.mod.slow_off')); } catch (e) { modErr = errOf(e); }
  }
  async function openHist(m: Message) {
    hist = { m, items: null, err: '' };
    try { const items = await chatMod.history(m.id); if (hist) hist.items = items; } catch (e) { if (hist) hist.err = errOf(e); }
  }
  function openMute(m: Message) { muteAsk = { m, duration: '10m', global: false, reason: '', err: '', busy: false }; }
  async function doMute() {
    const a = muteAsk; if (!a || a.busy) return;
    a.busy = true; a.err = '';
    try {
      await chatMod.mute(active, a.m.author.id, a.duration, a.global ? 'global' : 'channel', a.reason.trim());
      toast(t('chat.mod.muted_done', { name: a.m.author.name }));
      muteAsk = null;
    } catch (e) { a.err = errOf(e); a.busy = false; }
  }
  async function loadMutes() {
    try {
      const [items, ppl] = await Promise.all([chatMod.mutes(active), api.people()]);
      mutesOpen = { items, names: new Map(ppl.map((p) => [p.id, p.name])), err: '' };
    } catch (e) { mutesOpen = { items: [], names: new Map(), err: errOf(e) }; }
  }
  async function openMutes() { mutesOpen = { items: null, names: new Map(), err: '' }; await loadMutes(); }
  async function lift(x: ChatMute) {
    try { await chatMod.mute(active, x.user_id, 'lift', x.scope); toast(t('chat.mod.lifted')); await loadMutes(); }
    catch (e) { if (mutesOpen) mutesOpen.err = errOf(e); }
  }

  function pickMention(name: string) {
    text = text.replace(/@(\w*)$/, `@${name} `);
    inputEl.focus();
  }
  function onKey(e: KeyboardEvent) {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); void send(); }
  }
  function grow() { inputEl.style.height = 'auto'; inputEl.style.height = Math.min(120, inputEl.scrollHeight) + 'px'; }

  /** Tiny safe formatter: **bold**, `code`, @mention. Returns segments, never raw HTML. */
  function segs(s: string): { k: 'b' | 'c' | 'm' | 't'; v: string }[] {
    const out: { k: 'b' | 'c' | 'm' | 't'; v: string }[] = [];
    const re = /\*\*(.+?)\*\*|`([^`]+)`|(@[\w.]+)/g;
    let last = 0, m: RegExpExecArray | null;
    while ((m = re.exec(s))) {
      if (m.index > last) out.push({ k: 't', v: s.slice(last, m.index) });
      out.push(m[1] ? { k: 'b', v: m[1] } : m[2] ? { k: 'c', v: m[2] } : { k: 'm', v: m[3] });
      last = m.index + m[0].length;
    }
    if (last < s.length) out.push({ k: 't', v: s.slice(last) });
    return out;
  }
  /** Automatic messages: texts chat.system.<key> with the server's params; "text" carries a plain announcement. */
  function sysText(m: Message): string {
    const sys = m.system!;
    const p = Object.fromEntries(Object.entries(sys.params ?? {}).map(([k, v]) => [k, String(v ?? '')]));
    if (sys.kind === 'text') return p.text ?? '';
    return hasText(`chat.system.${sys.kind}`) ? t(`chat.system.${sys.kind}`, p) : t('chat.system.unknown', p);
  }
  const grouped = (i: number) => i > 0 && messages[i - 1].author.id === messages[i].author.id && !messages[i].reply_to && new Date(messages[i].at).getTime() - new Date(messages[i - 1].at).getTime() < 5 * 60_000;
</script>

<aside class="chat" class:sheet aria-label={t('chat.title')}>
  <header>
    {#if sheet}<button class="icon-btn" onclick={onclose} aria-label={t('common.close')}><Icon name="chevron-left" /></button>{/if}
    <div class="col" style="gap:0;min-width:0">
      <h2><span class="hash">#</span>{ch?.name ?? '…'}</h2>
      <span class="faint topic ellipsis">{ch ? t(`chat.kind.${ch.kind}`) : ''}</span>
      {#if ch?.locked || ch?.slow_mode_s || ch?.frozen}
        <span class="states">
          {#if ch.locked}<span class="chip wait" data-testid="chat-locked"><Icon name="lock" size={11} />{t('chat.locked')}</span>{/if}
          {#if ch.slow_mode_s}<span class="chip wait" data-testid="chat-slow"><Icon name="timer" size={11} />{t('chat.slow', { n: ch.slow_mode_s })}</span>{/if}
          {#if ch.frozen}<span class="chip grey">{t('chat.archived')}</span>{/if}
        </span>
      {/if}
    </div>
    <span class="spacer"></span>
    {#if ch && (ch.pinned_count || view === 'pins')}
      <button class="icon-btn pinbtn" class:on={view === 'pins'} onclick={togglePins} aria-pressed={view === 'pins'} aria-label={t('chat.pinned_view')} data-tip={t('chat.pinned_view')} data-testid="chat-pins"><Icon name="pin" size={16} />{#if ch.pinned_count}<b class="num">{ch.pinned_count}</b>{/if}</button>
    {/if}
    {#if isTeacher && ch}
      <Popover align="end" label={t('chat.mod.menu')}>
        {#snippet trigger()}<span class="icon-btn" data-testid="chat-mod" data-tip={t('chat.mod.menu')}><Icon name="shield" size={17} /></span>{/snippet}
        {#snippet children(close)}
          <button class="mi" onclick={() => { close(); void setLock(!ch.locked); }}><Icon name="lock" size={14} />{ch.locked ? t('chat.mod.unlock') : t('chat.mod.lock')}</button>
          <div class="mh">{t('chat.mod.slow')}</div>
          <div class="slow" role="group" aria-label={t('chat.mod.slow')}>
            {#each SLOW as n (n)}<button class="sl" class:on={(ch.slow_mode_s ?? 0) === n} aria-pressed={(ch.slow_mode_s ?? 0) === n} onclick={() => { close(); void setSlow(n); }}>{n ? t('chat.mod.slow_n', { n }) : t('chat.mod.slow_0')}</button>{/each}
          </div>
          <button class="mi" onclick={() => { close(); void openMutes(); }}><Icon name="ban" size={14} />{t('chat.mod.mutes')}</button>
        {/snippet}
      </Popover>
    {/if}
    {#if sheet}<button class="icon-btn" onclick={onclose} aria-label={t('common.close')}><Icon name="x" /></button>{/if}
  </header>

  <div class="chans noscrollbar" role="tablist" aria-label={t('chat.channels')}>
    {#each channels as c (c.id)}
      <button role="tab" aria-selected={c.id === active} class:on={c.id === active} onclick={() => open(c.id)}>
        <Icon name={c.kind === 'announcements' ? 'sparkles' : c.kind === 'validators' ? 'lock' : c.kind === 'group' ? 'users' : c.kind === 'direct' ? 'user' : 'hash'} size={14} />
        <span>{c.name}</span>
        {#if c.unread}<b class="un" class:me={c.mentions}>{c.unread}</b>{/if}
      </button>
    {/each}
  </div>

  {#if modErr}<p class="senderr" role="alert">{modErr}</p>{/if}
  {#if detached && view === 'chat'}<button class="latest" onclick={() => open(active)}><Icon name="arrow-down" size={14} />{t('chat.latest')}</button>{/if}

  <div class="list" bind:this={listEl}>
    {#if view === 'pins'}
      {#if !pins.length}
        <div class="empty"><div class="ico"><Icon name="pin" size={22} /></div><h3>{t('chat.pins_empty')}</h3></div>
      {:else}
        <ul class="pinlist" aria-label={t('chat.pinned_view')}>
          {#each pins as m (m.id)}
            <li class="pin glass">
              <button class="pj" onclick={() => jump(m.id)} aria-label={t('chat.jump')}>
                <span class="meta"><b>{m.author.name}</b><span class="faint">{dayTime(m.at)}</span></span>
                <span class="pt">{m.text}</span>
                <span class="faint jt"><Icon name="arrow-right" size={12} />{t('chat.jump')}</span>
              </button>
              {#if isTeacher && !ch?.frozen}<button class="icon-btn sm" onclick={() => pinMsg(m, false)} aria-label={t('chat.unpin')} data-tip={t('chat.unpin')}><Icon name="x" size={14} /></button>{/if}
            </li>
          {/each}
        </ul>
      {/if}
    {:else if loading}
      {#each [0, 1, 2, 3] as i (i)}<div class="sk-msg"><span class="sk-av"></span><span class="sk-l" style:width="{60 + i * 8}%"></span></div>{/each}
    {:else if !messages.length}
      <div class="empty"><div class="ico"><Icon name="message-square" size={22} /></div><h3>{t('chat.empty_title')}</h3><p>{t('chat.empty_body')}</p></div>
    {:else}
      <div class="day"><span>{t('common.today')}</span></div>
      {#each messages as m, i (m.id)}
        {#if m.system}
          <div class="sys"><Icon name="info" size={13} /><span>{sysText(m)}</span><span class="faint">{clock(m.at)}</span></div>
        {:else if m.deleted}
          <div class="sys faint">{t('chat.deleted')}</div>
        {:else}
        <div class="msg" class:grp={grouped(i)} class:mine={m.author.name === me} class:ment={m.mentions_me} class:pinned={m.pinned} class:flash={flash === m.id} data-mid={m.id}>
          {#if !grouped(i)}
            <Avatar name={m.author.name} size={32} />
          {:else}<span class="gut"></span>{/if}
          <div class="mb">
            {#if !grouped(i)}
              <div class="meta"><b>{m.author.name}</b>{#if m.author.role !== 'student'}<span class="chip accent">{t(`role.${m.author.role}`)}</span>{/if}<span class="faint">{clock(m.at)}</span></div>
            {/if}
            {#if m.reply_to}<div class="quote"><Icon name="reply" size={12} /><b>{m.reply_to.author}</b><span class="ellipsis">{m.reply_to.text}</span></div>{/if}
            <p class="txt">{#each segs(m.text) as s}{#if s.k === 'b'}<b>{s.v}</b>{:else if s.k === 'c'}<code>{s.v}</code>{:else if s.k === 'm'}<span class="mention" class:me={s.v.slice(1).toLowerCase() === me.toLowerCase() || s.v === '@everyone'}>{s.v}</span>{:else}{s.v}{/if}{/each}{#if m.edited}{#if isTeacher}<button class="edmark" onclick={() => openHist(m)} data-tip={t('chat.history')}>{t('chat.edited')}</button>{:else}<span class="edmark">{t('chat.edited')}</span>{/if}{/if}{#if m.pinned}<span class="pinmark" data-testid="pinned-mark"><Icon name="pin" size={11} />{t('chat.pinned')}</span>{/if}</p>
            {#if Object.keys(m.reactions).length}
              <div class="rx">
                {#each Object.entries(m.reactions) as [r, v] (r)}
                  <button class="rpill" class:me={v.me} onclick={() => react(m, r)} aria-pressed={v.me} aria-label="{t(`chat.reaction.${r}`)} {v.n}"><Icon name={REACTION_ICON[r] ?? 'smile'} size={13} /><span class="num">{v.n}</span></button>
                {/each}
              </div>
            {/if}
          </div>
          <div class="tools">
            <button class="icon-btn sm" onclick={() => (pickerFor = pickerFor === m.id ? null : m.id)} aria-label={t('chat.react')} data-tip={t('chat.react')}><Icon name="smile" size={15} /></button>
            <button class="icon-btn sm" onclick={() => { replyTo = m; inputEl.focus(); }} aria-label={t('chat.reply')} data-tip={t('chat.reply')}><Icon name="reply" size={15} /></button>
            {#if isTeacher}
              {#if !ch?.frozen}<button class="icon-btn sm" onclick={() => pinMsg(m, !m.pinned)} aria-label={m.pinned ? t('chat.unpin') : t('chat.pin')} data-tip={m.pinned ? t('chat.unpin') : t('chat.pin')} data-testid="msg-pin"><Icon name={m.pinned ? 'pin-off' : 'pin'} size={15} /></button>{/if}
              {#if m.edited}<button class="icon-btn sm" onclick={() => openHist(m)} aria-label={t('chat.history')} data-tip={t('chat.history')} data-testid="msg-history"><Icon name="clock" size={15} /></button>{/if}
              {#if m.author.role !== 'teacher'}<button class="icon-btn sm" onclick={() => openMute(m)} aria-label={t('chat.mod.mute')} data-tip={t('chat.mod.mute')} data-testid="msg-mute"><Icon name="ban" size={15} /></button>{/if}
            {/if}
          </div>
          {#if pickerFor === m.id}
            <div class="picker glass glass-strong" role="menu">
              {#each REACTIONS as r (r)}<button class="icon-btn sm" onclick={() => react(m, r)} aria-label={t(`chat.reaction.${r}`)}><Icon name={REACTION_ICON[r]} size={16} /></button>{/each}
            </div>
          {/if}
        </div>
        {/if}
      {/each}
    {/if}
  </div>

  <div class="composer">
    {#if sendErr}<p class="senderr" role="alert">{sendErr}</p>{/if}
    {#if replyTo}
      <div class="replying"><Icon name="reply" size={13} /><span class="ellipsis">{t('chat.replying', { name: replyTo.author.name })}</span><button class="icon-btn sm" onclick={() => (replyTo = null)} aria-label={t('common.cancel')}><Icon name="x" size={14} /></button></div>
    {/if}
    {#if suggestions.length}
      <div class="sugg glass glass-strong" role="listbox">
        {#each suggestions as s (s.name)}<button role="option" aria-selected="false" onclick={() => pickMention(s.name)}><Avatar name={s.name} size={20} />@{s.name}</button>{/each}
      </div>
    {/if}
    {#if ch?.slow_mode_s}<p class="faint slownote"><Icon name="timer" size={12} />{t('chat.slow_note', { n: ch.slow_mode_s })}</p>{/if}
    <div class="box" class:ro={readOnly} data-tip={blockedTip}>
      <textarea bind:this={inputEl} bind:value={text} rows="1" placeholder={readOnly ? t(blocked === 'locked' ? 'chat.locked_ph' : blocked === 'muted' ? 'chat.muted_ph' : blocked === 'frozen' ? 'chat.frozen_ph' : 'chat.readonly_ph') : t('chat.placeholder', { name: ch?.name ?? '' })} disabled={readOnly} onkeydown={onKey} oninput={grow} aria-label={t('chat.message')}></textarea>
      <button class="icon-btn sm" onclick={() => { text += text && !text.endsWith(' ') ? ' @' : '@'; inputEl.focus(); }} aria-label={t('chat.mention')} data-tip={t('chat.mention')} disabled={readOnly}><Icon name="at-sign" size={16} /></button>
      <button class="send" onclick={send} disabled={readOnly || !text.trim()} aria-label={t('chat.send')}><Icon name="send" size={16} /></button>
    </div>
  </div>
</aside>

{#if hist}
  <Modal title={t('chat.history_title')} onclose={() => (hist = null)}>
    <p class="faint">{t('chat.history_now', { name: hist.m.author.name })}</p>
    <blockquote class="hq">{hist.m.text}</blockquote>
    {#if hist.err}<p class="senderr" role="alert">{hist.err}</p>
    {:else if !hist.items}<p class="faint">…</p>
    {:else if !hist.items.length}<p class="faint">{t('chat.history_empty')}</p>
    {:else}
      <ul class="hl" data-testid="history-list">
        {#each [...hist.items].reverse() as h, i (i)}
          <li><span class="faint">{t(`chat.history_kind.${h.kind}`)} · {dayTime(h.changed_at)}</span><blockquote class="hq">{h.body}</blockquote></li>
        {/each}
      </ul>
    {/if}
  </Modal>
{/if}
{#if muteAsk}
  <Modal title={t('chat.mod.mute_title', { name: muteAsk.m.author.name })} onclose={() => (muteAsk = null)}>
    <form class="mf" onsubmit={(e) => { e.preventDefault(); void doMute(); }}>
      <label for="mu-d">{t('chat.mod.duration')}</label>
      <select id="mu-d" class="input" bind:value={muteAsk.duration}>{#each MUTE_FOR as d (d)}<option value={d}>{t(`chat.mod.d.${d}`)}</option>{/each}</select>
      <label class="chk"><input type="checkbox" bind:checked={muteAsk.global} />{t('chat.mod.global')}</label>
      <label for="mu-r">{t('chat.mod.reason')}</label>
      <input id="mu-r" class="input" bind:value={muteAsk.reason} maxlength="300" autocomplete="off" />
      {#if muteAsk.err}<p class="senderr" role="alert">{muteAsk.err}</p>{/if}
      <div class="mfoot"><button type="button" class="btn ghost" onclick={() => (muteAsk = null)}>{t('common.cancel')}</button><button type="submit" class="btn danger" disabled={muteAsk.busy}>{t('chat.mod.mute_go')}</button></div>
    </form>
  </Modal>
{/if}
{#if mutesOpen}
  <Modal title={t('chat.mod.mutes')} onclose={() => (mutesOpen = null)}>
    {#if mutesOpen.err}<p class="senderr" role="alert">{mutesOpen.err}</p>{/if}
    {#if !mutesOpen.items}<p class="faint">…</p>
    {:else if !mutesOpen.items.length}<p class="faint">{t('chat.mod.no_mutes')}</p>
    {:else}
      <ul class="hl" data-testid="mute-list">
        {#each mutesOpen.items as x (x.id)}
          <li class="mrow">
            <b class="grow">{mutesOpen.names.get(x.user_id) ?? t('chat.mod.user', { id: x.user_id })}</b>
            <span class="chip">{t(`chat.mod.scope.${x.scope}`)}</span>
            <span class="faint">{x.until ? t('chat.mod.until', { t: dayTime(x.until) }) : t('chat.mod.until_lifted')}</span>
            <button class="btn sm" onclick={() => lift(x)}>{t('chat.mod.lift')}</button>
          </li>
        {/each}
      </ul>
    {/if}
  </Modal>
{/if}

<style>
  .chat { display: flex; flex-direction: column; height: 100%; min-height: 0; background: var(--glass); -webkit-backdrop-filter: blur(var(--blur)); backdrop-filter: blur(var(--blur)); border-left: var(--border-w) solid var(--border); }
  .chat.sheet { position: fixed; inset: 0; z-index: 95; background: var(--s0); border: 0; padding-bottom: env(safe-area-inset-bottom); animation: up var(--d3) var(--ease); }
  @keyframes up { from { transform: translateY(24px); opacity: 0; } }
  header { display: flex; align-items: center; gap: 8px; padding: 12px 14px 8px; }
  h2 { font-size: 1rem; } .hash { color: var(--t3); margin-right: 2px; }
  .topic { font-size: 0.78rem; }
  .chans { display: flex; gap: 4px; padding: 4px 12px 10px; overflow-x: auto; border-bottom: 1px solid var(--border); flex: none; }
  .chans button { all: unset; cursor: pointer; display: inline-flex; align-items: center; gap: 6px; height: 28px; padding: 0 10px; border-radius: var(--radius-pill); color: var(--t2); font-size: 0.84rem; font-weight: 560; white-space: nowrap; border: 1px solid transparent; }
  .chans button:hover { color: var(--t1); background: var(--s2); }
  .chans button.on { color: var(--t1); background: var(--s2); border-color: var(--border-strong); }
  .chans button:focus-visible { outline: 2px solid var(--accent-3); }
  .un { min-width: 17px; height: 17px; padding: 0 5px; border-radius: 9px; background: var(--accent-3); color: var(--accent-ink); font: 700 10.5px/17px var(--font-numbers); text-align: center; }
  .list { flex: 1; min-height: 0; overflow-y: auto; padding: 10px 6px 6px; overscroll-behavior: contain; }
  .day { display: flex; align-items: center; gap: 10px; margin: 4px 10px 8px; color: var(--t3); font-size: 0.72rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; }
  .day::before, .day::after { content: ''; flex: 1; height: 1px; background: var(--border); }
  .msg { position: relative; display: grid; grid-template-columns: 32px minmax(0, 1fr); gap: 10px; padding: 6px 10px; border-radius: var(--radius-md); }
  .msg.grp { padding-top: 1px; padding-bottom: 1px; }
  .msg:hover { background: var(--accent-1); }
  .gut { width: 32px; }
  .meta { display: flex; align-items: center; gap: 8px; margin-bottom: 1px; } .meta b { font-size: 0.92rem; } .meta .faint { font-size: 0.74rem; }
  .txt { line-height: 1.45; font-size: 0.93rem; color: var(--t1); overflow-wrap: anywhere; white-space: pre-wrap; }
  .txt code { background: var(--s3); padding: 1px 5px; border-radius: 4px; font-size: 0.85em; }
  .mention { color: var(--accent-5); background: var(--accent-1); padding: 0 4px; border-radius: 4px; font-weight: 560; }
  .mention.me { background: var(--accent-2); color: var(--t1); }
  .quote { display: flex; align-items: center; gap: 6px; padding: 3px 8px; margin: 2px 0 4px; border-left: 2px solid var(--accent-3); color: var(--t3); font-size: 0.8rem; border-radius: 0 6px 6px 0; background: var(--s1); max-width: 100%; }
  .quote b { color: var(--t2); font-weight: 600; flex: none; }
  .rx { display: flex; gap: 5px; flex-wrap: wrap; margin-top: 5px; }
  .rpill { all: unset; cursor: pointer; display: inline-flex; align-items: center; gap: 5px; height: 24px; padding: 0 8px; border-radius: var(--radius-pill); background: var(--s2); border: 1px solid var(--border); color: var(--t2); font-size: 0.78rem; }
  .rpill:hover { border-color: var(--border-strong); color: var(--t1); }
  .rpill.me { background: var(--accent-1); border-color: var(--accent-2); color: var(--accent-5); }
  .rpill:focus-visible { outline: 2px solid var(--accent-3); }
  .tools { position: absolute; right: 8px; top: -12px; display: none; gap: 2px; padding: 2px; border-radius: var(--radius-md); background: var(--s2); border: 1px solid var(--border-strong); }
  .msg:hover .tools, .msg:focus-within .tools { display: flex; }
  .icon-btn.sm { width: 28px; height: 28px; }
  .picker { position: absolute; right: 8px; top: 18px; z-index: 5; display: flex; gap: 2px; padding: 4px; border-radius: var(--radius-md); box-shadow: var(--shadow-2); animation: pop var(--d2) var(--ease); }
  @keyframes pop { from { opacity: 0; transform: scale(0.96); } }
  .composer { position: relative; padding: 8px 12px 12px; flex: none; }
  .box { display: flex; align-items: flex-end; gap: 4px; padding: 6px 6px 6px 12px; border-radius: var(--radius-lg); background: var(--s1); border: var(--border-w) solid var(--border-strong); transition: border-color var(--d1), box-shadow var(--d1); }
  .box:focus-within { border-color: var(--accent-3); box-shadow: 0 0 0 3px var(--accent-1); }
  .box.ro { opacity: 0.6; }
  textarea { flex: 1; resize: none; border: 0; background: transparent; outline: none; padding: 5px 0; line-height: 1.4; max-height: 120px; min-height: 28px; }
  textarea::placeholder { color: var(--t3); }
  .send { all: unset; cursor: pointer; width: 32px; height: 32px; display: grid; place-items: center; border-radius: var(--radius-md); background: var(--accent-3); color: var(--accent-ink); flex: none; }
  .send:disabled { opacity: 0.35; cursor: not-allowed; } .send:focus-visible { outline: 2px solid var(--accent-5); outline-offset: 2px; }
  .replying { display: flex; align-items: center; gap: 6px; padding: 2px 6px 6px; color: var(--t2); font-size: 0.82rem; }
  .sugg { position: absolute; bottom: calc(100% - 4px); left: 12px; right: 12px; z-index: 6; padding: 4px; display: flex; flex-direction: column; border-radius: var(--radius-md); box-shadow: var(--shadow-2); }
  .sugg button { all: unset; cursor: pointer; display: flex; align-items: center; gap: 8px; padding: 7px 8px; border-radius: var(--radius-sm); font-size: 0.9rem; }
  .sugg button:hover, .sugg button:focus-visible { background: var(--accent-1); }
  .sys { display: flex; align-items: center; gap: 8px; justify-content: center; padding: 8px 14px; color: var(--t2); font-size: 0.84rem; text-align: center; } .sys span:first-of-type { flex: 0 1 auto; }
  .msg.ment { box-shadow: inset 2px 0 0 var(--accent-3); } .un.me { box-shadow: 0 0 0 2px var(--accent-2); } .senderr { color: var(--fault); font-size: 0.82rem; padding: 0 6px 6px; }
  .states { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 3px; } .states .chip { gap: 4px; }
  .pinbtn { width: auto; min-width: 34px; padding: 0 8px; gap: 4px; display: inline-flex; align-items: center; } .pinbtn b { font-size: 0.78rem; } .pinbtn.on { background: var(--accent-1); color: var(--accent-5); }
  .mi { all: unset; display: flex; align-items: center; gap: 8px; width: 100%; box-sizing: border-box; padding: 8px 12px; border-radius: var(--radius-sm); cursor: pointer; font-size: 0.92rem; } .mi:hover, .mi:focus-visible { background: var(--accent-1); }
  .mh { padding: 8px 12px 4px; color: var(--t3); font-size: 0.74rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; }
  .slow { display: flex; gap: 4px; flex-wrap: wrap; padding: 0 8px 8px; }
  .sl { all: unset; cursor: pointer; padding: 4px 10px; border-radius: var(--radius-pill); border: 1px solid var(--border-strong); font-size: 0.84rem; color: var(--t2); } .sl:hover { color: var(--t1); background: var(--s2); } .sl.on { background: var(--accent-1); border-color: var(--accent-3); color: var(--t1); } .sl:focus-visible { outline: 2px solid var(--accent-3); }
  .pinlist { list-style: none; margin: 0; padding: 4px 8px; display: flex; flex-direction: column; gap: 8px; }
  .pin { display: flex; align-items: flex-start; gap: 6px; padding: 8px 10px; border-radius: var(--radius-md); } .pj { all: unset; cursor: pointer; flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 3px; } .pj:focus-visible { outline: 2px solid var(--accent-3); }
  .pt { overflow-wrap: anywhere; white-space: pre-wrap; font-size: 0.92rem; } .jt { display: inline-flex; align-items: center; gap: 4px; font-size: 0.78rem; }
  .pinmark, .edmark { margin-left: 6px; font-size: 0.74rem; color: var(--t3); } .pinmark { display: inline-flex; align-items: center; gap: 3px; color: var(--accent-5); }
  button.edmark { all: unset; cursor: pointer; margin-left: 6px; font-size: 0.74rem; color: var(--t3); text-decoration: underline dotted; } button.edmark:focus-visible { outline: 2px solid var(--accent-3); }
  .msg.pinned { box-shadow: inset 2px 0 0 var(--wait); } .msg.flash { animation: flash 2.2s ease-out; } @keyframes flash { from { background: var(--accent-2); } }
  .latest { all: unset; cursor: pointer; align-self: center; display: inline-flex; align-items: center; gap: 6px; margin: 6px; padding: 4px 12px; border-radius: var(--radius-pill); background: var(--accent-3); color: var(--accent-ink); font-size: 0.82rem; font-weight: 600; } .latest:focus-visible { outline: 2px solid var(--accent-5); outline-offset: 2px; }
  .slownote { display: flex; align-items: center; gap: 5px; font-size: 0.78rem; padding: 0 6px 6px; }
  .hq { margin: 4px 0 10px; padding: 6px 10px; border-left: 2px solid var(--accent-3); background: var(--s1); border-radius: 0 6px 6px 0; white-space: pre-wrap; overflow-wrap: anywhere; } .hl { list-style: none; margin: 0; padding: 0; }
  .mf { display: flex; flex-direction: column; gap: 8px; } .mf .chk { display: flex; align-items: center; gap: 8px; } .mfoot { display: flex; justify-content: flex-end; gap: 8px; padding-top: 6px; }
  .mrow { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 8px 0; border-top: 1px solid var(--border); } .mrow .grow { flex: 1 1 120px; min-width: 0; overflow-wrap: anywhere; }
  .sk-msg { display: flex; align-items: center; gap: 10px; padding: 8px 14px; } .sk-av { width: 32px; height: 32px; border-radius: 50%; background: var(--s2); } .sk-l { height: 28px; border-radius: 8px; background: var(--s2); }
</style>
