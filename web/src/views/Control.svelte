<!--
  Control.svelte
  Shows: Teacher control panel: groups of settings (period, eval cycle, entry, leaderboard, pools, limits, scoring, reveal, integrity, status) edited in place, a sticky Save/Undo bar, a diff preview, and the announcement composer. Lazy-loaded.
  API data: api.control(slug), api.saveControl(slug, changes), api.controlAction(slug, action). Field list is in lib/controlSchema.ts.
-->
<script lang="ts">
  import { untrack } from 'svelte';
  import { fly } from 'svelte/transition';
  import Icon from '../lib/components/Icon.svelte';
  import Modal from '../lib/components/Modal.svelte';
  import Skeleton from '../lib/components/Skeleton.svelte';
  import { api } from '../lib/api';
  import type { ControlState } from '../lib/api/types';
  import { GROUPS, type Field, type ActionDef } from '../lib/controlSchema';
  import { t } from '../lib/i18n.svelte';
  import { toast } from '../lib/toast.svelte';
  import { dur } from '../lib/prefs.svelte';

  let { slug }: { slug: string } = $props();
  type V = string | number | boolean;
  let cs = $state<ControlState | null>(null);
  let draft = $state<Record<string, V>>({});
  let diffOpen = $state(false);
  let announceOpen = $state(false);
  let confirmAct = $state<ActionDef | null>(null);
  let typed = $state('');
  let paused = $state(false);
  let saving = $state(false);
  let announceText = $state('');
  let mentions = $state<string[]>(['everyone']);
  let lastSaved = $state<Record<string, V> | null>(null);

  $effect(() => { untrack(() => { void load(); }); });
  async function load() { cs = await api.control(slug); draft = { ...cs.values }; }

  const fieldLabel = (k: string) => t(`control.f.${k}`);
  const dirty = $derived(cs ? Object.keys(draft).filter((k) => draft[k] !== cs!.values[k]) : []);
  const show = (f: Field, v: V | undefined): string => {
    if (v === undefined) return '';
    if (f.type === 'bool') return v ? t('common.on') : t('common.off');
    if (f.type === 'select') return t(`control.opt.${v}`);
    return `${v}${f.unit ? ' ' + t(`unit.${f.unit}`) : ''}`;
  };
  const allFields = GROUPS.flatMap((g) => g.fields);
  const fld = (k: string) => allFields.find((f) => f.key === k)!;
  function resetAll() { if (cs) draft = { ...cs.values }; }
  function reset(k: string) { if (cs) draft[k] = cs.values[k]; }

  function openDiff() { diffOpen = true; }
  async function commit() {
    saving = true;
    const patch = Object.fromEntries(dirty.map((k) => [k, draft[k]]));
    const before = Object.fromEntries(dirty.map((k) => [k, cs!.values[k]]));
    await api.saveControl(slug, patch);
    lastSaved = before;
    announceText = `${t('control.announce_prefix')} ` + dirty.map((k) => `${fieldLabel(k).toLowerCase()} ${show(fld(k), before[k])} → ${show(fld(k), draft[k])}`).join('; ') + '.';
    cs = { ...cs!, values: { ...draft } };
    saving = false; diffOpen = false; announceOpen = true;
  }
  async function undoSaved() {
    if (!lastSaved) return;
    const prev = lastSaved; await api.saveControl(slug, prev);
    cs = { ...cs!, values: { ...cs!.values, ...prev } }; draft = { ...cs.values }; lastSaved = null; toast(t('control.undone'));
  }
  function postAnnouncement() {
    announceOpen = false;
    toast(t('control.saved_posted'), { undo: undoSaved });
  }
  function skipAnnouncement() { announceOpen = false; toast(t('control.saved'), { undo: undoSaved }); }

  async function runAction(a: ActionDef) {
    if (a.confirm && !confirmAct) { confirmAct = a; typed = ''; return; }
    confirmAct = null;
    if (a.id === 'pause') paused = !paused;
    await api.controlAction(slug, a.id);
    toast(t(`control.done.${a.id}`));
  }
  function blocked(a: ActionDef): string {
    if (a.id === 'run_now' && cs?.status.current_eval) return t('control.why.running');
    if (a.id === 'reopen') return t('control.why.open');
    if (a.id === 'skip_next' && paused) return t('control.why.paused');
    return '';
  }
  const PEOPLE = ['everyone', 'students', 'validators'];
  const word = (a: ActionDef) => t(`control.confirm_word.${a.id}`);
  const stop = $derived(dur(200));
