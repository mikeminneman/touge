"""Direct FY2019 support for an isolated pair of roadside shrub previews."""

import argparse
import json
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from integrations import growth_field as field
from integrations import growth_limits as gl
from integrations import growth_limits_lawn_sites as lawn
from integrations import growth_limits_turf as tuft
from integrations import growth_sites as sites
from touge import art_boundary
from touge.acr import _require
from touge.project import sha

ROOT = gl.ROOT.parent / "tollbank"
V6 = tuft.HOME / "v6/ticket.json"
CONTROL = "09f52ed1de5ce3ee866055116af43566683769a23f48e3cfaa5639a29ee97703"
OPTION = V6.with_name("optional.jsonl")
STUDY = "b3a40a11eb254d409ca86746021e25e8bbcc8b9444ab53fef303b0daec80a72c"


def previous():
    ticket = tuft.checked(V6, CONTROL)
    layers = [(Path(row["file"]), row["sha256"]) for row in ticket["layers"]]
    _require(sha(OPTION) == STUDY, "Changed optional controls")
    layers.append((OPTION, STUDY))
    trees, brushes, grass = field.existing()
    # Read the two local crops, including anything within 4 m of either
    # planting window. Keep optional geometry in spacing only.
    boxes = np.array(
        [
            poly.bounds
            for k, poly, _ in lawn.polygons(field.control.path())
            if k in ("hakone", "south")
        ]
    )
    local = []
    for path, pin in layers:
        _require(sha(path) == pin, "Changed spacing control " + path.name)
        with path.open("rb") as stream:
            for line in stream:
                p = json.loads(line)
                x, y = p[2], -p[4]
                if any(
                    x0 - 4 < x < x1 + 4 and y0 - 4 < y < y1 + 4
                    for x0, y0, x1, y1 in boxes
                ):
                    local.append(
                        [
                            x,
                            y,
                            0.79
                            if p[1].startswith("touge_hedge_")
                            else 0.68
                            if p[14] == "tree"
                            else 0.42
                            if p[14] == "shrub"
                            else 0.19,
                        ]
                    )
        _require(sha(path) == pin, "Control changed during review")
    return np.vstack(
        [
            np.c_[trees[:, :2], np.full(len(trees), 0.65)],
            np.c_[brushes[:, :2], np.maximum(0.39, brushes[:, 3] * 0.5)],
            np.c_[grass[:, :2], np.maximum(0.27, 1.03 * grass[:, 7:9].max(1))],
            np.asarray(local),
        ]
    )


def avoid(xy, prior):
    distance = cKDTree(prior[:, :2]).query(xy)[0]
    near = cKDTree(prior[:, :2]).query_ball_point(xy, prior[:, 2].max())
    good = np.ones(len(xy), bool)
    for i, indices in enumerate(near):
        if indices:
            q = prior[indices]
            good[i] = (np.linalg.norm(q[:, :2] - xy[i], axis=1) > q[:, 2]).all()
    return good, distance


def meter(exact, group, points, classes):
    """Match third highest unclassified return above mean class-2 height."""
    n = len(exact)
    count = np.bincount(group[classes == 2], minlength=n)
    floor = np.bincount(
        group[classes == 2], weights=points[classes == 2, 2], minlength=n
    ) / np.maximum(1, count)
    ids = group[classes == 1]
    z = points[classes == 1, 2]
    above = np.bincount(ids[z - floor[ids] > 1.0], minlength=n)
    top = np.zeros(n)
    usable = (count >= 5) & (above >= 6)
    order = np.lexsort((z, ids))
    stop = np.cumsum(np.bincount(ids, minlength=n))
    top[usable] = z[order[stop[usable] - 3]] - floor[usable]
    return top, count, above


