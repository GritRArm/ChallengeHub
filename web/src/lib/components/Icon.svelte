<!--
  Icon.svelte
  Shows: Draws a Lucide line icon by name (one stroke width, one colour). Only imported icons are in the bundle; add one in lib/icons.ts.
  API data: None.
-->
<script lang="ts">
  import { icons } from '../icons';
  let { name, size = 18, label = '' }: { name: string; size?: number; label?: string } = $props();
  const node = $derived(icons[name] ?? icons['circle-question-mark']);
  /** A name that is not in lib/icons.ts draws "?" and is marked, so the browser tests can find it. */
  const missing = $derived(icons[name] ? undefined : name);
</script>

<svg class="icon" data-missing-icon={missing} width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75"
  stroke-linecap="round" stroke-linejoin="round" aria-hidden={label ? undefined : 'true'} aria-label={label || undefined} role={label ? 'img' : undefined}>
  {#each node as [tag, attrs]}
    {#if tag === 'path'}<path {...attrs} />{:else if tag === 'circle'}<circle {...attrs} />{:else if tag === 'rect'}<rect {...attrs} />{:else if tag === 'line'}<line {...attrs} />{:else if tag === 'polyline'}<polyline {...attrs} />{:else if tag === 'ellipse'}<ellipse {...attrs} />{:else if tag === 'polygon'}<polygon {...attrs} />{/if}
  {/each}
</svg>

<style>
  .icon { flex: none; display: inline-block; vertical-align: middle; }
</style>
