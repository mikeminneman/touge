"""Optional upright thickets. Keep a real, narrow verge ahead of the high wall.

Tall placements require multiple elevated returns on the occupied metre, an
adjacent stand, a plausible habitat and a matching terrain fit. The chosen
species and the precise individual stem are artistic interpretations.
"""

import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from integrations import growth_field as field
from integrations import growth_hedges as hedges
from integrations import growth_hills_field as hills
from integrations import growth_limits as gl
from integrations.growth_sites import require
from integrations.growth_surface import HOME, open_surface
from scripts.art_hills import origin
from touge.project import sha

KIT_PIN = "359d8c406dddb69a7b7c36f9b01d8ce0f844181f25a3fd5e34b12c0f56171cf8"


def models():
    manifest = hedges.KIT / "hashes.json"
    require(sha(manifest) == KIT_PIN, "Unapproved hedge shapes")
    for name, pin in json.loads(manifest.read_bytes()).items():
        require(sha(hedges.KIT / name) == pin, "Altered clump or texture")
    return {
        key: np.unique(
            np.vstack(
                [
                    json.loads((hedges.KIT / key / f"grass-{i}.json").read_bytes())[
                        "pos"
                    ]
                    for i in range(3)
                ]
            ),
            axis=0,
        )
        * 0.01
        for key in hedges.PLANTS
    }


def observations(xy, folder):
    """Direct third-highest support in mm from 71 registered LP sheets."""
    digest = hashlib.sha256()
    sample = np.zeros(len(xy), dtype=np.uint16)
    coords = np.floor(xy + field.control.ORIGIN[:2]).astype(int)
    for file in sorted(Path(folder).glob("*.npy")):
        digest.update((file.stem + sha(file)).encode())
        x, y = (coords - origin(file.stem)).T
        hit = (x >= 0) & (x < 400) & (y >= 0) & (y < 300)
        if hit.any():
            sample[hit] = np.load(file, allow_pickle=False)[x[hit], y[hit]]
    require(digest.hexdigest() == hills.STRATA, "Wrong height register")
    return sample * 0.001


def groups(data, limit, observed):
    x, y = data["xy"].T
    habitat = data["habitat"]
    d = limit["pavement_m"]
    obs = data["obs"]
    terrain = data["terrain"]
    # Start a metre beyond the mown edge. Denser observed stands can run up
    # to the verge, solitary taller returns cannot create a new thicket.
    gap = np.minimum(limit["hard_m"] - 0.09, limit["soft_m"] - 0.11)
    band = (observed >= 1.02) & (obs[:, 2] >= 4) & (obs[:, 0] >= 5) & (gap > 0.56)
    band &= (d >= 1.4) & (d <= 23) & (terrain[:, 3] <= 2)
    band &= (np.abs(data["residual"]) < 0.26) & (
        np.linalg.norm(terrain[:, 1:3], axis=1) < 1.0
    )
    band &= np.isin(habitat, ["scrub", "bamboo", "wood", "mixed"])
    band &= field.brush.guard(
        data["guide"], data["timed"], np.zeros(len(d)), data["left"], []
    )
    # Root-level separation from the existing stage, including both pilots.
    trees, bushes, grass = field.existing()
    for p, minimum in ((trees, 0.65), (bushes, 0.39), (grass, 0.27)):
        idx = np.flatnonzero(band)
        band[idx] &= cKDTree(p[:, :2]).query(data["xy"][idx])[0] > minimum
    score = (
        0.53
        + 0.23 * np.sin(0.27 * x - 0.26 * y)
        + 0.16 * np.sin(0.52 * x + 0.20 * y)
        + 0.08 * np.cos(1.31 * x - 0.44 * y)
    )
    # Break up the mass toward the back of the bank. No uniformly spaced row.
    band &= (d < 6) | (score > 0.43) & (d < 11) | (score > 0.65)
    idx = np.flatnonzero(band)
    points = data["xy"][idx]
    full = points + field.control.ORIGIN[:2]
    variation = hills.noise(full, 344)
    # Third-highest support is a ceiling. Choose some shorter lobes near the lip.
    height = np.minimum(2.48, observed[idx]) * (0.84 + 0.135 * variation)
    height = np.minimum(height, 1.15 + 0.55 * (d[idx] - 1.4))
    width = np.minimum(
        np.clip(0.55 + 0.24 * height + 0.16 * score[idx], 0.69, 1.29), gap[idx] - 0.08
    )
    yaw = hills.noise(full * 13, 97) * (np.pi * 2)
    bamboo = (habitat[idx] == "bamboo") | (
        (habitat[idx] == "scrub") & (score[idx] > 0.65) & (variation > 0.24)
    )
    return idx, np.where(bamboo, "Bamboo", "Coppice"), width, height, yaw


