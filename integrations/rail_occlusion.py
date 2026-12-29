"""Inspect prepared cable, beam, post and wall geometry without changing placement."""

import argparse
import hashlib
import itertools
import json
import struct
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from touge import acr, project, rail_links, road, scenery, survey, terrain_ir, width
from touge.acr import _require
from touge.terrain import perimeter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import gutter_builder
finally:
    sys.path.pop(0)


def _read(path):
    return json.loads(path.read_bytes())


def _surface(path, meta=None):
    """Map only the selected GLB arrays using the same accessors as Stage IR."""
    raw = np.memmap(path, mode="r", dtype="u1")
    magic, version, total, n, kind = struct.unpack_from("<4sIII4s", raw)
    _require(
        (magic, version, total, kind) == (b"glTF", 2, len(raw), b"JSON"),
        "Invalid surface",
    )
    doc = json.loads(raw[20 : 20 + n].tobytes())
    length, kind = struct.unpack_from("<I4s", raw, 20 + n)
    data = raw[n + 28 :]
    _require(
        kind == b"BIN\0" and len(data) == length == doc["buffers"][0]["byteLength"],
        "Invalid surface data",
    )
    terrain, faces = terrain_ir._arrays(doc, data, 1, terrain_ir.GRASS)
    pavement = None
    if meta is not None:
        vertices, _ = terrain_ir._arrays(doc, data, 0, acr.CODE)
        count = (meta["gate_rows"][-1] + 1) * meta["columns"]
        grid = vertices[:count].reshape(-1, meta["columns"], 3)
        pavement = sh.Polygon(perimeter(grid)[:, ::2])
        _require(
            pavement.is_valid
            and acr._position_digest(grid) == meta["position_sha256"]
            and acr._position_digest(terrain) == meta["terrain"]["position_sha256"],
            "Stale collision geometry",
        )
    return terrain, faces, pavement


def _display(prepared, collision, stage):
    render = prepared / "render"
    path = render / "touge_surface.glb"
    info = _read(path.with_suffix(".json"))
    _require(
        info["collision_sha256"] == collision
        and info["visual_sha256"] == project.sha(path)
        and info["open_interior_edges"] == 0
        and info["max_shared_gap_m"] == 0,
        "Stale compact surface",
    )
    apron = render / "touge_apron_surface.glb"
    if apron.exists() or (render / "touge_apron.json").exists():
        a = _read(render / "touge_apron.json")
        _require(
            a["stage"] == stage
            and a["stage_sha256"] == project.sha(prepared / "stage.json")
            and a["surface_sha256"] == info["visual_sha256"]
            and a["collision_sha256"] == collision
            and a["refined_sha256"] == project.sha(apron),
            "Stale apron surface",
        )
        path = apron
    gutter = render / gutter_builder.SURFACE
    register = render / (gutter_builder.LAYER + ".json")
    texture = register.with_suffix(".dds")
    layer = (gutter, register, texture)
    if any(p.exists() for p in layer):
        _require(
            path == apron and all(p.is_file() for p in layer),
            "Incomplete gutter layer or missing apron",
        )
        info = _read(register)
        _require(
            info.get("stage") == stage
            and info.get("input_sha256") == project.sha(path)
            and info.get("surface_sha256") == project.sha(gutter)
            and info.get("texture_sha256") == project.sha(texture),
            "Stale gutter layer",
        )
        return gutter
    return path


def _display_mesh(display):
    """Sample the whole refined TIN, including every disjoint material mask."""
    if display.name != gutter_builder.SURFACE:
        return _surface(display)
    # Reuse the full builder checks on stage, collision, settings, apron and
    # reviewed traces. The material indices are not separate overlay geometry.
    v, f, _, ids = gutter_builder.read_surface(display.parent.parent)
    register = display.with_name(gutter_builder.LAYER + ".json")
    info = _read(register)
    return (
        v,
        f,
        {
            "section": gutter_builder.SECTION,
            "triangles": len(ids),
            "register_sha256": project.sha(register),
            "warning": info["warning"],
        },
    )


