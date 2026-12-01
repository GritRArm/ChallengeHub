<!--
  Code.svelte
  Shows: Pick an entrant, see their commits, open miner.py with line numbers and hidden-character badges; .onnx files show size and hash only.
  API data: GET /api/challenges/<slug>/entrants, GET /api/challenges/<slug>/commits?entrant=, GET /api/commits/<id>/files/<path>.
-->
<script lang="ts">
  import { untrack } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import Avatar from '../../lib/components/Avatar.svelte';
  import CopyBtn from '../../lib/components/CopyBtn.svelte';
  import SectionTabs from '../../lib/components/teacher/SectionTabs.svelte';
  import CodeView from '../../lib/components/teacher/CodeView.svelte';
  import Skeleton from '../../lib/components/Skeleton.svelte';
  import { link, setQuery } from '../../lib/router.svelte';
  import { tt, bytes } from '../../lib/teacherTexts.svelte';
  import { tapi, errText } from '../../lib/api/teacher';
  import { dayTime } from '../../lib/format';
  import Confirm from '../../lib/components/teacher/Confirm.svelte';
  import { session } from '../../lib/session.svelte';
  import { toast } from '../../lib/toast.svelte';

  let { slug, query }: { slug: string; query: URLSearchParams } = $props();
  let ents = $state<any[] | null>(null);
  let commits = $state<any[] | null>(null);
  // C-40: the teacher invalidates a commit — its evals are flagged; policy "zero" (cheating) or "exclude" (not counted)
  const teacher = $derived(session.me?.role === 'teacher');
  let inv = $state<{ c: any; policy: 'zero' | 'exclude' } | null>(null);
  async function reloadCommits() { commits = (await tapi.get(`/api/challenges/${slug}/commits?entrant=${eid}`)).commits; }
  let err = $state('');
  let open = $state<null | { commit: any; path: string; text?: string; meta?: any }>(null);
  let loadingFile = $state(false);
  const eid = $derived(Number(query.get('e')) || 0);
  const ent = $derived(ents?.find((e) => e.id === eid));

  $effect(() => { untrack(() => { void tapi.get(`/api/challenges/${slug}/entrants`).then((r) => (ents = r.entrants.filter((e: any) => e.kind !== 'baseline' || true))).catch((e) => { err = errText(e); ents = []; }); }); });
  $effect(() => {
    const id = eid; open = null; commits = null;
    if (!id) return;
    untrack(() => { void tapi.get(`/api/challenges/${slug}/commits?entrant=${id}`).then((r) => (commits = r.commits)).catch((e) => { err = errText(e); commits = []; }); });
  });
  async function show(c: any, f: any) {
    loadingFile = true; err = ''; open = { commit: c, path: f.path };
    try {
      const url = `/api/commits/${c.id}/files/${f.path.split('/').map(encodeURIComponent).join('/')}`;
      if (f.path.toLowerCase().endsWith('.onnx')) open = { commit: c, path: f.path, meta: await tapi.get(url) };
      else open = { commit: c, path: f.path, text: await tapi.text(url) };
    } catch (e) { err = errText(e); open = null; } finally { loadingFile = false; }
  }
  const tone = (s: string) => (s === 'active' ? 'ok' : s === 'failed' || s === 'rejected' ? 'fault' : 'grey');
</script>

