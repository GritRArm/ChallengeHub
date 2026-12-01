/** Client-side router on the history API. Routes are plain paths so the server can map them all to index.html. */
export type RouteName =
  | 'home' | 'board' | 'evals' | 'eval' | 'control' | 'data' | 'groups' | 'admin' | 'tv' | 'appearance' | 'notfound';

export interface Route {
  name: RouteName;
  slug: string;
  n: number;
  path: string;
  query: URLSearchParams;
}

export function parse(url: URL): Route {
  const path = url.pathname.replace(/\/+$/, '') || '/';
  const query = url.searchParams;
  const base = { slug: '', n: 0, path, query };
  let m: RegExpMatchArray | null;
  if (path === '/' || path === '/home') return { ...base, name: 'home' };
  if (path === '/settings/appearance') return { ...base, name: 'appearance' };
  if ((m = path.match(/^\/tv\/([\w-]+)$/))) return { ...base, name: 'tv', slug: m[1] };
  if ((m = path.match(/^\/c\/([\w-]+)\/evals\/(\d+)$/))) return { ...base, name: 'eval', slug: m[1], n: +m[2] };
  if ((m = path.match(/^\/c\/([\w-]+)\/(board|evals|control|data|groups|admin)$/)))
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
  navHook ? navHook(go) : go();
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