def _floor(points, vertices, faces):
    """Barycentric surface heights, including long thin triangles. Bound batch memory."""
    points = np.asarray(points, float)
    tree = sh.STRtree(sh.points(points))
    hi = np.full(len(points), -np.inf)
    lo = np.full(len(points), np.inf)
    for offset in range(0, len(faces), 50000):
        tri = vertices[faces[offset : offset + 50000]].astype(float)
        plan = tri[:, :, ::2]
        ids, query = tree.query(sh.box(*plan.min(1).T, *plan.max(1).T))
        a, b, c = tri[ids].transpose(1, 0, 2)
        b, c = b - a, c - a
        x, z = (points[query] - a[:, ::2]).T
        det = b[:, 0] * c[:, 2] - b[:, 2] * c[:, 0]
        u = (x * c[:, 2] - z * c[:, 0]) / det
        v = (z * b[:, 0] - x * b[:, 2]) / det
        ok = (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9)
        height = (a[:, 1] + u * b[:, 1] + v * c[:, 1])[ok]
        np.maximum.at(hi, query[ok], height)
        np.minimum.at(lo, query[ok], height)
    _require(
        np.isfinite(hi).all() and (hi - lo < 1e-4).all(),
        "Missing or conflicting terrain height",
    )
    return hi


def _strip(obj, transforms, key):
    template = obj["templates"][key]
    t = transforms[key]
    spec = template["acr_strip"]
    role = Path(spec["texture"]).stem.removeprefix("touge_side_")
    rot = Rotation.from_quat(t["rotation"])
    top = rot.apply(spec["line"]) + t["position"]
    delta = rot.apply([0, -spec["height_m"], 0])
    _require(
        t["scale"] == [1, 1, 1]
        and t.get("matrix") is None
        and len(top) >= 2
        and np.isfinite(top).all()
        and spec["height_m"] > 0,
        "Invalid roadside strip",
    )
    return role, top, top + delta


def _decode(stage, rows, features):
    """Account for every source ID and every visual roadside strip exactly once."""
    obj = stage["objects"]
    meta = stage["validation"]["roadside"]
    prefix = "touge_side_"
    instances = [i for i in obj["instances"] if i["template"].startswith(prefix)]
    transforms = {i["template"]: i["transform"] for i in instances}
    expected = {k for k in obj["templates"] if k.startswith(prefix)}
    _require(
        len(rows) == len(features)
        and {r["id"] for r in rows} == features.keys()
        and dict(Counter(r["status"] for r in rows)) == meta["statuses"],
        "Mismatched roadside review",
    )
    _require(
        len(instances) == len(transforms) == meta["strips"]
        and transforms.keys() == expected,
        "Missing or duplicate roadside instance",
    )
    rails, posts, walls = [], [], {}
    for row in rows:
        uid = row["id"]
        props = features[uid]["properties"]
        _require(row["category"] == props["category"], "Mismatched roadside category")
        if row["status"] != "placed":
            continue
        name = prefix + hashlib.sha256(uid.encode()).hexdigest()[:15]
        _require(
            row["prefix"] == name and row["asset"] == props["asset"],
            "Mismatched placement or asset",
        )
        bands = []
        wall = []
        count = 0
        for index in range(row["strips"]):
            key = f"{name}_{index}"
            _require(key in expected, "Missing placed strip")
            expected.remove(key)
            role, top, base = _strip(obj, transforms, key)
            if row["category"] == "retaining_wall":
                _require(role in ("blocks", "cap", "curb"), "Wrong wall material")
                for i in range(1, len(top)):
                    wall.append(
                        sh.MultiPoint(
                            np.vstack(
                                (top[i - 1 : i + 1, ::2], base[i - 1 : i + 1, ::2])
                            )
                        ).convex_hull
                    )
                continue
            _require(
                np.max(abs(top[:, ::2] - base[:, ::2])) < 1e-6
                and (top[:, 1] > base[:, 1]).all(),
                "Invalid rail extrusion",
            )
            if role == "post":
                _require(
                    len(top) > 3 and np.linalg.norm(top[0] - top[-1]) < 1e-5,
                    "Open post ring",
                )
                posts.append((uid, top[:-1].mean(0), base[:-1].mean(0)))
                count += 1
            else:
                _require(
                    role == ("beam" if row["asset"] == "roadside/w_beam" else "cable"),
                    "Conflicting rail material",
                )
                bands.append((top, base))
        if wall:
            walls[uid] = sh.union_all(wall)
            continue
        n = 1 if row["asset"] == "roadside/w_beam" else 4
        _require(
            count == row["posts"] and len(bands) == n * len(row["segments"]),
            "Mismatched rail bands or posts",
        )
        for i, segment in enumerate(row["segments"]):
            top, bottom = map(np.stack, zip(*bands[i * n : (i + 1) * n], strict=True))
            _require(
                np.max(abs(top[:, :, ::2] - top[0, :, ::2])) < 1e-5
                and (np.diff(top[:, :, 1], axis=0) > 0).all(),
                "Divergent rail bands",
            )
            rails.append((uid, i, segment, top, bottom))
    _require(
        not expected and rails and len(posts) == meta["posts"] and posts,
        "Missing rails or posts",
    )
    return rails, posts, walls


