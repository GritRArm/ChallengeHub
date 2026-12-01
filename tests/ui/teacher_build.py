"""Builds the web app for the teacher-screen tests into a temp folder.

Why: the teacher, data and validator screens register their routes in web/src/routes.teacher.ts, and the shell (router +
App) has to merge that table. Until the shell does, this helper copies web/ to a temp folder, adds the three small
merge hunks below to the copy, and builds there. The real web/ and static/app are never touched. When the shell
already contains the merge (it mentions `matchExt` or `routes.teacher`), nothing is patched.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NODE_BIN = ROOT / ".tools" / "node" / "bin"

ROUTER_HUNKS = [
    ("/** Client-side router on the history API.",
     "import { matchExt, type ExtMatch } from './extRoutes';\n/** Client-side router on the history API."),
    ("  query: URLSearchParams;\n}", "  query: URLSearchParams;\n  ext?: ExtMatch;\n}"),
    ("  if (path === '/' || path === '/home')",
     "  const ext = matchExt(path);\n  if (ext) return { ...base, name: ext.route.nav ?? 'data', slug: ext.params.slug ?? '', ext };\n  if (path === '/' || path === '/home')"),
]
APP_HUNKS = [
    ("  import MockBar from './shell/MockBar.svelte';",
     "  import MockBar from './shell/MockBar.svelte';\n  import ExtHost from './lib/components/teacher/ExtHost.svelte';"),
    ("      {:else if r.name === 'home'}<Home />", "      {:else if r.ext}<ExtHost ext={r.ext} />\n      {:else if r.name === 'home'}<Home />"),
]


def shell_has_merge(web: Path) -> bool:
    src = (web / "src/lib/router.svelte.ts").read_text()
    return "matchExt" in src or "routes.teacher" in src


def build(dest: Path) -> Path:
    """Returns the static folder to serve (index.html, app/, texts/, themes/, fonts/)."""
    web = dest / "web"
    shutil.copytree(ROOT / "web", web, ignore=shutil.ignore_patterns("node_modules"), symlinks=True)
    os.symlink((ROOT / "web" / "node_modules").resolve(), web / "node_modules")
    if not shell_has_merge(web):
        for rel, hunks in (("src/lib/router.svelte.ts", ROUTER_HUNKS), ("src/App.svelte", APP_HUNKS)):
            p = web / rel
            s = p.read_text()
            for a, b in hunks:
                assert a in s, f"shell changed: cannot find {a!r} in {rel}"
                s = s.replace(a, b, 1)
            p.write_text(s)
    static = dest / "static"
    static.mkdir(parents=True, exist_ok=True)
    for item in (ROOT / "static").iterdir():                 # everything the page loads at runtime (boot.js too);
        if item.name in ("app", "index.html") or (static / item.name).exists():   # before the build: the bundle
            continue                                          # embeds texts/en.json as its fallback (O-51)
        if item.is_dir():
            shutil.copytree(item, static / item.name)
        else:
            shutil.copy2(item, static / item.name)
    from hub import VERSION
    env = {**os.environ, "PATH": f"{NODE_BIN}:{os.environ['PATH']}", "CHUB_VERSION": VERSION}
    r = subprocess.run([str(web / "node_modules/.bin/vite"), "build"], cwd=web, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    (dest / "build.log").write_text(r.stdout)
    return static
