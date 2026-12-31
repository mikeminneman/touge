"""Preview-only Stage IR grass at the eight reviewed lawn openings."""

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from integrations import growth_audit_plants as audit
from integrations import growth_field as field
from integrations import growth_limits as base
from integrations import growth_limits_selective as turf
from integrations import growth_limits_selective_check as review
from integrations import growth_mix, growth_surface
from touge.acr import _require
from touge.project import sha

HOME = growth_surface.HOME
V3 = HOME / "v3/ticket.json"
V3_PIN = "f04e30b06f731acd9ec544a73973981807a4aaf5be4a436b2ba80b411c72acbe"
KIT = HOME / "mat-kit"
KIT_PIN = "37e2c02d470f96f7f181ab8e300f4542c3d9653eb76a8d21d953af79f8a97e37"
RAYS = HOME.parent / "growth-audit/source/sight.bin"
RAYS_PIN = "b420201b1f26008ec990d296f03a3d6c2f17cad0063a2c6404f36938b43a4c05"
MODEL = "touge_mat_skirt"
ORIGIN_Z = field.control.ORIGIN[2]
PAD = 0.015
BATCHES = (69960, 30116, 29, 504)


def checked(path, pin):
    _require(sha(path) == pin, "Changed turf input " + str(path))
    return json.loads(path.read_bytes())


def geometry():
    table = checked(KIT / "hashes.json", KIT_PIN)
    meshes = []
    for i in range(3):
        name = f"Skirt/grass-{i}.json"
        p = np.array(checked(KIT / name, table[name])["pos"]) * 0.01
        _require(p.shape == ((72, 42, 20)[i], 3), "Changed grass LOD")
        meshes.append(p)
    vertices = np.vstack(meshes)
    # Every blade begins with a pair of embedded card corners. Also check
    # quarter samples along the basal edge for uneven support.
    feet = np.unique(vertices[vertices[:, 2] < 0], axis=0)
    _require(
        len(feet) == 26 and np.allclose(feet[:, 2], -0.058), "Missing stem endpoints"
    )
    links = meshes[0][meshes[0][:, 2] < 0].reshape(-1, 2, 3)
    c = np.linspace(0, 1, 5)
    roots = links[:, 0, None, :] + c[None, :, None] * (
        links[:, 1, None, :] - links[:, 0, None, :]
    )
    return vertices, np.unique(roots.reshape(-1, 3), axis=0)


def sites():
    model, changed, window = turf.profile()
    a = review.read(review.CONTROL, base.VERSION)
    b = review.read(turf.ROOT / "limits.npz", turf.VERSION)
    review.compare(a, b)
    _require(sha(turf.SITES) == turf.SITE_PIN, "Wrong sites")
    with np.load(turf.SITES) as s:
        xy = s["xy"]
        idx = np.flatnonzero(
            (b.hard_m > a.hard_m + 1e-9) & (b.hard_m > 0.025) & (a.hard_m < 0.95)
        )
        pts = sh.points(xy[idx])
        names = np.full(len(idx), "", dtype="<U20")
        for label, poly in window.items():
            names[sh.covers(poly, pts)] = label
        use = names != ""
        i = idx[use]
        data = {
            k: s[k][i]
            for k in (
                "xy",
                "terrain",
                "guide",
                "timed",
                "left",
                "obs",
                "residual",
                "habitat",
            )
        }
    data.update(zone=names[use], source=i, hard=b.hard_m[i], former=a.hard_m[i])
    _require(
        np.allclose(
            sh.distance(changed, sh.points(xy[i])), a.hard_m[i], rtol=0, atol=1e-9
        ),
        "Changed hold does not explain original clearance",
    )
    return model, data


def verified(data):
    obs = data["obs"]
    known = (abs(data["residual"]) <= 0.32) & (obs[:, 0] >= 4)
    special = np.isin(data["habitat"], ["managed", "unknown"])
    strong = obs[:, 1:3].max(1) >= 3
    t = data["terrain"]
    return (
        known
        & (~special | strong)
        & np.isin(t[:, 3], [1, 2])
        & (np.linalg.norm(t[:, 1:3], axis=1) < np.tan(np.deg2rad(55)))
    )


