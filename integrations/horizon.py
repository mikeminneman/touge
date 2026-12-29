"""Prepare visual terrain and a survey-registered lake for the pinned builder."""

import argparse
import hashlib
import json
import tomllib
from pathlib import Path

import numpy as np
import shapely as sh
from PIL import Image
from scipy.ndimage import gaussian_filter
from scipy.spatial import cKDTree

from touge import acr, horizon, terrain_ir, visual, visual_relief
from touge.acr import _require

TEXTURE = "render/touge_lake.dds"
VISTA = "render/vista.glb"
ALBEDO = "render/touge_vista.dds"


def ripples():
    """An original, repeatable diffuse approximate lake colour with wind streaks."""
    rng = np.random.default_rng(723)

    def noise(scale):
        field = gaussian_filter(rng.normal(size=(256, 256)), scale, mode="wrap")
        return field / field.std()

    lighting = 5 * noise((1, 11)) + 3 * noise((4, 24)) + 2 * noise((0.6, 3))
    return np.clip([49, 96, 123] + lighting[:, :, None], 0, 255).astype("u1")


def water_transforms(lake, level, anchor):
    """Rotate the supported double-sided ribbon plane into the east/north plane."""
    x, y, z = map(float, anchor)
    for i, (x0, x1, bottom, height) in enumerate(horizon.water_slabs(lake)):
        yield (
            f"touge_lake_{i:04d}",
            {
                "texture": TEXTURE,
                "height_m": height,
                "repeat_m": 96,
                "line": [[p - x, -bottom - z, y - level] for p in (x0, x1)],
            },
            {
                "position": [x, y, z],
                "rotation": [2**-0.5, 0, 0, 2**-0.5],
                "scale": [1, 1, 1],
                "matrix": None,
            },
        )


def add_water(stage, folder, lake, level):
    from acr_map_generator.export import dds, ir_objects

    objects = stage.get("objects")
    if not objects:
        from roadside import ensure_objects

        objects = ensure_objects(stage, folder)
    # A local stage pivot keeps the float precision of shoreline coordinates
    # and is outside the service-park blend by the builder's gate clearance.
    pivot = min(
        (g["crossing"] for g in stage["gates"]), key=lambda pt: pt[0] ** 2 + pt[2] ** 2
    )
    dds.write_bc1_dds(folder / TEXTURE, ripples())
    count = 0
    for key, spec, transform in water_transforms(lake, level, pivot):
        _require(key not in objects["templates"], "Lake already prepared")
        objects["templates"][key] = {
            **ir_objects.template(key, "Touge lake surface", [], None, decor=True),
            "acr_strip": spec,
        }
        objects["instances"].append(
            {
                "id": key,
                "template": key,
                "kind": "basic",
                "tag": None,
                "transform": transform,
            }
        )
        count += 1
    _require(count > 0, "Empty lake")
    return count


def boundary(stage, doc, data):
    info = stage["validation"]
    specs = info["terrain"]
    ground, _ = terrain_ir._arrays(doc, data, 1, terrain_ir.GRASS)
    _require(
        specs["kind"] == "tin"
        and acr._position_digest(ground) == specs["position_sha256"],
        "Horizon requires the original surveyed terrain",
    )
    n = 2 * (info["gate_rows"][-1] + 1 + info["columns"]) - 4
    return ground[n : n + specs["outer_count"], [0, 2, 1]] * [1, -1, 1]