def _samples(top, bottom, step):
    """Uniform midpoint quadrature in plan. The length error per transition is <= step for a sampled monotone crossing."""
    plan = top[0, :, ::2]
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(plan, axis=0), axis=1))]
    _require(
        (np.diff(s) > 0).all() and np.isfinite(step) and step > 0,
        "Invalid plan sampling",
    )
    n = int(np.ceil(s[-1] / step))
    ds = s[-1] / n
    at = (np.arange(n) + 0.5) * ds

    def series(columns):
        return np.column_stack([np.interp(at, s, v) for v in columns])

    return series(plan.T), series(top[:, :, 1]), series(bottom[:, :, 1]), ds


def _runs(mask, ds, along, station):
    changes = np.diff(np.r_[False, mask, False].astype(int))
    a, b = np.where(changes == 1)[0] * ds, np.where(changes == -1)[0] * ds
    return sorted(
        [
            {
                "start_m": float(np.interp(x, along, station)),
                "end_m": float(np.interp(y, along, station)),
                "length_m": float(y - x),
            }
            for x, y in zip(a, b, strict=True)
        ],
        key=lambda row: -row["length_m"],
    )


def _exposure(top, bottom, floor, ds, along, station):
    rows = []
    for high, low in zip(top.T, bottom.T, strict=True):
        hidden = high <= floor
        rows.append(
            {
                "buried_m": float(hidden.sum() * ds),
                "partly_buried_m": float(((low < floor) & ~hidden).sum() * ds),
                "min_top_clearance_m": float(np.min(high - floor)),
                "buried_intervals": _runs(hidden, ds, along, station),
            }
        )
    return {
        "bands_low_to_high": rows,
        "all_hidden_m": rows[-1]["buried_m"],
        "fully_clear_m": float((bottom[:, 0] >= floor).sum() * ds),
    }


def _reference(feature, origin, segment, plan):
    """Find the station of each observed knot in the actual, possibly shifted line."""
    ll = np.array(feature["geometry"]["coordinates"])
    x, y = survey.FWD.transform(*ll[:, :2].T, errcheck=True)
    geo = np.c_[x - origin["easting"], origin["northing"] - y]
    s = np.asarray(feature["properties"]["stations_m"])
    a, b = segment["start_m"], segment["end_m"]
    keep = (s >= a) & (s <= b)
    geo, s = geo[keep], s[keep]
    _require(
        len(s) >= 2 and s[0] == a and s[-1] == b and (np.diff(s) > 0).all(),
        "Unknown segment stations",
    )
    dev = plan.hausdorff_distance(sh.LineString(geo))
    _require(dev <= segment["offset_max_m"] + 0.002, "Misregistered rail footprint")
    along = sh.line_locate_point(plan, sh.points(geo))
    along[0], along[-1] = 0, plan.length
    _require((np.diff(along) > 0).all(), "Ambiguous rail station order")
    return along, s, dev


