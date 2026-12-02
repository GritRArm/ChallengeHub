/** Wire shapes. Board follows docs/architecture.md "Board snapshot JSON" exactly; the rest is the planned API. */
export type Role = 'teacher' | 'validator' | 'student';
export type Outcome = 'ok' | 'own_fail' | 'grey' | 'running' | 'queued' | 'empty';
export type Latency = 'pass' | '1' | '2' | '3' | 'bad_output' | 'not_measured';

export interface Prefs {
  theme: string;
  accent: string;
  density: 'comfortable' | 'compact';
  size: 's' | 'm' | 'l';
  motion: 'full' | 'reduced' | 'off';
  /** Layout and language choices that follow the user (server stores them as chat_width, chat_open, locale). */
  chatWidth?: number;
  chatOpen?: boolean;
  locale?: string;
}

export interface ThemeMeta {
  id: string;
  name: string;
  description: string;
  mode: 'dark' | 'light';
  preview: { bg: string; surface: string; accent: string; text: string };
  fonts: string[];
  background: string;
  default_accent: string;
  accents: { id: string; name: string; color: string }[];
}

export interface Me {
  id: number;
  name: string;
  nickname: string;
  role: Role;
  avatar: string | null;
  entrant_id: number;
  /** pending | rejected | active | disabled; limited sessions (pending/rejected) only see the waiting page. */
  status?: string;
  username?: string;
  must_change?: boolean;
  reject_reason?: string;
  requested_role?: Role;
  cohort?: number | null;
  class_id?: number | null;
  gogs_state?: string;
  gogs_user?: string | null;
  gogs_url_given?: string;
  prefs?: Record<string, unknown>;
}

/** GET /api/state: everything the page needs before it knows who is signed in. */
export interface AppState {
  server_now: string;
  setup_needed: boolean;
  signup_open: boolean;
  site_name: string;
  timezone: string;
  default_theme: string;
  hidden_themes: string[];
  user: Me | null;
  limited: boolean;
  classes: { id: number; cohort: number; name: string }[];
}

export interface ChallengeLite {
  slug: string;
  title: string;
  state: ChallengeState;
  mode: 'individual' | 'group';
}
export type ChallengeState = 'draft' | 'scheduled' | 'archived' | 'open' | 'paused' | 'ending' | 'final_running' | 'final_review' | 'finalized';

export interface BoardChallenge extends ChallengeLite {
  id: number;
  visibility: 'private' | 'public';
  interval_min: number;
  next_eval_at: string | null;
  server_now: string;
  end_at: string;
  evals_total: number;
  min_evals: number;
  window_k: number;
  current_eval: { number: number; state: 'running' | 'queued' | 'idle'; done: number; total: number } | null;
  preset: string;
  pillar_labels: string[];
}
export interface BoardColumn {
  number: number;
  started_at: string;
  state: 'done' | 'running' | 'queued' | 'partial';
  n_images: number;
  n_images_target: number;
}
export interface Card {
  raw: number | null;
  after: number | null;
  pillars: Record<string, number> | null;
  outcome: Outcome;
  top: boolean;
  latency: Latency;
  reason: string | null;
  /** 1-based image where an own-fault run stopped (R-08), when known */
  at?: number | null;
}
export interface Member {
  id: number;
  name: string;
  leader: boolean;
}
export interface Chip {
  kind: 'same_as' | 'baseline' | 'excluded' | 'excluded_latency' | string;
  rank?: number;
}
export interface BoardRow {
  rank: number | null;
  entrant: { id: number; kind: 'user' | 'group'; name: string; avatar: string | null; repo: string; members: Member[] };
  commit: { sha7: string; at: string } | null;
  evals_counted: number;
  official: number | null;
  provisional: number | null;
  chips: Chip[];
  cards: Record<string, Card>;
  /** Eval numbers where this entrant's model changed (dotted commit lines in the chart). */
  commit_evals?: number[];
  entrant_id?: number;
  kind?: string;
  status?: string;
  mine?: boolean;
  can_open?: boolean;
}
export interface FinalRow {
  entrant_id: number;
  final: number | null;      // the final eval's score (own fault = 0; null = no model / not counted)
  score: number | null;      // what ranks: final, or the blend α·window + (1−α)·final
  state: string;             // ok | own_fail | grey | no_model | queued | running
  category: string | null;
  rank: number | null;
  /** Set when the teacher excluded this entrant from the final (F-08); the reason. */
  excluded?: string | null;
  /** F-17: this model is a copy of that entrant's model (placed below it, or left unranked). */
  same_as?: number | null;
}

export interface BoardFinal {
  hidden?: boolean;          // true for students until the teacher finalizes (F-07)
  eval_number?: number;
  state?: string;
  formula?: 'final' | 'blend';
  rows?: FinalRow[];
}