def strong(xy, terrain, points, classes):
    absolute = np.floor(
        np.vstack((xy, points[:, :2])) + field.control.ORIGIN[:2]
    ).astype(np.int64)
    cells, group = np.unique(absolute, axis=0, return_inverse=True)
    top, soil, raised = meter(cells, group[len(xy) :], points, classes)
    own = group[: len(xy)]
    # Require evidence from a stand across multiple adjacent one-metre cells.
    mask = top >= 1.05
    support = cKDTree(cells[mask]).query_ball_point(
        cells[own], 1.45, return_length=True
    )
    valid, record = lawn.measure(xy, terrain[:, 0], points, classes)
    valid &= (
        (support >= 4)
        & (top[own] >= 1.05)
        & (abs(record[:, 1]) < 0.16)
        & (record[:, 2] < 0.10)
    )
    # An independently local height estimate caps the fan to prevent an
    # uphill sloping ground plane or a single tall outlier creating a hedge.
    upper = points[classes == 1]
    d, i = cKDTree(upper[:, :2]).query(xy, k=64, distance_upper_bound=0.93)
    delta = upper[np.where(np.isfinite(d), i, 0)] - np.c_[xy, terrain[:, 0]][:, None]
    z = (
        delta[:, :, 2]
        - (delta[:, :, :2] * terrain[:, None, 1:3]).sum(2)
        - record[:, 1, None]
    )
    high = (z >= 0.85) & (z <= 9) & np.isfinite(d)
    q = (delta[:, :, 0] > 0).astype(int) + 2 * (delta[:, :, 1] > 0)
    sectors = sum(((q == j) & high).sum(1) >= 2 for j in range(4))
    n = high.sum(1)
    ok = valid & (n >= 12) & (sectors >= 3)
    upper = np.zeros(len(xy))
    if ok.any():
        sample = np.where(high[ok], z[ok], np.nan)
        low, high80 = np.nanpercentile(sample, [10, 80], axis=1)
        upper[ok] = np.where(high80 - low > 0.18, high80, 0)
    ceiling = np.minimum(top[own], upper)
    return ok & (ceiling >= 1.04), np.c_[
        ceiling,
        top[own],
        support,
        soil[own],
        raised[own],
        n,
        sectors,
        record[:, 1],
        record[:, 2],
    ]


def survey(folder):
    file = folder / "sites.npz"
    _require(not file.exists(), "Fresh site directory required")
    model = gl.load()
    path = field.control.path()
    names = tuft.checked(field.gf.ZONES, sites.brush_survey.MOE)
    timing = np.asarray(
        tuft.checked(field.control.WEB / "timing.json", sites.TIMING)["samples"]
    )
    priors = previous()
    print("Prior", len(priors), flush=True)
    output = []
    with tuft.growth_surface.open_surface(directory=folder / "ground") as query:
        for anchor, poly, _ in lawn.polygons(path):
            if anchor not in ("hakone", "south"):
                continue
            xy = lawn.lattice(poly, 0.208, 130055 if anchor == "hakone" else 130056)
            q = model.query(xy)
            dist = sh.distance(sh.points(xy), poly.boundary)
            # Leave service access and sightlines through the booths open.
            cap = np.minimum.reduce(
                [q.hard_m - 0.12, q.soft_m - 0.13, q.pavement_m - 1.4, dist - 0.03]
            )
            label = field.palette.habitat_groups(
                sites.brush_survey.labels(names, xy + field.control.ORIGIN[:2])
            )
            candidates = (cap > 0.47) & np.isin(label, ["bamboo", "wood"])
            ix = np.flatnonzero(candidates)
            keep, gap = avoid(xy[ix], priors)
            index = ix[keep]
            gap = gap[keep]
            t = query(xy[index], full=True)
            valid = (
                np.isfinite(t).all(1)
                & np.isin(t[:, 3], [1, 2])
                & (np.linalg.norm(t[:, 1:3], axis=1) < 1.0)
            )
            index = index[valid]
            gap = gap[valid]
            t = t[valid]
            p = xy[index]
            pts, classes, sheets = lawn.materials(poly)
            good, evidence = strong(p, t, pts, classes)
            marks = art_boundary.station(np.c_[p, t[:, 0]], path)
            timed = np.interp(marks.guide, *timing.T)
            print(
                anchor,
                sheets,
                "lattice",
                len(xy),
                "clear",
                len(ix),
                "free",
                len(p),
                "height verified",
                good.sum(),
                flush=True,
            )
            values = {
                "xy": p,
                "zone": np.full(len(p), anchor, dtype="U8"),
                "terrain": t,
                "cap": cap[index],
                "evidence": evidence,
                "habitat": label[index],
                "guide": marks.guide,
                "timed": timed,
                "left": marks.left > 0,
                "spacing": gap,
            }
            output.append({key: x[good] for key, x in values.items()})
    result = {k: np.concatenate([q[k] for q in output]) for k in output[0]}
    with file.open("xb") as out:
        np.savez_compressed(
            out, **result, windows=lawn.VERSION, control=CONTROL, optional=STUDY
        )
    print(sha(file), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", nargs="?", default="tollbank")
    name = parser.parse_args().name
    _require(
        name.isascii() and name.replace("-", "").isalnum(), "Invalid review folder"
    )
    survey(ROOT.parent / name)
