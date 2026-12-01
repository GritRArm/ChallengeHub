/** Real fetch client. Sends X-CHUB: 1 on every non-GET (CSRF guard); JSON errors map to errors.<code> texts. */
import { t } from '../i18n.svelte';
import type { Api, Board } from './types';

export class ApiError extends Error {
  constructor(public code: string, public status: number) {
    super(t(`errors.${code}`));
  }
}

async function call<T>(method: string, path: string, body?: unknown, extra: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (method !== 'GET') headers['X-CHUB'] = '1';
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  let res: Response;
  try {
    res = await fetch(path, { method, headers: { ...headers, ...(extra.headers as object) }, body: body === undefined ? undefined : JSON.stringify(body), credentials: 'same-origin', ...extra });
  } catch {
    throw new ApiError('network', 0);
  }
  if (res.status === 304) return undefined as T;
  if (!res.ok) {
    let code = 'server';
    try {
      const j = await res.json();
      code = j?.error?.code || j?.code || code;
    } catch {
      /* not JSON */
    }
    throw new ApiError(code, res.status);
  }
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T);
}
const get = <T>(p: string) => call<T>('GET', p);
const post = <T>(p: string, b?: unknown) => call<T>('POST', p, b ?? {});

export const client: Api = {
  mock: false,
  me: () => get('/api/me'),
  challenges: () => get('/api/challenges'),
  board: (s) => get(`/api/challenges/${s}/board`),
  onBoard(slug, cb) {
    // One delta poll with ETag; paused while the tab is hidden.
    let etag = '';
    let stop = false;
    let timer: number | undefined;
    const tick = async () => {
      if (stop) return;
      if (!document.hidden) {
        try {
          const res = await fetch(`/api/challenges/${slug}/board`, { headers: etag ? { 'If-None-Match': etag } : {} });
          if (res.status === 200) {
            etag = res.headers.get('ETag') || '';
            cb((await res.json()) as Board);
          }
        } catch {
          /* next tick retries */
        }
      }
      timer = window.setTimeout(tick, 10_000);
    };
    timer = window.setTimeout(tick, 10_000);
    return () => {
      stop = true;
      clearTimeout(timer);
    };
  },
  myEvals: (s) => get(`/api/challenges/${s}/my-evals`),
  commits: (s) => get(`/api/challenges/${s}/commits`),
  evalDetail: (s, n) => get(`/api/challenges/${s}/evals/${n}`),
  control: (s) => get(`/api/challenges/${s}/control`),
  saveControl: (s, patch) => post(`/api/challenges/${s}/control`, patch),
  controlAction: (s, a) => post(`/api/challenges/${s}/actions/${a}`),
  channels: () => get('/api/channels'),
  messages: (c) => get(`/api/channels/${c}/messages`),
  send: (c, text, replyTo) => post(`/api/channels/${c}/messages`, { text, reply_to: replyTo ?? null }),
  react: (id, r) => post(`/api/messages/${id}/react`, { reaction: r }),
  markRead: (c) => post(`/api/channels/${c}/read`),
  notifications: () => get('/api/notifications'),
  needsYou: () => get('/api/needs-you'),
  resolveNeeds: (id, a) => post(`/api/needs-you/${id}`, { action: a }),
  savePrefs: (p) => call('PUT', '/api/me/prefs', p),
  people: () => get('/api/people'),
};
