<!--
  ClassChips.svelte
  Shows: a chip input for the classes of a challenge. Type a class and press Enter (or comma); the x removes a chip; drag a chip
         (or use its arrow buttons on a phone) to change the order. The small number on each chip is the class id the model
         must output (first = 0).
  API data: none (the parent keeps the list and sends it as PATCH classes [{key, name}]).
-->
<script lang="ts">
  import Icon from '../../../lib/components/Icon.svelte';
  import { t } from '../../../lib/i18n.svelte';

  let { classes = $bindable([]), onedit }: { classes?: { key: string; name: string }[]; onedit?: () => void } = $props();
  let text = $state('');
  let msg = $state('');
  let dragFrom = $state<number | null>(null);
  let overAt = $state<number | null>(null);
  const KEY_RE = /^[A-Za-z0-9_.-]{1,40}$/;

  /** Add one or several classes (Enter, comma, paste with line breaks). A name with spaces becomes the key with underscores. */
  function add(raw: string): boolean {
    msg = '';
    const parts = raw.split(/[\n,]/).map((x) => x.trim().replace(/\s+/g, ' ')).filter(Boolean);
    let list = [...classes];
    for (const name of parts) {
      const key = name.replace(/ /g, '_');
      if (!KEY_RE.test(key)) { msg = t('newch.class_bad'); return false; }
      if (list.some((c) => c.key.toLowerCase() === key.toLowerCase())) { msg = t('newch.class_dup', { name }); return false; }
      if (list.length >= 100) { msg = t('newch.class_max'); return false; }
      list = [...list, { key, name }];
    }
    classes = list;
    onedit?.();
    return true;
  }
  function onkey(e: KeyboardEvent) {
    if (e.key === 'Enter' || e.key === ',') { e.preventDefault(); if (text.trim() && add(text)) text = ''; }
    else if (e.key === 'Backspace' && !text && classes.length) { classes = classes.slice(0, -1); onedit?.(); }
  }
  const onblur = () => { if (text.trim() && add(text)) text = ''; };
  const move = (from: number, to: number) => {
    if (to < 0 || to >= classes.length || from === to) return;
    const l = [...classes]; const [x] = l.splice(from, 1); l.splice(to, 0, x); classes = l; onedit?.();
  };
  const remove = (i: number) => { classes = classes.filter((_, j) => j !== i); msg = ''; onedit?.(); };
</script>

<div class="box" role="group" aria-label={t('newch.classes_q')}>
  <ul class="chips">
    {#each classes as c, i (c.key)}
      <li class="chipx" class:over={overAt === i && dragFrom !== null && dragFrom !== i} draggable="true"
        ondragstart={(e) => { dragFrom = i; e.dataTransfer?.setData('text/plain', String(i)); }}
        ondragover={(e) => { e.preventDefault(); overAt = i; }}
        ondrop={(e) => { e.preventDefault(); if (dragFrom !== null) move(dragFrom, i); dragFrom = overAt = null; }}
        ondragend={() => { dragFrom = overAt = null; }}>
        <span class="id num">{i}</span>
        <button class="mv" type="button" onclick={() => move(i, i - 1)} disabled={i === 0} aria-label={t('newch.class_move_left', { name: c.name })}><Icon name="chevron-left" size={13} /></button>
        <span class="nm">{c.name}</span>
        <button class="mv" type="button" onclick={() => move(i, i + 1)} disabled={i === classes.length - 1} aria-label={t('newch.class_move_right', { name: c.name })}><Icon name="chevron-right" size={13} /></button>
        <button class="x" type="button" onclick={() => remove(i)} aria-label={t('newch.class_remove', { name: c.name })}><Icon name="x" size={14} /></button>
      </li>
    {/each}
    <li class="inp"><input id="nc-class" bind:value={text} onkeydown={onkey} {onblur} maxlength="60" placeholder={t('newch.classes_ph')} aria-label={t('newch.classes_aria')} aria-invalid={!!msg} /></li>
  </ul>
</div>
{#if msg}<p class="prob" role="alert">{msg}</p>{/if}
<p class="hint">{t('newch.classes_hint')}</p>

<style>
  .box { padding: 10px; border-radius: var(--radius-md); border: var(--border-w) solid var(--border-strong); background: var(--s1); }
  .box:focus-within { border-color: var(--accent-3); box-shadow: 0 0 0 3px var(--accent-1); }
  .chips { list-style: none; margin: 0; padding: 0; display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  .chipx { display: inline-flex; align-items: center; gap: 6px; padding: 4px 6px 4px 10px; border-radius: var(--radius-pill); background: var(--accent-1); border: var(--border-w) solid var(--accent-2); font-size: 0.92rem; cursor: grab; }
  .chipx.over { box-shadow: -3px 0 0 var(--accent-3); }
  .id { color: var(--t3); font-size: 0.74rem; } .nm { overflow-wrap: anywhere; }
  .x, .mv { all: unset; cursor: pointer; display: inline-grid; place-items: center; width: 22px; height: 22px; border-radius: 50%; color: var(--t2); }
  .x:hover, .mv:hover:not(:disabled) { background: var(--accent-2); color: var(--t1); } .x:focus-visible, .mv:focus-visible { outline: 2px solid var(--accent-3); }
  .mv { width: 18px; opacity: 0; } .mv:disabled { cursor: default; opacity: 0 !important; } .chipx:hover .mv:not(:disabled), .chipx:focus-within .mv:not(:disabled) { opacity: 1; }
  @media (hover: none) { .mv:not(:disabled) { opacity: 1; } }
  .inp { flex: 1; min-width: 180px; } .inp input { all: unset; box-sizing: border-box; width: 100%; padding: 6px; font-size: 0.95rem; color: var(--t1); }
  .inp input::placeholder { color: var(--t3); }
  .prob { color: var(--fault); font-size: 0.84rem; margin: 6px 0 0; } .hint { color: var(--t3); font-size: 0.82rem; margin: 6px 0 0; }
</style>