</script>

<div class="page ctrl">
  <div class="page-head">
    <div class="col" style="gap:2px"><h1>{t('control.title')}</h1><span class="sub">{t('control.sub')}</span></div>
  </div>

  <nav class="jump noscrollbar" aria-label={t('control.jump')}>
    {#each GROUPS as g (g.id)}<a href="#g-{g.id}" class="chip" onclick={(e) => { e.preventDefault(); document.getElementById('g-' + g.id)?.scrollIntoView({ behavior: 'smooth', block: 'start' }); }}><Icon name={g.icon} size={13} />{t(`control.group.${g.id}`)}</a>{/each}
  </nav>

  {#if !cs}
    <div class="grid">{#each Array(4) as _, i (i)}<div class="g glass"><Skeleton w="40%" h="1.1rem" /><Skeleton w="100%" h="2rem" /><Skeleton w="100%" h="2rem" /></div>{/each}</div>
  {:else}
    <div class="grid">
      {#each GROUPS as g (g.id)}
        <section class="g glass" id="g-{g.id}" class:span={g.id === 'status' || g.id === 'pools'}>
          <header><span class="gi"><Icon name={g.icon} size={16} /></span><h2>{t(`control.group.${g.id}`)}</h2>
            <button class="help" type="button" data-tip={t(`control.help.${g.id}`)} aria-label={t(`control.help.${g.id}`)}><Icon name="circle-question-mark" size={15} /></button></header>

          {#if g.id === 'pools'}
            <div class="pools">
              {#each cs.pools as p (p.name)}
                <div class="pool"><b class="num">{p.count}</b><span>{p.name}</span><span class="faint">{t('control.clusters', { n: p.clusters })}</span>{#if p.warnings}<span class="chip wait"><Icon name="triangle-exclamation-point" size={12} />{p.warnings}</span>{/if}</div>
              {/each}
            </div>
          {:else if g.id === 'status'}
            <div class="stat">
              <div class="tile"><span class="k-label">{t('control.queue')}</span><b class="num">{cs.status.queue}</b></div>
              <div class="tile"><span class="k-label">{t('control.running')}</span><b class="num">{cs.status.current_eval ? `#${cs.status.current_eval.number} · ${cs.status.current_eval.done}/${cs.status.current_eval.total}` : '–'}</b></div>
              <div class="tile wide"><span class="k-label">{t('control.capacity')}</span><b>{cs.status.capacity}</b></div>
              {#each cs.status.health as h (h.name)}
                <div class="tile"><span class="k-label">{h.name}</span><b class="hl {h.ok ? 'ok' : 'wait'}"><i></i>{h.ok ? t('common.ok') : t('common.warn')}</b><span class="faint s">{h.detail}</span></div>
              {/each}
            </div>
          {:else}
            <div class="fields">
              {#each g.fields as f (f.key)}
                {@const changed = draft[f.key] !== cs.values[f.key]}
                <div class="f" class:dirty={changed} class:tm={f.type === 'time'}>
                  <label for="f-{f.key}">{fieldLabel(f.key)}</label>
                  <div class="ctl">
                    {#if f.type === 'bool'}
                      <input id="f-{f.key}" class="switch" type="checkbox" bind:checked={draft[f.key] as boolean} />
                    {:else if f.type === 'select'}
                      <select id="f-{f.key}" class="input" bind:value={draft[f.key]}>{#each f.options ?? [] as o (o)}<option value={o}>{t(`control.opt.${o}`)}</option>{/each}</select>
                    {:else if f.type === 'number'}
                      <span class="nw"><input id="f-{f.key}" class="input num" type="number" min={f.min} max={f.max} step={f.step ?? 1} bind:value={draft[f.key] as number} />{#if f.unit}<em>{t(`unit.${f.unit}`)}</em>{/if}</span>
                    {:else if f.type === 'time'}
                      <input id="f-{f.key}" class="input num" type="datetime-local" bind:value={draft[f.key] as string} />
                    {:else}
                      <input id="f-{f.key}" class="input" type="text" bind:value={draft[f.key] as string} />
                    {/if}
                    {#if changed}<button class="icon-btn sm" onclick={() => reset(f.key)} aria-label={t('control.reset')} data-tip={t('control.reset')}><Icon name="undo-2" size={14} /></button>{/if}
                  </div>
                </div>
              {/each}
            </div>
            {#if g.actions}
              <div class="acts">
                {#each g.actions as a (a.id)}
                  {@const why = blocked(a)}
                  <span class="ab" data-tip={why || undefined}>
                    <button class="btn sm" class:danger={a.danger} disabled={!!why} onclick={() => runAction(a)}><Icon name={a.id === 'pause' && paused ? 'play' : a.icon} size={15} />{a.id === 'pause' && paused ? t('control.action.resume') : t(`control.action.${a.id}`)}</button>
                  </span>
                {/each}
              </div>
            {/if}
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
    <button class="btn primary" onclick={openDiff}><Icon name="save" size={15} />{t('control.save')}</button>
  </div>
{/if}

{#if diffOpen && cs}
  <Modal title={t('control.diff_title')} onclose={() => (diffOpen = false)}>
    <p class="muted dp">{t('control.diff_hint')}</p>
    <ul class="diff">
      {#each dirty as k (k)}<li><span class="dl">{fieldLabel(k)}</span><span class="old num">{show(fld(k), cs.values[k])}</span><Icon name="arrow-right" size={14} /><b class="new num">{show(fld(k), draft[k])}</b></li>{/each}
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
      {#each PEOPLE as p (p)}
        <button class="chip mchip" class:accent={mentions.includes(p)} aria-pressed={mentions.includes(p)} onclick={() => (mentions = mentions.includes(p) ? mentions.filter((x) => x !== p) : [...mentions, p])}>@{p}</button>
      {/each}
    </div>
    <textarea class="input" rows="4" bind:value={announceText} aria-label={t('control.announce_text')}></textarea>
    <div class="prev"><span class="faint">{t('control.preview')}</span><p>{mentions.map((m) => '@' + m).join(' ')} {announceText}</p></div>
    {#snippet footer()}
      <button class="btn ghost" onclick={skipAnnouncement}>{t('control.skip')}</button>
      <button class="btn primary" onclick={postAnnouncement}><Icon name="send" size={15} />{t('control.post')}</button>
    {/snippet}
  </Modal>
{/if}

{#if confirmAct}
  <Modal title={t(`control.action.${confirmAct.id}`)} onclose={() => (confirmAct = null)}>
    <p>{t('control.confirm_body', { word: word(confirmAct) })}</p>
    <input class="input" bind:value={typed} placeholder={word(confirmAct)} aria-label={t('control.confirm_type')} />
    {#snippet footer()}
      <button class="btn ghost" onclick={() => (confirmAct = null)}>{t('common.cancel')}</button>
      <button class="btn danger" disabled={typed.trim().toLowerCase() !== word(confirmAct!).toLowerCase()} onclick={() => runAction(confirmAct!)}>{t(`control.action.${confirmAct!.id}`)}</button>
    {/snippet}
  </Modal>
{/if}

<style>
  .ctrl { padding-bottom: 110px; }
  .jump { display: flex; gap: 6px; overflow-x: auto; padding-bottom: 2px; position: sticky; top: calc(var(--header-h) + 6px); z-index: 20; }
  .jump .chip { height: 28px; padding: 0 11px; background: var(--glass-strong); -webkit-backdrop-filter: blur(var(--blur)); backdrop-filter: blur(var(--blur)); cursor: pointer; } .jump .chip:hover { color: var(--t1); text-decoration: none; border-color: var(--accent-2); }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 440px), 1fr)); gap: 14px; align-items: start; }
  .g { padding: 16px 18px 16px; display: flex; flex-direction: column; gap: 12px; scroll-margin-top: calc(var(--header-h) + 52px); } .g.span { grid-column: 1 / -1; }
  header { display: flex; align-items: center; gap: 10px; } .gi { width: 28px; height: 28px; display: grid; place-items: center; border-radius: var(--radius-sm); background: var(--accent-1); color: var(--accent-5); }
  .help { all: unset; color: var(--t3); display: inline-flex; margin-left: auto; cursor: help; border-radius: 50%; } .help:focus-visible { outline: 2px solid var(--accent-3); } .help:hover { color: var(--t1); }
  .fields { display: flex; flex-direction: column; }
  .f { display: grid; grid-template-columns: minmax(0, 1fr) minmax(130px, 236px); align-items: center; gap: 12px; padding: 7px 8px; margin-inline: -8px; border-radius: var(--radius-sm); position: relative; transition: background var(--d2); }
  .f:hover { background: var(--accent-1); } .f.dirty { background: var(--accent-1); box-shadow: inset 2px 0 0 var(--accent-3); }
  .f label { color: var(--t2); font-size: 0.92rem; } .f.dirty label { color: var(--t1); }
  .ctl { display: flex; align-items: center; gap: 4px; justify-content: flex-end; } .ctl .input { min-height: 32px; padding: 3px 9px; text-align: right; font-size: 0.92rem; } .ctl input[type='datetime-local'] { font-size: 0.86rem; } .ctl select.input { text-align: left; }
  .nw { position: relative; display: block; width: 100%; } .nw em { position: absolute; left: 10px; top: 50%; transform: translateY(-50%); font-style: normal; color: var(--t3); font-size: 0.78rem; pointer-events: none; }
  .icon-btn.sm { width: 28px; height: 28px; flex: none; }
  .acts { display: flex; flex-wrap: wrap; gap: 8px; padding-top: 6px; border-top: 1px solid var(--border); } .ab { display: inline-flex; }
  .pools { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 10px; } .pool { display: grid; grid-template-columns: auto 1fr; gap: 0 10px; align-items: baseline; padding: 12px 14px; border-radius: var(--radius-md); background: var(--s1); border: 1px solid var(--border); }
  .pool b { font-size: 1.5rem; grid-row: span 2; } .pool .chip { grid-column: 2; justify-self: start; margin-top: 4px; }
  .stat { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 10px; } .tile { padding: 12px 14px; border-radius: var(--radius-md); background: var(--s1); border: 1px solid var(--border); display: flex; flex-direction: column; gap: 3px; }
  .tile.wide { grid-column: span 2; } .tile b { font-size: 1.1rem; } .tile .s { font-size: 0.78rem; } .k-label { color: var(--t3); font-size: 0.72rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; }
  .hl { display: inline-flex; align-items: center; gap: 7px; } .hl i { width: 8px; height: 8px; border-radius: 50%; background: var(--c); } .hl.ok { --c: var(--ok); } .hl.wait { --c: var(--wait); color: var(--wait); }
  .savebar { position: fixed; z-index: 70; left: 50%; bottom: 20px; width: min(640px, calc(100vw - 32px)); transform: translateX(-50%); display: flex; align-items: center; gap: 10px; padding: 10px 12px 10px 18px; box-shadow: var(--shadow-2); border-radius: var(--radius-lg); }
  .dp { margin-bottom: 10px; font-size: 0.92rem; }
  .diff { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; } .diff li { display: grid; grid-template-columns: 1fr auto auto auto; gap: 10px; align-items: center; padding: 9px 12px; border-radius: var(--radius-sm); background: var(--s1); border: 1px solid var(--border); font-size: 0.92rem; }
  .old { color: var(--t3); text-decoration: line-through; } .new { color: var(--accent-5); }
  .chips { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 10px; } .mchip { cursor: pointer; height: 28px; font-size: 0.84rem; }
  textarea.input { resize: vertical; line-height: 1.45; } .prev { margin-top: 12px; padding: 10px 12px; border-left: 2px solid var(--accent-3); background: var(--s1); border-radius: 0 var(--radius-sm) var(--radius-sm) 0; font-size: 0.9rem; } .prev .faint { font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.06em; }
  @media (max-width: 720px) { .f.tm { grid-template-columns: 1fr; gap: 4px; } .f.tm .ctl { justify-content: flex-start; } .ctl input[type='datetime-local'] { text-align: left; } .cnt { white-space: nowrap; } .savebar { bottom: calc(72px + env(safe-area-inset-bottom)); } .f { grid-template-columns: 1fr 140px; } .tile.wide { grid-column: auto; } .ctrl { padding-bottom: 170px; } }
</style>
