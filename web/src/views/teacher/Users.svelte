<!--
  Users.svelte
  Shows: People: pending sign-ups first (approve with a role, reject with a reason, Gogs verified tick, possible-duplicate chip), then everyone with disable/enable, reset password (temporary password shown once), change role, remove, avatar reset, unlink Gogs (own password again; the row then shows "Gogs unlinked").
  API data: GET /api/users?status=&q=, GET /api/classes, POST /api/users/<id>/approve|reject|disable|enable|reset-password|role|remove|avatar-reset, POST /api/users/<id>/gogs-unlink {password}.
-->
<script lang="ts">
  import { untrack } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import Avatar from '../../lib/components/Avatar.svelte';
  import Modal from '../../lib/components/Modal.svelte';
  import CopyBtn from '../../lib/components/CopyBtn.svelte';
  import Popover from '../../shell/Popover.svelte';
  import SectionTabs from '../../lib/components/teacher/SectionTabs.svelte';
  import Confirm from '../../lib/components/teacher/Confirm.svelte';
  import Skeleton from '../../lib/components/Skeleton.svelte';
  import { tt } from '../../lib/teacherTexts.svelte';
  import { tapi, errText } from '../../lib/api/teacher';
  import { toast } from '../../lib/toast.svelte';
  import { ago } from '../../lib/format';

  let { slug }: { slug: string } = $props();
  let filter = $state('pending');
  let q = $state('');
  let users = $state<any[] | null>(null);
  let classes = $state<Record<number, string>>({});
  let err = $state('');
  let ask = $state<null | { kind: string; u: any; role?: string }>(null);
  let temp = $state<null | { u: any; pw: string }>(null);
  let counts = $state({ pending: 0 });
  let roleFor = $state<Record<number, string>>({});
  let picked = false;                                   // the teacher clicked a tab: keep their choice

  async function load() {
    err = '';
    try {
      const qs = new URLSearchParams(); if (filter !== 'all') qs.set('status', filter); if (q.trim()) qs.set('q', q.trim());
      const r = await tapi.get(`/api/users?${qs}`);
      users = r.users;
      if (filter === 'pending') counts.pending = r.users.length;
      // nobody waiting: open on Active instead of an empty list (rehearsal finding), unless the teacher chose a tab
      if (filter === 'pending' && !r.users.length && !picked && !q.trim()) filter = 'active';
    } catch (e) { err = errText(e); users = []; }
  }
  $effect(() => { void filter; void q; untrack(() => { void load(); }); });
  $effect(() => { untrack(() => {
    void tapi.get('/api/classes').then((r) => (classes = Object.fromEntries(r.classes.map((c: any) => [c.id, `${c.cohort} ${c.name}`])))).catch(() => {});
    void tapi.get('/api/users?status=pending').then((r) => (counts.pending = r.users.length)).catch(() => {});
  }); });

  const tone = (s: string) => (s === 'active' ? 'ok' : s === 'pending' ? 'wait' : 'grey');
  async function approve(u: any) {
    try { await tapi.post(`/api/users/${u.id}/approve`, { role: roleFor[u.id] || u.requested_role || 'student' }); toast(tt('users.approved', { n: u.nickname })); await load(); counts.pending = Math.max(0, counts.pending - 1); }
    catch (e) { err = errText(e); }
  }
  async function simple(u: any, path: string, done: string) {
    try { await tapi.post(`/api/users/${u.id}/${path}`); toast(tt(done, { n: u.nickname })); await load(); } catch (e) { err = errText(e); }
  }
  const teacherTarget = (u: any) => u.role === 'teacher';
</script>

