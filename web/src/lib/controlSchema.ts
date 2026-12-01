/** Control panel structure (plan §6a). Labels come from texts: control.group.<id>, control.f.<key>. */
export type FieldType = 'number' | 'bool' | 'select' | 'text' | 'time';
export interface Field { key: string; type: FieldType; unit?: string; options?: string[]; step?: number; min?: number; max?: number; wide?: boolean }
export interface ActionDef { id: string; icon: string; danger?: boolean; confirm?: boolean }
export interface Group { id: string; icon: string; fields: Field[]; actions?: ActionDef[] }

export const GROUPS: Group[] = [
  { id: 'period', icon: 'calendar', fields: [
    { key: 'start_at', type: 'time' }, { key: 'end_at', type: 'time' },
    { key: 'pause_blocks_commits', type: 'bool' }, { key: 'pause_extends_end', type: 'bool' },
  ], actions: [{ id: 'extend', icon: 'plus' }, { id: 'pause', icon: 'pause' }, { id: 'stop_now', icon: 'square', danger: true, confirm: true }, { id: 'reopen', icon: 'rotate-ccw' }] },
  { id: 'cycle', icon: 'timer', fields: [
    { key: 'interval_min', type: 'number', unit: 'min', min: 1, max: 240 }, { key: 'images_per_eval', type: 'number', unit: 'img', min: 4, max: 200 },
    { key: 'eval_hours', type: 'text' }, { key: 'quick_check', type: 'bool' },
  ], actions: [{ id: 'run_now', icon: 'play' }, { id: 'skip_next', icon: 'skip-forward' }] },
  { id: 'entry', icon: 'users', fields: [
    { key: 'mode', type: 'select', options: ['individual', 'group'] }, { key: 'group_min', type: 'number', min: 1, max: 10 }, { key: 'group_max', type: 'number', min: 1, max: 10 },
    { key: 'student_proposals', type: 'bool' }, { key: 'leader_repo_fallback', type: 'bool' }, { key: 'join_open', type: 'bool' }, { key: 'class_filter', type: 'text' },
  ] },
  { id: 'board', icon: 'trophy', fields: [
    { key: 'window_k', type: 'number', unit: 'evals', min: 1, max: 200 }, { key: 'min_evals', type: 'number', unit: 'evals', min: 1, max: 200 }, { key: 'drop_zeros', type: 'number', min: 0, max: 10 },
    { key: 'warmup_zeros', type: 'number', min: 0, max: 10 }, { key: 'final_formula', type: 'select', options: ['final_only', 'blend'] }, { key: 'blend_alpha', type: 'number', step: 0.05, min: 0, max: 1 },
    { key: 'show_names', type: 'select', options: ['nicknames', 'names'] }, { key: 'open_cards', type: 'bool' },
  ] },
  { id: 'pools', icon: 'images', fields: [] },
  { id: 'limits', icon: 'gauge', fields: [
    { key: 'commits_per_day', type: 'number', min: 1, max: 100 }, { key: 'cores', type: 'number', min: 1, max: 64 }, { key: 'memory_mb', type: 'number', unit: 'mb', min: 512, max: 32768 },
    { key: 'latency_limit_ms', type: 'number', unit: 'ms', min: 10, max: 10000 }, { key: 'latency_pct', type: 'number', unit: 'pct', min: 50, max: 100 },
    { key: 'load_timeout_s', type: 'number', unit: 's', min: 5, max: 600 }, { key: 'image_timeout_s', type: 'number', unit: 's', min: 1, max: 60 },
    { key: 'model_cap_mb', type: 'number', unit: 'mb', min: 1, max: 2000 }, { key: 'max_boxes', type: 'number', min: 10, max: 2000 },
  ] },
  { id: 'scoring', icon: 'sigma', fields: [
    { key: 'preset', type: 'select', options: ['sn44', 'classroom_coco'] }, { key: 'w_map', type: 'number', step: 0.05, min: 0, max: 1 }, { key: 'w_fp', type: 'number', step: 0.05, min: 0, max: 1 },
    { key: 'theta', type: 'number', step: 0.5, min: 0, max: 100 }, { key: 'beta', type: 'number', step: 0.05, min: 0.1, max: 4 }, { key: 'floor', type: 'number', step: 0.5, min: 0, max: 100 },
    { key: 'streak_len', type: 'number', min: 1, max: 10 },
  ] },
  { id: 'reveal', icon: 'eye', fields: [
    { key: 'live_images', type: 'bool' }, { key: 'live_gt', type: 'bool' }, { key: 'live_logs', type: 'bool' }, { key: 'final_reveal', type: 'select', options: ['never', 'after_finalize'] },
  ] },
  { id: 'integrity', icon: 'shield', fields: [
    { key: 'visibility', type: 'select', options: ['private', 'public'] }, { key: 'tie_threshold', type: 'number', step: 0.001, min: 0, max: 1 },
    { key: 'tie_recent_n', type: 'number', min: 2, max: 50 }, { key: 'tie_hist_n', type: 'number', min: 2, max: 50 }, { key: 'copy_placement', type: 'select', options: ['below_original', 'excluded'] },
  ], actions: [{ id: 'baselines', icon: 'flag' }, { id: 'rescore', icon: 'refresh-cw' }, { id: 'clear_latency', icon: 'eraser' }, { id: 'invalidate', icon: 'ban', danger: true, confirm: true }, { id: 'delete_eval', icon: 'trash', danger: true, confirm: true }] },
  { id: 'status', icon: 'activity', fields: [] },
];

export const CONTROL_DEFAULTS: Record<string, string | number | boolean> = {
  start_at: '2026-11-30T08:00', end_at: '2026-12-10T18:00', pause_blocks_commits: false, pause_extends_end: true,
  interval_min: 15, images_per_eval: 16, eval_hours: '08:00-18:00', quick_check: true,
  mode: 'individual', group_min: 2, group_max: 4, student_proposals: true, leader_repo_fallback: false, join_open: true, class_filter: 'Year 10, 11',
  window_k: 30, min_evals: 30, drop_zeros: 2, warmup_zeros: 1, final_formula: 'final_only', blend_alpha: 0.5, show_names: 'nicknames', open_cards: false,
  commits_per_day: 6, cores: 2, memory_mb: 4096, latency_limit_ms: 250, latency_pct: 95, load_timeout_s: 60, image_timeout_s: 5, model_cap_mb: 100, max_boxes: 300,
  preset: 'sn44', w_map: 0.65, w_fp: 0.35, theta: 45, beta: 1.1, floor: 0, streak_len: 3,
  live_images: true, live_gt: true, live_logs: true, final_reveal: 'after_finalize',
  visibility: 'private', tie_threshold: 0.041, tie_recent_n: 10, tie_hist_n: 10, copy_placement: 'below_original',
};
