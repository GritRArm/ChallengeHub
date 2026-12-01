<!--
  EvalCard.svelte
  Shows: One eval card: raw to after, pillar line, eval number, latency dot. Border shows the result: green counted, gold top, red own fault, grey not counted (hover shows why), dotted amber queued, dotted empty.
  API data: One cards[n] item of a board row: raw, after, pillars, outcome, top, latency, reason.
-->
<script lang="ts">
  import Icon from './Icon.svelte';
  import { t } from '../i18n.svelte';
  import type { Card } from '../api/types';
  import { f1, f2 } from '../format';
  let { card, n, labels = ['mAP', 'FP'], fresh = false, big = false }: { card?: Card; n: number; labels?: string[]; fresh?: boolean; big?: boolean } = $props();

  const kind = $derived(!card || card.outcome === 'empty' ? 'empty' : card.outcome === 'ok' ? (card.top ? 'top' : 'ok') : card.outcome);
  const p = $derived(card?.pillars ? labels.map((l) => card!.pillars![l]) : []);
  const short = $derived(card?.reason ? card.reason.split(':')[0].toLowerCase() : '');
  const lat = $derived(card?.latency ?? 'not_measured');
  const latCls = $derived(({ pass: 'pass', '1': 'l1', '2': 'l2', '3': 'l3', bad_output: 'bad', not_measured: 'nm' } as Record<string, string>)[lat]);
  const tip = $derived.by(() => {
    if (!card || kind === 'empty') return '';
    const head = `#${n}`;
    if (kind === 'running') return `${head} ${t('board.card.running')}`;
    if (kind === 'queued') return `${head} ${card.reason ?? t('board.card.queued')}`;
    if (kind === 'grey') return `${head} ${card.reason ?? t('board.card.grey')}`;
    if (kind === 'own_fail') return `${head} ${card.reason ?? ''}`;
    return `${head}  ${labels.map((l, i) => `${l} ${f1(p[i])}`).join(' · ')}  ·  ${t('board.card.latency')} ${t(`latency.${lat}`)}`;
  });
</script>

<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
<div class="c {kind}" class:fresh class:big data-tip={tip || undefined} tabindex={tip ? 0 : undefined} role={tip ? 'img' : undefined} aria-label={tip || undefined}>
  {#if kind === 'empty'}
    <span class="none">–</span>
  {:else}
    <div class="l1">
      {#if kind === 'ok' || kind === 'top'}
        <span class="raw num">{f2(card!.raw)}</span><Icon name="arrow-right" size={big ? 14 : 11} /><b class="after num">{f2(card!.after)}</b>
      {:else if kind === 'own_fail'}
        <Icon name="circle-x" size={big ? 17 : 14} /><b>{t('board.card.failed')}</b>
      {:else if kind === 'grey'}
        <Icon name="ban" size={big ? 17 : 14} /><b>{t('board.card.grey')}</b>
      {:else if kind === 'running'}
        <span class="pulse"></span><b>{t('board.card.running')}</b>
      {:else}
        <Icon name="clock" size={big ? 17 : 14} /><b>{t('board.card.queued')}</b>
      {/if}
    </div>
    <div class="l2 num">
      {#if kind === 'ok' || kind === 'top'}{#each p as v, i}{#if i}<i>·</i>{/if}<span><em>{labels[i]}</em>{v >= 100 ? '100' : f1(v)}</span>{/each}
      {:else if kind === 'own_fail'}{short}
      {:else if kind === 'grey'}<span class="sm">{t('board.card.not_counted')}</span>
      {:else}<span class="sm">{kind === 'running' ? '…' : ''}</span>{/if}
    </div>
    <div class="l3">
      <span class="en num">#{n}</span>
      {#if kind === 'top'}<Icon name="trophy" size={big ? 15 : 12} />{/if}
      <span class="sp"></span>
      <span class="ldot {latCls}" aria-label={t(`latency.${lat}`)}></span>
    </div>
  {/if}
</div>

<style>
  .c { --tone: var(--border-strong); flex: none; width: var(--cw, 8rem); height: var(--ch, 5.1rem); padding: 7px 8px 6px; border-radius: var(--radius-md); background: var(--s1); border: 1.5px solid var(--tone); display: flex; flex-direction: column; justify-content: space-between; position: relative; font-size: 0.74rem; line-height: 1.15; color: var(--t2); overflow: hidden; outline-offset: 2px; }
  .c.big { font-size: 0.9rem; padding: 10px 12px 8px; border-radius: var(--radius-md); }
  .l1 { display: flex; align-items: center; gap: 4px; white-space: nowrap; color: var(--t1); font-size: 1.04em; }
  .raw { color: var(--t3); font-size: 0.95em; } .after { font-size: 1.14em; letter-spacing: -0.01em; font-weight: 700; }
  .l2 { color: var(--t3); white-space: nowrap; display: flex; gap: 3px; align-items: baseline; overflow: hidden; letter-spacing: -0.01em; }
  .l2 em { font-style: normal; font-size: 0.78em; margin-right: 2px; opacity: 0.85; letter-spacing: 0.02em; } .l2 i { font-style: normal; opacity: 0.6; }
  .sm { font-size: 0.92em; }
  .l3 { display: flex; align-items: center; gap: 5px; color: var(--t3); }
  .l3 .sp { flex: 1; } .en { font-weight: 600; }
  .none { margin: auto; color: var(--t3); opacity: 0.5; }

  .ok { --tone: color-mix(in srgb, var(--ok) 70%, transparent); background: linear-gradient(180deg, var(--ok-bg), transparent 80%), var(--s1); }
  .top { --tone: var(--top); background: linear-gradient(180deg, var(--top-bg), transparent 85%), var(--s1); box-shadow: 0 0 0 1px color-mix(in srgb, var(--top) 35%, transparent), 0 0 14px -2px var(--glow-top); border-width: 2px; }
  .top .l3, .top .l3 :global(svg) { color: var(--top); }
  .own_fail { --tone: var(--fault); background: repeating-linear-gradient(135deg, transparent 0 7px, var(--fault-bg) 7px 8px), var(--s1); }
  .own_fail .l1 { color: var(--fault); }
  .grey { --tone: color-mix(in srgb, var(--grey) 60%, transparent); border-style: dashed; background: var(--grey-bg); }
  .grey .l1 { color: var(--grey); }
  .running { --tone: var(--accent-3); background: var(--accent-1); }
  .running::after { content: ''; position: absolute; inset: -1.5px; border-radius: inherit; border: 1.5px solid var(--accent-3); animation: cardpulse 1.8s ease-out infinite; pointer-events: none; }
  .queued { --tone: var(--wait); border-style: dotted; background: var(--wait-bg); } .queued .l1 { color: var(--wait); }
  .empty { border-style: dotted; --tone: var(--border); background: transparent; display: grid; place-items: center; }
  .pulse { width: 8px; height: 8px; border-radius: 50%; background: var(--accent-3); animation: dotp 1.2s ease-in-out infinite; }
  .fresh { animation: slide-in-left var(--d3) var(--ease) both; }
  .fresh.top { animation: slide-in-left var(--d3) var(--ease) both, glow-pop 1.8s ease-out 200ms both; }
  .c:focus-visible { outline: 2px solid var(--accent-3); }
  @keyframes cardpulse { 0% { opacity: 0.9; transform: scale(1); } 100% { opacity: 0; transform: scale(1.06); } }
  @keyframes dotp { 50% { transform: scale(0.6); opacity: 0.5; } }
</style>
