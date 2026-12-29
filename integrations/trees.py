"""Turn resolved survey peaks into private, non-colliding Stage IR decorations."""

import hashlib
import json
import math
import re
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh
import trimesh
from scipy.spatial import cKDTree

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from touge import acr, scenery, terrain_ir
from touge.acr import _require
from touge.survey import FWD
from touge.terrain import perimeter


def _observations(folder, edits):
    """Use the resolved collection, including placement decisions and skipped IDs."""
    path = folder / "scenery.geojson"
    db = folder / "scenery.sqlite"
    message = f"Missing or stale scenery for {folder.name}. Run the scenery step again"
    _require(
        path.is_file() and db.is_file() and (folder / "cloud.npz").is_file(), message
    )
    for source in ("cloud.npz", "osm.geojson", "vegetation.geojson"):
        p = folder / source
        _require(
            not p.exists() or p.stat().st_mtime_ns <= path.stat().st_mtime_ns, message
        )
    collection = json.loads(path.read_bytes())
    patches = json.loads(edits.read_bytes()) if edits.is_file() else {}
    # Reconcile even a deleted override file. Skipped features are absent in GeoJSON.
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        saved = {
            k: json.loads(v) for k, v in conn.execute("SELECT id, patch FROM overrides")
        }
        _require(
            saved == patches and not collection.get("unmatched_overrides"), message
        )
        peaks = {
            uid: scenery.resolve(
                {
                    "id": uid,
                    "geometry": json.loads(geom),
                    "properties": json.loads(props),
                },
                saved.get(uid, {}),
            )
            for uid, geom, props in conn.execute(
                "SELECT id, geometry_wgs84, properties FROM detections WHERE id LIKE 'lp/peak/%'"
            )
        }
    resolved = {
        f["id"]: f for f in collection["features"] if f["id"].startswith("lp/peak/")
    }
    expected = {k: f for k, f in peaks.items() if not f["properties"].get("skip")}
    _require(set(expected) == set(resolved), message)
    for key, feature in expected.items():
        obj = resolved[key]
        _require(
            feature["properties"] == obj["properties"]
            and sh.geometry.shape(feature["geometry"]).equals_exact(
                sh.geometry.shape(obj["geometry"]), 0
            ),
            message,
        )
        peaks[key] = obj
    return [peaks[k] for k in sorted(peaks)]


def _heights(points, vertices, faces):
    """Barycentric interpolation on the actual rendered triangles in IR X,Z."""
    xyz = vertices[faces].astype(float)
    xz = xyz[:, :, [0, 2]]
    centres = xz.mean(axis=1)
    radius = np.linalg.norm(xz - centres[:, None], axis=2).max()
    nearby = cKDTree(centres).query_ball_point(points, radius + 1e-7)
    heights = np.full(len(points), np.nan)
    for i, indices in enumerate(nearby):
        if not indices:
            continue
        tri = xz[indices]
        rhs = points[i] - tri[:, 0]
        uv = np.linalg.solve(
            (tri[:, 1:] - tri[:, :1]).transpose(0, 2, 1), rhs[..., None]
        )[..., 0]
        weights = np.column_stack((1 - uv.sum(axis=1), uv))
        inside = (weights >= -1e-8).all(axis=1)
        if inside.any():
            z = (weights[inside] * xyz[indices][inside, :, 1]).sum(axis=1)
            _require(np.ptp(z) < 1e-4, "Conflicting terrain heights under canopy peak")
            heights[i] = z.mean()
    return heights


def _choice(p, assets):
    # Plantation and mixed temperate silhouettes are stand-ins. No species inference.
    kind = {
        "vegetation/plantation_tree": "conifer",
        "vegetation/tree": "broadleaf",
    }.get(p["asset"])
    if not kind:
        return None
    height, width = p["height_m"], p["width_m"]
    options = []
    for name in assets.MORE_PALETTES["temperate"][kind]:
        m = assets.MORE_TREES[name]
        scale = height / m.height
        if 0.55 <= scale <= 1.75 and m.tris <= 10000:
            mismatch = abs(math.log(scale))
            if width:
                mismatch += abs(math.log(width / ((m.hx + m.hy) * scale)))
            options.append((mismatch, name, m, scale))
    return min(options)[1:] if options else None


def _reason(p, ground, edge, gate, radius):
    if p.get("skip") or p["category"] != "tree":
        return "manual_exclusion"
    if p.get("source") != scenery.LIDAR or p.get("method") != "canopy_peak":
        return "not_canopy_peak"
    if radius is None:
        return "unsupported_asset_or_scale"
    if edge < radius + 1:
        return "pavement_clearance"
    # Pinned ServicePark.cs guarantees pad >= 50 m from every gate point.
    # Allow 5 m for the park's own props plus another metre for rounding.
    if gate + radius > 44:
        return "park_clearance"
    if not np.isfinite(ground):
        return "outside_terrain"
    if abs(ground - p["ground_z_m"]) > 3:
        return "ground_disagreement"
    return "placed"


