/** Mock data layer: realistic data in exactly the documented shapes, for the design preview and UI tests.
 *  Enabled by ?mock=1 or window.CHUB_MOCK. Extra query switches: role=teacher|student|validator, mode=group|individual.
 *  Test hook: window.__chub_mock.finishEval() completes the running eval (rows re-rank). */
import { cardFor, makeDetail, makeEntrants, mulberry32, hashStr, round2, round1, ME_USER, type Entrant } from './mockdata';
import type {
  Api, Board, BoardColumn, ChallengeFull, DiffItem, BoardRow, Card, ChallengeLite, Channel, ControlState, Me, Message, MyEvals, MyEvalRow, NeedsItem, Notif, Outcome, Role,
} from './types';
import { SETTING_DEFAULTS } from '../controlSchema';

const q = new URLSearchParams(location.search);
const role = (q.get('role') as Role) || 'teacher';
let mode: 'individual' | 'group' = q.get('mode') === 'group' ? 'group' : 'individual';
const SEED = 44;
const INTERVAL = 15;
const NOW = Date.now();
const LAST_DONE = 31; // evals 1..31 are finished; #32 is running
const wait = <T>(v: T, ms = 60) => new Promise<T>((res) => setTimeout(() => res(v), ms));

const CHALLENGES: ChallengeLite[] = [
  { slug: 'fruit-2026', title: 'Fruit Detect 2026', state: 'open', mode: 'individual' },
  { slug: 'signs-2026', title: 'Street Signs', state: 'paused', mode: 'individual' },
  { slug: 'pcb-draft', title: 'PCB Defects (draft)', state: 'draft', mode: 'group' },
];

interface State {
  entrants: Entrant[];
  lastDone: number;
  doneInCurrent: number;
  nextEvalAt: number;
  boost: Record<number, number>;
  bonus: Record<number, number>; // demo only: lasting score shift so ranks visibly move after an eval
  topByEval: Record<number, Set<number>>;
  cards: Map<string, Card>;
  revision: number;
}
let S: State;
const listeners = new Set<(b: Board) => void>();

function key(e: Entrant, n: number) { return `${e.id}:${n}`; }
function copyAwareCard(e: Entrant, n: number): Card {
  const boost = S.boost[e.id] && n === S.lastDone ? S.boost[e.id] : 0;
  if (e.copyOf) {
    const o = S.entrants.find((x) => x.id === e.copyOf)!;
    const c = { ...cardFor(o, n, SEED, S.boost[o.id] && n === S.lastDone ? S.boost[o.id] : 0) };
    if (c.after != null && c.outcome === 'ok') { c.after = round2(Math.max(0, c.after + (hashStr(`c${n}`) % 7 - 3) * 0.08)); c.raw = round2((c.raw ?? 0) + 0.1); }
    return c;
  }
  return cardFor(e, n, SEED, boost);
}
function getCard(e: Entrant, n: number): Card | null {
  if (n < e.start) return null;
  const k = key(e, n);
  let c = S.cards.get(k);
  if (!c) { c = copyAwareCard(e, n); S.cards.set(k, c); }
  return c;
}
function topFor(n: number): Set<number> {
  if (S.topByEval[n]) return S.topByEval[n];
  let best = -1; const ids: number[] = [];
  for (const e of S.entrants) {
    if (e.excluded || e.baseline) continue;
    const c = getCard(e, n);
    if (!c || c.outcome !== 'ok' || c.after == null) continue;
    if (c.after > best + 1e-9) { best = c.after; ids.length = 0; ids.push(e.id); } else if (Math.abs(c.after - best) < 1e-9) ids.push(e.id);
  }
  return (S.topByEval[n] = new Set(ids));
}

function init() {
  const entrants = makeEntrants(mode);
  S = { entrants, lastDone: LAST_DONE, doneInCurrent: 11, nextEvalAt: NOW + 8 * 60_000 + 42_000, boost: {}, bonus: {}, topByEval: {}, cards: new Map(), revision: 1 };
}
init();

const iso = (ms: number) => new Date(ms).toISOString();
const evalTime = (n: number) => { const lastStart = Math.floor(NOW / (INTERVAL * 60_000)) * INTERVAL * 60_000 - 15 * 60_000; return lastStart - (S.lastDone + 1 - n) * INTERVAL * 60_000 + 15 * 60_000 * 0; };

