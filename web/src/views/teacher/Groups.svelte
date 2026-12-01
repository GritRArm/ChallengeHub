<!--
  Groups.svelte
  Shows: Groups of one challenge: approve or reject proposals, move/remove members, set the leader; make groups by hand, auto-balance with a preview, CSV import with a row error report, copy from another challenge; ungrouped students; per-member adjustment in final review; grade export.
  API data: GET/POST /api/challenges/<slug>/groups, /groups/auto, /groups/import, /groups/copy, GET /ungrouped, POST /api/groups/<id>/decide|leader|remove-member|move, POST /api/challenges/<slug>/adjustments, GET /api/challenges/<slug>/export.csv.
-->
<script lang="ts">
  import { untrack } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import Confirm from '../../lib/components/teacher/Confirm.svelte';
  import Skeleton from '../../lib/components/Skeleton.svelte';
  import { link } from '../../lib/router.svelte';
  import { session } from '../../lib/session.svelte';
  import { tt } from '../../lib/teacherTexts.svelte';
  import { tapi, challenge, errText, TErr, type Chal } from '../../lib/api/teacher';
  import { toast } from '../../lib/toast.svelte';

  let { slug }: { slug: string } = $props();
  let ch = $state<Chal | null>(null);
  let groups = $state<any[] | null>(null);
  let ungrouped = $state<{ id: number; nickname: string }[]>([]);
  let small = $state<string[]>([]);
  let err = $state('');
  let tool = $state<'hand' | 'auto' | 'csv' | 'copy'>('hand');
  let ask = $state<null | { kind: 'reject' | 'remove' | 'move' | 'adjust'; g: any; m?: any }>(null);
  let moveTo = $state(0);
  let adj = $state({ points: '0', note: '' });

  // by hand
  let hand = $state<{ name: string; members: number[]; leader: number }>({ name: '', members: [], leader: 0 });
  let handErr = $state('');
  // auto
  let auto = $state<{ size: number; seed: number; rebuild: boolean }>({ size: 3, seed: 1, rebuild: false });
  let preview = $state<any>(null);
  let autoErr = $state('');
  // csv
  let csv = $state('group,login,leader\n');
  let csvRes = $state<any>(null);
  // copy
  let from = $state('');

  const isGroup = $derived(ch?.mode === 'group');
  const finalReview = $derived(ch && ['final_review', 'finalized'].includes(ch.state));
  const others = $derived(session.challenges.filter((c) => c.slug !== slug && c.mode === 'group'));

  async function load() {
    err = '';
    try {
      ch = await challenge(slug, true);
      if (ch.mode !== 'group') { groups = []; return; }
      const [g, u] = await Promise.all([tapi.get(`/api/challenges/${slug}/groups`), tapi.get(`/api/challenges/${slug}/ungrouped`)]);
      groups = g.groups; ungrouped = u.students; small = u.small_groups;
      const s = ch.settings; auto.size = Math.min(s.group_max ?? 4, Math.max(s.group_min ?? 2, auto.size));
    } catch (e) { err = errText(e); groups = []; }
  }
  $effect(() => { untrack(() => { void load(); }); });

  const active = (g: any) => g.members.filter((m: any) => m.state === 'active');
  const tone = (s: string) => (s === 'approved' ? 'ok' : s === 'pending' ? 'wait' : 'grey');
  const nick = (id: number) => ungrouped.find((u) => u.id === id)?.nickname ?? `#${id}`;
  const toggleMember = (id: number) => { hand.members = hand.members.includes(id) ? hand.members.filter((x) => x !== id) : [...hand.members, id]; if (hand.leader && !hand.members.includes(hand.leader)) hand.leader = 0; };

  async function createHand(e: Event) {
    e.preventDefault(); handErr = '';
    try {
      await tapi.post(`/api/challenges/${slug}/groups`, { name: hand.name, members: hand.members, leader: hand.leader || hand.members[0] });
      toast(tt('groups.created')); hand = { name: '', members: [], leader: 0 }; await load();
    } catch (x) { handErr = errText(x); }
  }
  async function doAuto(previewOnly: boolean) {
    autoErr = '';
    try {
      const r = await tapi.post(`/api/challenges/${slug}/groups/auto`, { size: auto.size, seed: auto.seed, preview: previewOnly, rebuild: auto.rebuild });
      if (previewOnly) preview = r; else { preview = null; toast(tt('groups.auto_done', { n: r.groups.length })); await load(); }
    } catch (x) { autoErr = errText(x); }
  }
  async function doCsv() {
    csvRes = null;
    try { csvRes = await tapi.post(`/api/challenges/${slug}/groups/import`, { csv }); if (csvRes.ok) { toast(tt('groups.csv_done', { n: csvRes.groups.length })); await load(); } }
    catch (x) { csvRes = { ok: false, errors: [{ error: x instanceof TErr ? x.code : 'server' }] }; }
  }
  async function readCsv(f?: File) { if (f) csv = await f.text(); }
  async function doCopy() {
    try { const r = await tapi.post(`/api/challenges/${slug}/groups/copy`, { from }); toast(tt('groups.copied', { n: r.created.length })); await load(); } catch (x) { err = errText(x); }
  }
  async function approve(g: any) { try { await tapi.post(`/api/groups/${g.id}/decide`, { approve: true }); toast(tt('groups.approved')); await load(); } catch (x) { err = errText(x); } }
  async function leader(g: any, uid: number) { try { await tapi.post(`/api/groups/${g.id}/leader`, { user_id: uid }); await load(); } catch (x) { err = errText(x); } }
  const rowErr = (e: any) => (e.row ? tt('groups.row_error', { row: e.row, what: tt(`groups.csv.${e.error}`) }) : e.group ? tt('groups.group_error', { group: e.group, what: tt(`groups.csv.${e.error}`) }) : tt(`errors.${e.error}`, { min: e.min ?? '', max: e.max ?? '' }));
