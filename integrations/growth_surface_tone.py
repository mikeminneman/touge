"""Preview-only continuity of ground colour under the registered foliage.

World-anchored half-metre texels in local EN. RGB represent confidence,
warm/dry fraction and shelter, not an aerial photo or rendered colours.
Each tile evaluates with a halo wider than both smoothing kernels.
"""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import uniform_filter
from scipy.spatial import cKDTree

from integrations import growth_blend as blend
from integrations import growth_field as field
from integrations import growth_limits as gl
from integrations import growth_mix as mix
from integrations.growth_sites import require
from integrations.growth_surface import HOME
from scripts import growth_view as gv
from touge.project import sha

TICKET = "09f52ed1de5ce3ee866055116af43566683769a23f48e3cfaa5639a29ee97703"
REVISION = "4d27ae9a5d77be16b482e88c717b2b88eb320d690d6305eba2df12ab4bbef95a"
CELLS = 128
N = 256
HALO = 24
FIELDS = HOME / "tone"
CLEARANCES = "6a2d284177f9322f9cc962c93785a33ece07f2a60e102d1b9a48daee55acc7e9"


def anchors(ticket):
    data = field.read_sites()
    cache = HOME / "limits.npz"
    require(sha(cache) == CLEARANCES, "Wrong mask register")
    with np.load(cache) as f:
        require(f["version"].item() == gl.VERSION, "Wrong civil mask")
        hard = f["hard_m"]
        d = f["pavement_m"]
    xy = data["xy"]
    h = data["habitat"]
    ok = (
        (hard > 0.28)
        & (np.abs(data["residual"]) < 0.265)
        & (data["terrain"][:, 3] <= 2)
    )
    ok &= (data["obs"][:, 0] >= 4) & (
        np.linalg.norm(data["terrain"][:, 1:3], axis=1) < 1.25
    )
    ok &= np.isin(h, ["wood", "mixed", "scrub", "bamboo", "grass"])
    ok &= field.brush.guard(
        data["guide"], data["timed"], np.zeros(len(d)), data["left"], []
    )
    density = np.clip(data["obs"][:, 1:].max(1) / 6.0, 0, 1)
    woody = np.isin(h, ["wood", "bamboo", "scrub"])
    occlusion = np.clip(data["obs"][:, 3] / 8.0, 0, 1)
    weight = 0.22 + 0.28 * density
    cut = d < 2.25
    dry = np.where(cut, 0.53, np.where(woody, 0.19, 0.365)) - 0.09 * occlusion
    shelter = np.where(cut, 0.08, 0.13 + 0.20 * woody + 0.47 * occlusion)

    def cast(p, w, a, b):
        return np.column_stack([p, w, w * a, w * b]).astype("f8")

    points = [cast(xy[ok], weight[ok], dry[ok], shelter[ok])]
    # Grade established low plants along with the new cohort. A single tree
    # is weak ground-cover evidence, even if its crown is very wide.
    trees, bushes, pilots = field.existing()
    for p, w, a, b in (
        (trees, 0.8, 0.22, 0.9),
        (bushes, 0.6, 0.30, 0.35),
        (pilots, 0.83, 0.29, 0.19),
    ):
        points.append(cast(p[:, :2], np.full(len(p), w), a, b))
    del data
    for layer in ticket["layers"]:
        if layer["name"] in ("compact", "far", "south") or layer["name"].startswith(
            "hills"
        ):
            continue
        weighted = []
        for r in mix.records(Path(layer["file"])):
            key = r[1]
            if r[14] == "tree":
                profile = (0.83, 0.21, 0.91)
            elif key == "touge_mat_straw":
                profile = (2.40, 0.98, 0.10)
            elif key == "touge_mat_leaf" or r[14] == "shrub":
                profile = (1.14, 0.105, 0.65)
            elif layer["name"] in ("mown", "verge", "lawn", "lawn-nagao", "turf"):
                profile = (0.84, 0.46, 0.135)
            elif key.endswith(("_high", "_silver", "_crest")):
                profile = (1.0, 0.47, 0.20)
            else:
                profile = (0.84, 0.24, 0.26)
            weighted.append((r[2], -r[4], *profile))
        p = np.array(weighted)
        points.append(cast(p[:, :2], *p[:, 2:].T))
    pts = np.concatenate(points)
    return pts