def screen(data):
    xy = data["xy"]
    eligible = verified(data)
    state = np.zeros(len(xy), np.uint8)
    field.screen_existing(data, state, *field.existing())
    gap = np.full(len(xy), np.inf)
    ticket = checked(V3, V3_PIN)
    for layer in ticket["layers"]:
        path = Path(layer["file"])
        _require(sha(path) == layer["sha256"], "Changed v3 layer")
        dist = cKDTree(growth_mix.positions(path)).query(xy)[0]
        gap = np.minimum(gap, dist)
        eligible &= dist > (0.34 if layer["name"] == "groves" else 0.24)
    data["prior"] = gap
    return np.flatnonzero(eligible & (state == 0))


def contacts(query, xy, floor, basis, roots):
    # Row-vector ESU model coordinates to ENU, including the fitted scale.
    p = roots @ basis
    samples = xy[:, None] + p[:, :, :2]
    z = query(samples.reshape(-1, 2)).reshape(len(xy), -1)
    return z - floor[:, None] - p[:, :, 2]


def size(vertices, rot, w, target):
    # Find the largest permissible vertical scale for every inclined fan.
    z = rot[:, 2]
    offset = (z[:, :2] @ vertices[:, :2].T) * w[:, None]
    upper = vertices[:, 2] > 0
    safe = (target[:, None] - offset[:, upper]) / (z[:, 2:3] * vertices[upper, 2])
    return np.round(np.clip(safe.min(axis=1), 0.30, 0.86), 8)


def fit(query, data, ids, vertices, roots):
    xy = data["xy"][ids]
    terrain = data["terrain"][ids]
    floor = terrain[:, 0]
    actual = query(xy, full=True)
    _require(np.allclose(actual, terrain, atol=1e-6, rtol=0), "Changed turf surface")
    state = np.zeros(len(ids), bool)
    rows = np.zeros(len(ids), dtype=field.fit.ROW)
    rows["site"] = ids
    rows["role"] = "mow"
    seed = data["source"][ids].astype(np.int64)
    yaw = np.mod(seed * 0.618033988749895, 1.0) * 2 * np.pi
    pick = np.mod(seed * 0.414213562373095, 1.0)
    gap = data["hard"][ids]
    target = 0.138 + 0.025 * pick
    ring = np.array([[1, 0], [0, 1], [-1, 0], [0, -1]])
    # Vary yaw and progressively shrink the radial reach beside an obstacle.
    for phase, shrink in enumerate([1.0, 0.88, 0.73, 0.58, 0.44, 0.32, 0.22]):
        width = np.round(
            np.minimum(
                (0.74 + 0.48 * pick) * shrink,
                (gap - 0.041) / 0.675 * (1 - 0.072 * phase),
            ),
            8,
        )
        i = np.flatnonzero(~state & (width >= 0.14))
        if not len(i):
            break
        p = xy[i]
        w = width[i]
        reach = 0.40 * w
        sample = p[:, None] + ring * reach[:, None, None]
        heights = query(sample.reshape(-1, 2)).reshape(-1, 4)
        grad = np.nan_to_num(heights - floor[i, None]) @ ring / (2 * reach[:, None])
        ok = np.isfinite(heights).all(1) & (
            np.linalg.norm(grad, axis=1) < np.tan(np.deg2rad(55))
        )
        angle = yaw[i] + phase * 1.923
        q = np.round(Rotation.from_matrix(field.gf.tangent(grad, angle)).as_quat(), 8)
        rot = Rotation.from_quat(q).as_matrix()
        z = size(vertices, rot, w, target[i])
        basis = (rot * np.c_[w, w, z][:, None, :]).transpose(0, 2, 1) * [1, -1, 1]
        geometry = vertices @ basis
        radius = np.linalg.norm(geometry[:, :, :2], axis=2).max(1) + PAD + 1e-6
        upper = geometry[:, :, 2].max(1) + PAD + 1e-6
        ok &= (radius + 0.025 < gap[i]) & (upper <= base.FLAT_M)
        ok &= data["former"][ids[i]] <= radius + 0.025 - 2e-6
        ok &= field.brush.guard(
            data["guide"][ids[i]],
            data["timed"][ids[i]],
            radius,
            data["left"][ids[i]],
            [],
        )
        depth = contacts(query, p, floor[i], basis, roots)
        sink = np.maximum(0.002, 0.011 - depth.min(1))
        pivot = np.round(floor[i] + ORIGIN_Z - sink, 8) - ORIGIN_Z
        depth += floor[i, None] - pivot[:, None]
        ok &= (
            (sink <= 0.04)
            & (depth.min(1) >= 0.006)
            & (depth.max(1) <= 0.10)
            & (upper - sink > 0.065)
        )
        bottom = pivot + geometry[:, :, 2].min(1) - PAD - 1e-6
        entries = {
            "quat": q,
            "width": w,
            "scale": z,
            "pivot": pivot,
            "radius": radius,
            "high": pivot + upper,
            "low": bottom,
            "embed_min": depth.min(1),
            "embed_max": depth.max(1),
            "visible": upper - sink,
        }
        for name, value in entries.items():
            rows[name][i[ok]] = value[ok]
        state[i[ok]] = True
    return rows[state]


