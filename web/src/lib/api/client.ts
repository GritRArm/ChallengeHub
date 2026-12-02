/** File: client.ts
 *  What: the real fetch client. Sends X-CHUB: 1 on every non-GET (CSRF guard). Every error body is
 *        {error: code, ...params}; ApiError carries the code and params, and its message is the text errors.<code>
 *        with the params filled into {placeholders}. The adapters in this file turn the server's JSON into the
 *        shapes the screens use (the mock layer produces the same shapes).
 *  API data: /api/state, /api/me, /api/challenges/..., /api/poll, /api/channels, /api/notifications, /api/home.
 *        New student screens use the `real` object at the bottom (setup, sign-in, repo, commits, groups...).
 */
import { checkVersion } from '../version';
import { t } from '../i18n.svelte';
import { uid } from '../uid';
import { pollBus, subscribe as onPoll } from '../poll.svelte';
import type {
  Api, AppState, Board, BoardRow, Card, Channel, ChatMember, ChatMute, ChatPhoto, SearchHit, ChallengeFull, ChallengeLite, ControlState, PoolSizes, LibFolder, AutoSplit, DiffItem, EvalDetail, Latency, Me,
  Message, MsgHistory, MyEvalRow, MyEvals, NeedsItem, Notif, Outcome, Prefs, Role,
} from './types';

/** Texts for server errors: errors.<code> with the extra fields of the error body as {placeholders}. */
export class ApiError extends Error {
  params: Record<string, unknown>;
  constructor(public code: string, public status: number, params: Record<string, unknown> = {}) {
    const flat: Record<string, string | number> = {};
    for (const [k, v] of Object.entries(params)) if (typeof v === 'string' || typeof v === 'number') flat[k] = v;
    super(t(`errors.${code}`, flat));
    this.params = params;
  }
}

type AuthHook = (e: ApiError) => void;
let authHook: AuthHook | null = null;
/** The shell registers a hook so a signed-out or must-change-password answer sends the user to the right page. */
export function setAuthHook(h: AuthHook) { authHook = h; }

async function raw(method: string, path: string, body?: unknown, init: RequestInit = {}): Promise<Response> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (method !== 'GET') headers['X-CHUB'] = '1';
  let payload: BodyInit | undefined;
  if (body instanceof Blob || body instanceof ArrayBuffer) payload = body as BodyInit;
  else if (body !== undefined) { headers['Content-Type'] = 'application/json'; payload = JSON.stringify(body); }
  let res: Response;
  try {
    // init first: its own `headers` must not replace ours (that dropped X-CHUB → 403 on avatar uploads)
    res = await fetch(path, { ...init, method, headers: { ...headers, ...(init.headers as object) }, body: payload, credentials: 'same-origin' });
  } catch {
    throw new ApiError('network', 0);
  }
  checkVersion(res);                                                    // O-45: the hub was upgraded → reload once
  return res;
}

async function call<T>(method: string, path: string, body?: unknown, init: RequestInit = {}): Promise<T> {
  const res = await raw(method, path, body, init);
  if (method !== 'GET') forget('', ['board:']);                           // a change: drop short-lived reads (the board has its own live updates)
  if (res.status === 304) return undefined as T;
  if (!res.ok) {
    let j: Record<string, unknown> = {};
    try { j = await res.json(); } catch { /* not JSON */ }
    const { error, ...params } = j as { error?: string };
    const e = new ApiError(typeof error === 'string' ? error : 'server', res.status, params);
    if (['signed_out', 'waiting_for_approval', 'must_change_password'].includes(e.code)) authHook?.(e);
    throw e;
  }
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T);
}
const get = <T>(p: string) => call<T>('GET', p);
const post = <T>(p: string, b?: unknown) => call<T>('POST', p, b ?? {});

/* ------------------------------------------------------------------ SPEED: cache layer (board and speed work, 2026-12)
 * One small memo for reads: a recent answer is returned at once, a request already in flight is shared (no double
 * fetch), and screens can `peek` the last answer to draw immediately while a fresh one loads (cache-first).
 * Every write (POST/PATCH/DELETE) forgets the short-lived entries, so nobody sees an old answer after a change. */
interface Slot { at: number; data?: unknown; p?: Promise<unknown> }
const memoMap = new Map<string, Slot>();
export function memo<T>(key: string, ttl: number, load: () => Promise<T>, fresh = false): Promise<T> {
  const s = memoMap.get(key);
  if (s?.p && (!fresh || Date.now() - s.at < 150)) return s.p as Promise<T>;       // share the request already on its way
  if (!fresh && s && s.data !== undefined && Date.now() - s.at < ttl) return Promise.resolve(s.data as T);
  const slot: Slot = { at: Date.now(), data: s?.data };
  const p = load().then((d) => { slot.data = d; slot.at = Date.now(); slot.p = undefined; return d; }, (e) => { if (memoMap.get(key) === slot) { if (slot.data === undefined) memoMap.delete(key); else slot.p = undefined; } throw e; });
  slot.p = p;
  memoMap.set(key, slot);
  return p;
}
/** The last answer for this key, even when it is old; undefined when there is none. */
export const peek = <T>(key: string): T | undefined => memoMap.get(key)?.data as T | undefined;
/** Forget cached answers whose key starts with the prefix (all of them when empty), except those listed. */
export function forget(prefix = '', keep: string[] = []) { for (const k of [...memoMap.keys()]) if (k.startsWith(prefix) && !keep.some((x) => k.startsWith(x))) memoMap.delete(k); }
/** First-load answers asked for in parallel at start (see preboot): the shell takes each one once instead of asking again. */
const preload = new Map<string, Promise<unknown>>();
function takePreload<T>(key: string, fallback: () => Promise<T>): Promise<T> {
  const p = preload.get(key);
  preload.delete(key);
  return p ? (p as Promise<T>).catch(fallback) : fallback();
}

