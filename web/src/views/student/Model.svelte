<!--
  Model.svelte
  Shows: "My model": my Gogs repo and its branches (head sha + message) with Commit and Check-repo buttons, the model
         that is active now, how many commits are left today, and the commit history with states, plain reasons and
         Re-activate for older models.
  API data: GET /api/challenges/{slug}/me, /repo, /commits; POST .../commits, .../commits/{id}/reactivate, .../preflight.
-->
<script lang="ts">
  import Icon from '../../lib/components/Icon.svelte';
  import CopyBtn from '../../lib/components/CopyBtn.svelte';
  import Skeleton from '../../lib/components/Skeleton.svelte';
  import CommitDialog from './CommitDialog.svelte';
  import { ApiError, real } from '../../lib/api/client';
  import { t } from '../../lib/i18n.svelte';
  import { link, navigate } from '../../lib/router.svelte';
  import { dayTime } from '../../lib/format';
  import { reasonText, IN_FLIGHT } from '../../lib/commitText';
  import { toast } from '../../lib/toast.svelte';

  let { slug }: { slug: string } = $props();
  type Branch = { name: string; sha: string; message: string };
  let mine = $state<{ entrant: { status: string; repo: string } | null; is_leader: boolean; group: { id: number } | null } | null>(null);
  let repo = $state<{ repo: string; private: boolean; default_branch: string; visibility_problem: string | null; branches: Branch[]; daily_used: number; daily_limit: number } | null>(null);
  let repoErr = $state<ApiError | null>(null);
  let hist = $state<any[] | null>(null); // eslint-disable-line @typescript-eslint/no-explicit-any
  let picking = $state<Branch | null>(null);
  let busy = $state<string>('');
  let loading = $state(true);

  async function load() {
    loading = true; repoErr = null;
    try { mine = await real.mine(slug); } catch { mine = null; }
    if (mine?.entrant) {
      const [r, h] = await Promise.allSettled([real.repo(slug), real.history(slug)]);
      if (r.status === 'fulfilled') repo = r.value; else repoErr = r.reason as ApiError;
      if (h.status === 'fulfilled') hist = h.value.commits;
    }
    loading = false;
  }
  $effect(() => { void slug; void load(); });

  const active = $derived(hist?.find((c) => c.state === 'active'));
  const inflight = $derived(hist?.find((c) => IN_FLIGHT.includes(c.state)));
  const leaderBlock = $derived(!!mine?.group && !mine.is_leader);
  const stateTone = (s: string) => (s === 'active' ? 'ok' : ['rejected', 'fetch_failed'].includes(s) ? 'fault' : IN_FLIGHT.includes(s) ? 'wait' : 'grey');

  async function check(b: Branch) {
    busy = `chk:${b.name}`;
    try { const r = await real.preflight(slug, b.sha); navigate(`/c/${slug}/model/check?job=${r.job_id}&sha=${b.sha}`); } catch (e) { toast((e as Error).message, { kind: 'fault' }); } finally { busy = ''; }
  }
  async function reactivate(id: number) {
    busy = `re:${id}`;
    try { await real.reactivate(slug, id); toast(t('model.reactivated')); await load(); } catch (e) { toast((e as Error).message, { kind: 'fault' }); } finally { busy = ''; }
  }
  const visText = (p: string) => t(`model.vis.${p}`);
</script>