def smooth(v, k):
    """Three finite box filters, total support is 3*(k-1)/2 pixels."""
    for _ in range(3):
        v = uniform_filter(v, size=(k, k, 1), mode="constant")
    return v


def tone(p, origin, n=N, halo=HALO):
    """Continuous kernels under adjacent 128 m tiles. Never wrap world edges."""
    require(halo >= 21, "Field blur needs a full neighbour halo")
    raw = np.zeros((n + 2 * halo, n + 2 * halo, 3), dtype="f8")
    cells = np.floor((p[:, :2] - origin) * 2.0).astype(int) + halo
    take = (cells >= 0).all(1) & (cells < len(raw)).all(1)
    i, j = cells[take].T
    np.add.at(raw, (j, i), p[take, 2:])
    broad = smooth(raw, 15)
    tight = smooth(raw, 5)
    height = 0.52 * broad + 0.48 * tight
    fill = 1.0 - np.exp(-4.3 * height[:, :, 0])
    dry, shade = (height[:, :, i] / np.maximum(height[:, :, 0], 1.0e-6) for i in (1, 2))
    field = np.stack((fill, dry, shade), axis=2)
    return np.rint(255 * np.clip(field[halo : halo + n, halo : halo + n], 0, 1)).astype(
        "u1"
    )


def protect(rgb, origin, civil):
    # The four bilinear texel centres can be as far as sqrt(.5) m from the
    # visible point. Reserve all of that support around hard exclusions.
    j, i = np.nonzero(rgb[:, :, 0] > 8)
    xy = origin + (np.c_[i, j] + 0.5) * 0.5
    ok = civil.allowed(xy, 0.71, 0.1)
    rgb[j[~ok], i[~ok], 0] = 0
    rgb[rgb[:, :, 0] <= 8] = 0
    return rgb


def generate(path=FIELDS, publish=True, revision="v6", *, manifests=gv.SITE):
    pin = {"v6": TICKET, "v7": REVISION}[revision]
    require(path.resolve().is_relative_to(HOME.resolve()), "Use a private study path")
    ticket = blend.registered(HOME / revision / "ticket.json", pin)
    path.mkdir(exist_ok=False, parents=True)
    pts = anchors(ticket)
    index = cKDTree(pts[:, :2])
    tiles = np.unique(np.floor(pts[:, :2] / CELLS).astype(int), axis=0)
    # Include empty border tiles that can receive filtered influence.
    offsets = np.indices((3, 3)).reshape(2, 9).T - 1
    tiles = np.unique((tiles[:, None, :] + offsets).reshape(-1, 2), axis=0)
    civil = gl.load()
    print("Colour anchors", len(pts), "possible tiles", len(tiles), flush=True)
    doc = {
        "frame": field.control.FRAME,
        "mesh": gv.MESH,
        "ticket": pin,
        "n": N,
        "cell": CELLS,
        "cells": [],
    }
    painted = 0
    for cell in tiles:
        origin = cell * CELLS
        ix = index.query_ball_point(origin + CELLS / 2, CELLS / 2 + HALO / 2, p=np.inf)
        if not len(ix):
            continue
        rgb = protect(tone(pts[np.sort(ix)], origin), origin, civil)
        if not rgb.any():
            continue
        painted += np.count_nonzero(rgb[:, :, 0])
        item = gv.publish(
            rgb.tobytes(), compress=True, root=gv.SITE if publish else path
        )
        doc["cells"].append({"xy": cell.tolist(), **item})
        if len(doc["cells"]) % 40 == 0:
            print("Finished", len(doc["cells"]), "tiles", painted, "texels", flush=True)
    require(painted > 0, "Empty planting field")
    blob = gv.encode(doc)
    record = path / "surface.json"
    record.write_bytes(blob)
    if publish:
        current = json.loads((manifests / "index.json").read_bytes())
        require(
            all(current[k] == doc[k] for k in ("frame", "mesh", "ticket")),
            "Stale viewer",
        )
        temp = path / "manifest.tmp"
        temp.write_bytes(blob)
        temp.replace(manifests / "surface.json")
    print(
        "Tiles",
        len(doc["cells"]),
        "bytes",
        sum(c["bytes"] for c in doc["cells"]),
        "texels",
        painted,
        "manifest",
        sha(record),
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, default=FIELDS)
    parser.add_argument("--private", action="store_true")
    parser.add_argument("--revision", choices=["v6", "v7"], default="v6")
    args = parser.parse_args()
    generate(args.path, not args.private, args.revision)
