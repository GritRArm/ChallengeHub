/** File: views/chat/state.svelte.ts
 *  What: all state and server calls of the chat page in one place (the components only draw and call methods):
 *        channels, the open channel's messages (latest page, older pages, a "jumped to" page), people, pins, drafts,
 *        sending with photos, reactions, edit / delete, and the teacher tools (pin, lock, slow mode, mute, history).
 *        News comes from the shared poll (lib/poll.svelte); marking read also zeroes the unread badge at once.
 *  API data: api.channels / messages / send / react / markRead; chatX (photos, edit, delete, members, older pages);
 *        chatMod (pins, around, history, lock, slow mode, mutes). The preview (mock) layer is served locally.
 */
import { tick } from 'svelte';
import { api, isMock } from '../../lib/api';
import { chatMod, chatX, toMessage } from '../../lib/api/client';
import type { Channel, ChatMember, ChatMute, ChatPhoto, Message, MsgHistory, SearchHit } from '../../lib/api/types';
import { pollBus, pollNow, type PollData } from '../../lib/poll.svelte';
import { session } from '../../lib/session.svelte';
import { t } from '../../lib/i18n.svelte';
import { toast } from '../../lib/toast.svelte';

const errOf = (e: unknown) => (e as Error).message;

export class ChatState {
  channels = $state<Channel[]>([]);
  active = $state('');
  messages = $state<Message[]>([]);
  loading = $state(true);
  more = $state(false);                     // older messages exist
  loadingOlder = $state(false);
  detached = $state(false);                 // a jumped-to page: new messages are not appended until "latest"
  atBottom = $state(true);
  newBelow = $state(false);
  members = $state<ChatMember[]>([]);
  view = $state<'chat' | 'pins'>('chat');
  pins = $state<Message[]>([]);
  flash = $state<number | null>(null);
  replyTo = $state<Message | null>(null);
  editing = $state<number | null>(null);
  sendErr = $state('');
  modErr = $state('');
  hist = $state<null | { m: Message; items: MsgHistory[] | null; err: string }>(null);
  muteAsk = $state<null | { m: Message; duration: string; global: boolean; reason: string; err: string; busy: boolean }>(null);
  mutesOpen = $state<null | { items: ChatMute[] | null; names: Map<number, string>; err: string }>(null);
  delAsk = $state<null | { m: Message; busy: boolean; err: string }>(null);
  /** Message search (H-34…H-38): the right-hand panel. */
  search = $state({ open: false, q: '', scope: 'this' as 'this' | 'all', from: 0, photo: false, hits: [] as SearchHit[], more: false, loading: false, err: '', ran: false, sel: 0 });
  private searchSeq = 0;
  drafts: Record<string, string> = {};
  /** Set by the message list so jumps and scrolling work without the state knowing the DOM. */
  scroller: { toBottom(smooth?: boolean): void; to(id: number): void; nearBottom(): boolean } | null = null;

  me = $derived(session.me);
  isTeacher = $derived(session.me?.role === 'teacher');
  ch = $derived(this.channels.find((c) => c.id === this.active));
  /** Why the composer is off: archived, muted, locked by the teacher, or a read-only channel. */
  blocked = $derived(!this.ch ? '' : this.ch.frozen ? 'frozen' : this.ch.muted ? 'muted' : !this.ch.can_post ? (this.ch.locked ? 'locked' : 'readonly') : '');
  unreadTotal = $derived(this.channels.reduce((n, c) => n + (c.unread ?? 0), 0));
  pinned = $derived(this.pins.length ? this.pins[this.pins.length - 1] : null);

  // ------------------------------------------------------------------------------------------ loading
  async init(preferred?: string) {
    try { this.channels = await api.channels(); } catch (e) { this.loading = false; this.modErr = errOf(e); return; }
    const first = this.channels.find((c) => c.id === preferred)
      ?? this.channels.find((c) => c.id === this.active)
      ?? this.channels.find((c) => c.kind === 'challenge' && c.challenge === session.slug)
      ?? this.channels.find((c) => c.kind === 'challenge') ?? this.channels.find((c) => c.kind === 'general') ?? this.channels[0];
    if (first) await this.open(first.id); else this.loading = false;
  }

  async open(id: string) {
    if (this.active) this.drafts[this.active] = this.drafts[this.active] ?? '';
    this.active = id; this.loading = true; this.replyTo = null; this.editing = null; this.view = 'chat'; this.detached = false;
    this.pins = []; this.modErr = ''; this.sendErr = ''; this.newBelow = false; this.members = []; this.more = false;
    try {
      if (isMock) { this.messages = await api.messages(id); } else { const r = await chatX.latest(id); this.messages = r.messages; this.more = r.more; }
    } catch (e) { this.messages = []; this.modErr = errOf(e); }
    if (this.active !== id) return;
    this.loading = false;
    this.markRead();
    void this.loadMembers();
    void this.loadPins();
    await tick();
    this.scroller?.toBottom();
  }

