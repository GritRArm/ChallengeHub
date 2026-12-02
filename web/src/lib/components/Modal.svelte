<!--
  Modal.svelte
  Shows: Centered dialog with a title, close button, Escape to close and focus return. The dialog is moved to <body>
         while open: inside a glass bar (backdrop-filter) a fixed overlay is trapped in that bar, which clipped the
         library's "cannot go into this pool" list (screenshot run finding).
  API data: None.
-->
<script lang="ts">
  import type { Snippet } from 'svelte';
  import Icon from './Icon.svelte';
  import { t } from '../i18n.svelte';
  let { title, onclose, children, footer, wide = false }: { title: string; onclose: () => void; children: Snippet; footer?: Snippet; wide?: boolean } = $props();
  let dlg: HTMLDivElement;
  function portal(node: HTMLElement) {
    document.body.appendChild(node);
    return { destroy() { node.remove(); } };
  }
  $effect(() => {
    const prev = document.activeElement as HTMLElement | null;
    dlg?.focus();
    return () => prev?.focus?.();
  });
</script>

<svelte:window onkeydown={(e) => e.key === 'Escape' && onclose()} />
<div class="scrim" use:portal onclick={onclose} role="presentation">
  <div class="modal glass" class:wide bind:this={dlg} tabindex="-1" role="dialog" aria-modal="true" aria-label={title} onclick={(e) => e.stopPropagation()} onkeydown={() => {}}>
    <header>
      <h2>{title}</h2>
      <button class="icon-btn" onclick={onclose} aria-label={t('common.close')}><Icon name="x" /></button>
    </header>
    <div class="body">{@render children()}</div>
    {#if footer}<footer>{@render footer()}</footer>{/if}
  </div>
</div>

<style>
  .scrim { position: fixed; inset: 0; z-index: 90; background: rgba(0, 0, 0, 0.5); display: grid; place-items: center; padding: 16px; animation: fade var(--d2) ease-out; }
  .modal { width: min(560px, 100%); max-height: min(86dvh, 760px); display: flex; flex-direction: column; border-radius: var(--radius-lg); outline: none; animation: pop var(--d3) cubic-bezier(0.22, 1, 0.36, 1); }
  .modal.wide { width: min(720px, 100%); }
  header { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 16px 18px 8px; }
  h2 { margin: 0; font-size: 1.05rem; }
  .body { padding: 8px 18px 14px; overflow: auto; min-height: 0; }
  footer { display: flex; justify-content: flex-end; gap: 8px; padding: 12px 18px 16px; border-top: 1px solid var(--border); flex-wrap: wrap; }
  @keyframes fade { from { opacity: 0; } }
  @keyframes pop { from { opacity: 0; transform: translateY(10px) scale(0.98); } }
</style>
