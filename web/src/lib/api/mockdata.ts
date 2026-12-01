/** Seeded generators for the mock layer: entrants, scores, eval detail, chat. Deterministic so screenshots are stable. */
import scenes from './scenes.json';
import type { Box, Card, EvalDetail, GalleryImage, Latency, Outcome } from './types';

export function mulberry32(a: number) {
  return () => {
    a |= 0; a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
export function hashStr(s: string): number {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
  return h >>> 0;
}
const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));

export interface Entrant {
  id: number; kind: 'user' | 'group'; name: string; repo: string; members: { id: number; name: string; leader: boolean }[];
  mapBase: number; fpBase: number; noise: number; failRate: number; greyRate: number; slowRate: number;
  start: number; commits: number[]; sha: string; copyOf?: number; baseline?: boolean; excluded?: boolean;
}

const USERS: [string, string][] = [
  ['Aiko', 'aiko/fruit-yolo'], ['Lucas', 'lucas-m/detect'], ['Minsu', 'minsu/tv-fruit'], ['Priya', 'priya.s/yolo-fruit'],
  ['Omar', 'omar/fruitnet'], ['Sofia', 'sofia/tv-model'], ['Kenji', 'kenji/yolo11n-fruit'], ['Elena', 'elena/fruit-detect'],
  ['Tariq', 'tariq/mango-yolo'], ['Ivan', 'ivan/yolo-ivan'], ['Hana', 'hana/tv-hana'], ['Mateo', 'mateo/quick-yolo'],
  ['Yuna', 'yuna/fruit-v3'], ['Noah', 'noah/tv-noah'], ['Leila', 'leila/detect2'], ['Zoe', 'zoe/fruits'], ['Teacher', 'teacher/baseline-yolo11n'],
];
const GROUPS = ['Falcon', 'Orca', 'Nova', 'Pixel', 'Atlas', 'Echo', 'Comet', 'Delta', 'Lynx', 'Quartz'];
const MEMBER_POOL = ['Aiko', 'Lucas', 'Minsu', 'Priya', 'Omar', 'Sofia', 'Kenji', 'Elena', 'Tariq', 'Ivan', 'Hana', 'Mateo', 'Yuna', 'Noah', 'Leila', 'Zoe', 'Ravi', 'Mina', 'Jonas', 'Amara', 'Theo', 'Sara', 'Luka', 'Nia', 'Felix', 'Rina', 'Dev', 'Ola', 'Eli', 'Maya'];
export const ME_USER = 'Minsu';
export const START_EVAL = 1;

function hex(r: () => number, n: number) { let s = ''; for (let i = 0; i < n; i++) s += '0123456789abcdef'[(r() * 16) | 0]; return s; }

export function makeEntrants(mode: 'individual' | 'group'): Entrant[] {
  const out: Entrant[] = [];
  if (mode === 'individual') {
    // order = skill order; Minsu is third. The copy (Ivan) mirrors Tariq. Last three joined late.
    USERS.forEach(([name, repo], i) => {
      const r = mulberry32(hashStr(name));
      const base = name === 'Teacher' ? 8 : i;
      const late = i >= 13 && i <= 15;
      out.push({
        id: i + 1,
        kind: 'user', name, repo, members: [],
        mapBase: 86 - base * 2.7 + (name === 'Teacher' ? 0 : 0), fpBase: 95 - base * 2.2,
        noise: 6 + r() * 5, failRate: name === 'Kenji' ? 0.06 : 0.015, greyRate: name === 'Mateo' ? 0.05 : 0.006, slowRate: 0.05 + r() * 0.1,
        start: late ? [20, 24, 28][i - 13] : 1,
        commits: [1, ...(r() > 0.4 ? [10 + ((r() * 8) | 0)] : []), ...(r() > 0.6 ? [22 + ((r() * 6) | 0)] : [])],
        sha: hex(r, 7), baseline: name === 'Teacher', copyOf: name === 'Ivan' ? 9 : undefined, excluded: name === 'Zoe',
      });
    });
  } else {
    GROUPS.forEach((g, i) => {
      const r = mulberry32(hashStr(g));
      const members = [0, 1, 2].map((k) => ({ id: 100 + i * 3 + k, name: MEMBER_POOL[(i * 3 + k) % MEMBER_POOL.length], leader: k === 0 }));
      if (i === 2) members[0].name = ME_USER, members[1].name = 'Aiko', members[2].name = 'Omar';
      out.push({
        id: i + 1, kind: 'group', name: `Team ${g}`, repo: `grp-${g.toLowerCase()}/tv-fruit`, members,
        mapBase: 86 - i * 3.2, fpBase: 95 - i * 2.6, noise: 6 + r() * 4, failRate: 0.015, greyRate: 0.006, slowRate: 0.05 + r() * 0.1,
        start: i >= 8 ? (i === 8 ? 22 : 28) : 1, commits: [1, ...(r() > 0.4 ? [12 + ((r() * 8) | 0)] : [])], sha: hex(r, 7),
      });
    });
  }
  return out;
}