  async loadMembers() {
    const id = this.active;
    try {
      const list = isMock ? (await api.people()).map((p) => ({ id: p.id, nickname: p.name, role: 'student' as const, avatar: null, muted: false })) : await chatX.members(id);
      if (this.active === id) this.members = list;
    } catch { /* the list is a convenience: the next channel switch retries */ }
  }

  async loadPins() {
    const id = this.active;
    if (isMock) { this.pins = this.messages.filter((m) => m.pinned); return; }
    try { const p = await chatMod.pins(id); if (this.active === id) this.pins = p; } catch (e) { this.modErr = errOf(e); }
  }

  async older() {
    if (this.loadingOlder || !this.more || !this.messages.length || isMock) return;
    this.loadingOlder = true;
    const id = this.active;
    try {
      const r = await chatX.older(id, this.messages[0].id);
      if (this.active !== id) return;
      const have = new Set(this.messages.map((m) => m.id));
      this.messages = [...r.messages.filter((m) => !have.has(m.id)), ...this.messages];
      this.more = r.more;
    } catch (e) { this.modErr = errOf(e); } finally { this.loadingOlder = false; }
  }

  // ------------------------------------------------------------------------------------------ search
  openSearch() { this.search.open = true; }
  closeSearch() { this.search.open = false; this.searchSeq++; }
  /** True when there is something to ask: 2+ characters, or a person, or "Has photo". */
  searchReady = $derived(this.search.q.trim().length >= 2 || !!this.search.from || this.search.photo);
  /** Run the search (a new one, or the next older page). A newer call makes older answers be ignored. */
  async runSearch(more = false) {
    const s = this.search;
    const seq = ++this.searchSeq;
    if (!this.searchReady) { s.hits = []; s.more = false; s.loading = false; s.err = ''; s.ran = false; return; }
    s.loading = true; s.err = '';
    try {
      if (isMock) {                                   // preview layer: search the loaded messages of the open channel
        const ql = s.q.trim().toLocaleLowerCase();
        const name = this.channels.find((c) => c.id === this.active)?.name ?? '';
        s.hits = this.messages.filter((m) => !m.deleted && (!ql || m.text.toLocaleLowerCase().includes(ql)) && (!s.from || m.author.id === s.from)
          && (!s.photo || !!m.photos?.length)).reverse().map((m) => ({ m, channelId: this.active, channelName: name }));
        s.more = false; s.ran = true; s.sel = 0;
        return;
      }
      const r = await chatX.search({ q: s.q.trim(), channel: s.scope === 'this' ? this.active : undefined, from: s.from || undefined, photo: s.photo, before: more && s.hits.length ? s.hits[s.hits.length - 1].m.id : undefined });
      if (seq !== this.searchSeq) return;
      s.hits = more ? [...s.hits, ...r.hits] : r.hits;
      s.more = r.more; s.ran = true;
      if (!more) s.sel = 0;
    } catch (e) { if (seq === this.searchSeq) { s.err = errOf(e); if (!more) { s.hits = []; s.more = false; } } } finally { if (seq === this.searchSeq) s.loading = false; }
  }
  /** Open a result: switch channel if needed, then jump to the message and flash it (H-27). */
  async openHit(h: SearchHit) {
    if (h.channelId !== this.active) await this.open(h.channelId);
    await this.jump(h.m.id);
  }

  // ------------------------------------------------------------------------------------------ read state
  /** Tell the server I have seen the open channel (only when the tab is visible and the list is at the bottom). */
  markRead() {
    const id = this.active;
    if (!id || document.hidden || !this.atBottom || this.detached) return;
    const last = this.messages.length ? this.messages[this.messages.length - 1].id : undefined;
    this.newBelow = false;
    void api.markRead(id, last).catch(() => {});
    this.channels = this.channels.map((c) => (c.id === id ? { ...c, unread: 0, mentions: 0 } : c));
    if (pollBus.unread[id]) pollBus.unread = { ...pollBus.unread, [id]: 0 };
  }
  setAtBottom(v: boolean) {
    this.atBottom = v;
    if (v) { this.newBelow = false; this.markRead(); }
  }

