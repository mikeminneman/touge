"""Produce a local ground evidence cache for a single guide or a linked route."""

import argparse
import json
import re
import tomllib
from pathlib import Path

import numpy as np
from scipy.interpolate import CubicSpline

from touge import notes, width
from touge import ground_art as ga
from touge import road as fit
from touge.project import sha


def read(file):
    return json.loads(file.read_bytes())


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def route(folder):
    with np.load(folder / "road.npz") as r:
        road = {
            k: r[k]
            for k in (
                "arc",
                "s",
                "xy",
                "z",
                "edges",
                "bank",
                "crown",
                "flags",
                "missing",
            )
        }
    require(
        len(road["arc"]) > 2
        and all(np.all(np.diff(road[k]) > 0) for k in ("s", "arc"))
        and np.isfinite(road["xy"]).all()
        and np.isfinite(road["edges"]).all()
        and (road["edges"] > 0).all(),
        "Malformed forward survey guide",
    )
    return road


def check_edges(road, mesh):
    """Check both independent road edges. The XY digest alone cannot guard Z or bank."""
    s = mesh["station"]
    require(
        s[0] == 0 and s[-1] == road["arc"][-1] and (np.diff(s) > 0).all(),
        "Mesh axis does not match the fitted survey",
    )

    def at(key):
        return CubicSpline(road["arc"], road[key])(s)

    xy = at("xy")
    y = at("edges") * [-1, 1]
    plan = xy[:, None] + fit.frame(xy)[1][:, None] * y[:, :, None]
    z = at("z")[:, None] + y * at("bank")[:, None] + y * y * at("crown")[:, None]
    test = mesh["vertices"].reshape(len(s), -1, 3)[:, [0, -1]] + mesh["origin"]
    error = np.linalg.norm(test - np.dstack((plan, z)), axis=2).max()
    require(error < 1.0e-6, "Road edges do not match survey XYZ")
    return float(error)


def name(value):
    require(
        re.fullmatch("[a-z0-9_-]+", value) is not None, "Invalid project identifier"
    )
    return value


def sources(root, project):
    folder = root / name(project)
    info = read(folder / "generation.json")
    require(info["project"] == project, "Generation belongs to another project")
    frame = width.frame_id(route(folder))
    with np.load(folder / "mesh.npz") as mesh:
        check_edges(route(folder), mesh)
    linked = "projects" in info
    pins = info.get("artifacts_sha256", {})
    result = {}

    def check(file):
        digest = sha(file)
        if linked:
            key = f"data/processed/{file.relative_to(root).as_posix()}"
            require(pins.get(key) == digest, f"Linked input drifted: {key}")
        return digest

    if linked:
        require(info["frame"] == frame, "Linked survey frame mismatch")
        junction = folder / "junctions/cloud.npz"
        result[f"{project}/junctions"] = check(junction)
    for source in info.get("projects", [project]):
        path = root / name(source)
        meta = read(path / "generation.json")
        ev = read(path / "report.json")["evidence"]
        require(
            meta["project"] == source
            and "section" in meta
            and ev["horizontal"] == "EPSG:6676"
            and ev["z"] == "original FY2019 LAS Z",
            f"Unsupported source registration: {source}",
        )
        width_demo = read(path / "demo/width.json")
        original = route(path)
        source_frame = width.frame_id(original)
        require(
            width_demo["frame"] == source_frame
            and width_demo["project"] == source
            and (not linked or info["frames"][source] == source_frame)
            and np.array_equal(
                [r["s"] for r in width_demo["rows"]], original["arc"].round(4)
            )
            and np.array_equal(width.OFFSETS, width_demo["offsets"]),
            f"Source survey frame mismatch: {source}",
        )
        with np.load(path / "mesh.npz") as mesh:
            check_edges(original, mesh)
        check(path / "road.npz")
        result[source] = sha(path / "cloud.npz")
    return {
        "schema": 1,
        "project": project,
        "frame": frame,
        "road": check(folder / "road.npz"),
        "mesh": check(folder / "mesh.npz"),
        "clouds": dict(sorted(result.items())),
        "reference": "EPSG:6676 EN m, original FY2019 LAS Z m",
    }