def add_horizon(
    target: Path,
    folder: Path,
    *,
    profile="source",
    relief="off",
    sheets=None,
    canopy_shade=False,
):
    """The presence of a route lake file opts this stage into regional scenery."""
    root = Path(__file__).resolve().parents[1]
    from touge.project import region_path

    source = region_path(root / "routes" / folder.name, ".lake.geojson")
    if canopy_shade:
        _require(
            sheets is not None and profile == "balanced" and relief != "off",
            "Canopy shade requires a registered balanced foothill scene and relief",
        )
    if not source.is_file():
        _require(
            profile == "source" and relief == "off" and sheets is None,
            "Ridge trial needs regional scenery",
        )
        return {"enabled": False}
    from acr_map_generator.export import dds, gltf

    from touge import satellite

    stage, doc, data = terrain_ir._read(target)
    _require(
        stage["id"] in (folder.name, folder.name + "Reverse"), "Wrong horizon project"
    )
    _require(
        not (target / VISTA).exists()
        and not (target / ALBEDO).exists()
        and not (target / TEXTURE).exists()
        and not any(r.get("kind") == "vista" for r in stage["render"]),
        "Existing horizon",
    )
    coord = stage["coordinates"]["origin"]
    _require(coord["crs"] == "EPSG:6676", "Expected JGD2011 Zone VIII survey frame")
    origin = np.array([coord["easting"], coord["northing"]])
    rim = boundary(stage, doc, data)
    lake, level, fields = horizon.read_lake(source, origin)
    config = root / "routes" / (folder.name + ".toml")
    settings = (
        tomllib.loads(config.read_text(encoding="utf8")) if config.exists() else {}
    )
    survey_band = None
    if sheets is not None:
        from touge import foothills

        _require(
            settings.get("stage", {}).get("terrain_profile") == "long",
            "Foothills require a long survey",
        )
        survey_band, reserved = foothills.load(folder, sheets, rim, origin)
    positions, faces, stats = horizon.build(
        rim,
        origin,
        lambda p: horizon.regional_heights(root / ".work/relief", p),
        lake,
        level,
        extent=settings.get("stage", {}).get("vista_extent_m", 12288),
        survey_band=survey_band,
    )
    if survey_band is not None:
        stats["foothills"]["reserved"] = foothills.check_surface(
            positions, faces, rim, reserved
        )
        del survey_band, reserved
    (target / "render").mkdir(exist_ok=True)
    sampler = satellite.load(folder.name, root)
    if sheets is not None:
        _require(sampler is not None, "Foothills need a registered satellite source")
    if profile != "source":
        _require(sampler is not None, "Ridge trial needs a reviewed satellite source")
        stats["ridge_profile"] = profile
    uv, rgb = horizon.colour_layer(
        positions,
        faces,
        rim,
        lake,
        sampler=sampler
        if profile == "source"
        else lambda xy: visual.ridge(sampler(xy)),
        origin=origin,
        narrow_edge=sheets is not None,
    )
    if relief != "off":
        manifest = config.with_suffix(".relief.json")
        _require(
            sampler is not None and manifest.is_file(),
            "Relief needs a reviewed route manifest",
        )
        positions, faces, uv, rgb, extra = visual_relief.prepare(
            positions,
            faces,
            origin,
            rgb,
            sampler,
            relief,
            json.loads(manifest.read_bytes()),
            root / ".work/relief",
            root / "data/raw/sentinel",
            graded=profile != "source",
            core_tiles=stats["source_tiles"],
        )
        horizon.validate_rim(positions, faces, rim)
        stats["relief"] = extra
        stats["triangles"] = len(faces)
        stats["source_tiles"].update(extra["tiles"])
    # ENU -> IR east, up, south is a proper rotation.
    ir = (positions[:, [0, 2, 1]] * [1, 1, -1]).astype("<f4")
    center = np.array(stage["road_line"])[:, [0, 2]]
    nearest = cKDTree(center).query(ir[:, [0, 2]])[0].min()
    _require(nearest >= 50, "Horizon too close to the centreline")
    rgb = visual.atlas(rgb, profile)
    if canopy_shade:
        from touge import grove, project, understory

        register = config.with_suffix(".grove.toml")
        cfg = grove.read_config(register)
        rgb, note = understory.shade(
            rgb, origin, stats["relief"], rim, lake, cfg["box"], grove.read_grid(cfg)
        )
        stats["canopy_shade"] = {
            **note,
            "settings_sha256": project.sha(register),
            "sheets": cfg["sheets"],
        }
    gltf.write_glb(target / VISTA, ir, None, uv, {"vista": faces}, mesh_name="vista")
    dds.write_bc1_dds(target / ALBEDO, rgb)
    with Image.open(target / ALBEDO) as texture:
        decoded = np.asarray(texture.convert("RGB"))
        overview = (
            visual_relief.overview(decoded, stats["relief"])
            if relief != "off"
            else horizon.atlas_overview(decoded, stats["span_m"] / 2)
        )
        overview.save((target / ALBEDO).with_suffix(".png"))
    water = add_water(stage, target, lake, level)
    stage["render"].append(
        {
            "file": VISTA,
            "kind": "vista",
            "source": CREDIT_TEXT,
            "nodes": 1,
            "materials": None,
            "corridor_m": None,
            "triangles": len(faces),
            "winding_matches_normals": None,
            "bounds": {
                "min": ir.min(axis=0).round(3).tolist(),
                "max": ir.max(axis=0).round(3).tolist(),
            },
            "nearest_vertex_to_route_m": round(float(nearest), 2),
        }
    )
    stats.update(
        {
            "vista_sha256": hashlib.sha256((target / VISTA).read_bytes()).hexdigest(),
            "albedo_sha256": hashlib.sha256((target / ALBEDO).read_bytes()).hexdigest(),
            "atlas_bounds_en_m": [
                *(positions[:, :2].min(axis=0) + origin),
                *(positions[:, :2].max(axis=0) + origin),
            ],
            "atlas_source": "satellite" if sampler is not None else "procedural",
            "lake_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "water_sha256": hashlib.sha256((target / TEXTURE).read_bytes()).hexdigest(),
            "nearest_m": round(float(nearest), 2),
            "lake_area_km2": round(lake.area / 1e6, 4),
            "lake_level_m": level,
            "water_strips": water,
        }
    )
    if sampler is not None:
        _require(
            isinstance(sampler.credit, str) and sampler.credit,
            "Missing satellite credit",
        )
        stats["satellite"] = getattr(sampler, "metadata", {})
        if sampler.credit not in stage["sources"]["attribution"]:
            stage["sources"]["attribution"].append(sampler.credit)
    for credit in [
        horizon.CREDIT,
        fields["attribution"] + " · " + fields["source"] + " · " + fields["license"],
    ]:
        if credit not in stage["sources"]["attribution"]:
            stage["sources"]["attribution"].append(credit)
    stage["validation"]["horizon"] = stats
    (target / "stage.json").write_text(
        json.dumps(stage, ensure_ascii=False, allow_nan=False, indent=2),
        encoding="utf8",
    )
    return {
        k: v
        for k, v in stats.items()
        if k != "source_tiles" and not k.endswith("sha256")
    }


