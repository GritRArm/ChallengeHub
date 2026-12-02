<!--
  Home.svelte
  Shows: Home. Teacher: next-eval countdown, counters and the "Needs you" queue with one-click actions and a 10 s undo. Student: own rank, score, latest eval cards, leaders.
         Before the first challenge exists (fresh install): the teacher gets "First steps" (views/home/FirstSteps) next to Needs you;
         students and validators get "No challenge yet" with a link to the challenge list.
  API data: api.board(slug) and live updates (BoardStore), api.needsYou(), api.resolveNeeds(id, action).
-->
<script lang="ts">
  import { onMount, onDestroy } from 'svelte';
  import { flip } from 'svelte/animate';
  import { fade } from 'svelte/transition';
  import Icon from '../lib/components/Icon.svelte';
  import Avatar from '../lib/components/Avatar.svelte';
  import Num from '../lib/components/Num.svelte';
  import Countdown from '../lib/components/Countdown.svelte';
  import EvalCard from '../lib/components/EvalCard.svelte';
  import Skeleton from '../lib/components/Skeleton.svelte';
  import { api } from '../lib/api';
  import type { NeedsItem } from '../lib/api/types';
  import { BoardStore } from '../lib/boardstore.svelte';
  import { t } from '../lib/i18n.svelte';
  import { link, navigate } from '../lib/router.svelte';
  import { session, slugNow } from '../lib/session.svelte';
  import { toast } from '../lib/toast.svelte';
  import { ago } from '../lib/format';
  import { dur } from '../lib/prefs.svelte';
  import { adminPath } from '../lib/paths';
  import FirstSteps from './home/FirstSteps.svelte';

  const slug = $derived(slugNow());
  // svelte-ignore state_referenced_locally
  const store = new BoardStore(slugNow());
  let needs = $state<NeedsItem[] | null>(null);
  /** Actions wait 10 s for Undo. Leaving Home does them at once (never silently drops an approval). */
  const timers = new Map<number, { timer: number; run: () => void }>();
  let started = false;
  // the board loads once a challenge is known (also when it becomes known after this page appeared)
  $effect(() => { if (slug && !started) { started = true; store.slug = slug; void store.start(); } });
  onMount(() => { if (session.me?.role === 'teacher') api.needsYou().then((n) => (needs = n)).catch(() => (needs = [])); });
  onDestroy(() => { store.stop(); timers.forEach((x) => { clearTimeout(x.timer); x.run(); }); timers.clear(); });

  const none = $derived(!slug);                                       // no challenge yet: nothing to load from a board
  const b = $derived(store.board);
  const ch = $derived(b?.challenge);
  const teacher = $derived(session.me?.role === 'teacher');
  const validator = $derived(session.me?.role === 'validator');
  const TOOLS = [
    { id: 'code', path: '', icon: 'eye' }, { id: 'flags', path: '/flags', icon: 'flag' },
    { id: 'notes', path: '/notes', icon: 'message-square' }, { id: 'rerun', path: '/rerun', icon: 'refresh-cw' },
    { id: 'contribute', path: '/contribute', icon: 'images' },
  ];
  const mine = $derived(b?.rows.find((r) => r.entrant.id === b.me));
  const top5 = $derived(b?.rows.filter((r) => r.rank != null).slice(0, 5) ?? []);
  const KIND_ICON: Record<string, string> = { signup: 'user-plus', group: 'users', gt: 'images', flag: 'flag', alert: 'triangle-exclamation-point', final: 'trophy' };
  const hello = $derived(new Date().getHours() < 12 ? 'home.morning' : new Date().getHours() < 18 ? 'home.afternoon' : 'home.evening');

  function act(item: NeedsItem, action: string) {
    if (!needs) return;
    const href = item.actions.find((a) => a.id === action)?.href;
    if (href) { navigate(href.replace('/c/{slug}/admin', adminPath(slug)).replace('{slug}', slug)); return; }   // a link: open the page, keep the item
    const idx = needs.findIndex((n) => n.id === item.id);
    needs = needs.filter((n) => n.id !== item.id);
    const label = item.actions.find((a) => a.id === action)?.label ?? action;
    const run = () => { timers.delete(item.id); api.resolveNeeds(item.id, action).catch((e) => toast((e as Error).message)); };
    const timer = window.setTimeout(run, 10_000);
    timers.set(item.id, { timer, run });
    toast(`${label}: ${item.title}`, { undo: () => { clearTimeout(timer); timers.delete(item.id); needs = [...(needs ?? [])]; needs.splice(Math.min(idx, needs.length), 0, item); } });
  }
</script>

