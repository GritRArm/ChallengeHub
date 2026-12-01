<!--
  Skeleton.svelte
  Shows: Grey shimmer block shown instead of a spinner while data loads, sized to avoid layout shift.
  API data: None.
-->
<script lang="ts">
  let { w = '100%', h = '1rem', r = '6px' }: { w?: string; h?: string; r?: string } = $props();
</script>
<span class="sk" style:width={w} style:height={h} style:border-radius={r}></span>
<style>
  .sk { display: block; background: linear-gradient(100deg, var(--s2) 30%, var(--s3) 50%, var(--s2) 70%); background-size: 300% 100%; animation: sk 1.6s ease-in-out infinite; opacity: 0.8; }
  @keyframes sk { from { background-position: 100% 0; } to { background-position: 0 0; } }
  :global([data-motion='off']) .sk, :global([data-motion='reduced']) .sk { animation: none; }
</style>
