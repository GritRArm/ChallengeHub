<!--
  Label.svelte
  Shows: The labeling tool: a zoom/pan canvas to draw, move, resize and delete boxes, class keys 1-9, undo/redo, copy from the previous image,
         save with the 409 merge dialog, review, version history with revert, QA warnings, drafts kept in the browser, keyboard drawing
         (N, arrows, Shift+arrows, Enter, Esc). Teacher: "Pre-label with a model" runs the baseline model on this unlabeled image
         (version v0 "model", never reviewed until a person saves), shows the failure category with Retry.
  API data: POST /api/challenges/<slug>/prelabel {image_ids} -> {job_id}, GET /api/jobs/<id> (state, result {ok, saved | category}), GET /api/gt/images/<id>, GET/POST /api/gt/images/<id>/labels, POST .../review, .../revert, .../transform, .../status, GET /api/gt/images (neighbours), GET /api/gt/blob/<sha>.
-->
<script lang="ts">
  import { onDestroy, onMount, untrack } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import Modal from '../../lib/components/Modal.svelte';
  import Confirm from '../../lib/components/teacher/Confirm.svelte';
  import Skeleton from '../../lib/components/Skeleton.svelte';
  import Popover from '../../shell/Popover.svelte';
  import { link, navigate } from '../../lib/router.svelte';
  import { tt } from '../../lib/teacherTexts.svelte';
  import { tapi, TErr, challenge, errText, blobUrl, type Chal } from '../../lib/api/teacher';
  import { toast } from '../../lib/toast.svelte';
  import { session } from '../../lib/session.svelte';
  import { clock as hhmm, dayTime } from '../../lib/format';
  import { History, HANDLES, boxAt, classColor, clamp, handleAt, handlePos, move, norm, qa, resize, sameBoxes, toNorm, toScreen, type Box, type Handle, type View } from './labelmath';

  let { slug, params, query }: { slug: string; params: Record<string, string>; query: URLSearchParams } = $props();
  const id = $derived(Number(params.id));

  // ---- data
  let ch = $state<Chal | null>(null);
  let img = $state<any>(null);
  let lab = $state<any>(null);               // {head, reviewed, versions}
  let boxes = $state<Box[]>([]);
  let loadErr = $state('');
  let ready = $state(false);
  let neighbours = $state<{ prev: number | null; next: number | null; pos: number; n: number }>({ prev: null, next: null, pos: 0, n: 0 });
  const head = $derived(lab?.head ?? null);
  const baseVersion = $derived<number | null>(head ? head.version : null);
  const classes = $derived(ch?.classes ?? []);
  const isModel = $derived(head?.author_kind === 'model');
  const reviewed = $derived(head?.status === 'reviewed' || head?.status === 'frozen');

  // ---- editing state
  let sel = $state(-1);
  let cur = $state(0);                       // class used for the next box
  let dirty = $state(false);
  let hist = new History([]);
  let histTick = $state(0);
  let saving = $state(false);
  let err = $state('');
  let badIdx = $state<number[]>([]);
  let draft = $state<{ boxes: Box[]; at: number } | null>(null);
  let merge = $state<any>(null);
  let unfreeze = $state<null | { review: boolean }>(null);
  let statusAsk = $state<string | null>(null);
  let leaveTo = $state<string | null>(null);
  let help = $state(false);

  // ---- canvas
  let wrap: HTMLDivElement;
  let canvas: HTMLCanvasElement;
  let el = $state({ w: 800, h: 520, dpr: 1 });
  let zoom = $state(1), ox = $state(0), oy = $state(0);
  let image: HTMLImageElement | null = null;
  let imgTick = $state(0);
  let space = $state(false);
  let hover = $state('default');
  type Drag = { mode: 'draw' | 'move' | 'resize' | 'pan'; sx: number; sy: number; nx: number; ny: number; orig?: Box; h?: Handle; idx?: number; ox0: number; oy0: number; moved: boolean };
  let drag: Drag | null = null;
  let timer: number | undefined;

  const base = $derived(img ? Math.min(el.w / img.w, el.h / img.h) : 1);
  const view = $derived<View>({ ox, oy, s: base * zoom, iw: img?.w ?? 1, ih: img?.h ?? 1 });
  const local = $derived(img ? qa(boxes, img.w, img.h) : []);
  const warnIdx = $derived(new Set(local.map((w) => w.i)));
  const phone = $derived(el.w < 640);

  function fit() { zoom = 1; ox = (el.w - (img?.w ?? 0) * base) / 2; oy = (el.h - (img?.h ?? 0) * base) / 2; }

  // ---- load
  async function load() {
    ready = false; loadErr = ''; sel = -1; badIdx = []; err = '';
    try {
      const [c, i, l] = await Promise.all([challenge(slug), tapi.get(`/api/gt/images/${id}`), tapi.get(`/api/gt/images/${id}/labels`)]);
      ch = c; img = i.image; lab = l;
      const src = l.head?.boxes ?? [];
      boxes = JSON.parse(JSON.stringify(src)); hist = new History(boxes); histTick++; dirty = false;
      cur = 0;
      const d = readDraft();
      draft = d && !sameBoxes(d.boxes, boxes) ? d : null;
      await new Promise<void>((res) => { const im = new Image(); im.onload = () => { image = im; res(); }; im.onerror = () => res(); im.src = blobUrl(i.image.sha); });
      imgTick++; ready = true;
      requestAnimationFrame(() => { measure(); fit(); });
      void loadNeighbours();
    } catch (e) { loadErr = errText(e); }
  }
  $effect(() => { void id; untrack(() => { void load(); }); });

  async function loadNeighbours() {
    try {
      const q = new URLSearchParams(query); q.set('limit', '200'); q.delete('offset');
      const r = await tapi.get(`/api/gt/images?${q}`);
      const ids: number[] = r.images.map((x: any) => x.id);
      const at = ids.indexOf(id);
      neighbours = at < 0 ? { prev: null, next: null, pos: 0, n: r.total } : { prev: ids[at - 1] ?? null, next: ids[at + 1] ?? null, pos: at + 1, n: r.total };
    } catch { /* navigation is optional */ }
  }
  const go = (to: number | null) => { if (to) tryLeave(`/c/${slug}/data/label/${to}${query.toString() ? '?' + query : ''}`); };
  function tryLeave(path: string) { if (dirty) leaveTo = path; else navigate(path); }

  // ---- drafts (D-38)
  const dkey = () => `chub.draft.${id}`;
  function readDraft(): { boxes: Box[]; at: number } | null { try { return JSON.parse(localStorage.getItem(dkey()) || 'null'); } catch { return null; } }
  function writeDraft() { try { if (dirty) localStorage.setItem(dkey(), JSON.stringify({ boxes, base: baseVersion, at: Date.now() })); } catch { /* optional */ } }
  function clearDraft() { try { localStorage.removeItem(dkey()); } catch { /* optional */ } draft = null; }
  onMount(() => {
    timer = window.setInterval(writeDraft, 5000);
    const ro = new ResizeObserver(measure); ro.observe(wrap);
    return () => ro.disconnect();
  });
  onDestroy(() => clearInterval(timer));
  function restoreDraft() { if (!draft) return; boxes = JSON.parse(JSON.stringify(draft.boxes)); commit(); draft = null; }

  function measure() {
    if (!wrap) return;
    const r = wrap.getBoundingClientRect(); const dpr = window.devicePixelRatio || 1;
    const first = el.w === 800 && el.h === 520;
    el = { w: Math.max(200, r.width), h: Math.max(200, r.height), dpr };
    if (first || !image) queueMicrotask(fit);
  }

  // ---- history helpers
  function commit() { hist.push(boxes); histTick++; dirty = !sameBoxes(boxes, lab?.head?.boxes ?? []); }
  function undo() { const b = hist.undo(); if (b) { boxes = b; sel = -1; histTick++; dirty = !sameBoxes(boxes, lab?.head?.boxes ?? []); } }
  function redo() { const b = hist.redo(); if (b) { boxes = b; sel = -1; histTick++; dirty = !sameBoxes(boxes, lab?.head?.boxes ?? []); } }
  function removeSel() { if (sel >= 0) { boxes.splice(sel, 1); sel = -1; commit(); } }
  function setClass(i: number) {
    if (i < 0 || i >= classes.length) return;
    cur = i;
    if (sel >= 0 && boxes[sel].k !== classes[i].key) { boxes[sel].k = classes[i].key; commit(); }
  }
  async function copyPrev() {
    const from = neighbours.prev ?? neighbours.next;
    if (!from) return;
    try {
      const l = await tapi.get(`/api/gt/images/${from}/labels`);
      const src: Box[] = (l.reviewed ?? l.head)?.boxes ?? [];
      const keys = new Set(classes.map((c) => c.key));
      const ok = src.filter((b) => keys.has(b.k));
      boxes.push(...JSON.parse(JSON.stringify(ok)));
      commit(); toast(tt('label.copied', { n: ok.length, from }) + (ok.length < src.length ? ' ' + tt('label.copied_skipped', { n: src.length - ok.length }) : ''));
    } catch (e) { err = errText(e); }
  }

  // ---- pointer
  function pos(e: PointerEvent): [number, number] { const r = canvas.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; }
  function onDown(e: PointerEvent) {
    if (!img) return;
    kbdEnd(true);
    canvas.setPointerCapture(e.pointerId);
    const [sx, sy] = pos(e); const [nx, ny] = toNorm(view, sx, sy);
    const d: Drag = { mode: 'draw', sx, sy, nx, ny, ox0: ox, oy0: oy, moved: false };
    if (space || e.button === 1 || e.button === 2) d.mode = 'pan';
    else {
      const h = sel >= 0 ? handleAt(boxes[sel], view, sx, sy) : null;
      if (h) { d.mode = 'resize'; d.h = h; d.orig = { ...boxes[sel] }; d.idx = sel; }
      else {
        const hit = boxAt(boxes, nx, ny);
        if (hit >= 0) { sel = hit; d.mode = 'move'; d.orig = { ...boxes[hit] }; d.idx = hit; cur = Math.max(0, classes.findIndex((c) => c.key === boxes[hit].k)); }
        else sel = -1;
      }
    }
    drag = d;
  }
  function onMove(e: PointerEvent) {
    const [sx, sy] = pos(e);
    if (!drag) {
      const h = sel >= 0 ? handleAt(boxes[sel], view, sx, sy) : null;
      const [nx, ny] = toNorm(view, sx, sy);
      hover = space ? 'grab' : h ? (h === 'n' || h === 's' ? 'ns-resize' : h === 'e' || h === 'w' ? 'ew-resize' : h === 'nw' || h === 'se' ? 'nwse-resize' : 'nesw-resize') : boxAt(boxes, nx, ny) >= 0 ? 'move' : 'crosshair';
      return;
    }
    drag.moved ||= Math.hypot(sx - drag.sx, sy - drag.sy) > 3;
    const [nx, ny] = toNorm(view, sx, sy);
    if (drag.mode === 'pan') { ox = drag.ox0 + sx - drag.sx; oy = drag.oy0 + sy - drag.sy; }
    else if (drag.mode === 'move' && drag.orig && drag.idx != null) boxes[drag.idx] = move(drag.orig, nx - drag.nx, ny - drag.ny);
    else if (drag.mode === 'resize' && drag.orig && drag.idx != null && drag.h) boxes[drag.idx] = resize(drag.orig, drag.h, nx, ny);
    else if (drag.mode === 'draw') {
      const k = classes[cur]?.key; if (!k || !drag.moved) return;
      const b = norm({ k, x1: clamp(drag.nx, 0, 1), y1: clamp(drag.ny, 0, 1), x2: clamp(nx, 0, 1), y2: clamp(ny, 0, 1) });
      if (sel === boxes.length - 1 && drag.idx === -2) boxes[boxes.length - 1] = b; else { boxes.push(b); sel = boxes.length - 1; drag.idx = -2; }
    }
  }
  function onUp() {
    if (!drag) return;
    const d = drag; drag = null;
    if (d.mode === 'draw' && d.idx === -2 && img) {
      const b = boxes[boxes.length - 1];
      if (Math.min((b.x2 - b.x1) * img.w, (b.y2 - b.y1) * img.h) < 2) { boxes.pop(); sel = -1; return; }
    }
    if (d.mode !== 'pan' && d.moved) commit();
  }
  function onWheel(e: WheelEvent) {
    e.preventDefault();
    const [sx, sy] = [e.clientX - canvas.getBoundingClientRect().left, e.clientY - canvas.getBoundingClientRect().top];
    zoomAt(sx, sy, Math.exp(-e.deltaY * 0.0016));
  }
  function zoomAt(sx: number, sy: number, f: number) {
    const nz = clamp(zoom * f, 0.4, 40); const k = nz / zoom;
    ox = sx - (sx - ox) * k; oy = sy - (sy - oy) * k; zoom = nz;
  }
  const zoomBtn = (f: number) => zoomAt(el.w / 2, el.h / 2, f);

  // ---- model pre-label (D-41, D-42): one job per press; a failure writes nothing and names its category
  type Pre = { state: 'running' | 'failed' | 'nothing'; category?: string; msg?: string };
  let pre = $state<Pre | null>(null);
  let preGen = 0;
  const isTeacher = $derived(session.me?.role === 'teacher');
  onDestroy(() => { preGen++; });
  async function prelabel() {
    const gen = ++preGen, imageId = id;
    pre = { state: 'running' };
    try {
      const { job_id } = await tapi.post(`/api/challenges/${slug}/prelabel`, { image_ids: [imageId] });
      for (let n = 0; n < 300; n++) {
        await new Promise((r) => setTimeout(r, n < 3 ? 500 : 1500));
        if (gen !== preGen) return;
        const j = await tapi.get(`/api/jobs/${job_id}`);
        if (j.state === 'done') {
          if (!j.result?.ok) { pre = { state: 'failed', category: j.result?.category ?? 'server' }; return; }
          if (!j.result.saved) { pre = { state: 'nothing' }; return; }
          pre = null;
          if (imageId === id) { await refresh(); toast(tt('label.prelabel_done')); }
          return;
        }
        if (j.state === 'failed' || j.state === 'cancelled') { pre = { state: 'failed', category: 'server' }; return; }
      }
      pre = { state: 'failed', category: 'timeout' };
    } catch (e) { if (gen === preGen) pre = { state: 'failed', msg: errText(e) }; }
  }

  // ---- keyboard draw (O-53): N starts a box in the middle of the view, arrows move, Shift+arrows resize, Enter keeps, Esc cancels
  let kbd = $state(false);
  function kbdStart() {
    if (!img || !ready || kbd || !classes.length) return;
    const [cx, cy] = toNorm(view, el.w / 2, el.h / 2);
    const w = 0.15, h = 0.15;
    const x1 = clamp(cx - w / 2, 0, 1 - w), y1 = clamp(cy - h / 2, 0, 1 - h);
    boxes.push({ k: classes[cur]?.key ?? classes[0].key, x1, y1, x2: x1 + w, y2: y1 + h });
    sel = boxes.length - 1; kbd = true; canvas?.focus();
  }
  function kbdEnd(keep: boolean) {
    if (!kbd) return;
    kbd = false;
    if (keep) commit(); else { boxes.pop(); sel = -1; }
  }
  /** Keys while a new box is being placed; every other key is ignored until Enter or Esc. */
  function kbdKey(e: KeyboardEvent) {
    const b = boxes[sel];
    const step = 0.01, mw = 4 / (img?.w || 100), mh = 4 / (img?.h || 100);
    const arrow = ['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(e.key);
    if (e.key === 'Enter') { e.preventDefault(); kbdEnd(true); }
    else if (e.key === 'Escape' || e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); kbdEnd(false); }
    else if (/^[1-9]$/.test(e.key) && Number(e.key) <= classes.length) { cur = Number(e.key) - 1; b.k = classes[cur].key; }
    else if (arrow) {
      e.preventDefault();
      const dx = e.key === 'ArrowLeft' ? -step : e.key === 'ArrowRight' ? step : 0;
      const dy = e.key === 'ArrowUp' ? -step : e.key === 'ArrowDown' ? step : 0;
      if (e.shiftKey) boxes[sel] = { ...b, x2: clamp(b.x2 + dx, b.x1 + mw, 1), y2: clamp(b.y2 + dy, b.y1 + mh, 1) };
      else boxes[sel] = move(b, dx, dy);
    }
  }

  // ---- keyboard (also reachable by buttons and the box list)
  function onKey(e: KeyboardEvent) {
    const t = e.target as HTMLElement;
    if (t.closest('input, textarea, select, [role=dialog]') ) return;
    const mod = e.ctrlKey || e.metaKey;
    if (kbd && !mod && !(e.key === 'Enter' && t.closest('button, a'))) { kbdKey(e); return; }
    if (!mod && e.key.toLowerCase() === 'n') { e.preventDefault(); kbdStart(); return; }
    if (e.key === ' ') { space = true; e.preventDefault(); return; }
    if (mod && e.key.toLowerCase() === 's') { e.preventDefault(); void save(false); return; }
    if (mod && e.key === 'Enter') { e.preventDefault(); void save(true); return; }
    if (mod && e.key.toLowerCase() === 'z') { e.preventDefault(); e.shiftKey ? redo() : undo(); return; }
    if (mod && e.key.toLowerCase() === 'y') { e.preventDefault(); redo(); return; }
    if (mod && e.key.toLowerCase() === 'd') { e.preventDefault(); void copyPrev(); return; }
    if (mod) return;
    if (/^[1-9]$/.test(e.key)) { setClass(Number(e.key) - 1); return; }
    switch (e.key) {
      case 'Delete': case 'Backspace': removeSel(); e.preventDefault(); break;
      case 'Escape': sel = -1; break;
      case '0': fit(); break;
      case '+': case '=': zoomBtn(1.25); break;
      case '-': zoomBtn(0.8); break;
      case '?': help = !help; break;
      case ',': case '[': go(neighbours.prev); break;
      case '.': case ']': go(neighbours.next); break;
      case 'ArrowLeft': case 'ArrowRight': case 'ArrowUp': case 'ArrowDown': {
        if (sel < 0 || !img) return;
        e.preventDefault();
        const st = (e.shiftKey ? 10 : 1);
        const dx = e.key === 'ArrowLeft' ? -st / img.w : e.key === 'ArrowRight' ? st / img.w : 0;
        const dy = e.key === 'ArrowUp' ? -st / img.h : e.key === 'ArrowDown' ? st / img.h : 0;
        boxes[sel] = move(boxes[sel], dx, dy); commit(); break;
      }
    }
  }
  const onKeyUp = (e: KeyboardEvent) => { if (e.key === ' ') space = false; };
  const onBeforeUnload = (e: BeforeUnloadEvent) => { if (dirty) { writeDraft(); e.preventDefault(); e.returnValue = ''; } };

  // ---- save / review / revert
  async function save(review: boolean, unfreeze_reason = '') {
    if (saving || !ch) return;
    saving = true; err = ''; badIdx = [];
    try {
      if (!dirty && !isModel && !review && head) { saving = false; return; }
      if (!dirty && !isModel && review && head && head.status === 'saved') {
        await tapi.post(`/api/gt/images/${id}/review`, { version: head.version, ...(unfreeze_reason ? { unfreeze_reason } : {}) });
      } else {
        await tapi.post(`/api/gt/images/${id}/labels`, { boxes: JSON.parse(JSON.stringify(boxes)), base_version: baseVersion, challenge_id: ch.id, review, ...(unfreeze_reason ? { unfreeze_reason } : {}) });
      }
      clearDraft(); toast(tt(review ? 'label.saved_reviewed' : 'label.saved'));
      await refresh();
    } catch (e) { onSaveError(e, review); } finally { saving = false; }
  }
  function onSaveError(e: unknown, review: boolean) {
    if (e instanceof TErr && e.code === 'stale_base') { merge = { theirs: e.params.head, review }; return; }
    if (e instanceof TErr && e.code === 'final_locked') { unfreeze = { review }; return; }
    if (e instanceof TErr && e.code === 'bad_boxes') badIdx = (e.params.indices as number[]) ?? [];
    err = errText(e);
  }
  async function refresh() {
    const [i, l] = await Promise.all([tapi.get(`/api/gt/images/${id}`), tapi.get(`/api/gt/images/${id}/labels`)]);
    img = i.image; lab = l; boxes = JSON.parse(JSON.stringify(l.head?.boxes ?? [])); hist = new History(boxes); histTick++; dirty = false; sel = -1;
  }
  async function keepMine() {
    const m = merge; merge = null;
    if (!ch) return;
    saving = true;
    try {
      await tapi.post(`/api/gt/images/${id}/labels`, { boxes: JSON.parse(JSON.stringify(boxes)), base_version: m.theirs.version, challenge_id: ch.id, review: m.review });
      clearDraft(); toast(tt('label.saved_new_version')); await refresh();
    } catch (e) { onSaveError(e, m.review); } finally { saving = false; }
  }
  async function loadTheirs() {
    const m = merge; merge = null;
    await refresh(); toast(tt('label.loaded_theirs', { v: m.theirs.version }));
  }
  async function revert(v: number) {
    try { await tapi.post(`/api/gt/images/${id}/revert`, { to_version: v, base_version: baseVersion }); toast(tt('label.reverted', { v })); await refresh(); }
    catch (e) { if (e instanceof TErr && e.code === 'final_locked') err = errText(e); else onSaveError(e, false); }
  }
  async function transform(op: string) {
    try { await tapi.post(`/api/gt/images/${id}/transform`, { op, base_version: baseVersion }); toast(tt('label.transformed')); await refresh(); } catch (e) { err = errText(e); }
  }
  const NEED_REASON = new Set(['reject', 'quarantine', 'retire', 'unreview']);
  const NEXT: Record<string, string[]> = {
    inbox: ['start_labeling', 'reject', 'quarantine', 'retire'], labeling: ['submit_review', 'reject', 'quarantine', 'retire'],
    review: ['send_back', 'reject', 'quarantine', 'retire'], accepted: ['unreview', 'quarantine', 'retire', 'reject'],
    rejected: ['reconsider', 'quarantine', 'retire'], quarantine: ['release'], retired: ['restore'],
  };
  async function doStatus(action: string, reason = '') {
    await tapi.post(`/api/gt/images/${id}/status`, { action, reason });
    toast(tt(`label.status_done.${action}`)); await refresh();
  }
  async function pickStatus(action: string) {
    if (NEED_REASON.has(action)) statusAsk = action;
    else { try { await doStatus(action); } catch (e) { err = errText(e); } }
  }

  // ---- drawing
  function draw() {
    if (!canvas || !ready) return;
    const c = canvas.getContext('2d'); if (!c) return;
    const dpr = el.dpr;
    canvas.width = Math.round(el.w * dpr); canvas.height = Math.round(el.h * dpr);
    c.setTransform(dpr, 0, 0, dpr, 0, 0);
    c.clearRect(0, 0, el.w, el.h);
    if (image && img) {
      c.imageSmoothingQuality = 'high'; c.imageSmoothingEnabled = view.s < 3;
      c.drawImage(image, ox, oy, img.w * view.s, img.h * view.s);
    }
    const cs = getComputedStyle(canvas);
    const wait = cs.getPropertyValue('--wait').trim() || '#e9b949';
    boxes.forEach((b, i) => {
      const ci = Math.max(0, classes.findIndex((x) => x.key === b.k));
      const col = classColor(ci);
      const [x1, y1] = toScreen(view, b.x1, b.y1), [x2, y2] = toScreen(view, b.x2, b.y2);
      const isSel = i === sel;
      c.lineWidth = isSel ? 2.5 : 1.75;
      c.strokeStyle = badIdx.includes(i) ? '#ff6b6b' : col;
      c.setLineDash(isModel && !dirty ? [6, 4] : warnIdx.has(i) ? [3, 3] : []);
      c.fillStyle = col + '';
      c.save(); c.globalAlpha = isSel ? 0.22 : 0.1; c.fillRect(x1, y1, x2 - x1, y2 - y1); c.restore();
      c.strokeRect(x1, y1, x2 - x1, y2 - y1); c.setLineDash([]);
      const text = `${ci + 1 <= 9 ? ci + 1 + ' ' : ''}${classes[ci]?.name ?? b.k}`;
      c.font = '600 12px system-ui, sans-serif';
      const tw = c.measureText(text).width + 10;
      const ty = y1 - 18 < 0 ? y1 : y1 - 18;
      c.fillStyle = col; c.fillRect(x1, ty, tw, 18);
      c.fillStyle = '#0a1020'; c.fillText(text, x1 + 5, ty + 13);
      if (warnIdx.has(i)) { c.fillStyle = wait; c.beginPath(); c.arc(x2 - 6, y1 + 6, 4, 0, 7); c.fill(); }
      if (isSel) {
        c.fillStyle = '#fff'; c.strokeStyle = col; c.lineWidth = 1.5;
        for (const h of HANDLES) { const [hx, hy] = toScreen(view, ...handlePos(b, h)); c.beginPath(); c.rect(hx - 4, hy - 4, 8, 8); c.fill(); c.stroke(); }
      }
    });
  }
  $effect(() => {
    void [JSON.stringify(boxes), sel, zoom, ox, oy, el.w, el.h, el.dpr, imgTick, ready, badIdx.length, isModel, dirty];
    untrack(draw);
  });

  const wlabel = (w: { code: string; i: number; j?: number }) => tt(`label.qa.${w.code}`, { i: w.i + 1, j: (w.j ?? 0) + 1 });
  const verTone = (s: string) => (s === 'reviewed' || s === 'frozen' ? 'ok' : s === 'saved' ? 'accent' : 'grey');
  const imgWarns = $derived((img?.warnings ?? []) as { code: string }[]);
  const canUndo = $derived.by(() => { void histTick; return hist.canUndo; });
  const canRedo = $derived.by(() => { void histTick; return hist.canRedo; });
  const more = $derived(img ? NEXT[img.status] ?? [] : []);
  const listQuery = $derived(query.toString() ? `?${query}` : '');