function windowStats(e: Entrant, k = 30, minEvals = 30) {
  const scores: number[] = [];
  for (let n = S.lastDone; n >= e.start && scores.length < k; n--) {
    const c = getCard(e, n)!;
    if (c.outcome === 'ok' || c.outcome === 'own_fail') scores.push(c.after ?? 0);
  }
  const zeros = scores.filter((v) => v === 0).length;
  const dropZ = Math.min(2, zeros);
  const used = (() => { const a = [...scores]; for (let i = 0; i < dropZ; i++) a.splice(a.indexOf(0), 1); return a; })();
  const mean = (a: number[]) => (a.length ? a.reduce((x, y) => x + y, 0) / a.length : 0);
  const counted = scores.length;
  const bonus = S.bonus[e.id] ?? 0;
  const official = counted >= minEvals ? mean(used) + bonus : null;
  const provisional = mean(used) + bonus + (official != null ? 0.18 + ((e.id * 7) % 5) * 0.05 : 0);
  return { counted, official, provisional };
}

function buildBoard(): Board {
  const total = S.entrants.length;
  const stats = new Map(S.entrants.map((e) => [e.id, windowStats(e)] as const));
  const sorted = [...S.entrants].sort((a, b) => {
    const sa = stats.get(a.id)!, sb = stats.get(b.id)!;
    const ra = sa.official != null ? 1 : 0, rb = sb.official != null ? 1 : 0;
    if (a.excluded !== b.excluded) return a.excluded ? 1 : -1;
    if (ra !== rb) return rb - ra;
    return (sb.official ?? sb.provisional) - (sa.official ?? sa.provisional);
  });
  const cur = S.lastDone + 1;
  const firstRunning = S.doneInCurrent;
  const rows: BoardRow[] = sorted.map((e, i) => {
    const st = stats.get(e.id)!;
    const cards: Record<string, Card> = {};
    for (let n = Math.max(e.start, S.lastDone - 39); n <= S.lastDone; n++) {
      const c = getCard(e, n)!;
      cards[n] = { ...c, top: topFor(n).has(e.id) };
    }
    // the running eval: finished entrants show their card, one is running, the rest queued
    const order = S.entrants.indexOf(e);
    if (e.start <= cur) {
      if (order < firstRunning) { const c = getCard(e, cur)!; cards[cur] = { ...c, top: false }; }
      else cards[cur] = { raw: null, after: null, pillars: null, outcome: order === firstRunning ? 'running' : 'queued', top: false, latency: 'not_measured', reason: order === firstRunning ? null : 'Waiting for a free sandbox slot' };
    }
    const ranked = st.official != null && !e.excluded;
    const chips: BoardRow['chips'] = [];
    if (e.copyOf) chips.push({ kind: 'same_as', rank: 0 });
    if (e.baseline) chips.push({ kind: 'baseline' });
    if (e.excluded) chips.push({ kind: 'excluded' });
    return {
      rank: ranked ? i + 1 : null,
      entrant: { id: e.id, kind: e.kind, name: e.name, avatar: null, repo: e.repo, members: e.members },
      commit: { sha7: e.sha, at: iso(evalTime(e.commits[e.commits.length - 1])) },
      evals_counted: Math.min(30, st.counted), official: st.official != null ? round2(st.official) : null, provisional: round2(st.provisional), chips, cards,
    };
  });
  // "same as #N": the copy points at its original's rank
  for (const r of rows) {
    const c = r.chips.find((x) => x.kind === 'same_as');
    if (c) { const o = S.entrants.find((x) => x.id === S.entrants.find((y) => y.id === r.entrant.id)!.copyOf)!; c.rank = rows.find((x) => x.entrant.id === o.id)?.rank ?? undefined; }
  }
  const unranked = rows.findIndex((r) => r.rank == null);
  const columns: BoardColumn[] = [];
  for (let n = Math.max(1, S.lastDone - 39); n <= cur; n++) columns.push({ number: n, started_at: iso(evalTime(n)), state: n === cur ? 'running' : 'done', n_images: 12, n_images_target: 12 });
  const open = CHALLENGES[0];
  void total;
  return {
    challenge: {
      id: 1, ...open, mode, visibility: 'private', interval_min: INTERVAL, next_eval_at: iso(S.nextEvalAt), server_now: iso(Date.now()), end_at: iso(NOW + 9 * 86400_000),
      evals_total: S.lastDone, min_evals: 30, window_k: 30, current_eval: { number: cur, state: 'running', done: S.doneInCurrent, total: S.entrants.length }, preset: 'sn44', pillar_labels: ['mAP', 'FP'],
    },
    columns, rows, unranked_from: unranked < 0 ? null : unranked + 1, me: S.entrants.find((e) => e.name === ME_USER || e.members.some((m) => m.name === ME_USER))!.id,
  };
}

