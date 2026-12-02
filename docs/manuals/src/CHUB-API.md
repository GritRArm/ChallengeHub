---
id: CHUB-API
title: API Reference
subtitle: Every web route of Challenge Hub, with requests, answers and real examples
version: 1.0
date: 2026-12-02
status: Issued for review
audience: Developers and script writers who call the hub's web API; school IT who check what the hub exposes
history:
  - 1.0 | 2026-12-02 | Challenge Hub project | First issue
---

# About this reference {#sec:api-intro}

This document describes every web route of the Challenge Hub: the 184 routes in `hub/api/*.py` and the four routes in `hub/app.py`. For each route it gives the method and path, who may call it, the request fields with their types, limits and defaults, the response fields, every error with its HTTP status, a `curl` command, and a real answer. It is for developers who change the hub, for people who write scripts against it (for example a classroom tool that reads the board), and for school IT who want to know exactly what the hub exposes.

Read @sec:api-conventions first. It explains the things that are the same for every route: the session cookie, the `X-CHUB` header, the "404 instead of 403" rule, the error format, the limits and the poll protocol. @sec:api-objects describes the objects that many routes return (user, challenge, entrant, group, commit, message and others). The route chapters follow, one per area, in the order a class meets them. The last chapter is an index of all routes.

## How the examples were made {#sec:api-examples}

Every example in this document is a real call. The author started a copy of the demo hub (the data folder of the demo, copied while it ran) on port 8094 and sent each request with `curl`-equivalent HTTP calls from a script, signed in as a teacher, a validator or a student. The answers were pasted without changes except for the following:

- Long lists are cut after the first item, and a line that holds only `…` stands for "more items of the same kind". Long texts end with `…`. Every field name stays.
- Secrets are replaced by examples: passwords look like `Example-Pass-2468`, session cookies like `0123…cdef`, and the TV secret and the bot token are made-up values.
- A few routes answer differently in the demo because the demo has a simulated Gogs server and a simulated sandbox: the Gogs link answers carry `"demo": true`, and files in demo commits are tiny stand-ins. Where this matters the text says so.
- The demo reports the version `0.1.0-dev` in `GET /api/health`, `GET /api/state` and the `X-CHUB-Version` header; that is the value of `hub.VERSION` in the source of this release.

In the commands, `$HUB` stands for the hub's address, for example `http://192.168.45.10:8090` (the port is `[server] port` in `config.toml`, normally 8090). The cookie files `teacher.txt`, `validator.txt` and `student.txt` are the jars that `curl -c` wrote when the person signed in; see @sec:api-session. A command that uploads a file reads it with `--data-binary @<file>`; the file names in the examples (`avatar.png`, `model.zip`) are just names.

> **Note:** The examples show one answer each. Real answers change with the data: ids, times, scores and counts will differ on your hub. Rely on the field names and types, not on the values.

## Who this document is for {#sec:api-readers}

| Reader | What to take from it |
|---|---|
| Script writer | Sign in once, keep the cookie, send `X-CHUB: 1` with every write, read `GET /api/poll` for changes, and follow the error codes. |
| Developer | The route tables are the contract; each route names the rule IDs of `docs/edge-cases.md` that it implements. Add a route as described in the Developer Guide (CHUB-DEV). |
| School IT | @sec:api-conventions lists every limit and every security header; the index shows which routes need no sign-in. |

Related documents: the Software Design Document (CHUB-SDD) describes the code behind the routes, the Security Document (CHUB-SEC) the protections, and the Software Requirements Specification (CHUB-SRS) the rules.

# Conventions {#sec:api-conventions}

This chapter describes what is the same for every route. A route section only says what is special about it.

## Base address, formats and headers {#sec:api-base}

The hub answers on the port of `config.toml` (`[server] port`, default 8090), over plain HTTP, or over HTTPS when a certificate is configured. The page and the API share the same address; every API path starts with `/api/`.

- **Bodies.** A request body is one JSON object in UTF-8 with `Content-Type: application/json`. A few routes take raw bytes instead (a picture, a zip file, label text); see @sec:api-raw. Answers are JSON (`application/json`), except for files (pictures, zip, CSV, text) which carry their own content type.
- **Compression.** A JSON answer of 800 bytes or more is sent gzip-compressed when the client says `Accept-Encoding: gzip`. Avatars, chat photos and backup files are never compressed (they gain nothing).
- **Times.** Every time is UTC in ISO 8601 with microseconds and a `Z`, for example `2026-12-02T06:00:39.585676Z`. Times you send may carry any zone offset (`2026-12-20T16:00:00+01:00`); the hub stores them as UTC. The site's time zone (`timezone` in `GET /api/state`) matters only for display, for the "local day" of the daily commit limit, and for the eval hours. To compare times with the hub, use `server_now` from `GET /api/state`, not your own clock.
- **Ids.** Users, challenges, entrants, groups, commits, messages and so on have integer ids. Challenges are addressed by their short name, the `slug`. A library folder id is a text such as `f:3` or `p:fruit-2026:live`.
- **Security headers.** Every answer carries `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: same-origin`, `Permissions-Policy: camera=(), microphone=(), geolocation=()`, a strict `Content-Security-Policy`, and `X-CHUB-Version` (the hub version). API answers also carry `Cache-Control: no-store` unless the route sets another value.
- **Host check (S-12).** The `Host` header must be an IP address, `localhost`, or a name in the site setting `allowed_hosts`. Anything else gets `421` with a plain-text body: this stops a hostile web page from reaching the hub through a DNS trick.

**Example:**

```bash
curl -s -H 'Host: evil.example.com' "$HUB/api/health"
```

```
HTTP 421
content-type: text/plain; charset=utf-8
Unknown host name. Open the hub by its IP address.
```


## Sign-in and the session cookie {#sec:api-session}

A client signs in with `POST /api/login` and then sends the cookie `chub_session` with every request. The cookie is `HttpOnly`, `SameSite=Lax`, `Path=/`, and `Secure` when the page is served over HTTPS. It holds a random 32-byte token; the hub stores only its SHA-256 hash. With `curl`, `-c <file>` saves the cookie and `-b <file>` sends it.

**Example:**

```bash
curl -s -X POST \
  -c teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"username":"msrivera","password":"Example-Pass-2468"}' \
  "$HUB/api/login"
```

```
HTTP 200
set-cookie: chub_session=0123…cdef; HttpOnly; Path=/; SameSite=lax
{
  "user": {
    "id": 1, "nickname": "MsRivera", "role": "teacher", "avatar": null,
    "name": "Ms Rivera", "cohort": null, "class_id": null, "gogs_user": "msrivera",
    "gogs_state": "verified", "username": "msrivera", "status": "active",
    "requested_role": "teacher", "must_change": false,
    "created_at": "2026-12-01T08:14:16.916067Z",
    "last_seen": "2026-12-02T06:49:47.172987Z", "reject_reason": "", "reapply_count": 0,
    "prefs": {}, "gogs_url_given": "", "approved_at": "2026-12-01T08:14:16.916067Z"
  },
  "limited": false
}
```


| Session | How it is made | Lifetime |
|---|---|---|
| Normal | `POST /api/login` of an active person; also `POST /api/setup` | Ends 2 hours after the last request (every request renews it); the cookie has no `Max-Age`, so the browser drops it when it closes. |
| Remember me | `POST /api/login` with `"remember": true` | 14 days from sign-in (a `Max-Age` cookie); not renewed. |
| Limited | `POST /api/login` or `POST /api/signup` of a person who is waiting (`pending`) or was rejected | 7 days. It can use only `/api/me…`, `/api/signup/edit`, `/api/logout`, `/api/state` and the Gogs link routes (P-18). |

Rules for sessions (P-22, P-23, S-04):

- The hub reads the user row on every request, so a change of role or status applies at once. Disabling or removing a person deletes all their sessions.
- A limited session of a person the teacher approves turns into a normal session at its next request (2 hours idle time).
- After a password reset the person has `must_change` set. Until `POST /api/me/password` succeeds, every route answers `403 must_change_password`, except `GET /api/me`, `GET /api/state`, `POST /api/me/password` and `POST /api/logout`.
- `POST /api/logout` deletes this session; `POST /api/me/logout-others` deletes the others; a password change deletes the others as well.

## The `X-CHUB` header on every write {#sec:api-csrf}

Every request that is not `GET`, `HEAD` or `OPTIONS` must carry the header `X-CHUB: 1`; otherwise the hub answers `403` with `{"error": "csrf"}` before it looks at anything else (S-03). A web page of another site cannot add this header to a form or an image request, and a cross-origin request that adds it needs permission that the hub never gives. There is no token to fetch: the value is always `1`.

**Example (a write without the header):**

```bash
curl -s -X POST -b student.txt "$HUB/api/logout"
```

```
HTTP 403
{"error": "csrf"}
```


## Who may call a route, and the 404 rule {#sec:api-roles}

Every route section has a line "Who may call it". The kinds are:

| Kind | Meaning |
|---|---|
| Anyone | No sign-in needed (the `X-CHUB` header is still needed for writes). |
| Any signed-in person | Includes a person with a limited session (waiting or rejected). |
| Any active user | An active student, validator or teacher. |
| Student, validator, teacher | The one role. |
| Teacher or validator | "Staff". |

The checks run in this order, and the first one that fails answers:

1. `421` unknown host name.
2. `403 csrf`: a write without `X-CHUB: 1`.
3. `401 signed_out`: no valid session (when the route needs one).
4. `403 waiting_for_approval`: the person is not active (or the session is limited) and the route is not one that a limited session may call.
5. `403 must_change_password`: a password change is due.
6. The role check. **A person with the wrong role gets `404 not_found` on a read (`GET`) and `403 forbidden` on a write.** A read must look the same as a missing thing, so that nobody can find out what exists (S-05).
7. `507 disk_full` for any write while less than 1 GB is free (sign-in and sign-out still work).
8. The route's own checks (fields, limits, rules).

The same 404 rule covers things a person may not see: a draft challenge for a non-teacher, a chat channel one cannot read, another entrant's commit, a group the person is not in, an eval of someone else when others' evals are hidden, the final pool before it is revealed. In all these cases the answer is `404 not_found`, never `403` (S-05, GR-30, D-47).

**Example (a student reads a teacher route: 404):**

```bash
curl -s -b student.txt "$HUB/api/users"
```

```
HTTP 404
{"error": "not_found"}
```

**Example (a student writes to a teacher route: 403):**

```bash
curl -s -X POST \
  -b student.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"cohort":2026,"name":"9-Z"}' \
  "$HUB/api/classes"
```

```
HTTP 403
{"error": "forbidden"}
```

**Example (no session: 401):**

```bash
curl -s "$HUB/api/me"
```

```
HTTP 401
{"error": "signed_out"}
```


## Errors {#sec:api-errors}

An error answer is a JSON object with the code in `error` and, for some errors, extra fields that give the details:

```
{"error": "setting_range", "key": "n_images", "lo": 1, "hi": 2000}
```

The code is a key of the texts: the page shows `errors.<code>` from `static/texts/en.json` (or `en.teacher.json`), filling `{key}`, `{lo}`, `{hi}` and the like from the extra fields. The hub never sends a raw exception text. @tbl:error-codes lists every code with its HTTP status and its text.

| HTTP status | Meaning in this API |
|---|---|
| `200`, `201`, `202` | Done; created; accepted for background work (read the result from the commit or the job). |
| `304` | Not modified (static files and pictures, with `If-None-Match`). |
| `400` | The request is wrong: a missing or unknown field, a value that fails its rule, bad JSON. |
| `401` | `signed_out`: sign in again. |
| `403` | Not allowed: `csrf`, `forbidden`, `waiting_for_approval`, `must_change_password`, `password_wrong`, and rule refusals such as `join_closed`. |
| `404` | `not_found`: missing, or not for you to see (@sec:api-roles). |
| `405` | A non-GET request to a page path (not under `/api/`); the `Allow` header says `GET, HEAD`. |
| `409` | The request is fine but the state does not allow it, or somebody else changed it first (`changed_reload`, `stale_base`, `bad_transition`, `pool_guard`). |
| `413` | `too_large`: the body is larger than the limit of the route. |
| `415` | `use_import`: a zip sent to the single-image upload. |
| `421` | Unknown host name (plain text). |
| `422` | The upload could not be decoded or is unsafe (`image_*`, `zip_*`, `bad_boxes`). |
| `429` | Too many tries or a limit was reached (@sec:api-limits). |
| `500` | `server_error`: a bug or an unexpected state; the details are in the hub log, never in the answer. |
| `503` | A dependency is down: `gogs_unreachable`, `gogs_not_configured`, `gogs_token_rejected`, `gogs_forbidden`, or `db_busy` (the database stayed locked for the busy time-out; `Retry-After: 5`). |
| `507` | `disk_low` (less than 5 GB free: no uploads, no new evals) or `disk_full` (less than 1 GB: every write is refused) (O-35). |

When an answer has `retry_after`, the same number is sent as a `Retry-After` header (in seconds): chat `flood`, `slow_mode` and `search_rate`, and `db_busy`.

**Example (a required field is missing):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{}' \
  "$HUB/api/challenges"
```

```
HTTP 400
{
  "error": "missing_fields",
  "fields": ["slug", "title"]
}
```

**Example (a key that is not allowed):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"slug":"check-fields","title":"Check","colour":"red"}' \
  "$HUB/api/challenges"
```

```
HTTP 400
{
  "error": "unknown_fields",
  "fields": ["colour"]
}
```


**Example (the sixth wrong sign-in in a row; the first five answered 401):**

```bash
curl -s -X POST \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"username":"nobody-here","password":"wrong-password-1"}' \
  "$HUB/api/login"
```

```
HTTP 429
{"error": "too_many_tries"}
```

**Example (a student sends messages too fast: `Retry-After` is sent):**

```bash
curl -s -X POST \
  -b student.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"body":"flood example 5"}' \
  "$HUB/api/channels/2/messages"
```

```
HTTP 429
retry-after: 10
{"error": "flood", "retry_after": 10}
```


> **Note:** Several codes come back from more than one route with the same meaning, so the route sections list them briefly. The status of a code can differ between routes (for example `bad_boxes` is `400` from the box cleaner and `422` from the review); @tbl:error-codes shows all statuses the code uses.

@tbl:error-codes lists every error code: the `errors.*` texts of `static/texts/en.json` and `en.teacher.json` (301 codes), then the codes that the hub sends but that have no text of their own. A dash in the status column means that the hub never sends the code with an HTTP status: it is a text of the page (such as `network`) or a reason code stored with a commit or an eval (such as `after_end`). Codes that end with `_*` in a route section stand for a family: `fetch_*` (file rules), `load_*` (load test), `verify_*` (the `.verify` check), `gogs_url_*` (address problems), `setting_*`, `group_name_*`, `nickname_*`, `password_*`, `username_*` and `image_*`.

Table: All error codes {#tbl:error-codes widths=24,12,64}

| Code | HTTP status | Text shown |
|---|---|---|
| `account_disabled` | 403 | This account is disabled. Ask the teacher. |
| `adjustment_invalid` | 400 | Adjustment: −100 to +100 points with a note. |
| `after_end` | - | The challenge ended before this commit finished its checks. Your previous model stays active. |
| `already_active` | 409 | This is already your active model. |
| `already_in_group` | 409 | This student is already in a group in this challenge. |
| `already_joined` | 409 | You already joined this challenge. |
| `ask_teacher_to_leave` | 403 | You already committed a model. Ask the teacher to remove you. |
| `attachment_invalid` | 400 | A photo is not available any more. Add it again. |
| `audit_irreversible` | 409 | This change cannot be reverted. |
| `avatar_broken` | 400 | This picture could not be read. Try another file. |
| `avatar_too_large` | 400 | The picture is too large (max 5 MB, 25 megapixels). |
| `avatar_type` | 400 | Use a PNG, JPG, WebP or GIF picture. |
| `backup_passphrase_invalid` | 400 | The backup passphrase must be 8 to 200 characters on one line. |
| `bad_action` | 400 | This action is not possible. |
| `bad_box` | 400 | A box is not valid. |
| `bad_boxes` | 400/422 | Some boxes are not valid. |
| `bad_folder` | 400 | That folder does not exist any more. Reload the page. |
| `bad_mapping` | 400 | The class mapping is not valid. |
| `bad_name` | 400 | Use 1 to 60 letters, digits, spaces or simple signs for a folder name. |
| `bad_op` | 400 | This operation is not possible. |
| `bad_prefs` | 400 | These settings are not valid. |
| `bad_request` | 400 | That request was not valid. |
| `bad_split` | 400 | Choose sample, live or final. |
| `bad_status` | 400 | Unknown label filter. Reload the page. |
| `bad_tags` | 400 | Tags are not valid. |
| `bad_transition` | 409 | This action is not possible right now. |
| `bad_version` | 400 | That label version does not exist. |
| `banned` | - | You are banned from this challenge, so this commit was stopped. |
| `blob_missing` | 500 | The file is missing on the server. |
| `cannot_mute_teacher` | 409 | Teachers cannot be muted. |
| `cannot_open` | 409 | The challenge cannot open yet. Fix the items listed. |
| `challenge_closed` | 409 | This challenge is closed. |
| `challenge_ended` | 409 | The challenge has ended. |
| `challenge_not_joinable` | 409 | You cannot join this challenge now. |
| `challenge_not_open` | 409 | The challenge is not open. |
| `changed_reload` | 409 | Someone else changed this. Reload the page and try again. |
| `channel_frozen` | 403 | This channel is archived. |
| `channel_locked` | 403 | This channel is locked. |
| `class_exists` | 409 | This class already exists. |
| `class_invalid` | 400 | Choose a class from the list. |
| `classes_invalid` | 400 | Classes: 1–100 unique keys (letters, digits, . _ -). |
| `client_msg_id_reused` | 409 | Please send again. |
| `cohort_invalid` | 400 | The year is not valid. |
| `commit_in_progress` | 409 | A commit is already in progress. |
| `confirm_slug` | 400 | Type the challenge short name to confirm. |
| `consent_required` | 400 | Tick the consent box (my photo, no identifiable people). |
| `cooldown` | 429 | Please wait {seconds} seconds. |
| `csrf` | 403 | Session check failed. Reload the page. |
| `daily_limit` | 429 | You used all {limit} commits for today. The count resets at midnight. |
| `db_busy` | 503 | The database is busy. Try again in a few seconds. |
| `disk_full` | 507 | The disk is full (under 1 GB free). The hub is read-only until space is freed. |
| `disk_low` | 507 | The disk is almost full (under 5 GB free). Uploads and evals are stopped until space is freed. |
| `duplicate_message` | 429 | You just sent the same message. |
| `edit_window` | 409 | Messages can be edited for 15 minutes. |
| `empty_upload` | 400 | The upload is empty. |
| `end_before_start` | 400 | The end must be after the start. |
| `end_required` | 400 | Set an end time. |
| `end_too_soon` | 400 | The end time is too soon (it must be after the next eval). |
| `engine_disk_low` | 507 | The sandbox engine's disk is almost full, so evals are paused. Free some space on that disk. |
| `entrant_banned` | 403 | You are banned from this challenge. |
| `entrant_frozen` | 403 | Your group has no members left. |
| `entrant_withdrawn` | 403 | You were removed from this challenge. |
| `eval_running` | 409 | An eval is already running. |
| `eval_skipped` | 409 | No eval was started (no models or too few images). |
| `evidence_required` | 400 | Describe what you saw (evidence). |
| `fetch_bad_name` | 409 | {path}: this file name is not allowed. |
| `fetch_bad_sha` | 409 | That commit was not found. |
| `fetch_banned_ext` | 409 | Remove {path}: this file type is not allowed. Export your model to ONNX. |
| `fetch_empty_file` | 409 | {path} is empty. |
| `fetch_fetch_failed` | 409 | Downloading the commit failed. Try again. |
| `fetch_file_too_large` | 409 | {path} is too large. |
| `fetch_file_type_not_allowed` | 409 | {path}: this file type is not allowed. |
| `fetch_forbidden` | 409 | The bot cannot read this repo. |
| `fetch_gogs_unreachable` | 409 | Gogs did not answer. Try again later. |
| `fetch_history_too_large` | 409 | The repo history is too large to download. Ask the teacher. |
| `fetch_lfs` | 409 | Git LFS isn't supported — push the real file. |
| `fetch_miner_missing` | 409 | miner.py must be at the top of the repo. |
| `fetch_miner_too_complex` | 409 | miner.py is too complex to read. |
| `fetch_miner_too_large` | 409 | miner.py is too large (max 256 KB). |
| `fetch_mirror_repo` | 409 | Mirror repos cannot be used. |
| `fetch_name_clash` | 409 | {path}: two files have the same name (upper/lower case). |
| `fetch_no_onnx` | 409 | Add at least one .onnx model file. |
| `fetch_onnx_external_data` | 409 | Export the ONNX with all weights inside one file (no .onnx.data). |
| `fetch_other_py` | 409 | All code must be in miner.py ({path} is not allowed). |
| `fetch_owner_changed` | 409 | The repo changed owner during the download. |
| `fetch_path_too_long` | 409 | {path}: the path is too long. |
| `fetch_pycache` | 409 | Remove __pycache__ and .pyc files. |
| `fetch_repo_gone` | 409 | The repo was deleted. |
| `fetch_repo_replaced` | 409 | The repo was deleted and created again. Re-link it. |
| `fetch_sha_unreachable` | 409 | That commit is no longer on any branch (force-push?). |
| `fetch_submodule` | 409 | {path} is a submodule. Remove it. |
| `fetch_symlink` | 409 | {path} is a symlink. Push the real file. |
| `fetch_syntax_error` | 409 | miner.py has a syntax error: {detail} |
| `fetch_too_deep` | 409 | Folders are nested too deep (max 4). |
| `fetch_too_many_files` | 409 | Too many files (max 200). |
| `fetch_total_too_large` | 409 | The repo is larger than the limit. |
| `fetch_unauthorized` | 409 | The bot cannot read this repo. |
| `fetch_zip_unsafe` | 409 | This zip is not safe or not readable. |
| `final_locked` | 409 | The final pool is locked (the challenge ended). |
| `final_pending` | 409 | The final eval is still running. |
| `final_server_fault` | 409 | {n} final runs failed on the server. Re-run them, or exclude those entrants, before finalizing. |
| `flood` | 429 | Slow down a little. |
| `folder_exists` | 409 | A folder with that name exists already. |
| `forbidden` | 403 | You do not have access to this. |
| `frozen_after_open` | 409 | This cannot change after the challenge opened. |
| `gogs_forbidden` | - | Gogs refused the hub's bot account. Ask the teacher. |
| `gogs_is_org` | 400 | That is an organization. Enter your own account. |
| `gogs_is_user` | 400 | That is a user account. Enter the group's organization. |
| `gogs_not_configured` | 503 | The teacher has not set up the Gogs connection yet. |
| `gogs_not_verified` | 409 | Link and verify your Gogs account first. |
| `gogs_token_rejected` | - | The hub's Gogs token was rejected. Ask the teacher. |
| `gogs_uid_taken` | 409 | This Gogs account is linked to another hub account. Ask the teacher. |
| `gogs_unreachable` | 503 | Gogs did not answer. Your active model is unchanged; try again later. |
| `gogs_url_bad_name` | 400 | This Gogs name is not valid. |
| `gogs_url_bad_scheme` | 400 | The address must start with http:// or https://. |
| `gogs_url_bad_url` | 400 | This does not look like a Gogs address. |
| `gogs_url_credentials_in_url` | 400 | Never put a password in the address. |
| `gogs_url_empty` | 400 | Enter your Gogs address. |
| `gogs_url_no_owner` | 400 | Add your Gogs user name to the address. |
| `gogs_url_required` | 400 | Enter your Gogs address, for example http://192.168.45.220:3000/yourname. |
| `gogs_url_wrong_host` | 400 | This is not the school Gogs server. |
| `gogs_user_not_found` | 404 | There is no Gogs user "{name}". Check the spelling. |
| `group_mode_join_via_group` | 409 | This is a group challenge. Join a group instead. |
| `group_name_chars` | 400 (409 for `group_name_taken`) | Group name: letters, digits, dot, dash and underscore only. |
| `group_name_invalid` | 400 (409 for `group_name_taken`) | This group name is not valid. |
| `group_name_length` | 400 (409 for `group_name_taken`) | Group name: 2 to 20 characters. |
| `group_name_reserved` | 400 (409 for `group_name_taken`) | This group name is reserved. |
| `group_name_script` | 400 (409 for `group_name_taken`) | This alphabet is not available in the site fonts. |
| `group_name_taken` | 409 | This group name is already used. |
| `group_no_leader` | 409 | The group has no leader. Ask the teacher to pick one. |
| `group_size` | 409 | A group needs {min} to {max} members. |
| `group_size_invalid` | 400 | Group size: minimum cannot be bigger than maximum. |
| `has_commits` | 409 | Students have already committed; it cannot go back to draft. |
| `has_open_entries` | 409 | This person is in a running challenge. Wait until it ends, or withdraw them first. |
| `image_heic_unavailable` | 422 | This phone picture format is not supported here. Use JPG or PNG. |
| `image_incomplete` | 422 | This picture is damaged or incomplete. Try another file. |
| `image_not_editable` | 409 | This image cannot be edited now. |
| `image_timeout` | 422 | This picture took too long to read. Try a smaller one. |
| `image_too_large` | 413/422 | The image is too large (max 100 megapixels / 40 MB). |
| `image_too_small` | 422 | This picture is too small. |
| `image_unsupported` | 422 | Use a JPG, PNG, WebP, GIF or HEIC picture. |
| `image_worker_failed` | 422 | This picture could not be read. Try another file. |
| `import_running` | 409 | This import is already running. |
| `import_zip_missing` | 409 | The uploaded zip is gone. Upload it again. |
| `invite_expired` | 409 | This invitation expired. |
| `join_closed` | 403 | Joining is closed. Ask the teacher. |
| `join_filter` | 403 | This challenge is for other years or classes. |
| `labels_exist` | 409 | Labels already exist for this image. |
| `labels_need_challenge` | 400 | Choose the challenge whose classes to use. |
| `last_teacher` | 409 | At least one active teacher is required. |
| `leader_not_member` | 409 | The leader must be a member of the group. |
| `leader_only` | 403 | Only the group leader can do this. |
| `load_bad_output` | 409 | The output format is wrong (see Check repo). |
| `load_crash` | 409 | The miner crashed on a sample image. |
| `load_exited` | 409 | The miner exited early. |
| `load_import_error` | 409 | Loading failed: an import is not available (only numpy, opencv, onnxruntime, pillow, pydantic). |
| `load_import_module` | 409 | {module} isn't available in the sandbox — use onnxruntime (with numpy, opencv, pillow, pydantic). |
| `load_init_error` | 409 | Miner() raised an error while loading. |
| `load_init_timeout` | 409 | Loading the model took too long. |
| `load_oom` | 409 | The model needs more memory than allowed. |
| `load_protocol` | 409 | The miner wrote to the hub's private channel. |
| `load_server` | 409 | The server could not run the load test (not your fault). Please try again. |
| `load_timeout` | 409 | A sample image took too long. |
| `load_too_slow` | 409 | The sample images ran far over the time limit. |
| `login_wrong` | 401 | User name or password is wrong. |
| `mapping_incomplete` | 409 | Map every class (or choose to drop it). |
| `mapping_required` | 409 | Map the classes first. |
| `member_not_active` | 409 | This student's account is not active. |
| `member_too_large` | 413 | A file in the zip is too large. |
| `message_deleted` | 409 | This message was deleted. |
| `message_empty` | 400 | Write a message first. |
| `message_length` | 400 | The message is too long (max 4000 characters). |
| `min_evals_gt_window` | 400 | Minimum evals cannot be bigger than the window. |
| `miner_not_utf8` | - | miner.py is not plain UTF-8 text ({detail}). Save it as UTF-8 and push again. |
| `mirror_repo` | 409 | Mirror repos cannot be used. |
| `missing_fields` | 400 | Please fill in: {fields}. |
| `must_change_password` | 403 | Choose a new password first. |
| `muted` | 403 | You are muted in this channel. |
| `name_text_bad_chars` | 400 | The name contains hidden or control characters. Type it again. |
| `name_text_invalid` | 400 | The name is not valid. |
| `name_text_length` | 400 | Name: 1 to 60 characters. |
| `network` | - | Cannot reach the hub. Check the network and try again. |
| `nickname_chars` | 400 | Nickname: letters, digits, dot, dash and underscore only (no spaces, @, # or emoji). |
| `nickname_invalid` | 400 | This nickname is not valid. |
| `nickname_length` | 400 | Nickname: 2 to 20 characters. |
| `nickname_once_a_week` | 429 | You can change your nickname once every 7 days. |
| `nickname_reserved` | 400 | This nickname is reserved. Choose another one. |
| `nickname_script` | 400 | This alphabet is not available in the site fonts. Ask the teacher. |
| `nickname_taken` | 400 | This nickname is already used (or looks the same as another one). |
| `no_labels` | 409 | This image has no labels yet. |
| `no_reviewed_label` | 409 | Some images have no reviewed label. |
| `not_allowed` | 403/409 | This is not allowed. |
| `not_draft` | 409 | Images can only be split automatically while the challenge is a draft. |
| `not_enrolled` | - | Join the challenge first. |
| `not_found` | 404 | Not found. |
| `not_group_mode` | 409 | This challenge is not in group mode. |
| `not_group_mode_adjust` | - | Adjustments exist only in group mode. |
| `not_in_group` | 400 | Ask the teacher to place you in a group. |
| `not_pending` | 409 | This is no longer waiting for a decision. |
| `nothing_to_rerun` | 409 | No final result needs a re-run. |
| `only_after_finalize` | 409 | This is possible only after the challenge is finalized. |
| `only_in_final_review` | 409 | This is possible only in final review. |
| `org_not_verified` | 409 | The group's Gogs organization is not verified yet. |
| `org_taken` | 409 | This organization is already used by another group. |
| `password_contains_name` | 400 | The password must not contain your user name or nickname. |
| `password_long` | 400 | The password is too long (at most 200 characters). |
| `password_short` | 400 | The password is too short (at least 8 characters). |
| `password_weak` | 400 | This password is too easy to guess. Choose another one. |
| `password_wrong` | 403 | The password is wrong. |
| `paused_commits_closed` | 409 | The challenge is paused — commits are closed. |
| `photo_too_large` | 413 | This photo is larger than {max_mb} MB. |
| `pin_limit` | 409 | At most 50 pinned messages. |
| `pool_guard` | 409 | Some images cannot go into this pool (see the list). |
| `prelabel_not_reviewable` | 409 | Model pre-labels must be saved by a person before review. |
| `proposals_off` | 403 | Student group proposals are switched off for this challenge. |
| `rate_limited` | 429 | Too many uploads. Try again later. |
| `reaction_invalid` | 400 | Unknown reaction. |
| `reaction_limit` | 409 | This message already has {max} different reactions. |
| `read_only` | 403 | You can read but not post here. |
| `reapply_limit` | 403 | You have re-applied 3 times. Please ask the teacher. |
| `reason_required` | 400 | Please give a reason. |
| `rebuild_only_in_draft` | 409 | Rebuilding all groups is possible only in draft. |
| `reply_invalid` | 400 | That message cannot be replied to. |
| `repo_empty` | 409 | The repo is empty. Push miner.py and your .onnx first. |
| `repo_must_be_public` | - | This challenge is public: make your repo public in Gogs, then commit again. |
| `repo_name_invalid` | 400 | Repo name: letters, digits, dot, dash, underscore. |
| `repo_not_found` | 404 | Repo {repo} not found, or the bot has no access (add challenge-bot as a Read collaborator). |
| `repo_owner_changed` | 409 | The repo changed owner. Ask the teacher. |
| `revert_conflict` | 409 | Some of these values were changed again later; revert those first. |
| `role_invalid` | 400 | This role is not valid. |
| `sandbox_not_ready` | 409 | The sandbox is not ready yet. Run Admin › Health › Calibrate first. |
| `search_query` | 400 | Type 2 to 100 characters to search (or pick a person or "Has photo"). |
| `search_rate` | 429 | Too many searches. Wait a few seconds. |
| `server` | - | Something went wrong on the hub. Try again. |
| `setting_bad` | 400 | This value is not valid. |
| `setting_choice` | 400 | Choose one of the allowed options for {key}. |
| `setting_range` | 400 | {key} must be between {lo} and {hi}. |
| `setting_type` | 400 | Wrong kind of value for {key}. |
| `setting_unknown_pillar` | 400 | This pillar is not available with this preset. |
| `setting_weights_sum` | 400 | Weights must add up to 1. |
| `setup_code_wrong` | 403 | The setup code is wrong. Look in the server window or data/SETUP_CODE.txt. |
| `setup_done` | 409 | Setup is already done. Sign in instead. |
| `sha_invalid` | 400 | Choose a commit from the list (a full 40-character SHA). |
| `signed_out` | 401 | Please sign in again. |
| `signup_closed` | 403 | Sign-up is closed. Ask the teacher. |
| `signup_full` | 429 | Too many sign-ups are waiting. Try again later. |
| `slow_mode` | 429 | Slow mode is on in this channel. |
| `slug_invalid` | 400 | Short name: 3–40 lowercase letters, digits and dashes. |
| `slug_taken` | 409 | This short name is already used. |
| `spec_too_long` | 400 | The description is too long. |
| `stale_base` | 409 | Someone else saved these labels. Load theirs or keep yours as a new version. |
| `still_referenced` | 409 | This image is used by past evals; it was retired instead. |
| `students_only` | 403 | Only students can enter challenges. |
| `theta_below_empty_model` | 400 | θ must be at least {minimum} — otherwise a model that outputs nothing would score points. |
| `throttled` | - | Too many tries. Wait a moment. |
| `time_invalid` | 400 | This time is not valid. |
| `title_required` | 400 | Enter a title. |
| `too_large` | 413 | The upload is too large. |
| `too_many_boxes` | 400 | Too many boxes on one image. |
| `too_many_failures` | 429 | Too many failed commits today. Fix the problem with Check repo first. |
| `too_many_folders` | 409 | You have the most folders allowed ({limit}). Delete one first. |
| `too_many_pending` | 429 | Too many uploads are waiting for review. |
| `too_many_photos` | 400 | At most {max} photos per message. |
| `too_many_signups` | 429 | Too many sign-ups from this computer in the last hour. Wait an hour, or ask your teacher. |
| `too_many_tries` | 429 | Too many tries. Wait 15 minutes and try again. |
| `unauthorized` | - | Please sign in again. |
| `unknown_class` | 400 | Unknown class. |
| `unknown_fields` | 400 | Unexpected fields: {fields}. |
| `unknown_setting` | 400 | Unknown setting {key}. |
| `use_import` | 415 | Use Import for zip files. |
| `use_reopen` | 409 | Use Re-open to change the end after the challenge ended. |
| `user_not_found` | 404 | User not found. |
| `username_invalid` | 400 | User name: 3–32 letters, digits, dot, dash or underscore, starting with a letter or digit. |
| `username_reserved` | 400 | This user name is reserved. Choose another one. |
| `username_taken` | 400 | This user name is already used. |
| `validators_cannot_join` | 409 | Validators cannot be group members. |
| `verify_bot_forbidden` | 409 | Gogs refused the hub's bot account. Ask the teacher. |
| `verify_expired` | 409 | The code expired. Ask for a new code. |
| `verify_file_empty` | 409 | The .verify file is empty. Paste your code into it. |
| `verify_file_missing` | 409 | No .verify file found at the top of the repo on its default branch. |
| `verify_file_too_big` | 409 | The .verify file is too big. It should hold only the code. |
| `verify_gogs_unreachable` | 409 | Gogs did not answer. Try again in a minute. |
| `verify_no_active_code` | 409 | Ask for a new verification code. |
| `verify_no_code` | 409 | Ask for a verification code first. |
| `verify_no_code_in_file` | 409 | No code found in .verify. Paste the code exactly. |
| `verify_ok` | 409 | Verified. |
| `verify_owner_kind_mismatch` | 409 | Use your own account (individual) or the group's organization (group mode). |
| `verify_owner_mismatch` | 409 | That repo belongs to someone else. |
| `verify_replaced_code` | 409 | That code was replaced. Your current code is {verify_code}. |
| `verify_repo_empty` | 409 | The repo is empty. Push the .verify file first. |
| `verify_repo_not_found` | 409 | Repo {owner}/{repo} not found — wrong name, deleted, or private without challenge-bot as a Read collaborator. |
| `verify_token_rejected` | 409 | The hub's Gogs token was rejected. Ask the teacher. |
| `verify_wrong_code` | 409 | The .verify file holds a different code. Your current code is {verify_code}. |
| `waiting_for_approval` | 403 | Your account is waiting for the teacher's approval. |
| `was_validator_here` | 403 | You had validator access to this challenge, so you cannot join it. |
| `zip_bomb` | 422 | The zip looks unsafe (it unpacks far too large). |
| `zip_corrupt` | 422 | This zip is damaged or not a zip. |
| `zip_crc` | 422 | A file in the zip is damaged: {name}. |
| `zip_encrypted` | 422 | The zip is password protected. Remove the password and try again. |
| `zip_too_big` | 422 | The zip unpacks to more than the allowed size. |
| `zip_too_many_entries` | 422 | The zip has too many files (limit {limit}). |
| `server_error` | 500 | (no text of its own in `en.json`; the page shows the code in readable form) |


## Request bodies, fields and checks {#sec:api-bodies}

- A JSON body must be an object. Anything else, or text that is not JSON, answers `400 bad_request`. An empty body counts as `{}`. A body larger than 1,000,000 bytes answers `413 too_large` (a few routes allow more and say so).
- Each route has an allow-list of fields. A key that is not on the list answers `400 unknown_fields` with the list in `fields`. A required field that is missing, `null` or an empty string answers `400 missing_fields` with the names in `fields`. The values `false` and `0` are not "empty".
- Texts are normalised: leading and trailing spaces are removed and the text is turned into Unicode form NFC. Names, nicknames and chat texts that contain control, invisible or direction-changing characters are refused (P-09, H-03).
- A number in the query that is not an integer answers `400 bad_request`; a value outside the limits of `limit`-style parameters is cut to the nearest limit.
- Passwords are never trimmed. Actions that can lock a person out or give teacher powers need the teacher's own password in the body (`password`, S-13): remove a person, change to or from the teacher role, reset a teacher's password, unlink Gogs, change the Gogs connection, revert an audit batch, set the backup passphrase, re-link all.

**Example (a JSON body of 1.1 MB; the name is cut here):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"cohort": 2026, "name": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx…"}' \
  "$HUB/api/classes"
```

```
HTTP 413
{"error": "too_large"}
```


## Raw-body uploads {#sec:api-raw}

Pictures, zip files and label text are sent as the raw request body, not as a form and not as JSON. Use `curl --data-binary @file` (never `-F`, which makes a multipart form). The `Content-Type` of the request is not checked: the hub looks at the first bytes of the file. Names and options go in the query string. @tbl:uploads lists the routes and their limits.

Table: Uploads and their limits {#tbl:uploads widths=40,13,47}

| Route | Limit | What is checked |
|---|---|---|
| `POST /api/me/avatar`, `POST /api/groups/{gid}/avatar` | 5 MB (+1 KB), 25 megapixels | PNG, JPEG, GIF or WebP by the first bytes; turned to a 256 x 256 WebP without metadata. |
| `POST /api/channels/{id}/attachments` | 10 MB | Decoded in a helper process; turned upright; 1920 pixels at most on the long side; stored as JPEG without metadata. 10 uploads per minute. |
| `POST /api/gt/images` | 40 MB, 100 megapixels | Same decoding; a zip is refused (`use_import`). Streamed to disk, never held in memory. |
| `POST /api/gt/imports` | 2 GB | A zip: at most 50000 entries, 4 GB unpacked, no entry packed more than 100 times. Streamed to disk. |
| `POST /api/gt/contributions` | 40 MB | As a single image; validators only. |
| `POST /api/gt/contributions/{cid}/labels` | 2 MB | YOLO label text. |
| `POST /api/challenges/{slug}/entrants/{eid}/upload`, `POST /api/challenges/{slug}/baselines` | 200 MB | A zip with `miner.py` and a model; the same file rules and load test as a commit. |

For the streamed uploads (`/api/gt/images`, `/api/gt/imports`, `/api/gt/contributions`) the hub reads the `Content-Length` header first and refuses an oversized upload with `413 too_large` before it reads the body. A route that accepts more than 1 MB refuses the upload with `507 disk_low` when less than 5 GB of disk space is free.

## Limits and rate limits {#sec:api-limits}

@tbl:limits lists the limits that the routes enforce.

Table: Rate limits and size limits of the routes {#tbl:limits widths=34,34,32}

| What | Limit | Answer when reached |
|---|---|---|
| Sign-in | 5 wrong tries in 15 minutes for one name from one address; 50 for one name from anywhere | `429 too_many_tries` |
| First-start setup code | 10 wrong codes in 15 minutes per address | `429 too_many_tries` |
| Sign-up | 20 per hour per address (200 per hour for the whole hub when `per_ip_limits` is off); at most 200 waiting sign-ups | `429 too_many_signups`, `429 signup_full` |
| Gogs link | 30 requests per hour per person (or group) | `429 too_many_tries` |
| Gogs verify | 1 check per 10 seconds, 30 per hour | `429 cooldown`, `429 too_many_tries` |
| Commits | `commits_per_day` counted commits per local day; 60 seconds wait after a failed commit; 20 failed commits per 24 hours | `429 daily_limit`, `429 cooldown`, `429 too_many_failures` |
| Check repo | 1 per minute per entrant | `429 cooldown` |
| Chat messages | 5 in 10 seconds and 20 in 60 seconds; the same text not twice in 60 seconds; channel slow mode (teachers exempt) | `429 flood`, `429 duplicate_message`, `429 slow_mode` |
| Chat edits, reactions, photos, searches | 10 edits, 30 reactions, 10 photo uploads, 30 searches per minute | `429 flood`, `429 search_rate` |
| Validator photos | 200 per rolling day; 1000 waiting | `429 rate_limited`, `429 too_many_pending` |
| Free disk space | under 5 GB: no uploads, no new evals; under 1 GB: no writes | `507 disk_low`, `507 disk_full` |

The sign-in and sign-up limits count per address and name. When every client arrives from one address (a port proxy on Windows before the self-test), the teacher switches `per_ip_limits` off in the site settings and the per-address keys are no longer used (O-34). The limits are kept in the database, so a restart does not clear them.

## Following changes: the poll {#sec:api-poll}

The web page does not hold a connection open. It calls `GET /api/poll` every few seconds; one answer carries new chat messages, unread counts, notifications and the version number of every board. A script that wants to follow the hub should do the same and respect `next_poll_ms`. The full protocol, with a cursor, `more` and `reset`, is in @sec:api-notify. Read the board with `GET /api/challenges/{slug}/board` when its number in `board_versions` grows.

## Caching and ETag {#sec:api-cache}

JSON answers of `/api/…` are never cached (`Cache-Control: no-store`) and carry no `ETag`: they are cheap, and the poll tells a client when to read again. Files are different:

- The page files below `/static/` and the page itself get an `ETag` and `Last-Modified`, answer `304 Not Modified` to `If-None-Match`, and are sent with `Cache-Control: no-cache` (ask again every time), except the hashed build files under `/static/app/assets/`, which are `public, max-age=31536000, immutable`.
- Avatars (`/api/blob/avatar/<hash>`) are `public, max-age=31536000, immutable`: a new picture has a new address.
- Eval images are `private, max-age=86400`; sample images `private, max-age=3600`; chat photos `private, max-age=86400`; the teacher's image blobs `private, max-age=31536000, immutable`.
- Downloads (`export.csv`, `audit.csv`, `sample.zip`, the YOLO export) are attachments and, for the export, `no-store`.

**Example (first request):**

```bash
curl -s "$HUB/static/boot.js"
```

```
HTTP 200
content-type: text/javascript; charset=utf-8
etag: "7d3bccc8af606d62996f95389597530b"
cache-control: no-cache
(file content, 4209 bytes)
```

**Example (the same file again, with its `ETag`):**

```bash
curl -s -H 'If-None-Match: "7d3bccc8af606d62996f95389597530b"' "$HUB/static/boot.js"
```

```
HTTP 304
etag: "7d3bccc8af606d62996f95389597530b"
cache-control: no-cache
(no content type, 0 bytes)
```

# Objects that many routes return {#sec:api-objects}

Many routes return the same kinds of objects. They are described here once; the route sections refer to them. Field names are exactly as in the answers. A field that "may be `null`" is always present.

## User {#sec:api-obj-user}

@tbl:obj-user lists the fields of a user object. What a viewer sees depends on who the viewer is (D-09, D-14): everybody sees the public part; staff and the person himself also see the real name and the Gogs link; the teacher and the person himself see the account fields. A removed person shows only `id`, `nickname` (`Removed user #<id>`), `role`, `removed: true` and `avatar: null`.

Table: The user object {#tbl:obj-user widths=18,14,22,46}

| Field | Type | Seen by | Meaning |
|---|---|---|---|
| `id` | integer | everybody | the user id |
| `nickname` | string | everybody | the public name |
| `role` | string | everybody | `student`, `validator` or `teacher` |
| `avatar` | string or null | everybody | picture address `/api/blob/avatar/<hash>`, or `null` (the page draws the initials) |
| `name` | string | staff, the person | the real name |
| `cohort` | integer or null | staff, the person | school year |
| `class_id` | integer or null | staff, the person | class id (`GET /api/state` `classes`) |
| `gogs_user` | string | staff, the person | linked Gogs name (empty until a code was requested) |
| `gogs_state` | string | staff, the person | `unlinked`, `code_issued`, `expired`, `verified` or `broken` |
| `username` | string | teacher, the person | sign-in name |
| `status` | string | teacher, the person | `pending`, `active`, `rejected`, `disabled` or `removed` |
| `requested_role` | string | teacher, the person | the role asked for at sign-up |
| `must_change` | boolean | teacher, the person | a password change is due |
| `created_at` | string | teacher, the person | sign-up time |
| `last_seen` | string or null | teacher, the person | last request |
| `reject_reason` | string | teacher, the person | why a sign-up was rejected (empty otherwise) |
| `reapply_count` | integer | teacher, the person | how many times a rejected person applied again (at most 3) |
| `prefs` | object | teacher, the person | display preferences: `theme`, `accent`, `density`, `text_size`, `motion`, `locale`, `chat_width`, `chat_open` |
| `gogs_url_given` | string | teacher, the person | the Gogs address typed at sign-up |
| `approved_at` | string or null | teacher, the person | approval time |

## Challenge and settings {#sec:api-obj-challenge}

@tbl:obj-challenge lists the fields of a challenge object.

Table: The challenge object {#tbl:obj-challenge widths=22,18,60}

| Field | Type | Meaning |
|---|---|---|
| `id` | integer | the challenge id |
| `slug` | string | the short name used in every address |
| `title` | string | the title |
| `state` | string | `draft`, `scheduled`, `open`, `paused`, `ending`, `final_running`, `final_review`, `finalized` or `archived` |
| `mode` | string | `individual` or `group` |
| `visibility` | string | `private` or `public` (public challenges use the tie-break and need public repositories) |
| `repo_name` | string | the Gogs repository each entrant keeps the model in |
| `verify_repo` | string | the repository that holds the `.verify` file |
| `start_at`, `end_at`, `ended_at`, `finalized_at` | string or null | the times of the challenge |
| `spec_md` | string | the description (Markdown) |
| `row_version` | integer | grows with every change; needed by `PATCH` (L-33) |
| `score_config_version` | integer | grows when a scoring setting changes (`preset`, `weights`, `theta`, `beta`, `floor`) |
| `classes` | array | `[{key, name}]` in class-id order |
| `settings` | object | the settings of @tbl:settings. Teachers get all of them; everybody else gets these only: `interval_min`, `n_images`, `eval_hours`, `commits_per_day`, `cores`, `memory_mb`, `latency_ms`, `latency_q`, `load_timeout_s`, `image_timeout_s`, `max_model_mb`, `max_boxes`, `preset`, `weights`, `theta`, `beta`, `floor`, `streak_len`, `window_mode`, `window_k`, `window_hours`, `min_evals`, `drop_zeros`, `warmup_zeros`, `final_formula`, `blend_alpha`, `names`, `group_min`, `group_max`, `group_proposals`, `join_open`, `join_filter`, `reveal_live_images`, `reveal_live_gt`, `reveal_live_logs`, `reveal_final_after`. |
| `latency_seen` | object or null | teachers only: what the hub PC measured in the last 3 live evals: `{runs, p95_median_ms, suggest_ms, over_limit}`; `null` until 5 runs were measured (T-15) |

The settings are changed with `PATCH /api/challenges/{slug}` in the object `settings`. @tbl:settings gives every key, its default, its limits and its meaning. Keys that are left out are not changed; a key that is not in the table is refused with `unknown_setting`.

Table: The settings of a challenge {#tbl:settings widths=17,12,14,13,44}

| Key | Type | Default | Limits | Meaning |
|---|---|---|---|---|
| `pause_blocks_commits` | boolean | `true` | - | While the challenge is paused, commits are refused (C-12). |
| `extend_on_pause` | boolean | `false` | - | When the challenge is resumed, the paused time is added to `end_at` (L-08). |
| `interval_min` | integer | `15` | 2 to 1440 | Minutes between two live evals. |
| `n_images` | integer | `50` | 1 to 2000 | Images in each live eval, taken from the Live pool. |
| `eval_hours` | object | `disabled, Mon-Fri 08:00-18:00` | - | Object `{enabled, days, start, end}`. When `enabled`, evals run only inside the window: `days` are weekday numbers (0 = Monday ... 6 = Sunday), `start` and `end` are `HH:MM` in the site time zone; an overnight window such as 22:00-06:00 works. |
| `quick_check` | boolean | `true` | - | After a commit becomes active, run one quick eval for that entrant (only while the challenge is `open`). |
| `group_min` | integer | `2` | 1 to 20 | Smallest group size (group mode, GR-03). |
| `group_max` | integer | `4` | 1 to 20 | Largest group size. |
| `group_proposals` | boolean | `false` | - | Students may propose their own groups (GR-07). |
| `allow_leader_repo` | boolean | `false` | - | Accepted and shown in the control panel; the hub code does not read this value yet. |
| `join_open` | boolean | `true` | - | Students may join by themselves (E-03). |
| `join_filter` | object | `{"cohorts": [], "class_ids": []}` | - | Object `{cohorts, class_ids}` (lists of integers). Empty lists mean everybody; otherwise a student must match the year and the class lists (E-02). |
| `group_channel_validators` | boolean | `true` | - | Validators may read the private group channels (GR-24). |
| `window_mode` | string | `last_k` | `last_k` or `last_hours` | How the window score is cut: `last_k` (last K counted evals) or `last_hours` (evals of the last hours). |
| `window_k` | integer | `30` | 1 to 1000 | K for `last_k`. |
| `window_hours` | integer | `24` | 1 to 1440 | Hours for `last_hours`. |
| `min_evals` | integer | `30` | 1 to 1000 | Counted evals needed before a score is official instead of provisional (W-02). |
| `drop_zeros` | integer | `2` | 0 to 100 | Up to this many zero scores are dropped from a window. |
| `warmup_zeros` | integer | `0` | 0 to 100 | Leading zero scores of a new model that are not counted. |
| `final_formula` | string | `final` | `final` or `blend` | `final` (rank by the final eval) or `blend` (alpha x window score + (1 - alpha) x final score, F-10). |
| `blend_alpha` | number | `0.5` | 0 to 1 | Weight of the window score in `blend`. |
| `names` | string | `nickname` | `nickname` or `name` | `nickname` or `name`: what the board shows for people (D-09). |
| `students_see_others` | boolean | `false` | - | Students may open other entrants' cards and evals. |
| `commits_per_day` | integer | `3` | 1 to 100 | Counted commits per entrant and local day (C-08). |
| `cores` | integer | `2` | 1 to 64 | CPU cores for one sandbox run. |
| `memory_mb` | integer | `4096` | 512 to 65536 | Memory limit of one sandbox run in MB. |
| `latency_ms` | number | `200.0` | 1 to 60000 | Speed limit: the latency percentile may not exceed this many milliseconds. |
| `latency_q` | number | `0.95` | 0.5 to 1 | Which percentile of the per-image times is judged (0.95 means p95). |
| `load_timeout_s` | integer | `60` | 5 to 600 | Seconds a miner may take to load. |
| `image_timeout_s` | number | `5.0` | 0.5 to 120 | Seconds a miner may take for one image. |
| `max_model_mb` | integer | `50` | 1 to 1024 | Largest allowed model file in MB. |
| `max_boxes` | integer | `300` | 1 to 10000 | Most boxes a miner may return per image. |
| `preset` | string | `sn44` | `sn44` or `coco` | `sn44` (adaptive IoU mAP50 and FP pillars, as SN44) or `coco` (pycocotools). |
| `weights` | object | `{"map50": 0.6, "fp": 0.4}` | - | Object `{pillar: weight}` with pillars `map50`, `map50_95` (only with `coco`), `fp`, `precision`, `recall`, `f1`; the weights must add up to 1 (M-09). |
| `theta` | number | `40.0` | 0 to 100 | Raw score below which nothing counts: `after = beta x max(max(raw - theta, 0), floor)` (M-07, M-08). It must be at least the score of an empty model (M-06). |
| `beta` | number | `1.0` | 0 to 100 | Multiplier of the score after theta. |
| `floor` | number | `0.0` | 0 to 100 | Smallest score after theta. |
| `streak_len` | integer | `3` | 1 to 3 | Failed latency judgements in a row before an entrant is excluded for being too slow (1-3, T-01). |
| `reveal_live_images` | boolean | `true` | - | Entrants may see the images of live evals. |
| `reveal_live_gt` | boolean | `true` | - | Entrants may see the true boxes of live evals. |
| `reveal_live_logs` | boolean | `true` | - | Entrants may read the miner log of live evals. |
| `reveal_final_after` | boolean | `true` | - | After finalize, the final pool's images, boxes and logs become visible (F-19). |
| `tiebreak_threshold` | number | `3.9` | 0 to 100 | Tie-break (public challenges): two models whose scores differ by less than this are candidates for "same model" (B-02). |
| `tiebreak_recent_n` | integer | `10` | 1 to 100 | Size of the recent sample of evals. |
| `tiebreak_recent_min` | integer | `8` | 1 to 100 | Evals of the recent sample that must be compared at least. |
| `tiebreak_recent_diffs` | integer | `2` | 1 to 100 | Differences above the threshold allowed in the recent sample. |
| `tiebreak_hist_n` | integer | `10` | 1 to 100 | Size of the historical sample of evals. |
| `tiebreak_hist_min` | integer | `8` | 1 to 100 | Evals of the historical sample that must be compared at least. |
| `tiebreak_hist_diffs` | integer | `3` | 1 to 100 | Differences above the threshold allowed in the historical sample. |
| `copy_placement` | string | `below` | `below` or `exclude` | `below` (a copy is ranked right below its original) or `exclude` (a copy is left out). |

## Entrant (display form) {#sec:api-obj-entrant}

@tbl:obj-entrant lists the fields of the display form of an entrant.

Table: The entrant display object {#tbl:obj-entrant widths=18,16,66}

| Field | Type | Meaning |
|---|---|---|
| `id` | integer | the entrant id |
| `kind` | string | `user`, `group` or `baseline` |
| `name` | string | the nickname or real name (setting `names`), the group name, or the baseline name |
| `avatar` | string or null | picture address |
| `repo` | string or null | the Gogs path `owner/repository`; hidden from students unless `names` is `name`, and always shown to staff and the owner (D-09) |
| `members` | array | for a group: `[{id, nickname, leader, avatar}]`; empty otherwise |

## Group {#sec:api-obj-group}

@tbl:obj-group lists the fields of a group.

Table: The group object {#tbl:obj-group widths=20,18,62}

| Field | Type | Meaning |
|---|---|---|
| `id` | integer | the group id |
| `name` | string | the group name |
| `status` | string | `proposed` (invitations open), `pending` (waits for the teacher), `approved`, `rejected` or `frozen` (no members left) |
| `leader_user_id` | integer or null | the leader; `null` when the group has none |
| `org_name` | string | the Gogs organization (empty until linked) |
| `org_state` | string | `unlinked`, `code_issued`, `expired`, `verified` or `broken` |
| `reject_reason` | string | why a proposal was rejected |
| `avatar` | string or null | picture address |
| `members` | array | `[{user_id, nickname, state, joined_at, left_at}]` with `state` `active` or `invited`; empty for people who may not see members |

## Commit {#sec:api-obj-commit}

@tbl:obj-commit lists the fields of a commit.

Table: The commit object {#tbl:obj-commit widths=18,16,66}

| Field | Type | Meaning |
|---|---|---|
| `id` | integer | the commit id |
| `sha` | string | the 40-character Git commit id (all zeros for a teacher upload) |
| `sha7` | string | its first seven characters |
| `state` | string | `requested`, `fetching`, `checking`, `load_test`, `active`, `superseded`, `invalidated`, `withdrawn`, `final`, `rejected` or `fetch_failed` |
| `source` | string | `gogs`, `teacher_upload` or `reactivation` |
| `reason_code` | string | for a refusal, an end or a withdrawal: a text key (`fetch_*`, `load_*`, `banned`, `entrant_banned`, `after_end`, ...); empty otherwise |
| `reason_detail` | string | extra text for the reason, at most 500 characters |
| `requested_at`, `activated_at`, `ended_at` | string or null | the times |
| `counted` | boolean | whether it counts against the day's commit limit |
| `files` | array | `[{path, size, sha256}]` of the stored files |
| `message` | string | the Git commit message (empty when unknown) |

## Message and notification {#sec:api-obj-message}

@tbl:obj-message lists the fields of a chat message; @tbl:obj-notification those of a notification.

Table: The chat message object {#tbl:obj-message widths=20,22,58}

| Field | Type | Meaning |
|---|---|---|
| `id` | integer | the message id; the order of messages |
| `channel_id` | integer | the channel |
| `author_id` | integer or null | the author's user id; `null` for an automatic message |
| `body` | string | the text; empty for a deleted message and for an automatic message (use `system`) |
| `created_at`, `edited_at` | string, string or null | the times |
| `deleted` | string or null | `author` or `teacher` for a tombstone |
| `pinned` | boolean | pinned in the channel |
| `system` | object or null | an automatic message: `{key, params}`; the page builds the text from the key `system.<key>` in the texts |
| `mentions` | array | `[{u, n, inactive}]`: mentioned people (user id, nickname, whether the account is not active) |
| `broadcast` | array of string | `everyone`, `students` or `validators` when a teacher used them |
| `mentions_me` | boolean | the viewer is mentioned |
| `reply_to` | object or null | `{id, author_id, deleted, snippet}` of the message answered (snippet: the first 100 characters) |
| `reactions` | object | `{emoji: {n, mine}}` |
| `attachments` | array | photos `[{id, w, h, bytes, url, thumb}]` |
| `client_msg_id` | string or null | the key the author sent; present only for the author's own messages |

Table: The notification object {#tbl:obj-notification widths=20,16,64}

| Field | Type | Meaning |
|---|---|---|
| `id` | integer | the notification id; grows with time |
| `kind` | string | what it is about (see below) |
| `payload` | object | details; depends on `kind`; a coalesced notice carries `count` |
| `created_at` | string | when it was made |
| `read` | boolean | the person read it |

The kinds are: `mention` (a chat mention: `channel_id`, `channel`, `challenge`, `message_id`, `from`, `snippet`, `broadcast`), `eval_done` and `final_done` (`challenge`, `eval_number`, `final`, `state`, `score`; the score of a final eval is left out before finalize), `commit_active` (`challenge`, `sha7`, `pressed_by`), `commit_invalidated` (`challenge`, `title`, `sha7`, `policy`, `reason`), `group_invite` (`group_id`, `name`, `from`, `challenge`), `group_leader` (`group_id`, `leader`), `avatar_reset` (`by`), `latency_cleared` (`challenge`, `title`, `reason`), `mentor_comment` (`challenge`, `comment_id`, `from`), `flag_raised` (`challenge`, `flag_id`, `kind`; teachers), `challenge_state` (`challenge`, `title`, `key`, `end_at`, `reason`), `gt_decision` (`batch_id`, `n_accepted`, `n_rejected`; validators), `gt_inbox_new` (`n_new`; teachers) and `clock_jump_paused` (`challenge`, `old_end`; teachers). Unknown kinds must be treated as `{kind, payload}` and ignored.

## Images, labels and imports {#sec:api-obj-image}

@tbl:obj-image, @tbl:obj-label and @tbl:obj-import describe the objects of the ground-truth routes (teacher view).

Table: The image object (teacher view) {#tbl:obj-image widths=22,18,60}

| Field | Type | Meaning |
|---|---|---|
| `id` | integer | the image number (internal) |
| `status` | string | `inbox`, `labeling`, `review`, `accepted`, `rejected`, `quarantine`, `retired` or `purged` |
| `source` | string | `teacher`, `validator` or `import` |
| `w`, `h`, `bytes` | integer | size in pixels and bytes of the stored JPEG |
| `orig_name` | string | the original file name |
| `tags`, `note` | array of string, string | free tags and note |
| `warnings` | array | `[{code, ...}]` quality warnings |
| `sha`, `thumb_s`, `thumb_m` | string | hashes of the picture and its small and medium thumbnails; the address is `/api/gt/blob/<hash>` |
| `cluster_id` | integer or null | near-duplicate cluster |
| `revealed` | boolean | the image was shown to students (sample set, or after finalize) |
| `created_at` | string | upload time |
| `exif_orientation` | integer | the EXIF orientation of the upload (1 = upright) |
| `contributor_id` | integer or null | the validator who sent it |
| `head_version`, `reviewed_version` | integer or null | newest label version, newest reviewed version |
| `head_unreviewed` | boolean | the newest version is saved but not reviewed |
| `n_boxes`, `has_labels` | integer, boolean | boxes of the reviewed (else newest) version; whether any label exists |
| `pools` | array | `[{challenge_id, split, uses, ever_used}]` |

Table: The label object {#tbl:obj-label widths=22,18,60}

| Field | Type | Meaning |
|---|---|---|
| `id`, `image_id`, `version` | integer | the row, the image, the version (0 = a model's pre-label) |
| `base_version` | integer or null | the version this one was made from |
| `boxes` | array | `[{k, x1, y1, x2, y2}]`: class key and corners as fractions of the picture |
| `status` | string | `saved`, `reviewed`, `superseded` or `frozen` |
| `author_id`, `author_kind` | integer or null, string | who saved it: `person`, `model` or `import` |
| `reviewer_id`, `reviewed_at` | integer or null, string or null | who reviewed it and when |
| `created_at` | string | save time |
| `warnings`, `note` | array, string | quality warnings of the boxes; a note |

Table: The import object {#tbl:obj-import widths=22,18,60}

| Field | Type | Meaning |
|---|---|---|
| `id`, `zip_sha`, `name`, `size` | integer, string, string, integer | the import, the zip's hash, its file name, its size in bytes |
| `challenge_id` | integer or null | the challenge whose classes the labels use |
| `status` | string | `ready`, `running`, `done`, `failed` or `cancelled` |
| `report` | object | the analysis (see `POST /api/gt/imports`) |
| `mapping` | object | the class mapping used by the commit |
| `result` | object | counts after the commit |
| `progress`, `total` | integer | images done and to do while running |
| `error` | string | the failure text |
| `created_by`, `created_at`, `committed_at` | integer, string, string or null | who and when |

# System routes: health, page state, static files, the web app {#sec:api-system}

These routes are defined in `hub/app.py`. They need no sign-in. `GET /api/state` is the first call the web page makes; a script can use it to check that the hub answers and to read the server clock.

## GET `/api/health`

**Who may call it:** Anyone, no sign-in. **Success:** HTTP 200.

Liveness check. It does no database work, so it answers even while the hub is busy. The Docker health check, `chub status` and monitoring scripts use it.

**Response fields**

- `ok` (boolean): always `true`.
- `version` (string): the hub version (`hub.VERSION`); it is also sent in the `X-CHUB-Version` header of every answer.
- `uptime_s` (integer): seconds since the hub process started.

**Errors**

- 421 `(plain text)`: the `Host` header is not an IP address, `localhost` or a name listed in the site setting `allowed_hosts` (rule S-12). The body is plain text, not JSON.

**Example:**

```bash
curl -s -b teacher.txt "$HUB/api/admin/health"
```

```
HTTP 200
{
  "version": "0.1.0-dev",
  "server_now": "2026-12-02T06:49:26.291199Z",
  "timezone": "Europe/Berlin",
  "sandbox_ok": true,
  "engine_ok": true,
  "gogs": {"failures": 0, "since": null, "state": "ok"},
  "clock_jump": null,
  "needs_calibration": false,
  "backup": null,
  "disk": {"free_gb": 179.8, "total_gb": 1455.0},
  "engine_disk": null,
  "queue": {},
  "audit_chain_ok": true
}
```

## GET `/api/state`

**Who may call it:** Anyone, no sign-in (the answer depends on the session cookie, if one is sent). **Success:** HTTP 200.

Bootstraps the web page: whether the first teacher still has to be created, whether sign-up is open, the site name and theme defaults, the list of active school classes, and the signed-in user (or `null`). A waiting person with a limited session also gets an answer. The `server_now` value is the hub's clock; the page uses it for countdowns, so use it instead of your own clock when you compare times.

**Response fields**

- `version` (string): hub version.
- `server_now` (string): hub time, UTC ISO 8601 with microseconds and `Z`.
- `setup_needed` (boolean): `true` while no active teacher exists (the setup page is shown).
- `signup_open` (boolean): site setting `signup_open`.
- `site_name` (string): site setting `site_name`.
- `timezone` (string): the hub PC's time zone name (from `config.toml` `[site] timezone`, else the system zone). Display only; all stored times are UTC.
- `default_theme` (string): site setting `default_theme` (a theme id such as `midnight`).
- `hidden_themes` (array of string): theme ids the teacher hid from the gallery.
- `user` (User or null): the signed-in user as that user sees himself (see @tbl:obj-user), `null` when nobody is signed in.
- `limited` (boolean): `true` when the session is a limited one (a person waiting for approval, rule P-18).
- `classes` (array): active school classes, newest cohort first: `{id, cohort, name}`.

**Example (signed out):**

```bash
curl -s "$HUB/api/state"
```

```
HTTP 200
{
  "version": "0.1.0-dev",
  "server_now": "2026-12-02T06:49:26.311592Z",
  "setup_needed": false,
  "signup_open": true,
  "site_name": "Challenge Hub · DEMO",
  "timezone": "Europe/Berlin",
  "default_theme": "midnight",
  "hidden_themes": [],
  "user": null,
  "limited": false,
  "classes": [{"id": 3, "cohort": 2026, "name": "1-A"}, …]
}
```

**Example (signed in as a student):**

```bash
curl -s -b student.txt "$HUB/api/state"
```

```
HTTP 200
{
  "version": "0.1.0-dev",
  "server_now": "2026-12-02T06:49:26.317319Z",
  "setup_needed": false,
  "signup_open": true,
  "site_name": "Challenge Hub · DEMO",
  "timezone": "Europe/Berlin",
  "default_theme": "midnight",
  "hidden_themes": [],
  "user": {
    "id": 3,
    "nickname": "Aiko",
    "role": "student",
    "avatar": "/api/blob/avatar/faf7634aa554d870f342282563797c3ed9c8a75d4be7cda26091…",
    "name": "Aiko Tanaka",
    "cohort": 2025,
    "class_id": 1,
    "gogs_user": "aiko",
    "gogs_state": "verified",
    "username": "aiko",
    "status": "active",
    "requested_role": "student",
    "must_change": false,
    "created_at": "2026-12-01T08:14:16.916067Z",
    "last_seen": null,
    "reject_reason": "",
    "reapply_count": 0,
    "prefs": {},
    "gogs_url_given": "http://192.168.45.220:3000/aiko",
    "approved_at": "2026-12-01T08:14:16.916067Z"
  },
  "limited": false,
  "classes": [{"id": 3, "cohort": 2026, "name": "1-A"}, …]
}
```

## ANY `/api/{rest}`

**Who may call it:** Anyone.

Every path that starts with `/api/` and matches no route above answers `404` with `{"error": "not_found"}` for the methods GET, POST, PATCH, PUT and DELETE. The CSRF header is not needed. The hub never returns an HTML page for an `/api/` path.

**Errors**

- 404 `not_found`: no such route.

**Example:**

```bash
curl -s "$HUB/api/nothing-here"
```

```
HTTP 404
{"error": "not_found"}
```

## GET `/static/{path}`

**Who may call it:** Anyone, no sign-in. **Success:** HTTP 200.

Files of the web page: the built app (`/static/app/assets/…`, names carry a content hash and are cached for one year, `immutable`), the texts (`/static/texts/en.json`, `/static/texts/en.teacher.json`), the themes (`/static/themes/…`), the fonts (`/static/fonts/…`) and `boot.js`. Every other file is sent with `Cache-Control: no-cache`, so the browser asks again and gets `304 Not Modified` when the `ETag` is unchanged. Edit a text or a theme file and reload the page: no restart and no rebuild is needed.

**Path parameters**

- `path` (string): file path below the `static` folder.

**Errors**

- 404 `(plain text)`: no such file.

**Example:**

```bash
curl -s "$HUB/static/boot.js"
```

```
HTTP 200
content-type: text/javascript; charset=utf-8
etag: "7d3bccc8af606d62996f95389597530b"
cache-control: no-cache
/* Boot: apply the saved theme and options before first paint (no flash). Tiny, no dependenc…
   It is a separate file, loaded synchronously from <head>, because the hub's content-securi…
   (script-src 'self') does not allow inline scripts. */
/* O-32: browsers older than Chrome/Edge 90, Firefox 115 or Safari 15 (and IE) get a plain p…
   half-working app. Written in old JavaScript on purpose so even IE11 can run it. The words…
   texts/) because the app and its texts never load in such a browser. */
(function () {
  var ua = navigator.userAgent || '', m, old = false;
  if (/Trident\/|MSIE /.test(ua)) old = true;
  else if ((m = /Edg\/(\d+)/.exec(ua))) old = +m[1] < 90;
  else if ((m = /Firefox\/(\d+)/.exec(ua))) old = +m[1] < 115;
  else if ((m = /(?:Chrome|CriOS)\/(\d+)/.exec(ua))) old = +m[1] < 90;
…
```

## GET `/{path}`

**Who may call it:** Anyone, no sign-in. **Success:** HTTP 200.

The web app itself. Every GET path that is not under `/api/` or `/static/` returns `index.html` (the single-page app decides what to show, for example `/board/fruit-2026` or `/tv/fruit-2026?k=…`). Other methods on these paths answer `405` with an `Allow: GET, HEAD` header.

**Errors**

- 503 `(plain text)`: the web page has not been built (`static/index.html` is missing).

**Example:**

```bash
curl -s "$HUB/board/fruit-2026"
```

```
HTTP 200
content-type: text/html; charset=utf-8
etag: "e5d733e3aa55dbc8657235a648759bb3"
cache-control: no-cache
<!doctype html>
<html lang="en" data-theme="midnight" data-density="comfortable" data-size="m" data-motion="…
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>Challenge Hub</title>
<meta name="color-scheme" content="dark light">
<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.o…
<style>html{color:#e8eef9;background:#0a1020}body{margin:0}</style>
<script src="/static/boot.js"></script>
  <script type="module" crossorigin src="/static/app/assets/index-CnrsD-bg.js"></script>
  <link rel="stylesheet" crossorigin href="/static/app/assets/index-X81cHXAj.css">
…
```

# Accounts and sessions {#sec:api-auth}

Routes of `hub/api/auth.py`: first-start setup, sign-up, sign-in and sign-out, and the signed-in person's own account. Rules: P-01 to P-29 and S-01 to S-04 in `docs/edge-cases.md`. The shape of the `user` object is in @tbl:obj-user.

## POST `/api/setup`

**Who may call it:** Anyone, only while no active teacher exists. **Success:** HTTP 200.

Creates the first teacher with the one-time setup code that the hub prints at first start and writes to `data/SETUP_CODE.txt` (P-01, P-02). On success the code file is deleted and the answer sets a normal session cookie (idle time-out 2 hours, not "remember me"). Later calls answer `setup_done`. Example run on a fresh empty hub (the demo copy already has teachers).

**Request body (JSON object)**

- `code` (string, required; the code, upper or lower case; surrounding spaces ignored): the setup code from `SETUP_CODE.txt`.
- `username` (string, required; 3-32 characters: letters, digits, `.`, `_`, `-`; must start with a letter or digit; not a reserved word): the sign-in name, case-insensitive.
- `password` (string, required; 8-200 characters; not on the common-password list; at least 4 different characters; must not contain the user name or nickname): the password. Never trimmed.
- `name` (string, required; 1-60 characters, no control or invisible characters): the real name (shown to staff only).
- `nickname` (string, required; 2-20 characters: letters of an allowed alphabet, digits, `.`, `_`, `-`; unique after case-folding and look-alike mapping; not reserved): the public name.

**Response fields**

- `user` (User): the new teacher (@tbl:obj-user).

**Errors**

- 400 `missing_fields`: a required field is missing or empty (`fields` lists them).
- 400 `unknown_fields`: the body has a key that is not allowed.
- 400 `username_invalid, username_reserved, username_taken, password_short, password_long, password_weak, password_contains_name, name_text_length, name_text_bad_chars, nickname_length, nickname_chars, nickname_script, nickname_reserved, nickname_taken`: the value was refused (see @tbl:error-codes for the texts).
- 403 `setup_code_wrong`: the code does not match. Each wrong code counts as one try.
- 409 `setup_done`: a teacher already exists.
- 429 `too_many_tries`: 10 wrong setup codes from one address in 15 minutes.

**Example (state of a fresh hub: `setup_needed` is true):**

```bash
curl -s "$HUB/api/state"
```

```
HTTP 200
{
  "version": "0.1.0-dev", "server_now": "2026-12-02T06:04:54.844995Z",
  "setup_needed": true, "signup_open": true, "site_name": "Challenge Hub",
  "timezone": "Europe/Berlin", "default_theme": "midnight", "hidden_themes": [],
  "user": null, "limited": false, "classes": []
}
```

**Example (wrong code):**

```bash
curl -s -X POST \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{
    "code": "A1B2C3-D4E5F6-0789AB",
    "username": "teacher1",
    "password": "Example-Pass-2468",
    "name": "Ms Example",
    "nickname": "MsExample"
  }' \
  "$HUB/api/setup"
```

```
HTTP 403
{"error": "setup_code_wrong"}
```

**Example (right code):**

```bash
curl -s -X POST \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{
    "code": "A1B2C3-D4E5F6-0789AB",
    "username": "teacher1",
    "password": "Example-Pass-2468",
    "name": "Ms Example",
    "nickname": "MsExample"
  }' \
  "$HUB/api/setup"
```

```
HTTP 200
set-cookie: chub_session=0123…cdef; HttpOnly; Path=/; SameSite=lax
{
  "user": {
    "id": 1, "nickname": "MsExample", "role": "teacher", "avatar": null,
    "name": "Ms Example", "cohort": null, "class_id": null, "gogs_user": "",
    "gogs_state": "unlinked", "username": "teacher1", "status": "active",
    "requested_role": "teacher", "must_change": false,
    "created_at": "2026-12-02T06:04:54.854315Z", "last_seen": null, "reject_reason": "",
    "reapply_count": 0, "prefs": {}, "gogs_url_given": "",
    "approved_at": "2026-12-02T06:04:54.854315Z"
  }
}
```

**Example (second try after setup):**

```bash
curl -s -X POST \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{
    "code": "A1B2C3-D4E5F6-0789AB",
    "username": "teacher2",
    "password": "Example-Pass-2468",
    "name": "Ms Example",
    "nickname": "MsExample2"
  }' \
  "$HUB/api/setup"
```

```
HTTP 409
{"error": "setup_done"}
```

## POST `/api/signup`

**Who may call it:** Anyone. **Success:** HTTP 201.

A student or validator applies for an account. The account starts as `pending`, the role is never `teacher`, and the answer sets a limited session cookie (7 days) so that the person can finish the Gogs link while waiting (P-17, P-18). The teacher approves or rejects it with `POST /api/users/{uid}/approve` or `…/reject`.

**Request body (JSON object)**

- `username` (string, required; same rules as in setup): sign-in name.
- `password` (string, required; same rules as in setup): password.
- `name` (string, required; 1-60 characters): real name.
- `nickname` (string, required; same rules as in setup): public name.
- `gogs_url` (string, required; at most 300 characters (longer text is cut)): the person's Gogs address, for example `http://192.168.45.220:3000/yourname`. It is only stored here; the link itself is made with `POST /api/me/gogs/link`.
- `cohort` (integer, optional; 1990-2100): school year. If `class_id` is given, `cohort` is taken from the class and must match it.
- `class_id` (integer, optional; id of an active class (`GET /api/state` `classes`)): the class.
- `role` (string, optional; `student` or `validator`; anything else becomes `student`): the role the person asks for (`requested_role`).

**Response fields**

- `user` (User): the new pending user.
- `limited` (boolean): always `true`.

**Errors**

- 400 `missing_fields, unknown_fields, username_*, password_*, name_*, nickname_*, cohort_invalid, class_invalid, gogs_url_required`: field problems.
- 403 `signup_closed`: the site setting `signup_open` is off.
- 429 `too_many_signups`: more than 20 sign-ups per hour from one address (200 per hour for the whole hub when per-address limits are off, see site setting `per_ip_limits`). Every attempt counts, also a refused one. The refusal is also counted for the teacher's "Needs you" list.
- 429 `signup_full`: 200 sign-ups are already waiting.

**Example:**

```bash
curl -s -X POST \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{
    "username": "newcomer1", "password": "Example-Pass-2468", "name": "Nia Newcomer",
    "nickname": "NiaN", "class_id": 1, "cohort": 2025,
    "gogs_url": "http://192.168.45.220:3000/newcomer1"
  }' \
  "$HUB/api/signup"
```

```
HTTP 201
set-cookie: chub_session=0123…cdef; HttpOnly; Max-Age=604800; Path=/; SameSite=lax
{
  "user": {
    "id": 34, "nickname": "NiaN", "role": "student", "avatar": null,
    "name": "Nia Newcomer", "cohort": 2025, "class_id": 1, "gogs_user": "",
    "gogs_state": "unlinked", "username": "newcomer1", "status": "pending",
    "requested_role": "student", "must_change": false,
    "created_at": "2026-12-02T06:49:26.335630Z", "last_seen": null, "reject_reason": "",
    "reapply_count": 0, "prefs": {},
    "gogs_url_given": "http://192.168.45.220:3000/newcomer1", "approved_at": null
  },
  "limited": true
}
```

## POST `/api/signup/edit`

**Who may call it:** A person who is waiting (`pending`) or was rejected (`rejected`), limited session allowed. **Success:** HTTP 200.

Fixes the sign-up (P-19). A rejected person who edits goes back to `pending`; the `reapply_count` grows by one and `reject_reason` is cleared. All fields are optional, but at least one is needed to change anything.

**Request body (JSON object)**

- `name` (string, optional; 1-60 characters): real name.
- `nickname` (string, optional; nickname rules): public name (the old name may be re-used by the same person).
- `cohort` (integer, optional; 1990-2100): school year.
- `class_id` (integer, optional; id of an active class): class.
- `role` (string, optional; `student` or `validator` (other values are ignored)): requested role.
- `gogs_url` (string, optional; not empty, at most 300 characters): Gogs address.

**Response fields**

- `user` (User): the updated user.

**Errors**

- 403 `not_allowed`: the account is already active (use `PATCH /api/me`).
- 403 `reapply_limit`: a rejected person has already re-applied 3 times.
- 400 `nickname_*, name_*, cohort_invalid, class_invalid, gogs_url_required`: field problems.

**Example (sent with the limited session cookie of the new person):**

```bash
curl -s -X POST \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"nickname":"NiaNew","role":"student"}' \
  "$HUB/api/signup/edit"
```

```
HTTP 200
{
  "user": {
    "id": 34, "nickname": "NiaNew", "role": "student", "avatar": null,
    "name": "Nia Newcomer", "cohort": 2025, "class_id": 1, "gogs_user": "",
    "gogs_state": "unlinked", "username": "newcomer1", "status": "pending",
    "requested_role": "student", "must_change": false,
    "created_at": "2026-12-02T06:49:26.335630Z",
    "last_seen": "2026-12-02T06:49:26.398814Z", "reject_reason": "", "reapply_count": 0,
    "prefs": {}, "gogs_url_given": "http://192.168.45.220:3000/newcomer1",
    "approved_at": null
  }
}
```

## POST `/api/login`

**Who may call it:** Anyone. **Success:** HTTP 200.

Signs in and sets the session cookie `chub_session` (HttpOnly, SameSite=Lax, `Secure` when the page is served over HTTPS). A pending or rejected person gets a limited session (7 days); an active person gets a normal one. Unknown names, removed accounts and wrong passwords answer the same `login_wrong` after the same amount of work (S-01). The disabled-account answer comes only after the password was right.

**Request body (JSON object)**

- `username` (string, required; at most 64 characters used): sign-in name (case-insensitive).
- `password` (string, required; at most 400 characters used): password.
- `remember` (boolean, optional; default `false`; ignored for limited sessions): `true`: the session lasts 14 days (a `Max-Age` cookie); `false`: it ends after 2 hours without a request, or when the browser closes.

**Response fields**

- `user` (User): the signed-in user.
- `limited` (boolean): `true` for a pending or rejected person.

**Errors**

- 400 `missing_fields`: username or password is missing.
- 401 `login_wrong`: wrong name or password.
- 403 `account_disabled`: the password was right but the teacher disabled the account.
- 429 `too_many_tries`: 5 wrong tries in 15 minutes for the same name from the same address, or 50 for the same name from anywhere. No `Retry-After` header is sent; wait 15 minutes. Ten, 25 and 50 failures also write an audit row.

**Example ("remember me" on):**

```bash
curl -s -X POST \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"username": "aiko", "password": "Example-Pass-2468", "remember": true}' \
  "$HUB/api/login"
```

```
HTTP 200
set-cookie: chub_session=0123…cdef; HttpOnly; Max-Age=1209600; Path=/; SameSite=lax
{
  "user": {
    "id": 3,
    "nickname": "Aiko",
    "role": "student",
    "avatar": "/api/blob/avatar/faf7634aa554d870f342282563797c3ed9c8a75d4be7cda26091…",
    "name": "Aiko Tanaka",
    "cohort": 2025,
    "class_id": 1,
    "gogs_user": "aiko",
    "gogs_state": "verified",
    "username": "aiko",
    "status": "active",
    "requested_role": "student",
    "must_change": false,
    "created_at": "2026-12-01T08:14:16.916067Z",
    "last_seen": "2026-12-02T06:49:26.314160Z",
    "reject_reason": "",
    "reapply_count": 0,
    "prefs": {},
    "gogs_url_given": "http://192.168.45.220:3000/aiko",
    "approved_at": "2026-12-01T08:14:16.916067Z"
  },
  "limited": false
}
```

**Example:**

```bash
curl -s -X POST \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"username":"aiko","password":"wrong-password-1"}' \
  "$HUB/api/login"
```

```
HTTP 401
{"error": "login_wrong"}
```

## POST `/api/logout`

**Who may call it:** Any signed-in person (limited session allowed). **Success:** HTTP 200.

Ends this session and deletes the cookie. Other sessions of the same user stay open (see `POST /api/me/logout-others`).

**Request body:** none (send nothing, or `{}`).

**Response fields**

- `ok` (boolean): `true`.

**Errors**

- 401 `signed_out`: there is no valid session.

**Example (the cookie is deleted by the answer):**

```bash
curl -s -X POST -b student.txt -H 'X-CHUB: 1' "$HUB/api/logout"
```

```
HTTP 200
set-cookie: chub_session=; Max-Age=0; Path=/
{"ok": true}
```

## GET `/api/me`

**Who may call it:** Any signed-in person (limited session allowed; a person who must change the password may call it). **Success:** HTTP 200.

The signed-in user and whether the session is limited.

**Response fields**

- `user` (User): the user, with all own fields (@tbl:obj-user).
- `limited` (boolean): `true` for a pending or rejected person.

**Errors**

- 401 `signed_out`: no valid session.

**Example:**

```bash
curl -s -b student.txt "$HUB/api/me"
```

```
HTTP 200
{
  "user": {
    "id": 3,
    "nickname": "Aiko",
    "role": "student",
    "avatar": "/api/blob/avatar/faf7634aa554d870f342282563797c3ed9c8a75d4be7cda26091…",
    "name": "Aiko Tanaka",
    "cohort": 2025,
    "class_id": 1,
    "gogs_user": "aiko",
    "gogs_state": "verified",
    "username": "aiko",
    "status": "active",
    "requested_role": "student",
    "must_change": false,
    "created_at": "2026-12-01T08:14:16.916067Z",
    "last_seen": "2026-12-02T06:49:26.314160Z",
    "reject_reason": "",
    "reapply_count": 0,
    "prefs": {},
    "gogs_url_given": "http://192.168.45.220:3000/aiko",
    "approved_at": "2026-12-01T08:14:16.916067Z"
  },
  "limited": false
}
```

## PATCH `/api/me`

**Who may call it:** Active users (any role). **Success:** HTTP 200.

Changes the own nickname and the display preferences. At least one key is needed to change anything.

**Request body (JSON object)**

- `nickname` (string, optional; nickname rules; once every 7 days): new public name. The same name as now is ignored.
- `prefs` (object, optional; keys `theme`, `accent`, `density`, `text_size`, `motion`, `locale` (strings of at most 40 characters), `chat_width` (integer), `chat_open` (boolean)): preferences are merged into the stored ones; other keys or wrong types are refused.

**Response fields**

- `user` (User): the updated user; `prefs` holds the merged preferences.

**Errors**

- 403 `waiting_for_approval`: the account is not active.
- 403 `must_change_password`: a password change is due: call `POST /api/me/password` first.
- 400 `bad_prefs`: an unknown key or a value of the wrong type or length.
- 400 `nickname_length, nickname_chars, nickname_script, nickname_reserved, nickname_taken`: nickname problems.
- 429 `nickname_once_a_week`: the nickname was changed less than 7 days ago.

**Example:**

```bash
curl -s -X PATCH \
  -b student.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"prefs":{"theme":"carbon","density":"compact"}}' \
  "$HUB/api/me"
```

```
HTTP 200
{
  "user": {
    "id": 3,
    "nickname": "Aiko",
    "role": "student",
    "avatar": "/api/blob/avatar/faf7634aa554d870f342282563797c3ed9c8a75d4be7cda26091…",
    "name": "Aiko Tanaka",
    "cohort": 2025,
    "class_id": 1,
    "gogs_user": "aiko",
    "gogs_state": "verified",
    "username": "aiko",
    "status": "active",
    "requested_role": "student",
    "must_change": false,
    "created_at": "2026-12-01T08:14:16.916067Z",
    "last_seen": "2026-12-02T06:49:26.647079Z",
    "reject_reason": "",
    "reapply_count": 0,
    "prefs": {"density": "compact", "theme": "carbon"},
    "gogs_url_given": "http://192.168.45.220:3000/aiko",
    "approved_at": "2026-12-01T08:14:16.916067Z"
  }
}
```

## POST `/api/me/password`

**Who may call it:** Any signed-in person (limited session allowed); this is the only write allowed while `must_change` is true. **Success:** HTTP 200.

Changes the own password. All other sessions of this user end; the calling session stays. `must_change` becomes `false`. After a teacher reset, the person must call this route before anything else (P-05, P-06).

**Request body (JSON object)**

- `old` (string, required): the current password (or the temporary one).
- `new` (string, required; 8-200 characters, same rules as in setup): the new password.

**Response fields**

- `ok` (boolean): `true`.

**Errors**

- 403 `password_wrong`: `old` is wrong.
- 400 `password_short, password_long, password_weak, password_contains_name`: the new password is refused.

**Example:**

```bash
curl -s -X POST \
  -b student.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"old":"Example-Pass-2468","new":"Example-Pass-9753"}' \
  "$HUB/api/me/password"
```

```
HTTP 200
{"ok": true}
```

**Example (wrong current password):**

```bash
curl -s -X POST \
  -b student.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"old":"wrong-password-1","new":"Example-Pass-9753"}' \
  "$HUB/api/me/password"
```

```
HTTP 403
{"error": "password_wrong"}
```

## POST `/api/me/logout-others`

**Who may call it:** Active users. **Success:** HTTP 200.

Ends every other session of this user (other browsers and computers). The calling session stays.

**Request body:** none (send nothing, or `{}`).

**Response fields**

- `ok` (boolean): `true`.

**Example:**

```bash
curl -s -X POST -b student.txt -H 'X-CHUB: 1' "$HUB/api/me/logout-others"
```

```
HTTP 200
{"ok": true}
```

## POST `/api/me/avatar`

**Who may call it:** Any signed-in person (limited session allowed). **Success:** HTTP 200.

Sets the own picture. The picture is checked by its first bytes (PNG, JPEG, GIF or WebP; SVG, HEIC and TIFF are refused), turned upright by its EXIF tag, cut to a centred square, resized to 256 x 256 pixels and stored as WebP without any metadata (P-13, P-14). The picture is then public at the returned address.

**Request body (raw bytes, not JSON):** the picture file itself, up to 5 MB (`5242880` bytes) and 25 million pixels. Send `Content-Type: application/octet-stream` (the type is not used) and `--data-binary`, never `-F`.

**Response fields**

- `avatar` (string): the picture address, `/api/blob/avatar/<64 hex>`.

**Errors**

- 413 `too_large`: the body is larger than 5 MB + 1 KB.
- 400 `avatar_type`: not a PNG, JPEG, GIF or WebP picture.
- 400 `avatar_too_large`: more than 5 MB or 25 megapixels.
- 400 `avatar_broken`: the picture cannot be decoded.
- 507 `disk_low`: less than 5 GB free on the data disk: uploads are refused.
- 507 `disk_full`: less than 1 GB free: every write is refused.

**Example:**

```bash
curl -s -X POST \
  -b student.txt \
  -H 'X-CHUB: 1' \
  --data-binary @avatar.png \
  "$HUB/api/me/avatar"
```

```
HTTP 200
{"avatar": "/api/blob/avatar/8286a30fe88ee524913f55a92f1…"}
```

## DELETE `/api/me/avatar`

**Who may call it:** Any signed-in person (limited session allowed). **Success:** HTTP 200.

Removes the own picture; the page draws the initials again. No error if there was none.

**Request body:** none (send nothing, or `{}`).

**Response fields**

- `ok` (boolean): `true`.

**Example:**

```bash
curl -s -X DELETE -b student.txt -H 'X-CHUB: 1' "$HUB/api/me/avatar"
```

```
HTTP 200
{"ok": true}
```

# People, classes and avatars {#sec:api-users}

Routes of `hub/api/users.py`: the teacher's user management (sign-up decisions, roles, passwords, removal), the school class lists, and the public avatar files. Rules P-04 to P-29, S-05, S-09 and S-13. Actions that can lock a person out or give teacher powers ask for the teacher's own password again (S-13).

## GET `/api/users`

**Who may call it:** Teacher. **Success:** HTTP 200.

Lists people, waiting sign-ups first, then newest first. At most 1000 rows. Each row is a User object with every field a teacher may see (@tbl:obj-user) plus `possible_duplicate`.

**Query parameters**

- `status` (string; one of `pending`, `active`, `rejected`, `disabled`, `removed`; default: every status except `removed`): filter by status. Any other value is ignored.
- `q` (string; at most 40 characters are used): text to find (anywhere in user name, nickname, name or Gogs name; not case-sensitive).

**Response fields**

- `users` (array of User): the rows; `possible_duplicate` (boolean) is `true` when another non-removed person has the same name, school year and class (P-16).

**Example:**

```bash
curl -s -b teacher.txt "$HUB/api/users?status=pending"
```

```
HTTP 200
{
  "users": [
    {
      "id": 34, "nickname": "NiaNew", "role": "student", "avatar": null,
      "name": "Nia Newcomer", "cohort": 2025, "class_id": 1, "gogs_user": "",
      "gogs_state": "unlinked", "username": "newcomer1", "status": "pending",
      "requested_role": "student", "must_change": false,
      "created_at": "2026-12-02T06:49:26.335630Z",
      "last_seen": "2026-12-02T06:49:26.398814Z", "reject_reason": "",
      "reapply_count": 0, "prefs": {},
      "gogs_url_given": "http://192.168.45.220:3000/newcomer1", "approved_at": null,
      "possible_duplicate": false
    }
    …
  ]
}
```

## POST `/api/users/{uid}/approve`

**Who may call it:** Teacher. **Success:** HTTP 200.

Approves a waiting sign-up. The person becomes `active`; the next request of a limited session turns into a normal session (P-18).

**Path parameters**

- `uid` (integer): the user id.

**Request body (JSON object)**

- `role` (string, optional; `student` or `validator`; default: the role the person asked for (`requested_role`)): the role to give.

**Response fields**

- `user` (User): the updated user.

**Errors**

- 404 `not_found`: no such user.
- 409 `not_pending`: the person is not waiting (already approved or rejected).
- 400 `role_invalid`: `role` is not `student` or `validator` (a teacher cannot be made here).

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"role":"student"}' \
  "$HUB/api/users/35/approve"
```

```
HTTP 200
{
  "user": {
    "id": 35, "nickname": "TaraO", "role": "student", "avatar": null,
    "name": "Tara Okafor", "cohort": 2025, "class_id": 1, "gogs_user": "",
    "gogs_state": "unlinked", "username": "tara", "status": "active",
    "requested_role": "student", "must_change": false,
    "created_at": "2026-12-02T06:49:27.449462Z", "last_seen": null, "reject_reason": "",
    "reapply_count": 0, "prefs": {}, "gogs_url_given": "http://192.168.45.220:3000/tara",
    "approved_at": "2026-12-02T06:49:27.520124Z"
  }
}
```

## POST `/api/users/{uid}/reject`

**Who may call it:** Teacher. **Success:** HTTP 200.

Rejects a waiting sign-up with a reason the person can read. The person may fix the sign-up and apply again, up to 3 times (`POST /api/signup/edit`).

**Path parameters**

- `uid` (integer): the user id.

**Request body (JSON object)**

- `reason` (string, required; 1-300 characters, no control characters): shown to the person.

**Response fields**

- `user` (User): the updated user (`status` is `rejected`).

**Errors**

- 404 `not_found`: no such user.
- 409 `not_pending`: the person is not waiting.
- 400 `reason_required`: `reason` is empty or contains invalid characters.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"reason": "Please type your real name, as in the class …"}' \
  "$HUB/api/users/32/reject"
```

```
HTTP 200
{
  "user": {
    "id": 32,
    "nickname": "Pedro",
    "role": "student",
    "avatar": null,
    "name": "Pedro Costa",
    "cohort": 2026,
    "class_id": 3,
    "gogs_user": "",
    "gogs_state": "unlinked",
    "username": "pedro",
    "status": "rejected",
    "requested_role": "student",
    "must_change": false,
    "created_at": "2026-12-01T08:14:16.916067Z",
    "last_seen": null,
    "reject_reason": "Please type your real name, as in the class list.",
    "reapply_count": 0,
    "prefs": {},
    "gogs_url_given": "http://192.168.45.220:3000/pedro",
    "approved_at": null
  }
}
```

## POST `/api/users/{uid}/disable`

**Who may call it:** Teacher. **Success:** HTTP 200.

Disables an active account. All sessions of the person end now and sign-in answers `account_disabled`. Nothing the person made is deleted.

**Path parameters**

- `uid` (integer): the user id.

**Request body:** none (send nothing, or `{}`).

**Response fields**

- `user` (User): the updated user (`status` is `disabled`).

**Errors**

- 404 `not_found`: no such user.
- 409 `not_allowed`: the person is neither `active` nor `disabled`.
- 409 `last_teacher`: the target is a teacher and either you yourself or the last active teacher.

**Example:**

```bash
curl -s -X POST -b teacher.txt -H 'X-CHUB: 1' "$HUB/api/users/13/disable"
```

```
HTTP 200
{
  "user": {
    "id": 13,
    "nickname": "Leo",
    "role": "student",
    "avatar": "/api/blob/avatar/fb82d33c78afabe693c68d32ec9e44189fad04c9e8e030292769…",
    "name": "Leo Weber",
    "cohort": 2026,
    "class_id": 3,
    "gogs_user": "leo",
    "gogs_state": "verified",
    "username": "leo",
    "status": "disabled",
    "requested_role": "student",
    "must_change": false,
    "created_at": "2026-12-01T08:14:16.916067Z",
    "last_seen": null,
    "reject_reason": "",
    "reapply_count": 0,
    "prefs": {},
    "gogs_url_given": "http://192.168.45.220:3000/leo",
    "approved_at": "2026-12-01T08:14:16.916067Z"
  }
}
```

## POST `/api/users/{uid}/enable`

**Who may call it:** Teacher. **Success:** HTTP 200.

Enables a disabled account again. The person signs in with the old password.

**Path parameters**

- `uid` (integer): the user id.

**Request body:** none (send nothing, or `{}`).

**Response fields**

- `user` (User): the updated user (`status` is `active`).

**Errors**

- 404 `not_found`: no such user.
- 409 `not_allowed`: the person is neither `active` nor `disabled`.

**Example:**

```bash
curl -s -X POST -b teacher.txt -H 'X-CHUB: 1' "$HUB/api/users/13/enable"
```

```
HTTP 200
{
  "user": {
    "id": 13,
    "nickname": "Leo",
    "role": "student",
    "avatar": "/api/blob/avatar/fb82d33c78afabe693c68d32ec9e44189fad04c9e8e030292769…",
    "name": "Leo Weber",
    "cohort": 2026,
    "class_id": 3,
    "gogs_user": "leo",
    "gogs_state": "verified",
    "username": "leo",
    "status": "active",
    "requested_role": "student",
    "must_change": false,
    "created_at": "2026-12-01T08:14:16.916067Z",
    "last_seen": null,
    "reject_reason": "",
    "reapply_count": 0,
    "prefs": {},
    "gogs_url_given": "http://192.168.45.220:3000/leo",
    "approved_at": "2026-12-01T08:14:16.916067Z"
  }
}
```

## POST `/api/users/{uid}/reset-password`

**Who may call it:** Teacher. **Success:** HTTP 200.

Sets a random temporary password of 12 characters (letters and digits without look-alikes such as `0`, `O`, `l`, `1`). It is shown once in the answer and never again. All sessions of the person end and `must_change` becomes `true`: at the next sign-in the person has to choose a new password (P-05, P-06). To reset a teacher, send your own password.

**Path parameters**

- `uid` (integer): the user id.

**Request body (JSON object)**

- `password` (string, optional; required when the target is a teacher): your own current password (S-13).

**Response fields**

- `temp_password` (string): the temporary password. The example shows the form of the value; the hub makes a new random one for every reset.

**Errors**

- 404 `not_found`: no such user, or the user was removed.
- 403 `password_wrong`: the target is a teacher and `password` is missing or wrong.

**Example:**

```bash
curl -s -X POST -b teacher.txt -H 'X-CHUB: 1' "$HUB/api/users/14/reset-password"
```

```
HTTP 200
{"temp_password": "Hn7Qx4WmRb2K"}
```

## POST `/api/users/{uid}/role`

**Who may call it:** Teacher. **Success:** HTTP 200.

Changes the role of an active or disabled person. Giving or taking the teacher role needs your own password (P-03, P-26). A student who is in a running challenge cannot become a validator (P-25). Setting the role the person already has changes nothing and returns the user.

**Path parameters**

- `uid` (integer): the user id.

**Request body (JSON object)**

- `role` (string, required; `student`, `validator` or `teacher`): the new role.
- `password` (string, optional; required when the new role or the old role is `teacher`): your own current password.

**Response fields**

- `user` (User): the updated user.

**Errors**

- 404 `not_found`: no such user, or the user is not active or disabled.
- 400 `role_invalid`: unknown role.
- 403 `password_wrong`: the password is missing or wrong.
- 409 `last_teacher`: the change would leave no active teacher.
- 403 `not_allowed`: a teacher tried to change his own role while other teachers exist (ask another teacher).
- 409 `has_open_entries`: a student with entries in running challenges cannot become a validator.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"role":"validator"}' \
  "$HUB/api/users/36/role"
```

```
HTTP 200
{
  "user": {
    "id": 36, "nickname": "ViktorL", "role": "validator", "avatar": null,
    "name": "Viktor Lund", "cohort": 2025, "class_id": 1, "gogs_user": "",
    "gogs_state": "unlinked", "username": "viktor", "status": "active",
    "requested_role": "student", "must_change": false,
    "created_at": "2026-12-02T06:49:27.645562Z", "last_seen": null, "reject_reason": "",
    "reapply_count": 0, "prefs": {},
    "gogs_url_given": "http://192.168.45.220:3000/viktor",
    "approved_at": "2026-12-02T06:49:27.720444Z"
  }
}
```

**Example (giving the teacher role without the password):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"role":"teacher"}' \
  "$HUB/api/users/36/role"
```

```
HTTP 403
{"error": "password_wrong"}
```

## POST `/api/users/{uid}/remove`

**Who may call it:** Teacher. **Success:** HTTP 200.

Removes a person (P-27, P-28). A waiting or rejected person who never wrote a chat message is deleted completely. Anybody else is anonymised: the name becomes `Removed user #<id>`, the picture, Gogs link and password are cleared, all sessions end, and the history (evals, audit, chat) stays. This cannot be undone.

**Path parameters**

- `uid` (integer): the user id.

**Request body (JSON object)**

- `password` (string, required): your own current password.

**Response fields**

- `ok` (boolean): `true`.

**Errors**

- 404 `not_found`: no such user, or already removed.
- 403 `password_wrong`: the password is missing or wrong.
- 409 `last_teacher`: the target is the last active teacher or yourself.
- 409 `has_open_entries`: the person has an entry (or a group entry) in a running challenge; withdraw the entry first.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"password":"Example-Pass-2468"}' \
  "$HUB/api/users/37/remove"
```

```
HTTP 200
{"ok": true}
```

## POST `/api/users/{uid}/avatar-reset`

**Who may call it:** Teacher. **Success:** HTTP 200.

Removes a person's picture (for example an unsuitable one). The person gets a notification `avatar_reset`.

**Path parameters**

- `uid` (integer): the user id.

**Request body:** none (send nothing, or `{}`).

**Response fields**

- `ok` (boolean): `true`.

**Errors**

- 404 `not_found`: no such user.

**Example:**

```bash
curl -s -X POST -b teacher.txt -H 'X-CHUB: 1' "$HUB/api/users/9/avatar-reset"
```

```
HTTP 200
{"ok": true}
```

## POST `/api/users/{uid}/gogs-unlink`

**Who may call it:** Teacher. **Success:** HTTP 200.

Frees a person's Gogs link (a wrong or duplicate account) so that the Gogs account can be linked again by someone else (G-05). The Gogs state becomes `unlinked` and open verification codes are cancelled. Entries keep their repository names until the person links again.

**Path parameters**

- `uid` (integer): the user id.

**Request body (JSON object)**

- `password` (string, required): your own current password.

**Response fields**

- `user` (User): the updated user (`gogs_user` is empty, `gogs_state` is `unlinked`).

**Errors**

- 404 `not_found`: no such user, or removed.
- 403 `password_wrong`: the password is missing or wrong.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"password":"Example-Pass-2468"}' \
  "$HUB/api/users/37/gogs-unlink"
```

```
HTTP 200
{
  "user": {
    "id": 37, "nickname": "CarlosV", "role": "student", "avatar": null,
    "name": "Carlos Vega", "cohort": 2025, "class_id": 1, "gogs_user": "",
    "gogs_state": "unlinked", "username": "carlos", "status": "active",
    "requested_role": "student", "must_change": false,
    "created_at": "2026-12-02T06:49:28.135153Z",
    "last_seen": "2026-12-02T06:49:28.305780Z", "reject_reason": "", "reapply_count": 0,
    "prefs": {}, "gogs_url_given": "http://192.168.45.220:3000/carlos",
    "approved_at": "2026-12-02T06:49:28.254134Z"
  }
}
```

## GET `/api/classes`

**Who may call it:** Teacher. **Success:** HTTP 200.

All school classes, active or not, newest cohort first. Students and visitors read the active ones from `GET /api/state` (`classes`).

**Response fields**

- `classes` (array): `{id, cohort, name, active}`; `active` is `1` or `0`.

**Example:**

```bash
curl -s -b teacher.txt "$HUB/api/classes"
```

```
HTTP 200
{
  "classes": [{"id": 3, "cohort": 2026, "name": "1-A", "active": 1}, …]
}
```

## POST `/api/classes`

**Who may call it:** Teacher. **Success:** HTTP 201.

Adds a class to the list that people choose from when they sign up (P-12).

**Request body (JSON object)**

- `cohort` (integer, required; an integer (the school year, for example 2026)): the year or cohort.
- `name` (string, required; 1-30 characters, no control characters): the class name, for example `1-A`.

**Response fields**

- `id` (integer): the new class id.

**Errors**

- 400 `class_invalid`: `cohort` is not a number or `name` is empty, too long or has invalid characters.
- 409 `class_exists`: the same cohort and name exist already.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"cohort":2026,"name":"1-B"}' \
  "$HUB/api/classes"
```

```
HTTP 201
{"id": 4}
```

**Example (the same class again):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"cohort":2026,"name":"1-B"}' \
  "$HUB/api/classes"
```

```
HTTP 409
{"error": "class_exists"}
```

## PATCH `/api/classes/{cid}`

**Who may call it:** Teacher. **Success:** HTTP 200.

Switches a class on or off. An inactive class is not offered at sign-up; people already in it keep it.

**Path parameters**

- `cid` (integer): the class id.

**Request body (JSON object)**

- `active` (boolean, required; `true` or `false`): the new state.

**Response fields**

- `ok` (boolean): `true`.

**Errors**

- 404 `not_found`: no such class.

**Example:**

```bash
curl -s -X PATCH \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"active":false}' \
  "$HUB/api/classes/4"
```

```
HTTP 200
{"ok": true}
```

## GET `/api/blob/avatar/{digest}`

**Who may call it:** Anyone, no sign-in (the TV board has no sign-in). **Success:** HTTP 200.

A picture made by `POST /api/me/avatar` or `POST /api/groups/{gid}/avatar`. The address is a 64-hex hash; it only works while a current user or group uses that picture (a removed person has none, P-27). The type is always `image/webp` and `X-Content-Type-Options: nosniff` is sent (S-09). Browsers keep it for one year (`immutable`): a new picture has a new address.

**Path parameters**

- `digest` (string): 64 hexadecimal characters.

**Response fields**

- `(image)` (WebP): 256 x 256 pixels.

**Errors**

- 404 `not_found`: no such picture, or nobody uses it any more.

**Example:**

```bash
curl -s \
  "$HUB/api/blob/avatar/faf7634aa554d870f342282563797c3ed9c8a75d4be7cda260919f22bf2ff40b"
```

```
HTTP 200
content-type: image/webp
etag: "b59c798af61a6f66f96b8a3eb2c7955f"
cache-control: public, max-age=31536000, immutable
(image/webp, 2390 bytes)
```

# Gogs account link and Gogs settings {#sec:api-gogs}

Routes of `hub/api/gogs_link.py`. A person proves that a Gogs account is theirs by putting a one-time code into a file named `.verify` in a repository of that account; the hub's bot account (`challenge-bot`) reads the file (G-01 to G-12). A group does the same with its Gogs organization (GR-16 to GR-22). The teacher stores the Gogs address and the bot token (O-30, O-31).

> **Note:** The demo copy that produced the examples has a simulated Gogs server. Its answers have the same fields as a real hub, but the code is always `CHUB-DEMO-0000`, `expires_at` is `null`, the verify answer names the owner `demo`, and an extra field `"demo": true` appears in the link answer. A real hub issues a random code and a real expiry time (7 days after the request).

## POST `/api/me/gogs/link`

**Who may call it:** Any signed-in person, also a waiting one (limited session). **Success:** HTTP 200.

Step 1 of the link. The hub reads the Gogs user name from the address, asks Gogs whether that user exists, issues a code that is valid for 7 days, and stores the Gogs name with the state `code_issued`. A new request replaces the earlier code (the old one then answers `verify_replaced_code`). After a successful verification the person cannot change the link; the teacher can free it with `POST /api/users/{uid}/gogs-unlink`.

**Request body (JSON object)**

- `url` (string, required; the school Gogs address plus the user name, `http://` or `https://`, no password in it; at most 300 characters are stored): for example `http://192.168.45.220:3000/yourname`. Any of the names in `config.toml` (`base_url` and `aliases`) is accepted.

**Response fields**

- `code` (string): the code to paste into the `.verify` file.
- `owner` (string): the Gogs user name that was found.
- `verify_repo` (string): the repository that must hold the file (site setting `verify_repo_default`, normally `tv-verify`).
- `expires_at` (string): when the code stops working (UTC).

**Errors**

- 400 `gogs_url_empty, gogs_url_bad_url, gogs_url_bad_scheme, gogs_url_wrong_host, gogs_url_no_owner, gogs_url_bad_name, gogs_url_credentials_in_url`: the address was refused; the answer text says why.
- 400 `gogs_is_org`: the name is an organization, not a person (G-04).
- 404 `gogs_user_not_found`: Gogs has no such user; the field `name` holds the name (G-03).
- 409 `gogs_uid_taken`: that Gogs account is linked to another hub account (G-05).
- 429 `too_many_tries`: more than 30 link requests in one hour (G-12).
- 503 `gogs_not_configured`: the teacher has not stored the Gogs address and token yet.
- 503 `gogs_unreachable`: Gogs did not answer; the field `detail` names the failure.

**Example:**

```bash
curl -s -X POST \
  -b pending.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"url":"http://192.168.45.220:3000/fatima"}' \
  "$HUB/api/me/gogs/link"
```

```
HTTP 200
{
  "code": "CHUB-DEMO-0000",
  "owner": "fatima",
  "verify_repo": "tv-verify",
  "expires_at": null,
  "demo": true
}
```

## POST `/api/me/gogs/verify`

**Who may call it:** Any signed-in person, also a waiting one (limited session). **Success:** HTTP 200.

Step 2. The bot reads `.verify` in the verify repository of the Gogs user and compares its content with the code. On success the state becomes `verified` and the Gogs user id is stored for good (G-06 to G-11). At most one check every 10 seconds and 30 per hour.

**Request body:** none (send nothing, or `{}`).

**Response fields**

- `verified` (boolean): `true`.
- `owner` (string): the Gogs user name now linked.

**Errors**

- 409 `verify_no_code`: no code was requested yet.
- 409 `verify_expired`: the code is older than 7 days; request a new one.
- 409 `verify_repo_not_found, verify_owner_mismatch, verify_repo_empty, verify_file_missing, verify_file_empty, verify_file_too_big, verify_no_code_in_file, verify_wrong_code, verify_replaced_code, verify_gogs_unreachable, verify_token_rejected, verify_bot_forbidden, verify_no_active_code, verify_owner_kind_mismatch`: the check failed. The answer also has `verify_code` (the current code), `params` (values for the text, such as `owner`, `repo`, `branch`, `path`) and `hints` (a list of `{key, params}` with near-miss tips, for example a `.verify` file on another branch).
- 409 `gogs_uid_taken`: another account linked the same Gogs user a moment earlier.
- 429 `cooldown`: the last check was less than 10 seconds ago; the field `seconds` is `10`, and `Retry-After` is not sent.
- 429 `too_many_tries`: more than 30 checks in one hour.

**Example:**

```bash
curl -s -X POST -b pending.txt -H 'X-CHUB: 1' "$HUB/api/me/gogs/verify"
```

```
HTTP 200
{"verified": true, "owner": "demo"}
```

**Example (a second check at once):**

```bash
curl -s -X POST -b pending.txt -H 'X-CHUB: 1' "$HUB/api/me/gogs/verify"
```

```
HTTP 429
{"error": "cooldown", "seconds": 10}
```

## POST `/api/groups/{gid}/org/link`

**Who may call it:** The group's leader, or a teacher (a student who is a member but not the leader gets 403; anybody else 404). **Success:** HTTP 200.

The same as `POST /api/me/gogs/link`, but for the group's Gogs organization. The address must name an organization, not a person (GR-16). The code goes into a `.verify` file of the repository named like the challenge repository (`repo_name` of the challenge, for example `tv-team-vision`), because group members commit there (GR-17). An organization can belong to only one group of a challenge (GR-19).

**Path parameters**

- `gid` (integer): the group id.

**Request body (JSON object)**

- `url` (string, required; as for the personal link): the organization address, for example `http://192.168.45.220:3000/owls`.

**Response fields**

- `code` (string): the code for the `.verify` file.
- `owner` (string): the organization name.
- `verify_repo` (string): the repository that must hold the file.
- `expires_at` (string): expiry time (UTC).

**Errors**

- 404 `not_found`: no such group, or you are not a member.
- 403 `leader_only`: you are a member but not the leader.
- 400 `gogs_is_user`: the name is a person, not an organization (GR-16).
- 409 `org_taken`: another group of this challenge already uses that organization (GR-19).
- 400 `gogs_url_empty, gogs_url_bad_url, gogs_url_bad_scheme, gogs_url_wrong_host, gogs_url_no_owner, gogs_url_bad_name, gogs_url_credentials_in_url`: the address was refused.
- 404 `gogs_user_not_found`: Gogs has no such organization.
- 503 `gogs_not_configured, gogs_unreachable`: Gogs is not set up or does not answer.

**Example:**

```bash
curl -s -X POST \
  -b student.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"url":"http://192.168.45.220:3000/pandas-org"}' \
  "$HUB/api/groups/9/org/link"
```

```
HTTP 200
{
  "code": "CHUB-DEMO-0000",
  "owner": "pandas-org",
  "verify_repo": "tv-verify",
  "expires_at": null,
  "demo": true
}
```

## POST `/api/groups/{gid}/org/verify`

**Who may call it:** The group's leader, or a teacher. **Success:** HTTP 200.

The same as `POST /api/me/gogs/verify` for the group (GR-17). The state of the organization becomes `verified` (`org_state`) and the group's entrant stores the organization id.

**Path parameters**

- `gid` (integer): the group id.

**Request body:** none (send nothing, or `{}`).

**Response fields**

- `verified` (boolean): `true`.
- `owner` (string): the organization name now linked.

**Errors**

- 404 `not_found`: no such group, or you are not a member.
- 403 `leader_only`: you are a member but not the leader.
- 409 `verify_no_code, verify_expired, verify_*`: as for the personal check.
- 409 `org_taken`: another group verified the same organization first.
- 429 `cooldown`: one check per 10 seconds (key `verifycheck:g<id>`).
- 429 `too_many_tries`: 30 checks per hour per group.

**Example:**

```bash
curl -s -X POST -b student.txt -H 'X-CHUB: 1' "$HUB/api/groups/9/org/verify"
```

```
HTTP 200
{"verified": true, "owner": "demo"}
```

## GET `/api/admin/gogs`

**Who may call it:** Teacher. **Success:** HTTP 200.

The stored Gogs settings. The token is never returned; `token_hint` shows only its last four characters.

**Response fields**

- `base_url` (string): the school Gogs address, or an empty string when not set.
- `aliases` (array of string): other addresses of the same Gogs that people may type.
- `bot_user` (string): the bot account name (default `challenge-bot`).
- `token_set` (boolean): `true` when a bot token is stored.
- `token_hint` (string): `…` plus the last four characters of the token, or an empty string.
- `health` (object): the latest Gogs health: `state` is `ok`, `unknown`, `unreachable`, `token_rejected` or `forbidden`; `since`, `failures` and `detail` may be present.

**Example:**

```bash
curl -s -b teacher.txt "$HUB/api/admin/gogs"
```

```
HTTP 200
{
  "base_url": "",
  "aliases": [],
  "bot_user": "challenge-bot",
  "token_set": false,
  "token_hint": "",
  "health": {"failures": 0, "since": null, "state": "ok"}
}
```

## PUT `/api/admin/gogs`

**Who may call it:** Teacher. **Success:** HTTP 200.

Stores the Gogs address, aliases, bot user and bot token in `data/config.toml` (file mode 0600) and tests the connection by asking Gogs who the bot is. Only the keys you send change. The change is audited without the token. The test result also updates `health`.

**Request body (JSON object)**

- `password` (string, required): your own current password (S-13).
- `base_url` (string, optional; must start with `http://` or `https://`, or be empty): the Gogs address.
- `aliases` (array of string, optional; a JSON array): other names of the same Gogs.
- `bot_user` (string, optional): the bot account name.
- `token` (string, optional): the bot's access token. Send it only when it changes.

**Response fields**

- `saved` (boolean): `true`.
- `whoami` (string): present when the test worked: the account name Gogs reported for the token.
- `test_error` (string): present when the test failed: the kind of failure (`Unauthorized`, `Forbidden`, `Unreachable`, `BadResponse` or another exception name).

**Errors**

- 400 `missing_fields`: `password` is missing.
- 403 `password_wrong`: the password is wrong.
- 400 `gogs_url_bad_scheme`: `base_url` does not start with `http://` or `https://`.
- 400 `bad_request`: `aliases` is not a list.

**Example (the token shown is an example value):**

```bash
curl -s -X PUT \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{
    "password": "Example-Pass-2468",
    "base_url": "http://192.168.45.220:3000",
    "token": "0123456789abcdef0123456789abcdef"
  }' \
  "$HUB/api/admin/gogs"
```

```
HTTP 200
{"saved": true, "whoami": "challenge-bot"}
```

**Example (wrong password):**

```bash
curl -s -X PUT \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"password":"wrong-password-1","token":"x"}' \
  "$HUB/api/admin/gogs"
```

```
HTTP 403
{"error": "password_wrong"}
```

# Challenges {#sec:api-challenges}

Routes of `hub/api/challenges.py`: list, create, edit, duplicate, the lifecycle buttons, the open check, the announcement composer and the automatic pool split. Rules L-01 to L-41, H-19 to H-22, A-04 in `docs/edge-cases.md`. The `challenge` object and its settings are described in @tbl:obj-challenge and @tbl:settings.

A challenge in the state `draft` exists only for teachers: every other role gets `404 not_found` for it, even when it knows the short name (S-05). The lifecycle is `draft → scheduled → open ⇄ paused → ending → final_running → final_review → finalized → archived`. The steps `ending → final_running → final_review` are made by the hub itself when the final eval starts and ends; no route makes them.

## GET `/api/challenges`

**Who may call it:** Any active user (teachers also see drafts). **Success:** HTTP 200.

All challenges, open ones first, then paused, scheduled, draft and the rest, newest first inside each group. Each item is a Challenge object; a teacher gets every setting and `latency_seen`, other roles get the public subset of the settings (@tbl:obj-challenge).

**Response fields**

- `challenges` (array of Challenge): the challenges this person may see.

**Example:**

```bash
curl -s -b teacher.txt "$HUB/api/challenges"
```

```
HTTP 200
{
  "challenges": [
    {
      "id": 5,
      "slug": "team-vision",
      "title": "Team Vision Cup",
      "state": "open",
      "mode": "group",
      "visibility": "private",
      "repo_name": "tv-team-vision",
      "verify_repo": "tv-verify",
      "start_at": "2026-12-01T11:22:26.916067Z",
      "end_at": "2026-12-02T17:22:26.916067Z",
      "ended_at": null,
      "finalized_at": null,
      "spec_md": "## Team Vision Cup\nPrivate round: no tie-break, repos may stay pri…",
      "row_version": 3,
      "score_config_version": 1,
      "classes": [{"key": "apple", "name": "apple"}, …],
      "settings": {
        "pause_blocks_commits": true,
        "extend_on_pause": false,
        "interval_min": 15,
        "n_images": 16
        …
      },
      "latency_seen": {"runs": 9, "p95_median_ms": 141.1, "suggest_ms": 300, "over_limit": 0}
    }
    …
  ]
}
```

## POST `/api/challenges`

**Who may call it:** Teacher. **Success:** HTTP 201.

Creates an empty draft challenge, its chat channel `#<slug>` (H-23) and the default repository name `tv-<slug>`. Everything else is set with `PATCH /api/challenges/{slug}`.

**Request body (JSON object)**

- `slug` (string, required; 3-40 characters: lowercase letters, digits and `-`; must start and end with a letter or digit; the value is trimmed and lower-cased first): the short name, used in every address. It cannot be changed later.
- `title` (string, required; 1-80 characters (longer text is cut)): the title.

**Response fields**

- `challenge` (Challenge): the new draft with all settings at their defaults.

**Errors**

- 400 `slug_invalid`: the short name does not fit the rule.
- 409 `slug_taken`: the short name exists.
- 400 `title_required`: the title is empty.
- 400 `missing_fields`: `slug` or `title` is missing.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"slug":"docs-demo","title":"Docs example"}' \
  "$HUB/api/challenges"
```

```
HTTP 201
{
  "challenge": {
    "id": 7,
    "slug": "docs-demo",
    "title": "Docs example",
    "state": "draft",
    "mode": "individual",
    "visibility": "private",
    "repo_name": "tv-docs-demo",
    "verify_repo": "tv-verify",
    "start_at": null,
    "end_at": null,
    "ended_at": null,
    "finalized_at": null,
    "spec_md": "",
    "row_version": 1,
    "score_config_version": 1,
    "classes": [],
    "settings": {
      "pause_blocks_commits": true,
      "extend_on_pause": false,
      "interval_min": 15,
      "n_images": 50
      …
    },
    "latency_seen": null
  }
}
```

**Example (a short name that breaks the rule):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"slug":"Docs Demo!","title":"x"}' \
  "$HUB/api/challenges"
```

```
HTTP 400
{"error": "slug_invalid"}
```

## GET `/api/challenges/{slug}`

**Who may call it:** Any active user (a draft only for teachers). **Success:** HTTP 200.

One challenge.

**Path parameters**

- `slug` (string): the short name.

**Response fields**

- `challenge` (Challenge): the challenge (@tbl:obj-challenge). Its `row_version` is what `PATCH` needs.
- `server_now` (string): the hub's clock (UTC).

**Errors**

- 404 `not_found`: no such challenge, or a draft and you are not a teacher.

**Example (a student sees the public settings only):**

```bash
curl -s -b student.txt "$HUB/api/challenges/fruit-2026"
```

```
HTTP 200
{
  "challenge": {
    "id": 1,
    "slug": "fruit-2026",
    "title": "Fruit Detect 2026",
    "state": "open",
    "mode": "individual",
    "visibility": "public",
    "repo_name": "tv-fruit-2026",
    "verify_repo": "tv-verify",
    "start_at": "2026-12-01T08:14:16.916067Z",
    "end_at": "2026-12-03T08:14:16.916067Z",
    "ended_at": null,
    "finalized_at": null,
    "spec_md": "## Task\nDetect **apples**, **bananas** and **oranges** in photos of …",
    "row_version": 3,
    "score_config_version": 1,
    "classes": [{"key": "apple", "name": "apple"}, …],
    "settings": {
      "interval_min": 10,
      "n_images": 24,
      "eval_hours": {
        "enabled": false,
        "days": [0, 1, 2, 3, 4],
        "start": "08:00",
        "end": "18:00"
      },
      "commits_per_day": 6
      …
    }
  },
  "server_now": "2026-12-02T06:49:29.224071Z"
}
```

**Example (the teacher sees every setting and `latency_seen`):**

```bash
curl -s -b teacher.txt "$HUB/api/challenges/fruit-2026"
```

```
HTTP 200
{
  "challenge": {
    "id": 1,
    "slug": "fruit-2026",
    "title": "Fruit Detect 2026",
    "state": "open",
    "mode": "individual",
    "visibility": "public",
    "repo_name": "tv-fruit-2026",
    "verify_repo": "tv-verify",
    "start_at": "2026-12-01T08:14:16.916067Z",
    "end_at": "2026-12-03T08:14:16.916067Z",
    "ended_at": null,
    "finalized_at": null,
    "spec_md": "## Task\nDetect **apples**, **bananas** and **oranges** in photos of …",
    "row_version": 3,
    "score_config_version": 1,
    "classes": [{"key": "apple", "name": "apple"}, …],
    "settings": {
      "pause_blocks_commits": true,
      "extend_on_pause": false,
      "interval_min": 10,
      "n_images": 24,
      "eval_hours": {
        "enabled": false,
        "days": [0, 1, 2, 3, 4],
        "start": "08:00",
        "end": "18:00"
      },
      "quick_check": true,
      "group_min": 2,
      "group_max": 4,
      "group_proposals": false,
      "allow_leader_repo": false,
      "join_open": true,
      "join_filter": {"cohorts": [], "class_ids": []},
      "group_channel_validators": true,
      "window_mode": "last_k",
      "window_k": 20,
      "window_hours": 24,
      "min_evals": 8,
      "drop_zeros": 2,
      "warmup_zeros": 0,
      "final_formula": "final",
      "blend_alpha": 0.5,
      "names": "nickname",
      "students_see_others": false,
      "commits_per_day": 6,
      "cores": 2,
      "memory_mb": 4096,
      "latency_ms": 200.0,
      "latency_q": 0.95,
      "load_timeout_s": 60,
      "image_timeout_s": 5.0,
      "max_model_mb": 50,
      "max_boxes": 300,
      "preset": "sn44",
      "weights": {"map50": 0.6, "fp": 0.4},
      "theta": 40.0,
      "beta": 1.0,
      "floor": 0.0,
      "streak_len": 3,
      "reveal_live_images": true,
      "reveal_live_gt": true,
      "reveal_live_logs": true,
      "reveal_final_after": true,
      "tiebreak_threshold": 3.9,
      "tiebreak_recent_n": 10,
      "tiebreak_recent_min": 8,
      "tiebreak_recent_diffs": 2,
      "tiebreak_hist_n": 10,
      "tiebreak_hist_min": 8,
      "tiebreak_hist_diffs": 3,
      "copy_placement": "below"
    },
    "latency_seen": {"runs": 57, "p95_median_ms": 135.0, "suggest_ms": 300, "over_limit": 0}
  },
  "server_now": "2026-12-02T06:49:29.235562Z"
}
```

**Example (a draft, asked by a student):**

```bash
curl -s -b student.txt "$HUB/api/challenges/spring-2027"
```

```
HTTP 404
{"error": "not_found"}
```

## PATCH `/api/challenges/{slug}`

**Who may call it:** Teacher (other roles: 403 `forbidden`). **Success:** HTTP 200.

Changes the description fields and the settings in one step. The step is all or nothing and is saved as one audit batch that the announcement composer can show and the audit page can revert (A-02, A-03). Send `row_version` as you read it; when somebody else saved first the answer is `changed_reload` (L-33). Send only the fields you change. A value equal to the stored one is not a change; when nothing changes the answer has an empty `diff` and the version stays.

**Path parameters**

- `slug` (string): the short name.

**Request body (JSON object)**

- `row_version` (integer, required; the number from the last read): optimistic lock.
- `title` (string, optional; 1-80 characters): title.
- `spec_md` (string, optional; at most 50000 characters): the description students read (Markdown).
- `classes` (array, optional; 1-100 items; each item is a string `key` or an object `{key, name}`; `key` is 1-40 characters of letters, digits, `.`, `_`, `-`, unique; `name` is cut to 60 characters. Not after the challenge left `draft` (I-17)): the object classes, in order; the position is the class id the miner must output.
- `mode` (string, optional; `individual` or `group`; not after the challenge left `draft` (GR-01)): how entrants compete.
- `visibility` (string, optional; `private` or `public`): public challenges use the tie-break rule and need public repositories (G-21).
- `repo_name` (string, optional; 1-100 characters: letters, digits, `.`, `_`, `-`; must start with a letter or digit): the Gogs repository every entrant keeps the model in.
- `verify_repo` (string, optional; same rule as `repo_name`): the repository that holds the `.verify` file.
- `start_at` (string or null, optional; an ISO 8601 time (any zone; stored as UTC); `null` or empty means "now"; only in `draft` (L-05)): when the challenge starts.
- `end_at` (string, optional; an ISO 8601 time; required (cannot be empty); in `ending`, `final_running` and `final_review` use `reopen` instead): when the challenge ends.
- `settings` (object, optional; keys and limits as in @tbl:settings): any of the settings; keys that are not listed are refused.

**Response fields**

- `challenge` (Challenge): the challenge after the change.
- `diff` (array): one item per changed key: `{key, before, after, sensitive}`. Items with `sensitive: true` are never shown in announcements (H-20).
- `warnings` (array of string): `["needs_calibration"]` when `cores` or `memory_mb` changed after the challenge left `draft`: timings are no longer comparable until **Calibrate** is run (L-20).

**Errors**

- 400 `missing_fields`: `row_version` is missing or not an integer (`fields: ["row_version"]`).
- 400 `unknown_fields`: a top-level key is not allowed (`fields` lists it).
- 400 `unknown_setting`: a key in `settings` does not exist (`key`).
- 400 `setting_type, setting_range, setting_choice, setting_bad, setting_weights_sum, setting_unknown_pillar`: a setting has the wrong type, is outside its range (`lo`, `hi`), is not one of the choices (`choices`), or is malformed. `key` names the setting.
- 400 `title_required, spec_too_long, classes_invalid, repo_name_invalid, time_invalid, end_required, setting_choice`: a description field is not valid.
- 400 `end_before_start, end_too_soon, min_evals_gt_window, group_size_invalid, theta_below_empty_model`: a cross-check failed (L-03, L-05, L-12, W-02, M-06). `theta_below_empty_model` also returns `minimum`.
- 403 `forbidden`: you are not a teacher.
- 404 `not_found`: no such challenge.
- 409 `changed_reload`: `row_version` is old; the answer has the current `row_version`. Read again and retry.
- 409 `challenge_closed`: the challenge is `finalized` or `archived`.
- 409 `frozen_after_open`: `classes`, `mode` or `start_at` after the challenge left `draft` (`key`).
- 409 `use_reopen`: `end_at` while the challenge is ending or in final review.

**Example (success):**

```bash
curl -s -X PATCH \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{
    "row_version": 1,
    "title": "Docs example challenge",
    "classes": [
      {"key": "apple", "name": "apple"},
      {"key": "banana", "name": "banana"},
      {"key": "orange", "name": "orange"}
    ],
    "end_at": "2026-12-20T16:00:00Z",
    "spec_md": "Find the fruit.",
    "settings": {"n_images": 5, "interval_min": 10}
  }' \
  "$HUB/api/challenges/docs-demo"
```

```
HTTP 200
{
  "challenge": {
    "id": 7,
    "slug": "docs-demo",
    "title": "Docs example challenge",
    "state": "draft",
    "mode": "individual",
    "visibility": "private",
    "repo_name": "tv-docs-demo",
    "verify_repo": "tv-verify",
    "start_at": null,
    "end_at": "2026-12-20T16:00:00.000000Z",
    "ended_at": null,
    "finalized_at": null,
    "spec_md": "Find the fruit.",
    "row_version": 2,
    "score_config_version": 1,
    "classes": [{"key": "apple", "name": "apple"}, …],
    "settings": {
      "pause_blocks_commits": true,
      "extend_on_pause": false,
      "interval_min": 10,
      "n_images": 5
      …
    },
    "latency_seen": null
  },
  "diff": [
    {
      "key": "title",
      "before": "Docs example",
      "after": "Docs example challenge",
      "sensitive": false
    }
    …
  ],
  "warnings": []
}
```

**Example (the same `row_version` again: someone saved first):**

```bash
curl -s -X PATCH \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"row_version":1,"title":"Again"}' \
  "$HUB/api/challenges/docs-demo"
```

```
HTTP 409
{"error": "changed_reload", "row_version": 2}
```

**Example (a value out of range):**

```bash
curl -s -X PATCH \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"row_version":2,"settings":{"n_images":99999}}' \
  "$HUB/api/challenges/docs-demo"
```

```
HTTP 400
{"error": "setting_range", "key": "n_images", "lo": 1, "hi": 2000}
```

## POST `/api/challenges/{slug}/duplicate`

**Who may call it:** Teacher. **Success:** HTTP 201.

Makes a new draft with the description, classes, mode, visibility, repository names and settings of this challenge (GR-01: this is how to change the mode). Dates, entrants, groups, image pools and evals are not copied.

**Path parameters**

- `slug` (string): the short name of the source challenge.

**Request body (JSON object)**

- `slug` (string, required; same rule as in create): short name of the copy.
- `title` (string, optional; 1-80 characters; default: the source title): title of the copy.

**Response fields**

- `challenge` (Challenge): the new draft.

**Errors**

- 400 `slug_invalid, title_required, missing_fields`: as in create.
- 409 `slug_taken`: the short name exists.
- 404 `not_found`: no such source challenge.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"slug":"fruit-copy","title":"Fruit Detect copy"}' \
  "$HUB/api/challenges/fruit-2026/duplicate"
```

```
HTTP 201
{
  "challenge": {
    "id": 8,
    "slug": "fruit-copy",
    "title": "Fruit Detect copy",
    "state": "draft",
    "mode": "individual",
    "visibility": "public",
    "repo_name": "tv-fruit-2026",
    "verify_repo": "tv-verify",
    "start_at": null,
    "end_at": null,
    "ended_at": null,
    "finalized_at": null,
    "spec_md": "## Task\nDetect **apples**, **bananas** and **oranges** in photos of …",
    "row_version": 1,
    "score_config_version": 1,
    "classes": [{"key": "apple", "name": "apple"}, …],
    "settings": {
      "pause_blocks_commits": true,
      "extend_on_pause": false,
      "interval_min": 10,
      "n_images": 24
      …
    },
    "latency_seen": null
  }
}
```

## GET `/api/challenges/{slug}/open-check`

**Who may call it:** Teacher. **Success:** HTTP 200.

What stops the challenge from opening and what is only advice (L-01). `problems` blocks `open`; `warnings` does not. Codes: `no_classes`, `no_end_time`, `no_repo_name`, `live_below_n`, `final_empty`, `pool_small`, `sandbox_not_ready`, `pools_unavailable`, `no_groups`, `group_size:<name>`, `no_leader:<name>` (blocking); `sample_small`, `live_small`, `final_small`, `class_missing_live`, `class_missing_final`, `cluster_split`, `near_dup_live_final`, `contributor_conflict`, `pool_unusable`, `no_baseline` (advice).

**Path parameters**

- `slug` (string): the short name.

**Response fields**

- `problems` (array of string): blocking codes.
- `warnings` (array of string): advice codes.
- `details` (object): for pool codes the numbers behind them, for example `{"live_below_n": {"have": 0, "need": 5}}`; lists are cut (classes to 8 names; clusters, pairs and images only a count `n`).

**Example (a draft without images):**

```bash
curl -s -b teacher.txt "$HUB/api/challenges/docs-demo/open-check"
```

```
HTTP 200
{
  "problems": ["live_below_n", "final_empty"],
  "warnings": ["sample_small", "no_baseline"],
  "details": {
    "live_below_n": {"have": 0, "need": 5},
    "final_empty": {"have": 0, "need": 1},
    "sample_small": {"have": 0, "need": 10}
  }
}
```

**Example (after the automatic split):**

```bash
curl -s -b teacher.txt "$HUB/api/challenges/docs-demo/open-check"
```

```
HTTP 200
{
  "problems": ["live_below_n", "final_empty"],
  "warnings": ["sample_small", "no_baseline"],
  "details": {
    "live_below_n": {"have": 0, "need": 5},
    "final_empty": {"have": 0, "need": 1},
    "sample_small": {"have": 0, "need": 10}
  }
}
```

## GET `/api/challenges/{slug}/announcement-draft`

**Who may call it:** Teacher. **Success:** HTTP 200.

The settings changes that were saved but not yet announced and are not sensitive; the composer turns them into a message (H-19 to H-21).

**Path parameters**

- `slug` (string): the short name.

**Response fields**

- `items` (array): `{audit_id, key, before, after, at, by}` for each changed key; `at` is UTC and `by` is the nickname of the teacher.

**Example:**

```bash
curl -s -b teacher.txt "$HUB/api/challenges/night-league/announcement-draft"
```

```
HTTP 200
{
  "items": [
    {
      "audit_id": 349,
      "key": "classes",
      "before": [],
      "after": [{"key": "apple", "name": "apple"}, …],
      "at": "2026-12-01T09:42:14.916067Z",
      "by": "MsRivera"
    }
    …
  ]
}
```

## POST `/api/challenges/{slug}/announce`

**Who may call it:** Teacher. **Success:** HTTP 200.

Posts the composed text to the `#announcements` channel as the teacher and marks the listed audit rows as announced. Cancelling the composer sends nothing; the audit rows stay open (H-19).

**Path parameters**

- `slug` (string): the short name.

**Request body (JSON object)**

- `text` (string, required; 1-4000 characters after trimming): the message.
- `audit_ids` (array of integer, optional; ids from `announcement-draft`; ids that do not belong to this challenge or cannot be reverted are ignored): the changes this message announces.
- `channel` (string, optional; accepted but not used): -

**Response fields**

- `message_id` (integer): id of the new message.

**Errors**

- 400 `missing_fields`: `text` is missing.
- 400 `message_length`: the text is empty or longer than 4000 characters.
- 403 `channel_frozen`: the announcements channel is archived.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{
    "text": "Night League: the eval interval is now 20 minutes (was 15).",
    "audit_ids": [349, 350, 351, 352, 353, 354, …]
  }' \
  "$HUB/api/challenges/night-league/announce"
```

```
HTTP 200
{"message_id": 18}
```

## POST `/api/challenges/{slug}/pools/auto-split`

**Who may call it:** Teacher. **Success:** HTTP 200.

Puts reviewed images into the sample, live and final pools of a draft or scheduled challenge: sample 10 images (or a quarter of all, if fewer), final about one third, the rest live. Clusters of near-identical photos always move together (L-37), images that may not be final (used, revealed, validator photos) stay out of final (L-38), every class keeps an image in live (L-39), the same input gives the same split (L-40), images already in a pool stay where they are (L-41). The usual pool guards apply (see `pool_guard`).

**Path parameters**

- `slug` (string): the short name.

**Request body (JSON object)**

- `image_ids` (array of integer, required; 1-20000 distinct image ids): candidate images. Ids come from `GET /api/library/ids`.
- `sample` (integer, optional; 0-1000; default `10`): size of the sample pool.
- `final_fraction` (number, optional; 0-0.9; default `0.33`): share of the images for the final pool.

**Response fields**

- `counts` (object): `{sample, live, final}`: images now placed in each pool by this call.
- `skipped` (array): `{image_id, reason}` for each image left out: `not_found`, `not_reviewed`, `contributor_conflict`, `already_in_pool`, `cluster_in_two_pools`, `cluster_final_blocked` or a guard code.
- `kept_out_of_final` (integer): how many free images may not go to final.
- `warnings` (array): the pool warnings (`code`, `severity`, numbers) as in `GET /api/gt/pools/{cid}`.

**Errors**

- 400 `bad_request`: `image_ids`, `sample` or `final_fraction` is out of range.
- 404 `not_found`: no such challenge.
- 409 `not_draft`: the challenge is not `draft` or `scheduled` (L-36).
- 409 `final_locked`: the final pool is locked.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{
    "image_ids": [286, 285, 284, 283, 281, 280, …]
  }' \
  "$HUB/api/challenges/docs-demo/pools/auto-split"
```

```
HTTP 200
{
  "counts": {"sample": 10, "live": 30, "final": 20},
  "skipped": [],
  "kept_out_of_final": 40,
  "warnings": [
    {"code": "final_small", "severity": "warn", "have": 20, "need": 150}
  ]
}
```

## POST `/api/challenges/{slug}/open`

**Who may call it:** Teacher. **Success:** HTTP 200.

Opens a draft challenge. The sample images become public. If `start_at` lies in the future the state becomes `scheduled` and the hub opens it at that time; otherwise it becomes `open` now and `start_at` is set to now (L-02). Nothing is opened while `open-check` lists a problem.

**Path parameters**

- `slug` (string): the short name.

**Request body:** none (send nothing, or `{}`).

**Response fields**

- `challenge` (Challenge): the challenge in its new state.

**Errors**

- 409 `cannot_open`: blocking problems; the answer has `problems` (the same codes as `open-check`).
- 409 `bad_transition`: the challenge is not a draft (`frm`, `to`).

**Example (a draft that is not ready):**

```bash
curl -s -X POST -b teacher.txt -H 'X-CHUB: 1' "$HUB/api/challenges/spring-2027/open"
```

```
HTTP 409
{
  "error": "cannot_open",
  "problems": ["live_below_n", "final_empty"]
}
```

**Example (a ready draft):**

```bash
curl -s -X POST -b teacher.txt -H 'X-CHUB: 1' "$HUB/api/challenges/docs-demo/open"
```

```
HTTP 200
{
  "challenge": {
    "id": 7,
    "slug": "docs-demo",
    "title": "Docs example challenge",
    "state": "open",
    "mode": "individual",
    "visibility": "private",
    "repo_name": "tv-docs-demo",
    "verify_repo": "tv-verify",
    "start_at": "2026-12-02T06:49:29.625477Z",
    "end_at": "2026-12-20T16:00:00.000000Z",
    "ended_at": null,
    "finalized_at": null,
    "spec_md": "Find the fruit.",
    "row_version": 3,
    "score_config_version": 1,
    "classes": [{"key": "apple", "name": "apple"}, …],
    "settings": {
      "pause_blocks_commits": true,
      "extend_on_pause": false,
      "interval_min": 10,
      "n_images": 5
      …
    },
    "latency_seen": null
  }
}
```

## POST `/api/challenges/{slug}/pause`

**Who may call it:** Teacher. **Success:** HTTP 200.

Pauses an open challenge: no new evals start. Whether commits stay open is the setting `pause_blocks_commits` (L-09).

**Path parameters**

- `slug` (string): the short name.

**Request body:** none (send nothing, or `{}`).

**Response fields**

- `challenge` (Challenge): the paused challenge.

**Errors**

- 409 `bad_transition`: the challenge is not `open`.

**Example:**

```bash
curl -s -X POST -b teacher.txt -H 'X-CHUB: 1' "$HUB/api/challenges/docs-demo/pause"
```

```
HTTP 200
{
  "challenge": {
    "id": 7,
    "slug": "docs-demo",
    "title": "Docs example challenge",
    "state": "paused",
    "mode": "individual",
    "visibility": "private",
    "repo_name": "tv-docs-demo",
    "verify_repo": "tv-verify",
    "start_at": "2026-12-02T06:49:29.625477Z",
    "end_at": "2026-12-20T16:00:00.000000Z",
    "ended_at": null,
    "finalized_at": null,
    "spec_md": "Find the fruit.",
    "row_version": 4,
    "score_config_version": 1,
    "classes": [{"key": "apple", "name": "apple"}, …],
    "settings": {
      "pause_blocks_commits": true,
      "extend_on_pause": false,
      "interval_min": 10,
      "n_images": 5
      …
    },
    "latency_seen": null
  }
}
```

## POST `/api/challenges/{slug}/resume`

**Who may call it:** Teacher. **Success:** HTTP 200.

Resumes a paused challenge. The eval slots restart from now (no burst of missed evals, L-08). With `extend_on_pause` the paused time is added to `end_at`.

**Path parameters**

- `slug` (string): the short name.

**Request body:** none (send nothing, or `{}`).

**Response fields**

- `challenge` (Challenge): the open challenge.

**Errors**

- 409 `bad_transition`: the challenge is not `paused`.

**Example:**

```bash
curl -s -X POST -b teacher.txt -H 'X-CHUB: 1' "$HUB/api/challenges/docs-demo/resume"
```

```
HTTP 200
{
  "challenge": {
    "id": 7,
    "slug": "docs-demo",
    "title": "Docs example challenge",
    "state": "open",
    "mode": "individual",
    "visibility": "private",
    "repo_name": "tv-docs-demo",
    "verify_repo": "tv-verify",
    "start_at": "2026-12-02T06:49:29.625477Z",
    "end_at": "2026-12-20T16:00:00.000000Z",
    "ended_at": null,
    "finalized_at": null,
    "spec_md": "Find the fruit.",
    "row_version": 5,
    "score_config_version": 1,
    "classes": [{"key": "apple", "name": "apple"}, …],
    "settings": {
      "pause_blocks_commits": true,
      "extend_on_pause": false,
      "interval_min": 10,
      "n_images": 5
      …
    },
    "latency_seen": null
  }
}
```

## POST `/api/challenges/{slug}/draft`

**Who may call it:** Teacher. **Success:** HTTP 200.

Moves a `scheduled` or `open` challenge back to `draft`, only while nobody committed anything (L-34).

**Path parameters**

- `slug` (string): the short name.

**Request body:** none (send nothing, or `{}`).

**Response fields**

- `challenge` (Challenge): the draft.

**Errors**

- 409 `has_commits`: at least one commit exists.
- 409 `bad_transition`: the state is not `scheduled` or `open`.

**Example:**

```bash
curl -s -X POST -b teacher.txt -H 'X-CHUB: 1' "$HUB/api/challenges/docs-demo/draft"
```

```
HTTP 200
{
  "challenge": {
    "id": 7,
    "slug": "docs-demo",
    "title": "Docs example challenge",
    "state": "draft",
    "mode": "individual",
    "visibility": "private",
    "repo_name": "tv-docs-demo",
    "verify_repo": "tv-verify",
    "start_at": "2026-12-02T06:49:29.625477Z",
    "end_at": "2026-12-20T16:00:00.000000Z",
    "ended_at": null,
    "finalized_at": null,
    "spec_md": "Find the fruit.",
    "row_version": 6,
    "score_config_version": 1,
    "classes": [{"key": "apple", "name": "apple"}, …],
    "settings": {
      "pause_blocks_commits": true,
      "extend_on_pause": false,
      "interval_min": 10,
      "n_images": 5
      …
    },
    "latency_seen": null
  }
}
```

## POST `/api/challenges/{slug}/stop`

**Who may call it:** Teacher. **Success:** HTTP 200.

Stops a running challenge now: `end_at` and `ended_at` become the current time, the state becomes `ending` and the hub then runs the final eval (L-10). The teacher must type the short name (A-04).

**Path parameters**

- `slug` (string): the short name.

**Request body (JSON object)**

- `reason` (string, required; not empty): why it is stopped (audited).
- `confirm` (string, required; must equal the short name): the typed confirmation.

**Response fields**

- `challenge` (Challenge): the challenge in state `ending`.

**Errors**

- 400 `missing_fields`: `reason` or `confirm` is missing or empty.
- 400 `confirm_slug`: `confirm` is not the short name.
- 409 `bad_transition`: the state is not `open`, `paused` or `scheduled`.

**Example (wrong confirmation):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"reason":"Docs example","confirm":"wrong"}' \
  "$HUB/api/challenges/docs-demo/stop"
```

```
HTTP 400
{"error": "confirm_slug"}
```

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"reason": "Stopped to try the final run", "confirm": "docs-demo"}' \
  "$HUB/api/challenges/docs-demo/stop"
```

```
HTTP 200
{
  "challenge": {
    "id": 7,
    "slug": "docs-demo",
    "title": "Docs example challenge",
    "state": "ending",
    "mode": "individual",
    "visibility": "private",
    "repo_name": "tv-docs-demo",
    "verify_repo": "tv-verify",
    "start_at": "2026-12-02T06:49:29.781380Z",
    "end_at": "2026-12-02T06:49:29.814609Z",
    "ended_at": "2026-12-02T06:49:29.814609Z",
    "finalized_at": null,
    "spec_md": "Find the fruit.",
    "row_version": 8,
    "score_config_version": 1,
    "classes": [{"key": "apple", "name": "apple"}, …],
    "settings": {
      "pause_blocks_commits": true,
      "extend_on_pause": false,
      "interval_min": 10,
      "n_images": 5
      …
    },
    "latency_seen": null
  }
}
```

## POST `/api/challenges/{slug}/reopen`

**Who may call it:** Teacher. **Success:** HTTP 200.

Takes a challenge that ended back to `open` with a new end time (L-13, L-14). From `finalized` it passes through `final_review` first. The earlier final eval is marked superseded and its commits become `active` again. Everything is checked before anything changes; a refused re-open leaves a finalized challenge finalized (F-15).

**Path parameters**

- `slug` (string): the short name.

**Request body (JSON object)**

- `end_at` (string, required; an ISO 8601 time later than now plus one eval interval): the new end.
- `reason` (string, required; not empty): why (audited).
- `confirm` (string, required; must equal the short name): the typed confirmation.

**Response fields**

- `challenge` (Challenge): the open challenge.

**Errors**

- 400 `missing_fields, confirm_slug`: as in stop.
- 400 `end_too_soon`: the new end is not later than now plus the interval.
- 409 `bad_transition`: the state is not `ending`, `final_running`, `final_review` or `finalized`.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{
    "end_at": "2026-12-05T06:49:29Z",
    "reason": "Class asked for more time",
    "confirm": "docs-demo"
  }' \
  "$HUB/api/challenges/docs-demo/reopen"
```

```
HTTP 200
{
  "challenge": {
    "id": 7,
    "slug": "docs-demo",
    "title": "Docs example challenge",
    "state": "open",
    "mode": "individual",
    "visibility": "private",
    "repo_name": "tv-docs-demo",
    "verify_repo": "tv-verify",
    "start_at": "2026-12-02T06:49:29.781380Z",
    "end_at": "2026-12-05T06:49:29.000000Z",
    "ended_at": null,
    "finalized_at": null,
    "spec_md": "Find the fruit.",
    "row_version": 9,
    "score_config_version": 1,
    "classes": [{"key": "apple", "name": "apple"}, …],
    "settings": {
      "pause_blocks_commits": true,
      "extend_on_pause": false,
      "interval_min": 10,
      "n_images": 5
      …
    },
    "latency_seen": null
  }
}
```

## POST `/api/challenges/{slug}/finalize`

**Who may call it:** Teacher. **Success:** HTTP 200.

Publishes the final ranking: `final_review` becomes `finalized`. When the setting `reveal_final_after` is on, the final images become revealed (F-19). On a challenge that is already finalized the call changes nothing and returns it (F-13). The teacher must type the short name.

**Path parameters**

- `slug` (string): the short name.

**Request body (JSON object)**

- `confirm` (string, required; must equal the short name): the typed confirmation.

**Response fields**

- `challenge` (Challenge): the finalized challenge.

**Errors**

- 400 `missing_fields, confirm_slug`: `confirm` is missing or wrong.
- 409 `final_pending`: final runs are still queued or running (F-14).
- 409 `final_server_fault`: some final runs failed because of the server; the field `n` counts them. Re-run them or exclude those entrants first (F-08).
- 409 `bad_transition`: the state is not `final_review`.

**Example (a challenge that is still open):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"confirm":"fruit-2026"}' \
  "$HUB/api/challenges/fruit-2026/finalize"
```

```
HTTP 409
{"error": "bad_transition", "frm": "open", "to": "finalized"}
```

**Example (already finalized: no change):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"confirm":"starter-round"}' \
  "$HUB/api/challenges/starter-round/finalize"
```

```
HTTP 200
{
  "challenge": {
    "id": 2,
    "slug": "starter-round",
    "title": "Starter Round (groups)",
    "state": "finalized",
    "mode": "group",
    "visibility": "private",
    "repo_name": "tv-starter-round",
    "verify_repo": "tv-verify",
    "start_at": "2026-12-01T09:40:14.916067Z",
    "end_at": "2026-12-01T12:40:14.916067Z",
    "ended_at": "2026-12-01T12:40:14.916067Z",
    "finalized_at": "2026-12-01T15:34:16.916067Z",
    "spec_md": "## Warm-up round for teams\nSame fruit as Fruit Detect: 0 apple, 1 ba…",
    "row_version": 7,
    "score_config_version": 1,
    "classes": [{"key": "apple", "name": "apple"}, …],
    "settings": {
      "pause_blocks_commits": true,
      "extend_on_pause": false,
      "interval_min": 15,
      "n_images": 12
      …
    },
    "latency_seen": {"runs": 12, "p95_median_ms": 132.8, "suggest_ms": 300, "over_limit": 0}
  }
}
```

## POST `/api/challenges/{slug}/archive`

**Who may call it:** Teacher. **Success:** HTTP 200.

Moves a finalized challenge to `archived`: it stays readable and nothing changes any more.

**Path parameters**

- `slug` (string): the short name.

**Request body:** none (send nothing, or `{}`).

**Response fields**

- `challenge` (Challenge): the archived challenge.

**Errors**

- 409 `bad_transition`: the challenge is not `finalized`.

**Example:**

```bash
curl -s -X POST -b teacher.txt -H 'X-CHUB: 1' "$HUB/api/challenges/starter-round/archive"
```

```
HTTP 200
{
  "challenge": {
    "id": 2,
    "slug": "starter-round",
    "title": "Starter Round (groups)",
    "state": "archived",
    "mode": "group",
    "visibility": "private",
    "repo_name": "tv-starter-round",
    "verify_repo": "tv-verify",
    "start_at": "2026-12-01T09:40:14.916067Z",
    "end_at": "2026-12-01T12:40:14.916067Z",
    "ended_at": "2026-12-01T12:40:14.916067Z",
    "finalized_at": "2026-12-01T15:34:16.916067Z",
    "spec_md": "## Warm-up round for teams\nSame fruit as Fruit Detect: 0 apple, 1 ba…",
    "row_version": 8,
    "score_config_version": 1,
    "classes": [{"key": "apple", "name": "apple"}, …],
    "settings": {
      "pause_blocks_commits": true,
      "extend_on_pause": false,
      "interval_min": 15,
      "n_images": 12
      …
    },
    "latency_seen": {"runs": 12, "p95_median_ms": 132.8, "suggest_ms": 300, "over_limit": 0}
  }
}
```

# Entrants: joining and leaving {#sec:api-entrants}

Routes of `hub/api/entrants.py`. An entrant is one student (individual mode) or one group (group mode) in one challenge; baselines and the teacher's test entry are entrants too and are never ranked (E-01 to E-11, B-13). Students join themselves; the teacher can add, withdraw or ban them.

The `entrant` object returned by `join`, `add`, `test-entry` and `status` is the stored row: `id`, `challenge_id`, `kind` (`user`, `group` or `baseline`), `user_id`, `group_id`, `baseline_name`, `status` (`active`, `withdrawn`, `banned`, `frozen` or `test`), `status_reason`, `joined_at`, `repo_owner_id`, `repo_owner_name`, `repo_id`, `repo_name`, `repo_state` (`unknown`, `ok`, `missing`, `no_access`, `broken` or `wrong_visibility`), `repo_private` and `default_branch`. The `entrant` in `me`, `entrants` and the evals routes is the display form of @tbl:obj-entrant.

## POST `/api/challenges/{slug}/join`

**Who may call it:** A student whose Gogs link is verified (other roles get `students_only`). **Success:** HTTP 201.

The student joins an individual challenge (E-01 to E-04, E-09). The entrant keeps the student's Gogs name and the challenge repository name. Joining is possible while the challenge is `draft`, `scheduled`, `open` or `paused` (a student cannot see a draft, so in practice from `scheduled` on).

**Path parameters**

- `slug` (string): the short name.

**Request body:** none (send nothing, or `{}`).

**Response fields**

- `entrant` (Entrant row): the new entrant (see above).

**Errors**

- 404 `not_found`: no such challenge, or a draft.
- 403 `students_only`: the caller is not an active student.
- 409 `group_mode_join_via_group`: the challenge is in group mode: students join through a group.
- 409 `challenge_not_joinable`: the challenge is `ending` or later.
- 403 `join_closed`: the setting `join_open` is off (E-03).
- 403 `join_filter`: the student's year or class is not in `join_filter`; the answer has `filter` (E-02).
- 403 `was_validator_here`: the person had validator access while this challenge was not a draft (P-25).
- 409 `gogs_not_verified`: the Gogs link is not verified.
- 409 `already_joined`: the student has an entrant here.

**Example:**

```bash
curl -s -X POST -b student.txt -H 'X-CHUB: 1' "$HUB/api/challenges/night-league/join"
```

```
HTTP 201
{
  "entrant": {
    "id": 34, "challenge_id": 3, "kind": "user", "user_id": 39, "group_id": null,
    "baseline_name": null, "status": "active",
    "joined_at": "2026-12-02T06:49:29.971029Z", "status_reason": "",
    "repo_owner_id": 500039, "repo_owner_name": "hiro", "repo_id": null,
    "repo_name": "tv-night-league", "repo_state": "unknown", "repo_private": null,
    "default_branch": ""
  }
}
```

**Example (joining again):**

```bash
curl -s -X POST -b student.txt -H 'X-CHUB: 1' "$HUB/api/challenges/night-league/join"
```

```
HTTP 409
{"error": "already_joined"}
```

**Example (a group challenge):**

```bash
curl -s -X POST -b student.txt -H 'X-CHUB: 1' "$HUB/api/challenges/team-vision/join"
```

```
HTTP 409
{"error": "group_mode_join_via_group"}
```

## POST `/api/challenges/{slug}/leave`

**Who may call it:** A student in an individual challenge. **Success:** HTTP 200.

A student leaves before the first commit (E-06). After a commit that was not rejected or failed to download, only the teacher can remove the entry (`POST /api/entrants/{eid}/status`). Leaving deletes the entrant row.

**Path parameters**

- `slug` (string): the short name.

**Request body:** none (send nothing, or `{}`).

**Response fields**

- `ok` (boolean): `true`.

**Errors**

- 404 `not_found`: the caller has no own entrant here (group members cannot leave this way).
- 403 `ask_teacher_to_leave`: a commit exists.

**Example:**

```bash
curl -s -X POST -b student.txt -H 'X-CHUB: 1' "$HUB/api/challenges/night-league/leave"
```

```
HTTP 200
{"ok": true}
```

## GET `/api/challenges/{slug}/me`

**Who may call it:** Any active user. **Success:** HTTP 200.

The caller's own entrant in this challenge, own or the group's, and the caller's place in it. It drives the student's challenge page.

**Path parameters**

- `slug` (string): the short name.

**Response fields**

- `entrant` (Entrant display or null): `{id, kind, name, avatar, repo, members, status, repo_state, status_reason}`; `null` when the caller is not an entrant. `repo` is the Gogs path `owner/repo`.
- `group` (object or null): in group mode `{id, name, status, org_name, org_state, leader_user_id}`.
- `is_leader` (boolean): `true` when the caller is the group's leader.

**Errors**

- 404 `not_found`: no such challenge, or a draft for a non-teacher.

**Example:**

```bash
curl -s -b student.txt "$HUB/api/challenges/night-league/me"
```

```
HTTP 200
{"entrant": null, "group": null, "is_leader": false}
```

**Example (a student in group mode who has no group):**

```bash
curl -s -b student.txt "$HUB/api/challenges/team-vision/me"
```

```
HTTP 200
{"entrant": null, "group": null, "is_leader": false}
```

## GET `/api/challenges/{slug}/entrants`

**Who may call it:** Teacher or validator. **Success:** HTTP 200.

All entrants of the challenge, including withdrawn, banned, frozen, test and baseline entries.

**Path parameters**

- `slug` (string): the short name.

**Response fields**

- `entrants` (array): each item is the display form `{id, kind, name, avatar, repo, members}` plus `status`, `status_reason`, `repo_state`, `joined_at` and `filter_mismatch` (`true` when a member no longer fits the join filter, which was changed after the join; the member stays, E-05).

**Errors**

- 404 `not_found`: the caller is a student, or the challenge does not exist.

**Example:**

```bash
curl -s -b teacher.txt "$HUB/api/challenges/night-league/entrants"
```

```
HTTP 200
{
  "entrants": [
    {
      "id": 29,
      "kind": "user",
      "name": "Priya",
      "avatar": "/api/blob/avatar/22dc209d9161d3bacc0fa8b9cb72c78a89b5fc03b98acf2e95…",
      "repo": "priya/tv-night-league",
      "members": [],
      "status": "active",
      "status_reason": "",
      "repo_state": "unknown",
      "joined_at": "2026-12-01T12:43:02.916067Z",
      "filter_mismatch": false
    }
    …
  ]
}
```

## POST `/api/challenges/{slug}/entrants`

**Who may call it:** Teacher. **Success:** HTTP 201.

Adds a student to an individual challenge by hand, even when joining is closed or the filter does not fit. A withdrawn student is made `active` again. The Gogs link and the validator rule still apply.

**Path parameters**

- `slug` (string): the short name.

**Request body (JSON object)**

- `user_id` (integer, required; an existing user id): the student to add.

**Response fields**

- `entrant` (Entrant row): the entrant.

**Errors**

- 404 `not_found`: no such user or challenge.
- 403 `students_only`: the person is not an active student.
- 409 `gogs_not_verified`: the student has no verified Gogs link.
- 409 `already_joined`: the student is already an entrant (and not withdrawn).
- 409 `group_mode_join_via_group, challenge_not_joinable`: see `join`.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"user_id":39}' \
  "$HUB/api/challenges/night-league/entrants"
```

```
HTTP 201
{
  "entrant": {
    "id": 34, "challenge_id": 3, "kind": "user", "user_id": 39, "group_id": null,
    "baseline_name": null, "status": "active",
    "joined_at": "2026-12-02T06:49:30.018983Z", "status_reason": "",
    "repo_owner_id": 500039, "repo_owner_name": "hiro", "repo_id": null,
    "repo_name": "tv-night-league", "repo_state": "unknown", "repo_private": null,
    "default_branch": ""
  }
}
```

## POST `/api/challenges/{slug}/test-entry`

**Who may call it:** Teacher. **Success:** HTTP 201.

Adds the teacher's own test entry: it runs in every eval, is hidden from students, never ranked and ignored for the first-seen rule (E-10). One per teacher and challenge.

**Path parameters**

- `slug` (string): the short name.

**Request body:** none (send nothing, or `{}`).

**Response fields**

- `entrant` (Entrant row): the entrant with `status` `test`.

**Errors**

- 409 `gogs_not_verified`: the teacher's Gogs link is not verified.
- 500 `server_error`: the teacher already has an entrant in this challenge (the unique key refuses a second one; the hub does not check first).

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  "$HUB/api/challenges/night-league/test-entry"
```

```
HTTP 201
{
  "entrant": {
    "id": 35, "challenge_id": 3, "kind": "user", "user_id": 1, "group_id": null,
    "baseline_name": null, "status": "test", "joined_at": "2026-12-02T06:49:30.027707Z",
    "status_reason": "", "repo_owner_id": 599999, "repo_owner_name": "msrivera",
    "repo_id": null, "repo_name": "tv-night-league", "repo_state": "unknown",
    "repo_private": null, "default_branch": ""
  }
}
```

**Example (a second call):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  "$HUB/api/challenges/night-league/test-entry"
```

```
HTTP 500
{"error": "server_error"}
```

## POST `/api/entrants/{eid}/status`

**Who may call it:** Teacher. **Success:** HTTP 200.

Withdraws, bans or re-activates an entrant (E-11, W-08, C-16). Withdrawing or banning ends the active commit, cancels commits that are still being checked, and removes the entrant from the board for students. Making an entrant `active` again brings back the model that the ban or withdrawal ended, unless a newer one is active, commits are closed or the challenge ended.

**Path parameters**

- `eid` (integer): the entrant id.

**Request body (JSON object)**

- `status` (string, required; `active`, `withdrawn` or `banned`): the new status.
- `reason` (string, optional; required (not empty) unless `status` is `active`): why (audited, shown to the entrant).

**Response fields**

- `entrant` (Entrant row): the entrant.

**Errors**

- 404 `not_found`: no such entrant.
- 400 `bad_request`: `status` is not one of the three values.
- 400 `reason_required`: `withdrawn` or `banned` without a reason.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"status": "banned", "reason": "Copied another student'\''s model"}' \
  "$HUB/api/entrants/34/status"
```

```
HTTP 200
{
  "entrant": {
    "id": 34, "challenge_id": 3, "kind": "user", "user_id": 39, "group_id": null,
    "baseline_name": null, "status": "banned",
    "joined_at": "2026-12-02T06:49:30.018983Z",
    "status_reason": "Copied another student's model", "repo_owner_id": 500039,
    "repo_owner_name": "hiro", "repo_id": null, "repo_name": "tv-night-league",
    "repo_state": "unknown", "repo_private": null, "default_branch": ""
  }
}
```

**Example (without a reason):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"status":"withdrawn"}' \
  "$HUB/api/entrants/34/status"
```

```
HTTP 400
{"error": "reason_required"}
```

# Groups {#sec:api-groups}

Routes of `hub/api/groups.py`: group mode only (GR-01 to GR-30). The teacher can make groups by hand, by an automatic balanced split, from a CSV or by copying another challenge's groups; students can propose groups when the setting `group_proposals` is on. Group data is visible to members, teachers and validators; everyone else gets `404` (GR-30).

The `group` object is described in @tbl:obj-group. Group names follow the nickname rules (2-20 characters, no spaces) and must be unique in the challenge; the error codes are `group_name_length`, `group_name_chars`, `group_name_script`, `group_name_reserved`, `group_name_invalid` and `group_name_taken`.

## GET `/api/challenges/{slug}/groups`

**Who may call it:** Any active user. **Success:** HTTP 200.

Groups of the challenge, ordered by name. A teacher or validator sees all; a student sees the approved ones and the ones he is a member of or invited to. The `members` list is filled for staff and for members only.

**Path parameters**

- `slug` (string): the short name.

**Response fields**

- `groups` (array of Group): see @tbl:obj-group.

**Errors**

- 404 `not_found`: no such challenge, or a draft for a non-teacher.

**Example:**

```bash
curl -s -b teacher.txt "$HUB/api/challenges/team-vision/groups"
```

```
HTTP 200
{
  "groups": [
    {
      "id": 6,
      "name": "Foxes",
      "status": "approved",
      "leader_user_id": 24,
      "org_name": "foxes-org",
      "org_state": "verified",
      "reject_reason": "",
      "avatar": null,
      "members": [
        {
          "user_id": 24,
          "nickname": "Felix",
          "state": "active",
          "joined_at": "2026-12-01T11:22:26.916067Z",
          "left_at": null
        }
        …
      ]
    }
    …
  ]
}
```

## POST `/api/challenges/{slug}/groups`

**Who may call it:** Teacher. **Success:** HTTP 201.

Creates an approved group directly. The group gets an entrant and a private chat channel (GR-24).

**Path parameters**

- `slug` (string): the short name.

**Request body (JSON object)**

- `name` (string, required; group name rules): the name.
- `members` (array of integer, required; `group_min` to `group_max` distinct ids of active students without a group here): the members.
- `leader` (integer, optional; one of `members`; default: the first member): the leader.

**Response fields**

- `group` (Group): the new group.

**Errors**

- 409 `not_group_mode`: the challenge is not in group mode.
- 409 `challenge_closed`: finalized or archived.
- 409 `group_size`: the member count is outside the limits (`min`, `max`).
- 409 `member_not_active, validators_cannot_join, already_in_group`: a member cannot be used; `user_id` names the person.
- 403 `was_validator_here`: a member had validator access to this challenge (P-25); `user_id` names the person.
- 409 `leader_not_member`: `leader` is not in `members`.
- 409 `group_name_taken`: the name exists in this challenge.
- 400 `group_name_length, group_name_chars, group_name_script, group_name_reserved`: the name is refused.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"name":"Eagles","members":[6,4],"leader":6}' \
  "$HUB/api/challenges/team-vision/groups"
```

```
HTTP 201
{
  "group": {
    "id": 10,
    "name": "Eagles",
    "status": "approved",
    "leader_user_id": 6,
    "org_name": "",
    "org_state": "unlinked",
    "reject_reason": "",
    "avatar": null,
    "members": [
      {
        "user_id": 6,
        "nickname": "Priya",
        "state": "active",
        "joined_at": "2026-12-02T06:49:30.074969Z",
        "left_at": null
      }
      …
    ]
  }
}
```

**Example (too few members):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"name":"Solo","members":[7]}' \
  "$HUB/api/challenges/team-vision/groups"
```

```
HTTP 409
{"error": "group_size", "min": 2, "max": 4}
```

## POST `/api/challenges/{slug}/groups/auto`

**Who may call it:** Teacher. **Success:** HTTP 200.

Balanced automatic groups from the verified, active students who have no group yet and fit the join filter. Students are sorted by year and class and dealt round-robin, so each group mixes classes and years; students are shuffled inside each class with the seed, so the same seed gives the same result (GR-05). Groups with fewer members than `group_min` are dropped and their members are listed as `left_over`. New groups are named `Team<n>`.

**Path parameters**

- `slug` (string): the short name.

**Request body (JSON object)**

- `size` (integer, required; between `group_min` and `group_max`): wanted group size.
- `seed` (integer, optional; default `1`): random seed.
- `preview` (boolean, optional; default `true`): `true` only shows the plan; `false` creates the groups.
- `rebuild` (boolean, optional; default `false`; only in `draft`): `true` first dissolves every existing group.

**Response fields**

- `groups` (array): the plan: one array of `{id, nickname}` per group.
- `left_over` (array): `{id, nickname}` of the students left without a group.
- `seed` (integer): the seed used (not present when nobody is left to group).

**Errors**

- 409 `not_group_mode, challenge_closed, group_size`: see create.
- 409 `rebuild_only_in_draft`: `rebuild` while the challenge is not a draft.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"size":3,"seed":7,"preview":true}' \
  "$HUB/api/challenges/team-vision/groups/auto"
```

```
HTTP 200
{
  "groups": [[{"id": 7, "nickname": "Omar"}, …], …],
  "left_over": [],
  "seed": 7
}
```

## POST `/api/challenges/{slug}/groups/import`

**Who may call it:** Teacher. **Success:** HTTP 200.

Creates groups from CSV text with the columns `group`, `login` and `leader` (`yes`, `y`, `1`, `true` or `leader` marks the leader). A UTF-8 byte-order mark is allowed. The import is all or nothing: when any row is wrong nothing is created and the answer lists every problem (GR-06). The HTTP status is 200 in both cases; read `ok`.

**Path parameters**

- `slug` (string): the short name.

**Request body (JSON object)**

- `csv` (string, required; at most 500000 characters are read): the CSV text with a header row.

**Response fields**

- `ok` (boolean): `true` when the groups were made.
- `groups` (array of integer): the new group ids (when `ok`).
- `errors` (array): when not `ok`: `{row, error}` with `error` one of `unknown_login`, `group_missing`, `duplicate_member`, `two_leaders`; `{group, error: "no_leader"}`; or an error from group creation such as `{error: "group_size", min, max}`. `row` counts lines of the file, the header being line 1.

**Errors**

- 409 `not_group_mode, challenge_closed`: see create.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"csv": "group,login,leader\nLions,minsu,yes\nLions,oma…"}' \
  "$HUB/api/challenges/team-vision/groups/import"
```

```
HTTP 200
{
  "ok": true,
  "groups": [11]
}
```

**Example (a row with an unknown login):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"csv":"group,login,leader\nTigers,nobody,yes\n"}' \
  "$HUB/api/challenges/team-vision/groups/import"
```

```
HTTP 200
{
  "ok": false,
  "errors": [{"row": 2, "error": "unknown_login"}]
}
```

## POST `/api/challenges/{slug}/groups/copy`

**Who may call it:** Teacher. **Success:** HTTP 200.

Copies the approved groups of another challenge (name, members, leader). A group whose members cannot be used here (for example one is already in a group) is skipped without an error.

**Path parameters**

- `slug` (string): the short name of the target challenge.

**Request body (JSON object)**

- `from` (string, required; the short name of an existing challenge): the source.

**Response fields**

- `created` (array of integer): ids of the groups made.

**Errors**

- 404 `not_found`: no such source challenge.
- 409 `not_group_mode, challenge_closed`: the target is not in group mode, or closed.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"from":"starter-round"}' \
  "$HUB/api/challenges/docs-group/groups/copy"
```

```
HTTP 200
{
  "created": [12, 13, 14, 15]
}
```

## POST `/api/challenges/{slug}/groups/propose`

**Who may call it:** Student. **Success:** HTTP 201.

A student proposes a group; he becomes the leader and the invited students are told by a notification (GR-07). The proposal waits as `proposed` until everybody invited has answered; then, if enough members said yes, it becomes `pending` for the teacher to decide. Only while `group_proposals` is on.

**Path parameters**

- `slug` (string): the short name.

**Request body (JSON object)**

- `name` (string, required; group name rules): the name.
- `invites` (array of integer, optional; at most `group_max - 1` ids of students without a group (see `classmates`)): the invited students.

**Response fields**

- `group` (Group): the new group (`status` `proposed`).

**Errors**

- 403 `proposals_off`: the setting `group_proposals` is off.
- 409 `gogs_not_verified`: the proposer's Gogs link is not verified.
- 409 `member_not_active, validators_cannot_join, already_in_group`: the proposer or an invitee cannot be used.
- 409 `group_size`: too many invitees (`min`, `max`).
- 409 `group_name_taken, 400 group_name_*`: the name is refused.
- 409 `not_group_mode, challenge_closed`: see create.

**Example:**

```bash
curl -s -X POST \
  -b student.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"name":"Rams","invites":[18]}' \
  "$HUB/api/challenges/team-vision/groups/propose"
```

```
HTTP 201
{
  "group": {
    "id": 16,
    "name": "Rams",
    "status": "proposed",
    "leader_user_id": 17,
    "org_name": "",
    "org_state": "unlinked",
    "reject_reason": "",
    "avatar": null,
    "members": [
      {
        "user_id": 17,
        "nickname": "Ravi",
        "state": "active",
        "joined_at": "2026-12-02T06:49:30.214311Z",
        "left_at": null
      }
      …
    ]
  }
}
```

## GET `/api/challenges/{slug}/classmates`

**Who may call it:** Any active user (meant for students). **Success:** HTTP 200.

The students a student may invite: active, Gogs verified, not in a group of this challenge, not the caller (GR-07).

**Path parameters**

- `slug` (string): the short name.

**Response fields**

- `students` (array): `{id, nickname, avatar}` ordered by nickname.

**Example:**

```bash
curl -s -b student.txt "$HUB/api/challenges/team-vision/classmates"
```

```
HTTP 200
{
  "students": [
    {
      "id": 10,
      "nickname": "Elena",
      "avatar": "/api/blob/avatar/f5cdfa4cd178bc3a99b0089693c007babef818d9f3d04bcdc5…"
    }
    …
  ]
}
```

## GET `/api/challenges/{slug}/ungrouped`

**Who may call it:** Teacher. **Success:** HTTP 200.

Active students without a group here (GR-04) and the names of approved groups that have fewer members than `group_min` (GR-03).

**Path parameters**

- `slug` (string): the short name.

**Response fields**

- `students` (array): `{id, nickname}` of every active student (verified or not) with no active group membership.
- `small_groups` (array of string): names of approved groups below the minimum.

**Example:**

```bash
curl -s -b teacher.txt "$HUB/api/challenges/team-vision/ungrouped"
```

```
HTTP 200
{
  "students": [{"id": 37, "nickname": "CarlosV"}, …],
  "small_groups": ["Otters"]
}
```

## POST `/api/groups/{gid}/invite-response`

**Who may call it:** Student (the invited one). **Success:** HTTP 200.

Accepts or declines an invitation. An invitation expires after 7 days (GR-07). When no invitation is open and enough members accepted, the proposal becomes `pending`.

**Path parameters**

- `gid` (integer): the group id.

**Request body (JSON object)**

- `accept` (boolean, required; `true` or `false`): the answer.

**Response fields**

- `group` (Group): the group after the answer.

**Errors**

- 404 `not_found`: no such group, or the caller has no open invitation.
- 409 `invite_expired`: the invitation is older than 7 days.

**Example:**

```bash
curl -s -X POST \
  -b student.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"accept":true}' \
  "$HUB/api/groups/16/invite-response"
```

```
HTTP 200
{
  "group": {
    "id": 16,
    "name": "Rams",
    "status": "pending",
    "leader_user_id": 17,
    "org_name": "",
    "org_state": "unlinked",
    "reject_reason": "",
    "avatar": null,
    "members": [
      {
        "user_id": 17,
        "nickname": "Ravi",
        "state": "active",
        "joined_at": "2026-12-02T06:49:30.214311Z",
        "left_at": null
      }
      …
    ]
  }
}
```

## POST `/api/groups/{gid}/decide`

**Who may call it:** Teacher. **Success:** HTTP 200.

Approves or rejects a proposal that is `proposed` or `pending`. Approving needs a member count between `group_min` and `group_max`; open invitations expire, and the group gets its entrant and chat channel. Rejecting sets the reason and puts every member back to "ungrouped" (GR-07, GR-08).

**Path parameters**

- `gid` (integer): the group id.

**Request body (JSON object)**

- `approve` (boolean, required; `true` or `false`): the decision.
- `reason` (string, optional; required (not empty) when `approve` is `false`; at most 300 characters are kept): shown to the proposer.

**Response fields**

- `group` (Group): the group (`status` `approved` or `rejected`).

**Errors**

- 409 `not_pending`: the group is already decided (the same answer is given for an unknown group id).
- 409 `group_size`: approving with too few or too many active members.
- 400 `reason_required`: rejecting without a reason.

**Example (approve a proposal):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"approve":true}' \
  "$HUB/api/groups/9/decide"
```

```
HTTP 200
{
  "group": {
    "id": 9,
    "name": "Pandas",
    "status": "approved",
    "leader_user_id": 3,
    "org_name": "team-9",
    "org_state": "verified",
    "reject_reason": "",
    "avatar": null,
    "members": [
      {
        "user_id": 3,
        "nickname": "Aiko",
        "state": "active",
        "joined_at": "2026-12-01T11:22:26.916067Z",
        "left_at": null
      }
      …
    ]
  }
}
```

**Example (reject a proposal):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"approve":false,"reason":"Please keep teams to one class."}' \
  "$HUB/api/groups/16/decide"
```

```
HTTP 200
{
  "group": {
    "id": 16, "name": "Rams", "status": "rejected", "leader_user_id": 17, "org_name": "",
    "org_state": "unlinked", "reject_reason": "Please keep teams to one class.",
    "avatar": null, "members": []
  }
}
```

## POST `/api/groups/{gid}/leader`

**Who may call it:** The group's leader (hands over), or a teacher (picks a leader). **Success:** HTTP 200.

Sets the leader (GR-10, GR-11). The new leader must be an active member. Every member is notified (`group_leader`).

**Path parameters**

- `gid` (integer): the group id.

**Request body (JSON object)**

- `user_id` (integer, required; an active member): the new leader.

**Response fields**

- `group` (Group): the group.

**Errors**

- 404 `not_found`: no such group, or the caller may not see it, or its status is `rejected` or `frozen`.
- 403 `leader_only`: the caller is a member but not the leader (and not a teacher).
- 409 `leader_not_member`: `user_id` is not an active member.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"user_id":12}' \
  "$HUB/api/groups/8/leader"
```

```
HTTP 200
{
  "group": {
    "id": 8,
    "name": "Otters",
    "status": "approved",
    "leader_user_id": 12,
    "org_name": "otters-org",
    "org_state": "verified",
    "reject_reason": "",
    "avatar": null,
    "members": [
      {
        "user_id": 12,
        "nickname": "Amara",
        "state": "active",
        "joined_at": "2026-12-01T11:22:26.916067Z",
        "left_at": null
      }
    ]
  }
}
```

## POST `/api/groups/{gid}/remove-member`

**Who may call it:** Teacher. **Success:** HTTP 200.

Removes a member (state `left`, with the date kept). When the leader is removed the group has no leader and commits are blocked until a leader is set (GR-11). When the last member leaves the group becomes `frozen` and so does its entrant (GR-14).

**Path parameters**

- `gid` (integer): the group id.

**Request body (JSON object)**

- `user_id` (integer, required; an active or invited member): the member.
- `reason` (string, optional): why (audited).

**Response fields**

- `group` (Group): the group.

**Errors**

- 404 `not_found`: no such group, or the person is not an active or invited member.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"user_id":22,"reason":"Left the school"}' \
  "$HUB/api/groups/5/remove-member"
```

```
HTTP 200
{
  "group": {
    "id": 5,
    "name": "Owls",
    "status": "approved",
    "leader_user_id": 21,
    "org_name": "owls-org",
    "org_state": "verified",
    "reject_reason": "",
    "avatar": null,
    "members": [
      {
        "user_id": 21,
        "nickname": "Chloe",
        "state": "active",
        "joined_at": "2026-12-01T11:22:26.916067Z",
        "left_at": null
      }
      …
    ]
  }
}
```

## POST `/api/groups/{gid}/move`

**Who may call it:** Teacher. **Success:** HTTP 200.

Moves a student from this group to another approved group of the same challenge; the membership dates are kept (GR-13).

**Path parameters**

- `gid` (integer): the group the student leaves.

**Request body (JSON object)**

- `user_id` (integer, required; an active member): the student.
- `to` (integer, required; an approved group of the same challenge): the target group id.

**Response fields**

- `group` (Group): the target group.

**Errors**

- 404 `not_found`: a group or the member is missing, the groups belong to different challenges, or the target is not approved.
- 409 `group_size`: the target would exceed `group_max`.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"user_id":26,"to":5}' \
  "$HUB/api/groups/6/move"
```

```
HTTP 200
{
  "group": {
    "id": 5,
    "name": "Owls",
    "status": "approved",
    "leader_user_id": 21,
    "org_name": "owls-org",
    "org_state": "verified",
    "reject_reason": "",
    "avatar": null,
    "members": [
      {
        "user_id": 21,
        "nickname": "Chloe",
        "state": "active",
        "joined_at": "2026-12-01T11:22:26.916067Z",
        "left_at": null
      }
      …
    ]
  }
}
```

## POST `/api/groups/{gid}/avatar`

**Who may call it:** The group's leader, or a teacher. **Success:** HTTP 200.

Sets the group's picture; same processing and limits as `POST /api/me/avatar` (GR-09).

**Path parameters**

- `gid` (integer): the group id.

**Request body (raw bytes, not JSON):** the picture file, up to 5 MB and 25 million pixels.

**Response fields**

- `avatar` (string): the picture address `/api/blob/avatar/<64 hex>`.

**Errors**

- 404 `not_found`: no such group, or the caller may not see it.
- 403 `leader_only`: the caller is a member but not the leader.
- 400 `avatar_type, avatar_too_large, avatar_broken`: the picture is refused.
- 413 `too_large`: the body is larger than 5 MB + 1 KB.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  --data-binary @group.png \
  "$HUB/api/groups/8/avatar"
```

```
HTTP 200
{"avatar": "/api/blob/avatar/fc4e005452492671b222e179ca1…"}
```

# Commits, repository check and jobs {#sec:api-commits}

Routes of `hub/api/commits.py`. A commit is the choice of one Gogs commit (a 40-character SHA) as the entrant's active model. The hub fetches the commit without a checkout, checks the files, and test-starts the miner in the sandbox before the commit becomes `active` (C-01 to C-41, G-10 to G-21, T-08). Commit work runs in the background: the answer comes at once, and the caller reads the result with `GET /api/commits/{cid}` or `GET /api/jobs/{jid}`. The `commit` object is described in @tbl:obj-commit.

A person's own entrant is found automatically: a student acts for his own entrant, or for his group's entrant in group mode, where only the leader may commit (GR-12). The commit states are `requested`, `fetching`, `checking`, `load_test` (in progress), `active`, `superseded`, `invalidated`, `withdrawn`, `final`, `rejected` and `fetch_failed`.

## GET `/api/challenges/{slug}/repo`

**Who may call it:** A student (or the teacher with a test entry) who is an entrant. **Success:** HTTP 200.

Reads the entrant's Gogs repository live: its branches with their newest commit, whether it is public or private, and today's commit count. The commit dialog uses it to list the commits to choose from (C-02, G-17 to G-21).

**Path parameters**

- `slug` (string): the short name.

**Response fields**

- `repo` (string): `owner/repository`.
- `private` (boolean): whether the repository is private in Gogs.
- `default_branch` (string): its default branch.
- `fork` (boolean): whether it is a fork.
- `visibility_problem` (string or null): `make_repo_public` (blocking: the challenge is public but the repository is private, G-21), `repo_is_public_warning` (the challenge is private but the repository is public) or `null`.
- `branches` (array): `{name, sha, message}`: every branch's newest commit (message cut to 200 characters).
- `daily_used` (integer): counted commits today (the day changes at local midnight of the site time zone).
- `daily_limit` (integer): the setting `commits_per_day`.

**Errors**

- 403 `not_enrolled, not_in_group`: the caller is not an entrant (group mode: `not_in_group`).
- 404 `repo_not_found`: the repository does not exist or the bot cannot read it; `repo` names it (G-10).
- 409 `repo_owner_changed, mirror_repo, repo_empty`: the repository was handed to another Gogs owner, is a mirror, or has no commits (G-14 to G-19).
- 503 `gogs_unreachable`: Gogs did not answer (`detail`).
- 503 `gogs_not_configured`: no Gogs address or token is stored.

**Example:**

```bash
curl -s -b student.txt "$HUB/api/challenges/fruit-2026/repo"
```

```
HTTP 200
{
  "repo": "aiko/tv-fruit-2026",
  "private": false,
  "default_branch": "master",
  "fork": false,
  "visibility_problem": null,
  "branches": [
    {
      "name": "master",
      "sha": "51f94fab161a5f9cf8c29936458c1a85555408f9",
      "message": "Train 80 epochs, export imgsz 640"
    }
    …
  ],
  "daily_used": 0,
  "daily_limit": 6
}
```

## GET `/api/challenges/{slug}/commits`

**Who may call it:** Any active user (students see their own; staff may choose an entrant). **Success:** HTTP 200.

The commit history of an entrant, newest first, at most 200.

**Path parameters**

- `slug` (string): the short name.

**Query parameters**

- `entrant` (integer; an entrant id; teachers and validators only; default: the caller's own entrant): whose history to read.

**Response fields**

- `commits` (array of Commit): see @tbl:obj-commit.

**Errors**

- 404 `not_found`: the caller has no entrant here, or the entrant belongs to another challenge.

**Example:**

```bash
curl -s -b student.txt "$HUB/api/challenges/fruit-2026/commits"
```

```
HTTP 200
{
  "commits": [
    {
      "id": 3,
      "sha": "51f94fab161a5f9cf8c29936458c1a85555408f9",
      "sha7": "51f94fa",
      "state": "active",
      "source": "gogs",
      "reason_code": "",
      "reason_detail": "",
      "requested_at": "2026-12-01T08:15:46.916067Z",
      "activated_at": "2026-12-01T08:15:46.916067Z",
      "ended_at": null,
      "counted": true,
      "files": [
        {
          "path": "miner.py",
          "sha256": "3ed83978baf9df92e592acb78201b8b4890b588d881a09b7744849396a916d9e",
          "size": 370
        }
        …
      ],
      "message": ""
    }
  ]
}
```

## POST `/api/challenges/{slug}/commits`

**Who may call it:** A student who is an entrant (group mode: the leader). **Success:** HTTP 202.

Asks for a commit. The call returns at once with the commit in state `requested`; a background job then downloads the commit, checks the files and rules, test-starts the miner on sample images, and makes the commit `active` (the earlier active commit becomes `superseded`) or `rejected` with a reason (C-02 to C-09). Sending the same `idem` twice returns the same commit (double click, C-04).

**Path parameters**

- `slug` (string): the short name.

**Request body (JSON object)**

- `sha` (string, required; 40 hexadecimal characters (the value is trimmed and lower-cased)): the Git commit to use.
- `idem` (string, required; up to 64 characters are used): a client-made key for this press, for example a random string made when the dialog opens.

**Response fields**

- `commit` (Commit): the new commit.

**Errors**

- 403 `students_only, not_enrolled, not_in_group, entrant_banned, entrant_withdrawn, entrant_frozen, leader_only`: the caller may not commit (`leader_only` names the leader in `leader`).
- 409 `paused_commits_closed`: paused with `pause_blocks_commits` on (C-12).
- 409 `challenge_not_open`: the state is not `open`, `paused` or `scheduled` (`state`); 409 `challenge_ended` after `end_at`.
- 409 `group_no_leader, org_not_verified, gogs_not_verified`: group has no leader, its Gogs organization is not verified, or the student's link is not verified.
- 503 `gogs_unreachable, gogs_token_rejected, gogs_forbidden, gogs_not_configured`: the Gogs connection is down or refused (G-24 to G-26).
- 400 `sha_invalid`: not a 40-character hex SHA.
- 409 `already_active`: this SHA is the active model (C-05).
- 429 `daily_limit`: the day's commits are used (`limit`, C-08).
- 429 `too_many_failures`: 20 failed commits in 24 hours (C-09).
- 429 `cooldown`: the last commit failed less than 60 seconds ago (`seconds`: 60).
- 409 `commit_in_progress`: another commit of this entrant is still being checked (C-04).

**Example:**

```bash
curl -s -X POST \
  -b student.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"sha": "79b0b115b2f52fde70d4b3291d108da0625b568e", "idem": "f3a9c1d2-docs"}' \
  "$HUB/api/challenges/fruit-2026/commits"
```

```
HTTP 202
{
  "commit": {
    "id": 35, "sha": "79b0b115b2f52fde70d4b3291d108da0625b568e", "sha7": "79b0b11",
    "state": "requested", "source": "gogs", "reason_code": "", "reason_detail": "",
    "requested_at": "2026-12-02T06:49:30.416440Z", "activated_at": null,
    "ended_at": null, "counted": false, "files": [], "message": ""
  }
}
```

**Example (a SHA that is too short):**

```bash
curl -s -X POST \
  -b student.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"sha":"1234","idem":"x"}' \
  "$HUB/api/challenges/fruit-2026/commits"
```

```
HTTP 400
{"error": "sha_invalid"}
```

## GET `/api/commits/{cid}`

**Who may call it:** The entrant's members, teachers and validators. **Success:** HTTP 200.

One commit; poll it until the state is `active`, `rejected` or `fetch_failed`. A rejected commit has `reason_code` (a text key, for example `fetch_miner_missing` or `load_bad_output`) and `reason_detail`; the texts are in @tbl:error-codes.

**Path parameters**

- `cid` (integer): the commit id.

**Response fields**

- `commit` (Commit): the commit.

**Errors**

- 404 `not_found`: no such commit, or the caller may not see it.

**Example (a moment after the request):**

```bash
curl -s -b student.txt "$HUB/api/commits/35"
```

```
HTTP 200
{
  "commit": {
    "id": 35, "sha": "79b0b115b2f52fde70d4b3291d108da0625b568e", "sha7": "79b0b11",
    "state": "requested", "source": "gogs", "reason_code": "", "reason_detail": "",
    "requested_at": "2026-12-02T06:49:30.416440Z", "activated_at": null,
    "ended_at": null, "counted": false, "files": [], "message": ""
  }
}
```

**Example (after the checks):**

```bash
curl -s -b student.txt "$HUB/api/commits/35"
```

```
HTTP 200
{
  "commit": {
    "id": 35,
    "sha": "79b0b115b2f52fde70d4b3291d108da0625b568e",
    "sha7": "79b0b11",
    "state": "active",
    "source": "gogs",
    "reason_code": "",
    "reason_detail": "",
    "requested_at": "2026-12-02T06:49:30.416440Z",
    "activated_at": "2026-12-02T06:49:31.360281Z",
    "ended_at": null,
    "counted": true,
    "files": [
      {
        "path": "miner.py",
        "sha256": "3ed83978baf9df92e592acb78201b8b4890b588d881a09b7744849396a916d9e",
        "size": 370
      }
      …
    ],
    "message": ""
  }
}
```

## POST `/api/challenges/{slug}/commits/{cid}/reactivate`

**Who may call it:** A student who is an entrant (group mode: the leader). **Success:** HTTP 200.

Makes an earlier `superseded` commit of the entrant active again without asking Gogs: a new commit row of source `reactivation` is made from the stored files and counts against the day's limit (C-07).

**Path parameters**

- `slug` (string): the short name.
- `cid` (integer): the id of the earlier commit.

**Request body:** none (send nothing, or `{}`).

**Response fields**

- `commit` (Commit): the new active commit.

**Errors**

- 404 `not_found`: no such commit of this entrant, it is not `superseded`, or its files are gone.
- 409 `already_active`: the commit is the active one.
- 429 `daily_limit`: the day's commits are used.
- 403, 409 `(as for `POST …/commits`)`: the caller may not commit now.

**Example:**

```bash
curl -s -X POST \
  -b student.txt \
  -H 'X-CHUB: 1' \
  "$HUB/api/challenges/fruit-2026/commits/3/reactivate"
```

```
HTTP 200
{
  "commit": {
    "id": 36,
    "sha": "51f94fab161a5f9cf8c29936458c1a85555408f9",
    "sha7": "51f94fa",
    "state": "active",
    "source": "reactivation",
    "reason_code": "",
    "reason_detail": "",
    "requested_at": "2026-12-02T06:49:31.950557Z",
    "activated_at": "2026-12-02T06:49:31.952234Z",
    "ended_at": null,
    "counted": true,
    "files": [
      {
        "path": "miner.py",
        "sha256": "3ed83978baf9df92e592acb78201b8b4890b588d881a09b7744849396a916d9e",
        "size": 370
      }
      …
    ],
    "message": ""
  }
}
```

## POST `/api/commits/{cid}/invalidate`

**Who may call it:** Teacher. **Success:** HTTP 200.

Invalidates a commit (C-40): the commit becomes `invalidated`; with policy `zero` its scores become 0 (cheating), with `exclude` its results are excluded from the windows. The board is rebuilt and the entrant's members are notified with the reason.

**Path parameters**

- `cid` (integer): the commit id.

**Request body (JSON object)**

- `reason` (string, required; not empty; at most 300 characters are kept): why.
- `policy` (string, required; `zero` or `exclude`): what happens to its results.

**Response fields**

- `commit` (Commit): the commit.

**Errors**

- 404 `not_found`: no such commit.
- 400 `bad_request`: `policy` is not `zero` or `exclude`.
- 400 `reason_required`: `reason` is empty.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"reason": "The model was copied from the Internet", "policy": "zero"}' \
  "$HUB/api/commits/15/invalidate"
```

```
HTTP 200
{
  "commit": {
    "id": 15,
    "sha": "2ee05b3be58bf91d8869061a2f951279ab972131",
    "sha7": "2ee05b3",
    "state": "invalidated",
    "source": "gogs",
    "reason_code": "",
    "reason_detail": "The model was copied from the Internet",
    "requested_at": "2026-12-01T08:33:46.916067Z",
    "activated_at": "2026-12-01T08:33:46.916067Z",
    "ended_at": "2026-12-02T06:49:31.981898Z",
    "counted": true,
    "files": [
      {
        "path": "miner.py",
        "sha256": "3ed83978baf9df92e592acb78201b8b4890b588d881a09b7744849396a916d9e",
        "size": 370
      }
      …
    ],
    "message": ""
  }
}
```

## POST `/api/challenges/{slug}/entrants/{eid}/upload`

**Who may call it:** Teacher. **Success:** HTTP 201.

Uploads a zip with the miner for an entrant, for example when Gogs is down (C-39). The zip goes through the same file rules and the load test, and becomes the active commit with `source` `teacher_upload`. It is not counted against the day's limit, and its first-seen time is the upload time (B-12).

**Path parameters**

- `slug` (string): the short name.
- `eid` (integer): the entrant id (must belong to the challenge).

**Query parameters**

- `reason` (string; required; at most 300 characters are kept): why the teacher uploads.

**Request body (raw bytes, not JSON):** the zip file, up to 200 MB (`209715200` bytes). Send it with `--data-binary`; `Content-Type` is not checked. The zip must hold `miner.py` at its top and at least one `.onnx` file, under the same rules as a Gogs commit.

**Response fields**

- `commit` (Commit): the new active commit.

**Errors**

- 404 `not_found`: no such entrant in this challenge.
- 400 `reason_required`: `reason` is empty.
- 409 `fetch_zip_unsafe, fetch_*`: the zip was refused; the code names the rule and `path` the file (see @tbl:error-codes).
- 409 `load_*`: the load test failed (for example `load_import_error`).
- 413 `too_large`: the body is larger than 200 MB.
- 507 `disk_low, disk_full`: not enough free disk space.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  --data-binary @model.zip \
  "$HUB/api/challenges/night-league/entrants/43/upload?reason=Gogs+was+down"
```

```
HTTP 201
{
  "commit": {
    "id": 37,
    "sha": "0000000000000000000000000000000000000000",
    "sha7": "0000000",
    "state": "active",
    "source": "teacher_upload",
    "reason_code": "",
    "reason_detail": "Gogs was down",
    "requested_at": "2026-12-02T06:49:32.294630Z",
    "activated_at": "2026-12-02T06:49:32.311158Z",
    "ended_at": null,
    "counted": false,
    "files": [
      {
        "path": "behaviour.json",
        "sha256": "609808a778558e55543da0330d67e05fb0582e884fd1c49f97183f4ac7d87e2f",
        "size": 69
      }
      …
    ],
    "message": ""
  }
}
```

**Example (without a reason):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  --data-binary @model.zip \
  "$HUB/api/challenges/night-league/entrants/43/upload"
```

```
HTTP 400
{"error": "reason_required"}
```

## POST `/api/challenges/{slug}/preflight`

**Who may call it:** A student who is an entrant. **Success:** HTTP 202.

"Check repo": runs the whole commit check on a Gogs commit with the sample images, but never counts and never changes the active model (T-08). The answer is a job; read the result with `GET /api/jobs/{jid}`. One check per minute and entrant.

**Path parameters**

- `slug` (string): the short name.

**Request body (JSON object)**

- `sha` (string, required; a commit SHA (the value is lower-cased; it is not format-checked here, a bad one makes the job report `fetch` failure)): the commit to check.

**Response fields**

- `job_id` (integer): the job to read.

**Errors**

- 403 `not_enrolled, not_in_group`: the caller is not an entrant.
- 429 `cooldown`: less than 60 seconds since the last check (`seconds`: 60).

**Example:**

```bash
curl -s -X POST \
  -b student.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"sha":"79b0b115b2f52fde70d4b3291d108da0625b568e"}' \
  "$HUB/api/challenges/fruit-2026/preflight"
```

```
HTTP 202
{"job_id": 2778}
```

## GET `/api/jobs/{jid}`

**Who may call it:** The person who started the job, or a teacher. **Success:** HTTP 200.

The state and result of a background job started by `preflight`, `audit re-run` (`POST /api/results/{rid}/rerun`), `rescore` or `prelabel`. Only the starter or a teacher may read it; for rescore and prelabel jobs only teachers match.

**Path parameters**

- `jid` (integer): the job id.

**Response fields**

- `state` (string): `queued`, `leased`, `running`, `done`, `failed` or `cancelled`.
- `result` (object or null): the job's result when `done`. For `preflight`: `{ok, stage, …}` where `stage` is `fetch`, `files` or `run`; on `run` it holds `outcome`, `category`, `message`, `module`, `log`, `init_ms`, `images` (one item per sample image: `{idx, ms, error, structural_error, boxes, gt, conf_missing, url}`), `warnings` and `model_hash`.
- `error` (string or null): the failure text (at most 200 characters), for teachers only; `null` for others.

**Errors**

- 404 `not_found`: no such job, or it is not the caller's.

**Example:**

```bash
curl -s -b student.txt "$HUB/api/jobs/2778"
```

```
HTTP 200
{
  "state": "done",
  "result": {
    "category": null,
    "images": [
      {
        "boxes": [[345.0, 192.0, 442.0, 289.0, 0, 0.969], …], "conf_missing": 0,
        "error": null, "gt": [[348.0, 192.0, 442.0, 288.0, 0], …], "idx": 0, "ms": 101.0,
        "structural_error": null, "url": "/api/sample-image/fruit-2026/0"
      }
      …
    ],
    "init_ms": 586.1,
    "log": "[miner] loaded model (aiko-v3-b.onnx)\n[miner] 8 images done",
    "message": "",
    "model_hash": "20a9e77749c23f76ed78c59917639311e02b2350927d9009021c22d5b643672e",
    "module": null,
    "ok": true,
    "outcome": "ok",
    "stage": "run",
    "warnings": []
  },
  "error": null
}
```

# Board, evals, eval images and the TV link {#sec:api-evals}

Routes of `hub/api/evals.py`: the leaderboard, a student's evals, one eval with its image gallery, the teacher's eval controls, and the TV link. Rules W-xx, B-xx, T-xx, F-xx, L-19 to L-22 in `docs/edge-cases.md`.

**Who sees what in an eval** (S-05, S-06, D-47). Teachers see everything. A live eval is fully visible to the entrant's members and to validators; other students see it only when the setting `students_see_others` is on (no logs then). A final eval is hidden until the challenge is finalized: before that members get only the error category and the latency rounded to 10 ms (`hidden: true`), no score, images or log, and other students get `404`. After finalize members and validators see the scores; the images, the labels and the log of the final pool appear only when `reveal_final_after` is on (the teacher always sees them). The images and labels of live evals depend on the settings `reveal_live_images`, `reveal_live_gt` and `reveal_live_logs`. Everything that is not allowed answers `404 not_found`.

## GET `/api/challenges/{slug}/board`

**Who may call it:** Any active user. **Success:** HTTP 200.

The leaderboard of the challenge, built from a snapshot that the hub rebuilds after every eval, re-score or settings change, and also when it is older than 30 seconds at the time of the request. The answer is filtered for the caller: students do not see banned, test, frozen or baseline rows, only same-as, baseline and excluded-latency chips, and no model hashes; names follow the setting `names`; the Gogs repository path is shown only to staff, to the owner, or when `names` is `name` (D-09). Before finalize the `final` part is `{"hidden": true}` for everybody except the teacher (F-07). The `board_versions` of `GET /api/poll` tell a page when to read this again.

**Path parameters**

- `slug` (string): the short name.

**Response fields**

- `challenge` (object): `{id, slug, title, state, mode, visibility, interval_min, next_eval_at, end_at, evals_total, min_evals, window_k, current_eval, preset, pillar_labels, names, students_see_others}`. `current_eval` is `null` or `{number, kind, state, done, total}`; `pillar_labels` lists the score pillars in order (`mAP`, `FP`, ...).
- `columns` (array): the newest 30 live evals, newest first: `{number, started_at, state, n_images, n_images_target}`. A card is shown under each column.
- `rows` (array): one row per entrant in rank order. A row has `entrant_id`, `kind`, `status`, `rank` (`null` until the minimum number of evals is reached), `official` and `provisional` (the window score; `official` is `null` before `min_evals`, for excluded and banned entrants), `evals_counted`, `commit` (`{sha7, at}` or `null`), `commit_evals` (eval numbers where the model changed, for the chart), `first_seen`, `chips`, `cards`, `entrant` (the display form, @tbl:obj-entrant), `mine` and `can_open`. Staff rows also have `model_hash`.
- `rows[].chips` (array): `{kind}` with `kind` one of `excluded_latency`, `same_as` (with `entrant_id` and `rank` of the original), `baseline`, `teacher_decides`, `same_hash_note` (with `with`; teacher only), `banned`, `test`, `frozen`.
- `rows[].cards` (object): keyed by eval number (as a string): `{raw, after, pillars, outcome, top, latency, reason, at, result_id}`. `outcome` is `ok`, `own_fail`, `grey`, `queued` or `running`; `top` marks the best score of that eval; `latency` is `pass`, `1`, `2`, `3`, `bad_output` or `not_measured`; `reason` is the failure category; `at` is the 1-based image where an own fault stopped. `result_id` is left out when the caller may not open the card.
- `unranked_from` (integer): index in `rows` of the first row with `rank: null`.
- `final` (object or null): after the final eval: `{eval_number, state, formula, rows}` with `rows` of `{entrant_id, final, score, state, category, rank}` (and `excluded` or `same_as` when they apply); `{"hidden": true}` before finalize for non-teachers.
- `built_at` (string): when the snapshot was built.
- `server_now` (string): the hub's clock.

**Errors**

- 404 `not_found`: no such challenge, or a draft for a non-teacher.

**Example (a student):**

```bash
curl -s -b student.txt "$HUB/api/challenges/fruit-2026/board"
```

```
HTTP 200
{
  "built_at": "2026-12-02T06:49:32.273511Z",
  "challenge": {
    "current_eval": null, "end_at": "2026-12-03T08:14:16.916067Z", "evals_total": 131,
    "id": 1, "interval_min": 10, "min_evals": 8, "mode": "individual",
    "names": "nickname", "next_eval_at": "2026-12-02T06:54:16.916067Z",
    "pillar_labels": ["mAP", "FP"], "preset": "sn44", "slug": "fruit-2026",
    "state": "open", "students_see_others": false, "title": "Fruit Detect 2026",
    "visibility": "public", "window_k": 20
  },
  "columns": [
    {
      "n_images": 24,
      "n_images_target": 24,
      "number": 131,
      "started_at": "2026-12-02T06:49:27.794900Z",
      "state": "done"
    }
    …
  ],
  "final": null,
  "rows": [
    {
      "cards": {
        "102": {
          "after": 58.07142857142857, "at": null, "latency": "pass", "outcome": "ok",
          "pillars": {"FP": 100.0, "mAP": 96.79}, "raw": 98.07142857142857,
          "reason": null, "result_id": 2209, "top": true
        },
        "103": {
          "after": 56.357110308238134, "at": null, "latency": "pass", "outcome": "ok",
          "pillars": {"FP": 99.58, "mAP": 94.21}, "raw": 96.35711030823813,
          "reason": null, "result_id": 2232, "top": true
        }
        …
      },
      "chips": [],
      "commit": {"at": "2026-12-02T06:49:31.952234Z", "sha7": "51f94fa"},
      "commit_evals": [1],
      "entrant_id": 1,
      "evals_counted": 20,
      "first_seen": 1,
      "kind": "user",
      "official": 56.917948378724,
      "provisional": 56.917948378724,
      "rank": 1,
      "status": "active",
      "entrant": {
        "id": 1,
        "kind": "user",
        "name": "Aiko",
        "avatar": "/api/blob/avatar/faf7634aa554d870f342282563797c3ed9c8a75d4be7cda2…",
        "repo": "aiko/tv-fruit-2026",
        "members": []
      },
      "mine": true,
      "can_open": true
    }
    …
  ],
  "unranked_from": 17,
  "server_now": "2026-12-02T06:49:33.845263Z"
}
```

## GET `/api/challenges/{slug}/evals/mine`

**Who may call it:** Any active user. **Success:** HTTP 200.

The "My evals" table: one row per eval of the caller's entrant, newest first, without deleted or superseded evals. Final evals the caller may not see yet are left out or shown as hidden.

**Path parameters**

- `slug` (string): the short name.

**Response fields**

- `evals` (array): per eval `{kind, number, at, n_images, state, category, sha7}` and, when visible, `raw`, `after`, `pillars`, `p95_ms`, `latency`, `rank`, `best` (the best score of that eval) and `message`. A hidden final row has only `p95_ms` (rounded to 10 ms) and `hidden: true`.
- `entrant` (object or null): the caller's entrant (display form); `evals` is empty and `entrant` is `null` when the caller has none.

**Example:**

```bash
curl -s -b student.txt "$HUB/api/challenges/fruit-2026/evals/mine"
```

```
HTTP 200
{
  "evals": [
    {
      "kind": "quick",
      "number": 24,
      "at": "2026-12-02T06:49:31.954714Z",
      "n_images": 24,
      "state": "ok",
      "category": null,
      "sha7": "51f94fa",
      "raw": 96.2079651231295,
      "after": 56.2079651231295,
      "pillars": {
        "f1": 98.51722351722353,
        "fp": 99.16666666666667,
        "map50": 94.23549742743803,
        "precision": 98.4375,
        "recall": 95.45454545454545
      },
      "p95_ms": 117.5,
      "latency": "pass",
      "rank": 1,
      "best": 56.2079651231295,
      "message": ""
    }
    …
  ],
  "entrant": {
    "id": 1,
    "kind": "user",
    "name": "Aiko",
    "avatar": "/api/blob/avatar/faf7634aa554d870f342282563797c3ed9c8a75d4be7cda26091…",
    "repo": "aiko/tv-fruit-2026",
    "members": []
  }
}
```

## GET `/api/challenges/{slug}/evals/{kind}/{number}`

**Who may call it:** Any active user (see the access rules above). **Success:** HTTP 200.

One eval of one entrant: the score, the per-class numbers, the latency, the log, and the gallery of images with ground truth (GT), true positives (TP), false positives (FP) and misses (FN).

**Path parameters**

- `slug` (string): the short name.
- `kind` (string): `live`, `final` or `quick`.
- `number` (integer): the eval number.

**Query parameters**

- `entrant` (integer; an entrant id; the default is the caller's own entrant; others only where the access rules allow): whose result to show.

**Response fields**

- `eval` (object): `{kind, number, at, state, n_images}`.
- `result` (object): `{state, category, message, failed_index, raw, after, pillars, per_class, counts, latency, rank, sha7}`. `per_class` maps class ids to `{ap, fp, n_gt, n_pred, tp}`; `counts` is `{bad_class, conf_missing, invalid, truncated}`; `latency` is `{state, p50, p95, max, init}` in milliseconds. With `hidden` only `state`, `category` and `p95_ms` are present.
- `hidden` (boolean): `true` for a hidden final result (then the other parts are absent).
- `classes` (array): the challenge classes `{key, name}`.
- `log` (string): the miner's log; only where the log may be shown.
- `gallery` (array): one item per image: `{idx, w, h, pred, tp, fp, ms, url}` and, when the labels may be shown, `gt` and `fn`. `pred` is a list of the miner's boxes `{x1, y1, x2, y2, cls, conf, tp, iou}` and `gt` a list of the true boxes `{x1, y1, x2, y2, cls, matched}`, all in image pixels; `tp`, `fp` and `fn` are counts per image; `url` is the address of the image (see the next route).

**Errors**

- 404 `not_found`: no such eval or entrant, or the caller may not see it.

**Example:**

```bash
curl -s -b student.txt "$HUB/api/challenges/fruit-2026/evals/live/24"
```

```
HTTP 200
{
  "eval": {
    "kind": "live",
    "number": 24,
    "at": "2026-12-01T12:14:38.916067Z",
    "state": "done",
    "n_images": 24
  },
  "result": {
    "state": "ok",
    "category": null,
    "message": "",
    "failed_index": null,
    "raw": 95.6389525292509,
    "after": 55.6389525292509,
    "pillars": {
      "f1": 98.76068376068376,
      "fp": 98.75,
      "map50": 93.56492088208483,
      "precision": 97.70992366412214,
      "recall": 94.81481481481481
    },
    "per_class": {
      "0": {"ap": 94.87179487179486, "fp": 0, "n_gt": 39, "n_pred": 37, "tp": 37},
      "1": {"ap": 93.56973995271866, "fp": 1, "n_gt": 47, "n_pred": 45, "tp": 44},
      "2": {"ap": 92.25322782174098, "fp": 2, "n_gt": 49, "n_pred": 49, "tp": 47}
    },
    "counts": {"bad_class": 0, "conf_missing": 0, "invalid": 0, "truncated": 0},
    "latency": {"state": "pass", "p50": 92.3, "p95": 111.7, "max": 114.9, "init": 484.9},
    "rank": 1,
    "sha7": "51f94fa"
  },
  "classes": [{"key": "apple", "name": "apple"}, …],
  "log": "[miner] loaded model (aiko-v3.onnx)\n[miner] 24 images done",
  "gallery": [
    {
      "idx": 0,
      "w": 640,
      "h": 480,
      "pred": [
        {
          "x1": 479.0, "y1": 330.0, "x2": 597.0, "y2": 445.0, "cls": 0, "conf": 0.99,
          "tp": true, "iou": 0.942
        }
        …
      ],
      "tp": 7,
      "fp": 0,
      "ms": 104.8,
      "url": "/api/evals/65/images/0",
      "gt": [
        {
          "x1": 482.0,
          "y1": 330.0,
          "x2": 598.0,
          "y2": 447.99984,
          "cls": 0,
          "matched": true
        }
        …
      ],
      "fn": 0
    }
    …
  ]
}
```

**Example (a final eval that does not exist):**

```bash
curl -s -b student.txt "$HUB/api/challenges/fruit-2026/evals/final/24"
```

```
HTTP 404
{"error": "not_found"}
```

## GET `/api/evals/{eval_id}/images/{idx}`

**Who may call it:** Any active user (same access rule as the gallery). **Success:** HTTP 200.

One image of an eval, by position, never by file name or image id (S-06, D-47). The image is a JPEG. The teacher may always read it; others only when the gallery would show it. Browsers may keep it for a day (`private, max-age=86400`).

**Path parameters**

- `eval_id` (integer): the eval's internal id (from the `url` in the gallery).
- `idx` (integer): position in the eval, starting at 0.

**Response fields**

- `(image)` (JPEG): the normalised image.

**Errors**

- 404 `not_found`: no such eval or position, or the caller may not see it.

**Example:**

```bash
curl -s -b student.txt "$HUB/api/evals/65/images/0"
```

```
HTTP 200
content-type: image/jpeg
etag: "d4e6e983dd69ee96fd9fdf4c856206ef"
cache-control: private, max-age=86400
(image/jpeg, 50822 bytes)
```

## POST `/api/challenges/{slug}/run-now`

**Who may call it:** Teacher. **Success:** HTTP 201.

Starts one normal, counted live eval now (L-21, L-22). It runs the same way as a timed eval.

**Path parameters**

- `slug` (string): the short name.

**Request body:** none (send nothing, or `{}`).

**Response fields**

- `eval` (object): `{number, kind}` of the new eval.

**Errors**

- 409 `challenge_not_open`: the challenge is not `open`.
- 409 `eval_running`: an eval is still running.
- 409 `sandbox_not_ready`: the sandbox self-test has not passed (**Calibrate** first).
- 409 `eval_skipped`: no eval was made (no models, or too few images).
- 507 `disk_low, engine_disk_low`: too little free space on the data disk or on the sandbox engine's disk.

**Example:**

```bash
curl -s -X POST -b teacher.txt -H 'X-CHUB: 1' "$HUB/api/challenges/fruit-2026/run-now"
```

```
HTTP 201
{
  "eval": {"number": 132, "kind": "live"}
}
```

**Example (again while the first eval runs):**

```bash
curl -s -X POST -b teacher.txt -H 'X-CHUB: 1' "$HUB/api/challenges/fruit-2026/run-now"
```

```
HTTP 409
{"error": "eval_running"}
```

## POST `/api/challenges/{slug}/skip-next`

**Who may call it:** Teacher. **Success:** HTTP 200.

Switches "skip the next timed eval" on or off (a toggle). The call is audited.

**Path parameters**

- `slug` (string): the short name.

**Request body:** none (send nothing, or `{}`).

**Response fields**

- `skip_next` (boolean): the new state of the flag.

**Example:**

```bash
curl -s -X POST -b teacher.txt -H 'X-CHUB: 1' "$HUB/api/challenges/night-league/skip-next"
```

```
HTTP 200
{"skip_next": true}
```

## POST `/api/challenges/{slug}/evals/{kind}/{number}/delete`

**Who may call it:** Teacher. **Success:** HTTP 200.

Deletes an eval softly (W-14, A-04): it leaves the windows, the tie-break and the streaks, and the board is rebuilt. The teacher types the short name.

**Path parameters**

- `slug` (string): the short name.
- `kind` (string): `live`, `final` or `quick`.
- `number` (integer): the eval number.

**Request body (JSON object)**

- `reason` (string, required; at most 300 characters are kept): why.
- `confirm` (string, required; must equal the short name): the typed confirmation.

**Response fields**

- `ok` (boolean): `true`.

**Errors**

- 404 `not_found`: no such eval.
- 400 `missing_fields`: `reason` or `confirm` is missing.
- 400 `confirm_slug`: `confirm` is not the short name.
- 409 `eval_running`: the eval is `created` or `running`.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{
    "reason": "The images of this eval had a wrong label",
    "confirm": "fruit-2026"
  }' \
  "$HUB/api/challenges/fruit-2026/evals/live/1/delete"
```

```
HTTP 200
{"ok": true}
```

## POST `/api/challenges/{slug}/rescore`

**Who may call it:** Teacher. **Success:** HTTP 202.

Scores every finished eval again from the stored predictions, using the newest reviewed label version of each image; old score rows are kept (A-05, L-17, F-12). The work runs as a job. Not possible after finalize.

**Path parameters**

- `slug` (string): the short name.

**Request body (JSON object)**

- `reason` (string, required; not empty): why (audited).

**Response fields**

- `job_id` (integer): the job (`GET /api/jobs/{jid}`).

**Errors**

- 409 `challenge_closed`: finalized or archived.
- 400 `missing_fields`: `reason` is missing.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"reason":"Labels were corrected"}' \
  "$HUB/api/challenges/fruit-2026/rescore"
```

```
HTTP 202
{"job_id": 2797}
```

## POST `/api/challenges/{slug}/rejudge-latency`

**Who may call it:** Teacher. **Success:** HTTP 200.

After `latency_ms` or `latency_q` changed, judges the past live evals again from their stored timings (no sandbox run) and rebuilds the streaks (L-19). Results that were not measured keep their verdict.

**Path parameters**

- `slug` (string): the short name.

**Request body (JSON object)**

- `reason` (string, optional; at most 300 characters are kept): why (audited).

**Response fields**

- `changed` (integer): how many results got a different latency verdict.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"reason":"Latency limit changed"}' \
  "$HUB/api/challenges/fruit-2026/rejudge-latency"
```

```
HTTP 200
{"changed": 0}
```

## POST `/api/challenges/{slug}/final/rerun`

**Who may call it:** Teacher. **Success:** HTTP 202.

Runs the final results again that ended grey because of a server problem, on the same frozen final eval (same images, labels and entrants). Only in `final_review` (F-08).

**Path parameters**

- `slug` (string): the short name.

**Request body:** none (send nothing, or `{}`).

**Response fields**

- `requeued` (integer): how many results were queued again.

**Errors**

- 409 `only_in_final_review`: the state is not `final_review`.
- 409 `nothing_to_rerun`: no final result has a server fault.

**Example (the challenge is open, not in final review):**

```bash
curl -s -X POST -b teacher.txt -H 'X-CHUB: 1' "$HUB/api/challenges/fruit-2026/final/rerun"
```

```
HTTP 409
{"error": "only_in_final_review"}
```

## POST `/api/challenges/{slug}/final/exclude`

**Who may call it:** Teacher. **Success:** HTTP 200.

Leaves one entrant out of the final ranking, for example after a server problem that keeps returning. The entrant stays visible to the teacher as excluded (F-08).

**Path parameters**

- `slug` (string): the short name.

**Request body (JSON object)**

- `entrant_id` (integer, required; an entrant of the final eval): the entrant to leave out.
- `reason` (string, required; not empty; at most 200 characters are kept): why (audited).

**Response fields**

- `ok` (boolean): `true`.

**Errors**

- 409 `only_in_final_review`: the state is not `final_review`.
- 400 `reason_required`: `reason` is empty.
- 404 `not_found`: the entrant has no result in the final eval, or `entrant_id` is not an integer.
- 409 `final_pending`: the entrant's final run is still queued or running.

**Example (the challenge is open, not in final review):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"entrant_id": 1, "reason": "The run keeps failing on the server"}' \
  "$HUB/api/challenges/fruit-2026/final/exclude"
```

```
HTTP 409
{"error": "only_in_final_review"}
```

## GET `/api/challenges/{slug}/tv-link`

**Who may call it:** Teacher. **Success:** HTTP 200.

Tells whether a TV link exists. The link's secret is never stored (only its hash), so it cannot be shown again.

**Path parameters**

- `slug` (string): the short name.

**Response fields**

- `exists` (boolean): `true` when a TV link is active.

**Example:**

```bash
curl -s -b teacher.txt "$HUB/api/challenges/fruit-2026/tv-link"
```

```
HTTP 200
{"exists": true}
```

## POST `/api/challenges/{slug}/tv-link`

**Who may call it:** Teacher. **Success:** HTTP 200.

Makes a new TV link and cancels the old one. The answer holds the only copy of the secret `k`. The page for the TV is `/tv/<slug>?k=<secret>`; it reads `GET /api/tv/{slug}?k=<secret>`.

**Path parameters**

- `slug` (string): the short name.

**Request body:** none (send nothing, or `{}`).

**Response fields**

- `url` (string): `/tv/<slug>?k=<secret>`; the secret is 32 characters of letters, digits, `-` and `_`. The example below shows a made-up secret.

**Example:**

```bash
curl -s -X POST -b teacher.txt -H 'X-CHUB: 1' "$HUB/api/challenges/fruit-2026/tv-link"
```

```
HTTP 200
{"url": "/tv/fruit-2026?k=Qx7mK2pLw9RtY4vN8bZc3HdF6gJ…"}
```

## DELETE `/api/challenges/{slug}/tv-link`

**Who may call it:** Teacher. **Success:** HTTP 200.

Cancels the TV link: the address stops working at once.

**Path parameters**

- `slug` (string): the short name.

**Request body:** none (send nothing, or `{}`).

**Response fields**

- `ok` (boolean): `true`.

**Example:**

```bash
curl -s -X DELETE -b teacher.txt -H 'X-CHUB: 1' "$HUB/api/challenges/fruit-2026/tv-link"
```

```
HTTP 200
{"ok": true}
```

## GET `/api/tv/{slug}`

**Who may call it:** Anyone who knows the secret (no sign-in). **Success:** HTTP 200.

The board for the classroom screen (§6d): read-only, nicknames only, no repository paths, no final data, no card links, as seen by a student who may not open others' cards. Same shape as `GET /api/challenges/{slug}/board`.

**Path parameters**

- `slug` (string): the short name.

**Query parameters**

- `k` (string; yes; the secret from the TV link): the secret.

**Response fields**

- `(board)` (object): as in `GET /api/challenges/{slug}/board`, with `repo: null` and `can_open: false` in every row and no `result_id` in the cards.

**Errors**

- 404 `not_found`: no such challenge, no TV link, or a wrong secret.

**Example:**

```bash
curl -s "$HUB/api/tv/fruit-2026?k=Qx7mK2pLw9RtY4vN8bZc3HdF6gJ1sAe5"
```

```
HTTP 200
{
  "built_at": "2026-12-02T06:49:34.705053Z",
  "challenge": {
    "current_eval": {"done": 1, "kind": "live", "number": 132, "state": "created", "total": 19},
    "end_at": "2026-12-03T08:14:16.916067Z",
    "evals_total": 131,
    "id": 1,
    "interval_min": 10,
    "min_evals": 8,
    "mode": "individual",
    "names": "nickname",
    "next_eval_at": "2026-12-02T06:54:16.916067Z",
    "pillar_labels": ["mAP", "FP"],
    "preset": "sn44",
    "slug": "fruit-2026",
    "state": "open",
    "students_see_others": false,
    "title": "Fruit Detect 2026",
    "visibility": "public",
    "window_k": 20
  },
  "columns": [
    {
      "n_images": 24,
      "n_images_target": 24,
      "number": 132,
      "started_at": "2026-12-02T06:49:33.948017Z",
      "state": "created"
    }
    …
  ],
  "final": null,
  "rows": [
    {
      "cards": {
        "103": {
          "after": 56.357110308238134, "at": null, "latency": "pass", "outcome": "ok",
          "pillars": {"FP": 99.58, "mAP": 94.21}, "raw": 96.35711030823813,
          "reason": null, "top": true
        },
        "104": {
          "after": 56.85328174452272, "at": null, "latency": "pass", "outcome": "ok",
          "pillars": {"FP": 99.17, "mAP": 95.31}, "raw": 96.85328174452272,
          "reason": null, "top": true
        }
        …
      },
      "chips": [],
      "commit": {"at": "2026-12-02T06:49:31.952234Z", "sha7": "51f94fa"},
      "commit_evals": [2],
      "entrant_id": 1,
      "evals_counted": 20,
      "first_seen": 1,
      "kind": "user",
      "official": 56.917948378724,
      "provisional": 56.917948378724,
      "rank": 1,
      "status": "active",
      "entrant": {
        "id": 1,
        "kind": "user",
        "name": "Aiko",
        "avatar": "/api/blob/avatar/faf7634aa554d870f342282563797c3ed9c8a75d4be7cda2…",
        "repo": null,
        "members": []
      },
      "mine": false,
      "can_open": false
    }
    …
  ],
  "unranked_from": 17,
  "server_now": "2026-12-02T06:49:34.754953Z"
}
```

**Example (a wrong secret):**

```bash
curl -s "$HUB/api/tv/fruit-2026?k=wrong"
```

```
HTTP 404
{"error": "not_found"}
```

# Integrity tools: flags, mentor notes, audit re-run, tie-break, baselines, code view {#sec:api-integrity}

Routes of `hub/api/validators.py`. Validators and teachers watch the fairness of a challenge: they raise flags with evidence, write mentor notes to entrants, re-run a stored result to check that a model is deterministic, and read the submitted code. Only the teacher decides. Rules V-xx, B-13 to B-15, R-26, C-39, C-40, D-41, D-42 in `docs/edge-cases.md`.

## GET `/api/challenges/{slug}/flags`

**Who may call it:** Teacher or validator. **Success:** HTTP 200.

The flags of one challenge, newest first.

**Path parameters**

- `slug` (string): the short name.

**Query parameters**

- `state` (string; `open`, `resolved` or `dismissed`; default `open`): which flags to list.

**Response fields**

- `flags` (array): `{id, challenge_id, entrant_id, commit_id, kind, detail, raised_by, state, decision, resolved_by, created_at, resolved_at, raised_by_name}`. `kind` is one of `copy`, `rule_break`, `suspicious_code`, `nondeterministic`, `label_problem`, `other`; `state` is `open`, `resolved` or `dismissed`.

**Example:**

```bash
curl -s -b validator.txt "$HUB/api/challenges/fruit-2026/flags"
```

```
HTTP 200
{
  "flags": [
    {
      "id": 2,
      "challenge_id": 1,
      "entrant_id": 23,
      "commit_id": null,
      "kind": "copy",
      "detail": "Tom's outputs are identical to Aiko's on 8 of 8 recent evals and th…",
      "raised_by": 27,
      "state": "open",
      "decision": "",
      "resolved_by": null,
      "created_at": "2026-12-01T11:42:38.916067Z",
      "resolved_at": null,
      "raised_by_name": "Hana"
    }
    …
  ]
}
```

## POST `/api/challenges/{slug}/flags`

**Who may call it:** Teacher or validator. **Success:** HTTP 201.

Raises a flag with evidence. Every active teacher gets a notification (`flag_raised`, merged per challenge).

**Path parameters**

- `slug` (string): the short name.

**Request body (JSON object)**

- `kind` (string, required; `copy`, `rule_break`, `suspicious_code`, `nondeterministic`, `label_problem` or `other`): the type.
- `detail` (string, required; not empty; at most 4000 characters are kept): the evidence: what was seen.
- `entrant_id` (integer, optional): the entrant the flag is about.
- `commit_id` (integer, optional): the commit it is about.

**Response fields**

- `id` (integer): the new flag id.

**Errors**

- 400 `bad_request`: `kind` is not in the list.
- 400 `evidence_required`: `detail` is empty.
- 400 `missing_fields`: `kind` or `detail` is missing.
- 404 `not_found`: the caller is a student, or the challenge does not exist.

**Example:**

```bash
curl -s -X POST \
  -b validator.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{
    "kind": "suspicious_code",
    "detail": "miner.py has a long block of numbers that looks pasted from anothe…",
    "entrant_id": 2
  }' \
  "$HUB/api/challenges/fruit-2026/flags"
```

```
HTTP 201
{"id": 4}
```

**Example (no evidence):**

```bash
curl -s -X POST \
  -b validator.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"kind":"copy","detail":""}' \
  "$HUB/api/challenges/fruit-2026/flags"
```

```
HTTP 400
{
  "error": "missing_fields",
  "fields": ["detail"]
}
```

## POST `/api/flags/{fid}/resolve`

**Who may call it:** Teacher. **Success:** HTTP 200.

Resolves or dismisses an open flag with the decision text (audited).

**Path parameters**

- `fid` (integer): the flag id.

**Request body (JSON object)**

- `decision` (string, required; not empty; at most 2000 characters are kept): what was decided and why.
- `dismiss` (boolean, optional; default `false`): `true`: the flag state becomes `dismissed`; otherwise `resolved`.

**Response fields**

- `ok` (boolean): `true`.

**Errors**

- 404 `not_found`: no such flag, or it is not open.
- 400 `reason_required`: `decision` is empty.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{
    "decision": "Checked the code: it is the student'\''s own work.",
    "dismiss": true
  }' \
  "$HUB/api/flags/4/resolve"
```

```
HTTP 200
{"ok": true}
```

## GET `/api/challenges/{slug}/comments`

**Who may call it:** Any active user. **Success:** HTTP 200.

The mentor notes about an entrant, oldest first, without deleted notes. Staff may read any entrant; a student reads the notes about his own entrant (or his group's).

**Path parameters**

- `slug` (string): the short name.

**Query parameters**

- `entrant` (integer; an entrant id; default: the caller's own entrant): whose notes.

**Response fields**

- `comments` (array): `{id, challenge_id, entrant_id, commit_id, eval_id, author_id, body, created_at, edited_at, deleted_at, author}`; `author` is the nickname of the writer.

**Errors**

- 404 `not_found`: no such entrant here, or the caller may not read its notes.

**Example (read by the student):**

```bash
curl -s -b student.txt "$HUB/api/challenges/fruit-2026/comments"
```

```
HTTP 200
{"comments": []}
```

## POST `/api/challenges/{slug}/comments`

**Who may call it:** Teacher or validator (a student gets 403 `forbidden`). **Success:** HTTP 201.

Writes a mentor note to an entrant. Each member of the entrant gets a notification (`mentor_comment`).

**Path parameters**

- `slug` (string): the short name.

**Request body (JSON object)**

- `entrant_id` (integer, required; an entrant of this challenge): whom the note is for.
- `body` (string, required; 1-4000 characters after trimming): the note.
- `eval_id` (integer, optional): the eval it refers to.
- `commit_id` (integer, optional): the commit it refers to.

**Response fields**

- `id` (integer): the note id.

**Errors**

- 403 `forbidden`: the caller is a student.
- 400 `message_length`: the note is empty or longer than 4000 characters.
- 404 `not_found`: the entrant is not in this challenge.

**Example:**

```bash
curl -s -X POST \
  -b validator.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"entrant_id": 1, "body": "Nice improvement after your last commit. Try…"}' \
  "$HUB/api/challenges/fruit-2026/comments"
```

```
HTTP 201
{"id": 3}
```

**Example (a student):**

```bash
curl -s -X POST \
  -b student.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"entrant_id":1,"body":"hello"}' \
  "$HUB/api/challenges/fruit-2026/comments"
```

```
HTTP 403
{"error": "forbidden"}
```

## POST `/api/results/{rid}/rerun`

**Who may call it:** Teacher or validator. **Success:** HTTP 202.

Audit re-run (R-26): runs one stored result again in the sandbox on the same images and compares the new boxes with the stored ones. The result is "consistent" when the mean IoU of matched boxes is at least 0.95 and at least 95 % of the boxes match; otherwise a `nondeterministic` flag is raised. The score never changes. Read the answer of the job with `GET /api/jobs/{jid}`.

**Path parameters**

- `rid` (integer): the result id; the board cards of a teacher carry it as `result_id`.

**Request body:** none (send nothing, or `{}`).

**Response fields**

- `job_id` (integer): the job. Its result is `{consistent, mean_iou, matched_fraction, …}` or `{consistent: false, reason}` when the run failed.

**Errors**

- 404 `not_found`: no such result, or it is not an `ok` result.

**Example:**

```bash
curl -s -X POST -b validator.txt -H 'X-CHUB: 1' "$HUB/api/results/2232/rerun"
```

```
HTTP 202
{"job_id": 2798}
```

## POST `/api/challenges/{slug}/tiebreak-override`

**Who may call it:** Teacher. **Success:** HTTP 200.

Decides whether two models are "same" or "different" for the tie-break (B-14). The decision is stored for the pair of model hashes, survives re-computation, and the board is rebuilt.

**Path parameters**

- `slug` (string): the short name.

**Request body (JSON object)**

- `a_hash` (string, required; a model hash): first model (`model_hash` in the teacher's board rows).
- `b_hash` (string, required; a model hash): second model.
- `decision` (string, required; `same` or `different`): the decision.
- `reason` (string, required; not empty; at most 500 characters are kept): why.

**Response fields**

- `ok` (boolean): `true`.

**Errors**

- 400 `bad_request`: `decision` is not `same` or `different`.
- 400 `reason_required`: `reason` is empty.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{
    "a_hash": "bca4887aabde64e78813fdaa1b2d2f593e6f58beeccdbc894b38ab9a1c6ef400",
    "b_hash": "bca4887aabde64e78813fdaa1b2d2f593e6f58beeccdbc894b38ab9a1c6ef400",
    "decision": "different",
    "reason": "Boxes differ on most images"
  }' \
  "$HUB/api/challenges/fruit-2026/tiebreak-override"
```

```
HTTP 200
{"ok": true}
```

## POST `/api/challenges/{slug}/baselines`

**Who may call it:** Teacher. **Success:** HTTP 201.

Registers a baseline model: a zip with `miner.py` and a `.onnx` file. It becomes a shadow entrant that runs in every eval and is never ranked (B-13). The zip goes through the same file rules and load test as a commit.

**Path parameters**

- `slug` (string): the short name.

**Query parameters**

- `name` (string; default `baseline`; at most 40 characters are kept): the baseline's name.

**Request body (raw bytes, not JSON):** the zip file, up to 200 MB (`209715200` bytes).

**Response fields**

- `entrant_id` (integer): the baseline entrant.
- `model_hash` (string): the hash of the model.

**Errors**

- 409 `fetch_*, load_*`: the zip was refused or the load test failed (see @tbl:error-codes); `path` names the file.
- 413 `too_large`: the body is larger than 200 MB.
- 507 `disk_low, disk_full`: not enough free disk space.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  --data-binary @baseline.zip \
  "$HUB/api/challenges/night-league/baselines?name=baseline-v1"
```

```
HTTP 201
{"entrant_id": 44, "model_hash": "6f4bba779d4835c4e26dbc2fa2e716826ac0db9dab8c…"}
```

## GET `/api/commits/{cid}/files/{path}`

**Who may call it:** Teacher or validator; the entrant's members; everybody after finalize if the teacher made the code public. **Success:** HTTP 200.

The code view: one file of a commit as plain text (`text/plain; charset=utf-8`, `Content-Disposition: inline`, `X-Content-Type-Options: nosniff`). A `.onnx` file is not sent; the answer is a JSON summary instead.

**Path parameters**

- `cid` (integer): the commit id.
- `path` (string): the file path as listed in the commit's `files`, for example `miner.py`.

**Response fields**

- `(text)` (text): the file content. For a `.onnx` file: JSON `{path, size, sha256, binary: true}`.

**Errors**

- 404 `not_found`: no such commit or file, or the caller may not read the code.

**Example:**

```bash
curl -s -b student.txt "$HUB/api/commits/36/files/miner.py"
```

```
HTTP 200
content-type: text/plain; charset=utf-8
content-disposition: inline
"""Demo miner (simulated). In a real challenge this file loads model.onnx with onnxruntime."…
from pathlib import Path


class Miner:
    def __init__(self, path_hf_repo: Path) -> None:
        self.path = path_hf_repo

    def predict_batch(self, batch_images, offset, n_keypoints):
        raise NotImplementedError("the demo simulator answers instead of this file")
```

**Example (a model file):**

```bash
curl -s -b student.txt "$HUB/api/commits/36/files/model.onnx"
```

```
HTTP 200
{
  "path": "model.onnx",
  "size": 17,
  "sha256": "b7f72ab1a4dbaf5a7a8a63c48a44ece6c4a441438e15963bed50db6fff16449e",
  "binary": true
}
```

## GET `/api/challenges/{slug}/code-public`

**Who may call it:** Teacher. **Success:** HTTP 200.

Whether the code of this challenge may be read by everybody after it is finalized.

**Path parameters**

- `slug` (string): the short name.

**Response fields**

- `public` (boolean): the setting.

**Example:**

```bash
curl -s -b teacher.txt "$HUB/api/challenges/starter-round/code-public"
```

```
HTTP 200
{"public": true}
```

## POST `/api/challenges/{slug}/code-public`

**Who may call it:** Teacher. **Success:** HTTP 200.

Makes the code public or private again. Making it public is possible only after finalize.

**Path parameters**

- `slug` (string): the short name.

**Request body (JSON object)**

- `public` (boolean, required; `true` or `false`): the new setting.

**Response fields**

- `ok` (boolean): `true`.

**Errors**

- 409 `only_after_finalize`: `true` before the challenge is finalized.

**Example (a challenge that is not finalized):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"public":true}' \
  "$HUB/api/challenges/fruit-2026/code-public"
```

```
HTTP 409
{"error": "only_after_finalize"}
```

**Example (a finalized challenge):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"public":true}' \
  "$HUB/api/challenges/starter-round/code-public"
```

```
HTTP 200
{"ok": true}
```

## POST `/api/challenges/{slug}/prelabel`

**Who may call it:** Teacher. **Success:** HTTP 202.

Runs the challenge's baseline model on unlabeled images and saves its boxes as label version 0 (author kind `model`). A person must save them before they can be reviewed (D-41, D-42). The work runs as a job; a failure writes nothing. Without a baseline the job reports `no_baseline`.

**Path parameters**

- `slug` (string): the short name.

**Request body (JSON object)**

- `image_ids` (array of integer, required; at most the first 500 ids are used): the images.

**Response fields**

- `job_id` (integer): the job (`GET /api/jobs/{jid}`; its result is `{ok, saved}` or `{ok: false, category}`).

**Errors**

- 400 `missing_fields`: `image_ids` is missing.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"image_ids":[140,139,138]}' \
  "$HUB/api/challenges/fruit-2026/prelabel"
```

```
HTTP 202
{"job_id": 2799}
```

# Chat: channels, messages, photos, reactions, moderation {#sec:api-chat}

Routes of `hub/api/channel.py` (the logic is in `hub/channel.py`). Rules H-01 to H-34 in `docs/edge-cases.md`. The `message` object is in @tbl:obj-message. All routes need an active user; a person who may not read a channel gets `404 not_found` for it and for its messages and photos (S-05).

There are four kinds of channels: `announcements` (read-only for students), `general`, one `challenge` channel per challenge (students who are entrants, from the time the challenge opens), and one `group` channel per approved group (members, the teacher, and validators when `group_channel_validators` is on). Message order is by message id, never by the clock (H-16). A text is stored as plain text; the hub normalises it (NFC), removes control, invisible and bidi characters, and never makes HTML (H-03). `@nickname` mentions up to 20 people; the teacher can also write `@everyone`, `@students` or `@validators` (H-06 to H-08).

## GET `/api/channels`

**Who may call it:** Any active user. **Success:** HTTP 200.

The channels the caller may read, in the order announcements, general, challenge channels, group channels.

**Response fields**

- `channels` (array): `{id, kind, name, challenge, group_id, locked, frozen, slow_mode_s, can_post, muted, unread, mentions, last_id, pinned_count}`. `challenge` is the challenge's short name or `null`; `frozen` is `true` for an archived channel (after the challenge was archived); `can_post` already includes lock, mute, role and state; `unread` counts at most 100 messages that are not yours and not deleted; `mentions` counts unread messages that mention you.

**Example:**

```bash
curl -s -b student.txt "$HUB/api/channels"
```

```
HTTP 200
{
  "channels": [
    {
      "id": 1, "kind": "announcements", "name": "announcements", "challenge": null,
      "group_id": null, "locked": false, "frozen": false, "slow_mode_s": 0,
      "can_post": false, "muted": false, "unread": 3, "mentions": 2, "last_id": 18,
      "pinned_count": 0
    }
    …
  ]
}
```

## GET `/api/channels/{id}/messages`

**Who may call it:** Any active user who can read the channel. **Success:** HTTP 200.

A page of the history, oldest first inside the page. Without a query parameter it is the newest page. Use `before` to go back, `after` to go forward, `around` to jump to a message (the page then holds about half before and half from the message on).

**Path parameters**

- `id` (integer): the channel id.

**Query parameters**

- `before` (integer; a message id): messages older than this id.
- `after` (integer; a message id): messages newer than this id.
- `around` (integer; a message id in this channel): a page around this message.
- `limit` (integer; 1-50; default 50): page size (larger values are cut to 50).

**Response fields**

- `messages` (array of Message): see @tbl:obj-message.
- `users` (object): the authors by id: `{id, nickname, role, inactive, removed, avatar}`. A removed person shows as `Removed user #<id>`.
- `has_before` (boolean): there are older messages.
- `has_after` (boolean): there are newer messages.
- `channel` (object): the channel (same fields as in the channel list), with fresh counters.

**Errors**

- 404 `not_found`: the channel does not exist, the caller may not read it, or `around` is not a message of this channel.

**Example:**

```bash
curl -s -b student.txt "$HUB/api/channels/2/messages?limit=2"
```

```
HTTP 200
{
  "messages": [
    {
      "id": 5,
      "channel_id": 2,
      "author_id": 11,
      "body": "My commit was rejected: 'Miner() raised an error' 😅",
      "created_at": "2026-12-01T08:38:40.916067Z",
      "edited_at": null,
      "deleted": null,
      "pinned": false,
      "system": null,
      "mentions": [],
      "broadcast": [],
      "mentions_me": false,
      "reply_to": null,
      "reactions": {},
      "attachments": []
    }
    …
  ],
  "users": {
    "11": {
      "id": 11,
      "nickname": "Kenji",
      "role": "student",
      "inactive": false,
      "removed": false,
      "avatar": null
    },
    "27": {
      "id": 27,
      "nickname": "Hana",
      "role": "validator",
      "inactive": false,
      "removed": false,
      "avatar": "/api/blob/avatar/38792673400ba764a2e0f2c3cb18fa6596edb838e70a6c7e91…"
    }
  },
  "has_before": true,
  "has_after": false,
  "channel": {
    "id": 2, "kind": "general", "name": "general", "challenge": null, "group_id": null,
    "locked": false, "frozen": false, "slow_mode_s": 0, "can_post": true, "muted": false,
    "unread": 3, "mentions": 1, "last_id": 6, "pinned_count": 0
  }
}
```

## POST `/api/channels/{id}/messages`

**Who may call it:** Any active user who can read the channel and may post there. **Success:** HTTP 201.

Posts a message. The answer is `201`, or `200` with `duplicate: true` when the same `client_msg_id` of this user was already stored (the client sends it again after a lost answer, H-17). Teachers are exempt from the flood limits. A message may consist of photos only.

**Path parameters**

- `id` (integer): the channel id.

**Request body (JSON object)**

- `body` (string, optional; 1-4000 characters after cleaning (empty is allowed only with photos)): the text.
- `reply_to` (integer, optional; a message id in the same channel): the message this one answers.
- `client_msg_id` (string, optional; 1-64 characters from `A-Z a-z 0-9 _ . : -`): a client-made unique key for safe re-sending.
- `attachments` (array of integer, optional; at most 4 ids of photos that you uploaded to this channel (`POST /api/channels/{id}/attachments`) and have not sent yet): the photos.

**Response fields**

- `message` (Message): the stored message (with your `client_msg_id`).
- `users` (object): the author map as in the page.
- `duplicate` (boolean): `true` when it was a re-send.

**Errors**

- 404 `not_found`: the channel is not readable.
- 403 `channel_frozen, read_only, channel_locked`: the channel is archived; it is read-only for you (a student in `announcements`, or in a challenge channel before the challenge opens or after it is finalized); or a teacher locked it.
- 403 `muted`: you are muted (the answer has `until`, or `null` for "until lifted").
- 400 `message_empty, message_length`: no text and no photos, or more than 4000 characters.
- 400 `reply_invalid`: `reply_to` is not a message of this channel.
- 400 `attachment_invalid, too_many_photos`: a photo id is not yours, not for this channel, already sent or expired (`max`: 4 for too many).
- 400 `bad_request`: a field has the wrong type or `client_msg_id` has forbidden characters.
- 409 `client_msg_id_reused`: the key was used for a message in another channel.
- 429 `flood`: more than 5 messages in 10 seconds or 20 in 60 seconds; `Retry-After: 10`.
- 429 `duplicate_message`: the same text within 60 seconds.
- 429 `slow_mode`: the channel's slow mode is on; `retry_after` and the `Retry-After` header give the seconds to wait.

**Example:**

```bash
curl -s -X POST \
  -b student.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{
    "body": "Hello from the API example. @MsRivera, is the board ready?",
    "client_msg_id": "c1f0-docs-0001"
  }' \
  "$HUB/api/channels/2/messages"
```

```
HTTP 201
{
  "message": {
    "id": 25,
    "channel_id": 2,
    "author_id": 3,
    "body": "Hello from the API example. @MsRivera, is the board ready?",
    "created_at": "2026-12-02T06:49:36.938203Z",
    "edited_at": null,
    "deleted": null,
    "pinned": false,
    "system": null,
    "mentions": [{"inactive": false, "n": "MsRivera", "u": 1}],
    "broadcast": [],
    "mentions_me": false,
    "reply_to": null,
    "reactions": {},
    "attachments": [],
    "client_msg_id": "c1f0-docs-0001"
  },
  "users": {
    "3": {
      "id": 3,
      "nickname": "Aiko",
      "role": "student",
      "inactive": false,
      "removed": false,
      "avatar": "/api/blob/avatar/faf7634aa554d870f342282563797c3ed9c8a75d4be7cda260…"
    }
  },
  "duplicate": false
}
```

**Example (the same `client_msg_id` sent again):**

```bash
curl -s -X POST \
  -b student.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{
    "body": "Hello from the API example. @MsRivera, is the board ready?",
    "client_msg_id": "c1f0-docs-0001"
  }' \
  "$HUB/api/channels/2/messages"
```

```
HTTP 200
{
  "message": {
    "id": 25,
    "channel_id": 2,
    "author_id": 3,
    "body": "Hello from the API example. @MsRivera, is the board ready?",
    "created_at": "2026-12-02T06:49:36.938203Z",
    "edited_at": null,
    "deleted": null,
    "pinned": false,
    "system": null,
    "mentions": [{"inactive": false, "n": "MsRivera", "u": 1}],
    "broadcast": [],
    "mentions_me": false,
    "reply_to": null,
    "reactions": {},
    "attachments": [],
    "client_msg_id": "c1f0-docs-0001"
  },
  "users": {
    "3": {
      "id": 3,
      "nickname": "Aiko",
      "role": "student",
      "inactive": false,
      "removed": false,
      "avatar": "/api/blob/avatar/faf7634aa554d870f342282563797c3ed9c8a75d4be7cda260…"
    }
  },
  "duplicate": true
}
```

**Example (an empty message):**

```bash
curl -s -X POST \
  -b student.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"body":"  "}' \
  "$HUB/api/channels/2/messages"
```

```
HTTP 400
{"error": "message_empty"}
```

## POST `/api/channels/{id}/attachments`

**Who may call it:** Any active user who can read the channel and may post there. **Success:** HTTP 201.

Uploads one photo to be sent with the next message (H-28 to H-31, H-33). The photo is decoded in a helper process, turned upright, converted to sRGB, limited to 1920 pixels on its long side, stored as JPEG without any metadata, and a thumbnail is made. A photo that is not sent within 24 hours is forgotten. At most 10 uploads per minute for students and validators (teachers are exempt); refused files count too.

**Path parameters**

- `id` (integer): the channel id.

**Request body (raw bytes, not JSON):** the photo file, up to 10 MB (`10485760` bytes). JPEG, PNG, WebP, GIF or HEIC (HEIC only where the hub PC can decode it). Send it with `--data-binary`.

**Response fields**

- `attachment` (object): `{id, w, h, bytes, url, thumb}`: the photo id for the next message, its size in pixels and bytes, and the two addresses (`/api/attachments/<id>/full` and `/api/attachments/<id>/thumb`).

**Errors**

- 404 `not_found`: the channel is not readable.
- 403 `channel_frozen, read_only, channel_locked, muted`: the caller may not post here.
- 413 `photo_too_large`: more than 10 MB (`max_mb`: 10); 413 `too_large` is not used on this route.
- 422 `image_unsupported, image_incomplete, image_too_small, image_heic_unavailable, image_timeout, image_worker_failed, image_too_large`: the photo cannot be used (texts in @tbl:error-codes).
- 429 `flood`: more than 10 uploads in 60 seconds; `Retry-After: 10`.

**Example:**

```bash
curl -s -X POST \
  -b student.txt \
  -H 'X-CHUB: 1' \
  --data-binary @photo.jpg \
  "$HUB/api/channels/2/attachments"
```

```
HTTP 201
{
  "attachment": {
    "id": 1,
    "w": 800,
    "h": 600,
    "bytes": 22815,
    "url": "/api/attachments/1/full",
    "thumb": "/api/attachments/1/thumb"
  }
}
```

## GET `/api/attachments/{id}/{kind}`

**Who may call it:** Any active user who can read the channel of the message. **Success:** HTTP 200.

The photo. It is visible to the channel's readers once the message was sent and not deleted, and to the uploader while it waits. A deleted message hides its photos (H-31). `Cache-Control: private, max-age=86400`, `Content-Disposition: inline`, and a fixed content type (S-09).

**Path parameters**

- `id` (integer): the attachment id.
- `kind` (string): `full` (JPEG) or `thumb` (WebP).

**Response fields**

- `(image)` (JPEG or WebP): the photo.

**Errors**

- 404 `not_found`: no such photo, wrong `kind`, or the caller may not see it.

**Example:**

```bash
curl -s -b student.txt "$HUB/api/attachments/1/thumb"
```

```
HTTP 200
content-type: image/webp
content-disposition: inline
etag: "72c07c2082a71e81c5d90c4c9b6efd7d"
cache-control: private, max-age=86400
(image/webp, 2608 bytes)
```

## GET `/api/channels/{id}/pins`

**Who may call it:** Any active user who can read the channel. **Success:** HTTP 200.

The pinned messages of the channel, oldest first.

**Path parameters**

- `id` (integer): the channel id.

**Response fields**

- `messages` (array of Message): the pinned messages.
- `users` (object): the author map.

**Errors**

- 404 `not_found`: the channel is not readable.

**Example:**

```bash
curl -s -b student.txt "$HUB/api/channels/2/pins"
```

```
HTTP 200
{
  "messages": [
    {
      "id": 25,
      "channel_id": 2,
      "author_id": 3,
      "body": "Hello from the API example. @MsRivera, is the board ready?",
      "created_at": "2026-12-02T06:49:36.938203Z",
      "edited_at": null,
      "deleted": null,
      "pinned": true,
      "system": null,
      "mentions": [{"inactive": false, "n": "MsRivera", "u": 1}],
      "broadcast": [],
      "mentions_me": false,
      "reply_to": null,
      "reactions": {},
      "attachments": [],
      "client_msg_id": "c1f0-docs-0001"
    }
  ],
  "users": {
    "3": {
      "id": 3,
      "nickname": "Aiko",
      "role": "student",
      "inactive": false,
      "removed": false,
      "avatar": "/api/blob/avatar/faf7634aa554d870f342282563797c3ed9c8a75d4be7cda260…"
    }
  }
}
```

## GET `/api/channels/{id}/members`

**Who may call it:** Any active user who can read the channel. **Success:** HTTP 200.

The people who can read the channel, sorted by nickname, for the list at the side of the chat. Disabled and removed people are left out. The `muted` mark is only true for teachers asking.

**Path parameters**

- `id` (integer): the channel id.

**Response fields**

- `members` (array): `{id, nickname, role, avatar, muted}`.

**Errors**

- 404 `not_found`: the channel is not readable.

**Example:**

```bash
curl -s -b student.txt "$HUB/api/channels/2/members"
```

```
HTTP 200
{
  "members": [
    {
      "id": 3,
      "nickname": "Aiko",
      "role": "student",
      "avatar": "/api/blob/avatar/faf7634aa554d870f342282563797c3ed9c8a75d4be7cda260…",
      "muted": false
    }
    …
  ]
}
```

## GET `/api/chat/search`

**Who may call it:** Any active user. **Success:** HTTP 200.

Searches the messages of the channels the caller can read now, newest first, 25 per page. The match is a case-insensitive part-of-word match after Unicode folding (so `strasse` finds `Straße`). Deleted and automatic messages are never found. At most 30 searches per minute.

**Query parameters**

- `q` (string; 2-100 characters after trimming; may be empty when `from` or `has` is given): the text to find; `%` and `_` are plain characters.
- `channel` (integer; a channel id): search only this channel.
- `from` (integer; a user id): only messages of this author.
- `has` (string; `photo`): only messages with a photo.
- `before` (integer; a message id): the next older page (use the last id of the previous page).

**Response fields**

- `results` (array of Message): each message also has `channel_name`.
- `users` (object): the author map.
- `more` (boolean): there are older matches.

**Errors**

- 400 `search_query`: the text is shorter than 2 or longer than 100 characters (`min`, `max`) and no `from` or `has` filter is given.
- 404 `not_found`: `channel` is not readable.
- 429 `search_rate`: more than 30 searches in 60 seconds; `Retry-After: 10`.

**Example:**

```bash
curl -s -b student.txt "$HUB/api/chat/search?q=board&channel=2"
```

```
HTTP 200
{
  "results": [
    {
      "id": 25,
      "channel_id": 2,
      "author_id": 3,
      "body": "Hello from the API example. @MsRivera, is the board ready?",
      "created_at": "2026-12-02T06:49:36.938203Z",
      "edited_at": null,
      "deleted": null,
      "pinned": true,
      "system": null,
      "mentions": [{"inactive": false, "n": "MsRivera", "u": 1}],
      "broadcast": [],
      "mentions_me": false,
      "reply_to": null,
      "reactions": {},
      "attachments": [],
      "client_msg_id": "c1f0-docs-0001",
      "channel_name": "general"
    }
  ],
  "users": {
    "3": {
      "id": 3,
      "nickname": "Aiko",
      "role": "student",
      "inactive": false,
      "removed": false,
      "avatar": "/api/blob/avatar/faf7634aa554d870f342282563797c3ed9c8a75d4be7cda260…"
    }
  },
  "more": false
}
```

## POST `/api/channels/{id}/read`

**Who may call it:** Any active user who can read the channel. **Success:** HTTP 200.

Marks messages as read. The server keeps the highest value; it never goes back (H-14).

**Path parameters**

- `id` (integer): the channel id.

**Request body (JSON object)**

- `last_read_id` (integer, optional; 0 or more; values above the newest message are cut; default: the newest message): the last message the person has seen.

**Response fields**

- `last_read_id` (integer): the stored value.
- `unread` (integer): unread messages now (at most 100).
- `mentions` (integer): unread mentions now.

**Errors**

- 404 `not_found`: the channel is not readable.
- 400 `bad_request`: `last_read_id` is not a non-negative integer.

**Example:**

```bash
curl -s -X POST \
  -b student.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{}' \
  "$HUB/api/channels/2/read"
```

```
HTTP 200
{"last_read_id": 26, "unread": 0, "mentions": 0}
```

## PATCH `/api/messages/{id}`

**Who may call it:** The message's author. **Success:** HTTP 200.

Edits the text within 15 minutes after the message was sent (H-09). The old text is kept in the history that teachers can read. Sending the same text changes nothing. At most 10 edits per minute.

**Path parameters**

- `id` (integer): the message id.

**Request body (JSON object)**

- `body` (string, required; 1-4000 characters after cleaning): the new text.

**Response fields**

- `message` (Message): the message with `edited_at`.
- `users` (object): the author map.

**Errors**

- 404 `not_found`: no such message or channel not readable.
- 403 `forbidden`: the caller is not the author.
- 403 `channel_frozen, read_only, channel_locked, muted`: the caller may not post here now.
- 409 `message_deleted`: the message was deleted.
- 409 `edit_window`: more than 15 minutes have passed.
- 400 `message_empty, message_length`: the new text is empty or too long.
- 429 `flood`: more than 10 edits in 60 seconds.

**Example:**

```bash
curl -s -X PATCH \
  -b student.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"body": "Hello from the API example. @MsRivera, is th…"}' \
  "$HUB/api/messages/25"
```

```
HTTP 200
{
  "message": {
    "id": 25,
    "channel_id": 2,
    "author_id": 3,
    "body": "Hello from the API example. @MsRivera, is the board ready for 14:00?",
    "created_at": "2026-12-02T06:49:36.938203Z",
    "edited_at": "2026-12-02T06:49:37.612190Z",
    "deleted": null,
    "pinned": true,
    "system": null,
    "mentions": [{"inactive": false, "n": "MsRivera", "u": 1}],
    "broadcast": [],
    "mentions_me": false,
    "reply_to": null,
    "reactions": {},
    "attachments": [],
    "client_msg_id": "c1f0-docs-0001"
  },
  "users": {
    "3": {
      "id": 3,
      "nickname": "Aiko",
      "role": "student",
      "inactive": false,
      "removed": false,
      "avatar": "/api/blob/avatar/faf7634aa554d870f342282563797c3ed9c8a75d4be7cda260…"
    }
  }
}
```

## DELETE `/api/messages/{id}`

**Who may call it:** The message's author, or a teacher. **Success:** HTTP 200.

Deletes a message. The author's deletion leaves a tombstone ("deleted") with no text. A teacher's deletion of another person's message also leaves a tombstone, and the original text and photo ids are kept in the audit log (H-10). Deleting a deleted message returns it unchanged. A pin is removed.

**Path parameters**

- `id` (integer): the message id.

**Request body (JSON object)**

- `reason` (string, optional; at most 300 characters are kept): why (written to the audit log for teacher deletions).

**Response fields**

- `message` (Message): the tombstone: `body` is empty, `deleted` is `author` or `teacher`.
- `users` (object): the author map.

**Errors**

- 404 `not_found`: no such message or channel not readable.
- 403 `forbidden`: the caller is neither the author nor a teacher.
- 403 `channel_frozen`: the channel is archived.

**Example:**

```bash
curl -s -X DELETE -b student.txt -H 'X-CHUB: 1' "$HUB/api/messages/27"
```

```
HTTP 200
{
  "message": {
    "id": 27, "channel_id": 2, "author_id": 3, "body": "",
    "created_at": "2026-12-02T06:49:37.645310Z", "edited_at": null, "deleted": "author",
    "pinned": false, "system": null, "mentions": [], "broadcast": [],
    "mentions_me": false, "reply_to": null, "reactions": {}, "attachments": [],
    "client_msg_id": null
  },
  "users": {
    "3": {
      "id": 3,
      "nickname": "Aiko",
      "role": "student",
      "inactive": false,
      "removed": false,
      "avatar": "/api/blob/avatar/faf7634aa554d870f342282563797c3ed9c8a75d4be7cda260…"
    }
  }
}
```

## POST `/api/messages/{id}/reactions`

**Who may call it:** Any active user who can read the channel. **Success:** HTTP 200.

Switches one emoji reaction of the caller on a message on or off (H-13). One emoji is one reaction; the variation selector U+FE0F is ignored so that two spellings of the same heart are one. At most 20 different emoji on one message and 30 reactions per minute.

**Path parameters**

- `id` (integer): the message id.

**Request body (JSON object)**

- `kind` (string, required; one emoji (a single grapheme such as a symbol, a skin-tone emoji, a family, a flag or a keycap), at most 32 characters): the reaction.

**Response fields**

- `on` (boolean): `true` when the reaction is now on, `false` when it was switched off.
- `reactions` (object): all reactions of the message as `{emoji: {n, mine}}`.

**Errors**

- 404 `not_found`: no such message or channel not readable.
- 400 `reaction_invalid`: not a single emoji.
- 403 `channel_frozen`: the channel is archived.
- 409 `message_deleted`: the message was deleted.
- 409 `reaction_limit`: the message already has 20 different emoji (`max`).
- 429 `flood`: more than 30 reactions in 60 seconds.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"kind":"👍"}' \
  "$HUB/api/messages/25/reactions"
```

```
HTTP 200
{
  "on": true,
  "reactions": {"👍": {"n": 1, "mine": true}}
}
```

**Example (text instead of an emoji):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"kind":"thumbs up"}' \
  "$HUB/api/messages/25/reactions"
```

```
HTTP 400
{"error": "reaction_invalid"}
```

## POST `/api/messages/{id}/pin`

**Who may call it:** Teacher. **Success:** HTTP 200.

Pins or unpins a message; at most 50 pinned messages per channel (H-12). The change is audited.

**Path parameters**

- `id` (integer): the message id.

**Request body (JSON object)**

- `pinned` (boolean, optional; default `true`): `true` pins, `false` unpins.

**Response fields**

- `message` (Message): the message.
- `users` (object): the author map.

**Errors**

- 404 `not_found`: no such message.
- 403 `forbidden`: the caller is not a teacher.
- 403 `channel_frozen`: the channel is archived.
- 409 `message_deleted`: the message was deleted.
- 409 `pin_limit`: 50 messages are pinned already (`max`).

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"pinned":false}' \
  "$HUB/api/messages/25/pin"
```

```
HTTP 200
{
  "message": {
    "id": 25,
    "channel_id": 2,
    "author_id": 3,
    "body": "Hello from the API example. @MsRivera, is the board ready for 14:00?",
    "created_at": "2026-12-02T06:49:36.938203Z",
    "edited_at": "2026-12-02T06:49:37.612190Z",
    "deleted": null,
    "pinned": false,
    "system": null,
    "mentions": [{"inactive": false, "n": "MsRivera", "u": 1}],
    "broadcast": [],
    "mentions_me": true,
    "reply_to": null,
    "reactions": {"👍": {"n": 1, "mine": true}},
    "attachments": []
  },
  "users": {
    "3": {
      "id": 3,
      "nickname": "Aiko",
      "role": "student",
      "inactive": false,
      "removed": false,
      "avatar": "/api/blob/avatar/faf7634aa554d870f342282563797c3ed9c8a75d4be7cda260…"
    }
  }
}
```

## GET `/api/messages/{id}/history`

**Who may call it:** Teacher. **Success:** HTTP 200.

The earlier texts of a message: every edit and the text before a deletion, oldest first (H-09).

**Path parameters**

- `id` (integer): the message id.

**Response fields**

- `history` (array): `{body, changed_at, kind}`; `kind` is `edit` or `delete`.

**Errors**

- 404 `not_found`: no such message.

**Example:**

```bash
curl -s -b teacher.txt "$HUB/api/messages/25/history"
```

```
HTTP 200
{
  "history": [
    {
      "body": "Hello from the API example. @MsRivera, is the board ready?",
      "changed_at": "2026-12-02T06:49:37.605078Z",
      "kind": "edit"
    }
  ]
}
```

## POST `/api/channels/{id}/mute`

**Who may call it:** Teacher. **Success:** HTTP 200.

Mutes a person in one channel or everywhere, or lifts a mute (H-25). A muted person can read but not post, edit or upload. Teachers cannot be muted.

**Path parameters**

- `id` (integer): the channel id.

**Request body (JSON object)**

- `user_id` (integer, required; an existing user (not a teacher)): whom to mute.
- `duration` (string, required; `10m`, `1h`, `1d`, `until_lifted`, or `lift`): how long; `lift` ends the person's open mute in this scope.
- `scope` (string, optional; `channel` (default) or `global`): where the mute applies. `global` covers every channel.
- `reason` (string, optional; at most 300 characters are kept): why (audited).

**Response fields**

- `mute_id` (integer): the new mute (when muting).
- `until` (string or null): when the mute ends; `null` for `until_lifted`.
- `scope` (string): `channel` or `global`.
- `lifted` (integer): for `lift`: how many mutes were ended (instead of the three fields above).

**Errors**

- 400 `missing_fields`: `user_id` or `duration` is missing.
- 400 `bad_request`: `user_id` is not an integer, `duration` or `scope` is not allowed.
- 404 `not_found`: no such channel.
- 404 `user_not_found`: no such user.
- 409 `cannot_mute_teacher`: the target is a teacher.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"user_id":4,"duration":"10m","reason":"Too many messages"}' \
  "$HUB/api/channels/2/mute"
```

```
HTTP 200
{"mute_id": 1, "until": "2026-12-02T06:59:37.742162Z", "scope": "channel"}
```

**Example (a teacher):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"user_id":1,"duration":"1h"}' \
  "$HUB/api/channels/2/mute"
```

```
HTTP 409
{"error": "cannot_mute_teacher"}
```

## GET `/api/channels/{id}/mutes`

**Who may call it:** Teacher. **Success:** HTTP 200.

The mutes that are active in this channel, including global ones.

**Path parameters**

- `id` (integer): the channel id.

**Response fields**

- `mutes` (array): `{id, user_id, scope, until, reason, created_at}`.

**Errors**

- 404 `not_found`: no such channel.

**Example:**

```bash
curl -s -b teacher.txt "$HUB/api/channels/2/mutes"
```

```
HTTP 200
{
  "mutes": [
    {
      "id": 1,
      "user_id": 4,
      "scope": "channel",
      "until": "2026-12-02T06:59:37.742162Z",
      "reason": "Too many messages",
      "created_at": "2026-12-02T06:49:37.742096Z"
    }
  ]
}
```

## POST `/api/channels/{id}/lock`

**Who may call it:** Teacher. **Success:** HTTP 200.

Locks a channel so that only teachers can post, or unlocks it (audited).

**Path parameters**

- `id` (integer): the channel id.

**Request body (JSON object)**

- `locked` (boolean, required; `true` or `false`): the new state.

**Response fields**

- `locked` (boolean): the state now.

**Errors**

- 404 `not_found`: no such channel.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"locked":true}' \
  "$HUB/api/channels/2/lock"
```

```
HTTP 200
{"locked": true}
```

**Example (a student writes into the locked channel):**

```bash
curl -s -X POST \
  -b student.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"body":"Can I write?"}' \
  "$HUB/api/channels/2/messages"
```

```
HTTP 403
{"error": "channel_locked"}
```

## POST `/api/channels/{id}/slowmode`

**Who may call it:** Teacher. **Success:** HTTP 200.

Sets slow mode: each non-teacher may post once per this many seconds in the channel (audited). `0` switches it off.

**Path parameters**

- `id` (integer): the channel id.

**Request body (JSON object)**

- `seconds` (integer, required; 0-3600): the wait between two messages of one person.

**Response fields**

- `slow_mode_s` (integer): the value now.

**Errors**

- 404 `not_found`: no such channel.
- 400 `bad_request`: `seconds` is not an integer between 0 and 3600.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"seconds":30}' \
  "$HUB/api/channels/2/slowmode"
```

```
HTTP 200
{"slow_mode_s": 30}
```

# Poll and notifications {#sec:api-notify}

Routes of `hub/api/notify.py`. The web page does not keep a connection open; it asks `GET /api/poll` every few seconds, and one answer carries everything that changed: new, edited, deleted and pinned chat messages, unread counts, notifications and the version numbers of the boards (H-15, H-26). Anybody who writes a script that follows the hub should use the same route.

**The poll protocol.**

1. The first call has no `cursor`. The answer has `changed: true`, a `cursor`, the unread counts and the 20 newest notifications, but no messages (a new page loads its message pages with `GET /api/channels/{id}/messages`).
2. Every next call sends the `cursor` of the last answer. When nothing changed since that cursor the answer is small: `{server_now, next_poll_ms, changed: false, cursor}` with the same cursor.
3. When something changed, the answer holds the messages that were created, edited, deleted, reacted to or pinned since the cursor in the channels the caller can read (at most 200 per answer), the notifications newer than the cursor (at most 100), the unread counts and the board versions. Use the new `cursor` from then on.
4. When `more` is `true` there is more to fetch: send the new cursor at once, without waiting. When `reset` is `true` the cursor was too old (the hub keeps the last 20000 events): drop the cached messages and load the pages again.
5. Otherwise wait `next_poll_ms` milliseconds before the next call. The hub gives 3 seconds with a visible page (`visible=1`) and 30 seconds with a hidden one (`visible=0`), each changed randomly by up to 20 %, and more when many pages poll at once (never below 2 or above 60 seconds). A page that follows this value keeps the load low even with 50 or more open pages.

The cursor is a text of three parts, `<event number>.<notification id>.<signature>`; treat it as opaque. The signature changes when the list of channels, read marks, unread count, board versions or channel locks change, so a change without a message also gives `changed: true`.

## GET `/api/poll`

**Who may call it:** Any active user. **Success:** HTTP 200.

See the protocol above. The answer is never cached (`Cache-Control: no-store`).

**Query parameters**

- `cursor` (string; the `cursor` of the last answer; omit it for the first call): where the caller stopped.
- `visible` (integer; `1` (default) or `0`): `0` means the page is hidden, so `next_poll_ms` is longer.

**Response fields**

- `server_now` (string): the hub's clock.
- `next_poll_ms` (integer): milliseconds to wait before the next call.
- `changed` (boolean): `false` when nothing changed since `cursor`; then only `server_now`, `next_poll_ms`, `changed` and `cursor` are present.
- `cursor` (string): the cursor to send next time.
- `more` (boolean): send the new cursor at once.
- `reset` (boolean): the cursor was too old; reload the message pages.
- `channels` (array of integer): ids of the channels the caller can read.
- `messages` (array of Message): the messages that changed since the cursor (empty on the first call), see @tbl:obj-message. A deleted message arrives as a tombstone.
- `users` (object): the authors of those messages by id.
- `unread` (object): `{channel id: unread count}` (each at most 100).
- `mentions` (object): `{channel id: unread mentions}` (only channels with mentions).
- `notifications` (object): `{unread, items}`: the unread count and the new notifications (@tbl:obj-notification).
- `board_versions` (object): `{challenge short name: snapshot version}`; read the board again when a number grows. Drafts are listed for teachers only.

**Example (first call, no cursor):**

```bash
curl -s -b student.txt "$HUB/api/poll"
```

```
HTTP 200
{
  "server_now": "2026-12-02T06:49:37.942656Z",
  "next_poll_ms": 2441,
  "changed": true,
  "cursor": "32.3429.42fb869709",
  "more": false,
  "reset": false,
  "channels": [1, 2, 3, …],
  "messages": [],
  "users": {},
  "unread": {"1": 3, "2": 0, "3": 4, "4": 3, "11": 2, "5": 0, "22": 0, "26": 0},
  "mentions": {"1": 2},
  "notifications": {
    "unread": 11,
    "items": [
      {
        "id": 28,
        "kind": "commit_active",
        "payload": {"challenge": "fruit-2026", "pressed_by": 3, "sha7": "51f94fa"},
        "created_at": "2026-12-01T08:15:46.916067Z",
        "read": false
      }
      …
    ]
  },
  "board_versions": {
    "fruit-2026": 171,
    "starter-round": 23,
    "night-league": 8,
    "team-vision": 98,
    "docs-demo": 4
  }
}
```

**Example (nothing changed):**

```bash
curl -s -b student.txt "$HUB/api/poll?cursor=32.3429.42fb869709&visible=1"
```

```
HTTP 200
{
  "server_now": "2026-12-02T06:49:37.966473Z",
  "next_poll_ms": 2723,
  "changed": true,
  "cursor": "32.3429.a2e0c3725c",
  "more": false,
  "reset": false,
  "channels": [1, 2, 3, …],
  "messages": [],
  "users": {},
  "unread": {"1": 3, "2": 0, "3": 4, "4": 3, "11": 2, "5": 0, "22": 0, "26": 0},
  "mentions": {"1": 2},
  "notifications": {"unread": 11, "items": []},
  "board_versions": {
    "fruit-2026": 172,
    "starter-round": 23,
    "night-league": 8,
    "team-vision": 98,
    "docs-demo": 4
  }
}
```

**Example (a new message arrived):**

```bash
curl -s -b student.txt "$HUB/api/poll?cursor=32.3429.a2e0c3725c&visible=1"
```

```
HTTP 200
{
  "server_now": "2026-12-02T06:49:37.991598Z",
  "next_poll_ms": 2501,
  "changed": true,
  "cursor": "33.3429.a2e0c3725c",
  "more": false,
  "reset": false,
  "channels": [1, 2, 3, …],
  "messages": [
    {
      "id": 28, "channel_id": 2, "author_id": 1,
      "body": "Poll example: the board is ready.",
      "created_at": "2026-12-02T06:49:37.976669Z", "edited_at": null, "deleted": null,
      "pinned": false, "system": null, "mentions": [], "broadcast": [],
      "mentions_me": false, "reply_to": null, "reactions": {}, "attachments": []
    }
  ],
  "users": {
    "1": {
      "id": 1,
      "nickname": "MsRivera",
      "role": "teacher",
      "inactive": false,
      "removed": false,
      "avatar": null
    }
  },
  "unread": {"1": 3, "2": 1, "3": 4, "4": 3, "11": 2, "5": 0, "22": 0, "26": 0},
  "mentions": {"1": 2},
  "notifications": {"unread": 11, "items": []},
  "board_versions": {
    "fruit-2026": 172,
    "starter-round": 23,
    "night-league": 8,
    "team-vision": 98,
    "docs-demo": 4
  }
}
```

## GET `/api/notifications`

**Who may call it:** Any active user. **Success:** HTTP 200.

The caller's notifications, newest first. The hub keeps the newest 200 per person. A notice that repeats (for example new chat mentions or finished evals of one challenge) replaces the unread earlier one and carries a `count` in its payload.

**Query parameters**

- `limit` (integer; 1-200; default 50): how many to return.
- `before` (integer; a notification id): only older notifications (paging).
- `unread` (string; `1`): only unread notifications.

**Response fields**

- `notifications` (array): see @tbl:obj-notification.
- `unread` (integer): the number of unread notifications.

**Example:**

```bash
curl -s -b student.txt "$HUB/api/notifications?limit=3"
```

```
HTTP 200
{
  "notifications": [
    {
      "id": 3429,
      "kind": "eval_done",
      "payload": {
        "challenge": "fruit-2026",
        "count": 132,
        "eval_number": 132,
        "final": false,
        "score": 57.4780188755344,
        "state": "ok"
      },
      "created_at": "2026-12-02T06:49:37.098710Z",
      "read": false
    }
    …
  ],
  "unread": 11
}
```

## POST `/api/notifications/read`

**Who may call it:** Any active user. **Success:** HTTP 200.

Marks notifications as read. Send exactly one of `ids`, `all` or `up_to`; if several are sent, `all` wins, then `ids`.

**Request body (JSON object)**

- `ids` (array of integer, optional; up to 200 ids are used): the notifications to mark.
- `all` (boolean, optional; `true`): mark every unread notification.
- `up_to` (integer, optional; a notification id): mark every unread notification with an id up to this one.

**Response fields**

- `marked` (integer): how many were changed.
- `unread` (integer): unread notifications now.

**Errors**

- 400 `bad_request`: none of the three fields is usable.

**Example:**

```bash
curl -s -X POST \
  -b student.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"ids":[3429,3427]}' \
  "$HUB/api/notifications/read"
```

```
HTTP 200
{"marked": 2, "unread": 9}
```

**Example (nothing to mark):**

```bash
curl -s -X POST \
  -b student.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{}' \
  "$HUB/api/notifications/read"
```

```
HTTP 400
{"error": "bad_request"}
```

# Administration: home queue, site settings, audit, health, results export {#sec:api-admin}

Routes of `hub/api/admin.py` and the Gogs relink in the same module. Rules A-01 to A-13, O-35 to O-56, GR-25, GR-27, T-12, S-13 in `docs/edge-cases.md`.

## GET `/api/home`

**Who may call it:** Teacher or validator. **Success:** HTTP 200.

The "Needs you" queue of the Home page. A validator gets only `server_now` and `flags`; a teacher gets everything.

**Response fields**

- `server_now` (string): the hub's clock.
- `signups` (array): teachers only: up to 50 waiting sign-ups, oldest first: `{id, username, nickname, name, requested_role, gogs_state, created_at}`.
- `group_proposals` (array): teachers only: up to 50 groups waiting for a decision: `{id, name, slug}`.
- `gt_inbox` (integer): teachers only: validator photos waiting for a decision.
- `finals_waiting` (array): teachers only: challenges in `final_review`: `{slug, title}`.
- `alerts` (array): teachers only: problems, each an object with `kind` and extra fields. Kinds: `sandbox_not_ready`, `needs_calibration`, `gogs` (with the health fields `state`, `since`, `failures`, `detail`), `clock_jump`, `backup_failed` (`at`, `error`), `backup_warning` (`at`, `warnings`), `no_backup_yet`, `disk_low` (`free_gb`, `read_only`), `engine_disk_low` (`free_gb`, `paused`), `signup_refused` (`n`), `gogs_ids_reset`, and the calibration-drift alert.
- `flags` (array): up to 50 open flags: `{id, kind, created_at, slug}`.

**Errors**

- 404 `not_found`: the caller is a student.

**Example (teacher):**

```bash
curl -s -b teacher.txt "$HUB/api/home"
```

```
HTTP 200
{
  "server_now": "2026-12-02T06:49:38.048162Z",
  "signups": [
    {
      "id": 30, "username": "jonas", "nickname": "Jonas", "name": "Jonas Berg",
      "requested_role": "student", "gogs_state": "verified",
      "created_at": "2026-12-01T08:14:16.916067Z"
    }
    …
  ],
  "group_proposals": [],
  "gt_inbox": 8,
  "finals_waiting": [],
  "alerts": [{"kind": "no_backup_yet"}],
  "flags": [
    {
      "id": 2,
      "kind": "copy",
      "created_at": "2026-12-01T11:42:38.916067Z",
      "slug": "fruit-2026"
    }
    …
  ]
}
```

**Example (validator):**

```bash
curl -s -b validator.txt "$HUB/api/home"
```

```
HTTP 200
{
  "server_now": "2026-12-02T06:49:38.060889Z",
  "flags": [
    {
      "id": 2,
      "kind": "copy",
      "created_at": "2026-12-01T11:42:38.916067Z",
      "slug": "fruit-2026"
    }
    …
  ]
}
```

## GET `/api/admin/health`

**Who may call it:** Teacher. **Success:** HTTP 200.

The state of the machine and the services behind the hub, for the Health page.

**Response fields**

- `version` (string): hub version.
- `server_now` (string): the hub's clock.
- `timezone` (string): the site's time zone name.
- `sandbox_ok` (boolean): the self-test passed.
- `engine_ok` (boolean): the container engine answers.
- `gogs` (object): `{state, since, failures}` (and `detail`): `state` is `ok`, `unknown`, `unreachable`, `token_rejected` or `forbidden`.
- `clock_jump` (object or null): set when the hub saw the computer clock jump; `null` otherwise.
- `needs_calibration` (boolean): `true` after `cores` or `memory_mb` changed: run **Calibrate**.
- `backup` (object or null): the last backup's status (`ok`, `at`, `error`, `warnings`), or `null` if none ran.
- `disk` (object): `{free_gb, total_gb}` of the data disk.
- `engine_disk` (object or null): the sandbox engine's disk state (`state` `low` or `full`, `free_gb`), or `null`.
- `queue` (object): `{lane: number of queued or running jobs}`.
- `audit_chain_ok` (boolean): the audit hash chain is intact.

**Example:**

```bash
curl -s -b teacher.txt "$HUB/api/admin/health"
```

```
HTTP 200
{
  "version": "0.1.0-dev",
  "server_now": "2026-12-02T06:49:38.069574Z",
  "timezone": "Europe/Berlin",
  "sandbox_ok": true,
  "engine_ok": true,
  "gogs": {"failures": 0, "since": null, "state": "ok"},
  "clock_jump": null,
  "needs_calibration": false,
  "backup": null,
  "disk": {"free_gb": 179.8, "total_gb": 1455.0},
  "engine_disk": null,
  "queue": {"default": 1},
  "audit_chain_ok": true
}
```

## POST `/api/admin/calibrate`

**Who may call it:** Teacher. **Success:** HTTP 200.

Runs the sandbox self-test on this machine (the same as `chub selftest`): clock and disk, the private engine, the sandbox image, six limit probes (no network, read-only file system, no privileges, memory, process count, CPU pinning), a memory-eater, and a tiny miner run that is scored. On success the hub stores `sandbox_ok`, stores the echo baseline time, clears `needs_calibration`, and live evals resume (O-42, T-11, O-56). The call takes several seconds. The result is written to the audit log.

**Request body:** none (send nothing, or `{}`).

**Response fields**

- `ok` (boolean): all checks passed or only warned.
- `sandbox_ok` (boolean): the sandbox may run student code.
- `checks` (array): `{name, ok, level, detail, fix}` per check; `level` is `pass`, `warn` or `fail`; `fix` says what to do when it fails.
- `echo_baseline_ms` (number): the time a do-nothing miner needs per image on this machine.
- `image_id` (string): the id of the sandbox image.
- `info` (object): `{cgroup, kernel, python, version}`.
- `at` (string): when the test ran (UTC).

**Example (the real result of this self-test from the offline install test, `bundle/out/airgap-selftest.json`):**

```bash
curl -s -X POST -b teacher.txt -H 'X-CHUB: 1' "$HUB/api/admin/calibrate"
```

```
HTTP 200
{
  "ok": true,
  "sandbox_ok": true,
  "checks": [
    {
      "name": "clock",
      "ok": true,
      "level": "pass",
      "detail": "The computer clock reads 2026-12-01T04:39 UTC.",
      "fix": "Set the date and time of this computer first (the bundle was built on …"
    }
    …
  ],
  "echo_baseline_ms": 0.96,
  "image_id": "sha256:87be488f8f90624107eb2d76029eda677bb1adea9fb3fd4204804d2bc8a65310",
  "info": {
    "cgroup": "v2",
    "kernel": "6.8.0-151-generic",
    "python": "3.12.16",
    "version": "0.1.0-dev"
  },
  "at": "2026-12-01T04:39:40.718643Z"
}
```

## GET `/api/admin/settings`

**Who may call it:** Teacher. **Success:** HTTP 200.

The site settings.

**Response fields**

- `site_name` (string): the name in the page header (default `Challenge Hub`).
- `signup_open` (boolean): whether `POST /api/signup` is allowed (default `true`).
- `default_theme` (string): theme id for people who chose none (default `midnight`).
- `hidden_themes` (array of string): themes left out of the gallery (default none).
- `nickname_scripts` (array of string): alphabets allowed in nicknames and group names (default `["LATIN"]`; others, for example `CYRILLIC`, `GREEK`, `HANGUL`, `CJK`, work when the site fonts have them).
- `allowed_hosts` (array of string): host names (besides IP addresses and `localhost`) that the hub accepts in the `Host` header (default none; S-12).
- `per_ip_limits` (boolean): whether sign-in and sign-up limits count per client address (default `true`; switch it off when every client arrives from one address, for example behind a port proxy).
- `verify_repo_default` (string): the repository name for personal `.verify` files (default `tv-verify`).

**Example:**

```bash
curl -s -b teacher.txt "$HUB/api/admin/settings"
```

```
HTTP 200
{
  "site_name": "Challenge Hub · DEMO", "signup_open": true, "default_theme": "midnight",
  "hidden_themes": [], "nickname_scripts": ["LATIN"], "allowed_hosts": [],
  "per_ip_limits": true, "verify_repo_default": "tv-verify"
}
```

## PATCH `/api/admin/settings`

**Who may call it:** Teacher. **Success:** HTTP 200.

Changes site settings. Send only the keys to change. Every changed key is audited and can be reverted as one batch (A-03). All keys are checked for their type first; the first wrong one stops the call, but keys before it in the body were already saved.

**Request body (JSON object)**

- `site_name` (string, optional): the site name.
- `signup_open` (boolean, optional): allow sign-ups.
- `default_theme` (string, optional): default theme id.
- `hidden_themes` (array of string, optional; strings only): themes to hide.
- `nickname_scripts` (array of string, optional; strings only): allowed alphabets.
- `allowed_hosts` (array of string, optional; strings only): extra host names.
- `per_ip_limits` (boolean, optional): count limits per address.
- `verify_repo_default` (string, optional): default verify repository.

**Response fields**

- `(settings)` (object): all site settings after the change, as in `GET /api/admin/settings`.

**Errors**

- 400 `unknown_fields`: a key is not a site setting (`fields`).
- 400 `setting_type`: a value has the wrong type (`key`).

**Example:**

```bash
curl -s -X PATCH \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"site_name":"Class 2A Challenge Hub"}' \
  "$HUB/api/admin/settings"
```

```
HTTP 200
{
  "site_name": "Class 2A Challenge Hub", "signup_open": true,
  "default_theme": "midnight", "hidden_themes": [], "nickname_scripts": ["LATIN"],
  "allowed_hosts": [], "per_ip_limits": true, "verify_repo_default": "tv-verify"
}
```

**Example (a wrong type):**

```bash
curl -s -X PATCH \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"signup_open":"no"}' \
  "$HUB/api/admin/settings"
```

```
HTTP 400
{"error": "setting_type", "key": "signup_open"}
```

## GET `/api/admin/audit`

**Who may call it:** Teacher. **Success:** HTTP 200.

The audit log, newest first, 200 rows per page. The log is append-only and each row carries a hash of the row before it; `chain_ok` tells whether the whole chain still checks out (A-01, A-08).

**Query parameters**

- `challenge` (integer; a challenge id): only rows of this challenge.
- `actor` (integer; a user id): only rows by this person.
- `action` (string; at most 40 characters are used): only actions that start with this text, for example `challenge.` or `user.`.
- `before` (integer; a row id): rows older than this id (paging).

**Response fields**

- `rows` (array): `{id, at, actor_id, actor_name, actor_role, ip, action, object_kind, object_id, challenge_id, before, after, reason, batch_id, request_id, revertable, reverted_by, announced, prev_hash, hash}`. `before` and `after` are JSON texts. `revertable` is `1` for settings changes that `POST /api/admin/audit/revert` can undo.
- `chain_ok` (boolean): the hash chain is intact.

**Example:**

```bash
curl -s -b teacher.txt "$HUB/api/admin/audit?action=site."
```

```
HTTP 200
{
  "rows": [
    {
      "id": 627,
      "at": "2026-12-02T06:49:38.141188Z",
      "actor_id": 1,
      "actor_name": "MsRivera",
      "actor_role": "teacher",
      "ip": "",
      "action": "site.setting",
      "object_kind": "site",
      "object_id": "site_name",
      "challenge_id": null,
      "before": "{\"site_name\":\"Challenge Hub · DEMO\"}",
      "after": "{\"site_name\":\"Class 2A Challenge Hub\"}",
      "reason": "",
      "batch_id": "1a9c7268607a468f",
      "request_id": null,
      "revertable": 1,
      "reverted_by": null,
      "announced": 0,
      "prev_hash": "ed1ce8274b1d8228ac788cb739839b19e84a764709b1cdb38cedfca6feab1fda",
      "hash": "c08d5b59554ee1bb5424ad3d8980bc930a6748f5f734a09682be446eebdecb8e"
    }
  ],
  "chain_ok": true
}
```

## GET `/api/admin/audit.csv`

**Who may call it:** Teacher. **Success:** HTTP 200.

The audit log as a CSV file for a spreadsheet: the same filters as `GET /api/admin/audit`, but all matching rows, oldest first. The export itself is audited (A-07). Cells that start with `=`, `+`, `-` or `@` get a leading `'` so that a spreadsheet never runs them (O-50). UTF-8 with a byte-order mark, lines end with CR LF.

**Query parameters**

- `challenge` (integer; a challenge id): only rows of this challenge.
- `actor` (integer; a user id): only rows by this person.
- `action` (string; at most 40 characters): only actions that start with this text.
- `before` (integer; a row id): rows older than this id.

**Response fields**

- `(CSV)` (text): the columns `id`, `at (UTC)`, `actor`, `role`, `ip`, `action`, `object`, `challenge`, `before`, `after`, `reason`. The header `Content-Disposition` names the file `audit.csv`.

**Example:**

```bash
curl -s -b teacher.txt "$HUB/api/admin/audit.csv?action=user.approve"
```

```
HTTP 200
content-type: text/csv; charset=utf-8
content-disposition: attachment; filename="audit.csv"
id,at (UTC),actor,role,ip,action,object,challenge,before,after,reason
4,2026-12-01T08:14:16.916067Z,MsRivera,teacher,,user.approve,user:3,,"{""status"":""pending"…
7,2026-12-01T08:14:16.916067Z,MsRivera,teacher,,user.approve,user:4,,"{""status"":""pending"…
10,2026-12-01T08:14:16.916067Z,MsRivera,teacher,,user.approve,user:5,,"{""status"":""pending…
12,2026-12-01T08:14:16.916067Z,MsRivera,teacher,,user.approve,user:6,,"{""status"":""pending…
15,2026-12-01T08:14:16.916067Z,MsRivera,teacher,,user.approve,user:7,,"{""status"":""pending…
18,2026-12-01T08:14:16.916067Z,MsRivera,teacher,,user.approve,user:8,,"{""status"":""pending…
20,2026-12-01T08:14:16.916067Z,MsRivera,teacher,,user.approve,user:9,,"{""status"":""pending…
23,2026-12-01T08:14:16.916067Z,MsRivera,teacher,,user.approve,user:10,,"{""status"":""pendin…
26,2026-12-01T08:14:16.916067Z,MsRivera,teacher,,user.approve,user:11,,"{""status"":""pendin…
28,2026-12-01T08:14:16.916067Z,MsRivera,teacher,,user.approve,user:12,,"{""status"":""pendin…
31,2026-12-01T08:14:16.916067Z,MsRivera,teacher,,user.approve,user:13,,"{""status"":""pendin…
…
```

## POST `/api/admin/audit/revert`

**Who may call it:** Teacher. **Success:** HTTP 200.

Restores the before-values of one settings batch (a challenge settings save or a site settings save), if no later change touched the same keys (A-03). The teacher's own password is needed (S-13). Changes of a challenge go through the normal challenge update, so every rule of `PATCH /api/challenges/{slug}` applies to the reverted values.

**Request body (JSON object)**

- `batch_id` (string, required; a `batch_id` of an audit row with `revertable` 1): the batch to undo.
- `password` (string, required): your own current password.

**Response fields**

- `reverted` (integer): how many audit rows were reverted.

**Errors**

- 403 `password_wrong`: the password is wrong.
- 404 `not_found`: no such batch.
- 409 `audit_irreversible`: the batch exists but cannot be reverted (A-06).
- 409 `revert_conflict`: later changes touched the same keys; `conflicts` lists `{key, changed_again_in}`.
- 400 `missing_fields`: `batch_id` or `password` is missing.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"batch_id": "1a9c7268607a468f", "password": "Example-Pass-2468"}' \
  "$HUB/api/admin/audit/revert"
```

```
HTTP 200
{"reverted": 1}
```

**Example (a batch that does not exist):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"batch_id": "0000000000000000", "password": "Example-Pass-2468"}' \
  "$HUB/api/admin/audit/revert"
```

```
HTTP 404
{"error": "not_found"}
```

## GET `/api/challenges/{slug}/adjustments`

**Who may call it:** Any active user: the teacher sees all rows, a student sees only his own, others get 404. **Success:** HTTP 200.

The per-member score adjustments of a group challenge (GR-25). A student never sees a team-mate's row; validators see none.

**Path parameters**

- `slug` (string): the short name.

**Response fields**

- `adjustments` (array): for a teacher `{id, challenge_id, group_id, user_id, points, note, actor_id, at, nickname, group_name}`; for a student `{user_id, points, note, at, group_name}`.

**Errors**

- 404 `not_found`: the challenge does not exist, or the caller is a validator.

**Example (teacher):**

```bash
curl -s -b teacher.txt "$HUB/api/challenges/starter-round/adjustments"
```

```
HTTP 200
{
  "adjustments": [
    {
      "id": 1, "challenge_id": 2, "group_id": 1, "user_id": 13, "points": 3.0,
      "note": "Did most of the labeling", "actor_id": 1,
      "at": "2026-12-01T15:34:16.916067Z", "nickname": "Leo", "group_name": "Apples"
    }
    …
  ]
}
```

## POST `/api/challenges/{slug}/adjustments`

**Who may call it:** Teacher. **Success:** HTTP 200.

Sets (or changes) the adjustment of one member, in final review or after finalize, in group mode. There is one adjustment per member and challenge. The grade in the results file is the group's final score plus the adjustment.

**Path parameters**

- `slug` (string): the short name.

**Request body (JSON object)**

- `user_id` (integer, required; a student who is or was a member of a group of this challenge): the member.
- `points` (number, required; -100 to 100): points to add or subtract.
- `note` (string, required; not empty; at most 500 characters are kept): the reason (the student can read it).

**Response fields**

- `ok` (boolean): `true`.

**Errors**

- 403 `forbidden`: the caller is not a teacher.
- 409 `not_group_mode`: the challenge is not in group mode.
- 409 `only_in_final_review`: the state is not `final_review` or `finalized`.
- 400 `adjustment_invalid`: `points` is not a number between -100 and 100, or `note` is empty.
- 404 `not_found`: the person has no group in this challenge.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"user_id": 13, "points": -5, "note": "Joined the group two weeks late"}' \
  "$HUB/api/challenges/starter-round/adjustments"
```

```
HTTP 200
{"ok": true}
```

**Example (an individual challenge):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"user_id":13,"points":3,"note":"x"}' \
  "$HUB/api/challenges/fruit-2026/adjustments"
```

```
HTTP 409
{"error": "not_group_mode"}
```

## GET `/api/challenges/{slug}/export.csv`

**Who may call it:** Teacher. **Success:** HTTP 200.

The results file for grading: one row per student (group mode: one row per member, with the membership period and the adjustment). It uses the same final ranking as the board (F-16). The export is audited. Same CSV rules as the audit file.

**Path parameters**

- `slug` (string): the short name.

**Response fields**

- `(CSV)` (text): the columns `final_rank`, `window_rank`, `entrant`, `kind`, `student_login`, `student_name`, `nickname`, `member_from`, `member_to`, `window_official`, `window_provisional`, `final_eval_score`, `final_state`, `final_score`, `adjustment`, `adjustment_note`, `grade`. The file is named `<slug>-results.csv`.

**Errors**

- 404 `not_found`: no such challenge.

**Example:**

```bash
curl -s -b teacher.txt "$HUB/api/challenges/starter-round/export.csv"
```

```
HTTP 200
content-type: text/csv; charset=utf-8
content-disposition: attachment; filename="starter-round-results.csv"
final_rank,window_rank,entrant,kind,student_login,student_name,nickname,member_from,member_t…
1,1,Apples,group,aiko,Aiko Tanaka,Aiko,2026-12-01T09:40:14.916067Z,,53.94121293611782,53.941…
1,1,Apples,group,omar,Omar Haddad,Omar,2026-12-01T09:40:14.916067Z,,53.94121293611782,53.941…
1,1,Apples,group,leo,Leo Weber,Leo,2026-12-01T09:40:14.916067Z,,53.94121293611782,53.9412129…
2,2,Mangos,group,priya,Priya Shah,Priya,2026-12-01T09:40:14.916067Z,,47.91511693001252,47.91…
2,2,Mangos,group,noah,Noah Johnson,Noah,2026-12-01T09:40:14.916067Z,,47.91511693001252,47.91…
2,2,Mangos,group,kenji,Kenji Sato,Kenji,2026-12-01T09:40:14.916067Z,,47.91511693001252,47.91…
3,4,Kiwis,group,minsu,Minsu Park,Minsu,2026-12-01T09:40:14.916067Z,,44.19512674926341,44.195…
3,4,Kiwis,group,sofia,Sofia Rossi,Sofia,2026-12-01T09:40:14.916067Z,,44.19512674926341,44.19…
3,4,Kiwis,group,ivan,Ivan Novak,Ivan,2026-12-01T09:40:14.916067Z,,44.19512674926341,44.19512…
4,3,Bananas,group,lucas,Lucas Martin,Lucas,2026-12-01T09:40:14.916067Z,,47.8404525079236,47.…
4,3,Bananas,group,elena,Elena Petrova,Elena,2026-12-01T09:40:14.916067Z,,47.8404525079236,47…
…
```

## POST `/api/entrants/{eid}/clear-latency`

**Who may call it:** Teacher. **Success:** HTTP 200.

Clears a settled latency exclusion (T-12): the streak counter becomes 0 and the entrant counts again. A system message is posted in the challenge channel and the entrant's members get a notification. Audited; it cannot be reverted.

**Path parameters**

- `eid` (integer): the entrant id.

**Request body (JSON object)**

- `reason` (string, required; not empty): why.

**Response fields**

- `ok` (boolean): `true`.

**Errors**

- 404 `not_found`: no such entrant.
- 400 `missing_fields`: `reason` is missing.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"reason":"Hub PC was busy during those evals"}' \
  "$HUB/api/entrants/14/clear-latency"
```

```
HTTP 200
{"ok": true}
```

## GET `/api/admin/backup-passphrase`

**Who may call it:** Teacher. **Success:** HTTP 200.

Whether a backup passphrase is stored. The passphrase itself is never returned.

**Response fields**

- `set` (boolean): `true` when one is stored.

**Example:**

```bash
curl -s -b teacher.txt "$HUB/api/admin/backup-passphrase"
```

```
HTTP 200
{"set": false}
```

## PUT `/api/admin/backup-passphrase`

**Who may call it:** Teacher. **Success:** HTTP 200.

Sets or removes the passphrase that encrypts the nightly, manual and pre-upgrade backups. It is stored in `data/config.toml` (mode 0600), never returned and never logged (O-41). Send an empty `passphrase` (or none) to remove it.

**Request body (JSON object)**

- `password` (string, required): your own current password.
- `passphrase` (string, optional; 8-200 characters on one line; empty removes it): the new passphrase.

**Response fields**

- `set` (boolean): `true` when a passphrase is stored after the call.

**Errors**

- 403 `password_wrong`: the password is wrong.
- 400 `backup_passphrase_invalid`: the passphrase is too short, too long or has several lines.

**Example:**

```bash
curl -s -X PUT \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"password": "Example-Pass-2468", "passphrase": "Example-Passphrase-2468"}' \
  "$HUB/api/admin/backup-passphrase"
```

```
HTTP 200
{"set": true}
```

**Example (too short):**

```bash
curl -s -X PUT \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"password":"Example-Pass-2468","passphrase":"short"}' \
  "$HUB/api/admin/backup-passphrase"
```

```
HTTP 400
{"error": "backup_passphrase_invalid"}
```

## POST `/api/admin/gogs/relink-all`

**Who may call it:** Teacher. **Success:** HTTP 200.

After Gogs was re-installed every numeric id changed. This call looks up every linked person, every group organization and every entrant repository again by name and stores the new ids. The teacher decides, by typing the password, that the same name still belongs to the same person. Names that no longer exist are listed, never guessed (G-31).

**Request body (JSON object)**

- `password` (string, required): your own current password.

**Response fields**

- `users` (object): `{ok, missing}`: how many linked people were found again, and the Gogs names that were not found.
- `groups` (object): `{ok, missing}` for the group organizations.
- `repos` (object): `{ok, missing}` for the entrant repositories (`owner/repository` names).

**Errors**

- 403 `password_wrong`: the password is wrong.
- 503 `gogs_unreachable`: Gogs did not answer (`detail`).
- 503 `gogs_not_configured`: no Gogs address or token is stored.

**Example (a wrong password):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"password":"wrong-password-1"}' \
  "$HUB/api/admin/gogs/relink-all"
```

```
HTTP 403
{"error": "password_wrong"}
```

# Image library {#sec:api-library}

Routes of `hub/api/library.py` (logic in `hub/library.py`): the **Images** tab. Everything here is for teachers. The library sorts photos into virtual folders (all images, unsorted, validator photos, a challenge and its three pools, the teacher's own folders), lists them with their label state, and does bulk actions. The pool, review and delete guards stay in `hub/gt/store.py`, so the library cannot bypass a rule (D-49 to D-58). Hidden from every list are images that were purged, retired, rejected or are in quarantine.

A **folder id** is a text: `all`, `unsorted`, `validator`, `f:<n>` (a teacher's folder), `c:<slug>` (every image in a challenge's pools) or `p:<slug>:<split>` where `<split>` is `sample`, `live` or `final`. An unknown form answers `400 bad_folder`; a folder or challenge that does not exist answers `404 not_found`.

The **label state** of an image is `not_labeled` (no labels, or only a model pre-label), `needs_review` (a person saved labels that nobody reviewed) or `reviewed`.

Bulk actions take `image_ids`, a list of up to 5000 integers without duplicates mattering. Ids that do not exist or are not in the library are not an error: they come back in `skipped` with a `code` (`not_found`, `not_in_library`, or a rule code).

## GET `/api/library/folders`

**Who may call it:** Teacher. **Success:** HTTP 200.

The folder tree for the left column: the fixed folders, then every challenge with its three pools, then the teacher's own folders sorted by name.

**Response fields**

- `folders` (array): each item has `id`, `name`, `kind` (`all`, `unsorted`, `validator`, `challenge`, `pool`, `folder`) and `count`. Validator photos also have `new` (the same number). Challenge items have `slug`, `challenge_id` and `state`. Pool items have `slug`, `split`, `challenge_id`, `parent` (the challenge folder id), `locked` (the final pool of an ended challenge) and `hidden` (`true` for `final`). A teacher's folder has `folder_id`.

**Example:**

```bash
curl -s -b teacher.txt "$HUB/api/library/folders"
```

```
HTTP 200
{
  "folders": [
    {"id": "all", "name": "All images", "kind": "all", "count": 278}
    …
  ]
}
```

## POST `/api/library/folders`

**Who may call it:** Teacher. **Success:** HTTP 201.

Creates a folder of the teacher's own. Names are compared without regard to upper and lower case.

**Request body (JSON object)**

- `name` (string, required; 1-60 printable characters; white space is squeezed; at most 200 folders exist): the folder name.

**Response fields**

- `folder` (object): `{id, folder_id, name, kind: "folder", count: 0}`.

**Errors**

- 400 `bad_name`: the name is empty, too long or not a text.
- 409 `folder_exists`: a folder with that name exists.
- 409 `too_many_folders`: 200 folders exist already (`limit`).

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"name":"Docs examples"}' \
  "$HUB/api/library/folders"
```

```
HTTP 201
{
  "folder": {
    "id": "f:3",
    "folder_id": 3,
    "name": "Docs examples",
    "kind": "folder",
    "count": 0
  }
}
```

**Example (the same name in other letters):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"name":"docs EXAMPLES"}' \
  "$HUB/api/library/folders"
```

```
HTTP 409
{"error": "folder_exists"}
```

## PATCH `/api/library/folders/{fid}`

**Who may call it:** Teacher. **Success:** HTTP 200.

Renames a folder.

**Path parameters**

- `fid` (integer): the folder number (`folder_id`).

**Request body (JSON object)**

- `name` (string, required; as for create): the new name.

**Response fields**

- `folder` (object): `{id, folder_id, name, kind}`.

**Errors**

- 404 `not_found`: no such folder.
- 400 `bad_name`: the name is not valid.
- 409 `folder_exists`: another folder has that name.

**Example:**

```bash
curl -s -X PATCH \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"name":"Docs examples 2"}' \
  "$HUB/api/library/folders/3"
```

```
HTTP 200
{
  "folder": {"id": "f:3", "folder_id": 3, "name": "Docs examples 2", "kind": "folder"}
}
```

## DELETE `/api/library/folders/{fid}`

**Who may call it:** Teacher. **Success:** HTTP 200.

Deletes a folder. Only the membership goes; the images stay in the library (D-52).

**Path parameters**

- `fid` (integer): the folder number.

**Request body:** none (send nothing, or `{}`).

**Response fields**

- `deleted` (integer): the folder number.
- `images_kept` (integer): how many images were in the folder.

**Errors**

- 404 `not_found`: no such folder.

**Example:**

```bash
curl -s -X DELETE -b teacher.txt -H 'X-CHUB: 1' "$HUB/api/library/folders/4"
```

```
HTTP 200
{"deleted": 4, "images_kept": 2}
```

## POST `/api/library/folders/{fid}/add`

**Who may call it:** Teacher. **Success:** HTTP 200.

Puts images into a folder. An image can be in many folders.

**Path parameters**

- `fid` (integer): the folder number.

**Request body (JSON object)**

- `image_ids` (array of integer, required; 1-5000 integers): the images.

**Response fields**

- `added` (integer): how many were put in.
- `already` (integer): how many were in the folder already.
- `skipped` (array): `{image_id, code}` for images that could not be used.

**Errors**

- 404 `not_found`: no such folder.
- 400 `bad_request`: `image_ids` is not a list of 1-5000 integers.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"image_ids":[286,285,284,283,999999]}' \
  "$HUB/api/library/folders/3/add"
```

```
HTTP 200
{
  "added": 4,
  "already": 0,
  "skipped": [{"image_id": 999999, "code": "not_found"}]
}
```

## POST `/api/library/folders/{fid}/remove`

**Who may call it:** Teacher. **Success:** HTTP 200.

Takes images out of a folder; the images stay in the library.

**Path parameters**

- `fid` (integer): the folder number.

**Request body (JSON object)**

- `image_ids` (array of integer, required; at most 5000 integers): the images.

**Response fields**

- `removed` (integer): how many were taken out.

**Errors**

- 404 `not_found`: no such folder.
- 400 `bad_request`: `image_ids` is not a list of at most 5000 integers.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"image_ids":[286]}' \
  "$HUB/api/library/folders/3/remove"
```

```
HTTP 200
{"removed": 1}
```

## POST `/api/library/move`

**Who may call it:** Teacher. **Success:** HTTP 200.

Moves images between folders: adds them to `to` and, when `from` is given, takes them out of `from`.

**Request body (JSON object)**

- `image_ids` (array of integer, required; 1-5000 integers): the images.
- `to` (integer, required; an existing folder number): the target folder.
- `from` (integer, optional; a folder number; ignored when equal to `to`): the source folder.

**Response fields**

- `added` (integer): how many were added to `to`.
- `already` (integer): how many were there already.
- `skipped` (array): `{image_id, code}`.
- `removed` (integer): how many were taken out of `from` (only when `from` was given).

**Errors**

- 400 `bad_request`: `to` or `from` is not an integer, or `image_ids` is wrong.
- 404 `not_found`: a folder does not exist.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"image_ids":[285,284],"to":4,"from":3}' \
  "$HUB/api/library/move"
```

```
HTTP 200
{"added": 2, "already": 0, "skipped": [], "removed": 2}
```

## GET `/api/library/images`

**Who may call it:** Teacher. **Success:** HTTP 200.

One page of the images of a folder, newest first, with the number of images per label state. Opening the first page of a final pool is written to the audit log (A-07).

**Query parameters**

- `folder` (string; a folder id; default `all`): which folder.
- `status` (string; `not_labeled`, `needs_review` or `reviewed`; default: all): only this label state.
- `q` (string; at most 60 characters): part of the file name or a tag, or an exact image number.
- `offset` (integer; 0 or more; default 0): where the page starts.
- `limit` (integer; 1-200; default 60): page size.

**Response fields**

- `images` (array): per image: `id`, `name`, `status` (label state), `image_status` (`inbox`, `labeling`, `review`, `accepted`, ...), `n_boxes`, `w`, `h`, `source` (`teacher`, `validator` or `import`), `thumb_url` and `thumb_m_url` (small and medium thumbnails, `GET /api/gt/blob/…`), `sha`, `pools` (`[{slug, split}]`), `folders` (folder numbers), `warnings` (a count), `head_version`, `model_prelabel` (`true` when the newest labels are a model's pre-label). In the folder `validator` each item also has `contribution_id`, `contributor`, `note`, `consent`, `created_at` and `label_errors` (a count).
- `total` (integer): how many images match the filter.
- `counts` (object): `{not_labeled, needs_review, reviewed, all}` for the folder and the search text (the `status` filter is ignored).
- `offset` (integer): as sent.
- `limit` (integer): as used.

**Errors**

- 400 `bad_folder`: the folder id has no valid form.
- 400 `bad_status`: `status` is not one of the three values.
- 404 `not_found`: the folder or challenge does not exist.

**Example (a folder of the teacher):**

```bash
curl -s -b teacher.txt "$HUB/api/library/images?folder=f:3&limit=2"
```

```
HTTP 200
{
  "images": [
    {
      "id": 283,
      "name": "fruit-275.jpg",
      "status": "reviewed",
      "image_status": "accepted",
      "n_boxes": 6,
      "w": 640,
      "h": 480,
      "source": "teacher",
      "thumb_url": "/api/gt/blob/073c669a9de5aa3e4f60ad6875b447f5380ed2ad89aeda7b0da…",
      "thumb_m_url": "/api/gt/blob/7969ba64046d9f14d218f1fe7cd69d85eb2f549887fd9993d…",
      "sha": "651b6497b6ed548e341ea382f8aba52cd50133f13571259488b9e649d6f0de24",
      "pools": [{"slug": "team-vision", "split": "final"}, …],
      "folders": [3],
      "warnings": 0,
      "head_version": 1,
      "model_prelabel": false
    }
  ],
  "total": 1,
  "counts": {"not_labeled": 0, "needs_review": 0, "reviewed": 1, "all": 1},
  "offset": 0,
  "limit": 2
}
```

**Example (the validator photos):**

```bash
curl -s -b teacher.txt "$HUB/api/library/images?folder=validator&limit=1"
```

```
HTTP 200
{
  "images": [
    {
      "id": 130,
      "name": "phone-7.jpg",
      "status": "not_labeled",
      "image_status": "inbox",
      "n_boxes": 0,
      "w": 640,
      "h": 480,
      "source": "validator",
      "thumb_url": "/api/gt/blob/3004a8ff37294d5345245ddc4ad439c0c5565b2de6984bb454e…",
      "thumb_m_url": "/api/gt/blob/991805c0af877c468bbc198c24f0f3c423191f24998e9f9cf…",
      "sha": "d72ea2e932d3022480dfb9240bda4d832c861b76d6104358c54fa404917bbd89",
      "pools": [],
      "folders": [],
      "warnings": 0,
      "head_version": null,
      "model_prelabel": false,
      "contribution_id": 8,
      "contributor": "David",
      "note": "Photo from the school canteen",
      "consent": true,
      "created_at": "2026-12-01T08:14:16.916067Z",
      "label_errors": 0
    }
  ],
  "total": 8,
  "counts": {"not_labeled": 8, "needs_review": 0, "reviewed": 0, "all": 8},
  "offset": 0,
  "limit": 1
}
```

**Example (a folder id that is not valid):**

```bash
curl -s -b teacher.txt "$HUB/api/library/images?folder=zzz"
```

```
HTTP 400
{"error": "bad_folder"}
```

## GET `/api/library/ids`

**Who may call it:** Teacher. **Success:** HTTP 200.

Every image id of a filtered folder in display order (newest first, at most 20000). The labeling window uses it as the sequence to walk through.

**Query parameters**

- `folder` (string; a folder id; default `all`): which folder.
- `status` (string; a label state): only this state.
- `q` (string; at most 60 characters): search text.

**Response fields**

- `ids` (array of integer): the ids.
- `total` (integer): how many ids.

**Errors**

- 400 `bad_folder, bad_status`: as for the list.
- 404 `not_found`: the folder or challenge does not exist.

**Example:**

```bash
curl -s -b teacher.txt "$HUB/api/library/ids?status=needs_review"
```

```
HTTP 200
{
  "ids": [282, 277, 146, …],
  "total": 10
}
```

## POST `/api/library/review`

**Who may call it:** Teacher. **Success:** HTTP 200.

Marks the newest labels of each image as reviewed (D-55). Images that already are reviewed count as done. A model pre-label cannot be reviewed.

**Request body (JSON object)**

- `image_ids` (array of integer, required; 1-5000 integers): the images.

**Response fields**

- `reviewed` (array of integer): ids now reviewed.
- `skipped` (array): `{image_id, code}`; codes include `no_labels`, `prelabel_not_reviewable`, `bad_boxes`, `stale_base`, `image_not_editable`, `final_locked`.

**Errors**

- 400 `bad_request`: `image_ids` is wrong.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"image_ids":[282,277]}' \
  "$HUB/api/library/review"
```

```
HTTP 200
{
  "reviewed": [282, 277],
  "skipped": []
}
```

## POST `/api/library/send`

**Who may call it:** Teacher. **Success:** HTTP 200.

Sends images into a challenge's sample, live or final pool. The call is all or nothing: when a guard refuses any image, nothing changes and the answer lists every refusal (D-56). Same rules as `POST /api/gt/pools/{cid}/assign`.

**Request body (JSON object)**

- `image_ids` (array of integer, required; 1-5000 integers): the images.
- `slug` (string, required; an existing challenge): the challenge.
- `split` (string, required; `sample`, `live` or `final`): the pool.
- `with_cluster` (boolean, optional; default `false`): also send the near-duplicate mates of each image (when accepted).
- `override_reason` (string, optional; needed to put a validator's photo into `final`): why (audited).
- `ack_near_dup` (boolean, optional; default `false`): accept that near-duplicates of an image stay in another pool.

**Response fields**

- `assigned` (array of integer): image ids put into the pool.
- `unchanged` (array of integer): ids that were in this pool already.
- `warnings` (array): the pool warnings (`code`, `severity`, numbers).
- `challenge_id` (integer): the challenge id.

**Errors**

- 404 `not_found`: no such challenge.
- 400 `bad_split`: `split` is not one of the three.
- 409 `pool_guard`: at least one image is refused; `failures` is a list of `{image_id, code}`. Codes: `not_accepted` (not reviewed), `contributor_conflict` (V-08), `final_locked`, `used_or_revealed` (I-07), `validator_final` (V-09; needs `override_reason`), `cluster_other_split` (D-14, I-12; also `mates`).
- 409 `final_locked`: the final pool is locked because the challenge ended (D-34).

**Example (images that are not reviewed):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"image_ids":[140,139],"slug":"fruit-copy","split":"live"}' \
  "$HUB/api/library/send"
```

```
HTTP 409
{
  "error": "pool_guard",
  "failures": [{"image_id": 140, "code": "not_accepted"}, …]
}
```

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{
    "image_ids": [281, 280, 279, 278],
    "slug": "fruit-copy",
    "split": "live"
  }' \
  "$HUB/api/library/send"
```

```
HTTP 200
{
  "assigned": [281, 280, 279, 278],
  "unchanged": [],
  "warnings": [
    {"code": "final_empty", "severity": "error", "have": 0, "need": 1}
    …
  ],
  "challenge_id": 8
}
```

## POST `/api/library/unsend`

**Who may call it:** Teacher. **Success:** HTTP 200.

Takes images out of a challenge's pools. Past evals keep their copy (I-03). The final pool of an ended challenge cannot change.

**Request body (JSON object)**

- `image_ids` (array of integer, required; at most 5000 integers): the images.
- `slug` (string, required; an existing challenge): the challenge.
- `split` (string, optional; `sample`, `live` or `final`): only images in this pool; default: any pool.

**Response fields**

- `removed` (array of integer): ids taken out.

**Errors**

- 404 `not_found`: no such challenge.
- 400 `bad_request`: `image_ids` is wrong.
- 409 `final_locked`: an image is in the locked final pool (`image_id`).

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"image_ids":[281,280],"slug":"fruit-copy","split":"live"}' \
  "$HUB/api/library/unsend"
```

```
HTTP 200
{
  "removed": [281, 280]
}
```

## POST `/api/library/delete`

**Who may call it:** Teacher. **Success:** HTTP 200.

Deletes images one by one (D-57). An image that a past eval used is retired (kept, hidden); any other is purged (file and labels removed). One failure never stops the others.

**Request body (JSON object)**

- `image_ids` (array of integer, required; 1-5000 integers): the images.
- `reason` (string, optional): why (audited).

**Response fields**

- `results` (array): `{image_id, result}` with `result` `purged` or `retired`.
- `skipped` (array): `{image_id, code}` for images that could not be deleted (`final_locked`, `still_referenced`, `not_found`, ...).
- `purged` (integer): how many were purged.
- `retired` (integer): how many were retired.

**Errors**

- 400 `bad_request`: `image_ids` is wrong.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"image_ids":[287,999999],"reason":"Blurred photo"}' \
  "$HUB/api/library/delete"
```

```
HTTP 200
{
  "results": [{"image_id": 287, "result": "purged"}],
  "skipped": [{"image_id": 999999, "code": "not_found"}],
  "purged": 1,
  "retired": 0
}
```

# Ground truth: images, labels, imports, pools, export, validator photos {#sec:api-gt}

Routes of `hub/api/gt.py` (logic in `hub/gt/`). "Ground truth" (GT) is the set of reviewed images with their true boxes that evals are scored against. Rules D-xx, I-xx, V-xx in `docs/edge-cases.md`. Teacher-only unless a route says otherwise. Image numbers are internal and only teachers ever see them; students get eval images by position (see @sec:api-evals).

**Image states.** An image is `inbox`, `labeling`, `review`, `accepted`, `rejected`, `quarantine`, `retired` or `purged`. Only `accepted` images (with a reviewed label) can go into a pool. Labels have versions: every save is a new version (1, 2, ...; version 0 is a model's pre-label); the states of a version are `saved`, `reviewed`, `superseded` and `frozen` (an eval used it). A box is `{k, x1, y1, x2, y2}`: the class key and the corners as fractions of the image size (0 to 1, `x1 < x2`, `y1 < y2`, at least 2 pixels wide and high).

**Uploads** are raw request bodies, streamed to `data/tmp` and never held in memory: a picture up to 40 MB, a YOLO zip up to 2 GB. Below 5 GB free disk space the hub refuses uploads (`507 disk_low`).

## POST `/api/gt/images`

**Who may call it:** Teacher. **Success:** HTTP 201 for a new image, 200 for a duplicate.

Uploads one image. The picture is decoded in a helper process (20 seconds at most), turned upright, converted to sRGB, limited to 1920 pixels on its long side and stored as JPEG without metadata, with two thumbnails, a perceptual hash and a near-duplicate cluster (D-01 to D-14). A picture that was uploaded before (same bytes, or same normalised picture) is not stored twice.

**Query parameters**

- `name` (string; default empty): the original file name, for the list.
- `tags` (string; comma-separated; at most 30 are used): tags to put on the image.

**Request body (raw bytes, not JSON):** the picture file (JPEG, PNG, WebP, GIF, BMP, TIFF, HEIC or AVIF where the hub PC can decode them), at most 40 MB (`41943040` bytes), at most 100 megapixels, each side at least 32 pixels. A zip is refused with `use_import`.

**Response fields**

- `image_id` (integer): the image number (the old one for a duplicate).
- `created` (boolean): `true` for a new image.
- `duplicate_of` (integer or null): the existing image's number when it was a duplicate.
- `warnings` (array of string): quality warnings, for example a very small picture.
- `near` (array): `{image_id, distance}` for similar existing images (perceptual distance 8 or less).

**Errors**

- 400 `empty_upload`: the body is empty.
- 413 `too_large`: the body is larger than 40 MB.
- 415 `use_import`: the file is a zip: use `POST /api/gt/imports`.
- 422 `image_unsupported, image_incomplete, image_too_small, image_heic_unavailable, image_timeout, image_worker_failed, image_too_large`: the picture cannot be used (@tbl:error-codes).
- 507 `disk_low, disk_full`: not enough free disk space.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  --data-binary @docs-apple.jpg \
  "$HUB/api/gt/images?name=docs-apple.jpg&tags=docs,fruit"
```

```
HTTP 201
{
  "image_id": 288,
  "created": true,
  "duplicate_of": null,
  "warnings": [],
  "near": []
}
```

**Example (the same file again):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  --data-binary @docs-apple.jpg \
  "$HUB/api/gt/images?name=docs-apple.jpg"
```

```
HTTP 200
{
  "image_id": 288,
  "created": false,
  "duplicate_of": 288,
  "warnings": [],
  "near": []
}
```

**Example (a zip file):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  --data-binary @x.zip \
  "$HUB/api/gt/images?name=x.zip"
```

```
HTTP 415
{"error": "use_import"}
```

## GET `/api/gt/images`

**Who may call it:** Teacher. **Success:** HTTP 200.

Lists images with filters, newest first. A request with `split=final` is written to the audit log (A-07).

**Query parameters**

- `status` (string; an image state): only this state (a state filter also shows `purged` ones if asked).
- `source` (string; `teacher`, `validator` or `import`): where the image came from.
- `q` (string; at most 60 characters): part of the file name, or an exact image number.
- `tag` (string; at most 60 characters): an exact tag.
- `challenge_id` (integer; a challenge id): only images in this challenge's pools.
- `split` (string; `sample`, `live` or `final`; needs `challenge_id` to mean anything): only this pool.
- `contributor_id` (integer; a user id): only photos of this validator.
- `needs_review` (string; `1`, `true`, `yes` or `on`): only images whose import dropped lines.
- `limit` (integer; 1-200; default 50): page size.
- `offset` (integer; 0 or more; default 0): start of the page.

**Response fields**

- `images` (array of Image): see @tbl:obj-image.
- `total` (integer): how many images match.

**Errors**

- 400 `bad_split`: `split` is not one of the three.

**Example:**

```bash
curl -s -b teacher.txt "$HUB/api/gt/images?status=labeling&limit=2"
```

```
HTTP 200
{
  "images": [
    {
      "id": 146,
      "status": "labeling",
      "source": "teacher",
      "w": 640,
      "h": 480,
      "bytes": 28636,
      "orig_name": "fruit-138.jpg",
      "tags": [],
      "note": "",
      "warnings": [],
      "sha": "f7c55b8ed3181d5c598f59b64a564770b980dd2908197d06aed2fa701939e14d",
      "thumb_s": "4c7425335ad0d6d7a5a2a4564b2e79db2aa370f11ffa1954bbc37efc18ca665d",
      "thumb_m": "e2590031ce8a07da1dace912e7fa2525a026239c2715d2b1b6e2086303cd2950",
      "cluster_id": 146,
      "revealed": false,
      "created_at": "2026-12-01T08:14:16.916067Z",
      "exif_orientation": 1,
      "contributor_id": null,
      "head_version": 1,
      "reviewed_version": null,
      "head_unreviewed": true,
      "n_boxes": 4,
      "has_labels": true,
      "pools": []
    }
    …
  ],
  "total": 8
}
```

## GET `/api/gt/images/{iid}`

**Who may call it:** Teacher. **Success:** HTTP 200.

One image with its details: near-duplicate mates, the consent mark, the contributor's nickname and the contributions that refer to it.

**Path parameters**

- `iid` (integer): the image number.

**Response fields**

- `image` (Image): @tbl:obj-image plus `mates` (image numbers in the same near-duplicate cluster), `consent`, `contributor` (for validator photos) and `contributions` (`{id, contributor_id, state, merged, orig_name, note, created_at}`).

**Errors**

- 404 `not_found`: no such image.

**Example:**

```bash
curl -s -b teacher.txt "$HUB/api/gt/images/288"
```

```
HTTP 200
{
  "image": {
    "id": 288,
    "status": "inbox",
    "source": "teacher",
    "w": 640,
    "h": 480,
    "bytes": 17441,
    "orig_name": "docs-apple.jpg",
    "tags": ["docs", "fruit"],
    "note": "",
    "warnings": [],
    "sha": "b7893df66b759c0d7f411f31a3eeae9040e5825899243846182d586550e391c3",
    "thumb_s": "799f8e4cd6934e91261c30478d7317bb589504d598c76b9f71e69301e35507cc",
    "thumb_m": "f7618c01da232a0dbec029ed8055500053081f3dc036f53cc6eed986086e0ae4",
    "cluster_id": 288,
    "revealed": false,
    "created_at": "2026-12-02T06:49:40.538357Z",
    "exif_orientation": 1,
    "contributor_id": null,
    "head_version": null,
    "reviewed_version": null,
    "head_unreviewed": false,
    "n_boxes": 0,
    "has_labels": false,
    "pools": [],
    "mates": [],
    "consent": false,
    "contributions": []
  }
}
```

## PATCH `/api/gt/images/{iid}`

**Who may call it:** Teacher. **Success:** HTTP 200.

Changes the tags and the note of an image.

**Path parameters**

- `iid` (integer): the image number.

**Request body (JSON object)**

- `tags` (array of string, optional; at most 30 tags of 1-40 characters; stored sorted, without duplicates): the tags.
- `note` (string, optional; at most 1000 characters are kept): a free note.

**Response fields**

- `image` (Image): the image with details.

**Errors**

- 404 `not_found`: no such image.
- 400 `bad_tags`: `tags` is not a list of 1-40 character texts, or has more than 30.

**Example:**

```bash
curl -s -X PATCH \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{
    "tags": ["docs", "apple"],
    "note": "Example photo for the manual"
  }' \
  "$HUB/api/gt/images/288"
```

```
HTTP 200
{
  "image": {
    "id": 288,
    "status": "inbox",
    "source": "teacher",
    "w": 640,
    "h": 480,
    "bytes": 17441,
    "orig_name": "docs-apple.jpg",
    "tags": ["apple", "docs"],
    "note": "Example photo for the manual",
    "warnings": [],
    "sha": "b7893df66b759c0d7f411f31a3eeae9040e5825899243846182d586550e391c3",
    "thumb_s": "799f8e4cd6934e91261c30478d7317bb589504d598c76b9f71e69301e35507cc",
    "thumb_m": "f7618c01da232a0dbec029ed8055500053081f3dc036f53cc6eed986086e0ae4",
    "cluster_id": 288,
    "revealed": false,
    "created_at": "2026-12-02T06:49:40.538357Z",
    "exif_orientation": 1,
    "contributor_id": null,
    "head_version": null,
    "reviewed_version": null,
    "head_unreviewed": false,
    "n_boxes": 0,
    "has_labels": false,
    "pools": [],
    "mates": [],
    "consent": false,
    "contributions": []
  }
}
```

## POST `/api/gt/images/{iid}/status`

**Who may call it:** Teacher. **Success:** HTTP 200.

Moves an image along its life with an action. Leaving `accepted` (and `reject`, `quarantine`, `retire`) also takes the image out of every pool. Actions: `start_labeling` (inbox to labeling), `submit_review` (labeling to review), `send_back` (review to labeling), `reject` (needs a reason), `reconsider` (rejected to inbox), `quarantine`, `release` (quarantine to inbox), `unreview` (accepted to labeling, I-06), `retire`, `restore`.

**Path parameters**

- `iid` (integer): the image number.

**Request body (JSON object)**

- `action` (string, required; one of the actions above): what to do.
- `reason` (string, optional; required for `reject`; audited): why.

**Response fields**

- `image` (Image): the image with details after the change.

**Errors**

- 404 `not_found`: no such image.
- 400 `bad_action`: unknown action.
- 409 `bad_transition`: the action is not possible in the image's state (`current`, `action`).
- 409 `final_locked`: the image is in a locked final pool.
- 400 `reason_required`: `reject` without a reason.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"action":"start_labeling"}' \
  "$HUB/api/gt/images/288/status"
```

```
HTTP 200
{
  "image": {
    "id": 288,
    "status": "labeling",
    "source": "teacher",
    "w": 640,
    "h": 480,
    "bytes": 17441,
    "orig_name": "docs-apple.jpg",
    "tags": ["apple", "docs"],
    "note": "Example photo for the manual",
    "warnings": [],
    "sha": "b7893df66b759c0d7f411f31a3eeae9040e5825899243846182d586550e391c3",
    "thumb_s": "799f8e4cd6934e91261c30478d7317bb589504d598c76b9f71e69301e35507cc",
    "thumb_m": "f7618c01da232a0dbec029ed8055500053081f3dc036f53cc6eed986086e0ae4",
    "cluster_id": 288,
    "revealed": false,
    "created_at": "2026-12-02T06:49:40.538357Z",
    "exif_orientation": 1,
    "contributor_id": null,
    "head_version": null,
    "reviewed_version": null,
    "head_unreviewed": false,
    "n_boxes": 0,
    "has_labels": false,
    "pools": [],
    "mates": [],
    "consent": false,
    "contributions": []
  }
}
```

**Example (the same action again):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"action":"start_labeling"}' \
  "$HUB/api/gt/images/288/status"
```

```
HTTP 409
{"error": "bad_transition", "current": "labeling", "action": "start_labeling"}
```

## GET `/api/gt/images/{iid}/labels`

**Who may call it:** Teacher. **Success:** HTTP 200.

The label versions of an image.

**Path parameters**

- `iid` (integer): the image number.

**Response fields**

- `head` (Label or null): the newest version.
- `reviewed` (Label or null): the newest reviewed or frozen version.
- `versions` (array): `{version, status, author_kind, author_id, created_at, note, n_boxes}` for every version, oldest first.

**Errors**

- 404 `not_found`: no such image.

**Example (before any save):**

```bash
curl -s -b teacher.txt "$HUB/api/gt/images/288/labels"
```

```
HTTP 200
{"head": null, "reviewed": null, "versions": []}
```

## POST `/api/gt/images/{iid}/labels`

**Who may call it:** Teacher. **Success:** HTTP 201.

Saves a new label version. `base_version` must equal the current newest version (or be `null` when there is none); otherwise somebody else saved first and the answer is `stale_base` with their version, so the client can merge (D-36). Boxes are cleaned (rounded, clipped to the picture, duplicates and tiny boxes removed) and checked: warnings are stored with the version (D-43, D-44). An image in a locked final pool needs `unfreeze_reason` (D-40).

**Path parameters**

- `iid` (integer): the image number.

**Request body (JSON object)**

- `boxes` (array, required; up to 1000 boxes `{k, x1, y1, x2, y2}`; may be empty): the boxes.
- `base_version` (integer or null, optional; an integer or `null`): the version this edit started from.
- `challenge_id` (integer, optional; an existing challenge): when given, every class key must be one of this challenge's classes.
- `review` (boolean, optional; default `false`): `true` also reviews the version at once.
- `note` (string, optional; at most 200 characters are kept): a note on the version.
- `unfreeze_reason` (string, optional; needed for a locked final pool): why (audited).

**Response fields**

- `label` (Label): the new version (@tbl:obj-label).
- `image` (Image): the image after the save (status `labeling`, or `accepted` with `review`).

**Errors**

- 404 `not_found`: no such image.
- 400 `missing_fields`: `boxes` is missing.
- 400 `bad_request`: `base_version` is not an integer or `null`.
- 400 `bad_box, bad_boxes, too_many_boxes, unknown_class`: a box or class is not valid; `unknown_class` also gives `index` (the box) and `key` (the class). With `review` a bad box gives 422 `bad_boxes` with `indices`.
- 409 `image_not_editable`: the image is not `inbox`, `labeling`, `review` or `accepted` (`current`).
- 409 `stale_base`: `base_version` is not the newest version; `head` holds it.
- 409 `final_locked`: the image is in a locked final pool and no `unfreeze_reason` was given.
- 413 `too_large`: the body is larger than 4 MB.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{
    "boxes": [
      {"k": "apple", "x1": 0.31, "y1": 0.31, "x2": 0.62, "y2": 0.73}
    ],
    "base_version": null,
    "challenge_id": 1,
    "note": "first pass"
  }' \
  "$HUB/api/gt/images/288/labels"
```

```
HTTP 201
{
  "label": {
    "id": 274,
    "image_id": 288,
    "version": 1,
    "base_version": null,
    "boxes": [
      {"k": "apple", "x1": 0.31, "x2": 0.62, "y1": 0.31, "y2": 0.73}
    ],
    "status": "saved",
    "author_id": 1,
    "author_kind": "person",
    "reviewer_id": null,
    "created_at": "2026-12-02T06:49:40.709180Z",
    "reviewed_at": null,
    "warnings": [],
    "note": "first pass"
  },
  "image": {
    "id": 288,
    "status": "labeling",
    "source": "teacher",
    "w": 640,
    "h": 480,
    "bytes": 17441,
    "orig_name": "docs-apple.jpg",
    "tags": ["apple", "docs"],
    "note": "Example photo for the manual",
    "warnings": [],
    "sha": "b7893df66b759c0d7f411f31a3eeae9040e5825899243846182d586550e391c3",
    "thumb_s": "799f8e4cd6934e91261c30478d7317bb589504d598c76b9f71e69301e35507cc",
    "thumb_m": "f7618c01da232a0dbec029ed8055500053081f3dc036f53cc6eed986086e0ae4",
    "cluster_id": 288,
    "revealed": false,
    "created_at": "2026-12-02T06:49:40.538357Z",
    "exif_orientation": 1,
    "contributor_id": null,
    "head_version": 1,
    "reviewed_version": null,
    "head_unreviewed": true,
    "n_boxes": 1,
    "has_labels": true,
    "pools": []
  }
}
```

**Example (somebody saved first):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{
    "boxes": [
      {"k": "apple", "x1": 0.31, "y1": 0.31, "x2": 0.62, "y2": 0.73}
    ],
    "base_version": null
  }' \
  "$HUB/api/gt/images/288/labels"
```

```
HTTP 409
{
  "error": "stale_base",
  "head": {
    "id": 274,
    "image_id": 288,
    "version": 1,
    "base_version": null,
    "boxes": [
      {"k": "apple", "x1": 0.31, "x2": 0.62, "y1": 0.31, "y2": 0.73}
    ],
    "status": "saved",
    "author_id": 1,
    "author_kind": "person",
    "reviewer_id": null,
    "created_at": "2026-12-02T06:49:40.709180Z",
    "reviewed_at": null,
    "warnings": [],
    "note": "first pass"
  }
}
```

**Example (a class that the challenge does not have):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{
    "boxes": [{"k": "pear", "x1": 0.1, "y1": 0.1, "x2": 0.3, "y2": 0.3}],
    "base_version": 1,
    "challenge_id": 1
  }' \
  "$HUB/api/gt/images/288/labels"
```

```
HTTP 400
{"error": "unknown_class", "index": 0, "key": "pear"}
```

## POST `/api/gt/images/{iid}/review`

**Who may call it:** Teacher. **Success:** HTTP 200.

A person confirms the newest version: it becomes `reviewed`, the image becomes `accepted`, and the `needs_review` warning goes (D-42). A model's pre-label cannot be reviewed; it must be saved by a person first. Boxes that break the rules block the review (I-18).

**Path parameters**

- `iid` (integer): the image number.

**Request body (JSON object)**

- `version` (integer, required; the newest version): the version to confirm.
- `unfreeze_reason` (string, optional; needed for a locked final pool): why (audited).

**Response fields**

- `label` (Label): the reviewed version.
- `image` (Image): the image (`accepted`).

**Errors**

- 404 `not_found`: no such image.
- 409 `no_labels`: the image has no labels.
- 409 `prelabel_not_reviewable`: the newest version is a model pre-label.
- 409 `image_not_editable`: the image is not `labeling`, `review` or `accepted`.
- 409 `stale_base`: `version` is not the newest; `head` holds it.
- 422 `bad_boxes`: some boxes are not valid; `indices` lists them.
- 409 `final_locked`: locked final pool without `unfreeze_reason`.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"version":1}' \
  "$HUB/api/gt/images/288/review"
```

```
HTTP 200
{
  "label": {
    "id": 274,
    "image_id": 288,
    "version": 1,
    "base_version": null,
    "boxes": [
      {"k": "apple", "x1": 0.31, "x2": 0.62, "y1": 0.31, "y2": 0.73}
    ],
    "status": "reviewed",
    "author_id": 1,
    "author_kind": "person",
    "reviewer_id": 1,
    "created_at": "2026-12-02T06:49:40.709180Z",
    "reviewed_at": "2026-12-02T06:49:40.774918Z",
    "warnings": [],
    "note": "first pass"
  },
  "image": {
    "id": 288,
    "status": "accepted",
    "source": "teacher",
    "w": 640,
    "h": 480,
    "bytes": 17441,
    "orig_name": "docs-apple.jpg",
    "tags": ["apple", "docs"],
    "note": "Example photo for the manual",
    "warnings": [],
    "sha": "b7893df66b759c0d7f411f31a3eeae9040e5825899243846182d586550e391c3",
    "thumb_s": "799f8e4cd6934e91261c30478d7317bb589504d598c76b9f71e69301e35507cc",
    "thumb_m": "f7618c01da232a0dbec029ed8055500053081f3dc036f53cc6eed986086e0ae4",
    "cluster_id": 288,
    "revealed": false,
    "created_at": "2026-12-02T06:49:40.538357Z",
    "exif_orientation": 1,
    "contributor_id": null,
    "head_version": 1,
    "reviewed_version": 1,
    "head_unreviewed": false,
    "n_boxes": 1,
    "has_labels": true,
    "pools": []
  }
}
```

## POST `/api/gt/images/{iid}/revert`

**Who may call it:** Teacher. **Success:** HTTP 201.

Undo after saving: makes a NEW version that copies an older one; history is never rewritten (D-37).

**Path parameters**

- `iid` (integer): the image number.

**Request body (JSON object)**

- `to_version` (integer, required; an existing version): the version to copy.
- `base_version` (integer, optional; the newest version): as for save.
- `unfreeze_reason` (string, optional; for a locked final pool): why.

**Response fields**

- `label` (Label): the new version, with note `revert to v<n>`.

**Errors**

- 404 `not_found`: no such image or version.
- 409 `stale_base, image_not_editable, final_locked`: as for save.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"to_version":1,"base_version":2}' \
  "$HUB/api/gt/images/288/revert"
```

```
HTTP 201
{
  "label": {
    "id": 276,
    "image_id": 288,
    "version": 3,
    "base_version": 2,
    "boxes": [
      {"k": "apple", "x1": 0.31, "x2": 0.62, "y1": 0.31, "y2": 0.73}
    ],
    "status": "saved",
    "author_id": 1,
    "author_kind": "person",
    "reviewer_id": null,
    "created_at": "2026-12-02T06:49:40.811096Z",
    "reviewed_at": null,
    "warnings": [],
    "note": "revert to v1"
  }
}
```

## POST `/api/gt/images/{iid}/transform`

**Who may call it:** Teacher. **Success:** HTTP 201.

Turns or flips the boxes of the newest version into a new version (the "flip" choice after an import where pictures and labels disagree, D-10).

**Path parameters**

- `iid` (integer): the image number.

**Request body (JSON object)**

- `op` (string, required; `flip_h`, `flip_v`, `rot90` (clockwise), `rot180`, `rot270`, `transpose`, `transverse` or `exif` (the turn that the EXIF tag asks for)): the operation.
- `base_version` (integer, optional; the newest version): as for save.
- `unfreeze_reason` (string, optional; for a locked final pool): why.

**Response fields**

- `label` (Label): the new version, with note `transform <op>`.

**Errors**

- 404 `not_found`: no such image.
- 409 `no_labels`: the image has no labels.
- 400 `bad_op`: unknown operation.
- 409 `stale_base, image_not_editable, final_locked`: as for save.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"op":"flip_h","base_version":3}' \
  "$HUB/api/gt/images/288/transform"
```

```
HTTP 201
{
  "label": {
    "id": 277,
    "image_id": 288,
    "version": 4,
    "base_version": 3,
    "boxes": [
      {"k": "apple", "x1": 0.38, "x2": 0.69, "y1": 0.31, "y2": 0.73}
    ],
    "status": "saved",
    "author_id": 1,
    "author_kind": "person",
    "reviewer_id": null,
    "created_at": "2026-12-02T06:49:40.820659Z",
    "reviewed_at": null,
    "warnings": [],
    "note": "transform flip_h"
  }
}
```

## DELETE `/api/gt/images/{iid}`

**Who may call it:** Teacher. **Success:** HTTP 200.

Deletes an image (D-33): `retired` while a past eval or a used pool entry refers to it, `purged` (file and labels removed) when nothing does.

**Path parameters**

- `iid` (integer): the image number.

**Request body (JSON object)**

- `reason` (string, optional; audited): why.

**Response fields**

- `result` (string): `purged` or `retired`.

**Errors**

- 404 `not_found`: no such image.
- 409 `still_referenced`: it is used by past evals and cannot be purged (it is retired instead in the normal case).
- 409 `final_locked`: it is in a locked final pool.

**Example:**

```bash
curl -s -X DELETE \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"reason":"Example photo no longer needed"}' \
  "$HUB/api/gt/images/288"
```

```
HTTP 200
{"result": "purged"}
```

## POST `/api/gt/imports`

**Who may call it:** Teacher. **Success:** HTTP 201.

Step 1 of a YOLO zip import: the zip is stored, read safely and analysed; nothing enters the library yet. The report lists the images, the labels, problems and a proposed class mapping (D-15 to D-30). A zip may hold up to 50000 entries, 4 GB unpacked, and no entry may be packed more than 100 times (a zip bomb check).

**Query parameters**

- `name` (string; default `import.zip`): the file name, for the list.
- `challenge_id` (integer; optional): the challenge whose classes the labels use; without it only the zip's own class names are known.

**Request body (raw bytes, not JSON):** the zip file, at most 2 GB (`2147483648` bytes). It holds `images/`, `labels/` (YOLO text lines `class cx cy w h`, fractions) and optionally `data.yaml` or `classes.txt` with the class names; folders such as `train`, `val`, `test` become tags.

**Response fields**

- `import` (Import): @tbl:obj-import: `id`, `zip_sha`, `name`, `size`, `challenge_id`, `status` (`ready`), `report`, `mapping`, `result`, `progress`, `total`, `error`, `created_by`, `created_at`, `committed_at`. `report` has `classes` (`challenge`, `names`, `names_known`, `needs_mapping`, `proposal`, `source`, `unmatched_names`, `used`), `entries`, `images` (`total`, `paired`, `unique`, `unlabeled` and lists `ambiguous`, `duplicates_in_zip`, `oversize`), `empty_labels`, `junk_ignored`, `label_problems` (`counts`, `files`, `samples`), `orphan_labels`, `skipped`, `tags`.

**Errors**

- 400 `empty_upload`: the body is empty.
- 413 `too_large`: larger than 2 GB.
- 422 `zip_corrupt, zip_too_many_entries, zip_encrypted, zip_too_big, zip_bomb, zip_crc`: the zip cannot be read (texts in @tbl:error-codes).
- 507 `disk_low, disk_full`: not enough free disk space.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  --data-binary @docs-yolo.zip \
  "$HUB/api/gt/imports?name=docs-yolo.zip&challenge_id=1"
```

```
HTTP 201
{
  "import": {
    "id": 1,
    "zip_sha": "fd97ebfcddb430e8f3f2ed62f41881f318e4386347ced6b6540e6a8431d0b3da",
    "name": "docs-yolo.zip",
    "size": 23808,
    "challenge_id": 1,
    "status": "ready",
    "report": {
      "classes": {
        "challenge": [{"key": "apple", "name": "apple"}, …],
        "names": ["apple", "banana"], "names_known": true, "needs_mapping": false,
        "proposal": {"0": "apple", "1": "banana"}, "source": "data.yaml",
        "unmatched_names": [], "used": {"0": 3}
      },
      "empty_labels": 0,
      "entries": 7,
      "images": {
        "ambiguous": {"items": [], "total": 0},
        "duplicates_in_zip": {"items": [], "total": 0},
        "oversize": {"items": [], "total": 0}, "paired": 3, "total": 3, "unique": 3,
        "unlabeled": 0
      },
      "junk_ignored": 0,
      "label_problems": {"counts": {}, "files": 0, "samples": []},
      "orphan_labels": {"items": [], "total": 0},
      "skipped": {"items": [], "total": 0},
      "tags": {"train": 3}
    },
    "mapping": {},
    "result": {},
    "progress": 0,
    "total": 0,
    "error": "",
    "created_by": 1,
    "created_at": "2026-12-02T06:49:40.854754Z",
    "committed_at": null
  }
}
```

**Example (a file that is not a zip):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  --data-binary @broken.zip \
  "$HUB/api/gt/imports?name=broken.zip"
```

```
HTTP 422
{"error": "zip_corrupt"}
```

## GET `/api/gt/imports/{iid}`

**Who may call it:** Teacher. **Success:** HTTP 200.

The state of an import: `ready` (analysed), `running`, `done`, `failed` or cancelled. While it runs `progress` and `total` count the images.

**Path parameters**

- `iid` (integer): the import number.

**Response fields**

- `import` (Import): as above; after the commit `result` holds the counts.

**Errors**

- 404 `not_found`: no such import.

**Example:**

```bash
curl -s -b teacher.txt "$HUB/api/gt/imports/1"
```

```
HTTP 200
{
  "import": {
    "id": 1,
    "zip_sha": "fd97ebfcddb430e8f3f2ed62f41881f318e4386347ced6b6540e6a8431d0b3da",
    "name": "docs-yolo.zip",
    "size": 23808,
    "challenge_id": 1,
    "status": "ready",
    "report": {
      "classes": {
        "challenge": [{"key": "apple", "name": "apple"}, …],
        "names": ["apple", "banana"], "names_known": true, "needs_mapping": false,
        "proposal": {"0": "apple", "1": "banana"}, "source": "data.yaml",
        "unmatched_names": [], "used": {"0": 3}
      },
      "empty_labels": 0,
      "entries": 7,
      "images": {
        "ambiguous": {"items": [], "total": 0},
        "duplicates_in_zip": {"items": [], "total": 0},
        "oversize": {"items": [], "total": 0}, "paired": 3, "total": 3, "unique": 3,
        "unlabeled": 0
      },
      "junk_ignored": 0,
      "label_problems": {"counts": {}, "files": 0, "samples": []},
      "orphan_labels": {"items": [], "total": 0},
      "skipped": {"items": [], "total": 0},
      "tags": {"train": 3}
    },
    "mapping": {},
    "result": {},
    "progress": 0,
    "total": 0,
    "error": "",
    "created_by": 1,
    "created_at": "2026-12-02T06:49:40.854754Z",
    "committed_at": null
  }
}
```

## POST `/api/gt/imports/{iid}/commit`

**Who may call it:** Teacher. **Success:** HTTP 200 with `wait`, 202 without.

Step 2: stores the images and labels. The labels become version 1 with author kind `import`, are never reviewed by themselves, and the image goes to `review` (or stays `labeling` with a `needs_review` warning when lines were dropped, D-23). Without `wait` the work runs in the background and the answer is `202`; poll `GET /api/gt/imports/{iid}`.

**Path parameters**

- `iid` (integer): the import number.

**Request body (JSON object)**

- `mapping` (object, optional; `{zip class id as text: challenge class key, or null to drop}`; every used class must be mapped when the report says `needs_mapping`; default: the report's proposal): the class mapping.
- `wait` (boolean, optional; default `false`): `true`: do the work during this call (use for small zips) and answer `200`.

**Response fields**

- `import` (Import): the import; `status` is `running` (202) or `done` (200).

**Errors**

- 404 `not_found`: no such import.
- 400 `bad_mapping`: the mapping names a class that does not exist (`key`).
- 409 `mapping_required, mapping_incomplete`: classes need a mapping (`used`), or some are missing (`missing`).
- 409 `import_running`: it is running already.
- 409 `import_zip_missing`: the stored zip is gone; upload again.
- 409 `bad_transition`: the import is not `ready` (`current`).

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"wait":true}' \
  "$HUB/api/gt/imports/1/commit"
```

```
HTTP 200
{
  "import": {
    "id": 1,
    "zip_sha": "fd97ebfcddb430e8f3f2ed62f41881f318e4386347ced6b6540e6a8431d0b3da",
    "name": "docs-yolo.zip",
    "size": 23808,
    "challenge_id": 1,
    "status": "done",
    "report": {
      "classes": {
        "challenge": [{"key": "apple", "name": "apple"}, …],
        "names": ["apple", "banana"], "names_known": true, "needs_mapping": false,
        "proposal": {"0": "apple", "1": "banana"}, "source": "data.yaml",
        "unmatched_names": [], "used": {"0": 3}
      },
      "empty_labels": 0,
      "entries": 7,
      "images": {
        "ambiguous": {"items": [], "total": 0},
        "duplicates_in_zip": {"items": [], "total": 0},
        "oversize": {"items": [], "total": 0}, "paired": 3, "total": 3, "unique": 3,
        "unlabeled": 0
      },
      "junk_ignored": 0,
      "label_problems": {"counts": {}, "files": 0, "samples": []},
      "orphan_labels": {"items": [], "total": 0},
      "skipped": {"items": [], "total": 0},
      "tags": {"train": 3}
    },
    "mapping": {"0": "apple", "1": "banana"},
    "result": {
      "dropped_lines": 0, "duplicates": 0, "exif_oriented": [], "failed": [],
      "ignored_class_boxes": 0, "ingested": 3, "label_warnings": 0, "labeled": 3,
      "needs_review": [], "negatives": 0, "unlabeled": 0
    },
    "progress": 3,
    "total": 3,
    "error": "",
    "created_by": 1,
    "created_at": "2026-12-02T06:49:40.854754Z",
    "committed_at": "2026-12-02T06:49:42.005987Z"
  }
}
```

## DELETE `/api/gt/imports/{iid}`

**Who may call it:** Teacher. **Success:** HTTP 200.

Cancels an import that has not run and deletes its stored zip.

**Path parameters**

- `iid` (integer): the import number.

**Request body:** none (send nothing, or `{}`).

**Response fields**

- `ok` (boolean): `true`.

**Errors**

- 404 `not_found`: no such import.
- 409 `import_running`: it is running.

**Example:**

```bash
curl -s -X DELETE -b teacher.txt -H 'X-CHUB: 1' "$HUB/api/gt/imports/3"
```

```
HTTP 200
{"ok": true}
```

## GET `/api/gt/pools/{cid}`

**Who may call it:** Teacher. **Success:** HTTP 200.

The pools of a challenge: sizes, usable images, class counts and the warnings that `open-check` uses.

**Path parameters**

- `cid` (integer): the challenge id.

**Query parameters**

- `n` (integer; default: the challenge's `n_images`): the number of images per eval, for the size warnings.

**Response fields**

- `splits` (object): for `sample`, `live` and `final`: `{total, usable, positives, negatives, clusters, revealed, used, not_usable, conflicts}`.
- `per_class` (object): `{class key: {sample, live, final}}`: boxes of usable images.
- `final_locked` (boolean): the final pool can no longer change (D-34).
- `warnings` (array): `{code, severity, ...}`: `live_below_n`, `pool_small`, `final_empty` (errors), `live_small`, `final_small`, `sample_small`, `class_missing_live`, `class_missing_final`, `cluster_split`, `near_dup_live_final`, `contributor_conflict`, `pool_unusable` (warnings).

**Errors**

- 404 `not_found`: no such challenge.

**Example:**

```bash
curl -s -b teacher.txt "$HUB/api/gt/pools/1"
```

```
HTTP 200
{
  "splits": {
    "sample": {
      "total": 8, "usable": 8, "positives": 8, "negatives": 0, "clusters": 8,
      "revealed": 8, "used": 0, "not_usable": 0, "conflicts": 0
    },
    "live": {
      "total": 72, "usable": 72, "positives": 72, "negatives": 0, "clusters": 72,
      "revealed": 72, "used": 72, "not_usable": 0, "conflicts": 0
    },
    "final": {
      "total": 36, "usable": 36, "positives": 36, "negatives": 0, "clusters": 36,
      "revealed": 0, "used": 0, "not_usable": 0, "conflicts": 0
    }
  },
  "per_class": {
    "apple": {"sample": 15, "live": 129, "final": 80},
    "banana": {"sample": 11, "live": 133, "final": 53},
    "orange": {"sample": 17, "live": 141, "final": 69}
  },
  "final_locked": false,
  "warnings": [
    {"code": "final_small", "severity": "warn", "have": 36, "need": 150}
    …
  ]
}
```

## POST `/api/gt/pools/{cid}/assign`

**Who may call it:** Teacher. **Success:** HTTP 200.

Puts images into a pool; all or nothing (D-14, I-07, V-08, V-09, I-12). Putting an image into `sample` after the challenge opened reveals it. Moving an image out of `final` marks it as demoted: it can never go back (I-07).

**Path parameters**

- `cid` (integer): the challenge id.

**Request body (JSON object)**

- `image_ids` (array of integer, required; at least one integer): the images.
- `split` (string, required; `sample`, `live` or `final`): the pool.
- `with_cluster` (boolean, optional; default `false`): also take accepted near-duplicate mates.
- `override_reason` (string, optional; needed for a validator's photo in `final`): why (audited).
- `ack_near_dup` (boolean, optional; default `false`): accept near-duplicates in another pool.

**Response fields**

- `assigned` (array of integer): images put into the pool.
- `unchanged` (array of integer): images that were there already.
- `warnings` (array): the pool warnings as above.

**Errors**

- 404 `not_found`: no such challenge.
- 400 `bad_split, bad_request`: wrong `split` or `image_ids`.
- 409 `pool_guard`: `failures` lists `{image_id, code}` as in `POST /api/library/send`.
- 409 `final_locked`: the final pool is locked.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"image_ids":[292],"split":"live"}' \
  "$HUB/api/gt/pools/6/assign"
```

```
HTTP 200
{
  "assigned": [292],
  "unchanged": [],
  "warnings": [
    {"code": "final_empty", "severity": "error", "have": 0, "need": 1}
    …
  ]
}
```

**Example (an image number that does not exist):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"image_ids":[292,999999],"split":"live"}' \
  "$HUB/api/gt/pools/6/assign"
```

```
HTTP 409
{
  "error": "pool_guard",
  "failures": [{"image_id": 999999, "code": "not_accepted"}]
}
```

## POST `/api/gt/pools/{cid}/remove`

**Who may call it:** Teacher. **Success:** HTTP 200.

Takes images out of the pools of a challenge (softly: past evals keep them).

**Path parameters**

- `cid` (integer): the challenge id.

**Request body (JSON object)**

- `image_ids` (array of integer, required; a list): the images.

**Response fields**

- `removed` (array of integer): ids taken out.

**Errors**

- 404 `not_found`: no such challenge.
- 400 `bad_request`: `image_ids` is not a list.
- 409 `final_locked`: an image is in the locked final pool (`image_id`).

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"image_ids":[292]}' \
  "$HUB/api/gt/pools/6/remove"
```

```
HTTP 200
{
  "removed": [292]
}
```

## GET `/api/gt/export`

**Who may call it:** Teacher. **Success:** HTTP 200.

Streams a YOLO zip of one pool of a challenge: `images/`, `labels/`, `data.yaml`. The download is written to the audit log with the split and version (D-32, A-07).

**Query parameters**

- `challenge_id` (integer; yes): an existing challenge | which challenge.
- `split` (string; `sample`, `live` or `final`; default `live`): which pool.
- `version` (string; `reviewed` (default), `head`, or a version number): which label versions to write.

**Response fields**

- `(zip)` (application/zip): the file `<slug>-<split>.zip`; `Cache-Control: no-store`.

**Errors**

- 404 `not_found`: `challenge_id` is missing or unknown.
- 400 `bad_split, bad_version`: wrong `split` or `version`.
- 500 `blob_missing`: an image file is missing on disk.

**Example:**

```bash
curl -s -b teacher.txt "$HUB/api/gt/export?challenge_id=1&split=sample&version=reviewed"
```

```
HTTP 200
content-type: application/zip
content-disposition: attachment; filename="fruit-2026-sample.zip"
(application/zip, 304203 bytes)
```

## GET `/api/gt/storage`

**Who may call it:** Teacher. **Success:** HTTP 200.

Disk and picture storage numbers for the Images page; `warning` is `true` at 80 % full (D-48).

**Response fields**

- `disk_total` (integer): bytes on the data disk.
- `disk_used` (integer): bytes used.
- `disk_free` (integer): bytes free.
- `disk_pct` (number): percent used.
- `blob_bytes` (integer): bytes in the picture store.
- `blob_count` (integer): files in the picture store.
- `warning` (boolean): the disk is 80 % full or more.
- `images` (integer): images that are not purged.
- `image_bytes` (integer): their size in bytes.

**Example:**

```bash
curl -s -b teacher.txt "$HUB/api/gt/storage"
```

```
HTTP 200
{
  "disk_total": 1455042297856, "disk_used": 1275249369088, "disk_free": 179776151552,
  "disk_pct": 87.6, "blob_bytes": 18327658, "blob_count": 6272, "warning": true,
  "images": 290, "image_bytes": 11273461
}
```

## GET `/api/gt/inbox`

**Who may call it:** Teacher. **Success:** HTTP 200.

The validator photos waiting for a decision (the "Validator photos" inbox, V-04).

**Query parameters**

- `state` (string; `pending` (default), `accepted`, `rejected`, `quarantine` or `withdrawn`): which contributions.
- `limit` (integer; 1-500; default 100): page size.
- `offset` (integer; 0 or more; default 0): start of the page.

**Response fields**

- `items` (array): `{id, image_id, contributor_id, contributor, batch_id, orig_name, note, consent, suggested_challenge_id, state, created_at, thumb_s, thumb_m, w, h, warnings, label_errors, has_labels, image_status}`; photos that merged into an existing image are not listed.
- `total` (integer): how many match.

**Example:**

```bash
curl -s -b teacher.txt "$HUB/api/gt/inbox?limit=2"
```

```
HTTP 200
{
  "items": [
    {
      "id": 1,
      "image_id": 123,
      "contributor_id": 27,
      "contributor": "Hana",
      "batch_id": "demo0",
      "orig_name": "phone-0.jpg",
      "note": "Photo from the school canteen",
      "consent": true,
      "suggested_challenge_id": null,
      "state": "pending",
      "created_at": "2026-12-01T08:14:16.916067Z",
      "thumb_s": "0ddb7adfef20279591d916f31c4f557474cd483b3a607778036d07599f1dab45",
      "thumb_m": "abac803726ae7d32affc0029e770db84e82810acb1ba89eefa31413dca91f562",
      "w": 640,
      "h": 480,
      "warnings": [],
      "label_errors": [],
      "has_labels": false,
      "image_status": "inbox"
    }
    …
  ],
  "total": 10
}
```

## POST `/api/gt/inbox/decide`

**Who may call it:** Teacher. **Success:** HTTP 200.

Decides on validator photos (V-04, V-11). Accepting lets the photo go on to labeling; rejecting needs a reason the validator can read; quarantine hides the photo and purges it after 30 days (the validator sees a rejection without a reason). Each contributor gets one notification per batch (V-12).

**Request body (JSON object)**

- `ids` (array of integer, required; contribution ids): the photos.
- `action` (string, required; `accept`, `reject` or `quarantine`): the decision.
- `reason` (string, optional; required for `reject`): the reason.

**Response fields**

- `done` (array of integer): contribution ids that were decided.
- `skipped` (array of integer): ids that were not pending (or merged).

**Errors**

- 400 `bad_request`: `ids` is not a list of integers.
- 400 `bad_action`: unknown action.
- 400 `reason_required`: `reject` without a reason.

**Example:**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"ids":[9],"action":"accept"}' \
  "$HUB/api/gt/inbox/decide"
```

```
HTTP 200
{
  "done": [9],
  "skipped": []
}
```

**Example (rejecting without a reason):**

```bash
curl -s -X POST \
  -b teacher.txt \
  -H 'X-CHUB: 1' \
  -H 'Content-Type: application/json' \
  -d '{"ids":[10],"action":"reject"}' \
  "$HUB/api/gt/inbox/decide"
```

```
HTTP 400
{"error": "reason_required"}
```

## POST `/api/gt/contributions`

**Who may call it:** Validator. **Success:** HTTP 201 for a new photo, 200 for a replay.

A validator offers one photo (V-01 to V-14). The photo goes through the same checks as an upload. Sending the same file again returns the first answer with `replayed: true`. The consent box is required (my own photo, no identifiable people). At most 200 photos per rolling day and 1000 waiting.

**Query parameters**

- `consent` (string; yes; `1`, `true`, `yes` or `on`): the consent box.
- `name` (string; optional): the original file name.
- `note` (string; optional; at most 500 characters): a note for the teacher.
- `challenge_id` (integer; optional; a challenge that is not a draft): the challenge the photo is meant for.
- `batch` (string; optional; default: a random value): one id for all photos sent together.

**Request body (raw bytes, not JSON):** the photo, at most 40 MB (`41943040` bytes). Send it with `--data-binary`.

**Response fields**

- `id` (integer): the contribution id.
- `state` (string): what the validator sees: `received` (pending), `accepted`, `rejected` (also for quarantine), `withdrawn`.
- `batch_id` (string): the batch.
- `orig_name` (string): the file name.
- `created_at` (string): when it arrived.
- `decided_at` (string or null): when it was decided.
- `replayed` (boolean): `true` when it was sent before.
- `label_errors` (array): problems found in labels (none are sent by this route).

**Errors**

- 403 `forbidden`: the caller is not a validator.
- 400 `consent_required`: the consent box was not ticked.
- 413 `too_large`: the body is larger than 40 MB.
- 422 `image_*`: the photo cannot be used.
- 429 `rate_limited`: 200 photos in 24 hours (`reset_at`, `limit`).
- 429 `too_many_pending`: 1000 photos wait for a decision (`limit`).
- 507 `disk_low, disk_full`: not enough free disk space.

**Example:**

```bash
curl -s -X POST \
  -b validator.txt \
  -H 'X-CHUB: 1' \
  --data-binary @hana-apple.jpg \
  "$HUB/api/gt/contributions?consent=1&name=apple.jpg&note=Apples&challenge_id=1&batch=b1"
```

```
HTTP 201
{
  "id": 11, "state": "received", "batch_id": "b1", "orig_name": "apple.jpg",
  "created_at": "2026-12-02T06:49:45.889711Z", "decided_at": null, "replayed": false,
  "label_errors": []
}
```

**Example (without the consent mark):**

```bash
curl -s -X POST \
  -b validator.txt \
  -H 'X-CHUB: 1' \
  --data-binary @hana-apple.jpg \
  "$HUB/api/gt/contributions?name=hana-apple.jpg"
```

```
HTTP 400
{"error": "consent_required"}
```

## GET `/api/gt/contributions`

**Who may call it:** Validator. **Success:** HTTP 200.

The validator's own contributions, newest first. A rejection shows its reason; a quarantined photo looks like a plain rejection (V-05, V-06).

**Query parameters**

- `limit` (integer; 1-500; default 200): page size.
- `offset` (integer; 0 or more; default 0): start of the page.

**Response fields**

- `items` (array): `{id, state, batch_id, orig_name, created_at, decided_at, note, thumb, label_errors}`; `reason` is present for a rejection; `thumb` is a thumbnail address part (a picture hash) or `null`.

**Example:**

```bash
curl -s -b validator.txt "$HUB/api/gt/contributions?limit=2"
```

```
HTTP 200
{
  "items": [
    {
      "id": 11,
      "state": "received",
      "batch_id": "b1",
      "orig_name": "apple.jpg",
      "created_at": "2026-12-02T06:49:45.889711Z",
      "decided_at": null,
      "note": "Apples",
      "thumb": "23343d2a781b029dafc96464c457391ea51edfac8903cf699fb07345ff8f0d6c",
      "label_errors": []
    }
    …
  ]
}
```

## POST `/api/gt/contributions/{cid}/withdraw`

**Who may call it:** Validator. **Success:** HTTP 200.

Withdraws a contribution that is still pending (V-14). The image is removed when nobody else has a claim on it.

**Path parameters**

- `cid` (integer): the contribution id.

**Request body:** none (send nothing, or `{}`).

**Response fields**

- `id` (integer): the contribution id.
- `state` (string): `withdrawn`.
- `batch_id` (string): the batch.
- `orig_name` (string): the file name.
- `created_at` (string): when it arrived.
- `decided_at` (string): when it was withdrawn.

**Errors**

- 404 `not_found`: not the caller's contribution.
- 409 `not_pending`: it was decided already.

**Example:**

```bash
curl -s -X POST -b validator.txt -H 'X-CHUB: 1' "$HUB/api/gt/contributions/12/withdraw"
```

```
HTTP 200
{
  "id": 12,
  "state": "withdrawn",
  "batch_id": "b-docs-2",
  "orig_name": "withdraw-me.jpg",
  "created_at": "2026-12-02T06:49:46.316994Z",
  "decided_at": "2026-12-02T06:49:46.327455Z"
}
```

## POST `/api/gt/contributions/{cid}/labels`

**Who may call it:** Validator. **Success:** HTTP 200.

Adds YOLO labels to a pending contribution (V-03). The body is the text of a YOLO label file, one box per line `class cx cy w h` (fractions); class numbers are positions in the classes of the challenge the photo was offered for. The same parser as for the zip import is used and problems are returned with line numbers.

**Path parameters**

- `cid` (integer): the contribution id.

**Request body (raw bytes, not JSON):** the label text, UTF-8, at most 2 MB (`2097152` bytes).

**Response fields**

- `boxes` (integer): how many boxes were stored.
- `label_errors` (array): problems with line numbers (`{line, code, ...}`).
- `warnings` (array): warnings with line numbers.

**Errors**

- 404 `not_found`: not the caller's contribution.
- 409 `not_pending`: it was decided already.
- 400 `labels_need_challenge`: no challenge was given for the photo (or it is a draft).
- 409 `labels_exist`: the image has labels already.
- 413 `too_large`: the body is larger than 2 MB.

**Example:**

```bash
curl -s -X POST \
  -b validator.txt \
  -H 'X-CHUB: 1' \
  --data-binary @labels.txt \
  "$HUB/api/gt/contributions/13/labels"
```

```
HTTP 200
{"boxes": 1, "label_errors": [], "warnings": []}
```

## GET `/api/gt/blob/{digest}`

**Who may call it:** Teacher or validator (a validator only for his own pending photos). **Success:** HTTP 200.

One stored picture by its hash: the full picture (JPEG) or a thumbnail (WebP). The type is fixed (S-09). Browsers keep it for a year (`private, immutable`).

**Path parameters**

- `digest` (string): the `sha`, `thumb_s` or `thumb_m` of an image.

**Response fields**

- `(image)` (JPEG or WebP): the picture.

**Errors**

- 404 `not_found`: no such picture, or a validator asks for a photo that is not his own pending one.

**Example:**

```bash
curl -s \
  -b teacher.txt \
  "$HUB/api/gt/blob/27ef3e222f6723aaafb8e2d0a7612e60e4f9c7bb1914ac7560a36a54102c437b"
```

```
HTTP 200
content-type: image/webp
etag: "fcfec9d11847cd79c104cc57d7bcce13"
cache-control: private, max-age=31536000, immutable
(image/webp, 1016 bytes)
```

# Student kit downloads {#sec:api-kit}

Routes of `hub/api/kit.py`. The sample images of a challenge are public once the challenge opens. Entrants download them with their answers so that `local_check.py` of the student kit can score a miner on the same images and the same scoring settings as the board does.

## GET `/api/challenges/{slug}/sample.zip`

**Who may call it:** Any active user; a student must be an entrant and the challenge must not be a draft (otherwise 404). **Success:** HTTP 200.

The sample pool as a zip: `images/<nnn>.jpg` (the normalised pictures, exactly what the sandbox sends), `labels/<nnn>.txt` (YOLO labels `class cx cy w h` as fractions; an empty file means no objects), `data.yaml` (class names in challenge order, the index is the class id the miner must output) and `settings.json` (`challenge`, `classes`, `preset`, `weights`, `theta`, `beta`, `floor`, `max_boxes`, `latency_ms`, `latency_q`).

**Path parameters**

- `slug` (string): the short name.

**Response fields**

- `(zip)` (application/zip): `<slug>-sample.zip` as an attachment.

**Errors**

- 404 `not_found`: no such challenge, a draft, or a student who is not an entrant.

**Example:**

```bash
curl -s -b student.txt "$HUB/api/challenges/fruit-2026/sample.zip"
```

```
HTTP 200
content-type: application/zip
content-disposition: attachment; filename="fruit-2026-sample.zip"
(application/zip, 203122 bytes)
```

## GET `/api/sample-image/{slug}/{idx}`

**Who may call it:** Same as `sample.zip`. **Success:** HTTP 200.

One sample image by position, as JPEG. The Check-repo result page shows the boxes on these pictures. Browsers may keep it for an hour.

**Path parameters**

- `slug` (string): the short name.
- `idx` (integer): position in the sample pool, starting at 0.

**Response fields**

- `(image)` (JPEG): the picture.

**Errors**

- 404 `not_found`: no such challenge or position, or the caller may not see it.

**Example:**

```bash
curl -s -b student.txt "$HUB/api/sample-image/fruit-2026/0"
```

```
HTTP 200
content-type: image/jpeg
etag: "2065cee2b7109bb82af770e4ac51b05c"
cache-control: private, max-age=3600
(image/jpeg, 45029 bytes)
```

# Index of routes {#sec:api-index}

@tbl:index lists every route of the hub in the order of this document. "Who" is the short form of the access rule; the route sections give the details (the 404 rule of @sec:api-roles applies to every role check). The last column names the chapter.

Table: All routes {#tbl:index widths=11,39,28,22}

| Method | Path | Who | Chapter |
|---|---|---|---|
| GET | `/api/health` | Anyone, no sign-in | @sec:api-system |
| GET | `/api/state` | Anyone, no sign-in | @sec:api-system |
| ANY | `/api/{rest}` | Anyone | @sec:api-system |
| GET | `/static/{path}` | Anyone, no sign-in | @sec:api-system |
| GET | `/{path}` | Anyone, no sign-in | @sec:api-system |
| POST | `/api/setup` | Anyone, only while no active teacher exists | @sec:api-auth |
| POST | `/api/signup` | Anyone | @sec:api-auth |
| POST | `/api/signup/edit` | A person who is waiting | @sec:api-auth |
| POST | `/api/login` | Anyone | @sec:api-auth |
| POST | `/api/logout` | Any signed-in person | @sec:api-auth |
| GET | `/api/me` | Any signed-in person | @sec:api-auth |
| PATCH | `/api/me` | Active users | @sec:api-auth |
| POST | `/api/me/password` | Any signed-in person | @sec:api-auth |
| POST | `/api/me/logout-others` | Active users | @sec:api-auth |
| POST | `/api/me/avatar` | Any signed-in person | @sec:api-auth |
| DELETE | `/api/me/avatar` | Any signed-in person | @sec:api-auth |
| GET | `/api/users` | Teacher | @sec:api-users |
| POST | `/api/users/{uid}/approve` | Teacher | @sec:api-users |
| POST | `/api/users/{uid}/reject` | Teacher | @sec:api-users |
| POST | `/api/users/{uid}/disable` | Teacher | @sec:api-users |
| POST | `/api/users/{uid}/enable` | Teacher | @sec:api-users |
| POST | `/api/users/{uid}/reset-password` | Teacher | @sec:api-users |
| POST | `/api/users/{uid}/role` | Teacher | @sec:api-users |
| POST | `/api/users/{uid}/remove` | Teacher | @sec:api-users |
| POST | `/api/users/{uid}/avatar-reset` | Teacher | @sec:api-users |
| POST | `/api/users/{uid}/gogs-unlink` | Teacher | @sec:api-users |
| GET | `/api/classes` | Teacher | @sec:api-users |
| POST | `/api/classes` | Teacher | @sec:api-users |
| PATCH | `/api/classes/{cid}` | Teacher | @sec:api-users |
| GET | `/api/blob/avatar/{digest}` | Anyone, no sign-in | @sec:api-users |
| POST | `/api/me/gogs/link` | Any signed-in person, also a waiting one | @sec:api-gogs |
| POST | `/api/me/gogs/verify` | Any signed-in person, also a waiting one | @sec:api-gogs |
| POST | `/api/groups/{gid}/org/link` | The group's leader, or a teacher | @sec:api-gogs |
| POST | `/api/groups/{gid}/org/verify` | The group's leader, or a teacher | @sec:api-gogs |
| GET | `/api/admin/gogs` | Teacher | @sec:api-gogs |
| PUT | `/api/admin/gogs` | Teacher | @sec:api-gogs |
| GET | `/api/challenges` | Any active user | @sec:api-challenges |
| POST | `/api/challenges` | Teacher | @sec:api-challenges |
| GET | `/api/challenges/{slug}` | Any active user | @sec:api-challenges |
| PATCH | `/api/challenges/{slug}` | Teacher | @sec:api-challenges |
| POST | `/api/challenges/{slug}/duplicate` | Teacher | @sec:api-challenges |
| GET | `/api/challenges/{slug}/open-check` | Teacher | @sec:api-challenges |
| GET | `/api/challenges/{slug}/announcement-draft` | Teacher | @sec:api-challenges |
| POST | `/api/challenges/{slug}/announce` | Teacher | @sec:api-challenges |
| POST | `/api/challenges/{slug}/pools/auto-split` | Teacher | @sec:api-challenges |
| POST | `/api/challenges/{slug}/open` | Teacher | @sec:api-challenges |
| POST | `/api/challenges/{slug}/pause` | Teacher | @sec:api-challenges |
| POST | `/api/challenges/{slug}/resume` | Teacher | @sec:api-challenges |
| POST | `/api/challenges/{slug}/draft` | Teacher | @sec:api-challenges |
| POST | `/api/challenges/{slug}/stop` | Teacher | @sec:api-challenges |
| POST | `/api/challenges/{slug}/reopen` | Teacher | @sec:api-challenges |
| POST | `/api/challenges/{slug}/finalize` | Teacher | @sec:api-challenges |
| POST | `/api/challenges/{slug}/archive` | Teacher | @sec:api-challenges |
| POST | `/api/challenges/{slug}/join` | A student whose Gogs link is verified | @sec:api-entrants |
| POST | `/api/challenges/{slug}/leave` | A student in an individual challenge | @sec:api-entrants |
| GET | `/api/challenges/{slug}/me` | Any active user | @sec:api-entrants |
| GET | `/api/challenges/{slug}/entrants` | Teacher, validator | @sec:api-entrants |
| POST | `/api/challenges/{slug}/entrants` | Teacher | @sec:api-entrants |
| POST | `/api/challenges/{slug}/test-entry` | Teacher | @sec:api-entrants |
| POST | `/api/entrants/{eid}/status` | Teacher | @sec:api-entrants |
| GET | `/api/challenges/{slug}/groups` | Any active user | @sec:api-groups |
| POST | `/api/challenges/{slug}/groups` | Teacher | @sec:api-groups |
| POST | `/api/challenges/{slug}/groups/auto` | Teacher | @sec:api-groups |
| POST | `/api/challenges/{slug}/groups/import` | Teacher | @sec:api-groups |
| POST | `/api/challenges/{slug}/groups/copy` | Teacher | @sec:api-groups |
| POST | `/api/challenges/{slug}/groups/propose` | Student | @sec:api-groups |
| GET | `/api/challenges/{slug}/classmates` | Any active user | @sec:api-groups |
| GET | `/api/challenges/{slug}/ungrouped` | Teacher | @sec:api-groups |
| POST | `/api/groups/{gid}/invite-response` | Student | @sec:api-groups |
| POST | `/api/groups/{gid}/decide` | Teacher | @sec:api-groups |
| POST | `/api/groups/{gid}/leader` | The group's leader | @sec:api-groups |
| POST | `/api/groups/{gid}/remove-member` | Teacher | @sec:api-groups |
| POST | `/api/groups/{gid}/move` | Teacher | @sec:api-groups |
| POST | `/api/groups/{gid}/avatar` | The group's leader, or a teacher | @sec:api-groups |
| GET | `/api/challenges/{slug}/repo` | A student | @sec:api-commits |
| GET | `/api/challenges/{slug}/commits` | Any active user | @sec:api-commits |
| POST | `/api/challenges/{slug}/commits` | A student who is an entrant | @sec:api-commits |
| GET | `/api/commits/{cid}` | The entrant's members, teachers and validators | @sec:api-commits |
| POST | `/api/challenges/{slug}/commits/{cid}/reactivate` | A student who is an entrant | @sec:api-commits |
| POST | `/api/commits/{cid}/invalidate` | Teacher | @sec:api-commits |
| POST | `/api/challenges/{slug}/entrants/{eid}/upload` | Teacher | @sec:api-commits |
| POST | `/api/challenges/{slug}/preflight` | A student who is an entrant | @sec:api-commits |
| GET | `/api/jobs/{jid}` | The person who started the job, or a teacher | @sec:api-commits |
| GET | `/api/challenges/{slug}/board` | Any active user | @sec:api-evals |
| GET | `/api/challenges/{slug}/evals/mine` | Any active user | @sec:api-evals |
| GET | `/api/challenges/{slug}/evals/{kind}/{number}` | Any active user | @sec:api-evals |
| GET | `/api/evals/{eval_id}/images/{idx}` | Any active user | @sec:api-evals |
| POST | `/api/challenges/{slug}/run-now` | Teacher | @sec:api-evals |
| POST | `/api/challenges/{slug}/skip-next` | Teacher | @sec:api-evals |
| POST | `/api/challenges/{slug}/evals/{kind}/{number}/delete` | Teacher | @sec:api-evals |
| POST | `/api/challenges/{slug}/rescore` | Teacher | @sec:api-evals |
| POST | `/api/challenges/{slug}/rejudge-latency` | Teacher | @sec:api-evals |
| POST | `/api/challenges/{slug}/final/rerun` | Teacher | @sec:api-evals |
| POST | `/api/challenges/{slug}/final/exclude` | Teacher | @sec:api-evals |
| GET | `/api/challenges/{slug}/tv-link` | Teacher | @sec:api-evals |
| POST | `/api/challenges/{slug}/tv-link` | Teacher | @sec:api-evals |
| DELETE | `/api/challenges/{slug}/tv-link` | Teacher | @sec:api-evals |
| GET | `/api/tv/{slug}` | Anyone who knows the secret | @sec:api-evals |
| GET | `/api/challenges/{slug}/flags` | Teacher, validator | @sec:api-integrity |
| POST | `/api/challenges/{slug}/flags` | Teacher, validator | @sec:api-integrity |
| POST | `/api/flags/{fid}/resolve` | Teacher | @sec:api-integrity |
| GET | `/api/challenges/{slug}/comments` | Any active user | @sec:api-integrity |
| POST | `/api/challenges/{slug}/comments` | Teacher, validator | @sec:api-integrity |
| POST | `/api/results/{rid}/rerun` | Teacher, validator | @sec:api-integrity |
| POST | `/api/challenges/{slug}/tiebreak-override` | Teacher | @sec:api-integrity |
| POST | `/api/challenges/{slug}/baselines` | Teacher | @sec:api-integrity |
| GET | `/api/commits/{cid}/files/{path}` | Teacher, validator | @sec:api-integrity |
| GET | `/api/challenges/{slug}/code-public` | Teacher | @sec:api-integrity |
| POST | `/api/challenges/{slug}/code-public` | Teacher | @sec:api-integrity |
| POST | `/api/challenges/{slug}/prelabel` | Teacher | @sec:api-integrity |
| GET | `/api/channels` | Any active user | @sec:api-chat |
| GET | `/api/channels/{id}/messages` | Any active user | @sec:api-chat |
| POST | `/api/channels/{id}/messages` | Any active user | @sec:api-chat |
| POST | `/api/channels/{id}/attachments` | Any active user | @sec:api-chat |
| GET | `/api/attachments/{id}/{kind}` | Any active user | @sec:api-chat |
| GET | `/api/channels/{id}/pins` | Any active user | @sec:api-chat |
| GET | `/api/channels/{id}/members` | Any active user | @sec:api-chat |
| GET | `/api/chat/search` | Any active user | @sec:api-chat |
| POST | `/api/channels/{id}/read` | Any active user | @sec:api-chat |
| PATCH | `/api/messages/{id}` | The message's author | @sec:api-chat |
| DELETE | `/api/messages/{id}` | The message's author, or a teacher | @sec:api-chat |
| POST | `/api/messages/{id}/reactions` | Any active user | @sec:api-chat |
| POST | `/api/messages/{id}/pin` | Teacher | @sec:api-chat |
| GET | `/api/messages/{id}/history` | Teacher | @sec:api-chat |
| POST | `/api/channels/{id}/mute` | Teacher | @sec:api-chat |
| GET | `/api/channels/{id}/mutes` | Teacher | @sec:api-chat |
| POST | `/api/channels/{id}/lock` | Teacher | @sec:api-chat |
| POST | `/api/channels/{id}/slowmode` | Teacher | @sec:api-chat |
| GET | `/api/poll` | Any active user | @sec:api-notify |
| GET | `/api/notifications` | Any active user | @sec:api-notify |
| POST | `/api/notifications/read` | Any active user | @sec:api-notify |
| GET | `/api/home` | Teacher, validator | @sec:api-admin |
| GET | `/api/admin/health` | Teacher | @sec:api-admin |
| POST | `/api/admin/calibrate` | Teacher | @sec:api-admin |
| GET | `/api/admin/settings` | Teacher | @sec:api-admin |
| PATCH | `/api/admin/settings` | Teacher | @sec:api-admin |
| GET | `/api/admin/audit` | Teacher | @sec:api-admin |
| GET | `/api/admin/audit.csv` | Teacher | @sec:api-admin |
| POST | `/api/admin/audit/revert` | Teacher | @sec:api-admin |
| GET | `/api/challenges/{slug}/adjustments` | Any active user: the teacher sees all rows,… | @sec:api-admin |
| POST | `/api/challenges/{slug}/adjustments` | Teacher | @sec:api-admin |
| GET | `/api/challenges/{slug}/export.csv` | Teacher | @sec:api-admin |
| POST | `/api/entrants/{eid}/clear-latency` | Teacher | @sec:api-admin |
| GET | `/api/admin/backup-passphrase` | Teacher | @sec:api-admin |
| PUT | `/api/admin/backup-passphrase` | Teacher | @sec:api-admin |
| POST | `/api/admin/gogs/relink-all` | Teacher | @sec:api-admin |
| GET | `/api/library/folders` | Teacher | @sec:api-library |
| POST | `/api/library/folders` | Teacher | @sec:api-library |
| PATCH | `/api/library/folders/{fid}` | Teacher | @sec:api-library |
| DELETE | `/api/library/folders/{fid}` | Teacher | @sec:api-library |
| POST | `/api/library/folders/{fid}/add` | Teacher | @sec:api-library |
| POST | `/api/library/folders/{fid}/remove` | Teacher | @sec:api-library |
| POST | `/api/library/move` | Teacher | @sec:api-library |
| GET | `/api/library/images` | Teacher | @sec:api-library |
| GET | `/api/library/ids` | Teacher | @sec:api-library |
| POST | `/api/library/review` | Teacher | @sec:api-library |
| POST | `/api/library/send` | Teacher | @sec:api-library |
| POST | `/api/library/unsend` | Teacher | @sec:api-library |
| POST | `/api/library/delete` | Teacher | @sec:api-library |
| POST | `/api/gt/images` | Teacher | @sec:api-gt |
| GET | `/api/gt/images` | Teacher | @sec:api-gt |
| GET | `/api/gt/images/{iid}` | Teacher | @sec:api-gt |
| PATCH | `/api/gt/images/{iid}` | Teacher | @sec:api-gt |
| POST | `/api/gt/images/{iid}/status` | Teacher | @sec:api-gt |
| GET | `/api/gt/images/{iid}/labels` | Teacher | @sec:api-gt |
| POST | `/api/gt/images/{iid}/labels` | Teacher | @sec:api-gt |
| POST | `/api/gt/images/{iid}/review` | Teacher | @sec:api-gt |
| POST | `/api/gt/images/{iid}/revert` | Teacher | @sec:api-gt |
| POST | `/api/gt/images/{iid}/transform` | Teacher | @sec:api-gt |
| DELETE | `/api/gt/images/{iid}` | Teacher | @sec:api-gt |
| POST | `/api/gt/imports` | Teacher | @sec:api-gt |
| GET | `/api/gt/imports/{iid}` | Teacher | @sec:api-gt |
| POST | `/api/gt/imports/{iid}/commit` | Teacher | @sec:api-gt |
| DELETE | `/api/gt/imports/{iid}` | Teacher | @sec:api-gt |
| GET | `/api/gt/pools/{cid}` | Teacher | @sec:api-gt |
| POST | `/api/gt/pools/{cid}/assign` | Teacher | @sec:api-gt |
| POST | `/api/gt/pools/{cid}/remove` | Teacher | @sec:api-gt |
| GET | `/api/gt/export` | Teacher | @sec:api-gt |
| GET | `/api/gt/storage` | Teacher | @sec:api-gt |
| GET | `/api/gt/inbox` | Teacher | @sec:api-gt |
| POST | `/api/gt/inbox/decide` | Teacher | @sec:api-gt |
| POST | `/api/gt/contributions` | Validator | @sec:api-gt |
| GET | `/api/gt/contributions` | Validator | @sec:api-gt |
| POST | `/api/gt/contributions/{cid}/withdraw` | Validator | @sec:api-gt |
| POST | `/api/gt/contributions/{cid}/labels` | Validator | @sec:api-gt |
| GET | `/api/gt/blob/{digest}` | Teacher, validator | @sec:api-gt |
| GET | `/api/challenges/{slug}/sample.zip` | Any active user | @sec:api-kit |
| GET | `/api/sample-image/{slug}/{idx}` | Same as `sample.zip` | @sec:api-kit |

# Glossary {#sec:api-glossary}

Table: Terms used in this document {#tbl:glossary widths=24,76}

| Term | Meaning |
|---|---|
| active user | a person whose account is `active`: a student, validator or teacher who may use the hub |
| audit log | the append-only list of changes with a hash chain (`GET /api/admin/audit`) |
| baseline | a teacher-registered model that runs in every eval as a shadow entrant and is never ranked |
| challenge, slug | one competition; its short name (3-40 lowercase letters, digits, dashes) used in addresses |
| challenge-bot | the Gogs account the hub uses to read repositories; its token is stored by `PUT /api/admin/gogs` |
| commit | choosing a Gogs commit (a 40-character SHA) as the entrant's active model |
| cookie jar | the file where `curl -c` saves the session cookie and `curl -b` reads it |
| cursor | the opaque text that `GET /api/poll` gives and expects back |
| entrant | who competes: one student, one group, or a baseline |
| eval | one cycle in which the same images are run through every active model; the kinds are `live`, `final` and `quick` |
| ground truth (GT) | the reviewed boxes of the images that evals are scored against |
| group, leader | group mode: the team, and the one member who commits |
| Gogs | the school's git server |
| limited session | the session of a person who is waiting for approval or was rejected |
| miner | the entrant's `miner.py` plus `.onnx` model |
| pool | where an image is used: `sample` (public), `live` (evals), `final` (hidden) |
| row_version | the number of a challenge that grows with every change; used to detect two people saving at once |
| sandbox | the locked container a miner runs in |
| staff | teachers and validators |
| teacher, student, validator | the three roles |
| TV link | the read-only board address with a secret, for the classroom screen |
| validator | a senior who audits and mentors, and may offer photos |
| `X-CHUB` | the header `X-CHUB: 1` that every write request must carry |
