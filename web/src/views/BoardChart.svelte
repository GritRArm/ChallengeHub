<!--
  BoardChart.svelte
  Shows: Chart tab of the board: one line per entrant, your line, top-ranked line, BEST line and dotted commit lines. Lazy-loaded with the chart library.
  API data: The board snapshot (cards[n].after per entrant) and api.commits(slug) for commit lines.
-->
<script lang="ts">
  import LineChart, { type Line } from '../lib/components/LineChart.svelte';
  import { api } from '../lib/api';
  import type { Board } from '../lib/api/types';
  import { hue } from '../lib/format';
  import { t } from '../lib/i18n.svelte';
  import { prefs } from '../lib/prefs.svelte';
  import { ui } from '../lib/session.svelte';

  let { b }: { b: Board } = $props();
  let commits = $state<Record<number, number[]>>({});
  let focus = $state<string | null>(null);
  let showOthers = $state(true);
  $effect(() => { api.commits(b.challenge.slug).then((c) => (commits = c)).catch(() => {}); });

  const evals = $derived(b.columns.filter((c) => c.state === 'done').map((c) => c.number));
  const top = $derived(b.rows.find((r) => r.rank === 1));
  const me = $derived(b.rows.find((r) => r.entrant.id === b.me));
  const light = $derived(prefs.theme !== '' && getComputedStyle(document.documentElement).colorScheme === 'light');
  const series = (id: number) => evals.map((n) => {
    const row = b.rows.find((r) => r.entrant.id === id);
    const c = row?.cards[n];
    return c && (c.outcome === 'ok' || c.outcome === 'own_fail') ? c.after : null;
  });
  const lines = $derived.by(() => {
    const out: Line[] = [];
    const best = evals.map((n) => Math.max(0, ...b.rows.map((r) => (r.cards[n]?.outcome === 'ok' ? r.cards[n].after ?? 0 : 0))));
    if (showOthers) for (const r of b.rows) {
      if (r === top || r === me) continue;
      out.push({ id: `e${r.entrant.id}`, label: r.entrant.name, color: `hsl(${hue(r.entrant.name)} ${light ? 55 : 50}% ${light ? 38 : 66}%)`, width: 1.3, alpha: 0.5, data: series(r.entrant.id) });
    }
    out.push({ id: 'best', label: t('chart.best'), color: 'var(--t1)', width: 1.5, dash: [6, 4], data: best });
    if (top) out.push({ id: 'top', label: `${top.entrant.name} (${t('chart.top_ranked')})`, color: 'var(--top)', width: 2.4, data: series(top.entrant.id) });
    if (me && me !== top) out.push({ id: 'me', label: `${me.entrant.name} (${t('chart.you')})`, color: 'var(--accent-3)', width: 2.6, data: series(me.entrant.id) });
    return out;
  });
  const marks = $derived([...(commits[top?.entrant.id ?? -1] ?? []), ...(commits[me?.entrant.id ?? -1] ?? [])].filter((n, i, a) => a.indexOf(n) === i && n > 1));
</script>

<div class="wrap">
  <div class="leg">
    <span class="g"><i class="ln dash" style:--c="var(--t1)"></i>{t('chart.best')}</span>
    {#if top}<span class="g"><i class="ln" style:--c="var(--top)"></i>{t('chart.top_ranked')}</span>{/if}
    {#if me}<span class="g"><i class="ln" style:--c="var(--accent-3)"></i>{t('chart.you')}</span>{/if}
    <span class="g"><i class="ln dot" style:--c="var(--t3)"></i>{t('chart.commit')}</span>
    <label class="g sw"><input class="switch" type="checkbox" bind:checked={showOthers} />{t('chart.others')}</label>
  </div>
  <LineChart x={evals} {lines} commits={marks} height={ui.phone ? 300 : 420} onfocus={(id) => (focus = id)} />
  <p class="faint note">{focus ? '' : t('chart.hint')}</p>
</div>

<style>
  .wrap { padding: 8px 16px 16px; display: flex; flex-direction: column; gap: 8px; border-top: 1px solid var(--border); }
  .leg { display: flex; gap: 8px 18px; flex-wrap: wrap; align-items: center; padding: 8px 0; font-size: 0.82rem; color: var(--t2); }
  .g { display: inline-flex; align-items: center; gap: 7px; }
  .ln { width: 22px; height: 0; border-top: 2.5px solid var(--c); display: inline-block; } .ln.dash { border-top-style: dashed; border-top-width: 2px; } .ln.dot { border-top-style: dotted; border-top-width: 2px; }
  .sw { margin-left: auto; cursor: pointer; }
  .note { font-size: 0.8rem; min-height: 1.2em; }
</style>
