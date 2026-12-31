"""Small, private, optional JSONL study over the 08MF8006 crest."""

import json
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import brush, growth_limits
from integrations import growth_hills as hills
from integrations import growth_hills_extra as extra
from integrations import growth_hills_field as field
from integrations import growth_hills_views as views
from integrations import sky_foliage_crest as c
from integrations import sky_foliage_trace as trees
from scripts import growth_view
from scripts.ground_survey import require
from touge.project import sha

a = c.aspect
g = c.g
trace = a.sky.camera.trace


def contact(records, vista, source):
    """Resample the positions as they actually reach the WebGL packet."""
    binary = b"".join(growth_view.encode_patch(row) for row in records)
    values = np.array(list(growth_view.INSTANCE.iter_unpack(binary)), dtype=float)
    xy = values[:, :2]
    z = values[:, 2]
    radius = values[:, 10]
    height = values[:, 11]
    ids = c.occupied_cells(xy, source["origin"])
    require(
        np.all(source["valid"][ids]) and len(np.unique(ids)) == len(ids),
        "Unsupported or repeated cell",
    )
    centre = c.lattice(source["origin"])[ids]
    require(np.max(abs(xy - centre)) <= 0.00025, "Shifted root")
    p, t = vista
    area = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])[:, 2]
    ground, slope = g.surface(p, t[np.abs(area) > 1.0e-4], xy)
    laser = source["ground"][ids] - g.ORIGIN[2]
    upper = source["upper"][ids] - g.ORIGIN[2]
    _, ok = c.choose_sites(laser, upper, ground, slope, source["valid"][ids])
    spare = upper[:, 0] - (z + height)
    require(
        ok.all() and (abs(ground - z - 0.11) < 0.001).all() and (spare > 0.02).all(),
        "Contact, grade or upper return mismatch",
    )
    require((radius > 0).all() and (height > 0).all(), "Degenerate crown")
    return {
        "max_contact_error_mm": float(abs(ground - z - 0.11).max() * 1000),
        "max_ground_residual_m": float(abs(ground - laser).max()),
        "min_spare_m": float(spare.min()),
        "packet_bytes": len(binary),
        "range_height": c.nearest_summary(height),
        "range_radius": c.nearest_summary(radius),
    }


def sightlines(records, path, target, guard):
    xy, radius, low, high = extra.positions(records)
    # Reserve additional room for packet half-precision and the browser's wind.
    r = radius + 0.3
    low = low - 0.2
    high = high + 0.2
    require(views.summit(path, target, xy, low, high, r).all(), "5 degree guard")
    require(views.frustum(xy, r, low, high, *guard).all(), "Upper Fuji or replay")
    require(
        brush.summit_clear(
            path[:, 1:4] + [0.0, 0.0, 1.32], target, xy, low, high, r
        ).all(),
        "Summit sightline",
    )
    require((g.ROOT / "rays.bin").is_file(), "Missing registered water rays")
    water = views.water(g.ROOT)
    require(not views.cylinders(water, xy, low, high, r)[1].any(), "Ashi sightline")
    return {
        "summit": len(path),
        "replay": 93,
        "lake": len(water),
        "extra_radial_m": 0.30,
    }


def plan():
    doc = trees.registered_layers()
    frame = a.sky.camera.raster(doc, a.flank.POSE, 1056)
    vista = c.panorama(doc)
    source = c.load()
    d, report = c.observations(frame, source, vista)
    st, ir, archive, _, path, target = g.stage()
    gap, guide = g.guides(d["xy"], g.ac.path())
    d.update(gap=gap, guide=guide)
    assets = field.inventory()
    ok = field.choose(d, assets)
    ok &= (d["gap"] - d["radius"] > 300.0) & d["tree"]
    d = hills.subset(d, ok)
    report["eligible"] = len(d["xy"])
    radius = d["radius"] + 0.6
    bounds = views.upper_guard(path, target, ir, vista)
    base = d["z"] - d["sink"]
    low, high = base + d["below"] - 0.5, base + d["above"] + 0.5
    ok = views.frustum(d["xy"], radius, low, high, *bounds)
    ok &= views.summit(path, target, d["xy"], low, high, radius)
    ok &= growth_limits.load().allowed(d["xy"], radius, d["above"])
    roots = c.stems(doc)
    ok &= hills.clear_old(d["xy"], radius, roots[:, :2], roots[:, 2])
    apron = g.preview_mesh(g.ar.B43, archive, "touge_apron")
    ok &= hills.barriers(d["xy"], radius, d["guide"], st, ir, archive, assets, apron)
    report["clear"] = int(ok.sum())
    require(ok.any(), "No clear stem")
    d = hills.subset(d, ok)
    # Vary height and spacing along the true ground contour. Keep core groups.
    score = (
        d["wood"]
        + 0.30 * field.noise(d["en"], 97)
        - 0.04 * d["dist"]
        - 0.22 * abs(d["bias"])
    )
    chosen = hills.thin(
        d["xy"], d["radius"], np.argsort(-score, kind="stable"), d["tree"], d["guide"]
    )
    d = hills.subset(d, chosen)
    records = hills.records(d)
    for row in records:
        row[0] = "crest-" + row[0][5:]
        row[-1] = "fuji-crest"
    report["contact"] = contact(records, vista, source)
    report["sightlines"] = sightlines(records, path, target, bounds)
    report["trees"] = len(records)
    report["nearest_old_m"] = float(cKDTree(roots[:, :2]).query(d["xy"])[0].min())
    report["guide_min_m"] = float(d["gap"].min())
    report["range_m"] = c.nearest_summary(
        np.linalg.norm(np.column_stack([d["xy"], d["z"]]) - frame["eye"], axis=1)
    )
    return records, report


