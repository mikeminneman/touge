"""Fit slim edge markers to the prepared stage without moving any collision.

The unmodified gate edges mark asphalt, not post centres. Test a row of
potential positions along each gate cross section before the private build.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial.transform import Rotation

from touge import acr, terrain_ir
from touge.acr import _require
from touge.terrain import perimeter

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from integrations import horizon_builder
from scripts.check_gutters import heights

WIDTH = 0.15
# The UE box is axis-aligned after stage placement. Bound all rotations and
# leave 1 cm for float rounding, packing and very small surface differences.
RADIUS = WIDTH / np.sqrt(2) + 0.01
SETBACKS = np.arange(0.14, 0.751, 0.025)


def gate_points(stage):
    """Match the pinned textured builder's selection, including its first gate."""
    next_m = 0.0
    for i, g in enumerate(stage["gates"]):
        if g["distance"] >= next_m:
            next_m = g["distance"] + 50
            for side in ("left", "right"):
                yield i, side, g[side]


def corridor_clearance(stage, xz):
    """Lower bound on RoadCorridor.Query clearance over a rotated footprint.

    Width is interpolated at the closest point on each centreline segment.
    For the footprint use the wider of both sides and include width variation
    over one radius. This also protects the inside of curved gate chords.
    """
    c = np.array(stage["centreline"])[:, [0, 2]]
    h = np.max(
        [
            np.linalg.norm(
                np.array([g[s] for g in stage["gates"]])[:, [0, 2]] - c, axis=1
            )
            for s in ("left", "right")
        ],
        axis=0,
    )
    d = np.diff(c, axis=0)
    lengths = np.linalg.norm(d, axis=1)
    _require(np.all(lengths > 0), "Degenerate marker gate")
    segments = sh.linestrings(np.stack([c[:-1], c[1:]], axis=1))
    i, j = sh.STRtree(segments).query(
        sh.points(xz), predicate="dwithin", distance=h.max() + RADIUS
    )
    v = xz[i] - c[j]
    u = np.clip((v * d[j]).sum(1) / lengths[j] ** 2, 0, 1)
    dh = np.diff(h)[j]
    distance = np.linalg.norm(v - d[j] * u[:, None], axis=1)
    margin = distance - h[j] - u * dh - RADIUS * (1 + abs(dh) / lengths[j])
    result = np.full(len(xz), np.inf)
    np.minimum.at(result, i, margin)
    return result


def obstacles(stage, scenery):
    """Footprints of prepared roadside strips and drainage evidence in IR XZ."""
    objects = stage["objects"]
    for item in objects["instances"]:
        template = objects["templates"][item["template"]]
        strip = template.get("acr_strip")
        if not strip or not strip["texture"].startswith(
            ("render/touge_side_", "render/touge_plaza_")
        ):
            continue
        t = item["transform"]
        _require(
            t["matrix"] is None and t["scale"] == [1] * 3, "Unsupported strip transform"
        )
        rot = Rotation.from_quat(t["rotation"])
        a = (rot.apply(strip["line"]) + t["position"])[:, [0, 2]]
        b = a + rot.apply([0, -strip["height_m"], 0])[[0, 2]]
        yield from sh.convex_hull(
            sh.multipoints(np.stack([a[:-1], a[1:], b[1:], b[:-1]], axis=1))
        )
    origin = stage["coordinates"]["origin"]
    _require(origin["crs"] == "EPSG:6676", "Wrong marker origin")
    for f in scenery["features"]:
        p = f["properties"]
        if (
            p["category"] == "drainage_channel"
            and not p.get("skip")
            and p.get("samples")
        ):
            xy = np.asarray(p["samples"])[:, 1:3] - [
                origin["easting"],
                origin["northing"],
            ]
            # With no surveyed width reserve 15 cm either side of the trough.
            yield sh.LineString(xy * [1, -1]).buffer((p.get("width_m") or 0.30) / 2)


def apron_gates(stage, areas):
    """Withhold routine verge furniture where the road forks or fans out."""
    origin = stage["coordinates"]["origin"]
    _require(origin["crs"] == "EPSG:6676", "Wrong apron origin")
    offset = np.array([origin["easting"], origin["northing"]])
    result = {}
    for i, side, _ in gate_points(stage):
        if side != "left":
            continue
        gate = stage["gates"][i]
        edges = np.array([gate["left"], gate["right"]])[:, [0, 2]]
        section = sh.LineString(edges * [1, -1] + offset)
        for area in areas:
            # A pair stays together. Include the entire setback search at
            # the entry and exit to avoid clipping a flared edge.
            if section.distance(area["bounds"]) <= SETBACKS[-1] + RADIUS:
                _require(i not in result, "Ambiguous marker apron")
                result[i] = area["id"]
    return result


