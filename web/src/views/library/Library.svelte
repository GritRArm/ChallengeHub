<!--
  Library.svelte
  Shows: The image library for all challenges: folder tree on the left (All, Unsorted, Validator photos, challenges with Sample/Live/Final, My folders),
         a grid of pictures with easy selection (big round checks, click anywhere once selecting, Ctrl/Shift click, drag a rectangle, Ctrl+A, Esc),
         filters (All / Not labeled / Needs review / Reviewed) and search, Upload photos, Import YOLO zip, a bottom action bar (Label them, Mark
         reviewed, Send to a challenge pool, Move to folder, Remove) and the labeling window opened over it.
  API data: GET /api/library/folders, GET /api/library/images?folder=&status=&q=&offset=&limit=, GET /api/library/ids, POST /api/library/review|move|folders,
            PATCH/DELETE /api/library/folders/<id>, POST /api/gt/inbox/decide (validator photos), GET /api/gt/pools/<id> (pool strip).
-->
<script lang="ts">
  import { onDestroy, onMount, untrack } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import Skeleton from '../../lib/components/Skeleton.svelte';
  import Confirm from '../../lib/components/teacher/Confirm.svelte';
  import ImageGrid from '../../lib/components/teacher/ImageGrid.svelte';
  import type AssignBar from '../../lib/components/teacher/AssignBar.svelte';
  import { router, setQuery } from '../../lib/router.svelte';
  import { loadTeacherTexts, tt } from '../../lib/teacherTexts.svelte';
  import { tapi, errText, TErr } from '../../lib/api/teacher';
  import { toast } from '../../lib/toast.svelte';
  import FolderTree from './FolderTree.svelte';
  import ActionBar from './ActionBar.svelte';
  import PoolInfo from './PoolInfo.svelte';
  import NameDialog from './NameDialog.svelte';
  import RemoveDialog from './RemoveDialog.svelte';
  import type { ChallengeLite, Counts, Folder, LabelPatch, LibImage } from './types';

  const PAGE = 96;
  let ready = $state(false);
  let folders = $state<Folder[]>([]);
  let items = $state<LibImage[]>([]);
  let total = $state(0);
  let counts = $state<Counts>({ all: 0, not_labeled: 0, needs_review: 0, reviewed: 0 });
  let loading = $state(true);
  let err = $state('');
  let status = $state('');
  let q = $state('');
  let qLive = $state('');
  let selected = $state(new Set<number>());
  let treeOpen = $state(false);
  let reloadPool = $state(0);
  let gen = 0;
  let busy = $state(false);

  // dialogs
  let uploadFiles = $state<File[] | null>(null);
  let importOpen = $state(false);
  let nameDlg = $state<null | { mode: 'new' | 'rename'; folder?: Folder; then?: number[] }>(null);
  let delFolder = $state<Folder | null>(null);
  let removeIds = $state<number[] | null>(null);
  let rejectIds = $state<number[] | null>(null);
  let label = $state<null | { ids: number[]; start: number }>(null);
  let assign = $state<AssignBar | undefined>();
  let sentinel = $state<HTMLDivElement>();
  let mainEl = $state<HTMLElement>();
  let dropping = $state(false);

  const cur = $derived(router.route.query.get('f') || 'all');
  const folder = $derived(folders.find((f) => f.id === cur) ?? null);
  const challenges = $derived<ChallengeLite[]>(folders.filter((f) => f.kind === 'challenge').map((f) => ({ slug: f.slug!, title: f.name, state: f.state, id: f.challenge_id! })));
  const isValidator = $derived(cur === 'validator');
  const selecting = $derived(selected.size > 0);
  const title = $derived(folder ? (folder.kind === 'all' ? tt('lib.f.all') : folder.kind === 'unsorted' ? tt('lib.f.unsorted') : folder.kind === 'validator' ? tt('lib.f.validator') : folder.kind === 'pool' ? `${folders.find((x) => x.id === folder.parent)?.name ?? ''} · ${tt(`pool.${folder.split}`)}` : folder.name) : '');
  // D-59: the selection can hold pictures that are not loaded yet (Ctrl+A takes the whole folder), so it is the set itself
  const selectedIds = $derived([...selected]);

  // ---- loading -------------------------------------------------------------------------------------------------------
  let foldersTried = $state(false);
  async function loadFolders() {
    try { folders = (await tapi.get('/api/library/folders')).folders; } catch (e) { err = errText(e); } finally { foldersTried = true; }
  }
  const qs = () => `folder=${encodeURIComponent(cur)}${status ? `&status=${status}` : ''}${q.trim() ? `&q=${encodeURIComponent(q.trim())}` : ''}`;
  async function load(more = false) {
    const my = ++gen;
    loading = true; err = '';
    try {
      const r = await tapi.get(`/api/library/images?${qs()}&limit=${PAGE}&offset=${more ? items.length : 0}`);
      if (my !== gen) return;
      items = more ? [...items, ...r.images] : r.images; total = r.total; counts = r.counts;
    } catch (e) {
      if (my !== gen) return;
      err = errText(e);
      if (e instanceof TErr && (e.status === 404 || e.status === 400) && cur !== 'all') setQuery('f', null);
    } finally { if (my === gen) loading = false; }
  }
  /** Same list, fresh: used after an action. Keeps as many pictures as were shown (up to 200). */
  async function refresh() {
    const my = ++gen;
    try {
      const keep = Math.min(200, Math.max(PAGE, items.length));
      const r = await tapi.get(`/api/library/images?${qs()}&limit=${keep}&offset=0`);
      if (my !== gen) return;
      items = r.images; total = r.total; counts = r.counts;
      const have = new Set(items.map((i) => i.id));
      if ([...selected].every((i) => have.has(i))) selected = new Set(selected);
      else {                                                                  // D-59: keep what is still in this folder and filter
        const all = new Set<number>((await tapi.get(`/api/library/ids?${qs()}`)).ids);
        if (my !== gen) return;
        selected = new Set([...selected].filter((i) => all.has(i)));
      }
    } catch (e) { err = errText(e); }
    void loadFolders(); reloadPool++;
  }

  let seen = '';
  $effect(() => {
    if (!ready) return;
    const key = `${cur}|${status}|${q.trim()}`;
    untrack(() => { if (key !== seen) { seen = key; selected = new Set(); void load(); } });
  });
  let qTimer: number | undefined;
  $effect(() => { const v = qLive; clearTimeout(qTimer); qTimer = window.setTimeout(() => (q = v), 250); });
  onDestroy(() => { clearTimeout(qTimer); io?.disconnect(); });

  // infinite scroll
  let io: IntersectionObserver | undefined;
  $effect(() => {
    io?.disconnect();
    if (!sentinel) return;
    io = new IntersectionObserver((es) => { if (es[0].isIntersecting && !loading && items.length < total) void load(true); }, { rootMargin: '600px' });
    io.observe(sentinel);
  });

  onMount(async () => {
    await Promise.all([loadTeacherTexts(), import('../../lib/components/teacher/icons'), import('../../lib/components/teacher/teacher.css')]);
    ready = true;
    await loadFolders();
    const p = router.route.query;
    if (p.get('upload')) { uploadFiles = []; setQuery('upload', null); }
    if (p.get('import')) { importOpen = true; setQuery('import', null); }
  });
  // a deep link ?label=<id> opens the window (also when the address changes while the library is open)
  $effect(() => {
    const id = Number(router.route.query.get('label')) || 0;
    if (!ready || !foldersTried || !id) return;          // the window needs the challenge list, so wait for the folders
    untrack(() => { if (!label || !label.ids.includes(id)) void openLabel(id, null); });
  });

  // ---- choosing a folder ---------------------------------------------------------------------------------------------
  function pick(id: string) { setQuery('f', id === 'all' ? null : id); status = ''; qLive = ''; q = ''; treeOpen = false; }
  function setStatus(s: string) { status = status === s ? '' : s; }

  // ---- labeling window -----------------------------------------------------------------------------------------------
  async function openLabel(id: number, ids: number[] | null) {
    if (!ids) {
      try { ids = (await tapi.get(`/api/library/ids?${qs()}`)).ids as number[]; } catch { ids = items.map((i) => i.id); }
      if (!ids.includes(id)) ids = [id, ...ids];
    }
    label = { ids, start: id };
    setQuery('label', String(id));
  }
  function labelSelected() { const ids = selectedIds; if (ids.length) void openLabel(ids[0], ids); }
  function closeLabel() { label = null; setQuery('label', null); void refresh(); }
  function patch(p: LabelPatch) { const it = items.find((i) => i.id === p.id); if (it) { it.status = p.status; it.n_boxes = p.n_boxes; } }

  // ---- actions -------------------------------------------------------------------------------------------------------
  async function markReviewed() {
    busy = true;
    try {
      const r = await tapi.post('/api/library/review', { image_ids: selectedIds });
      toast(tt('lib.reviewed_n', { n: r.reviewed.length }) + (r.skipped.length ? ' ' + tt('lib.reviewed_skipped', { n: r.skipped.length }) : ''));
      await refresh();
    } catch (e) { err = errText(e); } finally { busy = false; }
  }
  async function moveTo(fid: number, ids = selectedIds) {
    busy = true;
    try {
      const from = folder?.kind === 'folder' ? { from: folder.folder_id } : {};
      const r = await tapi.post('/api/library/move', { image_ids: ids, to: fid, ...from });
      toast(tt('lib.moved', { n: r.added + r.already, name: folders.find((f) => f.folder_id === fid)?.name ?? '' }));
      selected = new Set(); await refresh();
    } catch (e) { err = errText(e); } finally { busy = false; }
  }
  async function sent() { selected = new Set(); await refresh(); }
  async function dropped(ids: number[], dropId: string) {
    if (dropId.startsWith('f:')) await moveTo(Number(dropId.slice(2)), ids);
    else if (dropId.startsWith('p:')) { const [, slug, split] = dropId.split(':'); await assign?.sendTo(slug, split); }
  }
  async function newFolder(name: string, then?: number[]) {
    const r = await tapi.post('/api/library/folders', { name });
    await loadFolders();
    if (then?.length) await moveTo(r.folder.folder_id, then);
  }
  async function renameFolder(f: Folder, name: string) { await tapi.patch(`/api/library/folders/${f.folder_id}`, { name }); await loadFolders(); }
  async function deleteFolder(f: Folder) {
    await tapi.del(`/api/library/folders/${f.folder_id}`);
    toast(tt('lib.folder_deleted', { name: f.name }));
    if (cur === f.id) pick('all'); else await loadFolders();
    await refresh();
  }

  // validator photos (the old Inbox): accept / reject with a reason
  const contribOf = (ids: number[]) => items.filter((i) => ids.includes(i.id) && i.contribution_id).map((i) => i.contribution_id!);
  /** D-59: "select all" can reach pictures that were never loaded; their photo ids are only known from the loaded pages. */
  async function loadAll() { while (items.length < total && !err) { const n = items.length; await load(true); if (items.length === n) break; } }
  async function decideSelected(action: string, reason = '') {
    await loadAll();
    await decide(contribOf(selectedIds), action, reason);
  }
  async function decide(cids: number[], action: string, reason = '') {
    const r = await tapi.post('/api/gt/inbox/decide', { ids: cids, action, reason });
    toast(tt('inbox.done', { n: r.done.length }) + (r.skipped.length ? ' ' + tt('inbox.skipped', { n: r.skipped.length }) : ''));
    selected = new Set(); await refresh();
  }
  const acceptOne = async (it: LibImage) => { try { await decide([it.contribution_id!], 'accept'); } catch (e) { err = errText(e); } };

  // ---- keyboard and dropping files -----------------------------------------------------------------------------------
  /** D-59: every picture of this folder, filter and search, not just the ones scrolled into view. */
  async function selectAll() {
    const key = `${cur}|${status}|${q.trim()}`;
    let all = items.map((i) => i.id);
    if (items.length < total) { try { all = (await tapi.get(`/api/library/ids?${qs()}`)).ids as number[]; } catch { /* keep the loaded ones */ } }
    if (key === `${cur}|${status}|${q.trim()}`) selected = new Set(all);
  }
  function onKey(e: KeyboardEvent) {
    if (label || uploadFiles || importOpen || nameDlg || removeIds || rejectIds || delFolder) return;
    const t = e.target as HTMLElement;
    if (t.closest('input, textarea, select, [role=dialog]')) return;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'a') { e.preventDefault(); void selectAll(); }
    else if (e.key === 'Escape' && selected.size) selected = new Set();
  }
  const hasFiles = (e: DragEvent) => !!e.dataTransfer && [...e.dataTransfer.types].includes('Files');
  function onDragOver(e: DragEvent) { if (hasFiles(e)) { e.preventDefault(); dropping = true; } }
  function onDrop(e: DragEvent) {
    dropping = false;
    if (!hasFiles(e)) return;
    e.preventDefault();
    uploadFiles = [...(e.dataTransfer?.files ?? [])];
  }
  const userFolderId = $derived(folder?.kind === 'folder' ? folder.folder_id! : null);
