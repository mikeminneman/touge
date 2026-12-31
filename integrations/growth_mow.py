"""A shorter, denser cut beside the road, including sloped shoulders.

Sampling follows both true road edges. All dimensions in local ENU metres.
Never lower a drain, change a pavement margin or relax a camera check.
"""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_field as field
from integrations import growth_limits as gl
from integrations import growth_sites as sites
from integrations.growth_surface import HOME, open_surface
from touge import art_boundary
from touge.project import sha

CACHE = HOME / "lip.npz"
PIN = "9d2af972fd3d62ba23d595457c313d3a1048f831d7d5ca1968bbb58bb56d6d20"


def scatter(bounds, seed=42271):
    """Stagger clumps on each edge by true length, without lining up the sides."""
    rng = np.random.default_rng(seed)
    lateral = bounds[:, 1] - bounds[:, 0]
    lateral /= np.linalg.norm(lateral, axis=1, keepdims=True)
    batches = []
    for sign, edge in zip((-1, 1), bounds.transpose(1, 0, 2), strict=True):
        s = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(edge, axis=0), axis=1))]
        # Stagger each longitudinal band independently. Both coordinates are
        # jittered. No rejection of one root can change the following sample.
        for k in range(4):
            q = np.arange(0.18, s[-1], 0.364)
            q += rng.uniform(-0.145, 0.145, len(q))
            q = q[q < s[-1]]
            rim = np.column_stack([np.interp(q, s, v) for v in edge.T])
            normal = np.column_stack([np.interp(q, s, v) for v in lateral.T])
            offset = 0.365 + 0.347 * k + rng.uniform(-0.15, 0.15, len(q))
            batches.append(rim + sign * offset[:, None] * normal)
    return np.round(np.vstack(batches), 5)


def survey(output=CACHE):
    grid, observed = sites.read_evidence()
    with np.load(field.gf.FOLDER / "mesh.npz") as mesh:
        bounds = mesh["vertices"].reshape(len(mesh["centerline"]), -1, 3)[
            :, [0, -1], :2
        ]
    xy = scatter(bounds)
    with open_surface(directory=HOME / "lip-sampler") as query:
        terrain = query(xy, full=True)
    ok = np.all(np.isfinite(terrain), axis=1)
    xy, terrain = xy[ok], terrain[ok]
    road = field.control.path()
    marks = art_boundary.station(np.column_stack((xy, terrain[:, 0])), road)
    registry = field.control.WEB / "timing.json"
    sites.require(
        sha(registry) == sites.TIMING and sha(field.gf.ZONES) == sites.brush_survey.MOE,
        "Habitat or route mismatch",
    )
    timing = np.array(json.loads(registry.read_bytes())["samples"])
    timed = np.interp(marks.guide, *timing.T)
    en = xy + field.control.ORIGIN[:2]
    residual, obs = sites.observations(
        en, terrain[:, 0] + field.control.ORIGIN[2], grid, observed
    )
    names = sites.brush_survey.labels(json.loads(field.gf.ZONES.read_bytes()), en)
    habitat = field.palette.habitat_groups(names)
    print("On ground", len(xy), flush=True)
    civil = gl.load().query(xy)
    np.savez_compressed(
        output,
        xy=xy,
        terrain=terrain,
        guide=marks.guide,
        timed=timed,
        left=marks.left > 0,
        habitat=habitat,
        obs=obs,
        residual=residual,
        version=gl.VERSION,
        hard_m=civil.hard_m,
        soft_m=civil.soft_m,
        pavement_m=civil.pavement_m,
    )
    print("Mow cache", sha(output), flush=True)


def short_sizes(grade, gap, pick):
    """Stay inside the 18 cm soft limit, even on an inclined shoulder.

    More slope consumes the vertical allowance on the uphill tips. Spend a
    smaller horizontal reach there. Recheck the true fitted tilt separately.
    """
    c = 1 / np.hypot(1.0, grade)
    s = c * grade
    width = np.minimum(
        0.244 + 0.13 * pick,
        np.minimum(
            0.074 / (1.358 * np.maximum(0.01, s)), (gap - 0.057 - 0.11 * s) / 1.358
        ),
    )
    height = np.clip((0.160 - 1.358 * width * s) / (1.05 * c), 0.081, 0.151)
    return width, height


def propose(data, ids, grade, *, narrow=False):
    xy = data["xy"][ids]
    edge = data["pavement_m"][ids]
    gap = data["hard_m"][ids]
    soft = data["soft_m"][ids]
    rng = field.palette
    # A fresh phase for the low mat, decoupled from taller clump placement.
    seeds = rng.select_many(*xy.T, edge, data["habitat"][ids], layer="mow", seed=7843)
    pick = np.mod(seeds.yaw_rad * 0.896, 1.0)
    small = (soft < 0.68) | (gap < 0.50) | narrow
    width, scale = short_sizes(grade[ids], gap, pick)
    bigger = np.minimum(0.46 + 0.24 * pick, np.minimum(gap, soft) / 1.6 - 0.13)
    w = np.where(small, width, bigger)
    sz = np.where(small, scale, 0.19 + 0.13 * pick)
    if narrow:
        w = np.minimum(w, 0.15)
        sz = np.minimum(sz, 0.102)
    rows = np.zeros(len(ids), dtype=field.fit.ROW)
    rows["type"] = field.fit.COVER
    rows["site"] = ids
    rows["width"] = w
    rows["scale"] = sz
    rows["visible"] = sz * 0.84739173
    rows["role"] = np.where(small, "mow", "skirt")
    return rows, seeds.yaw_rad


