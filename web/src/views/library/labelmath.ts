/** File: labelmath.ts
 *  What: Geometry and bookkeeping for the labeling window. Boxes are fractions 0..1 of the stored image (same as the
 *        server); a view maps them to screen pixels. Nine handles per box (4 corners, 4 edge middles, 1 centre = move),
 *        the magnetic "nearest handle within N px" test, topmost-smallest hit test, local QA checks, per-image undo history,
 *        fixed class colours and the smooth camera (zoom about a point, eased every frame).
 *  API data: None.
 */
export interface Box { k: string; x1: number; y1: number; x2: number; y2: number }
export interface View { ox: number; oy: number; s: number; iw: number; ih: number }   // image px -> screen px: sx = ox + nx*iw*s
export type Handle = 'nw' | 'n' | 'ne' | 'e' | 'se' | 's' | 'sw' | 'w' | 'c';
/** Drawing order: edges and corners first, the centre last (it is the "move" handle). */
export const HANDLES: Handle[] = ['nw', 'n', 'ne', 'e', 'se', 's', 'sw', 'w', 'c'];
/** The screen distance (px) inside which the nearest handle of the selected box "catches" the cursor. */
export const MAGNET_PX = 14;
/** Smallest new box: both sides at least this many screen px while drawing, and this many image px. */
export const MIN_DRAW_SCREEN = 6;
export const MIN_DRAW_IMAGE = 3;

export const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));
export const toScreen = (v: View, nx: number, ny: number): [number, number] => [v.ox + nx * v.iw * v.s, v.oy + ny * v.ih * v.s];
export const toNorm = (v: View, sx: number, sy: number): [number, number] => [(sx - v.ox) / (v.iw * v.s), (sy - v.oy) / (v.ih * v.s)];

export function handlePos(b: Box, h: Handle): [number, number] {
  const mx = (b.x1 + b.x2) / 2, my = (b.y1 + b.y2) / 2;
  if (h === 'c') return [mx, my];
  return [h.includes('w') ? b.x1 : h.includes('e') ? b.x2 : mx, h.includes('n') ? b.y1 : h.includes('s') ? b.y2 : my];
}

/** The handle of box `b` nearest to the pointer (screen px) if it is within `reach` px, else null. Corners and edges
 *  win a tie against the centre so a small box can still be resized. */
export function nearestHandle(b: Box, v: View, sx: number, sy: number, reach = MAGNET_PX): Handle | null {
  let best: Handle | null = null, bd = Infinity;
  for (const h of HANDLES) {
    const [px, py] = toScreen(v, ...handlePos(b, h));
    const d = Math.hypot(px - sx, py - sy) + (h === 'c' ? 3 : 0);
    if (d <= reach + (h === 'c' ? 3 : 0) && d < bd) { bd = d; best = h; }
  }
  return best;
}

/** CSS cursor that matches a handle. */
export const handleCursor = (h: Handle): string =>
  h === 'c' ? 'move' : h === 'n' || h === 's' ? 'ns-resize' : h === 'e' || h === 'w' ? 'ew-resize' : h === 'nw' || h === 'se' ? 'nwse-resize' : 'nesw-resize';

/** The topmost smallest box that contains the point (ties: the one drawn later, i.e. on top). */
export function boxAt(boxes: Box[], nx: number, ny: number): number {
  let best = -1, area = Infinity;
  boxes.forEach((b, i) => {
    if (nx >= b.x1 && nx <= b.x2 && ny >= b.y1 && ny <= b.y2) {
      const a = (b.x2 - b.x1) * (b.y2 - b.y1);
      if (a <= area) { area = a; best = i; }
    }
  });
  return best;
}

export function resize(o: Box, h: Handle, nx: number, ny: number): Box {
  const b = { ...o };
  nx = clamp(nx, 0, 1); ny = clamp(ny, 0, 1);
  if (h.includes('w')) b.x1 = nx; if (h.includes('e')) b.x2 = nx;
  if (h.includes('n')) b.y1 = ny; if (h.includes('s')) b.y2 = ny;
  return norm(b);
}
export function norm(b: Box): Box {
  return { k: b.k, x1: Math.min(b.x1, b.x2), y1: Math.min(b.y1, b.y2), x2: Math.max(b.x1, b.x2), y2: Math.max(b.y1, b.y2) };
}
export function move(o: Box, dx: number, dy: number): Box {
  dx = clamp(dx, -o.x1, 1 - o.x2); dy = clamp(dy, -o.y1, 1 - o.y2);
  return { k: o.k, x1: o.x1 + dx, y1: o.y1 + dy, x2: o.x2 + dx, y2: o.y2 + dy };
}

