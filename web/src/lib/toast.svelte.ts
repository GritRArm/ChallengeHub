/** File: toast.svelte.ts
 *  What: Toast messages (optionally with Undo) shown at the bottom of the screen.
 *  API data: None.
 */
export interface Toast { id: number; text: string; undo?: () => void; kind?: 'ok' | 'info' | 'fault' }
export const toasts = $state<{ list: Toast[] }>({ list: [] });
let n = 0;
export function toast(text: string, opts: { undo?: () => void; ms?: number; kind?: Toast['kind'] } = {}) {
  const id = ++n;
  toasts.list.push({ id, text, undo: opts.undo, kind: opts.kind });
  setTimeout(() => dismiss(id), opts.ms ?? (opts.undo ? 10_000 : 3500));
}
export function dismiss(id: number) {
  const i = toasts.list.findIndex((t) => t.id === id);
  if (i >= 0) toasts.list.splice(i, 1);
}
