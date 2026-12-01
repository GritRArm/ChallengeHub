<!--
  ChallengePage.svelte
  Shows: one challenge for a student: rules in numbers, the teacher's spec, and my status with Join / Leave.
         In group mode joining happens through a group (see the Group page).
  API data: GET /api/challenges/{slug}, GET /api/challenges/{slug}/me, POST /api/challenges/{slug}/join and /leave.
-->
<script lang="ts">
  import Icon from '../../lib/components/Icon.svelte';
  import Markdown from '../../lib/components/Markdown.svelte';
  import Modal from '../../lib/components/Modal.svelte';
  import Skeleton from '../../lib/components/Skeleton.svelte';
  import { real } from '../../lib/api/client';
  import type { ChallengeFull } from '../../lib/api/types';
  import { t } from '../../lib/i18n.svelte';
  import { link } from '../../lib/router.svelte';
  import { dayTime } from '../../lib/format';
  import { session } from '../../lib/session.svelte';
  import { toast } from '../../lib/toast.svelte';

  let { slug }: { slug: string } = $props();
  let ch = $state<ChallengeFull | null>(null);
  let mine = $state<{ entrant: { status: string; repo: string } | null; group: { id: number; name: string } | null; is_leader: boolean } | null>(null);
  let err = $state('');
  let busy = $state(false);
  let leaving = $state(false);
  const student = $derived(session.me?.role === 'student');

  async function load() {
    try { [ch, mine] = await Promise.all([real.challenge(slug), real.mine(slug)]); } catch (e) { err = (e as Error).message; }
  }
  $effect(() => { ch = null; err = ''; void load(); });
  async function join() { busy = true; err = ''; try { await real.join(slug); toast(t('challenge.joined_toast')); await load(); } catch (e) { err = (e as Error).message; } finally { busy = false; } }
  async function leave() { busy = true; err = ''; leaving = false; try { await real.leave(slug); toast(t('challenge.left_toast')); await load(); } catch (e) { err = (e as Error).message; } finally { busy = false; } }

  const s = $derived(ch?.settings ?? {});
  const finished = $derived(!!ch && ['ending', 'final_running', 'final_review', 'finalized', 'archived'].includes(ch.state));
  const joinable = $derived(!!ch && ['open', 'paused', 'scheduled'].includes(ch.state) && s.join_open !== false);
  const tiles = $derived(ch ? [
    { k: 'interval', v: s.interval_min, u: t('unit.min') }, { k: 'images', v: s.n_images, u: t('unit.img') }, { k: 'window', v: s.window_k, u: t('unit.evals') },
    { k: 'min_evals', v: s.min_evals, u: t('unit.evals') }, { k: 'latency', v: s.latency_ms, u: t('unit.ms') }, { k: 'commits', v: s.commits_per_day, u: t('challenge.per_day') },
  ] : []);
</script>

