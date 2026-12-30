"""Road-only DTM projects. The guide supplies XY, the terrain supplies centre Z."""

import json
import math
import re
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh
from pyproj import Transformer
from pyproj.exceptions import ProjError

from . import acr, project, road, survey
from .dtm import open_dtm


def guide(path, raster):
    """Accept QGIS single-feature exports, including a named, matching metre grid."""
    doc = json.loads(path.read_text(encoding="utf-8-sig"))
    error = "Export exactly one open, non-crossing LineString in route.geojson"
    if not isinstance(doc, dict) or not doc.get("type"):
        raise ValueError(error)
    crs = doc.get("crs")
    if doc.get("type") == "FeatureCollection":
        features = doc.get("features")
        if not isinstance(features, list) or len(features) != 1:
            raise ValueError(error)
        doc = features[0]
    if isinstance(doc, dict) and doc.get("type") == "Feature":
        doc = doc.get("geometry")
    if not isinstance(doc, dict) or doc.get("type") != "LineString":
        raise ValueError(error)
    xy = np.asarray(doc.get("coordinates"))
    if (
        xy.ndim != 2
        or xy.shape[0] < 2
        or xy.shape[1] not in (2, 3)
        or xy.dtype.kind not in "iuf"
        or not np.isfinite(xy).all()
    ):
        raise ValueError(error)
    xy = xy[:, :2]
    if crs is None:
        name = "EPSG:4326"
    elif (
        isinstance(crs, dict)
        and crs.get("type") == "name"
        and isinstance(crs.get("properties"), dict)
    ):
        name = str(crs["properties"].get("name")).upper()
    else:
        raise ValueError("Use WGS84 GeoJSON or a named CRS matching the DTM")
    name = name.replace("URN:OGC:DEF:CRS:EPSG::", "EPSG:")
    if name in ("EPSG:4326", "URN:OGC:DEF:CRS:OGC:1.3:CRS84", "OGC:CRS84"):
        if (abs(xy) > [180, 90]).any():
            raise ValueError(
                "Expected WGS84 longitude, latitude. Check the GeoJSON CRS."
            )
        try:
            transform = Transformer.from_crs(4326, raster.crs, always_xy=True)
            xy = np.column_stack(transform.transform(*xy.T, errcheck=True))
        except ProjError as exc:
            raise ValueError(
                f"Cannot project the route. Check longitude, latitude. {exc}"
            ) from exc
        name = "EPSG:4326"
    elif name != raster.info["crs"]:
        raise ValueError(
            f"Export the guide in WGS84 or the DTM CRS {raster.info['crs']}"
        )
    line = sh.LineString(xy)
    if not line.is_simple or line.is_closed or not line.is_valid:
        raise ValueError(error)
    return line, name


def create(path, args):
    if (
        path.stem.lower() in {"hakone", "ridge-demo"}
        or path.stem.lower().endswith("reverse")
        or path.exists()
        or path.with_suffix(".toml").exists()
        or any(
            (Path(base) / path.stem).exists()
            for base in ("build", "data/processed", "site/generated/projects")
        )
    ):
        raise ValueError("Choose an unused project ID that does not end in Reverse")
    section = {"start": args.start, "width": args.width}
    if args.length is not None:
        section["length"] = args.length
    config = {
        "geotiff": {"credit": args.dem_credit, "vertical": args.vertical},
        "section": section,
        "stage": {
            "name": args.name or path.stem.replace("_", " ").title(),
            "country": (args.country or "").upper(),
            "route_credit": args.credit,
        },
    }
    result, _ = prepare(path, config)
    project.write_config(path, config)
    return result


