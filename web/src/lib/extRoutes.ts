/** File: extRoutes.ts
 *  What: Route table for screens that live in their own files (teacher, data, validator). Each entry is
 *        `{path, component, roles}`; `:name` parts become params. The router asks `matchExt(path)` before its own table.
 *  API data: None.
 */
import type { Component } from 'svelte';
import type { Role } from './api/types';
import teacherRoutes from '../routes.teacher';

export interface ExtRoute {
  path: string;
  component: () => Promise<{ default: Component<any> }>;
  roles: Role[];
  /** Which header tab stays lit while this screen is open. */
  nav?: 'data' | 'groups' | 'admin';
}
export interface ExtMatch { route: ExtRoute; params: Record<string, string> }

const compiled = [...teacherRoutes].map((route) => {
  const names: string[] = [];
  const re = new RegExp('^' + route.path.replace(/:(\w+)/g, (_, n) => { names.push(n); return '([^/]+)'; }) + '$');
  return { route, re, names };
});

export function matchExt(path: string): ExtMatch | null {
  for (const c of compiled) {
    const m = path.match(c.re);
    if (m) return { route: c.route, params: Object.fromEntries(c.names.map((n, i) => [n, decodeURIComponent(m[i + 1])])) };
  }
  return null;
}
