<!--
  ExtHost.svelte
  Shows: Loads one lazy screen from the extra route table (teacher, data, validator), checks the role, and shows a skeleton meanwhile.
  API data: None itself; the screen fetches its own data.
-->
<script lang="ts">
  import type { Component } from 'svelte';
  import Skeleton from '../Skeleton.svelte';
  import Soon from '../../../views/Soon.svelte';
  import type { ExtMatch } from '../../extRoutes';
  import { session } from '../../session.svelte';
  import { router } from '../../router.svelte';

  let { ext }: { ext: ExtMatch } = $props();
  let Comp = $state<Component<any> | null>(null);
  let failed = $state(false);
  const allowed = $derived(!!session.me && ext.route.roles.includes(session.me.role));

  $effect(() => {
    const load = ext.route.component;
    let live = true;
    Comp = null; failed = false;
    load().then((m) => { if (live) Comp = m.default; }).catch(() => { if (live) failed = true; });
    return () => { live = false; };
  });
</script>

{#if !allowed || failed}
  <Soon kind="notfound" />
{:else if Comp}
  {#key router.route.path}<Comp slug={ext.params.slug ?? ''} params={ext.params} query={router.route.query} />{/key}
{:else}
  <div class="page"><Skeleton w="260px" h="1.6rem" /><Skeleton w="100%" h="120px" r="16px" /><Skeleton w="100%" h="320px" r="16px" /></div>
{/if}