def _breaks(runs, features, pavement, walls, step):
    """Simulate straight chords only, leaving every open end unchanged."""
    for side in ("left", "right"):
        ordered = sorted(
            [r for r in runs if r["side"] == side], key=lambda x: x["start_m"]
        )
        for u, v in itertools.pairwise(ordered):
            a, b = u["end_m"], v["start_m"]
            if not 0.002 < b - a <= 4:
                continue
            start = np.array(u["ends"][-1])
            end = np.array(v["ends"][0])
            line = sh.LineString([start[::2], end[::2]])
            conflicts = []
            if u["asset"] != v["asset"]:
                conflicts.append("material_mismatch")
            if line.length > (4 if u["asset"] == "roadside/w_beam" else 3):
                conflicts.append("post_spacing")
            if u["source_project"] != v["source_project"]:
                conflicts.append("section_boundary")
            if any(r["offset_max_m"] or r["override"] for r in (u, v)):
                conflicts.append("moved_or_edited_anchor")
            if any(r["endpoint_post_max_m"] > 0.002 for r in (u, v)):
                conflicts.append("missing_post")
            if line.distance(pavement) < 0.25:
                conflicts.append("pavement_clearance")
            if any(line.distance(w) < 0.3 for w in walls.values()):
                conflicts.append("wall_overlap")
            for uid, f in features.items():
                p = f["properties"]
                if (
                    uid not in (u["id"], v["id"])
                    and p.get("side") == side
                    and p.get("start_m", np.inf) < b - 0.001
                    and p.get("end_m", -np.inf) > a + 0.001
                ):
                    conflicts.append("existing_or_withheld_trace")
                    break
            q = np.linspace(0, 1, 1 + int(np.ceil(line.length / step)))
            chord = start + q[:, None] * (end - start)
            lowest = np.interp(q, [0, 1], [u["low_ends_m"][-1], v["low_ends_m"][0]])
            yield (
                {
                    "side": side,
                    "start_m": a,
                    "end_m": b,
                    "source_project": u["source_project"],
                    "anchor_ids": [u["id"], v["id"]],
                    "length_m": line.length,
                    "pavement_clearance_m": line.distance(pavement),
                    "issues": conflicts,
                },
                chord,
                lowest,
            )


def _registered(folder, stage):
    """A processed survey and its scenery must correspond to this forward stage."""
    origin = stage["coordinates"]["origin"]
    meta = stage["validation"]["roadside"]
    path = folder / "scenery.geojson"
    _require(
        stage["id"] == folder.name
        and origin["crs"] == "EPSG:6676"
        and project.sha(path) == meta["scenery_sha256"],
        "Mismatched stage or scenery",
    )
    features = {
        f["id"]: f
        for f in _read(path)["features"]
        if f["properties"]["category"] in ("guardrail", "retaining_wall")
    }
    with np.load(folder / "road.npz") as model:
        fit = {k: model[k] for k in ("s", "arc", "xy", "bank", "crown", "z", "edges")}
    fit["frame"] = width.frame_id(fit)
    fit["grade"] = np.gradient(fit["z"], fit["arc"])
    fit["tangent"], fit["normal"] = road.frame(fit["xy"])
    _require(
        all(f["properties"].get("frame") == fit["frame"] for f in features.values()),
        "Mismatched survey frame",
    )
    return origin, features, fit


def _burial(top, base, ground):
    height = top - base
    visible = float(np.clip(top - ground, 0, height))
    return {
        "visible_m": visible,
        "buried_m": float(height - visible),
        "top_clearance_m": float(top - ground),
        "base_clearance_m": float(base - ground),
    }


