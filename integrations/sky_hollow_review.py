"""Exact display-plane and packed contact checks for the separate Nagao option."""

import hashlib
import json

import numpy as np
import shapely as sh

from integrations import growth_surface as tin
from integrations import sky_hollow as h
from integrations import sky_hollow_beams as beams
from integrations.growth_sites import require

PIN = h.verge.src.FILES["index.json"]


def ground_excess(tri, xy, radius, plane):
    """Bound local tangent minus the true floor everywhere below each crown.

    Both functions are affine per clipped TIN triangle. The largest
    difference occurs at a clipped polygon vertex. Circumscribe the full
    horizontal safety envelope, not just the centre or visible card feet.
    """
    v = tri[:, 1:, :] - tri[:, :1, :]
    valid = np.abs(np.linalg.det(v[:, :, :2])) > 1e-10
    tri, v = tri[valid], v[valid]
    terrain = sh.polygons(tri[:, :, :2])
    n = 16
    angle = np.arange(n) * np.pi * 2 / n
    offsets = np.c_[np.cos(angle), np.sin(angle)] / np.cos(np.pi / n)
    footprint = sh.polygons(xy[:, None] + radius[:, None, None] * offsets)
    i, j = sh.STRtree(terrain).query(footprint, predicate="intersects")
    clipped = sh.intersection(footprint[i], terrain[j])
    area = np.bincount(i, sh.area(clipped), minlength=len(xy))
    support = np.abs(area - sh.area(footprint)) < 1e-7
    # Independent union test also rejects a hole masked by an overlap.
    for k in np.flatnonzero(support):
        joined = sh.union_all(clipped[i == k])
        support[k] &= sh.area(sh.difference(footprint[k], joined)) < 1.0e-8
    p, c = sh.get_coordinates(clipped, return_index=True)
    a, b = i[c], j[c]
    grad = np.linalg.solve(v[:, :, :2], v[:, :, 2:3])[:, :, 0]
    floor = tri[b, 0, 2] + ((p - tri[b, 0, :2]) * grad[b]).sum(1)
    estimate = plane[a, 0] + ((p - xy[a]) * plane[a, 1:3]).sum(1)
    loss = np.full(len(xy), -np.inf)
    np.maximum.at(loss, a, estimate - floor)
    return np.where(support, np.maximum(loss, 0.0), np.inf)


def clearance(d, rows, items, models):
    i = rows["site"]
    xy = d["xy"][i]
    idx, _, _ = h.verge.src.registered()
    b = (*list(xy.min(0) - 2), *list(xy.max(0) + 2))
    tri = np.concatenate(
        [
            v["xyz"][f].astype(float)
            for _, v, f in h.verge.src.triangles(idx, b, {1, 12})
        ]
    )
    radius = rows["radius"] + 0.002
    plane = d["terrain"][i]
    delta = ground_excess(tri, xy, radius, plane)
    peak = np.zeros(len(i))
    drift = np.zeros(len(i))
    for encoded in [items, [h.check.quantized(v) for v in items]]:
        _, _, frame, extent, _ = h.check.audit.field(encoded, set(), models)
        verts = models[h.MODEL] @ frame[:, 3:].reshape(-1, 3, 3)
        delta_xy = frame[:, :2] - xy
        drift = np.maximum(drift, np.linalg.norm(delta_xy, axis=1))
        z = verts[:, :, 2] + frame[:, 2:3] - h.check.turf.ORIGIN_Z
        nominal = plane[:, :1] + (
            (verts[:, :, :2] + delta_xy[:, None]) * plane[:, None, 1:3]
        ).sum(2)
        peak = np.maximum(peak, (z - nominal).max(1))
        require(
            (extent[:, 4] + drift < radius).all(), "Quantized tip outside approach test"
        )
        require(
            (extent[:, 2] >= rows["low"] + h.check.turf.ORIGIN_Z).all()
            and (extent[:, 3] <= rows["high"] + h.check.turf.ORIGIN_Z).all(),
            "Undersized vertical envelope",
        )
    return peak + delta + 0.001


def records(d, rows):
    items = h.fit.records(d, rows)
    for j, r in enumerate(items):
        r[0] = f"hollow-{int(d['source'][rows['site'][j]]):06d}"
        require(r[1] == h.MODEL and r[14:] == ["grass", "mow"], "Unapproved template")
    return items


def screens(d, rows):
    i = rows["site"]
    xy = d["xy"][i]
    bounds = np.c_[
        xy,
        rows["low"] + h.check.turf.ORIGIN_Z,
        rows["high"] + h.check.turf.ORIGIN_Z,
        rows["radius"] + 0.002,
    ]
    rays, toll = h.views.screens()
    extra = beams.checks.expanded_targets(
        np.fromfile(beams.checks.DRIVE, dtype="<f8").reshape(-1, 6)
    )
    return {
        "summit": h.start.screen(rows, d),
        "water": h.start.water(rows, d),
        "historical": ~h.lawn.intersections(rays, bounds),
        "toll": ~h.lawn.intersections(toll, bounds),
        "raised": ~h.lawn.intersections(extra, bounds),
    }


