/** File: controlSchema.ts
 *  What: the control panel's fields, one entry per teacher setting, with the real setting keys of the backend
 *        (hub/challenges.py SETTINGS). Labels come from texts: control.group.<id>, control.f.<key>, control.opt.<value>.
 *  API data: values are read from / written to GET/PATCH /api/challenges/{slug} (challenge columns + settings).
 */
import type { ChallengeFull } from './api/types';

export type FieldType = 'number' | 'bool' | 'select' | 'text' | 'time' | 'hours' | 'longtext' | 'classes';
export interface Field {
  key: string;
  type: FieldType;
  unit?: string;
  options?: string[];
  step?: number;
  min?: number;
  max?: number;
  /** column = a challenge column (end_at, mode, visibility...); setting = inside `settings`; the rest are virtual (see toChanges). */
  where?: 'column' | 'setting' | 'weight' | 'hours';
  /** Frozen once the challenge has left draft (server rule), shown as a locked field. */
  frozen?: boolean;
}
export interface ActionDef { id: string; icon: string; danger?: boolean; confirm?: boolean; needs?: string[] }
export interface Group { id: string; icon: string; fields: Field[] }

const S = (key: string, type: FieldType, o: Partial<Field> = {}): Field => ({ key, type, where: 'setting', ...o });
const C = (key: string, type: FieldType, o: Partial<Field> = {}): Field => ({ key, type, where: 'column', ...o });

export const GROUPS: Group[] = [
  // About: what students read and which repo they push to. Classes are frozen once the challenge opens (I-17);
  // the repo name may change later, it applies to new joiners only (E-08).
  { id: 'about', icon: 'info', fields: [
    C('title', 'text'), C('repo_name', 'text'), C('verify_repo', 'text'),
    C('classes', 'classes', { frozen: true }), C('spec_md', 'longtext'),
  ] },
  { id: 'period', icon: 'calendar', fields: [
    C('start_at', 'time'), C('end_at', 'time'), S('pause_blocks_commits', 'bool'), S('extend_on_pause', 'bool'),
  ] },
  { id: 'cycle', icon: 'timer', fields: [
    S('interval_min', 'number', { unit: 'min', min: 2, max: 1440 }), S('n_images', 'number', { unit: 'img', min: 1, max: 2000 }),
    { key: 'eh_enabled', type: 'bool', where: 'hours' }, { key: 'eh_start', type: 'text', where: 'hours' }, { key: 'eh_end', type: 'text', where: 'hours' },
    S('quick_check', 'bool'),
  ] },
  { id: 'entry', icon: 'users', fields: [
    C('mode', 'select', { options: ['individual', 'group'], frozen: true }), S('group_min', 'number', { min: 1, max: 20 }), S('group_max', 'number', { min: 1, max: 20 }),
    S('group_proposals', 'bool'), S('allow_leader_repo', 'bool'), S('join_open', 'bool'),
  ] },
  { id: 'board', icon: 'trophy', fields: [
    S('window_mode', 'select', { options: ['last_k', 'last_hours'] }), S('window_k', 'number', { unit: 'evals', min: 1, max: 1000 }), S('window_hours', 'number', { unit: 'h', min: 1, max: 1440 }),
    S('min_evals', 'number', { unit: 'evals', min: 1, max: 1000 }), S('drop_zeros', 'number', { min: 0, max: 100 }), S('warmup_zeros', 'number', { min: 0, max: 100 }),
    S('final_formula', 'select', { options: ['final', 'blend'] }), S('blend_alpha', 'number', { step: 0.05, min: 0, max: 1 }),
    S('names', 'select', { options: ['nickname', 'name'] }), S('students_see_others', 'bool'),
  ] },
  { id: 'pools', icon: 'images', fields: [] },
  { id: 'limits', icon: 'gauge', fields: [
    S('commits_per_day', 'number', { min: 1, max: 100 }), S('cores', 'number', { min: 1, max: 64 }), S('memory_mb', 'number', { unit: 'mb', min: 512, max: 65536 }),
    S('latency_ms', 'number', { unit: 'ms', min: 1, max: 60000 }), S('latency_q', 'number', { step: 0.01, min: 0.5, max: 1 }),
    S('load_timeout_s', 'number', { unit: 's', min: 5, max: 600 }), S('image_timeout_s', 'number', { unit: 's', step: 0.5, min: 0.5, max: 120 }),
    S('max_model_mb', 'number', { unit: 'mb', min: 1, max: 1024 }), S('max_boxes', 'number', { min: 1, max: 10000 }),
  ] },
  { id: 'scoring', icon: 'sigma', fields: [
    S('preset', 'select', { options: ['sn44', 'coco'] }),
    { key: 'w_map50', type: 'number', where: 'weight', step: 0.05, min: 0, max: 1 }, { key: 'w_fp', type: 'number', where: 'weight', step: 0.05, min: 0, max: 1 },
    S('theta', 'number', { step: 0.5, min: 0, max: 100 }), S('beta', 'number', { step: 0.05, min: 0, max: 100 }), S('floor', 'number', { step: 0.5, min: 0, max: 100 }),
    S('streak_len', 'number', { min: 1, max: 3 }),
  ] },
  { id: 'reveal', icon: 'eye', fields: [
    S('reveal_live_images', 'bool'), S('reveal_live_gt', 'bool'), S('reveal_live_logs', 'bool'), S('reveal_final_after', 'bool'),
  ] },
  { id: 'integrity', icon: 'shield', fields: [
    C('visibility', 'select', { options: ['private', 'public'] }), S('tiebreak_threshold', 'number', { step: 0.1, min: 0, max: 100 }),
    S('tiebreak_recent_n', 'number', { min: 1, max: 100 }), S('tiebreak_hist_n', 'number', { min: 1, max: 100 }), S('copy_placement', 'select', { options: ['below', 'exclude'] }),
  ] },
  { id: 'status', icon: 'activity', fields: [] },
];