/* ------------------------------------------------------------------ small shared helpers */
const LAT: Record<string, Latency> = { pass: 'pass', '1': '1', '2': '2', '3': '3', bad_output: 'bad_output', not_measured: 'not_measured', fail: '1' };
const lat = (v: unknown): Latency => LAT[String(v)] ?? 'not_measured';
const OUTCOMES = new Set(['ok', 'own_fail', 'grey', 'running', 'queued', 'empty']);
const outcome = (v: unknown): Outcome => (OUTCOMES.has(String(v)) ? (v as Outcome) : 'grey');
const themeAlias: Record<string, string> = { 'midnight-glass': 'midnight', 'sunset-synth': 'sunset' };
export const themeId = (id: string) => themeAlias[id] ?? id;

function reasonText(category: string | null, message: string | null): string | null {
  if (!category && !message) return null;
  const c = category ? t(`category.${category}`) : '';
  return [c, message].filter(Boolean).join(': ');
}

/* ------------------------------------------------------------------ users and state */
function toMe(u: any): Me { // eslint-disable-line @typescript-eslint/no-explicit-any
  return {
    id: u.id, name: u.name ?? u.nickname, nickname: u.nickname, role: u.role as Role, avatar: u.avatar ?? null, entrant_id: 0,
    status: u.status, username: u.username, must_change: !!u.must_change, reject_reason: u.reject_reason, requested_role: u.requested_role,
    cohort: u.cohort, class_id: u.class_id, gogs_state: u.gogs_state, gogs_user: u.gogs_user, gogs_url_given: u.gogs_url_given, prefs: u.prefs ?? {},
  };
}
function toState(s: any): AppState { // eslint-disable-line @typescript-eslint/no-explicit-any
  return { ...s, user: s.user ? toMe(s.user) : null, default_theme: themeId(s.default_theme ?? 'midnight') };
}

/* ------------------------------------------------------------------ board */
const boardSig = new Map<string, string>();

function adaptBoard(r: any): Board { // eslint-disable-line @typescript-eslint/no-explicit-any
  const ch = r.challenge;
  const rows: BoardRow[] = r.rows.map((x: any) => ({ // eslint-disable-line @typescript-eslint/no-explicit-any
    ...x,
    entrant: { ...x.entrant, members: (x.entrant.members ?? []).map((m: any) => ({ ...m, name: m.name ?? m.nickname ?? '' })) }, // eslint-disable-line @typescript-eslint/no-explicit-any
    commit: x.commit ?? null,
    commit_evals: x.commit_evals ?? [],
    chips: (x.chips ?? []).map((c: any) => ({ kind: c.kind, rank: c.rank })), // eslint-disable-line @typescript-eslint/no-explicit-any
    cards: Object.fromEntries(Object.entries(x.cards ?? {}).map(([n, c]: [string, any]) => [n, { // eslint-disable-line @typescript-eslint/no-explicit-any
      raw: c.raw ?? null, after: c.after ?? null, pillars: c.pillars ?? null, outcome: outcome(c.outcome), top: !!c.top, latency: lat(c.latency), reason: c.reason ?? null,
    } as Card])),
  }));
  const mine = rows.find((x) => x.mine);
  const idx = r.unranked_from;
  return {
    challenge: { ...ch, mode: ch.mode ?? 'individual', server_now: r.server_now, current_eval: ch.current_eval ?? null, pillar_labels: ch.pillar_labels ?? ['mAP', 'FP'] },
    columns: r.columns, rows, unranked_from: typeof idx === 'number' && idx < rows.length ? idx + 1 : null, me: mine?.entrant.id,
    final: r.final ?? null,
  };
}

function fetchBoard(slug: string, fresh = false): Promise<Board> {
  return memo<Board>(`board:${slug}`, 2500, async () => {
    const r = await get<any>(`/api/challenges/${slug}/board`); // eslint-disable-line @typescript-eslint/no-explicit-any
    const sig = JSON.stringify(r);
    const old = peek<Board>(`board:${slug}`);
    if (old && boardSig.get(slug) === sig) return old;                    // nothing changed: the same object, so the screen does not redraw
    boardSig.set(slug, sig);
    if (old) { forget(`mine:${slug}`); forget(`eval:${slug}:`); }          // a newer snapshot: my evals and eval pages may have new numbers
    return adaptBoard(r);
  }, fresh);
}
/** The last board we have for this challenge (cache-first: draw it now, ask for the fresh one right after). */
export const peekBoard = (slug: string) => peek<Board>(`board:${slug}`);

/* ------------------------------------------------------------------ evals */
function toEvalRow(e: any, card: Card | undefined): MyEvalRow { // eslint-disable-line @typescript-eslint/no-explicit-any
  const state = outcome(e.state);
  return {
    number: e.number, at: e.at, outcome: state, raw: e.raw ?? null, after: e.after ?? null,
    map: e.pillars?.map50 ?? null, fp: e.pillars?.fp ?? null, p95_ms: e.p95_ms ? Math.round(e.p95_ms) : null,
    latency: card?.latency ?? lat(e.latency), sha7: e.sha7, top: !!card?.top, reason: reasonText(e.category, e.message) ?? card?.reason ?? null,
  };
}

