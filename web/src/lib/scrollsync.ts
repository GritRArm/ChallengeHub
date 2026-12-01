/** All card strips scroll together; the page itself never scrolls sideways. */
export interface SyncGroup { nodes: Set<HTMLElement>; left: number; lock: boolean }
export const newGroup = (): SyncGroup => ({ nodes: new Set(), left: 0, lock: false });

export function syncScroll(node: HTMLElement, g: SyncGroup) {
  g.nodes.add(node);
  node.scrollLeft = g.left;
  const on = () => {
    if (g.lock) return;
    g.lock = true;
    g.left = node.scrollLeft;
    for (const n of g.nodes) if (n !== node) n.scrollLeft = g.left;
    requestAnimationFrame(() => (g.lock = false));
  };
  node.addEventListener('scroll', on, { passive: true });
  return { destroy() { g.nodes.delete(node); node.removeEventListener('scroll', on); } };
}
export function scrollAll(g: SyncGroup, dir: -1 | 1) {
  const first = [...g.nodes][0];
  if (!first) return;
  first.scrollBy({ left: dir * first.clientWidth * 0.8, behavior: 'smooth' });
}