function emit() { S.revision++; const b = buildBoard(); listeners.forEach((l) => l(b)); }

function finishEval() {
  // push a rank change: the entrant at rank 5 has a great run, the leader a mediocre one
  const b = buildBoard();
  const climber = b.rows.filter((r) => r.rank != null && !r.chips.length)[4]?.entrant.id;
  const leader = b.rows[0].entrant.id;
  const n = S.lastDone + 1;
  S.boost[climber] = 18; S.boost[leader] = -22;
  S.bonus[climber] = (S.bonus[climber] ?? 0) + 13; S.bonus[leader] = (S.bonus[leader] ?? 0) - 3;
  S.lastDone = n;
  S.cards = new Map([...S.cards].filter(([k]) => !k.endsWith(`:${n}`)));
  for (const e of S.entrants) getCard(e, n);
  topFor(n);
  S.boost = {};
  S.doneInCurrent = 0;
  S.nextEvalAt = Date.now() + INTERVAL * 60_000;
  emit();
  pushNotif({ kind: 'eval_done', payload: { challenge: 'fruit-2026', eval_number: n, score: S.cards.get(`3:${n}`)?.after ?? 0, count: 1 } });
}

let tickTimer: number | undefined;
function startTicks() {
  if (q.get('static') === '1') return;
  tickTimer = window.setInterval(() => {
    if (document.hidden || listeners.size === 0) return;
    S.doneInCurrent++;
    if (S.doneInCurrent >= S.entrants.length) { finishEval(); return; }
    emit();
  }, 2800);
}

/* ---------- people, chat, notifications, needs-you ---------- */
const ago = (min: number) => iso(NOW - min * 60_000);
// status 'active': a signed-in member, so the session loads the challenge list like the real hub does
const meUser = (): Me => ({ id: 3, name: 'Minsu Park', nickname: ME_USER, role, avatar: null, entrant_id: 3, status: 'active' });
const PEOPLE = ['Aiko', 'Lucas', 'Minsu', 'Priya', 'Omar', 'Sofia', 'Kenji', 'Elena', 'Tariq', 'Hana', 'Ms. Reyes'];
const authors: Record<string, { id: number; name: string; role: Role }> = Object.fromEntries(
  PEOPLE.map((n, i) => [n, { id: i + 1, name: n, role: n === 'Ms. Reyes' ? 'teacher' : n === 'Tariq' ? 'validator' : 'student' }]));
