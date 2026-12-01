<!--
  ExtHost.svelte
  Shows: hosts one extra (teacher / validator) screen: lazy-loads its component, checks the role, passes the address
         parts (":slug" ...) as props, and shows a skeleton while it loads.
  API data: none of its own (the hosted page loads its data).
-->
<script lang="ts">
  import type { Component } from 'svelte';
  import Skeleton from '$lib/components/Skeleton.svelte';
  import Soon from '../../../views/Soon.svelte';
  import type { ExtMatch } from '$lib/extRoutes';
  import { session } from '$lib/session.svelte';

  let { ext }: { ext: ExtMatch } = $props();
  let Page = $state<Component<any> | null>(null); // eslint-disable-line @typescript-eslint/no-explicit-any
  const allowed = $derived(!ext.route.roles.length || ext.route.roles.includes(session.me?.role ?? 'student'));
  $effect(() => {
    const load = ext.route.component;
    Page = null;
    if (allowed) load().then((m) => (Page = m.default));
  });
</script>

{#if !allowed}<Soon kind="notfound" />
{:else if Page}<Page {...ext.params} />
{:else}<div class="page"><Skeleton w="260px" h="1.6rem" /><Skeleton w="100%" h="300px" r="16px" /></div>{/if}
