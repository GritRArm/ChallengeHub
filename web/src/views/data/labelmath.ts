/** File: labelmath.ts
 *  What: Geometry and bookkeeping for the labeling tool: boxes are fractions 0..1 of the stored image (same as the server),
 *        the view maps them to screen pixels. Hit tests, resize handles, local QA checks, undo history.
 *  API data: None.
 */
export interface Box { k: string; x1: number; y1: number; x2: number; y2: number }
export interface View { ox: number; oy: number; s: number; iw: number; ih: number }   // image px -> screen px: sx = ox + nx*iw*s
export type Handle = 'nw' | 'n' | 'ne' | 'e' | 'se' | 's' | 'sw' | 'w';
export const HANDLES: Handle[] = ['nw', 'n', 'ne', 'e', 'se', 's', 'sw', 'w'];

export const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));
export const toScreen = (v: View, nx: number, ny: number): [number, number] => [v.ox + nx * v.iw * v.s, v.oy + ny * v.ih * v.s];
export const toNorm = (v: View, sx: number, sy: number): [number, number] => [(sx - v.ox) / (v.iw * v.s), (sy - v.oy) / (v.ih * v.s)];

export function handlePos(b: Box, h: Handle): [number, number] {
  const mx = (b.x1 + b.x2) / 2, my = (b.y1 + b.y2) / 2;
  return [h.includes('w') ? b.x1 : h.includes('e') ? b.x2 : mx, h.includes('n') ? b.y1 : h.includes('s') ? b.y2 : my];
}

/** Which resize handle of the selected box is under the pointer (screen px), if any. */
export function handleAt(b: Box, v: View, sx: number, sy: number, tol = 9): Handle | null {
  for (const h of HANDLES) {
    const [px, py] = toScreen(v, ...handlePos(b, h));
    if (Math.abs(px - sx) <= tol && Math.abs(py - sy) <= tol) return h;
  }
  return null;
}

/** Smallest box that contains the point, so a small box inside a big one stays reachable. */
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

/** Session undo/redo: snapshots of the whole box list (a few hundred bytes each). */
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
  get canUndo() { return this.at > 0; }
  get canRedo() { return this.at < this.stack.length - 1; }
  undo(): Box[] | null { return this.canUndo ? JSON.parse(this.stack[--this.at]) : null; }
  redo(): Box[] | null { return this.canRedo ? JSON.parse(this.stack[++this.at]) : null; }
}

export const sameBoxes = (a: Box[], b: Box[]) => JSON.stringify(a) === JSON.stringify(b);
export const classColor = (i: number) => `hsl(${(i * 53 + 168) % 360} 72% 60%)`;
