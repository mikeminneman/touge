"""Audit placed slim edge markers against the strip geometry of an offline build."""

import argparse
import hashlib
import itertools
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from touge.acr import _require

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import delineator, marker_builder
finally:
    sys.path.pop(0)

# The adapter overrides the width. Height and burial belong to the pinned
# Visuals.cs AddBox / visuals.toml pair and are not in the placement report.
BUILDER = "a956e4851bda3d8bf821878a00b4a785a4122e81"
HEIGHT_CM = 120.0
BURIAL_CM = 30.0


def _load(path):
    raw = path.read_bytes()
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def _placement(placement):
    """Stage IR X/up/Z in metres to the builder's placed X/Y/up in float cm."""
    angle = np.radians(placement["theta_deg"])
    c, s = np.cos(angle), np.sin(angle)
    rotate = np.array([[c, 0, s], [-s, 0, c], [0, 1, 0]])
    origin = np.array([placement["cx"], 0, placement["cz"]])
    move = np.array([placement["tx"], placement["tz"], placement["dy"]])
    _require(
        placement["ground_offset_m"] == 0
        and np.isfinite([origin, move, *rotate]).all(),
        "Unsupported or invalid stage placement",
    )

    def transform(points):
        return (((np.asarray(points) - origin) @ rotate.T + move) * 100).astype("f4")

    return transform


def _boxes(stage, plan, visuals, place):
    posts = plan["posts"]
    width = plan["width_m"]
    gates = list(marker_builder.gate_points(stage))
    omitted = {int(i) for i in plan.get("apron_gates", {})}
    expected = [r for r in gates if r[0] not in omitted]
    _require(
        width == marker_builder.WIDTH == visuals.get("touge_post_width_m")
        and omitted <= {i for i, _, _ in gates}
        and len(expected) == len(posts) == plan["count"] == visuals["edge_posts"] > 0,
        "Missing, unexpected or incompatible markers",
    )
    # Compare every anchor and outward setback in the original unrotated frame.
    for post, (gate, side, edge) in zip(posts, expected, strict=True):
        d = post["offset_m"]
        v = np.asarray(edge)[::2] - np.asarray(stage["centreline"][gate])[::2]
        length = np.linalg.norm(v)
        p = np.asarray(post["position"])
        _require(
            (post["gate"], post["side"], post["edge"]) == (gate, side, edge)
            and p.shape == (3,)
            and np.isfinite(p).all()
            and np.any(abs(marker_builder.SETBACKS - d) < 1e-8)
            and length > 0
            and np.linalg.norm(p[::2] - edge[::2] - d * v / length) < 1e-6
            and abs(p[1] - edge[1]) <= 0.40,
            f"Wrong marker anchor or setback at gate {gate} {side}",
        )
    centers = place([p["position"] for p in posts])
    sample = np.array([v.split(",") for v in visuals["edge_posts_first"]], float)
    _require(
        sample.shape == centers[:4].shape and np.all(abs(sample - centers[:4]) <= 0.5),
        "Wrong reported marker placement",
    )
    r = width * 50
    low = centers - np.array([r, r, BURIAL_CM], "f4")
    high = centers + np.array([r, r, HEIGHT_CM], "f4")
    _require(
        np.all(low < high) and np.isfinite([low, high]).all(),
        "Degenerate marker bounds",
    )
    return low.astype(float) / 100, high.astype(float) / 100


def _roadside(prepared, stage):
    """Map the exact emitted roadside templates to stable source IDs."""
    meta = stage["validation"].get("roadside")
    mapping = {}
    if meta:
        rows, _ = _load(prepared / "roadside-review.json")
        _require(
            len({r["id"] for r in rows}) == len(rows)
            and Counter(r["status"] for r in rows) == meta["statuses"],
            "Mismatched roadside review",
        )
        for row in rows:
            if row["status"] != "placed":
                continue
            uid = row["id"]
            prefix = "touge_side_" + hashlib.sha256(uid.encode()).hexdigest()[:15]
            _require(prefix == row["prefix"], "Incorrect roadside ID")
            for n in range(row["strips"]):
                mapping[f"{prefix}_{n}"] = uid
        _require(len(mapping) == meta["strips"], "Missing roadside strips")
    return mapping


