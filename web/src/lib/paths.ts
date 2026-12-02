/** File: paths.ts
 *  What: links that must also work before the first challenge exists (a fresh install).
 *  Why:  the admin pages are school-wide (people, classes, Gogs, site, health, audit) but lived only under
 *        /c/<slug>/admin, so with no challenge every Admin link was /c//admin: "Page not found", and the teacher could
 *        not connect Gogs or calibrate on day one. They now also answer at /admin/...
 */
/** An admin page: under the selected challenge when there is one, else the challenge-free address. */
export const adminPath = (slug: string, sub = ''): string => (slug ? `/c/${slug}/admin${sub}` : `/admin${sub}`);
/** A challenge page; with no challenge yet, `none` (the challenge list, or the new-challenge wizard for Control). */
export const chPath = (slug: string, sub: string, none = '/challenges'): string => (slug ? `/c/${slug}${sub}` : none);
