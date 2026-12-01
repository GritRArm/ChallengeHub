/** File: optimistic.ts
 *  What: Optimistic update for safe toggles and buttons: the screen changes at once, the request runs after, and if it
 *        fails the screen goes back and a toast says why. Use it only where a refusal is rare and harmless to undo.
 *  API data: whatever request the caller passes in.
 */
import { toast } from './toast.svelte';

export async function optimistic<T>(opts: { apply: () => void; undo: () => void; run: () => Promise<T>; error?: string }): Promise<T | undefined> {
  opts.apply();
  try { return await opts.run(); }
  catch (e) {
    opts.undo();
    toast(opts.error ?? (e as Error).message, { kind: 'fault' });
    return undefined;
  }
}
