<!--
  NameDialog.svelte
  Shows: A small dialog to type a folder name (new folder or rename). Shows the server's own error (name taken, too long).
  API data: None itself; `run(name)` is the caller's API call (POST /api/library/folders or PATCH /api/library/folders/<id>).
-->
<script lang="ts">
  import Modal from '../../lib/components/Modal.svelte';
  import { tt } from '../../lib/teacherTexts.svelte';
  import { errText } from '../../lib/api/teacher';

  let { title, initial = '', action, run, onclose }: { title: string; initial?: string; action: string; run: (name: string) => Promise<unknown>; onclose: () => void } = $props();
  // svelte-ignore state_referenced_locally
  let name = $state(initial);
  let busy = $state(false);
  let err = $state('');
  async function go(e: Event) {
    e.preventDefault();
    if (!name.trim() || busy) return;
    busy = true; err = '';
    try { await run(name.trim()); onclose(); } catch (x) { err = errText(x); busy = false; }
  }
</script>

<Modal {title} {onclose}>
  <form onsubmit={go} class="f">
    <div class="t-fld"><label for="nd-n">{tt('lib.folder_name')}</label><!-- svelte-ignore a11y_autofocus --><input id="nd-n" class="input" bind:value={name} maxlength="60" autocomplete="off" autofocus /></div>
    {#if err}<p class="t-err" role="alert">{err}</p>{/if}
    <div class="foot"><button type="button" class="btn ghost" onclick={onclose}>{tt('common.cancel')}</button><button type="submit" class="btn primary" disabled={!name.trim() || busy}>{action}</button></div>
  </form>
</Modal>

<style>
  .f { display: flex; flex-direction: column; gap: 12px; } .foot { display: flex; justify-content: flex-end; gap: 8px; }
</style>
