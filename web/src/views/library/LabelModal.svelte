<!--
  LabelModal.svelte
  Shows: The labeling window over the library (like Ultralytics): class chips with the keys 1-9, the picture with the crosshair in the
         active class colour, 9-handle boxes, undo/redo, <- -> for the previous/next picture (saves first), Enter = approve and go to the
         next, Esc closes (asks when unsaved), a footer with the shortcuts, the zoom % and "12 / 48". A side panel lists boxes,
         QA warnings, versions and status actions. Drafts, the 409 merge, the final-pool unfreeze ask and the model pre-label are kept.
  API data: the label APIs through editor.svelte.ts; GET /api/challenges/<slug> for the class list.
-->
<script lang="ts">
  import { onDestroy, onMount, untrack } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import Modal from '../../lib/components/Modal.svelte';
  import Confirm from '../../lib/components/teacher/Confirm.svelte';
  import Skeleton from '../../lib/components/Skeleton.svelte';
  import { tt } from '../../lib/teacherTexts.svelte';
  import { challenge, errText, type Chal } from '../../lib/api/teacher';
  import { toast } from '../../lib/toast.svelte';
  import { clock as hhmm } from '../../lib/format';
  import { Editor } from './editor.svelte';
  import LabelCanvas from './LabelCanvas.svelte';
  import LabelDrawer from './LabelDrawer.svelte';
  import { classColor, clamp, move, type Box } from './labelmath';
  import type { LabelPatch } from './types';

  let { ids, start, folderName = '', defaultSlug = '', challenges = [], onclose, onpatch }: {
    ids: number[]; start: number; folderName?: string; defaultSlug?: string;
    challenges?: { slug: string; title: string; state?: string }[];
    onclose: () => void; onpatch?: (p: LabelPatch) => void;
  } = $props();

  const ed = new Editor();
  // svelte-ignore state_referenced_locally
  let idx = $state(Math.max(0, ids.indexOf(start)));
  let root: HTMLDivElement;
  let canvas: LabelCanvas;
  let cur = $state(0);
  let zoomPct = $state(100);
  let slug = $state('');
  const chals = new Map<string, Chal>();
  let classes = $state<{ key: string; name?: string }[]>([]);
  let panel = $state(false);
  let help = $state(false);
  let leave = $state(false);
  let busy = false;
  let timer: number | undefined;

  const id = $derived(ids[idx] ?? 0);
  const phone = $derived(typeof window !== 'undefined' && window.innerWidth < 700);
  const LAST = 'chub.lib.challenge';

  // ---- challenge (class list) ----------------------------------------------------------------------------------------
  async function useChallenge(s: string) {
    slug = s;
    try { localStorage.setItem(LAST, s); } catch { /* optional */ }
    if (!s) { classes = []; ed.challengeId = 0; ed.classKeys = []; return; }
    try {
      let c = chals.get(s);
      if (!c) { c = await challenge(s); chals.set(s, c); }
      classes = c.classes.map((x) => ({ key: x.key, name: x.name ?? x.key }));
      ed.challengeId = c.id; ed.classKeys = classes.map((x) => x.key);
      cur = clamp(cur, 0, Math.max(0, classes.length - 1));
    } catch (e) { ed.err = errText(e); }
  }
  /** After a picture loads: if it has boxes of classes the chosen challenge lacks, switch to one that has them all. */
  async function matchChallenge() {
    const keys = [...new Set(ed.boxes.map((b) => b.k))];
    if (!keys.length || keys.every((k) => ed.classKeys.includes(k))) return;
    for (const c of challenges) {
      let ch = chals.get(c.slug);
      if (!ch) { try { ch = await challenge(c.slug); chals.set(c.slug, ch); } catch { continue; } }
      if (keys.every((k) => ch!.classes.some((x) => x.key === k))) { await useChallenge(c.slug); return; }
    }
  }
  /** The first challenge (open ones first) that has classes: a challenge without classes cannot take a box. */
  async function firstWithClasses(): Promise<string> {
    const order = [...challenges.filter((c) => c.state !== 'draft'), ...challenges.filter((c) => c.state === 'draft')];
    for (const c of order) {
      try { const ch = await challenge(c.slug); chals.set(c.slug, ch); if (ch.classes.length) return c.slug; } catch { /* try the next */ }
    }
    return order[0]?.slug ?? '';
  }
  onMount(async () => {
    let first = defaultSlug;
    if (!first) { try { first = localStorage.getItem(LAST) ?? ''; } catch { /* optional */ } }
    if (!challenges.some((c) => c.slug === first)) first = await firstWithClasses();
    await useChallenge(first);
    await open(id);
    timer = window.setInterval(() => ed.writeDraft(), 5000);
    root?.focus();
  });
  onDestroy(() => { clearInterval(timer); ed.writeDraft(); });

  async function open(to: number) {
    await ed.load(to);
    ed.prefetch(ids[idx + 1]); ed.prefetch(ids[idx - 1]);
    void matchChallenge();
    canvas?.focus();
  }

  // ---- changes the library should see --------------------------------------------------------------------------------
  $effect(() => {
    const h = ed.head, ready = ed.ready, iid = ed.id;
    if (!ready || !iid) return;
    const status = !h || h.author_kind === 'model' ? 'not_labeled' : h.status === 'reviewed' || h.status === 'frozen' ? 'reviewed' : 'needs_review';
    untrack(() => onpatch?.({ id: iid, status, n_boxes: status === 'not_labeled' ? 0 : (h?.boxes?.length ?? 0) }));
  });

  // ---- moving between pictures ---------------------------------------------------------------------------------------
  async function settle(): Promise<boolean> {
    if (!ed.ready) return true;
    if (ed.dirty) return ed.save(false);
    return true;
  }
  let queued = 0;
  /** Previous / next picture. Presses that arrive while one is still loading are queued, not lost (holding the key keeps going). */
  async function go(d: number) {
    if (busy) { queued += d; return; }
    const to = clamp(idx + d, 0, ids.length - 1);
    if (to === idx) return;
    busy = true;
    try { if (!(await settle())) { queued = 0; return; } idx = to; await open(ids[to]); }
    finally { busy = false; if (queued) { const q = queued; queued = 0; void go(q); } }
  }
  async function approve() {
    if (busy || !ed.ready) return;
    busy = true;
    try {
      if (!(await ed.save(true))) return;
      if (idx + 1 < ids.length) { idx += 1; await open(ids[idx]); } else toast(tt('lm.last'));
    } finally { busy = false; }
  }
  async function saveNow(review = false) { if (!busy) await ed.save(review); }

  // ---- closing -------------------------------------------------------------------------------------------------------
  function tryClose() { if (ed.dirty) leave = true; else onclose(); }

  // ---- classes -------------------------------------------------------------------------------------------------------
  function setClass(i: number) {
    if (i < 0 || i >= classes.length) return;
    cur = i;
    if (ed.sel >= 0) ed.setBoxClass(ed.sel, classes[i].key);
    ed.touch();
  }
  async function copyPrev() {
    const from = ids[idx - 1] ?? ids[idx + 1];
    if (!from) return;
    try {
      const r = await ed.copyFrom(from);
      toast(tt('label.copied', { n: r.n, from }) + (r.skipped ? ' ' + tt('label.copied_skipped', { n: r.skipped }) : ''));
    } catch (e) { ed.err = errText(e); }
  }

  // ---- keyboard draw (O-53): N starts a box in the middle of the view, arrows move, Shift+arrows resize, Enter keeps, Esc cancels
  let kbd = $state(false);
  function kbdStart() {
    if (!ed.ready || kbd || !classes.length) return;
    const [cx, cy] = canvas.viewCenter();
    const w = 0.15, h = 0.15;
    const x1 = clamp(cx - w / 2, 0, 1 - w), y1 = clamp(cy - h / 2, 0, 1 - h);
    ed.boxes.push({ k: classes[cur]?.key ?? classes[0].key, x1, y1, x2: x1 + w, y2: y1 + h });
    ed.sel = ed.boxes.length - 1; kbd = true; ed.touch(); canvas.focus();
  }
  function kbdEnd(keep: boolean) {
    if (!kbd) return;
    kbd = false;
    if (keep) ed.commit(); else { ed.boxes.pop(); ed.sel = -1; ed.touch(); }
  }
  function kbdKey(e: KeyboardEvent) {
    const b = ed.boxes[ed.sel] as Box | undefined;
    if (!b) { kbd = false; return; }
    const step = 0.01, mw = 4 / (ed.img?.w || 100), mh = 4 / (ed.img?.h || 100);
    const arrow = ['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(e.key);
    if (e.key === 'Enter') { e.preventDefault(); kbdEnd(true); }
    else if (e.key === 'Escape' || e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); kbdEnd(false); }
    else if (/^[1-9]$/.test(e.key) && Number(e.key) <= classes.length) { cur = Number(e.key) - 1; b.k = classes[cur].key; ed.touch(); }
    else if (arrow) {
      e.preventDefault();
      const dx = e.key === 'ArrowLeft' ? -step : e.key === 'ArrowRight' ? step : 0;
      const dy = e.key === 'ArrowUp' ? -step : e.key === 'ArrowDown' ? step : 0;
      ed.boxes[ed.sel] = e.shiftKey ? { ...b, x2: clamp(b.x2 + dx, b.x1 + mw, 1), y2: clamp(b.y2 + dy, b.y1 + mh, 1) } : move(b, dx, dy);
      ed.touch();
    }
  }

  // ---- keyboard ------------------------------------------------------------------------------------------------------
  const anyDialog = $derived(!!ed.merge || !!ed.unfreeze || leave || help);
  /** Keep Tab inside the window (the page behind it is covered). */
  function trapTab(e: KeyboardEvent) {
    const els = [...root.querySelectorAll<HTMLElement>('button:not([disabled]), select, input, [href], canvas[tabindex], [tabindex="0"]')].filter((x) => x.offsetParent !== null);
    if (!els.length) return;
    const first = els[0], last = els[els.length - 1], a = document.activeElement;
    if (e.shiftKey && (a === first || a === root)) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && a === last) { e.preventDefault(); first.focus(); }
  }
  function onKey(e: KeyboardEvent) {
    const t = e.target as HTMLElement;
    if (e.key === 'Tab' && !anyDialog && (!t.closest?.('[role=dialog]') || t.closest('[role=dialog]') === root)) { trapTab(e); return; }
    const dlg = t.closest?.('[role=dialog]');
    if (anyDialog || (dlg && dlg !== root) || t.closest?.('input, textarea, select')) return;
    const mod = e.ctrlKey || e.metaKey;
    const onButton = !!t.closest?.('button, a');
    if (kbd && !mod && !(e.key === 'Enter' && onButton)) { kbdKey(e); return; }
    if (e.key === 'Escape') { e.preventDefault(); tryClose(); return; }
    if (mod && e.key.toLowerCase() === 's') { e.preventDefault(); void saveNow(false); return; }
    if (mod && e.key === 'Enter') { e.preventDefault(); void saveNow(true); return; }
    if (mod && e.key.toLowerCase() === 'z') { e.preventDefault(); e.shiftKey ? ed.redo() : ed.undo(); return; }
    if (mod && e.key.toLowerCase() === 'y') { e.preventDefault(); ed.redo(); return; }
    if (mod && e.key.toLowerCase() === 'd') { e.preventDefault(); void copyPrev(); return; }
    if (mod || e.altKey) return;
    if (/^[1-9]$/.test(e.key)) { setClass(Number(e.key) - 1); return; }
    switch (e.key) {
      case 'Enter': if (onButton) return; e.preventDefault(); void approve(); break;
      case 'Delete': case 'Backspace': e.preventDefault(); ed.removeSel(); break;
      case 'ArrowLeft': e.preventDefault(); void go(-1); break;
      case 'ArrowRight': e.preventDefault(); void go(1); break;
      case '0': canvas.fit(); break;
      case '+': case '=': canvas.zoomBy(1.3); break;
      case '-': case '_': canvas.zoomBy(1 / 1.3); break;
      case '?': help = !help; break;
      case 'n': case 'N': e.preventDefault(); kbdStart(); break;
      case 'i': case 'I': panel = !panel; break;
    }
  }
  const onBeforeUnload = (e: BeforeUnloadEvent) => { if (ed.dirty) { ed.writeDraft(); e.preventDefault(); e.returnValue = ''; } };

  const pos = $derived(`${idx + 1} / ${ids.length}`);
  const HELP: [string, string][] = [
    ['1–9', 'class'], ['drag', 'draw'], ['click', 'select'], ['rclick', 'rdelete'], ['Delete', 'delete'], ['Ctrl+Z / Ctrl+Y', 'undo'],
    ['← →', 'nav'], ['Enter', 'approve'], ['wheel', 'zoom'], ['Space + drag', 'pan'], ['0', 'fit'], ['N', 'kbd'], ['Ctrl+S', 'save'], ['Ctrl+D', 'copy'], ['I', 'panel'], ['Esc', 'close'],
  ];
  const hasLabels = $derived(!!ed.head);
  const nameOf = $derived(ed.img?.orig_name || `#${id}`);