<div class="page">
  <SectionTabs area="validate" {slug} active="code" />
  {#if err}<p class="t-err" role="alert">{err}</p>{/if}
  <div class="lay">
    <aside class="t-card glass el" aria-label={tt('code.entrants')}>
      <header><h2>{tt('code.entrants')}</h2>{#if ents}<span class="faint num">{ents.length}</span>{/if}</header>
      {#if !ents}<Skeleton w="100%" h="40px" r="8px" /><Skeleton w="100%" h="40px" r="8px" />
      {:else if !ents.length}<p class="t-note">{tt('code.no_entrants')}</p>
      {:else}
        <ul class="t-list">
          {#each ents as e (e.id)}
            <li class:on={e.id === eid}><button class="pk" onclick={() => setQuery('e', String(e.id))} aria-pressed={e.id === eid}><Avatar name={e.name} src={e.avatar} size={26} /><span class="ellipsis">{e.name}</span></button>
              {#if e.status !== 'active'}<span class="chip grey">{tt(`entrants.s.${e.status}`)}</span>{/if}</li>
          {/each}
        </ul>
      {/if}
    </aside>

    <div class="main">
      {#if !eid}
        <div class="empty glass"><span class="ico"><Icon name="file-code" size={22} /></span><h3>{tt('code.pick')}</h3><p>{tt('code.pick_hint')}</p></div>
      {:else if !commits}<Skeleton w="100%" h="160px" r="12px" />
      {:else if !commits.length}
        <div class="empty glass"><span class="ico"><Icon name="git-commit-horizontal" size={22} /></span><h3>{tt('code.no_commits')}</h3><p>{tt('code.no_commits_hint')}</p></div>
      {:else}
        <div class="t-bar"><h2>{ent?.name}</h2><span class="spacer"></span>
          <a class="btn sm t-link" href="/c/{slug}/validate/flags?e={eid}" use:link><Icon name="flag" size={14} />{tt('code.raise')}</a>
          <a class="btn sm t-link" href="/c/{slug}/validate/notes?e={eid}" use:link><Icon name="message-circle" size={14} />{tt('code.note')}</a></div>
        <ul class="t-list cl">
          {#each commits as c (c.id)}
            <li class="cm">
              <div class="t-bar"><b class="t-mono">{c.sha7}</b><CopyBtn text={c.sha} /><span class="chip {tone(c.state)}">{tt(`code.state.${c.state}`)}</span>
                {#if c.source === 'teacher_upload'}<span class="chip accent">{tt('code.source.teacher_upload')}</span>{/if}
                <span class="faint">{dayTime(c.requested_at)}</span>{#if c.message}<span class="faint ellipsis">· {c.message}</span>{/if}
                {#if teacher && ['active', 'superseded', 'final'].includes(c.state)}<span class="spacer"></span>
                  <button class="btn sm ghost" onclick={() => (inv = { c, policy: 'exclude' })}>{tt('code.invalidate_exclude')}</button>
                  <button class="btn sm ghost danger" onclick={() => (inv = { c, policy: 'zero' })}>{tt('code.invalidate_zero')}</button>{/if}</div>
              <div class="t-chips">
                {#each c.files as f (f.path)}
                  <button class="chip file" class:on={open?.commit.id === c.id && open?.path === f.path} onclick={() => show(c, f)}><Icon name={f.path.endsWith('.onnx') ? 'cpu' : 'file-code'} size={12} />{f.path} <span class="faint">{bytes(f.size)}</span></button>
                {/each}
              </div>
            </li>
          {/each}
        </ul>
        {#if loadingFile}<Skeleton w="100%" h="220px" r="12px" />
        {:else if open?.text !== undefined}<CodeView text={open.text} name={open.path} />
        {:else if open?.meta}
          <section class="t-card glass"><header><span class="t-ico"><Icon name="cpu" size={16} /></span><h2 class="t-mono">{open.path}</h2></header>
            <p class="t-note">{tt('code.binary')}</p>
            <div class="t-tiles"><div class="t-tile"><b class="sm">{bytes(open.meta.size)}</b><span>{tt('code.size')}</span></div></div>
            <div class="t-bar"><span class="faint">SHA-256</span><code class="t-mono">{open.meta.sha256}</code><CopyBtn text={open.meta.sha256} /></div></section>
        {/if}
      {/if}
    </div>
  </div>
</div>

{#if inv}
  <Confirm title={tt(`code.invalidate_${inv.policy}`)} text={tt(`code.invalidate_text_${inv.policy}`, { sha: inv.c.sha7 })} reason danger
    run={async (v) => { await tapi.post(`/api/commits/${inv!.c.id}/invalidate`, { reason: v.reason, policy: inv!.policy }); toast(tt('code.invalidated')); await reloadCommits(); }}
    onclose={() => (inv = null)} />
{/if}

<style>
  .lay { display: grid; grid-template-columns: 260px minmax(0, 1fr); gap: 14px; align-items: start; } .main { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
  .el { position: sticky; top: calc(var(--header-h) + 8px); max-height: calc(100dvh - var(--header-h) - 24px); overflow: auto; } .el .t-list > li { padding: 4px 6px; flex-wrap: nowrap; } .el li.on { border-color: var(--accent-3); background: var(--accent-1); }
  .pk { all: unset; cursor: pointer; display: flex; align-items: center; gap: 8px; flex: 1; min-width: 0; padding: 3px; border-radius: 6px; } .pk:focus-visible { outline: 2px solid var(--accent-3); }
  .cm { flex-direction: column; align-items: stretch; gap: 8px; } .file { cursor: pointer; font: inherit; font-size: 0.78rem; font-weight: 600; } .file.on { background: var(--accent-1); border-color: var(--accent-3); color: var(--t1); }
  @media (max-width: 900px) { .lay { grid-template-columns: minmax(0, 1fr); } .el { position: static; max-height: 220px; } }
</style>
