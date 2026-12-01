<!--
  PreflightResult.svelte
  Shows: the result of "Check repo": the sandbox run on the public sample images. Pass or fail with a plain reason,
         warnings, speed, logs, and the sample images with your predicted boxes against the ground truth
         (hit solid green, false alarm dotted red, miss dash-dot orange).
  API data: GET /api/jobs/{id} polled until done; images from result.images[].url (GET /api/sample-image/...);
         class names from GET /api/challenges/{slug}.
-->
<script lang="ts">
  import Icon from '../../lib/components/Icon.svelte';
  import CopyBtn from '../../lib/components/CopyBtn.svelte';
  import Skeleton from '../../lib/components/Skeleton.svelte';
  import Gallery from '../Gallery.svelte';
  import { real } from '../../lib/api/client';
  import type { GalleryImage } from '../../lib/api/types';
  import { t, hasText } from '../../lib/i18n.svelte';
  import { link, router } from '../../lib/router.svelte';
  import { reasonText } from '../../lib/commitText';

  let { slug }: { slug: string } = $props();
  const jobId = $derived(Number(router.route.query.get('job') || 0));
  const sha = $derived(router.route.query.get('sha') || '');
  let job = $state<{ state: string; result: any; error: string | null } | null>(null); // eslint-disable-line @typescript-eslint/no-explicit-any
  let classes = $state<string[]>([]);
  let err = $state('');
  let logOpen = $state(false);
  let timer: number | undefined;

  async function poll() {
    try {
      job = await real.job(jobId);
      if (['queued', 'leased', 'running'].includes(job.state)) timer = window.setTimeout(poll, 1500);
    } catch (e) { err = (e as Error).message; }
  }
  $effect(() => {
    if (!jobId) return;
    real.challenge(slug).then((c) => (classes = c.classes.map((x) => x.name))).catch(() => {});
    void poll();
    return () => clearTimeout(timer);
  });

  const r = $derived(job?.result);
  const running = $derived(!!job && ['queued', 'leased', 'running'].includes(job.state));
  const passed = $derived(!!r?.ok);

  function iou(a: number[], b: number[]) {
    const x1 = Math.max(a[0], b[0]), y1 = Math.max(a[1], b[1]), x2 = Math.min(a[2], b[2]), y2 = Math.min(a[3], b[3]);
    const inter = Math.max(0, x2 - x1) * Math.max(0, y2 - y1);
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter || 1);
  }
  /** Greedy matching by confidence, same class, IoU >= 0.5: the picture of what the board would count. */
  const images = $derived.by<GalleryImage[]>(() => {
    if (!r?.images) return [];
    return r.images.map((im: any) => { // eslint-disable-line @typescript-eslint/no-explicit-any
      const gt: number[][] = im.gt ?? [];
      const used = new Set<number>();
      const tp: GalleryImage['tp'] = [], fp: GalleryImage['fp'] = [];
      for (const p of [...(im.boxes ?? [])].sort((a: number[], b: number[]) => b[5] - a[5])) {
        let best = -1, bi = 0.5;
        gt.forEach((g, i) => { if (!used.has(i) && g[4] === p[4]) { const v = iou(p, g); if (v >= bi) { bi = v; best = i; } } });
        const item = { box: [p[0], p[1], p[2], p[3]] as [number, number, number, number], cls: classes[p[4]] ?? String(p[4]), conf: p[5] };
        if (best >= 0) { used.add(best); tp.push(item); } else fp.push(item);
      }
      const fn = gt.filter((_, i) => !used.has(i)).map((g) => ({ box: [g[0], g[1], g[2], g[3]] as [number, number, number, number], cls: classes[g[4]] ?? String(g[4]) }));
      const total = tp.length + fp.length + fn.length;
      return { id: `s-${im.idx}`, url: im.url, w: 640, h: 480, score: total ? Math.round((tp.length / total) * 1000) / 10 : 100,
        gt: gt.map((g) => ({ box: [g[0], g[1], g[2], g[3]] as [number, number, number, number], cls: classes[g[4]] ?? String(g[4]) })), tp, fp, fn };
    });
  });
  const avgMs = $derived(r?.images?.length ? Math.round(r.images.reduce((s: number, i: any) => s + (i.ms ?? 0), 0) / r.images.length) : 0); // eslint-disable-line @typescript-eslint/no-explicit-any
  const failText = $derived.by(() => {
    if (!r || r.ok) return '';
    if (r.stage === 'run' && r.category === 'import_error' && r.module) return t('errors.load_import_module', { module: r.module });   // C-31
    if (r.stage === 'run') return r.category ? t(`category.${r.category}`) + (r.message ? `: ${r.message}` : '') : t('check.failed');
    return reasonText(r.code ?? '', r.detail ?? '', { path: r.path ?? '' });
  });
  const warnText = (w: { code: string; path?: string; detail?: string }) => (hasText(`check.warn.${w.code}`) ? t(`check.warn.${w.code}`, { path: w.path ?? '', detail: w.detail ?? '' }) : [w.code, w.path, w.detail].filter(Boolean).join(' · '));
