<!--
  EvalCard.svelte
  Shows: One eval card, built to be read in a glance: the score big ("from <raw>" small), the two pillars (mAP, FP) as tiny bars with their numbers, a corner dot for latency. The border and tint tell the result: gold with a glow = best in this eval, green = counted, red = failed (with the short reason), dashed grey = not counted (with the reason), dotted = queued or empty.
  API data: One cards[n] item of a board row: raw, after, pillars, outcome, top, latency, reason; labels = challenge.pillar_labels.
-->
<script lang="ts">
  import Icon from './Icon.svelte';
  import { t, hasText } from '../i18n.svelte';
  import type { Card } from '../api/types';
  import { f1, f2 } from '../format';
  let { card, n, labels = ['mAP', 'FP'], fresh = false, big = false }: { card?: Card; n: number; labels?: string[]; fresh?: boolean; big?: boolean } = $props();

  const kind = $derived(!card || card.outcome === 'empty' ? 'empty' : card.outcome === 'ok' ? (card.top ? 'top' : 'ok') : card.outcome);
  const counted = $derived(kind === 'ok' || kind === 'top');
  const p = $derived(card?.pillars ? labels.map((l) => card!.pillars![l]) : []);
  const bars = $derived(labels.slice(0, 2).map((l, i) => ({ l, v: p[i] ?? 0, cls: i === 0 ? 'a' : 'b' })));
  const lat = $derived(card?.latency ?? 'not_measured');
  const latCls = $derived(({ pass: 'pass', '1': 'l1', '2': 'l2', '3': 'l3', bad_output: 'bad', not_measured: 'nm' } as Record<string, string>)[lat]);
  const num = (v: number | undefined) => (v == null ? '–' : v >= 100 ? '100' : f1(v));
  /** The server sends a category code ("crash", "too_slow"): show its words. Anything else is shown as written. */
  const label = (r: string) => (hasText(`category.${r}`) ? t(`category.${r}`) : r);
  const why = $derived(label(card?.reason ?? ''));
  const short = $derived(kind === 'grey' ? label((card?.reason ?? '').split(':')[0]) : why);
  const tip = $derived.by(() => {
    if (!card || kind === 'empty') return '';
    const head = `#${n}`;
    if (kind === 'running') return `${head} ${t('board.card.running')}`;
    if (kind === 'queued') return `${head} ${card.reason ?? t('board.card.queued')}`;
    if (kind === 'grey') return `${head} ${t('board.card.grey')}${why ? ': ' + why : ''}`;
    if (kind === 'own_fail') return `${head} ${t('board.card.failed')}${why ? ': ' + why : ''}${card.at ? ' ' + t('board.card.at_image', { n: card.at }) : ''}`;
    return `${head}  ${t('board.card.score_tip', { after: f2(card.after), raw: f2(card.raw) })}  ·  ${labels.map((l, i) => `${l} ${f1(p[i])}`).join(' · ')}  ·  ${t('board.card.latency')} ${t(`latency.${lat}`)}`;
  });
</script>