<div class="page">
  {#if !ch}
    {#if err}<p class="banner" role="alert"><Icon name="circle-x" size={16} />{err}</p>{:else}<Skeleton w="260px" h="1.6rem" /><Skeleton w="100%" h="110px" r="16px" /><Skeleton w="100%" h="300px" r="16px" />{/if}
  {:else}
    <div class="page-head">
      <div class="col" style="gap:4px;min-width:0"><h1>{ch.title}</h1>
        <div class="row" style="flex-wrap:wrap"><span class="chip {ch.state === 'open' ? 'ok' : ch.state === 'paused' ? 'wait' : 'grey'}">{t(`state.${ch.state}`)}</span><span class="chip">{t(`mode.${ch.mode}`)}</span>
          {#if ch.end_at}<span class="faint small">{t('challenges.ends', { when: dayTime(ch.end_at) })}</span>{/if}</div></div>
    </div>

    {#if err}<p class="banner" role="alert"><Icon name="circle-x" size={16} />{err}</p>{/if}

    <section class="glass me">
      {#if mine?.entrant}
        <div class="st"><span class="ic ok"><Icon name="circle-check" size={20} /></span><div><b>{ch.mode === 'group' && mine.group ? t('challenge.in_group', { name: mine.group.name }) : t('challenge.joined')}</b>
          <p class="muted small">{mine.entrant.repo}</p></div></div>
        <div class="acts">
          <a class="btn primary" href="/c/{slug}/model" use:link><Icon name="git-commit-horizontal" size={16} />{t('nav.model')}</a>
          <a class="btn" href="/c/{slug}/board" use:link><Icon name="trophy" size={16} />{t('nav.board')}</a>
          <a class="btn" href="/c/{slug}/kit" use:link><Icon name="download" size={16} />{t('nav.kit')}</a>
          {#if ch.mode === 'individual'}<button class="btn ghost" disabled={busy} onclick={() => (leaving = true)}>{t('challenge.leave')}</button>{/if}
        </div>
      {:else if !student}
        <div class="st"><span class="ic ok"><Icon name={session.me?.role === 'teacher' ? 'settings' : 'shield-check'} size={20} /></span>
          <div><b>{session.me?.role === 'teacher' ? t('challenge.staff_teacher') : t('challenge.staff_validator')}</b><p class="muted small">{t('challenge.staff_hint')}</p></div></div>
        <div class="acts">
          {#if session.me?.role === 'teacher'}<a class="btn primary" href="/c/{slug}/control" use:link><Icon name="settings" size={16} />{t('control.title')}</a>
          {:else}<a class="btn primary" href="/c/{slug}/validate" use:link><Icon name="shield-check" size={16} />{t('home.desk')}</a>{/if}
          <a class="btn" href="/c/{slug}/board" use:link><Icon name="trophy" size={16} />{t('nav.board')}</a>
        </div>
      {:else if finished}
        <div class="st"><span class="ic"><Icon name="flag" size={20} /></span><div><b>{t('challenge.ended')}</b><p class="muted small">{t('challenge.ended_hint')}</p></div></div>
        <div class="acts"><a class="btn primary" href="/c/{slug}/board" use:link><Icon name="trophy" size={16} />{t('nav.board')}</a></div>
      {:else}
        <div class="st"><span class="ic"><Icon name="users" size={20} /></span><div><b>{t('challenge.not_joined')}</b><p class="muted small">{ch.mode === 'group' ? t('challenge.group_hint') : joinable ? t('challenge.join_hint') : t('challenge.join_closed')}</p></div></div>
        <div class="acts">
          {#if ch.mode === 'group'}<a class="btn primary" href="/c/{slug}/group" use:link>{t('nav.group')}</a>
          {:else if student}<span data-tip={joinable ? undefined : t('challenge.join_closed')}><button class="btn primary" disabled={busy || !joinable} onclick={join}><Icon name="plus" size={16} />{t('challenge.join')}</button></span>{/if}
        </div>
      {/if}
    </section>

    <div class="tiles">
      {#each tiles as x (x.k)}<div class="kpi glass"><span class="k-label">{t(`challenge.tile.${x.k}`)}</span><span class="k-num">{x.v}<small> {x.u}</small></span></div>{/each}
    </div>

    <section class="glass spec">
      <h2>{t('challenge.spec')}</h2>
      {#if ch.spec_md.trim()}<Markdown text={ch.spec_md} />{:else}<p class="muted">{t('challenge.no_spec')}</p>{/if}
      {#if ch.classes.length}<div class="classes"><span class="faint">{t('challenge.classes')}</span>{#each ch.classes as c (c.key)}<span class="chip">{c.name}</span>{/each}</div>{/if}
    </section>
  {/if}
</div>

{#if leaving}
  <Modal title={t('challenge.leave')} onclose={() => (leaving = false)}>
    <p>{t('challenge.leave_body')}</p>
    {#snippet footer()}<button class="btn ghost" onclick={() => (leaving = false)}>{t('common.cancel')}</button><button class="btn danger" onclick={leave}>{t('challenge.leave')}</button>{/snippet}
  </Modal>
{/if}

<style>
  .me { padding: 16px 18px; display: flex; align-items: center; gap: 16px; flex-wrap: wrap; justify-content: space-between; }
  .st { display: flex; gap: 12px; align-items: flex-start; min-width: 0; } .ic { color: var(--t3); display: inline-flex; } .ic.ok { color: var(--ok); } .small { font-size: 0.86rem; }
  .acts { display: flex; gap: 8px; flex-wrap: wrap; }
  .tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; } .tiles .kpi small { font-size: 0.85rem; color: var(--t3); font-weight: 500; margin-left: 4px; }
  .spec { padding: 18px 20px; display: flex; flex-direction: column; gap: 12px; } .classes { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; padding-top: 8px; border-top: 1px solid var(--border); }
  .banner { display: flex; gap: 8px; align-items: flex-start; padding: 10px 12px; border-radius: var(--radius-md); background: var(--fault-bg); color: var(--fault); border: 1px solid color-mix(in srgb, var(--fault) 40%, transparent); }
</style>