def _proxy(mesh):
    """Local preview only. The builder needs one GLB prototype per template."""
    trunk = trimesh.creation.cylinder(radius=0.15, height=mesh.height * 0.4, sections=6)
    trunk.apply_translation([0, 0, mesh.height * 0.2])
    crown = trimesh.creation.cone(
        radius=min(mesh.hx, mesh.hy), height=mesh.height * 0.7, sections=8
    )
    crown.apply_translation([0, 0, mesh.height * 0.3])
    model = trimesh.util.concatenate([trunk, crown])
    model.apply_transform(
        trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0])
    )
    return model.vertices, model.vertex_normals, model.faces, "tree_proxy"


def _objects(stage, peaks, road, terrain, faces):
    from acr_map_generator.export import game_assets, ir_objects

    origin = stage["coordinates"]["origin"]
    _require(origin["crs"] == "EPSG:6676", "Expected EPSG:6676 survey coordinates")
    points = [sh.geometry.shape(f["geometry"]) for f in peaks]
    _require(all(q.geom_type == "Point" for q in points), "Expected point canopy peaks")
    lon, lat = np.asarray([(q.x, q.y) for q in points]).T
    east, north = FWD.transform(lon, lat, errcheck=True)
    xz = np.round(
        np.column_stack((east - origin["easting"], origin["northing"] - north)), 3
    )
    heights = _heights(xz, terrain, faces)
    gates = np.asarray(
        [g[k] for g in stage["gates"] for k in ("crossing", "left", "right")]
    )
    gate = cKDTree(gates[:, [0, 2]]).query(xz)[0]
    edge = sh.distance(road, sh.points(xz))
    instances, templates, meshes, review = [], {}, {}, []
    for i, f in enumerate(peaks):
        p = f["properties"]
        choice = _choice(p, game_assets) if p.get("height_m") else None
        radius = None
        if choice:
            name, mesh, scale = choice
            radius = max(math.hypot(mesh.hx, mesh.hy) * scale, (p["width_m"] or 0) / 2)
        reason = _reason(p, heights[i], edge[i], gate[i], radius)
        record = {
            "id": f["id"],
            "status": reason,
            "confidence": p["confidence"],
            "override": p["override"],
        }
        review.append(record)
        if reason != "placed":
            continue
        tpl = "acrmg_decor_" + name.lower()
        if tpl not in templates:
            meshes[tpl] = _proxy(mesh)
            templates[tpl] = ir_objects.template(
                tpl,
                "Touge canopy peak",
                [],
                ir_objects.game_mesh(mesh.path),
                decor=True,
            )
        digest = hashlib.sha256(f["id"].encode()).hexdigest()
        angle = p["heading_deg"]
        yaw = (
            math.radians(90 - angle)
            if angle is not None
            else 2 * math.pi * int(digest[:8], 16) / 2**32
        )
        uid = "tree_" + digest[:16]
        pos = [float(xz[i, 0]), round(float(heights[i]) - 0.1, 3), float(xz[i, 1])]
        instances.append(
            {
                "id": uid,
                "template": tpl,
                "kind": "basic",
                "tag": None,
                "transform": {
                    "position": pos,
                    "rotation": ir_objects.yaw_quat(yaw),
                    "scale": [scale] * 3,
                    "matrix": None,
                },
            }
        )
        record.update(
            instance=uid,
            template=tpl,
            position=pos,
            clearance_m=round(edge[i] - radius, 3),
        )
        for credit in p["attribution"].split(" | "):
            if credit not in stage["sources"]["attribution"]:
                stage["sources"]["attribution"].append(credit)
    if instances:
        stage["objects"] = {
            "sources": {"producer": "Touge LiDAR canopy candidates"},
            "corridor_m": 44,
            "instances_total": len(instances),
            "instances_in_corridor": len(instances),
            "render": {
                "file": "render/objects.glb",
                "materials": None,
                "prototypes": len(meshes),
                "triangles": sum(len(v[2]) for v in meshes.values()),
            },
            "templates": templates,
            "instances": instances,
            "scenery": {
                "trees": len(instances),
                "tree_colliders": 0,
                "by_reference": True,
            },
        }
    return meshes, review


