<!--
  BoardLegend.svelte
  Shows: The compact legend bar above the board: card border colours, latency dots, how to read a card (score from raw, the two bars), and the Oldest / Newest buttons that move all rows together. Collapsible on phones.
  API data: None (texts only); the pillar names come from the challenge.
-->
<script lang="ts">
  import Icon from '../lib/components/Icon.svelte';
  import { t } from '../lib/i18n.svelte';
  let { open = $bindable(false), labels = ['mAP', 'FP'], onoldest, onnewest, showNav = true }:
    { open?: boolean; labels?: string[]; onoldest?: () => void; onnewest?: () => void; showNav?: boolean } = $props();
</script>

<div class="legend" class:open>
  <button class="lt" onclick={() => (open = !open)} aria-expanded={open}><Icon name="info" size={14} />{t('board.legend.title')}<Icon name={open ? 'chevron-down' : 'chevron-right'} size={14} /></button>
  <div class="items">
    <span class="g"><i class="sw top"></i>{t('board.legend.best')}</span>
    <span class="g"><i class="sw ok"></i>{t('board.legend.counted')}</span>
    <span class="g"><i class="sw fault"></i>{t('board.legend.failed')}</span>
    <span class="g"><i class="sw grey"></i>{t('board.legend.notcounted')}</span>
    <span class="sepv"></span>
    <span class="g"><span class="ldot pass"></span>{t('board.legend.fast')}</span>
    <span class="g"><span class="ldot l1"></span>{t('board.legend.slow1')}</span>
    <span class="g"><span class="ldot l2"></span>{t('board.legend.slow2')}</span>
    <span class="g"><span class="ldot l3"></span>{t('board.legend.slow3')}</span>
    <span class="g"><span class="ldot bad"></span>{t('board.legend.bad')}</span>
    <span class="g"><span class="ldot nm"></span>{t('board.legend.nm')}</span>
    <span class="sepv"></span>
    <span class="g"><b class="num samp">44.47</b>{t('board.legend.score')} <span class="faint">{t('board.legend.from')}</span> {t('board.legend.raw')}</span>
    <span class="g"><i class="ln a"></i>{labels[0] ?? 'mAP'}</span>
    <span class="g"><i class="ln b"></i>{labels[1] ?? 'FP'}</span>
  </div>
  {#if showNav}
    <span class="nav">
      <button class="btn sm" onclick={onnewest} aria-label={t('board.scroll_newer')}><Icon name="chevrons-left" size={15} />{t('board.newest')}</button>
      <button class="btn sm" onclick={onoldest} aria-label={t('board.scroll_older')}>{t('board.oldest')}<Icon name="chevrons-right" size={15} /></button>
    </span>
  {/if}
</div>

<style>
  .legend { padding: 9px 14px; display: flex; align-items: center; gap: 14px; font-size: 0.8rem; color: var(--t2); flex-wrap: wrap; border-radius: 12px; background: var(--glass); border: 1px solid var(--border); }
  .lt { all: unset; cursor: pointer; display: none; align-items: center; gap: 6px; font-weight: 600; padding: 4px 0; }
  .lt:focus-visible { outline: 2px solid var(--accent-3); }
  .items { display: flex; flex-wrap: wrap; gap: 6px 16px; align-items: center; flex: 1; min-width: 0; }
  .g { display: inline-flex; align-items: center; gap: 6px; white-space: nowrap; }
  .sw { width: 14px; height: 14px; border-radius: 4px; border: 1.5px solid var(--c); background: var(--bg, transparent); display: inline-block; box-sizing: border-box; }
  .sw.ok { --c: color-mix(in srgb, var(--ok) 70%, transparent); }
  .sw.top { --c: var(--top); --bg: var(--top-bg); box-shadow: 0 0 8px -1px var(--glow-top); }
  .sw.fault { --c: var(--fault); --bg: var(--fault-bg); }
  .sw.grey { --c: var(--grey); border-style: dashed; --bg: var(--grey-bg); }
  .sepv { width: 1px; height: 16px; background: var(--border-strong); }
  .samp { color: var(--t1); }
  .ln { width: 26px; height: 4px; border-radius: 2px; display: inline-block; } .ln.a { background: var(--accent-3); } .ln.b { background: var(--m-fp, #8B7CF6); }
  .nav { margin-left: auto; display: inline-flex; gap: 6px; }
  @media (max-width: 720px) { .legend { margin-inline: 0; padding: 8px 12px; gap: 6px 10px; } .lt { display: inline-flex; } .items { display: none; flex-basis: 100%; order: 3; } .open .items { display: flex; } .sepv { display: none; } .nav { order: 2; } }
</style>