CREDIT_TEXT = (
    "Touge regional terrain from Mapzen Terrain Tiles and OpenStreetMap lake outline"
)


def verify(stage, report):
    _require(report["stage"] == stage["id"], "Wrong horizon report")
    stats = stage["validation"].get("horizon")
    if not stats:
        return {"enabled": False}
    visuals = report["cell"]["visuals"]
    vista = visuals.get("vista", {})
    _require(
        report["options"].get("visuals_vista") is True
        and vista.get("source_triangles") == stats["triangles"]
        and vista.get("triangles", 0) > 0
        and vista.get("nearest_to_centreline_m", 0) >= 50,
        "Missing or inconsistent horizon",
    )
    _require(
        vista["triangles"] + vista.get("dropped_under_ground", 0) == stats["triangles"],
        "Unaccounted horizon faces",
    )
    materials = visuals.get("materials", [])
    _require(
        bool(stats.get("albedo_sha256"))
        and vista.get("albedo_sha256") == stats["albedo_sha256"]
        and vista.get("uv") == "TEXCOORD_0"
        and materials[-1:] == ["MI_touge_vista"]
        and "MI_Terrain9MatBlend1001" not in materials,
        "Missing, stale or host-projected vista texture",
    )
    expected = 4 * stats["water_strips"]
    actual = visuals.get("objects", {}).get(f"strip:{TEXTURE}", "")
    _require(
        actual == f"{expected} triangles, {TEXTURE} through a MIC",
        "Missing or untextured lake",
    )
    return {
        "vista_triangles": vista["triangles"],
        "lake_triangles": expected,
        "level_m": stats["lake_level_m"],
        "atlas_source": stats["atlas_source"],
    }


def cover_estimate(plan, faces, n):
    """Estimate the pinned builder's 1 m cover raster in horizontal UE cm.

    The surveyed outer ring is the first n vertices. This intentionally assumes a
    filled survey inside it. The report must corroborate both counts independently.
    """
    footprint = sh.Polygon(plan[:n])
    sh.prepare(footprint)

    def covered(p):
        centres = np.floor(p.astype(float) / 100) * 100 + 50
        return sh.contains_xy(footprint, *centres.T)

    mask = covered(plan)
    eligible = mask[faces].all(axis=1)
    dropped = np.zeros(len(faces), dtype=bool)
    for i in np.flatnonzero(eligible):
        p = plan[faces[i]]
        # Test barycentric samples no more than 3 m apart. A convex-hull
        # shortcut would wrongly discard small hollows in the surveyed rim.
        longest = np.linalg.norm(p - np.roll(p, 1, axis=0), axis=1).max()
        steps = max(1, int(np.ceil(float(longest) / 300)))
        row, col = np.tril_indices(steps + 1)
        weights = np.c_[steps - row, col, row - col].astype("f4")
        dropped[i] = covered(weights @ p / steps).all()
    missing = sh.difference(sh.polygons(plan[faces[dropped]]), footprint)
    return {
        "dropped_under_ground": int(dropped.sum()),
        "vertices_sunk_under_ground": int(mask[np.unique(faces[~dropped])].sum()),
        "rim_vertices_sunk": int(mask[:n].sum()),
        "uncovered_m2": float(sh.area(missing).sum() / 10000),
    }


