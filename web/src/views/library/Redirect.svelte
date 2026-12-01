<!--
  Redirect.svelte
  Shows: Nothing. Old Data addresses (/c/<slug>/data, .../upload, .../import, .../inbox, .../pools, .../label/<id>) land here and are sent on to the
         image library: /images?f=c:<slug> (and ?upload=1, ?import=1, f=validator, ?label=<id>).
  API data: None.
-->
<script lang="ts">
  import { onMount } from 'svelte';
  import Skeleton from '../../lib/components/Skeleton.svelte';
  import { navigate, router } from '../../lib/router.svelte';

  let { slug, params }: { slug: string; params: Record<string, string> } = $props();
  onMount(() => {
    const path = router.route.path;
    const f = `f=${encodeURIComponent(`c:${slug}`)}`;
    const to = /\/data\/upload$/.test(path) ? `/images?${f}&upload=1`
      : /\/data\/import$/.test(path) ? `/images?${f}&import=1`
      : /\/data\/inbox$/.test(path) ? '/images?f=validator'
      : /\/data\/label\/\d+$/.test(path) ? `/images?${f}&label=${params.id}`
      : `/images?${f}`;
    navigate(to, { replace: true });
  });
</script>

<div class="page"><Skeleton w="260px" h="1.6rem" /><Skeleton w="100%" h="320px" r="16px" /></div>
