<!--
  NewChallenge.svelte
  Shows: "New challenge" in three small steps. 1 Name and type (name, who competes: each student alone / teams, start from empty
         or a copy). 2 Classes (chip input, drag to reorder, the number is the class id) and an optional task text. 3 Dates and
         images (1 week / 2 weeks / 1 month / pick a date; a library folder with an automatic Sample / Live / Final split).
         "Create challenge" makes the draft, sets mode, classes, task and end, splits the images, then shows the done screen
         ("Open it now" / "Look at the control panel first"). Every other setting starts with its default; change it in Control.
  API data: POST /api/challenges {slug, title} or POST /api/challenges/<from>/duplicate; PATCH /api/challenges/<slug> {mode, classes,
         spec_md, end_at}; GET /api/library/folders; GET /api/library/ids?folder=&status=reviewed; GET /api/library/images?folder=&limit=1;
         POST /api/challenges/<slug>/pools/auto-split {image_ids, sample, final_fraction}; POST /api/challenges/<slug>/open.
-->
<script lang="ts">
  import Icon from '../../lib/components/Icon.svelte';
  import FormField from '../../lib/components/FormField.svelte';
  import ClassChips from './newch/ClassChips.svelte';
  import { api } from '../../lib/api';
  import { real } from '../../lib/api/client';
  import type { AutoSplit, LibFolder } from '../../lib/api/types';
  import { fmtWhen } from '../../lib/controlView';
  import { t } from '../../lib/i18n.svelte';
  import { link, navigate, router } from '../../lib/router.svelte';
  import { refreshState, session } from '../../lib/session.svelte';
  import { toast } from '../../lib/toast.svelte';

  type Len = '1w' | '2w' | '1m' | 'pick';
  let step = $state(1);                                   // 1..3, 4 = done
  let title = $state('');
  let slug = $state('');
  let slugEdit = $state(false);
  let slugTouched = $state(false);
  let mode = $state<'individual' | 'group'>('individual');
  let from = $state(router.route.query.get('from') ?? '');
  let classes = $state<{ key: string; name: string }[]>([]);
  let classesTouched = $state(false);
  let spec = $state('');
  let len = $state<Len>('2w');
  let pickDate = $state('');
  let folders = $state<LibFolder[] | null>(null);
  let folderErr = $state(false);
  let folder = $state<LibFolder | null>(null);
  let changing = $state(false);
  let reviewed = $state<number[]>([]);
  let folderAll = $state(0);
  let folderBusy = $state(false);
  let busy = $state('');                                  // progress text while creating
  let stage = $state<'create' | 'setup' | 'split' | 'done'>('create');
  let rowVersion = $state(0);
  let split = $state<AutoSplit | null>(null);
  let err = $state('');
  let partial = $state(false);
  let openErr = $state('');

  const SLUG_RE = /^[a-z0-9][a-z0-9-]{1,38}[a-z0-9]$/;
  const autoSlug = (s: string) => s.toLowerCase().normalize('NFKD').replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 40).replace(/-+$/, '');
  $effect(() => { if (!slugTouched) slug = autoSlug(title); });
  /** "Start from a copy": prefill the title, mode, classes and task from that challenge (unless the teacher already typed some). */
  $effect(() => {
    const src = session.challenges.find((c) => c.slug === from);
    if (!src) return;
    if (!title) { title = `${src.title} (copy)`; mode = src.mode ?? 'individual'; }
    void real.challenge(from).then((full) => { if (from === full.slug && !classesTouched) { classes = full.classes.map((c) => ({ ...c })); spec = full.spec_md ?? ''; } }).catch(() => {});
  });
  const slugOk = $derived(SLUG_RE.test(slug));
  const taken = $derived(session.challenges.some((c) => c.slug === slug));
  const step1Ok = $derived(!!title.trim() && slugOk && !taken);
  const step2Ok = $derived(classes.length > 0);

  /** The end: 18:00 local, N days from today (or the picked day). */
  const endDate = $derived.by((): Date | null => {
    const at = (d: Date) => { d.setHours(18, 0, 0, 0); return d; };
    if (len === 'pick') return pickDate ? at(new Date(pickDate + 'T12:00:00')) : null;
    const d = new Date();
    if (len === '1m') d.setMonth(d.getMonth() + 1); else d.setDate(d.getDate() + (len === '1w' ? 7 : 14));
    return at(d);
  });
  const endOk = $derived(!!endDate && endDate.getTime() > Date.now());
  const endText = $derived(endDate ? fmtWhen(endDate.toISOString()) : '');
  const tomorrow = $derived(new Date(Date.now() + 86400_000).toISOString().slice(0, 10));
  const step3Ok = $derived(endOk && !folderBusy);

  /** First estimate of the split; the server makes the exact one (clusters stay together). */
  const est = $derived.by(() => {
    const n = reviewed.length;
    const fin = Math.round(0.33 * n);
    const smp = Math.min(10, Math.floor(n / 4), Math.max(0, n - fin - 1));
    return { sample: smp, final: fin, live: n - fin - smp };
  });

  async function loadFolders() {
    if (folders || folderErr) return;
    try { folders = (await real.libFolders()).filter((f) => ['folder', 'unsorted', 'all', 'challenge'].includes(f.kind)); }
    catch { folderErr = true; }
  }
  async function pick(id: string) {
    const f = folders?.find((x) => x.id === id) ?? null;
    folder = f; changing = false; reviewed = []; folderAll = 0;
    if (!f) return;
    folderBusy = true;
    try { const r = await real.libFolderReviewed(f.id); reviewed = r.ids; folderAll = r.all; } catch { folderErr = true; folder = null; } finally { folderBusy = false; }
  }
  function go(n: number) { err = ''; step = n; if (n === 3) void loadFolders(); }

  async function create() {
    if ((stage === 'create' && !step1Ok) || !step2Ok || !endOk) return;          // once created, the short name is taken by this very draft
    err = ''; partial = false;
    try {
      if (stage === 'create') {
        busy = t('newch.step_create');
        const r = from ? await real.duplicateChallenge(from, slug, title.trim()) : await real.createChallenge(slug, title.trim());
        rowVersion = r.challenge.row_version;
        stage = 'setup';
        await refreshState();
      }
      if (stage === 'setup') {
        busy = t('newch.step_setup');
        const changes: Record<string, unknown> = { classes: classes.map((c) => ({ ...c })), end_at: endDate!.toISOString() };
        if (spec.trim() || from) changes.spec_md = spec;
        const cur = await real.challenge(slug);
        if (cur.mode !== mode) changes.mode = mode;
        const r = await api.saveControl(slug, changes, cur.row_version);
        rowVersion = r.challenge.row_version;
        stage = 'split';
      }
      if (stage === 'split') {
        if (reviewed.length) { busy = t('newch.step_split'); split = await real.autoSplit(slug, reviewed); }
        stage = 'done'; step = 4;
        await refreshState();
      }
    } catch (x) {
      err = (x as Error).message;
      partial = stage !== 'create';
    } finally { busy = ''; }
  }

  async function openNow() {
    openErr = '';
    try { await api.lifecycle(slug, 'open'); await refreshState(); toast(t('control.done.open')); navigate(`/c/${slug}/control`); }
    catch (x) { openErr = `${t('newch.open_blocked')} (${(x as Error).message})`; }
  }
  const lenText = $derived(len === 'pick' ? t('newch.len_text_pick', { when: endText }) : t(`newch.len_text_${len}`));
  const doneImages = $derived(split ? t('newch.done_images', { total: split.counts.sample + split.counts.live + split.counts.final, ...split.counts }) : t('newch.done_no_images'));
  const LENS: { id: Len; label: string }[] = [{ id: '1w', label: 'newch.len_1w' }, { id: '2w', label: 'newch.len_2w' }, { id: '1m', label: 'newch.len_1m' }, { id: 'pick', label: 'newch.len_pick' }];
  const STEPS = ['newch.step1', 'newch.step2', 'newch.step3'];