const FAIL_REASONS: [string, Latency][] = [
  ['Crash: IndexError in predict_batch', 'bad_output'], ['Timeout: image 7 over 5.0 s', '3'], ['Out of memory (4096 MB)', 'bad_output'], ['Bad output: boxes outside image', 'bad_output'],
];

export function cardFor(e: Entrant, n: number, seed: number, boost = 0): Card {
  const r = mulberry32(hashStr(`${e.id}:${n}:${seed}`));
  const mAP = clamp(e.mapBase + (n - 20) * 0.12 + (r() - 0.5) * 2 * e.noise + boost, 4, 98);
  const fp = clamp(e.fpBase + (r() - 0.5) * 2 * e.noise * 1.1 + boost * 0.4, 6, 100);
  const raw = 0.65 * mAP + 0.35 * fp;
  const after = 100 * Math.pow(Math.max(0, (raw - 45) / 55), 1.1);
  const roll = r();
  const protectedMe = e.name === ME_USER || e.members.some((m) => m.name === ME_USER);
  if (!protectedMe && roll < e.failRate) {
    const [reason, lat] = FAIL_REASONS[(r() * FAIL_REASONS.length) | 0];
    return { raw: 0, after: 0, pillars: null, outcome: 'own_fail', top: false, latency: lat, reason };
  }
  if (!protectedMe && roll < e.failRate + e.greyRate) {
    return { raw: null, after: null, pillars: null, outcome: 'grey', top: false, latency: 'not_measured', reason: 'Not counted: sandbox restarted, rerun skipped' };
  }
  const l = r();
  const latency: Latency = l < e.slowRate * 0.6 ? '1' : l < e.slowRate * 0.9 ? '2' : l < e.slowRate ? '3' : 'pass';
  return { raw: round2(raw), after: round2(after), pillars: { mAP: round1(mAP), FP: round1(fp) }, outcome: 'ok' as Outcome, top: false, latency, reason: null };
}
export const round1 = (v: number) => Math.round(v * 10) / 10;
export const round2 = (v: number) => Math.round(v * 100) / 100;

/* ---------- eval detail ---------- */
const CLASS_NAMES = scenes.classes as string[];
const jit = (r: () => number, v: number, s: number) => v + (r() - 0.5) * 2 * s;
export function iou(a: Box, b: Box): number {
  const x1 = Math.max(a[0], b[0]), y1 = Math.max(a[1], b[1]), x2 = Math.min(a[2], b[2]), y2 = Math.min(a[3], b[3]);
  const inter = Math.max(0, x2 - x1) * Math.max(0, y2 - y1);
  return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter || 1);
}

