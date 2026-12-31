"""Cull by the entire admitted tree volume. Resolve summit grazing by convex clip."""

import itertools
import json

import numpy as np
import shapely as sh
from scipy.spatial import ConvexHull

from integrations import sector_a_views as civil
from integrations import sector_e as screen
from integrations import sky_canopy as art
from integrations.growth_sites import require


def broad(rows, origin):
    xyz, r, height = art.bounds(rows, origin)
    xy = xyz[:, :2]
    low, high = xyz[:, 2] - 0.0071 * height, xyz[:, 2] + height
    gap = civil.gap(civil.road()[0], sh.points(xy), r)
    flags = {"road": gap <= 0.055}
    path = art.kit.checked(screen.DRIVE, screen.bend.DRIVE)
    raised = screen.expanded_targets(np.frombuffer(path, "<f8").reshape(-1, 6))
    sky, water, _ = screen.oc.registered_rays()
    for name, lines, pad in (
        ("raised", raised, 0.055),
        ("toll", civil.screens()[1], 0.055),
        ("water", water, 0.2501),
    ):
        flags[name], _ = screen.sight.cylinders(
            lines, xy, low - pad, high + pad, r + pad
        )
        print(name, int(flags[name].sum()), flush=True)
    contacts = []
    for first in range(0, len(rows), 2400):
        take = slice(first, first + 2400)
        i, j, _, _ = screen.oc.peak.contacts(
            sky, xy[take], low[take], high[take], r[take]
        )
        contacts.append(np.column_stack([i + first, j]))
    ids = np.vstack(contacts)
    return flags, ids


def clip(lines, origin, r, h, seed, eq, pad=0.2501):
    """Conservative segment clip to a padded convex hull in unit model space."""
    sn, cs = np.sin(seed * 6.283185), np.cos(seed * 6.283185)
    inverse = np.array([[sn / r, -cs / r, 0], [cs / r, sn / r, 0], [0, 0, 1 / h]])
    faces = inverse @ eq[:, :3].T
    b = eq[:, 3] - pad * (np.linalg.norm(faces[:2], axis=0) + abs(faces[2]))
    span = lines[:, 1] - lines[:, 0]
    a = (lines[:, 0] - origin) @ faces + b
    v = span @ faces
    parallel = abs(v) < 1e-12
    hit = ~np.any(parallel & (a > 1.0e-7), axis=1)
    t = -a / np.where(parallel, 1.0, v)
    lo = np.max(np.where((v < 0) & ~parallel, t, -np.inf), axis=1)
    hi = np.min(np.where((v > 0) & ~parallel, t, np.inf), axis=1)
    return hit & (np.maximum(0.0, lo) <= np.minimum(1.0, hi) + 1.0e-10)


def refine(flags, pairs, meshes, rows, origin):
    sky, _, _ = screen.oc.registered_rays()
    xyz, r, h = art.bounds(rows, origin)
    shapes = art.shapes(rows)
    hulls = [
        [ConvexHull(art.arrays(m)[0][:, :3]).equations for m in family]
        for family in meshes
    ]
    touch = np.zeros((len(rows), 2), int)
    for i in np.unique(pairs[:, 0]):
        lines = sky[pairs[pairs[:, 0] == i, 1]]
        for side, planes in enumerate(hulls[shapes[i] - 17]):
            for start in range(0, len(lines), 512):
                touch[i, side] += int(
                    clip(
                        lines[start : start + 512],
                        xyz[i],
                        r[i],
                        h[i],
                        float(np.float32(rows["seed"][i] / 2**32)),
                        planes,
                    ).sum()
                )
    return {**flags, "summit": touch.sum(1) > 0}, touch


def manifest(packets, keep):
    """Packet row is the original unsorted 36-byte record index."""
    require(keep.ndim == 1 and keep.dtype == bool, "Expected one boolean per tree")
    require(
        len({p["file"] for _, p in packets}) == len(packets), "Duplicate tree packet"
    )
    offset = 0
    data = []
    for _, p in packets:
        n = p["n"]
        require(type(n) is int and n > 0, "Expected nonempty tree packet")
        data.append([p["file"], n, np.flatnonzero(keep[offset : offset + n]).tolist()])
        offset += n
    require(offset == len(keep), "Incomplete canopy ledger")
    return sorted(data)