def exclusions(stage):
    from touge import aprons

    cfg = (
        Path(__file__).resolve().parents[1] / "routes" / (stage["id"] + ".aprons.toml")
    )
    if not cfg.exists():
        return {}
    return apron_gates(stage, aprons.outlines(cfg)[2])


def plan(stage, grid, blocks, elevation, excluded=()):
    gates = [p for p in gate_points(stage) if p[0] not in excluded]
    _require(len(gates) > 0, "No roadside marker positions remain")
    edge = np.array([e for _, _, e in gates], dtype=float)
    start = edge[:, [0, 2]]
    axis = start - np.array([stage["centreline"][i] for i, _, _ in gates])[:, [0, 2]]
    width = np.linalg.norm(axis, axis=1)
    _require(np.all(width > 0), "Marker gate has zero width")
    axis /= width[:, None]
    xz = (start[:, None] + axis[:, None] * SETBACKS[None, :, None]).reshape(-1, 2)
    boundary = perimeter(grid)[:, [0, 2]]
    road = sh.Polygon(boundary)
    _require(road.is_valid and np.isfinite(xz).all(), "Invalid marker registration")
    sh.prepare(road)
    border = sh.linestrings(np.stack([boundary, np.roll(boundary, 1, axis=0)], axis=1))
    blocked = sh.intersects_xy(road, *xz.T) | (corridor_clearance(stage, xz) <= 0)
    points = sh.points(xz)
    for shapes in [border, list(blocks)]:
        hits, _ = sh.STRtree(shapes).query(points, predicate="dwithin", distance=RADIUS)
        blocked[hits] = True
    y = np.full(len(xz), np.nan)
    if not blocked.all():
        y[~blocked] = elevation(xz[~blocked])
    # Stay on the verge. Reject terrain gaps and large drops behind walls.
    valid = np.abs(y.reshape(len(gates), -1) - edge[:, 1:2]) <= 0.40
    posts = []
    for n, (gate, side, old) in enumerate(gates):
        choices = np.flatnonzero(valid[n])
        if not len(choices):
            raise ValueError(f"No unobstructed marker support at gate {gate} {side}")
        k = int(choices[0])
        i = n * len(SETBACKS) + k
        posts.append(
            {
                "gate": gate,
                "side": side,
                "edge": old,
                "offset_m": round(float(SETBACKS[k]), 3),
                "position": [xz[i, 0], y[i], xz[i, 1]],
            }
        )
    xyz = np.array([p["position"] for p in posts])
    angle = np.arange(8) * np.pi / 4
    ring = xyz[:, None, [0, 2]] + RADIUS * np.stack(
        [np.cos(angle), np.sin(angle)], axis=1
    )
    samples = elevation(ring.reshape(-1, 2)).reshape(-1, 8)
    # Keep the stock 30 cm of buried stem. Do not float over terrain gaps.
    _require(np.all(abs(samples - xyz[:, 1:2]) < 0.29), "Unsupported marker footprint")
    return posts


def survey_plan(prepared, survey, excluded=()):
    stage, doc, data = terrain_ir._read(prepared)
    meta = stage["validation"]
    raw = (survey / "scenery.geojson").read_bytes()
    _require(
        stage["id"] == survey.name
        and hashlib.sha256(raw).hexdigest() == meta["roadside"]["scenery_sha256"],
        "Stale marker scenery",
    )
    road, _ = terrain_ir._arrays(doc, data, 0, acr.CODE)
    terrain, faces = terrain_ir._arrays(doc, data, 1, terrain_ir.GRASS)
    n = (meta["gate_rows"][-1] + 1) * meta["columns"]
    _require(
        acr._position_digest(road[:n]) == meta["position_sha256"]
        and acr._position_digest(terrain) == meta["terrain"]["position_sha256"],
        "Stale marker surfaces",
    )
    return plan(
        stage,
        road[:n].reshape(-1, meta["columns"], 3),
        obstacles(stage, json.loads(raw)),
        lambda xz: heights(xz, terrain, faces),
        excluded,
    )


