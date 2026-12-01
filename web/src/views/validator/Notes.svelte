<!--
  Notes.svelte
  Shows: Mentor comments for one entrant: read what was written so far and add a note (optionally tied to one eval). The entrant's members are notified.
  API data: GET/POST /api/challenges/<slug>/comments (entrant=, entrant_id, body, eval_id), GET /api/challenges/<slug>/entrants.
-->
<script lang="ts">
  import { untrack } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import Avatar from '../../lib/components/Avatar.svelte';
  import SectionTabs from '../../lib/components/teacher/SectionTabs.svelte';
  import Skeleton from '../../lib/components/Skeleton.svelte';
  import { setQuery } from '../../lib/router.svelte';
  import { tt } from '../../lib/teacherTexts.svelte';
  import { tapi, errText } from '../../lib/api/teacher';
  import { dayTime } from '../../lib/format';
  import { toast } from '../../lib/toast.svelte';

  let { slug, query }: { slug: string; query: URLSearchParams } = $props();
  let ents = $state<any[]>([]);
  let notes = $state<any[] | null>(null);
  let body = $state('');
  let err = $state('');
  let busy = $state(false);
  const eid = $derived(Number(query.get('e')) || 0);
  $effect(() => { untrack(() => { void tapi.get(`/api/challenges/${slug}/entrants`).then((r) => (ents = r.entrants.filter((e: any) => e.kind !== 'baseline'))).catch((e) => (err = errText(e))); }); });
  $effect(() => {
    const id = eid; notes = null;
    if (!id) return;
    untrack(() => { void tapi.get(`/api/challenges/${slug}/comments?entrant=${id}`).then((r) => (notes = r.comments)).catch((e) => { err = errText(e); notes = []; }); });
  });
  async function send(e: Event) {
    e.preventDefault(); busy = true; err = '';
    try {
      await tapi.post(`/api/challenges/${slug}/comments`, { entrant_id: eid, body });
      body = ''; toast(tt('notes.sent'));
      notes = (await tapi.get(`/api/challenges/${slug}/comments?entrant=${eid}`)).comments;
    } catch (x) { err = errText(x); } finally { busy = false; }
  }
</script>

<div class="page">
  <SectionTabs area="validate" {slug} active="notes" />
  <div class="t-bar">
    <label for="n-e" class="sr">{tt('notes.who')}</label>
    <select id="n-e" class="input" style="max-width:22rem" value={eid} onchange={(e) => setQuery('e', e.currentTarget.value === '0' ? null : e.currentTarget.value)}>
      <option value={0}>{tt('notes.pick')}</option>{#each ents as e (e.id)}<option value={e.id}>{e.name}</option>{/each}
    </select>
  </div>
  {#if err}<p class="t-err" role="alert">{err}</p>{/if}
  {#if !eid}
    <div class="empty glass"><span class="ico"><Icon name="message-circle" size={22} /></span><h3>{tt('notes.pick_title')}</h3><p>{tt('notes.pick_hint')}</p></div>
  {:else}
    <form class="t-card glass" onsubmit={send}>
      <div class="t-fld"><label for="n-b">{tt('notes.write')}</label><textarea id="n-b" class="input" rows="3" bind:value={body} maxlength="4000" placeholder={tt('notes.ph')}></textarea><small>{tt('notes.visible')}</small></div>
      <div class="t-bar"><button class="btn primary" disabled={!body.trim() || busy}><Icon name="send" size={15} />{tt('notes.send')}</button><span class="faint num">{body.length}/4000</span></div>
    </form>
    {#if !notes}<Skeleton w="100%" h="80px" r="12px" />
    {:else if !notes.length}<p class="t-note">{tt('notes.none')}</p>
    {:else}
      <ul class="t-list nl">{#each [...notes].reverse() as n (n.id)}
        <li class="glass"><div class="t-bar"><Avatar name={n.author ?? '?'} size={24} /><b>{n.author}</b><span class="faint">{dayTime(n.created_at)}</span>{#if n.eval_id}<span class="chip">{tt('notes.eval', { n: n.eval_id })}</span>{/if}</div><p class="body">{n.body}</p></li>
      {/each}</ul>
    {/if}
  {/if}
</div>

<style> textarea.input { resize: vertical; } small { color: var(--t3); } .nl > li { flex-direction: column; align-items: stretch; gap: 6px; padding: 12px 14px; } .body { white-space: pre-wrap; word-break: break-word; } </style>