DEFAULT = a.HOME / "survey"
RANGE = [880, 1020]


def pack(rows):
    grouped = defaultdict(bytearray)
    for r in rows:
        raw = growth_view.encode_patch(r)
        xy = growth_view.INSTANCE.unpack(raw)[:2]
        grouped[tuple(np.floor(np.array(xy) / 128).astype(int).tolist())].extend(raw)
    parts = []
    blocks = []
    for xy, raw in sorted(grouped.items()):
        meta = {
            "n": len(raw) // 36,
            "size": len(raw),
            "xy": xy,
            "trees": True,
            "reach": RANGE[1],
        }
        parts.append([1, meta])
        blocks.append(raw)
    return parts, blocks


def project(doc, rows, pose, width=1056):
    packets, bodies = pack(rows)
    drive = trace.packet(doc["drive"])
    raw = trees.node(
        trees.CARDS,
        {
            "width": width,
            "height": width * 9 // 16,
            "view": 6,
            "route": len(drive),
            "packets": packets,
            "ranges": [RANGE],
        },
        [drive, *bodies],
    )
    head, leaves = raw.split(b"\n", 1)
    header = json.loads(head)
    require(header["count"] == len(rows), "Incomplete projected tree list")
    frame = a.sky.camera.raster(doc, pose, width)
    crowns = a.sky.camera.draw(drive, header["parts"], [leaves], pose, width)
    # Whole leaf cards including transparent parts. This is an upper bound.
    front = (crowns["slot"] >= 100) & (
        (frame["slot"] == 0) | (crowns["dist"] < frame["dist"])
    )
    silhouette = front & ((frame["dist"] > 1500) | (frame["slot"] == 0))
    require(
        not np.any(front & (frame["slot"] == 21)), "Unexpected visible water overlap"
    )
    return frame, front, silhouette, header


def screen(doc, rows, pose):
    frame, front, edge, header = project(doc, rows, pose)
    y, x = np.where(edge.reshape(594, 1056))
    require(
        edge.any() and np.all(frame["slot"][edge] == 38), "Unregistered skyline or sky"
    )
    if pose == a.flank.POSE:
        require(x.min() > 605, "Intrusion towards Fuji summit")
    return {
        "pose": list(pose),
        "visible": int(front.sum()),
        "edge": int(edge.sum()),
        "ncol": len(np.unique(x)),
        "bounds": [int(z) for z in [x.min(), y.min(), x.max(), y.max()]],
        "cards": sum(k[2] // 3 for k in header["parts"]),
    }


def encoded(rows):
    return "".join(
        json.dumps(r, separators=(",", ":"), ensure_ascii=False, allow_nan=False) + "\n"
        for r in rows
    ).encode()


def emit(folder):
    folder = Path(folder)
    target = folder / "crest.jsonl"
    record = folder / "crest.json"
    require(not record.exists() and not target.exists(), "Output already exists")
    rows, report = plan()
    doc = trace.control()
    report["screen"] = [screen(doc, rows, (m, 33, 2)) for m in [3430, 3410, 3440]]
    report.update(
        terrain=trace.TERRAIN,
        mesh=doc["mesh"],
        frame=doc["frame"],
        origin=doc["origin"],
        range_m_fade=RANGE,
        source=c.FILE,
        profile=c.PROFILE,
        inventory=c.INDEX,
        object=c.OBJECT,
        credit=a.flank.geo.CREDIT,
    )
    folder.mkdir(exist_ok=True, parents=True)
    with target.open("xb") as f:
        f.write(encoded(rows))
    report["sha256"] = sha(target)
    with record.open("x", encoding="utf8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False, allow_nan=False)
    return report


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--review", type=str)
    args = cli.parse_args()
    folder = DEFAULT
    if args.review:
        require(args.review.isalnum(), "Supply a new private review name")
        folder /= args.review
    print(json.dumps(emit(folder), ensure_ascii=False, indent=2))
