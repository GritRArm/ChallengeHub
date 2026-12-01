<!--
  Import.svelte
  Shows: YOLO zip import as one clear page of three steps: 1 choose the zip, 2 read the report and match class names, 3 commit with progress and a result list.
  API data: POST /api/gt/imports?name=&challenge_id= (raw zip), GET /api/gt/imports/<id>, POST /api/gt/imports/<id>/commit {mapping}, DELETE /api/gt/imports/<id>.
-->
<script lang="ts">
  import { onDestroy, untrack } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import SectionTabs from '../../lib/components/teacher/SectionTabs.svelte';
  import { link } from '../../lib/router.svelte';
  import { tt, bytes } from '../../lib/teacherTexts.svelte';
  import { tapi, rawUpload, challenge, errText, type Chal } from '../../lib/api/teacher';

  let { slug }: { slug: string } = $props();
  let ch = $state<Chal | null>(null);
  let file = $state<File | null>(null);
  let pct = $state(0);
  let busy = $state(false);
  let err = $state('');
  let imp = $state<any>(null);
  let mapping = $state<Record<string, string>>({});          // class id -> challenge key, '' = leave out
  let over = $state(false);
  let input = $state<HTMLInputElement>();
  let timer: number | undefined;

  $effect(() => { untrack(() => { void challenge(slug).then((c) => (ch = c)).catch(() => {}); }); });
  onDestroy(() => clearTimeout(timer));

  const rep = $derived(imp?.report ?? {});
  const cl = $derived(rep.classes ?? {});
  const used = $derived(Object.entries(cl.used ?? {}) as [string, number][]);
  const names = $derived((cl.names ?? null) as string[] | null);
  const step = $derived(!imp ? 1 : imp.status === 'ready' || imp.status === 'failed' ? 2 : 3);
  const mapped = $derived(used.every(([id]) => id in mapping));
  /** The report caps long lists as {items, total}; show the total. */
  const cnt = (x: any): number => (x == null ? 0 : typeof x.total === 'number' ? x.total : Array.isArray(x) ? x.length : 0);
  const problems = $derived(Object.entries(rep.label_problems?.counts ?? {}) as [string, number][]);

  function pick(f: File | undefined) { if (f) { file = f; err = ''; } }
  async function analyze() {
    if (!file || !ch) return;
    busy = true; err = ''; pct = 0;
    try {
      const r = await rawUpload(`/api/gt/imports?name=${encodeURIComponent(file.name)}&challenge_id=${ch.id}`, file, (p) => (pct = p));
      imp = r.import;
      mapping = Object.fromEntries(Object.entries((imp.report.classes?.proposal ?? {}) as Record<string, string | null>).map(([k, v]) => [k, v ?? '']));
      if (imp.status === 'done') poll();
    } catch (e) { err = errText(e); } finally { busy = false; }
  }
  async function commit() {
    busy = true; err = '';
    try {
      const m = Object.fromEntries(Object.entries(mapping).map(([k, v]) => [k, v || null]));
      const r = await tapi.post(`/api/gt/imports/${imp.id}/commit`, { mapping: m });
      imp = r.import; poll();
    } catch (e) { err = errText(e); } finally { busy = false; }
  }
  function poll() {
    clearTimeout(timer);
    timer = window.setTimeout(async () => {
      try { imp = (await tapi.get(`/api/gt/imports/${imp.id}`)).import; } catch (e) { err = errText(e); return; }
      if (imp.status === 'committing') poll();
    }, 700);
  }
  async function cancel() {
    try { await tapi.del(`/api/gt/imports/${imp.id}`); } catch (e) { err = errText(e); return; }
    imp = null; file = null;
  }
  const res = $derived(imp?.result ?? {});
</script>

