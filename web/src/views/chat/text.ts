/** File: views/chat/text.ts
 *  What: small pure helpers of the chat page: safe message formatting (bold, code, links, @mentions), emoji-only
 *        detection, day labels, grouping, size text. No HTML is ever produced: callers draw the segments.
 *  API data: none.
 */
import { t } from '../../lib/i18n.svelte';
import type { Message } from '../../lib/api/types';

export type Seg = { k: 'b' | 'c' | 'm' | 'l' | 't'; v: string };

/** **bold**, `code`, @mention, http(s) link (H-01, H-02). Plain text stays plain. */
const SEG_RE = /\*\*(.+?)\*\*|`([^`]+)`|(@[\p{L}\p{N}_][\p{L}\p{N}_.-]*)|(https?:\/\/[^\s<>"']+)/gu;
export function segs(s: string): Seg[] {
  const out: Seg[] = [];
  let last = 0;
  let m: RegExpExecArray | null;
  SEG_RE.lastIndex = 0;
  while ((m = SEG_RE.exec(s))) {
    if (m.index > last) out.push({ k: 't', v: s.slice(last, m.index) });
    if (m[1]) out.push({ k: 'b', v: m[1] });
    else if (m[2]) out.push({ k: 'c', v: m[2] });
    else if (m[3]) out.push({ k: 'm', v: m[3].replace(/[.-]+$/, '') });
    else out.push({ k: 'l', v: m[4].replace(/[.,;:!?)]+$/, '') });
    last = m.index + (m[3] || m[4] ? out[out.length - 1].v.length : m[0].length);   // trimmed trailing dots stay plain text
  }
  if (last < s.length) out.push({ k: 't', v: s.slice(last) });
  return out;
}

/** Only emoji (and spaces), at most 6: shown large like Discord does. */
export function emojiOnly(s: string): boolean {
  const v = s.trim();
  if (!v || v.length > 60) return false;
  if (!/\p{Extended_Pictographic}|\p{Regional_Indicator}/u.test(v)) return false;
  if (v.replace(/[\p{Extended_Pictographic}\p{Emoji_Modifier}\p{Regional_Indicator}‍️⃣\s]/gu, '') !== '') return false;
  return [...v.replace(/\s/g, '')].filter((c) => /\p{Extended_Pictographic}|\p{Regional_Indicator}/u.test(c)).length <= 6;
}

/** The server stores reactions without the variation selector; add it back to a lone symbol so it draws in colour. */
export const emojiShow = (e: string): string => (!e.includes('️') && [...e].length === 1 && e.codePointAt(0)! < 0x1f000 ? e + '️' : e);

export function dayLabel(iso: string): string {
  const d = new Date(iso);
  const now = new Date();
  const day = (x: Date) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const diff = Math.round((day(now) - day(d)) / 86400000);
  if (diff === 0) return t('common.today');
  if (diff === 1) return t('chat.yesterday');
  return d.toLocaleDateString([], { weekday: 'short', day: 'numeric', month: 'short', year: d.getFullYear() === now.getFullYear() ? undefined : 'numeric' });
}
export const dayKey = (iso: string): string => { const d = new Date(iso); return `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`; };

export function sizeText(bytes: number): string {
  if (bytes >= 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

export type Row = { kind: 'day'; key: string; label: string } | { kind: 'msg'; key: string; m: Message; grouped: boolean };
/** Day dividers and "same author within five minutes" grouping (a reply, a photo or a system line starts a new block). */
export function rows(list: Message[]): Row[] {
  const out: Row[] = [];
  let prev: Message | null = null;
  for (const m of list) {
    const newDay = !prev || dayKey(prev.at) !== dayKey(m.at);
    if (newDay) out.push({ kind: 'day', key: `d${dayKey(m.at)}`, label: dayLabel(m.at) });
    const grouped = !!prev && !newDay && !prev.system && !m.system && !prev.deleted && !m.deleted && prev.author.id === m.author.id && !m.reply_to
      && new Date(m.at).getTime() - new Date(prev.at).getTime() < 5 * 60_000;
    out.push({ kind: 'msg', key: `m${m.id}`, m, grouped });
    prev = m;
  }
  return out;
}

/** Automatic messages: texts chat.system.<key> with the server's params; "text" carries a plain announcement. */
export function sysText(m: Message, has: (k: string) => boolean): string {
  const sys = m.system!;
  const p = Object.fromEntries(Object.entries(sys.params ?? {}).map(([k, v]) => [k, String(v ?? '')]));
  if (sys.kind === 'text') return p.text ?? '';
  return has(`chat.system.${sys.kind}`) ? t(`chat.system.${sys.kind}`, p) : t('chat.system.unknown', p);
}

/** Edit window of an author's own message (H-09): 15 minutes. */
export const EDIT_WINDOW_MS = 15 * 60_000;

/** A short piece of `text` around the first match of `needle`, split into plain and matching parts (for <mark>; never HTML). */
export function snippet(text: string, needle: string, width = 140): { t: string; hit: boolean }[] {
  const n = needle.trim();
  const flat = text.replace(/\s+/g, ' ').trim();
  const low = flat.toLowerCase();
  const at = n ? low.indexOf(n.toLowerCase()) : -1;
  const start = at > 40 ? at - 40 : 0;
  const part = flat.slice(start, start + width);
  const pre = start > 0 ? '… ' : '';
  const post = start + width < flat.length ? ' …' : '';
  if (!n || at < 0) return [{ t: pre + part + post, hit: false }];
  const out: { t: string; hit: boolean }[] = [];
  const lp = part.toLowerCase();
  let i = 0, k: number;
  if (pre) out.push({ t: pre, hit: false });
  while ((k = lp.indexOf(n.toLowerCase(), i)) >= 0) {
    if (k > i) out.push({ t: part.slice(i, k), hit: false });
    out.push({ t: part.slice(k, k + n.length), hit: true });
    i = k + n.length;
  }
  if (i < part.length) out.push({ t: part.slice(i) + post, hit: false });
  else if (post) out.push({ t: post, hit: false });
  return out;
}
