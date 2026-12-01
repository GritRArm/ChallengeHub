<!--
  Contribute.svelte
  Shows: Validators send photos that may become ground truth (V-01…V-14). Tick the consent box, drop images (and,
         optionally, YOLO .txt label files with the same name), and see "My contributions": received, accepted or
         rejected (with the teacher's reason), label problems, and Withdraw while still received.
         The teacher reviews everything in Data → Inbox; validators never see pools or other people's photos.
  API data: POST /api/gt/contributions?name=&consent=1&note=&challenge_id=&batch= (raw image; 201 new, 200 already sent),
         POST /api/gt/contributions/<id>/labels (raw YOLO text), GET /api/gt/contributions, POST .../<id>/withdraw.
-->
<script lang="ts">
  import { untrack } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import SectionTabs from '../../lib/components/teacher/SectionTabs.svelte';
  import Skeleton from '../../lib/components/Skeleton.svelte';
  import { tt } from '../../lib/teacherTexts.svelte';
  import { tapi, errText, rawUpload, challenge, blobUrl } from '../../lib/api/teacher';
  import { dayTime } from '../../lib/format';
  import { toast } from '../../lib/toast.svelte';

  let { slug }: { slug: string } = $props();
  type Mine = { id: number; state: string; orig_name: string; created_at: string; reason?: string; note?: string; thumb: string | null; label_errors: unknown[] };
  type Item = { id: number; file: File; label?: File; state: 'wait' | 'up' | 'new' | 'dup' | 'fail'; pct: number; err?: string; labelErrors?: number };

  let consent = $state(false);
  let note = $state('');
  let over = $state(false);
  let input: HTMLInputElement;
  let items = $state<Item[]>([]);
  let mine = $state<Mine[] | null>(null);
  let err = $state('');
  let cid = $state<number | null>(null);
  let seq = 0;
  let running = 0;
  const LIMIT = 3;
  const batch = Math.random().toString(36).slice(2, 12);

  function loadMine() { tapi.get('/api/gt/contributions').then((r) => (mine = r.items)).catch((e) => { err = errText(e); mine = []; }); }
  $effect(() => { untrack(() => { loadMine(); challenge(slug).then((c) => (cid = c.id)).catch(() => (cid = null)); }); });

  const stem = (n: string) => n.replace(/\.[^.]+$/, '').toLowerCase();
  function add(files: FileList | File[]) {
    if (!consent) { toast(tt('contrib.need_consent')); return; }
    const all = Array.from(files);
    const labels = new Map(all.filter((f) => /\.txt$/i.test(f.name)).map((f) => [stem(f.name), f]));
    for (const f of all) {
      if (/\.txt$/i.test(f.name)) continue;
      items.push({ id: ++seq, file: f, label: labels.get(stem(f.name)), state: 'wait', pct: 0 });
    }
    pump();
  }
  function pump() {
    while (running < LIMIT) {
      const it = items.find((x) => x.state === 'wait');
      if (!it) { if (!running) loadMine(); return; }
      running++; it.state = 'up';
      const q = `/api/gt/contributions?name=${encodeURIComponent(it.file.name)}&consent=1&note=${encodeURIComponent(note.trim())}`
        + `${cid ? `&challenge_id=${cid}` : ''}&batch=${batch}`;
      rawUpload(q, it.file, (p) => (it.pct = p))
        .then(async (r) => {
          it.state = r._status === 200 ? 'dup' : 'new';
          if (it.label && it.state === 'new') {
            const lr = await rawUpload(`/api/gt/contributions/${r.id}/labels`, new Blob([await it.label.text()], { type: 'text/plain' }));
            it.labelErrors = (lr.label_errors ?? []).length;
          }
        })
        .catch((e) => { it.state = 'fail'; it.err = errText(e); })
        .finally(() => { running--; pump(); });
    }
  }
  function drop(e: DragEvent) { e.preventDefault(); over = false; if (e.dataTransfer?.files.length) add(e.dataTransfer.files); }
  async function withdraw(m: Mine) {
    try { await tapi.post(`/api/gt/contributions/${m.id}/withdraw`, {}); toast(tt('contrib.withdrawn')); loadMine(); }
    catch (e) { toast(errText(e)); }
  }
  const n = $derived({ new: items.filter((x) => x.state === 'new').length, dup: items.filter((x) => x.state === 'dup').length,
    fail: items.filter((x) => x.state === 'fail').length, left: items.filter((x) => x.state === 'wait' || x.state === 'up').length });
  const tone = (s: string) => ({ received: 'accent', accepted: 'ok', rejected: 'fault', withdrawn: 'grey' } as Record<string, string>)[s] ?? 'grey';
</script>

<div class="page">
  <SectionTabs area="validate" {slug} active="contribute" />
  <p class="t-note">{tt('contrib.intro')}</p>
  {#if err}<p class="t-err" role="alert">{err}</p>{/if}

  <div class="opts glass">
    <label class="check"><input type="checkbox" bind:checked={consent} /> <span>{tt('contrib.consent')}</span></label>
    <div class="t-fld"><label for="ct-note">{tt('contrib.note')}</label>
      <input id="ct-note" class="input" maxlength="300" bind:value={note} placeholder={tt('contrib.note_ph')} /></div>
  </div>

  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <div class="t-drop" class:over class:off={!consent} ondragover={(e) => { e.preventDefault(); over = consent; }} ondragleave={() => (over = false)} ondrop={drop}>
    <span class="ico"><Icon name="image-plus" size={26} /></span>
    <b>{tt('contrib.drop')}</b>
    <span class="faint">{tt('contrib.formats')}</span>
    <button class="btn primary" disabled={!consent} onclick={() => input.click()}><Icon name="upload" size={15} />{tt('upload.choose')}</button>
    <input bind:this={input} type="file" accept="image/*,.heic,.avif,.txt" multiple hidden onchange={(e) => { add(e.currentTarget.files ?? []); e.currentTarget.value = ''; }} aria-label={tt('upload.choose')} />
    {#if !consent}<span class="faint small">{tt('contrib.need_consent')}</span>{/if}
  </div>

  {#if items.length}
    <div class="t-bar sum" aria-live="polite">
      <span class="chip ok"><Icon name="check" size={12} />{tt('contrib.n_new', { n: n.new })}</span>
      {#if n.dup}<span class="chip grey">{tt('contrib.n_dup', { n: n.dup })}</span>{/if}
      {#if n.fail}<span class="chip fault">{tt('upload.n_fail', { n: n.fail })}</span>{/if}
      {#if n.left}<span class="chip accent">{tt('upload.n_left', { n: n.left })}</span>{/if}
    </div>
    <ul class="t-list">
      {#each items as it (it.id)}
        <li>
          <span class="grow ellipsis" title={it.file.name}>{it.file.name}{#if it.label}<span class="faint"> + {it.label.name}</span>{/if}</span>
          {#if it.state === 'up' || it.state === 'wait'}
            <span class="t-prog" role="progressbar" aria-valuenow={Math.round(it.pct * 100)} aria-valuemin="0" aria-valuemax="100"><i style:width="{it.pct * 100}%"></i></span>
          {:else if it.state === 'new'}
            <span class="chip ok">{tt('contrib.s.received')}</span>
            {#if it.labelErrors}<span class="chip wait">{tt('contrib.label_errors', { n: it.labelErrors })}</span>{/if}
          {:else if it.state === 'dup'}
            <span class="chip grey">{tt('contrib.already')}</span>
          {:else}
            <span class="chip fault" title={it.err}>{it.err}</span>
          {/if}
        </li>
      {/each}
    </ul>
  {/if}

  <section class="glass mine">
    <header><h2>{tt('contrib.mine')}</h2>{#if mine}<span class="chip num">{mine.length}</span>{/if}</header>
    {#if !mine}
      {#each Array(3) as _, i (i)}<div class="row"><Skeleton w="56px" h="42px" r="8px" /><Skeleton w="60%" h="1rem" /></div>{/each}
    {:else if !mine.length}
      <p class="faint">{tt('contrib.none')}</p>
    {:else}
      {#each mine as m (m.id)}
        <div class="row">
          {#if m.thumb}<img src={blobUrl(m.thumb)} alt="" loading="lazy" />{:else}<span class="noimg"><Icon name="image" size={18} /></span>{/if}
          <span class="grow col">
            <b class="ellipsis">{m.orig_name}</b>
            <span class="faint small">{dayTime(m.created_at)}{#if m.note} · {m.note}{/if}</span>
            {#if m.reason}<span class="why small">{tt('contrib.reason', { r: m.reason })}</span>{/if}
          </span>
          {#if m.label_errors?.length}<span class="chip wait">{tt('contrib.label_errors', { n: m.label_errors.length })}</span>{/if}
          <span class="chip {tone(m.state)}">{tt(`contrib.s.${m.state}`)}</span>
          {#if m.state === 'received'}<button class="btn sm ghost" onclick={() => withdraw(m)}>{tt('contrib.withdraw')}</button>{/if}
        </div>
      {/each}
    {/if}
  </section>
</div>

<style>
  .opts { display: flex; flex-wrap: wrap; align-items: flex-end; gap: 16px 28px; padding: 14px 16px; border-radius: var(--radius-md); margin-bottom: 12px; }
  .opts .t-fld { flex: 1 1 260px; margin: 0; }
  .check { display: flex; align-items: center; gap: 10px; max-width: 46ch; cursor: pointer; }
  .check input { width: 18px; height: 18px; accent-color: var(--accent-3); flex: none; }
  .t-drop.off { opacity: 0.6; }
  .small { font-size: 0.8rem; }
  .mine { margin-top: 16px; padding: 14px 16px; border-radius: var(--radius-md); display: flex; flex-direction: column; gap: 10px; }
  .mine header { display: flex; align-items: center; gap: 10px; }
  .row { display: flex; align-items: center; gap: 12px; min-width: 0; padding: 6px 0; border-top: 1px solid var(--border); }
  .row:first-of-type { border-top: 0; }
  .row img, .noimg { width: 56px; height: 42px; object-fit: cover; border-radius: 8px; flex: none; background: var(--s3); display: inline-flex; align-items: center; justify-content: center; color: var(--t3); }
  .grow { flex: 1; min-width: 0; } .col { display: flex; flex-direction: column; gap: 2px; }
  .why { color: var(--fault); }
  @media (max-width: 640px) { .row { flex-wrap: wrap; } }
</style>