def _strip_triangles(strip, transform, place):
    """Recreate one copy of each double-sided strip face in placed metres."""
    line = np.asarray(strip["line"], "f4")
    height = strip["height_m"]
    q = np.asarray(transform["rotation"], "f4")
    p = np.asarray(transform["position"], "f4")
    _require(
        transform["matrix"] is None
        and transform["scale"] == [1] * 3
        and q.shape == (4,)
        and abs(np.linalg.norm(q) - 1) < 1e-5
        and p.shape == (3,)
        and np.isfinite(p).all()
        and line.ndim == 2
        and line.shape[1] == 3
        and len(line) >= 2
        and np.isfinite(line).all()
        and 0 < height < np.inf
        and np.all(np.linalg.norm(np.diff(line, axis=0), axis=1) >= 1e-4),
        "Invalid or unsupported strip transform or shape",
    )
    rot = Rotation.from_quat(q).as_matrix().astype("f4")
    local = np.stack([line, line - np.array([0, height, 0], "f4")])
    top, base = place(local @ rot.T + p).astype(float) / 100
    quad = np.stack([top[:-1], top[1:], base[1:], base[:-1]], axis=1)
    triangles = quad[:, [[0, 1, 2], [0, 2, 3]]].reshape(-1, 3, 3)
    a, b, c = triangles.transpose(1, 0, 2)
    _require(
        np.all(np.linalg.norm(np.cross(b - a, c - a), axis=1) > 1e-12),
        "Degenerate placed strip",
    )
    return triangles


def _island(prepared, paths, visuals, place):
    """Replay the packed replacement for the source turf strips, one side per face."""
    from integrations import island_finish

    selected = paths.get("island_finish", False)
    registered = island_finish.LAYER in visuals
    _require(
        selected is registered
        and ("island_finish_sha256" in paths) == registered
        and (prepared / "render" / island_finish.MANIFEST).exists() == registered
        and (prepared / "render" / island_finish.TIN).exists() == registered,
        "Island finish selection disagrees with the stage",
    )
    if not registered:
        return None
    info = island_finish.registration(prepared, visuals)
    replay, (xyz, _, indices), _ = island_finish.replay(prepared)
    _require(
        replay == info
        and info["sha256"] == paths["island_finish_sha256"]
        and len(indices) * 2 == info["grass"],
        "Unregistered island turf in marker audit",
    )
    placed = place(xyz.astype("f4")).astype(float)[indices] / 100
    return island_finish.GRASS, info["input_grass"], placed


def _median(prepared, paths, report, place):
    """Recover each actual one-sided concrete face in placed metres."""
    from integrations import gutter_extension, median_review

    extra = gutter_extension.registration(prepared, report["cell"]["visuals"], paths)
    row = median_review.registration(prepared, report["cell"]["visuals"], paths)
    _require(not extra or row is not None, "Missing median under extended gutters")
    if row is None:
        return None
    from integrations import tapered_median

    reader = gutter_extension if extra else tapered_median
    v, f, _, _, _, ids = reader.read_surface(prepared, report=report)
    _require(np.array_equal(ids, row["concrete_faces"]), "Changed median concrete IDs")
    placed = place(v[f[ids]].astype("f4")).astype(float) / 100
    return row, placed


def _furniture(stage, objects, mapping, place, *, island=None, median=None):
    obj = stage["objects"]
    tris, labels, records = [], [], []
    counts = Counter()
    omitted = set()
    if median is not None:
        from integrations import median_review

        info, concrete = median
        omitted = set(info["omitted_templates"])
        changes = median_review.changes(obj["templates"], info)
        _require(
            concrete.shape == (info["concrete_triangles"], 3, 3)
            and np.isfinite(concrete).all(),
            "Incompatible median triangles",
        )
    for item in obj["instances"]:
        name = item["template"]
        template = obj["templates"][name]
        if "acr_strip" not in template:
            continue
        _require("acr_tape" not in template, "Unsupported native tape substitution")
        strip = template["acr_strip"]
        faces = _strip_triangles(strip, item["transform"], place)
        texture = strip["texture"]
        counts["strip:" + texture] += len(faces) * 2
        if name in omitted:
            _require(item["id"] == name, "Unexpected median instance")
            omitted.remove(name)
        elif island is None or texture != island[0]:
            labels.extend([len(records)] * len(faces))
            tris.append(faces)
        records.append(
            {
                "instance": item["id"],
                "template": name,
                "texture": texture,
                "source": mapping.get(name),
            }
        )
    reported = {
        k: int(v.split()[0]) for k, v in objects.items() if k.startswith("strip:")
    }
    names = {r["template"] for r in records}
    if median is not None:
        for stem, delta in changes.items():
            counts["strip:render/" + stem + ".dds"] += delta
    if island is not None:
        texture, before, placed = island
        _require(
            counts["strip:" + texture] == before > 0
            and placed.ndim == 3
            and placed.shape[1:] == (3, 3)
            and len(placed) > 0
            and np.isfinite(placed).all(),
            "Incompatible turf replacement",
        )
        counts["strip:" + texture] = len(placed) * 2
    _require(
        records
        and not omitted
        and len(records) == len({r["instance"] for r in records})
        and int(objects["strips"].split()[0]) == len(records)
        and counts == reported
        and names == {k for k, v in objects["templates"].items() if v == "strip"}
        and {k for k in names if k.startswith("touge_side_")} == mapping.keys(),
        "Mismatched strip instances, materials or triangle counts",
    )
    if island is not None:
        labels.extend([len(records)] * len(placed))
        tris.append(placed)
        records.append(
            {
                "instance": "welded:touge_island_finish",
                "template": "touge_island_finish",
                "texture": texture,
                "source": "registered island turf",
            }
        )
    if median is not None:
        labels.extend([len(records)] * len(concrete))
        tris.append(concrete)
        records.append(
            {
                "instance": "surface:touge_tapered_median",
                "template": "touge_tapered_median",
                "texture": "render/touge_plaza_kerb.dds",
                "source": "registered median concrete",
            }
        )
    return np.vstack(tris), np.asarray(labels), records


