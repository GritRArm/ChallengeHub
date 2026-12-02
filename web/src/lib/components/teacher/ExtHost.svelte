<!--
  ExtHost.svelte
  Shows: Loads one lazy screen from the extra route table (teacher, data, validator), checks the role, and shows a skeleton meanwhile.
         A file that fails to load (busy hub, hub just updated) is tried once more, then "could not be loaded" with
         Reload - never "Page not found" for a page that exists (screenshot run finding).
  API data: None itself; the screen fetches its own data.
-->
<script lang="ts">
  import type { Component } from 'svelte';
  import Skeleton from '../Skeleton.svelte';
  import Soon from '../../../views/Soon.svelte';
  import type { ExtMatch } from '../../extRoutes';
  import { session } from '../../session.svelte';
  import { router } from '../../router.svelte';
  import { t } from '../../i18n.svelte';

  let { ext }: { ext: ExtMatch } = $props();
  let Comp = $state<Component<any> | null>(null);
  let failed = $state(false);
  const allowed = $derived(!!session.me && ext.route.roles.includes(session.me.role));

  $effect(() => {
    const load = ext.route.component;
    let live = true;
    Comp = null; failed = false;
    load().then((m) => { if (live) Comp = m.default; })
      .catch(() => new Promise((res) => setTimeout(res, 1200)).then(load).then((m) => { if (live) Comp = m.default; }))   // one retry
      .catch(() => { if (live) failed = true; });
    return () => { live = false; };
  });
</script>

{#if failed}
  <div class="page"><div class="empty glass" role="alert"><h3>{t('app.load_failed')}</h3><p>{t('app.load_failed_hint')}</p>
    <button class="btn primary" onclick={() => location.reload()}>{t('app.reload')}</button></div></div>
{:else if !session.me}
  <div class="page"><Skeleton w="260px" h="1.6rem" /><Skeleton w="100%" h="120px" r="16px" /></div>
{:else if !allowed}
  <Soon kind="notfound" />
{:else if Comp}
  {#key router.route.path}<Comp slug={ext.params.slug ?? ''} params={ext.params} query={router.route.query} />{/key}
{:else}
  <div class="page"><Skeleton w="260px" h="1.6rem" /><Skeleton w="100%" h="120px" r="16px" /><Skeleton w="100%" h="320px" r="16px" /></div>
{/if}