export function iou(a: Box, b: Box): number {
  const iw = Math.min(a.x2, b.x2) - Math.max(a.x1, b.x1), ih = Math.min(a.y2, b.y2) - Math.max(a.y1, b.y1);
  if (iw <= 0 || ih <= 0) return 0;
  const inter = iw * ih, ua = (a.x2 - a.x1) * (a.y2 - a.y1) + (b.x2 - b.x1) * (b.y2 - b.y1) - inter;
  return ua > 0 ? inter / ua : 0;
}

export interface Warn { i: number; j?: number; code: string; px?: number }
/** Same rules as the server (D-44): under 2 px cannot be scored, under 8 px is tiny, IoU >= 0.9 is a duplicate. */
export function qa(boxes: Box[], w: number, h: number): Warn[] {
  const out: Warn[] = [];
  boxes.forEach((b, i) => {
    const px = Math.min((b.x2 - b.x1) * w, (b.y2 - b.y1) * h);
    if (px < 2) out.push({ i, code: 'too_small', px: Math.round(px) });
    else if (px < 8) out.push({ i, code: 'tiny_box', px: Math.round(px) });
    for (let j = 0; j < i; j++) if (iou(boxes[j], b) >= 0.9) out.push({ i, j, code: boxes[j].k === b.k ? 'duplicate_box' : 'conflicting_classes' });
  });
  return out;
}

/** Undo/redo for one image: snapshots of the whole box list (a few hundred bytes each). */
export class History {
  private stack: string[] = [];
  private at = -1;
  constructor(first: Box[]) { this.reset(first); }
  reset(b: Box[]) { this.stack = [JSON.stringify(b)]; this.at = 0; }
  push(b: Box[]) {
    const s = JSON.stringify(b);
    if (s === this.stack[this.at]) return;
    this.stack = this.stack.slice(0, this.at + 1); this.stack.push(s);
    if (this.stack.length > 120) this.stack.shift();
    this.at = this.stack.length - 1;
  }
  current(): Box[] { return JSON.parse(this.stack[this.at]); }
  get canUndo() { return this.at > 0; }
  get canRedo() { return this.at < this.stack.length - 1; }
  undo(): Box[] | null { return this.canUndo ? JSON.parse(this.stack[--this.at]) : null; }
  redo(): Box[] | null { return this.canRedo ? JSON.parse(this.stack[++this.at]) : null; }
}

export const sameBoxes = (a: Box[], b: Box[]) => JSON.stringify(a) === JSON.stringify(b);

/** Class colours are fixed per index (the same class is the same colour on every image, in every theme). */
const PALETTE = ['#F25C54', '#F2C14E', '#5BA8F5', '#3DD68C', '#B58CFF', '#FF9A3C', '#2DD4BF', '#FF7EB6', '#A3E635'];
export const classColor = (i: number): string => (i < PALETTE.length ? PALETTE[i] : `hsl(${(i * 47 + 20) % 360} 75% 62%)`);

// ------------------------------------------------------------------------------------------------ camera
/** Zoom 1 = the whole image fits the window. */
export const ZOOM_MIN = 0.6, ZOOM_MAX = 48;

/** Where the camera is (current) and where it is going (target). `anchor` pins an image point to a screen point
 *  while zooming, so the picture grows around the cursor at every frame, not only at the end. */
export interface Cam { z: number; ox: number; oy: number }
export interface Anchor { sx: number; sy: number; px: number; py: number }     // px,py: image pixels under the cursor

/** One animation step. Exponential smoothing (time constant ~70 ms) is frame-rate independent. Returns true while still moving. */
export function stepCam(cam: Cam, target: Cam, anchor: Anchor | null, base: number, dtMs: number): boolean {
  const k = 1 - Math.exp(-dtMs / 70);
  const lz = Math.log(cam.z), lt = Math.log(target.z);
  const nz = Math.exp(lz + (lt - lz) * k);
  if (anchor) {
    cam.z = nz; cam.ox = anchor.sx - anchor.px * base * nz; cam.oy = anchor.sy - anchor.py * base * nz;
  } else {
    cam.z = nz; cam.ox += (target.ox - cam.ox) * k; cam.oy += (target.oy - cam.oy) * k;
  }
  const done = Math.abs(Math.log(cam.z / target.z)) < 0.0015 && (anchor || (Math.abs(cam.ox - target.ox) < 0.3 && Math.abs(cam.oy - target.oy) < 0.3));
  if (done) {
    cam.z = target.z;
    if (anchor) { cam.ox = anchor.sx - anchor.px * base * cam.z; cam.oy = anchor.sy - anchor.py * base * cam.z; } else { cam.ox = target.ox; cam.oy = target.oy; }
  }
  return !done;
}

/** Keep the image from being lost: at least `keep` px of it stays inside a window of w*h. */
export function clampOffset(ox: number, oy: number, iw: number, ih: number, s: number, w: number, h: number, keep = 80): [number, number] {
  return [clamp(ox, keep - iw * s, w - keep), clamp(oy, keep - ih * s, h - keep)];
}