<div class="page home">
  <div class="page-head">
    <div class="col" style="gap:2px"><h1>{t(hello)}{session.me ? `, ${session.me.nickname}` : ''}</h1><span class="sub">{ch?.title ?? ''}</span></div>
  </div>

  {#if !none}
  <div class="kpis">
    <div class="kpi glass nx">
      <span class="k-label">{t('home.next_eval')}</span>
      {#if ch}<div class="row" style="gap:14px">{#if ch.next_eval_at}<Countdown nextAt={ch.next_eval_at} intervalMin={ch.interval_min} skew={store.skew} size={56} running label={false} />{/if}
        <div class="col" style="gap:0"><b class="num big">#{ch.current_eval?.number ?? ch.evals_total + 1}</b><span class="k-sub">{ch.current_eval ? t('home.running', { done: ch.current_eval.done, total: ch.current_eval.total }) : t('home.idle')}</span></div></div>
      {:else}<Skeleton w="140px" h="56px" r="28px" />{/if}
    </div>
    {#if teacher}
      <div class="kpi glass"><span class="k-label">{t('home.entrants')}</span><span class="k-num">{b?.rows.length ?? '–'}</span><span class="k-sub">{t('home.ranked', { n: b?.rows.filter((r) => r.rank != null).length ?? 0 })}</span></div>
      <div class="kpi glass"><span class="k-label">{t('home.needs_you')}</span><span class="k-num">{needs?.length ?? '–'}</span><span class="k-sub">{t('home.open_items')}</span></div>
    {:else if mine}
      <div class="kpi glass"><span class="k-label">{t('evals.rank')}</span><span class="k-num">{mine.rank ? '#' + mine.rank : '–'}</span><span class="k-sub">{t('home.of', { n: b!.rows.filter((r) => r.rank != null).length })}</span></div>
      <div class="kpi glass"><span class="k-label">{t('board.score')}</span><span class="k-num"><Num value={mine.official} /></span><span class="k-sub">{t('evals.provisional')} <Num value={mine.provisional} /></span></div>
      <div class="kpi glass"><span class="k-label">{t('evals.counted')}</span><span class="k-num">{mine.evals_counted}<small>/{ch?.min_evals}</small></span><span class="k-sub">{t('home.commit')} <code>{mine.commit?.sha7}</code></span></div>
    {/if}
  </div>
  {/if}

  <div class="cols">
    {#if none && teacher}
      <FirstSteps />
    {:else if none}
      <section class="glass nonech">
        <div class="empty"><div class="ico"><Icon name="trophy" size={22} /></div><h3>{t('home.none_title')}</h3><p>{t('home.none_body')}</p>
          <a class="btn primary" href="/challenges" use:link><Icon name="list-checks" size={16} />{t('home.none_btn')}</a></div>
      </section>
    {/if}
    {#if teacher}
      <section class="glass need" aria-label={t('home.needs_you')}>
        <header><h2>{t('home.needs_you')}</h2>{#if needs}<span class="chip accent num">{needs.length}</span>{/if}</header>
        {#if !needs}
          {#each Array(3) as _, i (i)}<div class="item"><Skeleton w="36px" h="36px" r="10px" /><div class="col" style="flex:1"><Skeleton w="50%" h="1rem" /><Skeleton w="80%" h="0.8rem" /></div></div>{/each}
        {:else}
          {#each needs as it (it.id)}
            <div class="item" animate:flip={{ duration: dur(260) }} out:fade={{ duration: dur(160) }}>
              <span class="ic {it.kind}"><Icon name={KIND_ICON[it.kind]} size={18} /></span>
              <div class="tx"><b>{it.title}</b><span class="faint">{it.detail}</span></div>
              <span class="ago faint">{ago(it.at)}</span>
              <div class="btns">{#each it.actions as a (a.id)}<button class="btn sm" class:primary={a.primary} class:danger={a.danger} onclick={() => act(it, a.id)}>{a.label}</button>{/each}</div>
            </div>
          {:else}
            <div class="empty"><div class="ico"><Icon name="check-check" size={22} /></div><h3>{t('home.clear_title')}</h3><p>{t('home.clear_body')}</p></div>
          {/each}
        {/if}
      </section>
    {:else if none}
      <!-- students and validators: the "No challenge yet" card above is all -->
    {:else if validator}
      <section class="glass me" aria-label={t('home.desk')}>
        <header><h2>{t('home.desk')}</h2></header>
        <p class="faint desk-sub">{t('home.desk_sub')}</p>
        <div class="tools">
          {#each TOOLS as x (x.id)}
            <a class="tool" href="/c/{slug}/validate{x.path}" use:link><span class="ti"><Icon name={x.icon} size={18} /></span>
              <span class="col" style="gap:1px"><b>{t(`home.tool.${x.id}`)}</b><span class="faint">{t(`home.tool.${x.id}_sub`)}</span></span></a>
          {/each}
        </div>
      </section>
    {:else}
      <section class="glass me">
        <header><h2>{t('home.your_evals')}</h2><a class="btn sm ghost" href="/c/{slug}/evals" use:link>{t('home.all_evals')}<Icon name="chevron-right" size={14} /></a></header>
        {#if mine && b}
          <div class="strip noscrollbar">{#each [...b.columns].sort((x, y) => y.number - x.number).slice(0, 8) as c (c.number)}<EvalCard card={mine.cards[c.number]} n={c.number} labels={ch?.pillar_labels} />{/each}</div>
        {:else if b}<p class="faint">{t('home.no_evals_yet')}</p>
        {:else}<Skeleton w="100%" h="74px" r="10px" />{/if}
        <div class="acts">
          <a class="btn primary" href="/c/{slug}/model" use:link><Icon name="git-commit-horizontal" size={16} />{t('home.commit_btn')}</a>
          <a class="btn" href="/c/{slug}/board" use:link><Icon name="trophy" size={16} />{t('home.open_board')}</a>
        </div>
      </section>
    {/if}

    {#if !none}
    <section class="glass lead">
      <header><h2>{t('home.leaders')}</h2><a class="btn sm ghost" href="/c/{slug}/board" use:link>{t('nav.board')}<Icon name="chevron-right" size={14} /></a></header>
      {#if b}
        {#each top5 as r (r.entrant.id)}
          <div class="lr" class:me={r.entrant.id === b.me}>
            <b class="num rk">{r.rank}</b><Avatar name={r.entrant.name} size={28} /><span class="nm ellipsis">{r.entrant.kind === 'group' ? r.entrant.name : r.entrant.repo}</span><b class="num sc">{r.official?.toFixed(2)}</b>
          </div>
        {/each}
      {:else}{#each Array(5) as _, i (i)}<div class="lr"><Skeleton w="100%" h="28px" /></div>{/each}{/if}
      {#if teacher}
        <div class="acts q"><a class="btn sm" href="/tv/{slug}" use:link><Icon name="monitor" size={15} />{t('nav.tv')}</a><a class="btn sm" href="/c/{slug}/control" use:link><Icon name="settings" size={15} />{t('nav.admin')}</a></div>
      {/if}
    </section>
    {/if}
  </div>
</div>

<style>
  .big { font-size: 1.6rem; } small { font-size: 0.95rem; color: var(--t3); font-weight: 500; } .nx { grid-column: span 1; }
  .cols { display: grid; grid-template-columns: minmax(0, 1.7fr) minmax(280px, 1fr); gap: 14px; align-items: start; }
  header { display: flex; align-items: center; gap: 10px; padding: 14px 16px 6px; } header .btn { margin-left: auto; }
  .need, .me, .lead { padding-bottom: 8px; overflow: clip; min-width: 0; }
  .cols > * { min-width: 0; }
  .nonech { grid-column: 1 / -1; } .nonech .btn { margin-top: 10px; }
  .item { display: grid; grid-template-columns: 36px minmax(0, 1fr) auto; grid-template-areas: 'ic tx ago' 'ic btns btns'; gap: 4px 12px; padding: 12px 16px; border-top: 1px solid var(--border); align-items: center; }
  .ic { grid-area: ic; width: 36px; height: 36px; display: grid; place-items: center; border-radius: var(--radius-md); background: var(--accent-1); color: var(--accent-5); align-self: start; }
  .ic.alert { background: var(--wait-bg); color: var(--wait); } .ic.final { background: var(--top-bg); color: var(--top); }
  .tx { grid-area: tx; display: flex; flex-direction: column; min-width: 0; } .tx .faint { font-size: 0.86rem; } .ago { grid-area: ago; font-size: 0.8rem; }
  .btns { grid-area: btns; display: flex; gap: 6px; flex-wrap: wrap; margin-top: 4px; }
  .strip { display: flex; gap: 6px; overflow-x: auto; padding: 8px 16px; }
  .desk-sub { padding: 0 16px; margin: 0; font-size: 0.88rem; }
  .tools { display: grid; grid-template-columns: repeat(auto-fill, minmax(210px, 1fr)); gap: 8px; padding: 10px 16px 14px; }
  .tool { display: flex; align-items: center; gap: 10px; padding: 10px 12px; border: 1px solid var(--border); border-radius: var(--radius-md); color: inherit; text-decoration: none; min-width: 0; }
  .tool:hover { border-color: var(--accent-3); } .tool:focus-visible { outline: 2px solid var(--accent-3); outline-offset: 2px; }
  .tool .ti { color: var(--accent-3); display: inline-flex; } .tool .faint { font-size: 0.8rem; }
  .acts { display: flex; gap: 8px; padding: 6px 16px 10px; flex-wrap: wrap; } .acts.q { padding-top: 12px; }
  .lr { display: grid; grid-template-columns: 24px 28px minmax(0, 1fr) auto; gap: 10px; align-items: center; padding: 8px 16px; border-top: 1px solid var(--border); } .lr.me { background: var(--accent-1); box-shadow: inset 3px 0 0 var(--accent-3); } .rk { text-align: center; color: var(--t2); }
  @media (max-width: 960px) { .cols { grid-template-columns: 1fr; } }
  @media (max-width: 720px) { .item { grid-template-columns: 36px minmax(0, 1fr); grid-template-areas: 'ic tx' 'btns btns'; } .ago { display: none; } .kpis { grid-template-columns: repeat(2, 1fr); } .nx { grid-column: 1 / -1; } }
</style>
