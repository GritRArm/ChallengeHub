<!--
  ModDialogs.svelte
  Shows: the dialogs of the chat page: edit history of a message (teacher), mute a person (10 min, 1 h, 1 day, until lifted; this
         channel or all), the list of muted people with Lift, and the "Delete this message?" confirmation (author or teacher).
  API data: none of its own (ChatState: hist, muteAsk, mutesOpen, delAsk with their calls to /api/messages/{id}/history, /api/channels/{id}/mute,
         /mutes and DELETE /api/messages/{id}).
-->
<script lang="ts">
  import Modal from '../../lib/components/Modal.svelte';
  import { t } from '../../lib/i18n.svelte';
  import { dayTime } from '../../lib/format';
  import type { ChatState } from './state.svelte';

  let { chat }: { chat: ChatState } = $props();
  const MUTE_FOR = ['10m', '1h', '1d', 'until_lifted'];
</script>

{#if chat.hist}
  <Modal title={t('chat.history_title')} onclose={() => (chat.hist = null)}>
    <p class="faint">{t('chat.history_now', { name: chat.hist.m.author.name })}</p>
    <blockquote class="hq">{chat.hist.m.text}</blockquote>
    {#if chat.hist.err}<p class="senderr" role="alert">{chat.hist.err}</p>
    {:else if !chat.hist.items}<p class="faint">…</p>
    {:else if !chat.hist.items.length}<p class="faint">{t('chat.history_empty')}</p>
    {:else}
      <ul class="hl" data-testid="history-list">
        {#each [...chat.hist.items].reverse() as h, i (i)}
          <li><span class="faint">{t(`chat.history_kind.${h.kind}`)} · {dayTime(h.changed_at)}</span><blockquote class="hq">{h.body}</blockquote></li>
        {/each}
      </ul>
    {/if}
  </Modal>
{/if}
{#if chat.muteAsk}
  <Modal title={t('chat.mod.mute_title', { name: chat.muteAsk.m.author.name })} onclose={() => (chat.muteAsk = null)}>
    <form class="mf" onsubmit={(e) => { e.preventDefault(); void chat.doMute(); }}>
      <label for="mu-d">{t('chat.mod.duration')}</label>
      <select id="mu-d" class="input" bind:value={chat.muteAsk.duration}>{#each MUTE_FOR as d (d)}<option value={d}>{t(`chat.mod.d.${d}`)}</option>{/each}</select>
      <label class="chk"><input type="checkbox" bind:checked={chat.muteAsk.global} />{t('chat.mod.global')}</label>
      <label for="mu-r">{t('chat.mod.reason')}</label>
      <input id="mu-r" class="input" bind:value={chat.muteAsk.reason} maxlength="300" autocomplete="off" />
      {#if chat.muteAsk.err}<p class="senderr" role="alert">{chat.muteAsk.err}</p>{/if}
      <div class="mfoot"><button type="button" class="btn ghost" onclick={() => (chat.muteAsk = null)}>{t('common.cancel')}</button><button type="submit" class="btn danger" disabled={chat.muteAsk.busy}>{t('chat.mod.mute_go')}</button></div>
    </form>
  </Modal>
{/if}
{#if chat.mutesOpen}
  <Modal title={t('chat.mod.mutes')} onclose={() => (chat.mutesOpen = null)}>
    {#if chat.mutesOpen.err}<p class="senderr" role="alert">{chat.mutesOpen.err}</p>{/if}
    {#if !chat.mutesOpen.items}<p class="faint">…</p>
    {:else if !chat.mutesOpen.items.length}<p class="faint">{t('chat.mod.no_mutes')}</p>
    {:else}
      <ul class="hl" data-testid="mute-list">
        {#each chat.mutesOpen.items as x (x.id)}
          <li class="mrow">
            <b class="grow">{chat.mutesOpen.names.get(x.user_id) ?? t('chat.mod.user', { id: x.user_id })}</b>
            <span class="chip">{t(`chat.mod.scope.${x.scope}`)}</span>
            <span class="faint">{x.until ? t('chat.mod.until', { t: dayTime(x.until) }) : t('chat.mod.until_lifted')}</span>
            <button class="btn sm" onclick={() => chat.lift(x)}>{t('chat.mod.lift')}</button>
          </li>
        {/each}
      </ul>
    {/if}
  </Modal>
{/if}
{#if chat.delAsk}
  <Modal title={t('chat.delete_title')} onclose={() => (chat.delAsk = null)}>
    <blockquote class="hq">{chat.delAsk.m.text || (chat.delAsk.m.photos?.length ? t('chat.pinned_photo') : '')}</blockquote>
    <p class="muted">{chat.isTeacher && chat.delAsk.m.author.id !== chat.me?.id ? t('chat.delete_teacher') : t('chat.delete_mine')}</p>
    {#if chat.delAsk.err}<p class="senderr" role="alert">{chat.delAsk.err}</p>{/if}
    <div class="mfoot"><button type="button" class="btn ghost" onclick={() => (chat.delAsk = null)}>{t('common.cancel')}</button><button type="button" class="btn danger" onclick={() => chat.doDelete()} disabled={chat.delAsk.busy} data-testid="delete-confirm">{t('chat.delete_go')}</button></div>
  </Modal>
{/if}

<style>
  .senderr { color: var(--fault); font-size: 0.84rem; }
  .hq { margin: 4px 0 10px; padding: 6px 10px; border-left: 2px solid var(--accent-3); background: var(--s1); border-radius: 0 6px 6px 0; white-space: pre-wrap; overflow-wrap: anywhere; }
  .hl { list-style: none; margin: 0; padding: 0; }
  .mf { display: flex; flex-direction: column; gap: 8px; } .mf .chk { display: flex; align-items: center; gap: 8px; }
  .mfoot { display: flex; justify-content: flex-end; gap: 8px; padding-top: 6px; }
  .mrow { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 8px 0; border-top: 1px solid var(--border); } .mrow .grow { flex: 1 1 120px; min-width: 0; overflow-wrap: anywhere; }
</style>
