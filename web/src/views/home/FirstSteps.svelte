<!--
  FirstSteps.svelte
  Shows: Teacher Home before the first challenge exists (a fresh install): the five "first time" steps from the teacher
         guide, each a link to the page where it is done, with a tick when the hub already sees it done.
         Order: Gogs, sandbox, classes, first challenge, images (a labelled zip needs the challenge's classes; P-30).
  API data: GET /api/admin/health (gogs.state, sandbox_ok, needs_calibration), GET /api/classes, GET /api/library/folders.
-->
<script lang="ts">
  import { onMount } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import { tapi } from '../../lib/api/teacher';
  import { t } from '../../lib/i18n.svelte';
  import { link } from '../../lib/router.svelte';

  let done = $state<Record<string, boolean>>({});
  onMount(async () => {
    const [h, c, f] = await Promise.all([
      tapi.get('/api/admin/health').catch(() => null),
      tapi.get('/api/classes').catch(() => null),
      tapi.get('/api/library/folders').catch(() => null),
    ]);
    done = {
      gogs: h?.gogs?.state === 'ok',
      sandbox: !!h?.sandbox_ok && !h?.needs_calibration,
      classes: (c?.classes?.length ?? 0) > 0,
      challenge: (f?.folders ?? []).some((x: { kind: string }) => x.kind === 'challenge'),
      // images are "done" once some sit in a challenge's pools (uploaded but unsent photos are not ready yet)
      images: (f?.folders ?? []).some((x: { kind: string; count: number }) => x.kind === 'pool' && x.count > 0),
    };
  });
  const STEPS = [
    { id: 'gogs', href: '/admin/gogs', icon: 'link-2' },
    { id: 'sandbox', href: '/admin/health', icon: 'shield-check' },
    { id: 'classes', href: '/admin/classes', icon: 'users' },
    { id: 'challenge', href: '/challenges/new', icon: 'trophy' },                 // before images: a zip import needs the classes
    { id: 'images', href: '/images', icon: 'images' },
  ];
  const nextId = $derived(STEPS.find((x) => !done[x.id])?.id ?? '');   // the first step not done yet stands out
</script>

<section class="glass first" aria-label={t('home.first.title')}>
  <header><h2>{t('home.first.title')}</h2></header>
  <p class="faint sub">{t('home.first.sub')}</p>
  <ol>
    {#each STEPS as s, i (s.id)}
      <li class:ok={done[s.id]}>
        <a href={s.href} use:link class:primary={s.id === nextId}>
          <span class="n">{#if done[s.id]}<Icon name="check" size={16} />{:else}{i + 1}{/if}</span>
          <span class="col" style="gap:1px"><b>{t(`home.first.${s.id}`)}</b><span class="faint">{t(`home.first.${s.id}_sub`)}</span></span>
          <span class="go">{#if done[s.id]}<span class="chip ok">{t('home.first.done')}</span>{/if}<Icon name="chevron-right" size={16} /></span>
        </a>
      </li>
    {/each}
  </ol>
</section>

<style>
  .first { padding-bottom: 10px; min-width: 0; }
  header { padding: 14px 16px 2px; }
  .sub { padding: 0 16px; margin: 0 0 8px; font-size: 0.88rem; }
  ol { list-style: none; margin: 0; padding: 0 10px; display: flex; flex-direction: column; gap: 6px; }
  a { display: grid; grid-template-columns: 32px minmax(0, 1fr) auto; gap: 12px; align-items: center; padding: 10px 10px; border: 1px solid var(--border);
    border-radius: var(--radius-md); color: inherit; text-decoration: none; transition: border-color var(--d1), background var(--d1); }
  a:hover { border-color: var(--accent-3); background: var(--s1); text-decoration: none; }
  a:focus-visible { outline: 2px solid var(--accent-3); outline-offset: 2px; }
  a.primary { border-color: var(--accent-3); background: var(--accent-1); }
  .n { width: 32px; height: 32px; border-radius: 50%; display: grid; place-items: center; font-weight: 700; background: var(--s2); color: var(--t2); }
  .ok .n { background: var(--ok-bg, var(--accent-1)); color: var(--ok); }
  .faint { font-size: 0.84rem; }
  .go { display: inline-flex; align-items: center; gap: 8px; color: var(--t3); }
  .chip.ok { color: var(--ok); }
</style>