def _touches(triangle, low, high):
    """Clip against the six box faces, retaining tangent and contained contacts."""
    poly = triangle
    for sign, bound in ((1, low), (-1, high)):
        for axis in range(3):
            prev = poly[-1]
            points = []
            for cur in poly:
                a = (prev[axis] - bound[axis]) * sign
                b = (cur[axis] - bound[axis]) * sign
                if (a < 0) != (b < 0):
                    points.append(prev + (cur - prev) * (a / (a - b)))
                if b >= 0:
                    points.append(cur)
                prev = cur
            if not points:
                return False
            poly = points
    return True


def _dot(a, b):
    return np.sum(a * b, axis=1)


def _distance(tri, low, high):
    """Exact box/triangle distance for each pair in a batch."""
    # A disjoint minimum occurs at a vertex/face or edge/edge pair.
    delta = np.maximum(0, np.maximum(low[:, None] - tri, tri - high[:, None]))
    best = np.sum(delta**2, axis=2).min(1)
    a, b, c = tri.transpose(1, 0, 2)
    u, v = b - a, c - a
    normal = np.cross(u, v)
    norm2 = _dot(normal, normal)
    edges = ((a, u), (b, c - b), (c, -v))
    for bits in itertools.product((False, True), repeat=3):
        corner = np.where(bits, high, low)
        diff = corner - a
        s = _dot(np.cross(diff, v), normal)
        t = _dot(np.cross(u, diff), normal)
        inside = (s >= 0) & (t >= 0) & (s + t <= norm2)
        best = np.minimum(
            best, np.where(inside, _dot(diff, normal) ** 2 / norm2, np.inf)
        )
        for start, direction in edges:
            rel = corner - start
            along = (_dot(rel, direction) / _dot(direction, direction)).clip(0, 1)
            d = rel - along[:, None] * direction
            best = np.minimum(best, _dot(d, d))
    # Each box edge is axis-aligned. Project the triangle edge onto the
    # perpendicular plane. Clamped end cases are also covered by vertex tests.
    for axis in range(3):
        other = [(axis + 1) % 3, (axis + 2) % 3]
        for bits in itertools.product((False, True), repeat=2):
            fixed = np.where(bits, high[:, other], low[:, other])
            for start, direction in edges:
                q = direction[:, other]
                den = _dot(q, q)
                num = _dot(fixed - start[:, other], q)
                along = np.divide(num, den, out=np.zeros_like(num), where=den > 0).clip(
                    0, 1
                )
                p = start + along[:, None] * direction
                d = p[:, other] - fixed
                end = p[:, axis] - p[:, axis].clip(low[:, axis], high[:, axis])
                best = np.minimum(best, _dot(d, d) + end**2)
    overlaps = (tri.max(1) >= low).all(1) & (tri.min(1) <= high).all(1)
    for i in np.flatnonzero(overlaps):
        if _touches(tri[i], low[i], high[i]):
            best[i] = 0
    return np.sqrt(best)


def _nearest(tri, low, high):
    # The nearest triangle centroid gives an upper bound for each box.
    # Only triangles outside this bound can safely be discarded.
    reach = cKDTree(tri.mean(1)).query((low + high) / 2)[0] + 1e-8
    start, end = tri.min(1), tri.max(1)
    tree = sh.STRtree(sh.box(*start[:, :2].T, *end[:, :2].T))
    nearest, contacts = [], []
    for i, (lo, hi, r) in enumerate(zip(low, high, reach, strict=True)):
        ids = tree.query(sh.box(*(lo[:2] - r), *(hi[:2] + r)))
        sep = np.maximum(0, np.maximum(start[ids] - hi, lo - end[ids]))
        ids = np.sort(ids[np.linalg.norm(sep, axis=1) <= r])
        best = (np.inf, -1)
        for k in range(0, len(ids), 4096):
            batch = ids[k : k + 4096]
            shape = (len(batch), 3)
            d = _distance(
                tri[batch], np.broadcast_to(lo, shape), np.broadcast_to(hi, shape)
            )
            j = d.argmin()
            best = min(best, (float(d[j]), int(batch[j])))
            contacts.extend((i, int(t)) for t in batch[d == 0])
        _require(best[1] >= 0, "No finite furniture distance")
        nearest.append(best)
    return nearest, contacts


