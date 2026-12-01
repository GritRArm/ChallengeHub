<!--
  Challenges.svelte
  Shows: every challenge the student may see as a card (state, mode, dates, joined or not) with a link to its page.
  API data: GET /api/challenges (full list) and GET /api/challenges/{slug}/me for each running challenge.
-->
<script lang="ts">
  import Icon from '../../lib/components/Icon.svelte';
  import Skeleton from '../../lib/components/Skeleton.svelte';
  import { real } from '../../lib/api/client';
  import type { ChallengeFull } from '../../lib/api/types';
  import { t } from '../../lib/i18n.svelte';
  import { link } from '../../lib/router.svelte';
  import { session } from '../../lib/session.svelte';
  import { dayTime } from '../../lib/format';

  let list = $state<ChallengeFull[] | null>(null);
  let joined = $state<Record<string, boolean>>({});
  let err = $state('');
  $effect(() => {
    real.challengesFull().then(async (r) => {
      list = r.challenges;
      const mine = await Promise.all(r.challenges.filter((c) => c.state !== 'draft').map((c) => real.mine(c.slug).then((m) => [c.slug, !!m.entrant] as const).catch(() => [c.slug, false] as const)));
      joined = Object.fromEntries(mine);
    }).catch((e) => (err = (e as Error).message));
  });
  const tone = (s: string) => (s === 'open' ? 'ok' : s === 'paused' ? 'wait' : s === 'draft' ? 'accent' : 'grey');
</script>

<div class="page">
  <div class="page-head"><div class="col" style="gap:2px"><h1>{t('challenges.title')}</h1><span class="sub">{t('challenges.sub')}</span></div>
    {#if session.me?.role === 'teacher'}<span class="spacer"></span><a class="btn primary" href="/challenges/new" use:link><Icon name="plus" size={16} />{t('newch.title')}</a>{/if}</div>
  {#if err}<p class="banner">{err}</p>{/if}
  <div class="grid">
    {#if !list}
      {#each [0, 1] as i (i)}<div class="c glass"><Skeleton w="50%" h="1.2rem" /><Skeleton w="90%" h="0.9rem" /><Skeleton w="40%" h="2rem" r="10px" /></div>{/each}
    {:else}
      {#each list as c (c.slug)}
        <a class="c glass" href="/c/{c.slug}" use:link>
          <div class="row"><h2>{c.title}</h2><span class="spacer"></span><span class="chip {tone(c.state)}">{t(`state.${c.state}`)}</span></div>
          <div class="meta"><span class="chip">{t(`mode.${c.mode}`)}</span>{#if joined[c.slug]}<span class="chip ok"><Icon name="check" size={12} />{t('challenges.joined')}</span>{/if}</div>
          <p class="faint">{c.end_at ? t('challenges.ends', { when: dayTime(c.end_at) }) : t('challenges.no_end')}</p>
          <span class="go">{t('challenges.open')}<Icon name="chevron-right" size={15} /></span>
        </a>
      {:else}
        <div class="empty glass"><div class="ico"><Icon name="trophy" size={22} /></div><h3>{t('challenges.empty_title')}</h3><p>{t('challenges.empty_body')}</p></div>
      {/each}
    {/if}
  </div>
</div>

<style>
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 340px), 1fr)); gap: 14px; }
  .c { padding: 18px; display: flex; flex-direction: column; gap: 10px; color: var(--t1); transition: transform var(--d2) var(--ease), border-color var(--d1); } a.c:hover { text-decoration: none; transform: translateY(-2px); border-color: var(--accent-2); }
  .meta { display: flex; gap: 6px; flex-wrap: wrap; } .go { margin-top: auto; display: inline-flex; align-items: center; gap: 4px; color: var(--accent-5); font-weight: 600; font-size: 0.9rem; }
  .banner { padding: 10px 12px; border-radius: var(--radius-md); background: var(--fault-bg); color: var(--fault); }
</style>
