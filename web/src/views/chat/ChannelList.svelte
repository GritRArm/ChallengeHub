<!--
  ChannelList.svelte
  Shows: the channels, grouped: "Whole school" (announcements, general), then one block per challenge (its channel and its group
         channels). Each channel has an icon, its name, a lock for locked or archived ones and an unread badge (a ring when you are mentioned).
  API data: none of its own (ChatState.channels from GET /api/channels; challenge titles from the session).
-->
<script lang="ts">
  import Icon from '../../lib/components/Icon.svelte';
  import { t } from '../../lib/i18n.svelte';
  import { session } from '../../lib/session.svelte';
  import type { Channel } from '../../lib/api/types';
  import type { ChatState } from './state.svelte';

  let { chat, onpick }: { chat: ChatState; onpick?: () => void } = $props();

  type Section = { id: string; title: string; items: Channel[] };
  const sections = $derived.by((): Section[] => {
    const out: Section[] = [];
    const school = chat.channels.filter((c) => c.kind === 'announcements' || c.kind === 'general');
    if (school.length) out.push({ id: 'school', title: t('chat.sec.school'), items: school });
    const bySlug = new Map<string, Channel[]>();
    const other: Channel[] = [];
    for (const c of chat.channels) {
      if (c.kind === 'announcements' || c.kind === 'general') continue;
      if (c.challenge) bySlug.set(c.challenge, [...(bySlug.get(c.challenge) ?? []), c]); else other.push(c);
    }
    const order = [...session.challenges.map((c) => c.slug), ...[...bySlug.keys()].filter((s) => !session.challenges.some((c) => c.slug === s))];
    for (const slug of order) {
      const items = bySlug.get(slug);
      if (!items) continue;
      items.sort((a, b) => (a.kind === 'challenge' ? 0 : 1) - (b.kind === 'challenge' ? 0 : 1));
      out.push({ id: slug, title: session.challenges.find((c) => c.slug === slug)?.title ?? slug, items });
    }
    if (other.length) out.push({ id: 'other', title: t('chat.sec.other'), items: other });
    return out;
  });
  const icon = (c: Channel) => (c.kind === 'announcements' ? 'megaphone' : c.kind === 'validators' ? 'lock' : c.kind === 'group' ? 'users' : c.kind === 'direct' ? 'user' : 'hash');
  const label = (c: Channel) => (c.kind === 'group' ? `group · ${c.name.replace(/^group-/, '')}` : c.name);
  const cap = (n: number) => (n > 99 ? '99+' : String(n));
</script>

<nav class="chans" aria-label={t('chat.channels')}>
  {#each sections as s (s.id)}
    <div class="sec">{s.title}</div>
    {#each s.items as c (c.id)}
      <button type="button" class="chan" class:on={c.id === chat.active} class:unread={c.unread > 0} aria-current={c.id === chat.active ? 'true' : undefined} data-testid="chan-{c.id}"
        onclick={() => { void chat.open(c.id); onpick?.(); }}>
        <Icon name={icon(c)} size={17} />
        <span class="nm ellipsis">{label(c)}</span>
        {#if c.locked || c.frozen}<Icon name="lock" size={12} />{/if}
        {#if c.unread}<b class="badge" class:me={c.mentions} aria-label={t('nav.chat_unread', { n: c.unread })}>{cap(c.unread)}</b>{/if}
      </button>
    {/each}
  {:else}
    <p class="faint none">{t('chat.no_channels')}</p>
  {/each}
</nav>

<style>
  .chans { display: flex; flex-direction: column; gap: 1px; padding: 4px 0 12px; }
  .sec { font-size: 0.72rem; letter-spacing: 0.08em; text-transform: uppercase; color: var(--t3); font-weight: 600; margin: 14px 10px 6px; }
  .sec:first-child { margin-top: 6px; }
  .chan { all: unset; box-sizing: border-box; cursor: pointer; display: flex; align-items: center; gap: 8px; padding: 7px 10px; border-radius: 8px; color: var(--t2); font-size: 0.94rem; width: 100%; }
  .chan:hover { background: var(--accent-1); color: var(--t1); }
  .chan.on { background: var(--accent-1); box-shadow: inset 0 0 0 1px var(--accent-2); color: var(--t1); }
  .chan.unread:not(.on) { color: var(--t1); font-weight: 600; }
  .chan:focus-visible { outline: 2px solid var(--accent-3); outline-offset: -2px; }
  .nm { flex: 1; }
  .badge { margin-left: auto; min-width: 18px; height: 18px; border-radius: 9px; background: var(--accent-3); color: var(--accent-ink); font: 700 0.69rem/18px var(--font-numbers); text-align: center; padding: 0 5px; box-sizing: border-box; }
  .badge.me { box-shadow: 0 0 0 2px var(--accent-2); }
  .none { padding: 10px; }
</style>