</script>

<svelte:window onkeydown={onKey} ondragover={onDragOver} ondragleave={(e) => { if (!e.relatedTarget) dropping = false; }} ondrop={onDrop} />

{#if !ready}
  <div class="page"><Skeleton w="260px" h="1.6rem" /><Skeleton w="100%" h="320px" r="16px" /></div>
{:else}
  <div class="lib" inert={!!label} class:dropping>
    <aside class="side" aria-label={tt('lib.folders')}>
      <button class="btn sm fold-toggle" aria-expanded={treeOpen} onclick={() => (treeOpen = !treeOpen)}><Icon name="folder-open" size={15} />{tt('lib.folders')}: {title}</button>
      <div class="tree" class:open={treeOpen}>
        <FolderTree {folders} current={cur} onpick={pick} onnew={() => (nameDlg = { mode: 'new' })} onrename={(f) => (nameDlg = { mode: 'rename', folder: f })} ondelete={(f) => (delFolder = f)} />
      </div>
    </aside>

    <section class="main" bind:this={mainEl} aria-label={title}>
      <div class="head">
        <h1>{title || tt('lib.f.all')}</h1><span class="faint num">{tt(total === 1 ? 'lib.n_image_1' : 'lib.n_images', { n: total })}</span>
        <div class="hacts">
          <button class="btn primary" onclick={() => (uploadFiles = [])}><Icon name="upload" size={16} />{tt('lib.upload')}</button>
          <button class="btn" onclick={() => (importOpen = true)}><Icon name="file-archive" size={16} />{tt('lib.import')}</button>
        </div>
      </div>

      {#if !isValidator}
        <div class="filters">
          {#each [['', 'all', counts.all], ['not_labeled', 'not_labeled', counts.not_labeled], ['needs_review', 'needs_review', counts.needs_review], ['reviewed', 'reviewed', counts.reviewed]] as [v, k, n] (k)}
            <button class="fl" class:on={status === v} aria-pressed={status === v} onclick={() => (v ? setStatus(v as string) : (status = ''))}>{tt(`lib.fl.${k}`)} <span class="num">{n}</span></button>
          {/each}
          <label class="srch"><Icon name="search" size={16} /><input type="search" bind:value={qLive} placeholder={tt('lib.search')} aria-label={tt('lib.search_label')} /></label>
        </div>
      {/if}
      {#if folder && (folder.kind === 'challenge' || folder.kind === 'pool')}<PoolInfo {folder} reload={reloadPool} />{/if}

      {#if selecting}
        <div class="hint on" role="status"><b>{tt('lib.selecting')}</b> {tt('lib.selecting_hint')}</div>
      {:else if items.length}
        <p class="hint">{isValidator ? tt('lib.validator_hint') : tt('lib.idle_hint')}</p>
      {/if}
      {#if err}<p class="t-err" role="alert">{err}</p>{/if}

      {#if loading && !items.length}
        <div class="sk">{#each Array(12) as _, i (i)}<Skeleton w="100%" h="170px" r="12px" />{/each}</div>
      {:else if !items.length}
        <div class="empty glass">
          <span class="ico"><Icon name={isValidator ? 'shield' : 'images'} size={22} /></span>
          <h3>{status || q ? tt('images.none_filtered') : isValidator ? tt('lib.validator_empty') : tt('lib.empty')}</h3>
          <p>{status || q ? tt('images.none_filtered_hint') : isValidator ? tt('lib.validator_empty_hint') : tt('lib.empty_hint')}</p>
          {#if !status && !q && !isValidator}<div class="t-bar"><button class="btn primary" onclick={() => (uploadFiles = [])}><Icon name="upload" size={15} />{tt('lib.upload')}</button></div>{/if}
        </div>
      {:else}
        <ImageGrid {items} bind:selected validator={isValidator} host={mainEl} onopen={(id) => openLabel(id, null)} onaccept={acceptOne} onreject={(it) => (rejectIds = [it.contribution_id!])}
          ondropped={isValidator ? undefined : dropped} />
        <div bind:this={sentinel} class="sent" aria-hidden="true"></div>
        {#if loading}<p class="faint more">{tt('lib.loading')}</p>{:else if items.length < total}<div class="t-bar"><button class="btn" onclick={() => load(true)}>{tt('images.more')}</button></div>{/if}
      {/if}

      {#if selecting}
        <ActionBar ids={selectedIds} {folders} {challenges} validator={isValidator} {busy} bind:assign onlabel={labelSelected} onreview={markReviewed} onsent={sent}
          onmove={(fid) => moveTo(fid)} onnewfolder={() => (nameDlg = { mode: 'new', then: selectedIds })} onremove={() => (removeIds = selectedIds)}
          onclear={() => (selected = new Set())} onaccept={() => decideSelected('accept').catch((e) => (err = errText(e)))} onreject={() => loadAll().then(() => (rejectIds = contribOf(selectedIds)))} />
      {/if}
    </section>
    {#if dropping}<div class="dropmsg" aria-hidden="true"><Icon name="image-plus" size={28} />{tt('lib.drop_files')}</div>{/if}
  </div>
{/if}

<!-- the big parts load when first needed -->
{#if label}
  {#await import('./LabelModal.svelte') then m}
    <m.default ids={label?.ids ?? []} start={label?.start ?? 0} folderName={title} defaultSlug={folder?.slug ?? ''} {challenges} onclose={closeLabel} onpatch={patch} />
  {/await}
{/if}
{#if uploadFiles}
  {#await import('./UploadDialog.svelte') then m}
    <m.default files={uploadFiles} folderId={userFolderId} folderName={folder?.name ?? ''} onclose={() => (uploadFiles = null)} onDone={refresh} />
  {/await}
{/if}
{#if importOpen}
  {#await import('./ImportDialog.svelte') then m}
    <m.default {challenges} slug={folder?.slug ?? ''} onclose={() => (importOpen = false)} onDone={refresh} />
  {/await}
{/if}
{#if nameDlg}
  <NameDialog title={nameDlg.mode === 'new' ? tt('lib.new_folder_title') : tt('lib.rename_title')} initial={nameDlg.folder?.name ?? ''} action={nameDlg.mode === 'new' ? tt('lib.create') : tt('lib.rename')}
    run={(name) => (nameDlg!.mode === 'new' ? newFolder(name, nameDlg!.then) : renameFolder(nameDlg!.folder!, name))} onclose={() => (nameDlg = null)} />
{/if}
{#if delFolder}
  <Confirm title={tt('lib.delete_folder_title', { name: delFolder.name })} text={tt('lib.delete_folder_text', { n: delFolder.count })} danger action={tt('lib.delete')} run={async () => { await deleteFolder(delFolder!); }} onclose={() => (delFolder = null)} />
{/if}
{#if removeIds}
  <RemoveDialog ids={removeIds} here={folder} onclose={() => (removeIds = null)} onDone={() => { selected = new Set(); void refresh(); }} />
{/if}
{#if rejectIds}
  <Confirm title={tt('inbox.reject')} text={tt('inbox.reject_text', { n: rejectIds.length })} reason danger run={async (v) => { await decide(rejectIds!, 'reject', v.reason); }} onclose={() => (rejectIds = null)} />
{/if}

<style>
  .lib { display: flex; flex-wrap: wrap; min-height: calc(100dvh - var(--header-h, 56px)); width: 100%; position: relative; }
  .side { flex: 1 1 250px; max-width: 290px; padding: 12px 10px; border-right: 1px solid var(--border); background: var(--s1); box-sizing: border-box; align-self: stretch; }
  .tree { position: sticky; top: calc(var(--header-h, 56px) + 8px); max-height: calc(100dvh - var(--header-h, 56px) - 24px); overflow: auto; }
  .fold-toggle { display: none; width: 100%; justify-content: flex-start; }
  .main { flex: 999 1 600px; min-width: 0; padding: 18px 22px 24px; box-sizing: border-box; display: flex; flex-direction: column; gap: 0; }
  .head { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; } .head h1 { font-size: 1.4rem; margin: 0; }
  .hacts { margin-left: auto; display: flex; gap: 8px; flex-wrap: wrap; }
  .filters { display: flex; align-items: center; gap: 8px; margin: 14px 0 14px; flex-wrap: wrap; }
  .fl { padding: 6px 12px; border-radius: var(--radius-pill); border: 1px solid var(--border-strong); background: none; color: var(--t2); font: inherit; font-size: 0.86rem; cursor: pointer; transition: background var(--d1), border-color var(--d1); }
  .fl:hover { color: var(--t1); } .fl.on { border-color: var(--accent-3); background: var(--accent-1); color: var(--t1); } .fl:focus-visible { outline: 2px solid var(--accent-3); outline-offset: 1px; }
  .srch { margin-left: auto; display: flex; align-items: center; gap: 8px; padding: 6px 12px; border-radius: var(--radius-md); border: 1px solid var(--border-strong); color: var(--t3); }
  .srch input { border: 0; background: none; color: var(--t1); font: inherit; outline: none; width: 170px; } .srch:focus-within { border-color: var(--accent-3); }
  .hint { margin: -4px 0 12px; font-size: 0.82rem; color: var(--t3); }
  .hint.on { display: flex; gap: 8px; flex-wrap: wrap; padding: 9px 12px; border-radius: var(--radius-md); background: var(--accent-1); border: 1px solid var(--accent-2); color: var(--t2); margin: -4px 0 12px; } .hint.on b { color: var(--t1); }
  .sk { display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 12px; }
  .empty { padding: 30px 20px; display: grid; justify-items: center; gap: 8px; text-align: center; border-radius: var(--radius-lg); } .empty p { max-width: 42ch; color: var(--t2); }
  .ico { width: 44px; height: 44px; display: grid; place-items: center; border-radius: 50%; background: var(--accent-1); color: var(--accent-5); }
  .sent { height: 1px; } .more { text-align: center; margin: 8px 0; }
  .dropmsg { position: fixed; inset: 12px; z-index: 70; display: grid; place-items: center; align-content: center; gap: 10px; border: 2px dashed var(--accent-3); border-radius: var(--radius-lg); background: color-mix(in srgb, var(--s0) 82%, transparent); color: var(--t1); font-weight: 650; pointer-events: none; }
  @media (max-width: 820px) {
    .side { flex: 1 1 100%; max-width: none; border-right: 0; border-bottom: 1px solid var(--border); padding: 8px 12px; } .fold-toggle { display: inline-flex; }
    .tree { display: none; position: static; max-height: none; } .tree.open { display: block; margin-top: 8px; }
    .main { padding: 14px 12px 24px; } .srch { margin-left: 0; flex: 1 1 100%; } .srch input { width: 100%; }
  }
</style>
