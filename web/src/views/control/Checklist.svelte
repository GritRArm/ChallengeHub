<!--
  Checklist.svelte
  Shows: the "Setup checklist" card. Draft: every thing the open-check found (red = blocks Open, amber = advice) with a
         Fix link, and a tick for each thing that is fine. Open or later: the same ticks, from the live data.
  API data: GET /api/challenges/{slug}/open-check (problems, warnings, details), pool sizes from GET /api/gt/pools/{id},
         sandbox health from GET /api/admin/health. Server codes are explained by texts control.problem.<code>.
-->
<script lang="ts">
  import Icon from '../../lib/components/Icon.svelte';
  import { link } from '../../lib/router.svelte';
  import type { ChallengeFull, ControlState, PoolSizes } from '../../lib/api/types';
  import { t, hasText } from '../../lib/i18n.svelte';

  let { slug, ch, check, health, pools, onfix }:
    { slug: string; ch: ChallengeFull; check: ControlState['open_check']; health: ControlState['health']; pools: PoolSizes | null; onfix: (anchor: string) => void } = $props();

  /** Which row of the card each server code belongs to. */
  const ROWS: Record<string, string[]> = {
    classes: ['no_classes'],
    images: ['live_below_n', 'pool_small', 'final_empty', 'live_small', 'final_small', 'sample_small', 'cluster_split', 'near_dup_live_final',
      'class_missing_live', 'class_missing_final', 'class_missing_sample', 'contributor_conflict', 'pool_unusable', 'pools_unavailable'],
    dates: ['no_end_time', 'no_end'],
    repo: ['no_repo_name'],
    sandbox: ['sandbox_not_ready', 'needs_calibration'],
    groups: ['no_groups', 'group_size', 'no_leader'],
    baseline: ['no_baseline'],
  };
  /** Where a Fix link goes: a page of this challenge, or an Advanced line / field of the control panel (#g-…). */
  const FIX: Record<string, string> = {
    live_below_n: 'data/pools', pool_small: 'data/pools', final_empty: 'data/pools', live_small: 'data/pools', final_small: 'data/pools',
    sample_small: 'data/pools', cluster_split: 'data/pools', near_dup_live_final: 'data/pools', class_missing_live: 'data/pools',
    class_missing_final: 'data/pools', class_missing_sample: 'data/pools', contributor_conflict: 'data/pools', pool_unusable: 'data',
    no_baseline: 'admin/entrants', sandbox_not_ready: 'admin/health', needs_calibration: 'admin/health', pools_unavailable: 'admin/health',
    no_groups: 'groups', group_size: 'groups', no_leader: 'groups', no_classes: '#g-about', no_repo_name: '#g-about', no_end_time: '#g-period', no_end: '#g-period',
  };
  type Row = { kind: 'ok' | 'fail' | 'warn'; text: string; fix?: string; add?: boolean };

  const word = (raw: string) => {
    const [c, name = ''] = raw.split(':');
    const d = (check?.details?.[c] ?? {}) as Record<string, unknown>;
    const p: Record<string, string | number> = { name, have: String(d.have ?? '?'), need: String(d.need ?? '?'), n: String(d.n ?? ''),
      classes: Array.isArray(d.classes) ? (d.classes as string[]).join(', ') : '' };
    return hasText(`control.problem.${c}`) ? t(`control.problem.${c}`, p) : c.replace(/_/g, ' ');
  };
  const fixOf = (raw: string) => { const f = FIX[raw.split(':')[0]]; return f ? (f.startsWith('#') ? f : `/c/${slug}/${f}`) : ''; };

  const rows = $derived.by(() => {
    const probs = check?.problems ?? [];
    const warns = check?.warnings ?? [];
    const code = (raw: string) => raw.split(':')[0];
    const used = new Set<string>();
    const out: Row[] = [];
    const take = (row: string): { fail: Row[]; warn: Row[] } => {
      const mine = (l: string[]) => l.filter((x) => ROWS[row].includes(code(x)));
      const f = mine(probs), w = mine(warns);
      [...f, ...w].forEach((x) => used.add(x));
      return { fail: f.map((x) => ({ kind: 'fail', text: word(x), fix: fixOf(x) })), warn: w.map((x) => ({ kind: 'warn', text: word(x), fix: fixOf(x) })) };
    };
    const names = ch.classes.map((c) => c.name || c.key);
    const cl = take('classes');
    if (cl.fail.length || !ch.classes.length) out.push(...(cl.fail.length ? cl.fail : [{ kind: 'fail', text: word('no_classes'), fix: '#g-about' } as Row]));
    else out.push({ kind: 'ok', text: names.length > 4 ? t('control.ck.classes_more', { n: names.length, names: names.slice(0, 4).join(', '), more: names.length - 4 }) : t('control.ck.classes', { n: names.length, names: names.join(', ') }) });
    out.push(...cl.warn);
    const im = take('images');
    if (!im.fail.length) {
      const s = pools?.splits;
      out.push({ kind: 'ok', text: s ? t('control.ck.images', { live: s.live.usable, final: s.final.usable, sample: s.sample.usable }) : t('control.ck.images_plain') });
    } else out.push(...im.fail);
    out.push(...im.warn);
    const dt = take('dates');
    if (dt.fail.length) out.push(...dt.fail); else if (ch.end_at) out.push({ kind: 'ok', text: t('control.ck.dates') });
    const rp = take('repo');
    out.push(...rp.fail, ...rp.warn);
    const sb = take('sandbox');
    if (sb.fail.length) out.push(...sb.fail);
    else if (health && !(health.sandbox_ok && health.engine_ok)) out.push({ kind: 'warn', text: word('sandbox_not_ready'), fix: fixOf('sandbox_not_ready') });
    else out.push({ kind: 'ok', text: t('control.ck.sandbox') });
    out.push(...sb.warn);
    if (ch.mode === 'group') {
      const g = take('groups');
      out.push(...(g.fail.length ? g.fail : [{ kind: 'ok', text: t('control.ck.groups') } as Row]), ...g.warn);
    }
    const bl = take('baseline');
    out.push(...bl.warn.map((r) => ({ ...r, text: t('control.ck.baseline'), add: true })));
    for (const x of probs) if (!used.has(x)) out.push({ kind: 'fail', text: word(x), fix: fixOf(x) });
    for (const x of warns) if (!used.has(x)) out.push({ kind: 'warn', text: word(x), fix: fixOf(x) });
    return out;
  });
