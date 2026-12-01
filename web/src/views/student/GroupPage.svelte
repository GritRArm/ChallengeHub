<!--
  GroupPage.svelte
  Shows: the student side of group mode: my group (members, leader badge, leader handover, Gogs organization link),
         group invitations to accept or decline, and a form to propose a new group with invited classmates.
         Only the leader commits; the group repo lives in the verified Gogs organization. The leader can upload or replace the
         group picture (GR-09); a refusal shows the server's text.
  API data: POST /api/groups/{gid}/avatar (raw image body), GET /api/challenges/{slug}/groups, /me; POST .../groups/propose, /api/groups/{gid}/invite-response,
         /api/groups/{gid}/leader, /api/groups/{gid}/org/link and /org/verify.
-->
<script lang="ts">
  import Avatar from '../../lib/components/Avatar.svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import Skeleton from '../../lib/components/Skeleton.svelte';
  import FormField from '../../lib/components/FormField.svelte';
  import GogsLink from '../auth/GogsLink.svelte';
  import { api } from '../../lib/api';
  import { real } from '../../lib/api/client';
  import type { ChallengeFull } from '../../lib/api/types';
  import { t } from '../../lib/i18n.svelte';
  import { link } from '../../lib/router.svelte';
  import { session } from '../../lib/session.svelte';
  import { toast } from '../../lib/toast.svelte';

  let { slug }: { slug: string } = $props();
  type Member = { user_id: number; nickname: string; state: string };
  type Group = { id: number; name: string; status: string; leader_user_id: number | null; org_name: string | null; org_state: string; reject_reason: string; avatar: string | null; members: Member[] };
  let ch = $state<ChallengeFull | null>(null);
  let groups = $state<Group[] | null>(null);
  let err = $state('');
  let name = $state('');
  let invites = $state('');
  let busy = $state(false);

  async function load() {
    try { [ch, groups] = await Promise.all([real.challenge(slug), real.groups(slug).then((r) => r.groups as Group[])]); } catch (e) { err = (e as Error).message; }
  }
  $effect(() => { void slug; void load(); });

  const meId = $derived(session.me?.id ?? 0);
  const mine = $derived(groups?.find((g) => g.members.some((m) => m.user_id === meId && m.state === 'active')) ?? null);
  const invited = $derived(groups?.filter((g) => g.members.some((m) => m.user_id === meId && m.state === 'invited')) ?? []);
  const isLeader = $derived(!!mine && mine.leader_user_id === meId);
  const canPropose = $derived(!mine && !!ch?.settings.group_proposals);

  async function act(fn: () => Promise<unknown>, okText?: string) {
    busy = true; err = '';
    try { await fn(); if (okText) toast(okText); await load(); } catch (e) { err = (e as Error).message; } finally { busy = false; }
  }
  /** Nicknames -> user ids, from the classmates list, group members and people seen in chat. */
  async function propose() {
    const known = new Map<string, number>();
    for (const c of await real.classmates(slug)) known.set(c.nickname.toLowerCase(), c.id);
    for (const g of groups ?? []) for (const m of g.members) known.set(m.nickname.toLowerCase(), m.user_id);
    for (const p of await api.people()) known.set(p.name.toLowerCase(), p.id);
    const ids: number[] = [];
    for (const nick of invites.split(/[,\s]+/).filter(Boolean)) {
      const id = known.get(nick.toLowerCase());
      if (id == null) { err = t('group.unknown_name', { name: nick }); return; }
      ids.push(id);
    }
    await act(() => real.proposeGroup(slug, name, ids), t('group.proposed'));
  }
  /** GR-09: raw image body, the server checks type and size and answers with an errors.<code> text. */
  async function pickAvatar(e: Event) {
    const input = e.currentTarget as HTMLInputElement;
    const file = input.files?.[0];
    input.value = '';
    if (!file || !mine) return;
    await act(() => real.uploadGroupAvatar(mine.id, file), t('group.avatar_done'));
  }
  const tone = (s: string) => (s === 'approved' ? 'ok' : s === 'pending' ? 'wait' : s === 'rejected' ? 'fault' : 'grey');
</script>

