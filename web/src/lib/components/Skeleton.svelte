<!--
  Skeleton.svelte
  Shows: Grey shimmer block shown instead of a spinner while data loads, sized to avoid layout shift. It only appears after 150 ms, so a fast load never flashes it.
  API data: None.
-->
<script lang="ts">
  let { w = '100%', h = '1rem', r = '6px' }: { w?: string; h?: string; r?: string } = $props();
</script>
<span class="sk" style:width={w} style:height={h} style:border-radius={r}></span>
<style>
  /* invisible for the first 150 ms: a fast answer replaces it before it ever shows, so nothing flashes */
  .sk { display: block; background: linear-gradient(100deg, var(--s2) 30%, var(--s3) 50%, var(--s2) 70%); background-size: 300% 100%; opacity: 0; animation: skin 1ms linear 150ms forwards, sk 1.6s ease-in-out infinite; }
  @keyframes skin { to { opacity: 0.8; } }
  @keyframes sk { from { background-position: 100% 0; } to { background-position: 0 0; } }
  :global([data-motion='off']) .sk, :global([data-motion='reduced']) .sk { animation: skin 1ms linear 150ms forwards; }
</style>
