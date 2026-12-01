<!--
  ActionBar.svelte
  Shows: The bar at the bottom while pictures are selected: "N selected", Label them, Mark reviewed, Send to [challenge] [pool] Send, Move to
         folder, Remove and Clear. In "Validator photos" it offers Accept / Reject instead of the sorting actions.
  API data: None itself; the library page runs the actions (POST /api/library/*, /api/gt/inbox/decide).
-->
<script lang="ts">
  import Icon from '../../lib/components/Icon.svelte';
  import AssignBar from '../../lib/components/teacher/AssignBar.svelte';
  import Popover from '../../shell/Popover.svelte';
  import { tt } from '../../lib/teacherTexts.svelte';
  import type { Folder } from './types';

  let { ids, folders, challenges, validator = false, busy = false, assign = $bindable(), onlabel, onreview, onsent, onmove, onnewfolder, onremove, onclear, onaccept, onreject }: {
    ids: number[]; folders: Folder[]; challenges: { slug: string; title: string; state?: string }[]; validator?: boolean; busy?: boolean; assign?: AssignBar;
    onlabel: () => void; onreview: () => void; onsent: (r: { assigned: number[]; slug: string; split: string }) => void;
    onmove: (folderId: number) => void; onnewfolder: () => void; onremove: () => void; onclear: () => void; onaccept: () => void; onreject: () => void;
  } = $props();
  let slug = $state('');
  let split = $state('live');
  const mine = $derived(folders.filter((f) => f.kind === 'folder'));
</script>

<div class="bar glass glass-strong" role="toolbar" aria-label={tt('lib.bar')}>
  <b class="num cnt" aria-live="polite">{tt('lib.n_selected', { n: ids.length })}</b>
  <button class="btn" onclick={onlabel}><Icon name="square-pen" size={15} />{tt('lib.label_them')}</button>
  {#if validator}
    <button class="btn primary" disabled={busy} onclick={onaccept}><Icon name="check" size={15} />{tt('inbox.accept')}</button>
    <button class="btn" disabled={busy} onclick={onreject}><Icon name="ban" size={15} />{tt('inbox.reject')}</button>
  {:else}
    <button class="btn" disabled={busy} onclick={onreview}><Icon name="check-check" size={15} />{tt('lib.mark_reviewed')}</button>
    <span class="sep"></span>
    {#if challenges.length}<AssignBar bind:this={assign} {ids} {challenges} bind:slug bind:split onDone={onsent} />{/if}
    <span class="sep"></span>
    <Popover align="start" label={tt('lib.move_to')}>
      {#snippet trigger()}<span class="btn"><Icon name="folder" size={15} />{tt('lib.move_to')}</span>{/snippet}
      {#snippet children(close)}
        <div class="up">
          {#each mine as f (f.id)}<button class="mi" onclick={() => { close(); onmove(f.folder_id!); }}><Icon name="folder" size={14} />{f.name}<span class="faint num">{f.count}</span></button>{/each}
          <button class="mi new" onclick={() => { close(); onnewfolder(); }}><Icon name="folder-plus" size={14} />{tt('lib.new_folder')}</button>
        </div>
      {/snippet}
    </Popover>
    <button class="btn" disabled={busy} onclick={onremove}><Icon name="trash" size={15} />{tt('lib.remove')}</button>
  {/if}
  <button class="btn clear" onclick={onclear}>{tt('lib.clear')}</button>
</div>

<style>
  .bar { position: sticky; bottom: 16px; z-index: 30; margin: 14px auto 0; width: 100%; max-width: 1180px; display: flex; align-items: center; gap: 10px; flex-wrap: wrap; padding: 12px 16px; border-radius: 14px; border: 1px solid var(--border-strong); box-shadow: var(--shadow-2); box-sizing: border-box; }
  .cnt { font-size: 1rem; } .sep { width: 1px; height: 26px; background: var(--border-strong); } .clear { margin-left: auto; }
  .up { display: flex; flex-direction: column; max-height: 300px; overflow: auto; position: relative; }
  .mi { all: unset; display: flex; align-items: center; gap: 8px; width: 100%; box-sizing: border-box; padding: 8px 12px; border-radius: var(--radius-sm); cursor: pointer; color: var(--t1); font-size: 0.92rem; } .mi .faint { margin-left: auto; }
  .mi:hover, .mi:focus-visible { background: var(--accent-1); } .mi.new { color: var(--accent-5); }
  .bar :global(.menu) { top: auto; bottom: calc(100% + 8px); }
  @media (max-width: 720px) { .bar { bottom: calc(72px + env(safe-area-inset-bottom)); } .sep { display: none; } }
</style>
