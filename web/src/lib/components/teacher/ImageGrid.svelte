<!--
  ImageGrid.svelte
  Shows: The grid of library pictures with the whole selection behaviour: a big round check on every tile; once one picture is selected a
         plain click ANYWHERE on a tile toggles it; Ctrl/Cmd+click toggles at any time; Shift+click selects a range; dragging a
         rectangle from empty space (or from a tile, past a short threshold) selects every tile it touches; dragging already-selected
         tiles moves them onto a folder in the folder list; Ctrl+A selects all in view and Esc clears (handled by the page). With
         nothing selected a plain click opens the picture. Arrow keys move between tiles, "x" toggles the focused tile.
  API data: rows of GET /api/library/images (see ImageTile).
-->
<script lang="ts">
  import { onDestroy } from 'svelte';
  import ImageTile from './ImageTile.svelte';
  import { tt } from '../../teacherTexts.svelte';
  import type { LibImage } from '../../../views/library/types';

  let { items, selected = $bindable(new Set<number>()), validator = false, host, onopen, onaccept, onreject, ondropped }: {
    items: LibImage[]; selected?: Set<number>; validator?: boolean;
    /** The element whose empty space starts a rubber band (default: just the grid area). */
    host?: HTMLElement;
    onopen: (id: number) => void; onaccept?: (it: LibImage) => void; onreject?: (it: LibImage) => void;
    /** Called when selected tiles were dropped on an element marked `data-drop="<id>"` (a folder or pool in the list). */
    ondropped?: (ids: number[], dropId: string) => void;
  } = $props();

  const THRESHOLD = 5;                                   // px before a press on a tile becomes a drag
  let grid: HTMLUListElement;
  let anchor: number | null = null;
  let band = $state<{ l: number; t: number; w: number; h: number } | null>(null);
  let ghost = $state<{ x: number; y: number; n: number } | null>(null);
  let suppress = false;
  const selecting = $derived(selected.size > 0);

  const set = (ids: Iterable<number>) => { selected = new Set(ids); };
  function toggle(id: number) { const n = new Set(selected); if (n.has(id)) n.delete(id); else n.add(id); selected = n; anchor = id; }
  function range(to: number) {
    const a = items.findIndex((x) => x.id === anchor), b = items.findIndex((x) => x.id === to);
    if (a < 0 || b < 0) return toggle(to);
    const n = new Set(selected);
    for (let i = Math.min(a, b); i <= Math.max(a, b); i++) n.add(items[i].id);
    selected = n;
  }
  function tileClick(e: MouseEvent, id: number) {
    if (e.shiftKey && anchor != null) range(id);
    else if (e.ctrlKey || e.metaKey || selecting) toggle(id);
    else { anchor = id; onopen(id); }
  }
  function checkClick(e: MouseEvent, id: number) { if (e.shiftKey && anchor != null) range(id); else toggle(id); }

  // ---- rubber band and drag-move (mouse and pen; touch keeps scrolling) --------------------------------------------------
  type Ptr = { x0: number; y0: number; dx0: number; dy0: number; tile: number | null; base: Set<number>; mode: 'pending' | 'band' | 'drag'; rects: { id: number; l: number; t: number; r: number; b: number }[]; cx: number; cy: number; mod: boolean; over: HTMLElement | null; raf: number };
  let ptr: Ptr | null = null;
  function down(e: PointerEvent) {
    if (e.button !== 0 || e.pointerType === 'touch') return;
    const el = e.target as HTMLElement;
    const tile = el.closest<HTMLElement>('[data-id]');
    if (el.closest('[data-nodrag], select, input, textarea, a, label, [role=toolbar], [role=dialog], .btn, .icon-btn, .fl') || (!tile && el.closest('button, h1, p'))) return;
    ptr = { x0: e.clientX, y0: e.clientY, dx0: e.clientX + scrollX, dy0: e.clientY + scrollY, tile: tile ? Number(tile.dataset.id) : null,
      base: new Set(selected), mode: 'pending', rects: [], cx: e.clientX, cy: e.clientY, mod: e.ctrlKey || e.metaKey || e.shiftKey, over: null, raf: 0 };
    addEventListener('pointermove', move); addEventListener('pointerup', up); addEventListener('pointercancel', up); addEventListener('scroll', onScroll, true);
  }
  function measure() {
    ptr!.rects = [...grid.querySelectorAll<HTMLElement>('[data-id]')].map((n) => {
      const b = n.getBoundingClientRect();
      return { id: Number(n.dataset.id), l: b.left + scrollX, t: b.top + scrollY, r: b.right + scrollX, b: b.bottom + scrollY };
    });
  }
  function move(e: PointerEvent) {
    const p = ptr; if (!p) return;
    p.cx = e.clientX; p.cy = e.clientY;
    if (p.mode === 'pending') {
      if (Math.hypot(e.clientX - p.x0, e.clientY - p.y0) < THRESHOLD) return;
      getSelection()?.removeAllRanges();
      if (p.tile != null && selected.has(p.tile) && selected.size > 0 && ondropped && !p.mod) p.mode = 'drag';
      else { p.mode = 'band'; measure(); }
    }
    e.preventDefault();
    if (p.mode === 'band') {
      paintBand();
      // scroll the page while the pointer is near the top or bottom edge
      cancelAnimationFrame(p.raf);
      const edge = 50, dy = p.cy < edge ? -14 : p.cy > innerHeight - edge ? 14 : 0;
      if (dy) { const tick = () => { if (ptr !== p) return; scrollBy(0, dy); paintBand(); p.raf = requestAnimationFrame(tick); }; p.raf = requestAnimationFrame(tick); }
    } else if (p.mode === 'drag') {
      ghost = { x: e.clientX + 14, y: e.clientY + 14, n: selected.size };
      const over = (document.elementFromPoint(e.clientX, e.clientY) as HTMLElement | null)?.closest<HTMLElement>('[data-drop]') ?? null;
      if (over !== p.over) { p.over?.classList.remove('drop-over'); over?.classList.add('drop-over'); p.over = over; }
    }
  }
  function paintBand() {
    const p = ptr; if (!p || p.mode !== 'band') return;
    const x1 = Math.min(p.dx0, p.cx + scrollX), x2 = Math.max(p.dx0, p.cx + scrollX), y1 = Math.min(p.dy0, p.cy + scrollY), y2 = Math.max(p.dy0, p.cy + scrollY);
    band = { l: x1 - scrollX, t: y1 - scrollY, w: x2 - x1, h: y2 - y1 };
    const hit = p.rects.filter((r) => r.l < x2 && r.r > x1 && r.t < y2 && r.b > y1).map((r) => r.id);
    const next = p.mod ? new Set([...p.base, ...hit]) : new Set(hit);
    if (next.size !== selected.size || hit.some((i) => !selected.has(i))) selected = next;
  }
  const onScroll = () => paintBand();
  function up() {
    const p = ptr; ptr = null;
    removeEventListener('pointermove', move); removeEventListener('pointerup', up); removeEventListener('pointercancel', up); removeEventListener('scroll', onScroll, true);
    if (!p) return;
    cancelAnimationFrame(p.raf);
    band = null; ghost = null;
    if (p.mode === 'band' || p.mode === 'drag') { suppress = true; setTimeout(() => (suppress = false), 0); }
    if (p.mode === 'band' && !p.mod && selected.size) anchor = [...selected][0];
    if (p.mode === 'drag') {
      p.over?.classList.remove('drop-over');
      const id = p.over?.dataset.drop;
      if (id) ondropped?.([...selected], id);
    }
    if (p.mode === 'pending' && p.tile == null && !p.mod && selected.size) selected = new Set();       // a click on empty space clears
  }
  onDestroy(() => { removeEventListener('pointermove', move); removeEventListener('pointerup', up); removeEventListener('scroll', onScroll, true); });
  let area: HTMLDivElement;
  $effect(() => {
    const h = host ?? area;
    h.addEventListener('pointerdown', down); h.addEventListener('click', swallow, true);
    return () => { h.removeEventListener('pointerdown', down); h.removeEventListener('click', swallow, true); };
  });
  const swallow = (e: MouseEvent) => { if (suppress) { e.stopPropagation(); e.preventDefault(); } };

  // ---- keyboard on tiles ----------------------------------------------------------------------------------------------------
  function cols(): number {
    const kids = [...grid.querySelectorAll<HTMLElement>('[data-id]')]; if (!kids.length) return 1;
    const top = kids[0].offsetTop; let n = 0; for (const k of kids) { if (k.offsetTop !== top) break; n++; } return Math.max(1, n);
  }
  function keydown(e: KeyboardEvent) {
    const btn = (e.target as HTMLElement).closest<HTMLElement>('[data-id] > .main'); if (!btn) return;
    const tile = btn.parentElement!; const id = Number(tile.dataset.id);
    if (e.key === 'x' || e.key === 'X') { e.preventDefault(); toggle(id); return; }
    const i = items.findIndex((x) => x.id === id);
    const d = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : e.key === 'ArrowDown' ? cols() : e.key === 'ArrowUp' ? -cols() : 0;
    if (!d) return;
    e.preventDefault();
    const to = items[i + d]; if (to) grid.querySelector<HTMLElement>(`[data-id="${to.id}"] .main`)?.focus();
  }