def sight(rays, bounds):
    """Finite ray segments versus padded upright cylinders in absolute ENU."""
    start, end = rays[:, 0], rays[:, 1]
    blocked = np.zeros(len(bounds), bool)
    z0 = np.minimum(start[:, 2], end[:, 2])
    z1 = np.maximum(start[:, 2], end[:, 2])
    for i, (e, n, low, high, radius) in enumerate(bounds):
        bottom = low - 0.25
        top = high + 0.25
        r = radius + 0.25
        use = (z1 >= bottom) & (z0 <= top)
        a = start[use]
        v = end[use] - a
        # First clip the segment by the vertical slab. Horizontal rays start
        # inside that slab thanks to the broad-phase test above.
        dz = v[:, 2]
        p = np.divide(bottom - a[:, 2], dz, out=np.zeros(len(a)), where=dz != 0)
        q = np.divide(top - a[:, 2], dz, out=np.ones(len(a)), where=dz != 0)
        u = np.maximum(0, np.minimum(p, q))
        w = np.minimum(1, np.maximum(p, q))
        d = a[:, :2] - [e, n]
        speed = np.square(v[:, :2]).sum(1)
        closest = np.divide(
            -(v[:, :2] * d).sum(1), speed, out=np.zeros(len(a)), where=speed > 0
        )
        at = d + v[:, :2] * np.clip(closest, u, w)[:, None]
        blocked[i] = (np.square(at).sum(1) <= r * r + 1e-9).any()
    return blocked


def ray_test(bounds):
    _require(sha(RAYS) == RAYS_PIN, "Changed protected sightlines")
    rays = np.fromfile(RAYS, "<f8").reshape(-1, 2, 3)
    _require(len(rays) == sum(BATCHES), "Incomplete rays")
    return sight(rays, bounds)


def pack(data, rows):
    records = []
    for row in rows:
        pos = data["xy"][row["site"]]
        item = field.fit.pack_row(row, pos, ORIGIN_Z)
        item[0] = "turf-" + item[0].removeprefix("growth-")
        item[1] = MODEL
        item[14:] = ["grass", "mow"]
        records.append(item)
    return records


