<!--
  Kit.svelte
  Shows: the student kit in plain steps: download the sample set (images, labels, class list, scoring settings), run
         local_check.py on your own PC to get the same score the board would give, then Check repo and commit.
  API data: GET /api/challenges/{slug}/sample.zip (download link), GET /api/challenges/{slug} (classes, limits).
-->
<script lang="ts">
  import Icon from '../../lib/components/Icon.svelte';
  import CopyBtn from '../../lib/components/CopyBtn.svelte';
  import { real } from '../../lib/api/client';
  import type { ChallengeFull } from '../../lib/api/types';
  import { t } from '../../lib/i18n.svelte';
  import { link } from '../../lib/router.svelte';

  let { slug }: { slug: string } = $props();
  let ch = $state<ChallengeFull | null>(null);
  $effect(() => { real.challenge(slug).then((c) => (ch = c)).catch(() => {}); });
  const cmd1 = $derived(`python local_check.py --sample ${slug}-sample.zip`);
  const cmd2 = $derived(`python local_check.py --sample ${slug}-sample.zip --show 3`);
  const rules = $derived(ch ? [
    { k: 'classes', v: ch.classes.map((c, i) => `${i} = ${c.name}`).join(', ') },
    { k: 'latency', v: `${ch.settings.latency_ms} ${t('unit.ms')}` }, { k: 'boxes', v: String(ch.settings.max_boxes) }, { k: 'size', v: `${ch.settings.max_model_mb} ${t('unit.mb')}` },
  ] : []);
</script>

<div class="page">
  <div class="page-head"><div class="col" style="gap:2px"><h1>{t('kit.title')}</h1><span class="sub">{t('kit.sub')}</span></div></div>

  <section class="glass dl">
    <span class="ic"><Icon name="download" size={24} /></span>
    <div class="grow"><h2>{t('kit.sample')}</h2><p class="muted">{t('kit.sample_hint')}</p></div>
    <a class="btn primary" href="/api/challenges/{slug}/sample.zip" download="{slug}-sample.zip"><Icon name="download" size={16} />{slug}-sample.zip</a>
  </section>

  <ol class="steps">
    <li class="glass"><span class="n">1</span><div><h3>{t('kit.s1')}</h3><p class="muted">{t('kit.s1_hint')}</p></div></li>
    <li class="glass"><span class="n">2</span><div><h3>{t('kit.s2')}</h3><p class="muted">{t('kit.s2_hint')}</p></div></li>
    <li class="glass"><span class="n">3</span><div><h3>{t('kit.s3')}</h3><p class="muted">{t('kit.s3_hint')}</p>
      <div class="cmd"><code>{cmd1}</code><CopyBtn text={cmd1} label={t('common.copy')} /></div>
      <div class="cmd"><code>{cmd2}</code><CopyBtn text={cmd2} label={t('common.copy')} /></div></div></li>
    <li class="glass"><span class="n">4</span><div><h3>{t('kit.s4')}</h3><p class="muted">{t('kit.s4_hint')}</p><a class="btn sm" href="/c/{slug}/model" use:link><Icon name="shield-check" size={15} />{t('model.check')}</a></div></li>
  </ol>

  {#if rules.length}
    <section class="glass rules"><h2>{t('kit.rules')}</h2>
      <dl>{#each rules as r (r.k)}<div><dt>{t(`kit.rule.${r.k}`)}</dt><dd>{r.v}</dd></div>{/each}</dl></section>
  {/if}
</div>

<style>
  .dl { padding: 18px; display: flex; gap: 16px; align-items: center; flex-wrap: wrap; } .dl .ic { color: var(--accent-5); } .grow { flex: 1; min-width: 200px; } .grow p { font-size: 0.9rem; margin-top: 2px; }
  .steps { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 10px; } .steps li > div { min-width: 0; }
  .steps li { display: grid; grid-template-columns: 32px minmax(0, 1fr); gap: 14px; padding: 14px 18px; } .steps h3 { font-size: 1rem; } .steps p { font-size: 0.9rem; margin: 3px 0 8px; }
  .n { width: 30px; height: 30px; border-radius: 50%; display: grid; place-items: center; background: var(--accent-3); color: var(--accent-ink); font: 700 0.9rem var(--font-numbers); }
  .cmd { display: flex; align-items: center; gap: 8px; padding: 8px 12px; margin-bottom: 8px; border-radius: var(--radius-sm); background: var(--s1); border: 1px solid var(--border); max-width: 100%; } .cmd code { font-size: 0.86rem; white-space: pre-wrap; overflow-wrap: anywhere; flex: 1; min-width: 0; }
  .rules { padding: 16px 18px; display: flex; flex-direction: column; gap: 10px; } dl { margin: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 10px; } dl div { padding: 9px 12px; border-radius: var(--radius-md); background: var(--s1); border: 1px solid var(--border); }
  dt { font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--t3); font-weight: 600; } dd { margin: 2px 0 0; font-weight: 560; overflow-wrap: anywhere; }
</style>
