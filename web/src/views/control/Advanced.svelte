<!--
  Advanced.svelte
  Shows: the "Advanced" card: one line per group of rarely changed settings, each with a one-line live summary of the
         current values; a click opens that group's fields (one open at a time). Groups: scoring, leaderboard window, limits,
         what students see, copy check, eval hours, start and pause, spec/classes/repo, groups (group mode only) and the
         repair tools (re-score, re-judge speed, delete an eval, back to draft).
  API data: values and changes through Control.svelte (draft map). Actions are the repair POSTs of
         /api/challenges/{slug}/{rescore|rejudge-latency|draft} (run by Control.svelte).
-->
<script lang="ts">
  import Icon from '../../lib/components/Icon.svelte';
  import FieldInput from './FieldInput.svelte';
  import type { ActionDef, Field, Values } from '../../lib/controlSchema';
  import { ADVANCED, FIELDS, repairActions, summarize } from '../../lib/controlView';
  import type { ChallengeFull } from '../../lib/api/types';
  import { t } from '../../lib/i18n.svelte';
  import { link } from '../../lib/router.svelte';

  let { slug, ch, draft, base, open = $bindable(''), set, problem, locked, show, onaction }:
    { slug: string; ch: ChallengeFull; draft: Values; base: Values; open?: string; set: (k: string, v: string | number | boolean) => void;
      problem: (k: string) => string; locked: (f: Field) => boolean; show: (f: Field | undefined, v: unknown) => string; onaction: (a: ActionDef) => void } = $props();

  const groups = $derived(ADVANCED.filter((g) => !g.group || ch.mode === 'group'));
  const repair = $derived(repairActions(ch.state));
  const dirtyIn = (keys: string[]) => keys.some((k) => draft[k] !== base[k]);
  const REPAIR_HINT: Record<string, string> = { rescore: 'control.repair.rescore_hint', rejudge_latency: 'control.repair.rejudge_hint', draft: 'control.repair.draft_hint' };
</script>

<section class="glass adv" aria-label={t('control.adv.title')}>
  <div class="hd"><h2>{t('control.adv.title')}</h2><span class="faint">{t('control.adv.sub')}</span></div>
  {#each groups as g (g.id)}
    {@const isOpen = open === g.id}
    <div class="grp" id="g-{g.id}">
      <button class="row" type="button" aria-expanded={isOpen} aria-controls="p-{g.id}" onclick={() => (open = isOpen ? '' : g.id)}>
        <b>{t(`control.adv.${g.id}`)}{#if dirtyIn(g.keys)}<i class="dot" aria-hidden="true"></i>{/if}</b>
        <span class="sum">{summarize(g.id, draft, ch)}</span>
        <Icon name={isOpen ? 'chevron-down' : 'chevron-right'} size={18} />
      </button>
      {#if isOpen}
        <div class="panel" id="p-{g.id}">
          {#if g.repair}
            <div class="rep">
              {#each repair as a (a.id)}
                <div class="rr"><b>{t(`control.action.${a.id}`)}</b><p class="hint">{t(REPAIR_HINT[a.id])}</p>
                  <button class="btn sm" type="button" onclick={() => onaction(a)}><Icon name={a.icon} size={15} />{t('control.repair.run')}</button></div>
              {/each}
              <div class="rr"><b>{t('control.repair.delete')}</b><p class="hint">{t('control.repair.delete_hint')}</p>
                <a class="btn sm" href="/c/{slug}/evals" use:link><Icon name="trash" size={15} />{t('control.repair.delete_go')}</a></div>
              {#if !repair.length}<p class="hint">{t('control.repair.none')}</p>{/if}
            </div>
          {:else}
            <div class="fields">
              {#each g.keys as k (k)}
                {@const f = FIELDS[k]}
                {#if f && !(f.key === 'window_hours' && draft.window_mode !== 'last_hours') && !(f.key === 'window_k' && draft.window_mode === 'last_hours') && !(f.key === 'blend_alpha' && draft.final_formula !== 'blend')}
                  <FieldInput {f} value={draft[k]} base={base[k]} locked={locked(f)} off={f.where === 'hours' && k !== 'eh_enabled' && !draft.eh_enabled}
                    problem={problem(k)} {set} shown={show(f, base[k])} />
                {/if}
              {/each}
            </div>
            {#if g.id === 'groups'}<a class="btn sm" href="/c/{slug}/groups" use:link><Icon name="users" size={15} />{t('control.groups_link')}</a>{/if}
          {/if}
        </div>
      {/if}
    </div>
  {/each}
</section>

<style>
  .adv { padding: 0; overflow: hidden; }
  .hd { display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; padding: 16px 20px 10px; } .hd h2 { font-size: 1.08rem; } .hd .faint { font-size: 0.82rem; }
  .grp { border-top: var(--border-w) solid var(--border); }
  .row { all: unset; box-sizing: border-box; width: 100%; display: flex; align-items: center; gap: 14px; padding: 14px 20px; cursor: pointer; color: var(--t1); }
  .row:hover { background: var(--accent-1); } .row:focus-visible { outline: 2px solid var(--accent-3); outline-offset: -2px; }
  .row b { width: 200px; flex: none; display: inline-flex; align-items: center; gap: 8px; } .row .sum { flex: 1; min-width: 0; color: var(--t2); font-size: 0.9rem; }
  .row :global(svg) { color: var(--t3); flex: none; }
  .dot { width: 7px; height: 7px; border-radius: 50%; background: var(--accent-3); }
  .panel { padding: 4px 20px 18px; display: flex; flex-direction: column; gap: 12px; align-items: flex-start; }
  .fields { width: 100%; display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 10px 18px; }
  .rep { display: grid; gap: 12px; width: 100%; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); }
  .rr { display: flex; flex-direction: column; gap: 6px; align-items: flex-start; padding: 12px; border: var(--border-w) solid var(--border); border-radius: var(--radius-md); background: var(--s1); }
  .hint { color: var(--t3); font-size: 0.82rem; margin: 0; flex: 1; }
  @media (max-width: 720px) { .row { flex-wrap: wrap; gap: 4px 10px; } .row b { width: auto; flex: 1; } .row .sum { order: 3; flex-basis: 100%; } }
</style>