</script>

<div class="page narrow nc">
  <div class="col" style="gap:6px"><h1>{t('newch.title')}</h1><p class="muted">{t('newch.sub3')}</p></div>

  <ol class="steps" aria-label={t('newch.steps')}>
    {#each STEPS as k, i (k)}
      <li class:cur={step === i + 1} class:past={step > i + 1} aria-current={step === i + 1 ? 'step' : undefined}><span class="dot">{step > i + 1 ? '✓' : i + 1}</span>{t(k)}</li>
    {/each}
  </ol>

  <section class="glass panel" aria-live="polite">
    {#if step === 1}
      <form class="col g22" onsubmit={(e) => { e.preventDefault(); if (step1Ok) go(2); }}>
        <div>
          <FormField id="nc-title" label={t('newch.f_name')} error={slug && !slugOk && title ? t('errors.slug_invalid') : taken ? t('errors.slug_taken') : ''}>
            <input id="nc-title" class="input big" maxlength="80" required bind:value={title} placeholder={t('newch.title_ph')} />
          </FormField>
          <p class="hint addr">{t('newch.addr', { url: `/c/${slug || '…'}` })} ·
            <button class="lnk" type="button" onclick={() => (slugEdit = !slugEdit)}>{slugEdit ? t('newch.addr_done') : t('newch.addr_change')}</button></p>
          {#if slugEdit}<input id="nc-slug" class="input mono" maxlength="40" aria-label={t('newch.f_slug')} bind:value={slug} oninput={() => (slugTouched = true)} />{/if}
        </div>
        <div>
          <span class="lbl" id="nc-who">{t('newch.who')}</span>
          <div class="opts" role="radiogroup" aria-labelledby="nc-who">
            <button class="opt" class:on={mode === 'individual'} type="button" role="radio" aria-checked={mode === 'individual'} onclick={() => (mode = 'individual')}><b>{t('newch.who_solo')}</b><span>{t('newch.who_solo_d')}</span></button>
            <button class="opt" class:on={mode === 'group'} type="button" role="radio" aria-checked={mode === 'group'} onclick={() => (mode = 'group')}><b>{t('newch.who_team')}</b><span>{t('newch.who_team_d')}</span></button>
          </div>
        </div>
        <FormField id="nc-from" label={t('newch.from')} hint={from ? t('newch.from_hint_copy') : ''}>
          <select id="nc-from" class="input" bind:value={from}>
            <option value="">{t('newch.from_empty_d')}</option>
            {#each session.challenges as c (c.slug)}<option value={c.slug}>{t('newch.from_copy', { title: c.title })}</option>{/each}
          </select>
        </FormField>
      </form>
    {:else if step === 2}
      <div class="col g22">
        <div><span class="lbl">{t('newch.classes_q')}</span><ClassChips bind:classes onedit={() => (classesTouched = true)} />
          {#if !step2Ok}<p class="hint warn">{t('newch.classes_none')}</p>{/if}</div>
        <FormField id="nc-spec" label={`${t('newch.task')} ${t('newch.optional')}`}>
          <textarea id="nc-spec" class="input" rows="4" maxlength="5000" bind:value={spec} placeholder={t('newch.task_ph')}></textarea>
        </FormField>
      </div>
    {:else if step === 3}
      <div class="col g22">
        <div>
          <span class="lbl" id="nc-len">{t('newch.how_long')}</span>
          <div class="pills" role="radiogroup" aria-labelledby="nc-len">
            {#each LENS as l (l.id)}<button class="pill" class:on={len === l.id} type="button" role="radio" aria-checked={len === l.id} onclick={() => (len = l.id)}>{t(l.label)}</button>{/each}
          </div>
          {#if len === 'pick'}<input class="input date" type="date" min={tomorrow} bind:value={pickDate} aria-label={t('newch.pick_date')} aria-invalid={!!pickDate && !endOk} />{/if}
          {#if len === 'pick' && pickDate && !endOk}<p class="hint warn" role="alert">{t('newch.err_end_past')}</p>
          {:else}<p class="hint">{len === 'pick' && !pickDate ? t('newch.ends_pick') : t('newch.ends', { when: endText })} · {t('newch.ends_note')}</p>{/if}
        </div>
        <div>
          <span class="lbl">{t('newch.images')}</span>
          <div class="folder">
            <Icon name="folder-open" size={18} />
            {#if folder}
              <span class="ft"><b>{t('newch.folder_line', { name: folder.name, all: folderAll, reviewed: reviewed.length })}</b></span>
              <button class="pill" type="button" onclick={() => (changing = !changing)}>{t('newch.change_folder')}</button>
            {:else}
              <span class="ft">{folderErr ? t('newch.folder_err') : folders === null ? t('newch.folder_loading') : t('newch.folder_none')}</span>
            {/if}
            {#if (!folder || changing) && folders}
              <select id="nc-folder" class="input fsel" aria-label={t('newch.folder_label')} value={folder?.id ?? ''} onchange={(e) => pick(e.currentTarget.value)}>
                <option value="">{t('newch.pick_folder')}</option>
                {#each folders as f (f.id)}<option value={f.id}>{f.name} ({f.count})</option>{/each}
              </select>
            {/if}
          </div>
          {#if folder && !folderBusy && !reviewed.length}<p class="hint warn" role="alert">{t('newch.no_reviewed')}</p>{/if}
          {#if reviewed.length}
            <div class="tiles">
              <div class="tile"><span class="k">{t('newch.sample_l')}</span><b class="num" id="est-sample">{est.sample}</b></div>
              <div class="tile"><span class="k">{t('newch.live_l')}</span><b class="num" id="est-live">{est.live}</b></div>
              <div class="tile"><span class="k">{t('newch.final_l')}</span><b class="num" id="est-final">{est.final}</b></div>
            </div>
            <p class="hint">{t('newch.split_hint')} {t('newch.split_about')}</p>
          {/if}
        </div>
      </div>
    {:else}
      <div class="col done">
        <h2><Icon name="circle-check" size={26} />{t('newch.done_title', { title: title.trim() })}</h2>
        <p class="muted">{t('newch.done_sum', { classes: classes.length ? t('newch.done_classes', { n: classes.length }) : t('newch.done_classes_none'), len: lenText, images: doneImages })}</p>
        {#if split && split.skipped.length}<p class="hint warn">{t('newch.done_skipped', { n: split.skipped.length })}</p>{/if}
        {#if openErr}<p class="err" role="alert"><Icon name="circle-x" size={16} />{openErr}</p>{/if}
        <div class="row wrap"><button class="btn primary" type="button" onclick={openNow}><Icon name="play" size={16} />{t('newch.open_now')}</button>
          <a class="btn" href="/c/{slug}/control" use:link>{t('newch.look_first')}</a></div>
      </div>
    {/if}
  </section>

  {#if err}
    <p class="err" role="alert"><Icon name="circle-x" size={16} />{partial ? t('newch.partial', { err }) : err}
      {#if partial}<a class="lnk" href="/c/{slug}/control" use:link>{t('newch.partial_go')}</a>{/if}</p>
  {/if}

  {#if step < 4}
    <div class="nav">
      {#if step === 1}<a class="btn" href="/challenges" use:link>{t('common.cancel')}</a>{:else}<button class="btn" type="button" disabled={!!busy} onclick={() => go(step - 1)}>{t('newch.back')}</button>{/if}
      {#if step < 3}
        <button class="btn primary" type="button" disabled={step === 1 ? !step1Ok : !step2Ok} onclick={() => go(step + 1)}>{t('newch.next_step')}</button>
      {:else}
        <button class="btn primary" type="button" disabled={!step3Ok || !!busy} onclick={create}><Icon name="plus" size={16} />{busy || t('newch.create_final')}</button>
      {/if}
    </div>
  {/if}
</div>

<style>
  .narrow { max-width: 760px; } .nc { gap: 20px; } h1 { font-size: 1.8rem; }
  .steps { list-style: none; margin: 0; padding: 0; display: flex; gap: 8px; flex-wrap: wrap; }
  .steps li { display: flex; align-items: center; gap: 10px; padding: 7px 14px 7px 7px; border-radius: var(--radius-pill); font-size: 0.88rem; font-weight: 600; border: var(--border-w) solid var(--border); color: var(--t3); }
  .steps li.cur { background: var(--accent-1); border-color: var(--accent-2); color: var(--t1); } .steps li.past { color: var(--t2); }
  .dot { width: 26px; height: 26px; border-radius: 50%; display: inline-grid; place-items: center; font-size: 0.8rem; background: var(--s3); color: var(--t2); }
  .cur .dot, .past .dot { background: var(--accent-3); color: var(--accent-ink); }
  .panel { padding: 26px; } .g22 { gap: 22px; }
  .lbl { display: block; font-size: 0.88rem; font-weight: 600; color: var(--t2); margin-bottom: 8px; }
  .input.big { min-height: 44px; font-size: 1rem; } .hint { font-size: 0.82rem; color: var(--t3); margin: 6px 0 0; } .hint.warn { color: var(--wait); }
  .addr { margin-bottom: 6px; } .lnk { all: unset; cursor: pointer; color: var(--accent-3); text-decoration: underline; } .lnk:focus-visible { outline: 2px solid var(--accent-3); }
  .opts { display: flex; gap: 12px; flex-wrap: wrap; }
  .opt { all: unset; box-sizing: border-box; flex: 1 1 220px; display: flex; flex-direction: column; gap: 4px; padding: 16px; border-radius: var(--radius-lg); border: var(--border-w) solid var(--border-strong); background: var(--s1); cursor: pointer; }
  .opt b { font-size: 1rem; } .opt span { color: var(--t2); font-size: 0.88rem; line-height: 1.4; }
  .opt.on { border-color: var(--accent-3); background: var(--accent-1); } .opt:focus-visible { outline: 2px solid var(--accent-3); outline-offset: 2px; }
  .pills { display: flex; gap: 8px; flex-wrap: wrap; }
  .pill { all: unset; cursor: pointer; padding: 8px 14px; border-radius: var(--radius-pill); border: var(--border-w) solid var(--border-strong); background: var(--s1); color: var(--t1); font-size: 0.9rem; }
  .pill.on { border-color: var(--accent-3); background: var(--accent-1); } .pill:focus-visible { outline: 2px solid var(--accent-3); }
  .date { margin-top: 10px; max-width: 220px; }
  .folder { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; padding: 12px 14px; border-radius: var(--radius-md); border: var(--border-w) solid var(--border-strong); background: var(--s1); }
  .folder > :global(svg) { color: var(--accent-3); } .ft { flex: 1; min-width: 180px; overflow-wrap: anywhere; } .fsel { flex-basis: 100%; }
  .tiles { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; margin-top: 12px; }
  .tile { padding: 12px; border-radius: var(--radius-md); background: var(--s2); border: var(--border-w) solid var(--border); display: flex; flex-direction: column; gap: 2px; }
  .tile .k { color: var(--t3); font-size: 0.7rem; font-weight: 600; letter-spacing: 0.04em; } .tile b { font-size: 1.4rem; }
  .nav { display: flex; gap: 10px; justify-content: flex-end; }
  .done h2 { display: flex; align-items: center; gap: 10px; font-size: 1.25rem; } .done h2 :global(svg) { color: var(--ok); flex: none; }
  .wrap { flex-wrap: wrap; gap: 10px; }
  .err { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; color: var(--fault); margin: 0; }
  @media (max-width: 520px) { .panel { padding: 18px; } .tiles { gap: 6px; } .tile { padding: 10px 8px; } .tile .k { font-size: 0.62rem; } }
</style>
