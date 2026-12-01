<!--
  Confirm.svelte
  Shows: One dialog for every destructive or audited action: a short sentence, then only the inputs the API asks for
         (reason, own password, typed word) and the server's own error if it refuses.
  API data: None itself; `run` is the caller's API call. Resolves by closing on success.
-->
<script lang="ts">
  import type { Snippet } from 'svelte';
  import Modal from '../Modal.svelte';
  import { t } from '../../i18n.svelte';
  import { tt } from '../../teacherTexts.svelte';
  import { errText } from '../../api/teacher';

  type Vals = { reason: string; password: string };
  let { title, text = '', reason = false, password = false, typed = '', danger = false, action, run, onclose, children }: {
    title: string; text?: string; reason?: boolean; password?: boolean; typed?: string; danger?: boolean; action?: string;
    run: (v: Vals) => Promise<unknown>; onclose: (done: boolean) => void; children?: Snippet;
  } = $props();
  let v = $state<Vals>({ reason: '', password: '' });
  let word = $state('');
  let busy = $state(false);
  let err = $state('');
  const ready = $derived((!reason || v.reason.trim().length > 0) && (!password || v.password.length > 0) && (!typed || word.trim().toLowerCase() === typed.toLowerCase()));
  async function go(e: Event) {
    e.preventDefault();
    if (!ready || busy) return;
    busy = true; err = '';
    try { await run({ reason: v.reason.trim(), password: v.password }); onclose(true); } catch (x) { err = errText(x); busy = false; }
  }
</script>

<Modal {title} onclose={() => onclose(false)}>
  <form onsubmit={go} class="f">
    {#if text}<p class="muted">{text}</p>{/if}
    {@render children?.()}
    {#if reason}<div class="t-fld"><label for="cf-r">{tt('confirm.reason')}</label><input id="cf-r" class="input" bind:value={v.reason} autocomplete="off" /></div>{/if}
    {#if password}<div class="t-fld"><label for="cf-p">{tt('confirm.password')}</label><input id="cf-p" class="input" type="password" bind:value={v.password} autocomplete="current-password" /></div>{/if}
    {#if typed}<div class="t-fld"><label for="cf-t">{tt('confirm.type', { word: typed })}</label><input id="cf-t" class="input" bind:value={word} placeholder={typed} autocomplete="off" /></div>{/if}
    {#if err}<p class="t-err" role="alert">{err}</p>{/if}
    <div class="foot">
      <button type="button" class="btn ghost" onclick={() => onclose(false)}>{t('common.cancel')}</button>
      <button type="submit" class="btn" class:danger class:primary={!danger} disabled={!ready || busy}>{action ?? title}</button>
    </div>
  </form>
</Modal>

<style>
  .f { display: flex; flex-direction: column; gap: 12px; }
  .foot { display: flex; justify-content: flex-end; gap: 8px; flex-wrap: wrap; padding-top: 4px; }
</style>