  // ------------------------------------------------------------------------------------------ poll
  onPoll = (d: PollData) => {
    if (!d.changed) return;
    if (d.reset) { void this.init(this.active); return; }
    if (d.messages?.length) {
      let pinChanged = false;
      let added = false;
      for (const m of d.messages) {
        if (String(m.channel_id) !== this.active) continue;
        const msg = toMessage(m, d.users ?? {}, this.active);
        const i = this.messages.findIndex((x) => x.id === msg.id);
        if (i >= 0) { pinChanged ||= this.messages[i].pinned !== msg.pinned; this.messages[i] = msg; }
        else if (!this.detached) { this.messages = [...this.messages, msg]; added = true; pinChanged ||= !!msg.pinned; }
      }
      if (pinChanged) { void this.refreshFlags(); void this.loadPins(); }
      if (added) {
        if (this.scroller?.nearBottom()) { void tick().then(() => this.scroller?.toBottom(true)); this.markRead(); } else this.newBelow = true;
      }
    } else void this.refreshFlags();
    if (d.unread) {
      // the channel I am reading is read: an answer computed just before my read mark must not light the Chat tab badge
      if (this.active && this.atBottom && !document.hidden && d.unread[this.active]) { pollBus.unread = { ...pollBus.unread, [this.active]: 0 }; this.markRead(); }
      this.channels = this.channels.map((c) => ({ ...c, unread: c.id === this.active && this.atBottom && !document.hidden ? 0 : d.unread![c.id] ?? 0, mentions: d.mentions?.[c.id] ?? 0 }));
      // channels that appeared or vanished (a group was approved, a challenge opened): reload the list
      const ids = d.channels ?? [];
      if (ids.length && (ids.length !== this.channels.length || ids.some((i) => !this.channels.some((c) => c.id === String(i))))) void this.reloadChannels();
    }
  };

  async reloadChannels() {
    try {
      const fresh = await api.channels();
      this.channels = fresh.map((f) => ({ ...f, unread: f.id === this.active && this.atBottom ? 0 : f.unread }));
      if (this.active && !fresh.some((c) => c.id === this.active)) await this.init();
    } catch { /* the next poll retries */ }
  }

  /** Lock, slow mode, mute, archive and pin count come with the channel list; the poll tells us when they may have changed. */
  async refreshFlags() {
    try {
      const fresh = await api.channels();
      this.channels = this.channels.map((c) => {
        const f = fresh.find((x) => x.id === c.id);
        return f ? { ...c, locked: f.locked, slow_mode_s: f.slow_mode_s, can_post: f.can_post, muted: f.muted, frozen: f.frozen, pinned_count: f.pinned_count } : c;
      });
    } catch { /* the next poll retries */ }
  }
  patchCh(p: Partial<Channel>) { this.channels = this.channels.map((c) => (c.id === this.active ? { ...c, ...p } : c)); }

  // ------------------------------------------------------------------------------------------ messages
  /** Send text and/or uploaded photos. Returns true on success (the composer then clears itself). */
  async send(text: string, photos: ChatPhoto[]): Promise<boolean> {
    const v = text.trim();
    if ((!v && !photos.length) || this.blocked) return false;
    let m: Message;
    try {
      m = await api.send(this.active, v, this.replyTo?.id, photos.map((p) => p.id));
      if (isMock && photos.length) m = { ...m, photos };
    } catch (e) {
      this.sendErr = errOf(e);
      if ((e as { code?: string }).code === 'muted') this.patchCh({ muted: true });
      return false;
    }
    this.sendErr = '';
    this.replyTo = null;
    this.drafts[this.active] = '';
    if (this.detached) { await this.open(this.active); } else if (!this.messages.some((x) => x.id === m.id)) this.messages = [...this.messages, m];
    pollNow();
    await tick();
    this.atBottom = true;
    this.scroller?.toBottom(true);
    return true;
  }

  async react(m: Message, emoji: string) {
    const i = this.messages.findIndex((x) => x.id === m.id);
    const before = i >= 0 ? this.messages[i] : null;
    if (before) {                                                         // optimistic: the poll confirms it
      const r = { ...before.reactions };
      const cur = r[emoji];
      if (cur?.me) { if (cur.n <= 1) delete r[emoji]; else r[emoji] = { n: cur.n - 1, me: false }; } else r[emoji] = { n: (cur?.n ?? 0) + 1, me: true };
      this.messages[i] = { ...before, reactions: r };
    }
    try { await api.react(m.id, emoji); } catch (e) {
      if (before && i >= 0) this.messages[i] = before;
      this.modErr = errOf(e);
    }
  }

  canEdit(m: Message): boolean {
    return !!this.me && m.author.id === this.me.id && !m.deleted && !m.system && !this.blocked && Date.now() - new Date(m.at).getTime() < 15 * 60_000;
  }
  canDelete(m: Message): boolean {
    return !m.deleted && !m.system && !this.ch?.frozen && (this.isTeacher || (!!this.me && m.author.id === this.me.id));
  }

