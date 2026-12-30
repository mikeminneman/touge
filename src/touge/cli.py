"""Repository CLI. All data, mesh and game-specific files stay in separate trees."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import numpy as np
import psutil

from . import acr, notes, project, road, roadside, scenery, seams, survey, width
from .survey import write_json


def get_cloud(line, section, folder, index):
    xy, sheets = project.footprint(line, section)
    paths, photos = [], []
    for batch in project.batches(sheets):
        paths.extend(survey.fetch(code, "Ground") for code in batch)
        photos.extend(survey.fetch(code, "Ortho") for code in batch)
    key = hashlib.sha256(
        xy.tobytes()
        + str(section["radius"]).encode()
        + repr(
            [(p.as_posix(), p.stat().st_size, p.stat().st_mtime_ns) for p in paths]
        ).encode()
    ).hexdigest()
    stamp = folder / "crop.key"
    if not (
        stamp.exists() and stamp.read_text() == key and (folder / "cloud.npz").exists()
    ):
        if len(paths) > 8:
            survey.crop_batches(project.batches(paths), xy, section["radius"], folder)
        else:
            survey.crop(paths, xy, section["radius"], folder / "cloud.npz")
        stamp.write_text(key)
    write_json(folder / "tiles.json", index)
    return photos


def export_markings(folder, r):
    features = []
    paint = r["paint"]
    supported = r["signal"] > 0.6
    source = "Virtual Shizuoka FY2019 Ortho"
    if "line" in r:
        # Preserve raw photographic observations for inspection. Scenery follows
        # the aligned stripe estimates, even where pavement extends beyond them.
        normal = road.frame(r["xy"])[1]
        offsets = np.column_stack(
            (-r["line"][:, 0], np.zeros(len(normal)), r["line"][:, 1])
        )
        paint = r["xy"][:, None] + normal[:, None] * offsets[:, :, None]
        supported[:, ::2] = r["signal_lidar"] >= 0.2
        supported[:, 1] = r["center_support"] >= 0.5
        source = "Virtual Shizuoka FY2019 LP intensity + Ortho"
    for j, label in enumerate(["right", "centre", "left"]):
        for i in range(0, len(r["s"]) - 1, 40):
            pts = paint[i : i + 41, j]
            coords = np.array(survey.INV.transform(*pts.T)).T.round(8)
            confidence = float(supported[i : i + 41, j].mean())
            features.append(
                {
                    "type": "Feature",
                    "id": f"paint/{label}/{r['s'][i]:.2f}",
                    "geometry": {"type": "LineString", "coordinates": coords.tolist()},
                    "properties": {
                        "category": "road_marking",
                        "source": source,
                        "role": label,
                        "confidence": round(confidence, 3),
                        "attribution": scenery.LIDAR_CREDIT,
                    },
                }
            )
    write_json(
        folder / "markings.geojson", {"type": "FeatureCollection", "features": features}
    )


def solve(line, section, folder, photos, route_path=None):
    trace = road.trace(
        line,
        section["start"],
        section["length"],
        photos,
        priors=section.get("centre_priors", ()),
    )
    with np.load(folder / "cloud.npz") as cloud:
        if route_path and section.get("refine_width", False):
            r, evidence, flags, patch = width.solve(
                trace,
                cloud["p"],
                cloud["cls"],
                cloud["intensity"],
                photos,
                route_path.stem,
                route_path.with_suffix(".width.json"),
                photo_prior=section.get("sparse_photo_prior", False),
            )
            width.report(folder, r, evidence, flags, patch)
        else:
            r = road.fit(trace, cloud["p"][cloud["cls"] == 2])
    np.savez(folder / "road.npz", **r)
    export_markings(folder, r)
    return r


def reverse_mesh(mesh):
    """Reverse station and lateral indexing together, preserving upward winding."""
    reverse = dict(mesh)
    rows = len(mesh["station"])
    reverse["vertices"] = (
        mesh["vertices"].reshape(rows, -1, 3)[::-1, ::-1].reshape(-1, 3).copy()
    )
    for field in ("widths", "centerline", "crown"):
        reverse[field] = mesh[field][::-1].copy()
    for field in ("grade", "bank", "curvature"):
        reverse[field] = -mesh[field][::-1]
    reverse["station"] = mesh["station"][-1] - mesh["station"][::-1]
    return reverse


def job(args):
    if args.command == "geotiff":
        from . import geotiff

        print(json.dumps(geotiff.tool(args), ensure_ascii=False, indent=2))
        return
    path = args.route or Path("routes") / (args.project + ".geojson")
    if args.route is None and not re.fullmatch(r"[a-zA-Z0-9_-]+", args.project):
        raise ValueError("Use a simple project name")
    if path.suffix != ".geojson":
        raise ValueError("Use a .geojson guide")
    name = path.stem
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", name):
        raise ValueError("Use a simple project name")
    requested = getattr(args, "provider", None)
    if args.command == "import":
        if requested == "geotiff":
            from . import geotiff

            result = geotiff.create(path, args)
        else:
            result = project.create(path, args)
        print(json.dumps(result, indent=2))
        return
    folder = Path("data/processed") / name
    config_file = path.with_suffix(".toml")
    config = (
        tomllib.loads(config_file.read_text(encoding="utf8"))
        if config_file.is_file() or args.command not in ("notes", "review")
        else {}
    )
    provider = "geotiff" if "geotiff" in config else "virtual-shizuoka"
    if requested and requested != provider:
        raise ValueError(f"Project {name} uses {provider}. Check the project ID.")
    if provider == "geotiff":
        from . import geotiff

        result = geotiff.run(path, config, args.command, args.site, args.reverse)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    if args.command == "notes":
        if args.check:
            doc, _ = notes.load(path, folder, args.check)
        else:
            doc = notes.publish(path, folder, site=args.site)
        print(json.dumps(doc, ensure_ascii=False, indent=2))
        return
    if args.command == "review":
        print(
            json.dumps(
                notes.review(path, folder, args.section_id),
                ensure_ascii=False,
                indent=2,
            )
        )
        return
    linked = "connection" in config
    if linked:
        from . import junctions

        if args.reverse or path.resolve().parent != Path("routes").resolve():
            raise ValueError("Use a forward connection under routes/")
        if args.command == "plan":
            print(json.dumps(junctions.plan(name), indent=2))
            return
        if args.command == "generate":
            junctions.assemble(name)
            if args.site:
                junctions.publish(name)
            return
        if args.command not in ("build", "inspect", "validate"):
            raise ValueError("Run this step for an individual source project first")
        junctions.verify(name)
        if args.command == "validate":
            print(json.dumps(acr.validate(Path("build") / name / "stage"), indent=2))
            return
    if args.command == "plan":
        print(json.dumps(project.plan(path, config), indent=2))
        return
    folder.mkdir(parents=True, exist_ok=True)
    reverse = args.reverse or config.get("stage", {}).get("reverse", False)
    if reverse and args.command not in ("export", "build"):
        raise ValueError(
            "Use reverse only for export or build on a verified two-way section"
        )
    dest = Path("build") / name / ("reverse" if reverse else "stage")
    if args.command == "build":
        location, stage_id = project.builder_ids(name, reverse)
        if path.resolve().parent != Path("routes").resolve():
            raise ValueError("Keep guides under routes/ for private packaging")
        subprocess.run(
            [
                "pwsh",
                "-NoProfile",
                "-File",
                "scripts/build-stage.ps1",
                "-Ir",
                str(dest),
                "-Id",
                stage_id,
                "-LocationRow",
                location,
                *(["-MaxLengthM", "15000"] if linked else []),
            ],
            check=True,
        )
        return
    if args.command == "scenery":
        roadside.generate(folder)
        features = scenery.generate(folder, path.with_suffix(".overrides.json"))
        print(f"{len(features['features'])} detections")
        return
    if args.command == "inspect":
        print((folder / "report.json").read_text(encoding="utf8"))
        return
    section = config["section"]
    start = time.perf_counter()
    line = survey.route(project.guide_path(path, config))
    index = survey.inventory(line)
    photos = get_cloud(line, section, folder, index)
    if args.command == "fetch":
        print("Survey cache ready", folder)
        return
    r = solve(line, section, folder, photos, path)
    if args.command == "reconstruct":
        return
    m = road.mesh(r, section["spacing"], section["across"])
    np.savez(folder / "mesh.npz", **m)
    metrics, error = road.check(r, m)
    if "edges" in r:
        metrics["width_review"] = json.loads(
            (folder / "width-audit.json").read_bytes()
        )["summary"]
    metrics["smoothness"] = seams.grid_steps(m)
    metrics["sheet_crossings"] = seams.borders(r, m)
    if args.command in ("mesh", "validate"):
        print(json.dumps(metrics, indent=2))
        return
    if reverse:
        m = reverse_mesh(m)
    acr.export_stage(
        dest,
        m["vertices"],
        m["faces"],
        m["centerline"],
        m["widths"],
        origin=m["origin"],
        **project.identity(name, config.get("stage", {})),
        stage_id=name + ("Reverse" if reverse else ""),
        name=config.get("stage", {}).get("name", name.title())
        + (" Reverse" if reverse else ""),
    )
    metrics["ir"] = acr.validate(dest)
    metrics["bytes"] = sum(p.stat().st_size for p in dest.iterdir() if p.is_file())
    metrics["seconds_through_export"] = round(time.perf_counter() - start, 2)
    mem = psutil.Process().memory_info()
    metrics["peak_working_set_bytes"] = getattr(mem, "peak_wset", None)
    metrics["evidence"] = {
        "height": "robust local fit on withheld-split class 2 returns",
        "width": (
            "estimated lane edges plus supported paving, trimmed at candidate lips, barriers and gutters"
            if "edges" in r
            else "smoothed separation of inferred outer paint lines"
        ),
        "missing": "interpolated short spans in road.npz missing array",
        "review": "road.npz flags and review.csv",
        "horizontal": "EPSG:6676",
        "z": "original FY2019 LAS Z",
    }
    write_json(folder / ("reverse.json" if reverse else "report.json"), metrics)
    print(json.dumps(metrics, indent=2))
    if args.command == "generate":
        from .diagnostics import produce

        roadside.generate(folder)
        collection = scenery.generate(folder, path.with_suffix(".overrides.json"))
        produce(folder, photos, line, index, r, m, error, metrics, collection, dest)
        if section.get("refine_width"):
            notes.publish(path, folder, site=args.site, full=True)
        elif args.site:
            raise ValueError("Enable refine_width for the interactive review site")
        receipt = project.receipt(path, config, folder, dest)
        if args.site:
            site_dir = Path("site/generated")
            if name != "hakone":
                site_dir = site_dir / "projects" / name / "generated"
            write_json(site_dir / "generation.json", receipt)


def main():
    # Windows can default to a legacy encoding when a report is redirected.
    if hasattr(sys.stdout, "reconfigure") and sys.stdout.encoding != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "command",
        choices=[
            "geotiff",
            "import",
            "plan",
            "notes",
            "review",
            "fetch",
            "inspect",
            "reconstruct",
            "mesh",
            "validate",
            "export",
            "generate",
            "build",
            "scenery",
        ],
    )
    target = p.add_mutually_exclusive_group()
    target.add_argument(
        "--project", help="Project ID (defaults to hakone for survey commands)"
    )
    target.add_argument(
        "--route", type=Path, help="GeoJSON with sibling TOML section configuration"
    )
    p.add_argument(
        "--provider",
        choices=["virtual-shizuoka", "geotiff"],
        help="Select on import. Later commands read the saved project.",
    )
    p.add_argument("--target", choices=["acr"], default="acr")
    p.add_argument(
        "--reverse",
        action="store_true",
        help="Export or check the same two-way pavement in reverse",
    )
    p.add_argument(
        "--site",
        action="store_true",
        help="Refresh local dashboard demo files after generate",
    )
    p.add_argument("--start", type=float, help="Import start on the guide in metres")
    p.add_argument("--length", type=float, help="Section length to import in metres")
    p.add_argument("--name", help="New stage display name")
    p.add_argument("--credit", help="Guide attribution for a new project")
    group = p.add_argument_group("Local GeoTIFF · see docs/GEOTIFF.md")
    group.add_argument(
        "--dem", type=Path, help="geotiff: check a local ground elevation .tif"
    )
    group.add_argument(
        "--float32", type=Path, help="geotiff: also write a new Float32 copy"
    )
    group.add_argument(
        "--example",
        action="store_true",
        help="geotiff: generate the synthetic ridge-demo",
    )
    group.add_argument("--dem-credit", help="import: terrain source and licence")
    group.add_argument(
        "--vertical", help="import: reference for the original metre heights"
    )
    group.add_argument("--country", help="import: two-letter country code")
    group.add_argument(
        "--width", type=float, help="import: proposed full tarmac width in metres"
    )
    p.add_argument("--check", type=Path, help="Validate a notes draft without writing")
    p.add_argument("--section-id", help="Saved section for a review handoff")
    args = p.parse_args()
    if args.command != "import" and any(
        value is not None for value in (args.start, args.length, args.name, args.credit)
    ):
        p.error("Set the section and credits on import or edit the project TOML")
    if args.start is None:
        args.start = 0
    dtm_import = args.command == "import" and args.provider == "geotiff"
    if dtm_import and (not args.project or args.route):
        p.error("Use --project ID with data/raw/ID/ground.tif and route.geojson")
    if dtm_import and (args.site or args.reverse):
        p.error("After import use generate --site or export --reverse")
    if not dtm_import and any(
        x is not None
        for x in (args.dem_credit, args.vertical, args.country, args.width)
    ):
        p.error(
            "Use --dem-credit, --vertical, --country and --width with import --provider geotiff"
        )
    if args.command != "geotiff" and (args.dem or args.float32 or args.example):
        p.error("Use --dem, --float32 and --example with the geotiff command")
    if args.command != "geotiff":
        args.project = args.project or "hakone"
    if args.check and (args.command != "notes" or args.site):
        p.error("Use --check with notes alone")
    if args.command == "review" and not args.section_id:
        p.error("Choose a saved --section-id")
    try:
        job(args)
    except (ValueError, OSError) as error:
        p.error(str(error))


if __name__ == "__main__":
    main()
