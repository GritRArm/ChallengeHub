/** File: version.ts
 *  What: O-45 — every hub answer carries `x-chub-version`. When it differs from the version this page was built
 *        with (the teacher upgraded the hub while the tab was open), reload once so the new screens load.
 *        Reloads at most once per new version (sessionStorage), so a half-upgraded server cannot loop.
 *  API data: the x-chub-version response header.
 */
declare const __CHUB_VERSION__: string;
export const BUILD_VERSION: string = typeof __CHUB_VERSION__ === 'string' ? __CHUB_VERSION__ : '';
let reloading = false;

export function checkVersion(res: Response): void {
  const v = res.headers.get('x-chub-version');
  if (!v || !BUILD_VERSION || v === BUILD_VERSION || reloading) return;
  try {
    if (sessionStorage.getItem('chub.reloaded_for') === v) return;
    sessionStorage.setItem('chub.reloaded_for', v);
  } catch { /* private mode: still reload once for this page */ }
  reloading = true;
  location.reload();
}
