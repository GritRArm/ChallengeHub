/** File: scrollsync.ts
 *  What: Every strip on the board (the eval-number header and each row of cards) scrolls together; the page itself never
 *        scrolls sideways. One animator moves them all, so the mouse wheel, Shift+wheel, drag, the arrow keys and the
 *        Oldest/Newest buttons feel the same and never fight each other.
 *        - wheel: vertical wheel over a strip scrolls sideways, smoothly. When the strip is already at that end, the page scrolls.
 *        - drag: mouse and pen drag the strip (touch uses its own native swipe). Under 6 px of movement it is a click, so a
 *          card still opens its eval; after a real drag the click that follows is swallowed.
 *  API data: None.
 */
export interface SyncGroup { nodes: Set<HTMLElement>; left: number; target: number; raf: number }
export const newGroup = (): SyncGroup => ({ nodes: new Set(), left: 0, target: 0, raf: 0 });

const DRAG_PX = 6;
const maxLeft = (g: SyncGroup) => { let m = 0; for (const n of g.nodes) m = Math.max(m, n.scrollWidth - n.clientWidth); return Math.max(0, m); };
const clamp = (g: SyncGroup, x: number) => Math.min(maxLeft(g), Math.max(0, x));
const instant = () => document.documentElement.dataset.motion === 'off' || matchMedia('(prefers-reduced-motion: reduce)').matches;

function apply(g: SyncGroup, x: number) {
  g.left = x;
  for (const n of g.nodes) if (Math.abs(n.scrollLeft - x) > 0.4) n.scrollLeft = x;
}
function stop(g: SyncGroup) { if (g.raf) cancelAnimationFrame(g.raf); g.raf = 0; }
function step(g: SyncGroup) {
  g.raf = 0;
  const d = g.target - g.left;
  if (Math.abs(d) < 0.6) { apply(g, g.target); return; }
  apply(g, g.left + d * 0.24);
  g.raf = requestAnimationFrame(() => step(g));
}
/** Glide to x (or jump when motion is off). */
export function scrollTo(g: SyncGroup, x: number, smooth = true) {
  g.target = clamp(g, x);
  stop(g);
  if (!smooth || instant()) apply(g, g.target);
  else g.raf = requestAnimationFrame(() => step(g));
}
export function scrollBy(g: SyncGroup, dx: number) { scrollTo(g, (g.raf ? g.target : g.left) + dx); }
/** Page-sized step to the older (1) or newer (-1) evals. */
export function scrollAll(g: SyncGroup, dir: -1 | 1) {
  const first = [...g.nodes][0];
  if (first) scrollBy(g, dir * first.clientWidth * 0.8);
}
export const scrollToEdge = (g: SyncGroup, edge: 'start' | 'end') => scrollTo(g, edge === 'start' ? 0 : maxLeft(g));
/** True when a sideways move in this direction is still possible (the buttons grey out at the ends). */
export const canScroll = (g: SyncGroup, dir: -1 | 1) => (dir < 0 ? g.left > 1 : g.left < maxLeft(g) - 1);

export function syncScroll(node: HTMLElement, g: SyncGroup) {
  g.nodes.add(node);
  // Only touch scrollLeft when the strips are already scrolled: reading or writing it forces a layout, and doing that for
  // every new row made the first draw of the board slow.
  if (g.left > 0) {
    node.scrollLeft = g.left;
    requestAnimationFrame(() => { if (g.nodes.has(node)) node.scrollLeft = g.left; });   // the cards may not be laid out yet
  }

  // native scroll (touch swipe, scrollbar, scrollLeft set by code): adopt it, unless it is our own move
  const onScroll = () => {
    if (Math.abs(node.scrollLeft - g.left) < 1.5) return;
    stop(g);
    g.target = node.scrollLeft;
    apply(g, node.scrollLeft);
  };

  const onWheel = (e: WheelEvent) => {
    if (e.ctrlKey || e.defaultPrevented) return;
    if (!e.shiftKey && Math.abs(e.deltaX) > Math.abs(e.deltaY)) return;          // a trackpad's own sideways swipe: native
    let d = e.shiftKey ? e.deltaY || e.deltaX : e.deltaY;
    if (!d) return;
    if (e.deltaMode === 1) d *= 16; else if (e.deltaMode === 2) d *= node.clientWidth;
    const base = g.raf ? g.target : g.left;
    if (d > 0 ? base >= maxLeft(g) - 0.5 : base <= 0.5) return;                 // at that end: let the page scroll
    e.preventDefault();
    scrollTo(g, base + d * 1.15);
  };

  let down: { x: number; left: number; id: number; moved: boolean; t: number; v: number; lx: number } | null = null;
  let swallow = false;
  const onDown = (e: PointerEvent) => {
    swallow = false;
    if (e.pointerType === 'touch' || e.button !== 0) return;
    down = { x: e.clientX, left: g.left, id: e.pointerId, moved: false, t: e.timeStamp, v: 0, lx: e.clientX };
  };
  const onMove = (e: PointerEvent) => {
    if (!down || e.pointerId !== down.id) return;
    const dx = e.clientX - down.x;
    if (!down.moved) {
      if (Math.abs(dx) < DRAG_PX) return;
      down.moved = true;
      stop(g);
      try { node.setPointerCapture(e.pointerId); } catch { /* not capturable: the drag still works over the strip */ }
      node.classList.add('dragging');
    }
    const dt = Math.max(1, e.timeStamp - down.t);
    down.v = 0.8 * down.v + 0.2 * ((e.clientX - down.lx) / dt);
    down.t = e.timeStamp; down.lx = e.clientX;
    g.target = clamp(g, down.left - dx);
    apply(g, g.target);
  };
  const onUp = (e: PointerEvent) => {
    if (!down || e.pointerId !== down.id) return;
    const d = down; down = null;
    node.classList.remove('dragging');
    if (!d.moved) return;
    swallow = true;
    setTimeout(() => { swallow = false; }, 0);                                    // the click fires right after pointerup
    if (Math.abs(d.v) > 0.25) scrollTo(g, g.left - d.v * 260);                    // a short glide, like a flick
  };
  const onClick = (e: MouseEvent) => { if (swallow) { e.preventDefault(); e.stopPropagation(); swallow = false; } };
  const noDrag = (e: Event) => e.preventDefault();                                // an <a> card must not start the browser's link drag

  node.addEventListener('scroll', onScroll, { passive: true });
  node.addEventListener('wheel', onWheel, { passive: false });
  node.addEventListener('pointerdown', onDown);
  node.addEventListener('pointermove', onMove);
  node.addEventListener('pointerup', onUp);
  node.addEventListener('pointercancel', onUp);
  node.addEventListener('click', onClick, true);
  node.addEventListener('dragstart', noDrag);
  return {
    destroy() {
      g.nodes.delete(node);
      node.removeEventListener('scroll', onScroll); node.removeEventListener('wheel', onWheel);
      node.removeEventListener('pointerdown', onDown); node.removeEventListener('pointermove', onMove);
      node.removeEventListener('pointerup', onUp); node.removeEventListener('pointercancel', onUp);
      node.removeEventListener('click', onClick, true); node.removeEventListener('dragstart', noDrag);
    },
  };
}
