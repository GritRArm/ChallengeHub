<!--
  SignUp.svelte
  Shows: sign-up form: name, nickname, year/class, role request, Gogs profile address, username, password, optional
         avatar. The avatar is uploaded right after the account is created. Also used (as an edit form) on the
         "waiting" page after a rejection.
  API data: GET /api/state (classes); POST /api/signup, POST /api/signup/edit, POST /api/me/avatar (raw image body).
-->
<script lang="ts">
  import AuthLayout from './AuthLayout.svelte';
  import SignupForm from './SignupForm.svelte';
  import { t } from '../../lib/i18n.svelte';
  import { link } from '../../lib/router.svelte';
</script>

<AuthLayout title={t('signup.title')} sub={t('signup.sub')} wide>
  <SignupForm mode="new" />
  {#snippet below()}<span>{t('signup.have_account')}</span><a href="/signin" use:link>{t('signup.signin_link')}</a>{/snippet}
</AuthLayout>
