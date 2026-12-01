<!--
  SearchPanel.svelte
  Shows: message search. A text field, chips (This channel / All channels, From person, Has photo), the results (author, time, channel
         name in All mode, a snippet with the match marked), "Load more", a loading skeleton and a friendly empty state.
         Up / Down move through the results, Enter opens one (jumps to the message, flashing it), Esc closes. It takes the place of the
         people list on a desktop and is a full-screen sheet on a phone. Matches are wrapped in <mark> text nodes, never HTML.
  API data: GET /api/chat/search (q, channel, from, has=photo, before) through ChatState.runSearch; people for "From" from ChatState.members.
-->
<script lang="ts">
  import { tick, untrack } from 'svelte';
  import Icon from '../../lib/components/Icon.svelte';
  import Avatar from '../../lib/components/Avatar.svelte';
  import { t } from '../../lib/i18n.svelte';
  import { ui } from '../../lib/session.svelte';
  import { dayTime } from '../../lib/format';
  import type { SearchHit } from '../../lib/api/types';
  import { snippet } from './text';
  import type { ChatState } from './state.svelte';

  let { chat, onclose }: { chat: ChatState; onclose: () => void } = $props();
  const s = $derived(chat.search);
  let input = $state<HTMLInputElement>();
  let list = $state<HTMLUListElement>();
  let timer: ReturnType<typeof setTimeout> | undefined;

  // ask again shortly after typing or after a chip changes (also when the open channel changes in "This channel" mode)
  $effect(() => {
    void s.q; void s.scope; void s.from; void s.photo; void (s.scope === 'this' ? chat.active : '');
    clearTimeout(timer);
    timer = setTimeout(() => untrack(() => { void chat.runSearch(); }), 250);
    return () => clearTimeout(timer);
  });
  $effect(() => { if (!ui.phone) untrack(() => input?.focus()); });
  const people = $derived(chat.members);

  function key(e: KeyboardEvent) {
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); onclose(); return; }
    if (!s.hits.length) return;
    if (e.key === 'ArrowDown') { e.preventDefault(); s.sel = Math.min(s.hits.length - 1, s.sel + 1); void scrollSel(); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); s.sel = Math.max(0, s.sel - 1); void scrollSel(); }
    else if (e.key === 'Enter') { e.preventDefault(); void open(s.hits[s.sel]); }
  }
  async function scrollSel() { await tick(); list?.querySelector('[aria-selected=true]')?.scrollIntoView({ block: 'nearest' }); }
  async function open(h: SearchHit | undefined) {
    if (!h) return;
    if (ui.phone) onclose();
    await chat.openHit(h);
  }
</script>

