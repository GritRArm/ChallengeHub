<!--
  Flags.svelte
  Shows: Integrity flags: raise one (who, what kind, the evidence) and read open / resolved / dismissed ones; the teacher decides (resolve or dismiss) with a written decision.
  API data: GET/POST /api/challenges/<slug>/flags, POST /api/flags/<id>/resolve {decision, dismiss}, GET /api/challenges/<slug>/entrants.
-->
<script lang="ts">
  import { untrack } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import SectionTabs from '../../lib/components/teacher/SectionTabs.svelte';
  import Confirm from '../../lib/components/teacher/Confirm.svelte';
  import Skeleton from '../../lib/components/Skeleton.svelte';
  import { session } from '../../lib/session.svelte';
  import { tt } from '../../lib/teacherTexts.svelte';
  import { tapi, errText } from '../../lib/api/teacher';
  import { dayTime } from '../../lib/format';
  import { toast } from '../../lib/toast.svelte';

  let { slug, query }: { slug: string; query: URLSearchParams } = $props();
  const KINDS = ['copy', 'rule_break', 'suspicious_code', 'nondeterministic', 'label_problem', 'other'];
  let tab = $state('open');
  let flags = $state<any[] | null>(null);
  let ents = $state<any[]>([]);
  let err = $state('');
  const q0 = untrack(() => query);
  let form = $state({ entrant: Number(q0.get('e')) || 0, kind: 'suspicious_code', detail: '', commit: q0.get('commit') ?? '' });
  let show = $state(!!q0.get('e'));
  let ask = $state<null | { f: any; dismiss: boolean }>(null);
  const teacher = $derived(session.me?.role === 'teacher');
  const name = (id: number | null) => ents.find((e) => e.id === id)?.name ?? (id ? `#${id}` : tt('flags.none'));

  async function load() { err = ''; flags = null; try { flags = (await tapi.get(`/api/challenges/${slug}/flags?state=${tab}`)).flags; } catch (e) { err = errText(e); flags = []; } }
  $effect(() => { void tab; untrack(() => { void load(); }); });
  $effect(() => { untrack(() => { void tapi.get(`/api/challenges/${slug}/entrants`).then((r) => (ents = r.entrants)).catch(() => {}); }); });
  async function raise(e: Event) {
    e.preventDefault(); err = '';
    try {
      await tapi.post(`/api/challenges/${slug}/flags`, { kind: form.kind, detail: form.detail, ...(form.entrant ? { entrant_id: form.entrant } : {}), ...(form.commit && /^\d+$/.test(form.commit) ? { commit_id: Number(form.commit) } : {}) });
      toast(tt('flags.raised')); form.detail = ''; show = false; tab = 'open'; await load();
    } catch (x) { err = errText(x); }
  }
</script>

<div class="page">
  <SectionTabs area="validate" {slug} active="flags">
    <button class="btn sm primary" onclick={() => (show = !show)} aria-expanded={show}><Icon name="flag" size={14} />{tt('flags.raise')}</button>
  </SectionTabs>

  {#if show}
    <form class="t-card glass fm" onsubmit={raise}>
      <div class="t-row2">
        <div class="t-fld"><label for="f-e">{tt('flags.who')}</label>
          <select id="f-e" class="input" bind:value={form.entrant}><option value={0}>{tt('flags.whole')}</option>{#each ents as e (e.id)}<option value={e.id}>{e.name}</option>{/each}</select></div>
        <div class="t-fld"><label for="f-k">{tt('flags.kind')}</label>
          <select id="f-k" class="input" bind:value={form.kind}>{#each KINDS as k (k)}<option value={k}>{tt(`flags.k.${k}`)}</option>{/each}</select></div>
      </div>
      <div class="t-fld"><label for="f-d">{tt('flags.evidence')}</label><textarea id="f-d" class="input" rows="4" bind:value={form.detail} placeholder={tt('flags.evidence_ph')}></textarea><small>{tt('flags.evidence_hint')}</small></div>
      {#if err}<p class="t-err" role="alert">{err}</p>{/if}
      <div class="t-bar"><button class="btn primary" disabled={!form.detail.trim()}>{tt('flags.send')}</button><button type="button" class="btn ghost" onclick={() => (show = false)}>{tt('common.cancel')}</button></div>
    </form>
  {/if}

  <div class="seg" role="tablist" aria-label={tt('flags.state')} style="align-self:flex-start">
    {#each ['open', 'resolved', 'dismissed'] as s (s)}<button role="tab" aria-selected={tab === s} onclick={() => (tab = s)}>{tt(`flags.s.${s}`)}</button>{/each}
  </div>
  {#if err && !show}<p class="t-err" role="alert">{err}</p>{/if}

  {#if !flags}<Skeleton w="100%" h="90px" r="12px" />
  {:else if !flags.length}
    <div class="empty glass"><span class="ico"><Icon name={tab === 'open' ? 'check-check' : 'flag'} size={22} /></span><h3>{tt(`flags.empty.${tab}`)}</h3><p>{tt('flags.empty_hint')}</p></div>
  {:else}
    <ul class="t-list fl">
      {#each flags as f (f.id)}
        <li class="glass">
          <div class="t-bar"><span class="chip wait"><Icon name="flag" size={12} />{tt(`flags.k.${f.kind}`)}</span><b>{name(f.entrant_id)}</b>
            <span class="faint">{tt('flags.by', { n: f.raised_by_name ?? '–' })} · {dayTime(f.created_at)}</span>
            {#if f.commit_id}<span class="chip">{tt('flags.commit', { id: f.commit_id })}</span>{/if}</div>
          <p class="detail">{f.detail}</p>
          {#if f.decision}<p class="t-info"><b>{tt('flags.decision')}</b> {f.decision}</p>{/if}
          {#if f.state === 'open' && teacher}
            <div class="t-bar"><button class="btn sm primary" onclick={() => (ask = { f, dismiss: false })}><Icon name="check" size={14} />{tt('flags.resolve')}</button>
              <button class="btn sm" onclick={() => (ask = { f, dismiss: true })}>{tt('flags.dismiss')}</button></div>
          {/if}
        </li>
      {/each}
    </ul>
  {/if}
</div>

{#if ask}
  <Confirm title={tt(ask.dismiss ? 'flags.dismiss' : 'flags.resolve')} text={tt(ask.dismiss ? 'flags.dismiss_text' : 'flags.resolve_text')} reason
    run={async (v) => { await tapi.post(`/api/flags/${ask!.f.id}/resolve`, { decision: v.reason, dismiss: ask!.dismiss }); toast(tt('flags.done')); await load(); }} onclose={() => (ask = null)} />
{/if}

<style>
  .fm { gap: 12px; } textarea.input { resize: vertical; } small { color: var(--t3); }
  .fl > li { flex-direction: column; align-items: stretch; gap: 8px; padding: 12px 14px; } .detail { white-space: pre-wrap; word-break: break-word; }
</style>
