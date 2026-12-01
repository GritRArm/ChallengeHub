/** File: clock.svelte.ts
 *  What: One shared 1-second clock for countdowns.
 *  API data: None.
 */
/** One shared 1 Hz clock: countdowns and "updated x ago" read it; it idles while the tab is hidden. */
export const clock = $state({ now: Date.now() });
let started = false;
export function startClock() {
  if (started) return;
  started = true;
  setInterval(() => { if (!document.hidden) clock.now = Date.now(); }, 1000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) clock.now = Date.now(); });
}
