<!--
  Health.svelte
  Shows: Is the machine fit to run evals: engine, sandbox, Gogs, disk, clock, job queue, audit chain, and a Calibrate button when the machine needs it.
         Backups: the last nightly backup, and the optional backup passphrase (O-41) — set, change or remove it
         (the teacher's password is asked; the passphrase is never shown again).
  API data: GET /api/admin/health (refreshed every 15 s), POST /api/admin/calibrate -> {ok, checks[]},
         GET/PUT /api/admin/backup-passphrase {password, passphrase}.
-->
<script lang="ts">
  import { onDestroy, untrack } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import SectionTabs from '../../lib/components/teacher/SectionTabs.svelte';
  import Skeleton from '../../lib/components/Skeleton.svelte';
  import { tt } from '../../lib/teacherTexts.svelte';
  import { t } from '../../lib/i18n.svelte';
  import { zoneDiff } from '../../lib/tz';
  import { tapi, errText } from '../../lib/api/teacher';
  import { clock } from '../../lib/format';
  import { toast } from '../../lib/toast.svelte';
  import Confirm from '../../lib/components/teacher/Confirm.svelte';

  let { slug }: { slug: string } = $props();
  let h = $state<any>(null);
  let err = $state('');
  let busy = $state(false);
  let cal = $state<any>(null);
  let timer: number | undefined;
  async function load() { try { h = await tapi.get('/api/admin/health'); err = ''; } catch (e) { err = errText(e); } }
  $effect(() => { untrack(() => { void load(); timer = window.setInterval(load, 15000); }); });
  onDestroy(() => clearInterval(timer));
  async function calibrate() {
    busy = true; cal = null;
    try { cal = await tapi.post('/api/admin/calibrate'); toast(tt(cal.ok ? 'health.cal_ok' : 'health.cal_fail')); await load(); } catch (e) { err = errText(e); } finally { busy = false; }
  }
  const queue = $derived(h ? Object.entries(h.queue as Record<string, number>) : []);
  const qn = $derived(queue.reduce((a, [, n]) => a + n, 0));
  const gst = $derived(h?.gogs?.state ?? 'unknown');
  let ppSet = $state<boolean | null>(null);
  let ppAsk = $state<'set' | 'clear' | null>(null);
  let pp1 = $state('');
  let pp2 = $state('');
  $effect(() => { untrack(() => { void tapi.get('/api/admin/backup-passphrase').then((r) => (ppSet = r.set)).catch(() => {}); }); });
  const ppOk = $derived(pp1.length >= 8 && pp1.length <= 200 && pp1 === pp2);
  async function savePassphrase(password: string) {
    const r = await tapi.put('/api/admin/backup-passphrase', { password, passphrase: ppAsk === 'clear' ? '' : pp1 });
    ppSet = r.set; pp1 = ''; pp2 = '';
    toast(tt(r.set ? 'health.pp_saved' : 'health.pp_cleared'));
  }
</script>

<div class="page">
  <SectionTabs area="admin" {slug} active="health">{#if h}<span class="faint num">v{h.version} · {clock(h.server_now)} · {h.timezone}</span>{/if}</SectionTabs>
  {#if err}<p class="t-err" role="alert">{err}</p>{/if}
  {#if h && zoneDiff(h.timezone)}<p class="t-note tz" role="note">{t('control.tz_note', zoneDiff(h.timezone)!)}</p>{/if}
  {#if !h}
    <div class="t-tiles">{#each Array(6) as _, i (i)}<Skeleton w="100%" h="84px" r="12px" />{/each}</div>
  {:else}
    {#if h.needs_calibration}
      <section class="t-warn cal" role="status">
        <Icon name="wrench" size={16} /><span class="grow">{tt('health.needs_cal')}</span>
        <button class="btn primary" disabled={busy} onclick={calibrate}><Icon name="gauge" size={15} />{busy ? tt('health.calibrating') : tt('health.calibrate')}</button>
      </section>
    {/if}
    <div class="t-tiles hl">
      <div class="t-tile" class:ok={h.engine_ok} class:wait={!h.engine_ok}><b class="sm"><Icon name="cpu" size={16} /> {h.engine_ok ? tt('health.ok') : tt('health.down')}</b><span>{tt('health.engine')}</span></div>
      <div class="t-tile" class:ok={h.sandbox_ok} class:wait={!h.sandbox_ok}><b class="sm"><Icon name="shield-check" size={16} /> {h.sandbox_ok ? tt('health.ok') : tt('health.not_ready')}</b><span>{tt('health.sandbox')}</span></div>
      <div class="t-tile" class:ok={gst === 'ok'} class:wait={gst !== 'ok' && gst !== 'unknown'} class:grey={gst === 'unknown'}><b class="sm"><Icon name="link-2" size={16} /> {tt(`gogs.state.${gst}`)}</b><span>{tt('health.gogs')}</span></div>
      <div class="t-tile" class:wait={h.disk.free_gb < 5}><b>{h.disk.free_gb}<small> GB</small></b><span>{tt('health.disk', { total: h.disk.total_gb })}</span></div>
      {#if h.engine_disk}<div class="t-tile" class:wait={h.engine_disk.state !== 'ok'}><b>{h.engine_disk.free_gb}<small> GB</small></b><span>{tt('health.engine_disk')}</span></div>{/if}
      <div class="t-tile" class:wait={!!h.clock_jump}><b class="sm"><Icon name="clock" size={16} /> {h.clock_jump ? tt('health.jump') : tt('health.steady')}</b><span>{tt('health.clock')}</span></div>
      <div class="t-tile"><b>{qn}</b><span>{tt('health.queue')}</span></div>
      <div class="t-tile" class:ok={h.audit_chain_ok} class:wait={!h.audit_chain_ok}><b class="sm"><Icon name="clipboard-list" size={16} /> {h.audit_chain_ok ? tt('health.ok') : tt('health.broken')}</b><span>{tt('health.chain')}</span></div>
    </div>
    {#if queue.length}<div class="t-chips">{#each queue as [lane, n] (lane)}<span class="chip">{lane} · {n}</span>{/each}</div>{/if}
    {#if h.clock_jump}<p class="t-warn">{tt('health.jump_hint')}</p>{/if}
    {#if !h.needs_calibration}
      <div class="t-bar"><button class="btn" disabled={busy} onclick={calibrate}><Icon name="gauge" size={15} />{busy ? tt('health.calibrating') : tt('health.calibrate_again')}</button><span class="faint">{tt('health.cal_hint')}</span></div>
    {/if}
    <section class="t-card glass bk">
      <header><span class="t-ico"><Icon name="save" size={16} /></span><h2>{tt('health.backups')}</h2></header>
      {#if h.backup}
        <p class={h.backup.ok ? 't-info' : 't-warn'}><Icon name={h.backup.ok ? 'circle-check' : 'triangle-exclamation-point'} size={14} />
          {h.backup.ok ? tt('health.bk_ok', { at: clock(h.backup.at) }) : tt('health.bk_fail', { e: h.backup.error ?? '' })}</p>
      {:else}<p class="t-note">{tt('health.bk_none')}</p>{/if}
      <div class="t-fld"><b>{tt('health.pp_title')}</b>
        <small>{ppSet ? tt('health.pp_on') : tt('health.pp_off')}</small></div>
      <div class="pp">
        <input class="input" type="password" autocomplete="new-password" bind:value={pp1} placeholder={tt('health.pp_new')} aria-label={tt('health.pp_new')} />
        <input class="input" type="password" autocomplete="new-password" bind:value={pp2} placeholder={tt('health.pp_again')} aria-label={tt('health.pp_again')} />
        <button class="btn" disabled={!ppOk} onclick={() => (ppAsk = 'set')}><Icon name="lock" size={15} />{ppSet ? tt('health.pp_change') : tt('health.pp_set')}</button>
        {#if ppSet}<button class="btn ghost" onclick={() => (ppAsk = 'clear')}>{tt('health.pp_clear')}</button>{/if}
      </div>
      <p class="t-note">{tt('health.pp_hint')}</p>
    </section>
    {#if cal}
      <section class="t-card glass" aria-live="polite">
        <header><span class="chip {cal.ok ? 'ok' : 'wait'}">{cal.ok ? tt('health.cal_ok') : tt('health.cal_fail')}</span></header>
        <ul class="t-list">{#each cal.checks ?? [] as c, i (i)}<li><Icon name={c.ok ? 'circle-check' : 'circle-x'} size={15} /><span class="grow">{c.name}</span>{#if c.detail}<span class="faint">{c.detail}</span>{/if}</li>{/each}</ul>
      </section>
    {/if}
  {/if}
</div>

{#if ppAsk}<Confirm title={ppAsk === 'clear' ? tt('health.pp_clear') : tt('health.pp_title')} text={ppAsk === 'clear' ? tt('health.pp_clear_text') : tt('health.pp_set_text')} password
  run={async (v) => { await savePassphrase(v.password); }} onclose={() => (ppAsk = null)} />{/if}

<style> .pp { display: flex; gap: 8px; flex-wrap: wrap; } .pp .input { flex: 1 1 180px; } .bk { display: flex; flex-direction: column; gap: 10px; } .cal { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; } small { font-size: 0.7em; color: var(--t3); } .hl { grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); } .t-tile b.sm { display: inline-flex; align-items: center; gap: 6px; } </style>