let msgId = 100;
const msg = (channel: string, who: string, min: number, text: string, extra: Partial<Message> = {}): Message => ({
  id: ++msgId, channel, author: { ...authors[who], avatar: null }, at: ago(min), text, reply_to: null, reactions: {}, ...extra,
});
const MESSAGES: Record<string, Message[]> = {
  announcements: [
    msg('announcements', 'Ms. Reyes', 2880, 'Welcome to **Fruit Detect 2026**. Evals run every 15 minutes, 8:00 to 18:00. Use the student kit and push `miner.py` + `model.onnx`.', { reactions: { 'thumbs_up': { n: 14, me: true }, wow: { n: 6, me: false } } }),
    msg('announcements', 'Ms. Reyes', 190, 'Setting change: images per eval 12 to 16 from the next eval. Latency limit stays 250 ms. @everyone', { reactions: { eyes: { n: 9, me: false } } }),
    msg('announcements', 'Ms. Reyes', 25, 'The window is now the last 30 counted evals. Entrants below 30 show a grey divider until they qualify.'),
  ],
  general: [
    msg('general', 'Aiko', 95, 'my FP score keeps dropping after the new commit, anyone else seeing this?'),
    msg('general', 'Lucas', 90, 'Raise your confidence threshold. I went from 0.25 to 0.4 and FP jumped.', { reactions: { 'thumbs_up': { n: 3, me: false }, fire: { n: 1, me: true } } }),
    msg('general', 'Priya', 71, 'Eval #30 was brutal for banana, mAP 61 for me.', {}),
    msg('general', 'Minsu', 44, '@Priya same here. Class AP for banana looks low in the detail page, gallery shows FN on the small ones.', { reply_to: { id: 103, author: 'Priya', text: 'Eval #30 was brutal for banana, mAP 61 for me.' }, reactions: { eyes: { n: 2, me: false } } }),
    msg('general', 'Omar', 21, 'rank 3 down to 5 in one eval, what happened @Minsu', { reactions: { fire: { n: 4, me: false } } }),
    msg('general', 'Minsu', 18, 'Leader had a bad run, nothing I did :)', { reactions: { laugh: { n: 5, me: true } } }),
    msg('general', 'Sofia', 6, 'Next eval in ~9 min. Good luck all.', { reactions: { heart: { n: 2, me: false } } }),
  ],
  help: [
    msg('help', 'Kenji', 300, 'Gogs says "repo not found" when I verify. Do I need to make it public?'),
    msg('help', 'Tariq', 280, 'Validator here: no, private is fine. Check the `.verify` file is in the repo root and pushed to `main`.', { reactions: { check: { n: 2, me: false } } }),
    msg('help', 'Elena', 40, 'What does the grey card with "sandbox restarted" mean? Is that my fault?'),
    msg('help', 'Ms. Reyes', 35, 'Grey = not counted, never your fault. Red is only for your own crashes, timeouts and bad output.', { reactions: { 'thumbs_up': { n: 7, me: true } } }),
  ],
  validators: [msg('validators', 'Tariq', 500, 'Similarity check on #9 and #10 flagged: same ONNX hash. Teacher decides.'), msg('validators', 'Ms. Reyes', 480, 'Looking now. Thanks.')],
  'dm-aiko': [msg('dm-aiko', 'Aiko', 130, 'can you share how you split the dataset?')],
};
const CHANNELS: Channel[] = [
  { id: 'announcements', name: 'announcements', topic: '', unread: 1, kind: 'announcements', can_post: role === 'teacher' },
  { id: 'general', name: 'general', topic: '', unread: 3, kind: 'general', can_post: true },
  { id: 'help', name: 'help', topic: '', unread: 0, kind: 'challenge', can_post: true },
  { id: 'validators', name: 'validators', topic: '', unread: 2, kind: 'validators', can_post: true },
  { id: 'dm-aiko', name: 'Aiko', topic: '', unread: 1, kind: 'direct', can_post: true },
];
const NOTIFS: Notif[] = [
  { id: 1, kind: 'eval_done', payload: { challenge: 'fruit-2026', eval_number: 31, score: 41.2, count: 1 }, at: ago(14), read: false },
  { id: 2, kind: 'challenge_state', payload: { challenge: 'fruit-2026', state: 'paused' }, at: ago(190), read: false },
  { id: 3, kind: 'mention', payload: { channel: 'general', challenge: 'fruit-2026', by: 'Priya' }, at: ago(44), read: false },
  { id: 4, kind: 'eval_done', payload: { challenge: 'fruit-2026', eval_number: 29, score: 38.5, count: 1 }, at: ago(1500), read: true },
];
function pushNotif(n: Partial<Notif>) { NOTIFS.unshift({ id: Date.now(), kind: 'eval_done', payload: {}, at: iso(Date.now()), read: false, ...n } as Notif); }