def inputs(path):
    raw = Path("data/raw") / path.stem
    return raw / "ground.tif", raw / "route.geojson"


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _profile(section, raster, xy, s):
    """Optional smoothing for coarse guides. Sample the DTM on the proposed path."""
    plan = section.get("plan_sigma_m", 0)
    profile = section.get("profile_sigma_m", 0)
    if not all(number(v) and 0 <= v <= 100 for v in (plan, profile)):
        raise ValueError("Use finite smoothing distances from 0 to 100 m")
    observations = {}
    stats = {}
    if plan:
        # Check the unrounded guide too. Rounding cannot repair missing coverage.
        raster.sample(xy)
        observations["guide_xy"] = xy
        xy = road.smooth(xy, plan / s[1])
        delta = np.linalg.norm(xy - observations["guide_xy"], axis=1)
        stats.update(
            plan_sigma_m=plan,
            max_shift_m=float(delta.max()),
            p95_shift_m=float(np.percentile(delta, 95)),
        )
    ground = raster.sample(xy)
    z = ground
    if profile:
        observations["ground_z"] = ground
        z = road.smooth(ground, profile / s[1])
        dz = abs(z - ground)
        stats.update(
            profile_sigma_m=profile,
            max_delta_z_m=float(dz.max()),
            p95_delta_z_m=float(np.percentile(dz, 95)),
        )
    return xy, z, ground, stats, observations


