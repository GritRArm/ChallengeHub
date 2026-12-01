<!--
  Tv.svelte
  Shows: TV / projector board: full screen, big type, countdown, auto-scrolling pages of rows. When an eval finishes, rows glide, new cards slide in and the top 3 glow. Lazy-loaded.
  API data: Same live board snapshot as the Board (api.board + api.onBoard).
-->
<script lang="ts">
  import { onMount, onDestroy } from 'svelte';
  import { flip } from 'svelte/animate';
  import { fade } from 'svelte/transition';
  import Countdown from '../lib/components/Countdown.svelte';
  import Icon from '../lib/components/Icon.svelte';
  import BoardRow from './BoardRow.svelte';
  import { BoardStore } from '../lib/boardstore.svelte';
  import { newGroup } from '../lib/scrollsync';
  import { t } from '../lib/i18n.svelte';
  import { router } from '../lib/router.svelte';
  import { isMock } from '../lib/api';
  import { clock } from '../lib/clock.svelte';
  import { clock as fmtClock } from '../lib/format';
  import { dur } from '../lib/prefs.svelte';
  import { spring } from '../lib/motion';

  let { slug }: { slug: string } = $props();
  // svelte-ignore state_referenced_locally
  const store = new BoardStore(slug, isMock ? '' : router.route.query.get('k') ?? '');
  const group = newGroup();
  let page = $state(0);
  let perPage = $state(5);
  let area: HTMLDivElement;
  let timer: number | undefined;
  let banner = $state(0);
  let bannerTimer: number | undefined;

  const auto = $derived(router.route.query.get('autoscroll') !== '0');
  const b = $derived(store.board);
  const ch = $derived(b?.challenge);
  const rows = $derived(b?.rows ?? []);
  const pages = $derived(Math.max(1, Math.ceil(rows.length / perPage)));
  const shown = $derived(rows.slice(page * perPage, page * perPage + perPage));
  let cardLimit = $state(4);

  function measure() {
    if (!area) return;
    perPage = Math.max(3, Math.floor(area.clientHeight / 122));
    cardLimit = Math.max(3, Math.min(9, Math.floor((area.clientWidth - 660) / 226)));   // 214 px card + 12 px gap
  }
  onMount(() => {
    void store.start(); measure();
    const ro = new ResizeObserver(measure); ro.observe(area);
    timer = window.setInterval(() => { if (auto && !document.hidden && pages > 1) page = (page + 1) % pages; }, 12_000);
    return () => ro.disconnect();
  });
  onDestroy(() => { store.stop(); clearInterval(timer); clearTimeout(bannerTimer); });
  let lastTotal = 0;
  $effect(() => {
    const total = ch?.evals_total ?? 0;
    if (lastTotal && total > lastTotal) { page = 0; banner = total; clearTimeout(bannerTimer); bannerTimer = window.setTimeout(() => (banner = 0), 5000); }
    lastTotal = total;
  });
  void clock;
</script>