</script>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div class="area" bind:this={area} onkeydown={keydown}>
  <ul class="g" bind:this={grid} aria-label={tt('lib.grid')}>
    {#each items as it (it.id)}
      <ImageTile {it} selected={selected.has(it.id)} {selecting} {validator} onclick={tileClick} oncheck={checkClick} {onaccept} {onreject} />
    {/each}
  </ul>
</div>
{#if band}<div class="rband" style:left="{band.l}px" style:top="{band.t}px" style:width="{band.w}px" style:height="{band.h}px" aria-hidden="true"></div>{/if}
{#if ghost}<div class="dragchip" style:left="{ghost.x}px" style:top="{ghost.y}px" aria-hidden="true">{tt('lib.dragging', { n: ghost.n })}</div>{/if}

<style>
  .area { user-select: none; -webkit-user-select: none; min-height: max(260px, calc(100dvh - 330px)); }
  .g { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 12px; position: relative; }
  .rband { position: fixed; z-index: 40; pointer-events: none; border: 1.5px solid var(--accent-3); background: var(--accent-1); border-radius: 4px; }
  .dragchip { position: fixed; z-index: 60; pointer-events: none; padding: 5px 12px; border-radius: var(--radius-pill); background: var(--accent-3); color: var(--accent-ink); font-weight: 700; font-size: 0.85rem; box-shadow: var(--shadow-2); }
  @media (max-width: 480px) { .g { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; } }
</style>
