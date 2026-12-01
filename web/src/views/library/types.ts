/** File: types.ts
 *  What: Shapes of the answers of /api/library/* used by the library screens and the labeling window.
 *  API data: GET /api/library/folders, GET /api/library/images.
 */
export type LabelStatus = 'not_labeled' | 'needs_review' | 'reviewed';

export interface Folder {
  id: string;                         // all | unsorted | validator | f:<id> | c:<slug> | p:<slug>:<split>
  name: string;
  kind: 'all' | 'unsorted' | 'validator' | 'challenge' | 'pool' | 'folder';
  count: number;
  new?: number;
  slug?: string; split?: 'sample' | 'live' | 'final'; parent?: string; locked?: boolean;
  state?: string; challenge_id?: number; folder_id?: number;
}

export interface LibImage {
  id: number; name: string; status: LabelStatus; image_status: string; n_boxes: number; w: number; h: number;
  thumb_url: string; thumb_m_url: string; sha: string;
  pools: { slug: string; split: string }[]; folders: number[]; warnings: number; head_version: number | null; model_prelabel: boolean;
  // validator photos only
  contribution_id?: number; contributor?: string | null; note?: string; consent?: boolean; created_at?: string; label_errors?: number;
}

export interface Counts { all: number; not_labeled: number; needs_review: number; reviewed: number }

/** What the labeling window tells the library after a save, so the tile changes without a reload. */
export interface LabelPatch { id: number; status: LabelStatus; n_boxes: number }

export interface ChallengeLite { slug: string; title: string; state?: string; id: number }
