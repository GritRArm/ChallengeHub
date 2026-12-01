<!--
  App.svelte
  Shows: The page frame: routes the address to a screen, shows the header, the resizable chat panel on the right (or bottom bar and chat sheet on phones), toasts, and the TV page full screen.
  API data: Only session data (me, challenges) through lib/session; screens fetch their own data.
-->
<script lang="ts">
  import { onMount, tick, type Component } from 'svelte';
  import Header from './shell/Header.svelte';
  import ChatPanel from './shell/ChatPanel.svelte';
  import BottomBar from './shell/BottomBar.svelte';
  import Home from './views/Home.svelte';
  import Board from './views/Board.svelte';
  import Evals from './views/Evals.svelte';
  import Appearance from './views/Appearance.svelte';
  import Soon from './views/Soon.svelte';
  import Skeleton from './lib/components/Skeleton.svelte';
  import Icon from './lib/components/Icon.svelte';
  import { router, setNavHook } from './lib/router.svelte';
  import { session, ui, setChatW, setChatOpen, bootSession } from './lib/session.svelte';
  import { prefs, loadThemes } from './lib/prefs.svelte';
  import { toasts, dismiss } from './lib/toast.svelte';
  import { startClock } from './lib/clock.svelte';
  import { t } from './lib/i18n.svelte';
  import { isMock } from './lib/api';
  import MockBar from './shell/MockBar.svelte';

  const r = $derived(router.route);
  const tv = $derived(r.name === 'tv');
  let Lazy = $state<Component<any> | null>(null);
  let lazyKey = '';

  $effect(() => {
    const name = r.name;
    if (name === 'control' || name === 'eval' || name === 'tv') {
      if (lazyKey === name && Lazy) return;
      lazyKey = name; Lazy = null;
      const load = name === 'control' ? import('./views/Control.svelte') : name === 'eval' ? import('./views/EvalDetail.svelte') : import('./views/Tv.svelte');
      load.then((m) => { if (lazyKey === name) Lazy = m.default as Component<any>; });
    } else { lazyKey = ''; Lazy = null; }
  });

  onMount(() => {
    startClock();
    void bootSession();
    setNavHook((go) => {
      const d = document as Document & { startViewTransition?: (cb: () => Promise<void>) => unknown };
      if (!d.startViewTransition || prefs.motion === 'off') return go();
      d.startViewTransition(async () => { go(); await tick(); });
    });
    void loadThemes().catch(() => {});
  });

  // chat resize
  let dragging = $state(false);
  function startDrag(e: PointerEvent) {
    dragging = true;
    (e.target as HTMLElement).setPointerCapture(e.pointerId);
  }
  function onDrag(e: PointerEvent) { if (dragging) setChatW(innerWidth - e.clientX); }
  function endDrag() { dragging = false; }
  function dragKey(e: KeyboardEvent) {
    if (e.key === 'ArrowLeft') setChatW(ui.chatW + 24); else if (e.key === 'ArrowRight') setChatW(ui.chatW - 24);
  }
</script>