def civil(d, rows, prior, limits):
    i = rows["site"]
    xy = d["xy"][i]
    r = rows["radius"] + 0.002
    top = rows["high"] - rows["pivot"] + 0.0005
    q = limits.query(xy)
    near, sight, _ = h.start.hollow(xy)
    t = d["timed"][i]
    caps = h.margins(xy, d["uv"][i], q, near, t, prior)
    ok = q.allowed(r, top) & limits.allowed(xy, r, top) & (sight <= 0.05)
    # Retest stationing on a larger disc to cover road curvature.
    ok &= (
        (abs(t - 21) > 6.05 + 1.2 * r) & (t > -14.95 + 1.2 * r) & (t < 54.95 - 1.2 * r)
    )
    ok &= np.minimum.reduce(list(caps.values())) > r
    mark = h.verge.src.art_boundary.station(
        np.c_[xy, d["terrain"][i, 0]], h.start.control.path()
    )
    timing = np.array(json.loads(h.start.TIMING.read_bytes())["samples"])
    require(
        np.allclose(t, np.interp(mark.guide, *timing.T), atol=1.0e-6, rtol=0),
        "Station drift",
    )
    legacy = h.start.brush.guard(mark.guide, t, r, mark.left > 0, [])
    require(not legacy.any(), "Unexpected ordinary planting inside the protected start")
    return ok, caps


def certify(d, rows, prior, limits, query, kit):
    items = records(d, rows)
    ok, base, packed = h.check.review(query, items, kit)
    stature = clearance(d, rows, items, kit[0])
    cl, caps = civil(d, rows, prior, limits)
    screen = screens(d, rows)
    loc = d["xy"][rows["site"]]
    valid = (
        ok & cl & (stature <= h.HEIGHT) & np.logical_and.reduce(list(screen.values()))
    )
    print(
        "Accepted before spacing",
        int(valid.sum()),
        "of",
        len(rows),
        int(ok.sum()),
        int(cl.sum()),
        "stature",
        int((stature <= h.HEIGHT).sum()),
        {k: int(v.sum()) for k, v in screen.items()},
        flush=True,
    )
    c, t, _, left, _ = beams.control()
    # Two different partitions. The separating-plane proof holds at every
    # intermediate camera, lateral eye offset and height above the low bound.
    extra = []
    for step, cell in [(5, 1.5), (2, 0.6)]:
        margin, closest, scope = beams.sweep(
            c, t, left, loc, rows["high"] + 0.0005, rows["radius"] + 0.002, step, cell
        )
        scope["rejected_remaining"] = int(np.sum(valid & (margin <= 0)))
        valid &= margin > 0
        extra.append((margin, closest, scope))
        print(scope, int(valid.sum()), flush=True)
    chosen = h.fit.reduce_rows(d, rows[valid])
    selected = np.searchsorted(rows["site"], chosen["site"])
    require(np.array_equal(rows["site"][selected], chosen["site"]), "Changed order")
    xy = loc[selected]
    spacing = h.check.root_distances(xy, chosen["radius"], prior)
    h.check.root_distances(packed["xy"][selected], packed["radius"][selected], prior)
    both = np.minimum(extra[0][0], extra[1][0])[selected]
    require(np.all(both > 0), "Unresolved approach")
    print(
        "Final",
        len(chosen),
        "height",
        stature[selected].max(),
        "slack",
        both.min(),
        flush=True,
    )
    return chosen, selected, items, base, packed, stature, caps, screen, spacing, extra


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def dump(obj):
    def scalar(v):
        if isinstance(v, np.ndarray):
            return v.tolist()
        if isinstance(v, np.generic):
            return v.item()
        raise TypeError(type(v))

    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), default=scalar, allow_nan=False
    )


