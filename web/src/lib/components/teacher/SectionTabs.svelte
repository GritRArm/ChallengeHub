<!--
  SectionTabs.svelte
  Shows: Page title and the tab strip of one area (Data, Admin or Validator tools); the strip scrolls sideways on phones.
  API data: None.
-->
<script lang="ts">
  import type { Snippet } from 'svelte';
  import Icon from '../Icon.svelte';
  import { link } from '../../router.svelte';
  import { tt } from '../../teacherTexts.svelte';
  import { session } from '../../session.svelte';
  import { adminPath, chPath } from '../../paths';

  let { area, slug, active, children }: { area: 'data' | 'admin' | 'validate'; slug: string; active: string; children?: Snippet } = $props();
  const TABS: Record<string, { id: string; path: string; icon: string; teacher?: boolean; validator?: boolean }[]> = {
    data: [
      { id: 'images', path: '', icon: 'images' }, { id: 'upload', path: '/upload', icon: 'upload' }, { id: 'import', path: '/import', icon: 'file-archive' },
      { id: 'pools', path: '/pools', icon: 'layers' }, { id: 'inbox', path: '/inbox', icon: 'inbox' }, { id: 'export', path: '/export', icon: 'download' },
    ],
    admin: [
      { id: 'users', path: '', icon: 'users' }, { id: 'entrants', path: '/entrants', icon: 'trophy' }, { id: 'classes', path: '/classes', icon: 'layout-grid' },
      { id: 'gogs', path: '/gogs', icon: 'link-2' }, { id: 'site', path: '/site', icon: 'sliders-horizontal' }, { id: 'audit', path: '/audit', icon: 'clipboard-list' },
      { id: 'health', path: '/health', icon: 'heart-pulse' },
    ],
    validate: [
      { id: 'code', path: '', icon: 'file-code' }, { id: 'flags', path: '/flags', icon: 'flag' }, { id: 'notes', path: '/notes', icon: 'message-circle' },
      { id: 'rerun', path: '/rerun', icon: 'refresh-cw' }, { id: 'contribute', path: '/contribute', icon: 'image-plus', validator: true },
      { id: 'ties', path: '/ties', icon: 'scale', teacher: true },
    ],
  };
  // Contribute is the validators' own page (the teacher adds photos in the Images library; its API refuses a teacher: 404)
  // with no challenge yet only the school-wide admin pages exist (Entrants belongs to a challenge)
  const tabs = $derived(TABS[area].filter((x) => (!x.teacher || session.me?.role === 'teacher') && (!x.validator || session.me?.role === 'validator') && (slug || x.id !== 'entrants')));
  const href = (path: string) => (area === 'admin' ? adminPath(slug, path) : `/c/${slug}/${area}${path}`);
</script>

<div class="head">
  <h1>{tt(`${area}.title`)}</h1>
  {#if children}<span class="spacer"></span>{@render children()}{/if}
</div>
<nav class="tabs noscrollbar" aria-label={tt(`${area}.title`)}>
  <div class="seg">
    {#each tabs as x (x.id)}
      <a class="tab" href={href(x.path)} use:link aria-current={active === x.id ? 'page' : undefined} class:on={active === x.id}><Icon name={x.icon} size={15} />{tt(`${area}.tab.${x.id}`)}</a>
    {/each}
    {#if area === 'admin'}<a class="tab" href={chPath(slug, '/control', '/challenges/new')} use:link><Icon name="settings" size={15} />{tt('admin.tab.control')}</a>{/if}
  </div>
</nav>

<style>
  .head { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
  .tabs { overflow-x: auto; margin-inline: calc(var(--gutter) * -1); padding-inline: var(--gutter); }
  .seg { flex-wrap: nowrap; }
  .tab { display: inline-flex; align-items: center; gap: 6px; padding: 5px 12px; border-radius: calc(var(--radius-md) - 3px); color: var(--t2); font-weight: 560; font-size: 0.88rem; white-space: nowrap; transition: background var(--d1), color var(--d1); }
  .tab:hover { color: var(--t1); text-decoration: none; }
  .tab.on { background: var(--s3); color: var(--t1); box-shadow: 0 0 0 1px var(--border-strong); }
</style>
