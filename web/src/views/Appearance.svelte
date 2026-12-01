<!--
  Appearance.svelte
  Shows: Appearance settings: gallery of 9 live-preview theme cards, accent colours, density, text size and motion.
  API data: Theme list from /static/themes/index.json and each theme.json; saves through api.savePrefs() (browser storage in the preview).
-->
<script lang="ts">
  import { onMount } from 'svelte';
  import Icon from '../lib/components/Icon.svelte';
  import EvalCard from '../lib/components/EvalCard.svelte';
  import Skeleton from '../lib/components/Skeleton.svelte';
  import { loadThemes, prefs, setPref, themes } from '../lib/prefs.svelte';
  import { session } from '../lib/session.svelte';
  import { t } from '../lib/i18n.svelte';
  import type { Card, Prefs } from '../lib/api/types';

  onMount(() => { void loadThemes(); });
  const cur = $derived(themes.list.find((x) => x.id === prefs.theme));
  const accent = $derived(prefs.accent || cur?.default_accent || '');
  const sample: Card[] = [
    { raw: 85, after: 48.75, pillars: { mAP: 75, FP: 100 }, outcome: 'ok', top: true, latency: 'pass', reason: null },
    { raw: 71.4, after: 31.2, pillars: { mAP: 66.2, FP: 82.5 }, outcome: 'ok', top: false, latency: '1', reason: null },
    { raw: 0, after: 0, pillars: null, outcome: 'own_fail', top: false, latency: 'bad_output', reason: t('appearance.sample_fail') },
    { raw: null, after: null, pillars: null, outcome: 'grey', top: false, latency: 'not_measured', reason: t('appearance.sample_grey') },
  ];
  const opts: { key: 'density' | 'size' | 'motion'; values: string[] }[] = [
    { key: 'density', values: ['comfortable', 'compact'] }, { key: 'size', values: ['s', 'm', 'l'] }, { key: 'motion', values: ['full', 'reduced', 'off'] },
  ];
  function pick(id: string) { void setPref('theme', id); }
</script>

