"""Export the Touge-authored layers of a prepared stage for the local WebGL viewer.

Run from the checkout with uv run --frozen python integrations/stage_preview.py
.work/reviews/drive04/paths.json. Only the prepared IR and survey inputs are read.
"""

import argparse
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh
import trimesh
from PIL import Image
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from touge import acr, horizon, paint_ir, terrain_ir
from touge.acr import _require

# Only Touge-generated DDS files, never referenced object meshes or game textures.
STRIPS = {
    "touge_side_blocks": "wall",
    "touge_side_cap": "wall",
    "touge_side_curb": "wall",
    "touge_side_cable": "rail",
    "touge_side_post": "post",
    "touge_lake": "water",
}


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def local(xyz, elevation):
    """Stage IR east, absolute height, south -> survey-local east, north, up."""
    return np.asarray(xyz, float)[..., [0, 2, 1]] * [1, -1, 1] - [0, 0, elevation]


def packed(xyz, faces, uv=None):
    """Float32 position, normal, UV then uint32 element indices. Trim unused vertices."""
    _require(
        len(faces) > 0 and faces.min() >= 0 and faces.max() < len(xyz),
        "Invalid preview triangle index",
    )
    idx, reverse = np.unique(faces.ravel(), return_inverse=True)
    p = xyz[faces]
    cross = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    normals = np.zeros_like(xyz, dtype=float)
    for col in faces.T:
        np.add.at(normals, col, cross)
    n = normals[idx]
    lengths = np.linalg.norm(n, axis=1)
    _require(np.all(lengths > 0), "Degenerate preview normals")
    tex = np.zeros((len(idx), 2)) if uv is None else uv[idx]
    vertices = np.c_[xyz[idx], n / lengths[:, None], tex].astype("<f4")
    _require(np.isfinite(vertices).all(), "Non-finite preview attributes")
    return vertices, reverse.astype("<u4")


def strip_quads(spec, transform, elevation):
    """Registered double-sided strips, measured in template space before rotation."""
    line = np.asarray(spec["line"], float)
    h, repeat = spec["height_m"], spec["repeat_m"]
    _require(
        transform.get("matrix") is None and h > 0 and repeat > 0,
        "Unsupported stage strip",
    )
    delta = np.diff(line, axis=0)
    lengths = np.linalg.norm(delta, axis=1)
    _require((lengths > 0).all(), "Empty strip segment")
    u = np.r_[0, np.cumsum(lengths)] / repeat
    a, b = line[:-1], line[1:]
    drop = [0, h, 0]
    q = np.stack((a, b, b - drop, a - drop), axis=1).reshape(-1, 3)
    rotation = Rotation.from_quat(transform["rotation"])
    points = local(
        rotation.apply(q * transform["scale"]) + transform["position"], elevation
    )
    uv = np.stack(
        (np.c_[u[:-1], u[1:], u[1:], u[:-1]], np.tile([0, 0, 1, 1], (len(delta), 1))),
        axis=-1,
    ).reshape(-1, 2)
    return points, uv


def double_sided(parts):
    xyz = np.vstack([p for p, _ in parts])
    uv = np.vstack([t for _, t in parts])
    faces = (np.arange(0, len(xyz), 4)[:, None] + [0, 1, 2, 0, 2, 3]).reshape(-1, 3)
    return (
        np.tile(xyz, (2, 1)),
        np.vstack((faces, faces[:, ::-1] + len(xyz))),
        np.tile(uv, (2, 1)),
    )


