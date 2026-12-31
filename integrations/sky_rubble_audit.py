"""Whole-face contact replay and finite camera checks for the southern bank."""

import numpy as np
import shapely as sh

from integrations import sky_civil_edge_clip as clip
from integrations import sky_civil_edge_source as src
from integrations import sky_civil_edge_stone_fit as fit
from integrations import sky_civil_edge_stone_view as view
from integrations import sky_civil_edge_wall as wall
from integrations import sky_rubble_packet as packet
from touge.acr import _require

VIEWS = (
    (13130, -31),
    (13142, -31),
    (13147, -31),
    (13150, -31),
    (13155, -31),
    (13165, -149),
    (13170, -149),
)


def projection(old, new, areas):
    """Extrema occur at vertices of the three-way intersections."""
    a, b = sh.polygons(old[:, :, :2]), sh.polygons(new[:, :, :2])
    i, j = sh.STRtree(b).query(areas, predicate="intersects")
    if not len(i):
        return 0.0, 0.0
    pieces = sh.intersection(areas[i], b[j])
    u, k = sh.STRtree(a).query(pieces, predicate="intersects")
    xy, n = sh.get_coordinates(sh.intersection(pieces[u], a[k]), return_index=True)

    def z(tri):
        return (wall.bary(xy, tri) * tri[:, :, 2]).sum(1)

    delta = z(new[j[u[n]]]) - z(old[k[n]])
    _require(len(delta) > 0 and np.isfinite(delta).all(), "Missing contact overlay")
    return float(delta.min()), float(delta.max())


def contacts(old, new, roots, groups):
    disk = sh.buffer(
        sh.points(roots[:, :2]),
        (roots[:, 2] + 0.035) / np.cos(np.pi / 128),
        quad_segs=32,
    )
    _require(len(roots) > 0, "Missing contacts")
    result = {"envelopes_m": projection(old, new, disk)}
    _require(
        max(map(abs, result["envelopes_m"])) < 0.00025, "Plant footprint displacement"
    )
    root = np.repeat(roots[:, None, :] * [1, 1, 0], 2, axis=1)
    a, b = [clip.Surface(q).profile(root) for q in (old, new)]
    _require(
        np.array_equal(a.ok, b.ok)
        and np.array_equal(a.lo, b.lo)
        and np.array_equal(a.hi, b.hi),
        "Root elevation changed",
    )
    result["root_centres"] = int(a.ok.sum())
    result["local_envelopes"] = len(roots)
    for key in ("edge", "deck", "paint", "road", "delineator"):
        if key not in groups:
            continue
        lo, hi = projection(old, new, groups[key].geometries)
        _require(
            (key == "edge" and lo >= -0.00010 and hi < 0.000001) or lo == hi == 0.0,
            "Pavement interaction",
        )
        result[key + "_m"] = [lo, hi]
    return result


def metrics(tri, track, samples):
    surface = clip.Surface(tri)
    fit_data = fit.contact(track, surface)
    front = fit.physical(track)[0].astype("f4").astype(float)
    line = surface.profile(np.stack([front[:-1], front[1:]], axis=1))
    pts = surface.profile(np.repeat(samples[:, None], 2, axis=1))
    _require(
        line.ok.all()
        and pts.ok.all()
        and fit_data["top_m"] > 0.035
        and fit_data["seat_m"] > 0.125,
        "Missing toe or support",
    )
    return dict(
        **fit_data,
        median_low_exposure_m=float(np.median(line.lo)),
        variation_m=float(np.median(line.hi - line.lo)),
        held_out=len(samples),
        median_error_m=float(np.median(abs(pts.lo))),
        p90_error_m=float(np.quantile(abs(pts.lo), 0.9)),
    )


def project(tri, slots, eye, frame, tx, ty):
    t = (tri - eye) @ frame.T
    ok = (t[:, :, 2].max(1) >= view.cam.NEAR) & (t[:, :, 2].min(1) < 60)
    for j, s in enumerate([tx, ty]):
        ok &= (t[:, :, j] < t[:, :, 2] * s).any(1) & (t[:, :, j] > -t[:, :, 2] * s).any(
            1
        )
    return view.clip(t[ok], slots[ok])


def cameras(index, reference, trial, affected):
    path = np.frombuffer(src.v9.packet(index["drive"]), dtype="<f8").reshape(-1, 6)
    size = view.SIZE
    width, height = size
    j, i = np.indices((height, width))
    tx = np.tan(np.deg2rad(47))
    ty = tx * height / width
    rays = np.c_[
        ((i.ravel() + 0.5) / width * 2 - 1) * tx,
        (1 - (j.ravel() + 0.5) / height * 2) * ty,
    ]
    changes = []
    for args in (reference, trial):
        change = [
            (s, v["xyz"][f]) for s, v, f in packet.parts(*args) if s in (1, 12, 30)
        ]
        changes.append(
            (
                np.vstack([t for s, t in change]),
                np.concatenate([np.full(len(t), s) for s, t in change]),
            )
        )
    observations = []
    for timed, yaw in VIEWS:
        eye, frame = view.pose(path, timed, yaw)
        args = (eye, frame, tx, ty)
        x, y = eye[:2]
        masks = project(affected, np.ones(len(affected), int), *args)
        _, hit = view.cam.screen_hits(*masks, rays)
        probe = rays[hit == 1]
        common = []
        labels = []
        for s, v, f in src.v9.triangles(index, (x - 65, y - 65, x + 65, y + 65)):
            if s in (0, 15, 21, 38):
                continue
            q = v["xyz"][f]
            if s in (1, 12, 31, 34):
                q = q[~(np.floor(q[:, :, :2].mean(1) / 128) == [25, -66]).all(1)]
            common.append(q)
            labels.append(np.full(len(q), s))
        fixed, slots = project(np.vstack(common), np.concatenate(labels), *args)
        hits = []
        for parts in changes:
            q, s = project(*parts, *args)
            _, first = view.cam.screen_hits(
                np.vstack([fixed, q]), np.r_[slots, s], probe
            )
            hits.append(first)
        a, b = hits
        _require(
            not (np.isin(a, [2, 3, 6, 9, 10, 11]) & (a != b)).any(),
            "Lost pavement or marker",
        )
        _require(not ((a != -1) & (b == -1)).any(), "Terrain hole")
        observations.append(
            {
                "timed_m": timed,
                "yaw": yaw,
                "rays": len(probe),
                "old_stone": int(sum(a == 30)),
                "new_stone": int(sum(b == 30)),
                "road_or_marker_loss": 0,
            }
        )
    return observations
