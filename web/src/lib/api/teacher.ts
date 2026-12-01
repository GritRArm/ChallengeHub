/** File: teacher.ts
 *  What: Small fetch client for the teacher, data and validator screens. Speaks the real wire format:
 *        errors are `{error: "code", ...params}` and `errText()` turns them into `errors.<code>` with {params}.
 *  API data: any /api path (the screens name the exact endpoints).
 */
import { checkVersion } from '../version';
import { tt } from '../teacherTexts.svelte';

export class TErr extends Error {
  constructor(public code: string, public status: number, public params: Record<string, unknown> = {}) {
    super(code);
  }
}

const plain = (v: unknown): string | number =>
  Array.isArray(v) ? v.map(plain).join(', ') : typeof v === 'number' || typeof v === 'string' ? v : v == null ? '' : typeof v === 'boolean' ? String(v) : '…';

/** Text for any error: server codes show `errors.<code>` filled with the server's params. */
export function errText(e: unknown): string {
  if (e instanceof TErr) {
    const p: Record<string, string | number> = {};
    for (const [k, v] of Object.entries(e.params)) p[k] = plain(v);
    return tt(`errors.${e.code}`, p);
  }
  return tt('errors.server');
}

async function parseErr(res: Response): Promise<TErr> {
  let j: Record<string, unknown> = {};
  try { j = await res.json(); } catch { /* not JSON */ }
  const { error, ...rest } = j;
  const code = typeof error === 'string' ? error : error && typeof error === 'object' ? String((error as { code?: string }).code ?? 'server') : 'server';
  return new TErr(code, res.status, rest);
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (method !== 'GET') headers['X-CHUB'] = '1';
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  let res: Response;
  try {
    res = await fetch(path, { method, headers, credentials: 'same-origin', body: body === undefined ? undefined : JSON.stringify(body) });
  } catch {
    throw new TErr('network', 0);
  }
  checkVersion(res);                                                    // O-45
  if (!res.ok) throw await parseErr(res);
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T);
}

export const tapi = {
  get: <T = any>(p: string) => call<T>('GET', p),
  post: <T = any>(p: string, b: unknown = {}) => call<T>('POST', p, b),
  patch: <T = any>(p: string, b: unknown = {}) => call<T>('PATCH', p, b),
  put: <T = any>(p: string, b: unknown = {}) => call<T>('PUT', p, b),
  del: <T = any>(p: string, b?: unknown) => call<T>('DELETE', p, b),
  async text(p: string): Promise<string> {
    let res: Response;
    try { res = await fetch(p, { credentials: 'same-origin' }); } catch { throw new TErr('network', 0); }
    if (!res.ok) throw await parseErr(res);
    return res.text();
  },
};

/** Raw-body upload (one file per request) with a progress callback, as the API expects (zip, image, model). */
export function rawUpload<T = any>(path: string, file: Blob, onProgress?: (frac: number) => void, signal?: AbortSignal): Promise<T> {
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open('POST', path);
    x.setRequestHeader('X-CHUB', '1');
    x.setRequestHeader('Content-Type', file.type || 'application/octet-stream');
    x.upload.onprogress = (e) => e.lengthComputable && onProgress?.(e.loaded / e.total);
    x.onload = () => {
      let j: any = {};
      try { j = JSON.parse(x.responseText || '{}'); } catch { /* keep empty */ }
      if (x.status >= 200 && x.status < 300) { onProgress?.(1); resolve({ ...j, _status: x.status } as T); }
      else { const { error, ...rest } = j; reject(new TErr(typeof error === 'string' ? error : 'server', x.status, rest)); }
    };
    x.onerror = () => reject(new TErr('network', 0));
    x.onabort = () => reject(new TErr('network', 0));
    signal?.addEventListener('abort', () => x.abort());
    x.send(file);
  });
}

export interface Chal {
  id: number; slug: string; title: string; state: string; mode: 'individual' | 'group'; row_version: number;
  classes: { key: string; name?: string }[]; settings: Record<string, any>;
}
const cache = new Map<string, Promise<Chal>>();
/** The challenge row (id, classes, settings) for a slug; cached, `fresh` re-reads. */
export function challenge(slug: string, fresh = false): Promise<Chal> {
  if (fresh) cache.delete(slug);
  let p = cache.get(slug);
  if (!p) {
    p = tapi.get(`/api/challenges/${slug}`).then((r) => r.challenge as Chal);
    p.catch(() => cache.delete(slug));
    cache.set(slug, p);
  }
  return p;
}

export const blobUrl = (digest: string | null | undefined) => (digest ? `/api/gt/blob/${digest}` : '');
