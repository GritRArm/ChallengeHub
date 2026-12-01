/** Tiny i18n: all user-facing strings come from /static/texts/<lang>.json (editable without a rebuild, O-51). */
let table: Record<string, string> = {};
let version = $state(0);
/** O-51: text files that exist but could not be read (bad JSON) — App shows a banner naming them. */
export const textsProblem = $state<{ files: string[] }>({ files: [] });

/** {ok:false} = the file exists but is not valid JSON (or en.json is missing): that needs a banner. */
async function fetchTable(lang: string): Promise<{ t: Record<string, string>; ok: boolean }> {
  let r: Response;
  try {
    r = await fetch(`/static/texts/${lang}.json`, { cache: 'no-cache' });
  } catch {
    return { t: {}, ok: true };                                   // offline for a moment: nothing to report
  }
  if (!r.ok) return { t: {}, ok: lang !== 'en' };                 // optional files may be missing; en.json may not
  try {
    const j = await r.json();
    return j && typeof j === 'object' && !Array.isArray(j) ? { t: j, ok: true } : { t: {}, ok: false };
  } catch {
    return { t: {}, ok: false };
  }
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
  const bad = files.filter((_, i) => !parts[i].ok);
  // en.json unreadable: use the copy built into the app (the texts as shipped), loaded only in this case
  const builtin = !parts[0].ok ? ((await import('../../../static/texts/en.json')).default as Record<string, string>) : {};
  table = Object.assign({}, builtin, ...parts.map((x) => x.t));
  textsProblem.files = bad.map((f) => `static/texts/${f}.json`);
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
