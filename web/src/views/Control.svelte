<!--
  Control.svelte
  Shows: the teacher control panel: groups of settings (period, eval cycle, entry, leaderboard, limits, scoring,
         reveal, integrity, status) edited in place, a sticky Save/Undo bar, a diff preview, the announcement composer,
         lifecycle buttons (open, pause, resume, stop, finalize, re-open, archive, run eval now, skip next) and the
         read-only TV link. Lazy-loaded.
  API data: GET/PATCH /api/challenges/{slug} (send row_version; 409 changed_reload asks for a reload),
         POST /api/challenges/{slug}/{open|pause|resume|stop|draft|reopen|finalize|archive}, GET .../open-check,
         GET .../announcement-draft, POST .../announce, POST .../run-now, POST .../skip-next, POST|DELETE .../tv-link,
         GET /api/admin/health. Field list: lib/controlSchema.ts.
-->
<script lang="ts">
  import { untrack } from 'svelte';
  import { fly } from 'svelte/transition';
  import Icon from '../lib/components/Icon.svelte';
  import Modal from '../lib/components/Modal.svelte';
  import CopyBtn from '../lib/components/CopyBtn.svelte';
  import Skeleton from '../lib/components/Skeleton.svelte';
  import { api } from '../lib/api';
  import type { ControlState, DiffItem } from '../lib/api/types';
  import { ACTIONS, GROUPS, flatten, toChanges, type ActionDef, type Field, type Values } from '../lib/controlSchema';
  import { t, hasText } from '../lib/i18n.svelte';
  import { link } from '../lib/router.svelte';
  import { toast } from '../lib/toast.svelte';
  import { dur } from '../lib/prefs.svelte';

  let { slug }: { slug: string } = $props();
  let cs = $state<ControlState | null>(null);
  let base = $state<Values>({});
  let draft = $state<Values>({});
  let diffOpen = $state(false);
  let announceOpen = $state(false);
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
  let tv = $state<string | null>(null);
  let skipNext = $state(false);

  $effect(() => { untrack(() => { void load(); }); });
  async function load() {
    err = '';
    try {
      cs = await api.control(slug);
      base = flatten(cs.challenge);
      draft = { ...base };
    } catch (e) { err = (e as Error).message; }
  }

  const ch = $derived(cs?.challenge);
  const label = (k: string) => (hasText(`control.f.${k}`) ? t(`control.f.${k}`) : k);
  const dirty = $derived(Object.keys(draft).filter((k) => draft[k] !== base[k]));
  const fieldOf = (k: string): Field | undefined => GROUPS.flatMap((g) => g.fields).find((f) => f.key === k);
  const locked = (f: Field) => !!f.frozen && ch?.state !== 'draft';

  /** UTC ISO <-> the local value of <input type="datetime-local">. */
  const toLocal = (iso: unknown): string => {
    if (!iso || typeof iso !== 'string') return '';
    const d = new Date(iso);
    const p = (n: number) => String(n).padStart(2, '0');
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
  };
  const fromLocal = (v: string) => (v ? new Date(v).toISOString() : '');

  const show = (f: Field | undefined, v: unknown): string => {
    if (v === undefined || v === null || v === '') return '–';
    if (f?.type === 'bool') return v ? t('common.on') : t('common.off');
    if (f?.type === 'select') return t(`control.opt.${v}`);
    if (f?.type === 'time') return new Date(String(v)).toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false });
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

  function resetAll() { draft = { ...base }; }
  function reset(k: string) { draft[k] = base[k]; }
  function setTime(k: string, v: string) { draft[k] = fromLocal(v); }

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
    if (a.id === 'reopen') Object.assign(body, { reason, confirm: slug, end_at: fromLocal(endAt) });
    if (a.id === 'finalize') Object.assign(body, { confirm: slug });
    if ((a.id === 'rescore' || a.id === 'rejudge_latency') && reason.trim()) body.reason = reason.trim();
    confirmAct = null; err = '';
    try {
      if (a.id === 'run_now') await api.runNow(slug);
      else if (a.id === 'skip_next') skipNext = await api.skipNext(slug);
      else if (a.id === 'rejudge_latency') await api.lifecycle(slug, 'rejudge-latency', body);
      else await api.lifecycle(slug, a.id, body);
      toast(t(`control.done.${a.id}`));
      await load();
    } catch (e) { err = (e as Error).message; }
  }
  async function tvCreate() { try { tv = await api.tvLink(slug, true); } catch (e) { err = (e as Error).message; } }
  async function tvRevoke() { try { await api.tvLink(slug, false); tv = null; toast(t('control.tv_revoked')); } catch (e) { err = (e as Error).message; } }
  const stop = $derived(dur(200));
  const needReason = $derived(!!confirmAct?.needs?.includes('reason'));
  const needEnd = $derived(!!confirmAct?.needs?.includes('end_at'));
  const canConfirm = $derived(!!confirmAct && typed.trim() === slug && (!needReason || reason.trim().length > 2) && (!needEnd || !!endAt));
  const actions = $derived(ch ? ACTIONS[ch.state] ?? [] : []);
  const blockers = $derived(cs?.open_check?.problems ?? []);
  /** One open-check item in plain words with its numbers ("12 of 24"); group items arrive as "code:Group name". */
  const problemText = (raw: string) => {
    const [c, name = ''] = raw.split(':');
    const d = (cs?.open_check?.details?.[c] ?? {}) as Record<string, unknown>;
    const p: Record<string, string | number> = { name, have: String(d.have ?? '?'), need: String(d.need ?? '?'), n: String(d.n ?? ''),
      classes: Array.isArray(d.classes) ? (d.classes as string[]).join(', ') : '' };
    return hasText(`control.problem.${c}`) ? t(`control.problem.${c}`, p) : c.replace(/_/g, ' ');
  };
  /** Where each item is fixed: a page of this challenge, or a section of this panel (#g-…). */
  const FIX: Record<string, string> = {
    live_below_n: 'data/pools', pool_small: 'data/pools', final_empty: 'data/pools', live_small: 'data/pools', final_small: 'data/pools',
    sample_small: 'data/pools', cluster_split: 'data/pools', near_dup_live_final: 'data/pools', class_missing_live: 'data/pools',
    class_missing_final: 'data/pools', class_missing_sample: 'data/pools', contributor_conflict: 'data/pools', pool_unusable: 'data',
    no_baseline: 'admin/entrants', sandbox_not_ready: 'admin/health', needs_calibration: 'admin/health', pools_unavailable: 'admin/health',
    no_groups: 'groups', group_size: 'groups', no_leader: 'groups', no_classes: '#g-about', no_repo_name: '#g-about', no_end_time: '#g-period',
  };
  const fixHref = (raw: string) => { const f = FIX[raw.split(':')[0]]; return f ? (f.startsWith('#') ? f : `/c/${slug}/${f}`) : ''; };
  const stateTone = (s: string) => (s === 'open' ? 'ok' : s === 'paused' || s === 'ending' ? 'wait' : s === 'draft' ? 'accent' : 'grey');
