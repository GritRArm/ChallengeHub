<!--
  EmojiPicker.svelte
  Shows: the full emoji picker: search by name or keyword, nine categories plus "Frequent" (kept in this browser), colour glyphs
         from the bundled Noto Color Emoji font. A floating panel next to its button on desktop, a bottom sheet on phones.
         The emoji list (about 1900 entries, MIT data from emojibase) is a lazy chunk, loaded when the picker first opens.
  API data: none (browser only: localStorage "chub.emoji.recent").
-->
<script lang="ts">
  import { onMount, tick } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import { t } from '../../lib/i18n.svelte';
  import { ui } from '../../lib/session.svelte';
  import { emojiShow } from './text';

  let { anchor, onpick, onclose, label = '' }: { anchor?: HTMLElement | null; onpick: (emoji: string) => void; onclose: () => void; label?: string } = $props();

  type Data = { groups: string[]; e: [string, string, string, number][] };
  const SEED = ['👍', '❤️', '😂', '🎉', '🔥', '👏', '🙏', '😮', '😀', '🤔', '😎', '✅', '🚀', '💯', '👀', '🍌'];
  const KEY = 'chub.emoji.recent';
  let data = $state<Data | null>(null);
  let failed = $state(false);
  let q = $state('');
  let cat = $state('recent');
  let recent = $state<string[]>(load());
  let root: HTMLDivElement;
  let input = $state<HTMLInputElement>();
  let pos = $state<{ left: number; top: number } | null>(null);

  function load(): string[] {
    try { const v = JSON.parse(localStorage.getItem(KEY) || '[]'); if (Array.isArray(v) && v.length) return v.filter((x) => typeof x === 'string').slice(0, 32); } catch { /* optional */ }
    return SEED;
  }
  function remember(e: string) {
    recent = [e, ...recent.filter((x) => x !== e)].slice(0, 32);
    try { localStorage.setItem(KEY, JSON.stringify(recent)); } catch { /* optional */ }
  }
  function pick(e: string) { remember(e); onpick(e); }

  const names = $derived(data ? new Map(data.e.map((x) => [x[0], x[1]])) : new Map<string, string>());
  const shown = $derived.by((): { e: string; n: string }[] => {
    if (!data) return [];
    const s = q.trim().toLowerCase();
    if (s) {
      const words = s.split(/\s+/);
      const out: { e: string; n: string }[] = [];
      for (const [e, n, tags] of data.e) {
        const hay = `${n} ${tags}`.toLowerCase();
        if (e === s || words.every((w) => hay.includes(w))) out.push({ e, n });
        if (out.length >= 240) break;
      }
      return out;
    }
    if (cat === 'recent') return recent.map((e) => ({ e, n: names.get(e) ?? names.get(e.replace(/️/g, '')) ?? e }));
    const gi = data.groups.indexOf(cat);
    return data.e.filter((x) => x[3] === gi).map(([e, n]) => ({ e, n }));
  });

  onMount(() => {
    import('./emoji-data.json').then((m) => { data = (m.default ?? m) as Data; }).catch(() => { failed = true; });
    void place();
    if (!ui.phone) input?.focus();
    const down = (ev: PointerEvent) => { const n = ev.target as Node; if (!root.contains(n) && !anchor?.contains(n)) onclose(); };
    document.addEventListener('pointerdown', down, true);
    return () => document.removeEventListener('pointerdown', down, true);
  });

  /** Fixed position next to the button, kept inside the window (the message list scrolls, so no clipping). */
  async function place() {
    await tick();
    if (ui.phone || !anchor || !root) { pos = null; return; }
    const a = anchor.getBoundingClientRect();
    const w = root.offsetWidth, h = root.offsetHeight;
    const left = Math.max(8, Math.min(innerWidth - w - 8, a.right - w));
    const below = a.bottom + 6 + h <= innerHeight - 8;
    const top = below ? a.bottom + 6 : Math.max(8, a.top - h - 6);
    pos = { left, top };
  }
  function key(e: KeyboardEvent) { if (e.key === 'Escape') { e.stopPropagation(); onclose(); } }
  const cats = $derived(['recent', ...(data?.groups ?? ['smileys-emotion', 'people-body', 'animals-nature', 'food-drink', 'travel-places', 'activities', 'objects', 'symbols', 'flags'])]);
</script>

