/** File: teacherTexts.svelte.ts
 *  What: Texts of the teacher, data and validator screens live in static/texts/en.teacher.json (editable without a
 *        rebuild, same rules as en.json). tt() looks there first, then in the main table, then makes a readable key.
 *  API data: GET /static/texts/<lang>.teacher.json
 */
import { t } from './i18n.svelte';

let table: Record<string, string> = {};
let version = $state(0);
let loading: Promise<void> | null = null;

async function one(lang: string): Promise<Record<string, string>> {
  try {
    const r = await fetch(`/static/texts/${lang}.teacher.json`, { cache: 'no-cache' });
    if (r.ok) return await r.json();
  } catch { /* English still works */ }
  return {};
}

/** Load once (English first, then the chosen language on top). Awaited by the route loader before a screen mounts. */
export function loadTeacherTexts(): Promise<void> {
  loading ??= (async () => {
    const want = (window as unknown as { CHUB_LANG?: string }).CHUB_LANG || 'en';
    const en = await one('en');
    table = want === 'en' ? en : { ...en, ...(await one(want)) };
    version++;
  })();
  return loading;
}

export function tt(key: string, params?: Record<string, string | number>): string {
  void version;
  const raw = table[key];
  if (raw === undefined) return t(key, params);
  return params ? raw.replace(/\{(\w+)\}/g, (_, k) => (k in params ? String(params[k]) : `{${k}}`)) : raw;
}

export const hasTT = (key: string) => key in table;

/** "1,5 MB" style size in plain words. */
export function bytes(n: number | null | undefined): string {
  if (n == null) return '–';
  if (n < 1024) return `${n} B`;
  if (n < 1048576) return `${(n / 1024).toFixed(0)} KB`;
  if (n < 1073741824) return `${(n / 1048576).toFixed(1)} MB`;
  return `${(n / 1073741824).toFixed(1)} GB`;
}