def station_path(stage, survey):
    origin = survey["origin"]
    frame = stage["coordinates"]
    ref = frame["origin"]
    _require(
        frame["axes"] == "x east, y up, z south (metres)"
        and ref["crs"] == "EPSG:6676"
        and np.allclose(
            origin[:2], [ref["easting"], ref["northing"]], rtol=0, atol=1e-6
        ),
        "Preview frame mismatch",
    )
    path = survey["centerline"]
    if stage["id"].endswith("Reverse"):
        path = path[::-1]
    gates = stage["gates"]
    rows = stage["validation"]["gate_rows"]
    station = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path[:, :2], axis=0), axis=1))]
    _require(
        np.all(np.diff(station) > 0)
        and np.allclose(
            path[rows],
            local([g["crossing"] for g in gates], origin[2]),
            atol=1e-5,
            rtol=0,
        )
        and np.allclose(
            station[rows], [g["distance"] for g in gates], atol=1e-5, rtol=0
        ),
        "Survey and stage gates disagree",
    )
    start, end = stage["timing"][0], stage["timing"][-1]
    length = end["distance"] - start["distance"]
    _require(
        abs(length - stage["length_m"]) < 1e-5
        and length > 0
        and all(
            abs(station[rows[t["gate"]]] - t["distance"]) < 1e-5 for t in (start, end)
        ),
        "Stage clock mismatch",
    )
    return np.c_[station - start["distance"], path], length


def markers(stage, count, z0, angle):
    """Simple original white marker boxes at the pilot's gate spacing."""
    starts = []
    threshold = 0
    for gate in stage["gates"]:
        if gate["distance"] >= threshold:
            threshold = gate["distance"] + 50
            starts.extend([gate["left"], gate["right"]])
    _require(len(starts) == count, "Changed marker spacing")
    # Stage placement rotates the east/south axes before placing the boxes.
    box = trimesh.creation.box(extents=[0.3, 0.3, 1.5])
    offsets = Rotation.from_euler("z", -angle, degrees=True).apply(box.vertices) + [
        0,
        0,
        0.45,
    ]
    verts = np.vstack([pos + offsets for pos in local(starts, z0)])
    faces = np.vstack([box.faces + i * len(offsets) for i in range(count)])
    return verts, faces


def tree_points(prepared, scenery, instances, z0):
    features = {f["id"]: f["properties"] for f in scenery["features"]}
    trees = []
    for review in json.loads((prepared / "tree-review.json").read_bytes()):
        if review["status"] != "placed":
            continue
        p = features[review["id"]]
        pos = instances[review["instance"]]["transform"]["position"]
        _require(
            pos == review["position"] and p["category"] == "tree", "Stale tree review"
        )
        height = p["height_m"]
        radius = p["width_m"] / 2 if p["width_m"] else height * 0.22
        trees.append([*local(pos, z0), height, radius])
    return trees


def require_frame(widths, stage_id, scenery):
    observed = {
        f["properties"]["frame"]
        for f in scenery["features"]
        if "frame" in f["properties"]
    }
    _require(
        widths["project"] == stage_id.removesuffix("Reverse")
        and re.fullmatch("[0-9a-f]{20}", widths["frame"])
        and widths["overrides"]["frame"] == widths["frame"]
        and observed == {widths["frame"]},
        "Wrong width or scenery frame",
    )


def paint_preview_uv(road, paint, path):
    """Mark centre paint for a colour study. Never infer extra stripes on a new road."""
    used = np.unique(paint)
    d = cKDTree(path[:, 1:3]).query(road[used, :2])[0]
    uv = np.zeros((len(road), 2))
    if (d < 1.3).any() and (d > 2).any() and not ((1.3 <= d) & (d <= 2)).any():
        uv[used, 0] = d < 1.3
        if np.any(np.ptp(uv[paint, 0], axis=1) > 0):
            uv.fill(0)
    return uv


def marker_preview_uv(points):
    """Horizontal displacement from the axis of each eight-corner marker box."""
    groups = points[:, :2].reshape(-1, 8, 2)
    return (groups - groups.mean(axis=1, keepdims=True)).reshape(-1, 2)