def publish(folder, report, d, result):
    chosen, selected, items, base, packed, stature, caps, screen, spacing, extra = (
        result
    )
    proposal = [items[j] for j in selected]
    require(proposal == records(d, chosen), "Changed fitting order")
    mark = h.verge.src.art_boundary.station(
        np.c_[d["xy"], d["terrain"][:, 0]], h.start.control.path()
    )
    require(np.all(mark.left[chosen["site"]] > 0), "Unexpected right shelf")
    payload = "".join(dump(v) + "\n" for v in proposal)
    ledger = []
    for j, row in zip(selected, chosen, strict=True):
        i = row["site"]
        item = items[j]
        r = float(row["radius"] + 0.002)
        signed = {
            "id": item[0],
            "digest": digest(dump(item)),
            "source_index": d["source"][i],
            "ordinary_guard": False,
            "reason": "inside Nagao timing and plan hold, clears both full 3D sweeps",
            "status": "separate preview only",
            "sheet": "08MF7047",
            "timed_m": d["timed"][i],
            "guide_m": mark.guide[i],
            "left_m": mark.left[i],
            "xy_enu": d["xy"][i],
            "terrain": "mixed" if d["terrain"][i, 3] == 1 else "grass",
            "ground_local_z": d["terrain"][i, 0],
            "display_error_m": abs(d["plane"][i, 2] - d["terrain"][i, 0]),
            "ground_support": d["lp"][i],
            "vegetation_support": d["sensors"][i],
            "aerial_green_votes": int(h.fit.vegetation(d["cross"][i : i + 1])[0]),
            "approach_sweep_margin_m": [e[0][j] for e in extra],
            "critical_groups": [e[1][j] for e in extra],
            "old_plan_margin_m": d["sight"][i] - 0.05 - r,
            "station_clearance_m": abs(d["timed"][i] - 21) - 1.2 * r,
            "low_clearance_m": d["near"][i] - r,
            "slack_m": {key: values[j] - r for key, values in caps.items()},
            "contact_m": [b["depth"][j] for b in (base, packed)],
            "contacts_per_pass": int(base["sample"][j]),
            "bound_top_m": item[13],
            "reach_above_floor_m": stature[j],
            "rays": {k: bool(v[j]) for k, v in screen.items()},
        }
        require(
            min(signed["slack_m"].values()) > 0
            and signed["old_plan_margin_m"] < 0
            and signed["station_clearance_m"] > 6.05
            and signed["low_clearance_m"] > 4.05,
            "Invalid exception",
        )
        ledger.append(signed)
    entries = "".join(dump(v) + "\n" for v in ledger)
    times = d["timed"][chosen["site"]]
    receipt = {
        **report,
        "warning": h.WARNING,
        "preview_only": True,
        "default": False,
        "permit": "static, no tuft enhancement, retain standard warning",
        "count": len(chosen),
        "pins": {
            "V9": PIN,
            "sectors": h.SECTORS,
            "prior": h.survey.PIN,
            "survey": h.verge.SAMPLES["nagao"],
            "hollow": h.start.PINS[h.start.BENCH],
            "clock": h.start.PINS[h.start.TIMING],
            "cloud": h.start.gf.NAGAO.digest,
            "R1": h.civil.MANIFEST,
            "drive": beams.checks.bend.DRIVE,
            "kit": h.check.turf.KIT_PIN,
            "views": h.check.turf.RAYS_PIN,
        },
        "control": "V9 + sectors without any hollow rows",
        "batch_sha256": digest(payload),
        "ledger_sha256": digest(entries),
        "station_range_m": [times.min(), times.max()],
        "before_depression": int((times < 21).sum()),
        "sweeps": [v[2] for v in extra],
        "spacing": spacing,
        "height_max_m": stature[selected].max(),
        "stats": {
            "shelf": min(r["station_clearance_m"] for r in ledger),
            "low": min(r["low_clearance_m"] for r in ledger),
            "beam_separation_slack": min(
                min(r["approach_sweep_margin_m"]) for r in ledger
            ),
            "contact_min": min(np.min(r["contact_m"]) for r in ledger),
            "contact_max": max(np.max(r["contact_m"]) for r in ledger),
            "material_mixed": sum(r["terrain"] == "mixed" for r in ledger),
            "lp_low_min": min(r["ground_support"][8] for r in ledger),
            "LP_vertical_residual_max_m": max(
                abs(r["ground_support"][6] - r["ground_local_z"]) for r in ledger
            ),
        },
    }
    folder.mkdir(parents=True, exist_ok=True)
    for name, value in [
        ("plants.jsonl", payload),
        ("exceptions.jsonl", entries),
        ("receipt.json", dump(receipt) + "\n"),
    ]:
        path = folder / name
        if path.exists():
            require(
                path.read_bytes() == value.encode(), "Protected replay mismatch " + name
            )
        else:
            path.write_bytes(value.encode())
    print(dump(receipt["stats"]), receipt["batch_sha256"], flush=True)


def run(folder):
    print(h.WARNING, flush=True)
    d, prior, limits, count = h.evidence()
    d = {k: v[d["beam"] > 0] for k, v in d.items()}
    kit = h.check.geometry()
    with tin.open_surface(directory=h.HOME / "sampler") as query:
        rows = h.frame(d, query, kit)
        report = {**count, "beam_centres": len(d["xy"]), "contact_fit": len(rows)}
        result = certify(d, rows, prior, limits, query, kit)
    publish(folder, report, d, result)


if __name__ == "__main__":
    run(h.HOME / "trial")