export type Values = Record<string, string | number | boolean>;

/** ChallengeFull -> the flat map the panel edits (virtual fields for the weights and eval hours included). */
export function flatten(ch: ChallengeFull): Values {
  const v: Values = {};
  const s = ch.settings ?? {};
  for (const g of GROUPS) for (const f of g.fields) {
    if (f.type === 'classes') v[f.key] = classesToText(ch.classes ?? []);
    else if (f.where === 'column') v[f.key] = ((ch as unknown as Record<string, unknown>)[f.key] as string) ?? '';
    else if (f.where === 'setting') v[f.key] = s[f.key];
  }
  v.w_map50 = s.weights?.map50 ?? 0;
  v.w_fp = s.weights?.fp ?? 0;
  v.eh_enabled = !!s.eval_hours?.enabled;
  v.eh_start = s.eval_hours?.start ?? '08:00';
  v.eh_end = s.eval_hours?.end ?? '18:00';
  return v;
}

/** Classes are edited as text, one class per line in id order (line 1 = class id 0): `apple` or `key = Name`. */
export function classesToText(cls: { key: string; name: string }[]): string {
  return cls.map((c) => (c.name && c.name !== c.key ? `${c.key} = ${c.name}` : c.key)).join('\n');
}
export function textToClasses(text: string): { key: string; name: string }[] {
  return text.split('\n').map((l) => l.trim()).filter(Boolean).map((l) => {
    const [k, ...rest] = l.split('=');
    const key = k.trim();
    return { key, name: rest.join('=').trim() || key };
  });
}

