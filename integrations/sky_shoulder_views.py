"""Compare sidecar coverage on camera-visible V9 surfaces without a renderer."""

import itertools
import json

import numpy as np
from scipy.spatial import cKDTree

from integrations import sky_civil_edge_stone_view as view
from integrations import sky_civil_edge_wall as wall
from integrations import sky_shoulder as base
from integrations import sky_shoulder_direct as direct
from touge.acr import _require
from touge.project import sha


def decode(folder, tree):
    meta = json.loads((folder / "index.json").read_bytes())
    raw = base.src.packet(meta["packet"], folder)
    rows = np.frombuffer(raw, base.LAYOUT)
    dist, ids = tree.query(rows["xyz"])
    _require((dist == 0).all() and len(np.unique(ids)) == len(ids), "Wrong corner")
    codes = np.zeros((tree.n, 4), float)
    codes[ids] = rows["shares"]
    return codes


def screen(index, path, tree, old, new, m, yaw):
    eye, frame = view.pose(path, m, yaw)
    width, height = view.SIZE
    tx = np.tan(np.deg2rad(47))
    if m == 8968:
        # The original cardedge1 exposure was one degree further down.
        c, s = np.cos(np.deg2rad(1)), np.sin(np.deg2rad(1))
        frame[1:] = np.array([[c, s], [-s, c]]) @ frame[1:]
        tx = np.tan(np.deg2rad(40.5))
        width, height = 1002, 564
    ty = tx * height / width
    j, i = np.indices((height, width))
    rays = np.c_[
        ((i.ravel() + 0.5) / width * 2 - 1) * tx,
        (1 - (j.ravel() + 0.5) / height * 2) * ty,
    ]
    x, y = eye[:2]
    faces, slots = [], []
    for slot, v, f in base.src.triangles(index, (x - 65, y - 65, x + 65, y + 65)):
        if slot in (0, 15, 21, 38):
            continue
        t = v["xyz"][f].astype(float)
        q = (t - eye) @ frame.T
        keep = (q[:, :, 2].max(1) >= view.cam.NEAR) & (q[:, :, 2].min(1) < 60)
        for col, limit in enumerate([tx, ty]):
            keep &= (q[:, :, col] < q[:, :, 2] * limit).any(1) & (
                q[:, :, col] > -q[:, :, 2] * limit
            ).any(1)
        faces.append(t[keep])
        slots.append(np.full(keep.sum(), slot))
    geo = np.vstack(faces)
    labels = np.concatenate(slots)
    shapes, ids = view.clip((geo - eye) @ frame.T, np.arange(len(geo)))
    eligible = labels[ids] == 12
    _, idx = view.cam.screen_hits(shapes[eligible], ids[eligible], rays)
    rays = rays[idx >= 0]
    depth, hit = view.cam.screen_hits(shapes, ids, rays)
    use = (hit >= 0) & (labels[hit] == 12) & (depth < 60)
    world = eye + np.c_[rays[use], np.ones(use.sum())] @ frame * depth[use, None]
    t = geo[hit[use]]
    weights = wall.bary(world[:, :2], t)
    dist, node = tree.query(t)
    _require((dist == 0).all() and (weights >= -1e-5).all(), "Projection drift")
    a, b = [
        np.einsum("ij,ijk->ik", weights, codes[node])[:, [0, 1, 3]]
        for codes in (old, new)
    ]
    before = a.max(1) >= 1
    after = b.max(1) >= 1
    return {
        "m": m,
        "yaw": yaw,
        "pixels": [width, height],
        "verge": int(use.sum()),
        "first": int(before.sum()),
        "second": int(after.sum()),
        "new": int((~before & after).sum()),
        "lost": int((before & ~after).sum()),
        "delta_16": int((abs(b - a).max(1) >= 16).sum()),
    }


def run():
    index = base.src.registered()[0]
    path = np.frombuffer(base.src.packet(index["drive"]), "<f8").reshape(-1, 6)
    d = base.data()
    tree = cKDTree(d["xyz"])
    old, new = [decode(folder, tree) for folder in (base.HOME, direct.HOME)]
    controls = [(8968, 32), (5700, -31), (8340, -31), (13065, -31), (600, -31)]
    # Stratify on the same 50 m survey bins as the earlier route study.
    # Select the largest newly eligible point count per side of each sector.
    edges = (0, 2200, 4500, 6800, 9050, 11300, 13600)
    added = (old[:, 2] == 0) & (new[:, 2] > 0)
    for a, b in itertools.pairwise(edges):
        for left in (True, False):
            k = added & (d["left"] == left)
            count, _ = np.histogram(d["timed"][k], bins=np.arange(a, b + 1, 50))
            controls.append((a + 50 * int(count.argmax()), -31 if left else 31))
    result = []
    for m, yaw in controls:
        row = screen(index, path, tree, old, new, m, yaw)
        print(row, flush=True)
        result.append(row)
    out = base.encode(
        {
            "original": sha(base.HOME / "index.json"),
            "second": sha(direct.HOME / "index.json"),
            "views": result,
        }
    )
    target = direct.HOME / "projection.json"
    if not target.exists():
        with target.open("xb") as dest:
            dest.write(out)
    _require(target.read_bytes() == out, "Changed projected coverage")


if __name__ == "__main__":
    run()
