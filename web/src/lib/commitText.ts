/** File: commitText.ts
 *  What: turns a commit's reason code into words: errors.fetch_<code> (repo files), errors.load_<code> (sandbox start),
 *        or errors.<code>; the optional detail from the server follows in brackets.
 *  API data: commit.reason_code, commit.reason_detail from GET /api/challenges/{slug}/commits.
 */
import { hasText, t } from './i18n.svelte';

/** detail is "path: more words" for file problems; the path fills {path} in the text. Left-over {placeholders} are dropped. */
export function reasonText(code: string, detail = '', params: Record<string, string> = {}): string {
  if (!code) return '';
  // C-31: "module=ultralytics" names the package the sandbox does not have
  const mod = /(?:^|\s)module=([\w.]+)/.exec(detail);
  if (mod && /import_error/.test(code)) return t('errors.load_import_module', { module: mod[1] });
  const key = [`errors.fetch_${code}`, `errors.load_${code}`, `errors.${code}`].find((k) => hasText(k));
  const m = /^([^\s:][^:]*?):\s*(.*)$/.exec(detail.trim());
  const p = { path: params.path ?? (m && /[./]/.test(m[1]) ? m[1] : ''), detail: params.detail ?? (m ? m[2] : detail.trim()), ...params };
  let base = key ? t(key, p) : t('commit.reason_unknown', { code });
  base = base.replace(/\{\w+\}/g, '').replace(/\s{2,}/g, ' ').replace(/\s+([.,;:])/g, '$1').trim();
  const more = p.detail && !base.includes(p.detail) ? p.detail.slice(0, 140) : '';
  return more ? `${base} (${more})` : base;
}

export const IN_FLIGHT = ['requested', 'fetching', 'checking', 'load_test'];
export const FINISHED = ['active', 'rejected', 'fetch_failed', 'withdrawn', 'superseded', 'invalidated', 'final'];
