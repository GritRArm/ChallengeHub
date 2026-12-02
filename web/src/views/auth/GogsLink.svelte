<!--
  GogsLink.svelte
  Shows: linking a Gogs account (or, in group mode, a Gogs organization) in three steps: paste the profile address,
         create a repo and commit a ".verify" file holding a one-time code, then press Verify. A failed check lists
         what the hub found (hints) so the student can fix it.
  API data: POST /api/me/gogs/link {url} and /api/me/gogs/verify; for groups POST /api/groups/{gid}/org/link|verify.
-->
<script lang="ts">
  import { untrack } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import CopyBtn from '../../lib/components/CopyBtn.svelte';
  import FormField from '../../lib/components/FormField.svelte';
  import { ApiError, real } from '../../lib/api/client';
  import { t } from '../../lib/i18n.svelte';
  import { dayTime } from '../../lib/format';

  let { status, owner = '', urlGiven = '', gid = 0, onverified }: { status: string; owner?: string; urlGiven?: string; gid?: number; onverified?: () => void } = $props();
  // svelte-ignore state_referenced_locally
  let url = $state(urlGiven);
  // P-31: the address typed at sign-up arrives with the session, after this card is mounted: fill the empty field then
  $effect(() => { const g = urlGiven; untrack(() => { if (g && !url) url = g; }); });
  let issued = $state<{ code: string; owner: string; verify_repo: string; expires_at: string } | null>(null);
  let err = $state('');
  let hints = $state<{ key: string; params: Record<string, unknown> }[]>([]);
  let busy = $state(false);
  let ok = $state(false);
  const verified = $derived(ok || status === 'verified');
  const kind = $derived(gid ? 'org' : 'user');
  const needsCode = $derived(!!issued);

  async function link() {
    err = ''; hints = []; busy = true;
    try { issued = gid ? await real.linkOrg(gid, url) : await real.linkGogs(url); } catch (x) { err = (x as Error).message; } finally { busy = false; }
  }
  async function verify() {
    err = ''; hints = []; busy = true;
    try {
      const r = gid ? await real.verifyOrg(gid) : await real.verifyGogs();
      if (r.verified) { ok = true; onverified?.(); }
    } catch (x) {
      const e = x as ApiError;
      const p = (e.params?.params as Record<string, string | number>) ?? {};
      err = t(`errors.${e.code}`, { ...p, code: String(e.params?.code ?? '') });
      hints = ((e.params?.hints as { key: string; params: Record<string, unknown> }[]) ?? []);
      if (e.code === 'cooldown') err = e.message;
    } finally { busy = false; }
  }
</script>

<section class="gl">
  {#if verified}
    <div class="done"><span class="ok"><Icon name="badge-check" size={20} /></span><div><b>{t('gogs.verified', { owner: owner || issued?.owner || '' })}</b><p class="muted">{t(`gogs.verified_hint_${kind}`)}</p></div></div>
  {:else}
    <ol class="steps">
      <li class="s" class:on={!needsCode}>
        <span class="n">1</span>
        <div class="body">
          <b>{t(`gogs.step1_${kind}`)}</b>
          {#if !needsCode}
            <FormField id="gl-url" label={t(`gogs.url_${kind}`)} hint={t('gogs.url_hint')}>
              <input id="gl-url" class="input mono" bind:value={url} placeholder="http://192.168.0.10:3000/yourname" autocapitalize="none" />
            </FormField>
            <button class="btn primary" disabled={busy || !url.trim()} onclick={link}>{t('gogs.get_code')}</button>
          {:else}<p class="muted">{issued?.owner}</p>{/if}
        </div>
      </li>
      <li class="s" class:on={needsCode}>
        <span class="n">2</span>
        <div class="body">
          <b>{t('gogs.step2')}</b>
          {#if issued}
            <ol class="how">
              <li>{t('gogs.how1', { repo: issued.verify_repo })} <CopyBtn text={issued.verify_repo} label={t('common.copy')} /></li>
              <li>{t('gogs.how2')}</li>
              <li>{t('gogs.how3')}</li>
            </ol>
            <div class="code"><span class="faint">{t('gogs.file_name')}</span><code>.verify</code><CopyBtn text=".verify" label={t('common.copy')} /></div>
            <div class="code"><span class="faint">{t('gogs.file_content')}</span><code class="big">{issued.code}</code><CopyBtn text={issued.code} label={t('common.copy')} /></div>
            <p class="faint small">{t('gogs.expires', { when: dayTime(issued.expires_at) })}</p>
          {:else}<p class="muted">{t('gogs.after1')}</p>{/if}
        </div>
      </li>
      <li class="s" class:on={needsCode}>
        <span class="n">3</span>
        <div class="body">
          <b>{t('gogs.step3')}</b>
          <button class="btn primary" disabled={busy || !needsCode} onclick={verify}>{t('gogs.verify')}</button>
          {#if !needsCode && status === 'code_issued'}<p class="muted small">{t('gogs.have_code')}</p>
            <button class="btn sm" disabled={busy} onclick={verify}>{t('gogs.verify_again')}</button>{/if}
        </div>
      </li>
    </ol>
    {#if err}
      <div class="banner" role="alert"><Icon name="circle-x" size={16} /><div><b>{err}</b>
        {#if hints.length}<ul>{#each hints as h}<li>{t(h.key, h.params as Record<string, string>)}</li>{/each}</ul>{/if}</div></div>
    {/if}
  {/if}
</section>

<style>
  .gl { display: flex; flex-direction: column; gap: 12px; }
  .done { display: flex; gap: 12px; align-items: flex-start; padding: 14px; border-radius: var(--radius-md); background: var(--ok-bg); border: 1px solid color-mix(in srgb, var(--ok) 40%, transparent); } .done .ok { color: var(--ok); } .done p { font-size: 0.88rem; margin-top: 2px; }
  .steps { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 10px; }
  .s { display: grid; grid-template-columns: 28px 1fr; gap: 12px; padding: 12px; border-radius: var(--radius-md); background: var(--s1); border: 1px solid var(--border); opacity: 0.6; } .s.on { opacity: 1; border-color: var(--border-strong); }
  .n { width: 26px; height: 26px; border-radius: 50%; display: grid; place-items: center; background: var(--accent-1); color: var(--accent-5); font: 700 0.85rem var(--font-numbers); } .s.on .n { background: var(--accent-3); color: var(--accent-ink); }
  .body { display: flex; flex-direction: column; gap: 10px; min-width: 0; align-items: flex-start; } .body :global(.ff) { width: 100%; }
  .how { margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 6px; font-size: 0.92rem; color: var(--t2); line-height: 1.4; }
  .code { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 8px 10px; border-radius: var(--radius-sm); background: var(--s2); border: 1px solid var(--border); max-width: 100%; }
  .code code { font-size: 0.95rem; overflow-wrap: anywhere; } .code .big { font-size: 1.05rem; font-weight: 650; letter-spacing: 0.04em; color: var(--accent-5); }
  .small { font-size: 0.8rem; }
  .banner { display: flex; gap: 10px; align-items: flex-start; padding: 12px; border-radius: var(--radius-md); background: var(--fault-bg); color: var(--fault); font-size: 0.9rem; border: 1px solid color-mix(in srgb, var(--fault) 40%, transparent); }
  .banner ul { margin: 6px 0 0; padding-left: 18px; color: var(--t1); font-weight: 400; display: flex; flex-direction: column; gap: 3px; }
</style>
