<!--
  Countdown.svelte
  Shows: Circular countdown to the next eval with mm:ss and the word NEXT. Uses the server clock offset so it is right on any PC.
  API data: challenge.next_eval_at, interval_min and server_now from the board snapshot.
-->
<script lang="ts">
  import Ring from './Ring.svelte';
  import { clock } from '../clock.svelte';
  import { mmss } from '../format';
  import { t } from '../i18n.svelte';
  let { nextAt, intervalMin, skew = 0, size = 46, running = false, label = true, big = false }:
    { nextAt: string; intervalMin: number; skew?: number; size?: number; running?: boolean; label?: boolean; big?: boolean } = $props();
  const total = $derived(intervalMin * 60);
  const left = $derived(Math.max(0, (Date.parse(nextAt) - (clock.now + skew)) / 1000));
  const frac = $derived(1 - Math.min(1, left / total));
</script>

<span class="cd" class:big>
  <Ring value={frac} {size} stroke={size > 60 ? 6 : 3} tone={left < 30 ? 'wait' : 'accent'} sweep pulse={running}>
    <span class="t">{mmss(left)}</span>
  </Ring>
  {#if label}<span class="lbl">{t('board.next')}</span>{/if}
</span>

<style>
  .cd { display: inline-flex; align-items: center; gap: 8px; }
  .t { font-size: 0.78em; letter-spacing: -0.02em; }
  .lbl { font-size: 0.7rem; font-weight: 700; letter-spacing: 0.12em; color: var(--t3); }
  .big .lbl { font-size: 1.1rem; }
</style>