</script>

<svelte:window onkeydown={onKey} onbeforeunload={onBeforeUnload} />

<div class="scrim" role="presentation" onpointerdown={(e) => { if (e.target === e.currentTarget) tryClose(); }}>
  <div class="lm" bind:this={root} tabindex="-1" role="dialog" aria-modal="true" aria-label={tt('lm.title', { name: nameOf })} data-lm>
    <div class="top">
      <b class="nm ellipsis" title={nameOf}>{nameOf}</b>
      <span class="faint pos num">{pos}{folderName ? ' · ' + folderName : ''}{ed.img ? ` · ${ed.img.w} × ${ed.img.h}` : ''}</span>
      <div class="cls" role="group" aria-label={tt('label.classes')}>
        {#each classes as c, i (c.key)}
          <button class="chipc" class:on={cur === i} aria-pressed={cur === i} style:--c={classColor(i)} onclick={() => setClass(i)} aria-keyshortcuts={i < 9 ? String(i + 1) : undefined}>
            {#if i < 9}<span class="num9">{i + 1}</span>{/if}{c.name ?? c.key}
          </button>
        {/each}
        {#if !classes.length}<span class="faint">{tt('label.no_classes')}</span>{/if}
      </div>
      {#if challenges.length}
        <label class="chsel"><span class="sr">{tt('lm.challenge')}</span>
          <select class="input sm" value={slug} onchange={(e) => useChallenge(e.currentTarget.value)} aria-label={tt('lm.challenge')}>
            {#each challenges as c (c.slug)}<option value={c.slug}>{c.title}</option>{/each}
          </select></label>
      {/if}
      <span class="spacer"></span>
      {#if ed.img}<span class="chip sx {ed.img.status === 'accepted' ? 'ok' : 'accent'}">{tt(`status.${ed.img.status}`)}</span>{/if}
      {#if ed.reviewed}<span class="chip sx ok"><Icon name="check" size={12} />{tt('label.reviewed')}</span>{:else if hasLabels && !ed.isModel}<span class="chip sx wait">{tt('label.unreviewed')}</span>{/if}
      {#if ed.isModel}<span class="chip accent" data-tip={tt('label.model_hint')}><Icon name="sparkles" size={12} />{tt('label.model')}</span>{/if}
      {#if ed.dirty}<span class="chip wait">{tt('label.unsaved')}</span>{/if}
      <div class="tools" role="toolbar" aria-label={tt('label.tools')}>
        <button class="icon-btn" disabled={!ed.canUndo} onclick={() => ed.undo()} aria-label={tt('label.undo')} data-tip="{tt('label.undo')} Ctrl+Z"><Icon name="undo-2" size={17} /></button>
        <button class="icon-btn" disabled={!ed.canRedo} onclick={() => ed.redo()} aria-label={tt('label.redo')} data-tip="{tt('label.redo')} Ctrl+Y"><Icon name="redo-2" size={17} /></button>
        <button class="icon-btn" onclick={() => canvas.zoomBy(1 / 1.3)} aria-label={tt('label.zoom_out')} data-tip="{tt('label.zoom_out')} −"><Icon name="zoom-out" size={17} /></button>
        <span class="zoom num px2" aria-live="off">{tt('lm.zoom', { n: zoomPct })}</span>
        <button class="icon-btn" onclick={() => canvas.zoomBy(1.3)} aria-label={tt('label.zoom_in')} data-tip="{tt('label.zoom_in')} +"><Icon name="zoom-in" size={17} /></button>
        <button class="icon-btn" onclick={() => canvas.fit()} aria-label={tt('label.fit')} data-tip="{tt('label.fit')} 0"><Icon name="maximize" size={17} /></button>
        <button class="icon-btn px" class:on={kbd} disabled={!ed.ready || kbd} onclick={kbdStart} aria-label={tt('label.kbd_draw')} data-tip="{tt('label.kbd_draw')} N"><Icon name="square-dashed" size={17} /></button>
        <button class="icon-btn px" disabled={ids.length < 2} onclick={copyPrev} aria-label={tt('label.copy_prev')} data-tip="{tt('label.copy_prev')} Ctrl+D"><Icon name="copy-plus" size={17} /></button>
        <button class="icon-btn" class:on={panel} aria-pressed={panel} onclick={() => (panel = !panel)} aria-label={tt('lm.panel')} data-tip="{tt('lm.panel')} I"><Icon name="panel-right-open" size={17} /></button>
        <button class="icon-btn px" onclick={() => (help = true)} aria-label={tt('label.keys')} data-tip="{tt('label.keys')} ?"><Icon name="keyboard" size={17} /></button>
      </div>
      <button class="icon-btn close" onclick={tryClose} aria-label={tt('lm.close')} data-tip="{tt('lm.close')} Esc"><Icon name="x" size={18} /></button>
    </div>

    {#if ed.draft}
      <div class="t-warn row2" role="status"><span class="grow">{tt('label.draft', { at: hhmm(ed.draft.at) })}</span>
        <button class="btn sm" onclick={() => ed.restoreDraft()}>{tt('label.draft_restore')}</button><button class="btn sm ghost" onclick={() => ed.clearDraft()}>{tt('label.draft_drop')}</button></div>
    {/if}
    {#if ed.isModel && !ed.dirty}<p class="t-info slim"><Icon name="sparkles" size={14} /> {tt('label.model_hint')}</p>{/if}
    {#if kbd}<p class="t-info slim" role="status"><Icon name="square-dashed" size={14} /> {tt('label.kbd_hint')}</p>{/if}

    <div class="cv">
      <LabelCanvas bind:this={canvas} {ed} {classes} bind:cur bind:zoomPct dim={!ed.ready} />
      {#if !ed.ready && !ed.loadErr}<div class="ph"><Skeleton w="100%" h="100%" r="0" /></div>{/if}
      {#if ed.loadErr}<p class="t-err ov" role="alert">{ed.loadErr}</p>{/if}
      {#if ed.err}<p class="t-err ov" role="alert">{ed.err}</p>{/if}
      <button class="navb l" disabled={idx <= 0} onclick={() => go(-1)} aria-label={tt('label.prev')} data-tip="{tt('label.prev')} ←"><Icon name="chevron-left" size={20} /></button>
      <button class="navb r" disabled={idx >= ids.length - 1} onclick={() => go(1)} aria-label={tt('label.next')} data-tip="{tt('label.next')} →"><Icon name="chevron-right" size={20} /></button>
      {#if panel}<LabelDrawer {ed} {classes} {slug} onclose={() => (panel = false)} />{/if}
    </div>

    <div class="foot">
      <span class="keys">
        <span><span class="key">1–9</span>{tt('lm.h.class')}</span>
        <span><span class="key">{tt('lm.k.drag')}</span>{tt('lm.h.draw')}</span>
        <span><span class="key">{tt('lm.k.rclick')}</span>{tt('lm.h.rdelete')}</span>
        <span><span class="key">Ctrl Z</span><span class="key">Ctrl Y</span>{tt('lm.h.undo')}</span>
        <span><span class="key">←</span><span class="key">→</span>{tt('lm.h.nav')}</span>
        <span><span class="key">{tt('lm.k.wheel')}</span>{tt('lm.h.zoom')}</span>
        <span><span class="key">Space</span>{tt('lm.h.pan')}</span>
      </span>
      <span class="pos2 num faint">{pos}</span>
      <button class="btn" disabled={ed.saving || !ed.ready || (!ed.dirty && !ed.isModel && hasLabels)} onclick={() => saveNow(false)} data-tip="Ctrl+S"><Icon name="save" size={15} />{tt('label.save')}</button>
      <button class="btn primary" disabled={ed.saving || !ed.ready} onclick={approve} data-tip={tt('label.review_hint')}>{hasLabels || ed.boxes.length ? tt('lm.approve') : tt('lm.approve_empty')} <span class="ent">Enter</span></button>
    </div>
  </div>
</div>

{#if ed.merge}
  <Modal title={tt('label.merge_title')} onclose={() => (ed.merge = null)}>
    <p>{tt('label.merge_text', { v: ed.merge.theirs.version })}</p>
    <div class="t-tiles"><div class="t-tile"><b>{ed.boxes.length}</b><span>{tt('label.merge_mine')}</span></div><div class="t-tile"><b>{ed.merge.theirs.boxes.length}</b><span>{tt('label.merge_theirs')}</span></div></div>
    {#snippet footer()}
      <button class="btn ghost" onclick={() => (ed.merge = null)}>{tt('common.cancel')}</button>
      <button class="btn" onclick={() => ed.loadTheirs()}>{tt('label.merge_load')}</button>
      <button class="btn primary" onclick={() => ed.keepMine()}>{tt('label.merge_keep')}</button>
    {/snippet}
  </Modal>
{/if}
{#if ed.unfreeze}
  <Confirm title={tt('label.unfreeze_title')} text={tt('label.unfreeze_text')} reason danger action={tt('label.save')} run={async (v) => { const u = ed.unfreeze!; ed.unfreeze = null; await ed.save(u.review, v.reason); }} onclose={() => { ed.unfreeze = null; }} />
{/if}
{#if leave}
  <Modal title={tt('label.leave_title')} onclose={() => (leave = false)}>
    <p>{tt('label.leave_text')}</p>
    {#snippet footer()}
      <button class="btn ghost" onclick={() => (leave = false)}>{tt('common.cancel')}</button>
      <button class="btn" onclick={() => { leave = false; ed.dirty = false; onclose(); }}>{tt('label.leave_discard')}</button>
      <button class="btn primary" onclick={async () => { leave = false; if (await ed.save(false)) onclose(); }}>{tt('label.leave_save')}</button>
    {/snippet}
  </Modal>
{/if}
{#if help}
  <Modal title={tt('label.keys')} onclose={() => (help = false)}>
    <ul class="t-list">
      {#each HELP as [k, d] (d)}
        <li><span class="grow">{tt(`lm.help.${d}`)}</span><span class="t-kbd">{k === 'drag' ? tt('lm.k.drag') : k === 'rclick' ? tt('lm.k.rclick') : k === 'wheel' ? tt('lm.k.wheel') : k}</span></li>
      {/each}
    </ul>
  </Modal>
{/if}

<style>
  .scrim { position: fixed; inset: 0; z-index: 85; background: rgba(4, 7, 14, 0.74); display: grid; place-items: center; padding: 20px; animation: fade var(--d2) ease-out; }
  .lm { width: min(1480px, 100%); height: 100%; display: flex; flex-direction: column; border-radius: var(--radius-lg); background: var(--s1); border: 1px solid var(--border-strong); box-shadow: var(--shadow-2); overflow: hidden; outline: none; animation: pop var(--d3) cubic-bezier(0.22, 1, 0.36, 1); color: var(--t1); }
  .top { display: flex; align-items: center; gap: 10px 12px; padding: 9px 12px 9px 16px; border-bottom: 1px solid var(--border); flex-wrap: wrap; }
  .nm { max-width: 22ch; } .pos { font-size: 0.82rem; }
  .cls { display: flex; gap: 6px; flex-wrap: wrap; margin-left: 8px; }
  .chipc { all: unset; cursor: pointer; display: inline-flex; align-items: center; gap: 8px; padding: 5px 12px 5px 6px; border-radius: var(--radius-pill); border: 1px solid var(--border-strong); background: var(--s2); color: var(--t1); font-size: 0.9rem; font-weight: 560; transition: background var(--d1), border-color var(--d1); }
  .chipc:hover { background: var(--s3); } .chipc.on { border-color: var(--c); background: color-mix(in srgb, var(--c) 18%, var(--s2)); } .chipc:focus-visible { outline: 2px solid var(--accent-3); outline-offset: 1px; }
  .num9 { width: 22px; height: 22px; border-radius: 6px; display: inline-grid; place-items: center; font: 700 0.78rem var(--font-numbers); background: var(--c); color: #060a13; }
  .chsel .input { min-height: 32px; width: auto; max-width: 14rem; padding: 3px 8px; font-size: 0.88rem; }
  .tools { display: flex; align-items: center; gap: 1px; flex-wrap: wrap; } .tools .icon-btn { width: 32px; height: 32px; } .tools .icon-btn:disabled { opacity: 0.35; cursor: default; } .tools .icon-btn.on { background: var(--accent-1); color: var(--accent-5); }
  .zoom { min-width: 4.6rem; text-align: center; font-size: 0.8rem; color: var(--t2); padding: 3px 6px; border-radius: 8px; background: var(--s2); }
  .close { width: 34px; height: 34px; border: 1px solid var(--border-strong); border-radius: 50%; }
  .row2 { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin: 6px 12px 0; } .row2 .grow { flex: 1 1 200px; }
  .slim { margin: 6px 12px 0; padding: 5px 10px; }
  .cv { position: relative; flex: 1; min-height: 0; background: var(--s0); overflow: hidden; }
  .ph { position: absolute; inset: 0; z-index: 3; } .ov { position: absolute; left: 50%; top: 12px; transform: translateX(-50%); z-index: 7; max-width: 80%; }
  .navb { position: absolute; top: 50%; transform: translateY(-50%); width: 44px; height: 44px; border-radius: 50%; border: 1px solid var(--border-strong); background: color-mix(in srgb, var(--s0) 72%, transparent); color: var(--t1); display: grid; place-items: center; cursor: pointer; z-index: 5; }
  .navb:hover:not(:disabled) { background: var(--s3); } .navb:disabled { opacity: 0.3; cursor: default; } .navb:focus-visible { outline: 2px solid var(--accent-3); }
  .navb.l { left: 14px; } .navb.r { right: 14px; }
  .foot { display: flex; align-items: center; gap: 10px 14px; padding: 9px 14px; border-top: 1px solid var(--border); flex-wrap: wrap; font-size: 0.8rem; color: var(--t2); }
  .keys { display: flex; flex-wrap: wrap; gap: 6px 16px; flex: 1 1 360px; } .keys > span { display: inline-flex; align-items: center; white-space: nowrap; }
  .key { display: inline-block; min-width: 16px; padding: 1px 5px; margin-right: 4px; border-radius: 4px; border: 1px solid var(--border-strong); font-size: 0.72rem; text-align: center; color: var(--t1); background: var(--s2); }
  .pos2 { font-size: 0.82rem; } .ent { opacity: 0.7; font-weight: 600; margin-left: 4px; }
  @keyframes fade { from { opacity: 0; } } @keyframes pop { from { opacity: 0; transform: translateY(10px) scale(0.985); } }
  @media (max-width: 700px) {
    .scrim { padding: 0; } .lm { border-radius: 0; border: 0; } .keys { display: none; } .navb { width: 38px; height: 38px; }
    .top { padding: 6px 8px; gap: 4px 8px; } .nm { max-width: 46vw; order: 0; } .pos { order: 0; flex: 1 1 auto; font-size: 0.74rem; } .close { order: 1; margin-left: auto; width: 32px; height: 32px; }
    .cls { order: 2; flex: 1 1 100%; flex-wrap: nowrap; overflow-x: auto; margin-left: 0; padding-bottom: 2px; scrollbar-width: none; } .chipc { flex: none; }
    .chsel { order: 3; flex: 1 1 100%; } .chsel .input { max-width: none; width: 100%; } .spacer { display: none; }
    .sx, .px, .px2 { display: none !important; } .tools { order: 4; flex: 1 1 100%; justify-content: space-between; }
    .top > .chip { order: 3; } .foot { padding: 6px 8px; gap: 8px; justify-content: space-between; } .foot .pos2 { display: none; }
  }
</style>
