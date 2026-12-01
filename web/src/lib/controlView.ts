/** File: controlView.ts
 *  What: the Simple + Advanced layout of the control panel: which fields are Everyday and which sit in the Advanced lines,
 *        the one-line summaries, input checks and small helpers. Kept apart from controlSchema.ts (the field catalogue the
 *        preview mock also loads) so the first page load stays small.
 *  API data: none.
 */
import type { ChallengeFull } from './api/types';
import { ACTIONS, GROUPS, MAINT_IDS, type ActionDef, type Field, type Values } from './controlSchema';
import { t } from './i18n.svelte';

/* ------------------------------------------------------------------------------------------------------------------
 * Simple + Advanced layout (redesign). GROUPS above stays the catalogue of every field (flatten / toChanges use it);
 * the lists below only decide where a field is shown.
 * ---------------------------------------------------------------------------------------------------------------- */

/** Buttons of the status card: the lifecycle actions of the state without the repair tools (those live in Advanced). */
export const statusActions = (state: string): ActionDef[] => (ACTIONS[state] ?? []).filter((a) => !MAINT_IDS.includes(a.id));
/** Repair tools that make sense in this state (re-score, re-judge latency). */
export const repairActions = (state: string): ActionDef[] => [
  ...(ACTIONS[state] ?? []).filter((a) => MAINT_IDS.includes(a.id)),
  ...(state === 'open' || state === 'paused' ? [{ id: 'draft', icon: 'rotate-ccw', confirm: true } as ActionDef] : []),   // L-34: the server refuses it once someone committed
];

/** One line of the Advanced card. `keys` = the fields it opens; `group` = shown only in group mode; `repair` = tools, not fields. */
export interface AdvGroup { id: string; icon: string; keys: string[]; group?: boolean; repair?: boolean }
export const ADVANCED: AdvGroup[] = [
  { id: 'scoring', icon: 'sigma', keys: ['preset', 'w_map50', 'w_fp', 'theta', 'beta', 'floor'] },
  { id: 'board', icon: 'trophy', keys: ['window_mode', 'window_k', 'window_hours', 'min_evals', 'drop_zeros', 'warmup_zeros', 'final_formula', 'blend_alpha'] },
  { id: 'limits', icon: 'gauge', keys: ['cores', 'memory_mb', 'latency_q', 'streak_len', 'load_timeout_s', 'image_timeout_s', 'max_model_mb', 'max_boxes', 'quick_check'] },
  { id: 'see', icon: 'eye', keys: ['reveal_live_images', 'reveal_live_gt', 'reveal_live_logs', 'reveal_final_after'] },
  { id: 'copy', icon: 'shield', keys: ['visibility', 'tiebreak_threshold', 'tiebreak_recent_n', 'tiebreak_hist_n', 'copy_placement'] },
  { id: 'hours', icon: 'clock', keys: ['eh_enabled', 'eh_start', 'eh_end'] },
  { id: 'dates', icon: 'calendar', keys: ['start_at', 'extend_on_pause'] },
  { id: 'spec', icon: 'info', keys: ['title', 'repo_name', 'verify_repo', 'mode', 'classes', 'spec_md'] },
  { id: 'groups', icon: 'users', keys: ['group_min', 'group_max', 'group_proposals', 'allow_leader_repo'], group: true },
  { id: 'repair', icon: 'refresh-cw', keys: [], repair: true },
];
/** Which Advanced line holds the field a "Fix" link of the open-check points at (`#g-…` anchors of the old panel). */
export const ANCHOR_TO_ADV: Record<string, string> = { '#g-about': 'spec', '#g-period': 'dates' };

/** All fields by key. */
export const FIELDS: Record<string, Field> = Object.fromEntries(GROUPS.flatMap((g) => g.fields).map((f) => [f.key, f]));

/** The "live images and boxes" switch of Everyday settings drives these two reveal settings together. */
export const LIVE_SHOW_KEYS = ['reveal_live_images', 'reveal_live_gt'];

/** Is a changed value acceptable? Returns a text key + params for the problem, or '' (L-03: the end must be in the future). */
export function problemOf(key: string, v: Values, nowMs: number): { key: string; p?: Record<string, string | number> } | null {
  const f = FIELDS[key];
  const val = v[key];
  if (!f) return null;
  if (f.type === 'number') {
    const n = typeof val === 'number' ? val : Number(val);
    if (val === '' || val === undefined || val === null || !Number.isFinite(n)) return { key: 'control.err.number' };
    if ((f.min !== undefined && n < f.min) || (f.max !== undefined && n > f.max)) return { key: 'control.err.range', p: { min: f.min ?? '–', max: f.max ?? '–' } };
  }
  if (key === 'title' && !String(val ?? '').trim()) return { key: 'control.err.required' };
  if (key === 'end_at' && val && Date.parse(String(val)) <= nowMs) return { key: 'control.err.end_past' };
  if (key === 'end_at' && val && v.start_at && Date.parse(String(val)) <= Date.parse(String(v.start_at))) return { key: 'control.err.end_before_start' };
  if (f.where === 'hours' && key !== 'eh_enabled' && !/^([01]\d|2[0-3]):[0-5]\d$/.test(String(val ?? ''))) return { key: 'control.err.time' };
  if (key === 'w_map50' || key === 'w_fp') {
    const sum = Number(v.w_map50) + Number(v.w_fp);
    if (Math.abs(sum - 1) > 0.001) return { key: 'control.err.weights' };
  }
  return null;
}

