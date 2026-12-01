<!--
  App.svelte
  Shows: the page frame. Decides what to show from the sign-in phase (first-time setup, sign-in, waiting for approval,
         must change password, or the app) and the address: the header, the bottom bar on phones, toasts, and the TV page full
         screen. The chat is its own full page (/chat, views/Chat.svelte); there is no chat side panel.
         Heavy or rare screens are loaded on demand (lazy imports) to keep the first load small.
  API data: GET /api/state through lib/session; every screen loads its own data.
-->
<script lang="ts">
  import { onMount, type Component } from 'svelte';
  import Header from './shell/Header.svelte';
  import BottomBar from './shell/BottomBar.svelte';
  import Home from './views/Home.svelte';
  import Board from './views/Board.svelte';
  import Evals from './views/Evals.svelte';
  import Appearance from './views/Appearance.svelte';
  import Soon from './views/Soon.svelte';
  import Skeleton from './lib/components/Skeleton.svelte';
  import Icon from './lib/components/Icon.svelte';
  import { router } from './lib/router.svelte';
  import ExtHost from '$lib/components/teacher/ExtHost.svelte';
  import { session, ui, bootSession, gate, phase } from './lib/session.svelte';
  import { loadThemes } from './lib/prefs.svelte';
  import { toasts, dismiss } from './lib/toast.svelte';
  import { startClock } from './lib/clock.svelte';
  import { t, textsProblem } from './lib/i18n.svelte';
  import { isMock } from './lib/api';
  import MockBar from './shell/MockBar.svelte';

  const r = $derived(router.route);
  const ph = $derived(phase());
  const tv = $derived(r.name === 'tv');

  /** Screens loaded on demand. Key = sign-in phase (when not signed in) or route name. */
  const loaders: Record<string, () => Promise<{ default: Component<any> }>> = { // eslint-disable-line @typescript-eslint/no-explicit-any
    setup: () => import('./views/auth/Setup.svelte'),
    signin: () => import('./views/auth/SignIn.svelte'),
    signup: () => import('./views/auth/SignUp.svelte'),
    pending: () => import('./views/auth/Pending.svelte'),
    password: () => import('./views/auth/ChangePassword.svelte'),
    gogs: () => import('./views/Account.svelte'),
    control: () => import('./views/Control.svelte'),
    eval: () => import('./views/EvalDetail.svelte'),
    tv: () => import('./views/Tv.svelte'),
    challenges: () => import('./views/student/Challenges.svelte'),
    newchallenge: () => import('./views/teacher/NewChallenge.svelte'),
    // redesign 2026-12: Discord-style chat page and the image library (teacher). Built by the redesign work.
    chat: () => import('./views/Chat.svelte'),
    images: () => import('./views/library/Library.svelte'),
    challenge: () => import('./views/student/ChallengePage.svelte'),
    model: () => import('./views/student/Model.svelte'),
    check: () => import('./views/student/PreflightResult.svelte'),
    kit: () => import('./views/student/Kit.svelte'),
    group: () => import('./views/student/GroupPage.svelte'),
  };
  const AUTH_PAGES = new Set(['setup', 'signin', 'signup', 'pending', 'password']);
  const viewKey = $derived.by(() => {
    if (tv) return 'tv';
    if (ph === 'boot') return '';
    if (ph !== 'app') return r.name === 'signup' && ph === 'signin' ? 'signup' : r.name === 'password' && ph === 'password' ? 'password' : ph;
    if (r.name === 'password') return 'password';
    return r.name;
  });
  let Lazy = $state<Component<any> | null>(null); // eslint-disable-line @typescript-eslint/no-explicit-any
  let lazyKey = '';
  $effect(() => {
    const key = viewKey;
    const load = r.ext ? undefined : loaders[key];
    if (!load) { lazyKey = ''; Lazy = null; return; }
    if (lazyKey === key && Lazy) return;
    lazyKey = key; Lazy = null;
    load().then((m) => { if (lazyKey === key) Lazy = m.default; });
  });
  /** Screens the viewer may not open show "page not found" (the server refuses them anyway): the control panel is
   *  teacher-only, and a challenge that is not in the viewer's list (a draft, for students) does not exist for them. */
  const SLUG_PAGES = new Set(['board', 'evals', 'eval', 'control', 'challenge', 'model', 'check', 'kit', 'group']);
  const blocked = $derived(
    ((r.name === 'control' || r.name === 'newchallenge' || r.name === 'images') && session.me?.role !== 'teacher') ||
    (!isMock && !!r.slug && (SLUG_PAGES.has(r.name) || !!r.ext) && session.ready && !session.challenges.some((c) => c.slug === r.slug)),
  );
  const lazyProps = $derived(r.name === 'eval' ? { slug: r.slug, n: r.n, kind: r.kind ?? 'live', entrant: Number(r.query.get('entrant')) || undefined } : { slug: r.slug, n: r.n });

  // keep the address bar in step with who is signed in
  $effect(() => { void ph; void r.path; if (session.ready) gate(); });

  onMount(() => {
    startClock();
    void bootSession();
    void loadThemes().catch(() => {});
  });

  const skeleton = $derived(!session.ready || ph === 'boot');