let NEEDS: NeedsItem[] = [
  { id: 1, kind: 'signup', title: '3 sign-ups waiting', detail: 'Rina K., Dev P., Maya L. (class 10B)', at: ago(12), actions: [{ id: 'approve_signups', label: 'Approve all', primary: true }, { id: 'open_users', label: 'Review', href: '/admin/users' }] },
  { id: 2, kind: 'group', title: 'Group proposal: Team Lynx', detail: 'Proposed by Hana. 3 members, leader Hana.', at: ago(55), actions: [{ id: 'approve', label: 'Approve', primary: true }, { id: 'reject', label: 'Decline', danger: true }] },
  { id: 3, kind: 'gt', title: '14 images in the GT inbox', detail: 'Uploaded by validator Tariq. Labels optional.', at: ago(130), actions: [{ id: 'open', label: 'Open inbox', primary: true }] },
  { id: 4, kind: 'flag', title: 'Similarity flag: Ivan matches Tariq', detail: 'Same model hash. Placed below the original.', at: ago(210), actions: [{ id: 'keep', label: 'Keep below', primary: true }, { id: 'exclude', label: 'Exclude' }, { id: 'clear', label: 'Not a copy' }] },
  { id: 5, kind: 'alert', title: 'Gogs unreachable for 2 evals', detail: 'Repo watch failed twice. Evals used cached commits.', at: ago(75), actions: [{ id: 'retry', label: 'Retry now', primary: true }, { id: 'dismiss', label: 'Dismiss' }] },
  { id: 6, kind: 'final', title: 'Final eval ready to start', detail: 'End time passed for Street Signs.', at: ago(600), actions: [{ id: 'start', label: 'Start final', primary: true }] },
];

function myEntrant(): Entrant { return S.entrants.find((e) => e.name === ME_USER || e.members.some((m) => m.name === ME_USER))!; }
function p95For(e: Entrant, n: number): number { const r = mulberry32(hashStr(`p${e.id}${n}`)); return Math.round(100 + r() * 90); }

/* ---------- control ---------- */
let CHALLENGE: ChallengeFull = {
  id: 1, slug: 'fruit-2026', title: 'Fruit Detect 2026', state: 'open', mode: 'individual', visibility: 'private', repo_name: 'tv-fruit-2026', verify_repo: 'tv-verify',
  start_at: '2026-11-30T08:00:00Z', end_at: '2026-12-10T18:00:00Z', spec_md: '', row_version: 3, classes: [{ key: 'apple', name: 'apple' }, { key: 'banana', name: 'banana' }, { key: 'orange', name: 'orange' }],
  settings: { ...SETTING_DEFAULTS },
};
let DRAFT: DiffItem[] = [];
let TV: string | null = null;

