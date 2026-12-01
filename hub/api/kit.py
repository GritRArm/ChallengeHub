"""Student kit downloads: the public sample set as a zip that `local_check.py` reads (§3 item 14, item 17).

sample.zip contains:
  images/<n>.jpg        the normalized sample images (exactly what the sandbox sends; BGR after decode)
  labels/<n>.txt        YOLO labels: class cx cy w h (fractions), one line per box; empty file = no objects
  data.yaml             class names in challenge order (index = cls_id the miner must output)
  settings.json         the scoring preset/weights/θ/β/floor, max boxes, latency limit — so the local number
                        is computed exactly like the board
Sample images are public once the challenge opens, so enrolled students and staff may download them.
"""
from __future__ import annotations

import io
import json
import zipfile

from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from .. import challenges, db, entrants
from ..webutil import api, not_found
from .challenges import load


@api(auth="user")
def sample_zip(request: Request):
    ch = load(request)
    u = request.state.user
    if u["role"] == "student" and (entrants.for_user(ch["id"], u["id"]) is None or ch["state"] == "draft"):
        raise not_found()
    from ..gt import store as gt_store
    s = challenges.settings_of(ch)
    pool = gt_store.usable_pool(ch["id"], "sample")
    ids = [p["id"] for p in pool]
    versions = gt_store.label_versions_for(ch["id"], ids)
    classes = db.loads(ch["classes"], [])
    keys = {c["key"]: i for i, c in enumerate(classes)}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n, iid in enumerate(ids, start=1):
            sha = db.scalar("SELECT sha FROM images WHERE id=?", (iid,))
            z.writestr(f"images/{n:03d}.jpg", request.app.state.blobs.read(sha))
            lab = db.one("SELECT boxes FROM labels WHERE image_id=? AND version=?", (iid, versions.get(iid, -1)))
            lines = []
            for b in db.loads(lab["boxes"] if lab else "[]", []):
                if b.get("k") in keys:
                    cx, cy = (b["x1"] + b["x2"]) / 2, (b["y1"] + b["y2"]) / 2
                    lines.append(f"{keys[b['k']]} {cx:.6f} {cy:.6f} {b['x2'] - b['x1']:.6f} {b['y2'] - b['y1']:.6f}")
            z.writestr(f"labels/{n:03d}.txt", "\n".join(lines) + ("\n" if lines else ""))
        z.writestr("data.yaml", "names:\n" + "".join(f"  {i}: {c['name']}\n" for i, c in enumerate(classes)))
        z.writestr("settings.json", json.dumps({
            "challenge": ch["slug"], "classes": [c["name"] for c in classes],
            "preset": s["preset"], "weights": s["weights"], "theta": s["theta"], "beta": s["beta"],
            "floor": s["floor"], "max_boxes": s["max_boxes"], "latency_ms": s["latency_ms"],
            "latency_q": s["latency_q"]}, indent=2))
    return Response(buf.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{ch["slug"]}-sample.zip"'})


@api(auth="user")
def sample_image(request: Request):
    """Sample image by position (used by the preflight result page). Same access as sample.zip."""
    from starlette.responses import FileResponse

    from ..gt import store as gt_store
    ch = load(request)
    u = request.state.user
    if u["role"] == "student" and (entrants.for_user(ch["id"], u["id"]) is None or ch["state"] == "draft"):
        raise not_found()
    pool = gt_store.usable_pool(ch["id"], "sample")
    try:
        idx = int(request.path_params["idx"])
        iid = pool[idx]["id"]
    except (ValueError, IndexError):
        raise not_found()
    sha = db.scalar("SELECT sha FROM images WHERE id=?", (iid,))
    return FileResponse(request.app.state.blobs.path(sha), media_type="image/jpeg",
                        headers={"Cache-Control": "private, max-age=3600"})


routes = [Route("/api/challenges/{slug}/sample.zip", sample_zip, methods=["GET"]),
          Route("/api/sample-image/{slug}/{idx:int}", sample_image, methods=["GET"])]
