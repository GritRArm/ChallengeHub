/** Tiny i18n: all user-facing strings come from /static/texts/<lang>.json (editable without a rebuild, O-51). */
let table: Record<string, string> = {};
let version = $state(0);

async function fetchTable(lang: string): Promise<Record<string, string>> {
  try {
    const r = await fetch(`/static/texts/${lang}.json`, { cache: 'no-cache' });
    if (r.ok) return await r.json();
  } catch {
    /* fall back to the next source */
  }
  return {};
}

/** Order of loading (later files win, earlier ones fill the gaps):
 *    en.json, en.teacher.json, <lang>.json, <lang>.teacher.json
 *  <lang> is ?lang=xx, then the saved choice (localStorage chub.lang / the user's locale preference), then "en".
 *  The ".teacher" files belong to the teacher screens and may be missing: that is fine.
 *  English is always loaded first, so a key missing in another language shows English instead of a raw key. */
export async function loadTexts(lang?: string): Promise<void> {
  const want = lang || (window as unknown as { CHUB_LANG?: string }).CHUB_LANG || 'en';
  const files = want === 'en' ? ['en', 'en.teacher'] : ['en', 'en.teacher', want, `${want}.teacher`];
  const parts = await Promise.all(files.map(fetchTable));
  table = Object.assign({}, ...parts);
  document.documentElement.lang = want;
  version++;
}

/** "board.not_ranked" -> "Not ranked": a missing key is readable, never a crash. */
export function humanize(key: string): string {
  const last = key.split('.').pop() || key;
  const s = last.replace(/[_-]+/g, ' ').trim();
  return s.charAt(0).toUpperCase() + s.slice(1);
}

export function t(key: string, params?: Record<string, string | number>): string {
  void version; // re-run reactive callers after texts load
  let s = table[key] ?? humanize(key);
  if (params) s = s.replace(/\{(\w+)\}/g, (_, k) => (k in params ? String(params[k]) : `{${k}}`));
  return s;
}

export function hasText(key: string): boolean {
  return key in table;
}
