/** File: poll.svelte.ts
 *  What: the one cheap poll for chat, unread counts, notifications and board changes. Only ONE browser tab polls
 *        (the "leader"); it shares every answer with the other tabs through a BroadcastChannel, so ten open tabs
 *        cost the hub one request every few seconds (H-15).
 *        The leader holds a short lease in localStorage and renews it every 2 s; when it closes or stalls, the lease
 *        runs out and another tab takes over. A tab the user is looking at takes the lease from a hidden leader, so
 *        the visible tab always polls at the fast "visible" rate (a hidden leader polled every 30 s and the open tab
 *        saw new messages late). Web Locks are not used: they exist only on HTTPS, and the hub is plain HTTP (S-14).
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
let wake: (() => void) | null = null;
let gen = 0;                                          // each loop() has its own number; stepping down ends the old one

const LEASE_KEY = 'chub-poll-leader';
const LEASE_MS = 6000;
const RENEW_MS = 2000;
const tabId = Math.random().toString(36).slice(2) + Date.now().toString(36);
let leaseTimer: ReturnType<typeof setInterval> | undefined;
let closing = false;                                  // after pagehide: a closing tab must not take the lease back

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
  const my = ++gen;
  pollBus.leader = true;
  while (pollBus.running && gen === my) {
    const ms = await pollOnce();
    if (!ms || gen !== my) break;
    await new Promise<void>((res) => {
      const timer = setTimeout(res, Math.max(800, ms));
      wake = () => { clearTimeout(timer); res(); };
    });
    wake = null;
  }
  if (gen === my) pollBus.leader = false;
}

function stepDown() {
  gen++;
  pollBus.leader = false;
  wake?.();
}

type Lease = { id: string; until: number; hidden?: boolean };
function readLease(): Lease | null {
  try {
    const v = JSON.parse(localStorage.getItem(LEASE_KEY) || 'null');
    return v && typeof v.id === 'string' && typeof v.until === 'number' ? v : null;
  } catch { return null; }
}

/** Leader choice: take the lease when it is free, expired, already ours, or held by a hidden tab while this one is
 *  visible; otherwise give way. */
function leaseTick() {
  if (!pollBus.running || closing) return;
  const cur = readLease();
  const held = cur && cur.id !== tabId && cur.until > Date.now();
  if (held && !(cur.hidden && !document.hidden)) { if (pollBus.leader) stepDown(); return; }
  try {
    localStorage.setItem(LEASE_KEY, JSON.stringify({ id: tabId, until: Date.now() + LEASE_MS, hidden: document.hidden }));
  } catch {
    if (!pollBus.leader) void loop();                 // storage blocked: this tab polls on its own, as before
    return;
  }
  // two tabs can write in the same moment: the value that stayed decides
  setTimeout(() => {
    if (!pollBus.running || closing) return;
    if (readLease()?.id === tabId) { if (!pollBus.leader) void loop(); }
    else if (pollBus.leader) stepDown();
  }, 60);
}

function dropLease() {
  try { if (readLease()?.id === tabId) localStorage.removeItem(LEASE_KEY); } catch { /* storage blocked */ }
}

/** Tab closing: hand over at once instead of after the lease runs out (the "hidden" event that fires while a tab
 *  closes must not take it back). A tab restored from the back/forward cache competes again. */
function onPageHide() {
  closing = true;
  if (pollBus.leader) stepDown();
  dropLease();
}

function onPageShow(e: PageTransitionEvent) {
  if (!e.persisted) return;
  closing = false;
  leaseTick();
}

/** Start after sign-in. Safe to call twice. */
export function startPolling() {
  if (pollBus.running) return;
  pollBus.running = true;
  cursor = undefined;
  try {
    bc = new BroadcastChannel('chub-poll');
    bc.onmessage = (e) => {
      if (e.data?.type === 'poll') apply(e.data.data as PollData);
      else if (e.data?.type === 'hello' && pollBus.leader && last) bc?.postMessage({ type: 'poll', data: last });
      else if (e.data?.type === 'wake' && pollBus.leader) wake?.();
    };
    bc.postMessage({ type: 'hello' });
  } catch { bc = null; }
  leaseTick();
  leaseTimer = setInterval(leaseTick, RENEW_MS);
  closing = false;
  addEventListener('pagehide', onPageHide);
  addEventListener('pageshow', onPageShow);
  document.addEventListener('visibilitychange', onVisible);
}

/** Shown again: take over from a hidden leader and poll at once. Hidden: write the flag now so a visible tab can take over. */
function onVisible() {
  leaseTick();
  if (!document.hidden) wake?.();
}

export function stopPolling() {
  pollBus.running = false;
  stepDown();
  if (leaseTimer) clearInterval(leaseTimer);
  leaseTimer = undefined;
  dropLease();
  removeEventListener('pagehide', onPageHide);
  removeEventListener('pageshow', onPageShow);
  bc?.close();
  bc = null;
  wake?.();
  document.removeEventListener('visibilitychange', onVisible);
  last = null;
  cursor = undefined;
}

/** Ask the leader to poll right now (after posting a message, saving a setting...), also from a tab that is not the leader. */
export function pollNow() {
  if (pollBus.leader) wake?.();
  else bc?.postMessage({ type: 'wake' });
}
