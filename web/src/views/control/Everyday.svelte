<!--
  Everyday.svelte
  Shows: the "Everyday settings" card: End (with +1 day / +1 week), eval every, images per eval, commits per student per
         day, speed limit per image, names on the board, and four switches. Helper lines say what a value means
         ("about 140 evals before the end", "live pool has 72").
         Under the speed limit: what this hub PC measured and a suggested limit (T-15). Under the end: a note when this
         computer's time zone differs from the hub PC's (O-48).
  API data: values come from Control.svelte (draft map); live pool size from GET /api/gt/pools/{id} (liveUsable);
            `seen` = challenge.latency_seen; `hubTz` = GET /api/state timezone.
-->
<script lang="ts">
  import { clock } from '../../lib/clock.svelte';
  import type { Values } from '../../lib/controlSchema';
  import { evalsBeforeEnd, fromLocal, toLocal, LIVE_SHOW_KEYS } from '../../lib/controlView';
  import { t } from '../../lib/i18n.svelte';
  import { zoneDiff } from '../../lib/tz';

  let { draft, base, set, liveUsable = null, problem, seen = null, hubTz = '' }:
    { draft: Values; base: Values; set: (k: string, v: string | number | boolean) => void; liveUsable?: number | null; problem: (k: string) => string;
      seen?: { runs: number; p95_median_ms: number; suggest_ms: number; over_limit: number } | null; hubTz?: string } = $props();
  const tz = $derived(zoneDiff(hubTz));

  const changed = (k: string) => draft[k] !== base[k];
  const evalsLeft = $derived(evalsBeforeEnd(Math.max(clock.now, Date.parse(String(draft.start_at || '')) || 0), draft.end_at, Number(draft.interval_min)));
  const nImg = $derived(Number(draft.n_images) || 0);
  const liveOn = $derived(!!draft.reveal_live_images);
  const liveChanged = $derived(LIVE_SHOW_KEYS.some(changed));

  /** +1 day / +1 week from the current end (or from now when there is none). */
  function bump(days: number) {
    const from = Date.parse(String(draft.end_at || '')) || clock.now;
    set('end_at', new Date(Math.max(from, clock.now) + days * 86400_000).toISOString());
  }
  const num = (k: string, e: Event) => set(k, (e.currentTarget as HTMLInputElement).value === '' ? '' : (e.currentTarget as HTMLInputElement).valueAsNumber);
  const SWITCHES = [
    { key: 'join_open', label: 'control.e.join_open' }, { key: 'students_see_others', label: 'control.e.students_see_others' },
    { key: 'live_show', label: 'control.e.live_show' }, { key: 'pause_blocks_commits', label: 'control.e.pause_blocks' },
  ];
  const isOn = (k: string) => (k === 'live_show' ? liveOn : !!draft[k]);
  const isDirty = (k: string) => (k === 'live_show' ? liveChanged : changed(k));
  function flip(k: string, on: boolean) { if (k === 'live_show') for (const x of LIVE_SHOW_KEYS) set(x, on); else set(k, on); }
</script>

