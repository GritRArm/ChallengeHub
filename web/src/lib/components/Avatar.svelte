<!--
  Avatar.svelte
  Shows: Round avatar: picture if the API gives one, otherwise a coloured monogram from the name.
  API data: entrant.avatar (a URL) and the name.
-->
<script lang="ts">
  import { hue } from '../format';
  let { name, size = 32, src = null, ring = '' }: { name: string; size?: number; src?: string | null; ring?: string } = $props();
  const h = $derived(hue(name));
  const initials = $derived((name ?? '').replace(/^Team\s+/, '').trim().slice(0, 2).toUpperCase() || '?');
  let broken = $state(false);
</script>

<span class="av" style:--s="{size}px" style:--h={h} style:--ring={ring || 'transparent'} aria-hidden="true">
  {#if src && !broken}<img {src} alt="" onerror={() => (broken = true)} />{:else}{initials}{/if}
</span>

<style>
  .av {
    width: var(--s); height: var(--s); flex: none; border-radius: 50%; display: inline-grid; place-items: center;
    font-size: calc(var(--s) * 0.38); font-weight: 650; letter-spacing: 0.02em; color: #fff; user-select: none;
    background: linear-gradient(135deg, hsl(var(--h) 62% 46%), hsl(calc(var(--h) + 32) 56% 34%));
    box-shadow: 0 0 0 1.5px var(--ring), inset 0 0 0 1px rgba(255, 255, 255, 0.18);
    overflow: hidden;
  }
  img { width: 100%; height: 100%; object-fit: cover; }
</style>