export interface Board {
  challenge: BoardChallenge;
  columns: BoardColumn[];
  rows: BoardRow[];
  unranked_from: number | null;
  me?: number;
  final?: BoardFinal | null;
}

export interface MyEvalRow {
  number: number;
  at: string;
  outcome: Outcome;
  raw: number | null;
  after: number | null;
  map: number | null;
  fp: number | null;
  p95_ms: number | null;
  latency: Latency;
  sha7: string;
  top: boolean;
  reason: string | null;
}
export interface MyFinal {
  number: number;
  /** True until the teacher finalizes: only the outcome class and category are known. */
  hidden: boolean;
  outcome: Outcome;
  raw: number | null;
  after: number | null;
  reason: string | null;
}

export interface MyEvals {
  entrant: { id: number; name: string; repo: string };
  rows: MyEvalRow[];
  final: MyFinal | null;
  window: { official: number | null; provisional: number | null; counted: number; min: number; rank: number | null; of: number };
  /** E-04: about how many live evals are still due before the end (null when none are scheduled). */
  left?: number | null;
}

export type Box = [number, number, number, number];
export interface GalleryImage {
  id: string;
  url: string;
  w: number;
  h: number;
  score: number;
  gt: { box: Box; cls: string }[];
  tp: { box: Box; cls: string; conf: number }[];
  fp: { box: Box; cls: string; conf: number }[];
  fn: { box: Box; cls: string }[];
}
export interface EvalDetail {
  number: number;
  at: string;
  outcome: Outcome;
  reason: string | null;
  raw: number | null;
  after: number | null;
  pillars: Record<string, number>;
  rank_in_eval: number | null;
  /** Final evals stay hidden for members until finalized: only the category and a rounded latency are shown. */
  hidden?: boolean;
  kind: 'live' | 'final';
  /** Set when a teacher, validator or (if allowed) classmate opens someone else's eval. */
  entrant: { id: number; name: string } | null;
  /** Newest live eval number on the board (disables "next" on the newest one). */
  last: number | null;
  /** False when the images of this eval are not shown (final pool not revealed, or the challenge hides them). */
  images_shown: boolean;
  n_images: number;
  sha7: string;
  classes: { name: string; ap: number; tp: number; fp: number; fn: number }[];
  latency: { p50: number; p95: number; max: number; limit: number; streak: number; measured: number; verdict: Latency };
  logs: string[];
  images: GalleryImage[];
}

export interface ChallengeFull {
  id: number;
  slug: string;
  title: string;
  state: ChallengeState;
  mode: 'individual' | 'group';
  visibility: 'private' | 'public';
  repo_name: string;
  verify_repo: string;
  start_at: string | null;
  end_at: string | null;
  spec_md: string;
  row_version: number;
  classes: { key: string; name: string }[];
  /** Every setting by its real key (interval_min, n_images, eval_hours{...}, weights{...}, ...). */
  settings: Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any
  /** T-15 (teacher): what this hub PC measured in the last 3 live evals; null until 5 runs had a verdict. */
  latency_seen?: { runs: number; p95_median_ms: number; suggest_ms: number; over_limit: number } | null;
}
export interface DiffItem { key: string; before: unknown; after: unknown; audit_id?: number; by?: string }
export interface ControlState {
  challenge: ChallengeFull;
  health: { sandbox_ok: boolean; engine_ok: boolean; gogs: { state: string }; disk: { free_gb: number; total_gb: number }; queue: Record<string, number> } | null;
  /** L-01: problems block Open, warnings are advice; details = the numbers per pool item (have, need, classes, n). */
  open_check: { problems: string[]; warnings: string[]; details?: Record<string, Record<string, unknown>> } | null;
}

/* ---- control panel + new-challenge wizard (part: control) ---- */
/** GET /api/gt/pools/{id}: the sizes the setup checklist shows. */
export interface PoolSizes { splits: Record<'sample' | 'live' | 'final', { total: number; usable: number }> }
/** One folder of GET /api/library/folders (the wizard offers user folders, Unsorted, All images and old challenges). */
export interface LibFolder { id: string; name: string; kind: string; count: number }
/** POST /api/challenges/{slug}/pools/auto-split. */
export interface AutoSplit { counts: { sample: number; live: number; final: number }; skipped: { image_id: number; reason: string }[]; kept_out_of_final: number }

