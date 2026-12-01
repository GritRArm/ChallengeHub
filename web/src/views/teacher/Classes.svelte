<!--
  Classes.svelte
  Shows: School classes students pick when they sign up: add one (year + name) and switch classes on or off.
  API data: GET/POST /api/classes, PATCH /api/classes/<id> {active}.
-->
<script lang="ts">
  import { untrack } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import SectionTabs from '../../lib/components/teacher/SectionTabs.svelte';
  import { tt } from '../../lib/teacherTexts.svelte';
  import { tapi, errText } from '../../lib/api/teacher';

  let { slug }: { slug: string } = $props();
  let list = $state<any[] | null>(null);
  let cohort = $state(String(new Date().getFullYear()));
  let name = $state('');
  let err = $state('');
  async function load() { try { list = (await tapi.get('/api/classes')).classes; } catch (e) { err = errText(e); list = []; } }
  $effect(() => { untrack(() => { void load(); }); });
  async function add(e: Event) {
    e.preventDefault(); err = '';
    try { await tapi.post('/api/classes', { cohort: Number(cohort), name }); name = ''; await load(); } catch (x) { err = errText(x); }
  }
  async function toggle(c: any) { try { await tapi.patch(`/api/classes/${c.id}`, { active: !c.active }); await load(); } catch (x) { err = errText(x); } }
</script>

<div class="page">
  <SectionTabs area="admin" {slug} active="classes" />
  <section class="t-card glass">
    <header><span class="t-ico"><Icon name="layout-grid" size={16} /></span><h2>{tt('classes.title')}</h2></header>
    <p class="t-note">{tt('classes.hint')}</p>
    <form class="t-bar" onsubmit={add}>
      <input class="input num" style="width:6rem" inputmode="numeric" bind:value={cohort} aria-label={tt('classes.year')} />
      <input class="input grow" bind:value={name} placeholder={tt('classes.name_ph')} aria-label={tt('classes.name')} autocomplete="off" />
      <button class="btn primary" disabled={!name.trim() || !cohort}><Icon name="plus" size={15} />{tt('classes.add')}</button>
    </form>
    {#if err}<p class="t-err" role="alert">{err}</p>{/if}
    {#if list && !list.length}<p class="t-note">{tt('classes.empty')}</p>{/if}
    <ul class="t-list">
      {#each list ?? [] as c (c.id)}
        <li><span class="num faint">{c.cohort}</span><b class="grow">{c.name}</b>
          <label class="sw"><span class="faint">{c.active ? tt('classes.on') : tt('classes.off')}</span><input type="checkbox" class="switch" checked={!!c.active} onchange={() => toggle(c)} aria-label={tt('classes.toggle', { n: c.name })} /></label></li>
      {/each}
    </ul>
  </section>
</div>

<style> .sw { display: inline-flex; align-items: center; gap: 8px; } </style>