<div class="page">
  <div class="page-head"><div class="col" style="gap:2px"><h1>{t('group.title')}</h1><span class="sub">{t('group.sub')}</span></div></div>
  {#if err}<p class="banner" role="alert"><Icon name="circle-x" size={16} />{err}</p>{/if}

  {#if !groups}
    <Skeleton w="100%" h="200px" r="16px" />
  {:else}
    {#each invited as g (g.id)}
      <section class="glass inv">
        <Icon name="user-plus" size={20} /><div class="grow"><b>{t('group.invited', { name: g.name })}</b><p class="muted small">{g.members.filter((m) => m.state === 'active').map((m) => m.nickname).join(', ')}</p></div>
        <button class="btn primary" disabled={busy} onclick={() => act(() => real.inviteResponse(g.id, true), t('group.accepted'))}>{t('group.accept')}</button>
        <button class="btn ghost" disabled={busy} onclick={() => act(() => real.inviteResponse(g.id, false))}>{t('group.decline')}</button>
      </section>
    {/each}

    {#if mine}
      <section class="glass grp">
        <header>
          <Avatar name={mine.name} size={46} src={mine.avatar} />
          <div class="grow"><h2>{mine.name}</h2><div class="row" style="flex-wrap:wrap"><span class="chip {tone(mine.status)}">{t(`group.status.${mine.status}`)}</span>{#if isLeader}<span class="chip accent"><Icon name="crown" size={12} />{t('group.you_lead')}</span>{/if}</div></div>
          {#if isLeader}
            <label class="btn sm" class:disabled={busy} data-tip={t('group.avatar_hint')}><Icon name="image" size={14} />{mine.avatar ? t('group.avatar_replace') : t('group.avatar_upload')}
              <input class="file" type="file" accept="image/png,image/jpeg,image/webp,image/gif" aria-label={t('group.avatar_upload')} disabled={busy} onchange={pickAvatar} data-testid="group-avatar" />
            </label>
          {/if}
          <a class="btn sm" href="/c/{slug}/model" use:link>{t('nav.model')}</a>
        </header>
        {#if mine.reject_reason}<p class="why">{t('pending.reason')}: {mine.reject_reason}</p>{/if}
        <h3>{t('group.members')}</h3>
        <ul class="members">
          {#each mine.members.filter((m) => m.state !== 'left') as m (m.user_id)}
            <li>
              <Avatar name={m.nickname} size={32} />
              <span class="nm">{m.nickname}{#if m.user_id === meId}<span class="faint"> ({t('group.you')})</span>{/if}</span>
              {#if m.user_id === mine.leader_user_id}<span class="chip accent"><Icon name="crown" size={12} />{t('board.leader')}</span>{/if}
              {#if m.state === 'invited'}<span class="chip wait">{t('group.invited_state')}</span>{/if}
              {#if isLeader && m.user_id !== meId && m.state === 'active'}<button class="btn sm" disabled={busy} onclick={() => act(() => real.setLeader(mine.id, m.user_id), t('group.leader_changed'))}>{t('group.make_leader')}</button>{/if}
            </li>
          {/each}
        </ul>
        <div class="org">
          <h3>{t('group.org')}</h3>
          <p class="muted small">{t('group.org_hint')}</p>
          {#if isLeader}
            <GogsLink gid={mine.id} status={mine.org_state ?? 'unlinked'} owner={mine.org_name ?? ''} onverified={load} />
          {:else}
            <p class="chip {mine.org_state === 'verified' ? 'ok' : 'wait'}" style="align-self:flex-start">{mine.org_state === 'verified' ? t('gogs.verified', { owner: mine.org_name ?? '' }) : t('group.org_waiting')}</p>
            <p class="faint small">{t('group.leader_only')}</p>
          {/if}
        </div>
      </section>
    {:else if canPropose}
      <section class="glass prop">
        <h2>{t('group.propose')}</h2><p class="muted small">{t('group.propose_hint', { min: ch?.settings.group_min ?? 2, max: ch?.settings.group_max ?? 4 })}</p>
        <form onsubmit={(e) => { e.preventDefault(); void propose(); }}>
          <FormField id="gp-name" label={t('group.name')}><input id="gp-name" class="input" bind:value={name} required /></FormField>
          <FormField id="gp-inv" label={t('group.invites')} hint={t('group.invites_hint')}><input id="gp-inv" class="input" bind:value={invites} placeholder="aiko, lucas" /></FormField>
          <button class="btn primary" disabled={busy}>{t('group.send')}</button>
        </form>
      </section>
    {:else}
      <div class="empty glass"><div class="ico"><Icon name="users" size={22} /></div><h3>{t('group.none_title')}</h3><p>{ch?.mode === 'group' ? t('group.none_body') : t('group.not_group_mode')}</p></div>
    {/if}
  {/if}
</div>

<style>
  .inv { padding: 14px 16px; display: flex; gap: 12px; align-items: center; flex-wrap: wrap; } .grow { flex: 1; min-width: 160px; } .small { font-size: 0.86rem; }
  .grp, .prop { padding: 18px; display: flex; flex-direction: column; gap: 12px; } header { display: flex; gap: 14px; align-items: center; } h3 { font-size: 0.95rem; margin-top: 6px; }
  .members { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; } .members li { display: flex; align-items: center; gap: 10px; padding: 8px 0; border-top: 1px solid var(--border); flex-wrap: wrap; } .nm { flex: 1; min-width: 100px; font-weight: 560; }
  .org { display: flex; flex-direction: column; gap: 8px; padding-top: 10px; border-top: 1px solid var(--border); } .why { color: var(--fault); font-size: 0.9rem; }
  header { flex-wrap: wrap; } label.btn { position: relative; cursor: pointer; overflow: hidden; } label.btn.disabled { opacity: 0.5; cursor: default; }
  .file { position: absolute; inset: 0; opacity: 0; cursor: pointer; width: 100%; } .file:focus-visible { opacity: 1; outline: 2px solid var(--accent-3); outline-offset: -2px; }
  .prop form { display: flex; flex-direction: column; gap: 12px; max-width: 480px; }
  .banner { display: flex; gap: 8px; padding: 10px 12px; border-radius: var(--radius-md); background: var(--fault-bg); color: var(--fault); }
</style>
