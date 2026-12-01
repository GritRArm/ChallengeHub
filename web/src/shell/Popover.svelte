<!--
  Popover.svelte
  Shows: Small dropdown used by the header menus: a trigger button plus a floating panel that closes on outside click or Escape.
  API data: None.
-->
<script lang="ts">
  import type { Snippet } from 'svelte';
  let { trigger, children, align = 'end', label = '', onopen }: { trigger: Snippet<[boolean]>; children: Snippet<[() => void]>; align?: 'start' | 'end'; label?: string; onopen?: () => void } = $props();
  let open = $state(false);
  let root: HTMLDivElement;
  const close = () => (open = false);
  function onDoc(e: MouseEvent) { if (open && !root.contains(e.target as Node)) open = false; }
</script>

<svelte:window onclick={onDoc} onkeydown={(e) => e.key === 'Escape' && (open = false)} />
<div class="pop" bind:this={root}>
  <button class="trig" type="button" aria-haspopup="true" aria-expanded={open} aria-label={label || undefined} onclick={() => { open = !open; if (open) onopen?.(); }}>{@render trigger(open)}</button>
  {#if open}
    <div class="menu glass glass-strong {align}" role="menu">{@render children(close)}</div>
  {/if}
</div>

<style>
  .pop { position: relative; }
  .trig { all: unset; cursor: pointer; display: inline-flex; border-radius: var(--radius-md); }
  .trig:focus-visible { outline: 2px solid var(--accent-3); outline-offset: 2px; }
  .menu { position: absolute; top: calc(100% + 8px); z-index: 80; min-width: 240px; max-width: min(380px, calc(100vw - 24px)); padding: 6px; animation: pop var(--d2) var(--ease); box-shadow: var(--shadow-2); border-radius: var(--radius-md); }
  .menu.end { right: 0; } .menu.start { left: 0; }
  @keyframes pop { from { opacity: 0; transform: translateY(-4px) scale(0.98); } }
</style>