/** E-04: live evals still due before the end, from the next slot and the interval (eval hours make it lower). */
function evalsLeft(c: { state: string; next_eval_at: string | null; end_at: string; interval_min: number }): number | null {
  if (!['open', 'paused'].includes(c.state) || !c.next_eval_at || !c.end_at || !c.interval_min) return null;
  const span = Date.parse(c.end_at) - Date.parse(c.next_eval_at);
  return span < 0 ? 0 : Math.floor(span / (c.interval_min * 60_000)) + 1;
}

const myEvals = (slug: string): Promise<MyEvals> => memo(`mine:${slug}`, 15_000, () => loadMyEvals(slug));
async function loadMyEvals(slug: string): Promise<MyEvals> {
  const [r, b] = await Promise.all([get<any>(`/api/challenges/${slug}/evals/mine`), fetchBoard(slug)]); // eslint-disable-line @typescript-eslint/no-explicit-any
  const row = b.rows.find((x) => x.mine);
  const rows = (r.evals as any[]).filter((e) => e.kind === 'live').map((e) => toEvalRow(e, row?.cards[e.number])); // eslint-disable-line @typescript-eslint/no-explicit-any
  const fin = (r.evals as any[]).filter((e) => e.kind === 'final').sort((a, b) => b.number - a.number)[0]; // eslint-disable-line @typescript-eslint/no-explicit-any
  return {
    entrant: { id: r.entrant?.id ?? 0, name: r.entrant?.name ?? '', repo: r.entrant?.repo ?? '' },
    rows,
    left: evalsLeft(b.challenge),
    final: fin ? { number: fin.number, hidden: !!fin.hidden, outcome: outcome(fin.state), raw: fin.raw ?? null, after: fin.after ?? null,
      reason: reasonText(fin.category, fin.message) } : null,
    window: {
      official: row?.official ?? null, provisional: row?.provisional ?? null, counted: row?.evals_counted ?? 0, min: b.challenge.min_evals,
      rank: row?.rank ?? null, of: b.rows.filter((x) => x.rank != null).length,
    },
  };
}

const evalDetail = (slug: string, n: number, entrant?: number, kind: 'live' | 'final' = 'live'): Promise<EvalDetail> =>
  memo(`eval:${slug}:${kind}:${n}:${entrant ?? 0}`, 20_000, () => loadEvalDetail(slug, n, entrant, kind));
async function loadEvalDetail(slug: string, n: number, entrant?: number, kind: 'live' | 'final' = 'live'): Promise<EvalDetail> {
  const q = entrant ? `?entrant=${entrant}` : '';
  const [d, full, b] = await Promise.all([get<any>(`/api/challenges/${slug}/evals/${kind}/${n}${q}`), challengeFull(slug), fetchBoard(slug)]); // eslint-disable-line @typescript-eslint/no-explicit-any
  const row = b.rows.find((x) => (entrant ? x.entrant.id === entrant : x.mine));
  const card = kind === 'live' ? row?.cards[n] : undefined;
  const cardNums = b.rows.flatMap((x) => Object.keys(x.cards ?? {}).map(Number));
  const res = d.result ?? {};
  const classes: { key: string; name: string }[] = d.classes ?? [];
  const gallery: any[] = d.gallery ?? []; // eslint-disable-line @typescript-eslint/no-explicit-any
  const base: EvalDetail = {
    number: d.eval.number, at: d.eval.at, outcome: outcome(res.state), reason: reasonText(res.category, res.message),
    raw: res.raw ?? null, after: res.after ?? null,
    pillars: { mAP: res.pillars?.map50 ?? 0, FP: res.pillars?.fp ?? 0 },
    rank_in_eval: res.rank ?? null, hidden: !!d.hidden, n_images: d.eval.n_images, sha7: res.sha7 ?? '', kind,
    entrant: entrant && row ? { id: entrant, name: row.entrant.name } : null,
    last: cardNums.length ? Math.max(...cardNums) : null, images_shown: Array.isArray(d.gallery),
    classes: Object.entries(res.per_class ?? {}).map(([i, c]: [string, any]) => ({ // eslint-disable-line @typescript-eslint/no-explicit-any
      name: classes[+i]?.name ?? `#${i}`, ap: c.ap ?? 0, tp: c.tp ?? 0, fp: c.fp ?? 0, fn: Math.max(0, (c.n_gt ?? 0) - (c.tp ?? 0)),
    })),
    latency: {
      p50: Math.round(res.latency?.p50 ?? 0), p95: Math.round(res.latency?.p95 ?? 0), max: Math.round(res.latency?.max ?? 0),
      limit: Math.round(full.settings.latency_ms ?? 0), streak: ['1', '2', '3'].includes(card?.latency ?? '') ? +(card!.latency) : 0,
      measured: Math.max(0, d.eval.n_images - 3), verdict: card?.latency ?? lat(res.latency?.state),
    },
    logs: d.log ? String(d.log).split('\n').filter((l: string, i: number, a: string[]) => l || i < a.length - 1) : [],
    images: gallery.map((g) => {
      const name = (c: number) => classes[c]?.name ?? String(c);
      const tp = (g.pred ?? []).filter((p: any) => p.tp); // eslint-disable-line @typescript-eslint/no-explicit-any
      const fp = (g.pred ?? []).filter((p: any) => !p.tp); // eslint-disable-line @typescript-eslint/no-explicit-any
      const fn = (g.gt ?? []).filter((x: any) => x.matched === false); // eslint-disable-line @typescript-eslint/no-explicit-any
      const total = tp.length + fp.length + fn.length;
      const box = (x: any): [number, number, number, number] => [x.x1, x.y1, x.x2, x.y2]; // eslint-disable-line @typescript-eslint/no-explicit-any
      return {
        id: `img-${g.idx}`, url: g.url, w: g.w, h: g.h, score: total ? Math.round((tp.length / total) * 1000) / 10 : 100,
        gt: (g.gt ?? []).map((x: any) => ({ box: box(x), cls: name(x.cls) })), // eslint-disable-line @typescript-eslint/no-explicit-any
        tp: tp.map((x: any) => ({ box: box(x), cls: name(x.cls), conf: x.conf })), // eslint-disable-line @typescript-eslint/no-explicit-any
        fp: fp.map((x: any) => ({ box: box(x), cls: name(x.cls), conf: x.conf })), // eslint-disable-line @typescript-eslint/no-explicit-any
        fn: fn.map((x: any) => ({ box: box(x), cls: name(x.cls) })), // eslint-disable-line @typescript-eslint/no-explicit-any
      };
    }),
  };
  return base;
}