def check(manifest, *, details=False):
    manifest = Path(manifest)
    paths, _ = _load(manifest)
    _require(
        paths["upstream"] == BUILDER and paths.get("slim_markers") is True,
        "Requires a completed slim-marker build with the pinned builder",
    )
    prepared = manifest.parent / paths["prepared"]
    stage, digest = _load(prepared / "stage.json")
    plan, marker_hash = _load(manifest.parent / paths["markers"])
    report, report_hash = _load(manifest.parent / paths["report"])
    visuals = report["cell"]["visuals"]
    _require(
        stage["id"] == report["stage"]
        and report["checks"]["failures"] == 0
        and digest == plan["stage_sha256"]
        and (
            "touge_grove_stage_sha256" not in visuals
            and not paths.get("grove")
            or visuals.get("touge_grove_stage_sha256") == digest
        ),
        "Wrong stage, failed report or stale marker plan",
    )
    if paths.get("gutters") or "touge_gutter_sha256" in visuals:
        gutter, gutter_hash = _load(prepared / "render" / "touge_gutter.json")
        _require(
            gutter_hash == visuals.get("touge_gutter_sha256")
            and gutter["stage_sha256"] == digest
            and gutter["marker_sha256"] == marker_hash,
            "Stale gutter or marker registration",
        )
    place = _placement(report["placement"])
    low, high = _boxes(stage, plan, visuals, place)
    finish = delineator.manifest(paths, visuals)
    mapping = _roadside(prepared, stage)
    island = _island(prepared, paths, visuals, place)
    median = _median(prepared, paths, report, place)
    triangles, labels, records = _furniture(
        stage, visuals["objects"], mapping, place, island=island, median=median
    )
    nearest, hits = _nearest(triangles, low, high)

    def describe(i, label, d):
        marker = plan["posts"][i]
        gate = marker["gate"]
        return dict(
            gate=gate,
            side=marker["side"],
            gate_distance_m=stage["gates"][gate]["distance"],
            gap_m=d,
            **records[label],
        )

    rows = [describe(i, labels[j], d) for i, (d, j) in enumerate(nearest)]
    contacts = sorted({(i, int(labels[j])) for i, j in hits})
    result = {
        "stage": stage["id"],
        "stage_sha256": digest,
        "marker_sha256": marker_hash,
        "report_sha256": report_hash,
        "markers": len(rows),
        "strip_instances": len(records)
        - int(island is not None)
        - int(median is not None),
        "unique_strip_triangles": len(triangles),
        "roadside_sources": len(set(mapping.values())),
        "inferred_rail_sources": sum(
            "/guardrail/" in v and "/inferred/" in v for v in set(mapping.values())
        ),
        "closest": min(rows, key=lambda x: x["gap_m"]),
        "touching_markers": len({i for i, _ in hits}),
        "contact_triangle_pairs": len(hits),
        "contacts": [describe(i, label, 0.0) for i, label in contacts],
        "limits": (
            "15 cm conservative envelopes for narrower procedural stems. Distances are lower bounds. "
            if finish
            else ""
        )
        + "Closed marker volumes including buried stems vs placed strip triangles. Native meshes, terrain and visibility excluded.",
    }
    if island is not None:
        result["welded_turf"] = {
            "source_instances": sum(
                r["texture"] == island[0] for r in records[: result["strip_instances"]]
            ),
            "input_two_sided_triangles": island[1],
            "placed_unique_triangles": len(island[2]),
        }
    if median is not None:
        result["tapered_median"] = {
            "source_instances": len(median[0]["omitted_templates"]),
            "input_two_sided_triangles": sum(median[0]["removed"].values()),
            "placed_unique_triangles": len(median[1]),
        }
    if details:
        result["nearest_by_marker"] = rows
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "manifest", type=Path, help="Completed private build paths.json"
    )
    parser.add_argument(
        "--details", action="store_true", help="Include nearest strip per marker"
    )
    args = parser.parse_args(argv)
    try:
        result = check(args.manifest, details=args.details)
    except (OSError, KeyError, ValueError, TypeError, IndexError) as exc:
        parser.error(f"Invalid or unsupported build: {exc}")
    print(json.dumps(result, indent=2, allow_nan=False))
    return int(bool(result["touching_markers"]))


if __name__ == "__main__":
    raise SystemExit(main())
