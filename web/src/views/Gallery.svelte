<!--
  Gallery.svelte
  Shows: Image gallery of an eval: ground truth (white dashed), hits (green solid), false alarms (red dotted), misses (orange dash-dot), each also with an icon. Sort by worst, filter by class, click for full size.
  API data: images[] from api.evalDetail(): per image gt, tp, fp, fn boxes and score.
-->
<script lang="ts">
  import Icon from '../lib/components/Icon.svelte';
  import Boxes from './Boxes.svelte';
  import { t } from '../lib/i18n.svelte';
  import type { GalleryImage } from '../lib/api/types';

  let { images, classes }: { images: GalleryImage[]; classes: string[] } = $props();
  let sort = $state<'worst' | 'best' | 'order'>('worst');
  let cls = $state('');
  let layers = $state({ gt: true, tp: true, fp: true, fn: true });
  let openIdx = $state<number | null>(null);

  const list = $derived.by(() => {
    const l = images.filter((i) => !cls || [...i.gt, ...i.fp, ...i.fn].some((b) => b.cls === cls));
    if (sort === 'worst') l.sort((a, b) => a.score - b.score);
    else if (sort === 'best') l.sort((a, b) => b.score - a.score);
    return l;
  });
  const cur = $derived(openIdx == null ? null : list[openIdx]);
  const lay = [
    { k: 'gt', icon: 'minus', name: 'legend_gt' }, { k: 'tp', icon: 'check', name: 'legend_tp' }, { k: 'fp', icon: 'x', name: 'legend_fp' }, { k: 'fn', icon: 'circle-question-mark', name: 'legend_fn' },
  ] as const;
  function key(e: KeyboardEvent) {
    const i = openIdx;
    if (i == null) return;
    if (e.key === 'Escape') openIdx = null;
    if (e.key === 'ArrowRight') openIdx = Math.min(list.length - 1, i + 1);
    if (e.key === 'ArrowLeft') openIdx = Math.max(0, i - 1);
  }
</script>

