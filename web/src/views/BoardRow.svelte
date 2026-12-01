<!--
  BoardRow.svelte
  Shows: One leaderboard row: rank, avatar (or stacked group members with leader badge), name, short commit with copy button, evals counted (or "same model as #1"), score official/provisional, and the strip of eval cards that scrolls with all other rows. Also used, larger, by the TV board.
  API data: A row from the board snapshot: rows[].entrant, commit, evals_counted, official, provisional, chips, cards.
-->
<script lang="ts">
  import Avatar from '../lib/components/Avatar.svelte';
  import Icon from '../lib/components/Icon.svelte';
  import Num from '../lib/components/Num.svelte';
  import CopyBtn from '../lib/components/CopyBtn.svelte';
  import EvalCard from '../lib/components/EvalCard.svelte';
  import { t } from '../lib/i18n.svelte';
  import { syncScroll, type SyncGroup } from '../lib/scrollsync';
  import { link } from '../lib/router.svelte';
  import type { BoardRow, BoardColumn } from '../lib/api/types';

  let { row, columns, labels, minEvals, me = false, group, fresh = 0, tie = false, tv = false, limit = 0, slug = '' }:
    { row: BoardRow; columns: BoardColumn[]; labels: string[]; minEvals: number; me?: boolean; group?: SyncGroup; fresh?: number; tie?: boolean; tv?: boolean; limit?: number; slug?: string } = $props();
  /** Cards open the eval page when the server allows it (own row, staff, or "students may open others' cards"). */
  const openable = $derived(!tv && !!slug && !!row.can_open);
  const href = (n: number) => `/c/${slug}/evals/${n}${row.mine ? '' : `?entrant=${row.entrant.id}`}`;

  const e = $derived(row.entrant);
  const cols = $derived([...columns].sort((a, b) => b.number - a.number).slice(0, limit || 40));
  const isGroup = $derived(e.kind === 'group');
  const sameAs = $derived(row.chips.find((c) => c.kind === 'same_as'));
  const chipText = (c: BoardRow['chips'][number]) => t(`board.chip.${c.kind}`);
</script>