def clamp(data, rows, good):
    hit = np.flatnonzero(good)
    idx = rows["site"][hit]
    q = gl.Clearance(*(data[k][idx] for k in ("hard_m", "soft_m", "pavement_m")))
    good[hit] = field.qualified(q, data, rows[hit], idx)
    return good


def place(query, data, ids, grade):
    batches = []
    for start in range(0, len(ids), 50000):
        active = ids[start : start + 50_000]
        for narrow in (False, True):
            if not len(active):
                break
            rows, yaw = propose(data, active, grade, narrow=narrow)
            ok = rows["width"] > 0.083
            active = active[ok]
            rows = rows[ok]
            if not len(active):
                break
            good = field.fit.fit(
                query, data["xy"][active], data["terrain"][active], rows, yaw[ok]
            )
            clamp(data, rows, good)
            batches.append(rows[good])
            active = active[~good]
    return np.concatenate(batches)


def write(data, rows, state, path):
    positions = data["xy"][rows["site"]]
    with path.open("x", encoding="utf8", newline="\n") as out:
        for row, xy in zip(rows, positions, strict=True):
            record = field.fit.pack_row(row, xy, field.control.ORIGIN[2])
            record[0] = path.stem + "-" + record[0][7:]
            out.write(json.dumps(record, separators=(",", ":"), allow_nan=False) + "\n")
    np.savez_compressed(path.with_suffix(".npz"), rows=rows, state=state, xy=positions)
    receipt = {
        "count": len(rows),
        "file": sha(path),
        "input_sites": len(state),
        "pivot_depth": [
            float(x)
            for x in np.percentile(
                data["terrain"][rows["site"], 0] - rows["pivot"], [0, 100]
            )
        ],
        "heights": [
            float(x) for x in np.percentile(rows["high"] - rows["pivot"], [5, 50, 95])
        ],
        "reasons": dict(
            zip(
                field.REASONS,
                np.bincount(state, minlength=len(field.REASONS)).tolist(),
                strict=True,
            )
        ),
    }
    path.with_suffix(".json").write_text(
        json.dumps(receipt, indent=2) + "\n", encoding="utf8"
    )
    print(path.stem, receipt, flush=True)
    return positions


def refine(lip, previous, folder):
    from integrations import growth_mix

    if lip:
        sites.require(sha(CACHE) == PIN, "Mowing survey changed")
        with np.load(CACHE) as source:
            data = dict(source)
        sites.require(data["version"].item() == gl.VERSION, "Stale shoulder limits")
        state, grade, _, _ = field.eligible(data, data["hard_m"])
        # Hard holds at 19 cm include a few places where compact shoots fit.
        # Let the final oriented clearance govern only existing candidates.
        name = "lip"
    else:
        data = field.read_sites()
        with np.load(HOME / "limits.npz") as limit:
            sites.require(limit["version"].item() == gl.VERSION, "Stale ground limits")
            data.update({k: limit[k] for k in ("hard_m", "soft_m", "pavement_m")})
        grade = np.linalg.norm(data["terrain"][:, 1:3], axis=1)
        with np.load(HOME / "field.npz") as source:
            first = source["state"]
        state = first.copy()
        state[first == 0] = field.REASONS.index("existing")
        for reason in ("soft", "contact", "spacing", "summit", "lake"):
            state[first == field.REASONS.index(reason)] = 0
        name = "under"
    with np.load(previous / "chosen.npz") as chosen:
        earlier = field.read_sites()["xy"][chosen["grass"]]
    if not lip:
        earlier = np.vstack((earlier, np.load(folder / "lip.npz")["xy"]))
    # Grow into the spaces between plants. Keep rounded roots unique.
    idx = np.flatnonzero(state == 0)
    p = data["xy"][idx]
    distances = cKDTree(earlier).query(p)[0]
    separation = (
        0.215 if lip else np.clip(0.32 + 0.027 * data["pavement_m"][idx], 0.32, 0.66)
    )
    keep = distances > separation
    for item in json.loads((previous / "ticket.json").read_bytes())["layers"]:
        if item["name"] in ("near", "middle"):
            continue
        src = Path(item["file"])
        sites.require(sha(src) == item["sha256"], "Changed prior layer")
        tree = cKDTree(growth_mix.positions(src))
        keep &= tree.query(p)[0] > (0.34 if item["name"] == "groves" else 0.24)
    state[idx[~keep]] = field.REASONS.index("existing")
    active = idx[keep]
    print(name, "refit", len(active), flush=True)
    with open_surface(directory=folder / "sampler") as query:
        rows = place(query, data, active, grade)
    state[active] = field.REASONS.index("contact")
    ids = rows["site"]
    keep = field.spacing(data["xy"][ids], rows)
    state[ids[~keep]] = field.REASONS.index("spacing")
    state[ids[keep]] = 0
    print(name, "ready", keep.sum(), flush=True)
    rows = field.protect(data, rows[keep], state)
    return write(data, rows, state, folder / (name + ".jsonl"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--survey", action="store_true")
    parser.add_argument("--layer", choices=("lip", "under", "both"), default="both")
    parser.add_argument("--output", type=Path, default=HOME / "infill")
    args = parser.parse_args()
    if args.survey:
        survey()
    else:
        args.output.mkdir(parents=True, exist_ok=True)
        for lip in (True, False):
            if args.layer in ("both", "lip" if lip else "under"):
                refine(lip, HOME / "v2", args.output)