/* ------------------------------------------------------------------ challenges and control */
const fullCache = new Map<string, { at: number; data: ChallengeFull }>();
async function challengeFull(slug: string, fresh = false): Promise<ChallengeFull> {
  const hit = fullCache.get(slug);
  if (!fresh && hit && Date.now() - hit.at < 20_000) return hit.data;
  const r = await get<{ challenge: ChallengeFull }>(`/api/challenges/${slug}`);
  fullCache.set(slug, { at: Date.now(), data: r.challenge });
  return r.challenge;
}

/* ------------------------------------------------------------------ chat */
const peopleCache = new Map<number, string>();
function toMessage(m: any, users: Record<string, any>, channel: string): Message { // eslint-disable-line @typescript-eslint/no-explicit-any
  const u = users[String(m.author_id)];
  if (u) peopleCache.set(u.id, u.nickname);
  const rt = m.reply_to;
  return {
    id: m.id, channel,
    author: { id: m.author_id ?? 0, name: u?.nickname ?? t('chat.system_author'), role: (u?.role ?? 'teacher') as Role, avatar: u?.avatar ?? null },
    at: m.created_at, text: m.body ?? '',
    reply_to: rt ? { id: rt.id, author: users[String(rt.author_id)]?.nickname ?? '', text: rt.deleted ? '' : rt.snippet, deleted: !!rt.deleted } : null,
    photos: m.attachments ?? [],
    reactions: Object.fromEntries(Object.entries(m.reactions ?? {}).map(([k, v]: [string, any]) => [k, { n: v.n, me: !!v.mine }])), // eslint-disable-line @typescript-eslint/no-explicit-any
    // the server names the text `key` ("challenge.paused", "text"); the chat screens read it as `kind`
    system: m.system ? { kind: String(m.system.kind ?? m.system.key ?? ''), params: m.system.params ?? {} } : null, mentions_me: !!m.mentions_me, deleted: !!m.deleted, edited: !!m.edited_at, pinned: !!m.pinned,
  };
}
export { toMessage };

function toChannel(c: any): Channel { // eslint-disable-line @typescript-eslint/no-explicit-any
  return { id: String(c.id), name: c.name, topic: '', challenge: c.challenge ?? null, unread: c.unread ?? 0, mentions: c.mentions ?? 0, kind: c.kind, can_post: !!c.can_post, locked: !!c.locked, slow_mode_s: c.slow_mode_s,
    muted: !!c.muted, frozen: !!c.frozen, pinned_count: c.pinned_count ?? 0 };
}

/** Teacher moderation of the chat (H-09, H-12, H-25). The server answers 403 for anyone else. */
export const chatMod = {
  async pin(channel: string, id: number, pinned: boolean): Promise<Message> {
    const r = await post<any>(`/api/messages/${id}/pin`, { pinned }); // eslint-disable-line @typescript-eslint/no-explicit-any
    return toMessage(r.message, r.users, channel);
  },
  async pins(channel: string): Promise<Message[]> {
    const r = await get<any>(`/api/channels/${channel}/pins`); // eslint-disable-line @typescript-eslint/no-explicit-any
    return (r.messages as any[]).map((m) => toMessage(m, r.users, channel)); // eslint-disable-line @typescript-eslint/no-explicit-any
  },
  /** A page of messages around one id (jump to a pinned message that is not loaded). */
  async around(channel: string, id: number): Promise<Message[]> {
    const r = await get<any>(`/api/channels/${channel}/messages?around=${id}`); // eslint-disable-line @typescript-eslint/no-explicit-any
    return (r.messages as any[]).map((m) => toMessage(m, r.users, channel)); // eslint-disable-line @typescript-eslint/no-explicit-any
  },
  history: async (id: number) => (await get<{ history: MsgHistory[] }>(`/api/messages/${id}/history`)).history,
  lock: async (channel: string, locked: boolean) => (await post<{ locked: boolean }>(`/api/channels/${channel}/lock`, { locked })).locked,
  slowMode: async (channel: string, seconds: number) => (await post<{ slow_mode_s: number }>(`/api/channels/${channel}/slowmode`, { seconds })).slow_mode_s,
  /** duration: 10m | 1h | 1d | until_lifted | lift (lift needs the same scope the mute was made with). */
  mute: (channel: string, userId: number, duration: string, scope: 'channel' | 'global' = 'channel', reason = '') =>
    post<{ until?: string | null; lifted?: number }>(`/api/channels/${channel}/mute`, { user_id: userId, duration, scope, reason }),
  mutes: async (channel: string) => (await get<{ mutes: ChatMute[] }>(`/api/channels/${channel}/mutes`)).mutes,
};