def export(paths, output):
    paths, output = Path(paths), Path(output)
    base = paths.parent
    refs = json.loads(paths.read_bytes())
    prepared, report_path = (Path(refs[k]) for k in ("prepared", "report"))
    report = json.loads(report_path.read_bytes())
    stage, doc, data = terrain_ir._read(prepared)
    meta = stage["validation"]
    h = meta["horizon"]
    _require(stage["id"] == report["stage"], "Wrong preview report")
    visuals = report["cell"]["visuals"]
    paint_ir.verify_finish(report)
    widths = json.loads((base / "width.json").read_bytes())
    scenery = json.loads((base / "scenery.geojson").read_bytes())
    require_frame(widths, stage["id"], scenery)
    required = {"touge_lake"} | {
        "touge_side_" + role for role in meta["roadside"]["triangles"]
    }
    _require(required <= STRIPS.keys(), "Unknown preview material")
    hashes = {
        name: sha(base / name) for name in ("mesh.npz", "scenery.geojson", "width.json")
    }
    hashes["report"] = sha(report_path)
    for name in [
        "stage.json",
        "collision.glb",
        "tree-review.json",
        "render/vista.glb",
        "render/touge_vista.dds",
        *(f"render/{k}.dds" for k in sorted(required)),
    ]:
        hashes[name] = sha(prepared / name)
    _require(
        meta["trees"]["scenery_sha256"]
        == hashes["scenery.geojson"]
        == meta["roadside"]["scenery_sha256"],
        "Stale scenery",
    )
    _require(
        hashes["render/vista.glb"] == h["vista_sha256"]
        and hashes["render/touge_vista.dds"]
        == h["albedo_sha256"]
        == visuals["vista"]["albedo_sha256"]
        and hashes["render/touge_lake.dds"] == h["water_sha256"]
        and visuals["vista"]["uv"] == "TEXCOORD_0"
        and visuals["materials"][-1] == "MI_touge_vista",
        "Stale backdrop",
    )
    with np.load(base / "mesh.npz") as mesh:
        path, length = station_path(stage, mesh)
        origin = mesh["origin"]
        z0 = origin[2]
        grid = mesh["vertices"].reshape(len(path), -1, 3)
        if stage["id"].endswith("Reverse"):
            grid = grid[::-1, ::-1]
        _require(
            abs(mesh["station"][-1] - widths["rows"][-1]["s"]) < 0.001,
            "Stale width chainage",
        )
    road, asphalt = terrain_ir._arrays(doc, data, 0, acr.CODE)
    ground, grass = terrain_ir._arrays(doc, data, 1, terrain_ir.GRASS)
    pv, paint = terrain_ir._arrays(doc, data, 2, paint_ir.PAINT)
    _require(
        np.array_equal(road, pv)
        and np.array_equal(
            road[: grid.size // 3], acr._ir(grid.reshape(-1, 3), z0).astype("f4")
        )
        and acr._position_digest(road) == meta["paint"]["position_sha256"]
        and acr._position_digest(ground) == meta["terrain"]["position_sha256"],
        "Wrong survey, paint or terrain mesh",
    )
    paint_ir.verify_edges(np.vstack((asphalt, paint)), grid.shape[:2])
    _, start = terrain_ir._check_tin(
        road[: grid.size // 3].reshape(grid.shape),
        ground,
        grass,
        meta["terrain"]["outer_count"],
    )
    _require(
        report["baked"]["dr2_triangles_per_material"]
        == {
            acr.CODE: len(asphalt),
            terrain_ir.GRASS: len(grass),
            paint_ir.PAINT: len(paint),
        },
        "Wrong preview collision counts",
    )
    meshes = []
    output.mkdir(parents=True, exist_ok=True)

    def save(name, kind, xyz, faces, uv=None, color=None):
        v, idx = packed(xyz, faces, uv)
        file = name + ".bin"
        (output / file).write_bytes(v.tobytes() + idx.tobytes())
        entry = {
            "name": name,
            "kind": kind,
            "file": file,
            "vertices": len(v),
            "indices": len(idx),
            "sha256": sha(output / file),
        }
        if color:
            entry["color"] = color
        else:
            png = name + ".png"
            with Image.open(prepared / "render" / (name + ".dds")) as im:
                im.convert("RGB").save(output / png, compress_level=2)
            entry.update(texture=png, texture_sha256=sha(output / png))
        meshes.append(entry)

    road = local(road, z0)
    save("road", "road", road, asphalt, color="#555357")
    paint_uv = paint_preview_uv(road, paint, path)
    save("paint", "paint", road, paint, uv=paint_uv, color="#f6f4de")
    save("ground", "ground", local(ground, z0), grass, color="#818246")
    posts, triangles = markers(
        stage, visuals["edge_posts"], z0, report["placement"]["theta_deg"]
    )
    save(
        "markers",
        "post",
        posts,
        triangles,
        uv=marker_preview_uv(posts),
        color="#eeeeea",
    )
    vista = trimesh.load_scene(prepared / "render/vista.glb", process=False).geometry[
        "vista"
    ]
    rim = ground[start : start + h["rim_vertices"], [0, 2, 1]] * [1, -1, 1]
    xyz = local(vista.vertices, z0)
    horizon.validate_rim(vista.vertices[:, [0, 2, 1]] * [1, -1, 1], vista.faces, rim)
    # Select just the exterior, sharing every rim position with the survey.
    footprint = sh.Polygon(rim[:, :2])
    sh.prepare(footprint)
    mid = xyz[vista.faces, :2].mean(1)
    exterior = ~sh.contains_xy(footprint, *mid.T)
    uv = vista.visual.uv * [1, -1] + [0, 1]
    _require(
        len(vista.faces) == visuals["vista"]["source_triangles"]
        and np.allclose(
            uv,
            horizon.colour_uv(
                xyz[:, :2],
                np.mean([xyz[:, :2].min(0), xyz[:, :2].max(0)], axis=0),
                h["span_m"] / 2,
            ),
            rtol=0,
            atol=1e-7,
        ),
        "Backdrop registration mismatch",
    )
    save("touge_vista", "vista", xyz, vista.faces[exterior], uv)
    objects = stage["objects"]
    instances = {x["id"]: x for x in objects["instances"]}
    _require(len(instances) == len(objects["instances"]), "Duplicate instance ID")
    bands = defaultdict(list)
    for instance in instances.values():
        template = objects["templates"][instance["template"]]
        if "acr_strip" not in template:
            continue
        spec = template["acr_strip"]
        name = Path(spec["texture"]).stem
        _require(
            name in STRIPS and spec["texture"] == f"render/{name}.dds",
            "Unknown preview texture",
        )
        bands[name].append(strip_quads(spec, instance["transform"], z0))
    _require(bands.keys() == required, "Missing strip layer")
    for name, parts in sorted(bands.items()):
        vertices, faces, uv = double_sided(parts)
        asset = f"render/{name}.dds"
        _require(
            visuals["objects"]["strip:" + asset]
            == f"{len(faces)} triangles, {asset} through a MIC",
            "Unmatched preview strip count",
        )
        save(name, STRIPS[name], vertices, faces, uv)
    trees = tree_points(prepared, scenery, instances, z0)
    _require(len(trees) == meta["trees"]["statuses"]["placed"], "Tree count changed")
    index = {
        "frame": widths["frame"],
        "axes": "ENU",
        "origin": origin.tolist(),
        "length": length,
        "path": path.tolist(),
        "trees": trees,
        "centre_paint": bool(paint_uv[:, 0].any()),
        "meshes": meshes,
        "hashes": hashes,
        "sources": [
            s
            for s in stage["sources"]["attribution"]
            if "commons.wikimedia.org" not in s
        ],
        "notes": [
            "Survey-local metres, timed path station zero at the start gate.",
            "Browser materials approximate the road and near ground. Tree dimensions are canopy estimates.",
            "Original strips and textures. Regional surface trimmed to the shared survey rim before game placement.",
        ],
    }
    (output / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, allow_nan=False, separators=(",", ":")),
        encoding="utf8",
    )
    return index


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", type=Path)
    parser.add_argument(
        "--out", type=Path, default=Path("site/generated/stage-preview")
    )
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.out.parent) as scratch:
        result = export(args.paths, Path(scratch))
        args.out.mkdir(exist_ok=True)
        for file in sorted(
            Path(scratch).iterdir(), key=lambda p: p.name == "index.json"
        ):
            file.replace(args.out / file.name)
    print(
        result["frame"], len(result["meshes"]), "meshes,", len(result["trees"]), "trees"
    )
