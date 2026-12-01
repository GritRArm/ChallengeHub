<!--
  People.svelte
  Shows: the people who can read the open channel, in sections (Teacher, Validators, Students) with avatars; a long list shows the first
         twelve of a section and "+ N more". The teacher also sees a "muted" marker. Clicking a name puts an @mention in the message box.
  API data: none of its own (ChatState.members from GET /api/channels/{id}/members).
-->
<script lang="ts">
  import Avatar from '../../lib/components/Avatar.svelte';
  import { t } from '../../lib/i18n.svelte';
  import type { ChatMember, Role } from '../../lib/api/types';
  import type { ChatState } from './state.svelte';

  let { chat, onmention }: { chat: ChatState; onmention?: (name: string) => void } = $props();
  const SHOW = 12;
  let all = $state<Record<string, boolean>>({});
  const ROLES: Role[] = ['teacher', 'validator', 'student'];
  const groups = $derived(ROLES.map((r) => ({ role: r, list: chat.members.filter((m) => m.role === r) })).filter((g) => g.list.length));
  const shown = (g: { role: Role; list: ChatMember[] }) => (all[g.role] ? g.list : g.list.slice(0, SHOW));
</script>

<div class="people" aria-label={t('chat.people_aria')}>
  {#each groups as g (g.role)}
    <div class="sec">{t(`chat.people_${g.role}`, { n: g.list.length })}</div>
    {#each shown(g) as p (p.id)}
      <button type="button" class="who" onclick={() => onmention?.(p.nickname)} aria-label={`@${p.nickname}`} disabled={!onmention || p.id === chat.me?.id || chat.blocked !== ''}>
        <Avatar name={p.nickname} size={30} src={p.avatar} /><span class="nm ellipsis">{p.nickname}</span>
        {#if p.muted}<span class="muted-tag" data-tip={t('chat.muted_tip')}>{t('chat.muted_tag')}</span>{/if}
      </button>
    {/each}
    {#if g.list.length > SHOW}
      <button type="button" class="more" onclick={() => (all[g.role] = !all[g.role])}>{all[g.role] ? t('chat.people_less') : t('chat.people_more', { n: g.list.length - SHOW })}</button>
    {/if}
  {/each}
</div>

<style>
  .people { padding: 4px 0 12px; }
  .sec { font-size: 0.72rem; letter-spacing: 0.08em; text-transform: uppercase; color: var(--t3); font-weight: 600; margin: 14px 8px 6px; }
  .sec:first-child { margin-top: 6px; }
  .who { all: unset; box-sizing: border-box; display: flex; align-items: center; gap: 10px; width: 100%; padding: 5px 8px; border-radius: 8px; font-size: 0.94rem; cursor: pointer; }
  .who:disabled { cursor: default; }
  .who:hover:not(:disabled) { background: var(--accent-1); } .who:focus-visible { outline: 2px solid var(--accent-3); outline-offset: -2px; }
  .nm { flex: 1; }
  .muted-tag { margin-left: auto; font-size: 0.72rem; color: var(--wait); }
  .more { all: unset; cursor: pointer; display: block; padding: 6px 8px; color: var(--t3); font-size: 0.84rem; } .more:hover { color: var(--t1); } .more:focus-visible { outline: 2px solid var(--accent-3); }
</style>
