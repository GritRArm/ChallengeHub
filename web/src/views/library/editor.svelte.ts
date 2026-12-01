/** File: editor.svelte.ts
 *  What: The editing state of the labeling window for ONE image at a time: the image and its label versions, the boxes,
 *        undo/redo (one history per image for the whole session), the unsaved flag, drafts in localStorage (D-38), save with the
 *        409 merge (D-36) and the "unfreeze" ask (D-40), review, revert, transform, status change. The canvas draws from it and
 *        the window (LabelModal) drives it. Image details are cached so the next picture opens at once.
 *  API data: GET /api/gt/images/<id>, GET/POST /api/gt/images/<id>/labels, POST .../review, .../revert, .../transform, .../status,
 *            GET /api/gt/blob/<sha>.
 */
import { tapi, TErr, blobUrl, errText } from '../../lib/api/teacher';
import { toast } from '../../lib/toast.svelte';
import { tt } from '../../lib/teacherTexts.svelte';
import { History, sameBoxes, type Box } from './labelmath';

const clone = <T>(v: T): T => JSON.parse(JSON.stringify(v));
type Detail = { image: any; bitmap: HTMLImageElement | null };

export class Editor {
  id = $state(0);
  img = $state<any>(null);                      // the image row (w, h, sha, status, warnings, ...)
  lab = $state<any>(null);                      // {head, reviewed, versions}
  boxes = $state<Box[]>([]);
  image = $state.raw<HTMLImageElement | null>(null);
  ready = $state(false);
  loadErr = $state('');
  sel = $state(-1);
  dirty = $state(false);
  saving = $state(false);
  err = $state('');
  badIdx = $state<number[]>([]);
  draft = $state<{ boxes: Box[]; at: number } | null>(null);
  merge = $state<any>(null);
  unfreeze = $state<null | { review: boolean }>(null);
  /** Bumped after every change of boxes or image so the canvas knows to redraw. */
  rev = $state(0);
  histTick = $state(0);
  /** The challenge whose classes are in use (boxes are checked against it by the server). */
  challengeId = 0;
  classKeys: string[] = [];

  private hist = new History([]);
  private hists = new Map<number, History>();
  private cache = new Map<number, Promise<Detail>>();
  private gen = 0;

  head = $derived(this.lab?.head ?? null);
  baseVersion = $derived<number | null>(this.head ? this.head.version : null);
  isModel = $derived(this.head?.author_kind === 'model');
  reviewed = $derived(this.head?.status === 'reviewed' || this.head?.status === 'frozen');
  canUndo = $derived.by(() => { void this.histTick; return this.hist.canUndo; });
  canRedo = $derived.by(() => { void this.histTick; return this.hist.canRedo; });

  // ---- loading
  /** Fetch the image row and decode the picture; cached per id. */
  private detail(id: number): Promise<Detail> {
    let p = this.cache.get(id);
    if (!p) {
      p = (async () => {
        const r = await tapi.get(`/api/gt/images/${id}`);
        const bitmap = await new Promise<HTMLImageElement | null>((res) => {
          const im = new Image(); im.onload = () => res(im); im.onerror = () => res(null); im.src = blobUrl(r.image.sha);
        });
        return { image: r.image, bitmap };
      })();
      p.catch(() => this.cache.delete(id));
      this.cache.set(id, p);
      if (this.cache.size > 8) this.cache.delete(this.cache.keys().next().value as number);
    }
    return p;
  }
  /** Warm the cache for a neighbour so ← / → feels instant. */
  prefetch(id: number | undefined) { if (id && id !== this.id) void this.detail(id).catch(() => {}); }

  async load(id: number): Promise<void> {
    const gen = ++this.gen;
    this.id = id; this.ready = false; this.loadErr = ''; this.sel = -1; this.badIdx = []; this.err = ''; this.merge = null; this.unfreeze = null;
    try {
      const [d, l] = await Promise.all([this.detail(id), tapi.get(`/api/gt/images/${id}/labels`)]);
      if (gen !== this.gen) return;
      this.img = d.image; this.lab = l; this.image = d.bitmap;
      this.boxes = clone(l.head?.boxes ?? []);
      const kept = this.hists.get(id);
      if (kept && sameBoxes(kept.current(), this.boxes)) this.hist = kept;
      else { this.hist = new History(this.boxes); this.hists.set(id, this.hist); }
      this.histTick++; this.dirty = false;
      const dr = this.readDraft();
      this.draft = dr && !sameBoxes(dr.boxes, this.boxes) ? dr : null;
      this.ready = true; this.rev++;
    } catch (e) { if (gen === this.gen) this.loadErr = errText(e); }
  }

  /** Reload the current image after a save, keeping the undo history of this session. */
  async refresh(resetHistory = true): Promise<void> {
    this.cache.delete(this.id);
    const [d, l] = await Promise.all([this.detail(this.id), tapi.get(`/api/gt/images/${this.id}/labels`)]);
    this.img = d.image; this.lab = l; this.image = d.bitmap;
    this.boxes = clone(l.head?.boxes ?? []);
    if (resetHistory) { this.hist = new History(this.boxes); this.hists.set(this.id, this.hist); }
    this.histTick++; this.dirty = false; this.sel = -1; this.rev++;
  }

