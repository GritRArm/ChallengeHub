<!--
  FieldInput.svelte
  Shows: one settings field of the Advanced card (label + the right input for its type, a lock when frozen, a reset
         button when changed, a plain-words problem line when the value is not acceptable).
  API data: none (values come from Control.svelte: the draft map; changes go back through `set`).
-->
<script lang="ts">
  import Icon from '../../lib/components/Icon.svelte';
  import type { Field } from '../../lib/controlSchema';
  import { fromLocal, toLocal } from '../../lib/controlView';
  import { t, hasText } from '../../lib/i18n.svelte';

  let { f, value, base, locked = false, off = false, problem = '', set, shown }:
    { f: Field; value: unknown; base: unknown; locked?: boolean; off?: boolean; problem?: string; set: (k: string, v: string | number | boolean) => void; shown: string } = $props();
  const label = $derived(hasText(`control.f.${f.key}`) ? t(`control.f.${f.key}`) : f.key);
  const changed = $derived(value !== base);
  const id = $derived(`f-${f.key}`);
</script>

<div class="f" class:dirty={changed} class:off class:wide={f.type === 'longtext' || f.type === 'classes'}>
  <label for={id}>{label}</label>
  <div class="ctl">
    {#if locked}
      <span class="lockedv" data-tip={t('control.locked')}><Icon name="lock" size={13} />{shown}</span>
    {:else if f.type === 'longtext'}
      <textarea {id} class="input mono" rows="8" value={String(value ?? '')} oninput={(e) => set(f.key, e.currentTarget.value)} placeholder={t('control.spec_ph')}></textarea>
    {:else if f.type === 'classes'}
      <textarea {id} class="input mono" rows="4" value={String(value ?? '')} oninput={(e) => set(f.key, e.currentTarget.value)} placeholder={t('control.classes_ph')}></textarea>
    {:else if f.type === 'bool'}
      <input {id} class="switch" type="checkbox" checked={!!value} onchange={(e) => set(f.key, e.currentTarget.checked)} />
    {:else if f.type === 'select'}
      <select {id} class="input" value={String(value ?? '')} onchange={(e) => set(f.key, e.currentTarget.value)}>{#each f.options ?? [] as o (o)}<option value={o}>{t(`control.opt.${o}`)}</option>{/each}</select>
    {:else if f.type === 'number'}
      <span class="nw"><input {id} class="input num" type="number" min={f.min} max={f.max} step={f.step ?? 1} value={value ?? ''} aria-invalid={!!problem}
        oninput={(e) => set(f.key, e.currentTarget.value === '' ? '' : e.currentTarget.valueAsNumber)} />{#if f.unit}<em>{t(`unit.${f.unit}`)}</em>{/if}</span>
    {:else if f.type === 'time'}
      <input {id} class="input num" type="datetime-local" value={toLocal(value)} onchange={(e) => set(f.key, fromLocal(e.currentTarget.value))} aria-invalid={!!problem} />
    {:else if f.where === 'hours'}
      <input {id} class="input num" type="time" value={String(value ?? '')} oninput={(e) => set(f.key, e.currentTarget.value)} disabled={off} aria-invalid={!!problem} />
    {:else}
      <input {id} class="input" type="text" value={String(value ?? '')} oninput={(e) => set(f.key, e.currentTarget.value)} aria-invalid={!!problem} />
    {/if}
    {#if changed}<button class="icon-btn sm" type="button" onclick={() => set(f.key, base as string)} aria-label={t('control.reset')} data-tip={t('control.reset')}><Icon name="undo-2" size={14} /></button>{/if}
  </div>
  {#if problem}<p class="prob" role="alert">{problem}</p>{/if}
  {#if f.type === 'classes' && !locked}<p class="hint">{t('control.classes_hint')}</p>{/if}
</div>

<style>
  .f { display: flex; flex-direction: column; gap: 5px; min-width: 0; padding: 6px 8px; margin-inline: -8px; border-radius: var(--radius-sm); }
  .f.wide { grid-column: 1 / -1; }
  .f.dirty { background: var(--accent-1); box-shadow: inset 2px 0 0 var(--accent-3); }
  .f.off { opacity: 0.55; }
  label { font-size: 0.82rem; color: var(--t2); font-weight: 560; }
  .ctl { display: flex; align-items: center; gap: 4px; }
  .ctl :global(.input) { min-height: 36px; }
  textarea.input { resize: vertical; min-height: 6em; font-size: 0.88rem; line-height: 1.5; }
  .nw { position: relative; display: block; width: 100%; }
  .nw .input { padding-right: 46px; }
  .nw em { position: absolute; right: 10px; top: 50%; transform: translateY(-50%); font-style: normal; color: var(--t3); font-size: 0.78rem; pointer-events: none; }
  .lockedv { display: inline-flex; align-items: center; gap: 6px; color: var(--t3); padding: 6px 4px; cursor: help; white-space: pre-line; }
  .icon-btn.sm { width: 28px; height: 28px; flex: none; }
  .prob { font-size: 0.8rem; color: var(--fault); margin: 0; }
  .hint { font-size: 0.78rem; color: var(--t3); margin: 0; }
  [aria-invalid='true'] { border-color: var(--fault); }
</style>
