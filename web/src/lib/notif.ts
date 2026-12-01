/** File: notif.ts
 *  What: turns a notification row {kind, payload} into a sentence (texts notif.kind.<kind>) and a link.
 *  API data: items of GET /api/notifications and of the poll's notifications.items.
 */
import { hasText, t } from './i18n.svelte';
import type { Notif } from './api/types';

export function notifText(n: Notif): string {
  const p = n.payload ?? {};
  const fix = (v: unknown) => (typeof v === 'number' && !Number.isInteger(v) ? v.toFixed(2) : String(v ?? ''));
  const params = { ...Object.fromEntries(Object.entries(p).map(([k, v]) => [k, typeof v === 'object' ? '' : fix(v)])) } as Record<string, string>;
  if (n.kind === 'eval_done' && Number(p.count) > 1) return t('notif.kind.eval_done_many', params);
  const keyed = n.kind === 'challenge_state' && p.key ? `notif.kind.challenge_state.${p.key}` : '';
  if (keyed && hasText(keyed)) return t(keyed, params);
  const k = `notif.kind.${n.kind}`;
  return hasText(k) ? t(k, params) : t('notif.kind.unknown', { kind: n.kind });
}

export function notifLink(n: Notif): string {
  const p = n.payload ?? {};
  const slug = typeof p.challenge === 'string' ? p.challenge : '';
  if (n.kind === 'mention' && typeof p.channel_id === 'number') return `/chat?c=${p.channel_id}`;
  if (n.kind === 'eval_done' && slug && typeof p.eval_number === 'number' && !p.final) return `/c/${slug}/evals/${p.eval_number}`;
  if (n.kind === 'final_done' && slug) return `/c/${slug}/evals`;
  if (n.kind === 'mentor_comment' && slug) return `/c/${slug}/evals`;
  if (n.kind === 'group_invite' && slug) return `/c/${slug}/group`;
  if (slug) return `/c/${slug}/board`;
  return '/';
}

export const notifIcon = (kind: string): string =>
  ({ eval_done: 'list-checks', final_done: 'trophy', mention: 'at-sign', challenge_state: 'settings', gt_decision: 'images', mentor_comment: 'message-square', group_invite: 'user-plus' } as Record<string, string>)[kind] ?? 'bell';