/* ------------------------------------------------------------------ CHAT PAGE (redesign 2026-12: photos, edit, delete, people, older pages)
 * Used by views/chat/*. Real server only: in the preview (mock) layer views/chat/state.svelte.ts uses api.messages and searches those. */
export const chatX = {
  /** One photo as the raw request body (like the avatar upload). It waits in the composer until the message is sent. */
  async uploadPhoto(channel: string, file: Blob): Promise<ChatPhoto> {
    return (await call<{ attachment: ChatPhoto }>('POST', `/api/channels/${channel}/attachments`, file)).attachment;
  },
  async edit(channel: string, id: number, text: string): Promise<Message> {
    const r = await call<any>('PATCH', `/api/messages/${id}`, { body: text }); // eslint-disable-line @typescript-eslint/no-explicit-any
    return toMessage(r.message, r.users, channel);
  },
  /** Author: tombstone. Teacher: "removed by teacher", the original stays in the audit (H-10). */
  async remove(channel: string, id: number, reason = ''): Promise<Message> {
    const r = await call<any>('DELETE', `/api/messages/${id}`, reason ? { reason } : undefined); // eslint-disable-line @typescript-eslint/no-explicit-any
    return toMessage(r.message, r.users, channel);
  },
  members: async (channel: string) => (await get<{ members: ChatMember[] }>(`/api/channels/${channel}/members`)).members,
  /** Older page (50 messages before `beforeId`), oldest first, and whether more exist. */
  async older(channel: string, beforeId: number): Promise<{ messages: Message[]; more: boolean }> {
    const r = await get<any>(`/api/channels/${channel}/messages?before=${beforeId}`); // eslint-disable-line @typescript-eslint/no-explicit-any
    return { messages: (r.messages as any[]).map((m) => toMessage(m, r.users, channel)), more: !!r.has_before }; // eslint-disable-line @typescript-eslint/no-explicit-any
  },
  /** Message search (H-34): newest first, 25 per page; `before` = id of the last hit of the page before. */
  async search(p: { q: string; channel?: string; from?: number; photo?: boolean; before?: number }): Promise<{ hits: SearchHit[]; more: boolean }> {
    const qs = new URLSearchParams({ q: p.q });
    if (p.channel) qs.set('channel', p.channel);
    if (p.from) qs.set('from', String(p.from));
    if (p.photo) qs.set('has', 'photo');
    if (p.before) qs.set('before', String(p.before));
    const r = await get<any>(`/api/chat/search?${qs}`); // eslint-disable-line @typescript-eslint/no-explicit-any
    return { hits: (r.results as any[]).map((m) => ({ m: toMessage(m, r.users, String(m.channel_id)), channelId: String(m.channel_id), channelName: m.channel_name ?? '' })), more: !!r.more }; // eslint-disable-line @typescript-eslint/no-explicit-any
  },
  /** The latest page with the "more before" flag (the plain api.messages() drops the flag). */
  async latest(channel: string): Promise<{ messages: Message[]; more: boolean }> {
    const r = await get<any>(`/api/channels/${channel}/messages`); // eslint-disable-line @typescript-eslint/no-explicit-any
    return { messages: (r.messages as any[]).map((m) => toMessage(m, r.users, channel)), more: !!r.has_before }; // eslint-disable-line @typescript-eslint/no-explicit-any
  },
};

