<!--
  Audit.svelte
  Shows: The audit log: who did what and when, with filters, older pages, CSV export, the tamper-check result, and one-click revert of a settings batch (with the list of values that changed again since).
  API data: GET /api/admin/audit?action=&actor=&challenge=&before=, GET /api/admin/audit.csv, POST /api/admin/audit/revert {batch_id, password}.
-->
<script lang="ts">
  import { untrack } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import SectionTabs from '../../lib/components/teacher/SectionTabs.svelte';
  import Confirm from '../../lib/components/teacher/Confirm.svelte';
  import Skeleton from '../../lib/components/Skeleton.svelte';
  import { tt, hasTT } from '../../lib/teacherTexts.svelte';
  /** Plain words for an action code: a text `audit.a.<code>` when one exists, otherwise the code made readable
   *  ("commit.active" → "Commit active"). The code itself stays visible in small type for searching. */
  const actionLabel = (code: string) => {
    if (hasTT(`audit.a.${code}`)) return tt(`audit.a.${code}`);
    const w = code.replace(/[._]+/g, ' ').trim();
    return w.charAt(0).toUpperCase() + w.slice(1);
  };
  import { tapi, TErr, challenge, errText } from '../../lib/api/teacher';
  import { dayTime } from '../../lib/format';
  import { toast } from '../../lib/toast.svelte';

  let { slug }: { slug: string } = $props();
  let rows = $state<any[] | null>(null);
  let chainOk = $state(true);
  let more = $state(true);
  let action = $state('');
  let mine = $state(false);
  let cid = $state(0);
  let err = $state('');
  let ask = $state<any>(null);
  let conflicts = $state<{ key: string; changed_again_in: number }[]>([]);

  const qs = (before?: number) => {
    const p = new URLSearchParams();
    if (action.trim()) p.set('action', action.trim());
    if (mine && cid) p.set('challenge', String(cid));
    if (before) p.set('before', String(before));
    return p.toString();
  };
  async function load(older = false) {
    err = '';
    try {
      const r = await tapi.get(`/api/admin/audit?${qs(older ? rows?.at(-1)?.id : undefined)}`);
      rows = older ? [...(rows ?? []), ...r.rows] : r.rows; chainOk = r.chain_ok; more = r.rows.length >= 200;
    } catch (e) { err = errText(e); rows = rows ?? []; }
  }
  $effect(() => { void action; void mine; untrack(() => { void load(); }); });
  // P-30: /admin/audit has no challenge in its address (and a fresh hub has none): "this challenge only" needs one, so ask only then
  $effect(() => { untrack(() => { if (slug) void challenge(slug).then((c) => (cid = c.id)).catch(() => {}); }); });

  const short = (j: string | null) => { if (!j) return ''; try { const o = JSON.parse(j); const s = Object.entries(o).map(([k, v]) => `${k}: ${typeof v === 'object' ? JSON.stringify(v) : v}`).join(', '); return s.length > 90 ? s.slice(0, 88) + '…' : s; } catch { return j.slice(0, 90); } };
  const batchSize = (b: string) => rows?.filter((r) => r.batch_id === b).length ?? 1;
  async function revert(batch: string, password: string) {
    conflicts = [];
    try { const r = await tapi.post('/api/admin/audit/revert', { batch_id: batch, password }); toast(tt('audit.reverted', { n: r.reverted })); await load(); }
    catch (e) { if (e instanceof TErr && e.code === 'revert_conflict') conflicts = (e.params.conflicts as typeof conflicts) ?? []; throw e; }
  }
</script>

<div class="page">
  <SectionTabs area="admin" {slug} active="audit">
    <span class="chip" class:ok={chainOk} class:fault={!chainOk} data-tip={tt(chainOk ? 'audit.chain_ok_hint' : 'audit.chain_bad_hint')}><Icon name={chainOk ? 'shield-check' : 'triangle-exclamation-point'} size={13} />{tt(chainOk ? 'audit.chain_ok' : 'audit.chain_bad')}</span>
  </SectionTabs>
  <div class="t-bar">
    <input class="input grow" type="search" bind:value={action} placeholder={tt('audit.filter_ph')} aria-label={tt('audit.filter')} />
    {#if slug}<label class="chk"><input type="checkbox" bind:checked={mine} />{tt('audit.only_challenge')}</label>{/if}
    <a class="btn sm t-link" href="/api/admin/audit.csv?{qs()}" download><Icon name="download" size={14} />{tt('audit.csv')}</a>
  </div>
  {#if err}<p class="t-err" role="alert">{err}</p>{/if}

  {#if !rows}<Skeleton w="100%" h="260px" r="12px" />
  {:else if !rows.length}
    <div class="empty glass"><span class="ico"><Icon name="clipboard-list" size={22} /></span><h3>{tt('audit.empty')}</h3><p>{tt('audit.empty_hint')}</p></div>
  {:else}
    <div class="t-table-wrap">
      <table class="t-table">
        <thead><tr><th>{tt('audit.when')}</th><th>{tt('audit.who')}</th><th>{tt('audit.what')}</th><th>{tt('audit.change')}</th><th></th></tr></thead>
        <tbody>
          {#each rows as r (r.id)}
            <tr>
              <td class="num nw">{dayTime(r.at)}</td>
              <td class="nw">{r.actor_name ?? tt('audit.system')} <span class="faint">{r.actor_role ?? ''}</span></td>
              <td><b>{actionLabel(r.action)}</b> <span class="faint">{r.object_kind}{r.object_id ? ' ' + r.object_id : ''}</span><br /><span class="t-mono faint code">{r.action}</span></td>
              <td><div class="chg">{#if r.reason}<span>“{r.reason}”</span>{/if}{#if r.before || r.after}<span class="faint">{short(r.before)}{r.before && r.after ? ' → ' : ''}{short(r.after)}</span>{/if}</div></td>
              <td class="r nw">
                {#if r.batch_id && batchSize(r.batch_id) > 1}<span class="chip">{tt('audit.batch', { n: batchSize(r.batch_id) })}</span>{/if}
                {#if r.revertable && r.batch_id}<button class="btn sm" onclick={() => { conflicts = []; ask = r; }}><Icon name="rotate-ccw" size={13} />{tt('audit.revert')}</button>{/if}
              </td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
    {#if more}<div class="t-bar"><button class="btn" onclick={() => load(true)}>{tt('audit.older')}</button></div>{/if}
  {/if}
</div>

{#if ask}
  <Confirm title={tt('audit.revert')} text={tt('audit.revert_text', { n: batchSize(ask.batch_id) })} danger password run={async (v) => { await revert(ask.batch_id, v.password); }} onclose={() => (ask = null)}>
    {#if conflicts.length}
      <div class="t-warn"><b>{tt('audit.conflicts')}</b>
        <ul class="w">{#each conflicts as c (c.key)}<li>{tt('audit.conflict', { key: c.key, id: c.changed_again_in })}</li>{/each}</ul></div>
    {/if}
  </Confirm>
{/if}

<style>
  .code { font-size: 0.75rem; }
  .nw { white-space: nowrap; } .chg { display: flex; flex-direction: column; gap: 2px; font-size: 0.86rem; min-width: 200px; word-break: break-word; }
  .chk { display: inline-flex; align-items: center; gap: 6px; color: var(--t2); font-size: 0.9rem; } .chk input { accent-color: var(--accent-3); }
  .w { margin: 4px 0 0; padding-left: 1.1rem; }
</style>
