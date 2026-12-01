/** File: extRoutes.ts
 *  What: extra (teacher / validator) screens plug into the router here. matchExt(path) finds the first entry of
 *        routes.teacher.ts whose path pattern fits the address; ":name" parts become params (props of the page).
 *  API data: none.
 *  Entry shape (routes.teacher.ts):
 *    { path: '/c/:slug/groups', component: () => import('./views/teacher/Groups.svelte'), roles: ['teacher'], nav: 'groups' }
 *    roles = who may open it (empty = every signed-in user); nav = which header tab stays highlighted.
 */
import type { Component } from 'svelte';
import type { Role } from './api/types';
import routes from '../routes.teacher';

export interface ExtRoute {
  path: string;
  component: () => Promise<{ default: Component<any> }>; // eslint-disable-line @typescript-eslint/no-explicit-any
  roles: Role[];
  nav?: string;
}
export interface ExtMatch { route: ExtRoute; params: Record<string, string> }

const patterns = routes.map((route) => {
  const names: string[] = [];
  const re = new RegExp('^' + route.path.replace(/\/+$/, '').replace(/:(\w+)/g, (_, n) => (names.push(n), '([^/]+)')) + '$');
  return { route, re, names };
});

export function matchExt(path: string): ExtMatch | null {
  for (const p of patterns) {
    const m = path.match(p.re);
    if (m) return { route: p.route, params: Object.fromEntries(p.names.map((k, i) => [k, decodeURIComponent(m[i + 1])])) };
  }
  return null;
}