</script>

<div class="page ctrl" class:withbar={dirty.length > 0}>
  <div class="page-head">
    <div class="col" style="gap:2px"><h1>{t('control.title')}</h1><span class="sub">{ch ? ch.title : t('control.sub')}</span></div>
    {#if ch}<span class="chip {stateTone(ch.state)}">{t(`state.${ch.state}`)}</span>
      <span class="spacer"></span><a class="btn sm" href="/challenges/new?from={slug}" use:link data-tip={t('newch.dup_tip')}><Icon name="copy" size={15} />{t('newch.duplicate')}</a>{/if}
  </div>

  <nav class="jump noscrollbar" aria-label={t('control.jump')}>
    {#each GROUPS as g (g.id)}<a href="#g-{g.id}" class="chip" onclick={(e) => { e.preventDefault(); document.getElementById('g-' + g.id)?.scrollIntoView({ behavior: 'smooth', block: 'start' }); }}><Icon name={g.icon} size={13} />{t(`control.group.${g.id}`)}</a>{/each}
  </nav>

  {#if err}<p class="banner fault" role="alert"><Icon name="circle-x" size={16} />{err}</p>{/if}

  {#if !cs || !ch}
    <div class="grid">{#each Array(4) as _, i (i)}<div class="g glass"><Skeleton w="40%" h="1.1rem" /><Skeleton w="100%" h="2rem" /><Skeleton w="100%" h="2rem" /></div>{/each}</div>
  {:else}
    {#if ch.state === 'draft'}
      <section class="glass opener">
        <div class="grow"><h2>{t('control.open_title')}</h2>
          {#if blockers.length}<ul class="probs">{#each blockers as p}<li><Icon name="circle-x" size={14} /><span>{problemText(p)}</span>{#if fixHref(p)}<a class="fix" href={fixHref(p)} use:link>{t('control.fix')}</a>{/if}</li>{/each}</ul>{:else}<p class="muted">{t('control.open_ready')}</p>{/if}
          {#if cs.open_check?.warnings.length}<p class="faint small advice">{t('control.advice')}</p><ul class="probs warn">{#each cs.open_check.warnings as p}<li><Icon name="triangle-exclamation-point" size={14} /><span>{problemText(p)}</span>{#if fixHref(p)}<a class="fix" href={fixHref(p)} use:link>{t('control.fix')}</a>{/if}</li>{/each}</ul>{/if}</div>
        <span data-tip={blockers.length ? t('control.why.blocked') : undefined}><button class="btn primary" disabled={blockers.length > 0} onclick={() => runAction({ id: 'open', icon: 'play' })}><Icon name="play" size={16} />{t('control.action.open')}</button></span>
      </section>
    {/if}

    <div class="grid">
      {#each GROUPS as g (g.id)}
        <section class="g glass" id="g-{g.id}" class:span={g.id === 'status' || g.id === 'pools' || g.id === 'about'}>
          <header><span class="gi"><Icon name={g.icon} size={16} /></span><h2>{t(`control.group.${g.id}`)}</h2>
            <button class="help" type="button" data-tip={t(`control.help.${g.id}`)} aria-label={t(`control.help.${g.id}`)}><Icon name="circle-question-mark" size={15} /></button></header>

          {#if g.id === 'pools'}
            <p class="muted small">{t('control.pools_hint')}</p>
            <a class="btn sm" href="/c/{slug}/data" use:link style="align-self:flex-start"><Icon name="images" size={15} />{t('nav.data')}</a>
          {:else if g.id === 'status'}
            <div class="stat">
              <div class="tile"><span class="k-label">{t('control.state')}</span><b>{t(`state.${ch.state}`)}</b></div>
              {#if cs.health}
                <div class="tile"><span class="k-label">{t('control.sandbox')}</span><b class="hl {cs.health.sandbox_ok && cs.health.engine_ok ? 'ok' : 'wait'}"><i></i>{cs.health.sandbox_ok && cs.health.engine_ok ? t('common.ok') : t('common.warn')}</b></div>
                <div class="tile"><span class="k-label">Gogs</span><b class="hl {cs.health.gogs.state === 'ok' ? 'ok' : 'wait'}"><i></i>{cs.health.gogs.state === 'ok' ? t('common.ok') : cs.health.gogs.state}</b></div>
                <div class="tile"><span class="k-label">{t('control.disk')}</span><b class="num">{cs.health.disk.free_gb} GB</b><span class="faint s">{t('control.disk_of', { n: cs.health.disk.total_gb })}</span></div>
                <div class="tile"><span class="k-label">{t('control.queue')}</span><b class="num">{Object.values(cs.health.queue).reduce((a, b) => a + b, 0)}</b></div>
              {/if}
            </div>
            <div class="acts">
              {#each actions as a (a.id)}
                <button class="btn sm" class:danger={a.danger} onclick={() => runAction(a)}><Icon name={a.icon} size={15} />{t(`control.action.${a.id}`)}{#if a.id === 'skip_next' && skipNext}<span class="chip accent">{t('common.on')}</span>{/if}</button>
              {/each}
              {#if !actions.length}<span class="faint small">{t('control.no_actions')}</span>{/if}
            </div>
            <div class="tvbox">
              <h3>{t('control.tv')}</h3><p class="muted small">{t('control.tv_hint')}</p>
              {#if tv}<div class="cmd"><code>{location.origin}{tv}</code><CopyBtn text={location.origin + tv} label={t('common.copy')} /></div>{/if}
              <div class="acts"><button class="btn sm" onclick={tvCreate}><Icon name="monitor" size={15} />{tv ? t('control.tv_new') : t('control.tv_create')}</button>
                {#if tv}<a class="btn sm" href={tv} use:link><Icon name="expand" size={15} />{t('nav.show_on_screen')}</a>{/if}
                <button class="btn sm ghost" onclick={tvRevoke}><Icon name="ban" size={15} />{t('control.tv_revoke')}</button></div>
            </div>
          {:else}
            <div class="fields">
              {#each g.fields as f (f.key)}
                {@const changed = draft[f.key] !== base[f.key]}
                {@const off = (f.where === 'hours' && f.key !== 'eh_enabled' && !draft.eh_enabled)}
                <div class="f" class:dirty={changed} class:tm={f.type === 'time'} class:long={f.type === 'longtext' || f.type === 'classes'} class:off>
                  <label for="f-{f.key}">{label(f.key)}</label>
                  <div class="ctl">
                    {#if locked(f)}<span class="lockedv" data-tip={t('control.locked')}><Icon name="lock" size={13} />{show(f, base[f.key])}</span>
                    {:else if f.type === 'longtext'}
                      <textarea id="f-{f.key}" class="input mono" rows="8" bind:value={draft[f.key] as string} placeholder={t('control.spec_ph')}></textarea>
                    {:else if f.type === 'classes'}
                      <span class="col" style="gap:4px;flex:1"><textarea id="f-{f.key}" class="input mono" rows="4" bind:value={draft[f.key] as string} placeholder={t('control.classes_ph')}></textarea>
                        <small class="faint">{t('control.classes_hint')}</small></span>
                    {:else if f.type === 'bool'}
                      <input id="f-{f.key}" class="switch" type="checkbox" bind:checked={draft[f.key] as boolean} />
                    {:else if f.type === 'select'}
                      <select id="f-{f.key}" class="input" bind:value={draft[f.key]}>{#each f.options ?? [] as o (o)}<option value={o}>{t(`control.opt.${o}`)}</option>{/each}</select>
                    {:else if f.type === 'number'}
                      <span class="nw"><input id="f-{f.key}" class="input num" type="number" min={f.min} max={f.max} step={f.step ?? 1} bind:value={draft[f.key] as number} />{#if f.unit}<em>{t(`unit.${f.unit}`)}</em>{/if}</span>
                    {:else if f.type === 'time'}
                      <input id="f-{f.key}" class="input num" type="datetime-local" value={toLocal(draft[f.key])} onchange={(e) => setTime(f.key, (e.target as HTMLInputElement).value)} />
                    {:else if f.where === 'hours'}
                      <input id="f-{f.key}" class="input num" type="time" bind:value={draft[f.key] as string} disabled={off} />
                    {:else}
                      <input id="f-{f.key}" class="input" type="text" bind:value={draft[f.key] as string} />
                    {/if}
                    {#if changed}<button class="icon-btn sm" onclick={() => reset(f.key)} aria-label={t('control.reset')} data-tip={t('control.reset')}><Icon name="undo-2" size={14} /></button>{/if}
                  </div>
                </div>
              {/each}
            </div>
          {/if}
        </section>
      {/each}
    </div>
  {/if}
</div>

{#if dirty.length}
  <div class="savebar glass glass-strong" transition:fly={{ y: 24, duration: stop }} role="region" aria-label={t('control.unsaved')}>
    <span class="cnt"><b class="num">{dirty.length}</b> {t('control.changes')}</span>
    <span class="spacer"></span>
    <button class="btn ghost" onclick={resetAll}><Icon name="undo-2" size={15} />{t('control.undo')}</button>
    <button class="btn primary" onclick={() => (diffOpen = true)}><Icon name="save" size={15} />{t('control.save')}</button>
  </div>
{/if}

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
  .opener .probs li { align-items: flex-start; } .probs li span { flex: 1; min-width: 0; } .probs li :global(svg) { margin-top: 2px; }
  .fix { flex: none; font-size: 0.82rem; font-weight: 600; color: var(--accent-3); text-decoration: none; margin-left: 8px; white-space: nowrap; }
  .fix:hover { text-decoration: underline; } .advice { margin: 8px 0 2px; }
  .f.long { grid-template-columns: 1fr; align-items: start; } .f.long .ctl { width: 100%; align-items: flex-start; }
  .f.long .lockedv { white-space: pre-line; text-align: left; } .ctl input[type='text'] { text-align: left; }
  .f.long .ctl .input { text-align: left; }
  .f.long textarea { width: 100%; min-height: 6em; resize: vertical; font-size: 0.88rem; line-height: 1.5; }
  .ctrl { padding-bottom: 40px; } .ctrl.withbar { padding-bottom: 130px; }
  .jump { display: flex; gap: 6px; overflow-x: auto; padding-bottom: 2px; position: sticky; top: calc(var(--header-h) + 6px); z-index: 20; }
  .jump .chip { height: 28px; padding: 0 11px; background: var(--glass-strong); -webkit-backdrop-filter: blur(var(--blur)); backdrop-filter: blur(var(--blur)); cursor: pointer; } .jump .chip:hover { color: var(--t1); text-decoration: none; border-color: var(--accent-2); }
  .opener { padding: 16px 18px; display: flex; gap: 16px; align-items: center; flex-wrap: wrap; } .grow { flex: 1; min-width: 220px; } .probs { list-style: none; margin: 8px 0 0; padding: 0; display: flex; flex-direction: column; gap: 4px; color: var(--fault); font-size: 0.9rem; } .probs li { display: flex; gap: 6px; align-items: center; } .probs.warn { color: var(--wait); }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 440px), 1fr)); gap: 14px; align-items: start; }
  .g { padding: 16px 18px 16px; display: flex; flex-direction: column; gap: 12px; scroll-margin-top: calc(var(--header-h) + 52px); } .g.span { grid-column: 1 / -1; } .small { font-size: 0.86rem; }
  header { display: flex; align-items: center; gap: 10px; } .gi { width: 28px; height: 28px; display: grid; place-items: center; border-radius: var(--radius-sm); background: var(--accent-1); color: var(--accent-5); }
  .help { all: unset; color: var(--t3); display: inline-flex; margin-left: auto; cursor: help; border-radius: 50%; } .help:focus-visible { outline: 2px solid var(--accent-3); } .help:hover { color: var(--t1); }
  .fields { display: flex; flex-direction: column; }
  .f { display: grid; grid-template-columns: minmax(0, 1fr) minmax(130px, 236px); align-items: center; gap: 12px; padding: 7px 8px; margin-inline: -8px; border-radius: var(--radius-sm); position: relative; transition: background var(--d2); }
  .f:hover { background: var(--accent-1); } .f.dirty { background: var(--accent-1); box-shadow: inset 2px 0 0 var(--accent-3); } .f.off { opacity: 0.55; }
  .f label { color: var(--t2); font-size: 0.92rem; } .f.dirty label { color: var(--t1); }
  .ctl { display: flex; align-items: center; gap: 4px; justify-content: flex-end; } .ctl .input { min-height: 32px; padding: 3px 9px; text-align: right; font-size: 0.92rem; } .ctl select.input { text-align: left; } .ctl input[type='datetime-local'], .ctl input[type='time'] { font-size: 0.86rem; }
  .lockedv { display: inline-flex; align-items: center; gap: 6px; color: var(--t3); padding: 6px 4px; cursor: help; }
  .nw { position: relative; display: block; width: 100%; } .nw em { position: absolute; left: 10px; top: 50%; transform: translateY(-50%); font-style: normal; color: var(--t3); font-size: 0.78rem; pointer-events: none; }
  .icon-btn.sm { width: 28px; height: 28px; flex: none; }
  .acts { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; } .tvbox { display: flex; flex-direction: column; gap: 8px; padding-top: 12px; border-top: 1px solid var(--border); } .tvbox h3 { font-size: 0.95rem; }
  .cmd { display: flex; align-items: center; gap: 8px; padding: 8px 12px; border-radius: var(--radius-sm); background: var(--s1); border: 1px solid var(--border); } .cmd code { overflow-x: auto; white-space: nowrap; flex: 1; font-size: 0.85rem; }
  .stat { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; } .tile { padding: 12px 14px; border-radius: var(--radius-md); background: var(--s1); border: 1px solid var(--border); display: flex; flex-direction: column; gap: 3px; }
  .tile b { font-size: 1.1rem; } .tile .s { font-size: 0.78rem; } .k-label { color: var(--t3); font-size: 0.72rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; }
  .hl { display: inline-flex; align-items: center; gap: 7px; } .hl i { width: 8px; height: 8px; border-radius: 50%; background: var(--c); } .hl.ok { --c: var(--ok); } .hl.wait { --c: var(--wait); color: var(--wait); }
  .savebar { position: fixed; z-index: 70; left: 50%; bottom: 20px; width: min(640px, calc(100vw - 32px)); transform: translateX(-50%); display: flex; align-items: center; gap: 10px; padding: 10px 12px 10px 18px; box-shadow: var(--shadow-2); border-radius: var(--radius-lg); }
  .dp { margin-bottom: 10px; font-size: 0.92rem; } .lbl { display: block; font-size: 0.86rem; color: var(--t2); margin: 8px 0 4px; }
  .diff { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; } .diff li { display: grid; grid-template-columns: 1fr auto auto auto; gap: 10px; align-items: center; padding: 9px 12px; border-radius: var(--radius-sm); background: var(--s1); border: 1px solid var(--border); font-size: 0.92rem; }
  .old { color: var(--t3); text-decoration: line-through; } .new { color: var(--accent-5); }
  .chips { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 10px; } .mchip { cursor: pointer; height: 28px; font-size: 0.84rem; }
  textarea.input { resize: vertical; line-height: 1.45; margin-bottom: 8px; } .prev { margin-top: 12px; padding: 10px 12px; border-left: 2px solid var(--accent-3); background: var(--s1); border-radius: 0 var(--radius-sm) var(--radius-sm) 0; font-size: 0.9rem; } .prev .faint { font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.06em; }
  .banner { display: flex; gap: 8px; align-items: flex-start; padding: 10px 12px; border-radius: var(--radius-md); } .banner.fault { background: var(--fault-bg); color: var(--fault); border: 1px solid color-mix(in srgb, var(--fault) 40%, transparent); }
  @media (max-width: 720px) { .savebar { bottom: calc(72px + env(safe-area-inset-bottom)); } .f { grid-template-columns: 1fr 140px; } .f.tm { grid-template-columns: 1fr; gap: 4px; } .f.tm .ctl { justify-content: flex-start; } .ctl input[type='datetime-local'] { text-align: left; } .cnt { white-space: nowrap; } .ctrl.withbar { padding-bottom: 190px; } }
</style>