/* ------------------------------------------------------------------ teacher home */
/** Numbers and words of an alert (percent, mismatched, checked, free_gb…) for its text placeholders. */
function alertParams(a: Record<string, unknown>): Record<string, string> {
  return Object.fromEntries(Object.entries(a).filter(([, v]) => typeof v === 'number' || typeof v === 'string')
    .map(([k, v]) => [k, typeof v === 'number' && !Number.isInteger(v) ? v.toFixed(1) : String(v)]));
}
function needsFrom(h: any): NeedsItem[] { // eslint-disable-line @typescript-eslint/no-explicit-any
  const out: NeedsItem[] = [];
  const at = h.server_now;
  let id = 0;
  const s = h.signups ?? [];
  if (s.length) {
    out.push({ id: ++id, kind: 'signup', title: t('needs.signups', { n: s.length }), detail: s.slice(0, 3).map((x: any) => x.nickname).join(', '), at: s[0].created_at, // eslint-disable-line @typescript-eslint/no-explicit-any
      actions: [{ id: 'approve_signups', label: t('needs.approve_all'), primary: true }, { id: 'open_users', label: t('needs.review'), href: '/c/{slug}/admin' }] });
  }
  for (const g of h.group_proposals ?? []) {
    out.push({ id: ++id, kind: 'group', title: t('needs.group', { name: g.name }), detail: g.slug, at,
      actions: [{ id: `group_approve:${g.id}`, label: t('needs.approve'), primary: true }, { id: `group_reject:${g.id}`, label: t('needs.decline'), danger: true }] });
  }
  if (h.gt_inbox) out.push({ id: ++id, kind: 'gt', title: t('needs.gt', { n: h.gt_inbox }), detail: t('needs.gt_detail'), at, actions: [{ id: 'open_gt', label: t('needs.open_inbox'), primary: true, href: '/c/{slug}/data/inbox' }] });
  for (const f of h.flags ?? []) out.push({ id: ++id, kind: 'flag', title: t('needs.flag', { kind: t(`needs.flag_kind.${f.kind}`) }), detail: f.slug ?? '', at: f.created_at, actions: [{ id: 'open_flag', label: t('needs.review'), primary: true, href: `/c/${f.slug ?? '{slug}'}/validate/flags` }] });
  for (const a of h.alerts ?? []) out.push({ id: ++id, kind: 'alert', title: t(`needs.alert.${a.kind}`, { ...alertParams(a), state: a.kind === 'gogs' && a.state ? t(`gogs_state.${a.state}`) : (a.state ?? '') }), detail: t(`needs.alert_detail.${a.kind}`, alertParams(a)), at, actions: [{ id: 'open_admin', label: t('needs.open_admin'), href: a.kind === 'gogs_ids_reset' || a.kind === 'gogs' ? '/c/{slug}/admin/gogs' : a.kind === 'signup_refused' ? '/c/{slug}/admin/site' : '/c/{slug}/admin/health' }] });
  for (const f of h.finals_waiting ?? []) out.push({ id: ++id, kind: 'final', title: t('needs.final', { title: f.title }), detail: t('needs.final_detail'), at, actions: [{ id: 'open_control', label: t('needs.open_control'), primary: true, href: `/c/${f.slug}/control` }] });
  return out;
}
let lastHome: any = null; // eslint-disable-line @typescript-eslint/no-explicit-any

/* ------------------------------------------------------------------ the Api used by the existing screens */
export const client: Api = {
  mock: false,
  state: async () => toState(await takePreload('state', () => get('/api/state'))),
  async me() {
    const s = await get<any>('/api/state'); // eslint-disable-line @typescript-eslint/no-explicit-any
    if (!s.user) throw new ApiError('signed_out', 401);
    return toMe(s.user);
  },
  async challenges(): Promise<ChallengeLite[]> {
    const r = await takePreload('challenges', () => get<{ challenges: ChallengeLite[] }>('/api/challenges'));
    return r.challenges.map((c) => ({ slug: c.slug, title: c.title, state: c.state, mode: c.mode }));
  },
  board: (slug) => fetchBoard(slug, true),
  onBoard(slug, cb) {
    let last = pollBus.boardVersions[slug];
    return onPoll(async () => {
      const v = pollBus.boardVersions[slug];
      if (v === undefined || v === last) return;
      last = v;
      try { cb(await fetchBoard(slug, true)); } catch { /* the next poll retries */ }
    });
  },
  myEvals,
  async commits(slug) {
    const b = await fetchBoard(slug);
    return Object.fromEntries(b.rows.map((r) => [r.entrant.id, r.commit_evals ?? []]));
  },
  evalDetail: (slug, n, kind, entrant) => evalDetail(slug, n, entrant, kind ?? 'live'),
  async control(slug): Promise<ControlState> {
    const challenge = await challengeFull(slug, true);
    const [health, check] = await Promise.all([
      get<any>('/api/admin/health').catch(() => null), // eslint-disable-line @typescript-eslint/no-explicit-any
      challenge.state === 'draft' ? get<{ problems: string[]; warnings: string[]; details?: Record<string, Record<string, unknown>> }>(`/api/challenges/${slug}/open-check`).catch(() => null) : Promise.resolve(null),
    ]);
    return { challenge, health, open_check: check };
  },
  async saveControl(slug, changes, rowVersion) {
    const r = await call<{ challenge: ChallengeFull; diff: DiffItem[] }>('PATCH', `/api/challenges/${slug}`, { ...changes, row_version: rowVersion });
    fullCache.set(slug, { at: Date.now(), data: r.challenge });
    return r;
  },
  async lifecycle(slug, action, body) {
    const r = await post<{ challenge: ChallengeFull }>(`/api/challenges/${slug}/${action}`, body);
    fullCache.set(slug, { at: Date.now(), data: r.challenge });
    return r.challenge;
  },
  async announceDraft(slug) { return (await get<{ items: DiffItem[] }>(`/api/challenges/${slug}/announcement-draft`)).items; },
  async announce(slug, text, auditIds) { await post(`/api/challenges/${slug}/announce`, { text, audit_ids: auditIds }); },
  async runNow(slug) { await post(`/api/challenges/${slug}/run-now`); },
  async skipNext(slug) { return !!(await post<{ skip_next: boolean }>(`/api/challenges/${slug}/skip-next`)).skip_next; },
  async tvLink(slug, create) {
    if (!create) { await call('DELETE', `/api/challenges/${slug}/tv-link`); return null; }
    return (await post<{ url: string }>(`/api/challenges/${slug}/tv-link`)).url;
  },
  async channels() { return (await get<{ channels: any[] }>('/api/channels')).channels.map(toChannel); }, // eslint-disable-line @typescript-eslint/no-explicit-any
  async messages(channel) {
    const r = await get<any>(`/api/channels/${channel}/messages`); // eslint-disable-line @typescript-eslint/no-explicit-any
    return (r.messages as any[]).map((m) => toMessage(m, r.users, channel)); // eslint-disable-line @typescript-eslint/no-explicit-any
  },
  async send(channel, text, replyTo, photos) {
    const r = await post<any>(`/api/channels/${channel}/messages`, { body: text, reply_to: replyTo ?? null, client_msg_id: uid(), ...(photos?.length ? { attachments: photos } : {}) }); // eslint-disable-line @typescript-eslint/no-explicit-any
    return toMessage(r.message, r.users, channel);
  },
  async react(id, kind) { await post(`/api/messages/${id}/reactions`, { kind }); },
  async markRead(channel, lastId) { await post(`/api/channels/${channel}/read`, lastId ? { last_read_id: lastId } : {}); },
  async notifications() {
    const r = await takePreload('notifications', () => get<{ notifications: any[] }>('/api/notifications?limit=30')); // eslint-disable-line @typescript-eslint/no-explicit-any
    return r.notifications.map((n): Notif => ({ id: n.id, kind: n.kind, payload: n.payload ?? {}, at: n.created_at, read: !!n.read }));
  },
  async markNotifsRead(ids) { await post('/api/notifications/read', ids ? { ids } : { all: true }); },
  async needsYou() { lastHome = await memo('home', 6000, () => get<any>('/api/home')); return needsFrom(lastHome); }, // eslint-disable-line @typescript-eslint/no-explicit-any
  async resolveNeeds(id, action) {
    if (action === 'approve_signups') {
      for (const s of lastHome?.signups ?? []) await post(`/api/users/${s.id}/approve`, {});
    } else if (action.startsWith('group_approve:')) {
      await post(`/api/groups/${action.split(':')[1]}/decide`, { approve: true });
    } else if (action.startsWith('group_reject:')) {
      await post(`/api/groups/${action.split(':')[1]}/decide`, { approve: false, reason: t('needs.decline_reason') });
    }
    void id;
  },
  async savePrefs(p: Partial<Prefs>) {
    const out: Record<string, unknown> = {};
    if (p.theme !== undefined) out.theme = p.theme;
    if (p.accent !== undefined) out.accent = p.accent;
    if (p.density !== undefined) out.density = p.density;
    if (p.size !== undefined) out.text_size = p.size;
    if (p.motion !== undefined) out.motion = p.motion;
    if (p.chatWidth !== undefined) out.chat_width = Math.round(p.chatWidth);
    if (p.chatOpen !== undefined) out.chat_open = p.chatOpen;
    if (p.locale !== undefined) out.locale = p.locale;
    if (Object.keys(out).length) await call('PATCH', '/api/me', { prefs: out });
  },
  async people() {
    return [...peopleCache.entries()].map(([id, name]) => ({ id, name }));
  },
};