  // ---- history
  touch() { this.rev++; }
  commit() { this.hist.push(this.boxes); this.histTick++; this.dirty = !sameBoxes(this.boxes, this.lab?.head?.boxes ?? []); this.rev++; }
  undo() { const b = this.hist.undo(); if (b) { this.boxes = b; this.sel = -1; this.histTick++; this.dirty = !sameBoxes(b, this.lab?.head?.boxes ?? []); this.rev++; } }
  redo() { const b = this.hist.redo(); if (b) { this.boxes = b; this.sel = -1; this.histTick++; this.dirty = !sameBoxes(b, this.lab?.head?.boxes ?? []); this.rev++; } }
  remove(i: number) { if (i >= 0 && i < this.boxes.length) { this.boxes.splice(i, 1); this.sel = -1; this.commit(); } }
  removeSel() { this.remove(this.sel); }
  setBoxClass(i: number, key: string) { if (this.boxes[i] && this.boxes[i].k !== key) { this.boxes[i].k = key; this.commit(); } }

  // ---- drafts (D-38)
  private dkey = () => `chub.draft.${this.id}`;
  readDraft(): { boxes: Box[]; at: number } | null { try { return JSON.parse(localStorage.getItem(this.dkey()) || 'null'); } catch { return null; } }
  writeDraft() { try { if (this.dirty && this.ready) localStorage.setItem(this.dkey(), JSON.stringify({ boxes: this.boxes, base: this.baseVersion, at: Date.now() })); } catch { /* optional */ } }
  clearDraft() { try { localStorage.removeItem(this.dkey()); } catch { /* optional */ } this.draft = null; }
  restoreDraft() { if (!this.draft) return; this.boxes = clone(this.draft.boxes); this.draft = null; this.sel = -1; this.commit(); }

  // ---- save / review (D-36, D-40, D-42)
  /** True when the picture now has a saved version for what is on screen. */
  async save(review: boolean, unfreezeReason = ''): Promise<boolean> {
    if (this.saving || !this.ready) return false;
    this.saving = true; this.err = ''; this.badIdx = [];
    try {
      if (!this.dirty && !this.isModel && !review && this.head) return true;
      if (!this.dirty && !this.isModel && review && this.head && this.head.status === 'saved') {
        await tapi.post(`/api/gt/images/${this.id}/review`, { version: this.head.version, ...(unfreezeReason ? { unfreeze_reason: unfreezeReason } : {}) });
      } else if (!this.dirty && !this.isModel && review && this.head) {
        return true;                                                        // already reviewed and unchanged
      } else {
        await tapi.post(`/api/gt/images/${this.id}/labels`, { boxes: clone(this.boxes), base_version: this.baseVersion, ...this.cid(), review,
          ...(unfreezeReason ? { unfreeze_reason: unfreezeReason } : {}) });
      }
      this.clearDraft(); toast(tt(review ? 'label.saved_reviewed' : 'label.saved'));
      await this.refresh(false);
      return true;
    } catch (e) { this.onSaveError(e, review); return false; } finally { this.saving = false; }
  }
  /** challenge_id is only sent when every box class belongs to it (the server refuses unknown classes). */
  private cid() { return this.challengeId && this.boxes.every((b) => this.classKeys.includes(b.k)) ? { challenge_id: this.challengeId } : {}; }
  private onSaveError(e: unknown, review: boolean) {
    if (e instanceof TErr && e.code === 'stale_base') { this.merge = { theirs: e.params.head, review }; return; }
    if (e instanceof TErr && e.code === 'final_locked') { this.unfreeze = { review }; return; }
    if (e instanceof TErr && e.code === 'bad_boxes') this.badIdx = (e.params.indices as number[]) ?? [];
    this.err = errText(e);
  }
  async keepMine() {
    const m = this.merge; this.merge = null;
    this.saving = true;
    try {
      await tapi.post(`/api/gt/images/${this.id}/labels`, { boxes: clone(this.boxes), base_version: m.theirs.version, ...this.cid(), review: m.review });
      this.clearDraft(); toast(tt('label.saved_new_version')); await this.refresh(false);
    } catch (e) { this.onSaveError(e, m.review); } finally { this.saving = false; }
  }
  async loadTheirs() { const m = this.merge; this.merge = null; await this.refresh(); toast(tt('label.loaded_theirs', { v: m.theirs.version })); }
  async revert(v: number) {
    try { await tapi.post(`/api/gt/images/${this.id}/revert`, { to_version: v, base_version: this.baseVersion }); toast(tt('label.reverted', { v })); await this.refresh(); }
    catch (e) { if (e instanceof TErr && e.code === 'final_locked') this.err = errText(e); else this.onSaveError(e, false); }
  }
  async transform(op: string) {
    try { await tapi.post(`/api/gt/images/${this.id}/transform`, { op, base_version: this.baseVersion }); toast(tt('label.transformed')); await this.refresh(); } catch (e) { this.err = errText(e); }
  }
  async setStatus(action: string, reason = '') {
    await tapi.post(`/api/gt/images/${this.id}/status`, { action, reason });
    toast(tt(`label.status_done.${action}`)); await this.refresh();
  }
  /** Copy the boxes of another picture (same challenge classes only). Returns how many were copied. */
  async copyFrom(id: number): Promise<{ n: number; skipped: number }> {
    const l = await tapi.get(`/api/gt/images/${id}/labels`);
    const src: Box[] = (l.reviewed ?? l.head)?.boxes ?? [];
    const keys = new Set(this.classKeys);
    const ok = src.filter((b) => keys.has(b.k));
    this.boxes.push(...clone(ok));
    this.commit();
    return { n: ok.length, skipped: src.length - ok.length };
  }
}
