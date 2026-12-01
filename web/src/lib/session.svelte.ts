/** File: session.svelte.ts
 *  What: Who is signed in, which challenges exist, which one is selected, chat panel width and open state.
 *  API data: api.me(), api.challenges(), api.notifications().
 */
import { api } from './api';
import type { ChallengeLite, Me, Notif, Role } from './api/types';
import { router } from './router.svelte';

export const session = $state<{ me: Me | null; challenges: ChallengeLite[]; notifs: Notif[]; ready: boolean; slug: string }>({
  me: null, challenges: [], notifs: [], ready: false, slug: '',
});
export const ui = $state({ phone: false, chatOpen: false, chatSheet: false, chatW: 380, moreOpen: false, chatUnread: 0 });

function lsGet(k: string): string | null { try { return localStorage.getItem(k); } catch { return null; } }
function lsSet(k: string, v: string) { try { localStorage.setItem(k, v); } catch { /* optional */ } }

export async function bootSession() {
  const [me, challenges, notifs] = await Promise.all([api.me(), api.challenges(), api.notifications()]);
  session.me = me; session.challenges = challenges; session.notifs = notifs;
  session.slug = router.route.slug || lsGet('chub.slug') || challenges[0]?.slug || '';
  const mq = matchMedia('(max-width: 720px)');
  ui.phone = mq.matches;
  mq.addEventListener('change', (e) => { ui.phone = e.matches; });
  const w = Number(lsGet('chub.chatW')); if (w >= 320 && w <= 720) ui.chatW = w;
  const open = lsGet('chub.chatOpen');
  ui.chatOpen = open == null ? innerWidth >= 1440 : open === '1';
  session.ready = true;
}
export function setChatW(w: number) { ui.chatW = Math.max(320, Math.min(720, Math.round(w))); lsSet('chub.chatW', String(ui.chatW)); }
export function setChatOpen(o: boolean) { ui.chatOpen = o; lsSet('chub.chatOpen', o ? '1' : '0'); }
export function setSlug(s: string) { session.slug = s; lsSet('chub.slug', s); }
export const isStaff = (r?: Role) => r === 'teacher' || r === 'validator';
export function slugNow(): string { return router.route.slug || session.slug; }
