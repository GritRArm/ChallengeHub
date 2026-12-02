<!--
  Control.svelte
  Shows: the teacher control panel in two levels. Top: title, state chip, "mode · visibility · N students", Duplicate and
         Show on TV; a status card with the countdown and the lifecycle buttons of the current state; "Everyday settings"
         (about ten fields in plain words); the setup checklist. Below: "Advanced", one line per group with a live summary.
         Edits stay local until the sticky "N unsaved · Undo · Save & announce" bar: a diff preview, the announcement
         composer and the "someone else saved first" conflict dialog are kept. Lazy-loaded.
  API data: GET/PATCH /api/challenges/{slug} (send row_version; 409 changed_reload asks for a reload),
         POST /api/challenges/{slug}/{open|pause|resume|stop|draft|reopen|finalize|archive|rescore|rejudge-latency}, GET .../open-check,
         GET .../announcement-draft, POST .../announce, POST .../run-now, POST .../skip-next, POST|DELETE .../tv-link,
         GET /api/admin/health, board snapshot (next eval, evals done, students), GET /api/gt/pools/{id} (pool sizes).
         Field catalogue: lib/controlSchema.ts; layout, summaries and checks: lib/controlView.ts. Parts: views/control/*.svelte.
-->
<script lang="ts">
  import { tick, untrack } from 'svelte';
  import { fly } from 'svelte/transition';
  import Icon from '../lib/components/Icon.svelte';
  import Modal from '../lib/components/Modal.svelte';
  import Skeleton from '../lib/components/Skeleton.svelte';
  import StatusCard from './control/StatusCard.svelte';
  import Everyday from './control/Everyday.svelte';
  import Checklist from './control/Checklist.svelte';
  import Advanced from './control/Advanced.svelte';
  import Tools from './control/Tools.svelte';
  import TvLink from './control/TvLink.svelte';
  import { api, isMock } from '../lib/api';
  import { real } from '../lib/api/client';
  import type { Board, ControlState, DiffItem, PoolSizes } from '../lib/api/types';
  import { flatten, toChanges, type ActionDef, type Field, type Values } from '../lib/controlSchema';
  import { ANCHOR_TO_ADV, FIELDS, fmtWhen, problemOf } from '../lib/controlView';
  import { t, hasText } from '../lib/i18n.svelte';
  import { link } from '../lib/router.svelte';
  import { session } from '../lib/session.svelte';
  import { toast } from '../lib/toast.svelte';
  import { optimistic } from '../lib/optimistic';
  import { dur } from '../lib/prefs.svelte';
  import { clock } from '../lib/clock.svelte';

  let { slug }: { slug: string } = $props();
  let cs = $state<ControlState | null>(null);
  let board = $state<Board | null>(null);
  let pools = $state<PoolSizes | null>(null);
  let skew = $state(0);
  let base = $state<Values>({});
  let draft = $state<Values>({});
  let advOpen = $state('');
  let diffOpen = $state(false);
  let announceOpen = $state(false);
  let tvOpen = $state(false);
  let conflict = $state(false);
  let confirmAct = $state<ActionDef | null>(null);
  let typed = $state('');
  let reason = $state('');
  let endAt = $state('');
  let saving = $state(false);
  let err = $state('');
  let announceText = $state('');
  let announceIds = $state<number[]>([]);
  let mentions = $state<string[]>(['everyone']);
  let skipNext = $state(false);

  $effect(() => { untrack(() => { void load(); }); });
  async function load() {
    err = '';
    try {
      cs = await api.control(slug);
      base = flatten(cs.challenge);
      draft = { ...base };
      void side();
    } catch (e) { err = (e as Error).message; }
  }
  /** Numbers for the status card and the checklist; the panel works without them. */
  async function side() {
    const c = cs?.challenge;
    if (!c) return;
    const t0 = Date.now();
    const [b, p] = await Promise.all([
      api.board(slug).catch(() => null),
      isMock ? Promise.resolve(null) : real.poolSizes(c.id, c.settings.n_images).catch(() => null),
    ]);
    board = b; pools = p;
    if (b) skew = Date.parse(b.challenge.server_now) - t0;
  }

  const ch = $derived(cs?.challenge);
  const label = (k: string) => (hasText(`control.f.${k}`) ? t(`control.f.${k}`) : k);
  const dirty = $derived(Object.keys(draft).filter((k) => draft[k] !== base[k]));
  const fieldOf = (k: string): Field | undefined => FIELDS[k];
  const locked = (f: Field) => !!f.frozen && ch?.state !== 'draft';
  /** A plain-words problem for a changed field (only changed ones are judged), '' when fine. */
  const problem = (k: string): string => {
    if (draft[k] === base[k]) return '';
    const p = problemOf(k, draft, clock.now);
    return p ? t(p.key, p.p) : '';
  };
  const invalid = $derived(dirty.some((k) => problem(k)));
  function set(k: string, v: string | number | boolean) { draft[k] = v; }
  function resetAll() { draft = { ...base }; }

  const show = (f: Field | undefined, v: unknown): string => {
    if (v === undefined || v === null || v === '') return '–';
    if (f?.type === 'bool') return v ? t('common.on') : t('common.off');
    if (f?.type === 'select') return t(`control.opt.${v}`);
    if (f?.type === 'time') return fmtWhen(v, true);
    if (f?.type === 'longtext') return t('control.spec_changed');                       // never paste the whole spec into a diff
    if (f?.type === 'classes') return Array.isArray(v) ? v.map((x: any) => x?.name ?? x?.key ?? String(x)).join(', ') : String(v).split('\n').join(', '); // eslint-disable-line @typescript-eslint/no-explicit-any
    return `${v}${f?.unit ? ' ' + t(`unit.${f.unit}`) : ''}`;
  };
  const pretty = (key: string, v: unknown): string => {
    const f = fieldOf(key);
    if (f) return show(f, v);
    if (v && typeof v === 'object') return Array.isArray(v) ? v.map((x: any) => x?.name ?? String(x)).join(', ') : Object.entries(v as object).map(([a, b]) => `${a} ${b}`).join(', '); // eslint-disable-line @typescript-eslint/no-explicit-any
    return v === null || v === undefined ? '–' : String(v);
  };

  async function commit() {
    if (!ch) return;
    saving = true; err = '';
    try {
      const keys = [...dirty];
      const changes = toChanges(keys, draft, ch);
      await api.saveControl(slug, changes, ch.row_version);
      await load();
      const items = await api.announceDraft(slug).catch(() => [] as DiffItem[]);
      diffOpen = false;
      if (items.length) { buildAnnouncement(items); announceOpen = true; } else toast(t('control.saved'));
    } catch (e) {
      diffOpen = false;
      if ((e as { code?: string }).code === 'changed_reload') conflict = true; else err = (e as Error).message;
    } finally { saving = false; }
  }
  function buildAnnouncement(items: DiffItem[]) {
    announceIds = [...new Set(items.map((i) => i.audit_id).filter((x): x is number => typeof x === 'number'))];
    announceText = `${t('control.announce_prefix')} ` + items.map((i) => `${label(i.key).toLowerCase()} ${pretty(i.key, i.before)} → ${pretty(i.key, i.after)}`).join('; ') + '.';
  }
  async function post() {
    announceOpen = false;
    try { await api.announce(slug, `${mentions.map((m) => '@' + m).join(' ')} ${announceText}`.trim(), announceIds); toast(t('control.saved_posted')); } catch (e) { toast((e as Error).message, { kind: 'fault' }); }
  }
  function skipAnnouncement() { announceOpen = false; toast(t('control.saved')); }

  async function runAction(a: ActionDef) {
    if (a.confirm && confirmAct?.id !== a.id) { confirmAct = a; typed = ''; reason = ''; endAt = ''; return; }
    const body: Record<string, unknown> = {};
    if (a.id === 'stop') Object.assign(body, { reason, confirm: slug });
    if (a.id === 'reopen') Object.assign(body, { reason, confirm: slug, end_at: endAt ? new Date(endAt).toISOString() : '' });
    if (a.id === 'finalize') Object.assign(body, { confirm: slug });
    if ((a.id === 'rescore' || a.id === 'rejudge_latency') && reason.trim()) body.reason = reason.trim();
    confirmAct = null; err = '';
    if (a.id === 'skip_next') {                       // instant: the chip flips now, and flips back with a toast if refused
      const was = skipNext;
      const res = await optimistic({ apply: () => (skipNext = !was), undo: () => (skipNext = was), run: () => api.skipNext(slug) });
      if (res !== undefined) { skipNext = res; toast(t('control.done.skip_next')); }
      return;
    }
    try {
      if (a.id === 'run_now') await api.runNow(slug);
      else if (a.id === 'rejudge_latency') await api.lifecycle(slug, 'rejudge-latency', body);
      else await api.lifecycle(slug, a.id, body);
      toast(t(`control.done.${a.id}`));
      await load();
    } catch (e) { err = (e as Error).message; }
  }
  const stop = $derived(dur(200));
  const needReason = $derived(!!confirmAct?.needs?.includes('reason'));
  const needEnd = $derived(!!confirmAct?.needs?.includes('end_at'));
  const canConfirm = $derived(!!confirmAct && typed.trim() === slug && (!needReason || reason.trim().length > 2) && (!needEnd || !!endAt));
  const blocked = $derived(cs?.open_check?.problems.length ?? 0);
  const stateTone = (s: string) => (s === 'open' ? 'ok' : s === 'paused' || s === 'ending' ? 'wait' : s === 'draft' ? 'accent' : 'grey');
  const modeLine = $derived.by(() => {
    if (!ch) return '';
    const n = board?.rows.length;
    const students = n === undefined || ch.state === 'draft' ? '' : n === 1 ? t('control.n_student') : t('control.n_students', { n });
    return [t(`mode.${ch.mode}`), t(`control.vis.${ch.visibility}`), students].filter(Boolean).join(' · ');
  });
  /** A Fix link that points into this panel: open the Advanced line, or jump to the End field. */
  async function fix(anchor: string) {
    if (anchor === '#g-period') { document.getElementById('f-end_at')?.scrollIntoView({ behavior: 'smooth', block: 'center' }); document.getElementById('f-end_at')?.focus({ preventScroll: true }); return; }
    advOpen = ANCHOR_TO_ADV[anchor] ?? '';
    await tick();
    document.getElementById(`g-${advOpen}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
</script>

<div class="page ctrl" class:withbar={dirty.length > 0}>
  <div class="page-head">
    <h1>{ch ? ch.title : t('control.title')}</h1>
    {#if ch}<span class="chip {stateTone(ch.state)}">{t(`state.${ch.state}`)}</span><span class="sub">{modeLine}</span>
      <span class="spacer"></span>
      <a class="btn" href="/challenges/new?from={slug}" use:link data-tip={t('newch.dup_tip')}><Icon name="copy" size={15} />{t('newch.duplicate')}</a>
      <button class="btn" type="button" onclick={() => (tvOpen = true)}><Icon name="monitor" size={15} />{t('control.show_tv')}</button>
    {:else}<span class="sub">{t('control.sub')}</span>{/if}
  </div>

  {#if err}<p class="banner fault" role="alert"><Icon name="circle-x" size={16} />{err}</p>{/if}

  {#if !cs || !ch}
    <div class="skel">{#each Array(3) as _, i (i)}<div class="glass sk"><Skeleton w="40%" h="1.1rem" /><Skeleton w="100%" h="2rem" /><Skeleton w="100%" h="2rem" /></div>{/each}</div>
  {:else}
    <StatusCard {ch} {board} health={cs.health} {skew} {blocked} {skipNext} onaction={runAction} />
    <div class="top">
      <Everyday {draft} {base} {set} {problem} liveUsable={pools ? pools.splits.live.usable : null} seen={ch?.latency_seen ?? null} hubTz={session.app?.timezone ?? ''} />
      <Checklist {slug} {ch} check={cs.open_check} health={cs.health} {pools} onfix={fix} />
    </div>
    <Advanced {slug} {ch} {draft} {base} bind:open={advOpen} {set} {problem} {locked} {show} onaction={runAction} />
    <Tools {slug} />
  {/if}
</div>

{#if dirty.length}
  <div class="savebar glass glass-strong" transition:fly={{ y: 24, duration: stop }} role="region" aria-label={t('control.unsaved')}>
    <span class="cnt"><b class="num">{dirty.length}</b> {t('control.changes')}</span>
    <span class="spacer"></span>
    <button class="btn ghost" onclick={resetAll}><Icon name="undo-2" size={15} />{t('control.undo')}</button>
    <span data-tip={invalid ? t('control.fix_first') : undefined}><button class="btn primary" disabled={invalid} onclick={() => (diffOpen = true)}><Icon name="save" size={15} />{t('control.save_announce')}</button></span>
  </div>
{/if}

{#if tvOpen}<TvLink {slug} onclose={() => (tvOpen = false)} />{/if}

{#if diffOpen && cs}
  <Modal title={t('control.diff_title')} onclose={() => (diffOpen = false)}>
    <p class="muted dp">{t('control.diff_hint')}</p>
    <ul class="diff">
      {#each dirty as k (k)}<li><span class="dl">{label(k)}</span><span class="old num">{show(fieldOf(k), base[k])}</span><Icon name="arrow-right" size={14} /><b class="new num">{show(fieldOf(k), draft[k])}</b></li>{/each}
    </ul>
    {#snippet footer()}
      <button class="btn ghost" onclick={() => (diffOpen = false)}>{t('common.cancel')}</button>
      <button class="btn primary" disabled={saving} onclick={commit}>{t('control.apply')}</button>
    {/snippet}
  </Modal>
{/if}

{#if announceOpen}
  <Modal title={t('control.announce_title')} onclose={skipAnnouncement} wide>
    <p class="muted dp">{t('control.announce_hint')}</p>
    <div class="chips" role="group" aria-label={t('control.announce_to')}>
      {#each ['everyone', 'students', 'validators'] as p (p)}
        <button class="chip mchip" class:accent={mentions.includes(p)} aria-pressed={mentions.includes(p)} onclick={() => (mentions = mentions.includes(p) ? mentions.filter((x) => x !== p) : [...mentions, p])}>@{p}</button>
      {/each}
    </div>
    <textarea class="input" rows="4" bind:value={announceText} aria-label={t('control.announce_text')}></textarea>
    <div class="prev"><span class="faint">{t('control.preview')}</span><p>{mentions.map((m) => '@' + m).join(' ')} {announceText}</p></div>
    {#snippet footer()}
      <button class="btn ghost" onclick={skipAnnouncement}>{t('control.skip')}</button>
      <button class="btn primary" onclick={post}><Icon name="send" size={15} />{t('control.post')}</button>
    {/snippet}
  </Modal>
{/if}

{#if conflict}
  <Modal title={t('control.conflict_title')} onclose={() => (conflict = false)}>
    <p>{t('control.conflict_body')}</p>
    {#snippet footer()}<button class="btn primary" onclick={() => { conflict = false; void load(); }}><Icon name="refresh-cw" size={15} />{t('control.reload')}</button>{/snippet}
  </Modal>
{/if}

{#if confirmAct}
  <Modal title={t(`control.action.${confirmAct.id}`)} onclose={() => (confirmAct = null)}>
    <p>{t(`control.confirm_body.${confirmAct.id}`, { slug })}</p>
    {#if needReason}<textarea class="input" rows="2" bind:value={reason} placeholder={t('control.reason')} aria-label={t('control.reason')}></textarea>{/if}
    {#if needEnd}<label class="lbl" for="re-end">{t('control.f.end_at')}</label><input id="re-end" class="input" type="datetime-local" bind:value={endAt} />{/if}
    <input class="input" bind:value={typed} placeholder={slug} aria-label={t('control.confirm_type')} />
    {#snippet footer()}
      <button class="btn ghost" onclick={() => (confirmAct = null)}>{t('common.cancel')}</button>
      <button class="btn danger" disabled={!canConfirm} onclick={() => runAction(confirmAct!)}>{t(`control.action.${confirmAct!.id}`)}</button>
    {/snippet}
  </Modal>
{/if}

<style>
  .ctrl { max-width: 1180px; padding-bottom: 40px; } .ctrl.withbar { padding-bottom: 130px; }
  .page-head h1 { font-size: 1.7rem; }
  .top { display: grid; grid-template-columns: minmax(0, 2fr) minmax(280px, 1fr); gap: 18px; align-items: start; }
  .skel { display: grid; gap: 14px; } .sk { padding: 18px; display: flex; flex-direction: column; gap: 12px; }
  .savebar { position: fixed; z-index: 70; left: 50%; bottom: 20px; width: min(640px, calc(100vw - 32px)); transform: translateX(-50%); display: flex; align-items: center; gap: 10px; padding: 10px 12px 10px 18px; box-shadow: var(--shadow-2); border-radius: var(--radius-lg); }
  .dp { margin-bottom: 10px; font-size: 0.92rem; } .lbl { display: block; font-size: 0.86rem; color: var(--t2); margin: 8px 0 4px; }
  .diff { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; } .diff li { display: grid; grid-template-columns: 1fr auto auto auto; gap: 10px; align-items: center; padding: 9px 12px; border-radius: var(--radius-sm); background: var(--s1); border: 1px solid var(--border); font-size: 0.92rem; }
  .old { color: var(--t3); text-decoration: line-through; } .new { color: var(--accent-5); }
  .chips { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 10px; } .mchip { cursor: pointer; height: 28px; font-size: 0.84rem; }
  textarea.input { resize: vertical; line-height: 1.45; margin-bottom: 8px; } .prev { margin-top: 12px; padding: 10px 12px; border-left: 2px solid var(--accent-3); background: var(--s1); border-radius: 0 var(--radius-sm) var(--radius-sm) 0; font-size: 0.9rem; } .prev .faint { font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.06em; }
  .banner { display: flex; gap: 8px; align-items: flex-start; padding: 10px 12px; border-radius: var(--radius-md); } .banner.fault { background: var(--fault-bg); color: var(--fault); border: 1px solid color-mix(in srgb, var(--fault) 40%, transparent); }
  @media (max-width: 900px) { .top { grid-template-columns: minmax(0, 1fr); } }
  @media (max-width: 720px) { .savebar { bottom: calc(72px + env(safe-area-inset-bottom)); padding: 8px 10px 8px 14px; gap: 6px; } .savebar :global(.btn svg) { display: none; } .savebar :global(.btn) { padding: 0 10px; } .cnt { white-space: nowrap; } .ctrl.withbar { padding-bottom: 190px; } .page-head h1 { font-size: 1.4rem; } }
</style>