def validate_cover(results, counts):
    for key in ("dropped_under_ground", "vertices_sunk_under_ground"):
        _require(results[key] == counts[key], f"Unconfirmed cover estimate for {key}")
    _require(results["uncovered_m2"] < 1e-6, "Culling extends beyond surveyed ground")


def uv_error(xy, uv, faces, center, extent, relief=None):
    """Simulate half-float UV storage followed by linear interpolation per face."""
    p = xy[faces]
    ab, ac = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
    up = ab[:, 0] * ac[:, 1] > ab[:, 1] * ac[:, 0]
    rel = p[up].mean(axis=1) - center
    q = uv.astype("f2").astype(float)[faces[up]].mean(axis=1)
    plotted = (
        visual_relief.offsets(q, relief) if relief else horizon.atlas_offset(q, extent)
    ) * [1, -1]
    error = np.linalg.norm(plotted - rel, axis=1)
    distance = np.max(np.abs(rel), axis=1)
    bins = [(0, 512), (512, 1024), (1024, 4096), (4096, int(extent))]
    if relief:
        bins.append(
            (int(extent), int(extent + max(relief["west_m"], relief["north_m"])))
        )
    return {
        f"{lo}-{hi}": round(float(np.percentile(error[mask], 95)), 3)
        for lo, hi in bins
        if np.any(mask := (distance > lo) & (distance <= hi))
    }


def check_cover(target, report):
    """Diagnostic only, independent of packaging and the sightline model."""
    import trimesh

    stage, doc, data = terrain_ir._read(target)
    verify(stage, report)
    metadata = stage["validation"]["horizon"]
    _require(
        hashlib.sha256((target / VISTA).read_bytes()).hexdigest()
        == metadata["vista_sha256"]
        and hashlib.sha256((target / ALBEDO).read_bytes()).hexdigest()
        == metadata["albedo_sha256"],
        "Stale terrain or colour layer",
    )
    rim = boundary(stage, doc, data)
    vista = trimesh.load_scene(target / VISTA, process=False).geometry["vista"]
    horizon.validate_rim(vista.vertices[:, [0, 2, 1]] * [1, -1, 1], vista.faces, rim)
    # trimesh uses a bottom-up V axis when importing a glTF material.
    xy = vista.vertices[:, [0, 2]] * [1, -1]
    relief = metadata.get("relief")
    center = (
        np.array(relief["center_en_m"])
        if relief
        else (xy.min(axis=0) + xy.max(axis=0)) / 2
    )
    expected = (
        visual_relief.uv(xy, relief)
        if relief
        else horizon.colour_uv(xy, center, metadata["span_m"] / 2)
    )
    _require(
        np.allclose(vista.visual.uv * [1, -1] + [0, 1], expected, atol=1e-7, rtol=0),
        "Misregistered terrain colour",
    )
    p = report["placement"]
    angle = np.deg2rad(p["theta_deg"])
    c, s = np.cos(angle), np.sin(angle)
    relative = vista.vertices[:, [0, 2]] - [p["cx"], p["cz"]]
    world = relative @ np.array([[c, -s], [s, c]]) + [p["tx"], p["tz"]]
    plan = (100 * world).astype("f4")
    if report["cell"]["visuals"].get("touge_surface_sha256"):
        if __package__:
            from .visual_cover import compact_cover
        else:
            from visual_cover import compact_cover

        results = compact_cover(target, report, plan, vista.faces, len(rim))
    else:
        results = cover_estimate(plan, vista.faces, len(rim))
    validate_cover(results, report["cell"]["visuals"]["vista"])
    results["half_uv_error_m_p95"] = uv_error(
        xy, expected, vista.faces, center, metadata["span_m"] / 2, relief
    )
    return results


def bearing(xy):
    """Clockwise grid azimuth from north, in degrees."""
    return np.mod(np.degrees(np.arctan2(xy[..., 0], xy[..., 1])), 360)


