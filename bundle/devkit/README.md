# Offline dev kit

With this folder you can change and test Challenge Hub **with no internet**: change the Python code, change the web
page, run the tests, and build a new bundle for the next USB stick (the bundle build itself needs internet only to
download Docker/Python/Node once; see "Building a new USB folder").

## What is inside

| Folder | What |
|---|---|
| `source/` | the whole project (code, web source, tests, docs, scripts) as one archive |
| `node/` | Node.js (the same version as the project), `web-node_modules.tar.gz` (all packages `npm run build` needs) and `libatomic.so.1` (a system library that Node needs and a minimal Linux may lack) |
| `python/` | a portable Python 3.12 |
| `wheels/` | every Python package the tests and the dev tools need (pytest, httpx, pycocotools, onnxruntime, opencv, onnx ...), with hashes |
| `setup.sh` | unpacks everything into a working folder |

**Not included:** Playwright and its browsers (about 600 MB). So the screenshot tests in `tests/ui` do not run
offline. Everything else does. If you want them: on a computer with internet run `pip install playwright` and
`playwright install chromium`, then copy the `~/.cache/ms-playwright` folder here.

## Set up (once, about 2 minutes)

You need a Linux PC (x86-64) or WSL. Open a terminal in this folder:

```
./setup.sh ~/challenge-hub-dev
cd ~/challenge-hub-dev
tools/dev.sh setup-check
```

`setup-check` must print the Python, Node and npm versions and `packages: ok`.

## Every day

```
tools/dev.sh test                 # unit + api tests (about 1-2 minutes)
tools/dev.sh test tests/unit/test_images.py -k thumb      # a few tests
tools/dev.sh ui                   # rebuild the web page after you changed web/src/...
tools/dev.sh serve                # run the hub on http://localhost:8090/ with your own test data in ./data-dev
tools/dev.sh shell                # a shell with python/node ready
```

**Text and colours without any rebuild:** edit `static/texts/en.json`, `static/themes/<name>/theme.css`,
`static/fonts/`. Reload the browser page. Only changes inside `web/src/` need `tools/dev.sh ui`.

## Docker tests (sandbox)

`tests/escape` and some `tests/api` tests need Docker and the sandbox image. On a machine where Challenge Hub is
installed, the engine is already there: run

```
sudo chub start
CHUB_TEST_DOCKER_HOST=unix:///run/chub-engine.sock tools/dev.sh test tests/escape
```

Without Docker those tests are skipped, not failed.

## Putting a change on the live machine (no internet)

1. Change the code, test it (`tools/dev.sh test`), rebuild the page if needed (`tools/dev.sh ui`).
2. Change the version in `hub/__init__.py` (for example `0.1.0` to `0.1.1`).
3. Make a new USB folder from the old one: `tools/repack.sh /path/to/ChallengeHub-OLD /path/to/ChallengeHub-NEW`
   It keeps Python, packages, engine and the sandbox image and replaces only the program files.
4. On the school machine: `sudo chub upgrade /path/to/ChallengeHub-NEW` (a backup is made first; `sudo chub rollback`
   goes back). On Windows run it inside the distro: `wsl -d chub -u root -- chub upgrade /mnt/c/Users/.../ChallengeHub-NEW`.

New Python packages or a new sandbox image need the full `bundle/build.sh`, which downloads files once (internet).

Questions about a rule? Every rule has an ID such as `C-08` in `docs/edge-cases.md`, and the tests that cover it have
the same ID in their name (`test_C08_...`). Change the rule row first, then the code, then the test.