/* ------------------------------------------------------------------ endpoints used by the student screens */
export { challengeFull, fetchBoard, evalDetail as evalDetailFor, myEvals };

/** Ask for state, challenges and notifications at the same time, before the app is even mounted (no waterfall).
 *  Answers for a signed-out visitor are errors; they are thrown away and the shell asks again only if it needs them. */
export function preboot() {
  if (new URLSearchParams(location.search).get('mock') === '1' || (window as unknown as { CHUB_MOCK?: boolean }).CHUB_MOCK) return;
  if (location.pathname.startsWith('/tv/')) return;                           // the classroom screen has no account
  const quiet = <T>(p: Promise<T>) => { p.catch(() => {}); return p; };
  const st = quiet(get<any>('/api/state')); // eslint-disable-line @typescript-eslint/no-explicit-any
  preload.set('state', st);
  // only for a full session: signed out (or a pending sign-up) these would answer 401/403 and fill the console.
  // A rejected preload makes the shell ask again itself (takePreload), so nothing is lost.
  const full = st.then((s) => { if (!s?.user || s.limited) throw new ApiError('signed_out', 401); });
  preload.set('challenges', quiet(full.then(() => get('/api/challenges'))));
  preload.set('notifications', quiet(full.then(() => get('/api/notifications?limit=30'))));
}

