<!--
  LabelDrawer.svelte
  Shows: The side panel of the labeling window: the list of boxes (pick, change class, delete), QA warnings, the version history with
         revert, image status actions (reject, quarantine, retire ...), flip/rotate of the labels, and "Pre-label with a model"
         (version 0 "model", never reviewed until a person saves; shows the failure category with Retry).
  API data: POST /api/challenges/<slug>/prelabel {image_ids} -> {job_id}, GET /api/jobs/<id>, plus the Editor's calls
            (.../revert, .../transform, .../status).
-->
<script lang="ts">
  import { onDestroy } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import Confirm from '../../lib/components/teacher/Confirm.svelte';
  import Popover from '../../shell/Popover.svelte';
  import { tt } from '../../lib/teacherTexts.svelte';
  import { tapi, errText } from '../../lib/api/teacher';
  import { toast } from '../../lib/toast.svelte';
  import { session } from '../../lib/session.svelte';
  import { dayTime } from '../../lib/format';
  import type { Editor } from './editor.svelte';
  import { classColor, qa } from './labelmath';

  let { ed, classes, slug, onclose }: { ed: Editor; classes: { key: string; name?: string }[]; slug: string; onclose: () => void } = $props();
  let statusAsk = $state<string | null>(null);
  const local = $derived(ed.img ? qa(ed.boxes, ed.img.w, ed.img.h) : []);
  const wlabel = (w: { code: string; i: number; j?: number }) => tt(`label.qa.${w.code}`, { i: w.i + 1, j: (w.j ?? 0) + 1 });
  const verTone = (s: string) => (s === 'reviewed' || s === 'frozen' ? 'ok' : s === 'saved' ? 'accent' : 'grey');
  const imgWarns = $derived((ed.img?.warnings ?? []) as { code: string }[]);
  const idx = (k: string) => Math.max(0, classes.findIndex((c) => c.key === k));

  const NEED_REASON = new Set(['reject', 'quarantine', 'retire', 'unreview']);
  const NEXT: Record<string, string[]> = {
    inbox: ['start_labeling', 'reject', 'quarantine', 'retire'], labeling: ['submit_review', 'reject', 'quarantine', 'retire'],
    review: ['send_back', 'reject', 'quarantine', 'retire'], accepted: ['unreview', 'quarantine', 'retire', 'reject'],
    rejected: ['reconsider', 'quarantine', 'retire'], quarantine: ['release'], retired: ['restore'],
  };
  const more = $derived(ed.img ? NEXT[ed.img.status] ?? [] : []);
  async function pickStatus(action: string) {
    if (NEED_REASON.has(action)) statusAsk = action;
    else { try { await ed.setStatus(action); } catch (e) { ed.err = errText(e); } }
  }

  // ---- model pre-label (D-41, D-42): one job per press; a failure writes nothing and names its category
  type Pre = { state: 'running' | 'failed' | 'nothing'; category?: string; msg?: string };
  let pre = $state<Pre | null>(null);
  let preGen = 0;
  const isTeacher = $derived(session.me?.role === 'teacher');
  onDestroy(() => { preGen++; });
  $effect(() => { void ed.id; pre = null; preGen++; });
  async function prelabel() {
    const gen = ++preGen, imageId = ed.id;
    pre = { state: 'running' };
    try {
      const { job_id } = await tapi.post(`/api/challenges/${slug}/prelabel`, { image_ids: [imageId] });
      for (let n = 0; n < 300; n++) {
        await new Promise((r) => setTimeout(r, n < 3 ? 500 : 1500));
        if (gen !== preGen) return;
        const j = await tapi.get(`/api/jobs/${job_id}`);
        if (j.state === 'done') {
          if (!j.result?.ok) { pre = { state: 'failed', category: j.result?.category ?? 'server' }; return; }
          if (!j.result.saved) { pre = { state: 'nothing' }; return; }
          pre = null;
          if (imageId === ed.id) { await ed.refresh(); toast(tt('label.prelabel_done')); }
          return;
        }
        if (j.state === 'failed' || j.state === 'cancelled') { pre = { state: 'failed', category: 'server' }; return; }
      }
      pre = { state: 'failed', category: 'timeout' };
    } catch (e) { if (gen === preGen) pre = { state: 'failed', msg: errText(e) }; }
  }