</script>

{#if tv}
  {#if Lazy}<Lazy slug={r.slug} />{:else}<div class="tvsk"><Skeleton w="60%" h="3rem" /></div>{/if}
{:else if skeleton}
  <div class="boot"><Skeleton w="260px" h="1.6rem" /><Skeleton w="100%" h="120px" r="16px" /><Skeleton w="100%" h="360px" r="16px" /></div>
{:else if ph !== 'app' || (r.name === 'password')}
  {#if Lazy && AUTH_PAGES.has(viewKey)}<Lazy />{:else}<div class="boot"><Skeleton w="100%" h="360px" r="16px" /></div>{/if}
{:else}
  <a class="skip" href="#main">{t('app.skip')}</a>
  {#if textsProblem.files.length}<div class="txtbanner" role="alert">{t('app.texts_broken', { files: textsProblem.files.join(', ') })}</div>{/if}
  <Header />
  <div class="body">
    <main id="main" tabindex="-1" class:full={r.name === 'chat'}>
      {#if blocked}<Soon kind="notfound" />
      {:else if r.ext}{#key r.path}<ExtHost ext={r.ext} />{/key}
      {:else if r.name === 'home'}<Home />
      {:else if r.name === 'board'}{#key r.slug}<Board slug={r.slug} />{/key}
      {:else if r.name === 'evals'}{#key r.slug}<Evals slug={r.slug} />{/key}
      {:else if r.name === 'appearance'}<Appearance />
      {:else if r.name === 'notfound'}<Soon kind="notfound" />
      {:else if Lazy}{#key `${viewKey}|${r.slug}|${r.n}|${r.kind ?? ''}|${r.query.get('entrant') ?? ''}|${r.query.get('job')}`}<Lazy {...lazyProps} />{/key}
      {:else}<div class="page"><Skeleton w="260px" h="1.6rem" /><Skeleton w="100%" h="300px" r="16px" /></div>{/if}
    </main>

  </div>
  {#if ui.phone}
    <BottomBar />
  {/if}
{/if}

{#if isMock && !tv && ph === 'app'}<MockBar />{/if}

<div class="toasts" aria-live="polite">
  {#each toasts.list as to (to.id)}
    <div class="toast glass glass-strong"><Icon name={to.kind === 'fault' ? 'circle-x' : 'check'} size={16} /><span>{to.text}</span>
      {#if to.undo}<button class="btn sm" onclick={() => { to.undo?.(); dismiss(to.id); }}><Icon name="undo-2" size={14} />{t('common.undo')}</button>{/if}
      <button class="icon-btn s" onclick={() => dismiss(to.id)} aria-label={t('common.close')}><Icon name="x" size={14} /></button></div>
  {/each}
</div>

<style>
  .txtbanner { position: sticky; top: 0; z-index: 60; padding: 8px 16px; font-size: 0.88rem; text-align: center;
    background: var(--wait-bg); color: var(--wait); border-bottom: 1px solid color-mix(in srgb, var(--wait) 40%, transparent); }
  .boot { padding: 40px var(--gutter); max-width: 720px; margin: 0 auto; display: flex; flex-direction: column; gap: 16px; }
  .skip { position: fixed; left: 8px; top: -60px; z-index: 300; background: var(--accent-3); color: var(--accent-ink); padding: 8px 14px; border-radius: var(--radius-md); } .skip:focus { top: 8px; }
  .body { display: flex; align-items: flex-start; min-height: calc(100dvh - var(--header-h)); }
  main { flex: 1; min-width: 0; outline: none; }
  @media (max-width: 720px) { main { padding-bottom: calc(72px + env(safe-area-inset-bottom)); } main.full { padding-bottom: 0; } }
  .toasts { position: fixed; z-index: 150; left: 50%; transform: translateX(-50%); bottom: 24px; display: flex; flex-direction: column; gap: 8px; align-items: center; pointer-events: none; width: min(560px, calc(100vw - 24px)); }
  .toast { pointer-events: auto; display: flex; align-items: center; gap: 10px; padding: 8px 8px 8px 14px; border-radius: var(--radius-lg); box-shadow: var(--shadow-2); animation: tin var(--d3) var(--ease); max-width: 100%; font-size: 0.92rem; } .toast span { flex: 1; min-width: 0; }
  .toast > :global(svg:first-child) { color: var(--ok); } .icon-btn.s { width: 28px; height: 28px; }
  @keyframes tin { from { opacity: 0; transform: translateY(14px); } }
  @media (max-width: 720px) { .toasts { bottom: calc(76px + env(safe-area-inset-bottom)); } }
  .tvsk { padding: 40px; }
</style>
