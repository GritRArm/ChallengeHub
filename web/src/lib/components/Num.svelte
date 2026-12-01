<!--
  Num.svelte
  Shows: A number that counts smoothly to its new value (respects the motion setting).
  API data: None.
-->
<script lang="ts">
  import { untrack } from 'svelte';
  import { cubicOut } from 'svelte/easing';
  import { dur } from '../prefs.svelte';
  let { value, decimals = 2, ms = 650 }: { value: number | null | undefined; decimals?: number; ms?: number } = $props();
  let shown = $state<number | null>(untrack(() => value ?? null));
  $effect(() => {
    const to = value ?? null;
    const from = untrack(() => shown);
    const d = dur(ms);
    if (to == null || from == null || d === 0 || Math.abs(to - from) < 1e-9) { shown = to; return; }
    const t0 = performance.now();
    let raf = 0;
    const step = (t: number) => {
      const p = Math.min(1, (t - t0) / d);
      shown = from + (to - from) * cubicOut(p);
      if (p < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  });
</script>{shown == null ? '–' : shown.toFixed(decimals)}
