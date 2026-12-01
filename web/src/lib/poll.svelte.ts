/** File: poll.svelte.ts
 *  What: the one cheap poll for chat, unread counts, notifications and board changes. Only ONE browser tab polls
 *        (the "leader", chosen with the Web Locks API); it shares every answer with the other tabs through a
 *        BroadcastChannel, so ten open tabs cost the hub one request every few seconds.
 *  API data: GET /api/poll?cursor=...&visible=1 -> {changed, cursor, next_poll_ms, messages, users, unread, mentions,
 *        notifications:{unread,items}, board_versions:{slug: version}}.
 */
import { checkVersion } from './version';
export interface PollData {
  changed: boolean;
  cursor?: string;
  next_poll_ms?: number;
  reset?: boolean;
  channels?: number[];
  messages?: any[]; // eslint-disable-line @typescript-eslint/no-explicit-any
  users?: Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any
  unread?: Record<string, number>;
  mentions?: Record<string, number>;
  notifications?: { unread: number; items: any[] }; // eslint-disable-line @typescript-eslint/no-explicit-any
  board_versions?: Record<string, number>;
}

export const pollBus = $state({
  boardVersions: {} as Record<string, number>,
  unread: {} as Record<string, number>,
  mentions: {} as Record<string, number>,
  notifUnread: 0,
  running: false,
  leader: false,
  ticks: 0,
});

/** Unread chat messages over every channel the user can read: the number on the Chat tab (the open channel counts as read once seen). */
export const chatUnreadTotal = (): number => Object.values(pollBus.unread).reduce((a, b) => a + (b || 0), 0);

type Listener = (d: PollData) => void;
const listeners = new Set<Listener>();
/** Called for every answer that carries news (new messages, board versions...). Returns an unsubscribe function. */
export const subscribe = (fn: Listener): (() => void) => {
  listeners.add(fn);
  return () => listeners.delete(fn);
};

let cursor: string | undefined;
let last: PollData | null = null;
let bc: BroadcastChannel | null = null;
let abort: AbortController | null = null;
let wake: (() => void) | null = null;

function apply(d: PollData) {
  last = d;
  pollBus.ticks++;
  if (d.board_versions) pollBus.boardVersions = d.board_versions;
  if (d.changed) {
    if (d.unread) pollBus.unread = d.unread;
    if (d.mentions) pollBus.mentions = d.mentions;
    if (d.notifications) pollBus.notifUnread = d.notifications.unread;
  }
  for (const l of listeners) l(d);
}

async function pollOnce(): Promise<number> {
  const q = new URLSearchParams({ visible: document.hidden ? '0' : '1' });
  if (cursor) q.set('cursor', cursor);
  try {
    const res = await fetch(`/api/poll?${q}`, { credentials: 'same-origin' });
    checkVersion(res);                                                  // O-45
    if (res.status === 401) { pollBus.running = false; return 0; }
    if (!res.ok) return 8000;
    const d = (await res.json()) as PollData;
    if (d.cursor) cursor = d.cursor;
    // a "changed:false" answer carries nothing new: keep the previous snapshot for late tabs
    if (d.changed) { apply(d); bc?.postMessage({ type: 'poll', data: d }); }
    else if (!last) apply(d);
    return d.next_poll_ms ?? 5000;
  } catch {
    return 8000;
  }
}

async function loop() {
  pollBus.leader = true;
  while (pollBus.running) {
    const ms = await pollOnce();
    if (!ms) break;
    await new Promise<void>((res) => {
      const timer = setTimeout(res, Math.max(800, ms));
      wake = () => { clearTimeout(timer); res(); };
    });
    wake = null;
  }
  pollBus.leader = false;
}

/** Start after sign-in. Safe to call twice. */
export function startPolling() {
  if (pollBus.running) return;
  pollBus.running = true;
  cursor = undefined;
  abort = new AbortController();
  try {
    bc = new BroadcastChannel('chub-poll');
    bc.onmessage = (e) => {
      if (e.data?.type === 'poll') apply(e.data.data as PollData);
      else if (e.data?.type === 'hello' && pollBus.leader && last) bc?.postMessage({ type: 'poll', data: last });
    };
    bc.postMessage({ type: 'hello' });
  } catch { bc = null; }
  const locks = (navigator as Navigator & { locks?: LockManager }).locks;
  if (locks) {
    // only the tab that holds the lock polls; when it closes, the lock passes to another tab
    locks.request('chub-poll-leader', { signal: abort.signal }, () => loop()).catch(() => {});
  } else {
    void loop();
  }
  document.addEventListener('visibilitychange', onVisible);
}

function onVisible() { if (!document.hidden) wake?.(); }

export function stopPolling() {
  pollBus.running = false;
  abort?.abort();
  bc?.close();
  bc = null;
  wake?.();
  document.removeEventListener('visibilitychange', onVisible);
  last = null;
  cursor = undefined;
}

/** Ask the leader to poll right now (after posting a message, saving a setting...). */
export function pollNow() { wake?.(); }