<div class="page">
  <SectionTabs area="admin" {slug} active="users" />
  <div class="t-bar">
    <div class="seg" role="tablist" aria-label={tt('users.filter')}>
      {#each ['pending', 'active', 'disabled', 'rejected', 'all'] as s (s)}
        <button role="tab" aria-selected={filter === s} onclick={() => { picked = true; filter = s; }}>{tt(`users.f.${s}`)}{#if s === 'pending' && counts.pending}<span class="chip wait nn num">{counts.pending}</span>{/if}</button>
      {/each}
    </div>
    <input class="input grow" type="search" placeholder={tt('users.search')} bind:value={q} aria-label={tt('users.search')} />
  </div>
  {#if err}<p class="t-err" role="alert">{err}</p>{/if}

  {#if !users}
    <Skeleton w="100%" h="64px" r="12px" /><Skeleton w="100%" h="64px" r="12px" />
  {:else if !users.length}
    <div class="empty glass"><span class="ico"><Icon name={filter === 'pending' ? 'check-check' : 'users'} size={22} /></span><h3>{tt(`users.empty.${filter}`)}</h3><p>{tt(`users.empty_hint.${filter}`)}</p></div>
  {:else}
    <ul class="ul">
      {#each users as u (u.id)}
        <li class="u glass" class:pend={u.status === 'pending'}>
          <Avatar name={u.nickname} src={u.avatar} size={40} />
          <div class="who">
            <div class="n"><b>{u.nickname}</b>
              {#if u.gogs_state === 'verified'}<span class="chip ok" data-tip={tt('users.gogs_ok', { u: u.gogs_user ?? '' })}><Icon name="badge-check" size={12} />{tt('users.gogs')}</span>
              {:else if u.gogs_state === 'unlinked'}<span class="chip grey" data-testid="gogs-unlinked">{tt('users.gogs_unlinked')}</span>
              {:else}<span class="chip grey">{tt('users.gogs_no')}</span>{/if}
              {#if u.possible_duplicate}<span class="chip wait" data-tip={tt('users.dup_hint')}><Icon name="copy" size={12} />{tt('users.dup')}</span>{/if}
              <span class="chip {tone(u.status)}">{tt(`users.s.${u.status}`)}</span>
              <span class="chip">{tt(`role.${u.role}`)}</span>
              {#if u.status === 'pending' && u.requested_role && u.requested_role !== u.role}<span class="chip accent">{tt('users.wants', { r: tt(`role.${u.requested_role}`) })}</span>{/if}
            </div>
            <div class="sub faint">{u.name} · {u.username}{#if u.class_id && classes[u.class_id]} · {classes[u.class_id]}{:else if u.cohort} · {u.cohort}{/if} · {tt('users.joined', { t: ago(u.created_at) })}</div>
          </div>
          <div class="acts">
            {#if u.status === 'pending'}
              <select class="input rs" bind:value={roleFor[u.id]} aria-label={tt('users.role_for', { n: u.nickname })}>
                <option value="">{tt('users.as', { r: tt(`role.${u.requested_role || 'student'}`) })}</option>
                <option value="student">{tt('role.student')}</option><option value="validator">{tt('role.validator')}</option>
              </select>
              <button class="btn sm primary" onclick={() => approve(u)}><Icon name="check" size={14} />{tt('users.approve')}</button>
              <button class="btn sm" onclick={() => (ask = { kind: 'reject', u })}>{tt('users.reject')}</button>
            {:else if u.status === 'disabled'}
              <button class="btn sm" onclick={() => simple(u, 'enable', 'users.enabled')}>{tt('users.enable')}</button>
              <button class="btn sm danger" onclick={() => (ask = { kind: 'remove', u })}>{tt('users.remove')}</button>
            {:else if u.status === 'active'}
              <Popover align="end" label={tt('users.more', { n: u.nickname })}>
                {#snippet trigger()}<span class="btn sm"><Icon name="ellipsis" size={15} />{tt('users.manage')}</span>{/snippet}
                {#snippet children(close)}
                  <button class="mi" onclick={() => { close(); ask = { kind: 'reset', u }; }}><Icon name="key-round" size={14} />{tt('users.reset')}</button>
                  <button class="mi" onclick={() => { close(); ask = { kind: 'role', u, role: u.role === 'validator' ? 'student' : 'validator' }; }}><Icon name="shield" size={14} />{tt('users.change_role')}</button>
                  {#if u.gogs_state === 'verified' || u.gogs_state === 'pending'}<button class="mi" onclick={() => { close(); ask = { kind: 'gogs', u }; }}><Icon name="link-2" size={14} />{tt('users.gogs_unlink')}</button>{/if}
                  {#if u.avatar}<button class="mi" onclick={() => { close(); void simple(u, 'avatar-reset', 'users.avatar_reset_done'); }}><Icon name="eraser" size={14} />{tt('users.avatar_reset')}</button>{/if}
                  <button class="mi" onclick={() => { close(); void simple(u, 'disable', 'users.disabled'); }}><Icon name="ban" size={14} />{tt('users.disable')}</button>
                  <button class="mi bad" onclick={() => { close(); ask = { kind: 'remove', u }; }}><Icon name="trash" size={14} />{tt('users.remove')}</button>
                {/snippet}
              </Popover>
            {/if}
          </div>
        </li>
      {/each}
    </ul>
  {/if}
</div>

{#if ask?.kind === 'reject'}
  <Confirm title={tt('users.reject')} text={tt('users.reject_text', { n: ask.u.nickname })} reason danger run={async (v) => { await tapi.post(`/api/users/${ask!.u.id}/reject`, { reason: v.reason }); await load(); }} onclose={() => (ask = null)} />
{:else if ask?.kind === 'reset'}
  <Confirm title={tt('users.reset')} text={tt('users.reset_text', { n: ask.u.nickname })} password={teacherTarget(ask.u)}
    run={async (v) => { const r = await tapi.post(`/api/users/${ask!.u.id}/reset-password`, teacherTarget(ask!.u) ? { password: v.password } : {}); temp = { u: ask!.u, pw: r.temp_password }; }} onclose={() => (ask = null)} />
{:else if ask?.kind === 'role'}
  <Confirm title={tt('users.change_role')} text={tt('users.role_text', { n: ask.u.nickname })} password={ask.role === 'teacher' || teacherTarget(ask.u)}
    run={async (v) => { await tapi.post(`/api/users/${ask!.u.id}/role`, { role: ask!.role, ...(v.password ? { password: v.password } : {}) }); toast(tt('users.role_done')); await load(); }} onclose={() => (ask = null)}>
    <div class="t-fld"><label for="rl">{tt('users.new_role')}</label>
      <select id="rl" class="input" bind:value={ask.role}>{#each ['student', 'validator', 'teacher'] as r (r)}<option value={r}>{tt(`role.${r}`)}</option>{/each}</select></div>
  </Confirm>
{:else if ask?.kind === 'gogs'}
  <Confirm title={tt('users.gogs_unlink')} text={tt('users.gogs_unlink_text', { n: ask.u.nickname })} password danger action={tt('users.gogs_unlink')}
    run={async (v) => { await tapi.post(`/api/users/${ask!.u.id}/gogs-unlink`, { password: v.password }); toast(tt('users.gogs_unlinked_done', { n: ask!.u.nickname })); await load(); }} onclose={() => (ask = null)} />
{:else if ask?.kind === 'remove'}
  <Confirm title={tt('users.remove')} text={tt('users.remove_text', { n: ask.u.nickname })} password danger typed={ask.u.nickname} run={async (v) => { await tapi.post(`/api/users/${ask!.u.id}/remove`, { password: v.password }); toast(tt('users.removed')); await load(); }} onclose={() => (ask = null)} />
{/if}
{#if temp}
  <Modal title={tt('users.temp_title')} onclose={() => (temp = null)}>
    <p>{tt('users.temp_text', { n: temp.u.nickname })}</p>
    <div class="pw"><code class="t-mono" data-testid="temp-pw">{temp.pw}</code><CopyBtn text={temp.pw} /></div>
    <p class="t-warn">{tt('users.temp_once')}</p>
    {#snippet footer()}<button class="btn primary" onclick={() => (temp = null)}>{tt('users.temp_done')}</button>{/snippet}
  </Modal>
{/if}

<style>
  .ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
  .u { display: flex; align-items: center; gap: 12px; padding: 10px 14px; border-radius: var(--radius-md); flex-wrap: wrap; } .u.pend { box-shadow: inset 3px 0 0 var(--wait); }
  .u:has(:global([aria-expanded='true'])) { position: relative; z-index: 20; }
  .who { flex: 1 1 260px; min-width: 0; } .n { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; } .sub { font-size: 0.84rem; margin-top: 2px; }
  .acts { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; } .rs { width: auto; min-height: 30px; padding: 2px 8px; font-size: 0.88rem; }
  .nn { margin-left: 6px; height: 18px; padding: 0 6px; }
  .mi { all: unset; display: flex; align-items: center; gap: 8px; width: 100%; box-sizing: border-box; padding: 8px 12px; border-radius: var(--radius-sm); cursor: pointer; font-size: 0.92rem; } .mi:hover, .mi:focus-visible { background: var(--accent-1); } .mi.bad { color: var(--fault); }
  .pw { display: flex; align-items: center; gap: 8px; padding: 12px 14px; border-radius: var(--radius-md); background: var(--s1); border: 1px solid var(--border-strong); font-size: 1.1rem; margin: 10px 0; }
</style>
