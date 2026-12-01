/** File: prefetch.ts
 *  What: Makes the next click instant. (1) When the browser is idle after sign-in, the screens this person can open are
 *        downloaded in the background. (2) Pointing at a link or tab (or focusing it, or touching it) starts the screen's
 *        file and its data a moment before the click. Data goes through the client cache, so the screen finds it ready.
 *        Nothing here ever shows anything or throws: a failed prefetch is simply a normal load later.
 *  API data: the same reads the screens make (board, my evals, eval detail, challenge, home), through lib/api/client.
 */
import { parse, type Route } from './router.svelte';
import { session } from './session.svelte';
import { api, isMock } from './api';
import { challengeFull, evalDetailFor, fetchBoard, myEvals } from './api/client';

type Loader = () => Promise<unknown>;
/** Same dynamic imports as App.svelte: the bundler gives each one a single file, so this only warms the browser cache. */
const chunks: Record<string, Loader> = {
  control: () => import('../views/Control.svelte'),
  eval: () => import('../views/EvalDetail.svelte'),
  tv: () => import('../views/Tv.svelte'),
  challenges: () => import('../views/student/Challenges.svelte'),
  newchallenge: () => import('../views/teacher/NewChallenge.svelte'),
  chat: () => import('../views/Chat.svelte'),
  images: () => import('../views/library/Library.svelte'),
  challenge: () => import('../views/student/ChallengePage.svelte'),
  model: () => import('../views/student/Model.svelte'),
  check: () => import('../views/student/PreflightResult.svelte'),
  kit: () => import('../views/student/Kit.svelte'),
  group: () => import('../views/student/GroupPage.svelte'),
  gogs: () => import('../views/Account.svelte'),
};
const done = new Set<string>();
const quiet = (p: Promise<unknown> | undefined) => { p?.catch(() => {}); };

function warmChunk(r: Route) {
  const load = r.ext ? r.ext.route.component : chunks[r.name];
  const key = r.ext ? `ext:${r.ext.route.path}` : r.name;
  if (!load || done.has(key)) return;
  done.add(key);
  quiet(load());
}
function warmData(r: Route) {
  if (isMock || session.me == null) return;
  const slug = r.slug || session.slug;
  if (r.name === 'board' && slug) quiet(fetchBoard(slug, true));
  else if (r.name === 'evals' && slug && session.me.role === 'student') quiet(myEvals(slug));
  else if (r.name === 'eval' && slug) quiet(evalDetailFor(slug, r.n, Number(r.query.get('entrant')) || undefined, r.kind ?? 'live'));
  else if ((r.name === 'control' || r.name === 'challenge' || r.name === 'model') && slug) quiet(challengeFull(slug));
  else if (r.name === 'home' && session.me.role === 'teacher') quiet(api.needsYou());
}
/** Start whatever the route needs. Safe to call many times. */
export function prefetch(r: Route) { warmChunk(r); warmData(r); }

export function prefetchHref(href: string | null) {
  if (!href || /^(https?:|mailto:|#)/.test(href)) return;
  try { prefetch(parse(new URL(href, location.href))); } catch { /* not a route */ }
}

/** Called once from main.ts after the app is mounted. */
export function initPrefetch() {
  const onPoint = (e: Event) => {
    const a = (e.target as HTMLElement | null)?.closest?.('a[href]') as HTMLAnchorElement | null;
    if (a) prefetchHref(a.getAttribute('href'));
  };
  document.addEventListener('pointerover', onPoint, { passive: true });
  document.addEventListener('focusin', onPoint, { passive: true });
  document.addEventListener('touchstart', onPoint, { passive: true });

  // idle: every screen this role can open, one at a time so the first screen is never slowed down
  const names = () => {
    const role = session.me?.role;
    const all = ['eval', 'challenges', 'chat', 'model', 'kit', 'gogs'];
    return role === 'teacher' ? ['control', 'eval', 'chat', 'images', 'newchallenge', 'challenges'] : role ? all : [];
  };
  const idle = (cb: () => void) => ('requestIdleCallback' in window ? requestIdleCallback(cb, { timeout: 4000 }) : setTimeout(cb, 1500));
  const start = () => {
    // wait for a signed-in person: on the sign-in page there is nothing to warm yet, and the role decides the list
    if (!session.ready || !session.me) return void setTimeout(start, session.ready ? 1000 : 400);
    const q = names().filter((n) => chunks[n]);
    const next = () => {
      const n = q.shift();
      if (!n) return;
      if (!done.has(n)) { done.add(n); quiet(chunks[n]()); }
      idle(next);
    };
    idle(next);
    const slug = session.slug;
    if (slug && !isMock && session.me) { quiet(fetchBoard(slug)); if (session.me.role === 'student') quiet(myEvals(slug)); }
  };
  setTimeout(start, 600);
}
