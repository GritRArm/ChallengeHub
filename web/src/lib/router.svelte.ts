/** Client-side router on the history API. Routes are plain paths so the server can map them all to index.html. */
import { matchExt, type ExtMatch } from './extRoutes';

export type RouteName =
  | 'home' | 'board' | 'evals' | 'eval' | 'control' | 'data' | 'groups' | 'admin' | 'tv' | 'appearance' | 'notfound'
  | 'setup' | 'signin' | 'signup' | 'pending' | 'password' | 'gogs' | 'challenges' | 'challenge' | 'model' | 'check' | 'kit' | 'group'
  | 'newchallenge' | 'chat' | 'images';

export interface Route {
  name: RouteName;
  slug: string;
  n: number;
  /** Eval pages only: 'final' for /c/<slug>/evals/final/<n>, otherwise live. */
  kind?: 'live' | 'final';
  /** Set when an extra (teacher / validator) route matched: App hands it to ExtHost. */
  ext?: ExtMatch;
  path: string;
  query: URLSearchParams;
}

export function parse(url: URL): Route {
  const path = url.pathname.replace(/\/+$/, '') || '/';
  const query = url.searchParams;
  const base = { slug: '', n: 0, path, query };
  let m: RegExpMatchArray | null;
  const ext = matchExt(path);
  if (ext) return { ...base, name: (ext.route.nav ?? 'data') as RouteName, slug: ext.params.slug ?? '', ext };
  if (path === '/' || path === '/home') return { ...base, name: 'home' };
  if (path === '/settings/appearance') return { ...base, name: 'appearance' };
  const simple: Record<string, RouteName> = { '/setup': 'setup', '/signin': 'signin', '/signup': 'signup', '/pending': 'pending',
    '/settings/password': 'password', '/settings/gogs': 'gogs', '/challenges': 'challenges',
    '/challenges/new': 'newchallenge', '/chat': 'chat', '/images': 'images' };
  if (simple[path]) return { ...base, name: simple[path] };
  if ((m = path.match(/^\/tv\/([\w-]+)$/))) return { ...base, name: 'tv', slug: m[1] };
  if ((m = path.match(/^\/c\/([\w-]+)\/evals\/(\d+)$/))) return { ...base, name: 'eval', slug: m[1], n: +m[2], kind: 'live' };
  if ((m = path.match(/^\/c\/([\w-]+)\/evals\/final\/(\d+)$/))) return { ...base, name: 'eval', slug: m[1], n: +m[2], kind: 'final' };
  if ((m = path.match(/^\/c\/([\w-]+)$/))) return { ...base, name: 'challenge', slug: m[1] };
  if ((m = path.match(/^\/c\/([\w-]+)\/model\/check$/))) return { ...base, name: 'check', slug: m[1] };
  if ((m = path.match(/^\/c\/([\w-]+)\/(board|evals|control|data|groups|admin|model|kit|group)$/)))
    return { ...base, name: m[2] as RouteName, slug: m[1] };
  return { ...base, name: 'notfound' };
}

export const router = $state<{ route: Route }>({ route: parse(new URL(location.href)) });

let navHook: ((go: () => void) => void) | null = null;
/** The shell registers a wrapper so route changes can use View Transitions when motion allows. */
export function setNavHook(h: (go: () => void) => void) {
  navHook = h;
}

export function navigate(to: string, opts: { replace?: boolean } = {}) {
  const url = new URL(to, location.href);
  const go = () => {
    if (opts.replace) history.replaceState(null, '', url);
    else history.pushState(null, '', url);
    router.route = parse(url);
    window.scrollTo(0, 0);
  };
  // redirects (replace) never animate: they are corrections, not page changes
  navHook && !opts.replace ? navHook(go) : go();
}

addEventListener('popstate', () => {
  const go = () => (router.route = parse(new URL(location.href)));
  navHook ? navHook(go) : go();
});

/** Svelte action for <a href>: intercept plain left-clicks and keep modified clicks native. */
export function link(node: HTMLAnchorElement) {
  const onClick = (e: MouseEvent) => {
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    const href = node.getAttribute('href');
    if (!href || /^(https?:|mailto:|#)/.test(href) || node.target === '_blank') return;
    e.preventDefault();
    navigate(href);
  };
  node.addEventListener('click', onClick);
  return { destroy: () => node.removeEventListener('click', onClick) };
}

export function setQuery(key: string, value: string | null) {
  const url = new URL(location.href);
  if (value == null) url.searchParams.delete(key);
  else url.searchParams.set(key, value);
  history.replaceState(null, '', url);
  router.route = parse(url);
}