</script>

<svelte:window onkeydown={onKey} onkeyup={onKeyUp} onbeforeunload={onBeforeUnload} />

<div class="page lb">
  <div class="top">
    <a class="btn ghost sm" href="/c/{slug}/data{listQuery}" use:link onclick={(e) => { if (dirty) { e.preventDefault(); leaveTo = `/c/${slug}/data${listQuery}`; } }}><Icon name="chevron-left" size={15} />{tt('label.back')}</a>
    <h1 class="num">#{id}</h1>
    {#if img}<span class="chip {img.status === 'accepted' ? 'ok' : 'accent'}">{tt(`status.${img.status}`)}</span>{/if}
    {#if reviewed}<span class="chip ok"><Icon name="check" size={12} />{tt('label.reviewed')}</span>{:else if head && !isModel}<span class="chip wait">{tt('label.unreviewed')}</span>{/if}
    {#if isModel}<span class="chip accent" data-tip={tt('label.model_hint')}><Icon name="sparkles" size={12} />{tt('label.model')}</span>{/if}
    {#if dirty}<span class="chip wait">{tt('label.unsaved')}</span>{/if}
    <span class="spacer"></span>
    {#if neighbours.n}<span class="faint num">{tt('label.pos', { i: neighbours.pos, n: neighbours.n })}</span>{/if}
    <button class="icon-btn" disabled={!neighbours.prev} onclick={() => go(neighbours.prev)} aria-label={tt('label.prev')} data-tip="{tt('label.prev')} ,"><Icon name="chevron-left" /></button>
    <button class="icon-btn" disabled={!neighbours.next} onclick={() => go(neighbours.next)} aria-label={tt('label.next')} data-tip="{tt('label.next')} ."><Icon name="chevron-right" /></button>
    <button class="icon-btn" onclick={() => (help = true)} aria-label={tt('label.keys')} data-tip="{tt('label.keys')} ?"><Icon name="keyboard" /></button>
  </div>

  {#if phone}<p class="t-info"><Icon name="monitor" size={14} /> {tt('label.use_computer')}</p>{/if}
  {#if loadErr}<p class="t-err" role="alert">{loadErr}</p>{/if}
  {#if draft}
    <div class="t-warn row2" role="status"><span class="grow">{tt('label.draft', { at: hhmm(draft.at) })}</span>
      <button class="btn sm" onclick={restoreDraft}>{tt('label.draft_restore')}</button><button class="btn sm ghost" onclick={clearDraft}>{tt('label.draft_drop')}</button></div>
  {/if}
  {#if isModel && !dirty}<p class="t-info"><Icon name="sparkles" size={14} /> {tt('label.model_hint')}</p>{/if}

  <div class="bench">
    <div class="stage glass">
      <div class="tools" role="toolbar" aria-label={tt('label.tools')}>
        <button class="icon-btn" disabled={!canUndo} onclick={undo} aria-label={tt('label.undo')} data-tip="{tt('label.undo')} Ctrl+Z"><Icon name="undo-2" size={17} /></button>
        <button class="icon-btn" disabled={!canRedo} onclick={redo} aria-label={tt('label.redo')} data-tip="{tt('label.redo')} Ctrl+Shift+Z"><Icon name="redo-2" size={17} /></button>
        <button class="icon-btn" disabled={sel < 0} onclick={removeSel} aria-label={tt('label.delete')} data-tip="{tt('label.delete')} Del"><Icon name="trash" size={17} /></button>
        <span class="sep"></span>
        <button class="icon-btn" onclick={() => zoomBtn(0.8)} aria-label={tt('label.zoom_out')} data-tip="{tt('label.zoom_out')} −"><Icon name="zoom-out" size={17} /></button>
        <span class="num faint zl">{Math.round(zoom * 100)}%</span>
        <button class="icon-btn" onclick={() => zoomBtn(1.25)} aria-label={tt('label.zoom_in')} data-tip="{tt('label.zoom_in')} +"><Icon name="zoom-in" size={17} /></button>
        <button class="icon-btn" onclick={fit} aria-label={tt('label.fit')} data-tip="{tt('label.fit')} 0"><Icon name="maximize" size={17} /></button>
        <span class="sep"></span>
        <button class="icon-btn" class:on={kbd} disabled={!ready || kbd} onclick={kbdStart} aria-label={tt('label.kbd_draw')} data-tip="{tt('label.kbd_draw')} N"><Icon name="square-dashed" size={17} /></button>
        <button class="icon-btn" disabled={!neighbours.prev && !neighbours.next} onclick={copyPrev} aria-label={tt('label.copy_prev')} data-tip="{tt('label.copy_prev')} Ctrl+D"><Icon name="copy-plus" size={17} /></button>
      </div>
      <div class="cv" bind:this={wrap}>
        {#if !ready && !loadErr}<div class="ph"><Skeleton w="100%" h="100%" r="0" /></div>{/if}
        <!-- svelte-ignore a11y_no_noninteractive_element_interactions, a11y_no_noninteractive_tabindex -->
        <canvas bind:this={canvas} tabindex="0"  style:cursor={space ? 'grab' : hover} style:width="{el.w}px" style:height="{el.h}px" aria-label={tt('label.canvas', { n: boxes.length })} aria-keyshortcuts="N" 
          onpointerdown={onDown} onpointermove={onMove} onpointerup={onUp} onpointercancel={onUp} onwheel={onWheel} oncontextmenu={(e) => e.preventDefault()}></canvas>
      </div>
      {#if kbd}<p class="t-info" role="status"><Icon name="square-dashed" size={14} /> {tt('label.kbd_hint')}</p>{/if}
      <div class="classes" role="group" aria-label={tt('label.classes')}>
        {#each classes as c, i (c.key)}
          <button class="cls" class:on={cur === i} aria-pressed={cur === i} style:--c={classColor(i)} onclick={() => setClass(i)}>
            {#if i < 9}<span class="t-kbd">{i + 1}</span>{/if}{c.name ?? c.key}
          </button>
        {/each}
        {#if !classes.length}<span class="faint">{tt('label.no_classes')}</span>{/if}
      </div>
    </div>

    <aside class="side">
      <div class="acts glass t-card">
        <button class="btn primary" disabled={saving || (!dirty && !isModel && !!head)} onclick={() => save(false)}><Icon name="save" size={15} />{tt('label.save')}</button>
        <button class="btn" disabled={saving || reviewed && !dirty} onclick={() => save(true)} data-tip={tt('label.review_hint')}><Icon name="check-check" size={15} />{tt('label.review')}</button>
        {#if isTeacher}
          <button class="btn" disabled={!ready || dirty || !!head || pre?.state === 'running'} onclick={prelabel} data-tip={head ? tt('label.prelabel_has_labels') : tt('label.prelabel_note')}><Icon name="sparkles" size={15} />{tt('label.prelabel')}</button>
        {/if}
        <Popover align="end" label={tt('label.more')}>
          {#snippet trigger()}<span class="btn ghost"><Icon name="ellipsis" size={16} /></span>{/snippet}
          {#snippet children(close)}
            {#each more as a (a)}<button class="mi" onclick={() => { close(); void pickStatus(a); }}>{tt(`label.status.${a}`)}</button>{/each}
            {#if head && !dirty}
              <hr />
              {#each ['flip_h', 'flip_v', 'rot90', 'rot180', 'rot270'] as op (op)}<button class="mi" onclick={() => { close(); void transform(op); }}>{tt(`label.op.${op}`)}</button>{/each}
              {#if img?.exif_orientation > 1}<button class="mi" onclick={() => { close(); void transform('exif'); }}>{tt('label.op.exif')}</button>{/if}
            {/if}
          {/snippet}
        </Popover>
        {#if pre}
          <div class="pre" role="status">
            {#if pre.state === 'running'}<p class="t-info"><Icon name="timer" size={14} /> {tt('label.prelabel_running')}</p>
            {:else if pre.state === 'nothing'}<p class="t-info"><Icon name="info" size={14} /> {tt('label.prelabel_nothing')}</p>
            {:else}
              <p class="t-err" role="alert">{pre.msg ?? tt('label.prelabel_failed', { why: tt(`category.${pre.category}`) })} {tt('label.prelabel_none_written')}</p>
              <button class="btn sm" onclick={prelabel}><Icon name="refresh-cw" size={14} />{tt('label.prelabel_retry')}</button>
            {/if}
          </div>
        {/if}
        {#if err}<p class="t-err" role="alert">{err}</p>{/if}
        {#if badIdx.length}<p class="t-err">{tt('label.bad_boxes', { n: badIdx.length })}</p>{/if}
      </div>

      <section class="t-card glass" aria-label={tt('label.boxes')}>
        <header><h2>{tt('label.boxes')} <span class="faint num">{boxes.length}</span></h2></header>
        {#if !boxes.length}<p class="t-note">{tt('label.no_boxes')}</p>{/if}
        <ul class="t-list bl">
          {#each boxes as b, i (i)}
            <li class:on={i === sel}>
              <button class="pick" onclick={() => (sel = i)} aria-label={tt('label.select_box', { n: i + 1 })} aria-pressed={i === sel}><span class="dot" style:background={classColor(Math.max(0, classes.findIndex((c) => c.key === b.k)))}></span><b class="num">{i + 1}</b></button>
              <select class="input sm" value={b.k} onchange={(e) => { boxes[i].k = e.currentTarget.value; commit(); }} aria-label={tt('label.class_of', { n: i + 1 })}>
                {#each classes as c (c.key)}<option value={c.key}>{c.name ?? c.key}</option>{/each}
              </select>
              <button class="icon-btn sm" onclick={() => { sel = i; removeSel(); }} aria-label={tt('label.delete_box', { n: i + 1 })}><Icon name="x" size={14} /></button>
            </li>
          {/each}
        </ul>
        {#if local.length}
          <div class="t-warn qa"><b>{tt('label.qa')}</b>
            <ul class="w">{#each local as w (w.i + w.code + (w.j ?? ''))}<li><button class="lnk" onclick={() => (sel = w.i)}>{wlabel(w)}</button></li>{/each}</ul>
          </div>
        {/if}
        {#if imgWarns.length}<div class="t-chips">{#each imgWarns as w, i (i)}<span class="chip wait">{tt(`warn.${w.code}`)}</span>{/each}</div>{/if}
      </section>

      <section class="t-card glass" aria-label={tt('label.versions')}>
        <header><h2>{tt('label.versions')}</h2></header>
        <ul class="t-list vl">
          {#each [...(lab?.versions ?? [])].reverse() as v (v.version)}
            <li><span class="num">v{v.version}</span><span class="chip {verTone(v.status)}">{tt(`label.vs.${v.status}`)}</span><span class="faint num bn" data-tip={tt('images.boxes')}>{v.n_boxes}<Icon name="square-dashed" size={12} /></span>
              <span class="faint grow ellipsis" title={v.note}>{v.author_kind === 'model' ? tt('label.model') : dayTime(v.created_at)}</span>
              {#if v.version !== head?.version}<button class="btn sm ghost" disabled={dirty} data-tip={dirty ? tt('label.revert_dirty') : undefined} onclick={() => revert(v.version)}><Icon name="rotate-ccw" size={13} />{tt('label.revert')}</button>{/if}</li>
          {:else}<li class="faint">{tt('label.no_versions')}</li>{/each}
        </ul>
      </section>
    </aside>
  </div>
</div>

{#if merge}
  <Modal title={tt('label.merge_title')} onclose={() => (merge = null)}>
    <p>{tt('label.merge_text', { v: merge.theirs.version })}</p>
    <div class="t-tiles"><div class="t-tile"><b>{boxes.length}</b><span>{tt('label.merge_mine')}</span></div><div class="t-tile"><b>{merge.theirs.boxes.length}</b><span>{tt('label.merge_theirs')}</span></div></div>
    {#snippet footer()}
      <button class="btn ghost" onclick={() => (merge = null)}>{tt('common.cancel')}</button>
      <button class="btn" onclick={loadTheirs}>{tt('label.merge_load')}</button>
      <button class="btn primary" onclick={keepMine}>{tt('label.merge_keep')}</button>
    {/snippet}
  </Modal>
{/if}
{#if unfreeze}
  <Confirm title={tt('label.unfreeze_title')} text={tt('label.unfreeze_text')} reason danger action={tt('label.save')} run={async (v) => { await save(unfreeze!.review, v.reason); }} onclose={() => (unfreeze = null)} />
{/if}
{#if statusAsk}
  <Confirm title={tt(`label.status.${statusAsk}`)} text={tt(`label.status_text.${statusAsk}`)} reason danger={statusAsk === 'reject'} run={async (v) => { await doStatus(statusAsk!, v.reason); }} onclose={() => (statusAsk = null)} />
{/if}
{#if leaveTo}
  <Modal title={tt('label.leave_title')} onclose={() => (leaveTo = null)}>
    <p>{tt('label.leave_text')}</p>
    {#snippet footer()}
      <button class="btn ghost" onclick={() => (leaveTo = null)}>{tt('common.cancel')}</button>
      <button class="btn" onclick={() => { const to = leaveTo!; leaveTo = null; dirty = false; navigate(to); }}>{tt('label.leave_discard')}</button>
      <button class="btn primary" onclick={async () => { const to = leaveTo!; leaveTo = null; await save(false); if (!dirty) navigate(to); }}>{tt('label.leave_save')}</button>
    {/snippet}
  </Modal>
{/if}
{#if help}
  <Modal title={tt('label.keys')} onclose={() => (help = false)}>
    <ul class="t-list">
      {#each ['draw', 'move', 'pan', 'zoom', 'class', 'delete', 'undo', 'save', 'review', 'copy', 'nav', 'nudge', 'fit', 'help'] as k (k)}
        <li><span class="grow">{tt(`label.k.${k}`)}</span><span class="t-kbd">{tt(`label.kk.${k}`)}</span></li>
      {/each}
    </ul>
  </Modal>
{/if}

<style>
  .lb { gap: 12px; }
  .top { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; } .top h1 { font-size: 1.2rem; }
  .row2 { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; } .row2 .grow { flex: 1 1 200px; }
  .bench { display: grid; grid-template-columns: minmax(0, 1fr) 320px; gap: 14px; align-items: start; }
  .stage { padding: 8px; display: flex; flex-direction: column; gap: 8px; min-width: 0; position: sticky; top: calc(var(--header-h) + 8px); }
  .tools { display: flex; align-items: center; gap: 2px; flex-wrap: wrap; }
  .tools .icon-btn { width: 32px; height: 32px; } .tools .icon-btn:disabled { opacity: 0.35; cursor: default; }
  .sep { width: 1px; height: 20px; background: var(--border); margin: 0 6px; } .zl { min-width: 3.2rem; text-align: center; font-size: 0.82rem; }
  .cv { position: relative; height: clamp(300px, calc(100dvh - var(--header-h) - 230px), 760px); border-radius: var(--radius-md); overflow: hidden; background: color-mix(in srgb, var(--s0) 80%, #000); border: 1px solid var(--border); touch-action: none; }
  .cv canvas { display: block; touch-action: none; outline: none; } .cv canvas:focus-visible { outline: 2px solid var(--accent-3); outline-offset: -3px; } .ph { position: absolute; inset: 0; }
  .classes { display: flex; gap: 6px; flex-wrap: wrap; }
  .cls { all: unset; cursor: pointer; display: inline-flex; align-items: center; gap: 7px; padding: 4px 10px; border-radius: var(--radius-pill); border: 1px solid var(--border-strong); color: var(--t2); font-size: 0.88rem; font-weight: 560; box-shadow: inset 3px 0 0 var(--c); transition: background var(--d1), color var(--d1); }
  .cls:hover { color: var(--t1); background: var(--s2); } .cls.on { background: var(--s3); color: var(--t1); border-color: var(--c); } .cls:focus-visible { outline: 2px solid var(--accent-3); outline-offset: 1px; }
  .side { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
  .side > :has(:global([aria-expanded='true'])) { position: relative; z-index: 20; }
  .pre { flex: 1 1 100%; display: flex; flex-direction: column; align-items: flex-start; gap: 6px; }
  .acts { flex-direction: row; flex-wrap: wrap; align-items: center; gap: 8px; } .acts .t-err { flex: 1 1 100%; }
  .bl { max-height: 220px; overflow: auto; } .bl li { padding: 4px 6px; flex-wrap: nowrap; gap: 6px; } .bl li.on { border-color: var(--accent-3); background: var(--accent-1); }
  .pick { all: unset; cursor: pointer; display: inline-flex; align-items: center; gap: 6px; padding: 2px 4px; border-radius: 6px; } .pick:focus-visible { outline: 2px solid var(--accent-3); }
  .dot { width: 10px; height: 10px; border-radius: 3px; } .input.sm { min-height: 28px; padding: 2px 6px; font-size: 0.88rem; flex: 1; min-width: 0; }
  .icon-btn.sm { width: 26px; height: 26px; }
  .vl li { flex-wrap: nowrap; gap: 8px; padding: 6px 10px; font-size: 0.9rem; } .vl .bn { display: inline-flex; align-items: center; gap: 3px; } .vl .btn { margin-left: auto; flex: none; }
  .qa .w { margin: 4px 0 0; padding-left: 1.1rem; } .lnk { all: unset; cursor: pointer; text-decoration: underline; text-underline-offset: 3px; } .lnk:focus-visible { outline: 2px solid var(--accent-3); }
  .mi { all: unset; display: block; width: 100%; box-sizing: border-box; padding: 8px 12px; border-radius: var(--radius-sm); cursor: pointer; color: var(--t1); font-size: 0.92rem; } .mi:hover, .mi:focus-visible { background: var(--accent-1); } hr { border: 0; border-top: 1px solid var(--border); margin: 4px 0; }
  @media (max-width: 1000px) { .bench { grid-template-columns: minmax(0, 1fr); } .stage { position: static; } .cv { height: clamp(260px, 58dvh, 560px); } }
</style>