def prepare(path, config):
    """Preflight the actual proposed lattice before creating any project files."""
    section, dtm, stage = (config.get(k, {}) for k in ("section", "geotiff", "stage"))
    if not all(isinstance(table, dict) for table in (section, dtm, stage)):
        raise ValueError("Expected [section], [geotiff] and [stage] tables")
    for field, option in [
        (stage.get("name"), "--name"),
        (stage.get("route_credit"), "--credit"),
        (dtm.get("credit"), "--dem-credit"),
        (dtm.get("vertical"), "--vertical"),
    ]:
        if not isinstance(field, str) or not field.strip():
            raise ValueError(f"Provide a non-empty {option} for the GeoTIFF project")
    if not re.fullmatch("[A-Z]{2}", str(stage.get("country"))):
        raise ValueError("Provide a two-letter --country code")
    width = section.get("width")
    if not number(width) or not 2 <= width <= 20:
        raise ValueError("Set full tarmac --width between 2 and 20 metres")
    dem, source = inputs(path)
    if not dem.is_file() or not source.is_file():
        raise ValueError(
            f"Place ground.tif and route.geojson in {dem.parent.as_posix()}/"
        )
    with open_dtm(dem) as raster:
        line, guide_crs = guide(source, raster)
        start = section.get("start", 0)
        if not number(start) or start < 0:
            raise ValueError("Use a non-negative --start in metres")
        length = section.get("length", line.length - start)
        if (
            not number(length)
            or not 100 <= length <= 25000
            or start + length > line.length
        ):
            raise ValueError(
                f"Choose 100–25000 m within the {line.length:.3f} m guide using --start and --length"
            )
        # Use matching knots in road.mesh. No inferred crossfall or crown from ditch pixels.
        s = np.linspace(0, length, math.ceil(length) + 1)
        xy = survey.stations(line, start + s)
        xy, z, ground, stats, observations = _profile(section, raster, xy, s)
        mesh = road.mesh(
            {
                "arc": s,
                "xy": xy,
                "z": z,
                "width": np.full_like(s, width),
                "bank": np.zeros_like(s),
                "crown": np.zeros_like(s),
            },
            spacing=1,
            across=1,
        )
        mesh.update(observations)
        grid = mesh["vertices"].reshape(len(s), -1, 3)
        edges = np.vstack((grid[:, 0, :2], grid[::-1, -1, :2]))
        a, b, c = mesh["vertices"][mesh["faces"].T]
        if not sh.Polygon(edges).is_valid or np.any(np.cross(b - a, c - a)[:, 2] <= 0):
            raise ValueError(
                "Road folds or overlaps. Check width and trace bends with more points."
            )
        # A centreline inside the tile is insufficient. Check both edges and all columns.
        raster.sample(grid[:, :, :2] + mesh["origin"][:2])
        info = raster.info
    distance = np.r_[0, np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]
    if distance[-1] < 100:
        raise ValueError("Extend the guide to provide at least 100 m after sampling")
    slopes = np.abs(np.diff(ground) / np.diff(distance))
    peak = int(slopes.argmax())
    warnings = list(info["warnings"])
    timing = section.get("timing_m")
    if timing is not None:
        if (
            not isinstance(timing, list)
            or len(timing) != 2
            or not all(map(number, timing))
        ):
            raise ValueError("Set timing_m to a pair of forward distances in metres")
        acr._gate_rows(distance, mesh["centerline"], mesh["widths"], timing)
        warnings.append(
            "Timing gates are proposed positions on the forward alignment, snapped to mesh rows."
        )
    if stats:
        warnings.append(
            f"Proposed smoothing moves the centreline by up to {stats.get('max_shift_m', 0):.2f} m and changes ground heights by up to {stats.get('max_delta_z_m', 0):.2f} m."
        )
    if "review" in stage:
        if not isinstance(stage["review"], str) or not stage["review"].strip():
            raise ValueError("Use text for stage.review")
        warnings.append(stage["review"])
    if info["vertical_crs"]:
        warnings.append(
            f"Embedded vertical CRS: {info['vertical_crs']}. Check it against the supplied height reference. No conversion applied."
        )
    if guide_crs == "EPSG:4326":
        warnings.append(
            "Check the WGS84 transformation against the DTM in QGIS. Local datum grids can affect alignment."
        )
    if slopes[peak] > 0.15:
        warnings.append(
            f"Check {100 * slopes[peak]:.1f}% raw ground grade near {distance[peak]:.1f} m from the forward section origin for a bridge, ditch or spike."
        )
    if max(info["resolution_m"]) > 2:
        warnings.append("Coarse terrain may miss short changes in the road profile.")
    return {
        "project": path.stem,
        "provider": "geotiff",
        "name": stage["name"],
        "country": stage["country"],
        "crs": info["crs"],
        "guide_crs": guide_crs,
        "vertical": dtm["vertical"],
        "resolution_m": info["resolution_m"],
        "raster": info,
        "guide_metres": line.length,
        "start_m": start,
        "length_m": length,
        "width_m": width,
        "height_range_m": [float(z.min()), float(z.max())],
        "credits": [stage["route_credit"], dtm["credit"]],
        "warnings": warnings,
        "smoothing": stats,
        "peak_ground_grade_percent": float(100 * slopes[peak]),
        "peak_road_grade_percent": float(
            100 * np.max(abs(np.diff(z) / np.diff(distance)))
        ),
        "timing_m": timing,
        "model": (
            "Smoothed proposal from bilinear DTM samples."
            if stats
            else "Bilinear centreline ground heights in metres."
        )
        + " Proposed constant-width level tarmac. No measured edges, camber or game build.",
    }, mesh


def hashes(files):
    return {f.name: project.sha(f) for f in files}