</script>

<div class="page">
  <div class="page-head">
    <h1>{tt('groups.title')}</h1>
    {#if ch}<span class="chip">{ch.title}</span>{/if}
    <span class="spacer"></span>
    {#if isGroup}<a class="btn sm t-link" href="/api/challenges/{slug}/export.csv" download><Icon name="download" size={14} />{tt('groups.export')}</a>{/if}
  </div>
  {#if err}<p class="t-err" role="alert">{err}</p>{/if}

  {#if !ch || !groups}
    <Skeleton w="100%" h="220px" r="16px" />
  {:else if !isGroup}
    <div class="empty glass"><span class="ico"><Icon name="users" size={22} /></span><h3>{tt('groups.individual')}</h3><p>{tt('groups.individual_hint')}</p>
      <a class="btn t-link" href="/c/{slug}/control" use:link>{tt('groups.open_control')}</a></div>
  {:else}
    {#if small.length}<p class="t-warn"><Icon name="triangle-exclamation-point" size={14} /> {tt('groups.small', { names: small.join(', ') })}</p>{/if}
    <div class="lay">
      <div class="gl">
        {#if !groups.length}
          <div class="empty glass"><span class="ico"><Icon name="users-round" size={22} /></span><h3>{tt('groups.empty')}</h3><p>{tt('groups.empty_hint')}</p></div>
        {/if}
        {#each groups as g (g.id)}
          {@const ms = active(g)}
          <section class="t-card glass">
            <header>
              <h2>{g.name}</h2><span class="chip {tone(g.status)}">{tt(`groups.s.${g.status}`)}</span>
              <span class="faint num">{tt(ms.length === 1 ? 'groups.member_1' : 'groups.members_n', { n: ms.length })}</span><span class="spacer"></span>
              {#if g.status === 'pending'}
                <button class="btn sm primary" onclick={() => approve(g)}><Icon name="check" size={14} />{tt('groups.approve')}</button>
                <button class="btn sm" onclick={() => (ask = { kind: 'reject', g })}>{tt('groups.reject')}</button>
              {/if}
            </header>
            {#if g.reject_reason}<p class="t-note">{tt('groups.reason', { r: g.reject_reason })}</p>{/if}
            <ul class="t-list">
              {#each g.members.filter((m: any) => m.state !== 'left') as m (m.user_id)}
                <li>
                  <span class="grow ellipsis">{#if m.user_id === g.leader_user_id}<Icon name="crown" size={13} />{/if} {m.nickname}{#if m.state === 'invited'} <span class="chip wait">{tt('groups.invited')}</span>{/if}</span>
                  {#if finalReview}<button class="btn sm ghost" onclick={() => { adj = { points: '0', note: '' }; ask = { kind: 'adjust', g, m }; }}><Icon name="scale" size={13} />{tt('groups.adjust')}</button>{/if}
                  {#if m.user_id !== g.leader_user_id && m.state === 'active'}<button class="icon-btn s" onclick={() => leader(g, m.user_id)} aria-label={tt('groups.make_leader', { n: m.nickname })} data-tip={tt('groups.make_leader', { n: m.nickname })}><Icon name="crown" size={15} /></button>{/if}
                  {#if groups.filter((x) => x.id !== g.id && x.status === 'approved').length}<button class="icon-btn s" onclick={() => { moveTo = groups!.find((x) => x.id !== g.id && x.status === 'approved')!.id; ask = { kind: 'move', g, m }; }} aria-label={tt('groups.move', { n: m.nickname })} data-tip={tt('groups.move', { n: m.nickname })}><Icon name="arrow-left-right" size={15} /></button>{/if}
                  <button class="icon-btn s" onclick={() => (ask = { kind: 'remove', g, m })} aria-label={tt('groups.remove', { n: m.nickname })} data-tip={tt('groups.remove', { n: m.nickname })}><Icon name="user-x" size={15} /></button>
                </li>
              {/each}
            </ul>
          </section>
        {/each}
      </div>

      <aside class="side">
        <section class="t-card glass">
          <header><span class="t-ico"><Icon name="user" size={16} /></span><h2>{tt('groups.ungrouped')}</h2><span class="num faint">{ungrouped.length}</span></header>
          {#if ungrouped.length}<div class="t-chips">{#each ungrouped as u (u.id)}<span class="chip">{u.nickname}</span>{/each}</div>
          {:else}<p class="t-note"><Icon name="check" size={14} /> {tt('groups.nobody_left')}</p>{/if}
        </section>

        <section class="t-card glass">
          <header><span class="t-ico"><Icon name="plus" size={16} /></span><h2>{tt('groups.make')}</h2></header>
          <div class="seg" role="tablist" aria-label={tt('groups.make')}>
            {#each ['hand', 'auto', 'csv', 'copy'] as k (k)}<button role="tab" aria-selected={tool === k} onclick={() => (tool = k as typeof tool)}>{tt(`groups.tool.${k}`)}</button>{/each}
          </div>

          {#if tool === 'hand'}
            <form class="f" onsubmit={createHand}>
              <div class="t-fld"><label for="g-name">{tt('groups.name')}</label><input id="g-name" class="input" bind:value={hand.name} autocomplete="off" /></div>
              <div class="t-fld"><span class="lbl">{tt('groups.pick', { n: hand.members.length })}</span>
                <div class="t-chips pickers">
                  {#each ungrouped as u (u.id)}<button type="button" class="chip pk" class:accent={hand.members.includes(u.id)} aria-pressed={hand.members.includes(u.id)} onclick={() => toggleMember(u.id)}>{u.nickname}</button>{/each}
                  {#if !ungrouped.length}<span class="faint">{tt('groups.nobody_left')}</span>{/if}
                </div></div>
              {#if hand.members.length}
                <div class="t-fld"><label for="g-lead">{tt('groups.leader')}</label>
                  <select id="g-lead" class="input" bind:value={hand.leader}>{#each hand.members as id (id)}<option value={id}>{nick(id)}</option>{/each}</select></div>
              {/if}
              {#if handErr}<p class="t-err" role="alert">{handErr}</p>{/if}
              <button class="btn primary" disabled={!hand.name.trim() || !hand.members.length}>{tt('groups.create')}</button>
            </form>
          {:else if tool === 'auto'}
            <div class="t-row2">
              <div class="t-fld"><label for="a-size">{tt('groups.size')}</label><input id="a-size" class="input num" type="number" min={ch.settings.group_min} max={ch.settings.group_max} bind:value={auto.size} /></div>
              <div class="t-fld"><label for="a-seed">{tt('groups.seed')}</label><input id="a-seed" class="input num" type="number" bind:value={auto.seed} /></div>
            </div>
            {#if ch.state === 'draft'}<label class="chk"><input type="checkbox" bind:checked={auto.rebuild} />{tt('groups.rebuild')}</label>{/if}
            {#if autoErr}<p class="t-err" role="alert">{autoErr}</p>{/if}
            <div class="t-bar"><button class="btn" onclick={() => doAuto(true)}><Icon name="eye" size={15} />{tt('groups.preview')}</button>
              <button class="btn primary" disabled={!preview?.groups?.length} onclick={() => doAuto(false)}><Icon name="check" size={15} />{tt('groups.apply')}</button></div>
            {#if preview}
              {#if !preview.groups.length}<p class="t-note">{tt('groups.preview_none')}</p>{/if}
              <ul class="t-list">{#each preview.groups as pg, i (i)}<li><b class="num">{i + 1}</b><span class="grow">{pg.map((p: any) => p.nickname).join(', ')}</span><span class="faint num">{pg.length}</span></li>{/each}</ul>
              {#if preview.left_over.length}<p class="t-warn">{tt('groups.left_over', { names: preview.left_over.map((p: any) => p.nickname).join(', ') })}</p>{/if}
            {/if}
          {:else if tool === 'csv'}
            <p class="t-note">{tt('groups.csv_hint')}</p>
            <textarea class="input mono" rows="6" bind:value={csv} aria-label={tt('groups.tool.csv')} spellcheck="false"></textarea>
            <div class="t-bar"><label class="btn sm"><Icon name="upload" size={14} />{tt('groups.csv_file')}<input type="file" accept=".csv,text/csv" hidden onchange={(e) => readCsv(e.currentTarget.files?.[0])} /></label>
              <button class="btn primary" onclick={doCsv}>{tt('groups.csv_import')}</button></div>
            {#if csvRes && !csvRes.ok}<div class="t-err" role="alert"><b>{tt('groups.csv_errors', { n: csvRes.errors.length })}</b><ul class="w">{#each csvRes.errors as e, i (i)}<li>{rowErr(e)}</li>{/each}</ul></div>{/if}
          {:else}
            {#if others.length}
              <div class="t-fld"><label for="c-from">{tt('groups.copy_from')}</label><select id="c-from" class="input" bind:value={from}><option value="" disabled>–</option>{#each others as c (c.slug)}<option value={c.slug}>{c.title}</option>{/each}</select></div>
              <button class="btn primary" disabled={!from} onclick={doCopy}><Icon name="copy-plus" size={15} />{tt('groups.copy')}</button>
            {:else}<p class="t-note">{tt('groups.copy_none')}</p>{/if}
          {/if}
        </section>
      </aside>
    </div>
  {/if}
</div>

{#if ask?.kind === 'reject'}
  <Confirm title={tt('groups.reject')} text={tt('groups.reject_text', { n: ask.g.name })} reason danger run={async (v) => { await tapi.post(`/api/groups/${ask!.g.id}/decide`, { approve: false, reason: v.reason }); await load(); }} onclose={() => (ask = null)} />
{:else if ask?.kind === 'remove'}
  <Confirm title={tt('groups.remove', { n: ask.m.nickname })} text={tt('groups.remove_text')} reason danger run={async (v) => { await tapi.post(`/api/groups/${ask!.g.id}/remove-member`, { user_id: ask!.m.user_id, reason: v.reason }); await load(); }} onclose={() => (ask = null)} />
{:else if ask?.kind === 'move'}
  <Confirm title={tt('groups.move', { n: ask.m.nickname })} text={tt('groups.move_text')} run={async () => { await tapi.post(`/api/groups/${ask!.g.id}/move`, { user_id: ask!.m.user_id, to: Number(moveTo) }); await load(); }} onclose={() => (ask = null)}>
    <div class="t-fld"><label for="mv">{tt('groups.move_to')}</label><select id="mv" class="input" bind:value={moveTo}>{#each groups?.filter((x) => x.id !== ask!.g.id && x.status === 'approved') ?? [] as x (x.id)}<option value={x.id}>{x.name}</option>{/each}</select></div>
  </Confirm>
{:else if ask?.kind === 'adjust'}
  <Confirm title={tt('groups.adjust_title', { n: ask.m.nickname })} text={tt('groups.adjust_text')} run={async () => { await tapi.post(`/api/challenges/${slug}/adjustments`, { user_id: ask!.m.user_id, points: Number(adj.points), note: adj.note }); toast(tt('groups.adjusted')); }} onclose={() => (ask = null)}>
    <div class="t-row2">
      <div class="t-fld"><label for="ad-p">{tt('groups.points')}</label><input id="ad-p" class="input num" type="number" min="-100" max="100" step="0.5" bind:value={adj.points} /></div>
      <div class="t-fld"><label for="ad-n">{tt('groups.note')}</label><input id="ad-n" class="input" bind:value={adj.note} /></div>
    </div>
  </Confirm>
{/if}

<style>
  .lay { display: grid; grid-template-columns: minmax(0, 1fr) 380px; gap: 14px; align-items: start; } .gl, .side { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
  .f { display: flex; flex-direction: column; gap: 10px; } .pickers { max-height: 180px; overflow: auto; } .pk { cursor: pointer; font: inherit; font-size: 0.78rem; font-weight: 600; }
  .chk { display: inline-flex; align-items: center; gap: 6px; color: var(--t2); font-size: 0.9rem; } .chk input { accent-color: var(--accent-3); }
  textarea.input { resize: vertical; font-family: var(--font-mono); font-size: 0.86rem; } .w { margin: 4px 0 0; padding-left: 1.1rem; }
  .icon-btn.s { width: 28px; height: 28px; }
  @media (max-width: 1000px) { .lay { grid-template-columns: minmax(0, 1fr); } }
</style>
