<!--
  FolderTree.svelte
  Shows: The left column of the library: All images, Unsorted, Validator photos (with the "N new" badge), Challenges with their Sample / Live / Final
         pools (Final shows a lock), My folders with rename / delete, and "+ New folder". Pools and folders accept dropped selected pictures
         (the grid marks them with data-drop).
  API data: the rows of GET /api/library/folders (loaded by the page).
-->
<script lang="ts">
  import Icon from '../../lib/components/Icon.svelte';
  import { tt } from '../../lib/teacherTexts.svelte';
  import type { Folder } from './types';

  let { folders, current, onpick, onnew, onrename, ondelete }: {
    folders: Folder[]; current: string; onpick: (id: string) => void; onnew: () => void; onrename: (f: Folder) => void; ondelete: (f: Folder) => void;
  } = $props();
  const fixed = $derived(folders.filter((f) => f.kind === 'all' || f.kind === 'unsorted' || f.kind === 'validator'));
  const rows = $derived(folders.filter((f) => f.kind === 'challenge' || f.kind === 'pool'));
  const mine = $derived(folders.filter((f) => f.kind === 'folder'));
  const ico = (k: string) => (k === 'all' ? 'layout-grid' : k === 'unsorted' ? 'inbox' : k === 'validator' ? 'shield' : k === 'challenge' ? 'trophy' : 'folder');
  const label = (f: Folder) => (f.kind === 'all' ? tt('lib.f.all') : f.kind === 'unsorted' ? tt('lib.f.unsorted') : f.kind === 'validator' ? tt('lib.f.validator') : f.name);
</script>

<nav class="tree" aria-label={tt('lib.folders')}>
  {#each fixed as f (f.id)}
    <button class="fold" class:on={current === f.id} aria-current={current === f.id ? 'true' : undefined} onclick={() => onpick(f.id)}>
      <Icon name={ico(f.kind)} size={17} />{label(f)}
      {#if f.kind === 'validator' && f.new}<span class="new">{tt('lib.n_new', { n: f.new })}</span>{:else}<span class="n num">{f.count}</span>{/if}
    </button>
  {/each}

  <div class="sec">{tt('lib.challenges')}</div>
  {#each rows as f (f.id)}
    {#if f.kind === 'challenge'}
      <button class="fold" class:on={current === f.id} aria-current={current === f.id ? 'true' : undefined} onclick={() => onpick(f.id)}>
        <Icon name="trophy" size={17} /><span class="t">{f.name}{f.state === 'draft' ? ` · ${tt('lib.draft')}` : ''}</span><span class="n num">{f.count}</span>
      </button>
    {:else}
      <button class="fold sub" class:on={current === f.id} aria-current={current === f.id ? 'true' : undefined} data-drop={f.id} onclick={() => onpick(f.id)}>
        {#if f.split === 'final'}<Icon name="lock" size={13} />{/if}<span class="t">{tt(`lib.pool_tree.${f.split}`)}</span><span class="n num">{f.count}</span>
      </button>
    {/if}
  {:else}<p class="none">{tt('lib.no_challenges')}</p>{/each}

  <div class="sec">{tt('lib.my_folders')}</div>
  {#each mine as f (f.id)}
    <div class="row">
      <button class="fold" class:on={current === f.id} aria-current={current === f.id ? 'true' : undefined} data-drop={f.id} onclick={() => onpick(f.id)}>
        <Icon name="folder" size={17} /><span class="t">{f.name}</span><span class="n num">{f.count}</span>
      </button>
      <span class="acts"><button class="icon-btn s" onclick={() => onrename(f)} aria-label={tt('lib.rename_folder', { name: f.name })}><Icon name="pencil" size={13} /></button>
        <button class="icon-btn s" onclick={() => ondelete(f)} aria-label={tt('lib.delete_folder', { name: f.name })}><Icon name="trash" size={13} /></button></span>
    </div>
  {/each}
  <button class="fold newf" onclick={onnew}><Icon name="folder-plus" size={17} />{tt('lib.new_folder')}</button>
  <p class="tip">{tt('lib.tip_drag')}</p>
</nav>

<style>
  .tree { display: flex; flex-direction: column; gap: 1px; }
  .fold { all: unset; box-sizing: border-box; display: flex; align-items: center; gap: 9px; padding: 7px 10px; border-radius: 8px; color: var(--t2); font-size: 0.92rem; cursor: pointer; width: 100%; transition: background var(--d1), color var(--d1); }
  .fold:hover { background: var(--s2); color: var(--t1); } .fold.on { background: var(--accent-1); color: var(--t1); } .fold:focus-visible { outline: 2px solid var(--accent-3); outline-offset: -2px; }
  .fold:global(.drop-over) { background: var(--accent-2); color: var(--t1); box-shadow: 0 0 0 2px var(--accent-3) inset; }
  .t { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .fold > .n { margin-left: auto; font-size: 0.78rem; color: var(--t3); } .t + .n { margin-left: 0; }
  .sub { padding-left: 34px; font-size: 0.86rem; }
  .sec { font-size: 0.68rem; letter-spacing: 0.08em; text-transform: uppercase; color: var(--t3); font-weight: 650; margin: 16px 10px 6px; }
  .new { margin-left: auto; font-size: 0.7rem; font-weight: 700; padding: 1px 7px; border-radius: 9px; background: var(--accent-3); color: var(--accent-ink); }
  .row { position: relative; } .row .acts { position: absolute; right: 4px; top: 50%; transform: translateY(-50%); display: none; gap: 0; background: var(--s2); border-radius: 8px; }
  .row:hover .acts, .row:focus-within .acts { display: inline-flex; } .row:hover .n, .row:focus-within .n { visibility: hidden; }
  .icon-btn.s { width: 26px; height: 26px; }
  .newf { color: var(--accent-5); } .none, .tip { font-size: 0.78rem; color: var(--t3); margin: 8px 10px 0; line-height: 1.5; }
</style>