<div class="page">
  <div class="page-head">
    <div class="col" style="gap:2px"><h1>{t('model.title')}</h1><span class="sub">{t('model.sub')}</span></div>
    <span class="spacer"></span><a class="btn sm" href="/c/{slug}/kit" use:link><Icon name="download" size={15} />{t('nav.kit')}</a>
  </div>

  {#if loading}
    <Skeleton w="100%" h="120px" r="16px" /><Skeleton w="100%" h="220px" r="16px" />
  {:else if !mine?.entrant}
    <div class="empty glass"><div class="ico"><Icon name="git-commit-horizontal" size={22} /></div><h3>{t('model.not_joined_title')}</h3><p>{t('model.not_joined_body')}</p><a class="btn primary" href="/c/{slug}" use:link>{t('model.go_challenge')}</a></div>
  {:else}
    <section class="glass now">
      <div class="r1">
        <span class="lbl">{t('model.active')}</span>
        {#if active}<span class="chip ok"><Icon name="check" size={12} />{t('commit.state.active')}</span>{:else if inflight}<span class="chip wait">{t(`commit.state.${inflight.state}`)}</span>{:else}<span class="chip grey">{t('model.none')}</span>{/if}
      </div>
      {#if active}
        <div class="sha"><code>{active.sha7}</code><CopyBtn text={active.sha} label={t('board.copy_commit')} /><span class="msg ellipsis">{active.message}</span></div>
        <p class="faint small">{t('model.since', { when: dayTime(active.activated_at ?? active.requested_at) })}</p>
      {:else}<p class="muted">{t('model.none_hint')}</p>{/if}
      {#if repo}<div class="used"><span class="num"><b>{repo.daily_used}</b> / {repo.daily_limit}</span><span class="faint">{t('model.used_today')}</span></div>{/if}
    </section>

    {#if leaderBlock}<p class="banner wait" role="status"><Icon name="info" size={16} />{t('model.leader_only')}</p>{/if}

    <section class="glass repo">
      <header><h2>{t('model.repo')}</h2>
        {#if repo}<span class="mono repo-name">{repo.repo}</span><CopyBtn text={repo.repo} label={t('common.copy')} /><span class="chip">{repo.private ? t('model.private') : t('model.public')}</span>{/if}
        <span class="spacer"></span><button class="btn sm ghost" onclick={load}><Icon name="refresh-cw" size={15} />{t('board.refresh')}</button></header>
      {#if repoErr}
        <div class="banner fault" role="alert"><Icon name="circle-x" size={16} /><div><b>{repoErr.message}</b><p>{t('model.repo_next')}</p></div></div>
      {:else if repo}
        {#if repo.visibility_problem}<p class="banner wait" role="status"><Icon name="info" size={16} />{visText(repo.visibility_problem)}</p>{/if}
        <div class="branches">
          {#each repo.branches as b (b.name)}
            <div class="br">
              <div class="bi"><Icon name="git-compare-arrows" size={15} /><b>{b.name}</b>{#if b.name === repo.default_branch}<span class="chip">{t('model.default')}</span>{/if}</div>
              <div class="bm"><code>{b.sha.slice(0, 7)}</code><span class="ellipsis">{b.message || t('commit.no_message')}</span></div>
              <div class="ba">
                <button class="btn sm" disabled={!!busy || !!inflight} onclick={() => check(b)} data-tip={t('model.check_tip')}><Icon name="shield-check" size={15} />{t('model.check')}</button>
                <span data-tip={repo.visibility_problem === 'make_repo_public' ? t('errors.repo_must_be_public') : leaderBlock ? t('model.leader_only') : inflight ? t('model.in_progress') : active?.sha === b.sha ? t('model.already_active') : repo.daily_used >= repo.daily_limit ? t('model.daily_limit') : undefined}>
                  <button class="btn sm primary" disabled={!!busy || !!inflight || leaderBlock || active?.sha === b.sha || repo.daily_used >= repo.daily_limit || repo.visibility_problem === 'make_repo_public'} onclick={() => (picking = b)}>{t('model.commit')}</button></span>
              </div>
            </div>
          {/each}
        </div>
      {/if}
    </section>

    <section class="glass hist">
      <header><h2>{t('model.history')}</h2></header>
      {#if !hist?.length}<p class="muted pad">{t('model.history_empty')}</p>{:else}
        {#each hist as c (c.id)}
          <div class="h">
            <span class="chip {stateTone(c.state)}">{t(`commit.state.${c.state}`)}</span>
            <code>{c.sha7}</code>
            <span class="hm ellipsis">{c.message || '–'}</span>
            <span class="faint ht">{dayTime(c.requested_at)}</span>
            {#if c.reason_code}<p class="why">{reasonText(c.reason_code, c.reason_detail)}</p>{/if}
            {#if c.state === 'superseded'}<button class="btn sm" disabled={!!busy || leaderBlock} onclick={() => reactivate(c.id)}><Icon name="rotate-ccw" size={14} />{t('model.reactivate')}</button>{/if}
          </div>
        {/each}
      {/if}
    </section>
  {/if}
</div>

{#if picking && repo}
  <CommitDialog {slug} branch={picking} used={repo.daily_used} limit={repo.daily_limit} onclose={() => (picking = null)} ondone={load} />
{/if}

<style>
  .now { padding: 16px 18px; display: flex; flex-direction: column; gap: 8px; position: relative; } .r1 { display: flex; align-items: center; gap: 10px; } .lbl { font-weight: 650; }
  .sha { display: flex; align-items: center; gap: 6px; min-width: 0; } .sha code { font-size: 1.1rem; font-weight: 650; } .msg { color: var(--t2); margin-left: 8px; } .small { font-size: 0.82rem; }
  .used { position: absolute; right: 18px; top: 14px; display: flex; align-items: baseline; gap: 8px; } .used .num { font-size: 1.1rem; }
  header { display: flex; align-items: center; gap: 10px; padding: 14px 16px 6px; flex-wrap: wrap; } .repo-name { font-size: 0.9rem; color: var(--t2); } .repo, .hist { padding-bottom: 8px; overflow: clip; }
  .branches { display: flex; flex-direction: column; } .br { display: grid; grid-template-columns: minmax(120px, 190px) minmax(0, 1fr) auto; gap: 14px; align-items: center; padding: 11px 16px; border-top: 1px solid var(--border); }
  .bi { display: flex; align-items: center; gap: 8px; min-width: 0; } .bm { display: flex; align-items: center; gap: 10px; min-width: 0; color: var(--t2); } .bm code { color: var(--t1); flex: none; } .ba { display: flex; gap: 8px; align-items: center; }
  .h { display: grid; grid-template-columns: auto auto minmax(0, 1fr) auto auto; gap: 6px 12px; align-items: center; padding: 10px 16px; border-top: 1px solid var(--border); } .why { grid-column: 1 / -1; font-size: 0.86rem; color: var(--fault); }
  .hm { color: var(--t2); } .ht { font-size: 0.8rem; } .pad { padding: 8px 16px 12px; }
  .banner { display: flex; gap: 10px; align-items: flex-start; margin: 4px 16px 8px; padding: 10px 12px; border-radius: var(--radius-md); font-size: 0.9rem; } .banner p { margin-top: 3px; color: var(--t1); font-weight: 400; }
  .banner.fault { background: var(--fault-bg); color: var(--fault); border: 1px solid color-mix(in srgb, var(--fault) 40%, transparent); } .banner.wait { background: var(--wait-bg); color: var(--wait); border: 1px solid color-mix(in srgb, var(--wait) 40%, transparent); margin-inline: 0; }
  @media (max-width: 720px) { .br { grid-template-columns: 1fr; gap: 6px; padding-inline: var(--gutter); } .h { grid-template-columns: auto 1fr; padding-inline: var(--gutter); } .ht { grid-column: 2; } .used { position: static; } header { padding-inline: var(--gutter); } .repo, .hist, .now { margin-inline: calc(var(--gutter) * -1); border-radius: 0; border-inline-width: 0; } .now { padding-inline: var(--gutter); } }
</style>
