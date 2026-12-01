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
}

export interface ChallengeLite {
  slug: string;
  title: string;
  state: ChallengeState;
  mode: 'individual' | 'group';
}
export type ChallengeState = 'draft' | 'open' | 'paused' | 'ending' | 'final_running' | 'final_review' | 'finalized';

export interface BoardChallenge extends ChallengeLite {
  id: number;
  visibility: 'private' | 'public';
  interval_min: number;
  next_eval_at: string;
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
}
export interface Member {
  id: number;
  name: string;
  leader: boolean;
}
export interface Chip {
  kind: 'same_as' | 'baseline' | 'excluded';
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
}
export interface Board {
  challenge: BoardChallenge;
  columns: BoardColumn[];
  rows: BoardRow[];
  unranked_from: number | null;
  me?: number;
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
export interface MyEvals {
  entrant: { id: number; name: string; repo: string };
  rows: MyEvalRow[];
  window: { official: number | null; provisional: number | null; counted: number; min: number; rank: number | null; of: number };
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
  n_images: number;
  sha7: string;
  classes: { name: string; ap: number; tp: number; fp: number; fn: number }[];
  latency: { p50: number; p95: number; max: number; limit: number; streak: number; measured: number; verdict: Latency };
  logs: string[];
  images: GalleryImage[];
}

export type FieldType = 'number' | 'bool' | 'select' | 'text' | 'time';
export interface ControlState {
  values: Record<string, string | number | boolean>;
  pools: { name: string; count: number; clusters: number; warnings: number }[];
  status: {
    queue: number; capacity: string; server_now: string;
    health: { name: string; ok: boolean; detail: string }[];
    current_eval: { number: number; done: number; total: number } | null;
  };
}

export interface Channel { id: string; name: string; topic: string; unread: number; kind: 'announce' | 'chat' | 'private' }
export interface Message {
  id: number;
  channel: string;
  author: { id: number; name: string; role: Role; avatar: string | null };
  at: string;
  text: string;
  reply_to: { id: number; author: string; text: string } | null;
  reactions: Record<string, { n: number; me: boolean }>;
}
export interface Notif { id: number; kind: 'eval' | 'rank' | 'chip' | 'setting' | 'mention' | 'approval'; text: string; at: string; read: boolean; link: string }
export interface NeedsItem {
  id: number;
  kind: 'signup' | 'group' | 'gt' | 'flag' | 'alert' | 'final';
  title: string;
  detail: string;
  at: string;
  actions: { id: string; label: string; primary?: boolean; danger?: boolean }[];
}

export interface Api {
  mock: boolean;
  me(): Promise<Me>;
  challenges(): Promise<ChallengeLite[]>;
  board(slug: string): Promise<Board>;
  onBoard(slug: string, cb: (b: Board) => void): () => void;
  myEvals(slug: string): Promise<MyEvals>;
  commits(slug: string): Promise<Record<number, number[]>>;
  evalDetail(slug: string, n: number): Promise<EvalDetail>;
  control(slug: string): Promise<ControlState>;
  saveControl(slug: string, patch: Record<string, string | number | boolean>): Promise<void>;
  controlAction(slug: string, action: string): Promise<void>;
  channels(): Promise<Channel[]>;
  messages(channel: string): Promise<Message[]>;
  send(channel: string, text: string, replyTo?: number): Promise<Message>;
  react(messageId: number, reaction: string): Promise<void>;
  markRead(channel: string): Promise<void>;
  notifications(): Promise<Notif[]>;
  needsYou(): Promise<NeedsItem[]>;
  resolveNeeds(id: number, action: string): Promise<void>;
  savePrefs(p: Prefs): Promise<void>;
  people(): Promise<{ id: number; name: string }[]>;
}
