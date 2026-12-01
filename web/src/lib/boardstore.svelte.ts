/** File: boardstore.svelte.ts
 *  What: Loads the board snapshot, keeps it live and marks the eval that just arrived so its cards can animate.
 *  API data: api.board(slug) and api.onBoard(slug, callback).
 */
import { api } from './api';
import type { Board } from './api/types';

/** Live board: initial fetch + subscription; tracks which eval just landed so cards can animate in once. */
export class BoardStore {
  board = $state<Board | null>(null);
  fresh = $state(0);
  error = $state('');
  skew = 0; // server clock minus client clock, so the countdown is right even on a wrong PC clock
  lastAt = $state(Date.now());
  private off: (() => void) | null = null;
  private freshTimer: number | undefined;

  constructor(public slug: string) {}

  private apply(b: Board, animate: boolean) {
    const prev = this.board;
    this.skew = Date.parse(b.challenge.server_now) - Date.now();
    this.lastAt = Date.now();
    if (animate && prev && b.challenge.evals_total > prev.challenge.evals_total) {
      this.fresh = b.challenge.evals_total;
      clearTimeout(this.freshTimer);
      this.freshTimer = window.setTimeout(() => (this.fresh = 0), 2600);
    }
    this.board = b;
  }
  async start() {
    try { this.apply(await api.board(this.slug), false); } catch (e) { this.error = (e as Error).message; }
    this.off = api.onBoard(this.slug, (b) => this.apply(b, true));
  }
  async refresh() { try { this.apply(await api.board(this.slug), true); } catch (e) { this.error = (e as Error).message; } }
  stop() { this.off?.(); clearTimeout(this.freshTimer); }
}
