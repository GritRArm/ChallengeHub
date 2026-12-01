# Gogs 0.14.4 — facts observed on the dev instance

Everything below was observed on `gogs/gogs:0.14.4` started by `tests/e2e/gogs_dev.py` (sqlite3, INSTALL_LOCK,
`DISABLE_REGISTRATION`, `LOCAL_NETWORK_ALLOWLIST=127.0.0.1`). Most rows are pinned by a test in
`tests/e2e/test_gogs_flows.py`. `B` = the bot (`challenge-bot`, a normal user), `$T` = a token, base `/api/v1`.
These facts drive `hub/gogs.py`, `hub/fetch.py`, `hub/watch.py`.

## Authentication

| Request | Result |
|---|---|
| `POST /users/{u}/tokens` with HTTP basic auth (user + password), body `{"name":"x"}` | 201 `{"name","sha1"}`; `sha1` is the token (40 hex) |
| `GET /user` with `Authorization: token $T` | 200 `{id, username, login, full_name, email, avatar_url}` |
| `GET /user` with basic auth (user:password) | **401** (basic auth only works for the token endpoint) |
| `GET /user?token=$T` and `?access_token=$T` | **401** (query tokens are ignored: the call is anonymous) |
| `GET /user` with `Authorization: Bearer $T` | **401** |
| `GET /repos/{o}/{private}?token=$T` | 404 (anonymous); the same with the header: 200 |
| bad token, `GET /user` / `/user/repos` / `/repos/{o}/{r}/branches` | **401** |
| bad token, `GET /users/{u}`, public `GET /repos/{o}/{r}` | **200** (treated as anonymous, no error) |
| bad token, `GET /repos/{o}/{private}` | **404** (indistinguishable from "no access") |
| `GET /users/{u}/tokens` with basic auth | 200, lists **full** token strings (so tokens are secrets at rest) |
| User "admin" | reserved name; the dev admin is `gogsadmin` |
| Dev admin creation | `docker exec -u git <c> /app/gogs/gogs admin create-user --name … --password … --email … --admin --config /data/gogs/conf/app.ini` |

Consequence: a rejected token (G-25/O-31) is **only** detectable with a login-only endpoint. `GogsClient.whoami()`
(`GET /user`) is the probe; the watch runs it first in every poll. A 404 on a private repo can also mean
"token revoked" — callers that must tell the difference call `whoami()` too.

## Users, organizations

