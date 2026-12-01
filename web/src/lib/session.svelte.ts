/** File: session.svelte.ts
 *  What: who is signed in (and in which phase: setup, sign-in, waiting for approval, must change password, normal),
 *        which challenges exist and which one is selected, notifications, chat panel width and open state.
 *  API data: GET /api/state (bootstrap), GET /api/challenges, GET /api/notifications; prefs through PATCH /api/me.
 */
import { api, isMock } from './api';
import { real, setAuthHook, themeId } from './api/client';
import type { AppState, ChallengeLite, Me, Notif, Role } from './api/types';
import { startPolling, stopPolling } from './poll.svelte';
import { navigate, router } from './router.svelte';
import { loadTexts } from './i18n.svelte';
import { applyServerPrefs } from './prefs.svelte';

export type Phase = 'boot' | 'setup' | 'signin' | 'pending' | 'password' | 'app';

export const session = $state<{ app: AppState | null; me: Me | null; challenges: ChallengeLite[]; notifs: Notif[]; ready: boolean; slug: string }>({
  app: null, me: null, challenges: [], notifs: [], ready: false, slug: '',
});
export const ui = $state({ phone: false, chatOpen: false, chatSheet: false, chatW: 380, moreOpen: false, chatUnread: 0 });

function lsGet(k: string): string | null { try { return localStorage.getItem(k); } catch { return null; } }
function lsSet(k: string, v: string) { try { localStorage.setItem(k, v); } catch { /* optional */ } }

export function phase(): Phase {
  const a = session.app;
  if (!a) return 'boot';
  const u = a.user;
  if (!u) return a.setup_needed ? 'setup' : 'signin';
  if (a.limited || u.status === 'pending' || u.status === 'rejected') return 'pending';
  if (u.must_change) return 'password';
  return 'app';
}

const PUBLIC_ROUTES = new Set(['signin', 'signup', 'setup']);

/** Keep the address bar in step with the phase: signed-out users see /signin, limited users /pending, and so on. */
export function gate() {
  const p = phase();
  const name = router.route.name;
  if (p === 'boot' || name === 'tv') return;
  const next = location.pathname + location.search;
  if (p === 'setup' && name !== 'setup') navigate('/setup', { replace: true });
  else if (p === 'signin' && !PUBLIC_ROUTES.has(name)) navigate(`/signin?next=${encodeURIComponent(next)}`, { replace: true });
  else if (p === 'pending' && name !== 'pending' && name !== 'gogs') navigate('/pending', { replace: true });
  else if (p === 'password' && name !== 'password') navigate('/settings/password', { replace: true });
  else if (p === 'app' && (PUBLIC_ROUTES.has(name) || name === 'pending')) navigate(safeNext() || '/', { replace: true });
}

function safeNext(): string {
  const n = router.route.query.get('next') || '';
  return n.startsWith('/') && !n.startsWith('//') ? n : '';
}

/** Load /api/state and, when signed in, everything the shell needs. Called at start and after sign-in / sign-up. */
export async function refreshState(): Promise<void> {
  const app = await api.state();
  const signedIn = !!app.user && !app.limited && app.user.status === 'active' && !app.user.must_change;
  if (signedIn && app.user) {
    // load everything first, so no screen is drawn without its challenge list
    const [challenges, notifs] = await Promise.all([api.challenges(), api.notifications().catch(() => [])]);
    session.app = app;
    session.me = app.user;
    session.notifs = notifs;
    session.challenges = challenges;
    const wanted = router.route.slug || lsGet('chub.slug') || '';
    session.slug = challenges.some((c) => c.slug === wanted) ? wanted : (challenges.find((c) => c.state === 'open') ?? challenges[0])?.slug ?? '';
    const sp = app.user.prefs ?? {};
    applyServerPrefs(sp, themeId(app.default_theme));
    applyChatPrefs({ chatWidth: sp.chat_width as number | undefined, chatOpen: sp.chat_open as boolean | undefined });
    const lang = (app.user.prefs?.locale as string) || '';
    if (lang && lang !== document.documentElement.lang) await loadTexts(lang);
    if (!isMock) startPolling();
  } else {
    session.app = app;
    session.me = app.user;
    stopPolling();
  }
}

export async function bootSession() {
  const mq = matchMedia('(max-width: 720px)');
  ui.phone = mq.matches;
  mq.addEventListener('change', (e) => { ui.phone = e.matches; });
  setAuthHook((e) => {
    if (e.code === 'signed_out') { session.app && (session.app = { ...session.app, user: null }); session.me = null; stopPolling(); gate(); }
    else void refreshState().then(gate);
  });
  // browser-local defaults first; the account's saved choice (prefs.chat_width / chat_open) overrides them after sign-in
  const w = Number(lsGet('chub.chatW')); if (w >= 320 && w <= 720) ui.chatW = w;
  const open = lsGet('chub.chatOpen');
  ui.chatOpen = open == null ? innerWidth >= 1440 : open === '1';
  try { await refreshState(); } catch { session.app = { server_now: '', setup_needed: false, signup_open: false, site_name: '', timezone: '', default_theme: 'midnight', hidden_themes: [], user: null, limited: false, classes: [] }; }
  session.ready = true;
  gate();
}

export async function signOut() {
  try { await real.logout(); } catch { /* already signed out */ }
  stopPolling();
  session.me = null; session.challenges = []; session.notifs = [];
  await refreshState();
  navigate('/signin', { replace: true });
}

/** Remembered in the browser right away, and saved to the account (prefs.chat_width / chat_open) so it follows the user. */
export function setChatW(w: number, save = false) {
  ui.chatW = Math.max(320, Math.min(720, Math.round(w)));
  lsSet('chub.chatW', String(ui.chatW));
  if (save) void api.savePrefs({ chatWidth: ui.chatW }).catch(() => {});
}
export function setChatOpen(o: boolean) {
  ui.chatOpen = o;
  lsSet('chub.chatOpen', o ? '1' : '0');
  void api.savePrefs({ chatOpen: o }).catch(() => {});
}
export function applyChatPrefs(p: { chatWidth?: number; chatOpen?: boolean }) {
  if (typeof p.chatWidth === 'number' && p.chatWidth >= 320 && p.chatWidth <= 720) { ui.chatW = p.chatWidth; lsSet('chub.chatW', String(p.chatWidth)); }
  if (typeof p.chatOpen === 'boolean') { ui.chatOpen = p.chatOpen; lsSet('chub.chatOpen', p.chatOpen ? '1' : '0'); }
}
export function setSlug(s: string) { session.slug = s; lsSet('chub.slug', s); }
export const isStaff = (r?: Role) => r === 'teacher' || r === 'validator';
export function slugNow(): string { return router.route.slug || session.slug; }
