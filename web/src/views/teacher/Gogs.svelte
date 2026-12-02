<!--
  Gogs.svelte
  Shows: The Gogs connection: address, other addresses students may paste, bot account, bot token (write-only), and the test result after saving.
  API data: GET/PUT /api/admin/gogs (PUT needs the teacher's password; the token is never returned, only its last four characters).
-->
<script lang="ts">
  import { untrack } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import SectionTabs from '../../lib/components/teacher/SectionTabs.svelte';
  import Confirm from '../../lib/components/teacher/Confirm.svelte';
  import Skeleton from '../../lib/components/Skeleton.svelte';
  import { tt } from '../../lib/teacherTexts.svelte';
  import { tapi } from '../../lib/api/teacher';

  let { slug }: { slug: string } = $props();
  let cur = $state<any>(null);
  let f = $state({ base_url: '', aliases: '', bot_user: '', token: '' });
  let ask = $state(false);
  let result = $state<any>(null);
  // G-31: after a Gogs reinstall all numeric ids change — look every linked name up again (teacher's decision)
  let relinkAsk = $state(false);
  let relinked = $state<any>(null);
  async function load() {
    cur = await tapi.get('/api/admin/gogs');
    f = { base_url: cur.base_url ?? '', aliases: (cur.aliases ?? []).join('\n'), bot_user: cur.bot_user ?? '', token: '' };
  }
  $effect(() => { untrack(() => { void load(); }); });
  const dirty = $derived(!!cur && (f.base_url !== (cur.base_url ?? '') || f.aliases !== (cur.aliases ?? []).join('\n') || f.bot_user !== (cur.bot_user ?? '') || !!f.token));
  const st = $derived(cur?.health?.state ?? 'unknown');
  async function save(password: string) {
    const body: Record<string, unknown> = { password, base_url: f.base_url.trim(), aliases: f.aliases.split(/[\n,]+/).map((x) => x.trim()).filter(Boolean), bot_user: f.bot_user.trim() };
    if (f.token) body.token = f.token;
    result = await tapi.put('/api/admin/gogs', body);
    await load();
  }
</script>

<div class="page">
  <SectionTabs area="admin" {slug} active="gogs" />
  <section class="t-card glass">
    <header><span class="t-ico"><Icon name="link-2" size={16} /></span><h2>{tt('gogs.title')}</h2>
      {#if cur}<span class="chip {st === 'ok' ? 'ok' : st === 'unknown' ? 'grey' : 'wait'}">{tt(`gogs.state.${st}`)}</span>{/if}</header>
    {#if !cur}<Skeleton w="100%" h="200px" r="12px" />{:else}
      <p class="t-note">{tt('gogs.hint')}</p>
      <form class="fm" onsubmit={(e) => { e.preventDefault(); ask = true; }}>
        <div class="t-fld"><label for="g-url">{tt('gogs.url')}</label><input id="g-url" class="input" bind:value={f.base_url} placeholder="http://gogs.school.lan:3000" autocomplete="off" /><small>{tt('gogs.admin_url_hint')}</small></div>
        <div class="t-fld"><label for="g-al">{tt('gogs.aliases')}</label><textarea id="g-al" class="input" rows="2" bind:value={f.aliases} spellcheck="false"></textarea><small>{tt('gogs.aliases_hint')}</small></div>
        <div class="t-fld"><label for="g-bot">{tt('gogs.bot')}</label><input id="g-bot" class="input" bind:value={f.bot_user} autocomplete="off" /></div>
        <div class="t-fld"><label for="g-tok">{tt('gogs.token')}</label>
          <input id="g-tok" class="input" type="password" bind:value={f.token} placeholder={cur.token_set ? tt('gogs.token_set', { hint: cur.token_hint }) : tt('gogs.token_none')} autocomplete="new-password" /><small>{tt('gogs.token_hint')}</small></div>
        <div class="t-bar"><button class="btn primary" disabled={!dirty}><Icon name="save" size={15} />{tt('gogs.save')}</button></div>
      </form>
      {#if result}
        {#if result.test_error}<p class="t-warn" role="status"><Icon name="triangle-exclamation-point" size={14} /> {tt('gogs.test_fail', { e: result.test_error })}</p>
        {:else}<p class="t-info" role="status"><Icon name="circle-check" size={14} /> {tt('gogs.test_ok', { who: result.whoami ?? '' })}</p>{/if}
      {/if}
    {/if}
  </section>

  <section class="t-card glass">
    <header><span class="t-ico"><Icon name="refresh-cw" size={16} /></span><h2>{tt('gogs.relink_title')}</h2></header>
    <p class="t-note">{tt('gogs.relink_text')}</p>
    <div class="t-bar"><button class="btn" onclick={() => (relinkAsk = true)}><Icon name="refresh-cw" size={15} />{tt('gogs.relink')}</button></div>
    {#if relinked}
      <p class="t-info" role="status"><Icon name="circle-check" size={14} /> {tt('gogs.relink_done', { users: relinked.users.ok, groups: relinked.groups.ok, repos: relinked.repos.ok })}</p>
      {#each ['users', 'groups', 'repos'] as k (k)}
        {#if relinked[k].missing.length}<p class="t-warn"><Icon name="triangle-exclamation-point" size={14} /> {tt(`gogs.relink_missing_${k}`, { names: relinked[k].missing.join(', ') })}</p>{/if}
      {/each}
    {/if}
  </section>
</div>
{#if relinkAsk}<Confirm title={tt('gogs.relink')} text={tt('gogs.relink_confirm')} password run={async (v) => { relinked = await tapi.post('/api/admin/gogs/relink-all', { password: v.password }); }} onclose={() => (relinkAsk = false)} />{/if}
{#if ask}<Confirm title={tt('gogs.save')} text={tt('gogs.confirm')} password run={async (v) => { await save(v.password); }} onclose={() => (ask = false)} />{/if}

<style> .fm { display: flex; flex-direction: column; gap: 12px; max-width: 560px; } textarea.input { resize: vertical; } </style>