def cache(root, project, output):
    metadata = sources(root, project)
    grid = ga.Grid.along(route(root / project)["xy"], 30)
    data = ga.empty_field(grid.size)
    stats = {}
    for owner, source in enumerate(metadata["clouds"], 1):
        file = root / source / "cloud.npz"
        with np.load(file) as cloud:
            require(
                "intensity" in cloud.files, f"Expected original section crop: {source}"
            )
            stats[source] = ga.observe(grid, data, cloud["p"], cloud["cls"], owner)
        print(source, stats[source], flush=True)
        require(
            sha(file) == metadata["clouds"][source], "Cloud changed during analysis"
        )
    ids = np.flatnonzero(data["owner"])
    require(len(ids) and data["ok"].any(), "No usable ground observations")
    metadata["samples"] = stats
    metadata["supported"] = int(data["ok"].sum())
    metadata["observed"] = len(ids)
    output.mkdir(exist_ok=True, parents=True)
    binary = output / "evidence.npz"
    np.savez_compressed(
        binary, origin=grid.origin, table=grid.table, ids=ids, data=data[ids]
    )
    metadata["cache_sha256"] = sha(binary)
    (output / "evidence.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )
    print(
        project,
        metadata["frame"],
        len(ids),
        metadata["supported"],
        metadata["cache_sha256"],
    )


def reopen(root, project, output):
    saved = read(output / "evidence.json")
    current = sources(root, project)
    require(all(saved.get(k) == v for k, v in current.items()), "Stale ground survey")
    require(
        sha(output / "evidence.npz") == saved["cache_sha256"], "Wrong ground samples"
    )
    with np.load(output / "evidence.npz") as f:
        grid = ga.Grid(f["origin"], f["table"])
        field = ga.empty_field(grid.size)
        field[f["ids"]] = f["data"]
    return grid, field, saved


def folder(project):
    return Path(".work/reviews/art-pass") / name(project)


def review_notes(root, project, route_dir):
    files = {}
    info = read(root / project / "generation.json")
    for source in info.get("projects", [project]):
        file = route_dir / (name(source) + ".sections.json")
        if file.is_file():
            book = read(file)
            notes.validate(book, read(root / source / "demo/width.json"))
            files[file.name] = sha(file)
        edits = file.with_name(source + ".overrides.json")
        if edits.is_file():
            files[edits.name] = sha(edits)
    for file in (
        route_dir / f"{project}.toml",
        route_dir / f"{project}.overrides.json",
    ):
        if file.is_file():
            files[file.name] = sha(file)
    return files


def limited(directory, config, info):
    """Survey-free reports still get a chainage and an explicit no-treatment state."""
    from touge import geotiff

    project = config.stem
    require(
        info["project"] == project
        and info["direction"] == "forward"
        and info["provider"] == "geotiff"
        and info["inputs_sha256"] == geotiff.hashes([*geotiff.inputs(config), config]),
        "Terrain-only inputs changed",
    )
    with np.load(directory / "mesh.npz") as mesh:
        s = mesh["station"]
        require(
            s[0] == 0 and s[-1] == info["length_m"] and (np.diff(s) > 0).all(),
            "Mesh start or extent changed",
        )
        p = mesh["vertices"].reshape(len(s), -1, 3)
        centre = mesh["centerline"]
        xy = centre[:, :2] + mesh["origin"][:2]
        y = ((p[:, [0, -1], :2] - centre[:, None, :2]) * fit.frame(xy)[1][:, None]).sum(
            axis=2
        )
        require(
            np.array_equal(p[:, p.shape[1] // 2], centre)
            and np.max(np.abs(y - np.array([-0.5, 0.5]) * info["width_m"])) < 1.0e-6,
            "Unexpected terrain-only width",
        )
    start = info["start_m"]
    axis = s + start
    return {
        "schema": 1,
        "project": project,
        "treatment": "none",
        "reason": "Terrain only. Roadside cover and clearance have no survey support.",
        "crs": info["crs"],
        "vertical": info["vertical"],
        "source": info["credits"],
        "mesh": sha(directory / "mesh.npz"),
        "windows": [
            {"from": a, "to": b, "rows": int(rows.sum()), "left": None, "right": None}
            for a, b, rows, _ in ga.windows(axis, axis)
        ],
    }


def review(project, reuse=False, root=Path("data/processed"), routes=Path("routes")):
    directory = root / name(project)
    config = routes / f"{project}.toml"
    opts = tomllib.loads(config.read_text(encoding="utf-8"))
    output = folder(project)
    output.mkdir(exist_ok=True, parents=True)
    if "geotiff" in opts:
        report = limited(directory, config, read(directory / "generation.json"))
    else:
        if not reuse:
            cache(root, project, output)
        grid, data, report = reopen(root, project, output)
        report["treatment"] = "review only"
        report["records"] = review_notes(root, project, routes)
        report["windows"] = ga.inspect(route(directory), grid, data)
    (output / "review.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    print(project, len(report["windows"]), "windows", report["treatment"])
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("projects", nargs="+")
    parser.add_argument(
        "--reuse",
        action="store_true",
        help="Recheck an existing cache against every source",
    )
    args = parser.parse_args()
    for selected in args.projects:
        review(selected, args.reuse)