<div class="row" class:me class:tv class:lead={row.rank === 1} class:unranked={row.rank == null}>
  <div class="rank num" class:unr={row.rank == null}>{row.rank ?? '–'}</div>

  <div class="who">
    {#if isGroup}
      <span class="stack" data-tip={e.members.map((m) => m.name + (m.leader ? ` (${t('board.leader')})` : '')).join(', ')}>
        {#each e.members as m, i (m.id)}<span class="sa" style:z-index={9 - i}><Avatar name={m.name} size={tv ? 34 : 26} ring="var(--s1)" />{#if m.leader}<i class="crown"><Icon name="crown" size={9} /></i>{/if}</span>{/each}
      </span>
    {:else}
      <Avatar name={e.name} size={tv ? 44 : 36} src={e.avatar} />
    {/if}
    <div class="id">
      <div class="l1">
        <b class="repo ellipsis">{isGroup ? e.name : e.repo ?? e.name}</b>
        {#each row.chips as c (c.kind)}{#if c.kind !== 'same_as'}<span class="chip {c.kind === 'baseline' ? 'accent' : 'grey'}">{chipText(c)}</span>{/if}{/each}
      </div>
      <div class="l2 faint num">
        {#if isGroup}{#if e.repo}<span class="ellipsis">{e.repo}</span><span class="sep">·</span>{/if}{:else if e.repo}<span class="ellipsis nick">{e.name}</span><span class="sep">·</span>{/if}
        {#if row.commit}<code>{row.commit.sha7}</code><CopyBtn text={row.commit.sha7} label={t('board.copy_commit')} />{/if}
        <span class="sep">·</span>
        {#if sameAs}<span class="same ellipsis" data-tip={t('board.tie_chip_tip')}><Icon name="git-compare-arrows" size={11} />{t('board.chip.same_as', { n: sameAs.rank ?? '?' })}</span>
        {:else}<span class="ev" data-tip={t('board.evals_tip', { n: minEvals })}>{row.evals_counted}/{minEvals} {t('board.evals_word')}</span>{/if}
      </div>
    </div>
  </div>

  <div class="score num" data-tip={t('board.score_tip')}>
    <span class="off">{#if tie}<i class="approx" data-tip={t('board.tie_tip')}>≈</i>{/if}{#if row.official != null}<Num value={row.official} />{:else}–{/if}</span><span class="slash">/</span><span class="prov"><Num value={row.provisional} /></span>
  </div>

  <div class="strip noscrollbar" use:syncScroll={group!} role="group" aria-label={t('board.evals')}>
    {#each cols as c (c.number)}
      {#if openable && row.cards[c.number] && row.cards[c.number].outcome !== 'empty'}
        <a class="cell go" href={href(c.number)} use:link draggable="false" aria-label={t('board.open_eval', { n: c.number })}><EvalCard card={row.cards[c.number]} n={c.number} {labels} fresh={fresh === c.number} big={tv} /></a>
      {:else}
        <div class="cell"><EvalCard card={row.cards[c.number]} n={c.number} {labels} fresh={fresh === c.number} big={tv} /></div>
      {/if}
    {/each}
  </div>
</div>

<style>
  .row { display: grid; grid-template-columns: var(--c-rank, 34px) var(--c-who, 250px) var(--c-score, 110px) minmax(0, 1fr); align-items: center; column-gap: 8px; padding: 8px 16px; border-top: 1px solid var(--border); position: relative; transition: background var(--d2); }
  .row:hover { background: color-mix(in srgb, var(--accent-1) 60%, transparent); }
  .row.lead { background: linear-gradient(90deg, var(--accent-1), transparent 40%); }
  .row.me { background: var(--accent-1); box-shadow: inset 3px 0 0 var(--accent-3); }
  .row.unranked { opacity: 0.88; }
  .rank { font-size: 1.05rem; font-weight: 700; color: var(--t1); } .rank.unr { color: var(--t3); }
  .who { display: flex; align-items: center; gap: 11px; min-width: 0; }
  .id { min-width: 0; display: flex; flex-direction: column; gap: 3px; }
  .l1 { display: flex; align-items: center; gap: 6px; min-width: 0; } .repo { font-weight: 650; font-size: 0.95rem; }
  .l2 { display: flex; align-items: center; gap: 4px; font-size: 0.73rem; min-width: 0; white-space: nowrap; }
  .nick { max-width: 84px; flex: 0 0 auto; } .sep { opacity: 0.5; } .l2 code { font-family: inherit; color: var(--t2); }
  .ev { color: var(--t3); } .same { display: inline-flex; align-items: center; gap: 4px; color: var(--accent-5); }
  .stack { display: inline-flex; flex: none; padding-right: 4px; } .sa { position: relative; margin-right: -9px; display: inline-flex; }
  .crown { position: absolute; right: -3px; top: -4px; width: 14px; height: 14px; border-radius: 50%; display: grid; place-items: center; background: var(--top); color: #111; box-shadow: 0 0 0 1.5px var(--s1); }
  .score { display: flex; align-items: baseline; gap: 2px; white-space: nowrap; }
  .off { font-weight: 700; color: var(--t1); font-size: 1.18rem; } .slash { color: var(--t3); font-size: 0.8rem; } .prov { color: var(--t3); font-size: 0.8rem; }
  .approx { font-style: normal; color: var(--wait); margin-right: 3px; cursor: help; }
  .strip { display: flex; gap: var(--card-gap, 8px); overflow-x: auto; overscroll-behavior-x: contain; padding: 4px 2px; min-width: 0; cursor: grab; user-select: none; -webkit-user-select: none;
    -webkit-mask-image: linear-gradient(90deg, #000 calc(100% - 24px), transparent); mask-image: linear-gradient(90deg, #000 calc(100% - 24px), transparent); }
  .strip:global(.dragging) { cursor: grabbing; }
  .strip:global(.dragging) .cell { pointer-events: none; }
  .cell { flex: none; }
  a.cell { color: inherit; text-decoration: none; border-radius: 12px; -webkit-user-drag: none; }
  a.cell:hover :global(> *) { filter: brightness(1.1); } a.cell:focus-visible { outline: 2px solid var(--accent-3); outline-offset: 2px; }
  .tv { --c-rank: 56px; --c-who: 300px; --c-score: 180px; --cw: 214px; --ch: 100px; --card-gap: 12px; padding: 4px 24px 4px 12px; column-gap: 24px; }
  .tv .rank { font-size: 2.2rem; } .tv .repo { font-size: 1.35rem; } .tv .l2 { font-size: 1.05rem; } .tv .off { font-size: 2.1rem; } .tv .prov, .tv .slash { font-size: 1.3rem; }
  .tv .strip { overflow: hidden; -webkit-mask-image: none; mask-image: none; cursor: default; }
  @media (max-width: 1100px) and (min-width: 721px) { .row { --c-who: 210px; --c-score: 100px; padding-inline: 12px; } }
  @media (max-width: 720px) {
    .row { grid-template-columns: 26px auto minmax(0, 1fr) auto; grid-template-areas: 'rank av l1 score' 'rank av l2 score' 'strip strip strip strip'; row-gap: 2px; column-gap: 10px; padding: 10px var(--gutter); }
    .who, .id { display: contents; } .who > :first-child { grid-area: av; align-self: center; } .l1 { grid-area: l1; align-self: end; } .l2 { grid-area: l2; align-self: start; }
    .rank { grid-area: rank; font-size: 1rem; text-align: left; } .score { grid-area: score; flex-direction: column; align-items: flex-end; gap: 0; align-self: center; } .slash { display: none; }
    .strip { margin-top: 6px; grid-area: strip; margin-inline: -2px; }
  }
</style>