def _link_checks(rails, features, posts):
    """Every measured strand must touch the existing strand at both ends."""
    by_id = {uid: high for uid, _, _, high, _ in rails}
    post_ids = {uid for uid, _, _ in posts}
    checks = []
    used = set()
    for uid, _, segment, high, _ in rails:
        props = features[uid]["properties"]
        if props.get("method") != "measured_rail_link":
            continue
        a, b = props["anchor_ids"]
        _require(
            a in by_id
            and b in by_id
            and a != b
            and uid not in post_ids
            and (a, 1) not in used
            and (b, 0) not in used
            and high.shape == (4, 2, 3)
            and segment["shared_posts"] == 2,
            "Missing or duplicate measured supports",
        )
        used.update(((a, 1), (b, 0)))
        endpoints = np.stack([by_id[a][:, -1], by_id[b][:, 0]], axis=1)
        delta = float(np.max(np.linalg.norm(endpoints - high, axis=2)))
        _require(delta < 1e-7, "Discontinuous measured cable link")
        checks.append(
            {
                "id": uid,
                "anchor_ids": [a, b],
                "max_gap_m": delta,
                "upper_hits": props["echo_rows"],
                "start_m": segment["start_m"],
                "end_m": segment["end_m"],
            }
        )
    return checks


def diagnose(prepared, folder, step=0.05, sections=(), evidence=None):
    _require(0.005 <= step <= 0.25, "Use spacing between 5 mm and 25 cm")
    stage = _read(prepared / "stage.json")
    rows = _read(prepared / "roadside-review.json")
    origin, features, fit = _registered(folder, stage)
    meta = stage["validation"]
    labels = {}
    if evidence:
        labels = _read(evidence)
        _require(
            labels["frame"] == fit["frame"]
            and labels.get("scenery_sha256") == meta["roadside"]["scenery_sha256"],
            "Supply a matching placement evidence report",
        )
        labels = {r["id"]: r for r in labels["traces"]}
        _require(
            all(
                labels.get(r["id"], {}).get("placement") == r["status"]
                for r in rows
                if r["category"] == "guardrail"
            ),
            "Stale placement labels",
        )
    collision = prepared / "collision.glb"
    digest = project.sha(collision)
    display = _display(prepared, digest, stage["id"])
    terrain, faces, pavement = _surface(collision, meta)
    visual, vfaces, gutter = _display_mesh(display)
    rails, posts, walls = _decode(stage, rows, features)
    links = _link_checks(rails, features, posts)
    centers = np.stack([top[::2] for _, top, _ in posts])
    tree = cKDTree(centers)
    pairs = sorted(tree.query_pairs(0.108))
    coords = [centers]
    runs = []
    samples = []
    for uid, index, segment, top, bottom in rails:
        props = features[uid]["properties"]
        plan = sh.LineString(top[0, :, ::2])
        along, s, dev = _reference(features[uid], origin, segment, plan)
        xz, high, low, ds = _samples(top, bottom, step)
        nearest = min(walls, key=lambda k: plan.distance(walls[k]), default=None)
        distance = plan.distance(walls[nearest]) if nearest else None
        coords.append(xz)
        samples.append((high, low, ds, along, s))
        runs.append(
            {
                "id": uid,
                "segment": index,
                "side": props["side"],
                "source_project": props.get("source_project", folder.name),
                "start_m": segment["start_m"],
                "end_m": segment["end_m"],
                "asset": props["asset"],
                "method": props.get("method"),
                "confidence": props["confidence"],
                "override": bool(props.get("override")),
                "warnings": props.get("review_warnings", []),
                "flagged_width_rows": props.get("flagged_width_rows"),
                "survey_class": labels.get(uid, {}).get("evidence"),
                "survey_issues": labels.get(uid, {}).get("issues", []),
                "offset_max_m": segment["offset_max_m"],
                "plan_deviation_m": dev,
                "length_m": plan.length,
                "pavement_clearance_m": plan.distance(pavement),
                "nearest_wall": nearest,
                "wall_distance_m": distance,
                "endpoint_post_max_m": float(tree.query(top[0, [0, -1], ::2])[0].max()),
                "ends": top[-1, [0, -1]].tolist(),
                "low_ends_m": bottom[0, [0, -1], 1].tolist(),
            }
        )
    breaks = list(_breaks(runs, features, pavement, walls, step))
    coords.extend([chord[:, ::2] for _, chord, _ in breaks])
    xz = np.vstack(coords)
    result_posts = [{"id": uid, "centre_xz_m": t[::2].tolist()} for uid, t, _ in posts]
    for label, v, f in (("display", visual, vfaces), ("collision", terrain, faces)):
        ground = _floor(xz, v, f)
        for i, (_, t, b) in enumerate(posts):
            result_posts[i][label] = _burial(t[1], b[1], ground[i])
        offset = len(posts)
        for run, (high, low, ds, along, s) in zip(runs, samples, strict=True):
            run[label] = _exposure(
                high, low, ground[offset : offset + len(high)], ds, along, s
            )
            offset += len(high)
        for rec, _, low in breaks:
            clearance = float(np.min(low - ground[offset : offset + len(low)]))
            rec[label + "_clearance_m"] = clearance
            if clearance < 0.1:
                rec["issues"].append(label + "_ground")
            offset += len(low)
    rail_links.measure_breaks(folder, fit, origin, features, breaks, sections)
    summary = {
        "segments": len(runs),
        "measured_links": len(links),
        "posts": len(posts),
        "post_pairs_within_diameter": len(pairs),
        "max_endpoint_post_error_m": max(r["endpoint_post_max_m"] for r in runs),
        "wall_overlaps": sum(r["wall_distance_m"] == 0 for r in runs),
        "material_mismatches": sum(
            "material_mismatch" in r["issues"] for r, _, _ in breaks
        ),
        "display_buried_post_m": sum(p["display"]["buried_m"] for p in result_posts),
        "display_buried_low_m": sum(
            r["display"]["bands_low_to_high"][0]["buried_m"] for r in runs
        ),
        "display_buried_posts": sum(
            p["display"]["visible_m"] == 0 for p in result_posts
        ),
        "display_all_buried_m": sum(r["display"]["all_hidden_m"] for r in runs),
        "display_fully_clear_runs": sum(
            r["display"]["fully_clear_m"] >= r["length_m"] - 1e-5 for r in runs
        ),
        "short_breaks": len(breaks),
        "supported_breaks": sum(
            r["assessment"] == "review_candidate" for r, _, _ in breaks
        ),
    }
    return {
        "stage": stage["id"],
        "frame": fit["frame"],
        "source": "Virtual Shizuoka FY2019 LP",
        "attribution": scenery.LIDAR_CREDIT,
        "scenery_sha256": meta["roadside"]["scenery_sha256"],
        "collision_sha256": digest,
        "display_file": display.name,
        "display_sha256": project.sha(display),
        **({"gutter": gutter} if gutter is not None else {}),
        "step_m": step,
        "summary": summary,
        "breaks": [r for r, _, _ in breaks],
        "measured_links": links,
        "segments": sorted(runs, key=lambda r: r["start_m"]),
        "posts": result_posts,
        "close_post_indices": pairs,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prepared", type=Path)
    parser.add_argument("folder", type=Path, help="Processed combined road folder")
    parser.add_argument("--step", type=float, default=0.05)
    parser.add_argument(
        "--source", action="append", default=[], help="Section to remeasure, repeatable"
    )
    parser.add_argument(
        "--evidence",
        type=Path,
        help="Matching rail_evidence review.json with placements",
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = diagnose(args.prepared, args.folder, args.step, args.source, args.evidence)
    survey.write_json(args.output, report)
    print(json.dumps(report["summary"], indent=2))