<div class="tv">
  <header>
    <div class="col" style="gap:4px;min-width:0">
      <h1 class="ellipsis">{ch?.title ?? ''}</h1>
      {#if b}<div class="sub num">{t('board.eval')} #{ch?.evals_total ?? '–'} · {t('board.updated')} {fmtClock(store.lastAt)} · {t(`mode.${ch?.mode ?? 'individual'}`)}</div>{/if}
    </div>
    <span class="spacer"></span>
    {#if banner}<div class="banner" transition:fade={{ duration: dur(200) }}><Icon name="check-check" size={26} />{t('tv.finished', { n: banner })}</div>{/if}
    {#if ch}
      {#if ch.next_eval_at}<Countdown nextAt={ch.next_eval_at} intervalMin={ch.interval_min} skew={store.skew} size={88} running={ch.current_eval?.state === 'running'} big />{/if}
      <span class="chip big {ch.state === 'open' ? 'ok' : 'wait'}">{t(`state.${ch.state}`)}</span>
    {/if}
  </header>

  <div class="area" bind:this={area}>
    {#if store.error && !b}
      <div class="dead" role="alert"><Icon name="lock" size={40} /><h2>{t('tv.dead_title')}</h2><p>{t('tv.dead_body')}</p></div>
    {/if}
    {#key page}
      <div class="page-rows" in:fade={{ duration: dur(320) }}>
        {#each shown as r (r.entrant.id)}
          <div class="slot" class:p1={r.rank === 1} class:p2={r.rank === 2} class:p3={r.rank === 3} animate:flip={{ duration: dur(700), easing: spring }}>
            <BoardRow row={r} columns={b!.columns} labels={ch!.pillar_labels} minEvals={ch!.min_evals} {group} fresh={store.fresh} tv limit={cardLimit} />
          </div>
        {/each}
      </div>
    {/key}
  </div>

  <footer>
    <span class="dots" aria-label={t('tv.pages')}>{#each Array(pages) as _, i (i)}<i class:on={i === page}></i>{/each}</span>
    <span class="faint">{t('tv.page', { n: page + 1, of: pages })}</span>
    <span class="spacer"></span>
    <span class="faint legend"><span class="ldot pass"></span>{t('board.legend.lat_ok')} <span class="ldot l3"></span>{t('board.legend.lat_fails')} <span class="ldot bad"></span>{t('board.legend.bad')}</span>
  </footer>
</div>

<style>
  .tv { height: 100dvh; display: flex; flex-direction: column; padding: 28px clamp(20px, 3vw, 56px) 16px; gap: 14px; overflow: hidden; }
  header { display: flex; align-items: center; gap: 24px; } h1 { font-size: clamp(1.8rem, 3.2vw, 3rem); } .sub { color: var(--t2); font-size: clamp(1rem, 1.4vw, 1.4rem); }
  .dead { height: 100%; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 14px; text-align: center; color: var(--t2); padding: 24px; }
  .dead h2 { font-size: clamp(1.4rem, 2.6vw, 2.2rem); color: var(--t1); } .dead p { font-size: clamp(1rem, 1.5vw, 1.3rem); max-width: 40ch; }
  .chip.big { height: 40px; padding: 0 18px; font-size: 1.1rem; }
  .banner { display: inline-flex; align-items: center; gap: 12px; padding: 10px 20px; border-radius: var(--radius-pill); background: var(--ok-bg); color: var(--ok); border: 1.5px solid var(--ok); font-weight: 650; font-size: 1.25rem; }
  .area { flex: 1; min-height: 0; position: relative; overflow: hidden; border-radius: var(--radius-lg); background: var(--glass); border: var(--border-w) solid var(--border); -webkit-backdrop-filter: blur(var(--blur)); backdrop-filter: blur(var(--blur)); }
  .page-rows { position: absolute; inset: 0; display: flex; flex-direction: column; }
  .slot { flex: 0 0 auto; height: 122px; display: flex; flex-direction: column; justify-content: center; } .slot :global(.row) { height: 100%; border-top: 0; border-bottom: 1px solid var(--border); }
  .p1 { background: linear-gradient(90deg, color-mix(in srgb, var(--accent-3) 22%, transparent), transparent 60%); box-shadow: inset 5px 0 0 var(--accent-3), inset 0 0 70px -24px var(--accent-3); }
  .p2 { background: linear-gradient(90deg, color-mix(in srgb, var(--accent-3) 14%, transparent), transparent 55%); box-shadow: inset 5px 0 0 color-mix(in srgb, var(--accent-3) 75%, transparent); }
  .p3 { background: linear-gradient(90deg, color-mix(in srgb, var(--accent-3) 8%, transparent), transparent 50%); box-shadow: inset 5px 0 0 color-mix(in srgb, var(--accent-3) 50%, transparent); }
  footer { display: flex; align-items: center; gap: 14px; min-height: 24px; font-size: 1rem; } .dots { display: inline-flex; gap: 8px; } .dots i { width: 10px; height: 10px; border-radius: 50%; background: var(--s3); transition: background var(--d2), transform var(--d2); } .dots i.on { background: var(--accent-3); transform: scale(1.25); }
  .legend { display: inline-flex; align-items: center; gap: 8px; }
</style>
