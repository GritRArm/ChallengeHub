<!--
  ImageGrid.svelte
  Shows: Thumbnails of images with status, box count and warnings; tick boxes for bulk actions; click opens the labeling tool.
  API data: rows of GET /api/gt/images (thumb_s digest -> GET /api/gt/blob/<digest>).
-->
<script lang="ts">
  import Icon from '../Icon.svelte';
  import { link } from '../../router.svelte';
  import { tt } from '../../teacherTexts.svelte';
  import { blobUrl } from '../../api/teacher';

  let { items, selected = $bindable([]), selectable = true, href, small = false }: {
    items: any[]; selected?: number[]; selectable?: boolean; href?: (id: number) => string; small?: boolean;
  } = $props();
  const tone = (s: string) => (s === 'accepted' ? 'ok' : s === 'rejected' || s === 'quarantine' ? 'grey' : s === 'review' ? 'accent' : s === 'retired' ? 'grey' : 'wait');
  function toggle(id: number) { selected = selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id]; }
  const warnN = (im: any) => (im.warnings ?? []).filter((w: any) => w.code !== 'exif_transposed').length;
</script>

<ul class="g" class:small>
  {#each items as im (im.id)}
    <li class:sel={selected.includes(im.id)}>
      {#if selectable}
        <label class="pick"><input type="checkbox" checked={selected.includes(im.id)} onchange={() => toggle(im.id)} aria-label={tt('images.select', { id: im.id })} /></label>
      {/if}
      <a href={href ? href(im.id) : undefined} use:link class="ph" aria-label={tt('images.open', { id: im.id })}>
        <img src={blobUrl(im.thumb_s)} alt="" loading="lazy" width="160" height="120" />
        {#if im.status === 'accepted' && im.pools?.length}<span class="pl">{im.pools.map((p: any) => tt(`pool.${p.split}`)).join(' · ')}</span>{/if}
      </a>
      <div class="meta">
        <span class="chip {tone(im.status)}">{tt(`status.${im.status}`)}</span>
        <span class="num faint" data-tip={tt('images.boxes')}>{im.n_boxes}<Icon name="square-dashed" size={12} /></span>
        {#if warnN(im)}<span class="num wn" data-tip={tt('images.warnings', { n: warnN(im) })}><Icon name="triangle-exclamation-point" size={13} />{warnN(im)}</span>{/if}
        {#if im.head_version != null && im.head_unreviewed}<span class="faint" data-tip={tt('images.unreviewed')}><Icon name="eye-off" size={13} /></span>{/if}
      </div>
    </li>
  {/each}
</ul>

<style>
  .g { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 10px; }
  .g.small { grid-template-columns: repeat(auto-fill, minmax(104px, 1fr)); gap: 8px; }
  li { position: relative; padding: 6px; border-radius: var(--radius-md); background: var(--s1); border: 1px solid var(--border); display: flex; flex-direction: column; gap: 6px; min-width: 0; transition: border-color var(--d1); }
  li:hover { border-color: var(--border-strong); } li.sel { border-color: var(--accent-3); box-shadow: 0 0 0 1px var(--accent-3); }
  .ph { position: relative; display: block; border-radius: var(--radius-sm); overflow: hidden; line-height: 0; }
  .ph img { width: 100%; aspect-ratio: 4 / 3; object-fit: cover; background: var(--s2); }
  .pl { position: absolute; left: 4px; bottom: 4px; line-height: 1.2; font-size: 0.7rem; padding: 1px 6px; border-radius: 9px; background: color-mix(in srgb, var(--s0) 80%, transparent); color: var(--t1); }
  .pick { position: absolute; z-index: 2; left: 10px; top: 10px; width: 22px; height: 22px; display: grid; place-items: center; border-radius: 6px; background: color-mix(in srgb, var(--s0) 70%, transparent); cursor: pointer; }
  .pick input { width: 15px; height: 15px; accent-color: var(--accent-3); margin: 0; cursor: pointer; }
  .meta { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; font-size: 0.8rem; min-height: 22px; }
  .meta .num { display: inline-flex; align-items: center; gap: 3px; } .wn { color: var(--wait); }
</style>
