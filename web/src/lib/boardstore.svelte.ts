/** File: boardstore.svelte.ts
 *  What: Loads the board snapshot, keeps it live and marks the eval that just arrived so its cards can animate.
 *        Cache-first: when this browser already has a board for the challenge it is drawn at once, and the fresh one
 *        replaces it a moment later (no change = no redraw).
 *  API data: api.board(slug) and api.onBoard(slug, callback).
 */
import { api } from './api';
import { peekBoard, real } from './api/client';
import type { Board } from './api/types';

/** Live board: initial fetch + subscription; tracks which eval just landed so cards can animate in once. */
export class BoardStore {
  /** $state.raw: the snapshot is replaced as a whole, so Svelte needs no deep proxy over thousands of fields. */
  board = $state.raw<Board | null>(null);
  fresh = $state(0);
  error = $state('');
  skew = 0; // server clock minus client clock, so the countdown is right even on a wrong PC clock
  lastAt = $state(Date.now());
  private off: (() => void) | null = null;
  private freshTimer: number | undefined;

  private timer: number | undefined;
  /** tvKey: the classroom screen has no login; it reads /api/tv/<slug>?k=<key> and refreshes itself every 10 s. */
  constructor(public slug: string, private tvKey = '') {}

  private apply(b: Board, animate: boolean) {
    const prev = this.board;
    this.skew = Date.parse(b.challenge.server_now) - Date.now();
    this.lastAt = Date.now();
    if (b === prev) return;                                              // the server had nothing new
    if (animate && prev && b.challenge.evals_total > prev.challenge.evals_total) {
      this.fresh = b.challenge.evals_total;
      clearTimeout(this.freshTimer);
      this.freshTimer = window.setTimeout(() => (this.fresh = 0), 2600);
    }
    this.board = b;
  }
  private load() { return this.tvKey ? real.tv(this.slug, this.tvKey) : api.board(this.slug); }
  async start() {
    const cached = this.tvKey ? undefined : peekBoard(this.slug);
    if (cached) this.apply(cached, false);                               // draw what we know right now
    try { this.apply(await this.load(), false); } catch (e) { if (!cached) this.error = (e as Error).message; }
    if (this.tvKey) {
      this.timer = window.setInterval(() => { if (!document.hidden) void this.refresh(); }, 10_000);
    } else {
      this.off = api.onBoard(this.slug, (b) => this.apply(b, true));
    }
  }
  async refresh() { try { this.apply(await this.load(), true); } catch (e) { this.error = (e as Error).message; } }
  stop() { this.off?.(); clearTimeout(this.freshTimer); clearInterval(this.timer); }
}
