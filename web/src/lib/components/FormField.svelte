<!--
  FormField.svelte
  Shows: a label, an input (text, password, select-like slot) and an optional hint or error line under it.
  API data: none.
-->
<script lang="ts">
  import type { Snippet } from 'svelte';
  let { label, id, hint = '', error = '', children }: { label: string; id: string; hint?: string; error?: string; children: Snippet } = $props();
</script>

<div class="ff" class:bad={!!error}>
  <label for={id}>{label}</label>
  {@render children()}
  {#if error}<p class="err" role="alert">{error}</p>{:else if hint}<p class="hint">{hint}</p>{/if}
</div>

<style>
  .ff { display: flex; flex-direction: column; gap: 6px; min-width: 0; }
  label { font-size: 0.86rem; font-weight: 600; color: var(--t2); }
  .hint { font-size: 0.8rem; color: var(--t3); line-height: 1.35; }
  .err { font-size: 0.82rem; color: var(--fault); line-height: 1.35; }
  .bad :global(.input) { border-color: var(--fault); }
</style>
