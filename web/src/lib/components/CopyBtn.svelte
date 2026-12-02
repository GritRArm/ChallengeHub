<!--
  CopyBtn.svelte
  Shows: Small copy button with a "Copied" tooltip (used for commit ids and logs).
  API data: None.
-->
<script lang="ts">
  import Icon from './Icon.svelte';
  import { t } from '../i18n.svelte';
  let { text, label = '' }: { text: string; label?: string } = $props();
  let done = $state(false);
  async function copy(e: Event) {
    e.stopPropagation();
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const ta = document.createElement('textarea'); ta.value = text; ta.style.cssText = 'position:fixed;top:0;left:0;opacity:0'; document.body.appendChild(ta); ta.select();   // fixed: selecting must not scroll the page
      try { document.execCommand('copy'); } catch { /* nothing else to try */ }
      ta.remove();
    }
    done = true;
    setTimeout(() => (done = false), 1300);
  }
</script>

<button class="copy" class:done type="button" onclick={copy} data-tip={done ? t('common.copied') : label || t('common.copy')} aria-label={label || t('common.copy')}>
  <Icon name={done ? 'check' : 'copy'} size={13} />
</button>

<style>
  .copy { all: unset; cursor: pointer; display: inline-grid; place-items: center; width: 22px; height: 22px; border-radius: var(--radius-sm); color: var(--t3); transition: color 120ms, background 120ms; }
  .copy:hover, .copy:focus-visible { color: var(--t1); background: var(--accent-1); }
  .copy:focus-visible { outline: 2px solid var(--accent-3); }
  .done { color: var(--ok); }
</style>