</script>

<section class="glass card" aria-label={t('control.ck.title')}>
  <h2>{t('control.ck.title')}</h2>
  <ul>
    {#each rows as r, i (i)}
      <li class={r.kind}>
        <Icon name={r.kind === 'ok' ? 'check' : r.kind === 'fail' ? 'circle-x' : 'triangle-exclamation-point'} size={16} />
        <span>{r.text}{#if r.add && r.fix}{' '}<a class="fix" href={r.fix} use:link>{t('control.ck.add')}</a>{/if}</span>
        {#if !r.add && r.fix}
          {#if r.fix.startsWith('#')}<button class="fix" type="button" onclick={() => onfix(r.fix!)}>{t('control.fix')}</button>
          {:else}<a class="fix" href={r.fix} use:link>{t('control.fix')}</a>{/if}
        {/if}
      </li>
    {/each}
  </ul>
</section>

<style>
  .card { padding: 18px 20px; min-width: 0; } h2 { font-size: 1.08rem; margin-bottom: 8px; }
  ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 2px; }
  li { display: flex; gap: 10px; align-items: flex-start; padding: 6px 0; font-size: 0.92rem; }
  li :global(svg) { margin-top: 2px; flex: none; } li span { flex: 1; min-width: 0; }
  li.ok :global(svg) { color: var(--ok); } li.fail { color: var(--fault); } li.warn { color: var(--wait); }
  .fix { all: unset; cursor: pointer; flex: none; font-size: 0.84rem; font-weight: 600; color: var(--accent-3); white-space: nowrap; }
  .fix:hover { text-decoration: underline; } .fix:focus-visible { outline: 2px solid var(--accent-3); border-radius: 3px; }
</style>
