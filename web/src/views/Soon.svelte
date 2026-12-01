<!--
  Soon.svelte
  Shows: The "page not found" message for unknown addresses and screens the viewer may not open, with a Home button.
  API data: None.
-->
<script lang="ts">
  import Icon from '../lib/components/Icon.svelte';
  import { t } from '../lib/i18n.svelte';
  import { link } from '../lib/router.svelte';
  let { kind }: { kind: string } = $props();
  const icon = 'circle-question-mark';
</script>
<div class="page">
  <div class="empty glass" style="padding:64px 20px">
    <div class="ico"><Icon name={icon} size={24} /></div>
    <h3>{t(`soon.${kind}.title`)}</h3>
    <p>{t(`soon.${kind}.body`)}</p>
    <a class="btn" href="/" use:link>{t('nav.home')}</a>
  </div>
</div>
