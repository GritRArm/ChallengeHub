<!--
  TvLink.svelte
  Shows: the "Show on TV" dialog: open the board on this screen at once (you are signed in), or make a read-only link
         (no login) for another screen, copy it, replace it, revoke it.
  API data: POST|DELETE /api/challenges/{slug}/tv-link (api.tvLink).
-->
<script lang="ts">
  import Icon from '../../lib/components/Icon.svelte';
  import Modal from '../../lib/components/Modal.svelte';
  import CopyBtn from '../../lib/components/CopyBtn.svelte';
  import { api } from '../../lib/api';
  import { t } from '../../lib/i18n.svelte';
  import { link } from '../../lib/router.svelte';
  import { toast } from '../../lib/toast.svelte';

  let { slug, onclose }: { slug: string; onclose: () => void } = $props();
  let tv = $state<string | null>(null);
  let err = $state('');
  async function make() { err = ''; try { tv = await api.tvLink(slug, true); } catch (e) { err = (e as Error).message; } }
  async function revoke() { err = ''; try { await api.tvLink(slug, false); tv = null; toast(t('control.tv_revoked')); } catch (e) { err = (e as Error).message; } }
</script>

<Modal title={t('control.tv_title')} {onclose}>
  <div class="col" style="gap:14px">
    <div class="opt">
      <a class="btn primary" href="/tv/{slug}" use:link onclick={onclose}><Icon name="monitor" size={16} />{t('control.tv_here')}</a>
      <p class="muted small">{t('control.tv_here_hint')}</p>
    </div>
    <div class="opt">
      <h3>{t('control.tv_share')}</h3>
      <p class="muted small">{t('control.tv_hint')}</p>
      {#if tv}<div class="cmd"><code>{location.origin}{tv}</code><CopyBtn text={location.origin + tv} label={t('common.copy')} /></div>{/if}
      <div class="acts">
        <button class="btn sm" type="button" onclick={make}><Icon name="link-2" size={15} />{tv ? t('control.tv_new') : t('control.tv_create')}</button>
        {#if tv}<a class="btn sm" href={tv} use:link onclick={onclose}><Icon name="expand" size={15} />{t('nav.show_on_screen')}</a>{/if}
        <button class="btn sm ghost" type="button" onclick={revoke}><Icon name="ban" size={15} />{t('control.tv_revoke')}</button>
      </div>
    </div>
    {#if err}<p class="err" role="alert">{err}</p>{/if}
  </div>
</Modal>

<style>
  .opt { display: flex; flex-direction: column; gap: 8px; align-items: flex-start; padding: 12px 14px; border: var(--border-w) solid var(--border); border-radius: var(--radius-md); background: var(--s1); }
  .opt h3 { font-size: 0.95rem; } .small { font-size: 0.86rem; margin: 0; } .acts { display: flex; gap: 8px; flex-wrap: wrap; }
  .cmd { display: flex; align-items: center; gap: 8px; padding: 8px 12px; border-radius: var(--radius-sm); background: var(--s2); border: var(--border-w) solid var(--border); max-width: 100%; align-self: stretch; }
  .cmd code { overflow-x: auto; white-space: nowrap; flex: 1; font-size: 0.85rem; } .err { color: var(--fault); margin: 0; }
</style>