def adapt(text, posts, digest, omitted=()):
    """Patch the disposable vista builder's placement and independent checks."""
    rows = [[float(x) for x in (*p["edge"], *p["position"])] for p in posts]
    _require(
        bool(rows)
        and all(len(row) == 6 for row in rows)
        and len(rows) == len({tuple(row[:3]) for row in rows}),
        "Ambiguous marker anchors",
    )
    _require(
        len(digest) == 64 and all(c in "0123456789abcdef" for c in digest),
        "Invalid marker stage digest",
    )
    table = json.dumps(rows, allow_nan=False, separators=(",", ":"))
    field = f"""
    static readonly Dictionary<(double, double, double), double[]> TougeMarkers =
        System.Text.Json.JsonSerializer.Deserialize<double[][]>("{table}")!
            .ToDictionary(a => (a[0], a[1], a[2]), a => a[3..]);

    static void CheckTougeMarkers(StageBuild.Ir ir, bool enabled, double spacing)
    {{
        var hash = System.Security.Cryptography.SHA256.HashData(
            File.ReadAllBytes(Path.Combine(ir.Dir, "stage.json")));
        if (!enabled || spacing != 50 || Convert.ToHexStringLower(hash) != "{digest}")
            throw new InvalidDataException("Stale Touge marker plan");
    }}
"""
    fields = "const uint RfDefaultSubObject"
    placement = "var b = pl.ToUe(TougeMarkers[(edge[0],edge[1],edge[2])]);"
    if omitted:
        anchors = [tuple(map(float, p)) for p in omitted]
        _require(
            len(anchors) == len(set(anchors))
            and all(len(p) == 3 for p in anchors)
            and not set(anchors).intersection(tuple(r[:3]) for r in rows),
            "Ambiguous apron marker exclusions",
        )
        table = json.dumps(anchors, allow_nan=False, separators=(",", ":"))
        field += f"""
    static readonly HashSet<(double,double,double)> TougeOpenings =
        System.Text.Json.JsonSerializer.Deserialize<double[][]>("{table}")!
            .Select(a => (a[0],a[1],a[2])).ToHashSet();
"""
        placement = (
            "if (TougeOpenings.Contains((edge[0],edge[1],edge[2]))) continue; "
            + placement
        )
    spacing = "double spacing = PostSpacing(cfg, opt)"
    anchor = "var b = pl.ToUe(edge);"
    report = 'r["edge_posts"] = postCount;'
    edge_check = "if (opt.EdgePosts)\n            C(count == edges.Count"
    corridor = "if (soft)\n                    C(over == 0"
    # Keep stock position checks against the planned centres, tighten the
    # road probe to zero intrusion, and promote marker warnings to errors.
    for old, new, count in [
        (fields, field + "    " + fields, 1),
        (
            spacing,
            "CheckTougeMarkers(ir, opt.EdgePosts, PostSpacing(cfg, opt));\n        "
            + spacing,
            2,
        ),
        ('w = cfg.Num("markers", "post_width_m") * 100', f"w = {WIDTH * 100}", 1),
        (anchor, placement, 2),
        (report, report + f'\n        r["touge_post_width_m"] = {WIDTH};', 1),
        ('isPosts ? cfg.Num("markers", "post_width_m") * 75', "isPosts ? 0", 1),
        (
            corridor,
            """if (isPosts && (deepest > 0 || high != 0))
                    throw new InvalidDataException("Touge marker inside road corridor");
                """
            + corridor,
            1,
        ),
        (
            edge_check,
            """if (probe is null || count != TougeMarkers.Count || count != edges.Count
                || posts.Pos.Count != count * 20 || !(worst < 1))
            throw new InvalidDataException("Unverified Touge markers");
        """
            + edge_check,
            1,
        ),
        (
            "m on both gate edges (max offset",
            "m beside both edges (max error vs plan",
            1,
        ),
    ]:
        if text.count(old) != count:
            raise ValueError(f"Missing or ambiguous marker hook {old}")
        text = text.replace(old, new)
    return text


def prepare(builder, work, stage, survey, *, aprons=False):
    # The vista helper verifies the pinned Visuals.cs hash and creates a new
    # private source tree. All changes below stay inside this build directory.
    project = horizon_builder.prepare(builder, work)
    src = project.with_name("Visuals.cs")
    raw = (stage / "stage.json").read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    doc = json.loads(raw)
    reserved = exclusions(doc) if aprons else {}
    omitted = [p for i, _, p in gate_points(doc) if i in reserved]
    posts = survey_plan(stage, survey, reserved)
    code = adapt(src.read_text(encoding="utf-8"), posts, digest, omitted)
    src.write_text(code, encoding="utf-8")
    with (work / "touge-markers.json").open("x", encoding="utf-8") as out:
        json.dump(
            {
                "stage_sha256": digest,
                "width_m": WIDTH,
                "count": len(posts),
                "apron_gates": reserved,
                "posts": posts,
            },
            out,
            indent=2,
            allow_nan=False,
        )
    print(
        f"Planned {len(posts)} markers, width {WIDTH} m, max setback {max(p['offset_m'] for p in posts)} m"
    )
    return project


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("builder", type=Path)
    parser.add_argument("work", type=Path)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--survey", type=Path, required=True)
    args = parser.parse_args()
    private = prepare(args.builder, args.work, args.stage, args.survey)
    horizon_builder.publish_project(args.builder, args.work, private)