def run(path, config, command, site=False, reverse=False):
    if (
        path.parent.resolve() != Path("routes").resolve()
        or path.stem.lower() == "hakone"
    ):
        raise ValueError(
            "Choose a separate GeoTIFF project under routes/ using --project"
        )
    if command not in {"plan", "generate", "export", "validate", "inspect"}:
        raise ValueError(
            "GeoTIFF projects support plan, generate, export, validate and inspect. Private survey build steps are unavailable."
        )
    if reverse and command not in {"export", "validate", "inspect"}:
        raise ValueError("Use --reverse only for export, validate or inspect")
    if site and command != "generate":
        raise ValueError("Refresh the GeoTIFF preview with generate --site")
    name = path.stem
    if name == "ridge-demo" and command in ("generate", "export"):
        from .ridge_demo import example

        example()
    folder = Path("data/processed") / name
    dest = Path("build") / name / ("reverse" if reverse else "stage")
    receipt = folder / ("reverse.json" if reverse else "generation.json")
    sources = [*inputs(path), path.with_suffix(".toml")]
    exports = [dest / "stage.json", dest / "collision.glb"]
    if command in {"inspect", "validate"}:
        result = json.loads(receipt.read_bytes())
        if command == "validate":
            if result["inputs_sha256"] != hashes(sources) or result[
                "export_sha256"
            ] != hashes(exports):
                raise ValueError(
                    "Inputs or export changed since generation. Check the files and regenerate."
                )
            result["ir"] = acr.validate(dest)
        return result

    result, mesh = prepare(path, config)
    if command == "plan":
        return result
    timing_window = result["timing_m"]
    if reverse:
        from .cli import reverse_mesh

        if timing_window is not None:
            length = np.linalg.norm(
                np.diff(mesh["centerline"][:, :2], axis=0), axis=1
            ).sum()
            timing_window = [length - m for m in reversed(timing_window)]
        mesh = reverse_mesh(mesh)
    result["inputs_sha256"] = hashes(sources)
    result["direction"] = "reverse" if reverse else "forward"
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        stage_path = acr.export_stage(
            Path(tmp),
            mesh["vertices"],
            mesh["faces"],
            mesh["centerline"],
            mesh["widths"],
            origin=mesh["origin"],
            crs=result["crs"],
            country=result["country"],
            stage_id=name + ("Reverse" if reverse else ""),
            name=result["name"] + (" Reverse" if reverse else ""),
            location=result["name"],
            vertical=result["vertical"],
            attribution=result["credits"],
            collision_source="Touge GeoTIFF prototype. " + result["model"],
            timing_window=timing_window,
        )
        result["ir"] = acr.validate(Path(tmp))
        timing = [
            gate["distance"] for gate in json.loads(stage_path.read_bytes())["timing"]
        ]
        dest.mkdir(exist_ok=True)
        for f in exports:
            (Path(tmp) / f.name).replace(f)
    result["warnings"].extend(result["ir"]["warnings"])
    result["export_sha256"] = hashes(exports)
    result["export"] = dest.as_posix()
    survey.write_json(receipt, result)
    if not reverse:
        np.savez(folder / "mesh.npz", **mesh)
        xyz = mesh["centerline"] + mesh["origin"]
        distances = np.r_[
            0,
            np.cumsum(
                np.linalg.norm(np.diff(mesh["centerline"][:, :2], axis=0), axis=1)
            ),
        ]
        preview = {
            **result,
            "timing": timing,
            "samples": np.column_stack([distances, xyz]).round(6).tolist(),
        }
        if "ground_z" in mesh:
            preview["ground_z"] = mesh["ground_z"].round(6).tolist()
        survey.write_json(folder / "demo/geotiff.json", preview)
        if site:
            survey.write_json(
                Path("site/generated/projects") / name / "geotiff.json", preview
            )
            result["preview"] = f"http://127.0.0.1:8711/geotiff.html?project={name}"
    return result


def tool(args):
    if args.route or args.project or args.reverse or args.provider:
        raise ValueError("Use import --provider geotiff --project ID for your own road")
    if args.example:
        if args.dem or args.float32:
            raise ValueError("Run --example separately from checking your own --dem")
        path = Path("routes/ridge-demo.toml")
        if not path.exists():
            raise ValueError("Run from the folder containing routes/ridge-demo.toml")
        config = tomllib.loads(path.with_suffix(".toml").read_text(encoding="utf8"))
        return run(path, config, "generate", args.site)
    if not args.dem or args.site:
        raise ValueError(
            "Use geotiff --dem FILE.tif [--float32 COPY.tif] or geotiff --example --site"
        )
    if args.float32:
        from .dtm_copy import float_copy

        return float_copy(args.dem, args.float32)
    with open_dtm(args.dem) as raster:
        return raster.info
