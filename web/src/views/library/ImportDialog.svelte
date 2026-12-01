<!--
  ImportDialog.svelte
  Shows: "Import YOLO zip" in a dialog over the library: pick the challenge whose classes the zip's class ids map to, then the three import steps.
  API data: none itself; the steps (views/data/Import.svelte) use POST /api/gt/imports, GET/DELETE /api/gt/imports/<id>, POST .../commit.
-->
<script lang="ts">
  import Modal from '../../lib/components/Modal.svelte';
  import Import from '../data/Import.svelte';
  import { tt } from '../../lib/teacherTexts.svelte';

  let { challenges, slug, onclose, onDone }: { challenges: { slug: string; title: string; state?: string }[]; slug: string; onclose: () => void; onDone: () => void } = $props();
  // svelte-ignore state_referenced_locally
  let pick = $state(challenges.some((c) => c.slug === slug) ? slug : challenges[0]?.slug ?? '');
  const close = () => { onDone(); onclose(); };
</script>

<Modal title={tt('lib.import_title')} onclose={close} wide>
  {#if !challenges.length}
    <p class="t-info">{tt('lib.import_need_challenge')}</p>
  {:else}
    <div class="t-fld ch"><label for="im-ch">{tt('lib.import_challenge')}</label>
      <select id="im-ch" class="input" bind:value={pick}>{#each challenges as c (c.slug)}<option value={c.slug}>{c.title}</option>{/each}</select>
      <small>{tt('lib.import_challenge_hint')}</small></div>
    {#key pick}<Import slug={pick} onopen={close} />{/key}
  {/if}
</Modal>

<style>
  .ch { margin-bottom: 12px; max-width: 26rem; }
</style>
