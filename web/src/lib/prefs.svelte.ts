/** Personal options: theme, accent, density, text size, motion. Production stores them via the API (they follow the
 *  user to any lab PC); localStorage is the pre-paint cache the boot script reads. */
import { api } from './api';
import { themeId } from './api/client';
import type { Prefs, ThemeMeta } from './api/types';

export const DEFAULT_PREFS: Prefs = { theme: 'midnight', accent: '', density: 'comfortable', size: 'm', motion: 'full' };

function readCache(): Partial<Prefs> {
  try {
    return JSON.parse(localStorage.getItem('chub.prefs') || '{}') || {};
  } catch {
    return {};
  }
}

const root = document.documentElement;
const initial: Prefs = {
  ...DEFAULT_PREFS,
  ...readCache(),
  theme: root.getAttribute('data-theme') || 'midnight',
  motion: (root.getAttribute('data-motion') as Prefs['motion']) || 'full',
};
export const prefs = $state<Prefs>(initial);
export const themes = $state<{ list: ThemeMeta[]; loaded: boolean }>({ list: [], loaded: false });

const loadedCss = new Set<string>([root.getAttribute('data-theme') || 'midnight']);

/* O-52: a theme only counts if static/themes/index.json lists it AND its theme.css loads; anything else
   (a deleted folder, a typo, an old name saved on the account) falls back to the site default, then midnight. */
const badCss = new Set<string>();
const bootBad = () => (window as unknown as { CHUB_BAD_THEME?: string }).CHUB_BAD_THEME;
let idsP: Promise<string[]> | null = null;
function themeIds(): Promise<string[]> {
  return (idsP ??= fetch('/static/themes/index.json').then((r) => r.json())
    .then((j) => (Array.isArray(j?.themes) ? (j.themes as string[]) : [])).catch(() => []));
}

function cssLink(id: string): Promise<boolean> {
  if (badCss.has(id) || bootBad() === id) return Promise.resolve(false);
  if (loadedCss.has(id)) return Promise.resolve(true);
  return new Promise((res) => {
    const l = document.createElement('link');
    l.rel = 'stylesheet';
    l.setAttribute('data-theme-css', id);
    l.href = `/static/themes/${id}/theme.css`;
    l.onload = () => res(true);
    l.onerror = () => { badCss.add(id); loadedCss.delete(id); l.remove(); res(false); };
    document.head.appendChild(l);
    loadedCss.add(id);
  });
}

/** The theme to use: `want` if it really exists, else the site default, else midnight. */
async function usableTheme(want: string, fallback: string): Promise<string> {
  const ids = await themeIds();
  for (const id of [want, fallback, 'midnight']) {
    if (!id || (ids.length && !ids.includes(id))) continue;
    if (await cssLink(id)) return id;
  }
  return 'midnight';
}

export async function loadThemes(): Promise<void> {
  if (themes.loaded) return;
  const ids = await themeIds();
  // one broken theme folder must not empty the gallery: keep the ones that load
  const metas = (await Promise.allSettled(ids.map(async (id) => {
    const r = await fetch(`/static/themes/${id}/theme.json`);
    if (!r.ok) throw new Error(id);
    return (await r.json()) as ThemeMeta;
  }))).flatMap((x) => (x.status === 'fulfilled' ? [x.value] : []));
  const ok = await Promise.all(metas.map((m) => cssLink(m.id)));
  themes.list = metas.filter((_, i) => ok[i]);
  themes.loaded = true;
}

export function applyAttrs() {
  const r = document.documentElement;
  const m = themes.list.find((x) => x.id === prefs.theme);
  const accent = prefs.accent && (!m || m.accents.some((a) => a.id === prefs.accent)) ? prefs.accent : '';
  r.setAttribute('data-theme', prefs.theme);
  if (accent && (!m || accent !== m.default_accent)) r.setAttribute('data-accent', accent);
  else r.removeAttribute('data-accent');
  r.setAttribute('data-density', prefs.density);
  r.setAttribute('data-size', prefs.size);
  r.setAttribute('data-motion', prefs.motion);
}

export async function setPref<K extends keyof Prefs>(key: K, value: Prefs[K]) {
  if (key === 'theme') {
    if (!(await cssLink(value as string))) return;                       // a broken theme is never applied
    prefs.accent = '';
  }
  prefs[key] = value;
  applyAttrs();
  persist();
}

function persist() {
  try {
    localStorage.setItem('chub.prefs', JSON.stringify({ ...prefs }));
  } catch {
    /* private mode: options just do not persist */
  }
  void api.savePrefs({ ...prefs }).catch(() => {});
}

/** After sign-in: the account's saved options win over the browser cache (they follow the user to any lab PC). */
export async function applyServerPrefs(p: Record<string, unknown>, defaultTheme: string): Promise<void> {
  const str = (v: unknown, d = '') => (typeof v === 'string' ? v : d);
  const want = str(p.theme) ? themeId(str(p.theme)) : prefs.theme || defaultTheme;
  const theme = await usableTheme(want, defaultTheme);
  prefs.theme = theme;
  prefs.accent = str(p.accent);
  prefs.density = (str(p.density, prefs.density) as Prefs['density']);
  prefs.size = (str(p.text_size, prefs.size) as Prefs['size']);
  prefs.motion = (str(p.motion, prefs.motion) as Prefs['motion']);
  applyAttrs();
  try { localStorage.setItem('chub.prefs', JSON.stringify({ ...prefs })); } catch { /* optional */ }
}

/** Pause CSS background animation while the tab is hidden; the app.css rule reads data-hidden. */
document.addEventListener('visibilitychange', () => {
  document.documentElement.toggleAttribute('data-hidden', document.hidden);
});

export function motionOn(): boolean {
  return prefs.motion === 'full';
}
export function motionAny(): boolean {
  return prefs.motion !== 'off';
}
/** Duration helper: scales the design tokens by the user's motion level. */
export function dur(ms: number): number {
  return prefs.motion === 'off' ? 0 : prefs.motion === 'reduced' ? Math.min(ms, 120) : ms;
}