<section class="glass card" aria-label={t('control.every.title')}>
  <div class="hd"><h2>{t('control.every.title')}</h2><span class="faint">{t('control.every.sub')}</span></div>
  <div class="grid">
    <div class="f" class:dirty={changed('end_at')}>
      <label for="f-end_at">{t('control.e.end')}</label>
      <input id="f-end_at" class="input num" type="datetime-local" value={toLocal(draft.end_at)} onchange={(e) => set('end_at', fromLocal(e.currentTarget.value))} aria-invalid={!!problem('end_at')} />
      <div class="pills"><button class="pill" type="button" onclick={() => bump(1)}>{t('control.e.plus_day')}</button><button class="pill" type="button" onclick={() => bump(7)}>{t('control.e.plus_week')}</button></div>
      {#if problem('end_at')}<p class="prob" role="alert">{problem('end_at')}</p>{/if}
      {#if tz}<p class="hint tz">{t('control.tz_note', tz)}</p>{/if}
    </div>
    <div class="f" class:dirty={changed('interval_min')}>
      <label for="f-interval_min">{t('control.e.interval')}</label>
      <span class="nw"><input id="f-interval_min" class="input num" type="number" min="2" max="1440" value={draft.interval_min ?? ''} oninput={(e) => num('interval_min', e)} aria-invalid={!!problem('interval_min')} /><em>{t('unit.min')}</em></span>
      {#if problem('interval_min')}<p class="prob" role="alert">{problem('interval_min')}</p>
      {:else}<p class="hint">{evalsLeft === null ? t('control.e.h_evals_none') : t('control.e.h_evals', { n: evalsLeft })}</p>{/if}
    </div>
    <div class="f" class:dirty={changed('n_images')}>
      <label for="f-n_images">{t('control.e.n_images')}</label>
      <input id="f-n_images" class="input num" type="number" min="1" max="2000" value={draft.n_images ?? ''} oninput={(e) => num('n_images', e)} aria-invalid={!!problem('n_images')} />
      {#if problem('n_images')}<p class="prob" role="alert">{problem('n_images')}</p>
      {:else if liveUsable !== null && nImg > 0}
        <p class="hint" class:warn={liveUsable < nImg}>{liveUsable < nImg ? t('control.e.h_pool_small', { have: liveUsable, need: nImg }) : t(Math.floor(liveUsable / nImg) === 1 ? 'control.e.h_pool_one' : 'control.e.h_pool', { have: liveUsable, k: Math.floor(liveUsable / nImg) })}</p>{/if}
    </div>
    <div class="f" class:dirty={changed('commits_per_day')}>
      <label for="f-commits_per_day">{t('control.e.commits')}</label>
      <input id="f-commits_per_day" class="input num" type="number" min="1" max="100" value={draft.commits_per_day ?? ''} oninput={(e) => num('commits_per_day', e)} aria-invalid={!!problem('commits_per_day')} />
      {#if problem('commits_per_day')}<p class="prob" role="alert">{problem('commits_per_day')}</p>{/if}
    </div>
    <div class="f" class:dirty={changed('latency_ms')}>
      <label for="f-latency_ms">{t('control.e.latency')}</label>
      <span class="nw"><input id="f-latency_ms" class="input num" type="number" min="1" max="60000" value={draft.latency_ms ?? ''} oninput={(e) => num('latency_ms', e)} aria-invalid={!!problem('latency_ms')} /><em>{t('unit.ms')}</em></span>
      {#if problem('latency_ms')}<p class="prob" role="alert">{problem('latency_ms')}</p>
      {:else}<p class="hint">{t('control.e.h_streak', { n: Number(draft.streak_len) || 3 })}</p>{/if}
      {#if seen}<p class="hint seen">{t('control.lat_seen', { runs: seen.runs, p95: Math.round(seen.p95_median_ms), over: seen.over_limit, suggest: seen.suggest_ms })}
        {#if seen.suggest_ms > (Number(draft.latency_ms) || 0)}<button class="pill" type="button" onclick={() => set('latency_ms', seen.suggest_ms)}>{t('control.lat_use', { suggest: seen.suggest_ms })}</button>{/if}</p>{/if}
    </div>
    <div class="f" class:dirty={changed('names')}>
      <span class="lbl" id="l-names">{t('control.e.names')}</span>
      <div class="seg" role="group" aria-labelledby="l-names" id="f-names">
        {#each ['nickname', 'name'] as o (o)}<button type="button" aria-pressed={draft.names === o} onclick={() => set('names', o)}>{t(`control.opt.${o}`)}</button>{/each}
      </div>
    </div>
  </div>
  <div class="sw">
    {#each SWITCHES as s (s.key)}
      <label class="chk" class:dirty={isDirty(s.key)}><input id="f-{s.key}" class="switch" type="checkbox" checked={isOn(s.key)} onchange={(e) => flip(s.key, e.currentTarget.checked)} /><span>{t(s.label)}</span></label>
    {/each}
  </div>
</section>

<style>
  .card { padding: 18px 20px; display: flex; flex-direction: column; gap: 14px; min-width: 0; }
  .hd { display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; } .hd h2 { font-size: 1.08rem; } .hd .faint { font-size: 0.82rem; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 16px 20px; }
  .f { display: flex; flex-direction: column; gap: 6px; min-width: 0; padding: 4px 8px; margin-inline: -8px; border-radius: var(--radius-sm); }
  .f.dirty, .chk.dirty { background: var(--accent-1); box-shadow: inset 2px 0 0 var(--accent-3); }
  label, .lbl { font-size: 0.84rem; color: var(--t2); font-weight: 560; }
  .hint { font-size: 0.78rem; color: var(--t3); margin: 0; line-height: 1.35; } .hint.warn { color: var(--wait); }
  .prob { font-size: 0.8rem; color: var(--fault); margin: 0; } [aria-invalid='true'] { border-color: var(--fault); }
  .nw { position: relative; display: block; } .nw .input { padding-right: 50px; }
  .nw em { position: absolute; right: 12px; top: 50%; transform: translateY(-50%); font-style: normal; color: var(--t3); font-size: 0.8rem; pointer-events: none; }
  .pills { display: flex; gap: 6px; flex-wrap: wrap; }
  .pill { all: unset; cursor: pointer; font-size: 0.78rem; padding: 4px 10px; border-radius: var(--radius-pill); border: var(--border-w) solid var(--border-strong); background: var(--s1); color: var(--t2); }
  .pill:hover { color: var(--t1); border-color: var(--accent-2); } .pill:focus-visible { outline: 2px solid var(--accent-3); }
  .seg { align-self: flex-start; }
  .sw { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 260px), 1fr)); gap: 2px 20px; }
  .chk { display: flex; align-items: center; gap: 10px; padding: 7px 8px; margin-inline: -8px; border-radius: var(--radius-sm); font-size: 0.92rem; color: var(--t1); cursor: pointer; font-weight: 400; }
</style>
