<!--
  ChatPanel.svelte
  Shows: Chat: channel tabs with unread counts, messages with @mentions, replies and 8 reactions, and the composer. Full-screen sheet on phones.
  API data: api.channels(), api.messages(channel), api.send(), api.react(), api.markRead(), api.people() (for @ suggestions).
-->
<script lang="ts">
  import { tick, untrack } from 'svelte';
  import Icon from '../lib/components/Icon.svelte';
  import Avatar from '../lib/components/Avatar.svelte';
  import { api } from '../lib/api';
  import type { Channel, Message } from '../lib/api/types';
  import { hasText, t } from '../lib/i18n.svelte';
  import { session, ui } from '../lib/session.svelte';
  import { clock } from '../lib/format';
  import { toMessage } from '../lib/api/client';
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

  const me = $derived(session.me?.nickname ?? '');
  const ch = $derived(channels.find((c) => c.id === active));
  const readOnly = $derived(!!ch && !ch.can_post);
  const mentionQuery = $derived(/(?:^|\s)@(\w*)$/.exec(text)?.[1]);
  const suggestions = $derived(mentionQuery === undefined ? [] : [{ id: 0, name: 'everyone' }, ...people].filter((p) => p.name.toLowerCase().startsWith(mentionQuery.toLowerCase())).slice(0, 5));

  $effect(() => { untrack(() => { void load(); }); });
  $effect(() => { ui.chatUnread = channels.reduce((n, c) => n + c.unread, 0); });
  // news from the shared poll: new messages for the open channel, fresh unread counts for the others
  $effect(() => subscribe(onPoll));
  function onPoll(d: PollData) {
    if (!d.changed) return;
    if (d.messages?.length) {
      for (const m of d.messages) {
        if (String(m.channel_id) !== active) continue;
        const msg = toMessage(m, d.users ?? {}, active);
        const i = messages.findIndex((x) => x.id === msg.id);
        if (i >= 0) messages[i] = msg; else messages = [...messages, msg];
      }
      void tick().then(() => { if (listEl && listEl.scrollHeight - listEl.scrollTop - listEl.clientHeight < 160) listEl.scrollTo({ top: listEl.scrollHeight, behavior: 'smooth' }); });
    }
    if (d.unread) channels = channels.map((c) => ({ ...c, unread: c.id === active ? 0 : d.unread![c.id] ?? 0, mentions: d.mentions?.[c.id] ?? 0 }));
  }

  async function load() {
    channels = await api.channels();
    const first = channels.find((c) => c.id === active) ?? channels.find((c) => c.kind === 'challenge') ?? channels.find((c) => c.kind === 'general') ?? channels[0];
    if (first) await open(first.id);
    else loading = false;
  }
  async function open(id: string) {
    active = id; loading = true; replyTo = null; pickerFor = null;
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
    try { m = await api.send(active, v, replyTo?.id); } catch (e) { sendErr = (e as Error).message; text = v; return; }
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
    </div>
    <span class="spacer"></span>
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

  <div class="list" bind:this={listEl}>
    {#if loading}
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
        <div class="msg" class:grp={grouped(i)} class:mine={m.author.name === me} class:ment={m.mentions_me}>
          {#if !grouped(i)}
            <Avatar name={m.author.name} size={32} />
          {:else}<span class="gut"></span>{/if}
          <div class="mb">
            {#if !grouped(i)}
              <div class="meta"><b>{m.author.name}</b>{#if m.author.role !== 'student'}<span class="chip accent">{t(`role.${m.author.role}`)}</span>{/if}<span class="faint">{clock(m.at)}</span></div>
            {/if}
            {#if m.reply_to}<div class="quote"><Icon name="reply" size={12} /><b>{m.reply_to.author}</b><span class="ellipsis">{m.reply_to.text}</span></div>{/if}
            <p class="txt">{#each segs(m.text) as s}{#if s.k === 'b'}<b>{s.v}</b>{:else if s.k === 'c'}<code>{s.v}</code>{:else if s.k === 'm'}<span class="mention" class:me={s.v.slice(1).toLowerCase() === me.toLowerCase() || s.v === '@everyone'}>{s.v}</span>{:else}{s.v}{/if}{/each}</p>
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
    <div class="box" class:ro={readOnly} data-tip={readOnly ? t('chat.readonly') : undefined}>
      <textarea bind:this={inputEl} bind:value={text} rows="1" placeholder={readOnly ? t('chat.readonly_ph') : t('chat.placeholder', { name: ch?.name ?? '' })} disabled={readOnly} onkeydown={onKey} oninput={grow} aria-label={t('chat.message')}></textarea>
      <button class="icon-btn sm" onclick={() => { text += text && !text.endsWith(' ') ? ' @' : '@'; inputEl.focus(); }} aria-label={t('chat.mention')} data-tip={t('chat.mention')} disabled={readOnly}><Icon name="at-sign" size={16} /></button>
      <button class="send" onclick={send} disabled={readOnly || !text.trim()} aria-label={t('chat.send')}><Icon name="send" size={16} /></button>
    </div>
  </div>
</aside>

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
  .sk-msg { display: flex; align-items: center; gap: 10px; padding: 8px 14px; } .sk-av { width: 32px; height: 32px; border-radius: 50%; background: var(--s2); } .sk-l { height: 28px; border-radius: 8px; background: var(--s2); }
</style>