/* eslint-disable @typescript-eslint/no-explicit-any */
export const real = {
  setup: (b: { code: string; username: string; password: string; name: string; nickname: string }) => post<{ user: any }>('/api/setup', b),
  login: (username: string, password: string, remember: boolean) => post<{ user: any; limited: boolean }>('/api/login', { username, password, remember }),
  logout: () => post('/api/logout'),
  signup: (b: Record<string, unknown>) => post<{ user: any; limited: boolean }>('/api/signup', b),
  editSignup: (b: Record<string, unknown>) => post<{ user: any }>('/api/signup/edit', b),
  async uploadAvatar(file: Blob) {
    const res = await raw('POST', '/api/me/avatar', file, { headers: { 'Content-Type': 'application/octet-stream' } });
    const j = await res.json().catch(() => ({}));
    if (!res.ok) { const { error, ...p } = j; throw new ApiError(error ?? 'server', res.status, p); }
    return j as { avatar: string };
  },
  deleteAvatar: () => call('DELETE', '/api/me/avatar'),
  changePassword: (old: string, nw: string) => post('/api/me/password', { old, new: nw }),
  logoutOthers: () => post('/api/me/logout-others'),
  linkGogs: (url: string) => post<{ code: string; owner: string; verify_repo: string; expires_at: string }>('/api/me/gogs/link', { url }),
  verifyGogs: () => post<{ verified: boolean; owner: string }>('/api/me/gogs/verify'),
  challengesFull: () => get<{ challenges: ChallengeFull[] }>('/api/challenges'),
  finalRerun: (slug: string) => post<{ requeued: number }>(`/api/challenges/${slug}/final/rerun`, {}),
  finalExclude: (slug: string, entrant_id: number, reason: string) => post(`/api/challenges/${slug}/final/exclude`, { entrant_id, reason }),
  deleteEval: (slug: string, kind: string, n: number, reason: string, confirm: string) => post(`/api/challenges/${slug}/evals/${kind}/${n}/delete`, { reason, confirm }),
  createChallenge: (slug: string, title: string) => post<{ challenge: ChallengeFull }>('/api/challenges', { slug, title }),
  duplicateChallenge: (from: string, slug: string, title: string) => post<{ challenge: ChallengeFull }>(`/api/challenges/${from}/duplicate`, { slug, title }),
  challenge: (slug: string) => challengeFull(slug, true),
  mine: (slug: string) => get<any>(`/api/challenges/${slug}/me`),
  join: (slug: string) => post<any>(`/api/challenges/${slug}/join`),
  leave: (slug: string) => post(`/api/challenges/${slug}/leave`),
  repo: (slug: string) => get<any>(`/api/challenges/${slug}/repo`),
  history: (slug: string) => get<{ commits: any[] }>(`/api/challenges/${slug}/commits`),
  requestCommit: (slug: string, sha: string, idem: string) => post<{ commit: any }>(`/api/challenges/${slug}/commits`, { sha, idem }),
  commit: (id: number) => get<{ commit: any }>(`/api/commits/${id}`),
  reactivate: (slug: string, id: number) => post<{ commit: any }>(`/api/challenges/${slug}/commits/${id}/reactivate`),
  preflight: (slug: string, sha: string) => post<{ job_id: number }>(`/api/challenges/${slug}/preflight`, { sha }),
  job: (id: number) => get<{ state: string; result: any; error: string | null }>(`/api/jobs/${id}`),
  groups: (slug: string) => get<{ groups: any[] }>(`/api/challenges/${slug}/groups`),
  proposeGroup: (slug: string, name: string, invites: number[]) => post<{ group: any }>(`/api/challenges/${slug}/groups/propose`, { name, invites }),
  inviteResponse: (gid: number, accept: boolean) => post<{ group: any }>(`/api/groups/${gid}/invite-response`, { accept }),
  setLeader: (gid: number, userId: number) => post<{ group: any }>(`/api/groups/${gid}/leader`, { user_id: userId }),
  linkOrg: (gid: number, url: string) => post<{ code: string; owner: string; verify_repo: string; expires_at: string }>(`/api/groups/${gid}/org/link`, { url }),
  verifyOrg: (gid: number) => post<{ verified: boolean; owner: string }>(`/api/groups/${gid}/org/verify`),
  /** GR-09: the leader (or teacher) sets the group picture; same raw-body upload as the user avatar. */
  async uploadGroupAvatar(gid: number, file: Blob) {
    // X-CHUB is passed here because raw() lets `init.headers` replace its own headers (the CSRF guard would refuse the upload)
    const res = await raw('POST', `/api/groups/${gid}/avatar`, file, { headers: { 'Content-Type': 'application/octet-stream', 'X-CHUB': '1' } });
    const j = await res.json().catch(() => ({}));
    if (!res.ok) { const { error, ...p } = j; throw new ApiError(error ?? 'server', res.status, p); }
    return j as { avatar: string };
  },
  /** Classmates a student may invite: id + nickname. The hub has no such list for students yet (GET .../classmates), so this is empty then. */
  classmates: (slug: string) => get<{ students: { id: number; nickname: string }[] }>(`/api/challenges/${slug}/classmates`).then((r) => r.students).catch(() => [] as { id: number; nickname: string }[]),
  comments: (slug: string) => get<{ comments: any[] }>(`/api/challenges/${slug}/comments`),
  // ---- control panel + new-challenge wizard (part: control) ----
  poolSizes: (challengeId: number, n?: number) => get<PoolSizes>(`/api/gt/pools/${challengeId}${n ? `?n=${n}` : ''}`),
  /** Auto-split reviewed images into sample / live / final (L-36…L-41). */
  autoSplit: (slug: string, imageIds: number[], sample = 10, finalFraction = 0.33) =>
    post<AutoSplit>(`/api/challenges/${slug}/pools/auto-split`, { image_ids: imageIds, sample, final_fraction: finalFraction }),
  libFolders: () => get<{ folders: LibFolder[] }>('/api/library/folders').then((r) => r.folders),
  /** Ids of the reviewed images of one folder, and how many images it holds in all. */
  async libFolderReviewed(folder: string) {
    const f = encodeURIComponent(folder);
    const [ids, page] = await Promise.all([get<{ ids: number[] }>(`/api/library/ids?folder=${f}&status=reviewed`),
      get<{ total: number; counts: Record<string, number> }>(`/api/library/images?folder=${f}&limit=1`)]);
    return { ids: ids.ids, all: page.counts?.all ?? ids.ids.length };
  },
  async tv(slug: string, key: string): Promise<Board> { return adaptBoard(await get(`/api/tv/${slug}?k=${encodeURIComponent(key)}`)); },
};