def add_trees(stage_dir: Path, folder: Path) -> dict:
    """Run after paint, on the private prepared IR. Leave collision bytes untouched."""
    from acr_map_generator.export import gltf

    stage, doc, data = terrain_ir._read(stage_dir)
    _require(
        stage["id"] in (folder.name, folder.name + "Reverse"),
        "Scenery belongs to another route",
    )
    output = stage_dir / "render" / "objects.glb"
    _require(
        stage.get("objects") is None and not output.exists(),
        "Existing IR objects would be overwritten",
    )
    edits = (
        Path(__file__).resolve().parents[1]
        / "routes"
        / (folder.name + ".overrides.json")
    )
    peaks = _observations(folder, edits)
    meshes, review = {}, []
    if peaks:
        settings = (
            Path(gltf.__file__).resolve().parents[3]
            / "builder"
            / "config"
            / "visuals.toml"
        )
        config = settings.read_text(encoding="utf8").split("[objects]", 1)[1]
        for option in ("game_mesh_by_reference", "decor"):
            _require(
                re.search(rf"^{option}\s*=\s*true\b", config, re.MULTILINE),
                f"Builder needs {option}",
            )
        meta = stage["validation"]
        vertices, _ = terrain_ir._arrays(doc, data, 0, acr.CODE)
        terrain, faces = terrain_ir._arrays(doc, data, 1, terrain_ir.GRASS)
        _require(
            acr._position_digest(terrain) == meta["terrain"]["position_sha256"],
            "Stale tree terrain",
        )
        count = (meta["gate_rows"][-1] + 1) * meta["columns"]
        _require(
            acr._position_digest(vertices[:count]) == meta["position_sha256"],
            "Stale tree road",
        )
        grid = vertices[:count].reshape(-1, meta["columns"], 3)
        road = sh.Polygon(perimeter(grid)[:, [0, 2]])
        _require(road.is_valid, "Invalid road boundary")
        meshes, review = _objects(stage, peaks, road, terrain, faces)
    summary = dict(Counter(r["status"] for r in review))
    stage["validation"]["trees"] = {
        "candidates": len(peaks),
        "statuses": summary,
        "scenery_sha256": hashlib.sha256(
            (folder / "scenery.geojson").read_bytes()
        ).hexdigest(),
    }
    with TemporaryDirectory(dir=stage_dir) as temp:
        tmp = Path(temp)
        for name, value in (("stage.json", stage), ("tree-review.json", review)):
            (tmp / name).write_text(
                json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2),
                encoding="utf8",
            )
        if meshes:
            gltf.write_glb_meshes(tmp / "objects.glb", meshes)
            output.parent.mkdir(exist_ok=True)
            (tmp / "objects.glb").replace(output)
        for name in ("tree-review.json", "stage.json"):
            (tmp / name).replace(stage_dir / name)
    return stage["validation"]["trees"]


def verify_trees(stage, report):
    """Reject missing, copied or colliding trees in an additive build report."""
    _require(report["stage"] == stage["id"], "Wrong stage for tree verification")
    from integrations import minami_receipt

    minami = minami_receipt.verify_group(stage, report)
    n = stage["validation"]["trees"]["statuses"].get("placed", 0)
    objects = stage["objects"] or {}
    # Strip templates have independent checks in the water and roadside adapters.
    strips = {
        key for key, tpl in objects.get("templates", {}).items() if "acr_strip" in tpl
    }
    cover = {}
    if "native_cover" in stage["validation"]:
        if __package__:
            from .visual_native_check import verify_cover, verify_stand
        else:
            from visual_native_check import verify_cover, verify_stand

        cover = verify_cover(stage, report)
        _require(n > 0, "Ground cover needs a verified tree baseline")
        n += verify_stand(stage)
        n += minami
        strips.update(stage["validation"]["native_cover"]["templates"])
    else:
        _require(
            "native_canopy" not in stage["validation"],
            "Canopy infill requires a verified planting plan",
        )
    expected = Counter(
        x["template"]
        for x in objects.get("instances", [])
        if x["template"] not in strips
    )
    if not n:
        _require(
            not expected and not set(objects.get("templates", {})) - strips,
            "Unexpected objects without tree placements",
        )
        return {"by_reference": 0}
    _require(sum(expected.values()) == n, "Wrong tree total")
    for key, tpl in objects["templates"].items():
        if key in strips:
            continue
        _require(
            tpl["decor"] and not any(b["shapes"] for b in tpl["bodies"]),
            "Tree collision enabled",
        )
    actual = report["cell"]["visuals"]["objects"]
    _require(
        actual.get("decor_export_bytes") == 0, "Tree geometry copied or unreported"
    )
    _require(
        actual.get("decor_instances") == n + cover.get("by_reference", 0),
        "Tree placement count mismatch",
    )
    for tpl, count in expected.items():
        description = actual.get("decor_templates", {}).get(tpl, "")
        _require(
            f" {count} drawn ({count} by reference)" in description,
            "Missing tree references for " + tpl,
        )
    summary = {"by_reference": n, "templates": len(expected), "copied_bytes": 0}
    if cover:
        summary["native_cover"] = cover
    if minami:
        summary["minami_trees"] = minami
    return summary


if __name__ == "__main__":
    prepared, report = map(Path, sys.argv[1:])
    print(
        "Trees",
        verify_trees(
            json.loads((prepared / "stage.json").read_bytes()),
            json.loads(report.read_bytes()),
        ),
    )