/** The PATCH body for the keys the teacher changed. */
export function toChanges(keys: string[], draft: Values, ch: ChallengeFull): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  const settings: Record<string, unknown> = {};
  const touched = new Set(keys);
  for (const k of keys) {
    const f = GROUPS.flatMap((g) => g.fields).find((x) => x.key === k);
    if (!f) continue;
    if (f.type === 'classes') out[k] = textToClasses(String(draft[k]));
    else if (f.where === 'column') out[k] = draft[k];
    else if (f.where === 'setting') settings[k] = draft[k];
  }
  if (touched.has('w_map50') || touched.has('w_fp')) {
    settings.weights = { ...(ch.settings.weights ?? {}), map50: Number(draft.w_map50), fp: Number(draft.w_fp) };
  }
  if (touched.has('eh_enabled') || touched.has('eh_start') || touched.has('eh_end')) {
    settings.eval_hours = { ...(ch.settings.eval_hours ?? { days: [0, 1, 2, 3, 4] }), enabled: !!draft.eh_enabled, start: String(draft.eh_start), end: String(draft.eh_end) };
  }
  if (Object.keys(settings).length) out.settings = settings;
  return out;
}

/** Repair tools: re-score every eval with the current reviewed labels and scoring settings (L-18, I-04, R-03), and
 *  re-judge latency from stored timings after a limit change (L-19). Both need a reason and are audited. */
const MAINT: ActionDef[] = [
  { id: 'rescore', icon: 'refresh-cw', confirm: true, needs: ['reason'] },
  { id: 'rejudge_latency', icon: 'timer', confirm: true, needs: ['reason'] },
];
export const MAINT_IDS = MAINT.map((a) => a.id);

/** Lifecycle buttons that make sense in each state (server rules in hub/challenges.py). */
export const ACTIONS: Record<string, ActionDef[]> = {
  draft: [{ id: 'open', icon: 'play' }],
  scheduled: [{ id: 'open', icon: 'play' }, { id: 'draft', icon: 'rotate-ccw' }],
  open: [{ id: 'run_now', icon: 'zap' }, { id: 'skip_next', icon: 'skip-forward' }, { id: 'pause', icon: 'pause' }, { id: 'stop', icon: 'square', danger: true, confirm: true, needs: ['reason'] }, ...MAINT],
  paused: [{ id: 'resume', icon: 'play' }, { id: 'stop', icon: 'square', danger: true, confirm: true, needs: ['reason'] }, ...MAINT],
  ending: [],
  final_running: [],
  final_review: [{ id: 'finalize', icon: 'trophy', confirm: true }, { id: 'reopen', icon: 'rotate-ccw', confirm: true, needs: ['reason', 'end_at'] }, ...MAINT],
  finalized: [{ id: 'reopen', icon: 'rotate-ccw', confirm: true, needs: ['reason', 'end_at'] }, { id: 'archive', icon: 'folder-open' }],
  archived: [],
};

/** Real defaults, used by the preview mock so it behaves like the server. */
export const SETTING_DEFAULTS: Record<string, unknown> = {
  pause_blocks_commits: true, extend_on_pause: false, interval_min: 15, n_images: 16, eval_hours: { enabled: false, days: [0, 1, 2, 3, 4], start: '08:00', end: '18:00' }, quick_check: true,
  group_min: 2, group_max: 4, group_proposals: true, allow_leader_repo: false, join_open: true,
  window_mode: 'last_k', window_k: 30, window_hours: 24, min_evals: 30, drop_zeros: 2, warmup_zeros: 0, final_formula: 'final', blend_alpha: 0.5, names: 'nickname', students_see_others: false,
  commits_per_day: 3, cores: 2, memory_mb: 4096, latency_ms: 250, latency_q: 0.95, load_timeout_s: 60, image_timeout_s: 5, max_model_mb: 50, max_boxes: 300,
  preset: 'sn44', weights: { map50: 0.6, fp: 0.4 }, theta: 40, beta: 1.1, floor: 0, streak_len: 3,
  reveal_live_images: true, reveal_live_gt: true, reveal_live_logs: true, reveal_final_after: true,
  tiebreak_threshold: 3.9, tiebreak_recent_n: 10, tiebreak_hist_n: 10, copy_placement: 'below',
};
