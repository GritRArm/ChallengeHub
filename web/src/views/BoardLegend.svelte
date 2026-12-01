<!--
  BoardLegend.svelte
  Shows: The legend above the board: card border colours and latency dots. Collapsible on phones.
  API data: None (texts only).
-->
<script lang="ts">
  import Icon from '../lib/components/Icon.svelte';
  import { t } from '../lib/i18n.svelte';
  let { open = $bindable(false) }: { open?: boolean } = $props();
</script>

<div class="legend" class:open>
  <button class="lt" onclick={() => (open = !open)} aria-expanded={open}><Icon name="info" size={14} />{t('board.legend.title')}<Icon name={open ? 'chevron-down' : 'chevron-right'} size={14} /></button>
  <div class="items">
    <span class="g"><i class="sw ok"></i>{t('board.legend.success')}</span>
    <span class="g"><i class="sw top"></i>{t('board.legend.top')}</span>
    <span class="g"><i class="sw fault"></i>{t('board.legend.fault')}</span>
    <span class="g"><i class="sw grey"></i>{t('board.legend.grey')}</span>
    <span class="sepv"></span>
    <span class="g"><span class="ldot pass"></span>{t('board.legend.lat_ok')}</span>
    <span class="g"><span class="ldot l1"></span>1</span>
    <span class="g"><span class="ldot l2"></span>2</span>
    <span class="g"><span class="ldot l3"></span>3 <span class="faint">{t('board.legend.lat_fails')}</span></span>
    <span class="g"><span class="ldot bad"></span>{t('board.legend.bad')}</span>
    <span class="g"><span class="ldot nm"></span>{t('board.legend.nm')}</span>
  </div>
</div>

<style>
  .legend { padding: 0 16px 10px; display: flex; align-items: center; gap: 14px; font-size: 0.8rem; color: var(--t2); flex-wrap: wrap; }
  .lt { all: unset; cursor: pointer; display: none; align-items: center; gap: 6px; font-weight: 600; padding: 4px 0; }
  .lt:focus-visible { outline: 2px solid var(--accent-3); }
  .items { display: flex; flex-wrap: wrap; gap: 6px 16px; align-items: center; }
  .g { display: inline-flex; align-items: center; gap: 6px; white-space: nowrap; }
  .sw { width: 18px; height: 12px; border-radius: 4px; border: 1.5px solid var(--c); background: var(--bg, transparent); display: inline-block; }
  .sw.ok { --c: color-mix(in srgb, var(--ok) 75%, transparent); --bg: var(--ok-bg); }
  .sw.top { --c: var(--top); --bg: var(--top-bg); box-shadow: 0 0 8px -1px var(--glow-top); }
  .sw.fault { --c: var(--fault); background: repeating-linear-gradient(135deg, transparent 0 3px, var(--fault-bg) 3px 4px); }
  .sw.grey { --c: var(--grey); border-style: dashed; --bg: var(--grey-bg); }
  .sepv { width: 1px; height: 14px; background: var(--border-strong); }
  @media (max-width: 720px) { .legend { padding: 0 var(--gutter) 8px; flex-direction: column; align-items: flex-start; gap: 4px; } .lt { display: inline-flex; } .items { display: none; } .open .items { display: flex; } .sepv { display: none; } }
</style>