export interface Channel {
  id: string;
  name: string;
  topic: string;
  unread: number;
  mentions?: number;
  /** announcements | general | challenge | group | validators | direct ... (server kinds) */
  kind: string;
  /** Slug of the challenge this channel belongs to (challenge and group channels), else null. */
  challenge?: string | null;
  can_post: boolean;
  locked?: boolean;
  slow_mode_s?: number;
  /** I am muted here (H-25) / the channel is archived (H-12) / how many messages are pinned. */
  muted?: boolean;
  frozen?: boolean;
  pinned_count?: number;
}
/** An active mute of the channel's moderation list (GET /api/channels/{id}/mutes); `until` null = until lifted. */
export interface ChatMute { id: number; user_id: number; scope: 'channel' | 'global'; until: string | null; reason: string; created_at: string }
/** One older version of a message (GET /api/messages/{id}/history): kind is edit or delete. */
export interface MsgHistory { body: string; changed_at: string; kind: string }
/** One photo of a chat message (H-28…H-33). `url` is the full picture, `thumb` the 640 px preview; both need sign-in. */
export interface ChatPhoto { id: number; w: number; h: number; bytes: number; url: string; thumb: string }
/** One person of a channel (GET /api/channels/{id}/members); `muted` is only sent to the teacher. */
export interface ChatMember { id: number; nickname: string; role: Role; avatar: string | null; muted: boolean }
/** One result of the chat search (GET /api/chat/search): the message, drawn like in the list, and its channel's name. */
export interface SearchHit { m: Message; channelId: string; channelName: string }
export interface Message {
  id: number;
  channel: string;
  author: { id: number; name: string; role: Role; avatar: string | null };
  at: string;
  text: string;
  /** `text` is empty with `deleted` set when the original was removed; a photo-only original has an empty text too. */
  reply_to: { id: number; author: string; text: string; deleted?: boolean } | null;
  /** Photos sent with the message (empty after a removal). */
  photos?: ChatPhoto[];
  /** emoji -> {n, me}: any single emoji (H-13) */
  reactions: Record<string, { n: number; me: boolean }>;
  /** Set for automatic messages (eval finished, setting changed...). */
  system?: { kind: string; params: Record<string, unknown> } | null;
  mentions_me?: boolean;
  deleted?: boolean;
  edited?: boolean;
  pinned?: boolean;
}
/** payload carries the numbers and names the text needs; the page turns kind + payload into a sentence. */
export interface Notif { id: number; kind: string; payload: Record<string, any>; at: string; read: boolean } // eslint-disable-line @typescript-eslint/no-explicit-any
export interface NeedsItem {
  id: number;
  kind: string; // signup | group | gt | flag | alert | final
  title: string;
  detail: string;
  at: string;
  /** href = open a page instead of calling the API (`{slug}` = the challenge picked in the header). */
  actions: { id: string; label: string; primary?: boolean; danger?: boolean; href?: string }[];
}

export interface Api {
  mock: boolean;
  me(): Promise<Me>;
  challenges(): Promise<ChallengeLite[]>;
  board(slug: string): Promise<Board>;
  onBoard(slug: string, cb: (b: Board) => void): () => void;
  myEvals(slug: string): Promise<MyEvals>;
  commits(slug: string): Promise<Record<number, number[]>>;
  evalDetail(slug: string, n: number, kind?: 'live' | 'final', entrant?: number): Promise<EvalDetail>;
  state(): Promise<AppState>;
  control(slug: string): Promise<ControlState>;
  /** changes: column fields (title, end_at, mode...) plus `settings: {key: value}`. 409 changed_reload = someone else saved first. */
  saveControl(slug: string, changes: Record<string, unknown>, rowVersion: number): Promise<{ challenge: ChallengeFull; diff: DiffItem[] }>;
  lifecycle(slug: string, action: string, body?: Record<string, unknown>): Promise<ChallengeFull>;
  announceDraft(slug: string): Promise<DiffItem[]>;
  announce(slug: string, text: string, auditIds: number[]): Promise<void>;
  runNow(slug: string): Promise<void>;
  skipNext(slug: string): Promise<boolean>;
  /** Create (returns the /tv/<slug>?k=... path) or revoke (returns null) the read-only TV link. */
  tvLink(slug: string, create: boolean): Promise<string | null>;
  channels(): Promise<Channel[]>;
  messages(channel: string): Promise<Message[]>;
  send(channel: string, text: string, replyTo?: number, photos?: number[]): Promise<Message>;
  react(messageId: number, reaction: string): Promise<void>;
  markRead(channel: string, lastId?: number): Promise<void>;
  notifications(): Promise<Notif[]>;
  markNotifsRead(ids?: number[]): Promise<void>;
  needsYou(): Promise<NeedsItem[]>;
  resolveNeeds(id: number, action: string): Promise<void>;
  savePrefs(p: Partial<Prefs>): Promise<void>;
  people(): Promise<{ id: number; name: string }[]>;
}