const LOCALE_DATE: Intl.DateTimeFormatOptions = { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false };
/** "Fri 12 Dec, 18:00" in the browser's time zone. */
export const fmtWhen = (iso: unknown, withYear = false): string =>
  iso && typeof iso === 'string' ? new Date(iso).toLocaleString([], withYear ? { ...LOCALE_DATE, year: 'numeric' } : LOCALE_DATE) : '–';

/** How many whole evals fit between `from` and `end` (the "about N evals before the end" hint). Eval hours make it lower, hence "about". */
export function evalsBeforeEnd(fromMs: number, endIso: unknown, intervalMin: number): number | null {
  if (!endIso || typeof endIso !== 'string' || !(intervalMin > 0)) return null;
  const span = Date.parse(endIso) - fromMs;
  return span <= 0 ? 0 : Math.floor(span / (intervalMin * 60_000));
}

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
/** [0,1,2,3,4] -> "Mon–Fri", [5,6] -> "Sat–Sun", else a comma list. */
export function daysText(days: number[] | undefined): string {
  const d = [...(days ?? [])].sort();
  if (!d.length) return '–';
  if (d.length === 7) return 'every day';
  const run = d.every((x, i) => i === 0 || x === d[i - 1] + 1);
  return run && d.length > 2 ? `${DAYS[d[0]]}–${DAYS[d[d.length - 1]]}` : d.map((x) => DAYS[x]).join(', ');
}

/** UTC ISO <-> the local value of <input type="datetime-local">. */
export function toLocal(iso: unknown): string {
  if (!iso || typeof iso !== 'string') return '';
  const d = new Date(iso);
  const p = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}
export const fromLocal = (v: string): string => (v ? new Date(v).toISOString() : '');

const num = (v: unknown) => (typeof v === 'number' ? v : Number(v));
const mem = (mb: number) => (mb >= 1024 && mb % 256 === 0 ? `${+(mb / 1024).toFixed(2)} GB` : `${mb} MB`);
/** The one-line live summary of an Advanced group, from the values being edited (so it follows the teacher's typing). */
export function summarize(id: string, v: Values, ch: ChallengeFull): string {
  switch (id) {
    case 'scoring': return t('control.sum.scoring', { preset: t(`control.opt.${v.preset}`), wm: num(v.w_map50), wf: num(v.w_fp), theta: num(v.theta), beta: num(v.beta) });
    case 'board': return v.window_mode === 'last_hours'
      ? t('control.sum.board_h', { h: num(v.window_hours), min: num(v.min_evals), drop: num(v.drop_zeros) })
      : t('control.sum.board_k', { k: num(v.window_k), min: num(v.min_evals), drop: num(v.drop_zeros) });
    case 'limits': return t('control.sum.limits', { cores: num(v.cores), mem: mem(num(v.memory_mb)), model: num(v.max_model_mb), boxes: num(v.max_boxes) });
    case 'see': {
      const live = [v.reveal_live_images && t('control.sum.see_images'), v.reveal_live_gt && t('control.sum.see_boxes'), v.reveal_live_logs && t('control.sum.see_logs')].filter(Boolean) as string[];
      const fin = t(v.reveal_final_after ? 'control.sum.see_final_yes' : 'control.sum.see_final_no');
      return live.length ? `${live.join(', ')} · ${fin}` : t('control.sum.see_none', { final: fin });
    }
    case 'copy': return v.visibility === 'public'
      ? t('control.sum.copy_public', { where: t(v.copy_placement === 'exclude' ? 'control.sum.copy_exclude' : 'control.sum.copy_below') })
      : t('control.sum.copy_private');
    case 'hours': return v.eh_enabled ? t('control.sum.hours_on', { from: String(v.eh_start), to: String(v.eh_end), days: daysText(ch.settings?.eval_hours?.days) }) : t('control.sum.hours_off');
    case 'dates': {
      const pause = t(v.extend_on_pause ? 'control.sum.pause_extends' : 'control.sum.pause_keeps');
      return v.start_at ? t('control.sum.dates', { start: fmtWhen(v.start_at), pause }) : t('control.sum.dates_nostart', { pause });
    }
    case 'spec': return t('control.sum.spec', {
      classes: String(v.classes ?? '').split('\n').filter((l) => l.trim()).length,
      lines: String(v.spec_md ?? '').split('\n').filter((l) => l.trim()).length, repo: String(v.repo_name || '–') });
    case 'groups': return t('control.sum.groups', { min: num(v.group_min), max: num(v.group_max), prop: t(v.group_proposals ? 'common.on' : 'common.off') });
    case 'repair': return t('control.sum.repair');
  }
  return '';
}