<div class="page">
  <SectionTabs area="data" {slug} active="import" />

  <section class="t-card glass" class:off={false}>
    <header class="t-step" class:done={step > 1}><span class="n">{step > 1 ? '✓' : '1'}</span><h2>{tt('import.s1')}</h2></header>
    {#if step === 1}
      <!-- svelte-ignore a11y_no_static_element_interactions -->
      <div class="t-drop" class:over ondragover={(e) => { e.preventDefault(); over = true; }} ondragleave={() => (over = false)} ondrop={(e) => { e.preventDefault(); over = false; pick(e.dataTransfer?.files[0]); }}>
        <span class="ico"><Icon name="file-archive" size={26} /></span>
        <b>{file ? file.name : tt('import.drop')}</b>
        <span class="faint">{file ? bytes(file.size) : tt('import.hint')}</span>
        <div class="t-bar">
          <button class="btn" onclick={() => input?.click()}>{tt('import.choose')}</button>
          <button class="btn primary" disabled={!file || busy || !ch} onclick={analyze}><Icon name="search" size={15} />{tt('import.analyze')}</button>
        </div>
        <input bind:this={input} type="file" accept=".zip,application/zip" hidden onchange={(e) => pick(e.currentTarget.files?.[0])} aria-label={tt('import.choose')} />
        {#if busy}<span class="t-prog" role="progressbar" style="width:min(320px,100%)" aria-valuenow={Math.round(pct * 100)} aria-valuemin="0" aria-valuemax="100"><i style:width="{pct * 100}%"></i></span>{/if}
      </div>
    {:else}
      <p class="t-note">{imp.name} · {bytes(imp.size)}</p>
    {/if}
  </section>

  {#if imp && step >= 2}
    <section class="t-card glass">
      <header class="t-step" class:done={step > 2}><span class="n">{step > 2 ? '✓' : '2'}</span><h2>{tt('import.s2')}</h2></header>
      <div class="t-tiles">
        <div class="t-tile"><b>{rep.images?.unique ?? 0}</b><span>{tt('import.images')}</span></div>
        <div class="t-tile ok"><b>{rep.images?.paired ?? 0}</b><span>{tt('import.paired')}</span></div>
        <div class="t-tile" class:wait={rep.images?.unlabeled}><b>{rep.images?.unlabeled ?? 0}</b><span>{tt('import.unpaired')}</span></div>
        <div class="t-tile" class:wait={cnt(rep.orphan_labels)}><b>{cnt(rep.orphan_labels)}</b><span>{tt('import.orphans')}</span></div>
        <div class="t-tile"><b>{rep.empty_labels ?? 0}</b><span>{tt('import.negatives')}</span></div>
      </div>

      {#if (cnt(rep.images?.duplicates_in_zip) || cnt(rep.images?.ambiguous) || cnt(rep.images?.oversize) || cnt(rep.skipped) || problems.length || rep.junk_ignored)}
        <div class="t-warn">
          <b>{tt('import.warnings')}</b>
          <ul class="w">
            {#if cnt(rep.images.duplicates_in_zip)}<li>{tt('import.w.dups', { n: cnt(rep.images.duplicates_in_zip) })}</li>{/if}
            {#if cnt(rep.images.ambiguous)}<li>{tt('import.w.ambiguous', { n: cnt(rep.images.ambiguous) })}</li>{/if}
            {#if cnt(rep.images.oversize)}<li>{tt('import.w.oversize', { n: cnt(rep.images.oversize) })}</li>{/if}
            {#if cnt(rep.skipped)}<li>{tt('import.w.skipped', { n: cnt(rep.skipped) })}</li>{/if}
            {#if rep.junk_ignored}<li>{tt('import.w.junk', { n: rep.junk_ignored })}</li>{/if}
            {#each problems as [code, n] (code)}<li>{tt(`import.problem.${code}`, { n })}</li>{/each}
          </ul>
        </div>
      {/if}
      {#if rep.label_problems?.samples?.length}
        <details><summary>{tt('import.samples')}</summary>
          <ul class="t-list">{#each rep.label_problems.samples as s (s.label)}<li><span class="t-mono grow">{s.label}</span>{#each s.lines.slice(0, 3) as l (l.line)}<span class="chip wait">{tt('import.line', { n: l.line })} · {tt(`import.problem.${l.code}`, { n: 1 })}</span>{/each}</li>{/each}</ul>
        </details>
      {/if}
      {#if Object.keys(rep.tags ?? {}).length}<div class="t-chips">{#each Object.entries(rep.tags) as [tag, n] (tag)}<span class="chip accent"><Icon name="tag" size={12} />{tag} · {n}</span>{/each}</div>{/if}

      <h3>{tt('import.classes')}</h3>
      {#if !names}<p class="t-info">{tt('import.no_names')}</p>{/if}
      {#if !used.length}
        <p class="t-note">{tt('import.no_boxes')}</p>
      {:else}
        <ul class="t-list" aria-label={tt('import.classes')}>
          {#each used as [id, n] (id)}
            <li>
              <span class="grow"><b>{names?.[+id] ?? tt('import.class_n', { n: id })}</b> <span class="faint num">· {n === 1 ? tt('import.box_1') : tt('import.boxes_n', { n })}</span></span>
              <Icon name="arrow-right" size={15} />
              <select class="input" style="width:12rem" bind:value={mapping[id]} aria-label={tt('import.map_to', { name: names?.[+id] ?? id })}>
                <option value="" disabled={false}>{tt('import.leave_out')}</option>
                {#each ch?.classes ?? [] as c (c.key)}<option value={c.key}>{c.name ?? c.key}</option>{/each}
              </select>
            </li>
          {/each}
        </ul>
      {/if}
      {#if err}<p class="t-err" role="alert">{err}</p>{/if}
      <div class="t-bar">
        <button class="btn primary" disabled={busy || !mapped || imp.status === 'failed' && false} onclick={commit}><Icon name="check" size={15} />{tt('import.commit', { n: rep.images?.unique ?? 0 })}</button>
        <button class="btn ghost" onclick={cancel}>{tt('import.cancel')}</button>
      </div>
    </section>
  {/if}

  {#if imp && step === 3}
    <section class="t-card glass" aria-live="polite">
      <header class="t-step" class:done={imp.status === 'done'}><span class="n">{imp.status === 'done' ? '✓' : '3'}</span><h2>{imp.status === 'done' ? tt('import.done') : tt('import.s3')}</h2></header>
      {#if imp.status === 'committing'}
        <div class="t-bar"><span class="t-prog" role="progressbar" aria-valuenow={imp.progress} aria-valuemin="0" aria-valuemax={imp.total}><i style:width="{imp.total ? (imp.progress / imp.total) * 100 : 4}%"></i></span><b class="num">{imp.progress}/{imp.total || '…'}</b></div>
      {:else if imp.status === 'done'}
        <div class="t-tiles">
          <div class="t-tile ok"><b>{res.ingested ?? 0}</b><span>{tt('import.r.new')}</span></div>
          <div class="t-tile grey"><b>{res.duplicates ?? 0}</b><span>{tt('import.r.dups')}</span></div>
          <div class="t-tile"><b>{res.labeled ?? 0}</b><span>{tt('import.r.labeled')}</span></div>
          <div class="t-tile"><b>{res.negatives ?? 0}</b><span>{tt('import.r.negatives')}</span></div>
          <div class="t-tile" class:wait={res.needs_review?.length}><b>{res.needs_review?.length ?? 0}</b><span>{tt('import.r.review')}</span></div>
        </div>
        {#if res.exif_oriented?.length}
          <details open>
            <summary>{tt('import.exif', { n: res.exif_oriented.length })}</summary>
            <p class="t-note">{tt('import.exif_hint')}</p>
            <ul class="t-list">{#each res.exif_oriented.slice(0, 50) as x (x.image_id)}<li><span class="grow ellipsis">{x.name}</span><span class="chip">{tt('import.orient', { n: x.orientation })}</span><a class="btn sm" href="/c/{slug}/data/label/{x.image_id}" use:link>{tt('import.check')}</a></li>{/each}</ul>
          </details>
        {/if}
        {#if res.failed?.length}<div class="t-warn"><b>{tt('import.r.failed', { n: res.failed.length })}</b><ul class="w">{#each res.failed.slice(0, 20) as x (x.name)}<li class="t-mono">{x.name} · {tt(`errors.${x.code}`)}</li>{/each}</ul></div>{/if}
        <div class="t-bar"><a class="btn primary t-link" href="/c/{slug}/data?status=review" use:link>{tt('import.open_review')}<Icon name="arrow-right" size={15} /></a></div>
      {:else}
        <p class="t-err">{imp.error || tt('errors.server')}</p>
      {/if}
    </section>
  {/if}
</div>

<style>
  .w { margin: 6px 0 0; padding-left: 1.1rem; display: flex; flex-direction: column; gap: 2px; }
  details > summary { cursor: pointer; color: var(--t2); } details[open] > summary { margin-bottom: 8px; }
  h3 { font-size: 0.95rem; }
</style>