{#if tv}
  {#if Lazy}<Lazy slug={r.slug} />{:else}<div class="tvsk"><Skeleton w="60%" h="3rem" /></div>{/if}
{:else}
  <a class="skip" href="#main">{t('app.skip')}</a>
  <Header />
  <div class="body" class:chat={ui.chatOpen && !ui.phone} style:--chat-w="{ui.chatW}px">
    <main id="main" tabindex="-1">
      {#if !session.ready}
        <div class="page"><Skeleton w="260px" h="1.6rem" /><Skeleton w="100%" h="120px" r="16px" /><Skeleton w="100%" h="360px" r="16px" /></div>
      {:else if r.name === 'home'}<Home />
      {:else if r.name === 'board'}{#key r.slug}<Board slug={r.slug} />{/key}
      {:else if r.name === 'evals'}{#key r.slug}<Evals slug={r.slug} />{/key}
      {:else if r.name === 'eval'}{#if Lazy}{#key r.n}<Lazy slug={r.slug} n={r.n} />{/key}{:else}<div class="page"><Skeleton w="100%" h="300px" r="16px" /></div>{/if}
      {:else if r.name === 'control'}{#if Lazy}<Lazy slug={r.slug} />{:else}<div class="page"><Skeleton w="100%" h="400px" r="16px" /></div>{/if}
      {:else if r.name === 'appearance'}<Appearance />
      {:else if r.name === 'data' || r.name === 'groups' || r.name === 'admin'}<Soon kind={r.name} />
      {:else}<Soon kind="notfound" />{/if}
    </main>

    {#if !ui.phone}
      {#if ui.chatOpen}
        <div class="aside" style:width="{ui.chatW}px">
          <!-- svelte-ignore a11y_no_noninteractive_element_interactions, a11y_no_noninteractive_tabindex -->
          <div class="grip" class:on={dragging} role="separator" aria-orientation="vertical" aria-label={t('chat.resize')} tabindex="0" aria-valuenow={ui.chatW} aria-valuemin={320} aria-valuemax={720}
            onpointerdown={startDrag} onpointermove={onDrag} onpointerup={endDrag} onpointercancel={endDrag} onkeydown={dragKey} ondblclick={() => setChatW(380)}></div>
          <ChatPanel />
        </div>
      {/if}
    {/if}
  </div>
  {#if ui.phone}
    <BottomBar />
    {#if ui.chatSheet}<ChatPanel sheet onclose={() => (ui.chatSheet = false)} />{/if}
  {/if}
{/if}

{#if isMock && !tv}<MockBar />{/if}

<div class="toasts" aria-live="polite">
  {#each toasts.list as to (to.id)}
    <div class="toast glass glass-strong"><Icon name={to.kind === 'fault' ? 'circle-x' : 'check'} size={16} /><span>{to.text}</span>
      {#if to.undo}<button class="btn sm" onclick={() => { to.undo?.(); dismiss(to.id); }}><Icon name="undo-2" size={14} />{t('common.undo')}</button>{/if}
      <button class="icon-btn s" onclick={() => dismiss(to.id)} aria-label={t('common.close')}><Icon name="x" size={14} /></button></div>
  {/each}
</div>

<style>
  .skip { position: fixed; left: 8px; top: -60px; z-index: 300; background: var(--accent-3); color: var(--accent-ink); padding: 8px 14px; border-radius: var(--radius-md); } .skip:focus { top: 8px; }
  .body { display: flex; align-items: flex-start; min-height: calc(100dvh - var(--header-h)); }
  main { flex: 1; min-width: 0; outline: none; } 
  .aside { position: sticky; top: var(--header-h); height: calc(100dvh - var(--header-h)); flex: none; display: flex; }
  .aside :global(.chat) { flex: 1; min-width: 0; }
  .grip { position: absolute; left: -4px; top: 0; bottom: 0; width: 9px; cursor: col-resize; z-index: 5; touch-action: none; }
  .grip::after { content: ''; position: absolute; left: 4px; top: 0; bottom: 0; width: 2px; background: transparent; transition: background var(--d1); }
  .grip:hover::after, .grip.on::after, .grip:focus-visible::after { background: var(--accent-3); } .grip:focus-visible { outline: none; }
  @media (max-width: 720px) { main { padding-bottom: calc(72px + env(safe-area-inset-bottom)); } }
  .toasts { position: fixed; z-index: 150; left: 50%; transform: translateX(-50%); bottom: 24px; display: flex; flex-direction: column; gap: 8px; align-items: center; pointer-events: none; width: min(560px, calc(100vw - 24px)); }
  .toast { pointer-events: auto; display: flex; align-items: center; gap: 10px; padding: 8px 8px 8px 14px; border-radius: var(--radius-lg); box-shadow: var(--shadow-2); animation: tin var(--d3) var(--ease); max-width: 100%; font-size: 0.92rem; } .toast span { flex: 1; min-width: 0; }
  .toast > :global(svg:first-child) { color: var(--ok); } .icon-btn.s { width: 28px; height: 28px; }
  @keyframes tin { from { opacity: 0; transform: translateY(14px); } }
  @media (max-width: 720px) { .toasts { bottom: calc(76px + env(safe-area-inset-bottom)); } }
  .tvsk { padding: 40px; }
</style>
