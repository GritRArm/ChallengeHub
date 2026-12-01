<!--
  LabelCanvas.svelte
  Shows: The drawing surface of the labeling window. Two canvases (the picture, then boxes + crosshair) redrawn once per frame.
         Drag anywhere = a new box (never moves a box by accident); click selects the topmost smallest box; the selected box has 9
         handles (4 corners, 4 edge middles, centre = move) and the nearest handle within 14 px lights up and is grabbed on mouse down;
         right-click deletes a box; the wheel zooms smoothly around the cursor; Space+drag or middle-button drag pans; a minimap
         shows where you are when zoomed. The crosshair (dashed lines + cursor) always has the ACTIVE class colour.
  API data: None itself; it edits the boxes of the Editor (editor.svelte.ts).
-->
<script lang="ts">
  import { onMount, untrack } from 'svelte';
  import { tt } from '../../lib/teacherTexts.svelte';
  import { blobUrl } from '../../lib/api/teacher';
  import type { Editor } from './editor.svelte';
  import {
    HANDLES, MAGNET_PX, MIN_DRAW_IMAGE, MIN_DRAW_SCREEN, ZOOM_MAX, ZOOM_MIN, boxAt, classColor, clamp, clampOffset, handleCursor, handlePos,
    move, nearestHandle, norm, resize, stepCam, toNorm, toScreen, type Anchor, type Box, type Cam, type Handle, type View,
  } from './labelmath';

  let { ed, classes, cur = $bindable(0), zoomPct = $bindable(100), dim = false }: {
    ed: Editor; classes: { key: string; name?: string }[]; cur?: number; zoomPct?: number; dim?: boolean;
  } = $props();

  let wrap: HTMLDivElement;
  let bg: HTMLCanvasElement;
  let fg: HTMLCanvasElement;
  let W = 800, H = 520, dpr = 1;
  const cam: Cam = { z: 1, ox: 0, oy: 0 };
  const target: Cam = { z: 1, ox: 0, oy: 0 };
  let anchor: Anchor | null = null;
  let raf = 0, last = 0, bgDirty = true;
  let mx = -1, my = -1, inside = false;
  let space = false;
  let hot: Handle | null = null;            // the handle the magnet is holding right now
  let preview: { x1: number; y1: number; x2: number; y2: number } | null = null;
  type Drag = { mode: 'draw' | 'move' | 'resize' | 'pan'; sx: number; sy: number; nx: number; ny: number; orig?: Box; h?: Handle; idx: number; ox0: number; oy0: number; moved: boolean };
  let drag: Drag | null = null;
  let hint = $state('');
  let hintTimer: number | undefined;
  let cursor = $state('default');
  let hotAttr = $state('');                 // the handle caught by the magnet (also for the browser tests)
  let vp = $state({ x: 0, y: 0, w: 1, h: 1, show: false });
  let tipPos = $state<{ x: number; y: number; text: string } | null>(null);

  const iw = () => ed.img?.w ?? 1, ih = () => ed.img?.h ?? 1;
  const base = () => Math.min(W / iw(), H / ih());
  const view = (): View => ({ ox: cam.ox, oy: cam.oy, s: base() * cam.z, iw: iw(), ih: ih() });
  const col = (k: string) => { const i = classes.findIndex((c) => c.key === k); return i < 0 ? '#9AA9BF' : classColor(i); };
  const nameOf = (k: string) => classes.find((c) => c.key === k)?.name ?? k;
  const activeColor = () => classColor(Math.max(0, cur));

  // ---- camera --------------------------------------------------------------------------------------------------------
  function fitTarget(): Cam { const s = base(); return { z: 1, ox: (W - iw() * s) / 2, oy: (H - ih() * s) / 2 }; }
  /** Fit the whole picture in the window. `animate` eases there; otherwise jumps. */
  export function fit(animate = true) {
    const t = fitTarget(); anchor = null;
    Object.assign(target, t);
    if (!animate) Object.assign(cam, t);
    bgDirty = true; schedule();
  }
  /** Zoom by a factor around a window point (default: the centre). */
  export function zoomBy(f: number, sx = W / 2, sy = H / 2) {
    const s = base() * cam.z;
    anchor = { sx, sy, px: (sx - cam.ox) / s, py: (sy - cam.oy) / s };
    target.z = clamp(target.z * f, ZOOM_MIN, ZOOM_MAX); schedule();
  }
  /** Centre of the window as image fractions (where a keyboard-drawn box starts). */
  export function viewCenter(): [number, number] { return toNorm(view(), W / 2, H / 2); }
  export function focus() { fg?.focus({ preventScroll: true }); }
  function onWheel(e: WheelEvent) {
    if (!ed.ready) return;
    e.preventDefault();
    const r = fg.getBoundingClientRect();
    const dy = e.deltaMode === 1 ? e.deltaY * 16 : e.deltaMode === 2 ? e.deltaY * 400 : e.deltaY;
    zoomBy(Math.exp(-clamp(dy, -240, 240) * 0.0019), e.clientX - r.left, e.clientY - r.top);
  }

  /** The wheel must be able to cancel page scrolling, so it is attached as a non-passive listener. */
  function wheel(node: HTMLElement) {
    node.addEventListener('wheel', onWheel, { passive: false });
    return { destroy: () => node.removeEventListener('wheel', onWheel) };
  }

  // ---- frame loop ----------------------------------------------------------------------------------------------------
  function schedule() { if (!raf) raf = requestAnimationFrame(frame); }
  function frame(t: number) {
    raf = 0;
    const dt = last ? Math.min(64, t - last) : 16; last = t;
    const moving = ed.ready && (Math.abs(Math.log(cam.z / target.z)) > 1e-4 || (!anchor && (Math.abs(cam.ox - target.ox) > 0.05 || Math.abs(cam.oy - target.oy) > 0.05)));
    let again = false;
    if (moving) {
      again = stepCam(cam, target, anchor, base(), dt);
      if (!anchor) { /* offsets follow the target */ }
      else if (!again) anchor = null;
      bgDirty = true;
    }
    if (bgDirty) { drawBg(); bgDirty = false; publishCam(); }
    drawFg();
    if (again) { last = t; schedule(); } else last = 0;
  }
  let pubZ = 0;
  function publishCam() {
    const z = Math.round(cam.z * 100);
    if (z !== pubZ) { pubZ = z; zoomPct = z; }
    const s = base() * cam.z, w = iw() * s, h = ih() * s;
    const x0 = clamp(-cam.ox / w, 0, 1), y0 = clamp(-cam.oy / h, 0, 1), x1 = clamp((W - cam.ox) / w, 0, 1), y1 = clamp((H - cam.oy) / h, 0, 1);
    vp = { x: x0, y: y0, w: Math.max(0.02, x1 - x0), h: Math.max(0.02, y1 - y0), show: cam.z > 1.04 };
  }

  function size() {
    if (!wrap) return;
    const r = wrap.getBoundingClientRect(); const first = W === 800 && H === 520;
    const wasFit = Math.abs(cam.z - 1) < 0.01;
    W = Math.max(200, r.width); H = Math.max(160, r.height); dpr = window.devicePixelRatio || 1;
    for (const c of [bg, fg]) { c.width = Math.round(W * dpr); c.height = Math.round(H * dpr); c.style.width = W + 'px'; c.style.height = H + 'px'; }
    if (first || wasFit) fit(false);
    bgDirty = true; schedule();
  }
  onMount(() => {
    const ro = new ResizeObserver(size); ro.observe(wrap); size();
    return () => { ro.disconnect(); cancelAnimationFrame(raf); clearTimeout(hintTimer); };
  });

  // a new picture: jump to fit, forget the pointer state
  let seenId = -1;
  $effect(() => {
    const im = ed.image, ready = ed.ready, id = ed.id; void im;
    untrack(() => {
      if (ready && id !== seenId) { seenId = id; fit(false); drag = null; preview = null; }
      bgDirty = true; schedule();
    });
  });
  $effect(() => { void ed.rev; void ed.sel; void cur; void classes; void ed.badIdx; void dim; untrack(schedule); });

  // ---- drawing -------------------------------------------------------------------------------------------------------
  function drawBg() {
    const c = bg.getContext('2d'); if (!c) return;
    c.setTransform(dpr, 0, 0, dpr, 0, 0); c.clearRect(0, 0, W, H);
    if (!ed.image || !ed.ready) return;
    const s = base() * cam.z;
    c.imageSmoothingEnabled = s < 3; c.imageSmoothingQuality = 'high';
    c.drawImage(ed.image, cam.ox, cam.oy, iw() * s, ih() * s);
  }
  function tag(c: CanvasRenderingContext2D, text: string, x: number, y: number, color: string) {
    c.font = '700 12px system-ui, sans-serif';
    const tw = c.measureText(text).width + 12;
    const ty = y - 21 < 0 ? y : y - 21;
    c.fillStyle = color; c.beginPath(); c.roundRect(x - 1, ty, tw, 21, [4, 4, 4, 0]); c.fill();
    c.fillStyle = '#060A13'; c.fillText(text, x + 5, ty + 15);
  }
  function drawFg() {
    const c = fg.getContext('2d'); if (!c) return;
    c.setTransform(dpr, 0, 0, dpr, 0, 0); c.clearRect(0, 0, W, H);
    if (!ed.ready) return;
    const v = view();
    const warn = new Set(ed.badIdx);
    ed.boxes.forEach((b, i) => {
      const color = col(b.k), [x1, y1] = toScreen(v, b.x1, b.y1), [x2, y2] = toScreen(v, b.x2, b.y2);
      if (x2 < -40 || y2 < -40 || x1 > W + 40 || y1 > H + 40) return;                   // off screen
      const on = i === ed.sel;
      if (on) { c.strokeStyle = color; c.globalAlpha = 0.22; c.lineWidth = 9; c.strokeRect(x1, y1, x2 - x1, y2 - y1); c.globalAlpha = 1; }
      c.globalAlpha = on ? 0.2 : 0.08; c.fillStyle = color; c.fillRect(x1, y1, x2 - x1, y2 - y1); c.globalAlpha = 1;
      c.lineWidth = on ? 2.5 : 2; c.strokeStyle = warn.has(i) ? '#FF6B6B' : color;
      c.setLineDash(ed.isModel && !ed.dirty ? [6, 4] : []); c.strokeRect(x1, y1, x2 - x1, y2 - y1); c.setLineDash([]);
      tag(c, on ? `${nameOf(b.k)} · ${tt('lm.selected')}` : nameOf(b.k), x1, y1, color);
    });
    if (preview) {
      const [x1, y1] = toScreen(v, preview.x1, preview.y1), [x2, y2] = toScreen(v, preview.x2, preview.y2);
      const color = activeColor();
      c.globalAlpha = 0.16; c.fillStyle = color; c.fillRect(x1, y1, x2 - x1, y2 - y1); c.globalAlpha = 1;
      c.lineWidth = 2; c.strokeStyle = color; c.setLineDash([7, 4]); c.strokeRect(x1, y1, x2 - x1, y2 - y1); c.setLineDash([]);
    }
    // nine handles of the selected box
    const sb = ed.boxes[ed.sel];
    tipPos = null;
    if (sb) {
      const color = col(sb.k);
      for (const h of HANDLES) {
        const [hx, hy] = toScreen(v, ...handlePos(sb, h));
        const lit = h === hot;
        if (lit) {
          c.fillStyle = color; c.globalAlpha = 0.35; c.beginPath(); c.arc(hx, hy, 17, 0, 7); c.fill(); c.globalAlpha = 1;
          c.fillStyle = color; c.strokeStyle = '#fff'; c.lineWidth = 2;
          c.beginPath(); c.roundRect(hx - 9, hy - 9, 18, 18, h === 'c' ? 9 : 4); c.fill(); c.stroke();
        } else {
          c.fillStyle = '#fff'; c.strokeStyle = color; c.lineWidth = 2;
          c.beginPath(); if (h === 'c') c.arc(hx, hy, 5, 0, 7); else c.roundRect(hx - 5, hy - 5, 10, 10, 2); c.fill(); c.stroke();
        }
      }
      if (hot) { const [hx, hy] = toScreen(v, ...handlePos(sb, hot)); tipPos = { x: hx + 20, y: hy + 14, text: tt(hot === 'c' ? 'lm.catch.c' : hot.length === 2 ? 'lm.catch.corner' : 'lm.catch.edge') }; }
    }
    // crosshair: dashed lines through the cursor and the cursor itself, in the ACTIVE class colour
    if (inside && !space && !(drag?.mode === 'pan')) {
      const color = activeColor();
      c.strokeStyle = color; c.lineWidth = 1.5; c.globalAlpha = 0.9; c.setLineDash([7, 5]);
      c.beginPath(); c.moveTo(0, my + 0.5); c.lineTo(W, my + 0.5); c.moveTo(mx + 0.5, 0); c.lineTo(mx + 0.5, H); c.stroke(); c.setLineDash([]); c.globalAlpha = 1;
      if (!hot) {
        c.lineWidth = 2.5; c.lineCap = 'round';
        c.beginPath(); c.moveTo(mx, my - 12); c.lineTo(mx, my - 4); c.moveTo(mx, my + 4); c.lineTo(mx, my + 12); c.moveTo(mx - 12, my); c.lineTo(mx - 4, my); c.moveTo(mx + 4, my); c.lineTo(mx + 12, my); c.stroke();
        c.lineCap = 'butt';
      }
    }
  }

  // ---- pointer -------------------------------------------------------------------------------------------------------
  const pos = (e: PointerEvent | MouseEvent): [number, number] => { const r = fg.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  function flash(text: string) { hint = text; clearTimeout(hintTimer); hintTimer = window.setTimeout(() => (hint = ''), 1800); }
  /** The handle the magnet would hold for a pointer position (only for the selected box). */
  function magnet(sx: number, sy: number): Handle | null {
    const b = ed.boxes[ed.sel];
    return b ? nearestHandle(b, view(), sx, sy, MAGNET_PX) : null;
  }
  function setCursor() {
    hotAttr = hot ?? '';
    cursor = drag?.mode === 'pan' ? 'grabbing' : space ? 'grab' : hot ? handleCursor(hot) : ed.ready && inside ? 'none' : 'default';
  }
  function onDown(e: PointerEvent) {
    if (!ed.ready) return;
    fg.setPointerCapture(e.pointerId);
    const [sx, sy] = pos(e); mx = sx; my = sy; inside = true;
    const [nx, ny] = toNorm(view(), sx, sy);
    const d: Drag = { mode: 'draw', sx, sy, nx: clamp(nx, 0, 1), ny: clamp(ny, 0, 1), idx: -1, ox0: cam.ox, oy0: cam.oy, moved: false };
    if (e.button === 1 || (e.button === 0 && space)) { e.preventDefault(); anchor = null; target.z = cam.z; d.mode = 'pan'; drag = d; setCursor(); schedule(); return; }
    if (e.button !== 0) return;
    const h = magnet(sx, sy);
    if (h) { d.mode = h === 'c' ? 'move' : 'resize'; d.h = h; d.idx = ed.sel; d.orig = { ...ed.boxes[ed.sel] }; d.nx = nx; d.ny = ny; hot = h; }
    drag = d; setCursor(); schedule();
  }
  function onMove(e: PointerEvent) {
    const [sx, sy] = pos(e); mx = sx; my = sy; inside = true;
    if (!drag) { hot = space ? null : magnet(sx, sy); setCursor(); schedule(); return; }
    const d = drag;
    d.moved ||= Math.hypot(sx - d.sx, sy - d.sy) > 4;
    const [nx, ny] = toNorm(view(), sx, sy);
    if (d.mode === 'pan') {
      const [ox, oy] = clampOffset(d.ox0 + sx - d.sx, d.oy0 + sy - d.sy, iw(), ih(), base() * cam.z, W, H);
      cam.ox = target.ox = ox; cam.oy = target.oy = oy; bgDirty = true;
    } else if (d.mode === 'move' && d.orig) { if (d.moved) ed.boxes[d.idx] = move(d.orig, nx - d.nx, ny - d.ny); }
    else if (d.mode === 'resize' && d.orig && d.h) { if (d.moved) ed.boxes[d.idx] = resize(d.orig, d.h, nx, ny); }
    else if (d.mode === 'draw' && d.moved) preview = norm({ k: '', x1: d.nx, y1: d.ny, x2: clamp(nx, 0, 1), y2: clamp(ny, 0, 1) });
    schedule();
  }
  function onUp(e: PointerEvent) {
    if (!drag) return;
    const d = drag; drag = null; const [sx, sy] = pos(e);
    if (d.mode === 'draw') {
      const p = preview; preview = null;
      if (!d.moved) {                                                           // a click: select the topmost smallest box under it
        const [nx, ny] = toNorm(view(), sx, sy);
        const hit = boxAt(ed.boxes, nx, ny);
        ed.sel = hit;
        if (hit >= 0) { const i = classes.findIndex((c) => c.key === ed.boxes[hit].k); if (i >= 0) cur = i; }
      } else if (p) {
        const s = base() * cam.z;
        const okScreen = (p.x2 - p.x1) * iw() * s >= MIN_DRAW_SCREEN && (p.y2 - p.y1) * ih() * s >= MIN_DRAW_SCREEN;
        const okImage = (p.x2 - p.x1) * iw() >= MIN_DRAW_IMAGE && (p.y2 - p.y1) * ih() >= MIN_DRAW_IMAGE;
        const k = classes[cur]?.key;
        if (!k) flash(tt('lm.no_class'));
        else if (!okScreen || !okImage) flash(tt('lm.too_small'));
        else { ed.boxes.push({ ...p, k }); ed.sel = ed.boxes.length - 1; ed.commit(); }
      }
    } else if (d.mode !== 'pan' && d.moved) ed.commit();
    hot = space ? null : magnet(sx, sy); setCursor(); schedule();
  }
  function onLeave() { if (!drag) { inside = false; hot = null; setCursor(); schedule(); } }
  /** Right-click removes the box under the pointer (the browser menu never shows). */
  function onContext(e: MouseEvent) {
    e.preventDefault();
    if (!ed.ready) return;
    const [sx, sy] = pos(e); const [nx, ny] = toNorm(view(), sx, sy);
    const hit = boxAt(ed.boxes, nx, ny);
    if (hit >= 0) { ed.remove(hit); hot = null; setCursor(); schedule(); }
  }

  // Space = pan mode while held
  function onKeyDown(e: KeyboardEvent) {
    if (e.key !== ' ' || e.repeat) return;
    if ((e.target as HTMLElement)?.closest('input, textarea, select')) return;
    space = true; hot = null; e.preventDefault(); (document.activeElement as HTMLElement | null)?.blur?.(); setCursor(); schedule();
  }
  function onKeyUp(e: KeyboardEvent) { if (e.key === ' ') { space = false; setCursor(); schedule(); } }

  // ---- minimap -------------------------------------------------------------------------------------------------------
  let mini = $state<HTMLDivElement>();
  let miniDrag = false;
  function miniTo(e: PointerEvent) {
    const r = mini!.getBoundingClientRect();
    const fx = clamp((e.clientX - r.left) / r.width, 0, 1), fy = clamp((e.clientY - r.top) / r.height, 0, 1);
    const s = base() * cam.z; anchor = null;
    const [ox, oy] = clampOffset(W / 2 - fx * iw() * s, H / 2 - fy * ih() * s, iw(), ih(), s, W, H);
    target.z = cam.z; target.ox = ox; target.oy = oy; schedule();
  }
  const miniDown = (e: PointerEvent) => { miniDrag = true; mini!.setPointerCapture(e.pointerId); miniTo(e); };
  const miniMove = (e: PointerEvent) => { if (miniDrag) miniTo(e); };
  const miniUp = () => { miniDrag = false; };
  const miniKey = (e: KeyboardEvent) => {
    const s = base() * cam.z, st = 60; let dx = 0, dy = 0;
    if (e.key === 'ArrowLeft') dx = st; else if (e.key === 'ArrowRight') dx = -st; else if (e.key === 'ArrowUp') dy = st; else if (e.key === 'ArrowDown') dy = -st; else return;
    e.preventDefault(); e.stopPropagation(); anchor = null;
    const [ox, oy] = clampOffset(target.ox + dx, target.oy + dy, iw(), ih(), s, W, H); target.z = cam.z; target.ox = ox; target.oy = oy; schedule();
  };
</script>

<svelte:window onkeydown={onKeyDown} onkeyup={onKeyUp} />
<div class="stage" bind:this={wrap} class:dim>
  <canvas class="bg" bind:this={bg} aria-hidden="true"></canvas>
  <!-- svelte-ignore a11y_no_noninteractive_tabindex -->
  <canvas class="fg" bind:this={fg} tabindex="0" style:cursor data-hot={hotAttr} aria-label={tt('label.canvas', { n: ed.boxes.length })} aria-keyshortcuts="N"
    onpointerdown={onDown} onpointermove={onMove} onpointerup={onUp} onpointercancel={onUp} onpointerleave={onLeave}
    use:wheel oncontextmenu={onContext}></canvas>
  {#if tipPos}<span class="tip" style:left="{tipPos.x}px" style:top="{tipPos.y}px">{tipPos.text}</span>{/if}
  {#if hint}<span class="hint" role="status">{hint}</span>{/if}
  {#if ed.img && vp.show}
    <!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions -->
    <div class="mini" bind:this={mini} style:aspect-ratio="{ed.img.w} / {ed.img.h}" role="group" tabindex="0" aria-label={tt('lm.minimap')}
      onpointerdown={miniDown} onpointermove={miniMove} onpointerup={miniUp} onpointercancel={miniUp} onkeydown={miniKey}>
      <img src={blobUrl(ed.img.thumb_s || ed.img.sha)} alt="" draggable="false" />
      <span class="vp" style:left="{vp.x * 100}%" style:top="{vp.y * 100}%" style:width="{vp.w * 100}%" style:height="{vp.h * 100}%"></span>
    </div>
  {/if}
</div>

<style>
  .stage { position: absolute; inset: 0; overflow: hidden; background: color-mix(in srgb, var(--s0) 82%, #000); touch-action: none; user-select: none; }
  canvas { position: absolute; left: 0; top: 0; display: block; }
  .fg { outline: none; touch-action: none; } .fg:focus-visible { box-shadow: inset 0 0 0 2px var(--accent-3); }
  .tip { position: absolute; pointer-events: none; font-size: 12px; padding: 3px 8px; border-radius: 6px; background: color-mix(in srgb, var(--s0) 88%, transparent); color: var(--t1); white-space: nowrap; border: 1px solid var(--border-strong); }
  .hint { position: absolute; left: 50%; top: 14px; transform: translateX(-50%); padding: 6px 12px; border-radius: var(--radius-pill); background: var(--wait-bg); color: var(--wait); border: 1px solid color-mix(in srgb, var(--wait) 45%, transparent); font-size: 0.86rem; pointer-events: none; }
  .mini { position: absolute; right: 16px; bottom: 16px; width: clamp(110px, 16%, 190px); border-radius: var(--radius-md); border: 1px solid var(--border-strong); background: var(--s1); overflow: hidden; cursor: pointer; touch-action: none; box-shadow: var(--shadow-1); }
  .mini:focus-visible { outline: 2px solid var(--accent-3); }
  .mini img { display: block; width: 100%; height: 100%; object-fit: fill; opacity: 0.9; pointer-events: none; }
  .vp { position: absolute; border: 2px solid var(--t1); border-radius: 3px; box-sizing: border-box; background: color-mix(in srgb, var(--t1) 10%, transparent); pointer-events: none; }
</style>