<svelte:window onresize={place} />
{#if ui.phone}<div class="scrim" role="presentation"></div>{/if}
<div class="picker emoji-font" class:sheet={ui.phone} bind:this={root} role="dialog" aria-label={label || t('chat.emoji_title')} tabindex="-1" onkeydown={key}
  style:left={pos ? `${pos.left}px` : undefined} style:top={pos ? `${pos.top}px` : undefined} style:visibility={!ui.phone && !pos ? 'hidden' : undefined}>
  <label class="search">
    <Icon name="search" size={16} />
    <input bind:this={input} bind:value={q} placeholder={t('chat.emoji_search')} aria-label={t('chat.emoji_search_aria')} autocomplete="off" spellcheck="false" />
  </label>
  <div class="cats" role="tablist" aria-label={t('chat.emoji_title')}>
    {#each cats as c (c)}
      <button type="button" role="tab" class="cat" class:on={cat === c && !q} aria-selected={cat === c && !q} onclick={() => { cat = c; q = ''; }}>{t(`chat.emoji_cat.${c === 'recent' ? 'recent' : c}`)}</button>
    {/each}
  </div>
  <div class="grid" role="listbox" aria-label={t('chat.emoji_title')}>
    {#each shown as x (x.e)}
      <button type="button" class="emo" role="option" aria-selected="false" aria-label={x.n} title={x.n} onclick={() => pick(x.e)}>{emojiShow(x.e)}</button>
    {/each}
    {#if !data && !failed}<p class="note">{t('chat.emoji_loading')}</p>
    {:else if data && !shown.length}<p class="note">{t('chat.emoji_none')}</p>{/if}
  </div>
  <p class="foot">{t('chat.emoji_note')}</p>
</div>

<style>
  .emoji-font { font-family: var(--font-ui), 'Noto Color Emoji', 'Apple Color Emoji', 'Segoe UI Emoji', sans-serif; }
  .picker { position: fixed; z-index: 120; width: 380px; max-width: calc(100vw - 16px); border-radius: 14px; background: var(--s2); border: 1px solid var(--border-strong); box-shadow: var(--shadow-2); padding: 12px; box-sizing: border-box; color: var(--t1); outline: none; animation: pop var(--d2) var(--ease); }
  .picker.sheet { left: 0; right: 0; bottom: 0; top: auto; width: auto; max-width: none; border-radius: 16px 16px 0 0; padding-bottom: calc(12px + env(safe-area-inset-bottom)); z-index: 121; }
  .scrim { position: fixed; inset: 0; z-index: 120; background: rgba(0, 0, 0, 0.45); }
  @keyframes pop { from { opacity: 0; transform: translateY(6px); } }
  .search { display: flex; align-items: center; gap: 8px; padding: 8px 10px; border-radius: 10px; background: var(--s0); border: 1px solid var(--border-strong); color: var(--t3); }
  .search:focus-within { border-color: var(--accent-3); box-shadow: 0 0 0 3px var(--accent-1); }
  .search input { flex: 1; min-width: 0; border: 0; background: none; color: var(--t1); outline: none; font-size: 0.94rem; }
  .cats { display: flex; gap: 2px; margin: 10px 0 4px; flex-wrap: wrap; }
  .cat { border: 0; background: none; color: var(--t3); font-size: 0.8rem; padding: 6px 8px; border-radius: 6px; cursor: pointer; }
  .cat:hover { color: var(--t1); }
  .cat.on { color: var(--t1); background: var(--s3); }
  .cat:focus-visible, .emo:focus-visible { outline: 2px solid var(--accent-3); }
  .grid { display: grid; grid-template-columns: repeat(8, minmax(0, 1fr)); gap: 2px; height: 224px; overflow-y: auto; align-content: start; overscroll-behavior: contain; }
  .emo { aspect-ratio: 1; min-width: 0; border: 0; border-radius: 8px; background: none; font-size: 22px; line-height: 1; cursor: pointer; padding: 0; display: grid; place-items: center; }
  .emo:hover { background: var(--accent-1); }
  .note { grid-column: 1 / -1; color: var(--t3); font-size: 0.86rem; padding: 14px 4px; text-align: center; }
  .foot { margin: 8px 0 0; font-size: 0.74rem; color: var(--t3); }
  @media (max-width: 720px) { .grid { height: 36dvh; } .emo { font-size: 24px; } }
</style>
