<!--
  RemoveDialog.svelte
  Shows: What "Remove" does for the selected pictures: take them out of the open folder or pool, or delete them (kept while an eval used them,
         D-33). Deleting asks for a reason.
  API data: POST /api/library/folders/<id>/remove, POST /api/library/unsend, POST /api/library/delete.
-->
<script lang="ts">
  import Modal from '../../lib/components/Modal.svelte';
  import { tt } from '../../lib/teacherTexts.svelte';
  import { tapi, errText } from '../../lib/api/teacher';
  import { toast } from '../../lib/toast.svelte';
  import type { Folder } from './types';

  let { ids, here, onclose, onDone }: { ids: number[]; here: Folder | null; onclose: () => void; onDone: () => void } = $props();
  const canLeave = $derived(!!here && (here.kind === 'folder' || here.kind === 'pool'));
  let mode = $state<'leave' | 'delete'>('delete');
  let reason = $state('');
  let busy = $state(false);
  let err = $state('');
  $effect(() => { mode = canLeave ? 'leave' : 'delete'; });

  async function go(e: Event) {
    e.preventDefault();
    if (busy) return;
    busy = true; err = '';
    try {
      if (mode === 'leave' && here!.kind === 'folder') {
        const r = await tapi.post(`/api/library/folders/${here!.folder_id}/remove`, { image_ids: ids });
        toast(tt('lib.removed_folder', { n: r.removed, name: here!.name }));
      } else if (mode === 'leave') {
        const r = await tapi.post('/api/library/unsend', { image_ids: ids, slug: here!.slug, split: here!.split });
        toast(tt('lib.removed_pool', { n: r.removed.length, pool: tt(`pool.${here!.split}`) }));
      } else {
        const r = await tapi.post('/api/library/delete', { image_ids: ids, reason: reason.trim() });
        toast(tt('lib.deleted', { purged: r.purged, retired: r.retired }) + (r.skipped.length ? ' ' + tt('lib.skipped', { n: r.skipped.length }) : ''));
      }
      onDone(); onclose();
    } catch (x) { err = errText(x); busy = false; }
  }
</script>

<Modal title={tt('lib.remove_title', { n: ids.length })} {onclose}>
  <form onsubmit={go} class="f">
    {#if canLeave}
      <label class="opt"><input type="radio" bind:group={mode} value="leave" />{here!.kind === 'folder' ? tt('lib.remove_from_folder', { name: here!.name }) : tt('lib.remove_from_pool', { pool: tt(`pool.${here!.split}`) })}</label>
    {/if}
    <label class="opt"><input type="radio" bind:group={mode} value="delete" />{tt('lib.remove_delete')}</label>
    {#if mode === 'delete'}
      <p class="t-note">{tt('lib.remove_delete_hint')}</p>
      <div class="t-fld"><label for="rd-r">{tt('confirm.reason')}</label><input id="rd-r" class="input" bind:value={reason} autocomplete="off" /></div>
    {/if}
    {#if err}<p class="t-err" role="alert">{err}</p>{/if}
    <div class="foot"><button type="button" class="btn ghost" onclick={onclose}>{tt('common.cancel')}</button>
      <button type="submit" class="btn" class:danger={mode === 'delete'} class:primary={mode === 'leave'} disabled={busy}>{mode === 'delete' ? tt('lib.delete') : tt('lib.remove')}</button></div>
  </form>
</Modal>

<style>
  .f { display: flex; flex-direction: column; gap: 10px; } .foot { display: flex; justify-content: flex-end; gap: 8px; padding-top: 4px; }
  .opt { display: flex; align-items: center; gap: 10px; padding: 10px 12px; border-radius: var(--radius-md); background: var(--s2); border: 1px solid var(--border); cursor: pointer; } .opt input { accent-color: var(--accent-3); }
</style>
