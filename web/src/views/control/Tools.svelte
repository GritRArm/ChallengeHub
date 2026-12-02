<!--
  Tools.svelte
  Shows: the "More tools" card at the bottom of Control: one-click links to the pages that have no tab of their own.
         This challenge: entrants and baselines, code and commits, flags, ties, mentor notes, audit re-run, image export, grades CSV.
         Whole school: people and approvals, classes, Gogs, site, health, audit log.
  API data: none (links only).
-->
<script lang="ts">
  import Icon from '../../lib/components/Icon.svelte';
  import { link } from '../../lib/router.svelte';
  import { t } from '../../lib/i18n.svelte';
  import { loadTeacherTexts, tt } from '../../lib/teacherTexts.svelte';
  import '../../lib/components/teacher/icons';          // file-code, scale, heart-pulse… live in the teacher icon set

  let { slug }: { slug: string } = $props();
  void loadTeacherTexts();                                // the link names come from en.teacher.json
  const GROUPS = $derived([
    { id: 'ch', items: [
      { key: 'admin.tab.entrants', href: `/c/${slug}/admin/entrants`, icon: 'trophy' },
      { key: 'validate.tab.code', href: `/c/${slug}/validate`, icon: 'file-code' },
      { key: 'validate.tab.flags', href: `/c/${slug}/validate/flags`, icon: 'flag' },
      { key: 'validate.tab.ties', href: `/c/${slug}/validate/ties`, icon: 'scale' },
      { key: 'validate.tab.notes', href: `/c/${slug}/validate/notes`, icon: 'message-circle' },
      { key: 'validate.tab.rerun', href: `/c/${slug}/validate/rerun`, icon: 'refresh-cw' },
      { key: 'data.tab.export', href: `/c/${slug}/data/export`, icon: 'download' },
      { key: 'tools.grades', href: `/api/challenges/${slug}/export.csv`, icon: 'download', file: true },
    ] },
    { id: 'school', items: [
      { key: 'admin.tab.users', href: `/c/${slug}/admin`, icon: 'users' },
      { key: 'admin.tab.classes', href: `/c/${slug}/admin/classes`, icon: 'layout-grid' },
      { key: 'admin.tab.gogs', href: `/c/${slug}/admin/gogs`, icon: 'link-2' },
      { key: 'admin.tab.site', href: `/c/${slug}/admin/site`, icon: 'sliders-horizontal' },
      { key: 'admin.tab.health', href: `/c/${slug}/admin/health`, icon: 'heart-pulse' },
      { key: 'admin.tab.audit', href: `/c/${slug}/admin/audit`, icon: 'clipboard-list' },
    ] },
  ]);
</script>

<section class="glass tools" aria-label={t('control.tools')}>
  <h2>{t('control.tools')}</h2>
  {#each GROUPS as g (g.id)}
    <div class="grp">
      <span class="gl faint">{t(`control.tools_${g.id}`)}</span>
      <div class="links">
        {#each g.items as x (x.key)}
          {#if 'file' in x}<a class="tl" href={x.href} download><Icon name={x.icon} size={15} />{tt(x.key)}</a>
          {:else}<a class="tl" href={x.href} use:link><Icon name={x.icon} size={15} />{tt(x.key)}</a>{/if}
        {/each}
      </div>
    </div>
  {/each}
</section>

<style>
  .tools { padding: 16px 18px; display: flex; flex-direction: column; gap: 12px; }
  h2 { font-size: 1.02rem; margin: 0; }
  .grp { display: grid; grid-template-columns: 130px minmax(0, 1fr); gap: 10px; align-items: start; }
  .gl { font-size: 0.82rem; padding-top: 7px; }
  .links { display: flex; flex-wrap: wrap; gap: 6px; }
  .tl { display: inline-flex; align-items: center; gap: 7px; height: 32px; padding: 0 12px; border-radius: var(--radius-md); background: var(--s1);
    border: var(--border-w) solid var(--border); color: var(--t1); font-size: 0.88rem; font-weight: 560; white-space: nowrap; transition: background var(--d1), border-color var(--d1); }
  .tl:hover { background: var(--s2); border-color: var(--accent-3); text-decoration: none; }
  .tl :global(svg) { color: var(--t3); }
  @media (max-width: 640px) { .grp { grid-template-columns: 1fr; gap: 6px; } .gl { padding-top: 0; } }
</style>
