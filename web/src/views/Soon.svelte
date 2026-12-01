<!--
  Soon.svelte
  Shows: Placeholder for screens that arrive in later milestones (Data, Groups, Admin) and for unknown addresses. Says what comes next.
  API data: None.
-->
<script lang="ts">
  import Icon from '../lib/components/Icon.svelte';
  import { t } from '../lib/i18n.svelte';
  import { link } from '../lib/router.svelte';
  let { kind }: { kind: string } = $props();
  const icon = $derived(({ data: 'database', groups: 'users', admin: 'settings', notfound: 'circle-question-mark' } as Record<string, string>)[kind] ?? 'sparkles');
</script>
<div class="page">
  <div class="empty glass" style="padding:64px 20px">
    <div class="ico"><Icon name={icon} size={24} /></div>
    <h3>{t(`soon.${kind}.title`)}</h3>
    <p>{t(`soon.${kind}.body`)}</p>
    <a class="btn" href="/" use:link>{t('nav.home')}</a>
  </div>
</div>
