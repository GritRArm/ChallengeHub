<!--
  Entrants.svelte
  Shows: Everyone competing in this challenge: ban, unban or withdraw (with a reason), clear a latency exclusion, upload a model zip for a student, add a test entry; baseline models; the classroom TV link.
  API data: GET /api/challenges/<slug>/entrants, POST /api/entrants/<id>/status, POST /api/entrants/<id>/clear-latency, POST /api/challenges/<slug>/entrants/<id>/upload?reason= (raw zip), POST /api/challenges/<slug>/test-entry, POST /api/challenges/<slug>/baselines?name= (raw zip), POST|DELETE /api/challenges/<slug>/tv-link.
-->
<script lang="ts">
  import { untrack } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import Avatar from '../../lib/components/Avatar.svelte';
  import CopyBtn from '../../lib/components/CopyBtn.svelte';
  import Popover from '../../shell/Popover.svelte';
  import SectionTabs from '../../lib/components/teacher/SectionTabs.svelte';
  import Confirm from '../../lib/components/teacher/Confirm.svelte';
  import Skeleton from '../../lib/components/Skeleton.svelte';
  import { tt, bytes } from '../../lib/teacherTexts.svelte';
  import { tapi, rawUpload, errText, TErr } from '../../lib/api/teacher';
  import { toast } from '../../lib/toast.svelte';

  let { slug }: { slug: string } = $props();
  let list = $state<any[] | null>(null);
  let err = $state('');
  let ask = $state<null | { kind: string; e?: any }>(null);
  let file = $state<File | null>(null);
  let pct = $state(0);
  let bname = $state('');
  let bfile = $state<File | null>(null);
  let bpct = $state(0);
  let bbusy = $state(false);
  let tv = $state('');

  async function load() { try { list = (await tapi.get(`/api/challenges/${slug}/entrants`)).entrants; } catch (e) { err = errText(e); list = []; } }
  $effect(() => { untrack(() => { void load(); }); });
  const people = $derived((list ?? []).filter((e) => e.kind !== 'baseline'));
  const baselines = $derived((list ?? []).filter((e) => e.kind === 'baseline'));
  const tone = (s: string) => (s === 'active' ? 'ok' : s === 'test' ? 'accent' : s === 'banned' ? 'fault' : 'grey');

  async function setStatus(e: any, status: string, reason: string) { await tapi.post(`/api/entrants/${e.id}/status`, { status, reason }); toast(tt(`entrants.did.${status}`, { n: e.name })); await load(); }
  async function addTest() { try { await tapi.post(`/api/challenges/${slug}/test-entry`); toast(tt('entrants.test_added')); await load(); } catch (e) { err = errText(e); } }
  async function addBaseline(ev: Event) {
    ev.preventDefault(); if (!bfile) return;
    bbusy = true; err = ''; bpct = 0;
    try { await rawUpload(`/api/challenges/${slug}/baselines?name=${encodeURIComponent(bname.trim() || 'baseline')}`, bfile, (p) => (bpct = p)); toast(tt('entrants.baseline_added')); bfile = null; bname = ''; await load(); }
    catch (e) { err = errText(e); } finally { bbusy = false; }
  }
  async function makeTv() { try { const r = await tapi.post(`/api/challenges/${slug}/tv-link`); tv = location.origin + r.url; } catch (e) { err = errText(e); } }
  async function killTv() { try { await tapi.del(`/api/challenges/${slug}/tv-link`); tv = ''; toast(tt('entrants.tv_revoked')); } catch (e) { err = errText(e); } }
</script>