export function makeDetail(e: Entrant, n: number, seed: number, card: Card, at: string, rankInEval: number | null): EvalDetail {
  const r = mulberry32(hashStr(`detail:${e.id}:${n}:${seed}`));
  const quality = clamp((card.pillars?.mAP ?? 30) / 100 + 0.08, 0.1, 0.98);
  const images: GalleryImage[] = [];
  const perClass: Record<string, { tp: number; fp: number; fn: number }> = Object.fromEntries(CLASS_NAMES.map((c) => [c, { tp: 0, fp: 0, fn: 0 }]));
  (scenes.scenes as { file: string; boxes: number[][] }[]).forEach((sc, idx) => {
    const gt = sc.boxes.map((b) => ({ box: [b[0], b[1], b[2], b[3]] as Box, cls: CLASS_NAMES[b[4]] }));
    const tp: GalleryImage['tp'] = [], fp: GalleryImage['fp'] = [], fn: GalleryImage['fn'] = [];
    for (const g of gt) {
      if (card.outcome === 'ok' && r() < quality) {
        const [x1, y1, x2, y2] = g.box, w = x2 - x1, h = y2 - y1, s = 0.05 + (1 - quality) * 0.1;
        tp.push({ box: [jit(r, x1, w * s), jit(r, y1, h * s), jit(r, x2, w * s), jit(r, y2, h * s)].map(Math.round) as Box, cls: g.cls, conf: round2(0.5 + quality * 0.45 * r() + 0.05) });
        perClass[g.cls].tp++;
      } else { fn.push(g); perClass[g.cls].fn++; }
    }
    const nfp = card.outcome === 'ok' ? (r() < (1 - quality) * 1.1 ? 1 + ((r() * 2) | 0) : 0) : 0;
    for (let k = 0; k < nfp; k++) {
      const w = 50 + r() * 80, h = 50 + r() * 70, x = r() * (scenes.w - w), y = r() * (scenes.h - h);
      const cls = CLASS_NAMES[(r() * 3) | 0];
      fp.push({ box: [x, y, x + w, y + h].map(Math.round) as Box, cls, conf: round2(0.3 + r() * 0.35) });
      perClass[cls].fp++;
    }
    const total = tp.length + fp.length + fn.length || 1;
    images.push({ id: `img-${String(idx).padStart(2, '0')}`, url: `/static/app/mock/${sc.file}`, w: scenes.w, h: scenes.h, score: round1((tp.length / total) * 100), gt, tp, fp, fn });
  });
  const classes = CLASS_NAMES.map((name) => {
    const c = perClass[name]; const d = c.tp + c.fp + c.fn || 1;
    return { name, ap: round1(clamp((c.tp / d) * 100 + (r() - 0.5) * 4, 0, 100)), ...c };
  });
  const p50 = Math.round(70 + (1 - quality) * 40 + r() * 40), p95 = Math.round(p50 * (1.4 + r() * 0.4));
  const log: string[] = [];
  const t0 = new Date(at).getTime();
  const ts = (s: number) => new Date(t0 + s * 1000).toISOString().slice(11, 19);
  log.push(`${ts(0)} job eval#${n} start  entrant=${e.repo} commit=${e.sha}`);
  log.push(`${ts(1)} sandbox cpuset=2,3 mem=4096MB pids=512`);
  if (card.outcome === 'own_fail') {
    log.push(`${ts(5)} init ok 812 ms`, `${ts(9)} image 6/12 ...`, `${ts(10)} ERROR ${card.reason}`, `${ts(10)} Traceback (most recent call last):`, `${ts(10)}   File "miner.py", line 41, in predict_batch`, `${ts(10)}     scores = out[0][:, 4:]`, `${ts(10)} IndexError: index 4 is out of bounds for axis 1 with size 4`, `${ts(11)} outcome own_fail`);
  } else {
    log.push(`${ts(5)} init ok 812 ms  echo 0.6 ms`, `${ts(6)} warm-up 3 images (not timed)`);
    for (let i = 4; i <= 12; i += 4) log.push(`${ts(6 + i)} image ${i}/12  ${Math.round(p50 + r() * 30)} ms`);
    log.push(`${ts(21)} latency p50=${p50} ms p95=${p95} ms  limit=250 ms`, `${ts(22)} score mAP=${card.pillars?.mAP ?? '-'} FP=${card.pillars?.FP ?? '-'} raw=${card.raw} after=${card.after}`, `${ts(22)} outcome ${card.outcome}`);
  }
  return {
    number: n, at, outcome: card.outcome, reason: card.reason, raw: card.raw, after: card.after, pillars: card.pillars ?? {}, rank_in_eval: rankInEval,
    kind: 'live', entrant: null, last: null, images_shown: true,
    n_images: images.length, sha7: e.sha, classes,
    latency: { p50, p95, max: Math.round(p95 * 1.25), limit: 250, streak: card.latency === '1' ? 1 : card.latency === '2' ? 2 : card.latency === '3' ? 3 : 0, measured: images.length - 3, verdict: card.latency },
    logs: log, images,
  };
}