<svelte:window onkeydown={key} />
<section class="gal">
  <div class="ctl">
    <h2>{t('eval.gallery')}</h2>
    <span class="spacer"></span>
    <div class="seg" role="group" aria-label={t('eval.sort')}>
      {#each ['worst', 'best', 'order'] as s (s)}<button aria-pressed={sort === s} onclick={() => (sort = s as typeof sort)}>{t(`eval.sort_${s}`)}</button>{/each}
    </div>
    <div class="seg" role="group" aria-label={t('eval.class')}>
      <button aria-pressed={cls === ''} onclick={() => (cls = '')}>{t('common.all')}</button>
      {#each classes as c (c)}<button aria-pressed={cls === c} onclick={() => (cls = c)}>{c}</button>{/each}
    </div>
  </div>
  <div class="legend">
    {#each lay as l (l.k)}
      <label class="lg {l.k}" class:off={!layers[l.k]}>
        <input type="checkbox" bind:checked={layers[l.k]} class="sr" />
        <svg width="34" height="14" viewBox="0 0 34 14" aria-hidden="true"><line x1="1" y1="7" x2="33" y2="7" class="s" /></svg>
        <span class="gi"><Icon name={l.icon} size={11} /></span>{t(`eval.${l.name}`)}
      </label>
    {/each}
  </div>

  {#if list.length}
    <div class="grid">
      {#each list as img, i (img.id)}
        <button class="tile" onclick={() => (openIdx = i)} aria-label={t('eval.open_image', { n: i + 1 })}>
          <div class="im"><img src={img.url} alt="" loading="lazy" width={img.w} height={img.h} /><Boxes {img} {layers} {cls} /></div>
          <div class="cap">
            <span class="c tp"><Icon name="check" size={12} />{img.tp.length}</span>
            <span class="c fp"><Icon name="x" size={12} />{img.fp.length}</span>
            <span class="c fn"><Icon name="circle-question-mark" size={12} />{img.fn.length}</span>
            <span class="spacer"></span><b class="num">{img.score.toFixed(0)}</b>
          </div>
        </button>
      {/each}
    </div>
  {:else}
    <div class="empty"><h3>{t('eval.no_images')}</h3><p>{t('eval.no_images_hint')}</p></div>
  {/if}
</section>

{#if cur}
  <div class="lb" role="dialog" aria-modal="true" aria-label={t('eval.image')} onclick={() => (openIdx = null)} onkeydown={() => {}} tabindex="-1">
    <div class="lbin" onclick={(e) => e.stopPropagation()} role="presentation">
      <div class="big"><img src={cur.url} alt="" width={cur.w} height={cur.h} /><Boxes img={cur} {layers} {cls} labels /></div>
      <div class="side glass glass-strong">
        <div class="row"><b>{t('eval.image_n', { n: (openIdx ?? 0) + 1, of: list.length })}</b><span class="spacer"></span>
          <button class="icon-btn" onclick={() => (openIdx = null)} aria-label={t('common.close')}><Icon name="x" /></button></div>
        <div class="kv"><span>{t('eval.image_score')}</span><b class="num">{cur.score.toFixed(1)}</b></div>
        <div class="kv"><span class="c tp"><Icon name="check" size={13} />{t('eval.tp')}</span><b class="num">{cur.tp.length}</b></div>
        <div class="kv"><span class="c fp"><Icon name="x" size={13} />{t('eval.fp')}</span><b class="num">{cur.fp.length}</b></div>
        <div class="kv"><span class="c fn"><Icon name="circle-question-mark" size={13} />{t('eval.fn')}</span><b class="num">{cur.fn.length}</b></div>
        <ul class="boxes">
          {#each cur.tp as b}<li class="tp"><Icon name="check" size={12} />{b.cls}<span class="num">{b.conf.toFixed(2)}</span></li>{/each}
          {#each cur.fp as b}<li class="fp"><Icon name="x" size={12} />{b.cls}<span class="num">{b.conf.toFixed(2)}</span></li>{/each}
          {#each cur.fn as b}<li class="fn"><Icon name="circle-question-mark" size={12} />{b.cls}<span>{t('eval.missed')}</span></li>{/each}
        </ul>
        <div class="row nav">
          <button class="btn sm" disabled={openIdx === 0} onclick={() => (openIdx = Math.max(0, (openIdx ?? 0) - 1))}><Icon name="chevron-left" size={15} />{t('common.prev')}</button>
          <button class="btn sm" disabled={openIdx === list.length - 1} onclick={() => (openIdx = Math.min(list.length - 1, (openIdx ?? 0) + 1))}>{t('common.next')}<Icon name="chevron-right" size={15} /></button>
        </div>
      </div>
    </div>
  </div>
{/if}

<style>
  .gal { display: flex; flex-direction: column; gap: 12px; }
  .ctl { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  .legend { display: flex; flex-wrap: wrap; gap: 6px 10px; }
  .lg { display: inline-flex; align-items: center; gap: 7px; padding: 5px 11px 5px 8px; border-radius: var(--radius-pill); background: var(--s1); border: 1px solid var(--border); font-size: 0.8rem; color: var(--t2); cursor: pointer; user-select: none; }
  .lg:has(:focus-visible) { outline: 2px solid var(--accent-3); }
  .lg.off { opacity: 0.45; text-decoration: line-through; }
  .lg .s { stroke-width: 2.4; stroke: var(--c); fill: none; }
  .lg.gt { --c: var(--t1); } .lg.gt .s { stroke-dasharray: 7 5; }
  .lg.tp { --c: var(--ok); } .lg.fp { --c: var(--fault); } .lg.fp .s { stroke-dasharray: 2 3; stroke-width: 3; } .lg.fn { --c: var(--wait); } .lg.fn .s { stroke-dasharray: 11 4 2 4; }
  .gi { display: inline-grid; place-items: center; width: 17px; height: 17px; border-radius: 50%; background: var(--c); color: #0b0b0b; } .lg.gt .gi { display: none; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 12px; }
  .tile { all: unset; box-sizing: border-box; cursor: zoom-in; display: flex; flex-direction: column; border-radius: var(--radius-md); overflow: hidden; background: var(--s1); border: var(--border-w) solid var(--border); transition: transform var(--d2) var(--ease), border-color var(--d1); }
  .tile:hover { transform: translateY(-2px); border-color: var(--accent-2); } .tile:focus-visible { outline: 2px solid var(--accent-3); outline-offset: 2px; }
  .im { position: relative; aspect-ratio: 4 / 3; background: var(--s2); } .im img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; display: block; }
  .cap { display: flex; align-items: center; gap: 12px; padding: 7px 10px; font-size: 0.82rem; }
  .c { display: inline-flex; align-items: center; gap: 4px; } .c.tp { color: var(--ok); } .c.fp { color: var(--fault); } .c.fn { color: var(--wait); }
  .lb { position: fixed; inset: 0; z-index: 100; background: rgba(0, 0, 0, 0.78); display: grid; place-items: center; padding: 16px; animation: fade var(--d2); }
  .lbin { display: grid; grid-template-columns: minmax(0, 1fr) 260px; gap: 12px; width: min(1100px, 100%); max-height: 100%; align-items: start; }
  .big { position: relative; background: #000; border-radius: var(--radius-md); overflow: hidden; aspect-ratio: 4 / 3; max-height: calc(100dvh - 32px); max-width: 100%; width: 100%; } .big img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; }
  .side { padding: 14px; display: flex; flex-direction: column; gap: 8px; border-radius: var(--radius-md); }
  .kv { display: flex; justify-content: space-between; align-items: center; font-size: 0.9rem; color: var(--t2); }
  .boxes { list-style: none; margin: 4px 0; padding: 0; display: flex; flex-direction: column; gap: 4px; max-height: 240px; overflow: auto; font-size: 0.84rem; }
  .boxes li { display: flex; align-items: center; gap: 6px; padding: 4px 8px; border-radius: var(--radius-sm); background: var(--s2); } .boxes li span { margin-left: auto; color: var(--t3); }
  .boxes .tp { color: var(--ok); } .boxes .fp { color: var(--fault); } .boxes .fn { color: var(--wait); }
  .nav { gap: 6px; margin-top: auto; }
  @keyframes fade { from { opacity: 0; } }
  @media (max-width: 860px) { .lbin { grid-template-columns: 1fr; overflow: auto; } .grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; } }
</style>
