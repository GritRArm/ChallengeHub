/** File: routes.teacher.ts
 *  What: Routes of the teacher, data and validator screens. The router merges this array (lib/extRoutes.ts).
 *        Every screen is lazy: the loader first fetches the screen texts, the extra icons and the shared styles.
 *  API data: None.
 */
import type { ExtRoute } from './lib/extRoutes';

const ready = async () => {
  const [{ loadTeacherTexts }] = await Promise.all([
    import('./lib/teacherTexts.svelte'),
    import('./lib/components/teacher/icons'),
    import('./lib/components/teacher/teacher.css'),
  ]);
  await loadTeacherTexts();
};
const lazy = (load: () => Promise<{ default: any }>) => async () => { await ready(); return load(); };
const T: ExtRoute['roles'] = ['teacher'];
const STAFF: ExtRoute['roles'] = ['teacher', 'validator'];

const routes: ExtRoute[] = [
  // Data (ground truth): everything now lives in the image library (/images). Old addresses are redirected there.
  { path: '/c/:slug/data', component: lazy(() => import('./views/library/Redirect.svelte')), roles: T, nav: 'data' },
  { path: '/c/:slug/data/upload', component: lazy(() => import('./views/library/Redirect.svelte')), roles: T, nav: 'data' },
  { path: '/c/:slug/data/import', component: lazy(() => import('./views/library/Redirect.svelte')), roles: T, nav: 'data' },
  { path: '/c/:slug/data/label/:id', component: lazy(() => import('./views/library/Redirect.svelte')), roles: T, nav: 'data' },
  { path: '/c/:slug/data/pools', component: lazy(() => import('./views/library/Redirect.svelte')), roles: T, nav: 'data' },
  { path: '/c/:slug/data/inbox', component: lazy(() => import('./views/library/Redirect.svelte')), roles: T, nav: 'data' },
  { path: '/c/:slug/data/export', component: lazy(() => import('./views/data/Export.svelte')), roles: T, nav: 'data' },
  // Groups
  { path: '/c/:slug/groups', component: lazy(() => import('./views/teacher/Groups.svelte')), roles: T, nav: 'groups' },
  // Admin
  { path: '/c/:slug/admin', component: lazy(() => import('./views/teacher/Users.svelte')), roles: T, nav: 'admin' },
  { path: '/c/:slug/admin/classes', component: lazy(() => import('./views/teacher/Classes.svelte')), roles: T, nav: 'admin' },
  { path: '/c/:slug/admin/gogs', component: lazy(() => import('./views/teacher/Gogs.svelte')), roles: T, nav: 'admin' },
  { path: '/c/:slug/admin/site', component: lazy(() => import('./views/teacher/Site.svelte')), roles: T, nav: 'admin' },
  { path: '/c/:slug/admin/audit', component: lazy(() => import('./views/teacher/Audit.svelte')), roles: T, nav: 'admin' },
  { path: '/c/:slug/admin/health', component: lazy(() => import('./views/teacher/Health.svelte')), roles: T, nav: 'admin' },
  { path: '/c/:slug/admin/entrants', component: lazy(() => import('./views/teacher/Entrants.svelte')), roles: T, nav: 'admin' },
  // The school-wide admin pages also work before the first challenge exists (fresh install: connect Gogs, calibrate, classes)
  { path: '/admin', component: lazy(() => import('./views/teacher/Users.svelte')), roles: T, nav: 'admin' },
  { path: '/admin/classes', component: lazy(() => import('./views/teacher/Classes.svelte')), roles: T, nav: 'admin' },
  { path: '/admin/gogs', component: lazy(() => import('./views/teacher/Gogs.svelte')), roles: T, nav: 'admin' },
  { path: '/admin/site', component: lazy(() => import('./views/teacher/Site.svelte')), roles: T, nav: 'admin' },
  { path: '/admin/audit', component: lazy(() => import('./views/teacher/Audit.svelte')), roles: T, nav: 'admin' },
  { path: '/admin/health', component: lazy(() => import('./views/teacher/Health.svelte')), roles: T, nav: 'admin' },
  // Validator tools (teacher sees them too)
  { path: '/c/:slug/validate', component: lazy(() => import('./views/validator/Code.svelte')), roles: STAFF, nav: 'data' },
  { path: '/c/:slug/validate/flags', component: lazy(() => import('./views/validator/Flags.svelte')), roles: STAFF, nav: 'data' },
  { path: '/c/:slug/validate/notes', component: lazy(() => import('./views/validator/Notes.svelte')), roles: STAFF, nav: 'data' },
  { path: '/c/:slug/validate/rerun', component: lazy(() => import('./views/validator/Rerun.svelte')), roles: STAFF, nav: 'data' },
  { path: '/c/:slug/validate/ties', component: lazy(() => import('./views/validator/Ties.svelte')), roles: T, nav: 'data' },
  { path: '/c/:slug/validate/contribute', component: lazy(() => import('./views/validator/Contribute.svelte')), roles: ['validator'], nav: 'data' },
];

export default routes;
