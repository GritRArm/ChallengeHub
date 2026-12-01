# Request to school IT: Gogs settings for the classroom challenge

Hello, I am running a classroom AI challenge ("Challenge Hub") on our school network. Students keep their work
in our Gogs server. The hub reads their repositories with one normal Gogs account. It never needs an admin
account and never writes to Gogs.

Please help with these items:

| # | Request | Why |
|---|---|---|
| 1 | **Run Gogs version 0.14.4 or newer.** | Gogs 0.14.2 and older have a critical security bug (CVE-2026-52813, CVSS 10): any logged-in student could take over the server. 0.14.4 also fixes a password-reset login bypass. |
| 2 | **Create a normal user `challenge-bot`** and give me its password (I will create a token for it). | The hub uses this account to read the students' repositories. |
| 3 | **Keep git over HTTP switched on.** | The hub downloads commits over HTTP with the bot's token. |
| 4 | **Let normal users create organizations** (`[admin] DISABLE_REGULAR_ORG_CREATION = false`), or create the organizations I send you (the hub exports a list). | In group mode each group uses an organization repository. Note: on 0.14.4 the API still lets users create organizations even when this switch is on, so the switch alone does not block it. |
| 5 | **Repository creation limit of at least 2 per user** (`[repository] MAX_CREATION_LIMIT = -1` or ≥ 2). | Each student needs a challenge repo and a small verification repo. |
| 6 | **Large pushes**: if there is a proxy in front of Gogs, allow request bodies of at least **100 MB**. | Student models (`.onnx` files) are 10–50 MB. |
| 7 | **Confirm the address and port** (I have `http://192.168.45.220:3000`). | Typed into the hub settings. |

**Not needed:** webhooks, admin tokens, LFS, OAuth, SSH access, changes to `LOCAL_NETWORK_ALLOWLIST`.

**Every student needs a Gogs account.** The hub checks that each student owns their account. The student puts a
one-time code in a small file in their repository. No passwords are shared.

Thank you!