<div class="page">
  <SectionTabs area="admin" {slug} active="entrants">
    <button class="btn sm" onclick={addTest}><Icon name="plus" size={14} />{tt('entrants.add_test')}</button>
  </SectionTabs>
  {#if err}<p class="t-err" role="alert">{err}</p>{/if}

  {#if !list}<Skeleton w="100%" h="200px" r="12px" />
  {:else if !people.length}
    <div class="empty glass"><span class="ico"><Icon name="trophy" size={22} /></span><h3>{tt('entrants.empty')}</h3><p>{tt('entrants.empty_hint')}</p></div>
  {:else}
    <ul class="t-list">
      {#each people as e (e.id)}
        <li>
          <Avatar name={e.name} src={e.avatar} size={32} />
          <span class="grow"><b>{e.name}</b> {#if e.kind === 'group'}<span class="chip">{tt((e.members?.length ?? 0) === 1 ? 'entrants.group_1' : 'entrants.group_n', { n: e.members?.length ?? 0 })}</span>{/if}
            <span class="faint t-mono">{e.repo ?? ''}</span>
            {#if e.status_reason}<span class="faint"> · “{e.status_reason}”</span>{/if}</span>
          <span class="chip {tone(e.status)}">{tt(`entrants.s.${e.status}`)}</span>
          <Popover align="end" label={tt('entrants.more', { n: e.name })}>
            {#snippet trigger()}<span class="btn sm"><Icon name="ellipsis" size={15} />{tt('users.manage')}</span>{/snippet}
            {#snippet children(close)}
              {#if e.status === 'active' || e.status === 'test'}
                <button class="mi" onclick={() => { close(); ask = { kind: 'banned', e }; }}><Icon name="ban" size={14} />{tt('entrants.ban')}</button>
                <button class="mi" onclick={() => { close(); ask = { kind: 'withdrawn', e }; }}><Icon name="log-out" size={14} />{tt('entrants.withdraw')}</button>
              {:else}
                <button class="mi" onclick={() => { close(); void setStatus(e, 'active', '').catch((x) => (err = errText(x))); }}><Icon name="rotate-ccw" size={14} />{tt('entrants.unban')}</button>
              {/if}
              <button class="mi" onclick={() => { close(); ask = { kind: 'latency', e }; }}><Icon name="timer" size={14} />{tt('entrants.clear_latency')}</button>
              <button class="mi" onclick={() => { close(); file = null; pct = 0; ask = { kind: 'upload', e }; }}><Icon name="upload" size={14} />{tt('entrants.upload')}</button>
            {/snippet}
          </Popover>
        </li>
      {/each}
    </ul>
  {/if}

  <div class="t-grid">
    <section class="t-card glass">
      <header><span class="t-ico"><Icon name="package-open" size={16} /></span><h2>{tt('entrants.baselines')}</h2></header>
      <p class="t-note">{tt('entrants.baselines_hint')}</p>
      {#if baselines.length}<div class="t-chips">{#each baselines as b (b.id)}<span class="chip accent">{b.name}</span>{/each}</div>{/if}
      <form class="bf" onsubmit={addBaseline}>
        <input class="input" bind:value={bname} placeholder={tt('entrants.baseline_name')} aria-label={tt('entrants.baseline_name')} />
        <label class="btn"><Icon name="file-archive" size={15} />{bfile ? bfile.name : tt('entrants.choose_zip')}<input type="file" accept=".zip,application/zip" hidden onchange={(e) => (bfile = e.currentTarget.files?.[0] ?? null)} /></label>
        {#if bbusy}<span class="t-prog"><i style:width="{bpct * 100}%"></i></span>{/if}
        <button class="btn primary" disabled={!bfile || bbusy}><Icon name="upload" size={15} />{tt('entrants.add_baseline')}</button>
      </form>
    </section>

    <section class="t-card glass">
      <header><span class="t-ico"><Icon name="monitor" size={16} /></span><h2>{tt('entrants.tv')}</h2></header>
      <p class="t-note">{tt('entrants.tv_hint')}</p>
      {#if tv}<div class="pw"><code class="t-mono">{tv}</code><CopyBtn text={tv} /></div><p class="t-warn">{tt('entrants.tv_once')}</p>{/if}
      <div class="t-bar"><button class="btn primary" onclick={makeTv}><Icon name="link" size={15} />{tv ? tt('entrants.tv_new') : tt('entrants.tv_create')}</button>
        <button class="btn" onclick={killTv}><Icon name="unlink" size={15} />{tt('entrants.tv_revoke')}</button></div>
    </section>
  </div>
</div>

{#if ask?.kind === 'banned' || ask?.kind === 'withdrawn'}
  <Confirm title={tt(ask.kind === 'banned' ? 'entrants.ban' : 'entrants.withdraw')} text={tt(`entrants.${ask.kind}_text`, { n: ask.e.name })} reason danger run={async (v) => { await setStatus(ask!.e, ask!.kind, v.reason); }} onclose={() => (ask = null)} />
{:else if ask?.kind === 'latency'}
  <Confirm title={tt('entrants.clear_latency')} text={tt('entrants.latency_text', { n: ask.e.name })} reason run={async (v) => { await tapi.post(`/api/entrants/${ask!.e.id}/clear-latency`, { reason: v.reason }); toast(tt('entrants.latency_cleared')); }} onclose={() => (ask = null)} />
{:else if ask?.kind === 'upload'}
  <Confirm title={tt('entrants.upload')} text={tt('entrants.upload_text', { n: ask.e.name })} reason action={tt('entrants.upload_go')}
    run={async (v) => { if (!file) throw new TErr('missing_fields', 400); await rawUpload(`/api/challenges/${slug}/entrants/${ask!.e.id}/upload?reason=${encodeURIComponent(v.reason)}`, file, (p) => (pct = p)); toast(tt('entrants.uploaded')); }} onclose={() => (ask = null)}>
    <label class="btn"><Icon name="file-archive" size={15} />{file ? `${file.name} · ${bytes(file.size)}` : tt('entrants.choose_zip')}<input type="file" accept=".zip,application/zip" hidden onchange={(e) => (file = e.currentTarget.files?.[0] ?? null)} /></label>
    {#if pct > 0 && pct < 1}<span class="t-prog"><i style:width="{pct * 100}%"></i></span>{/if}
  </Confirm>
{/if}

<style>
  .t-list > li:has(:global([aria-expanded='true'])) { position: relative; z-index: 20; }
  .bf { display: flex; flex-direction: column; gap: 8px; align-items: flex-start; } .bf .input { max-width: 20rem; }
  .mi { all: unset; display: flex; align-items: center; gap: 8px; width: 100%; box-sizing: border-box; padding: 8px 12px; border-radius: var(--radius-sm); cursor: pointer; font-size: 0.92rem; } .mi:hover, .mi:focus-visible { background: var(--accent-1); }
  .pw { display: flex; align-items: center; gap: 8px; padding: 10px 12px; border-radius: var(--radius-md); background: var(--s1); border: 1px solid var(--border-strong); }
</style>
