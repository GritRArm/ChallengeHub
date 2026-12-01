<!--
  Markdown.svelte
  Shows: a challenge spec written in simple Markdown, drawn with our own styles (no raw HTML is ever inserted).
  API data: challenge.spec_md (text).
-->
<script lang="ts">
  import { parseMd, type Inline } from '../md';
  let { text }: { text: string } = $props();
  const blocks = $derived(parseMd(text));
</script>

{#snippet inl(parts: Inline[])}{#each parts as p}{#if p.k === 'b'}<b>{p.v}</b>{:else if p.k === 'i'}<i>{p.v}</i>{:else if p.k === 'c'}<code>{p.v}</code>{:else}{p.v}{/if}{/each}{/snippet}

<div class="md">
  {#each blocks as b}
    {#if b.t === 'h'}
      {#if b.level <= 2}<h2>{@render inl(b.inline)}</h2>{:else}<h3>{@render inl(b.inline)}</h3>{/if}
    {:else if b.t === 'p'}<p>{@render inl(b.inline)}</p>
    {:else if b.t === 'ul'}<ul>{#each b.items as it}<li>{@render inl(it)}</li>{/each}</ul>
    {:else if b.t === 'ol'}<ol>{#each b.items as it}<li>{@render inl(it)}</li>{/each}</ol>
    {:else if b.t === 'code'}<pre class="mono">{b.text}</pre>{/if}
  {/each}
</div>

<style>
  .md { display: flex; flex-direction: column; gap: 10px; line-height: 1.55; color: var(--t1); overflow-wrap: anywhere; }
  h2 { font-size: 1.15rem; margin-top: 6px; } h3 { font-size: 1rem; margin-top: 4px; } p { color: var(--t1); }
  ul, ol { margin: 0; padding-left: 22px; display: flex; flex-direction: column; gap: 4px; }
  code { background: var(--s3); padding: 1px 6px; border-radius: 5px; font-size: 0.88em; }
  pre { margin: 0; padding: 12px 14px; border-radius: var(--radius-md); background: var(--s1); border: 1px solid var(--border); overflow-x: auto; font-size: 0.85rem; }
</style>
