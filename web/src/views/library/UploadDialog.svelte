<!--
  UploadDialog.svelte
  Shows: Upload photos in a dialog over the library: drag and drop or choose many files; each goes up as its own request with a progress bar (3 at a
         time); new, duplicate and near-duplicate results per file. Photos uploaded while a "My folder" is open are put into that folder.
  API data: POST /api/gt/images?name=&tags= (raw image body) -> {image_id, created, duplicate_of, warnings, near[]}; POST /api/library/folders/<id>/add.
-->
<script lang="ts">
  import { onMount } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import Modal from '../../lib/components/Modal.svelte';
  import { tt, bytes } from '../../lib/teacherTexts.svelte';
  import { tapi, rawUpload, errText } from '../../lib/api/teacher';

  type Item = { id: number; file: File; state: 'wait' | 'up' | 'new' | 'dup' | 'fail'; pct: number; res?: any; err?: string };
  let { files = [], folderId = null, folderName = '', onclose, onDone }: { files?: File[]; folderId?: number | null; folderName?: string; onclose: () => void; onDone: () => void } = $props();
  let items = $state<Item[]>([]);
  let tags = $state('');
  let over = $state(false);
  let input: HTMLInputElement;
  let seq = 0, running = 0, filed = 0;
  const LIMIT = 3;
  const isZip = (f: File) => /\.zip$/i.test(f.name) || f.type === 'application/zip';

  function add(list: FileList | File[]) {
    for (const file of Array.from(list)) {
      if (isZip(file)) { items.push({ id: ++seq, file, state: 'fail', pct: 0, err: tt('errors.use_import') }); continue; }
      items.push({ id: ++seq, file, state: 'wait', pct: 0 });
    }
    pump();
  }
  onMount(() => { if (files.length) add(files); });
  function pump() {
    while (running < LIMIT) {
      const it = items.find((x) => x.state === 'wait');
      if (!it) return;
      running++; it.state = 'up';
      const q = `/api/gt/images?name=${encodeURIComponent(it.file.name)}&tags=${encodeURIComponent(tags.trim())}`;
      rawUpload(q, it.file, (p) => (it.pct = p))
        .then((r) => { it.res = r; it.state = r.created ? 'new' : 'dup'; })
        .catch((e) => { it.state = 'fail'; it.err = errText(e); })
        .finally(() => { running--; pump(); if (!items.some((x) => x.state === 'wait' || x.state === 'up')) void fileThem(); });
    }
  }
  /** Everything is up: put the pictures into the open folder (new ones and duplicates alike). */
  async function fileThem() {
    if (folderId == null) return;
    const ids = items.filter((x) => x.state === 'new' || x.state === 'dup').map((x) => x.res?.image_id ?? x.res?.duplicate_of).filter(Boolean);
    if (ids.length === filed) return;
    filed = ids.length;
    try { await tapi.post(`/api/library/folders/${folderId}/add`, { image_ids: ids }); } catch { /* the pictures are safe in Unsorted */ }
  }
  function drop(e: DragEvent) { e.preventDefault(); over = false; if (e.dataTransfer?.files.length) add(e.dataTransfer.files); }
  const n = $derived({ new: items.filter((x) => x.state === 'new').length, dup: items.filter((x) => x.state === 'dup').length, fail: items.filter((x) => x.state === 'fail').length, left: items.filter((x) => x.state === 'wait' || x.state === 'up').length });
  const near = (it: Item) => (it.res?.near ?? []) as { image_id: number; distance: number }[];
  const warns = (it: Item) => ((it.res?.warnings ?? []) as { code: string }[]).filter((w) => w.code !== 'near_duplicate');
  const close = () => { onDone(); onclose(); };
</script>

<Modal title={tt('lib.upload_title')} onclose={close} wide>
  <div class="t-fld"><label for="up-tags">{tt('upload.tags')}</label><input id="up-tags" class="input" style="max-width:24rem" bind:value={tags} placeholder={tt('upload.tags_ph')} /><small>{tt('upload.tags_hint')}</small></div>
  {#if folderId != null}<p class="t-note"><Icon name="folder" size={14} /> {tt('lib.upload_into', { name: folderName })}</p>{/if}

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
    </div>
    <ul class="t-list ul">
      {#each items as it (it.id)}
        <li>
          <span class="grow ellipsis" title={it.file.name}>{it.file.name} <span class="faint">· {bytes(it.file.size)}</span></span>
          {#if it.state === 'up' || it.state === 'wait'}
            <span class="t-prog" role="progressbar" aria-valuenow={Math.round(it.pct * 100)} aria-valuemin="0" aria-valuemax="100"><i style:width="{it.pct * 100}%"></i></span>
          {:else if it.state === 'new'}
            <span class="chip ok">{tt('upload.new')}</span>
            {#each near(it) as m (m.image_id)}<span class="chip wait" data-tip={tt('upload.near_hint', { d: m.distance })}>{tt('upload.near', { id: m.image_id })}</span>{/each}
            {#each warns(it) as w (w.code)}<span class="chip wait">{tt(`warn.${w.code}`)}</span>{/each}
          {:else if it.state === 'dup'}
            <span class="chip grey">{tt('upload.dup', { id: it.res.duplicate_of })}</span>
          {:else}
            <span class="chip fault" title={it.err}>{it.err}</span>
          {/if}
        </li>
      {/each}
    </ul>
  {:else}
    <p class="t-note">{tt('upload.empty_hint')}</p>
  {/if}
  {#snippet footer()}<button class="btn primary" onclick={close}>{tt('lib.done')}</button>{/snippet}
</Modal>

<style>
  .ul { max-height: 280px; overflow: auto; margin-top: 8px; } .sum { margin-top: 10px; } .t-drop { margin-top: 10px; }
</style>