<!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
<div class="sp" role="search" aria-label={t('chat.search_panel')} onkeydown={key} tabindex="-1">
  <div class="top">
    <b>{t('chat.search')}</b>
    <button class="icon-btn" onclick={onclose} aria-label={t('chat.search_close')}><Icon name="x" size={18} /></button>
  </div>
  <label class="field">
    <Icon name="search" size={16} />
    <input bind:this={input} bind:value={s.q} placeholder={t('chat.search_ph')} aria-label={t('chat.search_aria')} maxlength="100" autocomplete="off" spellcheck="false"
      role="combobox" aria-expanded={s.hits.length > 0} aria-controls="sp-list" aria-activedescendant={s.hits.length ? `sp-${s.hits[s.sel]?.m.id}` : undefined} />
  </label>
  <div class="chips">
    <div class="seg" role="group" aria-label={t('chat.search_scope')}>
      <button type="button" aria-pressed={s.scope === 'this'} onclick={() => (s.scope = 'this')}>{t('chat.search_scope_this')}</button>
      <button type="button" aria-pressed={s.scope === 'all'} onclick={() => (s.scope = 'all')}>{t('chat.search_scope_all')}</button>
    </div>
    <label class="from"><span class="sr">{t('chat.search_from')}</span>
      <select class="input" bind:value={s.from} aria-label={t('chat.search_from')}>
        <option value={0}>{t('chat.search_from')}: {t('chat.search_from_any')}</option>
        {#each people as p (p.id)}<option value={p.id}>{t('chat.search_from')}: {p.nickname}</option>{/each}
      </select>
    </label>
    <button type="button" class="chip-btn" class:on={s.photo} aria-pressed={s.photo} onclick={() => (s.photo = !s.photo)}><Icon name="image" size={14} />{t('chat.search_photo')}</button>
  </div>

  <div class="body" aria-live="polite">
    {#if s.err}<p class="senderr" role="alert">{s.err}</p>{/if}
    {#if !chat.searchReady}
      <p class="faint hint">{t('chat.search_hint')}</p>
    {:else if s.loading && !s.hits.length}
      {#each [0, 1, 2] as i (i)}<div class="sk"><span class="sk-a"></span><span class="sk-l" style:width="{80 - i * 12}%"></span></div>{/each}
    {:else if s.ran && !s.hits.length && !s.err}
      <div class="empty"><div class="ico"><Icon name="search" size={20} /></div><p>{t('chat.search_empty')}</p></div>
    {:else}
      <p class="faint count">{t(s.more ? 'chat.search_count_more' : 'chat.search_count', { n: s.hits.length })}</p>
      <ul id="sp-list" class="res" role="listbox" aria-label={t('chat.search_panel')} bind:this={list}>
        {#each s.hits as h, i (h.m.id)}
          <li role="presentation">
            <button type="button" id="sp-{h.m.id}" class="hit" class:sel={i === s.sel} role="option" aria-selected={i === s.sel} data-testid="search-hit" tabindex="-1" onclick={() => { s.sel = i; void open(h); }}>
              <Avatar name={h.m.author.name} size={28} src={h.m.author.avatar} />
              <span class="hb">
                <span class="meta"><b>{h.m.author.name}</b>{#if s.scope === 'all'}<span class="faint">{t('chat.search_in', { name: h.channelName.replace(/^group-/, 'group · ') })}</span>{/if}<span class="faint">{dayTime(h.m.at)}</span></span>
                <span class="snip">{#if h.m.text}{#each snippet(h.m.text, s.q) as part}{#if part.hit}<mark>{part.t}</mark>{:else}{part.t}{/if}{/each}{:else}{t('chat.search_photo_only')}{/if}{#if h.m.photos?.length && h.m.text} <Icon name="image" size={12} />{/if}</span>
              </span>
            </button>
          </li>
        {/each}
      </ul>
      {#if s.more}<button class="more btn sm" onclick={() => chat.runSearch(true)} disabled={s.loading}>{t('chat.search_more')}</button>{/if}
    {/if}
  </div>
</div>

<style>
  .sp { display: flex; flex-direction: column; min-height: 100%; outline: none; }
  .top { display: flex; align-items: center; justify-content: space-between; padding: 0 0 6px 6px; }
  .field { display: flex; align-items: center; gap: 8px; padding: 8px 10px; border-radius: 10px; background: var(--s0); border: 1px solid var(--border-strong); color: var(--t3); }
  .field:focus-within { border-color: var(--accent-3); box-shadow: 0 0 0 3px var(--accent-1); }
  .field input { flex: 1; min-width: 0; border: 0; background: none; color: var(--t1); outline: none; font-size: 0.94rem; }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; margin: 8px 0; align-items: center; }
  .seg button { font-size: 0.8rem; padding: 4px 9px; }
  .from { flex: 1 1 130px; min-width: 0; } .from select { min-height: 30px; padding: 2px 8px; font-size: 0.84rem; }
  .chip-btn { all: unset; cursor: pointer; display: inline-flex; align-items: center; gap: 5px; height: 28px; padding: 0 10px; border-radius: var(--radius-pill); border: 1px solid var(--border-strong); color: var(--t2); font-size: 0.82rem; box-sizing: border-box; }
  .chip-btn:hover { color: var(--t1); background: var(--accent-1); } .chip-btn.on { background: var(--accent-1); border-color: var(--accent-3); color: var(--t1); } .chip-btn:focus-visible { outline: 2px solid var(--accent-3); }
  .body { flex: 1; min-height: 0; }
  .hint, .count { font-size: 0.84rem; margin: 8px 6px; }
  .res { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 2px; }
  .hit { all: unset; box-sizing: border-box; cursor: pointer; display: flex; gap: 10px; width: 100%; padding: 8px; border-radius: 10px; align-items: flex-start; }
  .hit:hover, .hit.sel { background: var(--accent-1); } .hit.sel { box-shadow: inset 0 0 0 1px var(--accent-2); }
  .hb { min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .meta { display: flex; gap: 8px; align-items: baseline; flex-wrap: wrap; font-size: 0.84rem; } .meta b { color: var(--t1); } .meta .faint { font-size: 0.74rem; }
  .snip { font-size: 0.9rem; color: var(--t2); overflow-wrap: anywhere; line-height: 1.4; }
  mark { background: var(--accent-2); color: var(--t1); border-radius: 3px; padding: 0 1px; }
  .more { margin: 8px auto; display: flex; }
  .senderr { color: var(--fault); font-size: 0.84rem; margin: 6px; }
  .empty { padding: 28px 10px; } .empty p { margin: 0; font-size: 0.9rem; }
  .sk { display: flex; align-items: center; gap: 10px; padding: 8px; } .sk-a { width: 28px; height: 28px; border-radius: 50%; background: var(--s2); } .sk-l { height: 26px; border-radius: 8px; background: var(--s2); }
</style>