export const mock: Api = {
  mock: true,
  me: () => wait(meUser()),
  challenges: () => wait(CHALLENGES),
  board: () => wait(buildBoard()),
  onBoard(_slug, cb) {
    listeners.add(cb);
    if (!tickTimer) startTicks();
    return () => { listeners.delete(cb); };
  },
  async myEvals(): Promise<MyEvals> {
    const e = myEntrant();
    const b = buildBoard();
    const row = b.rows.find((r) => r.entrant.id === e.id)!;
    const rows: MyEvalRow[] = [];
    for (let n = S.lastDone; n >= Math.max(1, e.start); n--) {
      const c = getCard(e, n)!; const tops = topFor(n);
      const commit = [...e.commits].reverse().find((x) => x <= n) ?? 1;
      rows.push({ number: n, at: iso(evalTime(n)), outcome: c.outcome as Outcome, raw: c.raw, after: c.after, map: c.pillars?.mAP ?? null, fp: c.pillars?.FP ?? null, p95_ms: c.outcome === 'ok' ? p95For(e, n) : null, latency: c.latency, sha7: commit === e.commits[e.commits.length - 1] ? e.sha : e.sha.split('').reverse().join(''), top: tops.has(e.id), reason: c.reason });
    }
    return wait({ entrant: { id: e.id, name: e.name, repo: e.repo }, rows, final: null, window: { official: row.official, provisional: row.provisional, counted: row.evals_counted, min: 30, rank: row.rank, of: b.rows.filter((r) => r.rank != null).length } });
  },
  async evalDetail(_slug, n) {
    const e = myEntrant();
    const c = getCard(e, n) ?? getCard(e, S.lastDone)!;
    const ranked = [...S.entrants].map((x) => ({ x, a: getCard(x, n)?.after ?? -1 })).sort((a, b) => b.a - a.a);
    return wait(makeDetail(e, n, SEED, c, iso(evalTime(n)), ranked.findIndex((r) => r.x.id === e.id) + 1 || null), 90);
  },
  async commits(_slug: string) {
    return wait(Object.fromEntries(S.entrants.map((e) => [e.id, e.commits])));
  },
  state: () => wait({ server_now: iso(Date.now()), setup_needed: false, signup_open: true, site_name: 'Challenge Hub', timezone: 'UTC', default_theme: 'midnight', hidden_themes: [], user: meUser(), limited: false, classes: [{ id: 1, cohort: 2026, name: '10A' }] }),
  control: () => wait({ challenge: structuredClone(CHALLENGE), health: { sandbox_ok: true, engine_ok: true, gogs: { state: 'ok' }, disk: { free_gb: 38, total_gb: 120 }, queue: { eval: 2 } }, open_check: null }),
  async saveControl(_s, changes, rowVersion) {
    if (rowVersion !== CHALLENGE.row_version) throw Object.assign(new Error('changed_reload'), { code: 'changed_reload' });
    const diff: DiffItem[] = [];
    const { settings, ...cols } = changes as { settings?: Record<string, unknown> };
    for (const [k, v] of Object.entries(cols)) { diff.push({ key: k, before: (CHALLENGE as never)[k], after: v, audit_id: 100 + diff.length }); (CHALLENGE as never)[k] = v as never; }
    for (const [k, v] of Object.entries(settings ?? {})) { diff.push({ key: k, before: CHALLENGE.settings[k], after: v, audit_id: 100 + diff.length }); CHALLENGE.settings[k] = v; }
    CHALLENGE.row_version++;
    DRAFT = [...DRAFT, ...diff];
    return wait({ challenge: structuredClone(CHALLENGE), diff }, 200);
  },
  async lifecycle(_s, action) { const m: Record<string, ChallengeFull['state']> = { pause: 'paused', resume: 'open', open: 'open', stop: 'ending', draft: 'draft', finalize: 'finalized', archive: 'archived', reopen: 'open' }; CHALLENGE = { ...CHALLENGE, state: m[action] ?? CHALLENGE.state, row_version: CHALLENGE.row_version + 1 }; return wait(structuredClone(CHALLENGE), 150); },
  announceDraft: () => wait(DRAFT),
  async announce() { DRAFT = []; await wait(0, 100); },
  async runNow() { S.doneInCurrent = 0; emit(); await wait(0, 150); },
  async skipNext() { return wait(true, 100); },
  async tvLink(_s, create) { TV = create ? '/tv/fruit-2026?k=demo-token' : null; return wait(TV, 100); },
  channels: () => wait(CHANNELS.filter((c) => role !== 'student' || c.id !== 'validators')),
  messages: (c) => wait((MESSAGES[c] || []).map((m) => ({ ...m, reactions: { ...m.reactions } }))),
  async send(channel, text, replyTo) {
    const parent = (MESSAGES[channel] || []).find((m) => m.id === replyTo);
    const m = msg(channel, 'Minsu', 0, text, { reply_to: parent ? { id: parent.id, author: parent.author.name, text: parent.text } : null });
    (MESSAGES[channel] ||= []).push(m);
    return wait(m, 80);
  },
  async react(id, r) {
    for (const list of Object.values(MESSAGES)) for (const m of list) if (m.id === id) {
      const cur = m.reactions[r];
      if (cur?.me) { cur.n--; cur.me = false; if (cur.n <= 0) delete m.reactions[r]; } else m.reactions[r] = { n: (cur?.n ?? 0) + 1, me: true };
    }
    await wait(0, 30);
  },
  async markRead(c) { const ch = CHANNELS.find((x) => x.id === c); if (ch) ch.unread = 0; },
  async markNotifsRead() { NOTIFS.forEach((n) => (n.read = true)); },
  notifications: () => wait(NOTIFS.map((n) => ({ ...n }))),
  needsYou: () => wait(NEEDS.map((n) => ({ ...n }))),
  async resolveNeeds(id) { NEEDS = NEEDS.filter((n) => n.id !== id); await wait(0, 120); },
  async savePrefs(p) { try { localStorage.setItem('chub.prefs', JSON.stringify(p)); } catch { /* ignore */ } },
  people: () => wait(PEOPLE.map((name, i) => ({ id: i + 1, name }))),
  // mock-only
  setMode(m: 'individual' | 'group') { mode = m; init(); emit(); },
  setRole(r: Role) { const u = new URL(location.href); u.searchParams.set('role', r); location.href = u.toString(); },
} as Api & { setMode(m: 'individual' | 'group'): void; setRole(r: Role): void };

(window as unknown as { __chub_mock: unknown }).__chub_mock = { finishEval, setMode: (m: 'individual' | 'group') => (mock as unknown as { setMode(m: string): void }).setMode(m) };