<div class="page app">
  <div class="page-head"><div class="col" style="gap:2px"><h1>{t('appearance.title')}</h1><span class="sub">{t('appearance.sub')}</span></div></div>

  <section class="gallery" aria-label={t('appearance.themes')}>
    {#if !themes.loaded}
      {#each Array(9) as _, i (i)}<Skeleton w="100%" h="196px" r="16px" />{/each}
    {:else}
      {#each themes.list.filter((x) => !(session.app?.hidden_themes ?? []).includes(x.id)) as m (m.id)}
        {@const sel = m.id === prefs.theme}
        <button class="tc" class:sel onclick={() => pick(m.id)} aria-pressed={sel} aria-label={m.name}>
          <div class="pv" data-theme-scope={m.id} data-accent={sel && prefs.accent ? prefs.accent : undefined}>
            <div class="bar"><i class="lg"></i><i class="tb on"></i><i class="tb"></i><i class="tb"></i><span class="sp"></span><i class="av"></i></div>
            <div class="rw"><b>1</b><i class="ava"></i><div class="nm"><i></i><i class="s"></i></div><em>35.57</em><div class="cs"><u class="top"></u><u class="ok"></u><u class="ok"></u><u class="fault"></u></div></div>
            <div class="rw"><b>2</b><i class="ava b"></i><div class="nm"><i></i><i class="s"></i></div><em>33.10</em><div class="cs"><u class="ok"></u><u class="grey"></u><u class="ok"></u><u class="ok"></u></div></div>
            <div class="rw last"><b>3</b><i class="ava c"></i><div class="nm"><i></i><i class="s"></i></div><em>31.84</em><span class="btnp">{t('appearance.sample_btn')}</span></div>
          </div>
          <div class="meta">
            <div class="mrow"><b>{m.name}</b><span class="chip {m.mode === 'dark' ? '' : 'accent'}">{t(`appearance.${m.mode}`)}</span>{#if sel}<span class="check"><Icon name="check" size={15} /></span>{/if}</div>
            <span class="faint ds">{m.description}</span>
          </div>
        </button>
      {/each}
    {/if}
  </section>

  <div class="opts">
    <section class="glass pad">
      <h2>{t('appearance.accent')}</h2>
      <div class="sws" role="radiogroup" aria-label={t('appearance.accent')}>
        {#each cur?.accents ?? [] as a (a.id)}
          <button role="radio" aria-checked={a.id === accent} class="sw" class:on={a.id === accent} style:--c={a.color} onclick={() => setPref('accent', a.id === cur?.default_accent ? '' : a.id)} aria-label={a.name} data-tip={a.name}>{#if a.id === accent}<Icon name="check" size={16} />{/if}</button>
        {/each}
      </div>
      <h2 class="mt">{t('appearance.preview')}</h2>
      <div class="sample">{#each sample as c, i (i)}<EvalCard card={c} n={31 - i} />{/each}</div>
      <p class="faint small">{t('appearance.status_note')}</p>
    </section>

    <section class="glass pad personal">
      {#each opts as o (o.key)}
        <div class="o">
          <div class="col" style="gap:0"><b>{t(`appearance.${o.key}`)}</b><span class="faint small">{t(`appearance.${o.key}_hint`)}</span></div>
          <div class="seg" role="radiogroup" aria-label={t(`appearance.${o.key}`)}>
            {#each o.values as v (v)}<button role="radio" aria-checked={prefs[o.key] === v} onclick={() => setPref(o.key, v as Prefs[typeof o.key])}>{#if o.key === 'size'}<span style:font-size={v === 's' ? '0.8rem' : v === 'm' ? '0.95rem' : '1.15rem'}>{t('appearance.size_sample')}</span>{:else}{t(`appearance.${o.key}_${v}`)}{/if}</button>{/each}
          </div>
        </div>
      {/each}
      <p class="faint small"><Icon name="info" size={13} /> {t('appearance.saved_note')}</p>
    </section>
  </div>
</div>

<style>
  .gallery { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 300px), 1fr)); gap: 14px; }
  .tc { all: unset; box-sizing: border-box; cursor: pointer; display: flex; flex-direction: column; gap: 10px; padding: 8px; border-radius: calc(var(--radius-lg) + 4px); background: var(--s1); border: var(--border-w) solid var(--border); transition: transform var(--d2) var(--ease), border-color var(--d1), box-shadow var(--d2); }
  .tc:hover { transform: translateY(-3px); border-color: var(--border-strong); } .tc:focus-visible { outline: 2px solid var(--accent-3); outline-offset: 2px; }
  .tc.sel { border-color: var(--accent-3); box-shadow: 0 0 0 1px var(--accent-3), var(--shadow-1); }
  .pv { border-radius: var(--radius-lg); overflow: hidden; background: var(--bg-image), var(--s0); background-color: var(--s0); color: var(--t1); font-family: var(--font-ui); border: 1px solid var(--border); padding: 0 0 6px; height: 154px; display: flex; flex-direction: column; }
  .bar { display: flex; align-items: center; gap: 6px; padding: 8px 10px; background: var(--glass); border-bottom: 1px solid var(--border); }
  .bar i { height: 6px; border-radius: 3px; background: var(--t3); opacity: 0.6; width: 22px; } .bar .lg { width: 14px; height: 14px; border-radius: 4px; background: var(--accent-3); opacity: 1; } .bar .tb.on { background: var(--accent-3); opacity: 1; } .bar .sp { flex: 1; } .bar .av { width: 14px; height: 14px; border-radius: 50%; background: var(--accent-2); opacity: 1; }
  .rw { display: grid; grid-template-columns: 14px 18px 1fr auto auto; gap: 7px; align-items: center; padding: 7px 10px; font-size: 0.72rem; } .rw + .rw { border-top: 1px solid var(--border); } .rw b { color: var(--t2); font-family: var(--font-numbers); text-align: center; }
  .ava { width: 18px; height: 18px; border-radius: 50%; background: var(--accent-3); } .ava.b { background: var(--t3); } .ava.c { background: var(--accent-5); opacity: 0.8; }
  .nm { display: flex; flex-direction: column; gap: 3px; } .nm i { height: 5px; width: 70%; border-radius: 3px; background: var(--t1); opacity: 0.85; } .nm i.s { width: 45%; background: var(--t3); }
  .rw em { font-style: normal; font-family: var(--font-numbers); font-feature-settings: 'tnum'; font-weight: 700; font-size: 0.8rem; }
  .cs { display: flex; gap: 3px; } .cs u { width: 16px; height: 18px; border-radius: calc(var(--radius-sm) - 1px); border: 1.5px solid var(--c); background: var(--bg); display: block; }
  .cs .ok { --c: var(--ok); --bg: var(--ok-bg); } .cs .top { --c: var(--top); --bg: var(--top-bg); box-shadow: 0 0 8px -1px var(--glow-top); } .cs .fault { --c: var(--fault); --bg: var(--fault-bg); } .cs .grey { --c: var(--grey); --bg: var(--grey-bg); border-style: dashed; }
  .btnp { padding: 3px 9px; border-radius: var(--radius-sm); background: var(--accent-3); color: var(--accent-ink); font-weight: 650; font-size: 0.68rem; }
  .meta { padding: 0 4px 4px; display: flex; flex-direction: column; gap: 3px; } .mrow { display: flex; align-items: center; gap: 8px; } .mrow b { font-size: 1rem; } .check { margin-left: auto; width: 22px; height: 22px; display: grid; place-items: center; border-radius: 50%; background: var(--accent-3); color: var(--accent-ink); }
  .ds { font-size: 0.82rem; line-height: 1.35; display: block; min-height: 2.7em; }
  .opts { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 14px; align-items: start; }
  h2.mt { margin-top: 20px; } .sws { display: flex; gap: 12px; flex-wrap: wrap; margin-top: 12px; }
  .sw { all: unset; box-sizing: border-box; cursor: pointer; width: 38px; height: 38px; border-radius: 50%; background: var(--c); display: grid; place-items: center; color: #0b0b0b; box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.2); transition: transform var(--d1); }
  .sw:hover { transform: scale(1.08); } .sw.on { box-shadow: 0 0 0 3px var(--s0), 0 0 0 5px var(--c); } .sw:focus-visible { outline: 2px solid var(--t1); outline-offset: 3px; }
  .sample { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 12px; } .small { font-size: 0.82rem; margin-top: 10px; }
  .personal { display: flex; flex-direction: column; gap: 18px; } .o { display: flex; align-items: center; justify-content: space-between; gap: 14px; flex-wrap: wrap; }
  @media (max-width: 900px) { .opts { grid-template-columns: 1fr; } }
  @media (max-width: 720px) { .ds { display: none; } .pv { height: 146px; } }
</style>
