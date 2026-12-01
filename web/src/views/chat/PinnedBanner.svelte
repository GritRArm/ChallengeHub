<!--
  PinnedBanner.svelte
  Shows: a gold strip under the channel header with the newest pinned message ("Pinned · Ms Rivera: …"); a click jumps to it. When
         more are pinned, "All pinned (n)" opens the Pinned view.
  API data: none of its own (ChatState.pins from GET /api/channels/{id}/pins).
-->
<script lang="ts">
  import Icon from '../../lib/components/Icon.svelte';
  import { t } from '../../lib/i18n.svelte';
  import type { ChatState } from './state.svelte';

  let { chat }: { chat: ChatState } = $props();
  const m = $derived(chat.pinned);
</script>

{#if m && chat.view === 'chat'}
  <div class="ban" data-testid="pinned-banner">
    <Icon name="pin" size={16} />
    <button type="button" class="txt ellipsis" onclick={() => chat.jump(m.id)} aria-label={t('chat.jump')}><b>{t('chat.pinned_banner', { name: m.author.name })}</b> {m.text || t('chat.pinned_photo')}</button>
    {#if chat.pins.length > 1}<button type="button" class="all" onclick={() => chat.togglePins()}>{t('chat.pinned_all', { n: chat.pins.length })}</button>{/if}
  </div>
{/if}

<style>
  .ban { display: flex; align-items: center; gap: 10px; margin: 10px 20px 0; padding: 8px 12px; border-radius: 10px; background: var(--wait-bg); border: 1px solid color-mix(in srgb, var(--wait) 40%, transparent); font-size: 0.86rem; color: var(--t1); flex: none; }
  .ban :global(svg) { color: var(--top); }
  .txt { all: unset; cursor: pointer; flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .txt:focus-visible, .all:focus-visible { outline: 2px solid var(--accent-3); border-radius: 4px; }
  .all { all: unset; cursor: pointer; flex: none; color: var(--t2); font-size: 0.8rem; text-decoration: underline; text-underline-offset: 2px; } .all:hover { color: var(--t1); }
  @media (max-width: 720px) { .ban { margin: 8px 8px 0; } }
</style>
