<!--
  Ring.svelte
  Shows: Thin circular progress ring, optionally pulsing or sweeping. Used by the countdown.
  API data: None.
-->
<script lang="ts">
  import type { Snippet } from 'svelte';
  let { value = 0, size = 44, stroke = 3, tone = 'accent', pulse = false, sweep = false, children }:
    { value?: number; size?: number; stroke?: number; tone?: 'accent' | 'ok' | 'wait' | 'grey' | 'fault' | 'top'; pulse?: boolean; sweep?: boolean; children?: Snippet } = $props();
  const r = $derived((size - stroke) / 2);
  const c = $derived(2 * Math.PI * r);
</script>

<span class="ring {tone}" class:pulse style:--size="{size}px" role="img" aria-label="{Math.round(value * 100)}%">
  <svg width={size} height={size} viewBox="0 0 {size} {size}" aria-hidden="true">
    <circle class="track" cx={size / 2} cy={size / 2} {r} fill="none" stroke-width={stroke} />
    <circle class="arc" class:sweep cx={size / 2} cy={size / 2} {r} fill="none" stroke-width={stroke} stroke-linecap="round"
      stroke-dasharray={c} stroke-dashoffset={c * (1 - Math.max(0, Math.min(1, value)))} transform="rotate(-90 {size / 2} {size / 2})" />
  </svg>
  {#if children}<span class="in">{@render children()}</span>{/if}
</span>

<style>
  .ring { position: relative; display: inline-grid; place-items: center; width: var(--size); height: var(--size); flex: none; }
  svg { position: absolute; inset: 0; overflow: visible; }
  .track { stroke: var(--border-strong); opacity: 0.6; }
  .arc { stroke: var(--tone); }
  .arc.sweep { transition: stroke-dashoffset 1s linear; }
  .accent { --tone: var(--accent-3); } .ok { --tone: var(--ok); } .wait { --tone: var(--wait); }
  .grey { --tone: var(--grey); } .fault { --tone: var(--fault); } .top { --tone: var(--top); }
  .in { position: relative; font: 600 calc(var(--size) * 0.26) / 1 var(--font-numbers); font-variant-numeric: var(--num-feat); }
  .pulse::after { content: ''; position: absolute; inset: -3px; border-radius: 50%; border: 1.5px solid var(--tone); opacity: 0; animation: ring-pulse 2s ease-out infinite; }
  @keyframes ring-pulse { 0% { transform: scale(0.85); opacity: 0.7; } 100% { transform: scale(1.2); opacity: 0; } }
</style>
