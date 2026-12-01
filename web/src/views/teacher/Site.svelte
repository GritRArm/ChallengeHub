<!--
  Site.svelte
  Shows: Whole-site settings: site name, sign-ups open, default theme and hidden themes, allowed name scripts, allowed host names, per-address limits, default verify repository.
  API data: GET/PATCH /api/admin/settings (only changed keys are sent; every change is audited and can be reverted from the audit log).
-->
<script lang="ts">
  import { untrack } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import SectionTabs from '../../lib/components/teacher/SectionTabs.svelte';
  import Skeleton from '../../lib/components/Skeleton.svelte';
  import { themes } from '../../lib/prefs.svelte';
  import { tt } from '../../lib/teacherTexts.svelte';
  import { tapi, errText } from '../../lib/api/teacher';
  import { toast } from '../../lib/toast.svelte';

  let { slug }: { slug: string } = $props();
  const LISTS = ['hidden_themes', 'nickname_scripts', 'allowed_hosts'];
  let cur = $state<Record<string, any> | null>(null);
  let f = $state<Record<string, any>>({});
  let err = $state('');
  let busy = $state(false);
  const toForm = (c: Record<string, any>) => Object.fromEntries(Object.entries(c).map(([k, v]) => [k, LISTS.includes(k) ? (v as string[]).join(', ') : v]));
  const fromForm = (k: string, v: any) => (LISTS.includes(k) ? String(v).split(/[\s,]+/).filter(Boolean) : v);
  async function load() { try { cur = await tapi.get('/api/admin/settings'); f = toForm(cur!); } catch (e) { err = errText(e); } }
  $effect(() => { untrack(() => { void load(); }); });
  const changed = $derived(cur ? Object.keys(cur).filter((k) => JSON.stringify(fromForm(k, f[k])) !== JSON.stringify(cur![k])) : []);
  async function save(e: Event) {
    e.preventDefault(); busy = true; err = '';
    try {
      cur = await tapi.patch('/api/admin/settings', Object.fromEntries(changed.map((k) => [k, fromForm(k, f[k])])));
      f = toForm(cur!); toast(tt('site.saved'));
    } catch (x) { err = errText(x); } finally { busy = false; }
  }
</script>

<div class="page">
  <SectionTabs area="admin" {slug} active="site" />
  <section class="t-card glass">
    <header><span class="t-ico"><Icon name="sliders-horizontal" size={16} /></span><h2>{tt('site.title')}</h2></header>
    {#if !cur}<Skeleton w="100%" h="260px" r="12px" />{:else}
      <form class="fm" onsubmit={save}>
        <div class="t-fld"><label for="s-name">{tt('site.site_name')}</label><input id="s-name" class="input" bind:value={f.site_name} /></div>
        <label class="sw"><span class="grow">{tt('site.signup_open')}<small>{tt('site.signup_open_hint')}</small></span><input type="checkbox" class="switch" bind:checked={f.signup_open} /></label>
        <label class="sw"><span class="grow">{tt('site.per_ip_limits')}<small>{tt('site.per_ip_limits_hint')}</small></span><input type="checkbox" class="switch" bind:checked={f.per_ip_limits} /></label>
        <div class="t-fld"><label for="s-th">{tt('site.default_theme')}</label>
          <select id="s-th" class="input" bind:value={f.default_theme}>
            {#each themes.list as th (th.id)}<option value={th.id}>{th.name}</option>{/each}
            {#if !themes.list.some((x) => x.id === f.default_theme)}<option value={f.default_theme}>{f.default_theme}</option>{/if}
          </select></div>
        <div class="t-fld"><label for="s-hide">{tt('site.hidden_themes')}</label><input id="s-hide" class="input" bind:value={f.hidden_themes} placeholder={themes.list.map((x) => x.id).slice(0, 3).join(', ')} /><small>{tt('site.hidden_themes_hint')}</small></div>
        <div class="t-fld"><label for="s-sc">{tt('site.nickname_scripts')}</label><input id="s-sc" class="input" bind:value={f.nickname_scripts} placeholder="LATIN, HANGUL" /><small>{tt('site.nickname_scripts_hint')}</small></div>
        <div class="t-fld"><label for="s-ho">{tt('site.allowed_hosts')}</label><input id="s-ho" class="input" bind:value={f.allowed_hosts} placeholder="hub.school.lan" /><small>{tt('site.allowed_hosts_hint')}</small></div>
        <div class="t-fld"><label for="s-vr">{tt('site.verify_repo')}</label><input id="s-vr" class="input" bind:value={f.verify_repo_default} /></div>
        {#if err}<p class="t-err" role="alert">{err}</p>{/if}
        <div class="t-bar"><button class="btn primary" disabled={!changed.length || busy}><Icon name="save" size={15} />{tt('site.save', { n: changed.length })}</button></div>
      </form>
    {/if}
  </section>
</div>

<style>
  .fm { display: flex; flex-direction: column; gap: 14px; max-width: 560px; }
  .sw { display: flex; align-items: center; gap: 12px; cursor: pointer; } .sw small { display: block; color: var(--t3); font-size: 0.8rem; }
  small { color: var(--t3); }
</style>