def settle(query, xy, floor, gradient, points, width, height, yaw):
    """Keep stems upright, leaning at most 10° with a bank. Test every foot."""
    incline = (
        gradient
        * np.minimum(1, 0.17 / np.maximum(0.001, np.linalg.norm(gradient, axis=1)))[
            :, None
        ]
    )
    rot = field.gf.tangent(incline, yaw)
    scale = height / points[:, 2].max()
    matrices = rot * np.c_[width, width, scale][:, None, :]
    feet = points[points[:, 2] < 0]
    shallow, deep = field.fit.contact(query, xy, floor, matrices, feet)
    sink = np.maximum(0.002, 0.012 - shallow)
    pivot = floor - sink
    ok = (
        (sink < 0.069)
        & (deep + sink < 0.35)
        & (shallow + sink > 0.006)
        & (scale > 0.43)
    )
    top = np.zeros(len(xy))
    low = top.copy()
    radius = top.copy()
    for a in range(0, len(xy), 1024):
        s = slice(a, a + 1024)
        transformed = points @ matrices[s].transpose(0, 2, 1)
        top[s] = transformed[:, :, 2].max(1) + 0.015
        low[s] = transformed[:, :, 2].min(1) - 0.015
        radius[s] = np.linalg.norm(transformed[:, :, :2], axis=2).max(1) + 0.015
    return (
        ok,
        pivot,
        Rotation.from_matrix(rot).as_quat(),
        scale,
        radius,
        low,
        top,
        shallow + sink,
        deep + sink,
    )


def select(xy, radii, priority, spacing=0.63):
    """Irregular interlocking lobes, separated enough not to merge all crowns."""
    if not len(xy):
        return np.empty(0, dtype=bool)
    tree = cKDTree(xy)
    keep = np.zeros(len(xy), bool)
    busy = keep.copy()
    maximum = radii.max()
    for i in np.argsort(-priority, kind="stable"):
        if busy[i]:
            continue
        keep[i] = True
        j = np.asarray(tree.query_ball_point(xy[i], spacing * (maximum + radii[i])))
        dist = np.linalg.norm(xy[j] - xy[i], axis=1)
        busy[j[dist < spacing * (radii[i] + radii[j])]] = True
    return keep


def fit_banks(data, limit, candidates, names, w, h, yaw, directory):
    """Fit both the protected and alternative banks with identical geometry tests."""
    points = models()
    rows = np.zeros(len(candidates), dtype=field.fit.ROW)
    rows["site"] = candidates
    rows["width"] = w
    rows["role"] = names
    accepted = np.zeros(len(candidates), bool)
    with open_surface(directory=directory) as query:
        for name, cloud in points.items():
            selected = np.flatnonzero(names == name)
            for start in range(0, len(selected), 5000):
                group = selected[start : start + 5000]
                ids = candidates[group]
                xy = data["xy"][ids]
                t = data["terrain"][ids]
                result = settle(
                    query, xy, t[:, 0], t[:, 1:3], cloud, w[group], h[group], yaw[group]
                )
                ok, pivot, q, scale, radius, low, top, shallow, deep = result
                for key, value in zip(
                    (
                        "pivot",
                        "quat",
                        "scale",
                        "radius",
                        "low",
                        "high",
                        "embed_min",
                        "embed_max",
                    ),
                    (pivot, q, scale, radius, pivot + low, pivot + top, shallow, deep),
                    strict=True,
                ):
                    rows[key][group] = value
                chosen = ids[ok]
                clearance = gl.Clearance(
                    *(limit[k][chosen] for k in ("hard_m", "soft_m", "pavement_m"))
                )
                passed = field.qualified(clearance, data, rows[group[ok]], chosen)
                accepted[group[ok]] = passed
    return rows[accepted], accepted


def run(home=HOME):
    data = field.read_sites()
    with np.load(home / "limits.npz") as cache:
        require(
            cache["version"].item() == gl.VERSION
            and cache["sites"].item() == field.SITE_PIN,
            "Stale civil limits",
        )
        limit = {k: cache[k] for k in ("hard_m", "soft_m", "pavement_m")}
    measured = observations(data["xy"], hills.g.ROOT / "strata")
    candidates, names, w, h, yaw = groups(data, limit, measured)
    print("Measured bank candidates", len(candidates), Counter(names), flush=True)
    ready, accepted = fit_banks(
        data, limit, candidates, names, w, h, yaw, home / "hedge-sampler"
    )
    sites = ready["site"]
    priority = h[accepted] + 0.25 * np.sin(yaw[accepted])
    keep = select(data["xy"][sites], ready["radius"], priority)
    print("Fitted", len(ready), "Spaced", int(keep.sum()), flush=True)
    state = np.zeros(len(measured), np.uint8)
    rows = field.protect(data, ready[keep], state)
    output = home / "banks.jsonl"
    with output.open("w", encoding="utf8", newline="\n") as out:
        for r in rows:
            site = r["site"]
            row = field.fit.pack_row(r, data["xy"][site], field.control.ORIGIN[2])
            row[0] = "bank-" + row[0][7:]
            row[1] = "touge_hedge_" + str(r["role"]).lower()
            row[14:16] = ["shrub", "thicket"]
            out.write(json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n")
    np.savez_compressed(
        home / "banks.npz", rows=rows, observed=measured[rows["site"]], state=state
    )
    summary = {
        "kit": KIT_PIN,
        "sha256": sha(output),
        "rows": len(rows),
        "strata": hills.STRATA,
        "templates": dict(Counter(rows["role"].tolist())),
        "eligible": len(candidates),
        "fitted": len(ready),
        "spacing": int(keep.sum()),
        "height_m": np.percentile(rows["high"] - rows["pivot"], [10, 50, 90]).tolist(),
        "embed_m": [float(rows["embed_min"].min()), float(rows["embed_max"].max())],
    }
    print(summary, flush=True)
    (home / "banks.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    run()