</script>

<aside class="dr glass glass-strong" aria-label={tt('lm.panel')}>
  <header><h2>{tt('lm.panel')}</h2><button class="icon-btn" onclick={onclose} aria-label={tt('lm.panel_close')}><Icon name="x" size={16} /></button></header>
  <div class="scroll">
    <div class="acts">
      {#if isTeacher && slug}
        <button class="btn sm" disabled={!ed.ready || ed.dirty || !!ed.head || pre?.state === 'running'} onclick={prelabel} data-tip={ed.head ? tt('label.prelabel_has_labels') : tt('label.prelabel_note')}><Icon name="sparkles" size={14} />{tt('label.prelabel')}</button>
      {/if}
      <Popover align="start" label={tt('label.more')}>
        {#snippet trigger()}<span class="btn sm ghost"><Icon name="ellipsis" size={15} />{tt('lm.more')}</span>{/snippet}
        {#snippet children(close)}
          {#each more as a (a)}<button class="mi" onclick={() => { close(); void pickStatus(a); }}>{tt(`label.status.${a}`)}</button>{/each}
          {#if ed.head && !ed.dirty}
            <hr />
            {#each ['flip_h', 'flip_v', 'rot90', 'rot180', 'rot270'] as op (op)}<button class="mi" onclick={() => { close(); void ed.transform(op); }}>{tt(`label.op.${op}`)}</button>{/each}
            {#if ed.img?.exif_orientation > 1}<button class="mi" onclick={() => { close(); void ed.transform('exif'); }}>{tt('label.op.exif')}</button>{/if}
          {/if}
        {/snippet}
      </Popover>
    </div>
    {#if pre}
      <div class="pre" role="status">
        {#if pre.state === 'running'}<p class="t-info"><Icon name="timer" size={14} /> {tt('label.prelabel_running')}</p>
        {:else if pre.state === 'nothing'}<p class="t-info"><Icon name="info" size={14} /> {tt('label.prelabel_nothing')}</p>
        {:else}
          <p class="t-err" role="alert">{pre.msg ?? tt('label.prelabel_failed', { why: tt(`category.${pre.category}`) })} {tt('label.prelabel_none_written')}</p>
          <button class="btn sm" onclick={prelabel}><Icon name="refresh-cw" size={14} />{tt('label.prelabel_retry')}</button>
        {/if}
      </div>
    {/if}

    <section aria-label={tt('label.boxes')}>
      <h3>{tt('label.boxes')} <span class="faint num">{ed.boxes.length}</span></h3>
      {#if !ed.boxes.length}<p class="t-note">{tt('label.no_boxes')}</p>{/if}
      <ul class="t-list bl">
        {#each ed.boxes as b, i (i)}
          <li class:on={i === ed.sel}>
            <button class="pick" onclick={() => { ed.sel = i; ed.touch(); }} aria-label={tt('label.select_box', { n: i + 1 })} aria-pressed={i === ed.sel}><span class="dot" style:background={classColor(idx(b.k))}></span><b class="num">{i + 1}</b></button>
            <select class="input sm" value={b.k} onchange={(e) => ed.setBoxClass(i, e.currentTarget.value)} aria-label={tt('label.class_of', { n: i + 1 })}>
              {#each classes as c (c.key)}<option value={c.key}>{c.name ?? c.key}</option>{/each}
              {#if !classes.some((c) => c.key === b.k)}<option value={b.k}>{b.k}</option>{/if}
            </select>
            <button class="icon-btn sm" onclick={() => ed.remove(i)} aria-label={tt('label.delete_box', { n: i + 1 })}><Icon name="x" size={14} /></button>
          </li>
        {/each}
      </ul>
      {#if local.length}
        <div class="t-warn qa"><b>{tt('label.qa')}</b>
          <ul class="w">{#each local as w (w.i + w.code + (w.j ?? ''))}<li><button class="lnk" onclick={() => { ed.sel = w.i; ed.touch(); }}>{wlabel(w)}</button></li>{/each}</ul>
        </div>
      {/if}
      {#if imgWarns.length}<div class="t-chips">{#each imgWarns as w, i (i)}<span class="chip wait">{tt(`warn.${w.code}`)}</span>{/each}</div>{/if}
      {#if ed.badIdx.length}<p class="t-err">{tt('label.bad_boxes', { n: ed.badIdx.length })}</p>{/if}
    </section>

    <section aria-label={tt('label.versions')}>
      <h3>{tt('label.versions')}</h3>
      <ul class="t-list vl">
        {#each [...(ed.lab?.versions ?? [])].reverse() as v (v.version)}
          <li><span class="num">v{v.version}</span><span class="chip {verTone(v.status)}">{tt(`label.vs.${v.status}`)}</span><span class="faint num bn" data-tip={tt('images.boxes')}>{v.n_boxes}<Icon name="square-dashed" size={12} /></span>
            <span class="faint grow ellipsis" title={v.note}>{v.author_kind === 'model' ? tt('label.model') : dayTime(v.created_at)}</span>
            {#if v.version !== ed.head?.version}<button class="btn sm ghost" disabled={ed.dirty} data-tip={ed.dirty ? tt('label.revert_dirty') : undefined} onclick={() => ed.revert(v.version)}><Icon name="rotate-ccw" size={13} />{tt('label.revert')}</button>{/if}</li>
        {:else}<li class="faint">{tt('label.no_versions')}</li>{/each}
      </ul>
    </section>
  </div>
</aside>

{#if statusAsk}
  <Confirm title={tt(`label.status.${statusAsk}`)} text={tt(`label.status_text.${statusAsk}`)} reason danger={statusAsk === 'reject'} run={async (v) => { await ed.setStatus(statusAsk!, v.reason); }} onclose={() => (statusAsk = null)} />
{/if}

<style>
  .dr { position: absolute; right: 0; top: 0; bottom: 0; width: min(340px, 92%); z-index: 6; display: flex; flex-direction: column; border-left: 1px solid var(--border-strong); border-radius: 0; }
  header { display: flex; align-items: center; justify-content: space-between; padding: 8px 8px 4px 14px; } h2 { font-size: 0.95rem; } h3 { font-size: 0.86rem; color: var(--t2); margin: 0 0 6px; text-transform: uppercase; letter-spacing: 0.05em; }
  .scroll { overflow: auto; padding: 4px 12px 14px; display: flex; flex-direction: column; gap: 14px; min-height: 0; }
  .acts { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; } .pre { display: flex; flex-direction: column; align-items: flex-start; gap: 6px; }
  .bl { max-height: 240px; overflow: auto; } .bl li { padding: 4px 6px; flex-wrap: nowrap; gap: 6px; } .bl li.on { border-color: var(--accent-3); background: var(--accent-1); }
  .pick { all: unset; cursor: pointer; display: inline-flex; align-items: center; gap: 6px; padding: 2px 4px; border-radius: 6px; } .pick:focus-visible { outline: 2px solid var(--accent-3); }
  .dot { width: 10px; height: 10px; border-radius: 3px; } .input.sm { min-height: 28px; padding: 2px 6px; font-size: 0.88rem; flex: 1; min-width: 0; }
  .icon-btn.sm { width: 26px; height: 26px; }
  .vl li { flex-wrap: nowrap; gap: 8px; padding: 6px 10px; font-size: 0.9rem; } .vl .bn { display: inline-flex; align-items: center; gap: 3px; } .vl .btn { margin-left: auto; flex: none; }
  .qa .w { margin: 4px 0 0; padding-left: 1.1rem; } .lnk { all: unset; cursor: pointer; text-decoration: underline; text-underline-offset: 3px; } .lnk:focus-visible { outline: 2px solid var(--accent-3); }
  .mi { all: unset; display: block; width: 100%; box-sizing: border-box; padding: 8px 12px; border-radius: var(--radius-sm); cursor: pointer; color: var(--t1); font-size: 0.92rem; } .mi:hover, .mi:focus-visible { background: var(--accent-1); } hr { border: 0; border-top: 1px solid var(--border); margin: 4px 0; }
</style>
