/** File: motion.ts
 *  What: Shared motion helpers: easing curves and the spring used when rows change rank.
 *  API data: None.
 */
import { cubicOut } from 'svelte/easing';
import { dur } from './prefs.svelte';

export const EASE = 'cubic-bezier(0.22, 1, 0.36, 1)';
/** Soft spring for rank moves: slight overshoot, settles fast. */
export function spring(t: number): number {
  const c1 = 1.2, c3 = c1 + 1;
  return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2);
}
export { cubicOut, dur };
