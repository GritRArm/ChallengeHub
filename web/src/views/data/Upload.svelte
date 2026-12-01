<!--
  Upload.svelte
  Shows: Drag and drop many images; each goes up as its own request with a progress bar; new, duplicate and near-duplicate results per file.
  API data: POST /api/gt/images?name=&tags= (raw image body) -> {image_id, created, duplicate_of, warnings, near[]}. Zip files are sent to the import page.
-->
<script lang="ts">
  import Icon from '../../lib/components/Icon.svelte';
  import SectionTabs from '../../lib/components/teacher/SectionTabs.svelte';
  import { link } from '../../lib/router.svelte';
  import { tt, bytes } from '../../lib/teacherTexts.svelte';
  import { rawUpload, errText } from '../../lib/api/teacher';

  type Item = { id: number; file: File; state: 'wait' | 'up' | 'new' | 'dup' | 'fail'; pct: number; res?: any; err?: string };
  let { slug }: { slug: string } = $props();
  let items = $state<Item[]>([]);
  let tags = $state('');
  let over = $state(false);
  let input: HTMLInputElement;
  let seq = 0;
  let running = 0;
  const LIMIT = 3;
  const isZip = (f: File) => /\.zip$/i.test(f.name) || f.type === 'application/zip';

  function add(files: FileList | File[]) {
    for (const file of Array.from(files)) {
      if (isZip(file)) { items.push({ id: ++seq, file, state: 'fail', pct: 0, err: tt('errors.use_import') }); continue; }
      items.push({ id: ++seq, file, state: 'wait', pct: 0 });
    }
    pump();
  }
  function pump() {
    while (running < LIMIT) {
      const it = items.find((x) => x.state === 'wait');
      if (!it) return;
      running++; it.state = 'up';
      const q = `/api/gt/images?name=${encodeURIComponent(it.file.name)}&tags=${encodeURIComponent(tags.trim())}`;
      rawUpload(q, it.file, (p) => (it.pct = p))
        .then((r) => { it.res = r; it.state = r.created ? 'new' : 'dup'; })
        .catch((e) => { it.state = 'fail'; it.err = errText(e); })
        .finally(() => { running--; pump(); });
    }
  }
  function drop(e: DragEvent) { e.preventDefault(); over = false; if (e.dataTransfer?.files.length) add(e.dataTransfer.files); }
  const n = $derived({ new: items.filter((x) => x.state === 'new').length, dup: items.filter((x) => x.state === 'dup').length, fail: items.filter((x) => x.state === 'fail').length, left: items.filter((x) => x.state === 'wait' || x.state === 'up').length });
  const near = (it: Item) => (it.res?.near ?? []) as { image_id: number; distance: number }[];
  const warns = (it: Item) => ((it.res?.warnings ?? []) as { code: string }[]).filter((w) => w.code !== 'near_duplicate');
</script>

<div class="page">
  <SectionTabs area="data" {slug} active="upload" />

  <div class="t-fld"><label for="up-tags">{tt('upload.tags')}</label><input id="up-tags" class="input" style="max-width:24rem" bind:value={tags} placeholder={tt('upload.tags_ph')} /><small>{tt('upload.tags_hint')}</small></div>

  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <div class="t-drop" class:over ondragover={(e) => { e.preventDefault(); over = true; }} ondragleave={() => (over = false)} ondrop={drop}>
    <span class="ico"><Icon name="image-plus" size={26} /></span>
    <b>{tt('upload.drop')}</b>
    <span class="faint">{tt('upload.formats')}</span>
    <button class="btn primary" onclick={() => input.click()}><Icon name="upload" size={15} />{tt('upload.choose')}</button>
    <input bind:this={input} type="file" accept="image/*,.heic,.avif" multiple hidden onchange={(e) => { add(e.currentTarget.files ?? []); e.currentTarget.value = ''; }} aria-label={tt('upload.choose')} />
  </div>

  {#if items.length}
    <div class="t-bar sum" aria-live="polite">
      <span class="chip ok"><Icon name="check" size={12} />{tt('upload.n_new', { n: n.new })}</span>
      <span class="chip grey">{tt('upload.n_dup', { n: n.dup })}</span>
      {#if n.fail}<span class="chip fault">{tt('upload.n_fail', { n: n.fail })}</span>{/if}
      {#if n.left}<span class="chip accent">{tt('upload.n_left', { n: n.left })}</span>{/if}
      <span class="spacer"></span>
      <a class="btn t-link" href="/c/{slug}/data" use:link>{tt('upload.see_images')}<Icon name="arrow-right" size={15} /></a>
    </div>
    <ul class="t-list">
      {#each items as it (it.id)}
        <li>
          <span class="grow ellipsis" title={it.file.name}>{it.file.name} <span class="faint">· {bytes(it.file.size)}</span></span>
          {#if it.state === 'up' || it.state === 'wait'}
            <span class="t-prog" role="progressbar" aria-valuenow={Math.round(it.pct * 100)} aria-valuemin="0" aria-valuemax="100"><i style:width="{it.pct * 100}%"></i></span>
          {:else if it.state === 'new'}
            <span class="chip ok">{tt('upload.new')}</span>
            {#each near(it) as m (m.image_id)}<a class="chip wait" href="/c/{slug}/data/label/{m.image_id}" use:link data-tip={tt('upload.near_hint', { d: m.distance })}>{tt('upload.near', { id: m.image_id })}</a>{/each}
            {#each warns(it) as w (w.code)}<span class="chip wait">{tt(`warn.${w.code}`)}</span>{/each}
            <a class="btn sm" href="/c/{slug}/data/label/{it.res.image_id}" use:link>{tt('upload.label')}</a>
          {:else if it.state === 'dup'}
            <span class="chip grey">{tt('upload.dup', { id: it.res.duplicate_of })}</span>
            <a class="btn sm ghost" href="/c/{slug}/data/label/{it.res.duplicate_of}" use:link>{tt('upload.open')}</a>
          {:else}
            <span class="chip fault" title={it.err}>{it.err}</span>
          {/if}
        </li>
      {/each}
    </ul>
  {:else}
    <p class="t-note">{tt('upload.empty_hint')}</p>
  {/if}
</div>
