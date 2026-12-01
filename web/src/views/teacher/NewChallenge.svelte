<!--
  NewChallenge.svelte
  Shows: Teacher form to start a challenge: title, short name (the address /c/<short-name>, made from the title),
         entry mode, and "start from": empty, or a copy of an existing challenge's setup (spec, classes, settings —
         no dates, entrants, groups or pools; GR-01). After saving it opens the control panel of the new draft.
  API data: POST /api/challenges {slug, title} or POST /api/challenges/<from>/duplicate {slug, title},
         then PATCH /api/challenges/<slug> {mode} when the mode differs.
-->
<script lang="ts">
  import Icon from '../../lib/components/Icon.svelte';
  import FormField from '../../lib/components/FormField.svelte';
  import { api } from '../../lib/api';
  import { real } from '../../lib/api/client';
  import { t } from '../../lib/i18n.svelte';
  import { link, navigate, router } from '../../lib/router.svelte';
  import { refreshState, session } from '../../lib/session.svelte';
  import { toast } from '../../lib/toast.svelte';

  let title = $state('');
  let slug = $state('');
  let slugTouched = $state(false);
  let mode = $state<'individual' | 'group'>('individual');
  let from = $state(router.route.query.get('from') ?? '');
  let busy = $state(false);
  let err = $state('');

  const SLUG_RE = /^[a-z0-9][a-z0-9-]{1,38}[a-z0-9]$/;
  const autoSlug = (s: string) => s.toLowerCase().normalize('NFKD').replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 40).replace(/-+$/, '');
  $effect(() => { if (!slugTouched) slug = autoSlug(title); });
  $effect(() => { const src = session.challenges.find((c) => c.slug === from); if (src && !title) { title = `${src.title} (copy)`; mode = src.mode ?? 'individual'; } });
  const slugOk = $derived(SLUG_RE.test(slug));
  const taken = $derived(session.challenges.some((c) => c.slug === slug));

  async function save(e: Event) {
    e.preventDefault();
    if (!title.trim() || !slugOk || taken) return;
    busy = true; err = '';
    try {
      const r = from ? await real.duplicateChallenge(from, slug, title.trim()) : await real.createChallenge(slug, title.trim());
      if (r.challenge.mode !== mode) await api.saveControl(slug, { mode }, r.challenge.row_version);
      await refreshState();
      toast(t('newch.created', { title: title.trim() }));
      navigate(`/c/${slug}/control`);
    } catch (x) { err = (x as Error).message; } finally { busy = false; }
  }
</script>

<div class="page narrow">
  <div class="page-head"><div class="col" style="gap:2px"><h1>{t('newch.title')}</h1><span class="sub">{t('newch.sub')}</span></div></div>
  <form class="glass card" onsubmit={save}>
    <FormField id="nc-from" label={t('newch.from')} hint={from ? t('newch.from_hint_copy') : t('newch.from_hint_empty')}>
      <select id="nc-from" class="input" bind:value={from}>
        <option value="">{t('newch.from_empty')}</option>
        {#each session.challenges as c (c.slug)}<option value={c.slug}>{t('newch.from_copy', { title: c.title })}</option>{/each}
      </select>
    </FormField>
    <FormField id="nc-title" label={t('newch.f_title')}>
      <input id="nc-title" class="input" maxlength="80" required bind:value={title} placeholder={t('newch.title_ph')} />
    </FormField>
    <FormField id="nc-slug" label={t('newch.f_slug')} hint={t('newch.slug_hint', { url: `/c/${slug || '…'}` })}
      error={slug && !slugOk ? t('errors.slug_invalid') : taken ? t('errors.slug_taken') : ''}>
      <input id="nc-slug" class="input mono" maxlength="40" required bind:value={slug} oninput={() => (slugTouched = true)} />
    </FormField>
    <FormField id="nc-mode" label={t('newch.f_mode')} hint={t('newch.mode_hint')}>
      <select id="nc-mode" class="input" bind:value={mode}>
        <option value="individual">{t('mode.individual')}</option><option value="group">{t('mode.group')}</option>
      </select>
    </FormField>
    {#if err}<p class="err" role="alert"><Icon name="circle-x" size={16} />{err}</p>{/if}
    <div class="acts">
      <a class="btn ghost" href="/challenges" use:link>{t('common.cancel')}</a>
      <button class="btn primary" type="submit" disabled={busy || !title.trim() || !slugOk || taken}><Icon name="plus" size={16} />{t('newch.create')}</button>
    </div>
  </form>
  <p class="faint note">{t('newch.next')}</p>
</div>

<style>
  .narrow { max-width: 640px; }
  .card { display: flex; flex-direction: column; gap: 14px; padding: 20px; border-radius: var(--radius-lg, 16px); }
  .acts { display: flex; justify-content: flex-end; gap: 8px; }
  .err { display: flex; align-items: center; gap: 8px; color: var(--fault); margin: 0; }
  .note { margin: 12px 4px; font-size: 0.88rem; }
</style>