def audit_fit(data, rows, model, query, vertices, roots):
    # Decode exactly the rounded Stage IR bytes and refit the endpoint tests.
    records = pack(data, rows)
    _, _, frames, boxes, excess = audit.field(records, set(), {MODEL: vertices})
    _require((excess <= 0).all(), "Understated turf envelope")
    xy = frames[:, :2]
    i = rows["site"]
    _require(np.allclose(xy, data["xy"][i], atol=1e-8, rtol=0), "Changed anchor")
    _require(verified(data)[i].all(), "Missing survey")
    radius = rows["radius"]
    top = rows["high"] - rows["pivot"]
    _require(
        (top <= 0.18).all() and (boxes[:, 3] - frames[:, 2] <= 0.18).all(),
        "Excess turf height",
    )
    q = model.query(xy)
    _require(
        q.allowed(radius, top).all() and model.allowed(xy, radius, top).all(),
        "Civil conflict",
    )
    _require((q.hard_m > radius + 0.025).all(), "No edge margin")
    _require(
        (~base.load().allowed(xy, boxes[:, 4], boxes[:, 3] - frames[:, 2])).all(),
        "Unnecessary turf release",
    )
    floor = query(xy)
    depths = contacts(
        query, xy, frames[:, 2] - ORIGIN_Z, frames[:, 3:].reshape(-1, 3, 3), roots
    )
    sink = floor - (frames[:, 2] - ORIGIN_Z)
    _require(
        (depths >= 0.006).all()
        and (depths <= 0.10).all()
        and (sink >= 0).all()
        and (sink <= 0.04).all(),
        "Invalid embedded edge",
    )
    shade = ray_test(
        np.column_stack([xy, rows["low"] + ORIGIN_Z, rows["high"] + ORIGIN_Z, radius])
    )
    return (
        records,
        shade,
        {
            "embedded_m": [float(depths.min()), float(depths.max())],
            "contact_samples": int(depths.size),
            "pivot_sink_m": [float(sink.min()), float(sink.max())],
            "max_padded_top_m": top.max(),
            "max_radius_m": radius.max(),
            "min_hard_spare_m": float((q.hard_m - radius - 0.025).min()),
            "min_pavement_after_reach_m": float((q.pavement_m - radius).min()),
            "min_v3_spacing_m": float(data["prior"][i].min()),
            "min_self_spacing_m": float(cKDTree(xy).query(xy, k=2)[0][:, 1].min()),
        },
    )


def generate(folder):
    dest = folder / "turf.jsonl"
    receipt = folder / "turf.json"
    _require(
        not dest.exists() and not receipt.exists(), "Refusing to replace a turf review"
    )
    model, data = sites()
    verts, roots = geometry()
    ids = screen(data)
    counts = {
        "in_windows": len(data["xy"]),
        "direct": int(verified(data).sum()),
        "after_existing": len(ids),
    }
    with growth_surface.open_surface(directory=folder / "contact") as query:
        rows = fit(query, data, ids, verts, roots)
        counts["fitted"] = len(rows)
        # Leaves may interleave. Reject coincident or nearly coincident roots.
        xy = data["xy"][rows["site"]]
        pairs = cKDTree(xy).query_pairs(0.14, output_type="ndarray")
        rows = np.delete(rows, np.unique(pairs[:, 1]), axis=0)
        counts["spaced"] = len(rows)
        state = np.zeros(len(data["xy"]), np.uint8)
        rows = field.protect(data, rows, state)
        counts["after_fuji_lake"] = len(rows)
        _require(len(rows) > 0, "No verified lawn sites")
        records, hits, result = audit_fit(data, rows, model, query, verts, roots)
        if hits.any():
            rows = rows[~hits]
            records, hits, result = audit_fit(data, rows, model, query, verts, roots)
        _require(not hits.any(), "Protected view overlap")
    _require(len(rows) > 0, "No verified lawn sites")
    i = rows["site"]
    details = {
        "name": "turf",
        "layer": "grass",
        "template": MODEL,
        "role": "mow",
        "count": len(records),
        "profile": turf.VERSION,
        "sites": turf.SITE_PIN,
        "kit": KIT_PIN,
        "rays": RAYS_PIN,
        "prior": V3_PIN,
        "vertices": len(verts),
        "foot_samples": len(roots),
        "selection": counts,
        "checks": result,
        "sightline_counts": BATCHES,
        "intersections": 0,
        "windows": dict(Counter(data["zone"][i])),
        "dense_low_mid": int((data["obs"][i, 1:3].max(1) >= 3).sum()),
    }
    with dest.open("x", encoding="utf8", newline="\n") as out:
        for record in records:
            out.write(json.dumps(record, separators=(",", ":"), allow_nan=False) + "\n")
    details["sha256"] = sha(dest)
    text = json.dumps(details, indent=2, allow_nan=False)
    with receipt.open("x", encoding="utf8", newline="\n") as out:
        out.write(text + "\n")
    print(text)
    return details


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", nargs="?", default="selective")
    name = parser.parse_args().name
    _require(
        name.isascii() and name.replace("-", "").isalnum(), "Invalid private directory"
    )
    generate(turf.ROOT.parent / name)