<div class="c {kind}" class:fresh class:big data-tip={tip || undefined} role={tip ? 'img' : undefined} aria-label={tip || undefined}>
  {#if kind === 'empty'}
    <span class="none">–</span>
  {:else}
    {#if counted}<span class="ldot {latCls}" aria-label={t(`latency.${lat}`)}></span>{/if}
    <span class="en num">#{n}</span>
    <span class="l1">
      {#if counted}
        <b class="after num">{f2(card!.after)}</b><span class="from num">{t('board.card.from', { n: f2(card!.raw) })}</span>
      {:else if kind === 'own_fail'}
        <b class="after num">{f2(card!.after ?? 0)}</b>
      {:else if kind === 'grey'}
        <b class="after num">–</b>
      {:else if kind === 'running'}
        <span class="pulse"></span><b class="word">{t('board.card.running')}</b>
      {:else}
        <Icon name="clock" size={big ? 16 : 13} /><b class="word">{t('board.card.queued')}</b>
      {/if}
    </span>
    {#if counted}
      <span class="ms">
        {#each bars as m (m.l)}
          <span class="m"><em>{m.l}</em><span class="bar" aria-hidden="true"><i class={m.cls} style:width="{Math.min(100, Math.max(0, m.v))}%"></i></span><b class="num">{num(m.v)}</b></span>
        {/each}
      </span>
    {:else if kind === 'own_fail'}
      <span class="why" title={why}>{short}</span>
    {:else if kind === 'grey'}
      <span class="why">{t('board.card.not_counted')}{#if short}{' · ' + short}{/if}</span>
    {/if}
  {/if}
</div>

<style>
  .c { --tone: var(--border-strong); flex: none; width: var(--cw, 156px); height: var(--ch, 70px); padding: 8px 10px; box-sizing: border-box; border-radius: 12px; background: var(--s1); border: 1.5px solid var(--tone); display: flex; flex-direction: column; justify-content: space-between; position: relative; font-size: 10.5px; line-height: 1.15; color: var(--t3); overflow: hidden; }
  .c.big { font-size: 14px; padding: 8px 13px 9px; border-radius: 14px; }
  .l1 { display: flex; align-items: baseline; gap: 6px; white-space: nowrap; min-width: 0; color: var(--t1); }
  .after { font-size: 1.62em; letter-spacing: -0.01em; font-weight: 700; }
  .from { font-size: 1em; color: var(--t3); overflow: hidden; text-overflow: ellipsis; }
  .word { font-size: 1.25em; display: inline-flex; align-items: center; gap: 6px; }
  .ms { display: flex; flex-direction: column; gap: 3px; }
  .m { display: flex; align-items: center; gap: 6px; }
  .m em { font-style: normal; width: 2.4em; flex: none; }
  .m b { color: var(--t2); font-weight: 600; min-width: 3.1em; text-align: right; flex: none; }
  .bar { height: 4px; border-radius: 2px; background: color-mix(in srgb, var(--t1) 10%, transparent); overflow: hidden; flex: 1; min-width: 0; }
  .bar i { display: block; height: 100%; border-radius: 2px; }
  .bar i.a { background: var(--accent-3); } .bar i.b { background: var(--m-fp, #8B7CF6); }
  .c > .ldot { position: absolute; right: 9px; top: 9px; width: 7px; height: 7px; border-width: 1px; }
  .c.big > .ldot { width: 10px; height: 10px; right: 12px; top: 12px; }
  .c > .ldot.bad::before, .c > .ldot.bad::after { width: 6px; }
  .en { display: none; position: absolute; right: 22px; top: 8px; font-size: 0.95em; color: var(--t3); }
  .c.big .en { display: block; position: static; font-size: 11px; line-height: 1; }   /* the TV has no header row either: the number is the card's first line */
  .why { color: var(--t3); display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; font-size: 1.05em; }
  .none { margin: auto; color: var(--t3); opacity: 0.5; }

  .ok { --tone: color-mix(in srgb, var(--ok) 55%, transparent); background: linear-gradient(180deg, var(--ok-bg), transparent 90%), var(--s1); }
  .top { --tone: var(--top); background: linear-gradient(180deg, var(--top-bg), transparent 90%), var(--s1); box-shadow: 0 0 18px -2px var(--glow-top); }
  .top .after { color: var(--top); }
  .own_fail { --tone: color-mix(in srgb, var(--fault) 80%, transparent); background: linear-gradient(180deg, var(--fault-bg), transparent 90%), var(--s1); }
  .own_fail .after, .own_fail .why { color: var(--fault); }
  .grey { --tone: color-mix(in srgb, var(--grey) 55%, transparent); border-style: dashed; background: var(--grey-bg); }
  .grey .after { color: var(--grey); }
  .running { --tone: var(--accent-3); background: var(--accent-1); }
  .running::after { content: ''; position: absolute; inset: -1.5px; border-radius: inherit; border: 1.5px solid var(--accent-3); animation: cardpulse 1.8s ease-out infinite; pointer-events: none; }
  .queued { --tone: var(--wait); border-style: dotted; background: var(--wait-bg); } .queued .l1 { color: var(--wait); }
  .empty { border-style: dotted; --tone: var(--border); background: transparent; display: grid; place-items: center; }
  .pulse { width: 8px; height: 8px; border-radius: 50%; background: var(--accent-3); animation: dotp 1.2s ease-in-out infinite; align-self: center; }
  .fresh { animation: slide-in-left var(--d3) var(--ease) both; }
  .fresh.top { animation: slide-in-left var(--d3) var(--ease) both, glow-pop 1.8s ease-out 200ms both; }
  @keyframes cardpulse { 0% { opacity: 0.9; transform: scale(1); } 100% { opacity: 0; transform: scale(1.06); } }
  @keyframes dotp { 50% { transform: scale(0.6); opacity: 0.5; } }
  /* phones have no header row of eval numbers: the number sits on the card, in its own first line */
  @media (max-width: 720px) { .en { display: block; position: static; font-size: 9.5px; line-height: 1; } .c { --cw: 138px; --ch: 82px; padding: 7px 8px; } }
</style>
