<!--
  Photos.svelte
  Shows: the photos of one message (a single photo at its own shape, 2 to 4 as a small grid). A click opens the full picture
         in a viewer with arrows, Escape and a link to the file. Thumbnails keep their size before they load (no jumping).
  API data: GET /api/attachments/{id}/thumb and /full (readers of the channel only).
-->
<script lang="ts">
  import Icon from '../../lib/components/Icon.svelte';
  import { t } from '../../lib/i18n.svelte';
  import type { ChatPhoto } from '../../lib/api/types';
  import { sizeText } from './text';

  let { photos, who }: { photos: ChatPhoto[]; who: string } = $props();
  let open = $state<number | null>(null);
  let viewer = $state<HTMLDivElement>();
  let from: HTMLElement | null = null;

  function show(i: number, ev: Event) { from = ev.currentTarget as HTMLElement; open = i; }
  function close() { open = null; from?.focus(); }
  function step(d: number) { if (open !== null) open = (open + d + photos.length) % photos.length; }
  function key(e: KeyboardEvent) {
    if (open === null) return;
    if (e.key === 'Escape') { e.preventDefault(); close(); }
    else if (e.key === 'ArrowLeft') step(-1);
    else if (e.key === 'ArrowRight') step(1);
  }
  $effect(() => { if (open !== null) viewer?.focus(); });
  const cur = $derived(open === null ? null : photos[open]);
</script>

<svelte:window onkeydown={key} />
<div class="ph" class:one={photos.length === 1} class:multi={photos.length > 1} data-testid="msg-photos">
  {#each photos as p, i (p.id)}
    <button type="button" class="pb" style:aspect-ratio={photos.length === 1 ? `${p.w} / ${p.h}` : '1 / 1'} aria-label={`${t('chat.photo_open')}: ${t('chat.photo_alt', { name: who })}`} onclick={(e) => show(i, e)}>
      <img src={p.thumb} alt={t('chat.photo_alt', { name: who })} width={p.w} height={p.h} loading="lazy" decoding="async" />
      <span class="cap">{p.w}×{p.h} · {sizeText(p.bytes)}</span>
    </button>
  {/each}
</div>

{#if cur}
  <div class="vw" role="presentation" onclick={close}>
    <div class="box" bind:this={viewer} role="dialog" aria-modal="true" aria-label={t('chat.photo_alt', { name: who })} tabindex="-1" onclick={(e) => e.stopPropagation()} onkeydown={() => {}}>
      <img src={cur.url} alt={t('chat.photo_alt', { name: who })} />
      <div class="bar">
        <span class="faint">{open! + 1} / {photos.length} · {cur.w}×{cur.h} · {sizeText(cur.bytes)}</span>
        <a class="icon-btn" href={cur.url} target="_blank" rel="noopener noreferrer" aria-label={t('chat.photo_save')} data-tip={t('chat.photo_save')}><Icon name="expand" size={17} /></a>
        <button class="icon-btn" onclick={close} aria-label={t('chat.photo_close')}><Icon name="x" size={18} /></button>
      </div>
      {#if photos.length > 1}
        <button class="nav l icon-btn" onclick={() => step(-1)} aria-label={t('chat.photo_prev')}><Icon name="chevron-left" size={22} /></button>
        <button class="nav r icon-btn" onclick={() => step(1)} aria-label={t('chat.photo_next')}><Icon name="chevron-right" size={22} /></button>
      {/if}
    </div>
  </div>
{/if}

<style>
  .ph { margin-top: 6px; display: grid; gap: 4px; max-width: 100%; }
  .ph.one { width: min(360px, 100%); }
  .ph.multi { grid-template-columns: repeat(2, minmax(0, 1fr)); width: min(330px, 100%); }
  .pb { all: unset; position: relative; display: block; overflow: hidden; border-radius: 12px; border: 1px solid var(--border-strong); background: var(--s2); cursor: zoom-in; box-sizing: border-box; max-height: 320px; }
  .pb:focus-visible { outline: 2px solid var(--accent-3); outline-offset: 2px; }
  .pb img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .pb:hover img { filter: brightness(1.06); }
  .cap { position: absolute; left: 8px; bottom: 8px; font-size: 0.74rem; padding: 2px 7px; border-radius: 6px; background: rgba(6, 10, 19, 0.7); color: #E8EEF9; opacity: 0; transition: opacity var(--d1); }
  .pb:hover .cap, .pb:focus-visible .cap { opacity: 1; }
  .vw { position: fixed; inset: 0; z-index: 140; background: rgba(0, 0, 0, 0.82); display: grid; place-items: center; padding: 16px; animation: fade var(--d2); }
  .box { position: relative; max-width: min(96vw, 1400px); max-height: 94dvh; display: flex; flex-direction: column; gap: 8px; outline: none; }
  .box img { max-width: 100%; max-height: calc(94dvh - 52px); object-fit: contain; border-radius: 10px; background: var(--s0); align-self: center; }
  .bar { display: flex; align-items: center; justify-content: flex-end; gap: 6px; color: #E8EEF9; }
  .bar .faint { margin-right: auto; font-size: 0.84rem; color: #c3cde0; }
  .vw .icon-btn { color: #E8EEF9; background: rgba(255, 255, 255, 0.1); }
  .nav { position: absolute; top: 50%; transform: translateY(-50%); width: 44px; height: 44px; }
  .nav.l { left: 6px; } .nav.r { right: 6px; }
  @keyframes fade { from { opacity: 0; } }
</style>