def sample_views(eye, forward, water, level, near, far):
    """Trace to water above the two unmodified triangle meshes. No foliage."""
    heading = bearing(forward)
    diff = water - eye[:2]
    length = np.linalg.norm(diff, axis=1)
    bearing_to_target = bearing(diff)
    right = (bearing_to_target - heading + 180) % 360 - 180
    d = np.r_[1:100:1, 100:401:2, 405 : length.max() : 8]
    pos = eye[:2] + diff[:, None, :] / length[:, None, None] * d[None, :, None]
    x, y = pos.transpose(2, 0, 1)
    near_mask = d < 401
    ground = far(x, y).filled(-np.inf)
    ground[:, near_mask] = np.maximum(
        ground[:, near_mask], near(x[:, near_mask], y[:, near_mask]).filled(-np.inf)
    )
    altitude = eye[2] + ((level - eye[2]) / length)[:, None] * d
    visible = ((altitude > ground) | (d >= length[:, None])).all(axis=1)
    return {
        "heading_deg": round(float(heading), 2),
        "targets": [
            {
                "east": round(float(water[i, 0]), 1),
                "north": round(float(water[i, 1]), 1),
                "bearing_deg": round(float(bearing_to_target[i]), 2),
                "right_deg": round(float(right[i]), 2),
                "range_m": round(float(length[i]), 1),
            }
            for i in np.flatnonzero(visible)
        ],
    }


def sightlines(target):
    """Estimate bare-terrain openings at 10 m intervals from the prepared Stage IR."""
    import trimesh
    from matplotlib import tri

    from touge.project import region_path

    stage, doc, data = terrain_ir._read(target)
    metadata = stage["validation"]["horizon"]
    name = stage["id"].removesuffix("Reverse")
    _require(
        name and Path(name).name == name and name not in (".", ".."),
        "Invalid stage name",
    )
    source = region_path(
        Path(__file__).resolve().parents[1] / "routes" / name, ".lake.geojson"
    )
    _require(
        hashlib.sha256(source.read_bytes()).hexdigest() == metadata["lake_sha256"]
        and hashlib.sha256((target / VISTA).read_bytes()).hexdigest()
        == metadata["vista_sha256"],
        "Stale lake or terrain layer",
    )

    def project(v):
        return np.asarray(v)[:, [0, 2, 1]] * [1, -1, 1]

    def interpolate(v, f):
        points = project(v)
        p = points[f, :2]
        ab, ac = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
        up = ab[:, 0] * ac[:, 1] > ab[:, 1] * ac[:, 0]
        tin = tri.Triangulation(*points[:, :2].T, triangles=f[up])
        return tri.LinearTriInterpolator(tin, points[:, 2])

    near = interpolate(*terrain_ir._arrays(doc, data, 1, terrain_ir.GRASS))
    vista = trimesh.load_scene(target / VISTA, process=False).geometry["vista"]
    far = interpolate(vista.vertices, vista.faces)
    origin = np.array(
        [stage["coordinates"]["origin"][k] for k in ("easting", "northing")]
    )
    lake, level, _ = horizon.read_lake(source, origin)
    low, high = np.array(lake.bounds).reshape(2, 2) + origin
    xx, yy = np.meshgrid(
        *(
            np.arange(np.ceil(lo / 180) * 180, hi, 180)
            for lo, hi in zip(low, high, strict=True)
        )
    )
    water = np.c_[xx.ravel(), yy.ravel()] - origin
    water = water[sh.contains_xy(lake, *water.T)]
    _require(len(water) > 0, "No lake targets on 180 m grid")
    path = project(np.array(stage["road_line"]))
    distances = np.r_[
        0, np.cumsum(np.linalg.norm(np.diff(path[:, :2], axis=0), axis=1))
    ]
    views = []
    for station in np.arange(0, int(distances[-1]), 10):
        i = np.searchsorted(distances, station)
        eye = path[i] + [0, 0, 1.2]
        fwd = path[min(len(path) - 1, i + 4), :2] - path[max(0, i - 4), :2]
        opening = sample_views(eye, fwd, water, level, near, far)
        views.append({"station_m": round(float(distances[i]), 2), **opening})
    return {
        "target_count": len(water),
        "timing_start": stage["timing"][0]["distance"],
        "origin": origin.tolist(),
        "views": views,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("prepared", type=Path)
    p.add_argument("report", type=Path, nargs="?")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument(
        "--sightlines",
        action="store_true",
        help="Print approximate bare-terrain visibility to local lake samples",
    )
    mode.add_argument(
        "--cover-check",
        action="store_true",
        help="Check the estimated footprint of culled faces against a private report",
    )
    args = p.parse_args()
    if args.sightlines:
        print(json.dumps(sightlines(args.prepared), indent=2, allow_nan=False))
        raise SystemExit
    if not args.report:
        p.error("Provide a builder report or --sightlines")
    if args.cover_check:
        result = check_cover(args.prepared, json.loads(args.report.read_bytes()))
        print(json.dumps(result, indent=2, allow_nan=False))
        raise SystemExit
    print(
        "Horizon",
        verify(
            json.loads((args.prepared / "stage.json").read_bytes()),
            json.loads(args.report.read_bytes()),
        ),
    )