  async saveEdit(m: Message, text: string): Promise<boolean> {
    const v = text.trim();
    if (!v || v === m.text) { this.editing = null; return true; }
    try {
      const r = isMock ? { ...m, text: v, edited: true } : await chatX.edit(this.active, m.id, v);
      const i = this.messages.findIndex((x) => x.id === m.id);
      if (i >= 0) this.messages[i] = r;
      this.editing = null; this.modErr = '';
      return true;
    } catch (e) { this.modErr = errOf(e); return false; }
  }

  async doDelete() {
    const a = this.delAsk; if (!a || a.busy) return;
    a.busy = true; a.err = '';
    try {
      const r = isMock ? { ...a.m, deleted: true, photos: [], text: '' } : await chatX.remove(this.active, a.m.id);
      const i = this.messages.findIndex((x) => x.id === a.m.id);
      if (i >= 0) this.messages[i] = r;
      if (r.deleted) this.pins = this.pins.filter((p) => p.id !== a.m.id);
      this.delAsk = null;
      toast(t('chat.delete_done'));
      void this.refreshFlags();
    } catch (e) { a.err = errOf(e); a.busy = false; }
  }

  // ------------------------------------------------------------------------------------------ teacher tools (H-09, H-10, H-12, H-25)
  async togglePins() {
    if (this.view === 'pins') { this.view = 'chat'; await tick(); if (!this.detached) this.scroller?.toBottom(); return; }
    this.view = 'pins'; await this.loadPins();
  }
  async pinMsg(m: Message, on: boolean) {
    this.modErr = '';
    try {
      const r = await chatMod.pin(this.active, m.id, on);
      const i = this.messages.findIndex((x) => x.id === r.id);
      if (i >= 0) this.messages[i] = r;
      toast(t(on ? 'chat.pin_done' : 'chat.unpin_done'));
      await this.refreshFlags();
      await this.loadPins();
    } catch (e) { this.modErr = errOf(e); }
  }
  /** Click on a pin or a reply quote: show that message in the chat; when it is not loaded, load the page around it. */
  async jump(id: number) {
    this.view = 'chat'; this.modErr = '';
    await tick();
    if (!this.messages.some((x) => x.id === id)) {
      try { this.messages = await chatMod.around(this.active, id); this.detached = true; this.more = true; } catch (e) { this.modErr = errOf(e); return; }
      await tick();
    }
    this.scroller?.to(id);
    this.flash = id;
    setTimeout(() => { if (this.flash === id) this.flash = null; }, 2200);
  }
  async setLock(on: boolean) {
    this.modErr = '';
    try { this.patchCh({ locked: await chatMod.lock(this.active, on) }); toast(t(on ? 'chat.mod.locked_done' : 'chat.mod.unlocked_done')); } catch (e) { this.modErr = errOf(e); }
  }
  async setSlow(n: number) {
    this.modErr = '';
    try { this.patchCh({ slow_mode_s: await chatMod.slowMode(this.active, n) }); toast(n ? t('chat.mod.slow_set', { n }) : t('chat.mod.slow_off')); } catch (e) { this.modErr = errOf(e); }
  }
  async openHist(m: Message) {
    this.hist = { m, items: null, err: '' };
    try { const items = await chatMod.history(m.id); if (this.hist) this.hist.items = items; } catch (e) { if (this.hist) this.hist.err = errOf(e); }
  }
  openMute(m: Message) { this.muteAsk = { m, duration: '10m', global: false, reason: '', err: '', busy: false }; }
  async doMute() {
    const a = this.muteAsk; if (!a || a.busy) return;
    a.busy = true; a.err = '';
    try {
      await chatMod.mute(this.active, a.m.author.id, a.duration, a.global ? 'global' : 'channel', a.reason.trim());
      toast(t('chat.mod.muted_done', { name: a.m.author.name }));
      this.muteAsk = null;
      void this.loadMembers();
    } catch (e) { a.err = errOf(e); a.busy = false; }
  }
  async loadMutes() {
    try {
      const [items, ppl] = await Promise.all([chatMod.mutes(this.active), api.people()]);
      const names = new Map(ppl.map((p) => [p.id, p.name]));
      for (const p of this.members) names.set(p.id, p.nickname);
      if (this.mutesOpen) this.mutesOpen = { items, names, err: '' };        // the dialog may have been closed meanwhile
    } catch (e) { if (this.mutesOpen) this.mutesOpen = { items: [], names: new Map(), err: errOf(e) }; }
  }
  async openMutes() { this.mutesOpen = { items: null, names: new Map(), err: '' }; await this.loadMutes(); }
  async lift(x: ChatMute) {
    try { await chatMod.mute(this.active, x.user_id, 'lift', x.scope); toast(t('chat.mod.lifted')); await this.loadMutes(); void this.loadMembers(); }
    catch (e) { if (this.mutesOpen) this.mutesOpen.err = errOf(e); }
  }
}