| Request | Result |
|---|---|
| `GET /users/{name}` | 200 for users **and** organizations; name case-insensitive, canonical `username` returned (`/users/Alice` → `alice`) |
| `GET /users/{org}` | `email` is `""`; for a user the bot (authenticated) sees the email, an anonymous caller sees `""` |
| `GET /orgs/{name}` | 200 `{id, username, full_name, avatar_url, description, website, location}` for orgs **and also for a plain user** (`/orgs/alice` → 200 with alice's id) |
| `GET /orgs/{name}/teams` | org: non-empty list (always has team `Owners`); user: `[]`; unknown: 404; callable by a non-member |
| JSON has no `type` field anywhere | **kind is derived**: `is_org(name)` = teams list non-empty |
| `GET /users/{u}/orgs` (bot, or anonymous) | `[]` while the membership is private (the default, also for the org creator); lists the org after the user clicks "public" (`POST /org/{org}/members/action/public?uid=…` web form) |
| `GET /user/orgs` (own token) | lists all own memberships, public or not |
| `GET /orgs/{org}/members`, `DELETE /orgs/{org}` | **no such API in 0.14.4** (404 HTML). Org members cannot be listed; org deletion is a web form only |
| `POST /user/orgs {"username"}` / `POST /admin/users/{u}/orgs` | 201 `{id, username, …}` |
| Unknown / weird names (`a%2Fb`, `..`, unicode) | 404 |
| Account deleted (`DELETE /admin/users/{u}`) and recreated | new numeric id (8 → 9 in the probe); deleting a user who still owns repos: 422 |
| Account rename | web form `POST /user/settings` only; the **uid stays**; old name → 404 |
| `GET /orgs/{n}` after the org was deleted | 404; recreating the name gives a **new id** |

## `DISABLE_REGULAR_ORG_CREATION = true` (section `[admin]` of app.ini; in `[user]` it is "invalid")

* Web form `POST /org/create` → **404** (the route disappears).
* **`POST /api/v1/user/orgs` with a normal user token still creates the org (201)**, and so does the admin API.
  The setting only hides the UI. A student with a personal token can still create an org; the hub must not
  treat "org creation disabled" as something the API enforces (GR-21 stays an IT/UI matter).

## Repositories

Created with `POST /user/repos` or `POST /org/{org}/repos` `{"name","private","auto_init","readme":"Default"}`.
`auto_init` without `"readme"` is a **500** ("unknown readme template").

| Fact | Observed |
|---|---|
| Default branch of a new repo | `master` (also for empty repos: `default_branch: "master"` on `GET /repos/{o}/{r}`) |
| The **create** response | unreliable: `empty:false`, `default_branch:""`, `size:0`, zero dates. Always re-`GET` the repo |
| `GET /repos/{o}/{r}` fields | `id, owner{id,username,login,full_name,email,avatar_url}, name, full_name, private, fork, parent (object or null), empty, mirror, size, html_url, clone_url, default_branch, permissions{admin,push,pull}, created_at, updated_at, …` |
| `owner` of an org repo | same shape as a user (`owner.id` = org id, `email:""`); no type field |
| `empty` | `true` until the first push |
| `size` | disk size of the bare repo in bytes (0 when empty, 12288+ afterwards); not the content size |
| `permissions` for the bot as a read collaborator | `{admin:false, push:false, pull:true}` |
| Fork (web form `POST /repo/fork/{repo_id}` with `user_id`, `repo_name`) | `fork:true`, `parent` = full parent repo object (`parent.id`, `parent.full_name`); **no fork API** (404) |
| Mirror (`POST /repos/migrate {"mirror":true,…}`) | `mirror:true`. A loopback `clone_addr` needs `[security] LOCAL_NETWORK_ALLOWLIST`, otherwise 422 "local network address … blocked" |
| Private repo, caller is not a collaborator (token) | **404** (same as anonymous and as a missing repo) → G-10 text must cover all three |
| Private repo, bot added with `PUT /repos/{o}/{r}/collaborators/{B}` `{"permission":"read"}` | 204; then 200 with `pull:true` |
| The same for **org repos** | **works** (204; 200 afterwards) for the org owner token and for the admin token; removal `DELETE …/collaborators/{B}` → 404 again |
| Read **team** for the bot (web: `/org/{o}/teams/new` perm `read`, `/teams/{t}/action/add` form `uid`, `/teams/{t}/action/repo/add?action=add` form `repo_name`) | works: repo 200 for the bot, and `GET /user/repos` (bot) lists it |
| `GET /repos/{o}/{r}/collaborators/{u}` | 204 yes / 404 no / **422 unknown user**; needs admin on the repo: **the bot itself gets 403** (even for itself) → "do I have access" is `GET /repos/{o}/{r}` (200 / 404) |
| Repo names | case-insensitive (`/repos/ALICE/R1` → 200) |
| Repo rename (web `POST /{o}/{r}/settings` `action=update`, new `repo_name`) | **id stays**; old name 404 (G-13) |
| Repo transfer (web `action=transfer`, `new_owner_name`; works to a user or an org) | **id stays, `owner.id` changes**; old path 404 (G-15) |
| Repo deleted (`DELETE /repos/{o}/{r}`, 204) and recreated with the same name | **new repo id** (G-16) |
| Visibility flip | web settings form (`private=on`); `PATCH /repos` does not exist in 0.14 (400). Flipped to private ⇒ bot sees 404 until added as collaborator |
| Default-branch change | web `POST /{o}/{r}/settings/branches/default_branch` form `branch` |

## Branches, raw files

| Request | Result |
|---|---|
| `GET /repos/{o}/{r}/branches` | 200 list sorted by name: `[{"name","commit":{"id":<head SHA>,"message","url":"Not implemented","author":{…},"committer":{…},"timestamp"}}]` — `commit.id` is the head SHA |
| same on an **empty repo** | **500** `{"message":"Something went wrong…"}` — check `empty` first (`GogsClient.heads()` does) |
| `GET …/branches/{name}` (also `feature/x` and `feature%2Fx`) | 200 one branch; missing branch 404 |
| `GET …/raw/{ref}/{path}` | raw bytes; `ref` = branch (case-sensitive: `DEV` → 404) **or any commit SHA** (even a SHA no longer reachable after a force-push: still 200); `Content-Length` is sent; `Content-Type` text/plain or octet-stream |
| `…/raw/master/.verify` | 200 `CHUB-…\n` when present; 404 (empty body) when absent; **404 HTML page** for an unknown ref |
| `…/raw/master/<directory>` | **500** |
| `GET …/contents` and `…/contents/{dir}?ref=` | list `[{"type":"file"|"dir","name","path","size","sha"}]`; used for `.verify` near-miss hints |
| `GET …/git/trees/{ref}` | works but **`recursive` is ignored and blobs show `mode` 120000** → never use it for symlink detection (the real tree comes from the fetched pack) |

## git over HTTP (smart protocol)

* `GET /{o}/{r}.git/info/refs?service=git-upload-pack` with basic auth `bot:$T` (token as the **password**): 200,
  `application/x-git-upload-pack-advertisement`. Anonymous or wrong password on a private repo: 401.
* **dulwich 1.2.22** `get_transport_and_path(url, username=bot, password=$T, pool_manager=…)`: `get_refs`, `fetch`
  and `fetch_pack` work. Refs advertised: `HEAD` and every `refs/heads/*` (branches with `/` included).
* **Shallow** `depth=1` works for a branch tip, for a tip of a non-default branch, and for an **older SHA that is still
  reachable** (the server allows reachable SHAs in `want`).
* After a **force-push**, a `want` for a SHA that is no longer reachable fails: `ERR upload-pack: not our ref <sha>`
  (dulwich: `GitProtocolError`, or `HangupException` for a full fetch). The raw API still serves such a SHA.
  → "fetch SHA fails" = `sha_unreachable`; "gone" (C-37) is decided from reachability, not from the raw API.
* Pushing a non-fast-forward without force is refused by Gogs (normal git behaviour).

## Things the plan assumed and the facts changed

1. `GET /orgs/{n}` cannot tell user from org (200 for both) → kind detection by `/orgs/{n}/teams` (G-04, GR-16).
2. A rejected token does not fail every call (public reads silently become anonymous, private repos become 404)
   → G-25/O-31 detection needs the `GET /user` probe at the start of each poll/commit job.
3. `branches` on an empty repo is a 500 → look at `empty` first (G-17).
4. The bot cannot call the collaborator-check endpoint (403) → G-23 "bot removed" is simply a 404 on the repo.
5. `DISABLE_REGULAR_ORG_CREATION` only hides the web form; the API stays open (GR-21 wording).
6. Visibility / rename / transfer / default branch cannot be changed by API in 0.14 — irrelevant for the hub (read
   only), but the dev harness uses the web forms.
7. Org member listing does not exist → GR-20 is limited to `GET /users/{u}/orgs` (public memberships only).