</script>

<div class="page">
  <div class="page-head">
    <a class="btn sm ghost" href="/c/{slug}/model" use:link><Icon name="chevron-left" size={16} />{t('model.title')}</a>
    <div class="spacer"></div>
  </div>
  <div class="titlerow"><h1>{t('check.title')}</h1>{#if sha}<code class="faint">{sha.slice(0, 7)}</code>{/if}</div>

  {#if err}<p class="banner fault" role="alert"><Icon name="circle-x" size={16} />{err}</p>{/if}
  {#if !jobId}
    <div class="empty glass"><div class="ico"><Icon name="shield-check" size={22} /></div><h3>{t('check.none_title')}</h3>
      <p>{t('check.none_body')}</p><a class="btn primary" href="/c/{slug}/model" use:link>{t('check.none_go')}</a></div>
  {:else if err && !job}
    <!-- the banner above says why -->
  {:else if !job || running}
    <section class="glass wait"><Skeleton w="40%" h="1.2rem" /><p class="muted">{t(job?.state === 'running' ? 'check.running' : 'check.queued')}</p><Skeleton w="100%" h="180px" r="12px" /></section>
  {:else if job.state !== 'done'}
    <p class="banner fault" role="alert"><Icon name="circle-x" size={16} />{t('check.job_failed')}</p>
  {:else if r}
    <section class="glass sum {passed ? 'ok' : 'bad'}">
      <span class="ic"><Icon name={passed ? 'circle-check' : 'circle-x'} size={26} /></span>
      <div><h2>{passed ? t('check.passed') : t('check.failed')}</h2>
        {#if passed}<p class="muted">{t('check.passed_hint')}</p>{:else}<p class="why">{failText}</p><p class="muted">{t('check.failed_hint')}</p>{/if}</div>
      {#if r.images?.length}<div class="stat"><b class="num">{avgMs}</b><span class="faint">{t('check.avg_ms')}</span></div>{/if}
    </section>

    {#if r.warnings?.length}
      <section class="glass pad"><h2>{t('check.warnings')}</h2><ul class="warn">{#each r.warnings as w}<li><Icon name="triangle-exclamation-point" size={15} />{warnText(w)}</li>{/each}</ul></section>
    {/if}

    {#if r.log}
      <section class="glass logs"><button class="lh" onclick={() => (logOpen = !logOpen)} aria-expanded={logOpen}><Icon name="terminal" size={16} /><h2>{t('eval.logs')}</h2><span class="spacer"></span><Icon name={logOpen ? 'chevron-down' : 'chevron-right'} size={16} /></button>
        {#if logOpen}<div class="lbox"><pre class="mono">{r.log}</pre><span class="cp"><CopyBtn text={r.log} label={t('eval.copy_logs')} /></span></div>{/if}</section>
    {/if}

    {#if images.length}<Gallery {images} classes={classes} />{/if}
  {/if}
</div>

<style>
  .titlerow { display: flex; align-items: baseline; gap: 12px; } .wait { padding: 18px; display: flex; flex-direction: column; gap: 12px; }
  .sum { padding: 18px; display: flex; gap: 14px; align-items: center; } .sum.ok .ic { color: var(--ok); } .sum.bad .ic { color: var(--fault); } .why { color: var(--fault); margin: 2px 0; } .stat { margin-left: auto; text-align: right; display: flex; flex-direction: column; } .stat b { font-size: 1.5rem; }
  .pad { padding: 16px 18px; display: flex; flex-direction: column; gap: 10px; } .warn { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; } .warn li { display: flex; gap: 8px; align-items: flex-start; color: var(--wait); font-size: 0.9rem; }
  .logs { padding: 0; } .lh { all: unset; box-sizing: border-box; cursor: pointer; display: flex; align-items: center; gap: 10px; width: 100%; padding: 14px 16px; } .lh:focus-visible { outline: 2px solid var(--accent-3); } .lh h2 { margin: 0; }
  .lbox { position: relative; border-top: 1px solid var(--border); } .lbox pre { margin: 0; padding: 14px 16px; overflow-x: auto; max-height: 260px; font-size: 0.8rem; line-height: 1.55; color: var(--t2); } .cp { position: absolute; top: 8px; right: 8px; }
  .banner { display: flex; gap: 8px; padding: 10px 12px; border-radius: var(--radius-md); } .banner.fault { background: var(--fault-bg); color: var(--fault); }
</style>