def select():
    doc, packets, rows = art.registry()
    flags, pairs = broad(rows, doc["origin"])
    models = art.meshes()
    flags, touch = refine(flags, pairs, models, rows, doc["origin"])
    keep = np.any(list(flags.values()), axis=0)
    data = manifest(packets, keep)
    release = (json.dumps(data, separators=(",", ":")) + "\n").encode()
    require(
        art.kit.sha(release) == art.LEDGER,
        "New tree exceptions require a separate trial",
    )
    if not (art.HOME / "rows.json").exists():
        (art.HOME / "rows.json").write_bytes(release)
    art.kit.checked(art.HOME / "rows.json", art.LEDGER)
    report = {
        "sha256": art.kit.sha(release),
        "control": art.kit.V9_SHA,
        "family": art.BASE,
        "atlas": art.ATLAS,
        "input": len(rows),
        "kept": int(keep.sum()),
        "eligible": int((~keep).sum()),
        "flags": {k: int(v.sum()) for k, v in flags.items()},
        "eligible_per_shape": {
            str(i): int(((art.shapes(rows) == i) & ~keep).sum()) for i in art.SHAPES
        },
        "grazing": len(pairs),
        "grazing_trees": len(np.unique(pairs[:, 0])),
        "subject": {
            "index": 462,
            "admitted": bool(not keep[462]),
            "touching": [int(a) for a in touch[462]],
            "coarse": int(np.sum(pairs[:, 0] == 462)),
        },
    }
    (art.HOME / "holds.csv").write_text(
        "packet,row,reasons\n"
        + "".join(
            f"{p['file']},{i - offset},"
            + "+".join(k for k, v in flags.items() if v[i])
            + "\n"
            for offset, (_, p) in zip(
                np.r_[0, np.cumsum([p["n"] for _, p in packets][:-1])],
                packets,
                strict=True,
            )
            for i in range(offset, offset + p["n"])
            if keep[i]
        ),
        encoding="utf8",
    )
    require(
        np.array_equal(keep, art.readback((doc, packets, rows))),
        "Mixed dispatch changed",
    )
    report["drive"] = road_replay(rows, keep)
    (art.HOME / "screen.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf8"
    )
    print(report)
    return keep, report


def road_replay(rows, keep):
    """Reconstruct every original target. Test hulls in plan, independent of height."""
    from io import BytesIO

    from integrations import sky_bamboo_road as old

    axis = np.frombuffer(art.kit.checked(civil.AXIS, civil.AXIS_PIN), "<f4").reshape(
        -1, 10
    )
    lines = art.kit.checked(
        old.ROAD / "lines.csv", old.PINS["road-visibility/v9/lines.csv"]
    )
    m, dist, lane = np.loadtxt(
        BytesIO(lines), delimiter=",", skiprows=1, usecols=(0, 1, 2), dtype=int
    ).T
    require(
        len(m) == 279600 and (lane >= -2).all() and (lane <= 2).all(),
        "Wrong target list",
    )
    time = axis[m, 2] + dist.astype("f4")
    end = np.searchsorted(axis[:, 2], time)
    require(np.all((end > 0) & (end < len(axis))), "Road sample missing")
    before, after = axis[end - 1], axis[end]
    mix = (time - before[:, 2]) / (after[:, 2] - before[:, 2])
    cross = before * (1 - mix[:, None]) + after * mix[:, None]
    edge = np.where(lane[:, None] < 0, cross[:, 6:8], cross[:, 8:10])
    u = np.minimum(0.98, np.abs(lane) * 0.5).astype("f4")
    goal = cross[:, 3:5] * (1 - u[:, None]) + edge * u[:, None]
    offsets = np.r_[0, np.nonzero(np.diff(m))[0] + 1, len(m)]
    clouds = [
        np.vstack([axis[m[a], 3:5], goal[a:b]]) for a, b in itertools.pairwise(offsets)
    ]
    tree = sh.STRtree([sh.convex_hull(sh.multipoints(v)) for v in clouds])
    a = rows[~keep]
    clearance = civil.gap(
        tree, sh.points(a["xyz"][:, :2].astype(float)), a["radius"].astype(float)
    )
    require(clearance.min() > 0.05, "New crown reaches a drive segment")
    return {"segments": len(m), "hulls": len(clouds), "min_m": float(clearance.min())}


if __name__ == "__main__":
    art.HOME.mkdir(parents=True, exist_ok=True)
    select()
