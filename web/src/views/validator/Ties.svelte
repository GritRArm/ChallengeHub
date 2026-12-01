<!--
  Ties.svelte
  Shows: Tie-break override (is this pair of models the same or different?) and "make the code public" after the challenge is finalized.
  API data: GET /api/challenges/<slug>/board (rows with model_hash and chips), POST /api/challenges/<slug>/tiebreak-override, POST /api/challenges/<slug>/code-public.
-->
<script lang="ts">
  import { untrack } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import SectionTabs from '../../lib/components/teacher/SectionTabs.svelte';
  import Confirm from '../../lib/components/teacher/Confirm.svelte';
  import Skeleton from '../../lib/components/Skeleton.svelte';
  import { tt } from '../../lib/teacherTexts.svelte';
  import { tapi, challenge, errText, type Chal } from '../../lib/api/teacher';
  import { toast } from '../../lib/toast.svelte';

  let { slug }: { slug: string } = $props();
  let ch = $state<Chal | null>(null);
  let rows = $state<any[] | null>(null);
  let a = $state(0), b = $state(0);
  let decision = $state<'same' | 'different'>('same');
  let ask = $state(false);
  let pub = $state<boolean | null>(null);
  let err = $state('');

  async function load() {
    try {
      ch = await challenge(slug, true);
      rows = (await tapi.get(`/api/challenges/${slug}/board`)).rows.filter((r: any) => r.kind !== 'baseline' && r.model_hash);
    } catch (e) { err = errText(e); rows = []; }
  }
  $effect(() => { untrack(() => { void load(); }); });
  const hash = (id: number) => rows?.find((r) => r.entrant_id === id)?.model_hash as string | undefined;
  const nm = (id: number) => rows?.find((r) => r.entrant_id === id)?.entrant?.name ?? `#${id}`;
  const decides = $derived((rows ?? []).filter((r) => r.chips.some((c: any) => c.kind === 'teacher_decides')));
  const ok = $derived(a && b && a !== b && hash(a) && hash(b));
  const done = $derived(ch ? ['finalized', 'archived'].includes(ch.state) : false);
  async function setPublic(v: boolean) {
    err = '';
    try { await tapi.post(`/api/challenges/${slug}/code-public`, { public: v }); pub = v; toast(tt(v ? 'ties.now_public' : 'ties.now_private')); } catch (e) { err = errText(e); }
  }
</script>

<div class="page">
  <SectionTabs area="validate" {slug} active="ties" />
  {#if err}<p class="t-err" role="alert">{err}</p>{/if}
  {#if !rows}<Skeleton w="100%" h="160px" r="12px" />{:else}
    <section class="t-card glass">
      <header><span class="t-ico"><Icon name="scale" size={16} /></span><h2>{tt('ties.title')}</h2></header>
      <p class="t-note">{tt('ties.hint')}</p>
      {#if decides.length}<div class="t-warn"><b>{tt('ties.waiting')}</b> {decides.map((r) => r.entrant?.name).join(', ')}</div>{/if}
      {#if rows.length < 2}
        <p class="t-info">{tt('ties.need_two')}</p>
      {:else}
        <div class="t-row2">
          <div class="t-fld"><label for="t-a">{tt('ties.a')}</label><select id="t-a" class="input" bind:value={a}><option value={0}>–</option>{#each rows as r (r.entrant_id)}<option value={r.entrant_id}>{r.entrant?.name}</option>{/each}</select></div>
          <div class="t-fld"><label for="t-b">{tt('ties.b')}</label><select id="t-b" class="input" bind:value={b}><option value={0}>–</option>{#each rows as r (r.entrant_id)}<option value={r.entrant_id}>{r.entrant?.name}</option>{/each}</select></div>
        </div>
        <div class="seg" role="radiogroup" aria-label={tt('ties.decision')} style="align-self:flex-start">
          {#each ['same', 'different'] as d (d)}<button role="radio" aria-checked={decision === d} onclick={() => (decision = d as typeof decision)}>{tt(`ties.d.${d}`)}</button>{/each}
        </div>
        <div class="t-bar"><button class="btn primary" disabled={!ok} onclick={() => (ask = true)}><Icon name="gavel" size={15} />{tt('ties.set')}</button></div>
      {/if}
    </section>

    <section class="t-card glass">
      <header><span class="t-ico"><Icon name="eye" size={16} /></span><h2>{tt('ties.public')}</h2></header>
      <p class="t-note">{tt('ties.public_hint')}</p>
      {#if !done}<p class="t-info"><Icon name="lock" size={14} /> {tt('ties.public_wait')}</p>{/if}
      <div class="t-bar"><button class="btn primary" disabled={!done} onclick={() => setPublic(true)}><Icon name="eye" size={15} />{tt('ties.make_public')}</button>
        <button class="btn" disabled={!done} onclick={() => setPublic(false)}><Icon name="eye-off" size={15} />{tt('ties.make_private')}</button>
        {#if pub !== null}<span class="chip {pub ? 'ok' : 'grey'}">{tt(pub ? 'ties.is_public' : 'ties.is_private')}</span>{/if}</div>
    </section>
  {/if}
</div>
{#if ask}
  <Confirm title={tt('ties.set')} text={tt('ties.confirm', { a: nm(a), b: nm(b), d: tt(`ties.d.${decision}`) })} reason
    run={async (v) => { await tapi.post(`/api/challenges/${slug}/tiebreak-override`, { a_hash: hash(a), b_hash: hash(b), decision, reason: v.reason }); toast(tt('ties.saved')); await load(); }} onclose={() => (ask = false)} />
{/if}
