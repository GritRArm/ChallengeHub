<!--
  CodeView.svelte
  Shows: Source text with line numbers. Bidirectional-control and invisible characters are shown as visible badges (they can hide what the code really does).
  API data: None (the caller passes the text of GET /api/commits/<id>/files/<path>).
-->
<script lang="ts">
  import Icon from '../Icon.svelte';
  import { tt } from '../../teacherTexts.svelte';

  let { text, name = '' }: { text: string; name?: string } = $props();
  // bidi controls, zero-width and other format characters, soft hyphen, BOM inside text, word joiner, tag characters
  const ODD = /[­͏؜ᅟᅠ឴឵᠋-᠏​-‏‪-‮⁠-⁯ㅤ︀-️﻿ﾠ\u{E0000}-\u{E007F}]/u;
  const ODD_G = new RegExp(ODD.source, 'gu');
  const BIDI = /[؜‎‏‪-‮⁦-⁩]/u;
  type Part = { t: string; odd?: boolean; bidi?: boolean };
  const lines = $derived(
    text.split(/\r\n|\n|\r/).map((ln) => {
      const parts: Part[] = []; let last = 0;
      for (const m of ln.matchAll(ODD_G)) {
        if (m.index! > last) parts.push({ t: ln.slice(last, m.index) });
        parts.push({ t: 'U+' + m[0].codePointAt(0)!.toString(16).toUpperCase().padStart(4, '0'), odd: true, bidi: BIDI.test(m[0]) });
        last = m.index! + m[0].length;
      }
      if (last < ln.length || !parts.length) parts.push({ t: ln.slice(last) });
      return parts;
    }),
  );
  const odd = $derived(lines.reduce((n, p) => n + p.filter((x) => x.odd).length, 0));
  const bidi = $derived(lines.reduce((n, p) => n + p.filter((x) => x.bidi).length, 0));
  const oddLines = $derived(lines.map((p, i) => (p.some((x) => x.odd) ? i + 1 : 0)).filter(Boolean));
</script>

<div class="cv">
  <div class="bar">
    <span class="t-mono">{name}</span><span class="faint num">{tt('code.lines', { n: lines.length })}</span><span class="spacer"></span>
    {#if odd}<span class="chip wait" role="status"><Icon name="triangle-exclamation-point" size={12} />{tt('code.odd', { n: odd })}{bidi ? ' · ' + tt('code.bidi', { n: bidi }) : ''}</span>
      <span class="faint num">{tt('code.on_lines', { l: oddLines.slice(0, 6).join(', ') })}</span>
    {:else}<span class="chip ok"><Icon name="check" size={12} />{tt('code.clean')}</span>{/if}
  </div>
  <!-- svelte-ignore a11y_no_noninteractive_tabindex -->
  <pre class="src" tabindex="0" role="region" aria-label={name}>{#each lines as parts, i (i)}<span class="ln" class:flag={parts.some((p) => p.odd)}><span class="no" aria-hidden="true">{i + 1}</span><span class="tx">{#each parts as p, j (j)}{#if p.odd}<mark class:bidi={p.bidi} title={tt(p.bidi ? 'code.bidi_title' : 'code.odd_title')}>{p.t}</mark>{:else}{p.t}{/if}{/each}</span>
</span>{/each}</pre>
</div>

<style>
  .cv { display: flex; flex-direction: column; border: 1px solid var(--border); border-radius: var(--radius-md); background: var(--s1); min-width: 0; overflow: hidden; }
  .bar { display: flex; align-items: center; gap: 10px; padding: 8px 12px; border-bottom: 1px solid var(--border); flex-wrap: wrap; }
  .src { margin: 0; padding: 8px 0; overflow: auto; max-height: min(64dvh, 640px); font: 0.84rem/1.55 var(--font-mono); tab-size: 4; }
  .ln { display: flex; min-width: max-content; padding-right: 14px; } .ln.flag { background: var(--wait-bg); }
  .no { flex: none; width: 3.4rem; text-align: right; padding-right: 12px; color: var(--t3); user-select: none; }
  .tx { white-space: pre; }
  mark { background: var(--wait); color: var(--s0); border-radius: 4px; padding: 0 4px; margin: 0 1px; font-size: 0.72rem; font-weight: 700; }
  mark.bidi { background: var(--fault); color: #fff; }
</style>
